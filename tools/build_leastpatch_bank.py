"""Build items of crucibleforge/gen/_leastpatch_bank.json for the staged "The smallest repair" pack, with the proven
smallest number of patches, and the private file with one witness tape per job.

    python tools/build_leastpatch_bank.py [--release-seed 4.5.0] [--only CASE_ID ...] [--work DIR] [--check | --prove]

The engine does not search. This tool deals the cases named in the set file (cases/ladder/work/c3_fix/set-4.json:
three, one per machine at 5 patches) with the generator's own draw and the three programs in tools/leastpatch/:
``editsearch.c`` (every patch set, level by level), ``scratchsearch.c`` (the shortest program from nothing) and
``nearshort.c``. Needs gcc. One search at a time, under 1 GB; a 4-patch item takes about a CPU-minute, a 5-patch item
from a few CPU-minutes to more than half an hour: run it where that is fine, and under ``nice``. Items already stored
with the current spec are kept (``--check`` deals them again and fails if the stored item differs). Every item is
written with its digest. ``--only`` takes the set's case ids and the bank's others (the 4-patch spares); an
unknown id is an error. ``--prove`` checks each stored item whole (jobs, formulas, tables, tapes, witness) and
searches each job afresh: nothing with fewer patches does it. ``--stamp --prove`` only adds missing digests to the stored bank, and only to items that same
run proves (``--only`` picks them); ``--stamp`` alone never adds one.

The witnesses are not in the repository: dealing, ``--check`` and ``--prove`` need ``$CRUCIBLEFORGE_PACK_WITNESSES``, the
folder of ``leastpatch.json`` (dealing writes it), and refuse without it. A digest covers the public item only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from crucibleforge.gen import GeneratorError, _witness, instance_seed, leastpatch as lp  # noqa: E402

SOURCES = Path(__file__).resolve().parent / "leastpatch"
SET = ROOT / "cases" / "ladder" / "work" / "c3_fix" / "set-4.json"
#: the shortest-program search stores states to this depth (and looks one further), and at most this many
DEPTH, CAP = 7, 20_000_000


def ops_header(scene: str) -> str:
    """The machine as C: its tables, ``apply`` (one instruction on the 16 inputs at once), START and OUT."""
    T = lp.tables(scene)
    st = lp.starts(scene)

    def word(shift):
        return "0x" + "".join("%x" % (s >> shift & 15) for s in st) + "ULL"

    rows = ",".join("{" + ",".join(map(str, t)) + "}" for t in T)
    return (f"static const uint16_t T[{len(T)}][4096]={{{rows}}};\n"
            "static inline S apply(int op,S s){S r={0,0,0};for(int i=60;i>=0;i-=4){"
            "int v=T[op][((s.a>>i)&15)|((s.b>>i)&15)<<4|((s.c>>i)&15)<<8];"
            "r.a|=(uint64_t)(v&15)<<i;r.b|=(uint64_t)(v>>4&15)<<i;r.c|=(uint64_t)(v>>8)<<i;}return r;}\n"
            f"#define START {{{word(0)},{word(4)},{word(8)}}}\n#define OUT(v) ((v).a)\n")


class Searcher:
    """The three searches the generator's draw asks for, compiled into ``work`` on first use."""

    def __init__(self, work: Path):
        self.work = work
        self.exe: dict[str, Path] = {}

    def build(self, name: str, scene: str | None = None) -> Path:
        key = f"{name}-{scene}" if scene else name
        if key not in self.exe:
            d = self.work / key
            d.mkdir(parents=True, exist_ok=True)
            cmd = ["gcc", "-O3", "-march=native", "-o", str(d / "search"), str(SOURCES / f"{name}.c")]
            if scene:
                (d / "ops.h").write_text(ops_header(scene), encoding="utf-8")
                cmd += ["-I", str(d)]
            subprocess.run(cmd, check=True)
            self.exe[key] = d / "search"
        return self.exe[key]

    @staticmethod
    def _run(exe: Path, inp: str) -> list[str]:
        return subprocess.run([str(exe)], input=inp, capture_output=True, text=True, check=True).stdout.split("\n")

    def scratch(self, scene, ops, targets):
        head = f"{len(ops)} {' '.join(map(str, ops))}\n{DEPTH} {CAP} {len(targets)}\n"
        inp = head + "\n".join("".join("%x" % v for v in t) for t in targets)
        out = self._run(self.build("scratchsearch", scene), inp)
        rows = [[int(x) for x in line.split()] for line in out[1:1 + len(targets)]]
        return int(out[0].split()[1]), [(r[0], [ops[j] for j in r[1:]]) for r in rows]

    def _head(self, scene, ops, tape, start=None):
        T = lp.tables(scene)
        ix = {o: i for i, o in enumerate(ops)}
        return (f"{len(ops)}\n" + "\n".join(" ".join(map(str, T[o])) for o in ops),
                " ".join(map(str, lp.starts(scene) if start is None else start)),
                f"{len(tape)} " + " ".join(str(ix[k]) for k in tape))

    def edits(self, scene, ops, tape, K, targets, start=None):
        tabs, st, given = self._head(scene, ops, tape, start)
        inp = (f"{tabs}\n0 {st}\n{given}\n0 0 {K} {len(targets)}\n"
               + "\n".join(" ".join(map(str, t)) for t in targets))
        rows = [[int(x) for x in line.split()] for line in self._run(self.build("editsearch"), inp)[:len(targets)]]
        return [(v[0], v[1], v[2], v[3], [ops[j] for j in v[4:]]) for v in rows]

    def near_short(self, scene, ops, tape, table, L):
        tabs, st, given = self._head(scene, ops, tape)
        inp = f"{tabs}\n{st}\n{given}\n{L}\n" + " ".join(map(str, table))
        return int(self._run(self.build("nearshort"), inp)[0])


