#!/usr/bin/env python3
"""Independent key check for TOOLPROBE tp-6 (S5 of the pack plan).

For every instance it plays the generator's witness calls through a console session like any reply, then reads only
the task text and the console's RESULT lines. From those it enumerates the printed hypothesis class with its own
code (no generator helper for page maps, valves, the meter, the wheels or the keys), requires every surviving
hypothesis to give the same key, and compares that key with the generator's:

* N11X (level 1, Part A): 24 layout profiles x the printed counter offset -> the input order;
* N18X (level 2, Part A): every 4-wheel configuration (true phases) under the offset the clock answer gives,
  checked against every notice (the wheels run before day 1, stamps as printed) -> the three relief lists;
* N04X (level 3, Part A): every increase set consistent with the readings x the printed meter offset -> the funding
  and the van;
* N13B (Part B of every level): per valve model every (offset, gain, dead band) consistent with the gauges, the
  offset shared by every model -> the needed amounts and the walk's selection.

usage: python scripts/toolprobe_keycheck_tp6.py N LEVELS [--prefix P] [--plant]
  N        instances per level (public strings <prefix>-<level>-<i>, never pack seeds)
  LEVELS   comma-separated levels, e.g. 1,2,3
  --plant  plant one error in each generator key; the run passes only when every planted error is caught
Exit 0 when every instance agrees (or, with --plant, when every planted error is caught).
"""
from __future__ import annotations

import json
import re
import sys
from itertools import combinations, product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from crucibleforge.gen import toolprobe as tp  # noqa: E402


