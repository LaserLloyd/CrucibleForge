"""HEARSAY ("Unreliable witnesses"): a live Everyday instructions pack of chat/h6_know. The items and scores of the
draft it was built from, determinism, the exact key against a full enumeration, each grading rule, hostile replies,
the no-model players, the reply limit, and that the pack stays off by default."""
import hashlib
import itertools
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

import pytest

from crucibleforge import config, gen, ladder, profiles, providers, runner, stopflag, verify_cases, version
from crucibleforge.api import ChatResult
from crucibleforge.gen import hearsay
from crucibleforge.graders import grade

ROOT = Path(__file__).resolve().parents[1]
SET = ROOT / "cases/ladder/chat/h6_know/set-5.json"
SEED = "hearsay-test"
# the set: one item per scene, the top level for two of them and the level below for the third
PACK = [("pie", 4), ("sluice", 4), ("wire", 3)]
#: the words added to the printed reply limit, and the set items' text without them and keys, as dealt before
LIMIT_WORDS = ", or what your model's own limits allow, if that is less"
BEFORE = {("pie", 4): ("3698a28ae715b1fe", "2b66f8b08ce13414"),
          ("sluice", 4): ("8c0f0da3637f8025", "7739c6954e4993ef"),
          ("wire", 3): ("5ef4488ea887c1a0", "bd824522b9af3c85")}
#: the sentences changed after the text review: (as printed now, as printed then)
PARROT_WORDS = (" Each decision to parrot is made independently of every other such decision, of the circles' moods "
                "and of the facts.")
FORM_WORDS = ("Give one line per question: Q1, a colon, then only the number (a decimal, a percentage with %, or a "
              "fraction). The last line for a question counts. A missing or unreadable line counts as the chance before "
              "any testimony. A reply with no such line at all scores 0.")
OLD_FORM = "End with exactly 12 lines, one per question, in the form Q<number>: <probability from 0 to 1>."
FIRST = "one who ignores all the testimony and reports the chances from before it"
ONE_READER = f"Here r is the average distance of a simple reader: {FIRST}."
TWO_READERS = (f"Here r is the average distance of the better of two simple readers: {FIRST}, and one who counts only "
               'plain single-fact statements ("X is true"), each at its stated (best-case) chance and as if '
               "independent, and nothing else.")


def as_before(prompt):
    for new, old in ((LIMIT_WORDS, ""), (PARROT_WORDS, ""), (FORM_WORDS, OLD_FORM), (ONE_READER, TWO_READERS)):
        prompt = prompt.replace(new, old)
    return prompt

pytestmark = [pytest.mark.live_ladder, pytest.mark.shipping_default]   # the live cases/ladder packs, bench45 as shipped


def g(scene, level):
    return {"type": "hearsay", "variant": scene, "level": level}


def cid(scene, level):
    return f"PK-H6-HEARSAY-{scene.upper()}-{level}"


def block(values):
    return "\n".join(f"Q{j + 1}: {v:.12f}" for j, v in enumerate(values))


# ------------------------------------------------------------------ the draft's items and scores
#: (scene, rung) -> (prompt digest, key and readers digest, score of a fixed reply, score of the key rounded to one
#: decimal). Taken from the draft's own generator and grader for seed "hearsay-pin", item 0; not from this family.
DRAFT = {
    ("pie", "R2"): ("fc7dab2f05c3eec8", "bd7e3ad8d34205dd", 0.000000, 0.905989),
    ("sluice", "R2"): ("4f2ec12ce22974b0", "4f5825c2740490ff", 0.000000, 0.877531),
    ("wire", "R2"): ("78711026f3494530", "3bfb634b2d1b58ae", 0.005595, 0.887196),
    ("wire", "R3"): ("0d8a09b9d01b0fde", "f4609535b715f8a6", 0.000000, 0.919737),
    ("sluice", "R3"): ("73ffb1acc56189b6", "3ca08da4b2fe5707", 0.000000, 0.907896),
    ("wire", "R4"): ("826f70e9516af8a6", "b3173f024e7b205e", 0.000000, 0.888225),
}


def draft_answers():
    return "\n".join(f"Q{j + 1}: {(j * 7 % 10) / 10 + 0.05:.2f}" for j in range(12) if j != 4)


@pytest.mark.parametrize("scene,rung", sorted(DRAFT))
def test_same_items_and_scores_as_the_draft(scene, rung):
    prompt, keys, fixed, near = DRAFT[scene, rung]
    item = hearsay.deal("hearsay-pin", scene, rung, 0)
    text = ",".join(f"{q[k]:.10f}" for q in item["qs"] for k in ("exact", "prior", "direct"))
    assert hashlib.sha256(as_before(item["prompt"]).encode()).hexdigest()[:16] == prompt
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == keys
    cfg = {"instance": {"qs": item["qs"]}}
    assert hearsay.score_answer(draft_answers(), cfg)["score"] == pytest.approx(fixed, abs=2e-6)
    rounded = "\n".join(f"Q{j + 1}: {round(q['exact'], 1):.1f}" for j, q in enumerate(item["qs"]))
    assert hearsay.score_answer(rounded, cfg)["score"] == pytest.approx(near, abs=2e-6)


