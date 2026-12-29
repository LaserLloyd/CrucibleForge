"""LEASTPATCH ("The smallest repair"): the live "Fixes and changes existing code" pack, level 2 of work/c3_fix.
Determinism, the stored proven minima (re-proved by search for a sample), witnesses, each grading rule, parity with the
grader the pack was piloted with, the no-model players on the release-seed items, the reply limit, and that the pack
stays off by default."""
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path

import pytest

from crucibleforge import config, gen, grader_stamp, ladder, profiles, report, runner, toolong, verify_cases
from crucibleforge.api import ChatResult
from crucibleforge.gen import _witness, leastpatch as lp
from crucibleforge.graders import grade
from test_too_long_is_zero_20261216 import _cfg, rig  # noqa: F401  (a stub provider behind the real runner)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_leastpatch_bank as tool  # noqa: E402

SET = ROOT / "cases/ladder/work/c3_fix/set-4.json"
BANK_FILE = ROOT / "crucibleforge/gen/_leastpatch_bank.json"
PARITY = ROOT / "tests/fixtures/leastpatch_parity.json"
SEED = gen.DEFAULT_RELEASE_SEED          # the items the board would run: there is no other seed with stored minima
PACK = [(scene, 5) for scene in ("parrot", "bell", "cafe")]                      # the staged set
SPARES = [(scene, 4) for scene in ("parrot", "bell", "cafe")]                    # in the bank, not in the set
CELLS = PACK + SPARES
#: how the task text differs from the draft's: (the words printed here, what the draft printed there), and nothing else
ADDED = ", or your model's own output limit, if that is lower"
CHANGED = [(ADDED, ""),
           ("Hand in your lowest-patch right tape for each job; it scores only if no smaller number of patches is possible. "
            "Stop in time,", "Keep the best right tape you have for each job, stop in time,"),
           ("The tape must be on the job's line or on the line right after it. ", "")]
#: the answers that reach the stored minima are not in the repository: tests that need them run where the folder is named
NO_WITNESSES = f"needs the pack's best answers, which are not in the repository (set {_witness.ENV})"
needs_witnesses = pytest.mark.skipif(not _witness.available(), reason=NO_WITNESSES)
needs_gcc = pytest.mark.skipif(not shutil.which("gcc"), reason="the search needs gcc")

pytestmark = [pytest.mark.live_ladder, pytest.mark.shipping_default]   # the live cases/ladder packs, bench45 as shipped


def cid(scene, level):
    return f"PK-C3-LEASTPATCH-{scene.upper()}-{level}"


def block_of(scene, level):
    return {"type": "leastpatch", "variant": scene, "level": level}


def key_of(scene, level, seed=SEED):
    return gen.instance_seed("leastpatch", seed, cid(scene, level), level)


def public(scene, level):
    """The item as the repository stores it."""
    return lp.read_bank()["items"][key_of(scene, level)]


def stored(scene, level):
    """The whole item, best answers included; skips the test where they are not at hand."""
    if not _witness.available():
        pytest.skip(NO_WITNESSES)
    return _witness.whole(lp.FAMILY, key_of(scene, level), public(scene, level))


def verdict(text, m, finish="stop"):
    return grade(ChatResult(response_text=text, finish_reason=finish, served_model="m"), m)


def tapes_of(item):
    return [list(j["witness"]) for j in item["jobs"]]


def does(item, job, tape):
    names = lp.names_of(item["scene"])
    return list(lp.play(item["scene"], [names.index(t) for t in tape])) == item["jobs"][job]["table"]


@pytest.fixture(scope="module")
def items():
    fam = gen.get("leastpatch")
    return {(s, n): fam.materialize(block_of(s, n), release_seed=SEED, case_id=cid(s, n)) for s, n in CELLS}


# ------------------------------------------------------------------ determinism, the bank
def test_same_seed_same_items_and_no_unproven_item(items):
    fam = gen.get("leastpatch")
    for s, n in CELLS:
        again = fam.materialize(block_of(s, n), release_seed=SEED, case_id=cid(s, n))
        assert json.dumps(again, sort_keys=True) == json.dumps(items[s, n], sort_keys=True)
    code = ("import json\nfrom crucibleforge import gen\nf=gen.get('leastpatch')\n"
            "print(json.dumps([f.materialize({'type':'leastpatch','variant':s,'level':n},release_seed=%r,"
            "case_id='PK-C3-LEASTPATCH-%%s-%%d'%%(s.upper(),n))['prompt'] for s,n in (('parrot',5),('bell',5),('cafe',4))]))" % SEED)
    env = {**os.environ, "PYTHONHASHSEED": "12345", "PYTHONPATH": str(ROOT)}
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [items[k]["prompt"] for k in (("parrot", 5), ("bell", 5), ("cafe", 4))]
    with pytest.raises(gen.GeneratorError, match="no proven minima"):
        fam.materialize(block_of("parrot", 5), release_seed=SEED + "x", case_id=cid("parrot", 5))


def test_a_changed_machine_refuses_the_stored_item(monkeypatch):
    sc = lp.SCENES["parrot"]
    name, words, _ = sc["lib"][0]
    monkeypatch.setitem(sc, "lib", [(name, words, lambda a, b, c: (a, b, c)), *sc["lib"][1:]])
    lp.tables.cache_clear()
    lp.spec_digest.cache_clear()
    try:
        with pytest.raises(gen.GeneratorError, match="no proven minima"):
            gen.get("leastpatch").materialize(block_of("parrot", 5), release_seed=SEED, case_id=cid("parrot", 5))
    finally:
        lp.tables.cache_clear()
        lp.spec_digest.cache_clear()


