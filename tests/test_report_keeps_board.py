"""A profile that cannot be read never replaces an existing board with an empty one."""
from __future__ import annotations

import json

import pytest
from test_board41_public_golden_20261115 import ROWS

from crucibleforge import config, report


def test_an_unreadable_profile_leaves_the_report_files_alone(tmp_path, monkeypatch):
    res = tmp_path / "results"
    res.mkdir()
    label = sorted(ROWS)[0]
    (res / f"transcripts_{label}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ROWS[label]),
                                                    encoding="utf-8")
    monkeypatch.setattr(config, "RESULTS_DIR", res)
    report.generate(None, write=True, cfg={})
    good = (res / "report.md").read_text(encoding="utf-8")
    assert label in good

    def broken(*a, **k):
        raise config.ConfigError("profile bench: no such file")
    monkeypatch.setattr(report, "_profile_applied", broken)
    monkeypatch.setattr(report, "board_stats", lambda *a, **k: ([], {}, 1))
    with pytest.raises(config.ConfigError, match="left as they are"):
        report.generate(None, write=True, cfg={})
    assert (res / "report.md").read_text(encoding="utf-8") == good
