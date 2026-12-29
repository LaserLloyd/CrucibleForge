"""HEARSAY ("Unreliable witnesses") - staged Everyday instructions pack (MakoBench 4.5, part chat/h6_know, level 3):
how close does a model get to the exact odds when witnesses are each right a stated share of the time? Single turn,
no tools, graded by code, no judge.

Three scenes, one per ``variant``, at levels 2, 3 and 4 (the draft's rungs R2, R3, R4; 16, 17 and 20 facts):

* ``pie``    gossip circles with a sour mood; parrots who decide once whether to repeat another's answers;
* ``sluice`` gates that follow one another; weary crews; copy-prone marks that copy the word of an earlier mark;
* ``wire``   offices whose clerks copy a hidden draft with slips; lone affiants; tense sittings.

The key is exact: every chance is a multiple of 0.01, so the factor tables are whole numbers and variable
elimination over them is exact integer arithmetic. Which draw is kept and which questions it asks are found first in
floating point, from one table over the facts per draw. Twelve probabilities are asked. Score: max(0, 1 - d / r), d the
mean distance of the answers from the key, r the smaller distance of two simple readers (chances before any
testimony; plain single-fact statements only). A cut reply, an empty one or one without an answer line scores 0.

An item is redrawn from the seed until r is at least ``REF_MIN`` and the entropy of the exact distribution over all
combinations lies in the rung's band. Code and word lists sit in this one file so that the grader stamp covers both.
Grader name ``hearsay`` is registered below, at import: ``graders.py`` itself is hashed into the stamps of stored rows,
so a new pack must not edit it.
"""
from __future__ import annotations

import copy
import functools
import hashlib
import heapq
import itertools
import math
import operator
import random
import re
from fractions import Fraction

from . import GeneratorError, instance_seed
from .. import graders as _graders

FAMILY = "hearsay"
REVISION = "hs-1"
#: level -> rung name (part of the draw) and number of facts
LEVELS = {2: {"rung": "R2", "facts": 16}, 3: {"rung": "R3", "facts": 17}, 4: {"rung": "R4", "facts": 20}}
SCENES = ("pie", "sluice", "wire")
VARIANTS = SCENES
MAX_TOKENS = 128000
ASKED = 12
REF_MIN = 0.18          # an item whose simple readers are closer than this to the key is drawn again
#: rung -> (lowest, highest) entropy in bits of the exact distribution
BITS = {"R2": (7.5, 10.0), "R3": (10.0, 99.0), "R4": (12.0, 99.0)}
LET = "ABCDEFGHIJKLMNOPQRSTUVWX"


def exact(x: float) -> Fraction:
    """A stated chance (always a multiple of 0.01) as the exact fraction it stands for."""
    return Fraction(round(x * 100), 100)


def _index(bits) -> int:
    """Position of an assignment in a flat table: the first variable is the highest bit."""
    k = 0
    for b in bits:
        k = 2 * k + b
    return k


# ---------------------------------------------------------------- claims
def truth(kind, b):
    n = sum(b)
    return {"is": lambda: b[0], "one": lambda: n == 1, "if": lambda: (not b[0]) or b[1], "either": lambda: n >= 1,
            "same": lambda: b[0] == b[1], "two": lambda: n == 2, "odd": lambda: n % 2 == 1, "most": lambda: n >= 2}[kind]()
ARITY = {"is": 1, "one": 2, "if": 2, "either": 2, "same": 2, "two": 3, "odd": 3, "most": 3}

def lit(l):
    return LET[l[0]] if l[1] else "not-" + LET[l[0]]

def claim_text(kind, lits):
    L = [lit(l) for l in lits]
    if kind == "is":
        return f"{L[0]} is true"
    if kind == "one":
        return f"exactly one of {L[0]} and {L[1]} is true"
    if kind == "if":
        return f"if {L[0]} is true then {L[1]} is true"
    if kind == "either":
        return f"at least one of {L[0]} and {L[1]} is true"
    if kind == "same":
        return f"{L[0]} and {L[1]} are both true or both false"
    j = f"{L[0]}, {L[1]}, {L[2]}"
    return {"two": f"exactly two of {j} are true", "odd": f"an odd number of {j} are true", "most": f"at least two of {j} are true"}[kind]

def claim_factor(kind, lits, lik, mood=None):
    """flat table over the claim's facts (and a mood); lik(truth_of_claim, mood_bit) -> likelihood of what was seen"""
    vs = [v for v, _ in lits] + ([mood] if mood is not None else [])
    tab = []
    for x in itertools.product((0, 1), repeat=len(vs)):
        t = truth(kind, [bool(x[j]) == s for j, (_, s) in enumerate(lits)])
        tab.append(lik(bool(t), x[-1] if mood is not None else 0))
    return (tuple(vs), tab)

class Subjects:
    """deals fact numbers evenly, so that the claims form many loops"""
    def __init__(self, rng, n):
        self.rng, self.n, self.bag = rng, n, []
    def draw(self, k):
        out = []
        while len(out) < k:
            if not self.bag:
                self.bag.extend(self.rng.sample(range(self.n), self.n))
            x = self.bag.pop()
            if x not in out:
                out.append(x)
            else:
                self.bag.insert(0, x)
        return [(v, self.rng.random() < 0.75) for v in out]

def deck(rng, kinds, size):
    kl = [k for k, w in kinds.items() for _ in range(w)]
    d = []
    while len(d) < size:
        d += rng.sample(kl, len(kl))
    return d[:size]

# ---------------------------------------------------------------- scene 1: the pie
PIE_FACTS = ["Barnaby Quill was in the pie tent at noon", "the tent flap was left untied", "Dora Fenwick swapped the judging cards",
    "the baker's goat got loose", "Old Pettigrew had jam on his sleeve", "the Sproule twins were playing behind the tent",
    "the pie was moved to the end table", "Mrs. Ambry left her post early", "the church clock was running slow",
    "somebody opened the cider barrel before noon", "Lionel Grebe wanted the Fenwick pie to lose", "a fork went missing from the tea stall",
    "the vicar's dog was tied up", "Hettie Marsh baked a second pie", "the raffle was drawn early", "Cobb the carter parked by the tent",
    "the judge arrived before the bell", "Nan Birtles borrowed a white apron", "the scarecrow prize was tampered with", "Will Osier skipped the tug of war",
    "the lemonade ran out", "Perpetua Lane saw the pie uncut at eleven", "a muddy bootprint was by the table", "the band stopped playing at noon"]
PIE_NAMES = ["Agnes", "Bertram", "Clemency", "Digby", "Elspeth", "Fitch", "Gertie", "Hamish", "Ivy", "Jubal", "Kezia", "Lemuel", "Mabel", "Ned",
    "Ottilie", "Percival", "Queenie", "Rufus", "Sukey", "Tobias", "Una", "Viola", "Wilf", "Zillah"]
