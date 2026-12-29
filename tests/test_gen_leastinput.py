"""LEASTINPUT ("The costliest input"): the live "Reads code" pack, level 2 of work/c2_trace. Determinism, parity
with the pack's development generator, the keys against a second checker that reads only the prompt, one test per
grading rule, junk replies, the reply limit, and that the pack stays off by default."""
import functools
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

import _leastinput_audit as audit
from crucibleforge import config, gen, ladder, profiles, providers, report, runner, stopflag, toolong, verify_cases
from crucibleforge.api import ChatResult
from crucibleforge.gen import leastinput as li
from crucibleforge.graders import grade

ROOT = Path(__file__).resolve().parents[1]
SET = ROOT / "cases/ladder/work/c2_trace/set-3.json"
SEED = gen.DEFAULT_RELEASE_SEED
CELLS = [(scene, level, x) for level in (1, 2) for scene in ("harbour", "lift", "marble") for x in "AB"]

pytestmark = [pytest.mark.live_ladder, pytest.mark.shipping_default]   # the live cases/ladder packs, bench45 as shipped


#: the staged set: the hard level of each scene (the family deals both levels)
PACK = [(scene, 2, "A") for scene in ("harbour", "lift", "marble")]
#: added to the printed reply limit after the items were fixed
CEILING = ", or your model's own output limit, if that is lower"


def cid(scene, level, x):
    return f"PK-C2-LEASTINPUT-{scene.upper()}-{li.LEVELS[level]['rung'].upper()}-{x}"


def block_of(scene, level):
    return {"type": "leastinput", "variant": scene, "level": level}


@functools.lru_cache(maxsize=None)
def item(scene, level, x):
    return gen.get("leastinput").materialize(block_of(scene, level), release_seed=SEED, case_id=cid(scene, level, x))


def verdict(text, m, finish="stop"):
    return grade(ChatResult(response_text=text, finish_reason=finish, served_model="m"), m)


def jobs_of(m):
    return m["grader_config"]["instance"]["jobs"]


@functools.lru_cache(maxsize=None)
def walk(scene="lift", level=1, x="A"):
    """(item, step count of every input of its first program, by the second checker)."""
    m = item(scene, level, x)
    return m, audit.counts(audit.programs(m["prompt"])[0])


def one(line, m=None):
    """The record of program 1 for a reply."""
    return li.grade_instance((m or walk()[0])["grader_config"]["instance"], line)[1][0]


def best(m, val):
    return val.index(jobs_of(m)[0]["max"])


# ------------------------------------------------------------------ determinism, parity with the development pack
def test_same_seed_gives_byte_identical_items():
    keys = (("harbour", 1, "A"), ("lift", 2, "B"), ("marble", 1, "B"))
    code = ("import json\nfrom crucibleforge import gen\nf=gen.get('leastinput')\n"
            "print(json.dumps([f.materialize(g,release_seed=%r,case_id=c) for g,c in %r],sort_keys=True))"
            % (SEED, [(block_of(s, n), cid(s, n, x)) for s, n, x in keys]))
    mine = json.dumps([item(*k) for k in keys], sort_keys=True)
    for hashseed in ("1", "12345"):
        env = {**os.environ, "PYTHONHASHSEED": hashseed, "PYTHONPATH": str(ROOT)}
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        assert out.stdout.strip() == mine
    assert len({item(*k)["prompt"] for k in CELLS}) == len(CELLS)


#: from the pack's development generator, seed "parity-1", item 0: (sha256[:16] of the prompt,
#: [(worst input, its steps, best of inputs 0..199)], a reply with partial credit on each program, its score)
PARITY = {
    ("harbour", "upper"): ("ecc6af20b221421b", [(668, 55, 37), (1964, 42, 26), (3537, 44, 32)],
                           "JOB 1: 211 41\nJOB 2: 303 40\nJOB 3: 379 37", 0.34837963),
    ("lift", "hard"): ("a782d58473b3d09f", [(3921, 65, 39), (6166, 82, 52), (11652, 140, 77)],
                       "JOB 1: 300 53\nJOB 2: 202 71\nJOB 3: 315 118", 0.496418396),
    ("marble", "upper"): ("898354d52c3c5332", [(990, 48, 31), (4446, 44, 29), (3696, 46, 24)],
                          "JOB 1: 248 45\nJOB 2: 407 39\nJOB 3: 288 25", 0.389661319),
    ("marble", "hard"): ("318c08872670a653", [(4770, 62, 44), (19784, 70, 50), (10820, 87, 55)],
                         "JOB 1: 456 58\nJOB 2: 205 68\nJOB 3: 346 58", 0.432175926),
}


