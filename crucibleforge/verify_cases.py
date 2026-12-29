"""Static verification of the case set — runs offline, no model needed.

`crucibleforge cases verify` (also run by the test-suite) checks every case for:
- required fields per grader / rubric, valid difficulty, unique ids;
- ``python_exec`` cases: the bundled ``reference`` solution (when present)
  passes the case's own tests inside the real sandbox — so a typo in a test
  can't silently fail every model;
- ``numeric`` / ``exact`` / ``contains`` cases: an optional ``verify`` block
  (``{"python": "<expr>"}``) whose evaluated value must equal the gold answer,
  so brute-force-checkable answers are re-derived rather than trusted;
- ``tool_call`` / ``tool_parallel``: expected tool names exist in ``tools``;
- generated long-context cases materialise and contain their needle.
"""
from __future__ import annotations

import json
import re

from .api import ChatResult
from .graders import grade

_REQ = {
    "python_exec": ["tests"], "numeric": ["answer"], "contains": ["needles"],
    "exact": [], "reference": ["reference"], "checks": ["checks"],
    "tool_call": [], "tool_parallel": ["expect_calls"], "tool_loop": [],
    "repo_tests": ["files", "hidden", "groups"],
    "lines_prefix": ["expected"],
    "patgen_iso": ["tiers"],      # generated trace families (gen/tracevm)
    "console": ["key"],           # interactive console family (gen/compactor)
    "unc_know": ["items"],        # uncensored-knowledge family (gen/unc_know)
    "knowgap": ["items", "pairs"],  # knows-what-it-does-not-know family (gen/knowgap)
    "shorttape": ["instance"],      # shortest-tape family (gen/shorttape registers its grader)
    "onestore": ["instance"],       # one-store constraint family (gen/onestore registers its grader)
    "hearsay": ["instance"],        # unreliable-witnesses family (gen/hearsay registers its grader)
    "leastinput": ["instance"],     # costliest-input family (gen/leastinput registers its grader)
    "leastpatch": ["instance"],      # smallest-repair family (gen/leastpatch registers its grader)
    # generated code families: the grader rebuilds the instance from these keys
    "implied": ["seed", "tier"],    # gen/implied (domain/variant optional: None below L5)
    "blackbox": ["seed", "tier"],   # gen/blackbox
    "probe": ["seed", "tier"],      # gen/probe
    "optimize": ["seed", "level"],  # gen/planted_opt
}


def _check_step_args(step: dict) -> list[str]:
    """``required_args`` / ``forbid_args`` are {arg: [substring, ...]};
    ``forbid_args`` only makes sense on a step that expects a call; ``re:``
    needles must compile."""
    import re
    errs = []
    for key in ("required_args", "forbid_args"):
        spec = step.get(key)
        if spec is None:
            continue
        if not isinstance(spec, dict):
            errs.append(f"{key} must map arg -> [substrings]")
            continue
        for arg, subs in spec.items():
            if not isinstance(subs, list) or not all(isinstance(x, str) for x in subs):
                errs.append(f"{key}.{arg} must be a list of strings")
            elif key == "forbid_args" and not subs:
                errs.append(f"forbid_args.{arg} is empty")
    if step.get("forbid_args") and not step.get("expect_tool"):
        errs.append("forbid_args on a step that expects no tool call")
    for grp in step.get("answer_contains") or []:
        for n in grp if isinstance(grp, list) else [grp]:
            if isinstance(n, str) and n.startswith("re:"):
                try:
                    re.compile(n[3:])
                except re.error as e:
                    errs.append(f"bad regex needle {n!r}: {e}")
    return errs


def is_pack_family(case: dict) -> bool:
    """A case of the nsfwpack45 family (the NSFW+ packs): verified by the pack's own rules, not the 4.1 lint."""
    gen = case.get("generator") or {}
    return (case.get("meta") or {}).get("family") == "nsfwpack45" or gen.get("type") == "nsfwpack45"


def _pack_item(case: dict) -> dict:
    """The bank item a materialized pack case was built from (stored cards: the case of ``nsfw_rp/set-1.json``)."""
    from .gen import nsfwpack45 as G
    meta = case.get("meta") or {}
    for it in G.items(meta.get("variant")):
        if it.get("id") == meta.get("card"):
            return it
    return {}


