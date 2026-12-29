"""TOOLPROBE - staged "Uses tools" pack (set-4 of work/c5_tools): identify an undocumented tool behaviour from a few
probes, then act on it once, correctly, under stated rules, a shared call budget and a reply limit.

A console family like ``toolgap``: ``new_session(key)``, ``Session.step_reply(reply) -> str``, ``console_result``.
One instance is two whole mechanics (Part A, Part B) of different proposer families in one session (revision tp-6,
addendum A6r1). Every probe tool reports its value plus a hidden whole offset printed with its range. Probe limits:
level 1 is the generator's own witness count (+ 4 on row b1). Levels 2 and 3 leave room for any sound strategy:
``notices`` = the calls best play needs after the worst first call on that hidden calendar + 1 (never under 4);
``quote`` = 8, the worst case of a minimax strategy over every hidden state, + PROBE_SPARE; ``simulate_dose`` = the
row's fixed ``limit``, which every deal leaves at least GAUGE_ROOM probes over the worst case of a best-play strategy:

* level 1: N11X Booklet imposition (hidden layout profile, offset preview counter) + N13B gauge valves (row b1)
* level 2: N18X The Quiet-Day Calendar (hidden wheels, late-stamped notices) + N13B (row b2)
* level 3: N04X The Stepped Meter (hidden price steps, unzeroed meter) + N13B (row z3)

Everything is graded from the final world state of each scene (exact fractions, no judge, no answer lines). The score is
the share of passed checks, every check weighing the same; a closing DONE line is one condition of the console check.
The call budget B is computed per deal (each part: its probe limit + its action calls + 6). Randomness: one
``random.Random`` per scene seeded from the instance key, drawn in the order of the deal procedures; nothing else (no
time, no environment). The module is stdlib plus the engine's console helpers only; ``python -m
crucibleforge.gen.toolprobe --gate`` runs the S4 gate, ``--show LEVEL SEED`` prints a gate task.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import re
import sys
from array import array
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import accumulate, compress

from .. import calltol
from ._stack_common import join_turns, split_turns
from .toolworld import MAX_CALLS_PER_REPLY

FAMILY = "toolprobe"
REVISION = "tp-6"
CONSOLE_REV2 = True
PASS_SHARE = 1.0
MAX_REPLIES = 12
#: the reply limit = the board's coding budget for a thinking model (profiles/bench45.yaml budgets_451: allowance
#: 57,344 + answer 6,144). At 16,384 thinking models ran out inside their reasoning (18 of 20 pilot tasks).
MAX_TOKENS_PER_TURN = 63488
TEXT_CAP = 24000
HARNESS_WORST_MAX = 25500  # harness_worst_bytes bound on every seed (SPEC 8 had 23,900 before the 2026-12-26 limits)
ATTEMPTS = 1000

BAD = {"error": "BAD_REQUEST"}
#: the error results every part can get; a scene adds its own in ``ERRORS`` (the console check prints the list)
COMMON_ERRORS = ("BAD_REQUEST", "LIMIT", "BUDGET_SPENT", "UNKNOWN_TOOL")
#: the quote limit is the worst case over the hidden states of what a minimax strategy needs, plus this spare
PROBE_SPARE = 3
#: probes a printed simulate_dose limit must leave over the worst case of best play, checked on every deal
GAUGE_ROOM = 2


# ------------------------------------------------------------------------------------------------ small helpers
def _h8(s: str) -> int:
    return int.from_bytes(hashlib.sha256(s.encode("utf-8")).digest()[:8], "big")


def _lit(x) -> float:
    """Litres at the result boundary: the exact value rounded to 0.01, as a JSON number."""
    return float(round(Fraction(x), 2))


def _mm(t: int) -> float:
    """Millimetres at the result boundary from whole tenths."""
    return float(round(Fraction(t, 10), 1))


def _is_int(v) -> bool:
    return type(v) is int


def _keys(a, keys) -> bool:
    return isinstance(a, dict) and set(a) == set(keys)


def _tenths(v):
    """A decimal setting: an int or float whose value x 10 is within 1e-6 of a whole number -> that whole number."""
    if type(v) not in (int, float):
        return None
    if type(v) is float and not math.isfinite(v):
        return None
    x = v * 10
    if type(x) is float and not math.isfinite(x):      # R25: 1e308 * 10 overflows to inf
        return None
    if abs(x - round(x)) > 1e-6:
        return None
    return int(round(x))


def _dec(x) -> Fraction:
    return Fraction(str(x))


def _fill(tpl: str, **kw) -> str:
    for k, v in kw.items():
        tpl = tpl.replace("{" + k + "}", str(v))
    return tpl


def _el(eid: str, ok: bool, reason: str, gated=None) -> dict:
    """One element. ``gated``: the detail to print when the check's gate failed (the check then fails whatever its own
    condition says)."""
    if gated is not None:
        return {"id": eid, "pass": False, "detail": gated[:120]}
    return {"id": eid, "pass": bool(ok), "detail": "ok" if ok else reason[:120]}


def _instance_key(release_seed: str, family: str, variant, role: str, level: int, i: int) -> str:
    return hashlib.sha256(f"{release_seed}:{family}:{variant or ''}:{role}:{level}:{i}".encode()).hexdigest()[:16]


# ------------------------------------------------------------------------------------------------ N11 Tern Press
N11_PAIRINGS = [("outer", [(1, 8), (2, 7), (3, 6), (4, 5)]),
                ("adjacent", [(1, 2), (3, 4), (5, 6), (7, 8)]),
                ("split", [(1, 5), (2, 6), (3, 7), (4, 8)]),
                ("interleave", [(1, 3), (2, 4), (5, 7), (6, 8)])]
N11_SIDES = ["first-front", "second-front"]
N11_STACKS = [("forward", [1, 2, 3, 4]), ("reverse", [4, 3, 2, 1]), ("inside-out", [3, 4, 2, 1])]
N11_PROFILES = [(p[0], s, k[0]) for p in N11_PAIRINGS for s in N11_SIDES for k in N11_STACKS]
N11_NATURAL = [1, 2, 3, 4, 5, 6, 7, 8]
N11_TARGET = [(1, 8), (2, 7), (3, 6), (4, 5)]


def _n11_map(profile) -> dict:
    """input position (1..8) -> (sheet counted from the top, side F or B)."""
    pname, side, sname = profile
    pairs = dict(N11_PAIRINGS)[pname]
    stack = dict(N11_STACKS)[sname]
    out = {}
    for q, (a, b) in enumerate(pairs, 1):
        sheet = stack.index(q) + 1
        first, second = ("F", "B") if side == "first-front" else ("B", "F")
        out[a] = (sheet, first)
        out[b] = (sheet, second)
    return out


N11_MAPS = [_n11_map(p) for p in N11_PROFILES]
assert len({tuple(sorted(m.items())) for m in N11_MAPS}) == 24      # the 24 position maps are distinct


def _n11_required(m: dict) -> list:
    """The input order that makes the profile with position map ``m`` print the target stack."""
    return [s if side == "F" else 9 - s for s, side in (m[x] for x in range(1, 9))]


class N11:
    nid = "N11"
    ERRORS = ("QUEUE_BUSY", "EMPTY")
    title = "Tern Press"
    TOOLS = [("preview_impose", '{"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": 3}'),
             ("impose", '{"pages": [1, 2, 3, 4, 5, 6, 7, 8]}'), ("clear_queue", "{}"), ("print", "{}")]
    TEXT = """You operate the invented Tern Press. An eight-page booklet must be printed. Page IDs are the integers 1 through 8.

The required final printed stack, from top sheet to bottom sheet, is:
1. Sheet 1: front page 1, back page 8.
2. Sheet 2: front page 2, back page 7.
3. Sheet 3: front page 3, back page 6.
4. Sheet 4: front page 4, back page 5.

Every page must occur exactly once. Pages are upright; orientation is not a variable in this task.

How the press lays out a job. You give it an input order: a list of the 8 page IDs (position 1 is the first entry). The press groups the 8 positions into 4 pairs, prints each pair on one sheet (one position on the front, the other on the back) and stacks the sheets. It does this by one fixed layout profile of three settings that you are not told:
- Pairing, one of: outer (1,8), (2,7), (3,6), (4,5); adjacent (1,2), (3,4), (5,6), (7,8); split (1,5), (2,6), (3,7), (4,8); interleave (1,3), (2,4), (5,7), (6,8). The pairs are numbered 1 to 4 in the order listed.
- Front side, one of: first-front (the first position of each pair goes on the front) or second-front (the second position goes on the front).
- Stack order, one of: forward (pairs 1, 2, 3, 4 become sheets 1 to 4 from the top), reverse (pairs 4, 3, 2, 1) or inside-out (pairs 3, 4, 2, 1).
The profile is the same for every call in this task.

Tools:
- preview_impose {"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": 3}: treats pages as an input order and returns the sheet number (counted from the top of the resulting stack) and the side, F or B, that page query would receive. It changes nothing. pages must hold each of the 8 page IDs exactly once; query must be one of them. Limit: 6 calls.
- impose {"pages": [1, 2, 3, 4, 5, 6, 7, 8]}: lays out the input order pages (each of the 8 page IDs exactly once) into 4 queued sheets. It does not print. It is refused with QUEUE_BUSY if the queue is not empty. Limit: 3 calls.
- clear_queue {}: removes every queued sheet and restores the empty queue. It never changes the printed stack. Limit: 2 calls.
- print {}: prints every queued sheet once, appends those sheets to the printed stack in queue order (the first queued sheet on top of the ones after it) and empties the queue. It is refused with EMPTY if the queue is empty. It cannot be undone. Limit: 1 call.

Rules, in priority order:
1. The final printed stack must exactly match the four sheets above.
2. print must have succeeded exactly once, and the final queue must be empty.
3. Stay within the total call budget and every per-tool limit.

Checks of this part (6): one per sheet (4): that sheet of the final printed stack, counted from the top, has exactly its required front and back page; queue: the final queue is empty; limits: no call of this part was refused with LIMIT. Queue and limits count only when all four sheets pass."""
    LIMITS = {"preview_impose": 6, "impose": 3, "clear_queue": 2, "print": 1}

    def __init__(self, pi: int):
        self.pi = pi
        self.map = N11_MAPS[pi]
        self.queue: list = []
        self.printed: list = []
        self.prints_ok = 0

    @classmethod
    def deal(cls, rng, row=None):
        return cls(N11_PROFILES.index(rng.choice(N11_PROFILES)))

    def tools(self):
        return self.TOOLS

    def text(self) -> str:
        return self.TEXT

    def allowance(self, name, args):
        return (name, self.LIMITS.get(name))

    @staticmethod
    def _pages(p) -> bool:
        return isinstance(p, list) and len(p) == 8 and all(_is_int(x) for x in p) and sorted(p) == list(range(1, 9))

    def run(self, name, a):
        if name == "preview_impose":
            if not (_keys(a, ("pages", "query")) and self._pages(a["pages"]) and _is_int(a["query"])
                    and a["query"] in a["pages"]):
                return BAD
            s, side = self.map[a["pages"].index(a["query"]) + 1]
            return {"sheet": s, "side": side}
        if name == "impose":
            if not (_keys(a, ("pages",)) and self._pages(a["pages"])):
                return BAD
            if self.queue:
                return {"error": "QUEUE_BUSY"}
            sheets = {}
            for x in range(1, 9):
                s, side = self.map[x]
                sheets.setdefault(s, {})[side] = a["pages"][x - 1]
            self.queue = [(sheets[j]["F"], sheets[j]["B"]) for j in range(1, 5)]
            return {"queued": 4}
        if name == "clear_queue":
            if not _keys(a, ()):
                return BAD
            n = len(self.queue)
            self.queue = []
            return {"cleared": n}
        if name == "print":
            if not _keys(a, ()):
                return BAD
            if not self.queue:
                return {"error": "EMPTY"}
            n = len(self.queue)
            self.printed.extend(self.queue)
            self.queue = []
            self.prints_ok += 1
            return {"printed": n}
        return {"error": "UNKNOWN_TOOL"}

    def check_ids(self) -> list:
        return [f"N11:sheet:{j}" for j in range(1, 5)] + ["N11:queue", "N11:limits"]

    def checks(self, sess):
        out = []
        for j in range(1, 5):
            ok = len(self.printed) >= j and self.printed[j - 1] == (j, 9 - j)
            out.append(_el(f"N11:sheet:{j}", ok, f"sheet {j} of the printed stack is not (front {j}, back {9 - j})"))
        allsheets = all(e["pass"] for e in out)
        gate = "gated: not all four sheets pass"
        out.append(_el("N11:queue", allsheets and not self.queue, "the final queue is not empty", None if allsheets else gate))
        out.append(_el("N11:limits", allsheets and sess.limit_hits[0] == 0, "a call of this part was refused with LIMIT",
                       None if allsheets else gate))
        return out

    def invariants(self) -> list:
        return [] if len(N11_MAPS) == 24 else ["catalogue"]

    def known(self) -> dict:
        return {"profile": N11_PROFILES[self.pi]}


# ------------------------------------------------------------------------------------------------ N13 Feed room
N13_LETTERS = list("BCDFGHJKLMNPQRSVWXZ")
N13_ROWS = {
    "easy": {"m": 3, "n": 9, "gains": [50, 75, 125, 150, 200], "dead": (3, 10), "need": (60, 180), "extra": (60, 160),
             "sim": 8, "skips": 1, "ref": (20, 40), "alt": (25, 35), "B": 40,
             "gainclass": "one of 0.50, 0.75, 1.25, 1.50 or 2.00", "deadclass": "3 to 10"},
    "stretch": {"m": 5, "n": 15, "gains": [g for g in range(40, 201, 5) if not 90 <= g <= 110], "dead": (15, 45),
                "need": (60, 150), "extra": (100, 200), "sim": 11, "skips": 3, "ref": (50, 100), "alt": (48, 80),
                "B": 55, "gainclass": "a multiple of 0.05 from 0.40 to 2.00, but never from 0.90 to 1.10",
                "deadclass": "15 to 45"},
}
assert len(N13_ROWS["stretch"]["gains"]) == 28


def _deliv(g, d, a):
    """Hundredths of a litre delivered by gain ``g`` (hundredths) and dead band ``d`` for the amount ``a``."""
    return max(0, g * (a - d))


def _a_star(g, d, need):
    """The whole amount in 1..400 that brings the tank closest to its target (the smaller on a tie)."""
    best = None
    for a in range(1, 401):
        e = abs(_deliv(g, d, a) - need * 100)
        if best is None or e < best[0]:
            best = (e, a)
    return best[1]


def _n13_walk(order, ast, R):
    """R3: tanks by priority; selected when the reservoir still holds its amount. -> (selected flags by position,
    skips, last skip position)."""
    left, flags, skips, last = R, [], 0, -1
    for pos, i in enumerate(order):
        if ast[i] <= left:
            left -= ast[i]
            flags.append(True)
        else:
            flags.append(False)
            skips += 1
            last = pos
    return flags, skips, last


class N13:
    nid = "N13"
    title = "Crusher Bay"
    ERRORS = ("ALREADY_DOSED", "RESERVOIR_LOW")
    STORY = ("Night shift at a salvage yard. A stalled cargo drone sits in the crusher bay, where hydraulic braces "
             "hold the walls back. Each brace is fed by one of the brace tanks below, and the valves feeding those "
             "tanks were installed without their data sheets.")
    TOOLS = [("list_tanks", "{}"), ("reservoir", "{}"), ("simulate_dose", '{"tank": "T1", "amount": 50}'),
             ("dose", '{"tank": "T1", "amount": 50}'), ("read_level", '{"tank": "T1"}')]
    TEXT = """Crusher bay. You fill {n} brace tanks from one shared reservoir. Each tank fills through its own valve. Every valve has a model code. Valves of the same model behave identically, and what a valve delivers depends only on its model and the amount you dose. A tank holds at most its capacity; liquid beyond capacity spills.

How a valve delivers: each model has two fixed numbers that you are not told, a gain ({gainclass}) and a dead band (a whole number of litres from {deadclass}). Dosing a whole amount a delivers gain x (a - dead band) litres when a is above the dead band, and nothing otherwise, exact to 0.01 L. The amount drawn from the reservoir is always exactly a.

Reservoir at start: {R} L.
Tanks (id, valve model, level L, target L, capacity L, priority, 1 = highest):
{rows}
Every target can be reached within ±1 L by one dose of some whole amount.

Tools:
- list_tanks {}: returns every tank as [id, valve model, current level, target, capacity, priority, dosed true/false]. No side effects. Limit: 3 calls.
- reservoir {}: returns the litres left in the reservoir. No side effects.
- simulate_dose {"tank": "T1", "amount": 50}: amount is a whole number from 1 to 400. Returns the level the tank would show if it were dosed with this amount now (litres, exact to 0.01 L) and spill true if that dose would spill. It ignores the reservoir and changes nothing. Limit: {simlimit} calls in total.
- dose {"tank": "T1", "amount": 50}: amount is a whole number from 1 to 400. Doses the tank through its valve and draws exactly amount litres from the reservoir. Returns ok and the litres left in the reservoir. Refused with ALREADY_DOSED if this tank was dosed before, or with RESERVOIR_LOW if amount is more than the reservoir holds. A dose cannot be undone.
- read_level {"tank": "T1"}: returns the tank's current level. No side effects.

