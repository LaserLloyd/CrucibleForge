"""ONESTORE ("One store, many orders") - staged Everyday instructions pack (MakoBench 4.5, part chat/h6_know, level 2):
many exact small rules that all draw on one store. Single turn, no tools, graded by code, no judge.

Three scenes, one per ``variant``. Levels 1 to 3 (14, 20 and 26 lines) for all three; level 4 (32 lines) for inn and floats:

* ``box``    letters for shop signs: word pattern, word lengths, first letter, banned letters; no word twice;
* ``inn``    one dinner of four plates per guest, exact spoonfuls of two ingredients, refusals, and no shared
             ingredient between a starter and the sweet served just before;
* ``floats`` four things per float with an exact load and two "heavier than" rules; each thing exists once.

Every instance is planted first and the store is exactly what the planted solution uses, so the best value is known
by construction. Every scene is redrawn from the seed until no single-pass player without a model passes its line
(0.25 of the scale for box, 0.15 for the two others). Score: (value - filler) / (whole store - filler), clipped to 0..1, where ``filler`` is the mean of
200 random first-fit runs. A cut reply, an empty one or one without an ANSWER block scores 0.

The word lists are this family's own (no third-party source). Code and lists sit in this one file so that the
grader stamp covers both. Grader name ``onestore`` is registered below, at import: ``graders.py`` itself is hashed
into the stamps of stored rows, so a new pack must not edit it.
"""
from __future__ import annotations

import collections
import copy
import functools
import hashlib
import itertools
import random
import re

from . import GeneratorError, instance_seed
from .. import graders as _graders

FAMILY = "onestore"
REVISION = "os-1"
#: level -> rung name (the name is part of the draw) and number of lines
LEVELS = {1: {"rung": "easy", "lines": 14}, 2: {"rung": "sep", "lines": 20}, 3: {"rung": "hard", "lines": 26},
          4: {"rung": "xhard", "lines": 32}}
SCENES = ("box", "inn", "floats")
#: scene box stops at level 3; the engine's family-wide sweeps take the first variant and every level, so inn leads
VARIANTS = ("inn", "floats", "box")
#: the reply limit, thinking included, stated in every prompt (the set file carries the same number as its budget)
MAX_TOKENS = 128000
RUNGS = {v["rung"]: v["lines"] for v in LEVELS.values()}

# ---------------------------------------------------------------- word lists for scene box
THING = """ants apples aprons arrows badges bags balls bananas barrels baskets beads beans bells belts benches berries birds biscuits blankets boats bolts bonnets books boots bottles bowls boxes brooms brushes buckets buckles buns buttons cabbages cakes candles caps carpets carrots carts cats chairs cheeses cherries chisels clocks cloths clogs coats coins combs cookies cords corks crabs crackers crates cups curtains cushions dates dishes dolls donkeys doors drums ducks eggs fans feathers ferns figs files flags flasks flutes forks frames frogs gates gifts gloves goats grapes hammers hampers hats hens hinges hives honeys hooks horns jackets jars jellies jugs kettles keys kites knives ladders lamps lanterns leeks lemons lids limes locks loaves mallets maps masks mats melons mirrors mittens mops mugs muffins nails needles nets nuts oars olives onions owls paddles pails paints pans peaches pears pegs pens peppers pickles pies pillows pins pipes plates plums pots prunes puddings pumps quills quilts rabbits radishes rakes ribbons rings robes rolls ropes rugs rulers sacks saddles sandals sausages saws scarves scissors seeds shawls shells shoes shovels sieves skates slippers soaps socks spades spices spoons stamps stools straps tables tarts teapots tents thimbles tiles tins tools tops towels toys trays trousers trunks tubs turnips twines umbrellas vases vests violins wagons wallets whistles wicks wigs yams yarns zithers"""
ACTION = """admire adore ask bake bind boil borrow box braid brew bring brush build bundle buy carry carve catch change check choose chop claim clean clip collect colour comb cook count cover craft cut darn deliver dig dip dry dust dye enjoy examine fetch fill find fix fold forge fry gather get gift glaze glue grab grate grease grind grow guard hang heat help hide hire hoard hold hunt iron join judge keep knit knot label lace lend lift like line load love make mend mind mix move name need oil order own pack paint patch peel pick pile plait plant pluck polish pour press price print prize pull push quilt raise rent repair rescue rinse roast rub save scrub seal seek sell send sew shape share shine show sift skin slice soak sort spin stack stamp starch stew stir stitch store stuff swap sweep take taste tend test tie tint toast trade trim try tune turn twist unpack use value view want warm wash watch wax weave weigh wipe wrap zip"""
DESCRIBING = """able amber ample ancient antique azure baby bare best big black blue bold brass brave brief bright broad bronze brown bumpy busy calm cheap cheery chief chilly choice clay clean clear clever cloth cold cool copper coral cosy crisp curly curved cute daily dainty damp dandy dark dear deep dense dim dotted double dry dull dusty eager early easy elegant empty exact extra faded fair famous fancy fat fine firm first flat fleecy foreign free fresh frilly frosty fuzzy gaudy gentle giant gilded glad glass glossy golden good grand great green grey handy happy hardy heavy hollow homely honest huge humble icy idle ivory jade jolly juicy jumbo just keen kind knitted lacy large last late lavish lean leather light lilac little lively local long loose loud lovely low lucky lumpy mauve meek mellow merry mighty mild mint mixed modern mossy narrow navy neat new nice nimble noble novel odd old olive orange ornate oval pale paper patched pearly perfect pink plain plump plush polished pretty prime proper proud purple quaint queer quick quiet rare raw ready real red rich ripe rosy rough round royal rubber ruby rustic rusty safe salty sandy satin scarlet second secret sharp shiny short silent silken silver simple sleek slim small smart smooth snug soft solid sound sour special spicy spotted square stale steady steel stiff stout straw striped strong sturdy sunny super sweet swift tall tame tan tartan tasty teal tender thick thin tidy tiny tough true twin ugly unique upright useful usual vast velvet violet vivid warm wavy waxed wee whole wide wild wise wooden woollen woven yellow young zany zesty"""
def words(s):
    return sorted(set(s.split()))