CIRCLES = ["Pump Circle", "Churchyard Circle", "Bakehouse Circle", "Ferry Circle"]
SOUR = 0.25

def pie(rng, rung):
    K = PIE_R[rung]
    n, nw, m = K["n"], K["wit"], K["moods"]
    facts = rng.sample(PIE_FACTS, n)
    prior = [rng.choice([.2, .3, .4, .5, .6, .7]) for _ in range(n)]
    mp = [rng.choice([.25, .3, .35, .4, .45]) for _ in range(m)]
    wit = [{"name": nm, "r": rng.choice(range(K["rel"][0], K["rel"][1] + 1, 5)) / 100, "mood": (i % (m + 1)) - 1, "src": None}
           for i, nm in enumerate(rng.sample(PIE_NAMES, nw))]
    rng.shuffle(wit)
    for j in sorted(rng.sample(range(1, nw), K["parrots"])):
        wit[j]["src"] = (rng.randrange(0, j), rng.choice([.5, .6, .7]))
    world = [rng.random() < p for p in prior]
    mw = [rng.random() < p for p in mp]
    subj = Subjects(rng, n)
    kinds = deck(rng, K["kinds"], nw * 3)
    claims = []
    for i, w in enumerate(wit):
        parroting = w["src"] is not None and rng.random() < w["src"][1]
        mine = []
        if w["src"]:
            theirs = [c for c in claims if c["w"] == w["src"][0]]
            mine = [{"w": i, "kind": c["kind"], "lits": c["lits"], "src": c} for c in rng.sample(theirs, 2)]
        while len(mine) < 3:
            k = kinds.pop()
            mine.append({"w": i, "kind": k, "lits": subj.draw(ARITY[k]), "src": None})
        for c in mine:
            if c["src"] is not None and parroting:
                c["says"] = c["src"]["says"]
            else:
                t = truth(c["kind"], [world[v] == s for v, s in c["lits"]])
                r = SOUR if w["mood"] >= 0 and mw[w["mood"]] else w["r"]
                c["says"] = bool(t) if rng.random() < r else not t
            claims.append(c)
    F = [prior_factor(k, p) for k, p in enumerate(prior)] + [prior_factor(n + g, p) for g, p in enumerate(mp)]
    E = []
    for i, w in enumerate(wit):
        mood = n + w["mood"] if w["mood"] >= 0 else None
        def one(c, w=w, mood=mood):
            return claim_factor(c["kind"], c["lits"], lambda t, mb: (lambda r: r if t == c["says"] else 1 - r)(exact(SOUR if mb else w["r"])), mood)
        own = [c for c in claims if c["w"] == i]
        if not w["src"]:
            E += [one(c) for c in own]
            continue
        # the parrot decides once: mix the two cases over all of this witness's statements
        fs = [one(c) for c in own]
        vs = sorted({v for f in fs for v in f[0]})
        tab = []
        q = exact(w["src"][1])
        for x in itertools.product((0, 1), repeat=len(vs)):
            val = dict(zip(vs, x))
            judged = par = 1
            for c, (fv, ft) in zip(own, fs):
                l = ft[_index(val[v] for v in fv)]
                judged *= l
                par *= (1 if c["says"] == c["src"]["says"] else 0) if c["src"] else l
            tab.append(q * par + (1 - q) * judged)
        E.append((tuple(vs), tab))
    lr = [Fraction(1)] * n
    for c in claims:
        if c["kind"] == "is":
            v, s = c["lits"][0]
            r = exact(wit[c["w"]]["r"])
            lr[v] *= r / (1 - r) if c["says"] == s else (1 - r) / r
    o = ["# The Spoiled Prize Pie", "Someone's thumb, or worse, has been through the prize pie at the Nettlecombe harvest fair.",
         "Nobody saw the whole thing; everybody has something to say about it.", "You are the steward, and the committee wants odds, not a hunch.", "",
         "Everything below is how the facts and the gossip really arise; nothing is hidden from you except which facts are true.", "",
         "## The facts (each true or false, independently of the others, with this prior chance of being true)"]
    o += [f"{LET[k]}. {f} (prior {p:.2f})" for k, (f, p) in enumerate(zip(facts, prior))]
    o += ["", "## Moods", "Before anyone speaks, each gossip circle is independently in a sour mood or not:"]
    o += [f"- {CIRCLES[g]}: sour with chance {p:.2f}" for g, p in enumerate(mp)]
    o += ["", "## Witnesses",
          "Each witness makes three statements. A statement is about a claim built from the facts (not-E means that E is false). For each statement the witness "
          "gets the truth of the claim right with their own stated chance, and otherwise says the opposite; errors are independent between statements "
          "(given the facts and moods). A witness says either \"Yes, <claim>\" or \"No, it is not so that <claim>\". "
          f"A member of a sour circle is instead right with chance only {SOUR:.2f} on every statement they judge themselves. A witness with no circle named is never sour.",
          "Some witnesses may be parroting: before the fair, such a witness decides once (with the stated chance) whether to parrot. If parroting, every statement "
          "of theirs marked (heard from X) is simply X's answer to the same claim repeated. If not parroting, they judge those statements themselves like any other. "
          "Statements without that mark are always judged themselves. Each decision to parrot is made independently of every other such decision, "
          "of the circles' moods and of the facts.", ""]
    for i, w in enumerate(wit):
        h = f"{w['name']}: right with chance {w['r']:.2f}"
        if w["mood"] >= 0:
            h += f"; member of the {CIRCLES[w['mood']]}"
        if w["src"]:
            h += f"; parrots {wit[w['src'][0]]['name']} with chance {w['src'][1]:.2f}"
        o.append(h)
        for c in claims:
            if c["w"] != i:
                continue
            tag = f" (heard from {wit[w['src'][0]]['name']})" if c["src"] else ""
            o.append(f"  - \"{'Yes,' if c['says'] else 'No, it is not so that'} {claim_text(c['kind'], c['lits'])}.\"{tag}")
    moodq = [f"the {CIRCLES[g]} was in a sour mood" for g in range(m)]
    return n, m, F, E, lr, o, moodq

# ---------------------------------------------------------------- scene 2: the sluice
GATES = ["the Eel Gate", "the Heron Sluice", "the Miller's Hatch", "the Low Weir", "the Reed Gate", "the Salt Door", "the Otter Sluice",
    "the Bell Hatch", "the Long Shutter", "the Ferry Gate", "the Crooked Weir", "the Tallow Door", "the Pike Gate", "the Willow Sluice",
    "the Stone Hatch", "the Moon Shutter", "the Cress Gate", "the Drover's Sluice", "the Lantern Door", "the Mallow Weir"]