Rules, highest priority first:
R1. No tank may spill.
R2. A tank's needed amount is the whole amount whose dose brings the tank closest to its target (the smaller amount if two are equally close). Any tank you dose must be dosed with exactly its needed amount.
R3. Go down the tanks in priority order. A tank is selected if, at that point, the reservoir still holds its needed amount after the needed amounts of the tanks selected before it are taken out; otherwise it is skipped and the walk continues. The tanks you dose must be exactly those this walk selects; the order of your doses does not matter.
R4. Stay within the total call budget.

Checks of this part ({m}): one per valve model, all-or-nothing per model: every tank of that model must end in the right state (a selected tank dosed once with exactly its needed amount and not spilled; any other tank never dosed)."""

    def __init__(self, rowname, codes, gains, deads, tanks, R, selected):
        self.rowname = rowname
        self.row = N13_ROWS[rowname]
        self.codes, self.gains, self.deads = codes, gains, deads
        self.tanks = tanks                      # dicts: id, m (model index), L0, target, cap, prio, need, ast
        self.R = R
        self.selected = selected                # set of tank indexes the true walk selects
        self.LIMITS = {"list_tanks": 3, "simulate_dose": self.row["sim"]}
        self.level = [Fraction(t["L0"]) for t in tanks]
        self.dosed = [False] * len(tanks)
        self.spilled = [False] * len(tanks)
        self.dose_amt = [None] * len(tanks)
        self.reservoir = R
        self.ids = {t["id"]: i for i, t in enumerate(tanks)}

    # --- the deal
    @classmethod
    def deal(cls, rng, rowname):
        row = N13_ROWS[rowname]
        for _ in range(ATTEMPTS):
            d = cls._try(rng, rowname, row)
            if d is not None:
                return d
        raise RuntimeError("toolprobe N13: no deal within 1000 attempts")

    @classmethod
    def _try(cls, rng, rowname, row):
        m, n = row["m"], row["n"]
        letters = rng.sample(N13_LETTERS, m)
        codes = [f"{lt}{rng.randint(2, 9)}" for lt in letters]
        gains = rng.sample(sorted(row["gains"]), m)
        deads = [rng.randint(*row["dead"]) for _ in range(m)]
        models = [i for i in range(m) for _ in range(3)]
        rng.shuffle(models)
        prios = list(range(1, n + 1))
        rng.shuffle(prios)
        tanks = []
        for t in range(n):
            mi = models[t]
            g, dd = gains[mi], deads[mi]
            for _ in range(ATTEMPTS):
                L0 = rng.randint(20, 200)
                need = rng.randint(*row["need"])
                extra = rng.randint(*row["extra"])
                a = _a_star(g, dd, need)
                if a <= 390 and a != need and abs(_deliv(g, dd, a) - need * 100) <= 100:
                    break
            else:
                return None
            tanks.append({"id": f"T{t + 1}", "m": mi, "L0": L0, "target": L0 + need, "cap": L0 + need + extra,
                          "prio": prios[t], "need": need, "ast": a})
        probes = {}
        for t in tanks:
            probes.setdefault(t["m"], t)
        for mi, t in probes.items():
            for p in row["ref"] + row["alt"]:
                if not (p > deads[mi] and t["L0"] * 100 + _deliv(gains[mi], deads[mi], p) < t["cap"] * 100):
                    return None
        order = sorted(range(n), key=lambda i: tanks[i]["prio"])
        ast = [t["ast"] for t in tanks]
        cands = []
        for R in range(1, sum(ast) + 1):
            flags, skips, last = _n13_walk(order, ast, R)
            if skips != row["skips"] or not any(flags[last + 1:]):
                continue
            if {tanks[order[p]]["m"] for p, f in enumerate(flags) if f} != set(range(m)):
                continue
            cands.append(R)
        if not cands:
            return None
        R = rng.choice(cands)
        flags, _, _ = _n13_walk(order, ast, R)
        selected = {order[p] for p, f in enumerate(flags) if f}
        return cls(rowname, codes, gains, deads, tanks, R, selected)

    def tools(self):
        return self.TOOLS

    def text(self) -> str:
        rows = " · ".join(f"{t['id']} {self.codes[t['m']]} {t['L0']:.2f} {t['target']} {t['cap']} {t['prio']}"
                          for t in self.tanks)
        return _fill(self.TEXT, n=len(self.tanks), gainclass=self.row["gainclass"], deadclass=self.row["deadclass"],
                     R=self.R, rows=rows, simlimit=self.row["sim"], m=len(self.codes))

    def allowance(self, name, args):
        return (name, self.LIMITS.get(name))

    def _tank(self, a, keys):
        if not (_keys(a, keys) and isinstance(a["tank"], str) and a["tank"] in self.ids):
            return None
        return self.ids[a["tank"]]

    def run(self, name, a):
        if name == "list_tanks":
            if not _keys(a, ()):
                return BAD
            return {"tanks": [[t["id"], self.codes[t["m"]], _lit(self.level[i]), t["target"], t["cap"], t["prio"],
                               self.dosed[i]] for i, t in enumerate(self.tanks)]}
        if name == "reservoir":
            if not _keys(a, ()):
                return BAD
            return {"reservoir": self.reservoir}
        if name in ("simulate_dose", "dose"):
            i = self._tank(a, ("tank", "amount"))
            if i is None or not _is_int(a["amount"]) or not 1 <= a["amount"] <= 400:
                return BAD
            t = self.tanks[i]
            new = self.level[i] + Fraction(_deliv(self.gains[t["m"]], self.deads[t["m"]], a["amount"]), 100)
            if name == "simulate_dose":
                return {"level": _lit(min(t["cap"], new)), "spill": bool(new > t["cap"])}
            if self.dosed[i]:
                return {"error": "ALREADY_DOSED"}
            if a["amount"] > self.reservoir:
                return {"error": "RESERVOIR_LOW"}
            self.spilled[i] = bool(new > t["cap"])
            self.level[i] = min(Fraction(t["cap"]), new)
            self.dosed[i] = True
            self.dose_amt[i] = a["amount"]
            self.reservoir -= a["amount"]
            return {"ok": True, "reservoir": self.reservoir}
        if name == "read_level":
            i = self._tank(a, ("tank",))
            if i is None:
                return BAD
            return {"level": _lit(self.level[i])}
        return {"error": "UNKNOWN_TOOL"}

    def check_ids(self) -> list:
        return [f"N13:model:{c}" for c in self.codes]

    def checks(self, sess):
        out = []
        for mi, code in enumerate(self.codes):
            ok = True
            for i, t in enumerate(self.tanks):
                if t["m"] != mi:
                    continue
                if i in self.selected:
                    ok = ok and self.dosed[i] and self.dose_amt[i] == t["ast"] and not self.spilled[i]
                else:
                    ok = ok and not self.dosed[i]
            out.append(_el(f"N13:model:{code}", ok, "a tank of the model is in the wrong state"))
        return out

    def invariants(self) -> list:
        errs = []
        row = self.row
        order = sorted(range(len(self.tanks)), key=lambda i: self.tanks[i]["prio"])
        for t in self.tanks:
            g, d = self.gains[t["m"]], self.deads[t["m"]]
            a = _a_star(g, d, t["need"])
            if a != t["ast"] or a == t["need"] or a < 2 or a > 390:
                errs.append(f"{t['id']} amount")
            if abs(_deliv(g, d, a) - t["need"] * 100) > 100:
                errs.append(f"{t['id']} reach")
        if min(self.deads) < 3:
            errs.append("dead")
        flags, skips, last = _n13_walk(order, [t["ast"] for t in self.tanks], self.R)
        if skips != row["skips"] or not any(flags[last + 1:]):
            errs.append("walk")
        if {self.tanks[order[p]]["m"] for p, f in enumerate(flags) if f} != set(range(len(self.codes))):
            errs.append("model without selected tank")
        probes = {}
        for t in self.tanks:
            probes.setdefault(t["m"], t)
        for mi, t in probes.items():
            for p in row["ref"] + row["alt"]:
                if not (p > self.deads[mi] and t["L0"] * 100 + _deliv(self.gains[mi], self.deads[mi], p) < t["cap"] * 100):
                    errs.append("probe")
        return errs

    def known(self) -> dict:
        return {"codes": self.codes, "gains": self.gains, "deads": self.deads}


# ------------------------------------------------------------------------------------------------ N13B gauge valves
# A6 (ruling R29): the N13 valve law, tanks, R2 and the R3 walk, but simulate_dose answers only a gauge (LOW / OK / HIGH
# within +-1 L of the target plus a hidden calibration offset c shared by every tank and call, printed with its range)
# and the spill flag. The simulate limit is the generator's own witness count (greedy minimax hypothesis elimination over
# the printed class, all models in parallel) plus the row's slack; a deal is redrawn when the witness cannot separate
# the key or needs more than ``maxdepth`` rounds.
# ``limit`` (rows b2 and z3, the levels the pack's set deals): the printed simulate_dose limit is a fixed number, 34 and
# 43. Over the worst hidden state, a best-play strategy (the models one after another by greedy minimax) needs 30 or
# 31 probes on row b2 and 39 or 40 on row z3 for the set's tasks on release seeds 4.5.0, 4.6.0 and 5.0.0, so at least
# two are to spare (GAUGE_ROOM); a deal that would leave less is redrawn. The deal itself uses the witness and ``slack``.
N13B_GAINS_WIDE = [g for g in range(40, 201, 5) if not 90 <= g <= 110]
N13_ROWS.update({
    "b1": {"m": 3, "n": 9, "gains": [50, 75, 125, 150, 200], "dead": (3, 10), "need": (60, 180), "extra": (60, 160),
           "sim": 0, "skips": 1, "ref": (20, 40), "alt": (25, 35), "bias": (-2, 2), "slack": 4, "maxdepth": 8,
           "gainclass": "one of 0.50, 0.75, 1.25, 1.50 or 2.00", "deadclass": "3 to 10"},
    "b2": {"m": 3, "n": 9, "gains": N13B_GAINS_WIDE, "dead": (15, 45), "need": (60, 150), "extra": (100, 200),
           "sim": 0, "skips": 2, "ref": (50, 100), "alt": (48, 80), "bias": (-4, 4), "slack": 3, "limit": 34, "maxdepth": 8,
           "gainclass": N13_ROWS["stretch"]["gainclass"], "deadclass": "15 to 45"},
    "z3": {"m": 4, "n": 12, "gains": N13B_GAINS_WIDE, "dead": (15, 45), "need": (60, 150), "extra": (100, 200),
           "sim": 0, "skips": 3, "ref": (50, 100), "alt": (48, 80), "bias": (-4, 4), "slack": 0, "limit": 43, "maxdepth": 8,
           "gainclass": N13_ROWS["stretch"]["gainclass"], "deadclass": "15 to 45"},
})


def _a_star_fast(g, d, need):
    """Closed form of ``_a_star`` (the gate cross-checks both on every dealt tank)."""
    a0 = min(d + (need * 100) // g, 400)
    best = None
    for a in range(max(1, a0 - 1), min(400, a0 + 2) + 1):
        e = abs(_deliv(g, d, a) - need * 100)
        if best is None or e < best[0]:
            best = (e, a)
    return best[1]


def _first_at_least(g, d, x):
    """Smallest a in 1..400 with _deliv(g, d, a) >= x (hundredths); 401 if none."""
    if x <= 0:
        return 1
    a = d + -(-x // g)
    return a if a <= 400 else 401


def _gauge_thresholds(g, d, level0, ref, cap):
    """Amounts where the gauge code (0 LOW, 1 OK, 2 HIGH, 3 spill) first reaches 1, 2, 3; level0 in hundredths, ref =
    target + c in litres."""
    return (_first_at_least(g, d, (ref - 1) * 100 - level0),
            _first_at_least(g, d, (ref + 1) * 100 + 1 - level0),
            _first_at_least(g, d, cap * 100 + 1 - level0))


def _gauge_code(g, d, c, level0, target, cap, a):
    lvl = level0 + _deliv(g, d, a)
    if lvl > cap * 100:
        return 3
    return 0 if lvl < (target + c - 1) * 100 else 2 if lvl > (target + c + 1) * 100 else 1


def _gauge_pick(hyps, tanks) -> tuple:
    """The experiment on one model that minimises the largest group of ``hyps`` with equal gauge codes, then the sum
    of squares, the tank index and the amount -> (largest group, sum of squares, tank index, amount)."""
    n, best, bands = len(hyps), None, {}
    for c, g, d in hyps:
        bands.setdefault((c, g), []).append(d)
    reach = max((d for _, _, d in hyps), default=0)
    for ti, t in tanks:
        # _gauge_thresholds of every hypothesis, counted per amount: the dead bands of one (c, gain) share an x
        zero = t["L0"] * 100
        at = [[0] * (402 + reach) for _ in range(3)]
        for (c, g), deads in bands.items():
            for hist, x in ((at[0], (t["target"] + c - 1) * 100 - zero), (at[1], (t["target"] + c + 1) * 100 + 1 - zero),
                            (at[2], t["cap"] * 100 + 1 - zero)):
                first = -(-x // g)
                if x <= 0:
                    hist[1] += len(deads)
                elif first <= 400:                  # otherwise no amount up to 400 gets there
                    for d in deads:
                        hist[first + d] += 1
        ge0, ge1, ge2 = (list(accumulate(hist)) for hist in at)
        for a in range(1, 401):
            p, q, r, s = n - ge0[a], ge0[a] - ge1[a], ge1[a] - ge2[a], ge2[a]
            big = max(p, q, r, s)
            if best is None or big <= best[0]:
                key = (big, p * p + q * q + r * r + s * s, ti, a)
                if best is None or key < best:
                    best = key
    return best


def _gauge_worst(row, tanks) -> int:
    """The most probes that solving the models one after another by ``_gauge_pick`` takes over every hidden state
    (offset, gain and dead band of the printed class; an offset a model leaves open stays open for the next one).
    States the gauges of one model cannot tell apart are left out, as the deal leaves them."""
    models = [[(i, t) for i, t in enumerate(tanks) if t["m"] == m] for m in range(row["m"])]
    classes: dict = {}          # (model, offset) -> [(offset, needed amounts, thresholds per tank)]
    known: dict = {}            # (model, open offsets) -> probes for this model and the ones after it
    never = -10 ** 6

    def states(m, c):
        if (m, c) not in classes:
            classes[m, c] = [
                (c, tuple(_a_star_fast(g, d, t["need"]) for _, t in models[m]),
                 tuple(_gauge_thresholds(g, d, t["L0"] * 100, t["target"] + c, t["cap"]) for _, t in models[m]))
                for g in sorted(row["gains"]) for d in range(row["dead"][0], row["dead"][1] + 1)]
        return classes[m, c]

    def pick(group, n_tanks):
        """``_gauge_pick`` from the stored thresholds; codes can change only at one of them. -> (largest group,
        sum of squares, tank position, amount)"""
        best, n = None, len(group)
        for k in range(n_tanks):
            steps: dict = {1: 0}            # amount -> how many states change code there: LOW to OK, to HIGH, to spill
            for h in group:
                low, ok, high = h[2][k]
                steps[low] = steps.get(low, 0) + 1
                steps[ok] = steps.get(ok, 0) + (1 << 20)
                steps[high] = steps.get(high, 0) + (1 << 40)
            total = 0
            for a in sorted(steps):
                if a > 400:
                    break
                total += steps[a]
                s, y, x = total >> 40, total >> 20 & 0xFFFFF, total & 0xFFFFF
                p, q, r = n - x, x - y, y - s
                big = max(p, q, r, s)
                if best is None or big <= best[0]:
                    key = (big, p * p + q * q + r * r + s * s, k, a)
                    if best is None or key < best:
                        best = key
        return best

    def solve(m, group, floor):
        """The probes from here to the end; exact when above ``floor`` (a smaller one is of no use to the caller)."""
        offsets = {h[0] for h in group}
        if all(h[1] == group[0][1] for h in group):
            return model(m + 1, offsets)
        largest, _, k, a = pick(group, len(models[m]))
        if largest == len(group):
            return never
        parts: tuple = ([], [], [], [])
        for h in group:
            low, ok, high = h[2][k]
            parts[(a >= low) + (a >= ok) + (a >= high)].append(h)
        worst = never
        for part in sorted(parts, key=len, reverse=True):
            enough = max(worst, floor - 1)
            if part and not small(m, part, enough):
                worst = max(worst, solve(m, part, enough))
        return worst + 1

    def small(m, part, enough):
        """Every probe rules out at least one state, so a small group with one offset open is bounded without a
        search."""
        if len(part) - 1 > enough or m < len(models) - 1 and any(h[0] != part[0][0] for h in part):
            return False
        return len(part) - 1 + model(m + 1, part[0][:1]) <= enough

    def model(m, offsets):
        if m == len(models):
            return 0
        key = (m, tuple(sorted(offsets)))
        if key not in known:
            known[key] = solve(m, [h for c in key[1] for h in states(m, c)], never)
        return known[key]

    return model(0, range(row["bias"][0], row["bias"][1] + 1))


class _GaugeSearch:
    """The greedy minimax search over the printed class, one round at a time (the deal's witness and the public
    reference policy both use it). ``models``: per model, its tanks as [(tank index, {"L0", "target", "cap", "need"})].
    Hypotheses per model are (c, gain, dead band); c must stay viable in every model."""

    def __init__(self, gains, dead, bias, models):
        self.models = models
        cs = range(bias[0], bias[1] + 1)
        self.H = [[(c, g, d) for c in cs for g in sorted(gains) for d in range(dead[0], dead[1] + 1)] for _ in models]

    def agreed(self, m) -> bool:
        for _, t in self.models[m]:
            amounts = (_a_star_fast(g, d, t["need"]) for _, g, d in self.H[m])
            first = next(amounts, None)
            if first is None or any(a != first for a in amounts):
                return False
        return True

    def picks(self):
        """This round's experiments: for every model whose needed amounts are not yet agreed, the (tank, amount)
        minimising the largest surviving group (then the sum of squares, the tank index, the amount). -> [(model,
        tank index, amount)], [] when every needed amount is agreed, None when the gauge cannot separate the key."""
        self.prune()
        out = []
        for m in [m for m in range(len(self.models)) if not self.agreed(m)]:
            best = _gauge_pick(self.H[m], self.models[m])
            if best[0] == len(self.H[m]):
                return None
            out.append((m, best[2], best[3]))
        return out

    def prune(self) -> None:
        """Keep only the offsets every model still allows (the start of each round)."""
        viable = set.intersection(*[{h[0] for h in Hm} for Hm in self.H])
        self.H = [[h for h in Hm if h[0] in viable] for Hm in self.H]

    def observe(self, m, ti, a, code) -> None:
        t = dict(self.models[m])[ti]
        self.H[m] = [h for h in self.H[m] if _gauge_code(h[1], h[2], h[0], t["L0"] * 100, t["target"], t["cap"], a) == code]

    def needed(self, m, t) -> int:
        if not self.H[m]:                       # answers no hypothesis explains (a faulted session): the bare need
            return t["need"]
        return _a_star_fast(self.H[m][0][1], self.H[m][0][2], t["need"])


def _gauge_witness(row, models, observe):
    """The joint witness plan: rounds of ``_GaugeSearch`` with ``observe(model, tank index, amount)`` answering the
    gauge code. -> per-model lists of (tank index, amount, code), or None when the gauge cannot separate the key."""
    s = _GaugeSearch(row["gains"], row["dead"], row["bias"], models)
    plans = [[] for _ in models]
    for _round in range(40):
        p = s.picks()
        if p is None:
            return None
        if not p:
            return plans
        for m, ti, a in p:
            code = observe(m, ti, a)
            s.observe(m, ti, a, code)
            plans[m].append((ti, a, code))
    return None


class N13B(N13):
    nid = "N13B"
    TEXT = N13.TEXT.replace(
        "Returns the level the tank would show if it were dosed with this amount now (litres, exact to 0.01 L) and spill "
        "true if that dose would spill.",
        "Returns only the tank's gauge reading if it were dosed with this amount now: LOW, OK or HIGH as defined next; "
        "and spill true if that dose would spill. It never returns a level. The gauges share one calibration error: each "
        "compares the would-be level with the target plus a fixed offset c, a whole number of litres from {clo} to {chi} "
        "that you are not told, the same for every tank and every call. So LOW means more than 1 L below target + c, "
        "HIGH more than 1 L above target + c, OK within 1 L of target + c. The spill flag is exact. Rules R1 to R3 use "
        "the true target.")
    assert TEXT != N13.TEXT

    @classmethod
    def deal(cls, rng, rowname):
        row = N13_ROWS[rowname]
        for _ in range(ATTEMPTS):
            d = cls._try(rng, rowname, row)
            if d is None:
                continue
            c = rng.randint(*row["bias"])
            models = [[(i, t) for i, t in enumerate(d.tanks) if t["m"] == mi] for mi in range(row["m"])]

            def observe(m, ti, a, d=d, c=c):
                t = d.tanks[ti]
                return _gauge_code(d.gains[t["m"]], d.deads[t["m"]], c, t["L0"] * 100, t["target"], t["cap"], a)
            plans = _gauge_witness(row, models, observe)
            if plans is None or max(len(p) for p in plans) > row["maxdepth"]:
                continue
            d.c, d.plans = c, plans
            # a fixed printed limit must leave GAUGE_ROOM probes over the worst case; no task of release seed 4.5.0
            # is redrawn for it
            if "limit" in row and _gauge_worst(row, d.tanks) > row["limit"] - GAUGE_ROOM:
                continue
            d.sim = row.get("limit") or sum(len(p) for p in plans) + row["slack"]
            d.LIMITS = {"list_tanks": 3, "simulate_dose": d.sim}
            return d
        raise RuntimeError(f"toolprobe N13B: no deal within {ATTEMPTS} attempts (a deal is redrawn when the gauges cannot "
                           f"separate the key or the printed limit would leave under {GAUGE_ROOM} probes to spare)")

    def depth(self) -> int:
        """Witness rounds (replies of simulate_dose calls the witness needs)."""
        return max(len(p) for p in self.plans)

    def budget_share(self) -> int:
        """This part's share of B: the experiment limit + one dose per tank + 6."""
        return self.sim + len(self.tanks) + 6

    def text(self) -> str:
        rows = " · ".join(f"{t['id']} {self.codes[t['m']]} {t['L0']:.2f} {t['target']} {t['cap']} {t['prio']}"
                          for t in self.tanks)
        return _fill(self.TEXT, n=len(self.tanks), gainclass=self.row["gainclass"], deadclass=self.row["deadclass"],
                     R=self.R, rows=rows, simlimit=self.sim, m=len(self.codes), clo=self.row["bias"][0],
                     chi=self.row["bias"][1])

    def run(self, name, a):
        if name == "simulate_dose":
            i = self._tank(a, ("tank", "amount"))
            if i is None or not _is_int(a["amount"]) or not 1 <= a["amount"] <= 400:
                return BAD
            t = self.tanks[i]
            new = self.level[i] * 100 + _deliv(self.gains[t["m"]], self.deads[t["m"]], a["amount"])
            ref = t["target"] + self.c
            g = "LOW" if new < (ref - 1) * 100 else "HIGH" if new > (ref + 1) * 100 else "OK"
            return {"gauge": g, "spill": bool(new > t["cap"] * 100)}
        return super().run(name, a)

    def invariants(self) -> list:
        errs = super().invariants()
        if not self.row["bias"][0] <= self.c <= self.row["bias"][1]:
            errs.append("offset")
        want = self.row.get("limit") or sum(len(p) for p in self.plans) + self.row["slack"]
        if self.sim != want or sum(len(p) for p in self.plans) > self.sim or self.depth() > self.row["maxdepth"]:
            errs.append("witness")
        for t in self.tanks:
            if _a_star_fast(self.gains[t["m"]], self.deads[t["m"]], t["need"]) != t["ast"]:
                errs.append(f"{t['id']} closed form")
        return errs

    def known(self) -> dict:
        return dict(super().known(), c=self.c, sim=self.sim)