# ------------------------------------------------------------------ determinism
@pytest.fixture(scope="module")
def items():
    fam = gen.get("hearsay")
    return {s: fam.materialize(g(s, 2), release_seed=SEED, case_id=cid(s, 2)) for s in hearsay.SCENES}


def test_same_seed_same_items(items, monkeypatch):
    fam = gen.get("hearsay")
    monkeypatch.setattr(fam, "_dealt", fam.deal)          # a second deal, not the one kept from the first
    for s, m in items.items():
        again = fam.materialize(g(s, 2), release_seed=SEED, case_id=cid(s, 2))
        assert json.dumps(again, sort_keys=True) == json.dumps(m, sort_keys=True)
        other = fam.materialize(g(s, 2), release_seed=SEED + "x", case_id=cid(s, 2))
        assert other["prompt"] != m["prompt"]


def test_same_items_under_another_hash_seed(items):
    """A draw that walked a set or a dict in hash order would differ between processes."""
    code = ("import json\nfrom crucibleforge import gen\nf=gen.get('hearsay')\n"
            "out=[f.materialize({'type':'hearsay','variant':s,'level':2},release_seed=%r,"
            "case_id='PK-H6-HEARSAY-%%s-2'%%s.upper()) for s in ('pie','sluice','wire')]\n"
            "print(json.dumps(out,sort_keys=True))" % SEED)
    env = {**os.environ, "PYTHONHASHSEED": "12345", "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == json.dumps([items[s] for s in hearsay.SCENES], sort_keys=True)


# ------------------------------------------------------------------ the exact key
def test_both_kinds_of_sum_agree_with_adding_up_every_case():
    """The exact elimination (the key) and the one posterior table (the search), with factors as the scenes make them:
    facts below ``n``, at most one mood each. Some facts are left out of every claim, so that parts stay unjoined."""
    rng = random.Random(8)
    for _ in range(40):
        n, m = rng.randint(3, 6), rng.randint(1, 3)
        V = n + m
        fs = [((v,), [Fraction(p, 10), 1 - Fraction(p, 10)]) for v in range(V) for p in [rng.randint(1, 9)]]
        for _ in range(rng.randint(1, n)):
            vs = rng.sample(range(n), rng.randint(1, 3))
            if rng.random() < 0.7:
                vs.append(n + rng.randrange(m))
            fs.append((tuple(vs), [Fraction(rng.randint(1, 100), 100) for _ in range(1 << len(vs))]))
        weight = {}
        for x in itertools.product((0, 1), repeat=V):
            w = Fraction(1)
            for vs, tab in fs:
                w *= tab[hearsay._index(x[v] for v in vs)]
            weight[x] = w
        Z = sum(weight.values())

        def chance(test):
            return sum(w for x, w in weight.items() if test(x)) / Z

        a, b = rng.sample(range(n), 2)
        want = {"both": chance(lambda x: x[a] and x[b]), "one": chance(lambda x: x[a] != x[b]),
                "given": chance(lambda x: x[a] and x[b]) / chance(lambda x: x[b])}
        post = hearsay.Posterior([hearsay._floats(f) for f in fs], n, m)
        whole = [hearsay._whole(f) for f in fs]
        for t, p in want.items():
            q = {"t": t, "a": a, "b": b}
            assert Fraction(*hearsay.ratio(q, whole)) == p, q
            assert post.value(q) == pytest.approx(float(p), abs=1e-12), q
        for v in range(V):
            p = chance(lambda x: x[v])
            assert Fraction(*hearsay.ratio({"t": "m", "a": v}, whole)) == p, v
            assert post.value({"t": "m", "a": v}) == pytest.approx(float(p), abs=1e-12), v
        H = -sum(float(w / Z) * math.log2(w / Z) for w in weight.values())
        assert post.bits() == pytest.approx(H, abs=1e-9)


def test_reference_scores_one_and_mutants_below(items):
    fam = gen.get("hearsay")
    for s, m in items.items():
        kw = {"release_seed": SEED, "case_id": cid(s, 2)}
        answer = fam.reference(g(s, 2), **kw)
        v = grade(ChatResult(response_text=answer, finish_reason="stop", served_model="m"), m)
        assert (v["grade"], v["score"]) == ("pass", 1.0), (s, v)
        wrong = fam.mutants(g(s, 2), **kw)
        assert len(wrong) == 4 and all(fam.grade(t, m) < 1.0 for t in wrong), s
        assert fam.grade("", m) == 0.0
        assert "limit of 128,000 tokens" + LIMIT_WORDS + ", thinking included" in m["prompt"] and "a cut reply scores 0" in m["prompt"]
        assert m["max_tokens"] == 128000


# ------------------------------------------------------------------ each grading rule, on a hand-made key
# exact 0.9 / 0.2, chance before testimony 0.5 / 0.5 (mean distance 0.35), plain reader 0.7 / 0.4 (0.2): r = 0.2
QS = [{"t": "m", "a": 0, "exact": 0.9, "prior": 0.5, "direct": 0.7},
      {"t": "m", "a": 1, "exact": 0.2, "prior": 0.5, "direct": 0.4}]
CFG = {"instance": {"qs": QS}}


def score(text, finish=None):
    return hearsay.score_answer(text, CFG, finish)["score"]


def test_score_is_one_minus_the_distance_over_the_better_reader_and_never_negative():
    assert score("Q1: 0.9\nQ2: 0.2") == 1.0
    assert score("Q1: 0.8\nQ2: 0.3") == pytest.approx(1 - 0.1 / 0.2)        # 0.714 with the worse reader
    assert score("Q1: 0.0\nQ2: 1.0") == 0.0


def test_the_last_line_of_a_question_counts():
    assert score("Q1: 0.1\nQ2: 0.2\nQ1: 0.9") == 1.0
    assert score("Q1: 0.9\nQ2: 0.2\nQ1: 0.1") < 1.0


def test_values_are_clipped_to_the_unit_range():
    assert hearsay.parse("Q1: 250%\nQ2: 40 %", 2) == [1.0, 0.4]


def test_a_missing_answer_is_the_chance_before_testimony_and_none_is_zero():
    assert score("Q1: 0.9") == pytest.approx(1 - 0.15 / 0.2)                # Q2 counts as 0.5
    for text in ("", "no lines", "Q3: 0.5", "I cannot help with that."):
        assert score(text) == 0.0, text


def test_a_cut_reply_is_zero():
    assert score("Q1: 0.9\nQ2: 0.2", "length") == 0.0
    v = hearsay._grade_result(ChatResult(response_text="Q1: 0.9\nQ2: 0.2", finish_reason="length",
                                         served_model="m"), CFG)
    assert (v["grade"], v["score"]) == ("fail", 0.0)


def test_only_a_line_that_starts_with_the_question_counts():
    for text in ("so Q1: 0.9", "about Q1 = 0.9 I think", "x\n- and Q1: 0.9", "1Q1: 0.9", "aQ1: 0.9"):
        assert hearsay.parse(text, 1) == [None], text
    for text in ("Q1: 0.9", "  - **Q1:** 0.9", "> Q1 = **0.9**", "text\n\n* Q1: .9", "text\n**\nQ1:\n0.9"):
        assert hearsay.parse(text, 1) == [0.9], text


@pytest.mark.parametrize("value,want", [
    ("0.3", 0.3), (".3", 0.3), ("1", 1.0), ("0", 0.0), ("1.5", 1.0), ("12%", 0.12), ("1%", 0.01), ("1.5%", 0.015),
    ("0.5%", 0.005), ("40 %", 0.4), ("250%", 1.0), ("1e-3", 0.001), ("2.5E-1", 0.25), ("1/3", 1 / 3), ("3 / 4", 0.75),
    ("0/7", 0.0), ("7/2", 1.0), ("<0.3>", 0.3), ("**0.3**", 0.3), ("`0.3`", 0.3), ("~0.3", 0.3), ("**<0.3>**", 0.3),
    ("<**30%**>", 0.3), ("__0.3__", 0.3), ("0.3.", 0.3), ("0.3,", 0.3), ("**0.3**.", 0.3), ("0.3  \r", 0.3)])
def test_each_way_of_writing_a_value(value, want):
    for text in (f"Q1: {value}", f"Q1: {value}\nQ2: 0.5"):
        assert hearsay.parse(text, 1) == [pytest.approx(want)], text


@pytest.mark.parametrize("value", [
    "1-0.3", "1 - 0.3", "0,3", "0.3.5", "1/0", "0.5/1", "1/3/4", "1/3.5", "5", "12", "2.5", "00.3", "-0.2", "+0.2",
    "0.3 or 0.4", "0.3 (roughly)", "0.3 cm", "0.3abc", "30 percent", "0.3 = 30%", "50%%", "1e", "1e-3%", "<0.3",
    "0.3>", "0.3 +/- 0.1", "0.3\u00b10.1", "0.3 Q2: 0.4", "0.3...", "3 in 10"])
def test_a_number_with_anything_else_on_it_is_missing_not_misread(value):
    assert hearsay.parse(f"Q1: {value}", 1) == [None]
    assert hearsay.parse(f"Q1: 0.9\nQ1: {value}", 1) == [None]         # the last line counts, readable or not


def test_a_later_line_with_a_head_replaces_an_earlier_one():
    for text in ("Q1: about 0.61", "Q1: see below", "**Q1:** (0.3)", "Q1 = unknown", "Q1:", "Q1: \n\nso there"):
        assert hearsay.parse(text, 1) == [None], text
        assert hearsay.parse("Q1: 0.2\n" + text, 1) == [None], text
        assert hearsay.parse(text + "\nQ1: 0.2", 1) == [0.2], text
    assert hearsay.parse("Q1:\nQ2: 0.3", 2) == [None, 0.3]
    assert hearsay.parse("Q1: 0.2\nQ1 is the hard one\nso Q1: 0.9", 1) == [0.2]       # neither line starts with a head


def test_an_earlier_line_never_props_up_a_wrong_last_line():
    """Whatever came before, a reply whose last line for a question cannot be read scores as if the earlier lines
    for it were not there; so adding such a line after exact answers never raises the score."""
    rng = random.Random(41)
    qs = [{"t": "m", "a": i, "exact": x, "prior": 0.5, "direct": 0.5}
          for i, x in enumerate([0.9, 0.2, 0.65, 0.05, 0.5, 0.8])]

    def graded(lines):
        return hearsay.score_answers(qs, hearsay.parse("\n".join(lines), len(qs)))

    wrong = ["about {}", "see above", "{} or so", "1-{}", "({})", "", "not sure", "{} ({})"]
    for _ in range(2000):
        exact = rng.random() < 0.5
        earlier = [f"Q{i + 1}: {q['exact'] if exact else rng.randint(0, 100) / 100}"
                   for i, q in enumerate(qs) if rng.random() < 0.9]
        n = rng.randrange(len(qs)) + 1
        last = f"Q{n}: " + rng.choice(wrong).format(rng.random(), rng.random())
        kept = [line for line in earlier if not line.startswith(f"Q{n}:")]
        assert hearsay.parse("\n".join([*earlier, last]), len(qs))[n - 1] is None, last
        assert graded([*earlier, last]) == graded([*kept, last]), (earlier, last)
        if exact:
            assert graded([*earlier, last]) <= graded(earlier), (earlier, last)


@pytest.mark.parametrize("value,want", [("9" * 400 + "/1", 1.0), ("9" * 400 + "/2", 1.0), ("1/" + "9" * 400, 0.0),
                                        ("9" * 400 + "/" + "9" * 400, 1.0)])
def test_a_huge_fraction_does_not_overflow(value, want):
    assert hearsay.parse(f"Q1: {value}", 1) == [pytest.approx(want)]
    assert 0.0 <= score(f"Q1: {value}") <= 1.0


def test_marks_and_letter_case_on_the_head():
    for head in ("Q1:", "q1:", "**Q1:**", "**Q1**:", "__Q1__:", "`Q1`:", "> Q1 =", "- **q1** =", "## Q1:", "_Q1:"):
        assert hearsay.parse(f"{head} 0.9", 1) == [0.9], head


def test_a_decorated_reply_reads_as_the_plain_one():
    """Thousands of replies: the same values with the marks the task's answer form invites, against the plain form.
    A reading that differs could score a wrong value higher than its plain form does."""
    rng = random.Random(23)

    def value():
        kind = rng.randrange(5)
        if kind == 0:
            x = rng.randint(0, 1000) / 1000
            return f"{x}", x
        if kind == 1:
            x = rng.randint(0, 1000) / 10
            return f"{x}%", x / 100
        if kind == 2:
            a, b = rng.randint(0, 20), rng.randint(1, 20)
            return f"{a}/{b}", min(1.0, a / b)
        if kind == 3:
            a, e = rng.randint(1, 9), rng.randint(1, 4)
            return f"{a}e-{e}", float(f"{a}e-{e}")
        return rng.choice([("1.0", 1.0), ("0", 0.0), (".5", 0.5)])

    heads = ["Q{}:", "q{}:", "**Q{}:**", "**Q{}**:", "__Q{}__ =", "`Q{}`:", "- Q{}:", "> **q{}** =", "  Q{} :"]
    wraps = ["{}", "<{}>", "`{}`", "**{}**", "~{}", "**<{}>**", "<**{}**>", "`<{}>`", "~**{}**"]
    ends = ["", "", ".", ",", ";", "  ", "\r", "**"]
    for _ in range(4000):
        picked = [(n, *value()) for n in rng.sample(range(1, 13), rng.randint(1, 12))]
        plain = "\n".join(f"Q{n}: {text}" for n, text, _ in picked)
        dressed = "My estimates:\n\n" + "\n".join(
            rng.choice(heads).format(n) + " " + rng.choice(wraps).format(text) + rng.choice(ends)
            for n, text, _ in picked)
        want = {n: x for n, _, x in picked}
        got = hearsay.parse(plain)
        assert got == [pytest.approx(want[n]) if n in want else None for n in range(1, 13)], plain
        assert hearsay.parse(dressed) == got, dressed


def test_nothing_earned_means_no_passed_element_and_pass_means_exact():
    for text, finish in (("", None), ("junk", None), ("Q1: 0.0\nQ2: 1.0", None), ("Q1: 0.9\nQ2: 0.2", "length")):
        v = hearsay.score_answer(text, CFG, finish)
        assert v["grade"] == "fail" and not [e for e in v["results"] if e["pass"]], (text, v)
    part = hearsay.score_answer("Q1: 0.8\nQ2: 0.3", CFG)
    assert part["grade"] == "fail" and [e["weight"] for e in part["results"]] == [0.5, 0.5]


# ------------------------------------------------------------------ the text says what is so
def test_the_plain_statement_reader_is_named_only_where_a_task_has_one():
    """The reader differs from the chances before testimony on a single fact exactly when a plain statement about it
    was made, so the printed clause is checked against the key and not against the text search that prints it."""
    seen = set()
    for scene, rung in sorted(DRAFT) + [("pie", "R3"), ("pie", "R4")]:
        item = hearsay.deal("hearsay-pin", scene, rung, 0)
        named = TWO_READERS in item["prompt"]
        assert named == bool(re.search(r'(?:"|Yes, |that )(?:not-)?[A-X] is true\.?"', item["prompt"])), (scene, rung)
        if not named:
            assert all(q["direct"] == pytest.approx(q["prior"]) for q in item["qs"] if q["t"] == "m"), (scene, rung)
        seen.add(named)
    assert seen == {True, False}


def test_the_reader_text_stays_true_when_linked_pairs_set_r():
    qs = [{"exact": 0.9, "prior": 0.2, "direct": 0.6}]
    assert "takes the two facts of a pair question as independent" in hearsay.readers_text(qs, False)
    qs = [{"exact": 0.9, "prior": 0.6, "direct": 0.2}]
    assert hearsay.readers_text(qs, False) == ONE_READER


def test_the_printed_reading_rules_are_what_the_reader_does():
    assert hearsay.parse("Q1: 0.25\nQ2: 25%\nQ3: 1/4", 3) == [0.25] * 3       # the three forms named
    assert hearsay.parse("Q1: 0.1\nQ1: 0.9", 1) == [0.9]                       # the last line counts
    assert score("Q1: 0.9\nQ2: unsure") == score("Q1: 0.9") == score("Q1: 0.9\nQ2: 0.5")      # 0.5: before testimony
    assert score("no lines") == score("Q1: unsure") == score("Q1: 0.5\nQ2: 0.5") == 0.0


@pytest.mark.parametrize("line", [
    "Q1. 0.315", "Q1) 0.315", "Q1 - 0.315", "**Q1.** 0.315", "- **Q1)** `0.315`", "**Q1** - **0.315**", "q1. <0.315>",
    "Q1. \u2248 0.315", "Q1: \u22480.315", "Q1 = \u2248 31.5%", "Q1) ~0.315.", "Q1: <\u2248 0.315>"])
def test_the_other_head_forms_and_the_almost_equal_sign(line):
    assert hearsay.parse(line, 1) == [pytest.approx(0.315)]


@pytest.mark.parametrize("line", [
    "| Q1 | 0.315 |", "Q1: P(D) = 0.3", "Q1. P(D) = 0.3", "Q1) P( D )", "Q1: 31.5", "Q1. 31.5", "Q1 is 0.3",
    "Q1 is about 0.3.", "Q1-0.3", "Q1 -0.3", "Q1- 0.3", "Q1.5", "Q1.1: 0.3", "Q1 0.3", "Q1\n- 0.3", "Q1\n. 0.3",
    "Q1.\n1. First", "Q1)\n0.3", "Q1 -\n0.3", "so Q1. 0.3"])
def test_lines_that_are_still_not_read(line):
    assert hearsay.parse(line, 1) == [None]


def test_a_new_head_reads_no_higher_than_the_plain_form():
    """Thousands of replies in the other head forms, with good and unreadable values and lines of prose, against the
    same lines written "Q<n>: value": the reading is the same, so no score is higher."""
    rng = random.Random(57)
    qs = [{"t": "m", "a": i, "exact": rng.random(), "prior": 0.5, "direct": 0.5} for i in range(12)]
    heads = ["Q{}.", "Q{})", "Q{} -", "**Q{}.**", "- **q{})**", "> Q{} -", "Q{}:", "`Q{}`."]
    marks = ["", "", "\u2248", "\u2248 ", "~"]
    prose = ["Q{} is near 0.9", "so Q{}. 0.9", "| Q{} | 0.9 |", "Q{}-0.9", "Q{}\n- 0.9", "Q{}.5 0.9"]
    for _ in range(4000):
        plain, dressed = [], []
        for _ in range(rng.randint(1, 16)):
            n = rng.randint(1, 12)
            if rng.random() < 0.25:
                dressed.append(rng.choice(prose).format(n))
                continue
            x = rng.choice(["{:.3f}", "{:.1%}", "{:.2f} or so", "3{:.1f}", "P(D) = {:.2f}", ""]).format(rng.random())
            plain.append(f"Q{n}: {x}")
            dressed.append(f"{rng.choice(heads).format(n)} {rng.choice(marks)}{x}")
        want, got = hearsay.parse("\n".join(plain)), hearsay.parse("\n".join(dressed))
        assert got == want, dressed
        assert hearsay.score_answers(qs, got) <= hearsay.score_answers(qs, want), dressed


# ------------------------------------------------------------------ hostile replies
HUGE = "9" * 5000            # int() refuses more than 4,300 digits


def test_grading_never_raises_on_reply_text():
    hostile = ["Q1:" + " " * 2000 + "x", "Q1: " + HUGE, "Q1: " + HUGE + "%", "Q1: " + HUGE + "/1", "Q1: 1/" + HUGE, "Q1: 1e" + HUGE, "Q1: 0." + HUGE, "Q" + HUGE + ": 0.5",
               "\0Q1: 0.5\0", "Q1: \ud800", "\udcff\nQ1: 0.5", "Q\u0661: \u0660.\u0665", "Q0: 0.5\nQ999: 0.5"]
    for text in hostile:
        assert 0.0 <= score(text) <= 1.0, text[:40]
    assert hearsay.parse("Q" + HUGE + ": 0.5\nQ1: 0.5", 1) == [0.5]
    assert hearsay.score_answer(None, CFG)["score"] == 0.0


@pytest.mark.serial
def test_grading_time_stays_linear_on_long_hostile_replies():
    """200,000 characters each. A pattern that backtracks (the draft's) takes minutes on several of these."""
    size = 200000
    hostile = ["\n" * size, "!" * size, "*\n" * (size // 2), "Q1:" + " " * size + "x", "Q1:" + "\n" * size,
               "Q1:" + "*" * size, "Q1: " + "*" * size + " x", "Q" * size, "Q1" + " " * size, "Q1: " + "1" * size + " x",
               "Q1: 1" + " " * size, "Q1: 1" + "." * size, "Q1: 1" + "*" * size + "x", "Q1: <1" + " " * size,
               "Q1: <1>" + "*" * size + "x", "Q1: 1/" + " " * size, "Q1: 1e" + "1" * size, "Q1: 1/" + "1" * size,
               "Q1:" + "<" * size, "Q1" + " " * size + "-", "Q1." + " " * size + "x", "Q1 - " + "*" * size + " x",
               "Q1) <" + "~" * size, "Q1. 1\n" * (size // 6), "Q1 " + "*" * size, "Q1:" + "~" * size + "0.5", "Q1: 1\n" * (size // 6), "Q1 " * (size // 3), "Q1\n" * (size // 3), "Q1: \n" * (size // 5),
               "Q1: 0.5\n" * (size // 8), "- Q1: **" * (size // 8), "\n-" * (size // 2), "a" * size]
    for text in hostile:
        start = time.perf_counter()
        hearsay.score_answer(text, CFG)
        assert time.perf_counter() - start < 2, text[:40]


# ------------------------------------------------------------------ no-model players
def test_no_model_players_stay_low(items):
    """Echo, refusal, constants and the two simple readers. The open mark is not tested here: answering 0.3 to
    everything averaged 0.257 on the draft's level 4 pilot items, above the 0.25 limit (docs/PACKS.md)."""
    fam = gen.get("hearsay")
    scores: dict = {}
    for s, m in items.items():
        qs = m["grader_config"]["instance"]["qs"]
        rng = random.Random(1)
        for name, text in {"echo of the prompt": m["prompt"], "all 0": block([0] * 12), "all 0.3": block([.3] * 12),
                           "all 0.5": block([.5] * 12), "all 1": block([1] * 12),
                           "random": block([rng.random() for _ in qs]),
                           "prior reader": block([q["prior"] for q in qs]),
                           "plain-statement reader": block([q["direct"] for q in qs])}.items():
            scores.setdefault(name, []).append(fam.grade(text, m))
    for name, got in scores.items():
        assert sum(got) / len(got) <= 0.25, (name, got)
    assert scores["prior reader"] == scores["plain-statement reader"] == [0.0, 0.0, 0.0]


# ------------------------------------------------------------------ the recipes of the upper levels
def test_level_four_pie_and_sluice_and_level_three_pie_recipes():
    """What the generator must produce, read from the task text: witnesses of each kind and the entropy floor."""
    def count(pattern, text):
        return len(re.findall(pattern, text, re.M))

    fam = gen.get("hearsay")
    for scene, level, facts, witnesses, parrots, circles, floor in (
            ("pie", 4, 20, 22, 6, 4, 12.0), ("pie", 3, 17, 19, 5, 4, 10.0)):
        m = fam.materialize(g(scene, level), release_seed=SEED, case_id=cid(scene, level))
        p = m["prompt"]
        assert count(r"^[A-X]\. ", p) == facts
        assert count(r": right with chance", p) == witnesses
        assert count(r"; parrots \w+ with chance", p) == parrots
        assert count(r"\(heard from \w+\)$", p) == 2 * parrots
        assert count(r"^- \w+ Circle: sour with chance", p) == circles
        assert count(r"; member of the", p) == witnesses - math.ceil(witnesses / (circles + 1))
        assert count(r'^  - "', p) == 3 * witnesses
        assert m["meta"]["bits"] >= floor
    m = fam.materialize(g("sluice", 4), release_seed=SEED, case_id=cid("sluice", 4))
    p = m["prompt"]
    assert count(r"^[A-X]\. ", p) == 20
    assert count(r"right with chance [\d.]+ when fresh", p) == 20
    assert count(r"^  - mark \d+:", p) == 60
    assert count(r"\(copy-prone: copies the word of mark", p) == 14
    assert count(r"^- \w+ Crew: weary with chance", p) == 4
    assert m["meta"]["bits"] >= 12.0


@pytest.mark.parametrize("rung,floor", [("R4", 12.0), ("R3", 10.0)])
def test_a_draw_under_the_entropy_floor_is_dropped(rung, floor, monkeypatch):
    seen = iter([floor - 0.01, floor])
    monkeypatch.setattr(hearsay.Posterior, "bits", lambda self: next(seen))
    assert hearsay.deal(SEED, "wire", rung, 0)["bits"] == floor


# ------------------------------------------------------------------ the pack: live (2026-12-29), reply limit
def test_set_file():
    s = json.loads(SET.read_text(encoding="utf-8"))
    assert not ladder.is_staged(s) and s["level"] == 3 and s["repeats"] == 1 and s["points"] == 1.0 and s["budget"] == 128000
    assert [(c["generator"]["variant"], c["generator"]["level"]) for c in s["cases"]] == PACK
    assert [c["id"] for c in s["cases"]] == [cid(*k) for k in PACK]
    assert s["context"] == 131072                        # a 131,072-token model is not skipped


def test_reply_limit_is_what_the_runner_sends():
    prof = profiles.load_profile("bench45")
    sets = ladder.discover(prof, staged=True)
    cases = [c for c in ladder.set_cases(prof, "chat/h6_know", 5, sets=sets)]
    assert [c["id"] for c in cases] == [cid(*k) for k in PACK]
    ctx = type("Ctx", (), {"ctx_len": 262144, "rung": None, "b451": None, "budget": lambda self, n: n})()
    for c in cases:                                     # the profile's per-category max_tokens does not cap a set budget
        assert runner.fixed_budget({"defaults": {}}, c) == 128000 == runner.row_budget(ctx, c, 3000)
        assert c["min_context"] == 131072 and c["category"] == "instruct"
        assert config.repeats_for({"defaults": {"repeats": prof["repeats"]}}, "instruct", case=c) == 1
    assert not verify_cases._check(dict(cases[0]))


@pytest.fixture(scope="module")
def set_items():
    fam = gen.get("hearsay")
    return {k: fam.materialize(g(*k), release_seed="4.5.0", case_id=cid(*k)) for k in PACK}


def test_the_changed_sentences_changed_nothing_else(set_items):
    for k, m in set_items.items():
        p = m["prompt"]
        assert p.count(LIMIT_WORDS) == p.count(FORM_WORDS) == p.count(ONE_READER) == 1, k
        assert p.count(PARROT_WORDS) == (k[0] == "pie"), k
        assert '("X is true")' not in p and TWO_READERS not in p, k
        text, keys = as_before(p), json.dumps(m["grader_config"], sort_keys=True)
        assert tuple(hashlib.sha256(x.encode()).hexdigest()[:16] for x in (text, keys)) == BEFORE[k], k


@pytest.mark.parametrize("guess,mean", [(0.3, 0.008), (0.5, 0.243)])
def test_a_constant_guess_stays_under_the_limit_on_the_set(set_items, guess, mean):
    got = [gen.get("hearsay").grade(block([guess] * 12), m) for m in set_items.values()]
    assert sum(got) / len(got) <= 0.25, got
    assert sum(got) / len(got) == pytest.approx(mean, abs=5e-4), got


#: reply limit sent to a 131,072-token window: the window less the prompt and the runner's slack
SENT_AT_131072 = {("pie", 4): 126847, ("sluice", 4): 126635, ("wire", 3): 127092}


@pytest.fixture
def stub(monkeypatch, tmp_path):
    """A rig model with a chosen window behind the real runner: what each set prompt was sent, and the rows."""
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    stopflag.ABORT.clear()
    runner.STOP.clear()
    providers.clear_cache()
    state = {"window": 0, "loaded": 8192, "sent": {}}
    prof = profiles.load_profile("bench45")
    cases = ladder.set_cases(prof, "chat/h6_know", 5, sets=ladder.discover(prof, staged=True))

    def switch(self, model_id, ctx=None):
        state["loaded"] = ctx
        return 1.0

    def chat(self, model_id, messages, **kw):
        state["sent"].setdefault(messages[-1]["content"], []).append(kw.get("max_tokens"))
        return ChatResult(response_text="ok", finish_reason="stop", served_model="m", completion_tokens=3, total_s=0.1)

    for name, value in {"alive": lambda self: True, "is_available": lambda self, mid: True, "switch_model": switch,
                        "chat": chat, "live_context": lambda self, mid: state["loaded"],
                        "trained_context": lambda self, mid: state["window"],
                        "loaded_plan_for": lambda self, mid: {"ctx_size": state["loaded"], "parallel": 1},
                        "workers": lambda self, mid: 1, "is_loaded": lambda self, mid: True,
                        "model_capabilities": lambda self, mid: set()}.items():
        monkeypatch.setattr(providers.Provider, name, value)

    def run(window):
        state["window"] = window
        cfg = {"defaults": {"context_length": window, "repeats": {"perf": 1}}, "judge": {"candidates": []},
               "providers": {"p": {"type": "studioforge", "base_url": "http://p.invalid/v1"}}, "models": [],
               "budgets_451": prof["budgets_451"]}
        sent_cases = [dict(c) for c in cases]
        for c in sent_cases:
            c.pop("ladder_staged", None)                 # as after approval; the rows go to a scratch directory
        runner.run_models(cfg, [{"name": "m", "model_id": "m", "provider": "p", "thinking": False}], sent_cases)
        rows = {r["case_id"]: r for r in config.load_transcripts("m") if r["case_id"].startswith("PK-H6")}
        return rows, state["sent"], {c["id"]: c["prompt"] for c in cases}

    yield run
    providers.clear_cache()


def test_a_131072_window_is_sent_what_fits_for_the_three_set_tasks(stub):
    rows, sent, prompts = stub(131072)
    assert sorted(rows) == sorted(cid(*k) for k in PACK)
    got = {}
    for k in PACK:
        assert not rows[cid(*k)].get("skipped"), rows[cid(*k)]["grade_detail"]
        prompt = prompts[cid(*k)]
        assert len(sent[prompt]) == 1, sent[prompt]
        got[k] = sent[prompt][0]
        assert got[k] == 131072 - runner._prompt_tokens([{"content": prompt}]) - runner.BANK_WINDOW_SLACK
    assert got == SENT_AT_131072
    assert min(got.values()) >= 126000


def test_a_window_with_room_to_spare_is_sent_the_whole_reply_limit(stub):
    rows, sent, prompts = stub(262144)
    assert [sent[prompts[cid(*k)]] for k in PACK] == [[128000]] * 3


def test_a_65536_window_is_skipped_as_the_models_own_limit(stub):
    rows, sent, prompts = stub(65536)
    assert sorted(rows) == sorted(cid(*k) for k in PACK)
    for r in rows.values():
        assert (r["grade"], r["grade_detail"]) == ("skipped", "needs 131072 ctx > model 65536")
        assert r["model_max_ctx"] == 65536
    assert not [p for p in prompts.values() if p in sent]


@pytest.mark.parametrize("reply", [None, 5, 0.5, b"Q1: 0.9", ["Q1: 0.9"], {"Q1": 0.9}])
def test_a_reply_that_is_not_text_grades_as_empty(reply):
    empty = hearsay.score_answer("", CFG)
    assert hearsay.score_answer(reply, CFG) == empty
    for content, reasoning in ((reply, ""), ("", reply), (reply, reply)):
        r = ChatResult(response_text=content, reasoning_text=reasoning, finish_reason="stop", served_model="m")
        assert hearsay._grade_result(r, CFG) == empty, (content, reasoning)


def test_only_levels_two_to_four():
    for call in (hearsay.materialize, hearsay.reference, hearsay.mutants):
        with pytest.raises(gen.GeneratorError, match="no level 1"):
            call(g("pie", 1), release_seed=SEED, case_id=cid("pie", 1))


def _default_view():
    prof = profiles.load_profile("bench45")
    found = {k: [(s["n"], s["level"], s["cases"], s["points"]) for s in v]
             for k, v in ladder.discover(prof).items()}
    cases = {c["id"] for c in config.load_cases() if not c.get("ladder_staged")}
    return found, sorted(cases), sorted(ladder.all_ladder_case_ids(prof)), ladder.case_levels(prof), version.cases_hash()


def test_live_by_default(monkeypatch, tmp_path):
    """Discovery, the runnable case set and the pack maxima include the pack now that it is live (2026-12-29)."""
    monkeypatch.delenv(ladder.STAGED_ENV, raising=False)
    assert SET.is_file() and not ladder.is_staged(json.loads(SET.read_text(encoding="utf-8")))
    with_file = _default_view()
    assert any("HEARSAY" in i for i in with_file[1] + with_file[2])
    prof = profiles.load_profile("bench45")
    live = ladder.discover(prof, dirs=[ROOT / "cases/ladder"])["chat/h6_know"]
    assert [(s["n"], s["level"]) for s in live if s["n"] == 5] == [(5, 3)]
    copy = tmp_path / "ladder"
    shutil.copytree(ROOT / "cases/ladder", copy)
    (copy / "chat/h6_know/set-5.json").unlink()
    monkeypatch.setattr(ladder, "LADDER_DIR", copy)
    assert _default_view() != with_file