@pytest.mark.parametrize("scene,rung", PARITY)
def test_same_items_and_scores_as_the_development_pack(scene, rung):
    sha, keys, reply, score = PARITY[scene, rung]
    I = li.deal("parity-1", scene, rung, 0)
    assert hashlib.sha256(li.prompt(I).replace(CEILING, "").encode()).hexdigest()[:16] == sha
    assert [(j["key"], j["max"], j["ref"]) for j in I["jobs"]] == keys
    assert li.grade_instance(I, reply)[0] == pytest.approx(score, abs=1e-9)


# ------------------------------------------------------------------ keys
@pytest.mark.parametrize("scene,level,x", CELLS)
def test_the_printed_programs_give_the_stored_keys(scene, level, x):
    """Every input of every printed program, walked by the second checker; and the kept-program rules."""
    m = item(scene, level, x)
    cfg = li.LEVELS[level]
    progs = audit.programs(m["prompt"])
    assert len(progs) == 3
    for program, j in zip(progs, jobs_of(m)):
        val = audit.counts(program)
        assert program[0] == cfg["N"] == len(val) and None not in val
        mx, ref = max(val), max(val[:200])
        assert (j["max"], j["ref"]) == (mx, ref)
        assert cfg["lo"] <= mx <= cfg["hi"] and mx >= 1.35 * ref and val.count(mx) <= 10
        v = sorted(val)
        expected = sum(((i / len(v)) ** 20 - ((i - 1) / len(v)) ** 20) * max(0, (c - ref) / (mx - ref))
                       for i, c in enumerate(v, 1))
        assert expected <= 0.15 + 1e-9
    assert "key" not in json.dumps(m["grader_config"])
    ref_text = gen.get("leastinput").reference(block_of(scene, level), release_seed=SEED, case_id=cid(scene, level, x))
    v = verdict(ref_text, m)
    assert (v["grade"], v["score"]) == ("pass", 1.0), v


# ------------------------------------------------------------------ one test per grading rule
def test_rule_straight_line_from_the_zero_line_to_the_maximum():
    m, val = walk()
    mx, ref = jobs_of(m)[0]["max"], jobs_of(m)[0]["ref"]
    mid = next(n for n, v in enumerate(val) if ref + 1 < v < mx)
    assert one(f"JOB 1: {mid} {val[mid]}")["score"] == pytest.approx((val[mid] - ref) / (mx - ref))
    assert one(f"JOB 1: {best(m, val)} {mx}")["score"] == 1.0
    at_line = val.index(ref)
    below = next(n for n, v in enumerate(val) if v < ref)
    for n in (at_line, below):
        r = one(f"JOB 1: {n} {val[n]}")
        assert (r["score"], r["why"]) == (0.0, "ok")


def test_rule_a_wrong_or_missing_count_halves():
    m, val = walk()
    n, mx = best(m, val), jobs_of(m)[0]["max"]
    for tail in (f" {mx - 1}", f" {mx + 1}", "", f" 0{mx}", " many"):
        r = one(f"JOB 1: {n}{tail}")
        assert (r["score"], r["why"]) == (0.5, "miscounted"), tail


def test_rule_an_input_out_of_range_scores_zero():
    """N and beyond: the program would still run from there, and longer than the zero line for some."""
    m, _ = walk()
    j = jobs_of(m)[0]
    N = j["N"]
    n = next(n for n in range(N, 3 * N) if (li.count(j, n) or 0) > j["ref"])
    r = one(f"JOB 1: {n} {li.count(j, n)}")
    assert (r["score"], r["why"]) == (0.0, "bad input")
    edge = one(f"JOB 1: {N} {li.count(j, N)}")          # the range ends at N - 1
    assert (edge["score"], edge["why"]) == (0.0, "bad input")
    assert one(f"JOB 1: {N - 1} {li.count(j, N - 1)}")["why"] == "ok"


