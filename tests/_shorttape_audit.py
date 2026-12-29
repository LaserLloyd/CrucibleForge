"""A second checker for the shortest-tape pack. It reads ONLY the printed prompt (instruction list, job tables) and
runs tapes with its own statement of the three machines' rules, taken from the pilot's second program (another
author for the music box and the ledger; the lighthouse levers were restated separately). It shares no code
with ``crucibleforge/gen/shorttape.py``. No search here: minimality is the search tool's and the stored bank's."""
from __future__ import annotations

import re

BOX = {
    "COPY": lambda a, b, c: (a, a, c), "SWAP": lambda a, b, c: (b, a, c), "TURN": lambda a, b, c: (b, c, a),
    "KEEP": lambda a, b, c: (a, b, a), "ADD": lambda a, b, c: ((a + b) % 16, b, c),
    "BACK": lambda a, b, c: ((b - a) % 16, b, c), "MIX": lambda a, b, c: (a, b ^ a, c),
    "MASK": lambda a, b, c: (a, b, a & b), "JOIN": lambda a, b, c: (a | c, b, c),
    "DBL": lambda a, b, c: ((2 * a) % 16, b, c), "HALF": lambda a, b, c: (a // 2, b, c),
    "SPIN": lambda a, b, c: ((a * 2) % 16 + a // 8, b, c), "TICK": lambda a, b, c: (a, (b + 3) % 16, c),
    "FLIP": lambda a, b, c: (15 - a, b, c), "PILE": lambda a, b, c: (a, min(a + b, 15), c),
    "GAP": lambda a, b, c: (abs(a - b), b, c), "SORT": lambda a, b, c: (min(a, b), max(a, b), c),
    "PEAK": lambda a, b, c: (a, b, max(a, c)), "BITS": lambda a, b, c: (a, b, sum((a >> k) % 2 for k in range(4))),
    "FOLD": lambda a, b, c: (a ^ (a // 2), b, c), "TIMES": lambda a, b, c: ((a * b) % 16, b, c),
    "NUDGE": lambda a, b, c: ((a + 1) % 16 if c % 2 else a, b, c), "DROP": lambda a, b, c: (max(a - c, 0), b, c),
}
LAMP = {
    "LIFT": lambda a, b, c: ((a + b) % 16, b, c), "SINK": lambda a, b, c: ((a - b) % 16, b, c),
    "DARK": lambda a, b, c: (15 - a, b, c), "TREBLE": lambda a, b, c: ((a + a + a) % 16, b, c),
    "TWICE": lambda a, b, c: ((a + a) % 16, b, c), "CHIME": lambda a, b, c: ((a * b) % 16, b, c),
    "TRADE": lambda a, b, c: (b, a, c), "PASS": lambda a, b, c: (a, c, b), "LOOP": lambda a, b, c: (c, b, a),
    "STILL": lambda a, b, c: (a, b, c), "SWELL": lambda a, b, c: (a, b, (c + 5) % 16),
    "CREST": lambda a, b, c: (max(a, b), b, c), "ECHO": lambda a, b, c: (a, a, c),
    "HEAP": lambda a, b, c: (a, (b + a) % 16, c), "HAUL": lambda a, b, c: ((a + c) % 16, b, c),
    "SPAN": lambda a, b, c: (abs(a - b), b, c),
}
MOTH = {
    "GAIN": lambda a, b, c: ((a + b + 1) % 16, b, c), "LEND": lambda a, b, c: (a, (b + c + 1) % 16, c),
    "DEBT": lambda a, b, c: ((a - c - 1) % 16, b, c), "OWED": lambda a, b, c: (a, b, (c - b - 1) % 16),
    "VEIL": lambda a, b, c: (a, b, c ^ a), "WEAVE": lambda a, b, c: (a ^ b, b, c),
    "SNUFF": lambda a, b, c: (a, b, 15 - (a & b)), "ASH": lambda a, b, c: (15 - (a & c), b, c),
    "NIGHT": lambda a, b, c: (a, 15 - b, c), "WING": lambda a, b, c: ((a * 2) % 16 + a // 8, b, c),
    "CURL": lambda a, b, c: (a, b, (c * 2) % 16 + c // 8), "FLIT": lambda a, b, c: (c, b, a),
    "DART": lambda a, b, c: (a, c, b), "SPARK": lambda a, b, c: (a, b, (c + 1) % 16),
    "DIM": lambda a, b, c: (a, (b - 1) % 16, c), "STAMP": lambda a, b, c: (a ^ 6, b, c),
    "WAX": lambda a, b, c: (a, 5, c), "SOOT": lambda a, b, c: (a, b, (c + a) % 16),
}


def read(prompt: str):
    """(machine, printed instruction names, job tables) from the prompt alone."""
    machine = "lamp" if "LIGHTHOUSE" in prompt else "moth" if "MOTH" in prompt else "box"
    block = prompt.split("THE MACHINE", 1)[1].split("THE JOBS", 1)[0]
    ops = re.findall(r"^  ([A-Z]+): ", block, re.M)
    tables = [[int(x) for x in re.findall(r"\d+", line)] for line in re.findall(r"^\s+table: (.*)$", prompt, re.M)]
    return machine, ops, tables


def outputs(machine: str, tape: list[str]) -> list[int]:
    rules = {"box": BOX, "lamp": LAMP, "moth": MOTH}[machine]
    out = []
    for n in range(16):
        s = (n, 0, 0) if machine == "box" else (n, 1, 0) if machine == "lamp" else (n // 4, n % 4, 0)
        for name in tape:
            a, b, c = rules[name](*s)
            s = (b, c, a) if machine == "lamp" else (a, b, c)
        out.append(s[2 if machine == "moth" else 0])
    return out


def score(prompt: str, minima: list[int], tapes: list[list[str]]) -> float:
    machine, ops, tables = read(prompt)
    credit = [1.0, 0.6, 0.4, 0.25]
    total = 0.0
    for table, low, tape in zip(tables, minima, tapes):
        if tape and all(t in ops for t in tape) and outputs(machine, tape) == table:
            extra = len(tape) - low
            total += credit[extra] if 0 <= extra < 4 else 0.15
    return total / len(tables)
