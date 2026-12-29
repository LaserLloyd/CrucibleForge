"""Which stored bonus-pack rows can the current tree still use?

    python tools/pack_rows_check.py FOLDER [--config models.yaml] [--manifest FILE] [--results DIR] [--profile NAME]

FOLDER holds a run's ``MANIFEST.json`` and ``results/``. Each row is printed with one of:

* VALID: everything checked, and it is what this tree would send and how it would stamp it;
* REGRADE: task text and every sent field are identical, only the grader stamp or the case revision moved;
* UNVERIFIED: something needed for the answer is not recorded;
* RERUN: what this tree would send differs, or the row cannot stand for its case.

Exit 0 only when every row is VALID; 2 when the manifest or the rows cannot be read. Nothing is written, no model
is called and no reply text is printed. The check fails closed. A set file's budget, context and repeats are not in
a case's hash, which is why it exists.

The manifest needs ``model_label``, ``model_id``, ``route`` (``base_url``, ``extra_body``, ``headers``, ``drop_params`` and ``rename_params`` as sent: no row
records these five), and ``cases``, each with ``case_id``, ``text_sha256.user``, ``reply_limit_sent``, ``context``
and ``tools_sha256`` (null when no tools were sent). Elsewhere a null required field is "not recorded", never "empty". A reply limit sent at the case's planned budget, on a row with no
clamp stamp, needs no output ceiling. ``output_ceiling`` (top level or per case) is the output maximum in force at run
time: needed only when the row was clamped or sent less than the plan. No per-host table is consulted. Headers, ``drop_params``
and ``rename_params`` are part of ``route``. Nothing is fetched and no key is read. An unknown manifest field is
named in a note; one that carries the name of a row field and another value makes the row RERUN."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from crucibleforge import config, grader_stamp, ladder, sentcheck, version

RANK = ("VALID", "REGRADE", "UNVERIFIED", "RERUN")
ROUTE_KEYS = ("base_url", "extra_body", "headers", "drop_params", "rename_params")
#: manifest fields this check knows. The descriptive ones say where and how a run was made and are not compared
TOP_FIELDS = {"model_label", "model_id", "route", "cases", "output_ceiling"}
TOP_DESCRIPTIVE = {"written", "worktree", "branch", "head", "worktree_clean", "engine_revision", "provider_route",
                   "set_file", "set_sha256", "launcher", "scratch_copy", "files_sha256"}
CASE_FIELDS = {"case_id", "text_sha256", "system_sha256", "tools_sha256", "reply_limit_sent", "context",
               "seed_in_row", "effort", "output_ceiling", "system_sent", "stored_prompt_equals_text", "protocol",
               "sampler_source", "finish_reason", "cut", "score", "grader_stamp", "grader_family", "case_revision"}
CASE_DESCRIPTIVE = {"started_utc", "messages_sha256", "sampler_sent", "thinking_sent", "output_tokens",
                    "reasoning_tokens", "row_from"}


def unknown_fields(manifest: dict) -> list[str]:
    out = sorted(set(manifest) - TOP_FIELDS - TOP_DESCRIPTIVE)
    for c in manifest.get("cases") or []:
        out += [f"{c['case_id']}.{k}" for k in sorted(set(c) - CASE_FIELDS - CASE_DESCRIPTIVE)]
        out += [f"{c['case_id']}.text_sha256.{k}" for k in sorted(set(c.get("text_sha256") or {}) - {"user", "system"})]
    return out


class Unreadable(ValueError):
    """The manifest or the rows cannot be read as what they claim to be."""


def _sha(text) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _typed(where: str, d: dict, key: str, kind: type):
    v = d.get(key)
    if v is not None and (not isinstance(v, kind) or isinstance(v, bool) and kind is not bool):
        raise Unreadable(f"{where}: {key} is not a {kind.__name__}")
    return v


def read_manifest(path: Path) -> dict:
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Unreadable(f"manifest unreadable: {e}") from e
    if not isinstance(m, dict) or not isinstance(m.get("model_label"), str):
        raise Unreadable("manifest: no model_label")
    _typed("manifest", m, "model_id", str)
    _typed("manifest", m, "output_ceiling", int)
    route = _typed("manifest", m, "route", dict)
    if route is not None:
        for key, kind in (("base_url", str), ("extra_body", dict), ("headers", dict), ("drop_params", list),
                          ("rename_params", dict)):
            _typed("manifest route", route, key, kind)
    for c in _typed("manifest", m, "cases", list) or []:
        if not isinstance(c, dict) or not isinstance(c.get("case_id"), str):
            raise Unreadable("manifest: a case without a case_id")
        where = f"manifest case {c['case_id']}"
        for key, kind in (("reply_limit_sent", int), ("context", int), ("seed_in_row", int), ("effort", str),
                          ("tools_sha256", str), ("text_sha256", dict), ("system_sha256", str),
                          ("output_ceiling", int), ("system_sent", bool), ("stored_prompt_equals_text", bool),
                          ("protocol", dict), ("sampler_source", str)):
            _typed(where, c, key, kind)
        _typed(where, c.get("text_sha256") or {}, "user", str)
        _typed(where, c.get("text_sha256") or {}, "system", str)
    return m


def read_rows(path: Path) -> list[dict]:
    try:
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError) as e:
        raise Unreadable(f"rows unreadable ({path.name}): {type(e).__name__}") from e
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("case_id"), str):
            raise Unreadable("rows: a line without a case_id")
        if isinstance(r.get("repeat"), bool):
            r["repeat"] = str(r["repeat"]).lower()      # True == 1 would hide it behind repeat 1; it is a RERUN
        elif not isinstance(r.get("repeat"), int):
            raise Unreadable(f"rows: {r['case_id']} has no whole repeat number")
    return config.dedupe_rows(rows)


def _route(manifest: dict, branch) -> list[tuple[str, str]]:
    route = manifest.get("route") or {}
    out = []
    lost = [k for k in ROUTE_KEYS if route.get(k) is None]        # null = not recorded, never "empty"
    if lost:
        out.append(("UNVERIFIED", f"the manifest records no route {', '.join(lost)}"))
    if route.get("base_url") is not None and route["base_url"] != branch.provider.base_url:
        out.append(("RERUN", "base_url differs"))
    if route.get("extra_body") is not None:
        out += [("RERUN", d) for d in branch.extra_body_differences(route["extra_body"])]
    for key, empty in (("headers", {}), ("drop_params", []), ("rename_params", {})):
        if route.get(key) is None:
            continue
        now = branch.configured(key) or empty
        if route[key] != now:
            out.append(("RERUN", f"{key} differ from the provider entry's"))       # names only: values may be secret
        elif key == "headers" and any("${" in str(v) for v in now.values()):
            out.append(("UNVERIFIED", "a header comes from the environment: not checkable offline"))
    return out


def _against_manifest(row: dict, case: dict, manifest: dict, said: dict) -> list[tuple[str, str]]:
    out = []
    if manifest.get("model_id") is None:
        out.append(("UNVERIFIED", "the manifest records no model_id"))
    elif manifest["model_id"] != row.get("model_id"):
        out.append(("RERUN", "the manifest names another model_id than the row"))
    sha = (said.get("text_sha256") or {}).get("user")
    if not sha:
        out.append(("UNVERIFIED", "the manifest records no task text hash"))
    elif sha != _sha(case.get("prompt")) or sha != _sha(row.get("prompt")):
        out.append(("RERUN", "task text sha256 differs from the manifest's"))
    for key, field in (("reply_limit_sent", "max_tokens_sent"), ("context", "load_ctx")):
        if said.get(key) is None:
            out.append(("UNVERIFIED", f"the manifest records no {key}"))
        elif said[key] != row.get(field) and not (field == "max_tokens_sent" and row.get(field) is None):
            out.append(("RERUN", f"the manifest's {key} {said[key]} contradicts the row's {row.get(field)}"))
    protocol = row.get("protocol") or {}
    system = said.get("system_sha256") or (said.get("text_sha256") or {}).get("system")
    now = [("seed_in_row", row.get("seed")), ("effort", row.get("effort")), ("protocol", protocol),
           ("sampler_source", (protocol.get("sampler") or {}).get("source")),
           ("system_sent", bool(row.get("system"))), ("finish_reason", row.get("finish_reason")),
           ("cut", row.get("cut", said.get("cut"))), ("grader_family", row.get("grader_family")),
           ("stored_prompt_equals_text", _sha(row.get("prompt")) == sha if sha else None)]
    if not row.get("regraded_by"):          # a regrade rewrites these three; the run's record keeps the old ones
        now += [(k, row.get(k)) for k in ("score", "grader_stamp", "case_revision")]
    for key, have in now:
        if said.get(key) is not None and said[key] != have and not (key == "stored_prompt_equals_text" and not sha):
            out.append(("RERUN", f"the manifest's {key} contradicts the row"))
    if system and system != _sha(row.get("system")):
        out.append(("RERUN", "the manifest's system text hash contradicts the row"))
    for d, known, skip in ((manifest, TOP_FIELDS | TOP_DESCRIPTIVE, ()), (said, CASE_FIELDS | CASE_DESCRIPTIVE, ())):
        for key in sorted(set(d) - known - set(skip)):
            if key in row and row[key] != d[key]:
                out.append(("RERUN", f"the manifest's {key} contradicts the row"))
    tools = case.get("tools")
    now = _sha(json.dumps(tools, sort_keys=True)) if tools else None
    if "tools_sha256" not in said:
        out.append(("UNVERIFIED", "the manifest does not record the tools sent"))
    elif said["tools_sha256"] != now:
        out.append(("RERUN", "tools differ"))
    return out


def check_row(row: dict, branch, manifest: dict, said: dict | None, cases: dict, profile: str) -> list:
    """[(status, reason)] for one row; [] = VALID. ``said`` is the manifest's entry for its case."""
    cid = row["case_id"]
    if cid not in cases:
        return [("RERUN", "no such pack case on this branch")]
    if branch.entry is None:
        return [("UNVERIFIED", "the model label is not in the config: its settings cannot be checked")]
    out = []
    if said is None:
        out.append(("UNVERIFIED", "the row's case is not in the manifest"))
    if row.get("model_label") != branch.label:
        out.append(("RERUN", "a row of another model label"))
    if row.get("profile") != profile:
        out.append(("RERUN", f"a row of another profile (not {profile})"))
    case, _spec = branch.case(cases[cid])
    if row.get("turn") is not None or case.get("turns") or case.get("multi_items") or case.get("console"):
        return out + [("RERUN", "multi-turn: it cannot be regraded or verified here")]
    if row.get("error") or row.get("grade") == "error" or row.get("skipped"):
        out.append(("RERUN", "an errored or skipped row"))
    if row.get("needs_judge") or any(row.get(k) for k in ("judge", "judge_elements", "rubric", "judge_key")) or any(
            case.get(k) for k in ("judge_elements", "rubric", "judge_key", "judge_card")):
        out.append(("UNVERIFIED", "judged: the judge's verdict is not checked here"))
    if row.get("response") is None or row.get("grade") is None:
        out.append(("RERUN", "no reply or no grade on the row"))
    ceiling = (said or {}).get("output_ceiling") or manifest.get("output_ceiling")
    out += sentcheck.sent_differences(row, case, branch, ceiling, plan_limit=True)
    if ceiling and isinstance(row.get("max_tokens_sent"), int) and row["max_tokens_sent"] > ceiling:
        out.append(("RERUN", "the recorded output ceiling is below the reply limit the row says was sent"))
    if isinstance(row["repeat"], int) and row["repeat"] > branch_repeats(branch, case):
        out.append(("RERUN", f"repeat {row['repeat']} is beyond the set's {branch_repeats(branch, case)} (drop it)"))
    if said is not None:
        out += _against_manifest(row, case, manifest, said) + _route(manifest, branch)
    stamp = grader_stamp.fields_for(case)["grader_stamp"]
    revision = version._h8(version._content_view(cases[cid]))
    for name, have, want in (("grader stamp", row.get("grader_stamp"), stamp),
                             ("case revision", row.get("case_revision"), revision)):
        if not have:
            out.append(("UNVERIFIED", f"the row records no {name}"))
        elif have != want:
            out.append(("REGRADE", f"{name} {have}, now {want}"))
    return out


