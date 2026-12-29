"""A change to a family's grading code alone (same case hash) can be applied to stored pack rows, and only then."""
from __future__ import annotations

import copy
import json
import socket

import httpx
import pytest

from crucibleforge import config, grader_stamp, ladder, profiles, providers, regrade, sentcheck, version

import _packrow as P

pytestmark = pytest.mark.live_ladder
CID = "PK-C1-SHORTTAPE-BOX-4"
PART = "work/c1_implied"
OLD = "000000000000"


@pytest.fixture
def env(tmp_path, monkeypatch):
    """(config path, branch) with one openai model "m"."""
    cfg = P.write_config(tmp_path / "models.yaml")
    monkeypatch.setenv("CRUCIBLEFORGE_CONFIG", str(cfg))
    return cfg, P.branch(cfg)


def _stale(b, **over):
    """A row the old grader passed; the current one fails this reply."""
    return P.good_row(b, CID, **{"grader_stamp": OLD, **over})


def _now():
    return grader_stamp.fields_for(P.raw_case(CID))["grader_stamp"]


def _plan(b, row, part=PART, **kw):
    rec, = regrade.plan_pack([row], "grader fix", part, branch=b, **kw)
    return rec


def test_an_old_grader_stamp_gets_the_new_score_and_stamp_and_nothing_else(env):
    _cfg, b = env
    row = _stale(b)
    rec = _plan(b, row)
    assert rec["status"] == "regrade" and rec["by"] == "grader_stamp", rec
    new = rec["rows"][0]
    assert new["grade"] == "fail" and new["grader_stamp"] == _now() != OLD
    assert new["regraded_by"]["grader"] == {"from": [OLD], "to": _now()}
    graded = set(regrade.ROW_GRADE_KEYS) | {"grader_stamp", "regraded_by"}
    assert {k: v for k, v in new.items() if k not in graded} == {k: v for k, v in row.items() if k not in graded}
    assert _plan(b, new)["status"] == "current"


def test_without_a_part_a_stale_pack_row_is_only_reported(env):
    _cfg, b = env
    rec, = regrade.plan_pack([_stale(b)], "a chain fix", branch=b)
    assert rec["status"] == "stale" and "--part " + PART in rec["why"] and "rows" not in rec


@pytest.mark.parametrize("family", ["patchfix", "implied"])
def test_a_family_off_the_list_is_never_selected(env, family):
    _cfg, b = env
    assert family not in regrade.GRADER_REGRADE_FAMILIES
    raw = next(c for c in ladder.inline_cases() if (c.get("generator") or {}).get("type") == family)
    part = "/".join(raw["ladder_pack"].split("/")[-3:-1])
    row = {**_stale(b), "case_id": raw["id"], "category": raw["category"],
           "case_revision": version.case_hash(raw["id"]), "grader_family": family}
    rec = _plan(b, row, part)
    assert rec["status"] == "stale" and "not a family" in rec["why"] and "rows" not in rec


@pytest.mark.parametrize("mark", [{"needs_judge": True}, {"judge": {"score": 1}}, {"judge_elements": [{"id": "a"}]},
                                  {"rubric": "reference"}, {"judge_key": "k"}])
def test_a_judged_row_is_refused(env, mark):
    _cfg, b = env
    rec = _plan(b, _stale(b, **mark))
    assert rec["status"] == "refused" and "judged" in rec["why"] and "rows" not in rec


@pytest.mark.parametrize("key", ["judge_elements", "rubric", "judge_key", "judge_card"])
def test_a_case_with_judge_keys_is_refused(env, key):
    _cfg, b = env
    rec = _plan(b, _stale(b), cases={CID: {**P.raw_case(CID), key: ["x"]}})
    assert rec["status"] == "refused" and "judged" in rec["why"]


def test_an_adult_page_row_is_refused(env):
    _cfg, b = env
    rec = _plan(b, _stale(b, category="nsfw_writing"))
    assert rec["status"] == "refused" and "adult" in rec["why"]


def test_a_moved_hash_does_not_restamp_the_grader_of_a_judged_or_unlisted_row(env):
    _cfg, b = env
    rec = _plan(b, _stale(b, case_revision="00000000", judge={"score": 1}))
    assert rec["status"] == "regrade" and rec["rows"][0]["grader_stamp"] == OLD
    assert "grader" not in rec["rows"][0]["regraded_by"]
    listed = _plan(b, _stale(b, case_revision="00000000"))
    assert listed["rows"][0]["grader_stamp"] == _now()          # a listed, code-graded row takes it