V = {"A": words(ACTION), "D": words(DESCRIBING), "T": words(THING)}

C = collections.Counter
LIMIT = f"""You have at most {MAX_TOKENS:,} output tokens for this reply, including any thinking, or what your model's own limits allow, if that is less, and a reply that is cut off scores zero. You cannot try every combination: stop searching well before the limit and answer with the best set you have found."""

def score_rule(I, counted, clause, one):
    """The applied score in plain words, with the item's own numbers. ``clause`` has a gap for the largest whole
    count that scores 0; the printed Z is rounded to one decimal and never reaches the first count that scores."""
    low = int(I["filler"])
    z = min(round(I["filler"], 1), low + 0.9)
    return (f"Score = ({counted} - Z) / (N - Z), never below 0. Here N = {I['total']} and Z = {z:.1f}: {clause.format(low)} "
            f"scores nothing. Z is what random first-fit choosing reaches on average; every {one} above it counts.")


def tail(n, example, row="numbers", extra=""):
    return f"""
ANSWER
End with a block exactly like this, one row per numbered item (1 to {n}), and nothing after it:
ANSWER
1: {example}
2: -
...
(a dash means that item is left blank)
Only rows under a line that says just ANSWER are read. Under another heading, or with no such line, the reply scores zero. Rows in a table, or written like "1 - ...", are not read, and a row with words added after its {row} is not counted.{extra}
"""

# ---------------------------------------------------------------- scene box (Claude)
BOXPAT = {"DT": "DESCRIBING THING", "ADT": "ACTION DESCRIBING THING", "DDT": "DESCRIBING DESCRIBING THING", "ADDT": "ACTION DESCRIBING DESCRIBING THING"}
def make_box(rng, n):
    voc = {r: sorted(rng.sample(V[r], round(len(V[r]) * 0.35))) for r in "ADT"}
    used, lines, rules = set(), [], []
    for _ in range(n):
        p = rng.choice(list(BOXPAT))
        ws = []
        for r in p:
            w = rng.choice([w for w in voc[r] if w not in used])
            used.add(w)
            ws.append(w)
        s = "".join(ws)
        absent = [c for c in "eaorstilnudc" if c not in s]
        if len(absent) < 3:
            absent += [c for c in "bfghjkmpqvwxyz" if c not in s]
        lines.append(ws)
        rules.append({"pattern": p, "lens": [len(w) for w in ws], "first": s[0], "ban": "".join(sorted(rng.sample(absent, 3)))})
    supply = C("".join(w for ws in lines for w in ws))
    return {"voc": voc, "lines": rules, "supply": dict(sorted(supply.items())), "total": sum(supply.values()), "witness": [" ".join(w) for w in lines]}

def prompt_box(I):
    n = len(I["lines"])
    box = "  ".join(f"{a.upper()}={v}" for a, v in I["supply"].items())
    S = [f"Sign {i}: {BOXPAT[r['pattern']]}; word lengths {'+'.join(map(str, r['lens']))} = {sum(r['lens'])} letters; first letter {r['first'].upper()}; no "
         + " and no ".join(c.upper() for c in r["ban"]) + " anywhere on it" for i, r in enumerate(I["lines"], 1)]
    return f"""THE LAST BOX OF LETTERS

Tove Brindle paints the shop signs of Market Row, and every sign is finished with wooden letters glued onto the board.
The letter cutter has retired, and all she has left is one box: {I['total']} letters for {n} signs that are due at sunrise.
You choose the words. Each glued letter is gone for good, so a letter used on one sign cannot be used on another.

THE BOX ({I['total']} letters)
{box}

THE {n} SIGNS
""" + "\n".join(S) + f"""

RULES
1. A sign's text is exactly the words of its pattern, in that order, each taken from the matching word list below (spelled exactly as listed). No other words.
2. Only letters count. Spaces are free and capitals do not matter.
3. Word lengths, the first letter and the banned letters of each sign must be met. Example: for "DESCRIBING THING; word lengths 3+4 = 7 letters; first letter R; no E", RED MUGS does not fit (it has an E), while RAW FIGS fits (R first, 3+4 letters, no E).
4. A word may appear only once across all signs.
5. The box is shared. Signs are checked in number order: a sign is painted only if it meets its rules AND the letters it needs are still in the box after the painted signs before it. A sign that fails takes no letters and no words. You may leave a sign blank.

SCORING
What counts is the number of letters on painted signs: a sign with 14 letters counts 14. It is possible to paint all {n} signs and empty the box exactly ({I['total']}). That is very hard. {score_rule(I, "letters on painted signs", "painting {} or fewer letters", "letter")}
{LIMIT}
""" + tail(n, "WORD WORD", "words") + f"""
WORD LISTS
ACTION: {' '.join(I['voc']['A'])}

DESCRIBING: {' '.join(I['voc']['D'])}

THING: {' '.join(I['voc']['T'])}
"""