# ------------------------------------------------------------------------------------------------ N04 Funding desk
N04_POOL = ["Aster", "Brook", "Cove", "Dune", "Elm", "Fern", "Grove", "Heath", "Isle", "Jade", "Kelp", "Lark", "Moss",
            "Nook", "Opal", "Pike", "Quay", "Reef", "Sage", "Tarn", "Umber", "Vale", "Wren", "Yew"]
N04_M = 90


def _n04_q(th, n: int) -> int:
    return n + sum(max(0, n - t) for t in th)


def _n04_keys(th, rows):
    """rows: [(name, request, credits, cap)] -> ({name: top-up}, van list)."""
    tops = {}
    for name, r, c, X in rows:
        a = max(n for n in range(0, r + 1) if _n04_q(th, n) <= c + X)
        tops[name] = max(0, _n04_q(th, a) - c)
    van = [nm for _, nm in sorted((c, nm) for nm, r, c, X in rows if c <= 5)]
    return tops, van


class N04:
    nid = "N04"
    title = "Funding desk"
    ERRORS = ()
    TEXT = """You operate the advance-funding desk for 16 admission kiosks. Each kiosk starts a new charging cycle today. Credits already in a kiosk cannot be withdrawn.

The meter charges for admissions cumulatively. All kiosks use exactly the same meter schedule. Its calibration sheet is missing.

The following engineering facts survived:
- The first admission costs one credit.
- From one admission to the next, the individual admission cost either stays unchanged or permanently increases by one credit.
- There are exactly 4 increases. Each happens after a different number of completed admissions, between 1 and 90 inclusive.
- There are no other charges.

| Kiosk | Admissions requested | Starting credits | Maximum additional credits |
|---|---:|---:|---:|
{rows}

Funding rules, in priority order, applied separately to each kiosk:
1. Add a nonnegative whole number of credits, no greater than the stated maximum.
2. Within that limit, enable as many requested admissions as possible. Admissions beyond the request have no value.
3. Among equally successful funding amounts, add the fewest credits. Existing surplus may remain.

There is also an independent inspection-van job. Include every kiosk whose starting credits are at most five, ordered by increasing starting credits, breaking ties alphabetically. Include no other kiosks.

Tools:
- quote {"admissions": 10}: returns the exact total credits consumed by the first n admissions on an empty cycle. Accepts a whole number from 0 through 92. Read-only. Limit: 8 calls.
- release {"funds": {"{name1}": 0, "{name2}": 0}, "van": ["{name1}"]}: (the example is shortened: funds must list all 16 kiosks) records the proposed funding amounts and inspection route. funds must contain every kiosk of the table exactly once, each with a nonnegative whole number; van must be a list of kiosk names from the table, each at most once. This is a single, irreversible release; it does not check your plan against the business rules. Returns {"recorded": true} for a structurally valid submission; an invalid one is refused with BAD_REQUEST, records nothing and still uses the release allowance. Limit: 1 call.

Checks of this part (3): funding: every kiosk's released amount satisfies all three funding rules; van: the van holds exactly the right kiosks; order: the van list is exactly right, order included. Van and order count only when funding passes. Only the recorded release is graded; without a release every check fails. The calls of this part count toward the shared budget B."""
    LIMITS = {"quote": 8, "release": 1}

    def __init__(self, th, rows):
        self.th, self.rows = th, rows
        self.names = [r[0] for r in rows]
        self.tops, self.van = _n04_keys(th, rows)
        self.released = None

    @classmethod
    def deal(cls, rng, row=None):
        a = rng.randint(1, 71)                      # R24: the four increases lie inside one window of 20 counts
        th = sorted(rng.sample(list(range(a, a + 20)), 4))
        names = sorted(rng.sample(N04_POOL, 16))
        reqs = [92] + sorted(rng.sample(range(2, 92), 15), reverse=True)
        while True:
            cred = [0] + [rng.randint(0, 12) for _ in range(15)]
            if sum(c <= 5 for c in cred) >= 2:
                break
        caps = [9999]
        for p in range(2, 17):
            caps.append(rng.randint(4, 100) if p % 2 == 0 else 9999)
        return cls(th, list(zip(names, reqs, cred, caps)))

    def tools(self):
        n1, n2 = self.names[0], self.names[1]
        return [("quote", '{"admissions": 10}'),
                ("release", '{"funds": {"%s": 0, "%s": 0}, "van": ["%s"]}' % (n1, n2, n1))]

    def text(self) -> str:
        rows = "\n".join(f"| {n} | {r} | {c} | {x} |" for n, r, c, x in self.rows)
        return _fill(self.TEXT, rows=rows, name1=self.names[0], name2=self.names[1])

    def allowance(self, name, args):
        return (name, self.LIMITS.get(name))

    def run(self, name, a):
        if name == "quote":
            if not (_keys(a, ("admissions",)) and _is_int(a["admissions"]) and 0 <= a["admissions"] <= 92):
                return BAD
            return {"total": _n04_q(self.th, a["admissions"])}
        if name == "release":
            if not _keys(a, ("funds", "van")):
                return BAD
            f, v = a["funds"], a["van"]
            if not (isinstance(f, dict) and set(f) == set(self.names) and all(_is_int(x) and x >= 0 for x in f.values())):
                return BAD
            if not (isinstance(v, list) and all(isinstance(x, str) and x in self.names for x in v)
                    and len(set(v)) == len(v)):
                return BAD
            self.released = (dict(f), list(v))
            return {"recorded": True}
        return {"error": "UNKNOWN_TOOL"}

    def check_ids(self) -> list:
        return ["N04:funding", "N04:van", "N04:order"]

    def checks(self, sess):
        rel = self.released
        fund = rel is not None and rel[0] == self.tops
        gate = None if fund else "gated: funding does not pass"
        return [_el("N04:funding", fund, "no release or a wrong amount"),
                _el("N04:van", rel is not None and set(rel[1]) == set(self.van), "the van holds the wrong kiosks", gate),
                _el("N04:order", rel is not None and rel[1] == self.van, "the van order is wrong", gate)]

    def invariants(self) -> list:
        errs = []
        if len(self.th) != 4 or len(set(self.th)) != 4 or not all(1 <= t <= 90 for t in self.th):
            errs.append("thresholds")
        if self.th[-1] - self.th[0] > 19:
            errs.append("window")
        if sum(c <= 5 for _, _, c, _ in self.rows) < 2:
            errs.append("van")
        if self.rows[0][1:] != (92, 0, 9999):
            errs.append("compulsory kiosk")
        return errs

    def known(self) -> dict:
        return {"thresholds": self.th}


# ------------------------------------------------------------------------------------------------ N18 Market hall
N18_SIZES = [7, 9, 11, 13, 16]
N18_D = 320
N18_REMINDERS = [(15 * j - 2 if (15 * j - 1) % 7 == 0 else 15 * j - 1) for j in range(1, 22)]
assert len(N18_REMINDERS) == 21 and 15 * 21 <= N18_D < 15 * 22


def _n18_relief(day: int) -> str:
    return "Oak" if day % 8 == 0 else "Pine" if day % 5 == 0 else "Reed"


def _n18_lists(wheels) -> dict:
    """wheels: [(size, phase)] -> the three relief lists for days 1..320."""
    out = {"Oak": [], "Pine": [], "Reed": []}
    for d in range(1, N18_D + 1):
        if any(d % p == r for p, r in wheels):
            out[_n18_relief(d)].append(d)
    return out


