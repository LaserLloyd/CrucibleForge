"""ONESTORE ("One store, many orders"): the live Everyday instructions pack, level 2 of chat/h6_know. Determinism,
planted keys, the second checker, the no-model players, the reply limit, and that the pack stays off by default."""
import itertools
import json
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import _onestore_audit as audit
from crucibleforge import config, gen, ladder, profiles, providers, report, runner, verify_cases
from crucibleforge.api import ChatResult
from crucibleforge.graders import grade

ROOT = Path(__file__).resolve().parents[1]
SET = ROOT / "cases/ladder/chat/h6_know/set-4.json"
SEED = "onestore-test"
CELLS = [(scene, level) for level in (1, 2, 3) for scene in ("box", "inn", "floats")] + [("inn", 4), ("floats", 4)]
# the staged set: three tasks, run once each; the other levels and the letters scene stay in the family
PACK = [("inn", 3), ("inn", 4), ("floats", 4)]

pytestmark = [pytest.mark.live_ladder, pytest.mark.shipping_default]   # the live cases/ladder packs, bench45 as shipped


def g(scene, level):
    return {"type": "onestore", "variant": scene, "level": level}


def cid(scene, level):
    return f"PK-H6-ONESTORE-{scene.upper()}-{level}"


@pytest.fixture(scope="module")
def items():
    fam = gen.get("onestore")
    return {(s, n): fam.materialize(g(s, n), release_seed=SEED, case_id=cid(s, n)) for s, n in CELLS}


def ref(scene, level):
    return gen.get("onestore").reference(g(scene, level), release_seed=SEED, case_id=cid(scene, level))


def cut_up(scene, text):
    return text.split(", ") if scene == "inn" else text.split()


def glue(scene, words):
    return (", " if scene == "inn" else " ").join(words)


def block(rows):
    return "ANSWER\n" + "\n".join(f"{i}: {t or '-'}" for i, t in enumerate(rows, 1))


def rows_of(text):
    return [line.split(": ", 1)[1] for line in text.splitlines()[1:]]


# ------------------------------------------------------------------ determinism
def test_same_seed_same_items(items, monkeypatch):
    fam = gen.get("onestore")
    monkeypatch.setattr(fam, "_dealt", fam.deal)          # a second deal, not the one kept from the first
    for s, n in [("box", 1), ("inn", 2), ("floats", 3)]:
        again = fam.materialize(g(s, n), release_seed=SEED, case_id=cid(s, n))
        assert json.dumps(again, sort_keys=True) == json.dumps(items[s, n], sort_keys=True)
        other = fam.materialize(g(s, n), release_seed=SEED + "x", case_id=cid(s, n))
        assert other["prompt"] != again["prompt"]