def options_box(I):
    out = []
    for r in I["lines"]:
        slots = [[w for w in I["voc"][t] if len(w) == r["lens"][k] and not set(r["ban"]) & set(w) and (k or w[0] == r["first"])] for k, t in enumerate(r["pattern"])]
        out.append({" ".join(ws): (C("".join(ws)), len("".join(ws)), frozenset(ws)) for ws in itertools.product(*slots) if len(set(ws)) == len(ws)})
    return out

# ---------------------------------------------------------------- scene inn (second form, 2026-12-25)
COURSES = ("starter", "main", "side", "sweet")
GOODS = "apple barley butter cheese egg flour honey milk nut onion".split()
DISHES = {k: [x.strip() for x in v.split(",")] for k, v in {
 "starter": "leek soup, trout cakes, bean dip, ham rolls, carrot broth, mushroom cups, smoked eel, turnip soup, pear salad, crab toast, radish plate, cabbage parcels, herring bites, parsnip soup, beet salad, shrimp pot, celery boats, duck pate, cucumber cups, sorrel soup, lentil dip, salmon rolls, pea broth, mussel bowl, spinach puffs, pumpkin soup",
 "main": "eel pie, ham stew, lamb roast, stuffed cabbage, bean casserole, mushroom tart, fried trout, goose leg, venison pie, potato dumplings, salmon bake, rabbit stew, beef hash, duck roast, lentil loaf, pork chop, crab gratin, chicken pot, mutton curry, cod fillet, quail pan, turkey slices, squash bake, veal ragout, mackerel grill, sausage ring",
 "side": "mashed potato, glazed carrots, buttered cabbage, baked beans, roast turnip, creamed leeks, mushroom rice, pickled beets, warm lentils, parsnip chips, green peas, braised fennel, fried sprouts, stewed kale, potato cakes, red cabbage, spinach mash, roast pumpkin, bean salad, celery gratin, garlic toast, corn fritters, pickled radish, swede mash, herb dumplings, grilled leeks",
 "sweet": "plum tart, baked pears, cherry pudding, ginger cake, poppy rolls, pear crumble, lemon custard, carrot cake, quince jelly, spice biscuits, berry fool, rhubarb pie, almond brittle, fig loaf, raisin buns, cocoa cream, plum dumplings, date slices, cherry pancakes, vanilla flan, saffron buns, peach trifle, pumpkin pie, currant scones, mint wafers, apricot strudel"}.items()}
DISHES["side"][2] = "steamed cabbage"
#: further dishes, drawn from only when a level has more lines than the lists above (so lower levels draw as before)
MORE = {k: v.split(", ") for k, v in {
 "starter": "onion broth, cheese straws, sprat toast, chestnut soup, pickled herring, barley broth",
 "main": "herring pie, ox stew, pheasant roast, cheese pudding, pike dumplings, pea hotpot",
 "side": "fried parsnips, buttered noodles, stewed beans, onion rings, barley pilaf, boiled samphire",
 "sweet": "honey cake, apple fritters, walnut loaf, curd tart, sloe jelly, oat biscuits"}.items()}
INN = {"easy": (4, 1), "sep": (9, 1), "hard": (9, 2), "xhard": (9, 2)}   # most portions of one ingredient in a dish; ingredients a guest refuses
def shares(I, a, b):
    return bool(set(I["dishes"][a]["uses"]) & set(I["dishes"][b]["uses"]))
def link(I, sweet, starter):
    return not shares(I, sweet, starter)
def split4(t):
    return t.split(", ")
def make_inn(rng, n, rung):
    R, nban = INN[rung]
    dishes = {}
    for c in COURSES:
        for d in sorted(rng.sample(DISHES[c] + (MORE[c] if n > len(DISHES[c]) else []), n)):
            dishes[d] = {"course": c, "uses": {x: rng.randint(1, R) for x in sorted(rng.sample(GOODS, 3))}}
    me = {"dishes": dishes}
    cols = [rng.sample([d for d in dishes if dishes[d]["course"] == c], n) for c in COURSES]
    def bad(i):   # a planted dinner needs two ingredients that sit in two or more of its dishes, enough absent ones, and the tray rule
        cnt = C(x for k in cols for x in dishes[k[i]]["uses"])
        return max(0, 2 - sum(v > 1 for v in cnt.values())) + max(0, nban - (len(GOODS) - len(cnt))) + (i > 0 and not link(me, cols[3][i - 1], cols[0][i]))
    cost = sum(map(bad, range(n)))
    for _ in range(40000):
        if not cost:
            break
        k = rng.choice(cols)
        a, b = rng.sample(range(n), 2)
        k[a], k[b] = k[b], k[a]
        new = sum(map(bad, range(n)))
        if new <= cost:
            cost = new
        else:
            k[a], k[b] = k[b], k[a]
    if cost:
        return make_inn(rng, n, rung)
    lines = []
    plant = list(zip(*cols))
    for ds in plant:
        tot = C()
        cnt = C(x for d in ds for x in dishes[d]["uses"])
        for d in ds:
            tot.update(dishes[d]["uses"])
        want = sorted(rng.sample(sorted(x for x in cnt if cnt[x] > 1), 2))
        lines.append({"wants": {x: tot[x] for x in want}, "refuses": sorted(rng.sample([x for x in GOODS if x not in cnt], nban))})
    return {"dishes": dishes, "lines": lines, "supply": {d: 1 for d in dishes}, "total": n, "witness": [", ".join(ds) for ds in plant]}