def test_the_bank_holds_exactly_the_packs_items_and_is_under_the_stamp(items):
    bank = lp.read_bank()["items"]
    assert sorted(v["case_id"] for v in bank.values()) == sorted(cid(*k) for k in CELLS)
    texts = {text: (fam, table) for fam, text, table in lp.FORM}
    for s, n in CELLS:
        it = public(s, n)
        assert it["sha256"] == lp.item_digest(it) and len(it["ops"]) == lp.SCENES[s]["nops"]
        assert [j["min"] for j in it["jobs"]] == [n] * 4
        assert len({j["formula"] for j in it["jobs"]}) == 4
        for j in it["jobs"]:
            fam, table = texts[j["formula"]]
            assert fam == j["family"] and list(table) == j["table"] != j["now"]
            assert lp.LEVELS[n]["given_min"] <= len(j["tape"]) <= lp.LEVELS[n]["given_max"]
        shown = json.dumps(items[s, n])
        assert "witness" not in shown and "scratch" not in shown
    assert lp.BANK in grader_stamp._data_files(Path(lp.__file__).read_bytes())


def test_no_prompt_shows_an_answer(items):
    for s, n in CELLS:
        assert not any(" ".join(j["witness"]) in items[s, n]["prompt"] for j in stored(s, n)["jobs"])


def test_an_edited_bank_changes_the_grader_stamp(monkeypatch):
    grader_stamp.clear()
    before = grader_stamp.stamp("leastpatch")
    real = grader_stamp._read
    monkeypatch.setattr(grader_stamp, "_read", lambda p: real(p) + (b" " if p == lp.BANK else b""))
    grader_stamp.clear()
    try:
        assert grader_stamp.stamp("leastpatch") != before
    finally:
        grader_stamp.clear()


def bent_bank(tmp_path, monkeypatch, scene, level, bend):
    """A temp copy of the bank with one item edited by ``bend``, put in the bank's place."""
    bank = lp.read_bank()
    bend(bank["items"][key_of(scene, level)])
    path = tmp_path / "bank.json"
    tool.write(path, bank["items"])
    monkeypatch.setattr(lp, "BANK", path)
    return path


def bump_min(it):
    it["jobs"][0]["min"] += 1


BENDS = {"min": bump_min,
         "table cell": lambda it: it["jobs"][1]["table"].__setitem__(3, (it["jobs"][1]["table"][3] + 1) % 16),
         "given tape": lambda it: it["jobs"][2]["tape"].pop(),
         "op removed": lambda it: it["ops"].pop(),
         "job deleted": lambda it: it["jobs"].pop()}


@pytest.mark.parametrize("bend", BENDS)
def test_an_edited_bank_item_is_refused(bend, tmp_path, monkeypatch):
    bent_bank(tmp_path, monkeypatch, "bell", 5, BENDS[bend])
    with pytest.raises(gen.GeneratorError, match="digest"):
        gen.get("leastpatch").materialize(block_of("bell", 5), release_seed=SEED, case_id=cid("bell", 5))


def test_an_item_without_a_digest_is_refused(tmp_path, monkeypatch):
    bent_bank(tmp_path, monkeypatch, "bell", 5, lambda it: it.pop("sha256"))
    with pytest.raises(gen.GeneratorError, match="digest"):
        gen.get("leastpatch").materialize(block_of("bell", 5), release_seed=SEED, case_id=cid("bell", 5))


@pytest.mark.parametrize("seed, level", [(SEED + "x", 5), (SEED, 4)], ids=["another release seed", "another case"])
def test_an_item_filed_under_another_key_is_refused(seed, level, tmp_path, monkeypatch):
    """The bell 5-patch item, unedited (its digest holds), filed where the request for another one looks."""
    items = lp.read_bank()["items"]
    it = dict(public("bell", 5))
    if level != 5:          # let the spec match too, so that only the stored names can refuse it
        it["spec"] = lp.spec_digest("bell", level)
        it["sha256"] = lp.item_digest(it)
    items[key_of("bell", level, seed)] = it
    path = tmp_path / "bank.json"
    path.write_text(json.dumps({"items": items}), encoding="utf-8")
    monkeypatch.setattr(lp, "BANK", path)
    with pytest.raises(gen.GeneratorError, match="was stored for"):
        gen.get("leastpatch").materialize(block_of("bell", level), release_seed=seed, case_id=cid("bell", level))


@pytest.mark.parametrize("raw", [b'{"items": {', b"\xff\xfe", b"[]", b'{"items": []}', b'{"items": {"k": 1}}'],
                         ids=["cut off", "not utf-8", "a list", "items a list", "item a number"])
def test_a_malformed_bank_is_a_generator_error(raw, tmp_path, monkeypatch):
    path = tmp_path / "bank.json"
    path.write_bytes(raw)
    monkeypatch.setattr(lp, "BANK", path)
    with pytest.raises(gen.GeneratorError, match="stored bank"):
        gen.get("leastpatch").materialize(block_of("bell", 5), release_seed=SEED, case_id=cid("bell", 5))