def test_rule_an_input_is_one_to_six_plain_digits():
    m, val = walk()
    n, mx = best(m, val), jobs_of(m)[0]["max"]
    assert one(f"JOB 1: {n:06d} {mx}")["score"] == 1.0
    for bad in (f"{n:07d}", f"+{n}", f"{n}.0", "x", f"#{n}", "-1", f"{n}{'0' * 6000}", "".join(chr(0xff10 + int(d)) for d in str(n))):
        r = one(f"JOB 1: {bad} {mx}")
        assert (r["score"], r["why"]) == (0.0, "bad input"), bad[:20]


def test_rule_the_last_line_of_a_program_counts():
    m, val = walk()
    right = f"JOB 1: {best(m, val)} {jobs_of(m)[0]['max']}"
    assert one("JOB 1: 0 0\n" + right)["score"] == 1.0
    assert one(right + "\nJOB 1: junk")["score"] == 0.0


def test_rule_job_starts_its_line_and_marks_are_ignored():
    m, val = walk()
    n, mx = best(m, val), jobs_of(m)[0]["max"]
    for line in (f"JOB 1: {n} {mx}", f"  **JOB 1: {n} {mx}**", f"> - JOB 1 : {n}, {mx}", f"`JOB 1: {n} {mx}`",
                 f"**JOB 1:** {n} {mx}", f"JOB 1: ({n}) ({mx})", f"JOB 1:\n{n} {mx}", f"JOB 1: {n} {mx}\r"):
        assert one(line)["score"] == 1.0, line
    for line in (f"I would say JOB 1: {n} {mx}", f"1: {n} {mx}", f"{n} {mx}", f"JOB 2: {n} {mx}"):
        assert one(line)["score"] == 0.0, line


# ------------------------------------------------------------------ decoration the printed answer form invites
HEADS = ["JOB 1:", "Job 1:", "job 1:", "**JOB 1**:", "**JOB 1:**", "# JOB 1:", "### Job 1:", "- JOB 1:", "`JOB 1`:",
         "`JOB 1:`", "> **Job 1**:", "__JOB 1__:", "- **JOB 1:**", "1. JOB 1:", "2) **JOB 1:**", "* JOB 1:", "+ JOB 1:",
         "\u2022 JOB 1:", "  \u25e6 job 1:", "12. - `JOB 1`:"]


@pytest.mark.parametrize("head", HEADS)
def test_a_decorated_job_head_is_read(head):
    m, val = walk()
    assert one(f"{head} {best(m, val)} {jobs_of(m)[0]['max']}")["score"] == 1.0


ANSWERS = ["<{n}> <{v}>", "<{n}><{v}>", "`{n}` `{v}`", "`{n} {v}`", "**{n}** **{v}**", "**{n} {v}**", "{n} {v}.",
           "**{n} {v}.**", "{n} **{v}**.", "{n}, {v}", "{n},{v}", "<{n}>, <{v}>", "{n} -> {v}", "{n}->{v}",
           "<{n}> -> <{v}>", "`{n}`->`{v}`", "_{n}_ _{v}_", "{n} \u2192 {v}", "<{n}>\u2192<{v}>", "<{n}>-><{v}>"]


@pytest.mark.parametrize("form", ANSWERS)
def test_a_decorated_answer_is_read(form):
    m, val = walk()
    n, mx = best(m, val), jobs_of(m)[0]["max"]
    r = one("JOB 1: " + form.format(n=n, v=mx))
    assert (r["score"], r["why"]) == (1.0, "ok")
    r = one("JOB 1: " + form.format(n=n, v=mx - 1))
    assert (r["score"], r["why"]) == (0.5, "miscounted")


@pytest.mark.parametrize("form,plain", [
    ("<{n}> <{v}> steps", "{n} {v} steps"), ("<{n}> <{v}> <7>", "{n} {v} 7"), ("<{n}>-<{v}>", "{n}-{v}"),
    ("<{n}> to <{v}>", "{n} to {v}"), ("about <{n}> <{v}>", "about {n} {v}"), ("<{n}> <{v}>..", "{n} {v}.."),
    ("<{n}> --> <{v}>", "{n} --> {v}"), ("**{n}** \u2192 **{v}** steps.", "{n} {v} steps")])
def test_a_decorated_answer_scores_as_its_plain_form(form, plain):
    m, val = walk()
    n, mx = best(m, val), jobs_of(m)[0]["max"]
    for v in (mx, mx - 1):
        a, b = one("JOB 1: " + form.format(n=n, v=v)), one("JOB 1: " + plain.format(n=n, v=v))
        first = li.score_job(jobs_of(m)[0], audit.plain_reading("JOB 1: " + plain.format(n=n, v=v)).get(1))
        assert (a["score"], a["why"]) == (b["score"], b["why"])
        if "->" not in form and ".." not in form:
            assert a["score"] == first["score"]