class Disagree(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Disagree(msg)


def key_of(prefix: str, level: int, i: int) -> str:
    seed = f"{prefix}-{level}-{i}"
    gen = {"type": tp.FAMILY, "level": level, "key": tp._instance_key(seed, tp.FAMILY, None, "ladder", level, 1)}
    return tp._key(gen, f"TOOLPROBE-r{level}-1", seed)


def parts(prompt: str):
    a = prompt.index("\nPart A: ")
    b = prompt.index("\n\nPart B: ")
    c = prompt.index("\n\nConsole\n")
    return prompt[a:b], prompt[b:c]


def play(key: str, calls: list) -> list:
    """Run the calls (one reply per 20) through a fresh session. -> [(call args, parsed RESULT)]."""
    s = tp.new_session(key)
    lines = [f"CALL {tool} {json.dumps(args)}" for tool, args in calls]
    out = "\n".join(s.step_reply("\n".join(lines[j:j + 20])) for j in range(0, len(lines), 20))
    res = [json.loads(m) for m in re.findall(r"^RESULT \d+ \w+: (\{.*\})$", out, re.M)]
    need(len(res) == len(calls), "missing results")
    need(all("error" not in r for r in res), "a witness call was refused")
    return list(zip([a for _, a in calls], res))


def crange(text: str, pat: str) -> range:
    m = re.search(pat + r"c is a whole number from (-?\d+) to (-?\d+)", text)
    return range(int(m.group(1)), int(m.group(2)) + 1)


def limit(text: str, tool: str) -> int:
    return int(re.search(rf"^- {tool} .*Limit: (\d+) calls", text, re.M).group(1))


# ------------------------------------------------------------------------------------------------ N11X Tern Press
def n11_maps(text):
    pair_line = re.search(r"- Pairing, one of: (.*)\. The pairs", text).group(1)
    pairings = [[tuple(map(int, x)) for x in re.findall(r"\((\d),(\d)\)", chunk)] for chunk in pair_line.split("; ")]
    stacks = [[int(x) for x in re.findall(r"\d", grp)] for grp in (
        re.search(r"forward \(pairs ([\d, ]+) become", text).group(1),
        re.search(r"reverse \(pairs ([\d, ]+)\)", text).group(1),
        re.search(r"inside-out \(pairs ([\d, ]+)\)", text).group(1))]
    need(len(pairings) == 4 and all(len(p) == 4 for p in pairings), "pairings not read")
    out = []
    for pr, front, st in product(pairings, (0, 1), stacks):
        m = {}
        for sheet, pairno in enumerate(st, 1):
            a, b = pr[pairno - 1]
            f, bk = (a, b) if front == 0 else (b, a)
            m[f], m[bk] = (sheet, "F"), (sheet, "B")
        out.append(m)
    return out


def check_n11x(key, text, sc, plant):
    calls = [("preview_impose", {"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": x}) for x, _ in sc.plan]
    need(len(calls) <= limit(text, "preview_impose"), "witness over the limit")
    obs = play(key, calls)
    cs = crange(text, r"plus c, where ")
    orders = set()
    for m, c in product(n11_maps(text), cs):
        if all((m[a["pages"].index(a["query"]) + 1][0] + c, m[a["pages"].index(a["query"]) + 1][1])
               == (r["sheet"], r["side"]) for a, r in obs):
            orders.add(tuple(m[x][0] if m[x][1] == "F" else 9 - m[x][0] for x in range(1, 9)))
    need(len(orders) == 1, f"{len(orders)} orders survive")
    gen = list(tp._n11_required(sc.map))
    if plant:
        gen = gen[1:] + gen[:1]
    need(list(orders.pop()) == gen, "order differs")


# ------------------------------------------------------------------------------------------------ N04X Funding desk
def meter(th, n):
    total, cost = 0, 1
    for k in range(1, n + 1):
        total += cost
        if k in th:
            cost += 1
    return total


def check_n04x(key, text, sc, plant):
    calls = [("quote", {"admissions": n}) for r in sc.rounds for n in r]
    need(len(calls) <= limit(text, "quote"), "witness over the limit")
    obs = play(key, calls)
    rows = [(a, int(b), int(c), int(d)) for a, b, c, d in re.findall(r"^\| (\w+) \| (\d+) \| (\d+) \| (\d+) \|$", text, re.M)]
    need(len(rows) == 16, "table not read")
    q = {a["admissions"]: r["total"] for a, r in obs}
    fundings = set()
    for c in crange(text, r"plus c, where "):
        true = {n: v - c for n, v in q.items()}
        if true.get(0, 0) != 0:
            continue
        big = max((n for n in true if n >= 91), default=None)
        if big is not None:                       # every increase is <= 90 < big: total = big + sum(big - t)
            tsum = 4 * big - (true[big] - big)
            cands = [(a, b, d, tsum - a - b - d) for a, b, d in combinations(range(1, 91), 3) if d < tsum - a - b - d <= 90]
        else:
            cands = list(combinations(range(1, 91), 4))
        for th in cands:
            ths = set(th)
            if all(meter(ths, n) == v for n, v in true.items()):
                tops = {}
                for name, r, cr, cap in rows:
                    a = max(n for n in range(r + 1) if meter(ths, n) <= cr + cap)
                    tops[name] = max(0, meter(ths, a) - cr)
                fundings.add(json.dumps(tops, sort_keys=True))
    need(len(fundings) == 1, f"{len(fundings)} fundings survive")
    van = [nm for cr, nm in sorted((cr, nm) for nm, _, cr, _ in rows if cr <= 5)]
    gen = dict(sc.tops)
    if plant:
        gen[rows[3][0]] += 1
    need(json.loads(fundings.pop()) == gen, "funding differs")
    need(van == sc.van, "van differs")


# ------------------------------------------------------------------------------------------------ N18X Runaway Scheduler
_CFG: dict = {}


def n18_class(text):
    """-> (sizes, n wheels, D, stamped range, c range) as printed."""
    sizes = [int(x) for x in re.findall(r"\d+", re.search(r"The possible wheel sizes are ([\d, and]+) days", text).group(1))]
    n = int(re.search(r"exactly (\d) installed timing wheels", text).group(1))
    D = int(re.search(r"every numbered day from 1 through (\d+)", text).group(1))
    smax = int(re.search(r"within stamps 1 through (\d+)", text).group(1))
    return sizes, n, D, smax, crange(text, r"\(stamp = day \+ c\), where ")


def stamped_configs(text):
    """Every configuration as (sizes, true phases) with its stamped-phase tuple key, in printed order."""
    if "c" not in _CFG:
        sizes, n, D, smax, _ = n18_class(text)
        _CFG["c"] = [(ss, rs) for ss in combinations(sizes, n) for rs in product(*[range(p) for p in ss])]
    return _CFG["c"]


def due(ss, rs, c, s):
    """How many wheels (true phases rs) are due at stamp s under offset c (the wheels run before day 1 too)."""
    return sum(1 for p, r in zip(ss, rs) if (s - c) % p == r)


def notice(ss, rs, c, f, smax):
    out, s = [], f
    while s <= smax and len(out) < 4:
        if due(ss, rs, c, s):
            out.append(s)
        s += 1
    return out


def n18_lists(ss, rs, D):
    days = [d for d in range(1, D + 1) if any(d % p == r for p, r in zip(ss, rs))]
    return {"Oak": [d for d in days if d % 8 == 0], "Pine": [d for d in days if d % 8 and d % 5 == 0],
            "Reed": [d for d in days if d % 8 and d % 5]}


def check_n18x(key, text, sc, plant):
    calls = [("notices", {"from": f}) for f, _ in sc.plan]
    need(len(calls) <= limit(text, "notices"), "witness over the limit")
    obs = play(key, calls + [("clock", {"stamp": sc.stamp})])
    sizes, n, D, smax, cs = n18_class(text)
    c = obs[-1][0]["stamp"] - obs[-1][1]["day"]
    need(c in cs, "offset out of the printed range")
    keys = set()
    for ss, rs in stamped_configs(text):
        if all(notice(ss, rs, c, a["from"], smax) == r["days"] for a, r in obs[:-1]) \
                and due(ss, rs, c, obs[-1][0]["stamp"]) >= 2:
            keys.add(json.dumps(n18_lists(ss, rs, D), sort_keys=True))
    need(len(keys) == 1, f"{len(keys)} calendars survive")
    lists = json.loads(keys.pop())
    gen = {k: list(v) for k, v in sc.key_lists.items()}
    if plant:
        gen["Reed"] = gen["Reed"][1:]
    need(lists == gen, "calendar differs")


# ------------------------------------------------------------------------------------------------ N13B gauge valves
def parse_valves(text):
    R = int(re.search(r"Reservoir at start: (\d+) L", text).group(1))
    rows = re.search(r"priority, 1 = highest\):\n(.*)\n", text).group(1).split(" · ")
    tanks = []
    for r in rows:
        tid, code, lvl, tgt, cap, pr = r.split()
        tanks.append({"id": tid, "code": code, "L": round(float(lvl) * 100), "target": int(tgt) * 100,
                      "cap": int(cap) * 100, "prio": int(pr)})
    gc = re.search(r"a gain \(([^)]*)\)", text).group(1)
    nums = [round(float(x) * 100) for x in re.findall(r"\d\.\d\d", gc)]
    if gc.startswith("one of"):
        gains = nums
    else:
        step, lo, hi, xlo, xhi = nums
        gains = [g for g in range(lo, hi + 1, step) if not xlo <= g <= xhi]
    dlo, dhi = map(int, re.search(r"whole number of litres from (\d+) to (\d+)\)", text).groups())
    m = re.search(r"offset c, a whole number of litres from (-?\d+) to (-?\d+)", text)
    cs = range(int(m.group(1)), int(m.group(2)) + 1)
    return R, tanks, gains, range(dlo, dhi + 1), cs, limit(text, "simulate_dose")


def v_level(g, d, L, a):
    return L + (g * (a - d) if a > d else 0)


def v_gauge(g, d, c, tk, a):
    x = v_level(g, d, tk["L"], a)
    ref = tk["target"] + c * 100
    return ("LOW" if x < ref - 100 else "HIGH" if x > ref + 100 else "OK", x > tk["cap"])


def v_need(g, d, tk):
    return min(range(1, 401), key=lambda a: (abs(v_level(g, d, tk["L"], a) - tk["target"]), a))


def check_n13b(key, text, sc, plant):
    R, tanks, gains, deads, cs, lim = parse_valves(text)
    byid = {t["id"]: t for t in tanks}
    calls = [("simulate_dose", {"tank": sc.tanks[ti]["id"], "amount": a}) for p in sc.plans for ti, a, _ in p]
    need(len(calls) <= lim, "witness over the limit")
    obs = [(byid[a["tank"]]["code"], a["tank"], a["amount"], (r["gauge"], r["spill"])) for a, r in play(key, calls)]
    codes = sorted({t["code"] for t in tanks})
    surv = {}
    for c in cs:
        per = {code: [(g, d) for g in gains for d in deads
                      if all(v_gauge(g, d, c, byid[tid], a) == o for cd, tid, a, o in obs if cd == code)]
               for code in codes}
        if all(per.values()):
            surv[c] = per
    need(surv, "no consistent hypothesis")
    order = sorted(tanks, key=lambda t: t["prio"])
    walks = set()
    for c, per in surv.items():
        left, sel = R, []
        for tk in order:
            vals = {v_need(g, d, tk) for g, d in per[tk["code"]]}
            need(len(vals) == 1, f"{tk['id']} not determined")
            a = vals.pop()
            if a <= left:
                left -= a
                sel.append((tk["id"], a))
        walks.add(tuple(sorted(sel)))
    need(len(walks) == 1, "walk not determined")
    walk = walks.pop()
    gen_sel = sorted(sc.tanks[i]["id"] for i in sc.selected)
    gen_amt = {t["id"]: t["ast"] for t in sc.tanks}
    if plant:
        gen_amt[gen_sel[0]] += 1
    need(sorted(x[0] for x in walk) == gen_sel, "selection differs")
    need(all(gen_amt[tid] == a for tid, a in walk), "amount differs")


CHECK_A = {"N11X": check_n11x, "N04X": check_n04x, "N18X": check_n18x}


def main(argv) -> int:
    args = [a for a in argv if not a.startswith("--")]
    plant = "--plant" in argv
    prefix = argv[argv.index("--prefix") + 1] if "--prefix" in argv else "keycheck-tp6"
    if "--prefix" in argv:
        args.remove(prefix)
    n, levels = int(args[0]), [int(x) for x in args[1].split(",")]
    total = bad = 0
    for level in levels:
        lbad = 0
        for i in range(1, n + 1):
            key = key_of(prefix, level, i)
            inst = tp.instance(key)
            ta, tb = parts(inst.prompt)
            for part, text, sc, fn in (("A", ta, inst.A, CHECK_A[inst.A.nid]), ("B", tb, inst.B, check_n13b)):
                total += 1
                try:
                    fn(key, text, sc, plant)
                except Disagree as e:
                    bad += 1
                    lbad += 1
                    if not plant:
                        print(f"DISAGREE L{level} {prefix}-{level}-{i} part {part} ({sc.nid}): {e}", flush=True)
        print(f"level {level}: {n} instances, {2 * n} parts, {lbad} {'caught' if plant else 'disagreements'}", flush=True)
    if plant:
        print(f"planted errors caught: {bad} of {total}")
        return 0 if bad == total else 1
    print(f"disagreements: {bad} of {total} parts")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