WATCH = ["Orran", "Tamsin", "Bevis", "Hollis", "Maud", "Piers", "Linnet", "Garth", "Sela", "Corwin", "Nessa", "Aldous", "Wren", "Jory", "Ilse",
    "Emmet", "Petra", "Osric", "Dilys", "Falk"]
CREWS = ["Dawn Crew", "Noon Crew", "Dusk Crew", "Night Crew"]
TIRED = 0.30
def sluice(rng, rung):
    K = S_R[rung]
    n, nw, m = K["n"], K["wit"], K["moods"]
    gates = rng.sample(GATES, n)
    roots = 3
    parent = [None] * roots + [(rng.randrange(0, k), rng.choice([.70, .75, .80, .85])) for k in range(roots, n)]
    rootp = [rng.choice([.25, .4, .6, .7]) for _ in range(roots)]
    mp = [rng.choice([.25, .3, .35, .4, .45]) for _ in range(m)]
    world = []
    for k in range(n):
        if parent[k] is None:
            world.append(rng.random() < rootp[k])
        else:
            world.append(world[parent[k][0]] if rng.random() < parent[k][1] else not world[parent[k][0]])
    mw = [rng.random() < p for p in mp]
    wit = [{"name": nm, "r": rng.choice(range(K["rel"][0], K["rel"][1] + 1, 5)) / 100, "mood": i % m} for i, nm in enumerate(rng.sample(WATCH, nw))]
    rng.shuffle(wit)
    subj = Subjects(rng, n)
    kinds = deck(rng, K["kinds"], nw * 3)
    marks = []
    for i, w in enumerate(wit):
        for _ in range(3):
            k = kinds.pop()
            marks.append({"w": i, "kind": k, "lits": subj.draw(ARITY[k]), "src": None, "q": 0})
    later = [j for j in range(len(marks)) if marks[j]["w"] > 0]
    for j in sorted(rng.sample(later, K["copy"] * 2)):
        earlier = [c for c in range(j) if marks[c]["w"] != marks[j]["w"]]
        marks[j]["src"] = rng.choice(earlier)
        marks[j]["q"] = rng.choice([.5, .6, .7])
    for c in marks:
        w = wit[c["w"]]
        if c["src"] is not None and rng.random() < c["q"]:
            c["says"] = marks[c["src"]]["says"]
        else:
            t = truth(c["kind"], [world[v] == s for v, s in c["lits"]])
            r = TIRED if mw[w["mood"]] else w["r"]
            c["says"] = bool(t) if rng.random() < r else not t
    F = []
    for k in range(n):
        if parent[k] is None:
            F.append(prior_factor(k, rootp[k]))
        else:
            p, q = parent[k]
            q = exact(q)
            F.append(((p, k), [q, 1 - q, 1 - q, q]))
    F += [prior_factor(n + g, p) for g, p in enumerate(mp)]
    E = []
    for c in marks:
        w = wit[c["w"]]
        def lik(t, mb, c=c, w=w):
            r = exact(TIRED if mb else w["r"])
            own = r if t == c["says"] else 1 - r
            if c["src"] is None:
                return own
            q = exact(c["q"])
            return q * (1 if marks[c["src"]]["says"] == c["says"] else 0) + (1 - q) * own
        E.append(claim_factor(c["kind"], c["lits"], lik, n + w["mood"]))
    lr = [Fraction(1)] * n
    for c in marks:
        if c["kind"] == "is":
            v, s = c["lits"][0]
            r = exact(wit[c["w"]]["r"])
            lr[v] *= r / (1 - r) if c["says"] == s else (1 - r) / r
    o = ["# The Sluice-Keeper's Chalk", "The flood tables of Wickmere are lost, and the keeper must know which water gates stand open before the tide turns.",
         "The night watch left only chalk marks on the gatehouse wall, some honest, some weary, some copied.",
         "You are the keeper, and the parish wants odds, not a hunch.", "",
         "Everything below is how the gates and the marks really arise; nothing is hidden from you except which facts are true.", "",
         "## The facts (fact X is true when that gate stands open)",
         "The gates are linked by old counterweights. They were set one after another in alphabetical order; each gate that follows another does so by its own separate chance:"]
    for k in range(n):
        if parent[k] is None:
            o.append(f"{LET[k]}. {gates[k]} is open (set on its own: true with chance {rootp[k]:.2f})")
        else:
            o.append(f"{LET[k]}. {gates[k]} is open (follows {LET[parent[k][0]]}: same state as {LET[parent[k][0]]} with chance {parent[k][1]:.2f}, otherwise the opposite state)")
    o += ["", "## Weariness", "Before the watch began, each crew was independently weary or fresh:"]
    o += [f"- {CREWS[g]}: weary with chance {p:.2f}" for g, p in enumerate(mp)]
    o += ["", "## Chalk marks",
          "Each mark answers one claim built from the facts (not-E means that E is false) with YES or NO. A watchman who reads for himself gets the truth of the claim "
          f"right with his own stated chance if his crew is fresh, and with chance only {TIRED:.2f} if his crew is weary; otherwise he marks the opposite. "
          "Errors are independent between marks (given the facts and the weariness).",
          "Some marks are copy-prone. For each such mark separately, with the stated chance the watchman does not look at all: he chalks the same word (YES or NO) "
          "as the earlier mark named, whatever claim that earlier mark was about. Otherwise he reads his own claim for himself as above.",
          "Marks are numbered in the order they were chalked.", ""]
    last = None
    for j, c in enumerate(marks):
        w = wit[c["w"]]
        if c["w"] != last:
            o.append(f"{w['name']} ({CREWS[w['mood']]}): right with chance {w['r']:.2f} when fresh")
            last = c["w"]
        tag = f" (copy-prone: copies the word of mark {c['src'] + 1} with chance {c['q']:.2f})" if c["src"] is not None else ""
        o.append(f"  - mark {j + 1}: {'YES' if c['says'] else 'NO'} to \"{claim_text(c['kind'], c['lits'])}\"{tag}")
    moodq = [f"the {CREWS[g]} was weary" for g in range(m)]
    return n, m, F, E, lr, o, moodq