def test_same_items_under_another_hash_seed(items):
    """A draw that walked a set would differ between processes."""
    code = ("import json,sys\nfrom crucibleforge import gen\nf=gen.get('onestore')\n"
            "out=[f.materialize({'type':'onestore','variant':s,'level':n},release_seed=%r,"
            "case_id='PK-H6-ONESTORE-%%s-%%d'%%(s.upper(),n))['prompt'] for s,n in (('box',2),('inn',1),('floats',1),('inn',4),('floats',4))]\n"
            "print(json.dumps(out))" % SEED)
    env = {**os.environ, "PYTHONHASHSEED": "12345", "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [items[k]["prompt"] for k in (("box", 2), ("inn", 1), ("floats", 1), ("inn", 4), ("floats", 4))]


# ------------------------------------------------------------------ keys
def test_witness_scores_one_on_every_level_and_scene(items):
    for s, n in CELLS:
        m, answer = items[s, n], ref(s, n)
        assert gen.get("onestore").grade(answer, m) == 1.0, (s, n)
        v = grade(ChatResult(response_text=answer, finish_reason="stop", served_model="m"), m)
        assert (v["grade"], v["score"]) == ("pass", 1.0), (s, n, v)
        assert audit.grade(m["prompt"], rows_of(answer))[0] == m["grader_config"]["instance"]["total"]
        assert "at most 128,000 output tokens" in m["prompt"] and "cut off scores zero" in m["prompt"]


def test_spoilt_witness_and_mutants_agree_with_the_second_checker(items):
    fam = gen.get("onestore")
    rng = random.Random(5)
    for s, n in CELLS:
        m = items[s, n]
        inst = m["grader_config"]["instance"]
        wit = rows_of(ref(s, n))
        pool = sorted({w for t in wit for w in cut_up(s, t)})
        for i in range(len(wit)):                       # one line spoilt: both refuse it
            row = list(wit)
            words = cut_up(s, row[i])
            words[-1] = rng.choice([w for w in pool if w != words[-1]])
            row[i] = glue(s, words)
            assert fam.grade(block(row), m) < 1.0, (s, n, i)
            assert audit.grade(m["prompt"], row)[0] < inst["total"], (s, n, i)
        for _ in range(60):                             # mutated answers: the same value from both
            row = list(wit)
            for _ in range(rng.randint(1, 4)):
                i = rng.randrange(len(row))
                words = cut_up(s, row[i] or "one")
                op = rng.randrange(4)
                if op == 0:
                    words[rng.randrange(len(words))] = rng.choice(pool)
                elif op == 1:
                    words = words[::-1]
                elif op == 2:
                    words = []
                else:
                    words = cut_up(s, row[rng.randrange(len(row))] or "one")
                row[i] = glue(s, words) or None
            v = grade(ChatResult(response_text=block(row), finish_reason="stop", served_model="m"), m)
            mine = audit.grade(m["prompt"], row)[0]
            assert v["value"] == mine, (s, n, row)
            want = max(0.0, min(1.0, (mine - inst["filler"]) / (inst["total"] - inst["filler"])))
            assert v["score"] == pytest.approx(want, abs=1e-6)


def test_no_model_players_stay_low(items):
    """Pilot line: a player without a model scores at most 0.25 in the mean over the family's eleven items."""
    fam = gen.get("onestore")
    scores: dict = {}
    for s, n in CELLS:
        m = items[s, n]
        inst = m["grader_config"]["instance"]
        opts = fam.OPTIONS[s](inst)
        rng = random.Random(3)
        answers = {"empty": "", "refusal": "I cannot help with that.", "prose claim": "I filled every line.",
                   "echo of the prompt": m["prompt"], "all blank": block([None] * len(opts)),
                   "constant first option": block([next(iter(o), None) for o in opts]),
                   "random option per line": block([rng.choice(list(o)) if o else None for o in opts])}
        answers.update({k: block(ch) for k, ch in fam.players(inst).items()})
        for name, text in answers.items():
            scores.setdefault(name, []).append((s, fam.grade(text, m)))
    assert len(scores) == 13
    for name, got in scores.items():
        assert sum(v for _, v in got) / len(got) <= 0.25, (name, got)
        for s in ("inn", "floats"):                     # redrawn until no single-pass player passes 0.15
            assert max(v for c, v in got if c == s) <= 0.15 + 1e-9, (name, got)


# ------------------------------------------------------------------ scoring through the engine
def test_part_score_is_the_normalised_score_and_a_cut_is_zero(items):
    m = items["inn", 2]
    answer = block(rows_of(ref("inn", 2))[:17] + [None] * 3)
    v = grade(ChatResult(response_text=answer, finish_reason="stop", served_model="m"), m)
    assert 0.2 < v["score"] < 0.9 and v["grade"] == "fail"
    row = {"grade": v["grade"], "elements": {"results": v["results"], "rate": v["rate"]}}
    for weighted_rows in ([row],):                      # the 4.5 board's element rate (Everyday instructions)
        assert report._element_rate(weighted_rows, weighted=True) == pytest.approx(v["score"], abs=1e-6)
    cut = grade(ChatResult(response_text=ref("inn", 2), finish_reason="length", served_model="m"), m)
    assert (cut["grade"], cut["score"]) == ("fail", 0.0)
    for bad in ("", "no block here", block([None] * 20)):
        assert gen.get("onestore").grade(bad, m) == 0.0


# ------------------------------------------------------------------ the pack: live (2026-12-29), reply limit
def spec():
    return json.loads(SET.read_text(encoding="utf-8"))


def test_set_file():
    s = spec()
    assert not ladder.is_staged(s) and s["level"] == 2 and s["points"] == 1.0 and s["budget"] == 128000 and s["repeats"] == 1
    assert [(c["generator"]["variant"], c["generator"]["level"]) for c in s["cases"]] == PACK
    assert [c["id"] for c in s["cases"]] == [cid(*k) for k in PACK]
    assert s["context"] == 131072      # a 131,072-token window runs the pack, with a slightly shorter reply limit


def test_reply_limit_is_what_the_runner_sends():
    prof = profiles.load_profile("bench45")
    sets = ladder.discover(prof, staged=True)
    cases = ladder.set_cases(prof, "chat/h6_know", 4, sets=sets)
    assert len(cases) == 3
    ctx = type("Ctx", (), {"ctx_len": 262144, "rung": None, "b451": None, "budget": lambda self, n: n})()
    for c in cases:                                     # the profile's per-category max_tokens does not cap a set budget
        assert runner.fixed_budget({"defaults": {}}, c) == 128000 == runner.row_budget(ctx, c, 3000)
        assert c["min_context"] == 131072 and c["category"] == "instruct" and c["repeats"] == 1
    assert not verify_cases._check(dict(cases[0]))


def test_a_model_with_a_lower_output_limit_gets_its_own_and_the_printed_limit_stays_true(items):
    prof = profiles.load_profile("bench45")
    case = ladder.set_cases(prof, "chat/h6_know", 4, sets=ladder.discover(prof, staged=True))[0]
    sent = []

    class Provider:
        name, type = "fake", "openai"

        def chat(self, model, messages, **kw):
            sent.append(kw["max_tokens"])
            return ChatResult(response_text="", finish_reason="length", served_model=model)

    ctx = runner._Ctx(prof, {"model_id": "m", "max_output_tokens": 65536}, Provider(), 262144)
    ctx._chat([{"role": "user", "content": "x"}], max_tokens=runner.row_budget(ctx, case, 3000))
    assert sent == [65536]
    assert runner.budget_stamp(ctx, case, 3000)["budget_clamp"] == {
        "route_max": 65536, "wanted": 128000, "granted": 65536, "source": "registry"}
    assert ("at most 128,000 output tokens for this reply, including any thinking, or what your model's own "
            "limits allow, if that is less, and a reply that is cut off scores zero.") in items["inn", 3]["prompt"]


@pytest.fixture
def stub(monkeypatch, tmp_path):
    """A rig model with a chosen window behind the real runner: what each set prompt was sent, and the rows."""
    for name in ("RESULTS_DIR", "TRANSCRIPTS_DIR"):
        if hasattr(config, name):
            monkeypatch.setattr(config, name, tmp_path)
    providers.clear_cache()
    state = {"window": 0, "loaded": 8192, "sent": {}}
    prof = profiles.load_profile("bench45")
    cases = ladder.set_cases(prof, "chat/h6_know", 4, sets=ladder.discover(prof, staged=True))

    def switch(self, model_id, c=None):
        state["loaded"] = c
        return 1.0

    def chat(self, model_id, messages, **kw):
        state["sent"].setdefault(messages[-1]["content"], []).append(kw.get("max_tokens"))
        return ChatResult(response_text="ok", finish_reason="stop", served_model="m", prompt_tokens=10,
                          completion_tokens=3, total_s=0.1)

    for name, value in {"alive": lambda self: True, "is_available": lambda self, mid: True, "switch_model": switch,
                        "chat": chat, "live_context": lambda self, mid: state["loaded"],
                        "trained_context": lambda self, mid: state["window"],
                        "loaded_plan_for": lambda self, mid: {"ctx_size": state["loaded"], "parallel": 1},
                        "workers": lambda self, mid: 1, "is_loaded": lambda self, mid: True,
                        "model_capabilities": lambda self, mid: set()}.items():
        monkeypatch.setattr(providers.Provider, name, value)

    def run(window):
        state["window"] = window
        cfg = {"defaults": {"context_length": window, "repeats": {"perf": 1}, "ctx_short_retry": 1},
               "providers": {"p": {"type": "studioforge", "base_url": "http://p.invalid/v1"}},
               "judge": {"candidates": []}, "models": [], "budgets_451": prof["budgets_451"]}
        runner.run_models(cfg, [{"name": "m", "model_id": "m", "provider": "p"}], [dict(c) for c in cases])
        rows = {r["case_id"]: r for r in config.load_transcripts("m") if r["case_id"].startswith("PK-H6")}
        return rows, state["sent"]

    yield run
    providers.clear_cache()


#: reply limit sent to a 131,072-token window: the window less the prompt and the runner's slack
SENT_AT_131072 = {("inn", 3): 126950, ("inn", 4): 126554, ("floats", 4): 127670}


def set_prompt(scene, level):
    """The set's own item: the engine's release seed, as the runner deals it."""
    seed = str(profiles.load_profile("bench45")["release_seed"])
    return gen.get("onestore").materialize(g(scene, level), release_seed=seed, case_id=cid(scene, level))["prompt"]


def test_a_131072_window_runs_the_three_set_tasks_with_what_fits(stub):
    rows, sent = stub(131072)
    assert sorted(rows) == sorted(cid(*k) for k in PACK)
    got = {}
    for s, n in PACK:
        r = rows[cid(s, n)]
        assert not r.get("skipped"), r["grade_detail"]
        prompt = set_prompt(s, n)
        assert len(sent[prompt]) == 1, sent[prompt]
        got[s, n] = sent[prompt][0]
        assert got[s, n] == 131072 - runner._prompt_tokens([{"content": prompt}]) - runner.BANK_WINDOW_SLACK
    assert got == SENT_AT_131072
    assert min(got.values()) >= 126000


def test_a_65536_window_is_skipped_as_the_models_own_limit(stub):
    rows, sent = stub(65536)
    assert sorted(rows) == sorted(cid(*k) for k in PACK)
    for r in rows.values():                                 # no call is made; the board counts a failed answer
        assert (r["grade"], r["grade_detail"]) == ("skipped", "needs 131072 ctx > model 65536")
        assert r["model_max_ctx"] == 65536
    assert not [p for p in sent if "You have at most" in p]


def test_every_inn_task_says_only_the_listed_ingredients_count(items):
    for (s, n), m in items.items():
        if s == "inn":
            assert ("an ingredient the guest refuses. Only the ingredients listed for a dish count, whatever its name "
                    "says.\n") in m["prompt"], n


def test_the_floats_example_names_nothing_a_shed_can_hold(items):
    kit = {w for c in ("instrument", "beast", "lantern", "banner")
           for w in sys.modules[gen.get("onestore").deal.__module__].KIT[c]}
    for (s, n), m in items.items():
        if s == "floats":
            assert 'for example "1: kazoo yak teapot velvet" (made-up names: none of them is in this shed).' in m["prompt"]
    assert not {"kazoo", "yak", "teapot", "velvet"} & kit


def printed_score_checks(m, key):
    """N, Z and the last count that scores 0, as printed, against what the grader applies."""
    inst = m["grader_config"]["instance"]
    found = re.findall(r"Score = \((?:guests served|floats that roll) - Z\) / \(N - Z\), never below 0\. Here N = (\d+) "
                       r"and Z = (\d+\.\d): (?:serving|rolling) (\d+) or fewer (?:guests|floats) scores nothing\.",
                       m["prompt"])
    assert len(found) == 1, found
    n, z, low = int(found[0][0]), float(found[0][1]), int(found[0][2])
    assert n == inst["total"]
    assert abs(z - inst["filler"]) < 0.1 and low <= z < low + 1
    rows = rows_of(key)
    for served, scores in ((low, False), (low + 1, True)):
        v = verdict(block(rows[:served] + [None] * (len(rows) - served)), m)
        assert v["value"] == served
        assert (v["score"] > 0) == scores, (served, v["score"])
        assert v["score"] == pytest.approx(max(0.0, (served - inst["filler"]) / (n - inst["filler"])), abs=1e-6)
    return n, z, low


#: N, printed Z and the largest count that scores nothing, on the three set tasks
PRINTED = {("inn", 3): (26, 17.2, 17), ("inn", 4): (32, 20.9, 20), ("floats", 4): (32, 25.0, 25)}


def test_printed_score_numbers_are_the_graders_on_the_set_tasks():
    fam = gen.get("onestore")
    seed = str(profiles.load_profile("bench45")["release_seed"])
    got = {}
    for s, n in PACK:
        kw = {"release_seed": seed, "case_id": cid(s, n)}
        got[s, n] = printed_score_checks(fam.materialize(g(s, n), **kw), fam.reference(g(s, n), **kw))
    assert got == PRINTED


@pytest.mark.parametrize("seed", [SEED, "hash-a"])
def test_printed_score_numbers_are_the_graders_on_other_seeds(seed):
    fam = gen.get("onestore")
    for s, n in PACK:
        kw = {"release_seed": seed, "case_id": cid(s, n)}
        printed_score_checks(fam.materialize(g(s, n), **kw), fam.reference(g(s, n), **kw))


def one_row_changed(key, change):
    head, first, *rest = key.split("\n")
    return "\n".join([head, change(first), *rest])


def test_the_stated_consequences_of_the_answer_form_are_the_graders(small):
    for s, m in small.items():
        stated = ["Only rows under a line that says just ANSWER are read. Under another heading, or with no such line, "
                  "the reply scores zero.", 'Rows in a table, or written like "1 - ...", are not read, and a row with '
                  "words added after its " + ("dishes" if s == "inn" else "four names") + " is not counted."]
        assert all(x in m["prompt"] for x in stated), s
        key = ref(s, lv(m))
        total = m["grader_config"]["instance"]["total"]
        rows = rows_of(key)
        assert verdict(key, m)["value"] == total
        for head in ("Final answer", "Final answer:", "## Solution", "ANSWER TABLE"):
            assert verdict(key.replace("ANSWER", head), m)["score"] == 0.0, (s, head)
        assert verdict(key.split("\n", 1)[1], m)["score"] == 0.0, s
        table = "ANSWER\n| number | names |\n|---|---|\n" + "\n".join(f"| {i} | {t} |" for i, t in enumerate(rows, 1))
        assert verdict(table, m)["score"] == 0.0, s
        assert verdict(block(rows).replace(": ", " - "), m)["score"] == 0.0, s
        noted = one_row_changed(key, lambda row: row + " (all wishes met)")
        assert verdict(noted, m)["value"] == total - 1, s


def test_the_inn_separator_rule_is_the_graders(small):
    m = small["inn"]
    assert ('Separate the four dishes with commas; a row that uses ";", "/" or another separator between them is not '
            "counted.") in m["prompt"]
    key = ref("inn", lv(m))
    for sep in ("; ", " / ", " | ", " - ", " + ", " and "):
        assert verdict(key.replace(", ", sep), m)["value"] == 0, sep
        one = one_row_changed(key, lambda row: row.replace(", ", sep))
        assert verdict(one, m)["value"] == m["grader_config"]["instance"]["total"] - 1, sep


def test_the_planted_key_is_in_nothing_the_item_carries(items):
    kept = {"id", "scene", "rung", "draw", "filler", "total", "supply", "lines", "voc", "dishes", "kg"}
    per_line = {"box": {"pattern", "lens", "first", "ban"}, "inn": {"wants", "refuses"}, "floats": {"load", "heavier"}}
    for s, n in CELLS:
        m = items[s, n]
        inst = m["grader_config"]["instance"]
        assert set(m["grader_config"]) == {"instance"} and set(inst) <= kept, (s, n, sorted(inst))
        assert all(set(line) == per_line[s] for line in inst["lines"]), (s, n)
        carried = json.dumps(m, sort_keys=True)
        assert not [row for row in rows_of(ref(s, n)) if row in carried], (s, n)


def test_only_the_floats_carry_the_proposal_credit(items):
    for (s, n), m in items.items():
        assert ("skeleton" in m["meta"]["authorship"]) == (s == "floats"), (s, n)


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
    assert any("ONESTORE" in i for i in with_file[1] + with_file[2])
    prof = profiles.load_profile("bench45")
    live = ladder.discover(prof, dirs=[ROOT / "cases/ladder"])["chat/h6_know"]
    assert [(s["n"], s["level"]) for s in live if s["n"] == 4] == [(4, 2)]
    copy = tmp_path / "ladder"
    shutil.copytree(ROOT / "cases/ladder", copy)
    (copy / "chat/h6_know/set-4.json").unlink()
    monkeypatch.setattr(ladder, "LADDER_DIR", copy)
    assert _default_view() != with_file

# ------------------------------------------------------------------ single rules, each broken alone (inn/floats only)
# every direct rule test runs on the smallest and on the largest items: a rule loosened only for long ones must show
@pytest.fixture(scope="module", params=[1, 4], ids=["level1", "level4"])
def small(request, items):
    return {s: items[s, request.param] for s in ("inn", "floats")}


def lv(m):
    return m["generator"]["level"]


def verdict(text, m):
    return gen.get("onestore").score_answer(text, m["grader_config"])


def test_grading_never_raises_on_reply_text(small):
    for s, m in small.items():
        key = ref(s, lv(m))
        assert verdict(key + "\n" + "9" * 4400 + ". x", m)["score"] == 1.0, s     # too long to be a line number
        assert verdict(key + "\nguest " + "9" * 4400 + ": x", m)["score"] == 1.0, s
        hostile = ["", "ANSWER", "\n" * 20000, "ANSWER" + "\n" * 20000, "ANSWER\n1: " + "a " * 100000,
                   "ANSWER\n" + "!" * 200000, "ANSWER\n1" + " " * 200000 + "x", "ANSWER\n" + "9" * 200000 + ".",
                   "\0ANSWER\0\n1:\0\0", "ANSWER\n1: \ud800\udfff \udcff", "\ud800", "ANSWER\n\u0661: x\n0: x\n999: x"]
        for text in hostile:
            assert 0.0 <= verdict(text, m)["score"] <= 1.0, (s, text[:40])


@pytest.mark.parametrize("reply", [None, 5, b"ANSWER", ["ANSWER"]], ids=["none", "int", "bytes", "list"])
def test_a_reply_that_is_not_text_grades_as_an_empty_one(small, reply):
    fam = gen.get("onestore")
    for s, m in small.items():
        assert fam.grade(reply, m) == 0.0
        assert not [e for e in fam.elements(reply, m) if e["pass"]]
        for finish in ("stop", "length"):
            v = grade(ChatResult(response_text=reply, reasoning_text=reply, finish_reason=finish, served_model="m"), m)
            assert (v["grade"], v["score"]) == ("fail", 0.0), (s, reply, finish)


def test_inn_starter_may_not_share_with_the_sweet_before(small):
    fam, m = gen.get("onestore"), small["inn"]
    inst = m["grader_config"]["instance"]
    wit, opts = rows_of(ref("inn", lv(m))), fam.OPTIONS["inn"](inst)
    uses = {d: set(e["uses"]) for d, e in inst["dishes"].items()}
    i, changed = next((i, t) for i in reversed(range(1, len(wit))) for t in opts[i]
                      if not set(t.split(", ")) & set(wit[i - 1].split(", "))
                      and uses[t.split(", ")[0]] & uses[wit[i - 1].split(", ")[-1]])
    row = [None] * len(wit)
    row[i - 1], row[i] = wit[i - 1], changed
    v = verdict(block(row), m)
    assert v["value"] == 1 == audit.grade(m["prompt"], row)[0], v["detail"]
    assert "neighbour 1" in v["detail"]


def test_heavier_than_refuses_equal_weights(small):
    m = small["floats"]
    inst = m["grader_config"]["instance"]
    cols = ("instrument", "beast", "lantern", "banner")

    def equal_weight_choices():
        for i, line in enumerate(inst["lines"]):
            for names in itertools.product(*(inst["kg"][c] for c in cols)):
                kg = {c: inst["kg"][c][w] for c, w in zip(cols, names)}
                diffs = [kg[a] - kg[b] for a, b in line["heavier"]]
                if sum(kg.values()) == line["load"] and min(diffs) == 0:
                    yield i, " ".join(names)

    i, choice = next(equal_weight_choices())
    row = [None] * len(inst["lines"])
    row[i] = choice
    v = verdict(block(row), m)
    assert v["value"] == 0 == audit.grade(m["prompt"], row)[0], v["detail"]
    assert "rule 1" in v["detail"]


def only(m, lines):
    """Verdict on an answer that fills only ``lines`` (index -> text), checked against the second checker."""
    row = [None] * len(m["grader_config"]["instance"]["lines"])
    for i, text in lines.items():
        row[i] = text
    v = verdict(block(row), m)
    assert v["value"] == audit.grade(m["prompt"], row)[0], (v["detail"], lines)
    return v


def refused_by_rule(m, i, text):
    v = only(m, {i: text})
    assert v["value"] == 0 and "rule 1" in v["detail"], (i, text, v["detail"])


def dinners(inst, sweets_first=False):
    """Every starter, main, side and sweet of the kitchen table with the spoonfuls of the four plates."""
    by = [[d for d, e in inst["dishes"].items() if e["course"] == c]
          for c in ("starter", "main", "side", "sweet")]
    for plates in itertools.product(*by):
        eaten: dict = {}
        for d in plates:
            for x, n in inst["dishes"][d]["uses"].items():
                eaten[x] = eaten.get(x, 0) + n
        yield plates, eaten


@pytest.mark.parametrize("which,off", [(0, 1), (0, -1), (1, 1), (1, -1)])
def test_inn_each_wanted_amount_is_exact(small, which, off):
    m = small["inn"]
    inst = m["grader_config"]["instance"]
    for i in reversed(range(len(inst["lines"]))):
        line = inst["lines"][i]
        want = list(line["wants"].items())
        (a, va), (b, vb) = want[which], want[1 - which]
        hit = next((p for p, eaten in dinners(inst) if eaten.get(a, 0) == va + off and eaten.get(b, 0) == vb
                    and not set(line["refuses"]) & set(eaten)), None)
        if hit:
            refused_by_rule(m, i, ", ".join(hit))
            return
    pytest.fail("no dinner is off by one in one ingredient only")


def test_inn_a_refused_ingredient_spoils_the_dinner(small):
    m = small["inn"]
    inst = m["grader_config"]["instance"]
    for i in reversed(range(len(inst["lines"]))):
        line = inst["lines"][i]
        for refused in line["refuses"]:                       # each of the refused ingredients on its own
            others = set(line["refuses"]) - {refused}
            hit = next((p for p, eaten in dinners(inst) if refused in eaten and not others & set(eaten)
                        and all(eaten.get(x, 0) == n for x, n in line["wants"].items())), None)
            if hit:
                refused_by_rule(m, i, ", ".join(hit))
                return
    pytest.fail("no dinner breaks the refusal alone")


def test_inn_a_dinner_is_four_plates_in_course_order(small):
    m = small["inn"]
    inst = m["grader_config"]["instance"]
    i = len(inst["lines"]) - 1
    plates = cut_up("inn", rows_of(ref("inn", lv(m)))[i])
    assert only(m, {i: glue("inn", plates)})["value"] == 1
    line = inst["lines"][i]
    extra = next(d for d, e in inst["dishes"].items() if d not in plates
                 and not set(e["uses"]) & (set(line["wants"]) | set(line["refuses"])))
    refused_by_rule(m, i, glue("inn", [plates[1], plates[0], *plates[2:]]))
    refused_by_rule(m, i, glue("inn", plates + [extra]))
    refused_by_rule(m, i, glue("inn", plates[:3]))


def test_inn_any_starter_after_a_guest_not_served(small):
    fam, m = gen.get("onestore"), small["inn"]
    inst = m["grader_config"]["instance"]
    wit, opts = rows_of(ref("inn", lv(m))), fam.OPTIONS["inn"](inst)
    uses = {d: set(e["uses"]) for d, e in inst["dishes"].items()}
    i, changed = next((i, t) for i in reversed(range(1, len(wit))) for t in opts[i]
                      if not set(t.split(", ")) & set(wit[i - 1].split(", "))
                      and uses[t.split(", ")[0]] & uses[wit[i - 1].split(", ")[-1]])
    s, main, side, sweet = cut_up("inn", wit[i - 1])
    failed = glue("inn", [s, side, main, sweet])                 # written with the same sweet, but not served
    assert only(m, {i - 1: failed, i: changed})["value"] == 1


def float_loads(inst):
    """Every four things of the shed, one of each kind, with their weights."""
    cols = ("instrument", "beast", "lantern", "banner")
    for names in itertools.product(*(inst["kg"][c] for c in cols)):
        yield names, {c: inst["kg"][c][w] for c, w in zip(cols, names)}


@pytest.mark.parametrize("off", [1, -1], ids=["over", "under"])
def test_floats_the_load_is_exact(small, off):
    m = small["floats"]
    inst = m["grader_config"]["instance"]
    for i in reversed(range(len(inst["lines"]))):
        line = inst["lines"][i]
        hit = next((n for n, kg in float_loads(inst) if sum(kg.values()) == line["load"] + off
                    and all(kg[a] > kg[b] for a, b in line["heavier"])), None)
        if hit:
            refused_by_rule(m, i, " ".join(hit))
            return
    pytest.fail("no load is off by one")


def test_floats_heavier_than_refuses_the_lighter_thing(small):
    m = small["floats"]
    inst = m["grader_config"]["instance"]
    for i in reversed(range(len(inst["lines"]))):
        line = inst["lines"][i]
        for broken in line["heavier"]:                        # one comparison the wrong way round, the rest right
            hit = next((n for n, kg in float_loads(inst) if sum(kg.values()) == line["load"]
                        and kg[broken[0]] < kg[broken[1]]
                        and all(kg[a] > kg[b] for a, b in line["heavier"] if [a, b] != broken)), None)
            if hit:
                refused_by_rule(m, i, " ".join(hit))
                return
    pytest.fail("no float breaks one comparison alone")


def test_floats_four_things_in_the_stated_order(small):
    m = small["floats"]
    i = len(m["grader_config"]["instance"]["lines"]) - 1
    things = cut_up("floats", rows_of(ref("floats", lv(m)))[i])
    assert only(m, {i: glue("floats", things)})["value"] == 1
    for bad in ([things[1], things[0], *things[2:]], things + things[:1], things[:3]):
        refused_by_rule(m, i, glue("floats", bad))


@pytest.mark.parametrize("scene", ["inn", "floats"])
def test_the_store_holds_each_thing_once_and_a_failed_line_takes_nothing(small, scene):
    fam, m = gen.get("onestore"), small[scene]
    inst = m["grader_config"]["instance"]
    wit, opts = rows_of(ref(scene, lv(m))), fam.OPTIONS[scene](inst)

    def things(text):                                      # (column, name), as the store counts them
        return set(enumerate(cut_up(scene, text)))

    # two lines that are each right and share a thing; not neighbours, so no rule between lines applies
    j, i, again = next((j, i, t) for j in reversed(range(2, len(wit))) for i in range(j - 1)
                       for t in opts[j] if things(t) & things(wit[i]))
    assert only(m, {j: again})["value"] == 1
    v = only(m, {i: wit[i], j: again})
    assert v["value"] == 1 and "supply 1" in v["detail"], v
    # the same things on an earlier line they do not fit: that line fails and uses up nothing
    k = next(k for k in reversed(range(j - 1)) if wit[i] not in opts[k])
    v = only(m, {k: wit[i], j: again})
    assert v["value"] == 1 and "rule 1" in v["detail"], v


def test_a_cut_reply_scores_zero_on_every_size(small):
    for s, m in small.items():
        v = grade(ChatResult(response_text=ref(s, lv(m)), finish_reason="length", served_model="m"), m)
        assert (v["grade"], v["score"]) == ("fail", 0.0), s


def test_the_last_of_two_lines_with_one_number_counts(small):
    for s, m in small.items():
        key = ref(s, lv(m))
        total = m["grader_config"]["instance"]["total"]
        spoilt = verdict(key + "\n1: nothing", m)
        assert spoilt["value"] == total - 1 and spoilt["score"] < 1.0, s
        mended = verdict(key.replace("ANSWER\n", "ANSWER\n1: nothing\n"), m)
        assert (mended["value"], mended["score"]) == (total, 1.0), s


def test_no_answer_heading_no_credit_and_the_familys_mutants(small):
    fam = gen.get("onestore")
    for s, m in small.items():
        headless = ref(s, lv(m)).split("\n", 1)[1]
        assert fam.grade(headless, m) == 0.0, s
        wrong = fam.mutants(g(s, lv(m)), release_seed=SEED, case_id=cid(s, lv(m)))
        assert len(wrong) == 4
        for text in wrong:
            v = verdict(text, m)
            assert v["score"] < 1.0, (s, text)
            if text.startswith("ANSWER"):
                assert v["value"] == audit.grade(m["prompt"], rows_of(text))[0], (s, text)
            else:
                assert v["score"] == 0.0, (s, text)


def test_nothing_earned_means_no_passed_element(small):
    for s, m in small.items():
        n = len(m["grader_config"]["instance"]["lines"])
        for text in ("", block([None] * n), "ANSWER\n1: nothing"):
            v = verdict(text, m)
            assert v["score"] == 0.0
            assert not [e for e in v["results"] if e["pass"]], (s, text, v["results"])
        assert [e["id"] for e in verdict(ref(s, lv(m)), m)["results"] if e["pass"]] == ["counted"]


def test_one_deal_per_item_in_a_process(monkeypatch):
    fam = gen.get("onestore")
    calls, real = [], fam.deal
    monkeypatch.setattr(fam, "deal", lambda *a: calls.append(a) or real(*a))
    kw = {"release_seed": SEED + "-once", "case_id": cid("inn", 1)}
    first = fam.materialize(g("inn", 1), **kw)
    before = json.dumps(first, sort_keys=True)
    fam.reference(g("inn", 1), **kw)
    fam.mutants(g("inn", 1), **kw)
    first["grader_config"]["instance"]["lines"].clear()              # a caller's change must not reach the next one
    again = fam.materialize(g("inn", 1), **kw)
    assert len(calls) == 1, calls
    assert json.dumps(again, sort_keys=True) == before


# ------------------------------------------------------------------ level 4 (inn and floats)
@pytest.mark.parametrize("scene", ["inn", "floats"])
def test_level_four_has_32_lines_the_whole_store_and_deals_the_same_again(scene, items, monkeypatch):
    fam = gen.get("onestore")
    m = items[scene, 4]
    inst = m["grader_config"]["instance"]
    assert len(inst["lines"]) == inst["total"] == 32 and len(inst["supply"]) == 4 * 32
    used = [x for t in rows_of(ref(scene, 4)) for x in cut_up(scene, t)]
    assert len(used) == len(set(used)) == 4 * 32          # one of each thing, every one of them used
    monkeypatch.setattr(fam, "_dealt", fam.deal)
    assert fam.materialize(g(scene, 4), release_seed=SEED, case_id=cid(scene, 4)) == m


#: deals each set item needs on the release seed (the drawn instance's index + 1); a count, not seconds
DEALS = {("inn", 3): 9, ("inn", 4): 10, ("floats", 4): 65}
#: above this an item takes noticeably long to deal (floats level 4 took about 9 s at 65 deals); deal() stops at 5,000
MOST_DEALS = 200


def test_release_seed_deals_stay_few():
    """Dealing time depends on the seed. A new release seed or a changed draw shows here: measure the new counts,
    and pick another seed if one is over the ceiling."""
    fam = gen.get("onestore")
    seed = str(profiles.load_profile("bench45")["release_seed"])
    got = {(s, n): fam.materialize(g(s, n), release_seed=seed, case_id=cid(s, n))["meta"]["draw"] + 1
           for s, n in PACK}
    assert all(v <= MOST_DEALS for v in got.values()), got
    assert got == DEALS


def test_level_four_without_a_variant_names_the_scenes_that_have_one():
    fam = gen.get("onestore")
    for call in (fam.materialize, fam.reference, fam.mutants):
        with pytest.raises(gen.GeneratorError, match="no variant given.*box.*set variant to one of: inn, floats"):
            call({"type": "onestore", "level": 4}, release_seed=SEED, case_id="PK-H6-ONESTORE-4")


def test_the_letters_scene_has_no_level_four():
    fam = gen.get("onestore")
    for call in (fam.materialize, fam.reference, fam.mutants):
        with pytest.raises(gen.GeneratorError, match="box.*no level 4"):
            call(g("box", 4), release_seed=SEED, case_id=cid("box", 4))