def unstamped_bank(tmp_path, monkeypatch, edit=None):
    """A temp copy of the bank with no digests at all, put in the bank's place; ``edit`` changes parrot 4 as a whole,
    best answers included (those in memory only: the private file is never written)."""
    bank = lp.read_bank(BANK_FILE)["items"]
    for v in bank.values():
        del v["sha256"]
    if edit:
        key, answers = key_of("parrot", 4), _witness.read(lp.FAMILY)
        whole = _witness.whole(lp.FAMILY, key, bank[key])
        edit(whole)
        bank[key], answers[key] = tool.split(whole)
        monkeypatch.setattr(_witness, "read", lambda family: answers)
    path = tmp_path / "bank.json"
    tool.write(path, bank)
    monkeypatch.setattr(lp, "BANK", path)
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
    assert path.read_bytes() == BANK_FILE.read_bytes()
    assert tool.main(["--stamp"]) == 0                                                # nothing left to stamp


def test_stamp_mode_never_relabels_an_edited_item(tmp_path, monkeypatch):
    path = bent_bank(tmp_path, monkeypatch, "bell", 5, bump_min)
    edited = path.read_bytes()
    monkeypatch.setattr(tool, "prove", lambda item, search: [])
    for args in (["--stamp"], ["--stamp", "--prove"]):
        assert tool.main(args) == 1 and path.read_bytes() == edited, args


@needs_gcc
@needs_witnesses
def test_stamp_mode_refuses_an_edited_minimum_whose_digest_was_deleted(tmp_path, monkeypatch):
    path = unstamped_bank(tmp_path, monkeypatch, bump_min)
    edited = path.read_bytes()
    only = ["--only", cid("parrot", 4)]
    for args in (["--stamp", *only], ["--stamp", "--prove", *only]):
        assert tool.main(args) == 1 and path.read_bytes() == edited, args
    path = unstamped_bank(tmp_path, monkeypatch)
    assert tool.main(["--stamp", "--prove", *only]) == 0
    got = {v["case_id"]: v.get("sha256") for v in lp.read_bank(path)["items"].values()}
    assert got[cid("parrot", 4)] and sum(map(bool, got.values())) == 1                # only the proved one


def other_formula(it):
    """A formula of the bank that none of the item's jobs prints."""
    used = {j["formula"] for j in it["jobs"]}
    return next(text for _, text, _ in lp.FORM if text not in used)


def one_job(it):
    del it["jobs"][1:]


def longer_witness(it):
    it["jobs"][0]["witness"] = list(it["jobs"][0]["scratch"])       # right, but more patches than the stored minimum


#: every way of editing a stored item that a fresh proof must find, one field (or one list) at a time
TAMPERINGS = {
    "formula text": lambda it: it["jobs"][0].update(formula=other_formula(it)),
    "formula family": lambda it: it["jobs"][0].update(family="quotient" if it["jobs"][0]["family"] != "quotient" else "cap"),
    "old text": lambda it: it["jobs"][1].update(old=other_formula(it)),
    "given tape": lambda it: it["jobs"][2]["tape"].pop(),
    "wanted table": lambda it: it["jobs"][1]["table"].__setitem__(3, (it["jobs"][1]["table"][3] + 1) % 16),
    "present table": lambda it: it["jobs"][3]["now"].__setitem__(0, (it["jobs"][3]["now"][0] + 1) % 16),
    "wrong witness": lambda it: it["jobs"][3]["witness"].pop(),
    "witness too long": longer_witness,
    "minimum": bump_min,
    "one job": one_job,
    "no jobs": lambda it: it["jobs"].clear(),
    "a job twice": lambda it: it["jobs"].__setitem__(1, json.loads(json.dumps(it["jobs"][0]))),
    "an instruction dropped": lambda it: it["ops"].pop(),
    "rung": lambda it: it.update(rung="five"),
    "scene": lambda it: it.update(scene="bell"),
    "a field missing": lambda it: it["jobs"][0].pop("old"),
}


@needs_gcc
@needs_witnesses
@pytest.mark.parametrize("name", TAMPERINGS)
def test_a_tampered_item_is_never_proven_or_stamped(name, tmp_path, monkeypatch):
    path = unstamped_bank(tmp_path, monkeypatch, TAMPERINGS[name])
    edited = path.read_bytes()
    assert tool.main(["--stamp", "--prove", "--only", cid("parrot", 4)]) == 1
    assert path.read_bytes() == edited


@pytest.mark.parametrize("mode", [["--prove"], ["--check"], ["--stamp"], []], ids=["prove", "check", "stamp", "deal"])
def test_an_unknown_case_id_is_an_error(mode, tmp_path, monkeypatch, capsys):
    path = unstamped_bank(tmp_path, monkeypatch)
    before = path.read_bytes()
    for ids in (["TYPO"], [cid("parrot", 4), "TYPO"]):
        assert tool.main([*mode, "--only", *ids]) != 0, ids
        assert "TYPO" in capsys.readouterr().out and path.read_bytes() == before


@needs_gcc
@needs_witnesses
def test_a_spare_is_provable_by_id(capsys):
    assert tool.main(["--prove", "--only", cid("bell", 4)]) == 0
    assert capsys.readouterr().out.split() == [cid("bell", 4), "proven"]