def cases() -> list[dict]:
    """The cases of the set file."""
    return json.loads(SET.read_text(encoding="utf-8"))["cases"]


def known_cases() -> dict:
    """{case id: case} of every case this tool can be asked for: the set's, then the bank's others (the spares)."""
    found = {c["id"]: c for c in cases()}
    for v in lp.read_bank()["items"].values():
        m = re.fullmatch(r"PK-C3-LEASTPATCH-([A-Z]+)-(\d+)", str(v.get("case_id")))
        if m and m[1].lower() in lp.SCENES and int(m[2]) in lp.LEVELS:
            found.setdefault(m[0], {"id": m[0], "category": "coding",
                                    "generator": {"type": lp.FAMILY, "variant": m[1].lower(), "level": int(m[2])}})
    return found


def _problems(stored: dict, search) -> list[str]:
    scene = stored["scene"]
    level = {v["rung"]: k for k, v in lp.LEVELS.items()}[stored["rung"]]
    names = lp.names_of(scene)
    offered = stored["ops"]
    forms = {text: (family, list(table)) for family, text, table in lp.FORM}
    bad = []
    if (stored["case_id"], stored["id"]) != (f"PK-C3-LEASTPATCH-{scene.upper()}-{level}", f"{scene}-{stored['rung']}-0"):
        bad.append("the item's names do not match its scene and level")
    if stored["spec"] != lp.spec_digest(scene, level):
        bad.append("the item was stored under another spec")
    if len(offered) != lp.SCENES[scene]["nops"] or len(set(offered)) != len(offered) or set(offered) - set(names):
        bad.append("the offered instructions are not this machine's")
    if len(stored["jobs"]) != lp.JOBS:
        bad.append(f"{len(stored['jobs'])} jobs, wanted {lp.JOBS}")
    if len({j["formula"] for j in stored["jobs"]}) != len(stored["jobs"]):
        bad.append("a formula is asked twice")
    for i, j in enumerate(stored["jobs"], 1):
        def say(what, i=i):
            bad.append(f"job {i}: {what}")

        if any(o not in offered or o not in names for o in j["tape"] + j["witness"] + j["scratch"]):
            say("an instruction the item does not offer")
            continue
        tape, witness, scratch = ([names.index(o) for o in j[k]] for k in ("tape", "witness", "scratch"))
        now = list(lp.play(scene, tape))
        if forms.get(j["formula"]) != (j["family"], j["table"]) or j["family"] in lp.AFFINE:
            say("the formula, its family and the wanted table do not belong together")
        if j["old"] not in forms or forms[j["old"]][1] != now:
            say("the given tape does not do the old job")
        if j["now"] != now:
            say("the printed present table is not the given tape's")
        if j["table"] == now:
            say("the given tape already does the new job")
        if not lp.LEVELS[level]["given_min"] <= len(tape) <= lp.LEVELS[level]["given_max"]:
            say("the given tape's length is outside the level's range")
        if j["min"] != level:
            say(f"stored minimum {j['min']} in a {level}-patch item")
        if list(lp.play(scene, witness)) != j["table"]:
            say("the stored witness does not do the job")
        if lp.patches(j["tape"], j["witness"]) != j["min"]:
            say(f"the stored witness is not {j['min']} patches")
        if (list(lp.play(scene, scratch)) != j["table"] or len(scratch) != j["scratch_len"]
                or lp.patches(j["tape"], j["scratch"]) <= j["min"]):
            say("the stored from-nothing tape is not a right tape with more patches")
        # the exhaustive part: nothing below the stored minimum (never deeper than the level, which is minutes)
        ops = sorted(names.index(o) for o in offered)
        below = search.edits(scene, ops, tape, min(j["min"], level + 1) - 1, [j["table"]])[0][0]
        if below >= 0:
            say(f"stored minimum {j['min']}, searched {below}")
    return bad