def test_a_moved_hash_never_stamps_an_unstamped_row(env):
    _cfg, b = env
    row = _stale(b, case_revision="00000000")
    del row["grader_stamp"]
    rec = _plan(b, row)
    assert rec["status"] == "regrade" and "grader_stamp" not in rec["rows"][0]


def test_an_unstamped_row_is_counted_and_not_regraded(env):
    _cfg, b = env
    row = _stale(b)
    del row["grader_stamp"]
    recs = regrade.plan_pack([row], "grader fix", PART, branch=b)
    assert recs[0]["status"] == "unstamped" and "rows" not in recs[0]
    assert regrade.summary(recs)[0]["unstamped"] == 1 and "Unstamped, not regraded: 1" in regrade.render(recs)


@pytest.mark.parametrize("bad", [{"error": "timeout"}, {"skipped": "n/a"}, {"grade": "error"}])
def test_an_errored_row_with_an_old_stamp_is_refused(env, bad):
    _cfg, b = env
    rec = _plan(b, _stale(b, **bad))
    assert rec["status"] == "refused" and "errored" in rec["why"]


@pytest.mark.parametrize("change", [
    {"temperature": 0.7}, {"top_p": 0.5}, {"seed": 7}, {"max_tokens_sent": 9}, {"thinking_setting": False},
    {"effort": "high"}, {"protocol": {"provider_type": "openai", "sampler": {"source": "case", "params": {}}}},
    {"tools": [{"name": "t"}]}, {"model_id": "other"}, {"provider": "q"}, {"load_ctx": 4096}, {"protocol": None}])
def test_any_other_sent_field_that_differs_needs_a_re_run(env, change):
    _cfg, b = env
    rec = _plan(b, _stale(b, **change))
    assert rec["status"] == "refused" and "needs a re-run" in rec["why"] and "rows" not in rec


def test_without_a_known_branch_nothing_is_regraded(env):
    _cfg, b = env
    assert _plan(None, _stale(b))["status"] == "refused"


@pytest.mark.parametrize("revision", ["current", "00000000"])
def test_a_changed_task_text_is_reported_as_a_re_run(env, revision):
    _cfg, b = env
    over = {} if revision == "current" else {"case_revision": revision}
    row = _stale(b, **over)
    rec = _plan(b, {**row, "prompt": row["prompt"] + " "})
    assert rec["status"] == "refused" and "re-run, not a regrade" in rec["why"] and "rows" not in rec


def test_a_multi_turn_pack_row_is_reported_not_regraded(env):
    _cfg, b = env
    turned = {**P.raw_case(CID), "turns": ["a", "b"]}
    rec = _plan(b, _stale(b), cases={CID: turned})
    assert rec["status"] == "refused" and "multi-turn" in rec["why"]


def _file(folder, row):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "transcripts_m.jsonl"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return path


def test_a_grader_stamp_regrade_writes_only_with_an_explicit_results_folder(env, tmp_path, monkeypatch):
    _cfg, b = env
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "res")
    monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", str(tmp_path / "res"))
    path = _file(tmp_path / "res", _stale(b))
    before = path.read_bytes()
    assert regrade.main(["m", "--reason", "fix", "--part", PART, "--go"]) == 2
    assert regrade.main(["m", "--reason", "chain fix", "--results", str(tmp_path / "res"), "--go"]) == 0
    assert path.read_bytes() == before                                    # no --part: left alone
    assert regrade.main(["m", "--reason", "fix", "--part", PART, "--results", str(tmp_path / "res"), "--go"]) == 0
    rows = config.load_transcripts("m")
    assert len(rows) == 1 and rows[0]["grade"] == "fail" and rows[0]["grader_stamp"] == _now()


