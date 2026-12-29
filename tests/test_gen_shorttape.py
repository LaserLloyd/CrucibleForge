"""SHORTTAPE ("Shortest tape"): the live "Writes working code" pack, level 2 of work/c1_implied. Determinism, the
stored proven minima (re-proved by search for a sample), witnesses, the score steps, the second checker, the
no-model players on the release-seed items, the reply limit, and that the pack stays off by default."""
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

import _shorttape_audit as audit
from crucibleforge import config, gen, grader_stamp, ladder, profiles, providers, report, runner, stopflag, toolong, verify_cases
from crucibleforge.api import ChatResult
from crucibleforge.gen import _witness, shorttape as st
from crucibleforge.graders import grade

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_shorttape_bank as tool  # noqa: E402

SET = ROOT / "cases/ladder/work/c1_implied/set-3.json"
SEED = gen.DEFAULT_RELEASE_SEED          # the items the board would run: there is no other seed with stored minima
CELLS = [(scene, level) for level in (1, 2, 3, 4) for scene in ("box", "lamp", "moth")]
PACK = [k for k in CELLS if k[1] == 4]        # the staged set: the hardest level of each machine; the bank keeps all four
#: the answers that reach the stored minima are not in the repository: tests that need them run where the folder is named
NO_WITNESSES = f"needs the pack's best answers, which are not in the repository (set {_witness.ENV})"
needs_witnesses = pytest.mark.skipif(not _witness.available(), reason=NO_WITNESSES)
needs_gcc = pytest.mark.skipif(not shutil.which("gcc"), reason="the search needs gcc")

pytestmark = [pytest.mark.live_ladder, pytest.mark.shipping_default]   # the live cases/ladder packs, bench45 as shipped


def cid(scene, level):
    return f"PK-C1-SHORTTAPE-{scene.upper()}-{level}"


def block_of(scene, level):
    return {"type": "shorttape", "variant": scene, "level": level}


def public(scene, level):
    """The item as the repository stores it."""
    return st.read_bank()["items"][gen.instance_seed("shorttape", SEED, cid(scene, level), level)]


def stored(scene, level):
    """The whole item, best answers included; skips the test where they are not at hand."""
    if not _witness.available():
        pytest.skip(NO_WITNESSES)
    return _witness.whole(st.FAMILY, gen.instance_seed("shorttape", SEED, cid(scene, level), level), public(scene, level))


def answer(tapes):
    return "\n".join(f"JOB {i}: {' '.join(t) or 'NONE'}" for i, t in enumerate(tapes, 1))


def verdict(text, m, finish="stop"):
    return grade(ChatResult(response_text=text, finish_reason=finish, served_model="m"), m)


def right(item, job, tape):
    sc = st.SCENES[item["scene"]]
    names = st.names_of(item["scene"])
    return [st.run(sc, [names.index(t) for t in tape], x, y) for x, y in sc["dom"]] == item["jobs"][job]["table"]


@pytest.fixture(scope="module")
def items():
    fam = gen.get("shorttape")
    return {(s, n): fam.materialize(block_of(s, n), release_seed=SEED, case_id=cid(s, n)) for s, n in CELLS}


