"""The best answers of the two packs served from a stored bank (shorttape, leastpatch) are not in the repository. The
public files hold no such field, tasks are served and replies graded the same with and without the private folder, and
whatever needs an answer refuses plainly without it."""
import json
import os
import random
import shutil
import sys
from pathlib import Path

import pytest

from crucibleforge import gen
from crucibleforge.gen import _witness, leastpatch as lp, shorttape as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_leastpatch_bank as lp_tool  # noqa: E402
import build_shorttape_bank as st_tool  # noqa: E402

SEED = gen.DEFAULT_RELEASE_SEED
PACKS = {"shorttape": (st, st_tool, 12), "leastpatch": (lp, lp_tool, 6)}
FAMILIES = sorted(PACKS)
REAL = os.environ.get(_witness.ENV, "")            # the private folder, on a machine that has it
needs_witnesses = pytest.mark.skipif(not _witness.available(),
                                     reason=f"the best answers are not in the repository (set {_witness.ENV})")
needs_gcc = pytest.mark.skipif(not shutil.which("gcc"), reason="the search needs gcc")
pytestmark = [pytest.mark.live_ladder, pytest.mark.shipping_default]


def blocks(family):
    """(generator block, case id) of every stored item."""
    levels = {v["rung"]: k for k, v in PACKS[family][0].LEVELS.items()}
    return [({"type": family, "variant": v["scene"], "level": levels[v["rung"]]}, v["case_id"])
            for v in PACKS[family][0].read_bank()["items"].values()]


# ------------------------------------------------------------------ the public files
@pytest.mark.parametrize("family", FAMILIES)
def test_the_public_bank_holds_no_answer(family):
    """Every field is on the family's public list, and the lists name nothing but the task and the minimum."""
    mod, _, count = PACKS[family]
    raw = json.loads(mod.BANK.read_text(encoding="utf-8"))
    assert set(raw) == {"items"} and len(raw["items"]) == count
    for item in raw["items"].values():
        assert set(item) == {*mod.PUBLIC, "jobs"} and item["sha256"] == mod.item_digest(item)
        assert all(set(j) == set(mod.PUBLIC_JOB) for j in item["jobs"])
    task = {"family", "formula", "table", "min"} | ({"old", "now", "tape"} if family == "leastpatch" else set())
    assert set(mod.PUBLIC_JOB) == task
    text = mod.BANK.read_text(encoding="utf-8").lower()
    assert not [w for w in ("witness", "scratch", "script", "result_len", "answer", "solution") if w in text]


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("where", ["item", "job"])
def test_the_build_tool_never_writes_an_answer_to_the_bank(family, where, tmp_path):
    mod, tool, _ = PACKS[family]
    items = mod.read_bank()["items"]
    item = next(iter(items.values()))
    (item if where == "item" else item["jobs"][0])["witness"] = ["ANY"]
    out = tmp_path / "bank.json"
    with pytest.raises(gen.GeneratorError, match="not public"):
        tool.write(out, items)
    assert not out.exists()


# ------------------------------------------------------------------ without the folder
@pytest.mark.parametrize("family", FAMILIES)
def test_without_the_folder_tasks_are_served_and_answers_refused(family, monkeypatch):
    monkeypatch.delenv(_witness.ENV, raising=False)
    fam = gen.get(family)
    for block, cid in blocks(family):
        m = fam.materialize(dict(block), release_seed=SEED, case_id=cid)
        assert m["prompt"] and fam.grade("", m) == 0.0
        for ask in (fam.reference, fam.mutants):
            with pytest.raises(gen.GeneratorError, match=_witness.ENV):
                ask(dict(block), release_seed=SEED, case_id=cid)


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("mode", [["--prove"], ["--check"], ["--stamp", "--prove"], []], ids=["prove", "check", "stamp", "deal"])
def test_without_the_folder_the_build_tool_refuses_before_any_search(family, mode, tmp_path, monkeypatch, capsys):
    mod, tool, _ = PACKS[family]
    items = mod.read_bank()["items"]
    for v in items.values():
        if not mode or "--stamp" in mode:       # nothing dealt yet, or nothing stamped yet
            v.pop("sha256")
    bank = tmp_path / "bank.json"
    tool.write(bank, items)
    before = bank.read_bytes()
    monkeypatch.setattr(mod, "BANK", bank)
    monkeypatch.delenv(_witness.ENV, raising=False)
    for name in ("prove", "item"):
        monkeypatch.setattr(tool, name, lambda *a, **k: pytest.fail("searched without the private folder"))
    assert tool.main(mode) == 1
    assert _witness.ENV in capsys.readouterr().out and bank.read_bytes() == before