def prove(stored: dict, search) -> list[str]:
    """Check one stored item whole, and search its jobs afresh (no draw): the problems found, [] when the item is
    consistent with the generator, every witness does its job with exactly the stored number of patches and no job
    can be done with fewer."""
    try:
        return _problems(stored, search)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
        return [f"malformed item: {type(e).__name__}: {e}"]


def item(case: dict, release_seed: str, search, log=None) -> tuple[str, dict]:
    """(instance seed, stored item) of one case; it is proved and its witnesses graded before it is returned."""
    g = case["generator"]
    seed = instance_seed(lp.FAMILY, release_seed, case["id"], g["level"], g.get("key"))
    scene, level = g["variant"], g["level"]
    got = lp.deal(seed, scene, level, search, log=log)
    if lp.grade_instance(got, lp.witness_text(got))[0] != 1.0:
        raise SystemExit(f"{case['id']}: a witness does not score 1.00")
    stored = {"case_id": case["id"], "release_seed": release_seed, "spec": lp.spec_digest(scene, level), **got}
    probs = prove(stored, search)
    if probs:
        raise SystemExit(f"{case['id']}: not proven: {'; '.join(probs)}")
    return seed, {**stored, "sha256": lp.item_digest(split(stored)[0])}


def split(whole: dict) -> tuple[dict, dict]:
    """(what the bank stores, what the private file stores)."""
    return _witness.split(whole, lp.PUBLIC, lp.PUBLIC_JOB)


def write(path: Path, items: dict) -> None:
    """Write the public bank; a field that is not public is an error, never written."""
    extra = {k for v in items.values() for k in v if k not in lp.PUBLIC and k != "jobs"}
    extra |= {k for v in items.values() for j in v["jobs"] for k in j if k not in lp.PUBLIC_JOB}
    if extra:
        raise GeneratorError(f"leastpatch: not public, nothing written: {', '.join(sorted(extra))}")
    lines = [f" {json.dumps(k)}: {json.dumps(items[k], sort_keys=True, separators=(',', ':'))}"
             for k in sorted(items, key=lambda k: (items[k]["release_seed"], items[k]["case_id"]))]
    path.write_text('{"items": {\n' + ",\n".join(lines) + "\n}}\n", encoding="utf-8")


