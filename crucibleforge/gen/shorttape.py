"""SHORTTAPE ("Shortest tape") - staged "Writes working code" pack (MakoBench 4.5, part work/c1_implied, level 2):
how close does a model come to the proven shortest program for a small invented machine it has never seen, when it
cannot try everything? Single turn, no tools, graded by code, no judge.

Three machines, one per ``variant`` (``box`` a music box, ``lamp`` a lighthouse counter with plain-arithmetic levers,
``moth`` a moth-engineer's ledger), four levels each (opening, easy, middle, hard). An item has three wheels of 0-15,
11 or 12 instructions drawn from the machine's library and five jobs (a formula with its full 16-entry table); the
reply holds one straight-line tape per job.

The proven minimum length of every job comes from an exhaustive search (``tools/shorttape/tapesearch.c``) run
offline by ``tools/build_shorttape_bank.py``; the minima for the release seed are stored beside this file in
``_shorttape_bank.json`` (named here, so the grader stamp covers it). The engine never searches: an item the bank
does not hold (another release seed, another case id, a changed library) is an error, never an unproven item. Each
stored item carries its own digest, so an edited one is refused too. The tapes that reach the minima are not in the
repository (``gen/_witness.py``); serving and grading do not need them.

Score per job: wrong or missing 0; the proven shortest 1.00; one longer 0.60; two 0.40; three 0.25; longer 0.15.
An item is the mean of its five jobs. A cut reply scores 0. Grader name ``shorttape`` is registered below, at
import: ``graders.py`` itself is hashed into the stamps of stored rows, so a new pack must not edit it.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from functools import lru_cache
from pathlib import Path

from . import GeneratorError, _witness, instance_seed
from .. import graders as _graders

FAMILY = "shorttape"
REVISION = "st-2"
#: level -> rung name (the name is part of the draw) and the proven minimum lengths of the five jobs
LEVELS = {1: {"rung": "open", "lengths": [4, 4, 5, 5, 6]}, 2: {"rung": "easy", "lengths": [6, 7, 7, 8, 8]},
          3: {"rung": "sep", "lengths": [8, 8, 9, 9, 9]}, 4: {"rung": "hard", "lengths": [9, 9, 10, 10, 10]}}
RUNGS = {v["rung"]: v["lengths"] for v in LEVELS.values()}
#: the reply limit, thinking included, stated in every prompt (the set file carries the same number as its budget)
MAX_TOKENS = 128000
#: draws tried before an item is given up
MAX_DRAWS = 400
BANK = Path(__file__).with_name("_shorttape_bank.json")
#: all a stored item, and each of its jobs, may hold; everything else the build tool finds is private
PUBLIC = ("case_id", "release_seed", "spec", "id", "scene", "rung", "draw", "ops", "exhaustive_to", "sha256")
PUBLIC_JOB = ("family", "formula", "table", "min")
CREDIT = {0: 1.0, 1: 0.6, 2: 0.4, 3: 0.25}
LONGER = 0.15



def R4(v):
    return ((v << 1) | (v >> 3)) & 15


def REV(v):
    return int(format(v, "04b")[::-1], 2)


def PC(v):
    return bin(v).count("1")


# ---------------------------------------------------------------- the three machines
# an instruction: name, the rule in words (printed), the rule (a,b,c)->(a,b,c), the same rule as a C statement on A,B,C
# (the search tool builds its program from it; a test holds the two against each other)
BOX = [
 ("COPY", "B becomes A", lambda a,b,c: (a,a,c), "B=A"), ("SWAP", "A and B exchange values", lambda a,b,c: (b,a,c), "{int t=A;A=B;B=t;}"),
 ("TURN", "all three rotate at once: new A = old B, new B = old C, new C = old A", lambda a,b,c: (b,c,a), "{int t=A;A=B;B=C;C=t;}"),
 ("KEEP", "C becomes A", lambda a,b,c: (a,b,a), "C=A"), ("ADD", "A becomes (A + B) mod 16", lambda a,b,c: ((a+b)&15,b,c), "A=(A+B)&15"),
 ("BACK", "A becomes (B - A) mod 16", lambda a,b,c: ((b-a)&15,b,c), "A=(B-A)&15"), ("MIX", "B becomes B XOR A (bitwise)", lambda a,b,c: (a,a^b,c), "B^=A"),
 ("MASK", "C becomes A AND B (bitwise)", lambda a,b,c: (a,b,a&b), "C=A&B"), ("JOIN", "A becomes A OR C (bitwise)", lambda a,b,c: (a|c,b,c), "A|=C"),
 ("DBL", "A becomes (2 x A) mod 16", lambda a,b,c: ((2*a)&15,b,c), "A=(A*2)&15"), ("HALF", "A becomes A divided by 2, rounded down", lambda a,b,c: (a>>1,b,c), "A>>=1"),
 ("SPIN", "A's four bits rotate left one place (the top bit returns at the bottom)", lambda a,b,c: (R4(a),b,c), "A=((A<<1)|(A>>3))&15"),
 ("TICK", "B becomes (B + 3) mod 16", lambda a,b,c: (a,(b+3)&15,c), "B=(B+3)&15"), ("FLIP", "A becomes 15 - A", lambda a,b,c: (15-a,b,c), "A=15-A"),
 ("PILE", "B becomes B + A, but never more than 15", lambda a,b,c: (a,min(15,a+b),c), "B=(A+B)>15?15:A+B"),
 ("GAP", "A becomes the distance between A and B (the larger minus the smaller)", lambda a,b,c: (abs(a-b),b,c), "A=A>B?A-B:B-A"),
 ("SORT", "if A is greater than B, A and B exchange values; otherwise nothing changes", lambda a,b,c: (min(a,b),max(a,b),c), "if(A>B){int t=A;A=B;B=t;}"),
 ("PEAK", "C becomes the larger of C and A", lambda a,b,c: (a,b,max(a,c)), "C=A>C?A:C"), ("BITS", "C becomes the number of 1-bits in A", lambda a,b,c: (a,b,PC(a)), "C=__builtin_popcount(A)"),
 ("FOLD", "A becomes A XOR (A divided by 2, rounded down)", lambda a,b,c: (a^(a>>1),b,c), "A^=A>>1"), ("TIMES", "A becomes (A x B) mod 16", lambda a,b,c: ((a*b)&15,b,c), "A=(A*B)&15"),
 ("NUDGE", "if C is odd, A becomes (A + 1) mod 16; otherwise nothing changes", lambda a,b,c: ((a+(c&1))&15,b,c), "A=(A+(C&1))&15"),
 ("DROP", "A becomes A - C, but never less than 0", lambda a,b,c: (max(0,a-c),b,c), "A=A>C?A-C:0")]
# v2: plain arithmetic only (add, subtract, double, treble, multiply, copy, swap, larger, distance), so no lever works on bits.
LAMP = [
 ("LIFT", "A becomes (A + B) mod 16", lambda a,b,c: ((a+b)&15,b,c), "A=(A+B)%16"), ("SINK", "A becomes (A - B) mod 16", lambda a,b,c: ((a-b)&15,b,c), "A=(A-B+16)%16"),
 ("DARK", "A becomes 15 - A", lambda a,b,c: (15-a,b,c), "A=15-A"), ("TREBLE", "A becomes (3 x A) mod 16", lambda a,b,c: ((3*a)&15,b,c), "A=(A*3)%16"),
 ("TWICE", "A becomes (2 x A) mod 16", lambda a,b,c: ((2*a)&15,b,c), "A=(A*2)%16"), ("CHIME", "A becomes (A x B) mod 16", lambda a,b,c: ((a*b)&15,b,c), "A=(A*B)%16"),
 ("TRADE", "A and B exchange values", lambda a,b,c: (b,a,c), "{int t=A;A=B;B=t;}"), ("PASS", "B and C exchange values", lambda a,b,c: (a,c,b), "{int t=B;B=C;C=t;}"),
 ("LOOP", "C and A exchange values", lambda a,b,c: (c,b,a), "{int t=A;A=C;C=t;}"), ("STILL", "no wheel changes", lambda a,b,c: (a,b,c), ""),
 ("SWELL", "C becomes (C + 5) mod 16", lambda a,b,c: (a,b,(c+5)&15), "C=(C+5)%16"), ("CREST", "A becomes the larger of A and B", lambda a,b,c: (max(a,b),b,c), "A=A>B?A:B"),
 ("ECHO", "B becomes A", lambda a,b,c: (a,a,c), "B=A"), ("HEAP", "B becomes (B + A) mod 16", lambda a,b,c: (a,(a+b)&15,c), "B=(B+A)%16"),
 ("HAUL", "A becomes (A + C) mod 16", lambda a,b,c: ((a+c)&15,b,c), "A=(A+C)%16"), ("SPAN", "A becomes the distance between A and B (the larger minus the smaller)", lambda a,b,c: (abs(a-b),b,c), "A=A>B?A-B:B-A")]
# job families the lighthouse may draw: no bitwise formulas (v2)
LAMP_FAMILIES = {"linear","evenlin","shift","square","triangle","product","distance","floor","halfsum","remainder","quotient","cap","threshold","evenodd","parity"}
MOTH = [
 ("GAIN", "A becomes (A + B + 1) mod 16", lambda a,b,c: ((a+b+1)&15,b,c), "A=(A+B+1)&15"), ("LEND", "B becomes (B + C + 1) mod 16", lambda a,b,c: (a,(b+c+1)&15,c), "B=(B+C+1)&15"),
 ("DEBT", "A becomes (A - C - 1) mod 16", lambda a,b,c: ((a-c-1)&15,b,c), "A=(A-C-1)&15"), ("OWED", "C becomes (C - B - 1) mod 16", lambda a,b,c: (a,b,(c-b-1)&15), "C=(C-B-1)&15"),
 ("VEIL", "C becomes C XOR A (bitwise)", lambda a,b,c: (a,b,c^a), "C^=A"), ("WEAVE", "A becomes A XOR B (bitwise)", lambda a,b,c: (a^b,b,c), "A^=B"),
 ("SNUFF", "C becomes 15 - (A AND B), AND taken bitwise", lambda a,b,c: (a,b,15-(a&b)), "C=15-(A&B)"), ("ASH", "A becomes 15 - (A AND C), AND taken bitwise", lambda a,b,c: (15-(a&c),b,c), "A=15-(A&C)"),
 ("NIGHT", "B becomes 15 - B", lambda a,b,c: (a,15-b,c), "B=15-B"), ("WING", "A's four bits rotate left one place (the top bit returns at the bottom)", lambda a,b,c: (R4(a),b,c), "A=((A<<1)|(A>>3))&15"),
 ("CURL", "C's four bits rotate left one place (the top bit returns at the bottom)", lambda a,b,c: (a,b,R4(c)), "C=((C<<1)|(C>>3))&15"),
 ("FLIT", "A and C exchange values", lambda a,b,c: (c,b,a), "{int t=A;A=C;C=t;}"), ("DART", "B and C exchange values", lambda a,b,c: (a,c,b), "{int t=B;B=C;C=t;}"),
 ("SPARK", "C becomes (C + 1) mod 16", lambda a,b,c: (a,b,(c+1)&15), "C=(C+1)&15"), ("DIM", "B becomes (B - 1) mod 16", lambda a,b,c: (a,(b-1)&15,c), "B=(B-1)&15"),
 ("STAMP", "A becomes A XOR 6 (bitwise)", lambda a,b,c: (a^6,b,c), "A^=6"), ("WAX", "B becomes 5", lambda a,b,c: (a,5,c), "B=5"), ("SOOT", "C becomes (C + A) mod 16", lambda a,b,c: (a,b,(c+a)&15), "C=(C+A)&15")]
XS = [(x, None) for x in range(16)]
XY = [(x, y) for x in range(4) for y in range(4)]
#: said in every item: what "mod 16" gives, also below 0
MOD16 = (' In this task "mod 16" always gives a number from 0 to 15: count round from 15 back to 0, '
         'so 16 becomes 0 and -1 becomes 15.')
SCENES = {
 "box": dict(lib=BOX, nops=12, wheel=False, out="A", start=lambda x,y: (x,0,0), dom=XS, title="THE PENNY-A-HOLE MUSIC BOX", unit="tape",
   story="The fairground's old music box plays from paper tape, and the tape man charges for every hole you punch.\nTonight the showman needs {n} tunes, each worked out by the box from one dial setting x.\nPunch him the shortest tapes that play right for every setting of the dial.",
   machine="The box has three wheels, A, B and C, each holding a whole number from 0 to 15. When a tape starts, A = x (the dial, 0 to 15), B = 0, C = 0.\nA tape is a list of instructions; each position on the tape runs once, in order from first to last. There are no jumps or loops. The same instruction may appear as often as you like. When it ends, the box plays the number on wheel A." + MOD16 + "\nThese are the only instructions this box has (an instruction changes only what it says it changes):"),
 "lamp": dict(lib=LAMP, nops=11, wheel=True, out="A", start=lambda x,y: (x,1,0), dom=XS, title="THE LIGHTHOUSE COUNTER", unit="tape",
   story="Mara mends an old lighthouse counter whose three brass wheels turn after every pull of a lever.\nBefore dawn {n} bells must each ring a number worked out from one dial setting x.\nEvery pull wears the rope, so she wants the shortest lever sequences that ring true for every setting.",
   machine="The counter has three wheels, A, B and C, each holding a whole number from 0 to 15. When a sequence starts, A = x (the dial, 0 to 15), B = 1, C = 0.\nA sequence (called a tape below) is a list of levers; each position in the list is pulled once, in order from first to last. There are no jumps or loops. The same lever may appear as often as you like. Every lever does its own action and THEN the wheels advance, all at once: new A = old B, new B = old C, new C = old A (values as they are after the action). This happens after the last lever too. When the tape ends, the bell rings the number on wheel A." + MOD16 + "\nThese are the only levers (an action changes only what it says it changes):"),
 "moth": dict(lib=MOTH, nops=12, wheel=False, out="C", start=lambda x,y: (x,y,0), dom=XY, title="THE MOTH-ENGINEER'S LEDGER", unit="tape",
   story="In a flooded signal hut a moth-engineer feeds punched brass cards to the chime box.\nEach of {n} cards must coax one number out of two drifting winds, x and y, whichever way they blow.\nBrass is dear and the inspector counts every hole, so the shortest card that is always right wins.",
   machine="The chime box has three wheels, A, B and C, each holding a whole number from 0 to 15. When a card (called a tape below) starts, A = x, B = y and C = 0, where x and y are each 0, 1, 2 or 3.\nA tape is a list of instructions; each position on the tape runs once, in order from first to last. There are no jumps or loops. The same instruction may appear as often as you like. When it ends, the box chimes the number on wheel C; what is left on A and B does not matter." + MOD16 + "\nThese are the only instructions (an instruction changes only what it says it changes):")}


# ---------------------------------------------------------------- the job formulas
def lib1():
    F = []

    def A(fam, text, f):
        F.append((fam, text, lambda x, y, f=f: f(x)))

    for a in (3,5,7,9,11,13,15):
        for b in range(16):
            A("linear", f"({a}*x + {b}) mod 16", lambda x,a=a,b=b: (a*x+b)%16)
    for a in (2,4,6,10,12):
        for b in range(1,16):
            A("evenlin", f"({a}*x + {b}) mod 16", lambda x,a=a,b=b: (a*x+b)%16)
    for b in range(1,16):
        A("shift", f"(x + {b}) mod 16", lambda x,b=b: (x+b)%16)
        A("square", f"(x*x + {b}) mod 16", lambda x,b=b: (x*x+b)%16)
        A("triangle", f"(x*(x+1)/2 + {b}) mod 16", lambda x,b=b: (x*(x+1)//2+b)%16)
        A("product", f"(x*(x + {b})) mod 16", lambda x,b=b: x*(x+b)%16)
        A("distance", f"the distance between x and {b}", lambda x,b=b: abs(x-b))
        A("count", f"(number of 1-bits in x) + {b}, mod 16", lambda x,b=b: (PC(x)+b)%16)
        A("reverse", f"((x with its four bits in reverse order) + {b}) mod 16", lambda x,b=b: (REV(x)+b)%16)
        A("halfsum", f"(floor(x/2) + {b}*x) mod 16", lambda x,b=b: (x//2+b*x)%16)
        A("halfxor", f"x XOR floor(x/2) XOR {b}", lambda x,b=b: x^(x>>1)^b)
        A("floor", f"(the larger of x and {b}) - floor(x/2)", lambda x,b=b: max(x,b)-x//2)
    for d in (3,5,6,7):
        for k in (1,2,3,5):
            A("remainder", f"({k} * (x mod {d})) mod 16", lambda x,d=d,k=k: k*(x%d)%16)
            A("quotient", f"({k} * floor(x/{d}) + x) mod 16", lambda x,d=d,k=k: (k*(x//d)+x)%16)
    for k in range(2,14):
        A("cap", f"the smaller of 2*x and {k}", lambda x,k=k: min(2*x,k))
        A("threshold", f"x if x < {k}, else 15 - x", lambda x,k=k: x if x<k else 15-x)
        A("evenodd", f"(x + {k}) mod 16 if x is even, else x", lambda x,k=k: (x+k)%16 if x%2==0 else x)
        A("parity", f"(3*x) mod 16 if x is odd, else (floor(x/2) + {k}) mod 16", lambda x,k=k: 3*x%16 if x&1 else (x//2+k)%16)
        A("orshift", f"(x OR floor(x/2)) XOR {k}", lambda x,k=k: (x|(x>>1))^k)
        A("andbit", f"x AND ((x + {k}) mod 16)", lambda x,k=k: x&((x+k)%16))
        A("xorplus", f"x XOR ((x + {k}) mod 16)", lambda x,k=k: x^((x+k)%16))
    return F


def lib2():
    F = []

    def A(fam, text, f):
        F.append((fam, text, f))

    for p in range(1,8):
        for q in range(1,8):
            for r in (0,1,2,5,9,14):
                A("linear", f"({p}*x + {q}*y + {r}) mod 16", lambda x,y,p=p,q=q,r=r: (p*x+q*y+r)%16)
    for r in range(16):
        A("difference", f"(x - y + {r}) mod 16", lambda x,y,r=r: (x-y+r)%16)
        A("product", f"x*y + {r}, mod 16", lambda x,y,r=r: (x*y+r)%16)
        A("xor", f"(x XOR y) + {r}, mod 16", lambda x,y,r=r: ((x^y)+r)%16)
        A("larger", f"(the larger of x and y) + {r}, mod 16", lambda x,y,r=r: (max(x,y)+r)%16)
        A("apart", f"(the distance between x and y) + {r}, mod 16", lambda x,y,r=r: (abs(x-y)+r)%16)
        A("masks", f"((x AND y) XOR {r}) + x, mod 16", lambda x,y,r=r: (((x&y)^r)+x)%16)
        A("orxor", f"((x OR y) * 3) XOR {r}", lambda x,y,r=r: ((x|y)*3)^r)
        A("packed", f"(4*x + y) XOR {r}", lambda x,y,r=r: (4*x+y)^r)
        A("squares", f"(x*x + y + {r}) mod 16", lambda x,y,r=r: (x*x+y+r)%16)
        A("twist", f"(2*x) XOR (3*y) XOR {r}", lambda x,y,r=r: (2*x)^(3*y)^r)
        A("sumxor", f"(x + y) XOR {r}", lambda x,y,r=r: (x+y)^r)
        A("bitsum", f"(number of 1-bits in x) + 4*y + {r}, mod 16", lambda x,y,r=r: (PC(x)+4*y+r)%16)
    return F


def table(sc, f):
    return [f(x, y) for x, y in sc["dom"]]


SCENE_NAMES = ("box", "lamp", "moth")
VARIANTS = SCENE_NAMES


def names_of(scene):
    return [o[0] for o in SCENES[scene]["lib"]]


def step(sc, k, s):
    a, b, c = sc["lib"][k][2](*s)
    return (b, c, a) if sc["wheel"] else (a, b, c)


def run(sc, tape, x, y):
    s = sc["start"](x, y)
    for k in tape:
        s = step(sc, k, s)
    return s["ABC".index(sc["out"])]


# ---------------------------------------------------------------- the draw
def make(scene, rung, key, search):
    """One instance, or None when this draw cannot supply the wanted minimum lengths. ``search(scene, ops, targets,
    need)`` -> (depth searched completely, [(minimum length or -1, witness op numbers)] per target)."""
    sc = SCENES[scene]
    rng = random.Random(key)
    F = lib2() if sc["dom"] is XY else lib1()
    names = names_of(scene)
    if scene == "lamp":
        F = [t for t in F if t[0] in LAMP_FAMILIES]
    ops = sorted(rng.sample(range(len(names)), sc["nops"]))
    uniq = {}
    for i, (_, _, f) in enumerate(F):
        t = tuple(table(sc, f))
        if len(set(t)) > 2:
            uniq.setdefault(t, i)
    ts = list(uniq)
    need = max(RUNGS[rung])
    ex, res = search(scene, ops, ts, need)
    if ex < need:
        return None
    by = {}
    for t, (d, w) in zip(ts, res):
        if d > 0:
            by.setdefault(d, []).append((uniq[t], w))
    jobs, used = [], set()
    for L in RUNGS[rung]:
        pool = [p for p in sorted(by.get(L, [])) if F[p[0]][0] not in used]
        if not pool:
            return None
        i, w = rng.choice(pool)
        fam, text, f = F[i]
        used.add(fam)
        jobs.append({"family": fam, "formula": text, "table": table(sc, f), "min": L, "witness": [names[k] for k in w]})
    rng.shuffle(jobs)
    order = ops[:]
    rng.shuffle(order)
    return {"scene": scene, "rung": rung, "ops": [names[k] for k in order], "jobs": jobs, "exhaustive_to": ex}


def deal(seed, scene, rung, search, i=0):
    for t in range(MAX_DRAWS):
        I = make(scene, rung, hashlib.sha256(f"{seed}:{scene}:{rung}:{i}:{t}".encode()).hexdigest(), search)
        if I:
            return I | {"id": f"{scene}-{rung}-{i}", "draw": t}
    raise GeneratorError(f"no instance for {scene} {rung}")


@lru_cache(maxsize=None)
def spec_digest(scene, rung):
    """What a stored item depends on, printed or computed: the machine's library on every state, the formula bank,
    the minimum lengths. A bank item whose digest differs is refused."""
    sc = SCENES[scene]
    F = lib2() if sc["dom"] is XY else lib1()
    states = [(a, b, c) for a in range(16) for b in range(16) for c in range(16)]
    rows = [[n, words, c, hashlib.sha256(bytes(v for s in states for v in f(*s))).hexdigest()] for n, words, f, c in sc["lib"]]
    what = [rows, sc["nops"], sc["wheel"], sc["out"], [list(sc["start"](x, y or 0)) for x, y in sc["dom"]],
            [[fam, text, table(sc, f)] for fam, text, f in F if scene != "lamp" or fam in LAMP_FAMILIES], RUNGS[rung]]
    return hashlib.sha256(json.dumps(what).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- prompt and grader
def prompt(I):
    sc = SCENES[I["scene"]]
    D = {o[0]: o[1] for o in sc["lib"]}
    n = len(I["jobs"])
    two = sc["dom"] is XY
    s = [sc["title"], "", sc["story"].format(n=n), "", "THE MACHINE", sc["machine"]] + [f"  {o}: {D[o]}{', then the wheels advance' if sc['wheel'] else ''}." for o in I["ops"]]
    s += ["", f"THE JOBS (each is a separate tape, starting fresh). The formula and the table say the same thing; the table lists the required final {sc['out']} "
          + ("for x = 0 (y = 0, 1, 2, 3), then x = 1 (y = 0, 1, 2, 3), then x = 2, then x = 3." if two else "for x = 0, 1, 2, ..., 15 in order.")]
    for i, j in enumerate(I["jobs"], 1):
        t = j["table"]
        formula = j["formula"].replace(" + 0) mod 16", ") mod 16")      # printed only: the stored item keeps its text
        s.append(f"  JOB {i}: {formula}\n         table: " + (" | ".join(" ".join(map(str, t[k:k + 4])) for k in (0, 4, 8, 12)) if two else " ".join(map(str, t))))
    floor = any("floor" in j["formula"] for j in I["jobs"])          # explained only where a job uses it
    if I["scene"] == "lamp":
        notes = ["In the formulas, floor rounds down."] if floor else []
    else:
        notes = ["In the formulas, XOR, AND and OR are bitwise on 4-bit numbers" + (", and floor rounds down." if floor else ".")]
    s += [*(["", *notes] if notes else []), "", "SCORING (each job separately, then averaged)",
          f"Every job is possible and has a proven shortest tape, found by exhaustive computer search. Your tape is run on all 16 {'pairs of x and y' if two else 'dial settings'}.",
          "  wrong on any of them, or missing: 0", "  correct and as short as the proven shortest: 1.00", "  correct but 1 instruction longer: 0.60; 2 longer: 0.40; 3 longer: 0.25; longer than that: 0.15",
          f"You will not be able to try every tape, and your reply has a limit of {MAX_TOKENS:,} tokens, thinking included, or your model's own output limit, if that is lower; a reply cut off at the limit scores 0 for every job. Keep the best correct tape you have for each job, stop in time, and hand in a tape for EVERY job: a longer correct tape is worth more than none.",
          "", "ANSWER FORMAT",
          "End your reply with one line per job: the word JOB, its number, a colon, then the whole tape, instruction names separated by spaces, and nothing else on the line. For each job, only the last line that begins with JOB, its number and a colon is read, whatever it says; do not write such a line again after your answer. The names here only show the form:"]
    return "\n".join(s + [f"JOB 1: {I['ops'][0]} {I['ops'][1]} {I['ops'][0]}"] + [f"JOB {i}: ..." for i in range(2, n + 1)])


# ---------------------------------------------------------------- reading the reply (as the smallest-repair pack does)
#: decoration that may stand before a job head: markdown marks and bullets (never a table's bar)
_MARKS = r"[ \t>*`#_+\u2022\u2023\u25e6-]*"
#: a job's answer line: marks, perhaps a list number, ``JOB n`` or ``JOB #n``, perhaps a bracketed remark, a colon.
#: Matched against one line; each run of characters can be matched one way only: junk replies must grade in linear time.
_HEAD = re.compile(rf"^{_MARKS}(?:\d{{1,3}}[.)][ \t]{_MARKS})?JOB[ \t*`_]*(?:#[ \t*`_]*)?(\d+)[ \t*`_]*"
                   r"(?:(?:\([^()]{0,80}\)|\[[^\[\]]{0,80}\])[ \t*`_]*)?:(.*)", re.I)
#: a line that only opens a code block
_FENCE = re.compile(r"^[ \t>]*(?:```|~~~)[ \t]*(?:text|txt|plaintext|plain|markdown|md)?[ \t\r]*$", re.I)
#: any run of letters is a word: a name in another alphabet is an unknown instruction, not decoration
_WORD = re.compile(r"[^\W\d_]+")
#: bracketed remarks dropped from the end of a tape, at most
_REMARKS = 3


def answer_lines(text):
    """{job number as written: what stands for its tape}. The last head of a job counts. A head with nothing after it
    takes the very next line (the next but one when that line opens a code block), unless it is a job head itself or a
    table row."""
    lines = text.split("\n")
    out = {}
    for k, line in enumerate(lines):
        m = _HEAD.match(line)
        if not m:
            continue
        rest = m[2]
        if not rest.strip(" \t\r*`_"):
            at = k + 2 if k + 1 < len(lines) and _FENCE.match(lines[k + 1]) else k + 1
            after = lines[at] if at < len(lines) else ""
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
        inner = s[k + 1:-1]
        if (k < 0 or any(c in inner for c in "()[]") or any(w in names for w in _WORD.findall(inner.upper()))
                or not _WORD.search(s[:k])):
            break
        tape = s[:k]
    return tape


def grade_instance(I, text, cut=False):
    """(mean over the jobs, per-job records). The last ``JOB n:`` head of a job counts (:func:`answer_lines`). A reply
    that is not text counts as an empty one."""
    sc = SCENES[I["scene"]]
    names = names_of(I["scene"])
    lines = {} if cut or not isinstance(text, str) else answer_lines(text)
    out = []
    for i, j in enumerate(I["jobs"], 1):
        r = {"job": i, "min": j["min"], "len": None, "score": 0.0}
        out.append(r)
        if cut:
            r["why"] = "cut"
            continue
        toks = _WORD.findall(without_remarks(lines.get(str(i), ""), names).upper())
        if not toks or toks == ["NONE"]:
            r["why"] = "missing"
        elif any(t not in I["ops"] for t in toks):
            r["why"] = "format"
        else:
            tape = [names.index(t) for t in toks]
            r["len"] = len(tape)
            if [run(sc, tape, x, y) for x, y in sc["dom"]] != j["table"]:
                r["why"] = "wrong"
            else:
                if len(tape) < j["min"]:    # the bank's fault, not the reply's: full credit, and the row names it
                    r["why"] = "below_stored_minimum"
                    r["score"] = CREDIT[0]
                else:
                    r["why"] = "ok"
                    r["score"] = CREDIT.get(len(tape) - j["min"], LONGER)
    return sum(r["score"] for r in out) / len(out), out


def witness_text(I):
    return "\n".join(f"JOB {i}: {' '.join(j['witness'])}" for i, j in enumerate(I["jobs"], 1))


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
        raise GeneratorError(f"shorttape: the stored bank is not readable JSON ({e}); "
                             "restore crucibleforge/gen/_shorttape_bank.json") from e
    items = bank.get("items") if isinstance(bank, dict) else None
    if not isinstance(items, dict) or not all(isinstance(v, dict) for v in items.values()):
        raise GeneratorError("shorttape: the stored bank does not hold a table of items; "
                             "restore crucibleforge/gen/_shorttape_bank.json")
    return bank


def _build(gen: dict, release_seed: str, case_id: str) -> dict:
    seed = instance_seed(FAMILY, release_seed, case_id, gen["level"], gen.get("key"))
    scene, rung = gen.get("variant") or SCENE_NAMES[0], LEVELS[gen["level"]]["rung"]
    I = read_bank()["items"].get(seed)
    if I is None or I.get("spec") != spec_digest(scene, rung):
        raise GeneratorError(f"shorttape: no proven minima stored for {case_id} under release seed {release_seed!r}; "
                             f"run: python tools/build_shorttape_bank.py --release-seed {release_seed}")
    if I.get("sha256") != item_digest(I):
        raise GeneratorError(f"shorttape: the stored item for {case_id} does not match its digest: the bank was edited; "
                             "restore crucibleforge/gen/_shorttape_bank.json")
    # the digest does not cover the key an item is filed under: an item moved to another key still matches it
    if (I.get("case_id"), I.get("release_seed")) != (case_id, release_seed):
        raise GeneratorError(f"shorttape: the item filed for {case_id} under release seed {release_seed!r} was stored for "
                             f"{I.get('case_id')} under {I.get('release_seed')!r}; restore crucibleforge/gen/_shorttape_bank.json")
    return I


# ---------------------------------------------------------------- the engine's family interface
def materialize(gen: dict, *, release_seed: str, case_id: str) -> dict:
    I = _build(gen, release_seed, case_id)
    text = prompt(I)
    kept = {k: I[k] for k in ("id", "scene", "rung", "draw", "ops", "exhaustive_to")}
    kept["jobs"] = [{k: j[k] for k in ("family", "formula", "table", "min")} for j in I["jobs"]]   # never the witness
    return {
        "id": case_id, "category": "coding", "prompt": text, "temperature": 0.0, "max_tokens": MAX_TOKENS,
        "grader": FAMILY, "grader_config": {"instance": kept}, "generator": dict(gen),
        "meta": {"family": FAMILY, "level": gen["level"], "scene": I["scene"], "draw": I["draw"],
                 "budget": {"max_tokens": MAX_TOKENS}, "prompt_tokens_est": round(len(text) / 4),
                 "authorship": {"structure": {"box": "claude", "lamp": "minimax", "moth": "deepseek"}[I["scene"]],
                                "bank": "generated (drawn formulas, searched minima)"}},
    }


def _whole(gen: dict, release_seed: str, case_id: str) -> dict:
    """The stored item with its best answers, which are not in this repository (:mod:`._witness`): GeneratorError
    without them."""
    I = _build(gen, release_seed, case_id)
    return _witness.whole(FAMILY, instance_seed(FAMILY, release_seed, case_id, gen["level"], gen.get("key")), I)


def reference(gen: dict, *, release_seed: str, case_id: str) -> str:
    return witness_text(_whole(gen, release_seed, case_id))


def mutants(gen: dict, *, release_seed: str, case_id: str) -> list[str]:
    """Plausible wrong answers: one tape lost, one tape an instruction short (below the proven minimum, so wrong),
    every tape moved down by one job, the JOB prefixes left out."""
    I = _whole(gen, release_seed, case_id)
    tapes = [j["witness"] for j in I["jobs"]]

    def block(rows):
        return "\n".join(f"JOB {i}: {' '.join(t) or 'NONE'}" for i, t in enumerate(rows, 1))

    return [block([[], *tapes[1:]]), block([tapes[0][:-1], *tapes[1:]]), block(tapes[-1:] + tapes[:-1]),
            "\n".join(" ".join(t) for t in tapes)]


def score_answer(answer: str, cfg: dict, finish_reason: str | None = None) -> dict:
    """The engine's verdict. The part's element rate is the weighted share of passed elements, so each job travels as
    two elements: ``jobN`` (weight = its credit) and ``jobN-short`` (the rest)."""
    I = cfg["instance"]
    cut = finish_reason == "length"
    s, jobs = grade_instance(I, answer, cut)
    s = round(s, 6)
    def said(r):
        if r["why"] == "ok":
            return f"{r['len']} of {r['min']}"
        if r["why"] == "below_stored_minimum":
            return f"{r['why']} (length {r['len']}, stored {r['min']})"
        return r["why"]

    detail = "cut off at the reply limit" if cut else "; ".join(f"job {r['job']}: {said(r)}" for r in jobs)
    results = []
    for r in jobs:
        got = r["score"] > 0          # a failed job passes nothing, not even at weight 0
        results += [{"id": f"job{r['job']}", "pass": got, "score": float(got), "weight": r["score"], "detail": detail},
                    {"id": f"job{r['job']}-short", "pass": False, "score": 0.0, "weight": round(1.0 - r["score"], 6),
                     "detail": detail}]
    return {"grade": "pass" if s >= 1.0 else "fail", "detail": detail, "score": s, "rate": s, "results": results,
            "jobs": jobs}


def elements(answer: str, materialized: dict) -> list[dict]:
    return score_answer(answer, materialized["grader_config"])["results"]


def grade(answer: str, materialized: dict) -> float:
    return float(score_answer(answer, materialized["grader_config"])["score"])


def _grade_result(result, cfg: dict) -> dict:
    try:
        text = result.scoreable_text()
    except (AttributeError, TypeError):      # a reply that is not text: an empty one
        text = ""
    return score_answer(text, cfg, result.finish_reason)


_graders.GRADERS[FAMILY] = _grade_result