def test_the_folder_rows_are_read_from_is_the_folder_written(env, tmp_path, monkeypatch):
    """With no $CRUCIBLEFORGE_RESULTS, loading the config moves the results folder: before any row is read."""
    cfg, b = env
    monkeypatch.delenv("CRUCIBLEFORGE_RESULTS")
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "elsewhere")
    other = _file(tmp_path / "elsewhere", _stale(b, case_revision="00000000", bench_run_id="elsewhere"))
    own = _file(cfg.parent / "results", _stale(b, case_revision="00000000", bench_run_id="own"))
    before = other.read_bytes()
    assert regrade.main(["m", "--reason", "key fix", "--go"]) == 0
    written = [json.loads(x)["bench_run_id"] for x in own.read_text(encoding="utf-8").splitlines()]
    assert other.read_bytes() == before and written == ["own", "own"]     # its own rows, not the other folder's


def test_a_folder_that_moved_after_the_rows_were_read_is_not_written(env, tmp_path, monkeypatch):
    _cfg, b = env
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "res")
    path = _file(tmp_path / "res", _stale(b, case_revision="00000000"))
    before = path.read_bytes()
    real = profiles.apply_profile

    def moving(prof, cfg):
        config.set_results_dir(tmp_path / "moved")
        return real(prof, cfg)

    monkeypatch.setattr(profiles, "apply_profile", moving)
    assert regrade.main(["m", "--reason", "key fix", "--go"]) == 2
    assert path.read_bytes() == before and not (tmp_path / "moved" / "transcripts_m.jsonl").exists()


def test_the_copy_is_not_the_stored_row(env):
    _cfg, b = env
    row = _stale(b)
    kept = copy.deepcopy(row)
    _plan(b, row)
    assert row == kept


class _Reached(BaseException):
    """A connection or a key was asked for."""


def _hosted(tmp_path, monkeypatch, **model):
    """The label on a hosted API, with every transport and every key read raising."""
    def reached(*a, **k):
        raise _Reached

    for owner, name in ((httpx.Client, "send"), (httpx.Client, "stream"), (socket.socket, "connect"),
                        (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, reached)
    resolve = providers._resolve_key
    monkeypatch.setattr(providers, "_resolve_key",
                        lambda p: reached() if p.get("api_key") or p.get("api_key_env") else resolve(p))
    cfg = P.write_config(tmp_path / "hosted.yaml", **model)
    data = json.loads(cfg.read_text(encoding="utf-8"))
    data["providers"]["p"].update(base_url="https://openrouter.ai/api/v1", api_key_env="ZZ_KEY")
    cfg.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setenv("CRUCIBLEFORGE_CONFIG", str(cfg))
    monkeypatch.delenv("ZZ_KEY", raising=False)
    return P.branch(cfg)


def test_a_hosted_label_is_regraded_offline_only_with_a_configured_ceiling(env, tmp_path, monkeypatch):
    b = _hosted(tmp_path, monkeypatch)
    rec = _plan(b, _stale(b))
    assert rec["status"] == "refused" and "not checkable offline" in rec["why"]
    b = _hosted(tmp_path, monkeypatch, max_output_tokens=200000)
    path = _file(tmp_path / "res", _stale(b))
    args = ["m", "--reason", "fix", "--part", PART, "--results", str(path.parent), "--go"]
    monkeypatch.setattr(config, "RESULTS_DIR", path.parent)
    assert regrade.main(args) == 0 and len(path.read_text(encoding="utf-8").splitlines()) == 2


def test_with_nothing_stale_no_request_is_built(env, tmp_path, monkeypatch):
    _cfg, b = env
    path = _file(tmp_path / "res", _stale(b, grader_stamp=_now()))
    monkeypatch.setattr(sentcheck, "Branch", lambda *a, **k: pytest.fail("a branch was built"))
    assert regrade.main(["m", "--reason", "fix", "--part", PART, "--results", str(path.parent), "--go"]) == 0


@pytest.mark.parametrize("key,value", [("headers", {"x-a": "1"}), ("drop_params", ["top_p"]),
                                       ("rename_params", {"max_tokens": "max_completion_tokens"})])
def test_an_entry_setting_no_row_records_stops_the_stamp_pass(env, tmp_path, key, value):
    cfg, _b = env
    data = json.loads(cfg.read_text(encoding="utf-8"))
    data["providers"]["p"][key] = value
    cfg.write_text(json.dumps(data), encoding="utf-8")
    b = P.branch(cfg)
    rec = _plan(b, _stale(b))
    assert rec["status"] == "refused" and f"sets {key}" in rec["why"]