def prompt_inn(I):
    n = len(I["lines"])
    card = "\n".join(f"{c.upper()}S\n" + "\n".join(f"  {d}: " + ", ".join(f"{v} {x}" for x, v in e["uses"].items()) for d, e in I["dishes"].items() if e["course"] == c) for c in COURSES)
    S = [f"Guest {i}: wants exactly " + " and ".join(f"{v} {x}" for x, v in l["wants"].items()) + f"; refuses {' and '.join(l['refuses'])}" for i, l in enumerate(I["lines"], 1)]
    return f"""LAST NIGHT AT THE FERRY INN

Marit Oster closes her inn for the winter tomorrow, and {n} guests are at the tables for the last dinner.
The boat has stopped bringing food, so she has cooked everything that was left: {4 * n} different dishes, one plate of each. A plate that goes to one guest is gone for the others.
You choose who gets what.

THE KITCHEN TABLE (one plate of each dish; the numbers are the spoonfuls of ten counted ingredients in it)
{card}

THE {n} GUESTS
""" + "\n".join(S) + f"""

RULES
1. A dinner is exactly four plates: one starter, one main, one side and one sweet, in that order.
2. Each guest names two ingredients and an exact number of spoonfuls for each. Add up that ingredient over the guest's four plates: the sum must be exactly the number named, for both ingredients. Example: "wants exactly 5 egg and 3 milk" is met when the starter has 2 egg and 1 milk, the main 3 egg and no milk, the side 2 milk and no egg, and the sweet neither. Other ingredients may be there in any amount, unless refused.
3. None of the four plates contains an ingredient the guest refuses. Only the ingredients listed for a dish count, whatever its name says.
4. Dinners go out in guest order on one tray, and the same taste must not come twice in a row: if guest number i-1 was served, the starter of guest i must have NO ingredient in common with the sweet of guest i-1. After a guest who was not served, any starter will do. Guest 1 may have any starter.
5. There is one plate of each dish. Guests are checked in number order: a guest is served only if the dinner meets rules 1 to 4 AND none of its four plates went to a guest served before. A dinner that fails uses up nothing, and that guest counts as not served. You may leave a guest without a dinner.

SCORING
What counts is the number of guests served. It is possible to serve all {n} guests, and that clears the kitchen table exactly. That is very hard. {score_rule(I, "guests served", "serving {} or fewer guests", "guest")}
{LIMIT}
""" + tail(n, "starter, main, side, sweet", "dishes", ' Separate the four dishes with commas; a row that uses ";", "/" or another separator between them is not counted.')

def options_inn(I):
    by = [[d for d, e in I["dishes"].items() if e["course"] == c] for c in COURSES]
    U = {d: e["uses"] for d, e in I["dishes"].items()}
    out = []
    for l in I["lines"]:
        (a, va), (b, vb) = l["wants"].items()
        o = {}
        half = collections.defaultdict(list)
        ok = [[d for d in k if not set(l["refuses"]) & set(U[d])] for k in by]
        for y, z in itertools.product(ok[2], ok[3]):
            half[U[y].get(a, 0) + U[z].get(a, 0), U[y].get(b, 0) + U[z].get(b, 0)].append((y, z))
        for s, m in itertools.product(ok[0], ok[1]):
            for y, z in half.get((va - U[s].get(a, 0) - U[m].get(a, 0), vb - U[s].get(b, 0) - U[m].get(b, 0)), ()):
                o[", ".join((s, m, y, z))] = (C((s, m, y, z)), 1, frozenset())
        out.append(o)
    return out

# ---------------------------------------------------------------- scene floats (skeleton from a proposal by GPT-6.3 Astra)
KIT = {"instrument": "accordion bagpipe banjo bassoon bugle cello clarinet cornet cymbal dulcimer fiddle fife flute gong guitar harp horn lute lyre mandolin oboe organ piccolo rattle recorder saxophone tabor tambourine trombone trumpet tuba viola whistle zither".split(),
       "beast": "badger bear beaver camel crane crow deer donkey dragon eagle fox frog goat goose hare hedgehog heron horse lion lynx mole moose otter owl ox peacock pig rabbit ram raven seal squirrel stork swan tiger toad tortoise whale wolf wren".split(),
       "lantern": "acorn anchor apple arrow barrel basket bell boat boot bottle bridge candle castle cloud clover comet cone crown cube cup drum feather flame flower heart kettle key kite leaf moon mushroom pear pumpkin shell ship spiral star sun tower tulip".split(),
       "banner": "amber autumn bakers barley brewers bronze butchers carters cobblers copper coopers crimson drapers emerald farmers fishers frost glaziers golden grocers harvest indigo ivory joiners masons midnight millers miners orchard potters purple river saddlers scarlet silver smiths spring tailors weavers winter".split()}
