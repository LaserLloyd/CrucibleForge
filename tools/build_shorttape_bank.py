"""Build items of crucibleforge/gen/_shorttape_bank.json for the staged "Shortest tape" pack, with their proven
minimum lengths, and the private file with one witness tape per job.

    python tools/build_shorttape_bank.py [--release-seed 4.5.0] [--only CASE_ID ...] [--work DIR] [--check | --prove]

The engine does not search. This tool deals the cases named in the set file (cases/ladder/work/c1_implied/set-3.json:
three, one per machine at level 4) with the generator's own draw and ``tools/shorttape/tapesearch.c``: every tape, shortest first, to the longest wanted length.
Needs gcc. One search at a time, about 1.3 GB and up to some 20 s per draw at the hardest level, and a level may need
many draws: run it where that is fine, and under ``nice``. The bank holds twelve items for release seed 4.5.0: the
other nine (levels 1 to 3) are not named by the set, so dealing, ``--check`` and ``--prove`` pass over them; they stay
in the file as they are. Items already stored with the current spec are kept
(``--check`` deals them again and fails if the stored item differs). Every item is written with its digest.
``--stamp --prove`` only adds missing digests to the stored bank, and only to items whose minima and witnesses
that same run proves by search (``--only`` picks them); ``--stamp`` alone never adds one.

The witnesses are not in the repository: dealing, ``--check`` and ``--prove`` need ``$CRUCIBLEFORGE_PACK_WITNESSES``, the
folder of ``shorttape.json`` (dealing writes it), and refuse without it. A digest covers the public item only.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from crucibleforge.gen import GeneratorError, _witness, instance_seed, shorttape as st  # noqa: E402

SOURCE = Path(__file__).resolve().parent / "shorttape" / "tapesearch.c"
SET = ROOT / "cases" / "ladder" / "work" / "c1_implied" / "set-3.json"
#: states the search may keep; a search that hits it is not complete and the draw is thrown away
CAP = 40_000_000


def ops_header(scene: str) -> str:
    """The machine as C: ``apply`` runs one instruction on the 16 inputs at once, START and OUT."""
    sc = st.SCENES[scene]
    body = ["static inline S apply(int op,S s){ S r={0,0,0}; switch(op){"]
    put = ("r.a|=(uint64_t)B<<i; r.b|=(uint64_t)C<<i; r.c|=(uint64_t)A<<i;" if sc["wheel"]
           else "r.a|=(uint64_t)A<<i; r.b|=(uint64_t)B<<i; r.c|=(uint64_t)C<<i;")
    for k, (_, _, _, c) in enumerate(sc["lib"]):
        body.append(f"case {k}: for(int i=60;i>=0;i-=4){{int A=(s.a>>i)&15,B=(s.b>>i)&15,C=(s.c>>i)&15; {c}; {put}}} break;")
    start = [sc["start"](x, y if y is not None else 0) for x, y in sc["dom"]]

    def word(i):
        return "0x" + "".join("%x" % s[i] for s in start) + "ULL"

    body += ["} return r; }", f"#define START {{{word(0)},{word(1)},{word(2)}}}", f"#define OUT(v) ((v).{sc['out'].lower()})"]
    return "\n".join(body)


class Searcher:
    """``search(scene, ops, targets, need)`` for the generator's draw, one compiled program per machine."""

    def __init__(self, work: Path):
        self.work = work
        self.exe: dict[str, Path] = {}

    def build(self, scene: str) -> Path:
        if scene not in self.exe:
            d = self.work / scene
            d.mkdir(parents=True, exist_ok=True)
            (d / "ops.h").write_text(ops_header(scene), encoding="utf-8")
            exe = d / "search"
            subprocess.run(["gcc", "-O3", "-march=native", "-o", str(exe), str(SOURCE), "-I", str(d)], check=True)
            self.exe[scene] = exe
        return self.exe[scene]

    def __call__(self, scene, ops, targets, need):
        head = f"{len(ops)} {' '.join(map(str, ops))}\n{need - 1} {CAP} {len(targets)}\n"
        inp = head + "\n".join("".join("%x" % v for v in t) for t in targets)
        out = subprocess.run([str(self.build(scene))], input=inp, capture_output=True, text=True, check=True).stdout.split("\n")
        rows = [[int(x) for x in line.split()] for line in out[1:1 + len(targets)]]
        return int(out[0].split()[1]), [(r[0], [ops[j] for j in r[1:]]) for r in rows]


def cases() -> list[dict]:
    return json.loads(SET.read_text(encoding="utf-8"))["cases"]


def item(case: dict, release_seed: str, search) -> tuple[str, dict]:
    """(instance seed, stored item) of one case; every witness is graded before it is returned."""
    g = case["generator"]
    seed = instance_seed(st.FAMILY, release_seed, case["id"], g["level"], g.get("key"))
    scene, rung = g["variant"], st.LEVELS[g["level"]]["rung"]
    got = st.deal(seed, scene, rung, search)
    if st.grade_instance(got, st.witness_text(got))[0] != 1.0:
        raise SystemExit(f"{case['id']}: a witness does not score 1.00")
    stored = {"case_id": case["id"], "release_seed": release_seed, "spec": st.spec_digest(scene, rung), **got}
    return seed, {**stored, "sha256": st.item_digest(split(stored)[0])}