# ------------------------------------------------------------------ grading never reads it
def replies(family, rng, items, answers, count):
    """(case id, reply, cut): right tapes where the answers are at hand, given tapes, damaged and random ones."""
    for _ in range(count):
        cid = rng.choice(sorted(items))
        inst = items[cid]["grader_config"]["instance"]
        lines = []
        for i, j in enumerate(inst["jobs"]):
            sources = [rng.choices(inst["ops"], k=rng.randint(1, 14)), *([j["tape"]] if "tape" in j else [])]
            if answers:
                sources += [answers[cid][i]] * 4
            tape = list(rng.choice(sources))
            for _ in range(rng.choice([0, 0, 0, 1, 2])):
                at = rng.randrange(len(tape) + 1)
                tape[at:at + rng.choice([0, 1])] = rng.choice([[], [rng.choice(inst["ops"])], ["FROB"]])
            lines.append(rng.choice(["JOB {i}: {t}", "**JOB {i}:** {t}", "JOB {i}:\n{t}", "{t}"]).format(i=i + 1, t=" ".join(tape)))
        yield cid, "\n".join(lines), "length" if rng.random() < 0.03 else "stop"


@pytest.mark.parametrize("family", FAMILIES)
def test_grading_is_the_same_with_and_without_the_folder(family, tmp_path, monkeypatch):
    fam = gen.get(family)
    answers = {}
    if REAL:
        for block, cid in blocks(family):
            whole = PACKS[family][0]._whole(block, SEED, cid)
            answers[cid] = [j["witness"] for j in whole["jobs"]]
    (tmp_path / f"{family}.json").write_text("not json", encoding="utf-8")
    seen = {}
    folders = {"unset": None, "a broken file": str(tmp_path), **({"the real folder": REAL} if REAL else {})}
    for name, folder in folders.items():
        monkeypatch.delenv(_witness.ENV, raising=False)
        if folder:
            monkeypatch.setenv(_witness.ENV, folder)
        items = {cid: fam.materialize(dict(b), release_seed=SEED, case_id=cid) for b, cid in blocks(family)}
        got = [fam.score_answer(text, items[cid]["grader_config"], finish)
               for cid, text, finish in replies(family, random.Random(5), items, answers, 3000)]
        seen[name] = json.dumps([items, got], sort_keys=True)
        if answers:
            assert len({v["score"] for v in got}) > 4 and max(v["score"] for v in got) == 1.0
    assert len(set(seen.values())) == 1


def made_up(scene, tapes, ops):
    """A shortest-tape item that no bank holds: its tables are what ``tapes`` do, its minima their lengths."""
    sc, names = st.SCENES[scene], st.names_of(scene)
    return {"scene": scene, "ops": ops, "jobs": [
        {"min": len(t), "table": [st.run(sc, [names.index(o) for o in t], x, y) for x, y in sc["dom"]]} for t in tapes]}