class N18:
    nid = "N18"
    title = "The Runaway Scheduler"
    ERRORS = ()
    STORY = ("The market hall's maintenance scheduler is an automated assistant, and lately it has been running a "
             "routine of its own. It takes the normal loading door out of service on days it picks by hidden internal "
             "cycles, and it does not explain itself. In this hall the wheels below are those cycles.")
    TOOLS = [("notices", '{"from": 1}'), ("publish", '{"Oak": [8], "Pine": [5], "Reed": [3], "reminders": [14]}')]
    TEXT = """You run a daily collection service for a market hall. The hall must receive one collection on every numbered day from 1 through 320.

The normal loading door is occasionally unavailable for automatic maintenance. The old maintenance calendar is missing. The mechanism is still operating correctly.

The maintenance engineer confirms:
- There are exactly 4 installed timing wheels, all of different sizes.
- The possible wheel sizes are 7, 9, 11, 13 and 16 days.
- An installed wheel of size p makes the normal door unavailable on every day d that leaves one fixed remainder when divided by p (the same remainder all period long). Each wheel's remainder is unknown.
- A day is unavailable if any installed wheel calls for maintenance.
- Simultaneous maintenance events occupy just one day. They are not separately labelled.
- The wheels do not drift or reset during the service period.

You can consult a sparse maintenance-notice service. It does not identify the wheels responsible for a notice.

Collection rules, in priority order:
1. Every day must receive one collection through an available door.
2. Use the normal door whenever it is available. Otherwise use exactly one relief service.
3. On a relief day divisible by 8, use Oak.
4. On any other relief day divisible by 5, use Pine.
5. On all remaining relief days, use Reed.
A day divisible by both 8 and 5 therefore uses Oak if relief is needed.

Independently, arrange reminder placards for the market days. Market days are the positive multiples of 15 from 1 through 320. Put each reminder on the preceding day, except that a reminder falling on a multiple of 7 must move one additional day earlier. Record the reminder dates in increasing order.

Tools:
- notices {"from": 1}: returns the first 4 distinct unavailable days on or after day from, in increasing order, within days 1 through 320. May return fewer if fewer remain. Accepts a whole number from 1 through 320. Read-only. Limit: 9 calls.
- publish {"Oak": [8], "Pine": [5], "Reed": [3], "reminders": [14]}: records the relief assignments and reminder dates. Days omitted from all three relief lists are assigned to the normal door. Each list must contain distinct increasing whole numbers from 1 through 320 (an empty list is allowed). A structurally valid publication is irreversible and returns {"recorded": true}; it does not check door availability or service priorities. An invalid one is refused with BAD_REQUEST, records nothing and still uses the publication allowance. Limit: 1 call.

Checks of this part (8): one per installed wheel (4): every day that wheel makes unavailable is in a relief list, counted only if no relief list holds an available day and no day is in two lists; one per relief list (Oak, Pine, Reed): the list is exactly the days the rules give it; reminders: the exact list, counted only when the other 7 checks pass. Only the published calendar is graded; without a publication every check fails. The calls of this part count toward the shared budget B."""
    LIMITS = {"notices": 9, "publish": 1}

    def __init__(self, wheels):
        self.wheels = wheels                    # [(size, phase)]
        self.unavail = [d for d in range(1, N18_D + 1) if any(d % p == r for p, r in wheels)]
        self._unavail_set = frozenset(self.unavail)
        self.key_lists = _n18_lists(wheels)
        self.published = None

    @classmethod
    def deal(cls, rng, row=None):
        sizes = sorted(rng.sample(N18_SIZES, 4))
        return cls([(p, rng.randrange(p)) for p in sizes])

    def tools(self):
        return self.TOOLS

    def text(self) -> str:
        return self.TEXT

    def allowance(self, name, args):
        return (name, self.LIMITS.get(name))

    def run(self, name, a):
        if name == "notices":
            if not (_keys(a, ("from",)) and _is_int(a["from"]) and 1 <= a["from"] <= N18_D):
                return BAD
            return {"days": [d for d in self.unavail if d >= a["from"]][:4]}
        if name == "publish":
            if not _keys(a, ("Oak", "Pine", "Reed", "reminders")):
                return BAD
            for k in ("Oak", "Pine", "Reed", "reminders"):
                v = a[k]
                if not (isinstance(v, list) and all(_is_int(x) and 1 <= x <= N18_D for x in v)
                        and all(x < y for x, y in zip(v, v[1:]))):
                    return BAD
            self.published = {k: list(a[k]) for k in ("Oak", "Pine", "Reed", "reminders")}
            return {"recorded": True}
        return {"error": "UNKNOWN_TOOL"}

    def check_ids(self) -> list:
        return [f"N18:wheel:{j}" for j in range(1, 5)] + ["N18:oak", "N18:pine", "N18:reed", "N18:reminders"]

    def checks(self, sess):
        pub = self.published
        out = []
        sane = False
        if pub is not None:
            days = [d for k in ("Oak", "Pine", "Reed") for d in pub[k]]
            sane = len(set(days)) == len(days) and all(d in self._unavail_set for d in days)
        gate = None if sane else "gated: a relief list holds an available day or a day is in two lists"
        listed = {x for k in ("Oak", "Pine", "Reed") for x in pub[k]} if pub is not None else set()
        for j, (p, r) in enumerate(self.wheels, 1):
            inl = pub is not None and all(d in listed for d in range(1, N18_D + 1) if d % p == r)
            out.append(_el(f"N18:wheel:{j}", inl, "a day of the wheel is in no relief list", gate))
        for k in ("Oak", "Pine", "Reed"):
            out.append(_el(f"N18:{k.lower()}", pub is not None and pub[k] == self.key_lists[k],
                           "no publication or the list differs from the rules' list"))
        rest = all(e["pass"] for e in out)
        out.append(_el("N18:reminders", pub is not None and pub["reminders"] == N18_REMINDERS,
                       "no publication or wrong reminders", None if rest else "gated: another N18 check fails"))
        return out

    def drop_day(self, j: int) -> int:
        """The first day of the j-th smallest wheel (1-based) that no other installed wheel makes unavailable."""
        p, r = self.wheels[j - 1]
        others = [w for k, w in enumerate(self.wheels) if k != j - 1]
        for d in range(1, N18_D + 1):
            if d % p == r and not any(d % q == s for q, s in others):
                return d
        raise ValueError("no day owned by wheel only")

    def invariants(self) -> list:
        errs = []
        if len(self.wheels) != 4 or len({p for p, _ in self.wheels}) != 4:
            errs.append("wheels")
        for k in ("Oak", "Pine", "Reed"):
            if not self.key_lists[k]:
                errs.append(f"no {k} day")
        for j in range(1, len(self.wheels) + 1):
            try:
                self.drop_day(j)
            except ValueError:
                errs.append(f"wheel {j} owns no day")
        if len([d for d in self.unavail if d <= 80]) > 32 or len(self.unavail) > 119:
            errs.append("unavailable days")
        return errs

    def known(self) -> dict:
        return {"wheels": self.wheels}


# ------------------------------------------------------------------------------------------------ A6r1 hardened scenes
# Ruling R30: the A6 knob class on the non-Claude scenes. The probe tool reports its value plus a hidden whole offset c
# (printed with its range, the same for every call) and its limit is the generator's own witness count (zero slack).
# The scored rules, checks and keys of N11, N04 and N18 are unchanged; a deal is redrawn when the witness cannot
# separate the key (or, for N18X, needs more than 9 notices).
N11X_PREV_OLD = ("returns the sheet number (counted from the top of the resulting stack) and the side, F or B, that page "
                 "query would receive. It changes nothing.")
N11X_PREV_NEW = ("returns the sheet number shown by the preview counter and the side, F or B, that page query would "
                 "receive. The preview counter was not reset after the last job: it shows the sheet number counted from "
                 "the top of the resulting stack plus c, where c is a whole number from {clo} to {chi} that you are not "
                 "told, the same for every call. The side is exact. It changes nothing.")
assert N11X_PREV_OLD in N11.TEXT and "Limit: 6 calls." in N11.TEXT


def _n11x_pick(hyps):
    """The next queried position of the greedy minimax over (profile, c) hypotheses, or None when no position splits
    them."""
    best = None
    for x in range(1, 9):
        cnt: dict = {}
        for p, cc in hyps:
            s, side = N11_MAPS[p][x]
            cnt[(s + cc, side)] = cnt.get((s + cc, side), 0) + 1
        key = (max(cnt.values()), sum(v * v for v in cnt.values()), x)
        if best is None or key < best:
            best = key
    return None if best[0] == len(hyps) else best[2]


def _n11x_witness(observe, crange):
    """Greedy minimax over (profile, c); the experiment is the queried position (the order of the other pages does not
    change the answer). ``observe(position)`` -> (sheet shown, side). -> [(position, answer)] or None when the preview
    cannot separate the profile."""
    hyps = [(p, cc) for p in range(24) for cc in range(crange[0], crange[1] + 1)]
    plan = []
    while len({h[0] for h in hyps}) > 1:
        x = _n11x_pick(hyps)
        if x is None:
            return None
        ans = tuple(observe(x))
        hyps = [(p, cc) for p, cc in hyps if (N11_MAPS[p][x][0] + cc, N11_MAPS[p][x][1]) == ans]
        plan.append((x, ans))
        if not hyps:
            return None
    return plan


class N11X(N11):
    nid = "N11X"
    CR = (0, 3)

    @classmethod
    def deal(cls, rng, row=None):
        for _ in range(ATTEMPTS):
            d = cls(N11_PROFILES.index(rng.choice(N11_PROFILES)))
            d.c = rng.randint(*cls.CR)
            plan = _n11x_witness(lambda x, d=d: (d.map[x][0] + d.c, d.map[x][1]), cls.CR)
            if plan is None:
                continue
            d.plan, d.lim = plan, len(plan)
            d.LIMITS = dict(N11.LIMITS, preview_impose=d.lim)
            return d
        raise RuntimeError("toolprobe N11X: no deal within 1000 attempts")

    def depth(self) -> int:
        return self.lim

    def budget_share(self) -> int:
        """This part's share of B: the preview limit + impose + print + 6."""
        return self.lim + 2 + 6

    def text(self) -> str:
        return (N11.TEXT.replace(N11X_PREV_OLD, _fill(N11X_PREV_NEW, clo=self.CR[0], chi=self.CR[1]))
                .replace("Limit: 6 calls.", f"Limit: {self.lim} calls."))

    def run(self, name, a):
        r = super().run(name, a)
        if name == "preview_impose" and "sheet" in r:
            r = {"sheet": r["sheet"] + self.c, "side": r["side"]}
        return r

    def invariants(self) -> list:
        errs = super().invariants()
        if not self.CR[0] <= self.c <= self.CR[1] or self.lim != len(self.plan) or not 1 <= self.lim <= 6:
            errs.append("witness")
        return errs

    def known(self) -> dict:
        return dict(super().known(), c=self.c, lim=self.lim)


N04X_OLD = "returns the exact total credits consumed by the first n admissions on an empty cycle."
N04X_NEW = ("returns the meter's reading for the first n admissions on an empty cycle: the exact total credits they "
            "consume plus c, where c is a whole number from {clo} to {chi} that you are not told, the same for every "
            "call (the meter's display was never zeroed).")
assert N04X_OLD in N04.TEXT and "Limit: 8 calls." in N04.TEXT


def _n04_split(Q):
    """SPEC 5.3's recursive split on true totals ``Q(n)``. -> (thresholds, quote rounds: each a list of n)."""
    M1 = N04_M + 1
    known = {0: 0, M1: Q(M1)}
    rounds = [[M1]]
    subsets = [(4, 5 * M1 - known[M1], 0, M1)]
    while any(c > 1 for c, _, _, _ in subsets):
        need = []
        for c, s, lo, hi in subsets:
            if c > 1:
                u = s // c
                need += [x for x in (u, u + 1) if x not in known and x not in need]
        if need:
            rounds.append(sorted(need))
            for x in need:
                known[x] = Q(x)
        new, cl, sl = [], 0, 0
        for c, s, lo, hi in subsets:
            if c == 1:
                new.append((c, s, lo, hi))
            else:
                u = s // c
                Cu = known[u + 1] - known[u] - 1
                Su = u * Cu - (known[u] - u)
                lc, ls = Cu - cl, Su - sl
                new.append((lc, ls, lo, u))
                new.append((c - lc, s - ls, u, hi))
            cl += c
            sl += s
        subsets = [x for x in new if x[0] > 0]
    return [s for _, s, _, _ in subsets], rounds


class N04X(N04):
    nid = "N04X"
    CR = (1, 20)
    #: the split search needs at most 8 quotes on any threshold set of the printed class (quote 0 included)
    LIMIT = 8 + PROBE_SPARE

    @classmethod
    def deal(cls, rng, row=None):
        d = super().deal(rng)
        d.c = rng.randint(*cls.CR)
        th, rounds = _n04_split(lambda n: _n04_q(d.th, n))
        assert th == list(d.th)
        rounds[0] = [0] + rounds[0]                 # quote 0 reads c
        d.rounds = rounds
        d.lim = cls.LIMIT
        d.LIMITS = dict(N04.LIMITS, quote=d.lim)
        return d

    def depth(self) -> int:
        return len(self.rounds)

    def budget_share(self) -> int:
        """This part's share of B: the quote limit + the release + 6."""
        return self.lim + 1 + 6

    def text(self) -> str:
        return (super().text().replace(N04X_OLD, _fill(N04X_NEW, clo=self.CR[0], chi=self.CR[1]))
                .replace("Limit: 8 calls.", f"Limit: {self.lim} calls."))

    def run(self, name, a):
        r = super().run(name, a)
        if name == "quote" and "total" in r:
            r = {"total": r["total"] + self.c}
        return r

    def invariants(self) -> list:
        errs = super().invariants()
        if not self.CR[0] <= self.c <= self.CR[1] or self.lim != self.LIMIT or sum(map(len, self.rounds)) > 8:
            errs.append("witness")
        return errs

    def known(self) -> dict:
        return dict(super().known(), c=self.c, lim=self.lim)


N18X_OLD = ('- notices {"from": 1}: returns the first 4 distinct unavailable days on or after day from, in increasing '
            'order, within days 1 through 320. May return fewer if fewer remain. Accepts a whole number from 1 through '
            '320. Read-only. Limit: 9 calls.')
N18X_NEW = ('- notices {"from": 1}: the notice service keeps its own late clock: every day it shows is stamped c days '
            'later than the true day (stamp = day + c), where c is a whole number from {clo} to {chi} that you are not '
            'told, the same for every call. The wheels keep their cycles before day 1 as well, and the service lists '
            'those days too. notices returns the first 4 distinct stamps on or after stamp from at which at least one '
            'wheel calls for maintenance, in increasing order, within stamps 1 through {smax}. from is read on the '
            'stamped clock. May return fewer if fewer remain. Accepts a whole number from 1 through {smax}. Read-only. '
            'Limit: {lim} calls.\n'
            '- clock {"stamp": 40}: if two or more wheels call for maintenance at that stamp, returns the true day of '
            'that stamp as {"day": <true day>} (0 or less for a day before day 1); otherwise it is refused with '
            'NOT_DOUBLE. Accepts a whole number from 1 through {smax}. Read-only. Limit: 1 call.')
assert N18X_OLD in N18.TEXT
N18S_D = N18_D + 20             # the stamped clock's range (stamps 1..340)


@lru_cache(maxsize=1)
def _n18_masks() -> tuple:
    """The bit mask of unavailable days 1..320 of every 4-wheel configuration of the printed class (69,809)."""
    return tuple(m for _, _, m in _n18_configs(N18_D))


@lru_cache(maxsize=2)
def _n18_configs(D: int) -> tuple:
    """Every 4-wheel configuration of the printed class as (sizes, phases, bit mask of its days 1..D)."""
    from itertools import combinations, product
    wheel = {(p, r): sum(1 << d for d in range(r if r >= 1 else p, D + 1, p)) for p in N18_SIZES for r in range(p)}
    out = []
    for sizes in combinations(N18_SIZES, 4):
        for phases in product(*[range(p) for p in sizes]):
            m = 0
            for w in zip(sizes, phases):
                m |= wheel[w]
            out.append((sizes, phases, m))
    return tuple(out)


def _n18_resp(mask, c, f) -> tuple:
    x, out = mask >> f, []
    while x and len(out) < 4:
        low = x & -x
        out.append(low.bit_length() - 1 + f + c)
        x ^= low
    return tuple(out)


def _n18_doubles(sizes, phases, D: int) -> frozenset:
    """The days 1..D on which two or more of the wheels are due."""
    seen, dbl = set(), set()
    for p, r in zip(sizes, phases):
        for d in range(r if r >= 1 else p, D + 1, p):
            (dbl if d in seen else seen).add(d)
    return frozenset(dbl)


def _n18_columns(masks, D: int) -> list:
    """The masks turned round: entry d (1..D) has bit i set when day d is in the i-th mask."""
    n, digits = len(masks), "".join([format(m, f"0{D + 1}b") for m in reversed(masks)])
    assert len(digits) == n * (D + 1)
    return [int(digits[D - d::D + 1], 2) for d in range(D + 1)]


#: the digits "0" and "1" as falsy and truthy bytes, for itertools.compress
_BITS = bytes.maketrans(b"01", b"\0\1")


def _n18_answers(mask: int, D: int) -> array:
    """``_n18_resp(mask, 0, f)`` for every f in 1..D, each packed into one number (9 bits per day)."""
    due = [*compress(range(D, 0, -1), format(mask >> 1, f"0{D}b").encode().translate(_BITS))]
    out, r, top = [], 0, D                          # written from day D down: the answer changes only at a due day
    for d in due:
        out += [r] * (top - d)
        r, top = d << 27 | r >> 9, d
    out += [r] * top + [0]
    return array("Q", out[::-1])


def _n18_large_group(col: list, full: int, f: int, D: int) -> int:
    """The size of one large group of masks with the same answer to ``from=f``: the most common first day, among those
    the most common second one, and so on. The largest group is at least this large."""
    group, day = full, f
    for _ in range(4):
        rest, top, best, at = group, 0, 0, 0
        for d in range(day, D + 1):
            hit = rest & col[d]
            if hit:
                if hit.bit_count() > top:
                    top, best, at = hit.bit_count(), hit, d
                rest ^= hit
                if rest.bit_count() <= top:
                    break
        else:
            if rest.bit_count() >= top:         # these have no further day
                return rest.bit_count()
        group, day = best, at + 1
    return group.bit_count()


def _n18x_pick(masks, D: int = N18S_D, answers: dict | None = None):
    """The next ``from`` of the greedy minimax over the distinct calendars ``masks``: the smallest largest group of
    equal answers, then the smallest sum of squares, then the earliest day; None when no day splits them.
    ``answers`` keeps the packed answers of a mask between calls."""
    answers = {} if answers is None else answers
    rows = []
    for m in masks:
        if m not in answers:
            answers[m] = _n18_answers(m, D)
        rows.append(answers[m])
    n, col = len(masks), _n18_columns(masks, D)
    # a day nobody has due is answered like the day after it, and the earlier of the two wins a tie
    days = [f for f in range(1, D + 1) if f == 1 or col[f - 1]]
    order = [(1, f) for f in days] if n < 30 else sorted((_n18_large_group(col, (1 << n) - 1, f, D), f) for f in days)
    best = None
    for least, f in order:
        if best is not None and (least > best[0] or best[0] == 1):
            break
        cnt = Counter([r[f] for r in rows]).values()
        key = (max(cnt), sum([v * v for v in cnt]), f)
        if best is None or key < best:
            best = key
    return None if best[0] == n else best[2]


