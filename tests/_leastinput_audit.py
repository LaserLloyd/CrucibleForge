"""A second checker for the LEASTINPUT pack that reads only the printed prompt: it parses each program listing and
finds every input's step count backwards, breadth first from the inputs that pass STOP. It shares no code with
``crucibleforge/gen/leastinput.py``."""
import operator
import re

OPS = {"==": operator.eq, "<": operator.lt, "<=": operator.le, ">=": operator.ge}
ATOM = re.compile(r"(?:(\d+) <= )?[a-z]+(?: % (\d+))? (==|<=|>=|<) (\d+)$")


def _cond(text):
    tests = []
    for part in text.strip().split(" and "):
        low, mod, op, num = ATOM.match(part).groups()
        if low:
            tests.append((0, ">=", int(low)))
        tests.append((int(mod or 0), op, int(num)))
    return lambda x: all(OPS[op](x % m if m else x, k) for m, op, k in tests)


def programs(prompt):
    """[(N, stop, [(condition, divisor, times, plus)])] of the printed listings."""
    out = []
    for block in re.findall(r"^```\n(.*?)\n```$", prompt, re.M | re.S):
        lines = block.split("\n")
        stop = _cond(lines[0].removeprefix("STOP if "))
        branches, sizes = [], set()
        for line in lines[2:]:
            c, div, times, plus, n = re.match(
                r"  when (.*?) +:  [a-z]+ = \([a-z]+(?: // (\d+))? \* (\d+) \+ (\d+)\) % (\d+)$", line).groups()
            branches.append((_cond(c), int(div or 1), int(times), int(plus)))
            sizes.add(int(n))
        assert len(branches) == 3 and len(sizes) == 1
        out.append((sizes.pop(), stop, branches))
    return out


def counts(program):
    """Steps of every input; None where the program never stops."""
    N, stop, branches = program
    back = [[] for _ in range(N)]
    val = [None] * N
    front = []
    for x in range(N):
        if stop(x):
            val[x] = 0
            front.append(x)
            continue
        hit = [(x // d * t + p) % N for cond, d, t, p in branches if cond(x)]
        assert len(hit) == 1, (x, hit)          # exactly one instruction is true
        back[hit[0]].append(x)
    k = 0
    while front:
        k += 1
        front = [y for x in front for y in back[x]]
        for y in front:
            val[y] = k
    return val


def plain_reading(text):
    """The first reader of the pack (the development grader's own expression): {program: words}. Quadratic on long
    blank runs, so for short replies only."""
    got = {}
    for m in re.finditer(r"^[\s*`>-]*JOB\s*(\d+)\s*:\s*(.*?)[\s*`]*$", text, re.M):
        got[int(m[1])] = re.sub(r"[,()=*`]", " ", m[2]).split()
    return got
