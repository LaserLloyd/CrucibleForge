"""release45 step markers are current by content (4.5.1): the folder's stored inputs, the scoring sources, the
folder's own model entry with its provider and the judge block, and the step's options. Not the git commit."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import release45 as R  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_release45 import Sim, go, mkfolder  # noqa: E402

from crucibleforge import digestcache  # noqa: E402


@pytest.fixture(autouse=True)
def _no_env_preflight(monkeypatch):
    monkeypatch.setattr(R.Release, "preflight_env", lambda self: None)


CFG = {"defaults": {"repeats": {"coding": 2}},
       "judge": {"temperature": 0.0, "candidates": [{"name": "j", "provider": "rig"}]},
       "providers": {"rig": {"type": "studioforge"}, "api": {"type": "openai"}, "spare": {"type": "openai"}},
       "models": [{"name": "model-a", "provider": "rig", "sampler": {"temperature": 0.6}},
                  {"name": "model-b", "provider": "api"},
                  {"name": "other", "provider": "spare", "settings_checked": {"date": "1"}}]}


@pytest.fixture
def two(tmp_path, monkeypatch):
    work = tmp_path / "w"
    work.mkdir()
    mkfolder(work, "r1", "model-a")
    mkfolder(work, "r2", "model-b")
    cfg = tmp_path / "models.yaml"
    cfg.write_text(yaml.safe_dump(CFG), encoding="utf-8")
    monkeypatch.setenv("CRUCIBLEFORGE_CONFIG", str(cfg))
    monkeypatch.setattr(digestcache, "scoring_fingerprint", lambda: "engine-1")
    return work


def edit_cfg(two, fn):
    p = Path(__import__("os").environ["CRUCIBLEFORGE_CONFIG"])
    c = yaml.safe_load(p.read_text(encoding="utf-8"))
    fn(c)
    p.write_text(yaml.safe_dump(c), encoding="utf-8")


STEPS = ["--only", "c-assemble,d-report,e-resolution"]


def ran(sim) -> set[str]:
    """Which folders got a report command, and whether the board steps ran (board45)."""
    out = set()
    for c in sim.cmds:
        if "--results" in c and "report" in c:
            out.add(Path(c[c.index("--results") + 1]).name)
        if any(Path(x).name == "resolution45.py" for x in c):
            out.add("board45")
    return out


def second(two, monkeypatch):
    rc, sim = go(two, monkeypatch, STEPS, sim=Sim(monkeypatch))
    assert rc == 0
    return ran(sim)


def test_a_rerun_with_nothing_changed_skips_everything(two, monkeypatch):
    rc, sim = go(two, monkeypatch, STEPS)
    assert rc == 0 and ran(sim) == {"r1", "r2", "board45"}
    m = json.loads((two / "r1" / ".release45" / "d-report.json").read_text(encoding="utf-8"))
    assert len(m["inputs"]) == 64 and m["ok"] is True and m["commit"] == R.tree_sha()
    assert second(two, monkeypatch) == set()


def test_a_new_commit_that_changes_no_input_keeps_every_marker_current(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    monkeypatch.setattr(R, "tree_sha", lambda: "a-docs-only-commit")
    assert second(two, monkeypatch) == set()


def test_a_changed_scoring_source_makes_every_folder_stale(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    monkeypatch.setattr(digestcache, "scoring_fingerprint", lambda: "engine-2")
    assert second(two, monkeypatch) == {"r1", "r2", "board45"}


def test_one_byte_changed_at_the_same_size_makes_that_folder_stale(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    t = two / "r1" / "transcripts_model-a.jsonl"
    b = t.read_bytes()
    t.write_bytes(b.replace(b"hello", b"hellp"))
    assert len(t.read_bytes()) == len(b)
    assert second(two, monkeypatch) == {"r1", "board45"}


@pytest.mark.parametrize("name", ["meta_model-a.json", "judge45/model-a.jsonl", "forfeits.json",
                                  "readers45/model-a.jsonl", "agree/x.jsonl", "marks45.json", "anchors45.json",
                                  "assistant_marks.json", "conformance/model-a.json", "judge45/run_judge.json"])
def test_every_stored_input_of_the_folder_counts(two, monkeypatch, name):
    go(two, monkeypatch, STEPS)
    p = two / "r1" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("[]" if name.endswith(".json") else "{}\n", encoding="utf-8")
    assert "r1" in second(two, monkeypatch)


def test_the_mark_files_count_for_the_folder_report_only(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    rel = R.Release([two / "r1"], two / "board45", R.parse(["--folders", str(two / "r1")]))
    before = {st: rel.inputs_for(st, two / "r1") for st in ("d-report", "b-judge")}
    (two / "r1" / "marks45.json").write_text("{}", encoding="utf-8")
    after = {st: rel.inputs_for(st, two / "r1") for st in ("d-report", "b-judge")}
    assert after["d-report"] != before["d-report"] and after["b-judge"] == before["b-judge"]


def test_the_folders_own_model_entry_and_its_provider_count(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    edit_cfg(two, lambda c: c["models"][0]["sampler"].update(temperature=0.7))
    assert second(two, monkeypatch) == {"r1", "board45"}
    edit_cfg(two, lambda c: c["providers"]["api"].update(type="xai"))        # model-b's provider
    assert second(two, monkeypatch) == {"r2", "board45"}
    edit_cfg(two, lambda c: c["defaults"]["repeats"].update(coding=3))       # a non-model key
    assert second(two, monkeypatch) == {"r1", "r2", "board45"}
    edit_cfg(two, lambda c: c["judge"].update(temperature=0.1))              # the judge block
    assert second(two, monkeypatch) == {"r1", "r2", "board45"}


def test_an_unrelated_model_entry_changes_nothing(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    edit_cfg(two, lambda c: c["models"][2]["settings_checked"].update(date="2"))   # another model stamped
    edit_cfg(two, lambda c: c["models"].append({"name": "queued", "provider": "spare"}))   # a model queued
    edit_cfg(two, lambda c: c["providers"]["spare"].update(type="xai"))             # a provider no folder uses
    assert second(two, monkeypatch) == set()


def test_the_options_that_reach_the_report_count(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    rc, sim = go(two, monkeypatch, [*STEPS, "--reference", "model-a"], sim=Sim(monkeypatch))
    assert rc == 0 and ran(sim) == {"r1", "r2", "board45"}
    rc, sim = go(two, monkeypatch, [*STEPS, "--reference", "model-a"], sim=Sim(monkeypatch))
    assert ran(sim) == set()
    rc, sim = go(two, monkeypatch, [*STEPS, "--reference", "model-a", "--no-chat-hosted"], sim=Sim(monkeypatch))
    assert ran(sim) == {"r1", "r2", "board45"}


def test_a_marker_from_before_without_inputs_is_not_current(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    p = two / "r1" / ".release45" / "d-report.json"
    m = json.loads(p.read_text(encoding="utf-8"))
    del m["inputs"]
    p.write_text(json.dumps(m), encoding="utf-8")
    assert second(two, monkeypatch) == {"r1"}           # its report comes out the same: the board stays current


def test_the_folder_location_is_not_an_input(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        d.mkdir()
        mkfolder(d, "r1", "model-a")
    assert R.content_digest(a / "r1") == R.content_digest(b / "r1")


def test_the_config_view_keeps_only_the_labels_parts():
    v = R.config_view(CFG, ["model-a"])
    assert [m["name"] for m in v["models"]] == ["model-a"]
    assert set(v["providers"]) == {"rig"}                     # its own and the judge candidates' provider
    assert v["defaults"] == CFG["defaults"] and v["judge"] == CFG["judge"]
    assert R.config_view({}, ["x"]) == {"models": [], "providers": None}


def test_the_config_view_keeps_the_entries_a_report_looks_up():
    c = {"models": [{"name": "judge-entry", "model_id": "org/judge-q8", "provider": "rig"},
                    {"name": "ref", "model_id": "org/ref"},
                    {"name": "newer-b", "model_id": "org/b2", "supersedes": "model-b"},
                    {"name": "plain", "model_id": "org/plain", "provider": "spare"},
                    {"name": "model-a", "model_id": "org/a"}],
         "providers": {"rig": {}, "spare": {}}}
    v = R.config_view(c, ["model-a"], judge_ids=["org/judge-q8"], reference="ref")
    assert [m["name"] for m in v["models"]] == ["judge-entry", "ref", "newer-b", "model-a"]   # order kept
    assert set(v["providers"]) == {"rig"}


def test_a_queued_model_with_a_supersedes_link_counts(two, monkeypatch):
    go(two, monkeypatch, STEPS)
    edit_cfg(two, lambda c: c["models"].append({"name": "model-a-v2", "provider": "rig", "supersedes": "model-a"}))
    assert second(two, monkeypatch) == {"r1", "r2", "board45"}


# ---- review item 2: inputs hashed before the step ran
class RaceSim(Sim):
    """A folder's rows change while its report renders (another writer, mid-step)."""

    def __init__(self, monkeypatch, victim):
        super().__init__(monkeypatch)
        self.victim, self.done = victim, False

    def runner(self, cmd, env, log):
        rc = super().runner(cmd, env, log)
        if "report" in cmd and "--results" in cmd and Path(cmd[cmd.index("--results") + 1]).name == self.victim \
                and not self.done:
            self.done = True
            t = next((Path(cmd[cmd.index("--results") + 1])).glob("transcripts_*.jsonl"))
            with open(t, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"case_id": "LATE", "repeat": 1}) + "\n")
        return rc