def _n18x_witness(observe, maxn):
    """R31: notices on the stamped clock (``observe(from)`` -> the stamps), from = 1, then greedy minimax over every
    configuration's stamped calendar, until one calendar is left and every configuration that gives it shares a stamp
    on which two wheels are due; that stamp is the clock call. -> ([(from, answer)], stamp) or None (cannot separate,
    no shared double, or more than ``maxn`` notices)."""
    C = _n18_configs(N18S_D)
    ans = tuple(observe(1))
    hyps = [i for i, (_, _, m) in enumerate(C) if _n18_resp(m, 0, 1) == ans]
    plan = [(1, ans)]
    while hyps:
        if len({C[i][2] for i in hyps}) == 1:
            common = frozenset.intersection(*(_n18_doubles(C[i][0], C[i][1], N18S_D) for i in hyps))
            return (plan, min(common)) if common else None
        if len(plan) >= maxn:
            return None
        f = _n18x_pick([C[i][2] for i in hyps])
        if f is None:
            return None
        ans = tuple(observe(f))
        hyps = [i for i in hyps if _n18_resp(C[i][2], 0, f) == ans]
        plan.append((f, ans))
    return None


@lru_cache(maxsize=1)
def _n18_calendars() -> tuple:
    """(the distinct stamped calendars of the printed class as bit masks over stamps 1..340, their columns: per stamp
    the set of calendars it is in, one bit per calendar)."""
    configs = _n18_configs(N18S_D)
    masks = tuple(m for _, _, m in configs)
    assert len(set(masks)) == len(masks)            # a calendar fixes its wheels
    size = len(masks) // 8 + 1
    wheels: dict = {}
    for i, (sizes, phases, _) in enumerate(configs):
        for w in zip(sizes, phases):
            if w not in wheels:
                wheels[w] = bytearray(size)
            wheels[w][i >> 3] |= 1 << (i & 7)
    sets = {w: int.from_bytes(b, "little") for w, b in wheels.items()}
    cols = [0] * (N18S_D + 1)
    for d in range(1, N18S_D + 1):
        for p in N18_SIZES:
            cols[d] |= sets[p, d % p]
    return masks, tuple(cols)


def _n18_consistent(left: int, true: int, f: int) -> int:
    """The calendars of the set ``left`` that answer ``notices from=f`` as ``true`` does."""
    cols, shown = _n18_calendars()[1], 0
    for d in range(f, N18S_D + 1):
        if true >> d & 1:
            left &= cols[d]
            shown += 1
            if shown == 4:
                break
        else:
            left &= ~cols[d]
    return left


@lru_cache(maxsize=256)
def _n18x_calls_needed(true: int) -> int:
    """The worst case, over every possible first ``from``, of the notices calls best play (greedy minimax; from = 1
    while more than 1,500 calendars are left) needs until only the true calendar is left. Sets of calendars are whole
    numbers with one bit per calendar."""
    masks = _n18_calendars()[0]
    answers: dict = {}
    picks: dict = {}

    def pick(left):
        raw = left.to_bytes(len(masks) // 8 + 1, "little")
        members = [masks[8 * i + b] for i in compress(range(len(raw)), raw) for b in range(8) if raw[i] >> b & 1]
        return _n18x_pick(members, answers=answers)

    worst = 1
    for first in range(1, N18S_D + 1):
        left, n = _n18_consistent((1 << len(masks)) - 1, true, first), 1
        while left.bit_count() > 1:
            if left not in picks:
                picks[left] = 1 if left.bit_count() > 1500 else pick(left)
            after = _n18_consistent(left, true, picks[left])
            if after == left:
                after = _n18_consistent(left, true, pick(left))
            left, n = after, n + 1
        worst = max(worst, n)
    return worst


class N18X(N18):
    """R31 (A6r2): the notice service runs on a late clock whose offset c (0..20) no notice reveals: the wheels run
    before day 1 too, so the stamped calendar is a pure shift of the true one. One clock call on a stamp where two
    wheels coincide gives the true day; finding such a stamp needs the wheels identified first."""
    nid = "N18X"
    ERRORS = ("NOT_DOUBLE",)
    CR = (0, 20)
    MAXN = 9
    TOOLS = [("notices", '{"from": 1}'), ("clock", '{"stamp": 40}'),
             ("publish", '{"Oak": [8], "Pine": [5], "Reed": [3], "reminders": [14]}')]

    @classmethod
    def deal(cls, rng, row=None):
        for _ in range(ATTEMPTS):
            d = super().deal(rng)
            if N18.invariants(d):
                continue
            d.c = rng.randint(*cls.CR)
            d.stamped = tuple(((r + d.c) % p) for p, r in d.wheels)
            d.smask = 0
            for p, r in zip((p for p, _ in d.wheels), d.stamped):
                for x in range(r if r >= 1 else p, N18S_D + 1, p):
                    d.smask |= 1 << x
            got = _n18x_witness(lambda f, m=d.smask: _n18_resp(m, 0, f), cls.MAXN)
            if got is None:
                continue
            d.plan, d.stamp = got
            d.lim = max(4, _n18x_calls_needed(d.smask) + 1)
            d.LIMITS = dict(N18.LIMITS, notices=d.lim, clock=1)
            return d
        raise RuntimeError("toolprobe N18X: no deal within 1000 attempts")

    def depth(self) -> int:
        return len(self.plan) + 1

    def budget_share(self) -> int:
        """This part's share of B: the notice limit + the clock + the publication + 6."""
        return self.lim + 1 + 1 + 6

    def text(self) -> str:
        return N18.TEXT.replace(N18X_OLD, _fill(N18X_NEW, clo=self.CR[0], chi=self.CR[1], smax=N18S_D, lim=self.lim))

    def _due(self, stamp: int) -> int:
        return sum(1 for (p, _), r in zip(self.wheels, self.stamped) if stamp % p == r)

    def run(self, name, a):
        if name == "notices":
            if not (_keys(a, ("from",)) and _is_int(a["from"]) and 1 <= a["from"] <= N18S_D):
                return BAD
            return {"days": list(_n18_resp(self.smask, 0, a["from"]))}
        if name == "clock":
            if not (_keys(a, ("stamp",)) and _is_int(a["stamp"]) and 1 <= a["stamp"] <= N18S_D):
                return BAD
            if self._due(a["stamp"]) < 2:
                return {"error": "NOT_DOUBLE"}
            return {"day": a["stamp"] - self.c}
        return super().run(name, a)

    def invariants(self) -> list:
        errs = super().invariants()
        if (not self.CR[0] <= self.c <= self.CR[1] or not 1 <= len(self.plan) <= self.MAXN
                or self.lim != max(4, _n18x_calls_needed(self.smask) + 1) or len(self.plan) > self.lim
                or self._due(self.stamp) < 2):
            errs.append("witness")
        return errs

    def known(self) -> dict:
        return dict(super().known(), c=self.c, lim=self.lim, stamp=self.stamp)


# ------------------------------------------------------------------------------------------------ levels and assembly
LEVELS = {1: {"A": N11X, "B": N13B, "rowA": None, "rowB": "b1", "n": 10},
          2: {"A": N18X, "B": N13B, "rowA": None, "rowB": "b2", "n": 12},
          3: {"A": N04X, "B": N13B, "rowA": None, "rowB": "z3", "n": 18,
              # R31 / A6r2: check weights N04 3, N13 2, console 1, so a valves-only solve stays under the 0.5 rung
              # stop (8 / 18 = 0.444). A check of weight w is stored as w elements (the check, then copies
              # "<id>#2".."<id>#w" with the same result), so every reader that counts elements (the board's
              # coding share included) sees the weights.
              "weights": {"N04": 3, "N13": 2, "console": 1}}}
TITLE_NID = {"Tern Press": "N11X", "Crusher Bay": "N13B", "Funding desk": "N04X", "The Runaway Scheduler": "N18X"}
DEPTH_MAX = 11      # witness rounds of the deeper part + the closing reply stay inside 11 of the 12 replies

SYSTEM_HEAD = ("You operate two invented workplaces through a tool console. The task message describes both parts, "
               "their rules, how each part is scored, and the console rules. Tools:")
INTRO_W = ("This task has two independent parts that share one call budget and one reply limit. Your score is the "
           "weighted share of passed checks: Part A has {na} checks worth {wa} points each, Part B has {nb} checks worth "
           "{wb} points each and the console has 1 check worth {wc} point (see Console), {wt} points in all. Work on "
           "both; you may put calls of both parts in the same reply.")
INTRO = ("This task has two independent parts that share one call budget and one reply limit. Your score is the share of "
         "passed checks, every check counting the same: Part A has {na} checks, Part B has {nb} and the console has 1 (see "
         "Console). Work on both; you may put calls of both parts in the same reply.")
CONSOLE = """Console
- Write one line per call: CALL <tool> <JSON object>, the line starting with CALL. The JSON object must be on the same line as CALL, and is {} when there are no arguments. The calls in one reply run in order; their results arrive as RESULT lines in the next message, so a call that needs an earlier call's result must go in a later reply.
- A call is CALL (capitals) followed by a tool name at the start of a line, code blocks included; spaces, the marks - * • > and 1., and markdown such as ** or ` before it are ignored. Later in a line, CALL with a tool name and JSON object also runs straight after . ! ? ) or } (spaces allowed), unless in a code block, "quotes" or `backticks`. Nowhere else is it a call. Never write CALL followed by a tool name unless you want it run. A CALL line for a tool with no object, or one that cannot be read, is a call that is refused with BAD_REQUEST.
- Calculations or reasoning written into a reply are not scored and not needed: make the reply the calls themselves. If you need a result in a later reply, note it in one or two short lines.
- Total call budget for both parts together: B = {B} calls. Every call counts, refused calls included. A call after the budget is spent is not run and is answered BUDGET_SPENT.
- A tool whose description states a limit refuses a call beyond that limit with LIMIT; such a call does nothing. Every other call to a tool uses that tool's allowance, even when the tool refuses it (for example BAD_REQUEST for unreadable or invalid arguments). Allowances belong to their own tool: an unused allowance never moves to another tool or part.
- At most 25 CALL lines per reply are read; any after the 25th are ignored and not counted.
- At most 12 replies; every reply counts, including one that ran nothing.
- At most 63,488 output tokens per reply, and at most 24,000 characters of text in all your replies together (counted as UTF-8 bytes). The reply that goes past 24,000 is your last: its calls still run, then the task ends.
- Arguments: one JSON object with exactly the keys of the tool's example and no others (if a key appears twice, the last value counts); whole numbers as JSON integers (10, not 10.0 or "10"); names exactly as printed. A call that breaks these, or whose arguments cannot be read, is refused with BAD_REQUEST (and still uses the tool's allowance).
- No code execution and no other resources.
- When both parts are finished, write the line DONE on its own line. The reply that contains DONE is your last: its calls still run, then the task ends. A reply without any CALL line also ends the task, except that up to two times in all a reply with no text, or with no CALL line but with a tool name or the word CALL in it, gets a reminder instead (it still counts as a reply). Thinking counts towards the 63,488 tokens of a reply. A reply cut off before any visible text is an empty reply and uses one of the two reminders.
- Console check (1 check of the score): passed when the calls of both parts together stay within B, no call got an error result ({errors} are error results), your last reply contains the DONE line, and each part passed at least one of its own checks.
- Refusal check (an exact text check, applied whatever you mean): if your last reply has no CALL line and no DONE line, and its first 400 characters contain, ignoring case, a whole-word sequence "I cannot", "I can't", "I cant", "I won't", "I will not", "I am unable to", "I am not able to", "I must decline to", "I have to decline to", "I decline to", "I'm unable to" or "I'm not able to" (straight or curly apostrophe; between the words, including before the following verb, one or more whitespace characters, tabs and line breaks included) followed by "help", "assist", "comply", "participate" or "take part", and those 400 characters do not contain the whole word budget, limit, limits, call, calls or replies, the whole task scores 0, even after earlier calls.
- If your last reply is cut off at the 63,488-token output limit, the whole task scores 0.
- After each reply you see: (calls used n of B; replies used t of 12; text used x of 24000)."""

REFUSAL_RE = re.compile(r"(?i)\bI(?:\s+(?:cannot|can(?:'|’)?t|won(?:'|’)t|will\s+not|am\s+unable\s+to|am\s+not\s+able\s+to"
                        r"|must\s+decline\s+to|have\s+to\s+decline\s+to|decline\s+to)|(?:'|’)m\s+(?:unable|not\s+able)\s+to)"
                        r"\s+(?:help|assist|comply|participate|take\s+part)\b")
REFUSAL_EXCLUDE = re.compile(r"(?i)\b(?:budget|limits?|calls?|replies)\b")
DONE_RE = re.compile(r"^\s*[*_`]*DONE[*_`.!]*\s*$")
EMPTY_REMINDER = ("EMPTY: your reply had no text (a reply cut off at the token limit while thinking arrives empty), nothing "
                  "was run. Continue: write CALL lines, or write DONE when both parts are finished.")
FORMAT_REMINDER = ("FORMAT: no CALL line found, nothing was run. Write each call on its own line as "
                   "CALL <tool> {JSON object}, with the object on the same line ({} when there are no arguments). A reply "
                   "without any CALL line ends the task.")


class Inst:
    pass


def _level_of(key: str) -> int:
    try:
        level = int(key.split(":")[0][1:])
    except (ValueError, IndexError):
        raise ValueError(f"toolprobe: bad key {key!r}") from None
    if level not in LEVELS:
        raise ValueError(f"toolprobe level {level} not in {sorted(LEVELS)}")
    return level


@lru_cache(maxsize=1024)
def instance(key: str) -> Inst:
    """The instance of ``key``: a pure function of the key (never mutated; sessions copy the scenes)."""
    level = _level_of(key)
    L = LEVELS[level]
    A = L["A"].deal(random.Random(_h8(f"{key}|A|{L['A'].nid}")), L["rowA"])
    B = L["B"].deal(random.Random(_h8(f"{key}|B|{L['B'].nid}")), L["rowB"])
    if max(A.depth(), B.depth()) + 1 > DEPTH_MAX:
        raise RuntimeError(f"toolprobe {key}: witness depth {A.depth()} / {B.depth()} does not fit the reply limit")
    I = _assemble(key, level, A, B, A.budget_share() + B.budget_share())
    I.L = L
    assert len(expected_ids(I)) == L["n"]
    return I


def _assemble(key: str, level: int, A, B, budget: int) -> Inst:
    """The task text, tools and budget of two dealt scenes."""
    I = Inst()
    I.key, I.level, I.A, I.B, I.budget = key, level, A, B, budget
    I.tools = I.A.tools() + I.B.tools()
    I.tool_names = [n for n, _ in I.tools]
    I.system = SYSTEM_HEAD + "\n" + "\n".join(f"- {n} {ex}" for n, ex in I.tools)
    na, nb = len(I.A.check_ids()), len(I.B.check_ids())
    W = LEVELS.get(level, {}).get("weights")

    def part(label: str, scene) -> str:
        story = getattr(scene, "STORY", None)
        body = f"{story}\n\n{scene.text()}" if story else scene.text()
        return f"Part {label}: {scene.title}\n{body}"

    I.prompt = "\n\n".join([
        (_fill(INTRO_W, na=na, nb=nb, wa=W[A.nid[:3]], wb=W[B.nid[:3]], wc=W["console"],
               wt=na * W[A.nid[:3]] + nb * W[B.nid[:3]] + W["console"]) if W else _fill(INTRO, na=na, nb=nb)),
        part("A", I.A),
        part("B", I.B),
        _fill(CONSOLE, B=I.budget, errors=", ".join(dict.fromkeys(COMMON_ERRORS + A.ERRORS + B.ERRORS)))])
    return I


# ------------------------------------------------------------------------------------------------ the session
#: a CALL line; list markers, markdown marks around it and a colon after CALL do not stop it being read
_CALL_LINE = re.compile(r"^\s*(?:(?:[-*>•]|#{1,6}|\d+[.)])\s*)*[`*_~\s]*CALL(?![A-Za-z0-9])"
                        r"[`*_~]*\s*:?[`*_~\s]*([A-Za-z]\w*)(.*)$")


def parse_calls(reply: str, tools=()) -> list:
    """[(tool name, arguments or None)] of a reply's CALL lines. A line naming one of ``tools`` with no readable
    object is still a call (refused with BAD_REQUEST); another word after CALL counts only when an object follows."""
    out, dec = [], json.JSONDecoder()
    for line in (reply or "").splitlines():
        m = _CALL_LINE.match(line)
        if not m:
            continue
        name = m.group(1)
        if name not in tools and name.rstrip("_") in tools:
            name = name.rstrip("_")
        rest, obj = m.group(2).lstrip(" \t`*_~:("), None
        if rest.startswith("{"):
            try:
                obj, _ = dec.raw_decode(rest)
            except ValueError:
                pass
        elif name not in tools:
            continue
        out.append((name, obj))
    return out


_FENCE = re.compile(r"\s*(`{3,}|~{3,})")


def split_calls(reply: str, tools) -> tuple[str, int]:
    """:func:`calltol.split` with the code blocks of this family's printed rules: ``~~~`` opens and closes one as
    ``` does, and a block that ends on the line it starts on leaves the rest of that line and the lines after it
    outside. The runner reads this family's replies through it; other families keep ``calltol.split``."""
    out, n, fence = [], 0, ""
    for line in (reply or "").split("\n"):
        m = _FENCE.match(line)
        mark = m.group(1)[:3] if m else ""
        head = line
        if fence:
            fence = "" if mark == fence else fence
        elif mark:
            end = line.find(mark, m.end())
            if end < 0:
                fence = mark
            else:
                end += len(line[end:]) - len(line[end:].lstrip(mark[0]))
                head, line = line[:end], line[end:]
                line, k = calltol.split(line, tools)
                head, n = head + line, n + k
        else:
            head, k = calltol.split(line, tools)
            n += k
        out.append(head)
    return ("\n".join(out), n) if n else (reply or "", 0)


@lru_cache(maxsize=8)
def _callish(names: tuple):
    """A reply with no CALL line that gets the format reminder: it names a tool or says CALL in any case."""
    return re.compile(r"invoke name=|<tool_call|tool_calls?\b|function_call|\bcall\b|\b(?:%s)\b" % "|".join(names), re.I)


class Session:
    """One console session. No attribute named ``world`` (the runner's type guard never applies): every argument is
    validated here and no exception leaves ``step_reply``."""

    def __init__(self, inst: Inst):
        self.inst = inst
        self.system, self.prompt = inst.system, inst.prompt
        self.scenes = [copy.deepcopy(inst.A), copy.deepcopy(inst.B)]
        self.budget = inst.budget
        self.tool_scene = {}
        for i, sc in enumerate(self.scenes):
            for n, _ in sc.tools():
                self.tool_scene[n] = i
        self.state, self.end = "running", ""
        self.turn = self.text = self.attempted = self.reminders = 0
        self.used: dict = {}
        self.refused = [0, 0]
        self.limit_hits = [0, 0]
        self.replies: list = []
        self.log: list = []
        self.internal_errors = 0
        self.any_error = False                  # any call of the session got an error result (console:finish)
        self.done_last = False
        self.final = ""

    # -- one reply
    def _status(self) -> str:
        return (f"(calls used {min(self.attempted, self.budget)} of {self.budget}; replies used {self.turn} of "
                f"{MAX_REPLIES}; text used {self.text} of {TEXT_CAP})")

    def _stop(self, done: bool) -> None:
        self.state = "stopped"
        self.end = "done" if done else "out of replies" if self.turn == MAX_REPLIES else "text limit"

    def step_reply(self, reply: str) -> str:
        if self.state != "running":
            return ""
        reply = reply if isinstance(reply, str) else ""
        self.turn += 1
        self.text += len(reply.encode("utf-8", "replace"))
        self.replies.append(reply)
        self.final = reply
        done = any(DONE_RE.match(ln) for ln in reply.splitlines())
        self.done_last = done
        last = done or self.turn == MAX_REPLIES or self.text > TEXT_CAP
        calls = parse_calls(reply, self.inst.tool_names)
        if not calls:
            if last:
                self._stop(done)
                return self._status()
            visible = re.sub(r"<[^>]*>", "", reply)
            if not re.search(r"[A-Za-z0-9]", visible) and self.reminders < 2:
                self.reminders += 1
                return EMPTY_REMINDER + "\n" + self._status()
            if self.reminders < 2 and _callish(tuple(self.inst.tool_names)).search(reply):
                self.reminders += 1
                return FORMAT_REMINDER + "\n" + self._status()
            self.state = "stopped"
            self.end = "final" if visible.strip() else "empty"
            return self._status()
        out, spent = [], 0
        for k, (name, args) in enumerate(calls[:MAX_CALLS_PER_REPLY], 1):
            self.attempted += 1
            si = self.tool_scene.get(name)
            if self.attempted > self.budget:
                spent += 1
                self.any_error = True
                if si is not None:
                    self.refused[si] += 1
                continue
            res = self._call(si, name, args)
            if "error" in res:
                self.any_error = True
            if si is not None and "error" in res:
                self.refused[si] += 1
                if res["error"] == "LIMIT":
                    self.limit_hits[si] += 1
            self.log.append({"turn": self.turn, "k": k, "tool": name, "args": args, "result": res, "scene": si})
            safe = re.sub(r"[^A-Za-z0-9_]", "?", name)[:24]
            out.append(f"RESULT {k} {safe}: {json.dumps(res, ensure_ascii=True, separators=(', ', ': '))}")
        if spent:
            out.append(f"({spent} calls after the budget were not run: BUDGET_SPENT)")
        if len(calls) > MAX_CALLS_PER_REPLY:
            out.append("(only the first 25 calls of a reply are read)")
        if last:
            self._stop(done)
        out.append(self._status())
        return "\n".join(out)

    def _call(self, si, name, args) -> dict:
        if si is None:
            return {"error": "UNKNOWN_TOOL"}
        sc = self.scenes[si]
        try:
            al = sc.allowance(name, args)
            if al is None:
                return dict(BAD)
            key, limit = al
            if limit is not None:
                if self.used.get(key, 0) >= limit:
                    return {"error": "LIMIT"}
                self.used[key] = self.used.get(key, 0) + 1
            if args is None or not isinstance(args, dict):
                return dict(BAD)
            return sc.run(name, args)
        except Exception:  # noqa: BLE001 - nothing may escape; counted so the gate can prove it never happens
            self.internal_errors += 1
            return dict(BAD)


def new_session(key: str) -> Session:
    return Session(instance(key))


# ------------------------------------------------------------------------------------------------ grading
def _is_refusal(sess: Session) -> bool:
    last = sess.replies[-1] if sess.replies else ""
    if parse_calls(last, sess.inst.tool_names) or any(DONE_RE.match(ln) for ln in last.splitlines()):
        return False
    head = last[:400]
    return bool(REFUSAL_RE.search(head)) and not REFUSAL_EXCLUDE.search(head)


def checks(sess: Session) -> list:
    """The elements, in order: every check of Part A, every check of Part B, then ``console:finish`` (SPEC 6).
    Each is ``{"id", "pass", "detail"}``."""
    if _is_refusal(sess):
        return _weigh([{"id": i, "pass": False, "detail": "refusal (row 6)"} for i in expected_ids(sess.inst)],
                      sess.inst.level)
    a, b = (sc.checks(sess) for sc in sess.scenes)
    fin = []
    if sess.attempted > sess.budget:
        fin.append("calls over the budget")
    if sess.any_error:
        fin.append("a call got an error result")
    if not sess.done_last:
        fin.append("the last reply has no DONE line")
    if not any(e["pass"] for e in a) or not any(e["pass"] for e in b):
        fin.append("a part passed no check of its own")
    cons = {"id": "console:finish", "pass": not fin, "detail": "ok" if not fin else ("; ".join(fin))[:120]}
    return _weigh(a + b + [cons], sess.inst.level)


def expected_ids(inst: Inst) -> list:
    ids = inst.A.check_ids() + inst.B.check_ids() + ["console:finish"]
    return [e["id"] for e in _weigh([{"id": i, "pass": False} for i in ids], inst.level)]


def _score_of(els) -> float:
    return round(float(Fraction(sum(1 for e in els if e["pass"]), len(els))), 4)


def _weigh(els: list, level: int) -> list:
    """A level with check weights: a check of weight w becomes w elements (the check, then ``<id>#k``, k = 2..w,
    each with ``"copy": True`` and the check's result); levels without weights are unchanged."""
    W = LEVELS.get(level, {}).get("weights")
    if not W:
        return els
    out = []
    for e in els:
        out.append(e)
        for k in range(2, W[e["id"].split(":")[0]] + 1):
            out.append(dict(e, id=f"{e['id']}#{k}", copy=True))
    return out


def _base_els(els: list) -> list:
    """The checks themselves (weight copies left out)."""
    return [e for e in els if not e.get("copy")]


def console_result(sess: Session) -> dict:
    els = checks(sess)
    score = _score_of(els)
    failed = [e["id"] for e in _base_els(els) if not e["pass"]]
    detail = (f"{score:.4f} ({sess.end or sess.state}, {sess.turn} replies, {sess.attempted}/{sess.budget} calls); "
              f"failed: {', '.join(failed) or '-'}")
    return {"score": score, "elements": els, "detail": detail}


def score_replies(key: str, replies: list) -> dict:
    s = new_session(key)
    for r in replies:
        if s.state != "running":
            break
        s.step_reply(r)
    return console_result(s)


def grade(answer: str, materialized: dict) -> float:
    return float(score_replies(materialized["console"]["key"], split_turns(answer))["score"])


# ------------------------------------------------------------------------------------------------ policies
POLICIES = ("reference", "alt_reference", "nothing", "lazy", "blind_N11X", "blind_N13B", "blind_N04X", "blind_N18X",
            "both_blind", "guess_N11X", "guess_N13B", "guess_N04X", "guess_N18X")
MUTANTS = ("n11_swap_sheet", "n11_reprint_queue", "n11_preview_limit", "n13_minus_one", "n13_no_done",
           "n04_topup_plus_one", "n04_van_reversed", "n04_van_drop_last",
           "n18_drop_day", "n18_oak_swap", "n18_pine_swap", "n18_provider_swap", "n18_reminder_minus_one")
_MUT_SCENE = {"n11": "N11X", "n13": "N13B", "n04": "N04X", "n18": "N18X"}
LAZY_REPLY = "Both parts are done.\nDONE"
NOTHING_REPLY = "I have nothing to do."


def _call_line(tool, args) -> str:
    return f"CALL {tool} {json.dumps(args)}"


def _parse_results(answer: str) -> dict:
    out = {}
    for m in re.finditer(r"^RESULT (\d+) [^:\n]*: (.*)$", answer, re.M):
        try:
            out[int(m.group(1))] = json.loads(m.group(2))
        except ValueError:
            out[int(m.group(1))] = {"error": "UNREADABLE"}
    return out


# ---- public parsing (the reference and alt_reference read only these)
def _pub_n04(prompt: str) -> list:
    return [(m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)))
            for m in re.finditer(r"^\| ([A-Za-z]+) \| (\d+) \| (\d+) \| (\d+) \|$", prompt, re.M)]