def prove(stored: dict, search) -> list[str]:
    """Search one stored item's five targets afresh (no draw): the problems found, [] when the stored minima and
    witness tapes are what the exhaustive search returns."""
    scene = stored["scene"]
    names = st.names_of(scene)
    ops = sorted(names.index(o) for o in stored["ops"])
    jobs = stored["jobs"]
    need = max(j["min"] for j in jobs)
    done, found = search(scene, ops, [tuple(j["table"]) for j in jobs], need)
    bad = [] if done >= need else [f"search complete only to depth {done}, wanted {need}"]
    for i, (j, (depth, witness)) in enumerate(zip(jobs, found), 1):
        if depth != j["min"]:
            bad.append(f"job {i}: stored minimum {j['min']}, searched {depth}")
        elif [names[k] for k in witness] != j["witness"]:
            bad.append(f"job {i}: the stored witness is not the search's")
    return bad


def split(whole: dict) -> tuple[dict, dict]:
    """(what the bank stores, what the private file stores)."""
    return _witness.split(whole, st.PUBLIC, st.PUBLIC_JOB)


def write(path: Path, items: dict) -> None:
    """Write the public bank; a field that is not public is an error, never written."""
    extra = {k for v in items.values() for k in v if k not in st.PUBLIC and k != "jobs"}
    extra |= {k for v in items.values() for j in v["jobs"] for k in j if k not in st.PUBLIC_JOB}
    if extra:
        raise GeneratorError(f"shorttape: not public, nothing written: {', '.join(sorted(extra))}")
    lines = [f" {json.dumps(k)}: {json.dumps(items[k], sort_keys=True, separators=(',', ':'))}"
             for k in sorted(items, key=lambda k: (items[k]["release_seed"], items[k]["case_id"]))]
    path.write_text('{"items": {\n' + ",\n".join(lines) + "\n}}\n", encoding="utf-8")


def stamp_digests(path: Path, search=None, only=None) -> int:
    """Give stored items that have none their digest (``only``: just these case ids). An item gets one only when
    ``search`` proves it now; without a search, or if any of them fails, nothing is written. An item whose digest
    is wrong is never re-stamped: nothing is written."""
    items = st.read_bank(path)["items"]
    edited = [v["case_id"] for v in items.values() if "sha256" in v and v["sha256"] != st.item_digest(v)]
    if edited:
        print("edited since stamped, nothing written:", " ".join(edited))
        return 1
    bare = {k: v for k, v in items.items() if "sha256" not in v and (not only or v["case_id"] in only)}
    if bare and search is None:
        print("unstamped, nothing written:", " ".join(v["case_id"] for v in bare.values()),
              "(add --prove: a digest is given only to an item proved in the same run)")
        return 1
    for k, v in bare.items():
        probs = prove(_witness.whole(st.FAMILY, k, v), search)
        print(v["case_id"], "; ".join(probs) or "proven", flush=True)
        if probs:
            print("not proven, nothing written")
            return 1
    for v in bare.values():
        v["sha256"] = st.item_digest(v)
    write(path, items)
    return 0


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
                    help="search each stored item's five targets once and compare the minima and witnesses; writes nothing")
    ap.add_argument("--stamp", action="store_true",
                    help="with --prove: add missing item digests, only to items proved in this run")
    a = ap.parse_args(argv)
    if a.stamp:
        with tempfile.TemporaryDirectory() as tmp:
            search = Searcher(Path(a.work or tmp)) if a.prove else None
            return stamp_digests(st.BANK, search, a.only)
    items = st.read_bank()["items"]
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        search = Searcher(Path(a.work or tmp))
        for c in cases():
            if a.only and c["id"] not in a.only:
                continue
            g = c["generator"]
            seed = instance_seed(st.FAMILY, a.release_seed, c["id"], g["level"], g.get("key"))
            old = items.get(seed)
            if a.prove:
                probs = ["not stored"] if old is None else prove(_witness.whole(st.FAMILY, seed, old), search)
                bad += bool(probs)
                print(c["id"], "; ".join(probs) or "proven", flush=True)
                continue
            fresh = (old is not None and old["spec"] == st.spec_digest(g["variant"], st.LEVELS[g["level"]]["rung"])
                     and old.get("sha256") == st.item_digest(old))
            if fresh and not a.check:
                continue
            _witness.path(st.FAMILY)      # refuse before the search, not after it
            _, new = item(c, a.release_seed, search)
            if a.check:
                same = old is not None and json.loads(json.dumps(new)) == _witness.whole(st.FAMILY, seed, old)
                bad += not same
                print(c["id"], "same" if same else "DIFFERS", flush=True)
                continue
            public, private = split(new)
            _witness.write(st.FAMILY, {**_witness.read(st.FAMILY), seed: private})
            items[seed] = public
            write(st.BANK, items)
            print(c["id"], "draw", new["draw"], "searched to", new["exhaustive_to"],
                  "minima", [j["min"] for j in new["jobs"]], flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