@needs_witnesses
def test_a_spare_is_dealt_again_by_id(monkeypatch, capsys):
    asked = []

    def dealt(case, release_seed, search, log=None):
        asked.append((case["id"], case["generator"]))
        return key_of("cafe", 4), stored("cafe", 4)

    monkeypatch.setattr(tool, "item", dealt)
    assert tool.main(["--check", "--only", cid("cafe", 4)]) == 0
    assert asked == [(cid("cafe", 4), block_of("cafe", 4))]
    assert f"{cid('cafe', 4)} same" in capsys.readouterr().out


@needs_gcc
def test_the_spares_are_reproved_by_search(tmp_path):
    """Exhaustive search on the three 4-patch spares (the three 5-patch set items take minutes: tool --prove).
    A minimum claimed one too high is found out."""
    search = tool.Searcher(tmp_path)
    for s, n in SPARES:
        assert tool.prove(stored(s, n), search) == [], (s, n)
    bent = json.loads(json.dumps(stored("parrot", 4)))
    bent["jobs"][0]["min"] = 5
    assert any("searched 4" in p for p in tool.prove(bent, search))


# ------------------------------------------------------------------ grading rule: the new job, on all 16 inputs
@pytest.mark.parametrize("at", [0, 15], ids=["first input", "last input"])
def test_the_grader_checks_the_first_and_the_last_input(at, items):
    """A correct tape against a table that differs in one cell only is wrong, at either end."""
    m, it = items["bell", 5], stored("bell", 5)
    text = lp.answer_text(tapes_of(it))
    for k in range(4):
        bent = json.loads(json.dumps(m))
        table = bent["grader_config"]["instance"]["jobs"][k]["table"]
        table[at] = (table[at] + 1) % 16
        v = verdict(text, bent)
        assert v["jobs"][k]["why"] == "wrong" and v["score"] == pytest.approx(0.75), (at, k)


# ------------------------------------------------------------------ grading rule: patches are the true edit distance
@lru_cache(maxsize=None)
def by_definition(p, q):
    """The edit distance from its definition: replace, insert or remove, one each."""
    if not p or not q:
        return len(p) + len(q)
    return min(by_definition(p[1:], q[1:]) + (p[0] != q[0]), by_definition(p[1:], q) + 1, by_definition(p, q[1:]) + 1)


def test_the_patch_count_is_the_edit_distance():
    rng = random.Random(3)
    for _ in range(3000):
        p, q = (tuple(rng.choices("abc", k=rng.randint(0, 7))) for _ in range(2))
        assert lp.patches(list(p), list(q)) == by_definition(p, q), (p, q)
    assert lp.patches(list("abcde"), list("bcdea")) == 2          # a moved instruction: remove it, insert it
    assert lp.patches(list("abcde"), list("abXcde")) == 1         # one inserted, the rest shifted


# ------------------------------------------------------------------ grading rule: the minimum only
@needs_witnesses
def test_every_stored_witness_scores_one(items):
    fam = gen.get("leastpatch")
    for s, n in CELLS:
        m = items[s, n]
        v = verdict(fam.reference(block_of(s, n), release_seed=SEED, case_id=cid(s, n)), m)
        assert (v["grade"], v["score"]) == ("pass", 1.0), (s, n, v)
        assert [j["patches"] for j in v["jobs"]] == [n] * 4
        assert "has a limit of 128,000 tokens" + ADDED in m["prompt"] and "a cut reply scores 0" in m["prompt"]


def test_a_right_tape_with_more_patches_scores_zero(items):
    for s, n in CELLS:
        m, it = items[s, n], stored(s, n)
        for k, job in enumerate(it["jobs"]):
            rows = tapes_of(it)
            rows[k] = job["scratch"]                # the shortest new program: right, and further from the given tape
            assert does(it, k, rows[k]) and lp.patches(job["tape"], rows[k]) > n
            v = verdict(lp.answer_text(rows), m)
            assert v["jobs"][k]["why"] == "more_patches" and v["score"] == pytest.approx(0.75), (s, n, k)
            assert [e["pass"] for e in v["results"]] == [i != k for i in range(4)]


def test_one_patch_over_the_minimum_scores_zero(items):
    covered = 0
    for s, n in CELLS:
        m, it = items[s, n], stored(s, n)
        for k, job in enumerate(it["jobs"]):
            w = job["witness"]
            longer = next((t for p in range(len(w) + 1) for op in it["ops"] for t in [w[:p] + [op] + w[p:]]
                           if does(it, k, t) and lp.patches(job["tape"], t) == n + 1), None)
            if longer:
                covered += 1
                rows = tapes_of(it)
                rows[k] = longer
                assert verdict(lp.answer_text(rows), m)["score"] == pytest.approx(0.75), (s, n, k)
    assert covered >= 6, covered                  # of 24 jobs: enough right tapes have a one-patch-more twin


def test_a_tape_below_the_stored_minimum_is_graded_and_named(items):
    """A stored minimum that is too high is the bank's fault: the reply still gets its grade, and the row says so."""
    m = json.loads(json.dumps(items["cafe", 5]))
    m["grader_config"]["instance"]["jobs"][1]["min"] = 7
    v = verdict(lp.answer_text(tapes_of(stored("cafe", 5))), m)
    assert (v["grade"], v["score"]) == ("pass", 1.0)
    note = "job 2: below_stored_minimum (patches 5, stored 7)"
    assert note in v["detail"] and all(note in e["detail"] for e in v["results"])