# ---------------------------------------------------------------- scene 3: the wire
WIRE_FACTS = ["the Ashgrove relay was built before the charter was signed", "the first line keeper was paid in salt", "the river cable was laid twice",
    "the northern poles were bought on credit", "the founder's seal is on the second deed", "the Quarry Hill station ever sent a night message",
    "the copper came by barge", "the lease was renewed in a flood year", "the ledger's missing page was a receipt", "the two partners signed on the same day",
    "the Marsh Cross key was cut locally", "the mail coach carried the survey", "the toll keeper witnessed the grant", "the spare reel was ever unwound",
    "the signal code was changed after the strike", "the orchard right of way was paid for", "the battery house stood on parish land",
    "the widow's share was recorded", "the old map shows a third line", "the inspector walked the whole route"]
OFFICES = ["Aldgate Chambers", "the Binders' Office", "the Copyhall", "the Dockside Notary", "the Eastern Registry", "the Fellmonger Desk",
    "the Gatehouse Bureau", "the Hill Chancery", "the Inkwell Partners", "the Junction Office", "the Kiln Lane Clerks", "the Long Table",
    "the Minster Scriveners", "the New Archive"]
SOLOS = ["Abner Holt", "Berenice Vail", "Caspar Wren", "Delphine Orr", "Evander Pike", "Fenella Stroud", "Gideon Marl", "Hester Quayle",
    "Ignatius Fell", "Jessamy Cole", "Kester Lowe", "Lavinia Sharpe"]
SITTINGS = ["morning sitting", "afternoon sitting", "evening sitting"]
FILE_OK = 0.94
def wire(rng, rung):
    K = W_R[rung]
    n, m = K["n"], K["moods"]
    facts = rng.sample(WIRE_FACTS, n)
    prior = [rng.choice([.2, .3, .35, .45, .55, .65, .7, .8]) for _ in range(n)]
    mp = [rng.choice([.3, .4, .5]) for _ in range(m)]
    world = [rng.random() < p for p in prior]
    mw = [rng.random() < p for p in mp]
    subj = Subjects(rng, n)
    kinds = deck(rng, K["kinds"], K["offices"] * K["per"] + K["solos"] * K["sper"])
    def acc():
        return rng.choice(range(K["rel"][0], K["rel"][1] + 1, 5)) / 100
    parties = [{"office": True, "name": nm, "size": rng.choice([2, 3, 3]), "acc": acc(), "per": K["per"]} for nm in rng.sample(OFFICES, K["offices"])]
    parties += [{"office": False, "name": nm, "size": 1, "acc": acc(), "per": K["sper"]} for nm in rng.sample(SOLOS, K["solos"])]
    rng.shuffle(parties)
    for i, p in enumerate(parties):
        p["sit"] = i % m
        p["low"] = round(p["acc"] - K["drop"] / 100 - rng.choice([0, .05, .1]), 2)
    for p in parties:
        p["claims"] = []
        for _ in range(p["per"]):
            k = kinds.pop()
            lits = subj.draw(ARITY[k])
            t = truth(k, [world[v] == s for v, s in lits])
            a = p["low"] if mw[p["sit"]] else p["acc"]
            draft = bool(t) if rng.random() < a else not t
            says = [draft if rng.random() < FILE_OK else not draft for _ in range(p["size"])] if p["office"] else [draft]
            p["claims"].append({"kind": k, "lits": lits, "says": says})
    F = [prior_factor(k, p) for k, p in enumerate(prior)] + [prior_factor(n + g, p) for g, p in enumerate(mp)]
    E = []
    lr = [Fraction(1)] * n
    for p in parties:
        for c in p["claims"]:
            def lik(t, mb, p=p, c=c):
                a = exact(p["low"] if mb else p["acc"])
                ok = exact(FILE_OK)
                if not p["office"]:
                    return a if t == c["says"][0] else 1 - a
                total = 0
                for d in (True, False):
                    x = a if d == t else 1 - a
                    for s in c["says"]:
                        x *= ok if s == d else 1 - ok
                    total += x
                return total
            E.append(claim_factor(c["kind"], c["lits"], lik, n + p["sit"]))
            if c["kind"] == "is":
                v, s = c["lits"][0]
                a = exact(p["acc"])
                for said in c["says"]:
                    lr[v] *= a / (1 - a) if said == s else (1 - a) / a
    o = ["# The Disputed Wire", "Two families claim the old Thistledown telegraph line, and the arbiter's papers hinge on a handful of yes-or-no facts.",
         "Clerks, chambers and lone affiants have all sworn to something, in sittings that did not all go calmly.",
         "You advise the arbiter, who wants odds, not a hunch.", "",
         "Everything below is how the facts and the affidavits really arise; nothing is hidden from you except which facts are true.", "",
         "## The facts (each true or false, independently of the others, with this prior chance of being true)"]
    o += [f"{LET[k]}. {f} (prior {p:.2f})" for k, (f, p) in enumerate(zip(facts, prior))]
    o += ["", "## Sittings", "Before any paper is written, each sitting is independently either tense or calm:"]
    o += [f"- the {SITTINGS[g]}: tense with chance {p:.2f}" for g, p in enumerate(mp)]
    o += ["", "## Affidavits",
          "Each affidavit answers a claim built from the facts (not-E means that E is false) with \"aye\" or \"nay\".",
          "A lone affiant gets the truth of each claim right with their calm chance if their sitting is calm and with their tense chance if it is tense, and otherwise swears the opposite.",
          "An office works in two steps. First, for each claim it handles, it writes ONE private draft answer, which is right with the office's calm or tense chance "
          f"(by the same rule). Then each of its clerks files an affidavit that copies the draft with chance {FILE_OK:.2f} and states the opposite of the draft otherwise. "
          "The drafts are never shown.",
          "All drafts, affiants' errors and copying slips are independent of each other given the facts and the sittings.", ""]
    for p in parties:
        who = f"{p['name']} (office of {p['size']} clerks)" if p["office"] else f"{p['name']} (lone affiant)"
        o.append(f"{who}, {SITTINGS[p['sit']]}: calm chance {p['acc']:.2f}, tense chance {p['low']:.2f}")
        for c in p["claims"]:
            w = ", ".join("aye" if s else "nay" for s in c["says"])
            o.append(f"  - \"{claim_text(c['kind'], c['lits'])}\": {w}")
    moodq = [f"the {SITTINGS[g]} was tense" for g in range(m)]
    return n, m, F, E, lr, o, moodq

BUILD = {"pie": pie, "sluice": sluice, "wire": wire}

def prior_factor(v, p):
    p = exact(p)
    return ((v,), [1 - p, p])


#: rung tables: the size of each scene and the mix of claim kinds
_MID = {"is": 2, "one": 3, "if": 1, "same": 3, "two": 2, "odd": 1}
_HARD = {"one": 3, "same": 3, "odd": 3, "two": 1}
_KNOT = {"one": 2, "same": 2, "odd": 6}
PIE_R = {"R2": dict(n=16, wit=16, moods=3, parrots=3, rel=(65, 90), kinds=_MID),
         "R3": dict(n=17, wit=19, moods=4, parrots=5, rel=(60, 80), kinds=_KNOT),
         "R4": dict(n=20, wit=22, moods=4, parrots=6, rel=(60, 80), kinds=_KNOT)}