FLO = {"easy": (3.0, 2), "sep": (20.0, 2), "hard": (30.0, 2), "xhard": (40.0, 2)}   # heaviest piece as a multiple of the number of floats; comparisons per float
def make_floats(rng, n, rung):
    k, ncmp = FLO[rung]
    R = round(k * n)
    parts = {c: sorted(rng.sample(KIT[c], n)) for c in KIT}
    kg = {c: {w: rng.randint(1, R) for w in parts[c]} for c in KIT}
    cols = list(KIT)
    order = [rng.sample(parts[c], n) for c in cols]
    lines, plant = [], []
    for t in zip(*order):
        w = [kg[c][x] for c, x in zip(cols, t)]
        pairs = [(a, b) for a, b in itertools.permutations(range(4), 2) if w[a] > w[b]]
        rel = sorted(rng.sample(pairs, min(ncmp, len(pairs))))
        lines.append({"load": sum(w), "heavier": [[cols[a], cols[b]] for a, b in rel]})
        plant.append(" ".join(t))
    return {"kg": kg, "lines": lines, "supply": {f"{c}:{x}": 1 for c in cols for x in parts[c]}, "total": n, "witness": plant}

def prompt_floats(I):
    n = len(I["lines"])
    T = "\n".join(f"{c.upper()}S: " + "  ".join(f"{w}={v}" for w, v in sorted(I["kg"][c].items(), key=lambda x: (x[1], x[0]))) for c in KIT)
    S = [f"Float {i}: load {l['load']}" + "".join(f"; {a} heavier than {b}" for a, b in l["heavier"]) for i, l in enumerate(I["lines"], 1)]
    return f"""THE LANTERN PROCESSION

On the longest night of the year the town of Hallowmere sends {n} little hand-pulled floats through its streets.
Every float carries four things from the one town shed: a musical instrument, a carved beast, a paper lantern in some shape, and a cloth banner.
Each thing in the shed exists only once, so what rides on one float cannot ride on another. The old hand carts tip over unless their load is exactly right.

THE SHED (weights in grams)
{T}

THE {n} FLOATS
""" + "\n".join(S) + f"""

RULES
1. A float carries exactly one instrument, one beast, one lantern and one banner. Write their four names in that order, for example "1: kazoo yak teapot velvet" (made-up names: none of them is in this shed).
2. The four weights must add up to exactly the load printed for the float.
3. Where the float's line says that one thing is heavier than another, its weight must be strictly greater; equal weights do not count. Example: for "load 20; beast heavier than banner", an instrument of 8, a beast of 5, a lantern of 4 and a banner of 3 fit; an instrument of 8, a beast of 4, a lantern of 4 and a banner of 4 do not.
4. The shed is shared. Floats are checked in number order: a float rolls only if it meets rules 1 to 3 AND none of its four things rides on a float that rolled before it. A float that fails uses up nothing. You may leave a float empty.

SCORING
What counts is the number of floats that roll. It is possible to send all {n} floats out, and that empties the shed exactly. That is very hard. {score_rule(I, "floats that roll", "rolling {} or fewer floats", "float")}
{LIMIT}
""" + tail(n, "instrument beast lantern banner", "four names")

def options_floats(I):
    out = []
    cols = list(KIT)
    A, B, D, E = (I["kg"][c] for c in cols)
    by = collections.defaultdict(list)
    for z, w in itertools.product(D, E):
        by[D[z] + E[w]].append((z, w))
    for l in I["lines"]:
        o = {}
        hv = [(cols.index(a), cols.index(b)) for a, b in l["heavier"]]
        for x, y in itertools.product(A, B):
            for z, w in by.get(l["load"] - A[x] - B[y], ()):
                kg = (A[x], B[y], D[z], E[w])
                if all(kg[a] > kg[b] for a, b in hv):
                    o[f"{x} {y} {z} {w}"] = (C(f"{c}:{v}" for c, v in zip(cols, (x, y, z, w))), 1, frozenset())
        out.append(o)
    return out

# ---------------------------------------------------------------- shared
MAKE = {"box": lambda rng, n, rung: make_box(rng, n), "inn": make_inn, "floats": make_floats}
PROMPT = {"box": prompt_box, "inn": prompt_inn, "floats": prompt_floats}
OPTIONS = {"box": options_box, "inn": options_inn, "floats": options_floats}
def fits(I, acc, i, t):
    """May text t stand at position i beside the accepted texts acc (None = not filled)? Looks both ways."""
    if I["scene"] != "inn":
        return True
    ds = split4(t)
    return not (i and acc[i - 1] and not link(I, split4(acc[i - 1])[-1], ds[0])) and not (i + 1 < len(acc) and acc[i + 1] and not link(I, ds[-1], split4(acc[i + 1])[0]))

def walk(I, opts, choice):
    """Signs, orders or stages in number order; choice[i] is a text or None. Returns (value, reasons)."""
    box = C(I["supply"])
    used = set()
    acc = [None] * len(choice)
    val = 0
    why = []
    for i, t in enumerate(choice):
        o = opts[i].get(t) if t else None
        r = "blank" if not t else "rule" if o is None else "neighbour" if not fits(I, acc, i, t) else "reuse" if used & o[2] else "supply" if o[0] - box else "ok"
        if r == "ok":
            box -= o[0]
            used |= o[2]
            val += o[1]
            acc[i] = t
        why.append(r)
    return val, why