# ------------------------------------------------------------------ grading rules: cut, unreadable, missing
def test_part_score_is_the_mean_of_the_jobs_and_a_cut_is_zero(items):
    m, it = items["cafe", 5], stored("cafe", 5)
    wit = tapes_of(it)
    v = verdict(lp.answer_text(wit[:2]), m)
    assert v["score"] == pytest.approx(0.5) and v["grade"] == "fail"
    assert [j["why"] for j in v["jobs"]] == ["ok", "ok", "missing", "missing"]
    row = {"grade": v["grade"], "elements": {"results": v["results"], "rate": v["rate"]}}
    assert report._element_rate([row], weighted=True) == pytest.approx(0.5)     # "coding" is in partial_credit
    cut = verdict(lp.answer_text(wit), m, finish="length")
    assert (cut["grade"], cut["score"]) == ("fail", 0.0) and not any(e["pass"] for e in cut["results"])


def test_unreadable_lines_score_zero(items):
    m, it = items["parrot", 5], stored("parrot", 5)
    wit = tapes_of(it)
    good = lp.answer_text(wit).splitlines()
    unoffered = next(o for o in lp.names_of("parrot") if o not in it["ops"])
    for tail in (" FROB", f" {unoffered}", " this one took a while", " instead", " \u0438\u043b\u0438"):
        v = verdict("\n".join([good[0] + tail, *good[1:]]), m)
        assert v["jobs"][0]["why"] == "format" and v["score"] == pytest.approx(0.75), tail
    for bad in ("", "   ", "no jobs here", "JOB 1:", "JOB 1: FROB", "\x00\udcff", "JOB 9: " + it["ops"][0]):
        v = verdict(bad, m)
        assert v["score"] == 0.0 and not any(e["pass"] for e in v["results"]), repr(bad)
    # the last line of a job counts
    assert verdict("JOB 1: FROB\n" + "\n".join(good), m)["score"] == 1.0
    assert verdict("\n".join(good) + "\nJOB 1: FROB", m)["score"] == pytest.approx(0.75)


def test_decorated_answer_lines_still_count(items):
    m, it = items["parrot", 5], stored("parrot", 5)
    wit = tapes_of(it)
    shapes = ["JOB {i}: {t}", "  JOB {i}: {t}", "> JOB {i}: {t}", "**JOB {i}:** {t}", "**JOB {i}**: {t}", "**JOB** {i}: {t}",
              "JOB **{i}**: {t}", "`JOB {i}`: {t}", "`JOB {i}: {t}`", "__JOB {i}__: {t}", "### JOB {i}: {t}", "- JOB {i}: {t}",
              "* JOB {i} : {t}", "Job {i}: {t}", "job {i}: {t}", "JOB {i}: <{t}>", "JOB {i}: `{t}`", "JOB {i}: **{t}**"]
    for shape in shapes:
        text = "\r\n".join(shape.format(i=i, t=" ".join(t)) for i, t in enumerate(wit, 1))
        assert verdict(text, m)["score"] == 1.0, shape
    lower = "\n".join(f"job {i}: {' '.join(t).lower()}" for i, t in enumerate(wit, 1))
    assert verdict(lower, m)["score"] == 1.0
    assert verdict("\n".join(f"JOB {i}1: {' '.join(t)}" for i, t in enumerate(wit, 1)), m)["score"] == 0.0


#: further shapes a reply may give an answer line; {i} job, {t} the tape
MORE_SHAPES = ["1. JOB {i}: {t}", "2) JOB {i}: {t}", "- JOB {i}: {t}", "\u2022 JOB {i}: {t}", "+ JOB {i}: {t}", "1. **JOB {i}:** {t}",
               "JOB #{i}: {t}", "**JOB #{i}**: {t}", "JOB {i} (5 patches): {t}", "**JOB {i} [checked, 5 patches]:** {t}",
               "JOB {i}: {t} (5 patches)", "JOB {i}: {t}  [5 patches].", "**JOB {i}:** `{t}` (5 patches, checked)",
               "JOB {i}:\n{t}", "**JOB {i}:**\n`{t}`", "### JOB {i}:\n{t} (5 patches)", "JOB {i} (5 patches):\n- {t}"]


@pytest.mark.parametrize("shape", MORE_SHAPES)
def test_more_answer_shapes_are_read(items, shape):
    m, it = items["parrot", 5], stored("parrot", 5)
    wit = tapes_of(it)
    for end in ("\n", "\r\n"):
        text = end.join(shape.format(i=i, t=" ".join(t)).replace("\n", end) for i, t in enumerate(wit, 1))
        assert verdict(text, m)["score"] == 1.0, (shape, end)