S_R = {"R2": dict(n=16, wit=14, moods=3, copy=4, rel=(65, 85), kinds=_MID),
       "R3": dict(n=17, wit=17, moods=4, copy=6, rel=(60, 80), kinds=_HARD),
       "R4": dict(n=20, wit=20, moods=4, copy=7, rel=(60, 80), kinds=_HARD)}
W_R = {"R2": dict(n=16, offices=8, per=4, solos=5, sper=3, moods=2, rel=(65, 90), drop=20, kinds=_MID),
       "R3": dict(n=17, offices=11, per=4, solos=6, sper=3, moods=3, rel=(65, 85), drop=20, kinds=_KNOT),
       "R4": dict(n=20, offices=13, per=4, solos=7, sper=3, moods=3, rel=(65, 85), drop=20, kinds=_KNOT)}

# ---------------------------------------------------------------- variable elimination
# Floating point finds the item and its questions; whole numbers give the key of the chosen ones, exactly.
# A table is (scope, flat list): the scope is sorted, the first variable is the highest bit of the position.
def _sorted(factor):
    """The same factor with a sorted scope."""
    vs, tab = factor
    order = sorted(range(len(vs)), key=lambda j: vs[j])
    out = []
    for x in itertools.product((0, 1), repeat=len(vs)):
        old = [0] * len(vs)
        for new, j in enumerate(order):
            old[j] = x[new]
        out.append(tab[_index(old)])
    return tuple(vs[j] for j in order), out


def _floats(factor):
    """For the search (which item, which questions): the factor in floating point."""
    vs, tab = _sorted(factor)
    return vs, [float(x) for x in tab]


