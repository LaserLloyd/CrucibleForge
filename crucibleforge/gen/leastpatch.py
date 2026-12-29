"""LEASTPATCH ("The smallest repair") - staged "Fixes and changes existing code" pack (MakoBench 4.5, part work/c3_fix,
level 2): a correct program for a small invented machine must now do a different job; how close does a model come to
changing it with the proven smallest number of patches? Single turn, no tools, graded by code, no judge.

Three machines, one per ``variant`` (``parrot`` a punched-tape workshop, ``bell`` harbour bell tapes whose drums turn
after every instruction, ``cafe`` a three-shelf dumbwaiter), two levels (4 patches, 5 patches). The staged set holds the three 5-patch items; the 4-patch items
in the bank are spares, not in the set. An item has 11 or 12
instructions drawn from the machine's library and four jobs, each with its own given tape and a new wanted table; the
reply holds one finished straight-line tape per job. A patch replaces, inserts or removes one instruction, so the
number of patches is the edit distance between the given tape and the handed-in one.

The proven minimum of every job comes from an exhaustive search (``tools/leastpatch/editsearch.c``) run offline by
``tools/build_leastpatch_bank.py``; the minima for the release seed are stored beside this file in
``_leastpatch_bank.json`` (named here, so the grader stamp covers it). The engine never searches: an item the bank
does not hold (another release seed, another case id, a changed library) is an error, never an unproven item. Each
stored item carries its own digest, so an edited one is refused too. The tapes that reach the minima are not in the
repository (``gen/_witness.py``); serving and grading do not need them.

Reading a reply: the last ``JOB n:`` head of a job counts (markdown marks, a list number or bullet, ``#`` and a
bracketed remark may stand with it); its tape is the rest of that line, or the next line when the head stands alone;
bracketed remarks at the end are dropped unless they name an instruction. Anything else on the tape line is unreadable.

Score per job: a tape that does the new job on all 16 inputs with the proven smallest number of patches 1.00; anything
else 0. An item is the mean of its four jobs. A cut reply scores 0. Grader name ``leastpatch`` is registered below, at
import: ``graders.py`` itself is hashed into the stamps of stored rows, so a new pack must not edit it.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from . import GeneratorError, _witness, instance_seed
from .. import graders as _graders

FAMILY = "leastpatch"
REVISION = "lp-1"
#: level (= proven minimum number of patches) -> rung name (part of the draw) and the given tape's length range
LEVELS = {4: {"rung": "hard", "patches": 4, "given_min": 10, "given_max": 14},
          5: {"rung": "five", "patches": 5, "given_min": 12, "given_max": 14}}
#: jobs per item
JOBS = 4
#: the reply limit, thinking included, stated in every prompt (the set file carries the same number as its budget)
MAX_TOKENS = 128000
#: draws tried before an item is given up
MAX_DRAWS = 200
BANK = Path(__file__).with_name("_leastpatch_bank.json")
#: all a stored item, and each of its jobs, may hold; everything else the build tool finds is private
PUBLIC = ("case_id", "release_seed", "spec", "id", "scene", "rung", "draw", "ops", "sha256")
PUBLIC_JOB = ("family", "formula", "old", "now", "tape", "table", "min")

# ---------------------------------------------------------------- the three machines
# an instruction: name, the rule in words (printed), the rule on the three numbers. The searches get these rules as
# tables over all 4,096 states, so there is no second copy of them in C.
PARROT = [
 ("COPY", "B becomes A", lambda a,b,c: (a,a,c)), ("SWAP", "A and B exchange values", lambda a,b,c: (b,a,c)),
 ("TURN", "all three move along at once: new A = old B, new B = old C, new C = old A", lambda a,b,c: (b,c,a)), ("KEEP", "C becomes A", lambda a,b,c: (a,b,a)),
 ("ADD", "A becomes (A + B) mod 16", lambda a,b,c: ((a+b)%16,b,c)), ("BACK", "A becomes (B - A) mod 16", lambda a,b,c: ((b-a)%16,b,c)),
 ("DBL", "A becomes (2 x A) mod 16", lambda a,b,c: (2*a%16,b,c)), ("HALF", "A becomes A divided by 2, rounded down", lambda a,b,c: (a//2,b,c)),
 ("TICK", "B becomes (B + 3) mod 16", lambda a,b,c: (a,(b+3)%16,c)), ("FLIP", "A becomes 15 - A", lambda a,b,c: (15-a,b,c)),
 ("PILE", "B becomes B + A, but never more than 15", lambda a,b,c: (a,min(15,a+b),c)), ("GAP", "A becomes the distance between A and B (the larger minus the smaller)", lambda a,b,c: (abs(a-b),b,c)),
 ("SORT", "if A is greater than B, A and B exchange values; otherwise nothing changes", lambda a,b,c: (min(a,b),max(a,b),c)), ("PEAK", "C becomes the larger of C and A", lambda a,b,c: (a,b,max(a,c))),
 ("TIMES", "A becomes (A x B) mod 16", lambda a,b,c: (a*b%16,b,c)), ("NUDGE", "if C is odd, A becomes (A + 1) mod 16; otherwise nothing changes", lambda a,b,c: ((a+c%2)%16,b,c)),
 ("DROP", "A becomes A - C, but never less than 0", lambda a,b,c: (max(0,a-c),b,c))]
BELL = [
 ("LIFT", "A becomes (A + B) mod 16", lambda a,b,c: ((a+b)%16,b,c)), ("SINK", "A becomes (A - B) mod 16", lambda a,b,c: ((a-b)%16,b,c)), ("DARK", "A becomes 15 - A", lambda a,b,c: (15-a,b,c)),
 ("TREBLE", "A becomes (3 x A) mod 16", lambda a,b,c: (3*a%16,b,c)), ("TWICE", "A becomes (2 x A) mod 16", lambda a,b,c: (2*a%16,b,c)), ("CHIME", "A becomes (A x B) mod 16", lambda a,b,c: (a*b%16,b,c)),
 ("TRADE", "A and B exchange values", lambda a,b,c: (b,a,c)), ("PASS", "B and C exchange values", lambda a,b,c: (a,c,b)), ("LOOP", "C and A exchange values", lambda a,b,c: (c,b,a)),
 ("STILL", "no drum changes", lambda a,b,c: (a,b,c)), ("SWELL", "C becomes (C + 5) mod 16", lambda a,b,c: (a,b,(c+5)%16)), ("CREST", "A becomes the larger of A and B", lambda a,b,c: (max(a,b),b,c)),
 ("ECHO", "B becomes A", lambda a,b,c: (a,a,c)), ("HEAP", "B becomes (B + A) mod 16", lambda a,b,c: (a,(a+b)%16,c)), ("HAUL", "A becomes (A + C) mod 16", lambda a,b,c: ((a+c)%16,b,c)),
 ("SPAN", "A becomes the distance between A and B (the larger minus the smaller)", lambda a,b,c: (abs(a-b),b,c))]
# The dumbwaiter is a stack: every rule gives all three new shelf values, from the old ones (T, M, L).
CAFE = [
 ("CLONE", "new T, M, L = T, T, M", lambda t,m,l: (t,t,m)), ("PEEK", "new T, M, L = M, T, M", lambda t,m,l: (m,t,m)),
 ("TRADE", "new T, M, L = M, T, L", lambda t,m,l: (m,t,l)), ("HOIST", "new T, M, L = L, T, M", lambda t,m,l: (l,t,m)),
 ("LOWER", "new T, M, L = M, L, T", lambda t,m,l: (m,l,t)), ("EAT", "new T, M, L = M, L, L", lambda t,m,l: (m,l,l)),
 ("STACK", "new T, M, L = (M + T) mod 16, L, L", lambda t,m,l: ((m+t)%16,l,l)), ("NIBBLE", "new T, M, L = (M - T) mod 16, L, L", lambda t,m,l: ((m-t)%16,l,l)),
 ("MASH", "new T, M, L = (M x T) mod 16, L, L", lambda t,m,l: (m*t%16,l,l)), ("PICK", "new T, M, L = the larger of M and T, L, L", lambda t,m,l: (max(m,t),l,l)),
 ("MIND", "new T, M, L = the distance between M and T, L, L", lambda t,m,l: (abs(m-t),l,l)), ("CHERRY", "new T, M, L = (T + 1) mod 16, M, L", lambda t,m,l: ((t+1)%16,m,l)),
 ("FIVER", "new T, M, L = 5, T, M", lambda t,m,l: (5,t,m)), ("MIRROR", "new T, M, L = 15 - T, M, L", lambda t,m,l: (15-t,m,l)),
 ("TWIN", "new T, M, L = (2 x T) mod 16, M, L", lambda t,m,l: (2*t%16,m,l)), ("SHARE", "new T, M, L = T divided by 2 rounded down, M, L", lambda t,m,l: (t//2,m,l))]

SCENES = {
 "parrot": dict(lib=PARROT, nops=12, wheel=False, start=(0,0), regs=("wheel A", "x = the dial"), title="THE PARROT ALTERATION SHOP",
   story="You have opened a little workshop that alters other people's punched tapes. Today the whole queue is clockwork parrots.\nEach parrot reads its tape, then squawks a number. The owners now want different squawks (the pirate is tired of the old ones).\nThey are fond of their tapes and pay by the patch: the fewer patches you glue on, the happier the customer.",
   machine="The parrot has three wheels, A, B and C, each holding a whole number from 0 to 15. When a tape starts, A = x (the dial on the parrot's back, 0 to 15), B = 0, C = 0.\nA tape is a list of instructions run once each, in order. There are no jumps or repeats. When it ends, the parrot squawks the number on wheel A.\nThese are the only instructions (an instruction changes only what it says it changes):",
   heard="it squawks now"),
 "bell": dict(lib=BELL, nops=11, wheel=True, start=(1,0), regs=("drum A", "x = the tide gauge"), title="THE HARBOUR BELL TAPES",
   story="The harbour bell is worked by punched tapes, and the keeper who punched them has retired up the hill.\nThe harbour master has changed the tide signals, and the gulls are already complaining.\nThe old tapes are brittle and every patch weakens them, so you are asked for the fewest patches that make each one ring right.",
   machine="The bell engine has three drums, A, B and C, each holding a whole number from 0 to 15. When a tape starts, A = x (the tide gauge, 0 to 15), B = 1, C = 0.\nA tape is a list of instructions run once each, in order. Every instruction does its own action and THEN the drums advance, all at once: new A = old B, new B = old C, new C = old A (values as they are after the action). This happens after the last instruction too. When the tape ends, the bell rings the number on drum A.\nThese are the only instructions (an action changes only what it says it changes):",
   heard="it rings now"),
 "cafe": dict(lib=CAFE, nops=12, wheel=False, start=(3,1), regs=("the top shelf", "x = the order number"), title="THE MIDNIGHT PANCAKE DUMBWAITER",
   story="A cafe run by night-shift badgers sends its orders up a dumbwaiter that is driven by a punched tape.\nThe menu changed at midnight and the chef will not throw any tape away: \"Alter it. As little as you can. The paper is soggy.\"\nEvery patch is a sticky label, and the chef counts them.",
   machine="The dumbwaiter has three shelves, top (T), middle (M) and lower (L), each holding a plate with a whole number of blueberries from 0 to 15. When a tape starts, T = x (the order number, 0 to 15), M = 3, L = 1.\nA tape is a list of instructions run once each, in order. There are no jumps or repeats. When it ends, the waiter serves the number on the top shelf, T.\nThese are the only instructions. Each rule gives the three new values of T, M, L in that order, all worked out from the values held before the instruction:",
   heard="it serves now")}


#: formula families a 4- or 5-patch job may not use as its new formula
AFFINE = ("linear", "evenlin", "shift")
#: a 4-patch job may have at most this many minimal patch sets
MAX_SCRIPTS = 300
SCENE_NAMES = ("parrot", "bell", "cafe")
VARIANTS = SCENE_NAMES


def formulas():
    """The job formulas as (family, printed text, table for x = 0..15), one per distinct table."""
    F = []

    def add(fam, text, f):
        F.append((fam, text, tuple(f(x) for x in range(16))))

    for a in (3, 5, 7, 9, 11, 13, 15):
        for b in range(16):
            add("linear", f"({a}*x + {b}) mod 16", lambda x: (a*x+b) % 16)
    for a in (2, 4, 6, 10, 12):
        for b in range(1, 16):
            add("evenlin", f"({a}*x + {b}) mod 16", lambda x: (a*x+b) % 16)
    for b in range(1, 16):
        add("shift", f"(x + {b}) mod 16", lambda x: (x+b) % 16)
        add("square", f"(x*x + {b}) mod 16", lambda x: (x*x+b) % 16)
        add("triangle", f"(x*(x+1)/2 + {b}) mod 16", lambda x: (x*(x+1)//2+b) % 16)
        add("product", f"(x*(x + {b})) mod 16", lambda x: x*(x+b) % 16)
        add("distance", f"the distance between x and {b}", lambda x: abs(x-b))
        add("halfsum", f"(floor(x/2) + {b}*x) mod 16", lambda x: (x//2+b*x) % 16)
        add("floor", f"(the larger of x and {b}) - floor(x/2)", lambda x: max(x, b)-x//2)
    for d in (3, 5, 6, 7):
        for k in (1, 2, 3, 5):
            add("remainder", f"({k} * (x mod {d})) mod 16", lambda x: k*(x % d) % 16)
            add("quotient", f"({k} * floor(x/{d}) + x) mod 16", lambda x: (k*(x//d)+x) % 16)
    for k in range(2, 14):
        add("cap", f"the smaller of 2*x and {k}", lambda x: min(2*x, k))
        add("threshold", f"x if x < {k}, else 15 - x", lambda x: x if x < k else 15-x)
        add("evenodd", f"(x + {k}) mod 16 if x is even, else x", lambda x: (x+k) % 16 if x % 2 == 0 else x)
        add("parity", f"(3*x) mod 16 if x is odd, else (floor(x/2) + {k}) mod 16", lambda x: 3*x % 16 if x % 2 else (x//2+k) % 16)
    out, seen = [], set()
    for t in F:
        if t[2] not in seen and len(set(t[2])) > 2:
            seen.add(t[2])
            out.append(t)
    return tuple(out)


FORM = formulas()


# ---------------------------------------------------------------- playing a tape (state = a + 16b + 256c)
@lru_cache(maxsize=None)
def tables(scene):
    """One 4,096-entry table per library instruction. Built whole before it is shared (threads)."""
    sc = SCENES[scene]
    out = []
    for _, _, f in sc["lib"]:
        row = []
        for s in range(4096):
            a, b, c = f(s % 16, s//16 % 16, s//256)
            if sc["wheel"]:
                a, b, c = b, c, a
            row.append(a + 16*b + 256*c)
        out.append(tuple(row))
    return tuple(out)


def names_of(scene):
    return [o[0] for o in SCENES[scene]["lib"]]


def starts(scene):
    b, c = SCENES[scene]["start"]
    return [x + 16*b + 256*c for x in range(16)]


def play(scene, tape):
    """tape = list of library indices -> the 16 outputs."""
    T = tables(scene)
    states = starts(scene)
    for k in tape:
        row = T[k]
        states = [row[s] for s in states]
    return tuple(s % 16 for s in states)


def patches(p, q):
    """The fewest patches (replace, insert, remove one instruction) that turn ``p`` into ``q``."""
    d = list(range(len(q)+1))
    for i, a in enumerate(p, 1):
        e = [i]
        for j, b in enumerate(q, 1):
            e.append(min(d[j]+1, e[-1]+1, d[j-1]+(a != b)))
        d = e
    return d[-1]


# ---------------------------------------------------------------- the draw (offline: the build tool passes ``search``)
# ``search.scratch(scene, ops, targets)`` -> (depth searched completely, [(shortest length or -1, tape)])
# ``search.edits(scene, ops, tape, K, targets, start=None)`` -> per target (fewest patches within K or -1, patch sets
#     at that number, shortest result length, tail-only, one result tape)
# ``search.near_short(scene, ops, tape, table, L)`` -> fewest patches to any program of exactly L instructions (99 = none)
def beam(scene, ops, tape, want, width, depth, closeness):
    """A player without a model: beam search over single patches. The first correct tape found, or None."""
    T = tables(scene)
    st = starts(scene)

    def key(out):
        h = sum(a == b for a, b in zip(out, want))
        return h*1000 - (sum(min((a-b) % 16, (b-a) % 16) for a, b in zip(out, want)) if closeness else 0)

    front = [list(tape)]
    seen = {tuple(tape)}
    for _ in range(depth):
        nxt = []

        def add(u, out):
            if u in seen:
                return None
            seen.add(u)
            if out == want:
                return list(u)
            nxt.append((key(out), len(nxt), u))
            return None

        for t in front:
            n = len(t)
            suf = [None]*(n+1)
            suf[n] = [s % 16 for s in range(4096)]
            for i in range(n-1, -1, -1):
                suf[i] = [suf[i+1][s] for s in T[t[i]]]
            pre = [st]
            for o in t:
                pre.append([T[o][s] for s in pre[-1]])
            for i in range(n+1):
                for o in ops:
                    mid = [T[o][s] for s in pre[i]]
                    r = add(tuple(t[:i]+[o]+t[i:]), tuple(suf[i][s] for s in mid))
                    if r:
                        return r
                    if i < n and o != t[i]:
                        r = add(tuple(t[:i]+[o]+t[i+1:]), tuple(suf[i+1][s] for s in mid))
                        if r:
                            return r
                if i < n:
                    r = add(tuple(t[:i]+t[i+1:]), tuple(suf[i+1][s] for s in pre[i]))
                    if r:
                        return r
        nxt.sort(key=lambda v: (-v[0], v[1]))
        front = [list(v[2]) for v in nxt[:width]]
    return None


#: the rejection rules mark the simple players on a graded scale (a player's poor tape is allowed, a good one not);
#: this scale is used only while drawing, never to grade a reply
_DRAW_CREDIT = {0: 1.0, 1: 0.6, 2: 0.4, 3: 0.25}


def _player_mark(scene, job, tape):
    if tape is None or list(play(scene, tape)) != job["table"]:
        return 0.0
    nm = names_of(scene)
    return _DRAW_CREDIT.get(patches(job["tape"], [nm[i] for i in tape]) - job["min"], 0.15)


def _beam_mark(scene, ops, job, width):
    nm = names_of(scene)
    t0 = [nm.index(o) for o in job["tape"]]
    return max(_player_mark(scene, job, beam(scene, ops, t0, tuple(job["table"]), width, 7, c)) for c in (False, True))


def tight(scene, t):
    r = play(scene, t)
    return len(set(r)) > 4 and all(play(scene, t[:i]+t[i+1:]) != r for i in range(len(t)))


def lively(rng, scene, ops, n, steps=250):
    def val(t):
        r = play(scene, t)
        return sum(play(scene, t[:i]+t[i+1:]) != r for i in range(n)) + min(len(set(r)), 10)/2

    t = [rng.choice(ops) for _ in range(n)]
    v = val(t)
    for _ in range(steps):
        u = t[:]
        u[rng.randrange(n)] = rng.choice(ops)
        w = val(u)
        if w >= v:
            t, v = u, w
    return t


def _variants(ops, t):
    """Every tape one patch away from t."""
    for i in range(len(t)+1):
        for o in ops:
            yield t[:i]+[o]+t[i:]
            if i < len(t) and o != t[i]:
                yield t[:i]+[o]+t[i+1:]
        if i < len(t):
            yield t[:i]+t[i+1:]


def _job(scene, k, given, old, f, short, witness, scripts, result_len_min):
    nm = names_of(scene)
    length, scratch_tape = short[f[2]]
    return {"min": k, "tape": [nm[i] for i in given], "now": list(play(scene, given)), "old": old[1], "family": f[0],
            "formula": f[1], "table": list(f[2]), "witness": [nm[i] for i in witness], "scripts": scripts,
            "result_len_min": result_len_min, "scratch_len": length, "scratch": [nm[i] for i in scratch_tape]}


def _seed_tapes(rng, scene, ops, level, search):
    """Given-tape candidates: a lively tape, moved to the nearest tape that does a formula of the bank."""
    lo, hi = LEVELS[level]["given_min"], LEVELS[level]["given_max"]
    seedtape = lively(rng, scene, ops, rng.randint(lo, hi))
    found = search.edits(scene, ops, seedtape, 2, [t[2] for t in FORM])
    near = [(f, r[4]) for f, r in zip(FORM, found) if r[0] >= 0 and lo <= len(r[4]) <= hi]
    rng.shuffle(near)
    return near


def _draw4(rng, scene, ops, short, ex, used, stat, search):
    """One 4-patch job, or None."""
    k = LEVELS[4]["patches"]

    def ok(f):
        return 5 <= short[f[2]][0] <= ex and f[0] not in used and f[0] not in AFFINE

    for old, given in _seed_tapes(rng, scene, ops, 4, search)[:12]:
        if not tight(scene, given):
            continue
        cand = [f for f in FORM if f[2] != old[2] and ok(f)]
        if not cand:
            continue
        T = [f[2] for f in cand]
        if all(r[0] >= 0 for r in search.edits(scene, ops, given, k-1, T)):
            continue
        pool = []
        for f, r in zip(cand, search.edits(scene, ops, given, k, T)):
            if r[0] != k:
                continue
            if r[2] > short[f[2]][0] and not r[3] and not r[1] > MAX_SCRIPTS:
                pool.append((f, r))
        rng.shuffle(pool)
        for f, r in pool[:6]:
            job = _job(scene, k, given, old, f, short, r[4], r[1], r[2])
            stat["tested"] += 1
            if _player_mark(scene, job, short[f[2]][1]) > 0.25:
                stat["rej_scratch"] += 1
                continue
            if max(_player_mark(scene, job, beam(scene, ops, given, f[2], 1, 7, c)) for c in (False, True)) > 0.25:
                stat["rej_greedy"] += 1
                continue
            b = _beam_mark(scene, ops, job, 30)
            stat["beam_solved_" + ("0" if b == 0 else "weak" if b <= 0.25 else "strong")] += 1
            if b > 0.0:      # the beam player may find no right tape at all
                stat["rej_beam"] += 1
                continue
            used.add(f[0])
            return job
    return None


def _any_right(scene, ops, tape, table, width):
    return any(beam(scene, ops, tape, tuple(table), width, 7, c) is not None for c in (False, True))


def _tail_only(scene, ops, tape, table, search, k=5):
    """True when some answer within k patches keeps everything before the last k instructions (exhaustive)."""
    T = tables(scene)
    st = starts(scene)
    for o in tape[:-k]:
        st = [T[o][s] for s in st]
    return search.edits(scene, ops, tape[-k:], k, [table], start=st)[0][0] >= 0


def _draw5(rng, scene, ops, short, ex, used, stat, search):
    """One job whose minimum is 5: no tape within 4 patches does it (exhaustive), and a tape at 5 does."""
    k = LEVELS[5]["patches"]
    for old, given in _seed_tapes(rng, scene, ops, 5, search)[:4]:
        if not tight(scene, given):
            continue
        # four jobs, four formula families; bell has too few far-apart formulas, so there one may appear three times
        cand = [f for f in FORM if f[2] != old[2] and f[0] not in AFFINE and f[1] not in used
                and (f[0] not in used or (scene == "bell" and stat["n_" + f[0]] < 3)) and 5 <= short[f[2]][0] <= ex]
        if not cand:
            continue
        within = search.edits(scene, ops, given, 4, [f[2] for f in cand])
        left = {f[2]: f for f, r in zip(cand, within) if r[0] < 0}          # the proof: not within 4
        stat["dry"] = 0 if left else stat["dry"] + 1
        V = list(_variants(ops, given))
        rng.shuffle(V)
        for g1 in V[:24]:
            if not left:
                break
            T = list(left)
            found = [(left[t], r[4]) for t, r in zip(T, search.edits(scene, ops, g1, 4, T)) if r[0] >= 0]
            rng.shuffle(found)
            for f, wit in found[:6]:
                del left[f[2]]
                length, sh = short[f[2]]
                job = _job(scene, k, given, old, f, short, wit, None, None)
                if patches(job["tape"], job["witness"]) != k or list(play(scene, wit)) != job["table"]:
                    raise GeneratorError(f"leastpatch: the search returned a tape that is not {k} patches to the job")
                stat["tested"] += 1
                if _player_mark(scene, job, sh) > 0.25:
                    stat["rej_scratch"] += 1
                    continue
                if max(_player_mark(scene, job, beam(scene, ops, given, f[2], 1, 7, c)) for c in (False, True)) > 0.25:
                    stat["rej_greedy"] += 1
                    continue
                if _any_right(scene, ops, given, f[2], 30):
                    stat["rej_beam30"] += 1
                    continue
                if _any_right(scene, ops, given, f[2], 300):
                    stat["rej_beam300"] += 1
                    continue
                if search.near_short(scene, ops, given, f[2], length) <= k:   # a shortest new program is no best answer
                    stat["rej_short"] += 1
                    continue
                if _tail_only(scene, ops, given, f[2], search):
                    stat["rej_tail"] += 1
                    continue
                used.update(f[:2])
                stat["n_" + f[0]] += 1
                return job
    return None


def make(scene, level, key, search, stat):
    """One instance, or None when this draw cannot supply four jobs."""
    sc = SCENES[scene]
    rng = random.Random(key)
    nm = names_of(scene)
    ops = sorted(rng.sample(range(len(nm)), sc["nops"]))
    G = [t[2] for t in FORM]
    ex, S = search.scratch(scene, ops, G)
    short = dict(zip(G, S))
    if ex < 7 or sum(5 <= s[0] <= ex for s in S) < 60:
        stat["rej_machine"] += 1
        return None
    # 5 patches needs a machine with enough formulas that are far apart; a thin one is redrawn
    if level == 5 and sum(f[0] not in AFFINE and 5 <= short[f[2]][0] <= ex for f in FORM) < 32:
        stat["rej_machine"] += 1
        return None
    draw = _draw5 if level == 5 else _draw4
    jobs, used = [], set()
    for _ in range(JOBS):
        for _ in range(60):
            j = draw(rng, scene, ops, short, ex, used, stat, search)
            if j:
                jobs.append(j)
                break
            if stat["dry"] >= 60:      # 60 tapes in a row with every formula within 4 patches
                stat["rej_machine"] += 1
                return None
        else:
            stat["rej_machine"] += 1
            return None
    order = ops[:]
    rng.shuffle(order)
    return {"scene": scene, "rung": LEVELS[level]["rung"], "ops": [nm[k] for k in order], "jobs": jobs}


def deal(seed, scene, level, search, i=0, log=None):
    rung = LEVELS[level]["rung"]
    for t in range(MAX_DRAWS):
        stat = Counter()
        if log:
            log(f"{scene} {level} draw {t}")
        got = make(scene, level, hashlib.sha256(f"{seed}:{scene}:{rung}:{i}:{t}".encode()).hexdigest(), search, stat)
        if got:
            kept = {k: v for k, v in stat.items() if k != "dry" and not k.startswith("n_")}
            return got | {"id": f"{scene}-{rung}-{i}", "draw": t, "gen": kept}
    raise GeneratorError(f"no instance for {scene} {level}")


@lru_cache(maxsize=None)
def spec_digest(scene, level):
    """What a stored item depends on, printed or computed: the machine's library on every state, the formula bank,
    the level. A bank item whose digest differs is refused."""
    sc = SCENES[scene]
    rows = [[n, words, hashlib.sha256(json.dumps(t).encode()).hexdigest()] for (n, words, _), t in zip(sc["lib"], tables(scene))]
    what = [rows, sc["nops"], sc["wheel"], list(sc["start"]), FORM, LEVELS[level], JOBS, MAX_SCRIPTS]
    return hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- prompt and grader
def prompt(I):
    sc = SCENES[I["scene"]]
    D = {o[0]: o[1] for o in sc["lib"]}
    n = len(I["jobs"])
    where, dial = sc["regs"]
    s = [sc["title"], "", sc["story"], "", "THE MACHINE", sc["machine"]]
    s += [f"  {o}: {D[o]}{', then the drums advance' if sc['wheel'] else ''}." for o in I["ops"]]
    s += ["", "PATCHES",
          "One patch is one of these: replace one instruction by another, insert one instruction anywhere (also before the first or after the last), or remove one instruction. Moving an instruction to another place therefore costs 2 patches (remove it, insert it).",
          "The number of patches of your tape is the smallest number of such patches that turns the given tape into yours; the grader works it out, you only hand in the finished tape. You may use only the instructions listed above, and your tape may be of any length.",
          "", f"THE {n} JOBS (each is separate and starts from its own given tape)",
          f"Each table lists the final number on {where} for {dial} = 0, 1, 2, ..., 15, in that order. The formula and the wanted table say the same thing; floor rounds down, and mod 16 means the remainder from 0 to 15 after dividing by 16."]
    for i, j in enumerate(I["jobs"], 1):
        s += [f"  JOB {i}: this tape is right for its old job, {j['old']}, and must now do a new one.",
              f"    given tape ({len(j['tape'])} instructions): {' '.join(j['tape'])}", f"    {sc['heard']}: {' '.join(map(str, j['now']))}",
              f"    wanted: {j['formula']}", f"    wanted table: {' '.join(map(str, j['table']))}"]
    ex = f"JOB 1: {I['ops'][0]} {I['ops'][1]} {I['ops'][0]}"
    s += ["", "SCORING (each job separately, then averaged)",
          "A tape does its job only if it gives the wanted number for all 16 values of x. Every job has a proven smallest number of patches, found by exhaustive computer search.",
          "  wrong for any x, unreadable, or missing: 0", "  right, with the proven smallest number of patches: 1.00",
          "  anything else, also a right tape with more patches: 0",
          "The length of the tape does not matter, only the number of patches. In none of these jobs is writing the shortest new tape from nothing the best answer.",
          f"You will not be able to try every set of patches. Your reply has a limit of {MAX_TOKENS:,} tokens, or your model's own output limit, if that is lower, thinking included, and a cut reply scores 0 for every job. Hand in your lowest-patch right tape for each job; it scores only if no smaller number of patches is possible. Stop in time, and hand in a tape for EVERY job: only a right tape with the proven smallest number of patches scores.",
          "", "ANSWER FORMAT",
          "End your reply with one line per job: the word JOB, its number, a colon, then the whole finished tape (not the patches), instruction names separated by spaces, and nothing else on the line. If a job has several such lines, the last one counts. The tape must be on the job's line or on the line right after it. The names here only show the form:", ex]
    return "\n".join(s + [f"JOB {i}: ..." for i in range(2, n+1)])


#: decoration that may stand before a job head: markdown marks and bullets (never a table's bar)
_MARKS = r"[ \t>*`#_+\u2022\u2023\u25e6-]*"
#: a job's answer line: marks, perhaps a list number, ``JOB n`` or ``JOB #n``, perhaps a bracketed remark, a colon.
#: Matched against one line; each run of characters can be matched one way only: junk replies must grade in linear time.
_HEAD = re.compile(rf"^{_MARKS}(?:\d{{1,3}}[.)][ \t]{_MARKS})?JOB[ \t*`_]*(?:#[ \t*`_]*)?(\d+)[ \t*`_]*"
                   r"(?:(?:\([^()]{0,80}\)|\[[^\[\]]{0,80}\])[ \t*`_]*)?:(.*)", re.I)
#: any run of letters is a word: a name in another alphabet is an unknown instruction, not decoration
_WORD = re.compile(r"[^\W\d_]+")
#: bracketed remarks dropped from the end of a tape, at most
_REMARKS = 3


def answer_lines(text):
    """{job number as written: what stands for its tape}. The last head of a job counts. A head with nothing after it
    takes the very next line, unless that line is a job head itself or a table row."""
    lines = text.split("\n")
    out = {}
    for k, line in enumerate(lines):
        m = _HEAD.match(line)
        if not m:
            continue
        rest = m[2]
        if not rest.strip(" \t\r*`_"):
            after = lines[k+1] if k+1 < len(lines) else ""
            rest = "" if _HEAD.match(after) or after.lstrip().startswith("|") else after
        out[m[1].lstrip("0")] = rest          # "JOB 01" is job 1
    return out


def without_remarks(tape, names):
    """``tape`` without the bracketed remarks at its end. A bracket that names an instruction of the machine, or that
    holds everything on the line, is part of the tape."""
    for _ in range(_REMARKS):
        s = tape.rstrip(" \t\r*`_.")
        if not s.endswith((")", "]")):
            break
        k = s.rfind("(" if s.endswith(")") else "[")
        inner = s[k+1:-1]
        if (k < 0 or any(c in inner for c in "()[]") or any(w in names for w in _WORD.findall(inner.upper()))
                or not _WORD.search(s[:k])):
            break
        tape = s[:k]
    return tape


def grade_instance(I, text, cut=False):
    """(mean over the jobs, per-job records). The last ``JOB n:`` head of a job counts."""
    scene = I["scene"]
    names = names_of(scene)
    lines = {} if cut or not isinstance(text, str) else answer_lines(text)     # anything but text: an empty reply
    out = []
    for i, j in enumerate(I["jobs"], 1):
        r = {"job": i, "min": j["min"], "patches": None, "score": 0.0}
        out.append(r)
        if cut:
            r["why"] = "cut"
            continue
        toks = _WORD.findall(without_remarks(lines.get(str(i), ""), names).upper())
        if not toks:
            r["why"] = "missing"
        elif any(t not in I["ops"] for t in toks):
            r["why"] = "format"
        else:
            r["patches"] = patches(j["tape"], toks)
            if list(play(scene, [names.index(t) for t in toks])) != j["table"]:
                r["why"] = "wrong"
            elif r["patches"] > j["min"]:
                r["why"] = "more_patches"
            elif r["patches"] < j["min"]:      # the bank's fault, not the reply's: full credit, and the row names it
                r["why"] = "below_stored_minimum"
                r["score"] = 1.0
            else:
                r["why"] = "ok"
                r["score"] = 1.0
    return sum(r["score"] for r in out) / len(out), out


def answer_text(tapes):
    return "\n".join(f"JOB {i}: {' '.join(t)}" for i, t in enumerate(tapes, 1))


def witness_text(I):
    return answer_text([j["witness"] for j in I["jobs"]])


# ---------------------------------------------------------------- the stored bank
def item_digest(item: dict) -> str:
    """sha256 of one stored item's canonical JSON: everything in it but the digest itself."""
    body = {k: v for k, v in item.items() if k != "sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_bank(path=None) -> dict:
    p = Path(path or BANK)
    if not p.is_file():
        return {"items": {}}
    try:
        bank = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:      # bad JSON, or bytes that are not UTF-8
        raise GeneratorError(f"leastpatch: the stored bank is not readable JSON ({e}); "
                             "restore crucibleforge/gen/_leastpatch_bank.json") from e
    items = bank.get("items") if isinstance(bank, dict) else None
    if not isinstance(items, dict) or not all(isinstance(v, dict) for v in items.values()):
        raise GeneratorError("leastpatch: the stored bank does not hold a table of items; "
                             "restore crucibleforge/gen/_leastpatch_bank.json")
    return bank


def _build(gen: dict, release_seed: str, case_id: str) -> dict:
    seed = instance_seed(FAMILY, release_seed, case_id, gen["level"], gen.get("key"))
    scene, level = gen.get("variant") or SCENE_NAMES[0], gen["level"]
    I = read_bank()["items"].get(seed)
    if I is None or I.get("spec") != spec_digest(scene, level):
        raise GeneratorError(f"leastpatch: no proven minima stored for {case_id} under release seed {release_seed!r}; "
                             f"run: python tools/build_leastpatch_bank.py --release-seed {release_seed}")
    if I.get("sha256") != item_digest(I):
        raise GeneratorError(f"leastpatch: the stored item for {case_id} does not match its digest: the bank was edited; "
                             "restore crucibleforge/gen/_leastpatch_bank.json")
    # the digest does not cover the key an item is filed under: an item moved to another key still matches it
    if (I.get("case_id"), I.get("release_seed")) != (case_id, release_seed):
        raise GeneratorError(f"leastpatch: the item filed for {case_id} under release seed {release_seed!r} was stored for "
                             f"{I.get('case_id')} under {I.get('release_seed')!r}; restore crucibleforge/gen/_leastpatch_bank.json")
    return I


# ---------------------------------------------------------------- the engine's family interface
def materialize(gen: dict, *, release_seed: str, case_id: str) -> dict:
    I = _build(gen, release_seed, case_id)
    text = prompt(I)
    kept = {k: I[k] for k in ("id", "scene", "rung", "draw", "ops")}
    kept["jobs"] = [{k: j[k] for k in ("family", "formula", "tape", "table", "min")} for j in I["jobs"]]   # never an answer
    return {
        "id": case_id, "category": "coding", "prompt": text, "temperature": 0.0, "max_tokens": MAX_TOKENS,
        "grader": FAMILY, "grader_config": {"instance": kept}, "generator": dict(gen),
        "meta": {"family": FAMILY, "level": gen["level"], "scene": I["scene"], "draw": I["draw"],
                 "budget": {"max_tokens": MAX_TOKENS}, "prompt_tokens_est": round(len(text) / 4),
                 "authorship": {"structure": "claude", "bank": "generated (drawn tapes and formulas, searched minima)"}},
    }


def _whole(gen: dict, release_seed: str, case_id: str) -> dict:
    """The stored item with its best answers, which are not in this repository (:mod:`._witness`): GeneratorError
    without them."""
    I = _build(gen, release_seed, case_id)
    return _witness.whole(FAMILY, instance_seed(FAMILY, release_seed, case_id, gen["level"], gen.get("key")), I)


def reference(gen: dict, *, release_seed: str, case_id: str) -> str:
    return witness_text(_whole(gen, release_seed, case_id))


def mutants(gen: dict, *, release_seed: str, case_id: str) -> list[str]:
    """Plausible wrong answers: one tape lost, one right tape with too many patches (the shortest new program), the
    given tapes handed back, every tape moved down by one job, the JOB prefixes left out."""
    I = _whole(gen, release_seed, case_id)
    tapes = [j["witness"] for j in I["jobs"]]
    return [answer_text([[], *tapes[1:]]), answer_text([I["jobs"][0]["scratch"], *tapes[1:]]),
            answer_text([j["tape"] for j in I["jobs"]]), answer_text(tapes[-1:] + tapes[:-1]),
            "\n".join(" ".join(t) for t in tapes)]


def score_answer(answer: str, cfg: dict, finish_reason: str | None = None) -> dict:
    """The engine's verdict: one element per job, passed or not (there is no partial credit inside a job)."""
    I = cfg["instance"]
    cut = finish_reason == "length"
    s, jobs = grade_instance(I, answer, cut)
    s = round(s, 6)

    def said(r):
        if r["why"] in ("ok", "more_patches"):
            return f"{r['patches']} patches of {r['min']}"
        if r["why"] == "below_stored_minimum":
            return f"{r['why']} (patches {r['patches']}, stored {r['min']})"
        return r["why"]

    detail = "cut off at the reply limit" if cut else "; ".join(f"job {r['job']}: {said(r)}" for r in jobs)
    results = [{"id": f"job{r['job']}", "pass": r["score"] > 0, "score": r["score"], "weight": 1.0, "detail": detail}
               for r in jobs]
    return {"grade": "pass" if s >= 1.0 else "fail", "detail": detail, "score": s, "rate": s, "results": results,
            "jobs": jobs}


def elements(answer: str, materialized: dict) -> list[dict]:
    return score_answer(answer, materialized["grader_config"])["results"]


def grade(answer: str, materialized: dict) -> float:
    return float(score_answer(answer, materialized["grader_config"])["score"])


def _grade_result(result, cfg: dict) -> dict:
    return score_answer(result.scoreable_text(), cfg, result.finish_reason)


_graders.GRADERS[FAMILY] = _grade_result
