"""``run --fresh`` archives the earlier results only once the run can start."""
from __future__ import annotations

import pytest
import yaml

from crucibleforge import cli, config, preflight


class _Stop(Exception):
    pass


@pytest.fixture
def run(tmp_path, monkeypatch):
    res = tmp_path / "results"
    res.mkdir()
    (res / "transcripts_m.jsonl").write_text('{"case_id": "A"}\n', encoding="utf-8")
    reg = {"providers": {"p": {"type": "openai", "base_url": "http://127.0.0.1:9/v1"}},
           "defaults": {"context_length": 32768}, "judge": {"candidates": []},
           "models": [{"name": "m", "provider": "p", "model_id": "m", "price": {"input": 0, "output": 0}}]}
    (tmp_path / "models.yaml").write_text(yaml.safe_dump(reg), encoding="utf-8")
    monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", str(res))
    monkeypatch.setattr(config, "RESULTS_DIR", res)
    monkeypatch.setattr(cli, "_fail_fast", lambda cfg, entries, **k: (entries, {}))
    monkeypatch.setattr(cli, "_settings_gate", lambda cfg, entries: (entries, {}))
    monkeypatch.setattr(cli, "_conformance_gate", lambda cfg, entries, skip=False: (entries, {}))
    monkeypatch.setattr(preflight, "check_link_health", lambda cfg, entries: None)

    def guard(*a, **k):
        raise _Stop
    monkeypatch.setattr(cli, "_ProviderGuard", guard)
    cfg = config.load_config(tmp_path / "models.yaml")
    config.set_results_dir(res)

    def go(alive):
        from crucibleforge.providers import Provider
        monkeypatch.setattr(Provider, "alive", lambda self: alive)
        args = cli.argparse.Namespace(cmd="run", models="m", profile="bench", categories=None, smoke=False,
                                      fresh=True, yes=True, no_judge=True)
        cli.cmd_run(args, cfg)
    return res, go


def test_a_dead_provider_leaves_the_results_in_place(run):
    res, go = run
    with pytest.raises(SystemExit, match="nothing was archived"):
        go(False)
    assert (res / "transcripts_m.jsonl").is_file() and not list(res.glob("archive-*"))


def test_a_run_that_can_start_archives_first(run):
    res, go = run
    with pytest.raises(_Stop):
        go(True)
    assert not (res / "transcripts_m.jsonl").exists()
    [arch] = res.glob("archive-*")
    assert (arch / "transcripts_m.jsonl").is_file()
