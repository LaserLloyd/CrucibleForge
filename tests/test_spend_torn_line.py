"""The spend ledger after a crash or a bad journal path: no paid call goes uncounted."""
from __future__ import annotations

from types import SimpleNamespace

from crucibleforge import spend


def test_a_torn_ledger_line_does_not_swallow_the_next_booking(tmp_path):
    p = tmp_path / "ledger.jsonl"
    p.write_bytes(b'{"model": "m", "cost_usd": 0.25}\n{"model": "m", "cost_')
    with spend._Ledger(p) as lg:
        lg.append({"model": "m", "cost_usd": 0.5})
        lg.append({"model": "m", "cost_usd": 0.125})
    assert spend._ledger_sum(p) == 0.875


def test_an_unwritable_journal_does_not_lose_the_booking(tmp_path, monkeypatch, caplog):
    ledger = tmp_path / "ledger.jsonl"
    monkeypatch.setenv("CF_SPEND_LEDGER", str(ledger))
    monkeypatch.setenv("CF_SPEND_JOURNAL", str(tmp_path / "no-such-folder" / "journal.jsonl"))
    spend._add("m", 0.5, SimpleNamespace())
    assert spend._ledger_sum(ledger) == 0.5
    assert "journal" in caplog.text