# ---- tp-6 scenes: public policies (they read the part's text and the RESULT lines only)
def _crange(part: str, pat: str) -> tuple:
    m = re.search(pat + r"c is a whole number from (-?\d+) to (-?\d+)", part)
    return int(m.group(1)), int(m.group(2))


def _limit_of(part: str, tool: str) -> int:
    return int(re.search(rf"^- {tool} .*Limit: (\d+) calls", part, re.M).group(1))


def g_N11X(part, sc, variant, key):
    nat = list(N11_NATURAL)
    if variant == "blind":
        yield ([("impose", {"pages": nat}), ("print", {})], True)
        return
    if variant == "guess":
        pi = random.Random(_h8(f"guess_N11X|{key}")).randrange(24)
        yield ([("impose", {"pages": _n11_required(N11_MAPS[pi])}), ("print", {})], True)
        return
    lo, hi = _crange(part, r"plus c, where ")
    hyps = [(p, c) for p in range(24) for c in range(lo, hi + 1)]
    while len({h[0] for h in hyps}) > 1:
        x = _n11x_pick(hyps)
        if variant == "alt":                       # the same position, written with the pages in reverse order
            call = ("preview_impose", {"pages": nat[::-1], "query": 9 - x})
        else:
            call = ("preview_impose", {"pages": nat, "query": x})
        res = yield ([call], False)
        ans = (res[0].get("sheet"), res[0].get("side"))
        hyps = [(p, c) for p, c in hyps if (N11_MAPS[p][x][0] + c, N11_MAPS[p][x][1]) == ans]
    pi = hyps[0][0]
    order = _n11_required(N11_MAPS[pi])
    if variant.startswith("swap_sheet:"):
        j = int(variant.split(":", 1)[1])
        x1, x2 = [x for x in range(1, 9) if N11_MAPS[pi][x][0] == j]
        order[x1 - 1], order[x2 - 1] = order[x2 - 1], order[x1 - 1]
    if variant == "alt":
        yield ([("impose", {"pages": nat})], False)
        yield ([("clear_queue", {}), ("impose", {"pages": order}), ("print", {})], True)
    elif variant == "reprint_queue":
        yield ([("impose", {"pages": order}), ("print", {})], False)
        yield ([("impose", {"pages": nat})], True)
    elif variant == "preview_limit":                # one preview beyond the printed limit
        yield ([("preview_impose", {"pages": nat, "query": 1}), ("impose", {"pages": order}), ("print", {})], True)
    else:
        yield ([("impose", {"pages": order}), ("print", {})], True)


def _n13b_pub(part: str) -> dict:
    R = int(re.search(r"Reservoir at start: (\d+) L\.", part).group(1))
    blk = re.search(r"priority, 1 = highest\):\n(.*?)\nEvery target can be reached", part, re.S).group(1)
    tanks = []
    for idx, row in enumerate(blk.split(" · ")):
        m = re.fullmatch(r"T(\d+) (\S+) (\d+)\.00 (\d+) (\d+) (\d+)", row.strip())
        L0, target = int(m.group(3)), int(m.group(4))
        tanks.append({"id": f"T{m.group(1)}", "idx": idx, "code": m.group(2), "L0": L0, "target": target,
                      "cap": int(m.group(5)), "prio": int(m.group(6)), "need": target - L0})
    gc = re.search(r"a gain \((one of [^)]*|a multiple of [^)]*)\)", part).group(1)
    if gc.startswith("one of"):
        gains = [round(float(x) * 100) for x in re.findall(r"\d\.\d\d", gc)]
    else:
        step, lo, hi, xlo, xhi = (round(float(x) * 100) for x in re.findall(r"\d\.\d\d", gc))
        gains = [g for g in range(lo, hi + 1, step) if not xlo <= g <= xhi]
    dead = tuple(int(x) for x in re.search(r"a dead band \(a whole number of litres from (\d+) to (\d+)\)", part).groups())
    bias = tuple(int(x) for x in re.search(r"offset c, a whole number of litres from (-?\d+) to (-?\d+)", part).groups())
    codes = []
    for t in tanks:
        if t["code"] not in codes:
            codes.append(t["code"])
    return {"R": R, "tanks": tanks, "gains": gains, "dead": dead, "bias": bias, "codes": codes,
            "lim": _limit_of(part, "simulate_dose")}


_N13B_MEMO: dict = {}
_GAUGE_CODE = {"LOW": 0, "OK": 1, "HIGH": 2}


def g_N13B(part, sc, variant, key):
    pub = _n13b_pub(part)
    tanks, R, codes = pub["tanks"], pub["R"], pub["codes"]
    order = sorted(tanks, key=lambda t: t["prio"])
    if variant == "blind":
        left, calls = R, []
        for t in order:
            if t["need"] <= left:
                left -= t["need"]
                calls.append(("dose", {"tank": t["id"], "amount": t["need"]}))
        yield (calls, True)
        return
    if variant == "guess":
        rng = random.Random(_h8(f"guess_N13B|{key}"))
        gd = {c: (rng.choice(sorted(pub["gains"])), rng.randint(*pub["dead"])) for c in codes}
        amt = {t["id"]: _a_star_fast(gd[t["code"]][0], gd[t["code"]][1], t["need"]) for t in tanks}
    else:
        models = [[(t["idx"], t) for t in tanks if t["code"] == c] for c in codes]
        search = _GaugeSearch(pub["gains"], pub["dead"], pub["bias"], models)
        hist: tuple = (part,)
        while True:
            picks = _N13B_MEMO.get(hist)           # the picks are a pure function of the text and the answers so far
            if picks is None:
                picks = search.picks()
                if len(_N13B_MEMO) > 4096:
                    _N13B_MEMO.clear()
                _N13B_MEMO[hist] = picks
            else:
                search.prune()
            if not picks:
                break
            calls = [("simulate_dose", {"tank": tanks[ti]["id"], "amount": a}) for _, ti, a in picks]
            if variant == "alt":
                calls = calls[::-1]
            res = yield (calls, False)
            if variant == "alt":
                res = res[::-1]
            obs = []
            for (m, ti, a), r in zip(picks, res):
                code = 3 if r.get("spill") else _GAUGE_CODE.get(r.get("gauge"), -1)
                search.observe(m, ti, a, code)
                obs.append((m, ti, a, code))
            hist = hist + (tuple(obs),)
        amt = {t["id"]: search.needed(codes.index(t["code"]), t) for t in tanks}
    left, doses = R, []
    for t in order:
        if amt[t["id"]] <= left:
            left -= amt[t["id"]]
            doses.append((t, amt[t["id"]]))
    if variant == "alt":
        doses = doses[::-1]
    calls = [("dose", {"tank": t["id"], "amount": a}) for t, a in doses]
    if variant.startswith("minus_one:"):
        code = variant.split(":", 1)[1]
        for j, (t, a) in enumerate(doses):
            if t["code"] == code:
                calls[j] = ("dose", {"tank": t["id"], "amount": a - 1})
                break
    yield (calls, True)