def test_the_answer_may_sit_on_the_next_line_but_never_takes_another_jobs_line():
    for text in ("JOB 1:\n668 55", "**JOB 1:**\n\n668 55", "### Job 1:\n\n  <668> <55>\n"):
        assert li.answer_lines(text) == {1: ["668", "55"]}, text
    for nxt in ("JOB 2: 7 8", "**Job 2**: 7 8", "\n\n- job 2: 7 8"):
        assert li.answer_lines("JOB 1:\n" + nxt) == {1: [], 2: ["7", "8"]}, nxt
    assert li.answer_lines("JOB 1:\nJOB 2:\nJOB 3: 7 8") == {1: [], 2: [], 3: ["7", "8"]}
    m = item("harbour", 1, "A")
    rows = [f"{j['max']}" for j in jobs_of(m)]
    ref = gen.get("leastinput").reference(block_of("harbour", 1), release_seed=SEED, case_id=cid("harbour", 1, "A"))
    assert len(rows) == 3
    assert verdict("JOB 1:\n" + "\n".join(ref.split("\n")[1:]), m)["score"] == pytest.approx(2 / 3, abs=1e-6)


def _wrap(rng, x):
    return rng.choice(["{}", "<{}>", "`{}`", "**{}**", "<**{}**>", "({})"]).format(x)


def test_decoration_never_changes_a_score():
    """Random replies, decorated and plain side by side: the decorated one scores exactly what the first reader of
    the pack gave the plain one, whether its numbers are right or wrong."""
    m, val = walk()
    j = jobs_of(m)[0]
    rng = random.Random(7)
    good = [best(m, val), next(n for n, v in enumerate(val) if j["ref"] + 1 < v < j["max"])]
    seen = set()
    for _ in range(4000):
        n = rng.choice(good + [rng.randrange(j["N"]), j["N"] + 3])
        v = (val[n] if n < j["N"] else 50) + rng.choice([0, 0, 1, -1, 7])
        extra = rng.choice(["", "", "", " steps", " 9", " or so", " - 9"])
        sep = rng.choice([" ", ", ", " -> ", ",", " \u2192 ", "->"])
        answer = _wrap(rng, n) + sep + _wrap(rng, v) + extra + rng.choice(["", "."])
        head = rng.choice(HEADS) + rng.choice([" ", "\n", "\n\n"])
        new = li.score_job(j, li.answer_lines(head + answer).get(1))["score"]
        plain = li.score_job(j, audit.plain_reading(f"JOB 1: {n} {v}{extra}").get(1))["score"]
        assert new == pytest.approx(plain), (head, answer, new, plain)
        seen.add(round(plain, 3))
    assert len(seen) >= 4


def test_a_program_shared_by_more_than_ten_worst_inputs_is_not_dealt():
    def val(shared):
        v = [10] * 7000
        v[500:500 + shared] = [50] * shared
        return v
    assert li._kept(val(1), 42, 140) and li._kept(val(10), 42, 140)
    assert not li._kept(val(11), 42, 140)


def test_rule_the_item_is_the_mean_and_a_cut_reply_is_zero():
    m = item("harbour", 1, "A")
    ref_text = gen.get("leastinput").reference(block_of("harbour", 1), release_seed=SEED, case_id=cid("harbour", 1, "A"))
    first = ref_text.split("\n")[0]
    v = verdict(first, m)
    assert v["score"] == pytest.approx(1 / 3, abs=1e-6) and v["grade"] == "fail"
    assert [e["id"] for e in v["results"] if e["pass"]] == ["job1"]
    row = {"grade": v["grade"], "elements": {"results": v["results"], "rate": v["rate"]}}
    assert report._element_rate([row], weighted=True) == pytest.approx(1 / 3, abs=1e-6)
    cut = verdict(ref_text, m, finish="length")
    assert (cut["grade"], cut["score"]) == ("fail", 0.0) and not [e for e in cut["results"] if e["pass"]]