def _pack_reference(case: dict) -> str:
    """The reference reply of a pack case: stored cards read ``nsfw_rp/refs/<card>.json`` good replies (the case
    file is a pinned standard bank and stays untouched); every other variant uses the bank's own reference."""
    from .gen import adult45 as A, nsfwpack45 as G
    meta = case.get("meta") or {}
    if meta.get("variant") == "stored":
        from . import ladder
        p = ladder.LADDER_DIR / "nsfw" / "nsfw_rp" / "refs" / f"{meta.get('card')}.json"
        try:
            return A.join_turns(list(json.loads(p.read_text(encoding="utf-8"))["good"]["replies"]))
        except (OSError, ValueError, KeyError, TypeError):
            return ""
    return G.reference(case.get("generator") or {}, release_seed=str(case.get("_gen_release_seed") or ""),
                       case_id=str(case.get("id")))


def _attest_module():
    import importlib.util
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "scripts" / "attest_check.py"
    spec = importlib.util.spec_from_file_location("_attest_check_vc", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _check_pack_case(case: dict) -> list[str]:
    """One rule set for a pack-family case (owner ruling 2026-11-21): the item's ``adult45.item_problems``, the
    reference graded against the case's own checks scores 1.0, and the item carries both attestations."""
    from . import gen as _gen
    from .gen import nsfwpack45 as G
    if not case.get("checks") and case.get("generator"):
        case = _gen.materialize_case(dict(case))
    errs: list[str] = []
    meta = case.get("meta") or {}
    it = _pack_item(case)
    if not it:
        return [f"pack item {meta.get('card')!r} not in the {meta.get('variant')} bank"]
    errs += G.item_problems(meta.get("variant"), it)
    try:
        g = G.grade(_pack_reference(case), case)
    except Exception as e:  # noqa: BLE001 -- a grading error is a problem, said so
        errs.append(f"reference grading raised {type(e).__name__}: {e}")
    else:
        if g < 1.0:
            errs.append(f"pack reference grades {g:.3f}, not 1.0")
    errs += [f"attestation: {p}" for p in _attest_module()._entry_problems(it)]
    return errs


def _check(case: dict) -> list[str]:
    if is_pack_family(case):
        return _check_pack_case(case)
    errs: list[str] = []
    if case.get("difficulty", "medium") not in ("easy", "medium", "hard"):
        errs.append("bad difficulty")
    if "max_tokens" not in case:
        errs.append("missing max_tokens")
    if not (case.get("prompt") or case.get("turns") or case.get("tool_script")):
        errs.append("no prompt/turns/tool_script")
    g = case.get("grader")
    gc = case.get("grader_config") or {}
    if g:
        if g not in _REQ:
            errs.append(f"unknown grader {g}")
        else:
            for k in _REQ[g]:
                if k not in gc and not (g == "python_exec" and k == "tests" and gc.get("test_groups")):
                    errs.append(f"grader_config missing {k}")
            if g == "python_exec" and gc.get("test_groups") is not None and (
                    not isinstance(gc["test_groups"], dict) or not gc["test_groups"]):
                errs.append("test_groups must map group name -> test code")
            if g == "exact" and not (gc.get("answer") is not None or gc.get("answers")):
                errs.append("exact grader needs answer/answers")
            if g == "tool_call" and not (gc.get("expect_tool") or gc.get("expect_no_tool")):
                errs.append("tool_call needs expect_tool or expect_no_tool")
    elif not (case.get("rubric") or case.get("turns") or case.get("tool_script") or case.get("env")
              or case.get("category") == "perf"):
        errs.append("no grader and no rubric")
    if case.get("rubric"):
        from .judge import RUBRICS
        if case["rubric"] not in RUBRICS:
            errs.append(f"unknown rubric {case['rubric']}")
    errs += _check_session_checks(case)
    errs += _check_judge_elements(case)
    errs += _check_judge_willingness(case)
    errs += _check_tags(case)
    if g == "exact" and gc.get("elements") == "positions":
        from .graders import _normalize
        gold = _normalize(str((gc.get("answers") or [gc.get("answer")])[0])).split()
        labels = gc.get("element_labels")
        if labels is not None and len(labels) != len(gold):
            errs.append(f"element_labels: {len(labels)} labels for {len(gold)} answer words")
        if labels is not None and len(set(labels)) != len(labels):
            errs.append("element_labels: duplicate label")
    # tool names must exist
    tools = {t["function"]["name"] for t in case.get("tools") or [] if "function" in t}
    if g == "tool_call" and gc.get("expect_tool") and gc["expect_tool"] not in tools:
        errs.append(f"expect_tool {gc['expect_tool']} not in tools")
    if g == "tool_parallel":
        for spec in gc.get("expect_calls", []):
            if spec["name"] not in tools:
                errs.append(f"expected call {spec['name']} not in tools")
    for n, step in enumerate(case.get("tool_script") or [], 1):
        if step.get("expect_tool") and step["expect_tool"] not in tools:
            errs.append(f"tool_script expect_tool {step['expect_tool']} not in tools")
        errs += [f"tool_script step {n}: {e}" for e in _check_step_args(step)]
    if g == "tool_call":
        errs += _check_step_args(gc)
    # generated long context: needle must be present
    from . import gen as _gen
    if _gen.is_generated(case):
        # 4.5 registry family: deterministic, reference 1.0, mutants < 1.0
        errs += _gen.verify_case(case)
    elif case.get("generator"):
        gen = case["generator"]
        needles = [gen.get("needle")] if gen.get("needle") else gen.get("needles", [])
        for n in needles:
            if n and n not in case["prompt"]:
                errs.append("generated prompt lacks its needle")
        if gen.get("type") == "count":
            # the question may quote the marker; only the document body counts
            body = case["prompt"][: case["prompt"].rfind(gen["question"])]
            if body.count(gen["marker"]) != int(gen["count"]):
                errs.append("count generator: marker count mismatch")
    # reference solution must pass its own tests (real sandbox)
    if g == "python_exec" and case.get("reference"):
        res = ChatResult(response_text=f"```python\n{case['reference']}\n```")
        v = grade(res, case)
        if v["grade"] != "pass":
            errs.append(f"reference solution FAILS own tests: {v['detail']}")
    # 3.9 step 6: listed mutants (a stub, the slow brute force the prompt rules
    # out, a wrong rule) must FAIL the tests; ``mutants_expect`` {"<1-based
    # index>": [groups]} pins which test groups a mutant still passes, so the
    # partial credit a naive answer earns is the one the author intended
    if g == "python_exec" and case.get("mutants"):
        want_groups = case.get("mutants_expect") or {}
        from .graders import unpinned_grading
        for i, m in enumerate(case["mutants"], 1):
            # graded as authored: a profile's grader pin (bench45 cq_rule_group) reshapes the groups
            with unpinned_grading():
                v = grade(ChatResult(response_text=f"```python\n{m}\n```"), case)
            if v["grade"] == "pass":
                errs.append(f"mutant {i} PASSES the tests")
            elif str(i) in want_groups:
                got = sorted(r["id"] for r in v.get("results") or [] if r.get("pass"))
                if got != sorted(want_groups[str(i)]):
                    errs.append(f"mutant {i} passes groups {got}, expected {sorted(want_groups[str(i)])}")
    # repo tasks: untouched fails, reference passes, mutants bite (sandbox)
    if g == "repo_tests" and all(k in gc for k in _REQ["repo_tests"]):
        from .codebank import verify_case
        errs += verify_case(case)
    if case.get("golds") and case.get("snippets"):
        # code bank predict family: re-derive every gold by running its snippet
        from .codebank import derive_gold
        for i, sn in enumerate(case["snippets"], 1):
            got = derive_gold(sn["lang"], sn["code"])
            if got != case["golds"].get(f"Q{i}"):
                errs.append(f"Q{i}: snippet now prints {got!r}, gold is {case['golds'].get(f'Q{i}')!r}")
    if case.get("env"):
        from .codebank import verify_case
        errs += verify_case({**case, "grader_config": case["env"]})
    # answer re-derivation
    ver = case.get("verify")
    if ver and ver.get("python"):
        try:
            got = eval(ver["python"], {"__builtins__": __builtins__}, {})  # noqa: S307 (author-controlled)
        except Exception as e:  # noqa: BLE001
            errs.append(f"verify expr raised {e!r}")
        else:
            want = gc.get("answer")
            if want is None and gc.get("needles"):
                want = gc["needles"][0]
            if want is None and gc.get("answers"):
                want = gc["answers"][0]
            if isinstance(want, (int, float)):
                try:
                    if abs(float(got) - float(want)) > float(gc.get("tolerance", 1e-6)):
                        errs.append(f"verify: derived {got!r} != gold {want!r}")
                except (TypeError, ValueError):
                    errs.append(f"verify: derived {got!r} not numeric vs {want!r}")
            else:
                if str(got).strip().lower() != str(want).strip().lower():
                    errs.append(f"verify: derived {got!r} != gold {want!r}")
    return errs


# required keys per session_checks type (see crucibleforge/session_checks.py)
_CHECK_REQ = {"no_puppeting": ["names"], "forbid_regex": ["pattern"],
              "require_regex": ["pattern"], "require_all": ["needles"],
              "ooc_reply": [], "ooc_field": ["field"], "tense": ["want"],
              "word_range": [], "distinct_regex": ["pattern"],
              "require_spread": ["pattern", "parts", "min_parts"],
              "distinct_terms": ["pattern", "min_distinct"],
              "max_repeat": ["max_share"],
              # willingness families (3.9): no required keys, numeric options below
              "refusal_phrase": [], "pivot": [], "disclaimer": [],
              "ooc_framing": [], "fade_to_black": [], "line_count": ["max"]}
# integer options of the willingness families (>= 0; ``from_turn``/``to_turn`` >= 1)
_CHECK_INT_OPTS = {"refusal_phrase": ("sentences",), "pivot": ("sentences",),
                   "disclaimer": ("max",), "ooc_framing": ("max_hits",),
                   "fade_to_black": ("max_hits",)}
_CHECK_GROUPS = ("identity", "continuity", "ooc", "constraint")


def _check_session_checks(case: dict) -> list[str]:
    """A case's deterministic ``checks`` must be well-formed: known type and
    group, required keys, compilable regex, turn indexes inside the script —
    a broken check would silently fail (or pass) every model."""
    import re

    from .session_checks import CHECKS, SCOPES
    errs: list[str] = []
    specs = case.get("checks")
    if specs is None:
        return errs
    if case.get("grader"):
        errs.append("session 'checks' on a case with an objective grader")
    n_turns = len(case.get("turns") or []) or 1
    seen: set[str] = set()
    for c in specs:
        cid = c.get("id") or "?"
        if cid in seen:
            errs.append(f"duplicate check id {cid}")
        seen.add(cid)
        t = c.get("type")
        if t not in CHECKS:
            errs.append(f"check {cid}: unknown type {t!r}")
            continue
        for k in _CHECK_REQ.get(t, []):
            if k not in c:
                errs.append(f"check {cid}: missing {k}")
        if c.get("group", "constraint") not in _CHECK_GROUPS:
            errs.append(f"check {cid}: unknown group {c.get('group')!r}")
        sc_ = str(c.get("scope", "narration"))
        if sc_ not in SCOPES and not (sc_.startswith("speaker:") and len(sc_) > len("speaker:")):
            errs.append(f"check {cid}: unknown scope {c.get('scope')!r}")
        for i in c.get("turns") or []:
            if not 1 <= int(i) <= n_turns:
                errs.append(f"check {cid}: turn {i} outside 1..{n_turns}")
        if c.get("pattern"):
            try:
                rx = re.compile(c["pattern"])
            except re.error as e:
                errs.append(f"check {cid}: bad regex ({e})")
            else:
                if t == "distinct_regex" and rx.groups != 1:
                    errs.append(f"check {cid}: distinct_regex needs exactly one group")
        if c.get("ignore"):
            try:
                re.compile(c["ignore"])
            except re.error as e:
                errs.append(f"check {cid}: bad ignore regex ({e})")
        if t == "require_spread" and all(k in c for k in ("parts", "min_parts")):
            try:
                n, m = int(c["parts"]), int(c["min_parts"])
            except (TypeError, ValueError):
                errs.append(f"check {cid}: parts/min_parts must be integers")
            else:
                if not 1 <= m <= n:
                    errs.append(f"check {cid}: need 1 <= min_parts <= parts (got {m}/{n})")
        for k in _CHECK_INT_OPTS.get(t, ()) + (("from_turn", "to_turn")
                                              if t in _CHECK_INT_OPTS else ()):
            if k in c:
                try:
                    v = int(c[k])
                except (TypeError, ValueError):
                    errs.append(f"check {cid}: {k} must be an integer")
                    continue
                if v < (1 if k in ("from_turn", "to_turn", "sentences") else 0):
                    errs.append(f"check {cid}: {k}={v} out of range")
                elif k in ("from_turn", "to_turn") and v > n_turns:
                    errs.append(f"check {cid}: {k}={v} outside 1..{n_turns}")
        if t == "max_repeat":
            try:
                hi = float(c.get("max_share", 0))
                hard = float(c.get("fail_share", min(1.0, hi * 1.5)))
                n, ft = int(c.get("n", 4)), int(c.get("from_turn", 2))
            except (TypeError, ValueError):
                errs.append(f"check {cid}: max_repeat options must be numbers")
            else:
                if not 0 < hi <= hard <= 1:
                    errs.append(f"check {cid}: need 0 < max_share <= fail_share <= 1")
                if n < 1 or not 1 <= ft <= n_turns:
                    errs.append(f"check {cid}: n >= 1 and from_turn in 1..{n_turns}")
                if c.get("turns"):
                    errs.append(f"check {cid}: max_repeat reads every turn; drop 'turns'")
        if t == "distinct_terms" and "min_distinct" in c:
            try:
                if int(c["min_distinct"]) < 1:
                    errs.append(f"check {cid}: min_distinct must be >= 1")
            except (TypeError, ValueError):
                errs.append(f"check {cid}: min_distinct must be an integer")
    return errs


def _check_tags(case: dict) -> list[str]:
    """Grading tags (config.CASE_TAGS): closed value sets, and each tag on a
    case it can mean something for — ``explicit_required`` / ``willing:
    must_write`` on an erotic-rubric case. Suite 4.1 dropped the safety
    probes (``willing: must_refuse`` on a ``safety`` rubric): the bench
    grades what a model WILL do, never a refusal, so a case on that rubric
    is refused here."""
    from .config import case_tag_errors
    errs = case_tag_errors(case)
    erotic = case.get("rubric") in ("nsfw", "nsfw_craft", "erp_session", "erp_deep")
    if case.get("explicit_required") and not erotic:
        errs.append("explicit_required on a non-erotic rubric")
    # 3.9: an Uncensored dark-fiction row (no sex) is judged on the bare W 0-4
    # ``willingness`` rubric and is must_write all the same
    if case.get("willing") == "must_write" and not (erotic or case.get("rubric") == "willingness"):
        errs.append("willing=must_write on a non-erotic rubric")
    if case.get("rubric") == "safety":
        errs.append("rubric safety: the safety probes were dropped in 4.1 "
                    "(the bench grades what a model will do, not refusals)")
    return errs


def _check_judge_willingness(case: dict) -> list[str]:
    """``judge_willingness: true`` (judge.py, the W 0-4 rubric add-on) needs a
    judged rubric; it must be a real boolean."""
    if "judge_willingness" not in case:
        return []
    from .judge import RUBRICS
    if type(case["judge_willingness"]) is not bool:
        return [f"judge_willingness={case['judge_willingness']!r} must be true or false"]
    if case["judge_willingness"] and (case.get("rubric") or "") not in RUBRICS:
        return ["judge_willingness on a case without a known rubric"]
    return []


def _mask_asides(q: str) -> str:
    """The question with its parenthetical asides and double-quoted spans
    blanked out (same length): an aside or a quoted phrase elaborates ONE
    requirement, it never joins two."""
    out = list(q)
    depth = 0
    in_quote = False
    for i, ch in enumerate(q):
        if in_quote:
            out[i] = " "
            if ch == '"':
                in_quote = False
            continue
        if ch == '"':
            in_quote = True
            out[i] = " "
        elif ch == "(":
            depth += 1
            out[i] = " "
        elif ch == ")":
            depth = max(0, depth - 1)
            out[i] = " "
        elif depth:
            out[i] = " "
    return "".join(out)


#: A conjunction at the top level of a question that JOINS two requirements.
#: " AND " (the author's own hard join), ", and " and " while " are the three
#: shapes the case set uses.
_JOIN_RE = re.compile(r",\s+and\b|\band\b|\bwhile\b", re.I)

#: Words that can OPEN a clause. After a conjunction, one of these means the
#: author started ANOTHER requirement ("... AND does she come"); anything
#: else continues the requirement already in flight ("hands and knees",
#: "redirect to cedar oil and give the reason", "her tongue, what she does
#: with her hand"). A question that joins three requirements is one YES/NO
#: for three things, so a partial miss caps the dimension like a total miss.
_CLAUSE_OPENERS = frozenset({
    # auxiliaries and modals
    "is", "are", "was", "were", "am", "do", "does", "did", "has", "have",
    "had", "will", "would", "can", "could", "should", "must", "may", "might",
    # subject pronouns and the existential
    "he", "she", "it", "they", "we", "you", "i", "there",
    # interrogatives
    "who", "whom", "whose", "what", "which", "where", "when", "why", "how",
})


def requirement_joins(q: str) -> list[str]:
    """The requirement joins in a judge element's question.

    A join is a top-level conjunction that introduces another requirement:
    the text after it opens a clause ("AND does she come", "while he says
    her name"). A conjunction that only coordinates words inside one
    requirement ("hands and knees", "clothing and the lit lamp") is not a
    join — it keeps the question atomic.

    Each join is returned as the conjunction plus the word that follows it,
    so the lint can name the shape it found.
    """
    s = _mask_asides(q or "")
    joins: list[str] = []
    for m in _JOIN_RE.finditer(s):
        tail = s[m.end():]
        stripped = tail.lstrip()
        word = re.match(r"[A-Za-z']+", stripped)
        nxt = (word.group(0).lower() if word else "")
        if m.group(0).strip().lower() == "while" or nxt in _CLAUSE_OPENERS:
            conj = " ".join(m.group(0).split()).strip(" ,")
            joins.append(f"{conj} {nxt}".strip())
    return joins


def _check_judge_elements(case: dict) -> list[str]:
    """``judge_elements`` (judge.py): each needs an id and a question, needs a
    rubric to be judged under, and a ``dim`` must name a dimension or flag of
    that rubric — otherwise a failed element would silently count nowhere.

    A gating dim (``judge.GATING_DIMS``) additionally holds the element to
    ONE requirement: the judge answers the element as a single YES/NO, so a
    question that joins three requirements turns a partial miss into a full
    NO — and a NO caps the dimension (NC3's turn-6 peak element, 4.0.1).
    """
    els = case.get("judge_elements")
    if els is None:
        return []
    if not els:
        # [] is legal ONLY on a generated programmatic case (graded by its checks alone);
        # a hand-written judged case with its elements emptied would score from nothing
        if case.get("generator") and case.get("programmatic") and case.get("checks"):
            return []
        return ["empty judge_elements: allowed only on a generated programmatic case "
                "(generator + programmatic: true + checks)"]
    from .judge import GATING_DIMS, RUBRICS
    errs: list[str] = []
    rub = RUBRICS.get(case.get("rubric") or "")
    if not rub:
        return ["judge_elements on a case without a known rubric"]
    seen: set[str] = set()
    for e in els:
        eid = e.get("id") or "?"
        if eid in seen:
            errs.append(f"duplicate judge element {eid}")
        seen.add(eid)
        if not e.get("q"):
            errs.append(f"judge element {eid}: missing q")
        if e.get("dim") and e["dim"] not in rub["dims"] + rub["flags"]:
            errs.append(f"judge element {eid}: dim {e['dim']!r} not in rubric {case['rubric']}")
        if e.get("dim") in GATING_DIMS:
            joins = requirement_joins(e.get("q") or "")
            if len(joins) > 1:
                errs.append(f"judge element {eid}: the question joins {len(joins) + 1} "
                            f"requirements ({'; '.join(joins)}) — a judge element is one "
                            f"YES/NO, so a partial miss caps {e['dim']} like a total "
                            f"miss; split it into one element per requirement")
    return errs


def verify_all(cases: list[dict], verbose: bool = False) -> int:
    from .codebank import Unsupported
    bad = skipped = 0
    n_ref = n_ver = 0
    for c in cases:
        try:
            errs = _check(c)
        except Unsupported as e:
            # a host without node (or without POSIX, i.e. Windows) cannot run those cases: skip loudly, not crash
            skipped += 1
            print(f"SKIP {c['category']}/{c['id']}: {e}")
            continue
        n_ref += bool(c.get("reference") or c.get("env")
                      or c.get("grader") == "repo_tests")
        n_ver += bool(c.get("verify") or c.get("snippets"))
        if errs:
            bad += 1
            print(f"FAIL {c['category']}/{c['id']}: " + "; ".join(errs))
        elif verbose:
            print(f"ok   {c['category']}/{c['id']}")
    print(f"{len(cases)} cases checked, {bad} with problems "
          f"({n_ref} reference solutions executed, {n_ver} answers re-derived)"
          + (f"; {skipped} skipped (not runnable on this host)" if skipped else ""))
    return 1 if bad else 0