def test_an_input_changed_while_the_step_ran_leaves_it_not_current(two, monkeypatch):
    rc, _sim = go(two, monkeypatch, ["--only", "d-report", "--report-jobs", "1"], sim=RaceSim(monkeypatch, "r1"))
    assert rc == 0
    assert "INPUTS CHANGED while d-report ran" in (two / "r1" / "release45.log").read_text(encoding="utf-8")
    rc, sim = go(two, monkeypatch, ["--only", "d-report", "--report-jobs", "1"], sim=Sim(monkeypatch))
    assert rc == 0 and ran(sim) == {"r1"}                 # the changed folder renders again, the other stays current
    rc, sim = go(two, monkeypatch, ["--only", "d-report", "--report-jobs", "1"], sim=Sim(monkeypatch))
    assert ran(sim) == set()


def test_the_parallel_report_path_also_hashes_before(two, monkeypatch):
    rc, _ = go(two, monkeypatch, ["--only", "d-report", "--report-jobs", "2"], sim=RaceSim(monkeypatch, "r2"))
    assert rc == 0
    rc, sim = go(two, monkeypatch, ["--only", "d-report", "--report-jobs", "2"], sim=Sim(monkeypatch))
    assert ran(sim) == {"r2"}


def test_steps_that_write_their_own_inputs_keep_the_hash_taken_after():
    assert set(R.GENERATING) | {"b-judge", "b-classing", "b-chat", "b-packs"} == set(R.SELF_WRITING)
    assert not {"d-report", "c-assemble", "e-board", "e-resolution", "e-accuracy"} & set(R.SELF_WRITING)


