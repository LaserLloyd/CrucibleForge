"""tools/pack_rows_check.py fails closed (synthetic results folder, no model)."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import socket
import urllib.request
from pathlib import Path

import httpx
import pytest

from crucibleforge import cli, grader_stamp, ladder, providers

import _packrow as P

_SPEC = importlib.util.spec_from_file_location("pack_rows_check",
                                               Path(__file__).resolve().parents[1] / "tools" / "pack_rows_check.py")
tool = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tool)

CID = "ZZ-STAGED-1"
CASE = {"id": CID, "category": "reasoning", "prompt": "What is 2+2?", "grader": "exact", "expected": "4"}
ROUTE = {"base_url": "http://127.0.0.1:9/v1", "extra_body": {}, "headers": {}, "drop_params": [],
         "rename_params": {}}


class Run:
    def __init__(self, tmp: Path):
        self.tmp, self.dir = tmp, tmp / "run"
        (self.dir / "results").mkdir(parents=True)
        self.set = tmp / "ladder" / "work" / "reasoning" / "set-1.json"
        self.set.parent.mkdir(parents=True)
        self.spec = {"cases": [CASE], "level": 1, "status": "staged", "budget": 4000, "context": 8000, "repeats": 1}
        self.cfg = tmp / "models.yaml"
        self.make()

    def make(self, spec=None, **model):
        """(Re)write the set and the config, then the matching row and manifest."""
        self.set.write_text(json.dumps({**self.spec, **(spec or {})}), encoding="utf-8")
        P.write_config(self.cfg, **model)
        self.branch = P.branch(self.cfg)
        self.row = P.good_row(self.branch, CID, response="SECRET-REPLY")
        self.said = {"case_id": CID, "text_sha256": {"user": hashlib.sha256(CASE["prompt"].encode()).hexdigest()},
                     "reply_limit_sent": self.row["max_tokens_sent"], "context": self.row["load_ctx"],
                     "tools_sha256": None}
        self.manifest = {"model_label": "m", "model_id": "stub-model", "route": copy.deepcopy(ROUTE),
                         "cases": [self.said]}

    def check(self, *rows, **change) -> int:
        rows = rows or ({**self.row, **change},)
        (self.dir / "MANIFEST.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        (self.dir / "results" / "transcripts_m.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return tool.main([str(self.dir), "--config", str(self.cfg)])


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(ladder, "roots", lambda *a, **k: [tmp_path / "ladder"])
    return Run(tmp_path)


def _expect(capsys, rc: int, status: str, why: str) -> None:
    out = capsys.readouterr()
    assert "SECRET-REPLY" not in out.out + out.err
    assert rc == 1, out
    line = next((x for x in out.out.splitlines() if why in x and not x.startswith("expected values from:")), None)
    assert line and line.split()[0] == status, out.out


def test_a_matching_row_is_valid(run, capsys):
    assert run.check() == 0, capsys.readouterr().out
    assert any(x.split()[:2] == ["VALID", CID] for x in capsys.readouterr().out.splitlines())


def _provider(run, **more):
    """The provider with more settings, then the matching row and manifest (the route as configured)."""
    run.make()
    cfg = json.loads(run.cfg.read_text(encoding="utf-8"))
    cfg["providers"]["p"].update(more)
    run.cfg.write_text(json.dumps(cfg), encoding="utf-8")
    run.branch = P.branch(run.cfg)
    run.row = P.good_row(run.branch, CID, response="SECRET-REPLY")
    run.manifest["route"]["extra_body"] = copy.deepcopy(more.get("extra_body") or {})


def test_fields_only_the_engine_adds_compare_equal(run, capsys):
    _provider(run, reasoning_replay=True, cache_route="body:session_id")
    run.manifest["route"]["extra_body"] = {"reasoning_split": True, "session_id": "an-earlier-call"}
    assert run.check() == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert "extra_body.reasoning_split: the engine" in out and "extra_body.session_id: the engine" in out


def test_a_changed_route_pin_is_still_a_re_run(run, capsys):
    _provider(run, reasoning_replay=True, extra_body={"provider": {"only": ["a"]}})
    run.manifest["route"]["extra_body"] = {"reasoning_split": True, "provider": {"only": ["b"]}}
    _expect(capsys, run.check(), "RERUN", "extra_body differs: provider (expected from configuration)")


@pytest.mark.parametrize("recorded", [{"reasoning_split": False}, {}])
def test_an_engine_field_recorded_differently_is_a_re_run(run, capsys, recorded):
    _provider(run, reasoning_replay=True)
    run.manifest["route"]["extra_body"] = recorded
    _expect(capsys, run.check(), "RERUN", "extra_body differs: reasoning_split (expected from the engine)")


@pytest.mark.parametrize("key", ["grader_stamp", "case_revision"])
def test_a_moved_stamp_alone_is_a_regrade(run, capsys, key):
    _expect(capsys, run.check(**{key: "00000000"}), "REGRADE", key.replace("_", " "))


def test_a_moved_revision_with_a_changed_field_is_a_re_run(run, capsys):
    _expect(capsys, run.check(case_revision="00000000", seed=7), "RERUN", "seed differs")


@pytest.mark.parametrize("key,status", [("provider", "RERUN"), ("thinking", "RERUN"), ("protocol", "RERUN"),
                                        ("thinking_setting", "RERUN"), ("effort", "RERUN"), ("response", "RERUN"),
                                        ("grade", "RERUN"), ("grader_stamp", "UNVERIFIED"),
                                        ("case_revision", "UNVERIFIED")])
def test_a_row_that_records_less_is_not_valid(run, capsys, key, status):
    row = dict(run.row)
    del row[key]
    rc = run.check(row)
    _expect(capsys, rc, status, "records no" if key not in ("response", "grade") else "no reply or no grade")


@pytest.mark.parametrize("change,status,why", [
    ({"protocol": {"provider_type": "openai"}}, "RERUN", "no protocol with a sampler"),
    ({"skipped": "too big"}, "RERUN", "errored or skipped"), ({"error": "timeout"}, "RERUN", "errored or skipped"),
    ({"grade": "error"}, "RERUN", "errored or skipped"), ({"needs_judge": True}, "UNVERIFIED", "judged"),
    ({"profile": "bench"}, "RERUN", "another profile"), ({"model_label": "n"}, "RERUN", "another model label"),
    ({"effort": "high"}, "RERUN", "effort differs"), ({"thinking_setting": False}, "RERUN", "thinking differs"),
    ({"tools": [{"name": "t"}]}, "RERUN", "tools differ"), ({"prompt": "What is 2+3?"}, "RERUN", "task text"),
    ({"system": "be terse"}, "RERUN", "task text"), ({"max_tokens_sent": 9000}, "RERUN", "reply limit"),
    ({"load_ctx": 4096}, "RERUN", "context"), ({"repeat": 2}, "RERUN", "beyond the set's"),
    ({"temperature": 0.9}, "RERUN", "temperature"), ({"model_id": "other"}, "RERUN", "model id"),
    ({"protocol": {"provider_type": "openai", "sampler": {"source": "registry", "params": {"top_k": 1}}}},
     "RERUN", "sampler differs"),
    ({"turn": 1}, "RERUN", "multi-turn: it cannot be regraded")])
def test_a_row_that_cannot_stand_is_not_valid(run, capsys, change, status, why):
    _expect(capsys, run.check(**change), status, why)


def test_a_case_with_judge_keys_is_not_valid(run, capsys):
    run.make({"cases": [{**CASE, "judge_elements": [{"id": "a", "text": "t"}]}]})
    _expect(capsys, run.check(), "UNVERIFIED", "judged")


def test_a_multi_turn_case_is_a_re_run(run, capsys):
    run.make()
    run.set.write_text(json.dumps({**run.spec, "cases": [{**CASE, "turns": ["a", "b"]}]}), encoding="utf-8")
    _expect(capsys, run.check(), "RERUN", "multi-turn")


@pytest.mark.parametrize("edit,status,why", [
    (lambda m, s: m.pop("route"), "UNVERIFIED", "records no route"),
    (lambda m, s: m["route"].update(base_url="http://127.0.0.2/v1"), "RERUN", "base_url differs"),
    (lambda m, s: m["route"].update(extra_body={"provider": {"only": ["x"]}}), "RERUN", "extra_body"),
    (lambda m, s: m.pop("model_id"), "UNVERIFIED", "records no model_id"),
    (lambda m, s: m.update(model_id="other"), "RERUN", "another model_id"),
    (lambda m, s: s.pop("text_sha256"), "UNVERIFIED", "no task text hash"),
    (lambda m, s: s.update(text_sha256={"user": "0" * 64}), "RERUN", "differs from the manifest"),
    (lambda m, s: s.pop("reply_limit_sent"), "UNVERIFIED", "records no reply_limit_sent"),
    (lambda m, s: s.update(reply_limit_sent=5), "RERUN", "reply_limit_sent 5 contradicts"),
    (lambda m, s: s.update(context=5), "RERUN", "context 5 contradicts"),
    (lambda m, s: s.update(seed_in_row=5), "RERUN", "seed_in_row contradicts"),
    (lambda m, s: s.pop("tools_sha256"), "UNVERIFIED", "does not record the tools"),
    (lambda m, s: s.update(tools_sha256="ab"), "RERUN", "tools differ"),
    (lambda m, s: m.update(cases=[]), "UNVERIFIED", "lists no cases"),
    (lambda m, s: s.update(case_id="ZZ-OTHER"), "UNVERIFIED", "not in the manifest"),
    (lambda m, s: m["cases"].append(dict(s)), "UNVERIFIED", "lists this case twice"),
    (lambda m, s: m["cases"].append({**s, "case_id": "ZZ-OTHER"}), "RERUN", "no row for this repeat")])
def test_a_manifest_that_does_not_bear_the_row_out(run, capsys, edit, status, why):
    edit(run.manifest, run.said)
    _expect(capsys, run.check(), status, why)


@pytest.mark.parametrize("edit", [
    lambda m, s: s.update(reply_limit_sent="4000"), lambda m, s: s.update(context="140000"),
    lambda m, s: s.update(text_sha256="abc"), lambda m, s: m.update(cases={}), lambda m, s: m.update(route="x"),
    lambda m, s: m.update(model_id=1), lambda m, s: m.pop("model_label")])
def test_a_wrong_type_is_an_error(run, capsys, edit):
    edit(run.manifest, run.said)
    assert run.check() == 2 and "error:" in capsys.readouterr().err


def test_a_case_in_two_runs_is_a_re_run(run, capsys):
    _expect(capsys, run.check(run.row, {**run.row, "bench_run_id": "s"}), "RERUN", "two runs")


def test_a_lowered_set_limit_is_a_re_run(run, capsys):
    row = run.row
    run.set.write_text(json.dumps({**run.spec, "budget": 2000}), encoding="utf-8")
    _expect(capsys, run.check(row), "RERUN", "reply limit 4000 sent, this branch sends 2000")


def test_the_models_output_ceiling_bounds_the_limit(run, capsys):
    run.make(max_output_tokens=1000)
    run.manifest["output_ceiling"] = 1000
    assert run.row["max_tokens_sent"] == 1000 and run.check() == 0, capsys.readouterr().out
    capsys.readouterr()
    run.manifest["output_ceiling"] = None
    run.said["reply_limit_sent"] = 4000                 # sent at the plan, but today's ceiling would lower it
    _expect(capsys, run.check(max_tokens_sent=4000), "RERUN", "this branch sends 1000")


CLAMP = {"route_max": 1000, "wanted": 4000, "granted": 1000, "source": "provider listing"}


@pytest.mark.parametrize("ceiling", ["absent", None])
def test_a_limit_at_the_plan_needs_no_ceiling(run, capsys, offline, ceiling):
    _hosted(run)
    if ceiling is None:
        run.manifest["output_ceiling"] = None
    assert run.check() == 0, capsys.readouterr().out


def test_the_engines_table_for_the_host_is_not_consulted(run, capsys, offline, monkeypatch):
    _hosted(run)
    monkeypatch.setattr(providers, "HOSTED_OUTPUT_MAX", {"openrouter.ai": 1000})
    assert run.check() == 0, capsys.readouterr().out


@pytest.mark.parametrize("change", [{"budget_clamp": CLAMP, "max_tokens_sent": 1000}, {"max_tokens_sent": 1000},
                                    {"budget_clamp": CLAMP}])
def test_a_lowered_limit_without_a_recorded_ceiling_is_unverified(run, capsys, offline, change):
    _hosted(run)
    run.said["reply_limit_sent"] = change.get("max_tokens_sent", 4000)
    _expect(capsys, run.check(**change), "UNVERIFIED", "no record says which ceiling was in force")


@pytest.mark.parametrize("ceiling,status", [(1000, None), (2000, "RERUN")])
def test_a_clamped_row_is_held_to_the_recorded_ceiling(run, capsys, offline, ceiling, status):
    _hosted(run)
    run.manifest["output_ceiling"] = ceiling
    run.said["reply_limit_sent"] = 1000
    rc = run.check(budget_clamp=CLAMP, max_tokens_sent=1000)
    if status is None:
        assert rc == 0, capsys.readouterr().out
    else:
        _expect(capsys, rc, status, "this branch sends 2000")


def test_a_row_with_no_reply_limit_sent_is_unverified(run, capsys, offline):
    _hosted(run)
    row = dict(run.row)
    del row["max_tokens_sent"]
    _expect(capsys, run.check(row), "UNVERIFIED", "records no reply limit sent")


def test_unresolved_settings_are_not_valid(run, capsys, monkeypatch):
    real = cli._conditions
    monkeypatch.setattr(cli, "_conditions", lambda *a, **k: {**real(*a, **k), "protocol": None})
    _expect(capsys, run.check(), "RERUN", "cannot be resolved")


def test_a_label_not_in_the_config_is_not_valid(run, capsys):
    row = run.row
    run.cfg.write_text(run.cfg.read_text(encoding="utf-8").replace('"name": "m"', '"name": "z"'), encoding="utf-8")
    _expect(capsys, run.check(row), "UNVERIFIED", "not in the config")


def test_the_grader_stamp_is_the_engines(run):
    assert run.row["grader_stamp"] == grader_stamp.fields_for(P.raw_case(CID))["grader_stamp"]


class _Reached(BaseException):
    """A connection or a key was asked for (a BaseException: the engine's own handlers cannot swallow it)."""


@pytest.fixture
def offline(monkeypatch):
    """Every transport raises, and so does any read of a key or a header from the environment."""
    def reached(*a, **k):
        raise _Reached

    for owner, name in ((httpx.Client, "send"), (httpx.Client, "stream"), (httpx.AsyncClient, "send"),
                        (socket.socket, "connect"), (socket, "getaddrinfo"), (urllib.request, "urlopen")):
        monkeypatch.setattr(owner, name, reached)
    resolve, expand = providers._resolve_key, providers._expand_env
    monkeypatch.setattr(providers, "_resolve_key",
                        lambda p: reached() if p.get("api_key") or p.get("api_key_env") else resolve(p))
    monkeypatch.setattr(providers, "_expand_env", lambda v: reached() if "${" in str(v) else expand(v))
    monkeypatch.delenv("ZZ_KEY", raising=False)


def _hosted(run):
    """The label on a hosted API with a key in the environment's name and no configured output maximum."""
    url = "https://openrouter.ai/api/v1"
    _provider(run, base_url=url, api_key_env="ZZ_KEY")
    run.manifest["route"]["base_url"] = url


@pytest.mark.parametrize("ceiling,sent", [(100000, 4000), (1000, 1000)])
def test_the_recorded_ceiling_answers_for_the_listing(run, capsys, offline, ceiling, sent):
    _hosted(run)
    run.manifest["output_ceiling"] = ceiling
    run.said["reply_limit_sent"] = sent
    assert run.check(max_tokens_sent=sent) == 0, capsys.readouterr().out


def test_a_row_that_contradicts_the_recorded_ceiling_is_a_re_run(run, capsys, offline):
    _hosted(run)
    run.said["output_ceiling"] = 1000
    _expect(capsys, run.check(), "RERUN", "this branch sends 1000")


def test_a_limit_above_the_plan_is_a_re_run_even_without_a_ceiling(run, capsys, offline):
    _hosted(run)
    run.said["reply_limit_sent"] = 9000
    _expect(capsys, run.check(max_tokens_sent=9000), "RERUN", "reply limit 9000 sent")


@pytest.mark.parametrize("change,why", [({"smoke": True}, "not a normal scored run: smoke"),
                                        ({"repeat": True}, "repeat is not a whole number")])
def test_a_row_that_is_not_a_normal_run_is_a_re_run(run, capsys, change, why):
    _expect(capsys, run.check(**change), "RERUN", why)


def test_a_retry_mark_without_its_record_is_a_re_run(run, capsys):
    _expect(capsys, run.check(empty_stop_retry=True), "RERUN", "not a normal scored run: empty_stop_retry")


def test_a_publishable_run_is_valid_and_an_unreadable_meta_file_is_not(run, capsys):
    meta = run.dir / "results" / "meta_m.json"
    meta.write_text('{"publishable": true, "note": "\\"publishable\\": false"}', encoding="utf-8")
    assert run.check() == 0, capsys.readouterr().out
    capsys.readouterr()
    meta.write_text('{"publishable"', encoding="utf-8")
    _expect(capsys, run.check(), "UNVERIFIED", "meta file cannot be read")


@pytest.mark.parametrize("window", [8000, 9000, P.WINDOW])
def test_a_window_the_config_does_not_state_is_unverified(run, capsys, window):
    """The set asks for 8,000: a wider or equal window is not proof of what this branch would load."""
    run.make(context_length=None)
    run.said["context"] = window
    _expect(capsys, run.check(load_ctx=window), "UNVERIFIED", f"context {window} not checkable")


def test_a_row_without_a_regime_is_a_re_run(run, capsys):
    row = dict(run.row)
    del row["regime"]
    _expect(capsys, run.check(row), "RERUN", "records no regime")


@pytest.mark.parametrize("name,text", [("meta_m.json", '{"publishable": false}'), ("meta_m.json", '{"publishable":false}'),
                                       ("meta_m.json", '{"run": {"publishable"\n:\tfalse}}'), ("forfeits.json", "[]")])
def test_a_run_marked_in_its_folder_is_a_re_run(run, capsys, name, text):
    (run.dir / "results" / name).write_text(text, encoding="utf-8")
    _expect(capsys, run.check(), "RERUN", "not a normal scored run")


@pytest.mark.parametrize("key", ["headers", "drop_params", "rename_params"])
def test_an_entry_setting_the_record_lacks_is_unverified(run, capsys, key):
    del run.manifest["route"][key]
    _expect(capsys, run.check(), "UNVERIFIED", f"records no route {key}")


@pytest.mark.parametrize("key,now", [("headers", {"x-a": "1"}), ("drop_params", ["top_p"]),
                                     ("rename_params", {"max_tokens": "max_completion_tokens"})])
def test_an_entry_setting_that_changed_since_the_run_is_a_re_run(run, capsys, key, now):
    _provider(run, **{key: now})
    _expect(capsys, run.check(), "RERUN", f"{key} differ")
    run.manifest["route"][key] = now
    assert run.check() == 0, capsys.readouterr().out


def test_a_header_from_the_environment_is_not_checkable(run, capsys, offline):
    _provider(run, headers={"x-pin": "${ZZ_KEY}"})
    run.manifest["route"]["headers"] = {"x-pin": "${ZZ_KEY}"}
    _expect(capsys, run.check(), "UNVERIFIED", "comes from the environment")


def test_an_unknown_manifest_field_is_named(run, capsys):
    run.manifest["colour"], run.said["mood"] = "blue", "calm"
    run.said["text_sha256"]["turn2"] = "0"
    assert run.check() == 0, capsys.readouterr().out
    assert f"note: unknown manifest field(s): colour, {CID}.mood, {CID}.text_sha256.turn2" in capsys.readouterr().out


@pytest.mark.parametrize("edit,why", [
    (lambda m, s: s["text_sha256"].update(system="0" * 64), "system text hash contradicts"),
    (lambda m, s: s.update(system_sha256="0" * 64), "system text hash contradicts"),
    (lambda m, s: s.update(system_sent=True), "system_sent contradicts"),
    (lambda m, s: s.update(finish_reason="length"), "finish_reason contradicts"),
    (lambda m, s: s.update(score=0.5), "score contradicts"),
    (lambda m, s: s.update(protocol={"provider_type": "x"}), "protocol contradicts"),
    (lambda m, s: s.update(thinking=False), "thinking contradicts"),
    (lambda m, s: s.update(load_ctx=1),
     "load_ctx contradicts")])
def test_a_manifest_field_that_contradicts_the_row_is_not_valid(run, capsys, edit, why):
    edit(run.manifest, run.said)
    _expect(capsys, run.check(), "RERUN", why)


@pytest.mark.parametrize("edit,why", [
    (lambda m, s: m.update(route=None), "records no route base_url"),
    *[((lambda k: lambda m, s: m["route"].update({k: None}))(k), f"records no route {k}")
      for k in ("base_url", "extra_body", "headers", "drop_params", "rename_params")],
    (lambda m, s: m.update(model_id=None), "records no model_id"),
    (lambda m, s: s["text_sha256"].update(user=None), "no task text hash"),
    (lambda m, s: s.update(reply_limit_sent=None), "records no reply_limit_sent"),
    (lambda m, s: s.update(context=None), "records no context")])
def test_a_null_required_field_is_not_recorded(run, capsys, edit, why):
    run.said["stored_prompt_equals_text"] = True
    edit(run.manifest, run.said)
    _expect(capsys, run.check(), "UNVERIFIED", why)


def test_null_tools_means_none_were_sent(run, capsys):
    assert run.said["tools_sha256"] is None and run.check() == 0, capsys.readouterr().out