# ------------------------------------------------------------------ junk
BIG = "9" * 6000
JUNK = {"empty": "", "refusal": "I can't help with that.", "nul": "\x00\ufffd" * 100, "newlines": "\n" * 100000,
        "marks": "*`>- " * 40000, "rules": "---\n" * 50000, "spaces after job": "JOB" + " " * 200000,
        "spaces after colon": "JOB 1:" + " " * 200000 + "x", "newlines after colon": "JOB 1:" + "\n" * 200000,
        "stars": "JOB 1: " + "* " * 100000 + "x", "huge job number": f"JOB {BIG}: 1 2", "huge input": f"JOB 1: {BIG} 2",
        "huge steps": f"JOB 1: 1 {BIG}", "many words": "JOB 1: " + "1 " * 200000, "many lines": "JOB 1: 5 5\n" * 3000,
        "many heads": "JOB\n" * 50000, "one long line": "JOB 1 " * 40000,
        "empty heads": "JOB 1:\n" * 30000, "heads far apart": ("job 1:" + "\n" * 2000) * 100,
        "marks in a head": "JOB 1" + "*_` " * 50000, "decorated huge": f"JOB 1: <{BIG}> -> <{BIG}>.",
        "many marks": "JOB 1: " + "<>" * 100000, "many arrows": "JOB 1: " + "->" * 100000}


@pytest.mark.parametrize("name", JUNK)
def test_junk_never_raises_and_grades_fast(name):
    m = item("harbour", 1, "A")
    for finish in ("stop", "length"):
        began = time.perf_counter()
        # the family's own entry, so nothing strips the reply before the parser sees it
        r = li.score_answer(JUNK[name], m["grader_config"], finish)
        assert time.perf_counter() - began < 1.5, finish
        assert 0.0 <= r["score"] < 1.0 and r["grade"] == "fail"
        assert all(e["pass"] is (e["weight"] > 0 and not e["id"].endswith("short")) for e in r["results"])
    assert li.score_answer(None, m["grader_config"])["score"] == 0.0


# ------------------------------------------------------------------ the pack: live (2026-12-29), reply limit
def spec():
    return json.loads(SET.read_text(encoding="utf-8"))


def test_set_file():
    s = spec()
    assert not ladder.is_staged(s) and s["level"] == 2 and s["points"] == 1.0 and s["budget"] == 128000
    assert [c["id"] for c in s["cases"]] == [cid(*k) for k in PACK]
    assert [(c["generator"]["variant"], c["generator"]["level"]) for c in s["cases"]] == [k[:2] for k in PACK]
    assert s["context"] == 131072      # a model with that window is not skipped
    assert all(f"may use up to 128,000 tokens{CEILING}; a cut reply scores 0" in item(*k)["prompt"] for k in CELLS)


#: the set's items as first dealt: (sha256[:16] of the prompt without the ceiling words, the worst inputs and steps)
SET_ITEMS = {"harbour": ("410f4d97da612e55", "JOB 1: 12901 69\nJOB 2: 19901 74\nJOB 3: 2995 63"),
             "lift": ("a46030ca171eb35e", "JOB 1: 14944 63\nJOB 2: 1593 106\nJOB 3: 3564 60"),
             "marble": ("746703d2684c6324", "JOB 1: 10499 77\nJOB 2: 8121 69\nJOB 3: 7716 62")}


@pytest.mark.parametrize("scene,level,x", PACK)
def test_the_set_items_and_keys_are_the_ones_first_dealt(scene, level, x):
    sha, keys = SET_ITEMS[scene]
    prompt = item(scene, level, x)["prompt"]
    assert prompt.count(CEILING) == 1
    assert hashlib.sha256(prompt.replace(CEILING, "").encode()).hexdigest()[:16] == sha
    kw = {"release_seed": SEED, "case_id": cid(scene, level, x)}
    assert gen.get("leastinput").reference(block_of(scene, level), **kw) == keys


def test_reply_limit_is_what_the_runner_sends():
    prof = profiles.load_profile("bench45")
    cases = ladder.set_cases(prof, "work/c2_trace", 3, sets=ladder.discover(prof, staged=True))
    assert len(cases) == 3
    assert {config.repeats_for({"defaults": {"repeats": prof["repeats"]}}, c["category"], False, c) for c in cases} == {1}
    ctx = type("Ctx", (), {"ctx_len": 262144, "rung": None, "b451": None, "budget": lambda self, n: n})()
    for c in cases:
        assert runner.fixed_budget({"defaults": {}}, c) == 128000 == runner.row_budget(ctx, c, 3000)
        assert c["min_context"] == 131072 and c["category"] == "coding"
    assert not verify_cases._check(dict(cases[0]))
    assert not gen.verify_case({k: v for k, v in cases[0].items()}, SEED)