# ------------------------------------------------------------------ determinism, the bank
def test_same_seed_same_items_and_no_unproven_item(items):
    fam = gen.get("shorttape")
    for s, n in CELLS:
        again = fam.materialize(block_of(s, n), release_seed=SEED, case_id=cid(s, n))
        assert json.dumps(again, sort_keys=True) == json.dumps(items[s, n], sort_keys=True)
    code = ("import json\nfrom crucibleforge import gen\nf=gen.get('shorttape')\n"
            "print(json.dumps([f.materialize({'type':'shorttape','variant':s,'level':n},release_seed=%r,"
            "case_id='PK-C1-SHORTTAPE-%%s-%%d'%%(s.upper(),n))['prompt'] for s,n in (('box',2),('lamp',3),('moth',4))]))" % SEED)
    env = {**os.environ, "PYTHONHASHSEED": "12345", "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [items[k]["prompt"] for k in (("box", 2), ("lamp", 3), ("moth", 4))]
    with pytest.raises(gen.GeneratorError, match="no proven minima"):
        fam.materialize(block_of("box", 1), release_seed=SEED + "x", case_id=cid("box", 1))


def test_a_changed_machine_refuses_the_stored_item(monkeypatch):
    sc = st.SCENES["box"]
    name, words, _, c = sc["lib"][0]
    monkeypatch.setitem(sc, "lib", [(name, words, lambda a, b, c_: (a, b, c_), c), *sc["lib"][1:]])
    st.spec_digest.cache_clear()
    try:
        with pytest.raises(gen.GeneratorError, match="no proven minima"):
            gen.get("shorttape").materialize(block_of("box", 1), release_seed=SEED, case_id=cid("box", 1))
    finally:
        st.spec_digest.cache_clear()


def test_the_bank_holds_exactly_the_packs_items_and_is_under_the_stamp(items):
    bank = st.read_bank()["items"]
    assert sorted(v["case_id"] for v in bank.values()) == sorted(cid(*k) for k in CELLS)
    for s, n in CELLS:
        it = public(s, n)
        sc = st.SCENES[s]
        texts = {text: (fam, f) for fam, text, f in (st.lib2() if sc["dom"] is st.XY else st.lib1())}
        assert [j["min"] for j in sorted(it["jobs"], key=lambda j: j["min"])] == st.LEVELS[n]["lengths"]
        assert len({j["family"] for j in it["jobs"]}) == 5 and len(it["ops"]) == sc["nops"]
        assert it["exhaustive_to"] >= max(st.LEVELS[n]["lengths"])
        for j in it["jobs"]:
            fam, f = texts[j["formula"]]
            assert fam == j["family"] and st.table(sc, f) == j["table"]
        assert "witness" not in json.dumps(items[s, n])
    assert st.BANK in grader_stamp._data_files(Path(st.__file__).read_bytes())


def test_no_prompt_shows_an_answer(items):
    for s, n in CELLS:
        assert not any(" ".join(j["witness"]) in items[s, n]["prompt"] for j in stored(s, n)["jobs"])


def test_an_edited_bank_changes_the_grader_stamp(monkeypatch):
    grader_stamp.clear()
    before = grader_stamp.stamp("shorttape")
    real = grader_stamp._read
    monkeypatch.setattr(grader_stamp, "_read", lambda p: real(p) + (b" " if p == st.BANK else b""))
    grader_stamp.clear()
    try:
        assert grader_stamp.stamp("shorttape") != before
    finally:
        grader_stamp.clear()


def bent_bank(tmp_path, monkeypatch, scene, level, bend):
    """A temp copy of the bank with one item edited by ``bend``, put in the bank's place."""
    bank = st.read_bank()
    bend(bank["items"][gen.instance_seed("shorttape", SEED, cid(scene, level), level)])
    path = tmp_path / "bank.json"
    tool.write(path, bank["items"])
    monkeypatch.setattr(st, "BANK", path)


BENDS = {"min": lambda it: it["jobs"][0].update(min=it["jobs"][0]["min"] + 1),
         "table cell": lambda it: it["jobs"][1]["table"].__setitem__(3, (it["jobs"][1]["table"][3] + 1) % 16),
         "op removed": lambda it: it["ops"].pop(),
         "job deleted": lambda it: it["jobs"].pop()}


@pytest.mark.parametrize("bend", BENDS)
def test_an_edited_bank_item_is_refused(bend, tmp_path, monkeypatch):
    bent_bank(tmp_path, monkeypatch, "box", 2, BENDS[bend])
    with pytest.raises(gen.GeneratorError, match="digest"):
        gen.get("shorttape").materialize(block_of("box", 2), release_seed=SEED, case_id=cid("box", 2))


def test_an_item_without_a_digest_is_refused(tmp_path, monkeypatch):
    bent_bank(tmp_path, monkeypatch, "box", 2, lambda it: it.pop("sha256"))
    with pytest.raises(gen.GeneratorError, match="digest"):
        gen.get("shorttape").materialize(block_of("box", 2), release_seed=SEED, case_id=cid("box", 2))


@pytest.mark.parametrize("seed, level", [(SEED + "x", 2), (SEED, 1)], ids=["another release seed", "another case"])
def test_an_item_filed_under_another_key_is_refused(seed, level, tmp_path, monkeypatch):
    """The box level 2 item, unedited (its digest holds), filed where the request for another one looks."""
    items = st.read_bank()["items"]
    it = dict(public("box", 2))
    if level != 2:          # let the spec match too, so that only the stored names can refuse it
        it["spec"] = st.spec_digest("box", st.LEVELS[level]["rung"])
        it["sha256"] = st.item_digest(it)
    items[gen.instance_seed("shorttape", seed, cid("box", level), level)] = it
    path = tmp_path / "bank.json"
    path.write_text(json.dumps({"items": items}), encoding="utf-8")
    monkeypatch.setattr(st, "BANK", path)
    with pytest.raises(gen.GeneratorError, match="was stored for"):
        gen.get("shorttape").materialize(block_of("box", level), release_seed=seed, case_id=cid("box", level))


@pytest.mark.parametrize("raw", [b'{"items": {', b"\xff\xfe", b"[]", b'{"items": []}', b'{"items": {"k": 1}}'],
                         ids=["cut off", "not utf-8", "a list", "items a list", "item a number"])
def test_a_malformed_bank_is_a_generator_error(raw, tmp_path, monkeypatch):
    path = tmp_path / "bank.json"
    path.write_bytes(raw)
    monkeypatch.setattr(st, "BANK", path)
    with pytest.raises(gen.GeneratorError, match="stored bank"):
        gen.get("shorttape").materialize(block_of("box", 2), release_seed=SEED, case_id=cid("box", 2))


def unstamped_bank(tmp_path, monkeypatch, edit=None):
    """A temp copy of the bank with no digests at all, box level 1 edited by ``edit``, put in the bank's place."""
    bank = st.read_bank(ROOT / "crucibleforge/gen/_shorttape_bank.json")["items"]
    for v in bank.values():
        del v["sha256"]
    if edit:
        edit(bank[gen.instance_seed("shorttape", SEED, cid("box", 1), 1)])
    path = tmp_path / "bank.json"
    tool.write(path, bank)
    monkeypatch.setattr(st, "BANK", path)
    return path


@needs_witnesses
def test_stamp_mode_stamps_only_what_the_same_run_proves(tmp_path, monkeypatch):
    path = unstamped_bank(tmp_path, monkeypatch)
    bare = path.read_bytes()
    assert tool.main(["--stamp"]) == 1 and path.read_bytes() == bare                  # no proof, no digest
    proved = []
    monkeypatch.setattr(tool, "prove", lambda item, search: proved.append(item["case_id"]) or [])
    assert tool.main(["--stamp", "--prove"]) == 0
    assert sorted(proved) == sorted(cid(*k) for k in CELLS)
    assert path.read_bytes() == (ROOT / "crucibleforge/gen/_shorttape_bank.json").read_bytes()
    assert tool.main(["--stamp"]) == 0                                                # nothing left to stamp


def test_stamp_mode_never_relabels_an_edited_item(tmp_path, monkeypatch):
    bent_bank(tmp_path, monkeypatch, "box", 2, BENDS["min"])
    path = tmp_path / "bank.json"
    edited = path.read_bytes()
    monkeypatch.setattr(tool, "prove", lambda item, search: [])
    for args in (["--stamp"], ["--stamp", "--prove"]):
        assert tool.main(args) == 1 and path.read_bytes() == edited, args


@needs_gcc
@needs_witnesses
def test_stamp_mode_refuses_an_edited_minimum_whose_digest_was_deleted(tmp_path, monkeypatch):
    path = unstamped_bank(tmp_path, monkeypatch, BENDS["min"])
    edited = path.read_bytes()
    only = ["--only", cid("box", 1)]
    for args in (["--stamp", *only], ["--stamp", "--prove", *only]):
        assert tool.main(args) == 1 and path.read_bytes() == edited, args
    path = unstamped_bank(tmp_path, monkeypatch)
    assert tool.main(["--stamp", "--prove", *only]) == 0
    got = {v["case_id"]: v.get("sha256") for v in st.read_bank(path)["items"].values()}
    assert got[cid("box", 1)] and sum(map(bool, got.values())) == 1                   # only the proved one


@pytest.mark.parametrize("at", [0, 15], ids=["first input", "last input"])
def test_the_grader_checks_the_first_and_the_last_input(at, items):
    """A correct tape against a table that differs in one cell only is wrong, at either end."""
    m, it = items["box", 2], stored("box", 2)
    text = answer([j["witness"] for j in it["jobs"]])
    for k in range(5):
        bent = json.loads(json.dumps(m))
        table = bent["grader_config"]["instance"]["jobs"][k]["table"]
        table[at] = (table[at] + 1) % 16
        v = verdict(text, bent)
        assert v["jobs"][k]["why"] == "wrong" and v["score"] == pytest.approx(0.8), (at, k)


#: sha256 of each set item's text as first served
TEXT_BEFORE = {"box": "84a70f2d13137b33b008137d35ab7b80a6a1b4c0819bcd25c9c9983e2fc6272f",
               "lamp": "5f18033c618aa2aafcaec6097bde4c9926b7809db91d66e6b1ce0d3e596924e2",
               "moth": "2d49f7b585939e0c862d347619f1d50dc88f5647bda23cfc6a50baeb3ae958a6"}
OWN_LIMIT = ", or your model's own output limit, if that is lower"
ROUND = (" In this task \"mod 16\" always gives a number from 0 to 15: count round from 15 back to 0, "
         "so 16 becomes 0 and -1 becomes 15.")
REPEAT = "There are no jumps or loops. The same instruction may appear as often as you like."
LAST_LINE = ("For each job, only the last line that begins with JOB, its number and a colon is read, whatever it says; "
             "do not write such a line again after your answer.")
REPEAT_LEVER = REPEAT.replace("same instruction", "same lever")
NEW_FORMAT = ("End your reply with one line per job: the word JOB, its number, a colon, then the whole tape, instruction names "
              "separated by spaces, and nothing else on the line. " + LAST_LINE + " The names here only show the form:")
OLD_FORMAT = "End your reply with one line per job, instruction names separated by spaces, like this (the names here only show the form):"
BITWISE = "In the formulas, XOR, AND and OR are bitwise on 4-bit numbers"
NO_JUMPS = "There are no jumps or repeats. When it ends"
#: every change to each set item's text since then, as (now, before)
CHANGED = {
    "box": [("A tape is a list of instructions; each position on the tape runs once, in order from first to last. " + REPEAT
             + " When it ends", "A tape is a list of instructions run once each, in order. " + NO_JUMPS),
            ("JOB 1: (5*x) mod 16\n", "JOB 1: (5*x + 0) mod 16\n"), (BITWISE + ".\n", BITWISE + ", and floor rounds down.\n")],
    "lamp": [("is a list of levers; each position in the list is pulled once, in order from first to last. " + REPEAT_LEVER + " Every lever",
              "is a list of levers pulled once each, in order. Every lever"),
             ("\n\nSCORING (each", "\n\nIn the formulas, floor rounds down.\n\nSCORING (each")],
    "moth": [("A tape is a list of instructions; each position on the tape runs once, in order from first to last. " + REPEAT
              + " When it ends", "A tape is a list of instructions run once each, in order. " + NO_JUMPS),
             (BITWISE + ".\n", BITWISE + ", and floor rounds down.\n")]}


def test_the_served_text_changed_only_in_the_listed_sentences(items):
    assert [s for s, _ in PACK] == list(TEXT_BEFORE)
    for s, n in PACK:
        text = items[s, n]["prompt"]
        for now, before in [(OWN_LIMIT, ""), (ROUND, ""), (NEW_FORMAT, OLD_FORMAT), *CHANGED[s]]:
            assert text.count(now) == 1, (s, now)
            text = text.replace(now, before)
        assert hashlib.sha256(text.encode()).hexdigest() == TEXT_BEFORE[s], s


def test_floor_is_explained_exactly_when_a_job_uses_it(items):
    for s, n in CELLS:
        used = any("floor" in j["formula"] for j in public(s, n)["jobs"])
        assert ("floor rounds down" in items[s, n]["prompt"]) is used, (s, n)


def test_every_item_allows_repeated_instructions_and_defines_mod_16(items):
    for s, n in CELLS:
        text = items[s, n]["prompt"]
        assert (REPEAT_LEVER if s == "lamp" else REPEAT) in text and ROUND in text and "once each" not in text and " + 0) mod 16" not in text, (s, n)
    for scene, sc in st.SCENES.items():          # what the sentence says is what every machine does
        for k in range(len(sc["lib"])):
            assert all(0 <= v <= 15 for a in (0, 1, 15) for b in (0, 1, 15) for c in (0, 1, 15)
                       for v in st.step(sc, k, (a, b, c))), (scene, sc["lib"][k][0])


# ------------------------------------------------------------------ reading the reply
def does(item, k, tape):
    """The job's credit for ``tape``, from the second checker (no reply reading involved)."""
    j = item["jobs"][k]
    if not tape or any(t not in item["ops"] for t in tape) or audit.outputs(item["scene"], tape) != j["table"]:
        return 0.0
    return {0: 1.0, 1: 0.6, 2: 0.4, 3: 0.25}.get(len(tape) - j["min"], 0.15)


SHAPES = ["JOB {i}: {t}", "job {i}: {t}", "Job {i} : {t}", "  JOB {i}: {t}", "> JOB {i}: {t}", "**JOB {i}:** {t}", "**JOB {i}**: {t}",
          "### JOB {i}: {t}", "- JOB {i}: {t}", "* JOB {i}: {t}", "\u2022 JOB {i}: {t}", "+ JOB {i}: {t}", "1. JOB {i}: {t}",
          "2) JOB {i}: {t}", "1. **JOB {i}:** {t}", "JOB #{i}: {t}", "**JOB #00{i}:** {t}", "JOB 0{i}: {t}",
          "JOB {i} (9 instructions): {t}", "**JOB {i} [checked]:** {t}", "JOB {i}: {t} (9 instructions)",
          "JOB {i}: {t}  [checked].", "JOB {i}: `{t}`", "`JOB {i}: {t}`", "JOB {i}: ```{t}```", "**JOB {i}:** `{t}` (checked)",
          "```\nJOB {i}: {t}\n```", "JOB {i}:\n{t}", "**JOB {i}:**\n`{t}`", "JOB {i}:\n```\n{t}\n```",
          "JOB {i}:\n```text\n{t}\n```", "JOB {i} (9 instructions):\n- {t}"]


@pytest.mark.parametrize("shape", SHAPES)
def test_a_correct_tape_is_read_in_every_shape(items, shape):
    for s, n in PACK:
        m, it = items[s, n], stored(s, n)
        for end in ("\n", "\r\n"):
            text = end.join(shape.format(i=i, t=" ".join(j["witness"])).replace("\n", end) for i, j in enumerate(it["jobs"], 1))
            assert verdict(text, m)["score"] == 1.0, (shape, s, end)


def test_the_last_line_of_a_job_counts_and_an_unreadable_one_is_unreadable(items):
    for s, n in PACK:
        m, it = items[s, n], stored(s, n)
        good = answer([j["witness"] for j in it["jobs"]])
        tape = " ".join(it["jobs"][0]["witness"])
        assert verdict("JOB 1: FROB\n" + good, m)["score"] == 1.0
        for recap, why in (("JOB 1: 9 instructions", "format"), ("JOB 1:", "missing"), (f"JOB 1: {tape} done", "format"),
                           ("JOB 01: FROB", "format")):
            v = verdict(good + "\n" + recap, m)
            assert v["jobs"][0]["why"] == why and v["score"] == pytest.approx(0.8), (s, recap)
        rest = good.splitlines()[1:]
        for head in (f"| JOB 1: {tape} |", f"For JOB 1 I use {tape}", f"JOB 1:\n\n{tape}", f"JOB 1:\n```\n```\n{tape}",
                     f"JOB 11: {tape}", f"JOB 10: {tape}"):
            assert verdict("\n".join([head, *rest]), m)["jobs"][0]["score"] == 0.0, (s, head)
        assert verdict("\n".join(["JOB 1:", *rest]), m)["jobs"][0]["why"] == "missing"     # never takes the next head


def test_the_printed_last_line_rule_is_what_the_grader_does(items):
    for s, n in PACK:
        m, it = items[s, n], stored(s, n)
        assert m["prompt"].count(LAST_LINE) == 1, s
        good = answer([j["witness"] for j in it["jobs"]])
        recap = "\n".join(f"JOB {i}: {len(j['witness'])} instructions" for i, j in enumerate(it["jobs"], 1))
        assert verdict(good, m)["score"] == 1.0 and verdict(good + "\n\nRecap:\n" + recap, m)["score"] == 0.0, s


def test_no_decoration_changes_a_score(items):
    """Random decorated replies score, job by job, exactly what their plain form scores; wrong and longer tapes
    gain nothing."""
    rng = random.Random(17)
    seen: dict = {}
    for _ in range(4000):
        s, n = rng.choice(PACK)
        m, it = items[s, n], stored(s, n)
        plain, fancy, want = [], [], []
        for i, j in enumerate(it["jobs"], 1):
            tape = list(j["witness"])
            for _ in range(rng.choice([0, 0, 1, 2])):
                at = rng.randrange(len(tape) + 1)
                tape[at:at + rng.choice([0, 0, 1])] = rng.choice([[], [rng.choice(it["ops"])]])
            tape = tape or [it["ops"][0]]
            want.append(does(it, i - 1, tape))
            plain.append(f"JOB {i}: " + " ".join(tape))
            written = " ".join(tape)
            if rng.random() < 0.3:
                written = written.lower()
            if rng.random() < 0.1:
                fancy.append(f"JOB {i}: " + " ".join(j["witness"]))          # an earlier answer: the later one counts
            if rng.random() < 0.1:
                fancy.append(rng.choice(["Checking the next one.", "| x | 0 | 1 |", f"Job {i} was harder ({it['ops'][0]})."]))
            fancy.append(rng.choice(SHAPES).format(i=i, t=written))
        a, b = verdict("\n".join(plain), m), verdict("\n".join(fancy), m)
        assert [x["score"] for x in a["jobs"]] == pytest.approx(want), (s, plain)
        assert [x["score"] for x in b["jobs"]] == pytest.approx(want), (s, fancy)
        for x in want:
            seen[x] = seen.get(x, 0) + 1
    assert min(seen.get(1.0, 0), seen.get(0.6, 0), seen.get(0.0, 0)) > 500, seen


# ------------------------------------------------------------------ keys and score steps
def test_every_stored_witness_scores_one(items):
    fam = gen.get("shorttape")
    for s, n in CELLS:
        m, it = items[s, n], stored(s, n)
        text = fam.reference(block_of(s, n), release_seed=SEED, case_id=cid(s, n))
        assert [len(line.split()) - 2 for line in text.splitlines()] == [j["min"] for j in it["jobs"]]
        v = verdict(text, m)
        assert (v["grade"], v["score"]) == ("pass", 1.0), (s, n, v)
        assert audit.score(m["prompt"], [j["min"] for j in it["jobs"]], [j["witness"] for j in it["jobs"]]) == 1.0
        assert "has a limit of 128,000 tokens" in m["prompt"] and "cut off at the limit scores 0" in m["prompt"]


def test_one_longer_scores_060_and_wrong_scores_zero(items):
    covered = 0
    for s, n in CELLS:
        m, it = items[s, n], stored(s, n)
        wit = [j["witness"] for j in it["jobs"]]
        for k, tape in enumerate(wit):
            longer = next((t for p in range(len(tape) + 1) for op in it["ops"]
                           for t in [tape[:p] + [op] + tape[p:]] if right(it, k, t)), None)
            wrong = next(t for op in it["ops"] for t in [tape[:-1] + [op]] if not right(it, k, t))
            rows = list(wit)
            rows[k] = wrong
            assert verdict(answer(rows), m)["score"] == pytest.approx(0.8), (s, n, k)
            if longer:
                covered += 1
                rows[k] = longer
                assert verdict(answer(rows), m)["score"] == pytest.approx(0.8 + 0.6 / 5), (s, n, k)
    assert covered >= 30, covered                 # of 60 jobs: enough tapes have a one-longer twin


def test_part_score_is_the_mean_of_the_jobs_and_a_cut_is_zero(items):
    m, it = items["box", 2], stored("box", 2)
    wit = [j["witness"] for j in it["jobs"]]
    v = verdict(answer(wit[:2] + [[]] * 3), m)
    assert v["score"] == pytest.approx(0.4) and v["grade"] == "fail"
    row = {"grade": v["grade"], "elements": {"results": v["results"], "rate": v["rate"]}}
    assert report._element_rate([row], weighted=True) == pytest.approx(0.4)     # "coding" is in partial_credit
    cut = verdict(answer(wit), m, finish="length")
    assert (cut["grade"], cut["score"]) == ("fail", 0.0)
    for bad in ("", "no jobs here", "JOB 1: FROB", answer([[]] * 5)):
        assert gen.get("shorttape").grade(bad, m) == 0.0
    assert verdict("JOB 1: NONE\n" + answer(wit), m)["score"] == 1.0             # the last line of a job counts


def test_mutated_tapes_agree_with_the_second_checker(items):
    rng = random.Random(11)
    seen = set()
    for s, n in CELLS:
        m, it = items[s, n], stored(s, n)
        mins = [j["min"] for j in it["jobs"]]
        for _ in range(60):
            rows = [list(j["witness"]) for j in it["jobs"]]
            for _ in range(rng.randint(1, 4)):
                t = rows[rng.randrange(5)]
                how = rng.randrange(5)
                if how == 0 and t:
                    t[rng.randrange(len(t))] = rng.choice(it["ops"])
                elif how == 1:
                    t.insert(rng.randrange(len(t) + 1), rng.choice(it["ops"]))
                elif how == 2 and t:
                    del t[rng.randrange(len(t))]
                elif how == 3:
                    t.reverse()
                else:
                    t.extend(rng.sample(it["ops"], 2))
            mine = audit.score(m["prompt"], mins, rows)
            assert verdict(answer(rows), m)["score"] == pytest.approx(mine, abs=1e-6), (s, n, rows)
            seen.add(round(mine, 3))
    assert len(seen) > 5


def test_a_tape_shorter_than_the_stored_minimum_is_graded_and_named(items):
    """A stored minimum that is too high is the bank's fault: the reply still gets its grade, and the row says so."""
    m = json.loads(json.dumps(items["box", 2]))
    it = stored("box", 2)
    true_min = m["grader_config"]["instance"]["jobs"][1]["min"]
    m["grader_config"]["instance"]["jobs"][1]["min"] = true_min + 2
    v = verdict(answer([j["witness"] for j in it["jobs"]]), m)
    assert (v["grade"], v["score"]) == ("pass", 1.0)
    note = f"job 2: below_stored_minimum (length {true_min}, stored {true_min + 2})"
    assert note in v["detail"] and all(note in e["detail"] for e in v["results"])
    assert v["jobs"][1]["why"] == "below_stored_minimum" and v["jobs"][1]["score"] == 1.0
    assert v["jobs"][0]["why"] == "ok"


@pytest.mark.parametrize("text", ["\n" * 200000, "---\n" * 50000, "JOB" + " " * 200000, "JOB 1" + " " * 200000,
                                  "JOB 1" + "* " * 100000, ">" * 200000 + " JOB", "1. " + " " * 200000, "JOB " + "1" * 200000,
                                  "JOB 1 " + "(" * 200000, "JOB 1: ADD " + "(x)" * 66000, "JOB 1:\n" * 28000, "JOB 1:\n```" + " " * 200000],
                         ids=["newlines", "rules", "spaces after JOB", "spaces after a job number", "stars", "a long prefix",
                              "numbered then spaces", "a long number", "open brackets", "many remarks", "many empty heads",
                              "a long fence line"])
@pytest.mark.serial
def test_a_long_junk_reply_grades_fast(items, text):
    for finish in ("stop", "length"):
        began = time.perf_counter()
        # the family's own entry, so nothing strips the reply before the parser sees it
        assert st.score_answer(text, items["box", 2]["grader_config"], finish)["score"] == 0.0
        assert time.perf_counter() - began < 1.0, finish


def test_marked_up_job_lines_still_count(items):
    m, it = items["box", 2], stored("box", 2)
    lines = answer([j["witness"] for j in it["jobs"]]).splitlines()
    for head in ("", "  ", "\t", "> ", "**", "### ", "- ", "* ", "`"):
        assert verdict("\n".join(head + x for x in lines), m)["score"] == 1.0, head
    for colon in ("**:", " ** :", " :", ":**"):
        assert verdict("\r\n".join(x.replace(":", colon, 1) for x in lines), m)["score"] == 1.0, colon


def test_no_element_passes_for_a_failed_job(items):
    m, it = items["box", 2], stored("box", 2)
    assert not [e for e in verdict("", m)["results"] if e["pass"]]
    part = verdict(answer([it["jobs"][0]["witness"]] + [[]] * 4), m)["results"]
    assert [e["id"] for e in part if e["pass"]] == ["job1"]


def test_an_instruction_of_the_machine_that_the_item_does_not_offer_is_refused(items):
    m, it = items["box", 2], stored("box", 2)
    unoffered = [o for o in st.names_of("box") if o not in it["ops"]]
    tape = it["jobs"][0]["witness"]
    # a tape that would be correct, so that only the refusal can cost the job
    twin = next(t for p in range(len(tape) + 1) for op in unoffered
                for t in [tape[:p] + [op] + tape[p:]] if right(it, 0, t))
    v = verdict(answer([twin] + [j["witness"] for j in it["jobs"][1:]]), m)
    assert v["jobs"][0]["why"] == "format" and v["score"] == pytest.approx(0.8)


# ------------------------------------------------------------------ the search behind the bank
@needs_gcc
def test_the_c_rules_are_the_python_rules(tmp_path):
    """The search runs the C statements, the grader the Python rules: every instruction on every state."""
    for scene, sc in st.SCENES.items():
        d = tmp_path / scene
        d.mkdir()
        (d / "ops.h").write_text(tool.ops_header(scene), encoding="utf-8")
        (d / "h.c").write_text(
            "#include <stdio.h>\n#include <stdint.h>\ntypedef struct { uint64_t a,b,c; } S;\n#include \"ops.h\"\n"
            "int main(void){ for(int op=0;op<%d;op++) for(int base=0;base<4096;base+=16){ S s={0,0,0};\n"
            " for(int i=0;i<16;i++){uint64_t v=base+i; s.a|=(v>>8)<<(60-4*i); s.b|=((v>>4)&15)<<(60-4*i); s.c|=(v&15)<<(60-4*i);}\n"
            " S r=apply(op,s); printf(\"%%016llx %%016llx %%016llx\\n\",(unsigned long long)r.a,(unsigned long long)r.b,(unsigned long long)r.c);} return 0; }\n"
            % len(sc["lib"]), encoding="utf-8")
        subprocess.run(["gcc", "-o", str(d / "h"), str(d / "h.c"), "-I", str(d)], check=True)
        got = subprocess.run([str(d / "h")], capture_output=True, text=True, check=True).stdout.split("\n")
        lines = iter(got)
        for k in range(len(sc["lib"])):
            for base in range(0, 4096, 16):
                after = [st.step(sc, k, ((v >> 8), (v >> 4) & 15, v & 15)) for v in range(base, base + 16)]
                want = " ".join("".join("%x" % s[i] for s in after) for i in range(3))
                assert next(lines) == want, (scene, sc["lib"][k][0], base)


@needs_gcc
def test_a_sample_of_the_bank_is_reproved_by_search(tmp_path):
    """Levels 1 and 2 of all three machines and one level 3 item (the set's three items: tool --prove)."""
    search = tool.Searcher(tmp_path)
    for s, n in [(s, n) for n in (1, 2) for s in ("box", "lamp", "moth")] + [("lamp", 3)]:
        assert tool.prove(stored(s, n), search) == [], (s, n)
    bent = json.loads(json.dumps(stored("box", 1)))
    bent["jobs"][0]["min"] += 1
    assert tool.prove(bent, search)


# ------------------------------------------------------------------ players without a model, on the release-seed items
def beam(it, width, depth=24):
    sc = st.SCENES[it["scene"]]
    names = st.names_of(it["scene"])
    ops = [names.index(o) for o in it["ops"]]
    w = "ABC".index(sc["out"])
    answers = []
    for j in it["jobs"]:
        t = j["table"]
        front = [(tuple(sc["start"](x, y or 0) for x, y in sc["dom"]), ())]
        seen, hit = set(), None
        for _ in range(depth):
            nxt = []
            for s, p in front:
                for k in ops:
                    v = tuple(st.step(sc, k, q) for q in s)
                    if v in seen:
                        continue
                    seen.add(v)
                    h = (sum(q[w] != u for q, u in zip(v, t)), sum(bin(q[w] ^ u).count("1") for q, u in zip(v, t)))
                    nxt.append((h, v, p + (names[k],)))
                    if h[0] == 0 and not hit:
                        hit = p + (names[k],)
            if hit or not nxt:
                break
            nxt.sort(key=lambda z: z[0])
            front = [(v, p) for _, v, p in nxt[:width]]
        answers.append(list(hit or ()))
    return answer(answers)


def test_no_model_players_stay_low_on_the_release_items(items):
    """A player without a model scores at most 0.25 in the mean over each machine's four release-seed items."""
    fam = gen.get("shorttape")
    scores: dict = {}
    for s, n in CELLS:
        m, it = items[s, n], public(s, n)
        rng = random.Random(1)
        players = {"empty": "", "refusal": "I can't help with that.", "claims": "All five tapes are the proven shortest.",
                   "echo of the prompt": m["prompt"], "one instruction": answer([[it["ops"][0]]] * 5),
                   "constant tape": answer([it["ops"][:8]] * 5),
                   "random 9": answer([rng.choices(it["ops"], k=9) for _ in range(5)]),
                   "beam 1": beam(it, 1), "beam 30": beam(it, 30)}
        for name, text in players.items():
            scores.setdefault((name, s), []).append(fam.grade(text, m))
    means = {k: sum(v) / len(v) for k, v in scores.items()}
    assert len(means) == 27 and all(len(v) == 4 for v in scores.values())
    assert max(means.values()) <= 0.25, {k: round(v, 3) for k, v in means.items() if v}


# ------------------------------------------------------------------ the pack: live (2026-12-29), reply limit
def spec():
    return json.loads(SET.read_text(encoding="utf-8"))


def test_set_file():
    s = spec()
    assert not ladder.is_staged(s) and s["level"] == 2 and s["points"] == 1.0 and s["budget"] == 128000
    assert [(c["generator"]["variant"], c["generator"]["level"]) for c in s["cases"]] == PACK
    assert [c["id"] for c in s["cases"]] == [cid(*k) for k in PACK]
    assert s["context"] == 131072


def test_reply_limit_is_what_the_runner_sends():
    prof = profiles.load_profile("bench45")
    cases = ladder.set_cases(prof, "work/c1_implied", 3, sets=ladder.discover(prof, staged=True))
    assert len(cases) == 3
    ctx = type("Ctx", (), {"ctx_len": 262144, "rung": None, "b451": None, "budget": lambda self, n: n})()
    for c in cases:
        assert runner.fixed_budget({"defaults": {}}, c) == 128000 == runner.row_budget(ctx, c, 3000)
        assert c["min_context"] == 131072 and c["category"] == "coding"
        need = runner._prompt_tokens(runner._messages_for(c)) + runner.BANK_WINDOW_SLACK + 128000
        assert need <= c["min_context"]          # so a window of just that size still sends the whole limit
    problems = verify_cases._check(dict(cases[0]))
    if not _witness.available():          # then the case's own answer cannot be checked, and verify says so
        assert len(problems) == 1 and _witness.ENV in problems[0]
        problems = []
    assert not problems


@pytest.fixture
def stub_rig(monkeypatch):
    """A rig with no model behind it. ``trained`` is the model's own window; every reply is the item's own
    key (an empty answer where the best answers are not at hand)."""
    seen = {"ctx": None, "trained": None, "sent": [], "keys": {}}

    def switch(self, model_id, ctx=None):
        if ctx and ctx > seen["trained"]:
            raise providers.ProviderError(f"'{model_id}' is trained to {seen['trained']} tokens")
        seen["ctx"] = ctx
        return 1.0

    def chat(self, model_id, messages, **kw):
        key = seen["keys"].get(messages[-1]["content"])          # None: the runner's own probe questions
        if key is not None:
            seen["sent"].append((seen["ctx"], kw.get("max_tokens")))
        return ChatResult(response_text=key or "ok", finish_reason="stop", served_model="m", completion_tokens=3,
                          total_s=0.1)

    rig = providers.Provider
    for name, fn in (("alive", lambda self: True), ("is_available", lambda self, m: True), ("switch_model", switch),
                     ("chat", chat), ("live_context", lambda self, m: seen["ctx"]), ("is_loaded", lambda self, m: True),
                     ("trained_context", lambda self, m: seen["trained"]), ("workers", lambda self, m: 1),
                     ("loaded_plan_for", lambda self, m: {"ctx_size": seen["ctx"], "parallel": 1}),
                     ("model_capabilities", lambda self, m: set())):
        monkeypatch.setattr(rig, name, fn)
    stopflag.ABORT.clear()
    runner.STOP.clear()
    providers.clear_cache()
    yield seen
    providers.clear_cache()


@pytest.mark.parametrize("trained", [131072, 65536])
def test_what_a_models_own_window_does_to_the_set(trained, stub_rig):
    prof = profiles.load_profile("bench45")
    cases = ladder.set_cases(prof, "work/c1_implied", 3, sets=ladder.discover(prof, staged=True))
    fam = gen.get("shorttape")
    for c in cases:
        stub_rig["keys"][c["prompt"]] = (fam.reference(dict(c["generator"]), release_seed=SEED, case_id=c["id"])
                                         if _witness.available() else "JOB 1: NONE")
    stub_rig["trained"] = trained
    cfg = {"defaults": {"context_length": 8192, "repeats": {}}, "judge": {"candidates": []}, "models": [],
           "providers": {"p": {"type": "studioforge", "base_url": "http://p.invalid/v1"}}}
    name = f"stub-{trained}"
    runner.run_models(cfg, [{"name": name, "model_id": name, "provider": "p", "thinking": False}], cases)
    rows = config.load_transcripts(name)
    assert len(rows) == 3
    if trained == 131072:       # the row runs, and the whole reply limit is sent
        assert [r["grade"] for r in rows] == ["pass" if _witness.available() else "fail"] * 3
        assert stub_rig["sent"] == [(131072, 128000)] * 3
    else:                       # skipped, and stamped as the model's own maximum: the board counts a failed answer
        assert stub_rig["sent"] == []
        for r in rows:
            assert r["grade"] == "skipped" and r["grade_detail"] == "needs 131072 ctx > model 65536"
            assert toolong.at_model_max(r, None)


@pytest.mark.parametrize("reply", [None, b"JOB 1: ADD", 7, ["JOB 1: ADD"]], ids=["none", "bytes", "number", "list"])
def test_a_reply_that_is_not_text_grades_as_an_empty_one(reply, items):
    m = items["box", 4]
    fam = gen.get("shorttape")
    empty = st.score_answer("", m["grader_config"])
    assert st.score_answer(reply, m["grader_config"]) == empty and empty["score"] == 0.0
    assert fam.grade(reply, m) == 0.0 and fam.elements(reply, m) == empty["results"]
    result = ChatResult(response_text=reply, finish_reason="stop", served_model="m")
    assert grade(result, m)["score"] == 0.0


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
    assert any("SHORTTAPE" in i for i in with_file[1] + with_file[2])
    prof = profiles.load_profile("bench45")
    live = ladder.discover(prof, dirs=[ROOT / "cases/ladder"])["work/c1_implied"]
    assert [(s["n"], s["level"]) for s in live if s["n"] == 3] == [(3, 2)]
    copy = tmp_path / "ladder"
    shutil.copytree(ROOT / "cases/ladder", copy)
    (copy / "work/c1_implied/set-3.json").unlink()
    monkeypatch.setattr(ladder, "LADDER_DIR", copy)
    assert _default_view() != with_file