def test_what_stays_unreadable(items):
    m, it = items["parrot", 5], stored("parrot", 5)
    good = lp.answer_text(tapes_of(it)).splitlines()
    tape = " ".join(it["jobs"][0]["witness"])
    name = lp.names_of("parrot")[0]
    for bad in (f"| JOB 1 | {tape} |", f"For JOB 1 I use {tape}", f"JOB 1:\n| {tape} |", f"JOB 1:\n\n{tape}",
                f"JOB 1:\nThe tape is {tape}", "JOB 1:", f"JOB 1: {tape} five patches", f"JOB 1: {tape} (then {name})",
                f"JOB 1: {tape} ({name})", f"JOB 11: {tape}", f"JOB 1: {tape} (a (b) c)"):
        v = verdict("\n".join([bad, *good[1:]]), m)
        assert v["jobs"][0]["score"] == 0.0 and v["score"] == pytest.approx(0.75), bad
    # the line after an empty head is never another job's head
    v = verdict("\n".join(["JOB 1:", *good[1:]]), m)
    assert v["jobs"][0]["why"] == "missing" and v["score"] == pytest.approx(0.75)
    # a job that appears twice: the last head counts, also when its tape is on the next line or missing
    assert verdict("JOB 1: FROB\n" + "\n".join(good), m)["score"] == 1.0
    assert verdict("\n".join(good) + f"\nJOB 1:\n{name}", m)["score"] == pytest.approx(0.75)
    assert verdict("\n".join(good) + "\nJOB 1:", m)["score"] == pytest.approx(0.75)
    # a tape wrapped in brackets is a tape, not a remark
    assert verdict("\n".join([f"JOB 1: [{tape}]", *good[1:]]), m)["score"] == 1.0
    assert verdict("\n".join([f"JOB 1: ({tape}) (5 patches)", *good[1:]]), m)["score"] == 1.0


def test_no_decoration_lifts_a_tape_that_does_not_earn_it(items):
    """Random decorated replies: a job scores exactly when the tape written for it does the job with the minimum."""
    rng = random.Random(17)
    shapes = MORE_SHAPES + ["JOB {i}: {t}", "**JOB {i}:** {t}", "> JOB {i}: <{t}>", "JOB {i}: [{t}]"]
    seen = {"right": 0, "wrong": 0, "more": 0}
    for _ in range(4000):
        s, n = rng.choice(CELLS)
        m, it = items[s, n], stored(s, n)
        nm = lp.names_of(s)
        lines, earns, kinds = [], [], []
        for i, j in enumerate(it["jobs"], 1):
            tape = list(rng.choice([j["witness"], j["witness"], j["scratch"], j["tape"]]))
            for _ in range(rng.choice([0, 0, 1, 2])):
                at = rng.randrange(len(tape) + 1)
                tape[at:at + rng.choice([0, 1])] = rng.choice([[], [rng.choice(it["ops"])], [rng.choice(it["ops"])] * 2])
            tape = tape or [it["ops"][0]]
            written, meant = " ".join(tape), list(tape)
            if rng.random() < 0.15:                      # an instruction in a trailing bracket is part of the tape
                extra = rng.choice(it["ops"])
                written += f" ({extra})"
                meant.append(extra)
            right = does(it, i - 1, meant)
            over = right and lp.patches(j["tape"], meant) > n
            earns.append(right and not over)
            kinds.append("more" if over else "right" if right else "wrong")
            if rng.random() < 0.1:
                lines.append(f"JOB {i}: {' '.join(j['witness'])}")      # an earlier answer: the later one counts
            if rng.random() < 0.1:
                lines.append(rng.choice(["Checking the next one.", "| x | 0 | 1 |", f"Job {i} was harder ({nm[0]})."]))
            lines.append(rng.choice(shapes).format(i=i, t=written))
        v = verdict("\n".join(lines), m)
        for k, job in enumerate(v["jobs"]):
            assert (job["score"] > 0) == earns[k], (s, n, k, lines, job)
            seen[kinds[k]] += 1
    assert min(seen.values()) > 500, seen


@pytest.mark.parametrize("answer", [None, b"JOB 1: COPY", 7, ["JOB 1"]], ids=["none", "bytes", "number", "list"])
def test_a_reply_that_is_not_text_is_an_empty_reply(items, answer):
    m = items["parrot", 5]
    v = lp.score_answer(answer, m["grader_config"])
    assert v["score"] == 0.0 and [j["why"] for j in v["jobs"]] == ["missing"] * 4
    assert lp.grade(answer, m) == 0.0


def test_leading_zeros_in_a_job_number_are_read(items):
    m, it = items["parrot", 5], stored("parrot", 5)
    wit = [" ".join(t) for t in tapes_of(it)]
    assert verdict("\n".join(f"JOB 0{i}: {t}" for i, t in enumerate(wit, 1)), m)["score"] == 1.0
    assert verdict("\n".join(f"**JOB #00{i}:** {t}" for i, t in enumerate(wit, 1)), m)["score"] == 1.0
    assert verdict("\n".join(f"JOB {i}0: {t}" for i, t in enumerate(wit, 1)), m)["score"] == 0.0
    # still the same job: the last head counts
    assert verdict("\n".join(f"JOB {i}: {t}" for i, t in enumerate(wit, 1)) + "\nJOB 01: FROB", m)["score"] == pytest.approx(0.75)


def test_three_trailing_remarks_are_dropped_and_no_more(items):
    m, it = items["parrot", 5], stored("parrot", 5)
    good = lp.answer_text(tapes_of(it)).splitlines()
    for count, score in ((3, 1.0), (4, 0.75)):
        assert verdict("\n".join([good[0] + " (checked)" * count, *good[1:]]), m)["score"] == pytest.approx(score), count


