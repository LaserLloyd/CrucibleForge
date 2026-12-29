"""Second checker for the ONESTORE family: reads only the PRINTED prompt (store, rules per line, word lists, weights),
then removes items one by one from a token list. Another method than the generator's grader, and it imports nothing
from it. Ported from the pack's pilot key audit."""
import re


def read(p):
    if p.startswith("THE LAST BOX"):
        stock = [a.lower() for a, n in re.findall(r"\b([A-Z])=(\d+)", p) for _ in range(int(n))]
        lists = {k: re.search(rf"^{k}: (.+)$", p, re.M).group(1).split() for k in ("ACTION", "DESCRIBING", "THING")}
        rows = [(m[1].split(), [int(x) for x in m[2].split("+")], m[3], re.findall(r"\bno ([A-Z])\b", m[4]))
                for m in re.finditer(r"^Sign \d+: ([A-Z ]+); word lengths ([\d+]+) = \d+ letters; first letter ([A-Z]); (.*)$", p, re.M)]
        return "box", stock, lists, rows
    if p.startswith("LAST NIGHT AT THE FERRY INN"):
        plates, course = {}, None
        for line in p.split("THE KITCHEN TABLE")[1].split("GUESTS\n")[0].split("\n"):
            if line in ("STARTERS", "MAINS", "SIDES", "SWEETS"):
                course = line
            m = re.match(r"^  ([a-z ]+): (.+)$", line)
            if m:
                assert m[1] not in plates
                plates[m[1]] = (course, [x for n, x in re.findall(r"(\d+) ([a-z]+)", m[2]) for _ in range(int(n))])
        stock = list(plates)
        rows = [(int(a), b, int(c), d, e.split(" and ")) for a, b, c, d, e in re.findall(r"^Guest \d+: wants exactly (\d+) ([a-z]+) and (\d+) ([a-z]+); refuses ([a-z ]+)$", p, re.M)]
        return "inn", stock, plates, rows
    assert p.startswith("THE LANTERN PROCESSION")
    weight = {}
    for col in ("instrument", "beast", "lantern", "banner"):
        for w, v in re.findall(r"([a-z]+)=(\d+)", re.search(rf"^{col.upper()}S: (.+)$", p, re.M)[1]):
            weight[col, w] = int(v)
    rows = [(int(a), re.findall(r"; ([a-z]+) heavier than ([a-z]+)", b)) for a, b in re.findall(r"^Float \d+: load (\d+)(.*)$", p, re.M)]
    return "floats", list(weight), weight, rows

def grade(p, ans):
    """ans: list of answer texts or None, in line order. Returns (value, size of the whole supply)."""
    scene, stock, extra, rows = read(p)
    left = list(stock)
    said = []
    prev = None
    val = 0
    def take(items):
        trial = left[:]
        for x in items:
            if x not in trial:
                return False
            trial.remove(x)
        left[:] = trial
        return True
    for row, text in zip(rows, ans):
        words = (text or "").split()
        ok = bool(words)
        items = []
        if scene == "box":
            roles, lens, first, ban = row
            glued = "".join(words)
            ok = (ok and [len(w) for w in words] == lens and all(w in extra[r] for w, r in zip(words, roles)) and glued.startswith(first.lower())
                  and not any(b.lower() in glued for b in ban) and len(set(words)) == len(words) and not set(words) & set(said))
            items = list(glued)
            gain = len(glued)
        elif scene == "inn":
            n1, x1, n2, x2, refuses = row
            plate = [x.strip() for x in (text or "").split(",")]
            words = [plate[-1]]
            gain = 1
            items = plate
            ok = len(plate) == 4 and all(d in extra and extra[d][0] == c for d, c in zip(plate, ("STARTERS", "MAINS", "SIDES", "SWEETS")))
            if ok:
                eaten = [x for d in plate for x in extra[d][1]]
                ok = (eaten.count(x1) == n1 and eaten.count(x2) == n2 and not any(x in eaten for x in refuses)
                      and (prev is None or not any(x in extra[prev[0]][1] for x in extra[plate[0]][1])))
        else:
            load, heavy = row
            items = list(zip(("instrument", "beast", "lantern", "banner"), words))
            gain = 1
            ok = len(words) == 4 and all(x in extra for x in items)
            if ok:
                kilo = {c: extra[c, w] for c, w in items}
                ok = sum(kilo.values()) == load and not any(kilo[a] <= kilo[b] for a, b in heavy)
        if ok and take(items):
            val += gain
            prev = words
            said += words
        else:
            prev = None
    return val, (len(stock) if scene == "box" else len(rows))