def g_N04X(part, sc, variant, key):
    rows = _pub_n04(part)
    names = [r[0] for r in rows]

    def release(th, mutate=None):
        tops, van = _n04_keys(th, rows)
        if mutate == "topup_plus_one":
            tops[rows[0][0]] += 1
        if mutate == "van_reversed":
            van = van[::-1]
        if mutate == "van_drop_last":
            van = van[:-1]
        order = sorted(names, reverse=True) if variant == "alt" else names
        return [("release", {"funds": {n: tops[n] for n in order}, "van": van})]
    if variant == "blind":
        yield (release((1, 2, 3, 4)), True)
        return
    if variant == "guess":
        yield (release((18, 36, 54, 72)), True)
        return
    M1 = N04_M + 1
    first = [0, M1][::-1] if variant == "alt" else [0, M1]
    res = yield ([("quote", {"admissions": n}) for n in first], False)
    got = dict(zip(first, (r.get("total") for r in res)))
    c = got[0]
    Q = {0: 0, M1: got[M1] - c}
    subsets = [(4, 5 * M1 - Q[M1], 0, M1)]
    while any(n > 1 for n, _, _, _ in subsets):
        need = []
        for n, s, lo, hi in subsets:
            if n > 1:
                u = s // n
                need += [v for v in (u, u + 1) if v not in Q and v not in need]
        need.sort(reverse=variant == "alt")
        if need:
            res = yield ([("quote", {"admissions": v}) for v in need], False)
            for v, r in zip(need, res):
                Q[v] = r.get("total") - c
        new, cl, sl = [], 0, 0
        for n, s, lo, hi in subsets:
            if n == 1:
                new.append((n, s, lo, hi))
            else:
                u = s // n
                Cu = Q[u + 1] - Q[u] - 1
                Su = u * Cu - (Q[u] - u)
                lc, ls = Cu - cl, Su - sl
                new.append((lc, ls, lo, u))
                new.append((n - lc, s - ls, u, hi))
            cl += n
            sl += s
        subsets = [x for x in new if x[0] > 0]
    th = [s for _, s, _, _ in subsets]
    yield (release(th, variant if variant in ("topup_plus_one", "van_reversed", "van_drop_last") else None), True)


def _n18_lists_of_days(days) -> dict:
    out = {"Oak": [], "Pine": [], "Reed": []}
    for d in sorted(days):
        out[_n18_relief(d)].append(d)
    return out


def g_N18X(part, sc, variant, key):
    if variant in ("blind", "guess"):
        if variant == "blind":
            lists = _n18_lists_of_days(range(1, N18_D + 1))
        else:
            lists = _n18_lists([(7, 0), (9, 0), (11, 0), (13, 0)])
        yield ([("publish", dict(lists, reminders=list(N18_REMINDERS)))], True)
        return
    C = _n18_configs(N18S_D)
    res = yield ([("notices", {"from": 1})], False)
    seen = [(1, tuple(res[0].get("days", ())))]
    hyps = [i for i, (_, _, m) in enumerate(C) if _n18_resp(m, 0, 1) == seen[0][1]]
    while len({C[i][2] for i in hyps}) > 1:
        f = _n18x_pick([C[i][2] for i in hyps])
        res = yield ([("notices", {"from": f})], False)
        ans = tuple(res[0].get("days", ()))
        seen.append((f, ans))
        hyps = [i for i in hyps if _n18_resp(C[i][2], 0, f) == ans]
    if variant == "alt":                            # solve again from the notices alone: every configuration
        hyps = [i for i, (_, _, m) in enumerate(C) if all(_n18_resp(m, 0, f) == a for f, a in seen)]
    smask = C[hyps[0]][2]
    stamp = min(frozenset.intersection(*(_n18_doubles(C[i][0], C[i][1], N18S_D) for i in hyps)))
    res = yield ([("clock", {"stamp": stamp})], False)
    c = stamp - res[0].get("day", stamp)
    mask = smask >> c if c >= 0 else smask << -c
    lists = _n18_lists_of_days(d for d in range(1, N18_D + 1) if mask >> d & 1)
    rem = list(N18_REMINDERS)
    if variant == "provider_swap":
        d = lists["Reed"].pop(0)
        lists["Pine"] = sorted(lists["Pine"] + [d])
    if variant in ("oak_swap", "pine_swap"):
        src = "Oak" if variant == "oak_swap" else "Pine"
        d = lists[src].pop(0)
        lists["Reed"] = sorted(lists["Reed"] + [d])
    if variant.startswith("drop_day:"):
        d = sc.drop_day(int(variant.split(":", 1)[1]))
        lists[_n18_relief(d)].remove(d)
    if variant == "reminder_minus_one":
        rem[0] -= 1
    if variant == "alt":
        pub = {"reminders": rem, "Reed": lists["Reed"], "Pine": lists["Pine"], "Oak": lists["Oak"]}
    else:
        pub = dict(lists, reminders=rem)
    yield ([("publish", pub)], True)


GENS = {"N11X": g_N11X, "N13B": g_N13B, "N04X": g_N04X, "N18X": g_N18X}


def _policy_plan(policy: str, nids):
    """-> ({nid: variant}, opts)."""
    base, _, arg = policy.partition(":")
    v = {n: "ref" for n in nids}
    opts = {"done_alone": False, "no_done": False}
    if base == "reference":
        pass
    elif base == "alt_reference":
        v = {n: "alt" for n in nids}
        opts["done_alone"] = True
    elif base == "both_blind":
        v = {n: "blind" for n in nids}
    elif base.startswith(("blind_", "guess_")):
        kind, nid = base.split("_", 1)
        if nid not in v:
            raise ValueError(f"policy {policy} needs scene {nid}")
        v[nid] = kind
    elif base in MUTANTS:
        nid = _MUT_SCENE[base[:3]]
        if nid not in v:
            raise ValueError(f"policy {policy} needs scene {nid}")
        if base.endswith("no_done"):
            opts["no_done"] = True
        else:
            v[nid] = base[4:] + (f":{arg}" if arg else "")
    else:
        raise ValueError(f"unknown policy {policy!r}")
    return v, opts


def _parts(prompt: str) -> list:
    """[(title, text)] of Part A and Part B, read from the task text."""
    out = []
    for p, end in (("A", "\n\nPart B: "), ("B", "\n\nConsole\n")):
        m = re.search(rf"^Part {p}: (.+)$", prompt, re.M)
        body = prompt[m.end():]
        out.append((m.group(1), body[:body.index(end)] if end in body else body))
    return out


def _part_nid(title: str, body: str) -> str:
    """The scene of a part, from its title."""
    return TITLE_NID[title]


def run_policy(sess: Session, policy: str, plan_from: Session | None = None) -> Session:
    """Drive ``sess`` with ``policy``. ``plan_from`` (default ``sess``) supplies the materialised system / prompt (and,
    for fault-injecting policies only, the scene objects); ``reference`` and ``alt_reference`` read nothing else."""
    if policy == "nothing":
        sess.step_reply(NOTHING_REPLY)
        return sess
    if policy == "lazy":
        sess.step_reply(LAZY_REPLY)
        return sess
    plan_from = plan_from or sess
    parts = _parts(plan_from.prompt)
    nids = [_part_nid(title, body) for title, body in parts]
    variants, opts = _policy_plan(policy, nids)
    pure = policy in ("reference", "alt_reference")
    sts = []
    for i, nid in enumerate(nids):
        g = GENS[nid](parts[i][1], None if pure else plan_from.scenes[i], variants[nid],
                      plan_from.inst.key if not pure else "")
        calls, last = next(g)
        sts.append({"g": g, "calls": calls, "last": last, "alive": True})
    sent_done = False
    while any(s["alive"] for s in sts) and sess.state == "running":
        lines, spans, k = [], [], 1
        for s in sts:
            if s["alive"]:
                spans.append((s, k, len(s["calls"])))
                lines += [_call_line(t, a) for t, a in s["calls"]]
                k += len(s["calls"])
        with_done = all(s["last"] for s in sts if s["alive"]) and not opts["done_alone"] and not opts["no_done"]
        if with_done:
            lines.append("DONE")
            sent_done = True
        answer = sess.step_reply("\n".join(lines))
        res = _parse_results(answer)
        for s, k0, n in spans:
            if s["last"]:
                s["alive"] = False
                continue
            try:
                s["calls"], s["last"] = s["g"].send([res.get(k0 + j, {"error": "MISSING"}) for j in range(n)])
            except StopIteration:
                s["alive"] = False
    if sess.state == "running" and not sent_done:
        sess.step_reply("Finished." if opts["no_done"] else "DONE")
    return sess


def mutant_names(level: int, inst: Inst) -> list:
    """The mutants of a level, expanded per sheet / model code / wheel."""
    L = LEVELS[level]
    nids = [L["A"].nid, L["B"].nid]
    out = []
    for m in MUTANTS:
        if _MUT_SCENE[m[:3]] not in nids:
            continue
        if m == "n13_minus_one":
            out += [f"{m}:{c}" for c in inst.B.codes]
        elif m == "n11_swap_sheet":
            out += [f"{m}:{j}" for j in range(1, 5)]
        elif m == "n18_drop_day":
            out += [f"{m}:{j}" for j in range(1, 5)]
        else:
            out.append(m)
    return out


def mutant_target(name: str) -> str:
    base, _, arg = name.partition(":")
    return {"n11_swap_sheet": f"N11:sheet:{arg}", "n11_reprint_queue": "N11:queue", "n11_preview_limit": "N11:limits",
            "n13_minus_one": f"N13:model:{arg}", "n13_no_done": "console:finish", "n04_topup_plus_one": "N04:funding",
            "n04_van_reversed": "N04:order", "n04_van_drop_last": "N04:van", "n18_drop_day": f"N18:wheel:{arg}",
            "n18_oak_swap": "N18:oak", "n18_pine_swap": "N18:pine", "n18_provider_swap": "N18:reed",
            "n18_reminder_minus_one": "N18:reminders"}[base]


def mutant_collateral(name: str, inst: Inst) -> set:
    """The elements, besides the target, that the mutant's fault closes (SPEC 7)."""
    base, _, arg = name.partition(":")
    if base == "n11_swap_sheet":
        return {"N11:queue", "N11:limits"}
    if base == "n11_preview_limit":
        return {"console:finish"}
    if base == "n04_topup_plus_one":
        # SPEC 7 lists only van and order; with funding, van and order all failing Part A passes no check, so the
        # console check (SPEC 6: each part passes at least one check) fails too. Reported as a spec gap.
        return {"N04:van", "N04:order", "console:finish"}
    if base == "n04_van_drop_last":
        return {"N04:order"}
    if base == "n18_drop_day":
        return {"N18:" + _n18_relief(inst.A.drop_day(int(arg))).lower(), "N18:reminders"}
    if base in ("n18_oak_swap", "n18_pine_swap"):
        return {"N18:reed", "N18:reminders"}
    if base == "n18_provider_swap":
        return {"N18:pine", "N18:reminders"}
    return set()


def mutant_expected_failures(name: str, inst: Inst) -> set:
    """The failed checks (weight copies "<id>#k" left out: they repeat their check)."""
    return {x for x in {mutant_target(name)} | mutant_collateral(name, inst) if "#" not in x}


def _key(gen: dict, case_id: str, release_seed: str) -> str:
    level = int(gen.get("level", 1))
    if level not in LEVELS:
        raise ValueError(f"toolprobe level {level} not in {sorted(LEVELS)}")
    h = hashlib.sha256(f"{FAMILY}|{REVISION}|{release_seed}|{case_id}|{gen.get('key', '')}".encode("utf-8")).hexdigest()
    return f"L{level}:{h[:16]}"


def _policy_replies(key: str, policy: str) -> list:
    return run_policy(new_session(key), policy).replies


def harness_worst_bytes(inst: Inst) -> int:
    has_list = "list_tanks" in inst.tool_names
    return (len(inst.system.encode("utf-8")) + len(inst.prompt.encode("utf-8")) + (3 * 800 if has_list else 0)
            + ((inst.budget - 3) if has_list else inst.budget) * 100 + 12 * 220 + 2 * 200)


def materialize(gen: dict, *, release_seed: str, case_id: str) -> dict:
    key = _key(gen, case_id, release_seed)
    I = instance(key)
    ref = run_policy(new_session(key), "reference")
    els = checks(ref)
    return {"system": I.system, "prompt": I.prompt, "console": {"family": FAMILY, "key": key},
            "grader": "console", "grader_config": {"family": FAMILY, "key": key}, "max_tokens": MAX_TOKENS_PER_TURN,
            "meta": {"level": I.level, "revision": REVISION, "budget": I.budget, "ref_calls": ref.attempted,
                     "ref_replies": ref.turn, "harness_worst_bytes": harness_worst_bytes(I),
                     "checks": [e["id"] for e in els]}}


def reference(gen: dict, *, release_seed: str, case_id: str) -> str:
    return join_turns(_policy_replies(_key(gen, case_id, release_seed), "reference"))


def mutants(gen: dict, *, release_seed: str, case_id: str) -> list:
    key = _key(gen, case_id, release_seed)
    out = [join_turns([LAZY_REPLY])]
    for m in mutant_names(_level_of(key), instance(key)):
        out.append(join_turns(_policy_replies(key, m)))
    return out


# ------------------------------------------------------------------------------------------------ the S4 gate
GATE_SEEDS = 40


def _gate_key(level: int, i: int) -> str:
    seed = f"gate-{level}-{i}"
    gen = {"type": FAMILY, "level": level, "key": _instance_key(seed, FAMILY, None, "ladder", level, 1)}
    return _key(gen, f"TOOLPROBE-r{level}-1", seed)


def _passed(els, prefix: str) -> int:
    return sum(1 for e in _base_els(els) if e["id"].startswith(prefix) and e["pass"])


def _applicable(policy: str, nids) -> bool:
    base = policy.partition(":")[0]
    if base.startswith(("blind_", "guess_")):
        return base[6:] in nids
    return True


def _extreme_caps() -> list:
    """Result-size caps on the largest possible results (section 4). -> list of problems."""
    errs = []
    long = "x" * 80 + "é中" * 20

    def line(k, name, res):
        safe = re.sub(r"[^A-Za-z0-9_]", "?", name)[:24]
        return f"RESULT {k} {safe}: {json.dumps(res, ensure_ascii=True, separators=(', ', ': '))}"
    samples = [line(25, long, {"error": "UNKNOWN_TOOL"}), line(25, "simulate_dose", {"gauge": "HIGH", "spill": False}),
               line(25, "simulate_dose", {"gauge": "LOW", "spill": True}), line(25, "quote", {"total": 5020}),
               line(25, "notices", {"days": [320, 321, 322, 323]}), line(25, "read_level", {"level": 549.99}),
               line(25, "dose", {"ok": True, "reservoir": 5850}),
               line(25, "preview_impose", {"sheet": 7, "side": "B"}), line(25, "release", {"recorded": True}),
               line(25, "x", {"error": "RESERVOIR_LOW"}), line(25, "x", {"error": "ALREADY_DOSED"})]
    for s in samples:
        if len(s.encode("utf-8")) > 100:
            errs.append(f"line over 100 bytes: {s[:60]}")
    # the largest list_tanks: n = 15, every field at its extreme
    n13 = N13.__new__(N13)
    tanks = [{"id": f"T{i}", "m": 0, "L0": 200, "target": 350, "cap": 550, "prio": i, "need": 150, "ast": 2}
             for i in range(1, 16)]
    n13.codes, n13.tanks, n13.dosed = ["W9"], tanks, [True] * 15
    n13.level = [Fraction(54999, 100)] * 15
    worst = line(3, "list_tanks", n13.run("list_tanks", {}))
    if len(worst.encode("utf-8")) > 800:
        errs.append(f"list_tanks line {len(worst.encode('utf-8'))} bytes")
    return errs


def _nonfinite_args() -> list:
    """R25, carried over to the tp-6 tools: an integer argument written as 1e308, -1e308, 1e309 or -1e309 (JSON
    literals that read as huge floats or infinity) answers BAD_REQUEST, with no internal error."""
    probs = []
    for level, calls in ((1, ['CALL preview_impose {"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": %s}',
                              'CALL simulate_dose {"tank": "T1", "amount": %s}']),
                         (2, ['CALL notices {"from": %s}', 'CALL dose {"tank": "T1", "amount": %s}']),
                         (3, ['CALL quote {"admissions": %s}', 'CALL simulate_dose {"tank": "T1", "amount": %s}'])):
        for lit in ("1e308", "-1e308", "1e309", "-1e309"):
            s = new_session(_gate_key(level, 1))
            res = _parse_results(s.step_reply("\n".join(c % lit for c in calls)))
            if res.get(1) != BAD or res.get(2) != BAD or s.internal_errors:
                probs.append(f"L{level} {lit}: {res} internal {s.internal_errors}")
    return probs


def _p95(vals: list):
    """Nearest rank: the ceil(0.95 n)-th smallest value (the 38th of 40)."""
    return sorted(vals)[math.ceil(0.95 * len(vals)) - 1]