def test_the_score_steps_need_no_stored_answer(monkeypatch):
    """The grading rules on made-up items, so they are tested where the packs' own answers are not at hand."""
    monkeypatch.delenv(_witness.ENV, raising=False)
    ops = ["COPY", "SWAP", "ADD", "DBL", "TICK", "FLIP"]
    right = [["TICK", "ADD"], ["DBL", "TICK"], ["FLIP", "COPY", "ADD"], ["DBL", "DBL"], ["TICK", "SWAP"]]
    item = made_up("box", right, ops)

    def score(tapes, inst=item, cut=False):
        return st.grade_instance(inst, "\n".join(f"JOB {i}: {' '.join(t)}" for i, t in enumerate(tapes, 1)), cut)

    mean, jobs = score(right)
    assert mean == 1.0 and [r["why"] for r in jobs] == ["ok"] * 5
    for extra, credit in ((2, 0.4), (4, 0.15)):              # FLIP twice changes nothing
        mean, jobs = score([right[0] + ["FLIP"] * extra, *right[1:]])
        assert jobs[0]["score"] == credit and mean == pytest.approx((4 + credit) / 5)
    longer = [["TICK"], *right[1:]]                          # wrong
    assert score(longer)[1][0]["why"] == "wrong" and score([["PEAK"], *right[1:]])[1][0]["why"] == "format"
    assert score(right, cut=True)[0] == 0.0
    high = json.loads(json.dumps(item))
    high["jobs"][1]["min"] = 3                               # a stored minimum that is too high: full credit, and named
    mean, jobs = score(right, high)
    assert mean == 1.0 and jobs[1]["why"] == "below_stored_minimum"


# ------------------------------------------------------------------ the private file
def test_dealing_splits_an_item_and_the_folder_puts_it_back(tmp_path, monkeypatch):
    for family, (mod, tool, _) in PACKS.items():
        case = tool.cases()[0]
        g = case["generator"]
        key = gen.instance_seed(family, SEED, case["id"], g["level"], g.get("key"))
        public = mod.read_bank()["items"][key]
        whole = {**public, "jobs": [{**j, "witness": [f"made-up-{i}"]} for i, j in enumerate(public["jobs"])]}
        folder, bank = tmp_path / family / "private", tmp_path / f"{family}.json"
        monkeypatch.setenv(_witness.ENV, str(folder))
        monkeypatch.setattr(mod, "BANK", bank)
        monkeypatch.setattr(tool, "item", lambda *a, _r=(key, whole), **k: _r)
        assert tool.main(["--only", case["id"]]) == 0
        assert mod.read_bank()["items"] == {key: public} and "made-up" not in bank.read_text(encoding="utf-8")
        assert _witness.whole(family, key, public) == whole
        if os.name == "posix":
            assert (folder.stat().st_mode & 0o777, (folder / f"{family}.json").stat().st_mode & 0o777) == (0o700, 0o600)
        assert [p.name for p in folder.iterdir()] == [f"{family}.json"]


@pytest.mark.parametrize("bend, says", [
    (lambda d, k: "{", "not readable"), (lambda d, k: {"items": []}, "not readable"), (lambda d, k: {"items": {}}, "no best answers"),
    (lambda d, k: d["items"][k].update(case_id="X") or d, "another item"), (lambda d, k: d["items"][k]["jobs"].pop() and d, "jobs")],
    ids=["cut off", "a list", "empty", "another case", "a job short"])
def test_a_private_file_that_does_not_fit_is_refused(bend, says, tmp_path, monkeypatch):
    key, item = next(iter(st.read_bank()["items"].items()))
    data = {"items": {key: {"case_id": item["case_id"], "release_seed": SEED, "jobs": [{"witness": ["X"]} for _ in item["jobs"]]}}}
    bent = bend(data, key)
    (tmp_path / "shorttape.json").write_text(bent if isinstance(bent, str) else json.dumps(bent), encoding="utf-8")
    monkeypatch.setenv(_witness.ENV, str(tmp_path))
    with pytest.raises(gen.GeneratorError, match=says):
        _witness.whole("shorttape", key, item)


@needs_gcc
@needs_witnesses
@pytest.mark.parametrize("family", FAMILIES)
def test_every_item_of_the_set_is_proven_with_the_folder(family, tmp_path, capsys):
    """The search from scratch, on the set's own items: some 35 s of CPU for each family."""
    _, tool, _ = PACKS[family]
    assert tool.main(["--prove", "--work", str(tmp_path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [f"{c['id']} proven" for c in tool.cases()] and len(lines) == 3