def stamp_digests(path: Path, search=None, only=None) -> int:
    """Give stored items that have none their digest (``only``: just these case ids). An item gets one only when
    ``search`` proves it now; without a search, or if any of them fails, nothing is written. An item whose digest
    is wrong is never re-stamped: nothing is written."""
    items = lp.read_bank(path)["items"]
    edited = [v["case_id"] for v in items.values() if "sha256" in v and v["sha256"] != lp.item_digest(v)]
    if edited:
        print("edited since stamped, nothing written:", " ".join(edited))
        return 1
    bare = {k: v for k, v in items.items() if "sha256" not in v and (not only or v["case_id"] in only)}
    if bare and search is None:
        print("unstamped, nothing written:", " ".join(v["case_id"] for v in bare.values()),
              "(add --prove: a digest is given only to an item proved in the same run)")
        return 1
    for k, v in bare.items():
        probs = prove(_witness.whole(lp.FAMILY, k, v), search)
        print(v["case_id"], "; ".join(probs) or "proven", flush=True)
        if probs:
            print("not proven, nothing written")
            return 1
    for v in bare.values():
        v["sha256"] = lp.item_digest(v)
    write(path, items)
    return 0


def _cpu() -> float:
    import resource
    return sum(r.ru_utime + r.ru_stime for r in map(resource.getrusage, (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)))


def main(argv=None) -> int:
    try:
        return _main(argv)
    except GeneratorError as e:      # among others: no private folder named
        print(e)
        return 1


def _main(argv) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--release-seed", default="4.5.0")
    ap.add_argument("--only", nargs="+", metavar="CASE_ID")
    ap.add_argument("--work", help="where the search programs are built (default: a temporary directory)")
    ap.add_argument("--check", action="store_true", help="deal again and compare with the stored items; writes nothing")
    ap.add_argument("--prove", action="store_true",
                    help="search each stored job once: nothing with fewer patches, the witness does it; writes nothing")
    ap.add_argument("--stamp", action="store_true",
                    help="with --prove: add missing item digests, only to items proved in this run")
    a = ap.parse_args(argv)
    known = known_cases()
    unknown = [i for i in a.only or () if i not in known]
    if unknown:
        print("unknown case id(s), nothing done:", " ".join(unknown))
        return 1
    wanted = [known[i] for i in a.only] if a.only else cases()
    if a.stamp:
        with tempfile.TemporaryDirectory() as tmp:
            search = Searcher(Path(a.work or tmp)) if a.prove else None
            return stamp_digests(lp.BANK, search, a.only)
    items = lp.read_bank()["items"]
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        search = Searcher(Path(a.work or tmp))
        for c in wanted:
            g = c["generator"]
            seed = instance_seed(lp.FAMILY, a.release_seed, c["id"], g["level"], g.get("key"))
            old = items.get(seed)
            if a.prove:
                probs = ["not stored"] if old is None else prove(_witness.whole(lp.FAMILY, seed, old), search)
                bad += bool(probs)
                print(c["id"], "; ".join(probs) or "proven", flush=True)
                continue
            fresh = (old is not None and old["spec"] == lp.spec_digest(g["variant"], g["level"])
                     and old.get("sha256") == lp.item_digest(old))
            if fresh and not a.check:
                continue
            _witness.path(lp.FAMILY)      # refuse before the search, not after it
            t0, c0 = time.time(), _cpu()
            _, new = item(c, a.release_seed, search, log=lambda s: print(s, flush=True))
            spent = f"wall {time.time() - t0:.0f}s cpu {_cpu() - c0:.0f}s"
            if a.check:
                same = old is not None and json.loads(json.dumps(new)) == _witness.whole(lp.FAMILY, seed, old)
                bad += not same
                print(c["id"], "same" if same else "DIFFERS", spent, flush=True)
                continue
            public, private = split(new)
            _witness.write(lp.FAMILY, {**_witness.read(lp.FAMILY), seed: private})
            items[seed] = public
            write(lp.BANK, items)
            print(c["id"], "draw", new["draw"], "minima", [j["min"] for j in new["jobs"]], spent, flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