def clean(I, t):
    def one(x):
        return " ".join(re.sub(r"[^a-z ]", " ", x.lower()).split())
    return ", ".join(x for x in map(one, t.split(",")) if x) if I["scene"] == "inn" else one(t)

def parse(I, text):
    lines = text.split("\n")
    start = None
    for i, l in enumerate(lines):
        if l.strip().strip("*#`: ").upper() == "ANSWER":
            start = i
    if start is None:
        return None
    ans = {}
    for l in lines[start + 1:]:
        m = re.match(r"^\W*(?:(?:sign|guest|float)\s*)?(\d{1,3})\s*[:.)]\s*(.*)$", l.strip(), re.I)
        if m:
            ans[int(m.group(1))] = clean(I, m.group(2))
    return [ans.get(i) or None for i in range(1, len(I["lines"]) + 1)]

def norm(I, v):
    return max(0.0, min(1.0, (v - I["filler"]) / (I["total"] - I["filler"])))
def grade_instance(I, text, cut=False):
    ch = None if cut else parse(I, text)
    if ch is None:
        return 0.0, {"value": 0, "why": [], "answered": False}
    v, why = walk(I, OPTIONS[I["scene"]](I), ch)
    return norm(I, v), {"value": v, "why": why, "answered": True}

class Table:
    """The options packed for speed: a store is one whole number with 12 bits per item (and one field per word, capacity 1).
    Field-wise "use fits in box" is one subtraction: the guard bit above each field survives exactly when it does."""
    def __init__(self, I):
        self.I = I
        self.opts = OPTIONS[I["scene"]](I)
        self.texts = [list(o) for o in self.opts]
        words = sorted({w for o in self.opts for v in o.values() for w in v[2]})
        items = sorted(set(I["supply"]) | {k for o in self.opts for v in o.values() for k in v[0]})
        at = {k: 12 * j for j, k in enumerate(items)} | {(w,): 12 * (len(items) + j) for j, w in enumerate(words)}
        self.guard = sum(1 << (x + 11) for x in at.values())
        self.cap = sum(I["supply"].get(k, 0) << at[k] for k in items) + sum(1 << at[(w,)] for w in words)
        self.val = [[o[t][1] for t in o] for o in self.opts]
        self.use = [[sum(c << at[k] for k, c in v[0].items()) + sum(1 << at[(w,)] for w in v[2]) for v in o.values()] for o in self.opts]
        self.inn = I["scene"] == "inn"
        if self.inn:
            self.head = [[split4(t)[0] for t in T] for T in self.texts]
            self.end = [[split4(t)[-1] for t in T] for T in self.texts]
            D = I["dishes"]
            self.link = {(a, b) for a in D for b in D if link(I, a, b)}
    def live(self, i, ch, box):
        """Row numbers for line i that fit what is left and both filled neighbours; ch holds row numbers or None."""
        g = self.guard
        b = box | g
        c = [r for r, u in enumerate(self.use[i]) if (b - u) & g == g]
        if self.inn:
            if i and ch[i - 1] is not None:
                e = self.end[i - 1][ch[i - 1]]
                c = [r for r in c if (e, self.head[i][r]) in self.link]
            if i + 1 < len(ch) and ch[i + 1] is not None:
                h = self.head[i + 1][ch[i + 1]]
                c = [r for r in c if (self.end[i][r], h) in self.link]
        return c

def filler(I, runs=200, T=None):
    T = T or Table(I)
    rng = random.Random(int(hashlib.sha256(I["id"].encode()).hexdigest()[:12], 16))
    tot = 0
    for _ in range(runs):
        box = T.cap
        ch = [None] * len(T.use)
        for i in range(len(ch)):
            c = T.live(i, ch, box)
            if c:
                ch[i] = rng.choice(c)
                box -= T.use[i][ch[i]]
                tot += T.val[i][ch[i]]
    return tot / runs

def players(I, T=None):
    """No-model players: name -> choice list. Each is one pass without going back. The option they take is the first by the key, then by alphabet."""
    T = T or Table(I)
    n = len(T.use)
    need = C()
    uses = [[v[0] for v in o.values()] for o in T.opts]
    for o in uses:
        for v in o:
            need.update(v.keys())
    def run(pick, key):
        box = T.cap
        left = set(range(n))
        ch = [None] * n
        stock = C(I["supply"])
        while left:
            i = pick(left, ch, box)
            left.discard(i)
            c = T.live(i, ch, box)
            if c:
                r = min(c, key=lambda r: (key(uses[i][r], stock), T.texts[i][r]))
                ch[i] = r
                box -= T.use[i][r]
                stock -= uses[i][r]
        return [None if t is None else T.texts[i][t] for i, t in enumerate(ch)]
    def order(left, ch, box):
        return min(left)
    def tight(left, ch, box):
        return min(left, key=lambda i: (len(T.texts[i]), i))
    def now(left, ch, box):
        return min(left, key=lambda i: (len(T.live(i, ch, box)), i))
    def first(v, s):
        return 0
    def plenty(v, s):
        return round(sum(c * c / s[k] for k, c in v.items()), 9)
    def rare(v, s):
        return sum(c * need[k] for k, c in v.items())
    return {"first fit in order": run(order, first), "first fit, tightest line first": run(tight, first), "fewest choices left first": run(now, first),
            "in order, spend what is plentiful": run(order, plenty), "fewest choices left, spend what is plentiful": run(now, plenty), "fewest choices left, use the hard-to-place first": run(now, rare)}