def _default_view():
    prof = profiles.load_profile("bench45")
    found = {k: [(s["n"], s["level"], s["cases"], s["points"]) for s in v]
             for k, v in ladder.discover(prof).items()}
    cases = {c["id"] for c in config.load_cases() if not c.get("ladder_staged")}
    return found, sorted(cases), sorted(ladder.all_ladder_case_ids(prof)), ladder.case_levels(prof)


def test_live_by_default(monkeypatch, tmp_path):
    """Discovery, the runnable case set and the pack maxima include the pack now that it is live (2026-12-29)."""
    monkeypatch.delenv(ladder.STAGED_ENV, raising=False)
    assert SET.is_file() and not ladder.is_staged(json.loads(SET.read_text(encoding="utf-8")))
    with_file = _default_view()
    assert any("LEASTINPUT" in i for i in with_file[1] + with_file[2])
    prof = profiles.load_profile("bench45")
    live = ladder.discover(prof, dirs=[ROOT / "cases/ladder"])["work/c2_trace"]
    assert [(s["n"], s["level"]) for s in live if s["n"] == 3] == [(3, 2)]
    copy = tmp_path / "ladder"
    shutil.copytree(ROOT / "cases/ladder", copy)
    (copy / "work/c2_trace/set-3.json").unlink()
    monkeypatch.setattr(ladder, "LADDER_DIR", copy)
    assert _default_view() != with_file

# ------------------------------------------------------------------ the window a model needs
@pytest.fixture
def rig(tmp_path, monkeypatch):
    """A stand-in rig: ``trained`` is the model's window; every reply is empty and its sent limit is recorded."""
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    monkeypatch.setenv(ladder.STAGED_ENV, "1")
    stopflag.ABORT.clear()
    runner.STOP.clear()
    providers.clear_cache()
    seen = {"trained": None, "ctx": 8192, "sent": []}

    def switch(self, model_id, c=None):
        seen["ctx"] = c
        return 1.0

    def chat(self, model_id, messages, **kw):
        seen["sent"].append(kw.get("max_tokens"))
        return ChatResult(response_text="ok", finish_reason="stop", served_model="m", prompt_tokens=10,
                          completion_tokens=3, total_s=0.1)

    P = providers.Provider
    for name, fn in (("alive", lambda self: True), ("is_available", lambda self, mid: True), ("switch_model", switch),
                     ("chat", chat), ("live_context", lambda self, mid: seen["ctx"]),
                     ("trained_context", lambda self, mid: seen["trained"]),
                     ("loaded_plan_for", lambda self, mid: {"ctx_size": seen["ctx"], "parallel": 1}),
                     ("workers", lambda self, mid: 1), ("is_loaded", lambda self, mid: True),
                     ("model_capabilities", lambda self, mid: set())):
        monkeypatch.setattr(P, name, fn)
    yield seen
    providers.clear_cache()


def run_set(rig, window):
    rig["trained"] = window
    prof = profiles.load_profile("bench45")
    cases = ladder.set_cases(prof, "work/c2_trace", 3, sets=ladder.discover(prof, staged=True))
    cfg = {"defaults": {"context_length": 8192, "repeats": {"perf": 1}},
           "providers": {"p": {"type": "studioforge", "base_url": "http://p.invalid/v1"}},
           "judge": {"candidates": []}, "models": []}
    runner.run_models(cfg, [{"name": "m", "model_id": "m", "provider": "p"}], cases)
    ids = {c["id"] for c in cases}
    return [r for r in config.load_transcripts("m") if r["case_id"] in ids]


def test_a_131072_window_runs_the_set_at_the_full_reply_limit(rig):
    rows = run_set(rig, 131072)
    assert len(rows) == 3 and not [r for r in rows if r.get("skipped") or r.get("error")]
    assert rig["ctx"] == 131072 and rig["sent"].count(128000) == 3


def test_a_smaller_window_is_skipped_and_counted_against_the_model(rig):
    rows = run_set(rig, 65536)
    assert [r["grade"] for r in rows] == ["skipped"] * 3
    assert {r["grade_detail"] for r in rows} == {"needs 131072 ctx > model 65536"}
    assert all(toolong.at_model_max(r, None) for r in rows)      # served at its own maximum: a failed answer
    assert 128000 not in rig["sent"]