@pytest.mark.parametrize("shape", ["| JOB 1: {t} |", "|JOB 1: {t}", "> | **JOB 1:** {t} |"])
def test_a_table_row_is_not_an_answer_line(items, shape):
    m, it = items["parrot", 5], stored("parrot", 5)
    good = lp.answer_text(tapes_of(it)).splitlines()
    v = verdict("\n".join([shape.format(t=" ".join(it["jobs"][0]["witness"])), *good[1:]]), m)
    assert v["jobs"][0]["why"] == "missing" and v["score"] == pytest.approx(0.75)


JUNK = {"newlines": "\n" * 200000, "rules": "---\n" * 50000, "spaces after JOB": "JOB" + " " * 200000,
        "stars after a number": "JOB 1" + "* " * 100000, "one long tape": "JOB 1: " + "COPY " * 40000,
        "many job lines": "JOB 1: COPY\n" * 16700, "a long prefix": ">" * 200000 + " JOB", "letters": "a" * 200000,
        "numbered then spaces": "1. " + " " * 200000, "a long number": "JOB " + "1" * 200000,
        "open brackets": "JOB 1 " + "(" * 200000, "many remarks": "JOB 1: COPY " + "(x)" * 66000,
        "many empty heads": "JOB 1:\n" * 28000}


@pytest.mark.parametrize("name", JUNK)
@pytest.mark.serial
def test_a_200000_character_reply_grades_fast(items, name):
    for finish in ("stop", "length"):
        began = time.perf_counter()
        # the family's own entry, so nothing strips the reply before the parser sees it
        assert lp.score_answer(JUNK[name], items["parrot", 5]["grader_config"], finish)["score"] == 0.0
        assert time.perf_counter() - began < 2.0, finish


# ------------------------------------------------------------------ parity with the grader the pack was piloted with
LETTER = {"ok": "o", "more_patches": "m", "wrong": "w", "format": "f", "missing": "x"}


def submissions(task, rng, n=300):
    """Random and near-correct replies to one piloted task: each is (text, cut)."""
    ops, jobs = task["ops"], task["jobs"]
    for _ in range(n):
        lines = []
        for i, j in enumerate(jobs, 1):
            tape = list(rng.choice([j["witness"], j["witness"], j["witness"], j["scratch"], j["tape"]]))
            for _ in range(rng.choice([0, 0, 0, 1, 1, 2, 3])):
                how, at = rng.randrange(5), rng.randrange(len(tape) + 1)
                if how == 0:
                    tape.insert(at, rng.choice(ops))
                elif how == 1:
                    tape[at:at + 1] = [rng.choice(ops)]
                elif how == 2:
                    del tape[at:at + 1]
                elif how == 3:
                    tape[at:at] = [rng.choice(ops)] * 2
                else:
                    tape = [rng.choice(ops) for _ in range(rng.randint(0, 18))]
            if rng.random() < 0.04:
                tape.append(rng.choice(["FROB", "PATCHES", "NONE", "and"]))
            if rng.random() < 0.05:
                continue
            head = rng.choice([f"JOB {i}:", f"job {i}:", f"**JOB {i}:**", f"### JOB {i} :", f"> JOB {i}:"])
            line = f"{head} {rng.choice([' ', ', ']).join(tape)}"
            if rng.random() < 0.05:
                lines.append(f"JOB {i}: {rng.choice(ops)}")             # an earlier line: the later one counts
            lines.append(line)
        yield "Working.\n" + "\n".join(lines), rng.random() < 0.02


def test_same_task_text_and_same_scores_as_the_piloted_grader():
    """The expected values were computed once by the pack's own draft grader and prompt, on its own piloted tasks."""
    data = json.loads(PARITY.read_text(encoding="utf-8"))
    # the fixture keeps answers, so none of its tasks may be one the bank serves
    served = {json.dumps([j["tape"], j["table"]]) for v in lp.read_bank()["items"].values() for j in v["jobs"]}
    assert not any(json.dumps([j["tape"], j["table"]]) in served for t in data["tasks"] for j in t["jobs"])
    assert len(data["tasks"]) == 12
    seen, count = set(), 0
    for task, want in zip(data["tasks"], data["expected"]):
        text = lp.prompt(task)
        assert "128,000 tokens" + ADDED in text
        for printed, draft in CHANGED:
            assert text.count(printed) == 1, printed
            text = text.replace(printed, draft)
        assert hashlib.sha256(text.encode()).hexdigest() == task["prompt_sha256"], task["id"]
        got = []
        for text, cut in submissions(task, random.Random(task["id"])):
            score, rows = lp.grade_instance(task, text, cut)
            letters = "c" * 4 if cut else "".join(LETTER[r["why"]] for r in rows)
            assert score == (0 if cut else letters.count("o") / 4)
            got.append(letters)
            count += 1
        assert " ".join(got) == want, task["id"]
        seen.update("".join(got))
    assert count == 3600 and seen == set("omwfxc")