# ---------------------------------------------------------------- the draw of scene box
#: a box instance on which any no-model player scores above this is drawn again
BOX_LINE = 0.25
#: a player that paints more than this share of the whole box is above BOX_LINE whatever the zero point turns out to
#: be (zero points lie between 0.68 and 0.85 of the box), so the slow zero point is not worked out for such a draw
BOX_SURE = 0.9

class Bits:
    """Scene box only: the six players and the filler of ``Table``, choice for choice, many times faster (the draw of
    a box item tries dozens of instances). Each line's options are bit sets: one per letter and count still in the
    box, one per word."""
    def __init__(self, I, opts):
        self.I = I
        self.opts = opts
        self.texts = [list(o) for o in opts]
        self.all = [(1 << len(T)) - 1 for T in self.texts]
        le = [bytes(49 if c <= k else 48 for c in range(256)) for k in range(64)]   # count <= k -> "1", else "0"
        self.fit = []
        self.has = []
        for T in self.texts:
            joined = [t.replace(" ", "") for t in reversed(T)]
            f = {}
            h = collections.defaultdict(int)
            for a in "abcdefghijklmnopqrstuvwxyz":
                n = bytes(map(str.count, joined, itertools.repeat(a)))
                top = max(n, default=0)
                if top:
                    f[a] = [int(n.translate(le[k]), 2) for k in range(top)]
            for r, t in enumerate(T):
                for w in t.split():
                    h[w] |= 1 << r
            self.fit.append(f)
            self.has.append(h)

    def live(self, i, stock, used):
        m = self.all[i]
        for a, f in self.fit[i].items():
            if stock[a] < len(f):
                m &= f[stock[a]]
        h = self.has[i]
        for w in used:
            if w in h:
                m &= ~h[w]
        return m

    def filler(self, runs=200):
        rng = random.Random(int(hashlib.sha256(self.I["id"].encode()).hexdigest()[:12], 16))
        tot = 0
        for _ in range(runs):
            stock = dict.fromkeys("abcdefghijklmnopqrstuvwxyz", 0) | self.I["supply"]
            used = []
            for i, T in enumerate(self.texts):
                m = self.live(i, stock, used)
                n = m.bit_count()
                if not n:
                    continue
                j = rng.choice(range(n))
                at = 0
                width = m.bit_length()   # the j-th option still possible
                while width > 8:
                    half = width // 2
                    low = m & ((1 << half) - 1)
                    c = low.bit_count()
                    if j < c:
                        m = low
                        width = half
                    else:
                        j -= c
                        m >>= half
                        at += half
                        width -= half
                for _ in range(j):
                    m &= m - 1
                t = T[at + (m & -m).bit_length() - 1]
                for w in t.split():
                    used.append(w)
                    tot += len(w)
                    for a in w:
                        stock[a] -= 1
        return tot / runs

    def players(self):
        """Yields (name, value) of each no-model player of ``players``, the strongest first."""
        n = len(self.texts)
        need = C()
        for o in self.opts:
            for v in o.values():
                need.update(v[0].keys())
        def order(left, count):
            return min(left)
        def tight(left, count):
            return min(left, key=lambda i: (len(self.texts[i]), i))
        def now(left, count):
            return min(left, key=lambda i: (count(i), i))
        def first(v, s):
            return 0
        def plenty(v, s):
            return round(sum(c * c / s[k] for k, c in v.items()), 9)
        def rare(v, s):
            return sum(c * need[k] for k, c in v.items())
        for name, pick, key in (("fewest choices left, spend what is plentiful", now, plenty), ("in order, spend what is plentiful", order, plenty),
                                ("fewest choices left, use the hard-to-place first", now, rare), ("fewest choices left first", now, first),
                                ("first fit, tightest line first", tight, first), ("first fit in order", order, first)):
            stock = C(self.I["supply"])
            used = []
            left = set(range(n))
            value = 0
            while left:
                i = pick(left, lambda i: self.live(i, stock, used).bit_count())
                left.discard(i)
                m = self.live(i, stock, used)
                if not m:
                    continue
                on = bin(m)[:1:-1].encode().translate(bytes.maketrans(b"01", b"\x00\x01"))
                o = self.opts[i]
                t = min(itertools.compress(self.texts[i], on), key=lambda t: (key(o[t][0], stock), t))
                stock -= o[t][0]
                used.extend(o[t][2])
                value += o[t][1]
            yield name, value

def box_zero(I):
    """The zero point of a box draw, or None when some no-model player scores above BOX_LINE on it."""
    B = Bits(I, OPTIONS["box"](I))
    top = 0
    for _, v in B.players():
        if v > BOX_SURE * I["total"]:
            return None
        top = max(top, v)
    zero = B.filler()
    return zero if norm(I | {"filler": zero}, top) <= BOX_LINE else None