# ---- review item 3: c-assemble reads the folders' marks45.json
def test_a_changed_folder_marks_file_makes_assemble_run_again(two, monkeypatch):
    (two / "r1" / "marks45.json").write_text(json.dumps({"segments": {"n": 1}}), encoding="utf-8")
    rc, _ = go(two, monkeypatch, ["--only", "c-assemble"])
    assert rc == 0
    rc, sim = go(two, monkeypatch, ["--only", "c-assemble"], sim=Sim(monkeypatch))
    m0 = json.loads((two / "board45" / ".release45" / "c-assemble.json").read_text(encoding="utf-8"))["inputs"]
    (two / "r1" / "marks45.json").write_text(json.dumps({"segments": {"n": 2}}), encoding="utf-8")
    rc, _ = go(two, monkeypatch, ["--only", "c-assemble"], sim=Sim(monkeypatch))
    m1 = json.loads((two / "board45" / ".release45" / "c-assemble.json").read_text(encoding="utf-8"))["inputs"]
    assert m0 != m1
    board = json.loads((two / "board45" / "marks45.json").read_text(encoding="utf-8"))
    assert board["segments"] == {"n": 2}                  # it ran again and copied the new block


def test_a_block_the_folders_disagree_on_leaves_the_board(two, monkeypatch):
    (two / "r1" / "marks45.json").write_text(json.dumps({"segments": {"n": 1}, "everyday": {"x": 1}}), encoding="utf-8")
    (two / "r2" / "marks45.json").write_text(json.dumps({"segments": {"n": 1}, "everyday": {"x": 1}}), encoding="utf-8")
    assert go(two, monkeypatch, ["--only", "c-assemble"])[0] == 0
    (two / "r2" / "marks45.json").write_text(json.dumps({"segments": {"n": 1}, "everyday": {"x": 2}}), encoding="utf-8")
    assert go(two, monkeypatch, ["--only", "c-assemble"], sim=Sim(monkeypatch))[0] == 0
    board = json.loads((two / "board45" / "marks45.json").read_text(encoding="utf-8"))
    assert board == {"segments": {"n": 1}}                # the older agreed value is not kept


# ---- review item 4: what the board steps read besides the folders
@pytest.mark.parametrize("step,rel", [("e-board", "judge45/run_judge.json"), ("e-board", "public/report.json"),
                                      ("e-board", "judge_marks.json"), ("e-accuracy", "report.json")])
def test_board_step_extra_inputs(two, monkeypatch, step, rel):
    rel_path = two / "board45" / rel
    rel_path.parent.mkdir(parents=True, exist_ok=True)
    rel_path.write_text("{}", encoding="utf-8")
    r = R.Release.__new__(R.Release)
    names = [n for n, _ in R.Release.extra_inputs(_stub(two, r), step, two / "board45")]
    assert rel in names


def test_reader_steps_key_on_the_board_marks_and_the_admission_file(two, tmp_path):
    adm = tmp_path / "adm.json"
    adm.write_text("{}", encoding="utf-8")
    r = _stub(two, R.Release.__new__(R.Release), admission=str(adm))
    for st in ("b-classing", "b-chat", "b-packs"):
        names = [n for n, _ in r.extra_inputs(st, two / "r1")]
        assert names == ["board/marks45.json", "admission"]


def _stub(two, r, admission=None):
    import types
    r.board, r.folders = two / "board45", [two / "r1", two / "r2"]
    r.o = types.SimpleNamespace(admission=admission)
    return r


def test_each_file_is_hashed_once_while_it_is_unchanged(tmp_path, monkeypatch):
    p = tmp_path / "t.jsonl"
    p.write_text("a", encoding="utf-8")
    monkeypatch.setattr(R, "_SHA_MEMO", {})
    a = R._sha_file(p)
    assert len(R._SHA_MEMO) == 1 and R._sha_file(p) == a and len(R._SHA_MEMO) == 1
    p.write_text("bb", encoding="utf-8")  # another size: two writes can fall in one tick of the Windows clock
    assert R._sha_file(p) != a