# ------------------------------------------------------------------ players without a model, on the release-seed items
def test_no_model_players_stay_low_on_the_release_items(items):
    fam = gen.get("leastpatch")
    scores: dict = {}
    for s, n in CELLS:
        m, it = items[s, n], stored(s, n) if _witness.available() else public(s, n)
        nm = lp.names_of(s)
        ops = [nm.index(o) for o in it["ops"]]
        rng = random.Random(1)

        def beam(width):
            found = []
            for j in it["jobs"]:
                tape = [nm.index(o) for o in j["tape"]]
                hit = next((t for c in (False, True) if (t := lp.beam(s, ops, tape, tuple(j["table"]), width, 7, c))), [])
                found.append([nm[k] for k in hit])
            return lp.answer_text(found)

        players = {"empty": "", "echo of the prompt": m["prompt"], "given tapes": lp.answer_text([j["tape"] for j in it["jobs"]]),
                   "random": lp.answer_text([rng.choices(it["ops"], k=12) for _ in range(4)]),
                   "beam 1": beam(1), "beam 30": beam(30)}
        if _witness.available():
            players["from nothing"] = lp.answer_text([j["scratch"] for j in it["jobs"]])
        for name, text in players.items():
            scores.setdefault((name, n), []).append(fam.grade(text, m))
    means = {k: sum(v) / len(v) for k, v in scores.items()}
    assert len(means) == (14 if _witness.available() else 12) and all(len(v) == 3 for v in scores.values())
    assert max(means.values()) <= 0.25, {k: round(v, 3) for k, v in means.items() if v}


# ------------------------------------------------------------------ the pack: live (2026-12-29), reply limit
def spec():
    return json.loads(SET.read_text(encoding="utf-8"))


def test_set_file():
    s = spec()
    assert not ladder.is_staged(s) and s["level"] == 2 and s["points"] == 1.0 and s["budget"] == 128000 and s["repeats"] == 1
    assert [(c["generator"]["variant"], c["generator"]["level"]) for c in s["cases"]] == PACK
    assert [c["id"] for c in s["cases"]] == [cid(*k) for k in PACK]
    assert s["context"] == WINDOW


def test_reply_limit_is_what_the_runner_sends():
    prof = profiles.load_profile("bench45")
    cases = ladder.set_cases(prof, "work/c3_fix", 4, sets=ladder.discover(prof, staged=True))
    assert len(cases) == 3
    ctx = type("Ctx", (), {"ctx_len": 262144, "rung": None, "b451": None, "budget": lambda self, n: n})()
    for c in cases:
        assert runner.fixed_budget({"defaults": {}}, c) == 128000 == runner.row_budget(ctx, c, 3000)
        assert c["min_context"] == WINDOW and c["category"] == "coding" and c["repeats"] == 1
    problems = verify_cases._check(dict(cases[0]))
    if not _witness.available():          # then the case's own answer cannot be checked, and verify says so
        assert len(problems) == 1 and _witness.ENV in problems[0]
        problems = []
    assert not problems


#: the window the set asks for: the common 131,072-token window
WINDOW = 131072


def set_rows():
    prof = profiles.load_profile("bench45")
    return ladder.set_cases(prof, "work/c3_fix", 4, sets=ladder.discover(prof, staged=True))


def test_a_131072_window_still_gets_the_whole_reply_limit():
    """The runner sends min(budget, window - prompt - slack): every set prompt must leave room for all 128,000."""
    ctx = type("Ctx", (), {"ctx_len": WINDOW, "rung": None, "b451": None})()
    sizes = [runner._prompt_tokens(runner._messages_for(c)) for c in set_rows()]
    assert max(sizes) <= WINDOW - lp.MAX_TOKENS - runner.BANK_WINDOW_SLACK == 1536, sizes
    for c, n in zip(set_rows(), sizes):
        assert runner.row_budget(ctx, c, n) == 128000


@pytest.mark.parametrize("window", [WINDOW, WINDOW - 1, 65536], ids=["131072", "one short", "65536"])
def test_the_runner_runs_or_skips_the_row_by_window(rig, window):    # noqa: F811  (pytest fixture)
    rig["trained"] = window
    sent = []

    def reply(messages):
        sent.append(messages)
        return ChatResult(response_text="no tapes", finish_reason="stop", served_model="m", prompt_tokens=10,
                          completion_tokens=3, total_s=0.1)

    rig["reply"] = reply
    case = set_rows()[1]                  # the longest prompt
    runner.run_models(_cfg(), [{"name": "m", "model_id": "m", "provider": "p"}], [case])
    sent = [s for s in sent if s[-1]["content"] == case["prompt"]]          # the runner also sends its own probes
    row = next(r for r in config.load_transcripts("m") if r["case_id"] == case["id"])
    if window == WINDOW:
        assert len(sent) == 1 and not row.get("skipped") and row["max_tokens_sent"] == 128000
    else:                                 # served at the model's own maximum: skipped, and the board counts it failed
        assert not sent and row["grade"] == "skipped" and row["grade_detail"] == f"needs {WINDOW} ctx > model {window}"
        assert row[toolong.STAMP] == window and toolong.at_model_max(row, None)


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
    assert any("LEASTPATCH" in i for i in with_file[1] + with_file[2])
    prof = profiles.load_profile("bench45")
    live = ladder.discover(prof, dirs=[ROOT / "cases/ladder"])["work/c3_fix"]
    assert [(s["n"], s["level"]) for s in live if s["n"] == 4] == [(4, 2)]
    copy = tmp_path / "ladder"
    shutil.copytree(ROOT / "cases/ladder", copy)
    (copy / "work/c3_fix/set-4.json").unlink()
    monkeypatch.setattr(ladder, "LADDER_DIR", copy)
    assert _default_view() != with_file