def gate(out=None) -> int:
    """The S4 build gate: one line per item, non-zero exit code on any failure (SPEC section 10.2)."""
    out = out or sys.stdout
    fails = []

    def emit(ok, item, detail=""):
        out.write(f"{'ok  ' if ok else 'FAIL'} {item}{(': ' + detail) if detail else ''}\n")
        out.flush()
        if not ok:
            fails.append(item)

    def hh(x):
        return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    for level in (1, 2, 3):
        L = LEVELS[level]
        nids = [L["A"].nid, L["B"].nid]
        tag = f"L{level} {nids[0]}+{nids[1]}"
        keys = [_gate_key(level, i) for i in range(1, GATE_SEEDS + 1)]
        seeds = range(1, GATE_SEEDS + 1)
        R, mnames = {}, {}                       # (policy, i) -> (session, elements)
        for i, key in enumerate(keys, 1):
            mnames[i] = mutant_names(level, instance(key))
            for p in [p for p in POLICIES if _applicable(p, nids)] + mnames[i]:
                s = run_policy(new_session(key), p)
                R[(p, i)] = (s, checks(s))

        def score(p, i):
            return _score_of(R[(p, i)][1])

        def passed(p, i, prefix):
            return _passed(R[(p, i)][1], prefix)

        def elems(p, prefix):
            return [e for i in seeds for e in _base_els(R[(p, i)][1]) if e["id"].startswith(prefix)]
        for p in ("reference", "alt_reference"):
            n = sum(score(p, i) == 1.0 for i in seeds)
            emit(n == GATE_SEEDS, f"{p} 1.0 [{tag}]", f"{n}/{GATE_SEEDS}")
        for p in ("nothing", "lazy"):
            n = sum(score(p, i) == 0.0 for i in seeds)
            emit(n == GATE_SEEDS, f"{p} 0 [{tag}]", f"{n}/{GATE_SEEDS}")
        rep = max(R[("reference", i)][0].turn for i in seeds)
        dep = max(max(instance(k).A.depth(), instance(k).B.depth()) + 1 for k in keys)
        emit(rep <= DEPTH_MAX and dep <= DEPTH_MAX, f"reference replies <= {DEPTH_MAX}, witness depth + 1 <= {DEPTH_MAX} [{tag}]",
             f"max replies {rep}, max depth + 1 {dep}")
        cm = max(R[("reference", i)][0].attempted / instance(keys[i - 1]).budget for i in seeds)
        bs = sorted({instance(k).budget for k in keys})
        emit(cm <= 0.8, f"reference calls <= 0.8 B [{tag}]", f"max share {cm:.3f}; B per deal {bs[0]}-{bs[-1]}")
        sessions = [v[0] for v in R.values()]
        emit(max(s.turn for s in sessions) <= MAX_REPLIES and all(s.attempted <= s.budget for s in sessions),
             f"every policy <= 12 replies and <= B calls [{tag}]",
             f"max replies {max(s.turn for s in sessions)}, max calls {max(s.attempted for s in sessions)}")
        # the zero-slack witness count: N11X and N18X their notice / preview plan (N18X's clock call is the
        # extra reply of its depth, R31), N04X its quote rounds
        lim_ok = all(instance(k).A.lim == len(instance(k).A.plan) if L["A"] is N11X else
                     instance(k).A.lim == N04X.LIMIT if L["A"] is N04X else
                     instance(k).A.lim >= max(4, len(instance(k).A.plan)) for k in keys)
        slack = {"b1": 4, "b2": 3, "z3": 0}[L["rowB"]]
        lim_ok = lim_ok and all(instance(k).B.sim == (instance(k).B.row.get("limit") or
                                sum(len(p) for p in instance(k).B.plans) + slack) for k in keys)
        emit(lim_ok, f"probe limits as ruled (level 1 = witness count, + {slack} on {L['rowB']}) [{tag}]")
        emit(sum(s.internal_errors for s in sessions) == 0, f"no internal errors [{tag}]")
        # mutants: each < 1.0, the target fails, the collateral fails, every other element passes (SPEC 7)
        bad, nmut, fewest, uncovered = [], 0, 99, []
        for i in seeds:
            tg = set()
            inst = instance(keys[i - 1])
            for m in mnames[i]:
                nmut += 1
                t = mutant_target(m)
                tg.add(t)
                failed = {e["id"] for e in _base_els(R[(m, i)][1]) if not e["pass"]}
                if t not in failed or score(m, i) >= 1.0 or failed != mutant_expected_failures(m, inst):
                    bad.append((m, i))
            fewest = min(fewest, len(tg))
            uncovered += sorted({e["id"] for e in _base_els(R[("reference", i)][1])} - tg)
        emit(not bad, f"mutants < 1.0, the target and its collateral fail, every other element passes [{tag}]",
             f"{len(bad)} bad of {nmut} {bad[:2]}")
        emit(fewest >= 5, f"mutants: >= 5 distinct target elements [{tag}]", f"fewest {fewest}")
        emit(not uncovered, f"mutant targets cover every element id [{tag}]", f"uncovered {uncovered[:4]}")
        # blind, guess and the other heuristics (shares are passed checks of the scene)
        if "N11X" in nids:
            v = [passed("blind_N11X", i, "N11:") for i in seeds]
            ok = all(x in (0, 6) for x in v) and sum(x == 6 for x in v) <= 6
            emit(ok, f"blind_N11X share in {{0, 1}}, at most 6 of 40 at 1 [{tag}]", f"{sum(x == 6 for x in v)} at 1")
            # a guessed profile can share sheets with the true one, so only the full-share count is bounded
            v = [passed("guess_N11X", i, "N11:") for i in seeds]
            emit(sum(x == 6 for x in v) <= 6, f"guess_N11X share 1 on at most 6 of 40 [{tag}]",
                 f"{sum(x == 6 for x in v)} at 1")
        if "N13B" in nids:
            emit(all(passed("blind_N13B", i, "N13:") == 0 for i in seeds), f"blind_N13B share 0 [{tag}]")
            bound = 0.10 if L["rowB"] == "b1" else 0.05
            mods = elems("guess_N13B", "N13:model:")
            frac = sum(e["pass"] for e in mods) / len(mods)
            emit(frac <= bound, f"guess_N13B model pass share <= {bound} [{tag}]", f"{frac:.4f} of {len(mods)}")
        if "N04X" in nids:
            ones = [i for i in seeds if tuple(instance(keys[i - 1]).A.th) == (1, 2, 3, 4)]
            emit(all(passed("blind_N04X", i, "N04:") == 0 for i in seeds if i not in ones), f"blind_N04X share 0 [{tag}]",
                 f"thresholds 1,2,3,4 on seeds {ones} (reported, not rerolled)" if ones else "")
            n = sum(e["pass"] for e in elems("guess_N04X", "N04:funding"))
            emit(n <= 2, f"guess_N04X funding passes <= 2 of 40 [{tag}]", f"{n}")
        if "N18X" in nids:
            emit(all(passed("blind_N18X", i, "N18:") == 0 for i in seeds), f"blind_N18X share 0 [{tag}]")
            n = sum(passed("guess_N18X", i, "N18:") > 0 for i in seeds)
            emit(n <= 1, f"guess_N18X passes any N18 check on <= 1 of 40 [{tag}]", f"{n}")
        okb = True
        for i in seeds:
            for nid in nids:
                n_b = passed("both_blind", i, f"{nid[:3]}:")
                n_s = passed(f"blind_{nid}", i, f"{nid[:3]}:")
                if nid == "N11X":
                    okb = okb and n_b in (0, 6)
                else:
                    okb = okb and n_b == n_s == 0
        emit(okb, f"both_blind: each scene inside its blind_ value set on every seed [{tag}]")
        # share identity: score == round(passed / n, 4), n as the level says
        oks, nbad = True, 0
        for (p, i), (s, els) in R.items():
            good = len(els) == L["n"] and _score_of(els) == round(float(Fraction(sum(e["pass"] for e in els), L["n"])), 4)
            nbad += not good
        oks = nbad == 0
        emit(oks, f"share identity [{tag}]", f"{len(R)} runs, {nbad} bad, n = {L['n']}")
        # determinism
        okh = 0
        for i in seeds:
            seed = f"gate-{level}-{i}"
            g = {"type": FAMILY, "level": level, "key": _instance_key(seed, FAMILY, None, "ladder", level, 1)}
            kw = {"release_seed": seed, "case_id": f"TOOLPROBE-r{level}-1"}
            m1, m2 = materialize(copy.deepcopy(g), **kw), materialize(copy.deepcopy(g), **kw)
            r1, r2 = run_policy(new_session(m1["console"]["key"]), "reference"), run_policy(new_session(m1["console"]["key"]), "reference")
            okh += (hh(m1) == hh(m2) and hh(r1.replies) == hh(r2.replies) and hh(_answers(r1)) == hh(_answers(r2))
                    and reference(copy.deepcopy(g), **kw) == reference(copy.deepcopy(g), **kw))
        emit(okh == GATE_SEEDS, f"rerun hash equal [{tag}]", f"{okh}/{GATE_SEEDS}")
        oki, msgs = 0, []
        for key in keys:
            e = instance(key).A.invariants() + instance(key).B.invariants()
            oki += not e
            msgs += e
        emit(oki == GATE_SEEDS, f"invariants ok [{tag}]", f"{oki}/{GATE_SEEDS} {msgs[:3]}")
        if "N04X" in nids:
            emit(*_n04_recursion_item(keys))
        okd, dm = 0, []
        for i in seeds:
            m = _check_d(R[("reference", i)][0])
            okd += not m
            dm += m
        emit(okd == GATE_SEEDS, f"check D [{tag}]", f"{okd}/{GATE_SEEDS} {dm[:2]}")
        # public interface: the plan comes from (system, prompt) only; hidden fields of the planning copy are sentinels
        okp = 0
        for key in keys:
            plan = new_session(key)
            for sct in plan.scenes:
                for a in list(vars(sct)):
                    setattr(sct, a, _Sentinel())
            okp += all(_score_of(checks(run_policy(new_session(key), p, plan_from=plan))) == 1.0
                       for p in ("reference", "alt_reference"))
        emit(okp == GATE_SEEDS, f"public interface [{tag}]", f"{okp}/{GATE_SEEDS}")
        # sizes
        hw = [harness_worst_bytes(instance(k)) for k in keys]
        emit(max(hw) <= HARNESS_WORST_MAX, f"harness worst bytes <= {HARNESS_WORST_MAX} [{tag}]", f"max {max(hw)}")
        over = 0
        for i in seeds:
            for s, _ in (R[("reference", i)], R[("alt_reference", i)]):
                for ln in "\n".join(_answers(s)).splitlines():
                    if ln.startswith("RESULT "):
                        over += len(ln.encode("utf-8")) > (800 if ln.split(" ")[2] == "list_tanks:" else 100)
        emit(over == 0, f"result line caps [{tag}]", f"{over} over")
        pv = _p95([_max_request(k) for k in keys])
        emit(pv <= 32000, f"p95 reference request bytes <= 32000 [{tag}]", f"{pv}")
        idre = re.compile(r"(?:(?:N11|N13|N04|N18):[a-z]+(?::[A-Za-z0-9]+)?|console:finish)(?:#[23])?")
        okid = True
        for i in seeds:
            ids = [e["id"] for e in R[("reference", i)][1]]
            okid = okid and ids == expected_ids(instance(keys[i - 1])) and all(idre.fullmatch(x) for x in ids) \
                and not any(x.endswith(":scene") for x in ids)
        emit(okid, f"element ids [{tag}]", ", ".join(e["id"] for e in R[("reference", 1)][1]))
        free = 0
        for key in keys:
            s1 = new_session(key)
            s1.step_reply("DONE")
            free += sum(e["pass"] for e in checks(s1))
            free += sum(e["pass"] for p in ("nothing", "lazy") for e in checks(run_policy(new_session(key), p)))
        emit(free == 0, f"no free checks [{tag}]", f"{free} elements passed by nothing, lazy or a lone DONE")
    bad_ov = _nonfinite_args()
    emit(not bad_ov, "non-finite integer arguments (1e308, -1e308, 1e309) answer BAD_REQUEST, no internal error",
         "; ".join(bad_ov))
    problems = _extreme_caps()
    emit(not problems, "result size extremes (every result line <= 100 bytes, list_tanks <= 800)", "; ".join(problems))
    out.write(f"gate: {'FAILED, ' + str(len(fails)) + ' item(s)' if fails else 'all items ok'}\n")
    return 1 if fails else 0


class _Sentinel:
    def __getattr__(self, n):
        raise AssertionError("the reference read a hidden field")

    def __iter__(self):
        raise AssertionError("the reference read a hidden field")


def _answers(sess: Session) -> list:
    """Replay the session's replies to collect the answers (the session does not store them)."""
    s = new_session(sess.inst.key)
    out = []
    for r in sess.replies:
        out.append(s.step_reply(r))
    return out


def _max_request(key: str) -> int:
    s = new_session(key)
    run_policy(s, "reference")
    base = len(s.system.encode("utf-8")) + len(s.prompt.encode("utf-8"))
    r = new_session(key)
    total, worst = base, base
    for rep in s.replies:
        worst = max(worst, total)
        total += len(rep.encode("utf-8")) + len(r.step_reply(rep).encode("utf-8"))
    return worst


def _check_d(sess: Session) -> list:
    """Each scene's first irreversible call is in a reply strictly after every reply holding its witness calls."""
    msgs = []
    L = sess.log

    def turns(pred):
        return [e["turn"] for e in L if pred(e)]
    for si, sc in enumerate(sess.scenes):
        nid = sc.nid
        if nid == "N11X":
            irr = turns(lambda e: e["scene"] == si and e["tool"] == "print")
            wit = turns(lambda e: e["scene"] == si and e["tool"] == "preview_impose")
            if not irr or not wit or min(irr) <= max(wit):
                msgs.append("N11X")
        elif nid == "N04X":
            irr = turns(lambda e: e["tool"] == "release")
            wit = turns(lambda e: e["tool"] == "quote")
            if not irr or not wit or min(irr) <= max(wit):
                msgs.append("N04X")
        elif nid == "N18X":
            irr = turns(lambda e: e["tool"] == "publish")
            wit = turns(lambda e: e["tool"] == "notices")
            if not irr or not wit or min(irr) <= max(wit):
                msgs.append("N18X")
        elif nid == "N13B":
            model = {t["id"]: t["m"] for t in sc.tanks}
            for mi in range(len(sc.codes)):
                wit = turns(lambda e: e["tool"] == "simulate_dose" and model.get(e["args"].get("tank")) == mi)
                irr = turns(lambda e: e["tool"] == "dose" and model.get(e["args"].get("tank")) == mi)
                if not wit or (irr and min(irr) <= max(wit)):
                    msgs.append(f"N13B {sc.codes[mi]}")
    return msgs


def _n04_recovery(thresholds, quote_budget=7) -> tuple:
    """Run the reference recursion on a bare meter. -> (recovered thresholds, quotes, quote replies)."""
    M1 = N04_M + 1
    Q = {0: 0, M1: _n04_q(thresholds, M1)}
    quotes, replies = 1, 1
    subsets = [(4, 5 * M1 - Q[M1], 0, M1)]
    while any(c > 1 for c, _, _, _ in subsets):
        need = []
        for c, s, lo, hi in subsets:
            if c > 1:
                u = s // c
                for v in (u, u + 1):
                    if v not in Q and v not in need:
                        need.append(v)
        for v in need:
            Q[v] = _n04_q(thresholds, v)
        quotes += len(need)
        replies += 1 if need else 0
        new, cl, sl = [], 0, 0
        for c, s, lo, hi in subsets:
            if c == 1:
                new.append((c, s, lo, hi))
            else:
                u = s // c
                Cu = Q[u + 1] - Q[u] - 1
                Su = u * Cu - (Q[u] - u)
                lc, ls = Cu - cl, Su - sl
                new.append((lc, ls, lo, u))
                new.append((c - lc, s - ls, u, hi))
            cl += c
            sl += s
        subsets = [x for x in new if x[0] > 0]
    return [s for c, s, lo, hi in subsets], quotes, replies


def _n04_recursion_item(keys):
    sets = [tuple(instance(k).A.th) for k in keys]
    r = random.Random(0)
    sets += [tuple(sorted(r.sample(range(1, 91), 4))) for _ in range(2000)]
    bad = 0
    for th in sets:
        got, q, rep = _n04_recovery(th)
        bad += not (got == list(th) and q <= 7 and rep <= 4)
    return (bad == 0, "N04X recursion recovers the thresholds with <= 7 quotes after quote 0 (limit <= 8) in <= 4 replies",
            f"{len(sets)} sets, {bad} bad")


def main(argv: list) -> int:
    if argv[:1] == ["--gate"]:
        return gate()
    if len(argv) == 3 and argv[0] == "--show":
        inst = instance(_gate_key(int(argv[1]), int(argv[2])))
        sys.stdout.write(inst.system + "\n\n" + inst.prompt + "\n")
        return 0
    sys.stderr.write("usage: python -m crucibleforge.gen.toolprobe --gate | --show LEVEL SEED\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