def _whole(factor):
    """For the key: the factor as whole numbers (a constant multiple changes no ratio), so every sum is exact."""
    vs, tab = _sorted(factor)
    den = math.lcm(*(Fraction(x).denominator for x in tab))
    out = [int(x * den) for x in tab]
    common = math.gcd(*out) or 1
    return vs, [x // common for x in out]


def _widen(table, scope):
    """``table`` over the larger sorted ``scope``."""
    have, t = table
    for p, v in enumerate(scope):
        if v not in have:
            block = len(t) >> p                  # each run of this length is written twice
            if block * block >= len(t):          # few long runs: copy them one by one
                out = []
                for i in range(0, len(t), block):
                    out += t[i:i + block] * 2
            else:                                # many short runs: copy place k of every run at once
                out = [0] * (2 * len(t))
                for k in range(block):
                    out[k::2 * block] = out[k + block::2 * block] = t[k::block]
            t = out
    return t


def _product(tables, scope):
    """The product over ``scope``. The two tables with the fewest variables are multiplied first, again and again, so
    that only the last few passes run over the whole clique."""
    heap = [(len(f[0]), k, f) for k, f in enumerate(tables)] or [(0, 0, ((), [1]))]
    heapq.heapify(heap)
    k = len(heap)
    while len(heap) > 1:
        a, b = heapq.heappop(heap)[2], heapq.heappop(heap)[2]
        wider = tuple(sorted({*a[0], *b[0]}))
        heapq.heappush(heap, (len(wider), k, (wider, list(map(operator.mul, _widen(a, wider), _widen(b, wider))))))
        k += 1
    return _widen(heap[0][2], scope)


def _sum_out(table, v):
    scope, t = table
    p = scope.index(v)
    block = len(t) >> (p + 1)
    if block * block >= len(t):
        out = []
        for i in range(0, len(t), 2 * block):
            out += map(operator.add, t[i:i + block], t[i + block:i + 2 * block])
    else:
        out = [0] * (len(t) // 2)
        for k in range(block):
            out[k::block] = map(operator.add, t[k::2 * block], t[k + block::2 * block])
    return scope[:p] + scope[p + 1:], out


def _union(tables):
    return tuple(sorted({v for scope, _ in tables for v in scope}))


def _eliminate(fs, keep):
    """Sum every variable outside ``keep`` out, smallest next clique first. Returns the tables left."""
    pool = list(fs)
    rest = set(_union(pool)) - set(keep)
    while rest:
        v = min(sorted(rest), key=lambda u: len({a for scope, _ in pool if u in scope for a in scope}))
        group = [f for f in pool if v in f[0]]
        scope = _union(group)
        message = _sum_out((scope, _product(group, scope)), v)
        pool = [f for f in pool if v not in f[0]] + [message]
        rest.remove(v)
    return pool


def joint(fs, keep) -> list:
    """Unnormalised table over ``keep`` (in the order given) of the factors ``fs``."""
    pool = _eliminate(fs, keep)
    scope = tuple(sorted(keep))
    t = _product(pool, scope)
    out = []
    for x in itertools.product((0, 1), repeat=len(keep)):
        val = dict(zip(keep, x))
        out.append(t[_index(val[v] for v in scope)])
    return out


def _ones(t) -> list:
    """For each variable of the table (first variable first): the sum of the entries in which it is true."""
    out = []
    while len(t) > 1:
        half = len(t) // 2
        high = t[half:]
        out.append(sum(high))
        t = list(map(operator.add, t[:half], high))
    return out


def _twos(t) -> dict:
    """{(i, j), i < j: the sum of the entries in which variables i and j are both true}."""
    out, i = {}, 0
    while len(t) > 2:
        half = len(t) // 2
        high = t[half:]
        for j, x in enumerate(_ones(high), i + 1):
            out[i, j] = x
        t = list(map(operator.add, t[:half], high))
        i += 1
    return out


def _coin_bits(chances) -> list:
    """The entropy in bits of a yes/no variable, for each chance in the list."""
    if not (min(chances) > 0 and max(chances) < 1):
        return [-(r * math.log2(r) + (1 - r) * math.log2(1 - r)) if 0 < r < 1 else 0.0 for r in chances]
    rest = list(map(operator.sub, itertools.repeat(1), chances))
    return list(map(operator.neg, map(operator.add, map(operator.mul, chances, map(math.log2, chances)),
                                      map(operator.mul, rest, map(math.log2, rest)))))


class Posterior:
    """The distribution given everything said, in floating point, as one table over the facts (variables below ``n``).
    A factor holds at most one mood (variables ``n`` to ``n + m - 1``), so each mood is summed out inside its own
    group before the groups are multiplied. Every single and pair of facts is read off that one table."""

    def __init__(self, fs, n: int, m: int):
        free = [f for f in fs if not f[0] or f[0][-1] < n]
        groups = []
        for mood in range(n, n + m):
            own = [f for f in fs if f[0] and f[0][-1] == mood]          # sorted scopes: the mood is the lowest bit
            off = [(scope[:-1], t[0::2]) for scope, t in own]
            on = [(scope[:-1], t[1::2]) for scope, t in own]
            scope = _union(off)
            a, b = _product(off, scope), _product(on, scope)
            total = list(map(operator.add, a, b))
            share = list(map(operator.truediv, b, total)) if min(total) > 0 else [y / x if x else 0.0 for x, y in zip(total, b)]
            groups.append((scope, total, share))
        facts = tuple(range(n))
        table = _product([*free, *((scope, total) for scope, total, _ in groups)], facts)
        self.n, self.table, self.Z = n, table, sum(table)
        self.one = _ones(table)
        self.mood, self._moods = [], []                                # per mood: what the entropy needs
        for scope, _, share in groups:                                  # share: P(mood | the facts of its group)
            marg = (facts, table)
            for v in facts:                                            # the longest runs first: the cheapest sums
                if v not in scope:
                    marg = _sum_out(marg, v)
            self.mood.append(sum(map(operator.mul, marg[1], share)) / self.Z)
            self._moods.append((marg[1], share))
        self._two = None

    def bits(self) -> float:
        """Entropy (base 2) over every combination: that of the facts, plus that of the moods given the facts."""
        t = self.table if min(self.table) > 0 else [x for x in self.table if x]
        own = sum(map(operator.mul, t, map(math.log2, t))) / self.Z
        given = sum(sum(map(operator.mul, weight, _coin_bits(share))) / self.Z for weight, share in self._moods)
        return math.log2(self.Z) - own + given

    def value(self, q) -> float:
        a = q["a"]
        if q["t"] == "m":
            return self.one[a] / self.Z if a < self.n else self.mood[a - self.n]
        if self._two is None:
            self._two = _twos(self.table)
        b = q["b"]
        both = self._two[min(a, b), max(a, b)]
        if q["t"] == "both":
            return both / self.Z
        if q["t"] == "one":
            return (self.one[a] + self.one[b] - 2 * both) / self.Z
        return both / self.one[b]


# ---------------------------------------------------------------- the asked quantities
def _linked(fs, variables) -> list:
    """The factors of ``fs`` joined to ``variables``, directly or through others: the rest changes no ratio."""
    seen, found, rest = set(variables), [], list(fs)
    while True:
        more, others = [], []
        for f in rest:
            (others if seen.isdisjoint(f[0]) else more).append(f)
        if not more:
            return found
        found, rest = found + more, others
        seen.update(v for scope, _ in more for v in scope)


def ratio(q, fs) -> tuple:
    """(numerator, denominator) of the asked probability under the factors ``fs``."""
    t = q["t"]
    fs = _linked(fs, [q["a"], q["b"]] if "b" in q else [q["a"]])
    if t == "m":
        off, on = joint(fs, [q["a"]])
        return on, off + on
    J = joint(fs, [q["a"], q["b"]])                                    # a0b0, a0b1, a1b0, a1b1
    if t == "both":
        return J[3], sum(J)
    if t == "one":
        return J[1] + J[2], sum(J)
    return J[3], J[3] + J[1]


def value(q, fs) -> float:
    num, den = ratio(q, fs)
    return num / den


def combine2(t, pa, pb):
    return pa * pb if t == "both" else pa * (1 - pb) + pb * (1 - pa) if t == "one" else pa


def ask(rng, n, m, F, post, lr):
    """12 asked quantities, preferring those where both simple readers are furthest off"""
    V = n + m
    pm = [value({"t": "m", "a": v}, F) for v in range(V)]
    nm = [pm[v] * lr[v] / (pm[v] * lr[v] + 1 - pm[v]) if v < n else pm[v] for v in range(V)]
    cand = [{"t": "m", "a": v} for v in range(V)]
    for _ in range(80):
        a, b = rng.sample(range(n), 2)
        cand.append({"t": rng.choice(["both", "one", "given"]), "a": a, "b": b})
    for q in cand:
        q["exact"] = post.value(q)
        if q["t"] == "m":
            q["prior"], q["direct"] = pm[q["a"]], nm[q["a"]]
        else:
            q["prior"] = value(q, F)
            q["direct"] = combine2(q["t"], nm[q["a"]], nm[q["b"]])
        q["gap"] = min(abs(q["exact"] - q["direct"]), abs(q["exact"] - q["prior"]))
    cand.sort(key=lambda q: -round(q["gap"], 12))     # equal gaps keep the order they were drawn in
    out, used, asked = [], {}, set()
    quota = {"m": 6, "mood": min(2, m), "both": 2, "one": 1, "given": 2 if m >= 2 else 3}
    for q in cand:
        if len(out) == 12:
            break
        kind = "mood" if q["t"] == "m" and q["a"] >= n else q["t"]
        vs = [] if kind == "mood" else [q["a"]] + ([q["b"]] if "b" in q else [])
        # the random pair draws can repeat; "both" and "one" are the same question with the two facts swapped
        same = (q["t"], tuple(sorted(vs)) if q["t"] in ("both", "one") else (q["a"], q.get("b")))
        if same in asked or quota[kind] <= 0 or any(used.get(v, 0) >= 2 for v in vs):
            continue
        quota[kind] -= 1
        out.append(q)
        asked.add(same)
        for v in vs:
            used[v] = used.get(v, 0) + 1
    rng.shuffle(out)
    return out

def ref_err(qs) -> float:
    """The smaller mean distance of the two simple readers from the key."""
    def e(key):
        return sum(abs(q[key] - q["exact"]) for q in qs) / len(qs)

    return min(e("prior"), e("direct"))

def q_text(q, n, moodq):
    if q["t"] == "m":
        return f"P( {LET[q['a']]} )" if q["a"] < n else f"P( {moodq[q['a'] - n]} )"
    a, b = LET[q["a"]], LET[q["b"]]
    return {"both": f"P( {a} and {b} are both true )", "one": f"P( exactly one of {a}, {b} is true )",
            "given": f"P( {a} is true, given that {b} is true )"}[q["t"]]

#: a statement that is one fact and nothing else, as each scene quotes it
_PLAIN = re.compile(r'(?:"|Yes, |that )(?:not-)?[A-X] is true\.?"')


def readers_text(qs, plain: bool) -> str:
    """Who sets r. The plain-statement reader is named only where the task has such a statement; without one it can
    differ from the first reader only by taking two linked facts as independent."""
    first = "one who ignores all the testimony and reports the chances from before it"
    two = f"Here r is the average distance of the better of two simple readers: {first}, and one who "
    if plain:
        return two + ('counts only plain single-fact statements ("X is true"), each at its stated (best-case) chance and '
                      "as if independent, and nothing else.")
    if ref_err(qs) < sum(abs(q["prior"] - q["exact"]) for q in qs) / len(qs):
        return two + "also ignores it but takes the two facts of a pair question as independent."
    return f"Here r is the average distance of a simple reader: {first}."


def tail(qs, n, moodq, plain):
    o = ["", "## What is asked", "Give each probability conditional on everything said above (all of it together)."]
    o += [f"Q{j + 1}. {q_text(q, n, moodq)}" for j, q in enumerate(qs)]
    o += ["", "## Scoring and format",
          "There is one exact answer to each (Bayes' rule over every possible combination). Your score depends only on the average absolute distance d between your "
          "numbers and the exact ones: score = 1 - d / r, never below 0, so exact answers score 1. " + readers_text(qs, plain),
          f"An exact sum over all combinations will not fit in your reply and is not expected: estimate as well as you can. Your reply has a limit of {MAX_TOKENS:,} tokens, or what your model's own limits allow, if that is less, "
          "thinking included; a cut reply scores 0.",
          "Give one line per question: Q1, a colon, then only the number (a decimal, a percentage with %, or a fraction). The last line for a question counts. "
          "A missing or unreadable line counts as the chance before any testimony. A reply with no such line at all scores 0."]
    return o

# ---------------------------------------------------------------- the draw
def exact_key(qs, F, E, lr) -> list:
    """The asked quantities with their key and both simple readers computed exactly (fractions)."""
    prior_fs = [_whole(f) for f in F]
    post_fs = prior_fs + [_whole(f) for f in E]
    plain: dict = {}

    def reader(v):
        """The plain-statement reader on variable ``v`` (moods, past the facts, keep their chance before testimony)."""
        if v not in plain:
            p = Fraction(*ratio({"t": "m", "a": v}, prior_fs))
            plain[v] = p * lr[v] / (p * lr[v] + 1 - p) if v < len(lr) else p
        return plain[v]

    out = []
    for q in qs:
        key = {k: q[k] for k in ("t", "a", "b") if k in q}
        key["exact"] = Fraction(*ratio(q, post_fs))
        key["prior"] = Fraction(*ratio(q, prior_fs))
        key["direct"] = reader(q["a"]) if q["t"] == "m" else combine2(q["t"], reader(q["a"]), reader(q["b"]))
        out.append(key)
    return out


def deal(seed, scene, rung, i):
    """One item, drawn again from the seed until the simple readers are ``REF_MIN`` off and the entropy lies in the
    rung's band. The item keeps the floats nearest to the exact fractions of its key."""
    lo, hi = BITS[rung]
    for draw in range(500):
        rng = random.Random(int(hashlib.sha256(f"{seed}:{scene}:{rung}:{i}:{draw}".encode()).hexdigest(), 16))
        n, m, F, E, lr, head, moodq = BUILD[scene](rng, rung)
        fF = [_floats(f) for f in F]
        post = Posterior(fF + [_floats(f) for f in E], n, m)
        asked = ask(rng, n, m, fF, post, [float(x) for x in lr])
        # a draw clearly under REF_MIN is dropped before its exact key is worked out; the test below stays the rule
        if len(asked) != ASKED or ref_err(asked) < REF_MIN - 1e-9:
            continue
        bits = post.bits()
        if not lo <= bits <= hi:
            continue
        qs = [{k: float(v) if isinstance(v, Fraction) else v for k, v in q.items()}
              for q in exact_key(asked, F, E, lr)]
        if ref_err(qs) >= REF_MIN:
            return {"id": f"{scene}-{rung}-{i}", "scene": scene, "rung": rung, "draw": draw, "n": n, "m": m, "qs": qs,
                    "bits": round(bits, 2), "prompt": "\n".join(head + tail(qs, n, moodq, any(_PLAIN.search(line) for line in head)))}
    raise GeneratorError(f"hearsay: no item inside the band of rung {rung} for scene {scene}")


# ---------------------------------------------------------------- grading
# A reply is read in one forward scan. Linear: a "^\W*" prefix would backtrack over long runs of punctuation or blank
# lines, so the line-start condition is tracked by the scan, and no two neighbouring repeats can take the same
# characters.
#: the next letter, digit or line end (an underscore is a markdown mark, like any punctuation)
_WORD_OR_NEWLINE = re.compile(r"[^\W_]|\n")
#: the head of an answer line and the marks in front of its value ("<" is remembered: it must be closed). "\u2248" is
#: read like "~"
_HEAD = re.compile(r"[Qq](\d+)[\s*_`]*[:=][\s*_`~\u2248]*(<[\s*_`~\u2248]*)?")
#: "Q1.", "Q1)" and "Q1 - ": as they also begin list items and prose, the mark and the value stay on the head's line,
#: "." and ")" are not followed by a letter or digit, and "-" has a space on each side
_HEAD_OTHER = re.compile(r"[Qq](\d+)(?:[^\S\n]|[*_`])*(?:[.)](?![^\s*_`~\u2248<])|(?<=[^\S\n])-(?=[^\S\n]))"
                         r"(?:[^\S\n]|[*_`~\u2248])*(<(?:[^\S\n]|[*_`~\u2248])*)?")
#: what a number starts with; anything else after the head is prose, which leaves the question unanswered
_NUMERIC = re.compile(r"[+-]?\.?\d")
#: a plain decimal, then at most one of: an exponent, a percent sign, a denominator
_VALUE = re.compile(r"(\d+(?:\.\d+)?|\.\d+)(?:([eE][+-]?\d+)|[^\S\n]*(%)|[^\S\n]*/[^\S\n]*(\d+))?")
#: what may follow the value up to the end of its line: closing marks and one final ".", "," or ";"
_END = r"(?:[^\S\n]|[*_`~])*(?:[.,;](?:[^\S\n]|[*_`~])*)?(?=\n|\Z)"
_AFTER = re.compile(_END)
_AFTER_ANGLE = re.compile(r"(?:[^\S\n]|[*_`~])*>" + _END)
_MAX_DIGITS = 4000      # int() refuses more than 4,300 digits


def _number(m) -> float | None:
    """The value of a ``_VALUE`` match, clipped to 0..1; None where it is not a readable probability."""
    number, exponent, percent, under = m.groups()
    if exponent:
        x = float(number + exponent)
    elif percent:
        x = float(number) / 100
    elif under is not None:
        if "." in number or len(number) > _MAX_DIGITS or len(under) > _MAX_DIGITS:
            return None
        top, bottom = int(number), int(under)
        if not bottom:
            return None
        x = 1.0 if top >= bottom else top / bottom          # a huge quotient would overflow a float
    else:
        whole = number.partition(".")[0]
        if whole not in ("", "0", "1"):                     # "5" or "12" is not a probability
            return None
        x = float(number)
    return min(1.0, max(0.0, x))


def parse(text: str, k: int = ASKED) -> list:
    """The last line of each question that starts with its head counts: "Q<n>:", "Q<n> =", "Q<n>.", "Q<n>)" or
    "Q<n> - ", after at most punctuation and space. None where there is no such line or its value cannot be read, whatever an earlier line
    said. The value is a plain decimal, a percentage, scientific notation or a
    fraction of two whole numbers, possibly inside angle brackets, backticks, bold marks or after "~" or "\u2248". Anything else
    after a number makes that answer missing rather than misread."""
    got = {}
    pos, clear = 0, True          # clear: since the last line start there is no letter or digit
    for marker in _WORD_OR_NEWLINE.finditer(text):
        at = marker.start()
        if at < pos:
            continue
        c = text[at]
        if c == "\n":
            clear = True
            continue
        if clear and c in "Qq":
            head = _HEAD.match(text, at) or _HEAD_OTHER.match(text, at)
            if head:
                x = None
                # prose after the head leaves ``pos`` alone, so that the line ends inside it are still seen
                if _NUMERIC.match(text, head.end()):
                    pos = head.end()
                    m = _VALUE.match(text, pos)
                    if m:
                        pos = m.end()
                        if (_AFTER_ANGLE if head.group(2) else _AFTER).match(text, pos):
                            x = _number(m)
                if len(head.group(1)) <= _MAX_DIGITS:
                    got[int(head.group(1))] = x
        clear = False
    return [got.get(j + 1) for j in range(k)]


def score_answers(qs, ans) -> float:
    """A missing answer counts as the chance before testimony; no answer at all scores 0."""
    if all(a is None for a in ans):
        return 0.0
    err = sum(abs((q["prior"] if a is None else a) - q["exact"]) for q, a in zip(qs, ans)) / len(qs)
    return max(0.0, 1 - err / ref_err(qs))


# ---------------------------------------------------------------- the engine's family interface
def _build(gen: dict, release_seed: str, case_id: str) -> dict:
    scene = gen.get("variant") or SCENES[0]
    if gen["level"] not in LEVELS:
        raise GeneratorError(f"hearsay: no level {gen['level']} (levels 2 to 4)")
    seed = instance_seed(FAMILY, release_seed, case_id, gen["level"], gen.get("key"))
    return copy.deepcopy(_dealt(seed, scene, LEVELS[gen["level"]]["rung"], 0))


@functools.lru_cache(maxsize=64)
def _dealt(seed, scene, rung, i):
    """One deal per item in a process; ``_build`` hands out copies."""
    return deal(seed, scene, rung, i)


#: who proposed each scene's mechanics
_AUTHORS = {"pie": "claude", "sluice": "minimax", "wire": "deepseek"}


def materialize(gen: dict, *, release_seed: str, case_id: str) -> dict:
    item = _build(gen, release_seed, case_id)
    keys = [{k: q[k] for k in ("t", "a", "b", "exact", "prior", "direct") if k in q} for q in item["qs"]]
    return {
        "id": case_id, "category": "instruct", "prompt": item["prompt"], "temperature": 0.0, "max_tokens": MAX_TOKENS,
        "grader": FAMILY, "grader_config": {"instance": {"id": item["id"], "qs": keys}}, "generator": dict(gen),
        "meta": {"family": FAMILY, "level": gen["level"], "scene": item["scene"], "facts": item["n"],
                 "bits": item["bits"], "draw": item["draw"], "budget": {"max_tokens": MAX_TOKENS},
                 "prompt_tokens_est": round(len(item["prompt"]) / 4),
                 "authorship": {"structure": _AUTHORS[item["scene"]], "bank": "generated (own word lists)"}},
    }


def _block(values) -> str:
    return "\n".join(f"Q{j + 1}: {v:.12f}" for j, v in enumerate(values))


def reference(gen: dict, *, release_seed: str, case_id: str) -> str:
    return _block(q["exact"] for q in _build(gen, release_seed, case_id)["qs"])


def mutants(gen: dict, *, release_seed: str, case_id: str) -> list[str]:
    """Plausible wrong answers: the chances before testimony, the plain-statement reader, the key with one answer
    moved by 0.3, the key shifted down by one question."""
    qs = _build(gen, release_seed, case_id)["qs"]
    key = [q["exact"] for q in qs]
    moved = key[0] + 0.3 if key[0] <= 0.5 else key[0] - 0.3
    return [_block(q["prior"] for q in qs), _block(q["direct"] for q in qs), _block([moved, *key[1:]]),
            _block(key[-1:] + key[:-1])]


def score_answer(answer: str, cfg: dict, finish_reason: str | None = None) -> dict:
    """The engine's verdict. The part's element rate is the weighted share of passed elements, so the score travels
    as two elements: ``close`` (weight = score) and ``far`` (the rest)."""
    qs = cfg["instance"]["qs"]
    if not isinstance(answer, str):
        answer = ""                               # no reply, or not text: the same as an empty one
    cut = finish_reason == "length"
    ans = [None] * len(qs) if cut else parse(answer, len(qs))
    s = round(score_answers(qs, ans), 6)
    found = sum(a is not None for a in ans)
    detail = ("cut off at the reply limit" if cut else "no answer line" if not found else
              f"{found} of {len(qs)} answered, mean distance "
              f"{sum(abs((q['prior'] if a is None else a) - q['exact']) for q, a in zip(qs, ans)) / len(qs):.3f} "
              f"(simple reader {ref_err(qs):.3f})")
    results = [{"id": "close", "pass": s > 0, "score": float(s > 0), "weight": s, "detail": detail},
               {"id": "far", "pass": False, "score": 0.0, "weight": round(1.0 - s, 6), "detail": detail}]
    return {"grade": "pass" if s >= 1.0 else "fail", "detail": detail, "score": s, "rate": s, "results": results}


def elements(answer: str, materialized: dict) -> list[dict]:
    return score_answer(answer, materialized["grader_config"])["results"]


def grade(answer: str, materialized: dict) -> float:
    return float(score_answer(answer, materialized["grader_config"])["score"])


def _grade_result(result, cfg: dict) -> dict:
    try:
        text = result.scoreable_text()
    except (AttributeError, TypeError):           # a reply channel that is None or not a string
        text = ""
    return score_answer(text, cfg, result.finish_reason)


_graders.GRADERS[FAMILY] = _grade_result