def deal(seed, scene, rung, i):
    """Every scene is redrawn from the seed until no single-pass player without a model passes its line: BOX_LINE of
    the scale for box, 0.15 (about 1.7 lines at inn level 4) for the two others."""
    name = "inn2" if scene == "inn" else scene   # the second form of the inn has its own names and its own draws
    for k in range(5000):
        rng = random.Random(int(hashlib.sha256((f"{seed}:{name}:{rung}:{i}" + (f":{k}" if k else "")).encode()).hexdigest(), 16))
        I = {"id": f"{name}-{rung}-{i}", "scene": scene, "rung": rung, "draw": k} | MAKE[scene](rng, RUNGS[rung], rung)
        if scene == "box":
            zero = box_zero(I)
            if zero is None:
                continue
            I["filler"] = zero
            I["prompt"] = PROMPT[scene](I)
            return I
        T = Table(I)
        top = max(walk(I, T.opts, ch)[0] for ch in players(I, T).values())
        if top > 0.86 * I["total"]:
            continue   # no filler is that high: skip the slow step
        I["filler"] = filler(I, T=T)
        I["prompt"] = PROMPT[scene](I)
        if norm(I, top) <= 0.15:
            return I
    raise RuntimeError("no instance without a simple solution")

def witness_text(I):
    return "ANSWER\n" + "\n".join(f"{i}: {t}" for i, t in enumerate(I["witness"], 1))

# ---------------------------------------------------------------- the engine's family interface
#: what a case's grader_config keeps of an instance (everything grading needs; never the planted solution)
_KEPT = ("id", "scene", "rung", "draw", "filler", "total", "supply", "lines", "voc", "dishes", "kg")


def _build(gen: dict, release_seed: str, case_id: str) -> dict:
    scene = gen.get("variant") or SCENES[0]
    if scene == "box" and gen["level"] > 3:
        if not gen.get("variant"):
            raise GeneratorError(f"onestore: no variant given, so scene box is used, and it has no level {gen['level']}; "
                                 "set variant to one of: inn, floats")
        raise GeneratorError(f"onestore: scene box has no level {gen['level']} (levels 1 to 3; inn and floats go to 4)")
    seed = instance_seed(FAMILY, release_seed, case_id, gen["level"], gen.get("key"))
    return copy.deepcopy(_dealt(seed, scene, LEVELS[gen["level"]]["rung"], 0))


@functools.lru_cache(maxsize=64)
def _dealt(seed, scene, rung, i):
    """One deal per item in a process (a deal takes seconds to minutes); ``_build`` hands out copies."""
    return deal(seed, scene, rung, i)


def materialize(gen: dict, *, release_seed: str, case_id: str) -> dict:
    I = _build(gen, release_seed, case_id)
    n = len(I["lines"])
    return {
        "id": case_id, "category": "instruct", "prompt": I["prompt"], "temperature": 0.0, "max_tokens": MAX_TOKENS,
        "grader": FAMILY, "grader_config": {"instance": {k: I[k] for k in _KEPT if k in I}}, "generator": dict(gen),
        "meta": {"family": FAMILY, "level": gen["level"], "scene": I["scene"], "lines": n, "draw": I["draw"],
                 "budget": {"max_tokens": MAX_TOKENS}, "prompt_tokens_est": round(len(I["prompt"]) / 4),
                 "authorship": {"structure": "claude", "bank": "generated (own word lists)",
                                **({"skeleton": "gpt-6.3-astra (proposal)"} if I["scene"] == "floats" else {})}},
    }


def reference(gen: dict, *, release_seed: str, case_id: str) -> str:
    return witness_text(_build(gen, release_seed, case_id))


def mutants(gen: dict, *, release_seed: str, case_id: str) -> list[str]:
    """Plausible wrong answers: one line of the planted solution lost, every line moved down by one, two lines
    swapped, the block without its ANSWER heading."""
    wit = _build(gen, release_seed, case_id)["witness"]

    def block(rows):
        return "ANSWER\n" + "\n".join(f"{i}: {t}" for i, t in enumerate(rows, 1))

    swapped = [wit[1], wit[0], *wit[2:]]
    return [block(["-", *wit[1:]]), block(wit[-1:] + wit[:-1]), block(swapped), block(wit).replace("ANSWER\n", "")]


def score_answer(answer: str, cfg: dict, finish_reason: str | None = None) -> dict:
    """The engine's verdict. The part's element rate is the weighted share of passed elements, so the normalised
    score travels as two elements: ``counted`` (weight = score) and ``short`` (the rest)."""
    I = cfg["instance"]
    if not isinstance(answer, str):
        answer = ""                               # no reply, or not text: the same as an empty one
    cut = finish_reason == "length"
    s, d = grade_instance(I, answer, cut)
    s = round(s, 6)
    n = len(I["lines"])
    why = collections.Counter(w for w in d["why"] if w != "ok")
    detail = ("cut off at the reply limit" if cut else "no ANSWER block" if not d["answered"] else
              f"{d['value']} of {I['total']} used on {d['why'].count('ok')} of {n} lines"
              + ("; failed: " + ", ".join(f"{k} {v}" for k, v in sorted(why.items())) if why else ""))
    results = [{"id": "counted", "pass": s > 0, "score": float(s > 0), "weight": s, "detail": detail},
               {"id": "short", "pass": False, "score": 0.0, "weight": round(1.0 - s, 6), "detail": detail}]
    return {"grade": "pass" if s >= 1.0 else "fail", "detail": detail, "score": s, "rate": s, "results": results,
            "value": d["value"]}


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