def branch_repeats(branch, case: dict) -> int:
    own = case.get("repeats") or (branch.prof.get("case_repeats") or {}).get(case["id"])
    return config.repeats_for(branch.cfg, case.get("category"), case={"repeats": own})


def check(manifest: dict, rows: list[dict], branch, profile: str) -> list[tuple[str, str, object, list[str]]]:
    """[(status, case id, repeat, reasons)] for every row, and for every row that is owed and not there."""
    cases = {c["id"]: c for c in ladder.inline_cases()}
    listed = manifest.get("cases") or []
    said: dict[str, dict] = {c["case_id"]: c for c in listed}
    twice = {c["case_id"] for c in listed if sum(d["case_id"] == c["case_id"] for d in listed) > 1}
    runs: dict[str, set] = {}
    for r in rows:
        runs.setdefault(r["case_id"], set()).add(r.get("bench_run_id"))
    found = []

    def add(cid, rep, reasons):
        status = max((s for s, _ in reasons), key=RANK.index, default="VALID")
        found.append((status, cid, rep, [why for _, why in reasons]))

    for r in rows:
        cid = r["case_id"]
        why = check_row(r, branch, manifest, said.get(cid), cases, profile)
        if not listed:
            why.append(("UNVERIFIED", "the manifest lists no cases"))
        if cid in twice:
            why.append(("UNVERIFIED", "the manifest lists this case twice"))
        if len(runs[cid]) > 1:
            why.append(("RERUN", "this case has rows from two runs"))
        add(cid, r["repeat"], why)
    have = {(r["case_id"], r["repeat"]) for r in rows}      # a repeat that is not a number matches none
    for cid in sorted(set(said) | set(runs)):
        wanted = 1
        if cid in cases and branch.entry is not None:
            wanted = branch_repeats(branch, branch.case(cases[cid])[0])
        for n in range(1, wanted + 1):
            if (cid, n) not in have:
                add(cid, n, [("RERUN", "no row for this repeat")])
    return found


def _not_publishable(meta) -> bool:
    """True when the run's meta says ``publishable: false``, at any depth."""
    if isinstance(meta, dict):
        return meta.get("publishable") is False or any(map(_not_publishable, meta.values()))
    return isinstance(meta, list) and any(map(_not_publishable, meta))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--config", help="models.yaml the model is run with (default: the engine's own lookup)")
    ap.add_argument("--manifest", type=Path, help="default: FOLDER/MANIFEST.json")
    ap.add_argument("--results", type=Path, help="default: FOLDER/results")
    ap.add_argument("--profile", default="bench45", help="the profile the rows must be of (default: bench45)")
    a = ap.parse_args(argv)
    try:
        manifest = read_manifest(a.manifest or a.folder / "MANIFEST.json")
        label = manifest["model_label"]
        rows = read_rows((a.results or a.folder / "results") / f"transcripts_{label}.jsonl")
    except Unreadable as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    cfg = config.load_config(a.config) if a.config else config.load_config()
    branch = sentcheck.Branch.load(cfg, a.profile, label)
    found = check(manifest, rows, branch, a.profile)
    meta = (a.results or a.folder / "results") / f"meta_{label}.json"
    forfeits = (a.results or a.folder / "results") / "forfeits.json"
    run_marks = []
    if meta.is_file():
        try:
            if _not_publishable(json.loads(meta.read_text(encoding="utf-8"))):
                run_marks.append(("RERUN", "not a normal scored run: the run is marked not publishable"))
        except (OSError, ValueError):
            run_marks.append(("UNVERIFIED", "the run's meta file cannot be read"))
    if forfeits.is_file():
        run_marks.append(("RERUN", "not a normal scored run: the folder holds forfeit records"))
    for mark, said in run_marks:
        found = [(max(status, mark, key=RANK.index), cid, rep, why + [said]) for status, cid, rep, why in found]
    unknown = unknown_fields(manifest)
    if unknown:
        print(f"note: unknown manifest field(s): {', '.join(unknown)}")
    if branch.entry is not None:
        print("expected values from: " + "; ".join(f"{k}: {v}" for k, v in branch.sources().items()))
    for status, cid, rep, why in found:
        print(f"{status:10} {cid} r{rep}" + (f"  {'; '.join(why)}" if why else ""))
    if not found:
        print("nothing to check: no rows and no cases", file=sys.stderr)
        return 1
    return 0 if all(f[0] == "VALID" for f in found) else 1


if __name__ == "__main__":
    sys.exit(main())
