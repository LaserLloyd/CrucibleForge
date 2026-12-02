"""The board table (boardtable.py, boardcli.py and the record/replay hooks in report.py)."""
from __future__ import annotations

import json
import math

import pytest

from crucibleforge import boardtable as bt
from crucibleforge import headline, report


# ---------------------------------------------------------------- the stored form
def test_encode_decode_keeps_types_order_and_shared_references():
    shared = {"x": [1, 2]}
    v = {"b": (1, 2.5, None), "a": {3, 4}, "f": frozenset({"k"}), 7: "int key", ("t", 1): [shared, shared],
         "n": float("nan"), "i": float("-inf"), "s": "text", "z": True}
    out = bt.decode(json.loads(json.dumps(bt.encode(v), allow_nan=False)))
    assert list(out) == list(v)                                   # insertion order kept (report.json order)
    assert out["b"] == (1, 2.5, None) and isinstance(out["b"], tuple)
    assert out["a"] == {3, 4} and isinstance(out["f"], frozenset)
    assert out[7] == "int key" and out[("t", 1)][0] == shared
    assert out[("t", 1)][0] is out[("t", 1)][1]                    # one object reached twice stays one object
    assert math.isnan(out["n"]) and out["i"] == float("-inf") and out["z"] is True


def test_a_self_referencing_value_round_trips():
    a: list = [1]
    a.append(a)
    out = bt.decode(bt.encode(a))
    assert out[1] is out


def test_unknown_objects_are_refused():
    with pytest.raises(TypeError):
        bt.encode({"x": object()})


# ---------------------------------------------------------------- a model's rows during a render
def test_table_rows_know_their_length_and_refuse_to_be_read():
    r = bt.TableRows("m", 3)
    assert len(r) == 3 and bool(r) and not bt.TableRows("m", 0)
    for read in (lambda: list(r), lambda: r[0], lambda: [x for x in r], lambda: 1 in r):
        with pytest.raises(bt.TableRowsRead):
            read()


def test_a_table_refusal_is_not_swallowed_by_a_guard():
    def guarded():
        try:
            list(bt.TableRows("m", 1))
        except Exception:                     # noqa: BLE001 - the report's optional steps look like this
            return "swallowed"
    with pytest.raises(bt.TableRowsRead):
        guarded()


# ---------------------------------------------------------------- record and replay
def _session_pair(tmp_path, record_parts=("p",), replay_parts=("p",), value=None, raises=None):
    rec = bt.Session("record", tmp_path)

    def fn():
        if raises:
            raise raises
        return value
    if raises:
        with pytest.raises(type(raises)):
            rec.call("m", "step", record_parts, fn)
    else:
        assert rec.call("m", "step", record_parts, fn) == value
    rec.put_entry("m", "row", ({"s": 1}, 4, {"meta": 1}, {"old": False}))
    record = {"entry": rec.entries["m"], "calls": rec.calls["m"]}
    return bt.Session("replay", tmp_path, {"m": json.loads(json.dumps(record))}), replay_parts


def test_replay_hands_back_the_recorded_value_without_running_the_step(tmp_path):
    rp, parts = _session_pair(tmp_path, value={"k": (1, 2)})
    assert rp.call("m", "step", parts, lambda: pytest.fail("ran")) == {"k": (1, 2)}
    assert rp.entry("m") == ("row", ({"s": 1}, 4, {"meta": 1}, {"old": False}))


def test_replay_with_other_inputs_stops(tmp_path):
    rp, _ = _session_pair(tmp_path, value=1)
    with pytest.raises(bt.TableStale):
        rp.call("m", "step", ("other",), None)


def test_replay_of_an_unrecorded_step_or_model_stops(tmp_path):
    rp, parts = _session_pair(tmp_path, value=1)
    with pytest.raises(bt.TableMissing):
        rp.call("m", "never", parts, None)
    with pytest.raises(bt.TableMissing):
        rp.entry("absent")


def test_a_step_that_raised_raises_again_on_replay(tmp_path):
    rp, parts = _session_pair(tmp_path, raises=KeyError("gone"))
    with pytest.raises(Exception) as e:
        rp.call("m", "step", parts, None)
    assert type(e.value).__name__ == "KeyError" and str(e.value) == str(KeyError("gone"))


def test_a_changed_board_mark_file_changes_every_key(tmp_path):
    (tmp_path / "marks45.json").write_text("{}", encoding="utf-8")
    k1 = bt.Session("record", tmp_path).key(("p",))
    (tmp_path / "marks45.json").write_text('{"segments": {}}', encoding="utf-8")
    assert bt.Session("record", tmp_path).key(("p",)) != k1


# ---------------------------------------------------------------- keys
def test_cfg_view_is_own_entry_own_provider_and_the_non_model_keys():
    cfg = {"defaults": {"r": 1}, "_path": "/x/models.yaml", "providers": {"rig": {"type": "s"}, "api": {"type": "o"}},
           "models": [{"name": "other", "provider": "api"}, {"name": "a", "provider": "rig"}]}
    v = bt.cfg_view(cfg, "a")
    assert v == {"defaults": {"r": 1}, "models": [{"name": "a", "provider": "rig"}],
                 "providers": {"rig": {"type": "s"}}}
    cfg2 = {**cfg, "_path": "/elsewhere/models.yaml",
            "models": cfg["models"] + [{"name": "queued", "provider": "api"}]}
    assert bt.digest(bt.cfg_view(cfg2, "a")) == bt.digest(v)


def test_digest_ignores_where_a_profile_was_loaded_from():
    prof = {"name": "p", "_path": "/one/checkout/profiles/p.yaml", "parts": [1]}
    moved = {**prof, "_path": "/another/checkout/profiles/p.yaml"}
    assert bt.digest(prof) == bt.digest(moved)
    assert bt.digest(prof) != bt.digest({**prof, "parts": [2]})


def test_a_record_keyed_with_the_load_location_still_replays_there(tmp_path):
    prof = {"name": "p", "_path": "/one/checkout/profiles/p.yaml"}
    rec = bt.Session("record", tmp_path)
    old_key = bt.digest((rec.board_key(), (prof,)), legacy=True)      # what the first table commit stored
    record = {"calls": {"s": {"key": old_key, "value": bt.encode(5)}}}
    assert bt.Session("replay", tmp_path, {"m": record}).call("m", "s", (prof,), lambda: 0) == 5
    with pytest.raises(bt.TableStale):
        bt.Session("replay", tmp_path, {"m": record}).call("m", "s", ({**prof, "name": "q"},), lambda: 0)


def test_digest_ignores_dict_and_set_order_and_tells_types_apart():
    assert bt.digest({"a": 1, "b": {2, 3}}) == bt.digest({"b": {3, 2}, "a": 1})
    assert bt.digest((1, 2)) != bt.digest([1, 2]) and bt.digest(1) != bt.digest(1.0)


# ---------------------------------------------------------------- storage and status
def _board(tmp_path, labels=("a", "b")):
    for l in labels:
        (tmp_path / f"transcripts_{l}.jsonl").write_text('{"case_id": "c1"}\n', encoding="utf-8")
        (tmp_path / f"meta_{l}.json").write_text("{}", encoding="utf-8")
    (tmp_path / "marks45.json").write_text("{}", encoding="utf-8")
    return tmp_path


def _record(tmp_path, label, cfg):
    s = bt.Session("record", tmp_path)
    s.put_entry(label, "row", ({}, 1, {}, {}))
    rec = bt.make_record(label, "public-x", "x", s, cfg, {})
    bt.write_record(tmp_path, "public-x", rec)
    return rec


@pytest.fixture
def no_forfeits(monkeypatch):
    from crucibleforge import forfeit45
    monkeypatch.setattr(forfeit45, "records_for", lambda label: {})


def test_record_round_trip_and_status_states(tmp_path, monkeypatch, no_forfeits):
    from crucibleforge import digestcache
    monkeypatch.setattr(digestcache, "scoring_fingerprint", lambda: "fp1")
    monkeypatch.setattr(bt, "engine_commit", lambda: "c1")
    _board(tmp_path, ("a", "b", "c"))
    cfg = {"models": [{"name": "a"}, {"name": "b"}, {"name": "c"}]}
    for l in ("a", "b", "gone"):
        _record(tmp_path, l, cfg)
    assert set(bt.load_table(tmp_path, "public-x")) == {"a", "b", "gone"}
    (tmp_path / "transcripts_b.jsonl").write_text('{"case_id": "c1", "judge": 1}\n', encoding="utf-8")  # re-judged
    rows = {r["label"]: r for r in bt.status_rows(tmp_path, "public-x", cfg, ["a", "b", "c"])}
    assert rows["a"]["state"] == "current" and not rows["a"]["other_scoring"]
    assert rows["b"]["state"] == "changed" and rows["b"]["why"] == ["rows changed"]
    assert rows["c"]["state"] == "missing"
    assert rows["gone"]["why"] == ["no longer on the board"]
    monkeypatch.setattr(digestcache, "scoring_fingerprint", lambda: "fp2")       # a later engine commit
    rows = {r["label"]: r for r in bt.status_rows(tmp_path, "public-x", cfg, ["a", "b", "c"])}
    assert rows["a"]["state"] == "current" and rows["a"]["other_scoring"]        # flagged, never stale by itself


def test_status_sees_a_changed_config_entry_forfeits_and_board_marks(tmp_path, monkeypatch):
    from crucibleforge import forfeit45
    recs: dict = {}
    monkeypatch.setattr(forfeit45, "records_for", lambda label: dict(recs))
    _board(tmp_path, ("a",))
    cfg = {"models": [{"name": "a", "x": 1}]}
    _record(tmp_path, "a", cfg)

    def why(c=cfg):
        return bt.status_rows(tmp_path, "public-x", c, ["a"])[0]["why"]
    assert why() == []
    assert why({"models": [{"name": "a", "x": 1}, {"name": "queued"}]}) == []     # another model queued
    assert why({"models": [{"name": "a", "x": 2}]}) == ["config changed"]
    recs[("C1", 1)] = {"model": "a", "case_id": "C1"}
    assert why() == ["forfeits changed"]
    recs.clear()
    (tmp_path / "marks45.json").write_text('{"x": 1}', encoding="utf-8")
    assert why() == ["board marks changed"]


def test_a_label_with_a_slash_is_refused(tmp_path):
    with pytest.raises(ValueError):
        bt.record_path(tmp_path, "public-x", "../x")


# ---------------------------------------------------------------- the report's hooks
def _fake_boot(rows_by_tier, label, cfg, meta, era, prof, sc, st, mults, two_level=True, precision=None):
    own = next((m for m in (cfg or {}).get("models") or [] if m.get("name") == label), {})
    base = sum(len(v) for v in rows_by_tier.values()) + own.get("w", 0)
    return {"samples": {"overall": [base * m for m in mults]}, "n": len(mults)}


@pytest.fixture
def boots(monkeypatch):
    calls: list = []
    monkeypatch.setattr(headline, "boot_model", lambda *a, **kw: calls.append(a[1]) or _fake_boot(*a, **kw))
    monkeypatch.setattr(report, "tier_rows", lambda prof, rows, era: {1: list(rows)})
    monkeypatch.setenv("CRUCIBLEFORGE_REPORT_WORKERS", "1")
    return calls


def _spec(label, rows, cfg):
    return (label, (rows, {"m": label}, {"old": False}), cfg, {"p": 1}, {"sc": 1}, {"st": 1}, [1, 2], {"two_level": True})


def _run_boots(session, specs):
    tok = report._TABLE.set(session)
    try:
        return report._table_boots("boot", specs)
    finally:
        report._TABLE.reset(tok)


def test_boots_are_recorded_then_replayed_without_rows(tmp_path, boots):
    cfg = {"models": [{"name": "a", "w": 1}, {"name": "b"}]}
    rec = bt.Session("record", tmp_path)
    first = _run_boots(rec, [_spec("a", [{"r": 1}], cfg), _spec("b", [{"r": 1}, {"r": 2}], cfg)])
    assert boots == ["a", "b"]
    records = {l: {"entry": None, "calls": rec.calls[l]} for l in ("a", "b")}
    rp = bt.Session("replay", tmp_path, json.loads(json.dumps(records)))
    queued = {"models": cfg["models"] + [{"name": "new"}]}                     # queue activity: same keys
    again = _run_boots(rp, [_spec("a", bt.TableRows("a", 1), queued), _spec("b", bt.TableRows("b", 2), queued)])
    assert again == first and boots == ["a", "b"]                            # nothing recomputed, no row read
    own = {"models": [{"name": "a", "w": 2}, {"name": "b"}]}                  # model a's own entry changed
    with pytest.raises(bt.TableStale):
        _run_boots(rp, [_spec("a", bt.TableRows("a", 1), own)])


def test_without_a_table_the_report_path_is_unchanged(boots):
    cfg = {"models": [{"name": "a"}]}
    assert report._TABLE.get() is None
    out = report._table_boots("boot", [_spec("a", [{"r": 1}], cfg)])
    assert out == {"a": _fake_boot({1: [{"r": 1}]}, "a", cfg, {}, {}, {}, {}, {}, [1, 2])}
    assert report._tcall("a", "x", (), lambda: 5) == 5


def test_board_stats_replays_the_per_model_part_and_hands_rows_as_a_stand_in(tmp_path, monkeypatch):
    entries = {"a": ("row", ({"v": 1, "meta": {"m": 1}}, [{"r": 1}, {"r": 2}], {"m": 1}, {"old": False})),
               "b": ("dropped", None), "c": ("left_off", "held rows")}
    monkeypatch.setattr(report, "_board_entry", lambda label, cfg: entries[label])
    seen = {}
    monkeypatch.setattr(report, "_cards", lambda kept, stats, cfg: None)
    monkeypatch.setattr(report, "_headline", lambda kept, stats, inputs, cfg: seen.update(inputs=inputs))
    monkeypatch.setattr(report, "mark_staged_cc", lambda *a: None)
    monkeypatch.setattr(report, "assert_no_claude_code", lambda *a: None)
    monkeypatch.setattr(report, "_tier_profile", lambda cfg: None)
    rec = bt.Session("record", tmp_path)
    tok = report._TABLE.set(rec)
    try:
        full = report.board_stats("a,b,c", None)
    finally:
        report._TABLE.reset(tok)
    left_full = dict(report.LAST_LEFT_OFF)
    records = {l: {"entry": rec.entries[l], "calls": {}} for l in "abc"}
    monkeypatch.setattr(report, "_board_entry", lambda label, cfg: pytest.fail("a render computed a model"))
    rp = bt.Session("replay", tmp_path, json.loads(json.dumps(records)))
    tok = report._TABLE.set(rp)
    try:
        again = report.board_stats("a,b,c", None)
    finally:
        report._TABLE.reset(tok)
    assert again == full and dict(report.LAST_LEFT_OFF) == left_full == {"c": "held rows"}
    rows = seen["inputs"]["a"][0]
    assert isinstance(rows, bt.TableRows) and len(rows) == 2


def test_cli_board_add_refuses_a_model_not_on_the_board(tmp_path, monkeypatch, capsys):
    from crucibleforge import boardcli, config
    _board(tmp_path, ("a",))
    monkeypatch.setattr(config, "results_dir", lambda: tmp_path)

    class A:
        board_cmd, items, all, changed, public, profile = "add", ["zz"], False, False, False, None
    assert boardcli.cmd_board(A(), {}) == 2
    assert "not on this board" in capsys.readouterr().err


def test_cli_render_refuses_a_board_model_without_a_record(tmp_path, monkeypatch, capsys, no_forfeits):
    from crucibleforge import boardcli, config
    _board(tmp_path, ("a", "b"))
    monkeypatch.setattr(config, "results_dir", lambda: tmp_path)
    monkeypatch.setattr(report, "results_dir", lambda: tmp_path)
    _record(tmp_path, "a", {})

    class A:
        board_cmd, public, profile, out, allow_other_judge, allow_placeholders = "render", False, "x", None, False, False
    monkeypatch.setattr(boardcli, "_audience", lambda args: "public-x")
    assert boardcli.cmd_board(A(), {}) == 8
    assert "b" in capsys.readouterr().err


def test_cli_status_exit_code(tmp_path, monkeypatch, no_forfeits, capsys):
    from crucibleforge import boardcli, config
    _board(tmp_path, ("a",))
    monkeypatch.setattr(config, "results_dir", lambda: tmp_path)
    monkeypatch.setattr(report, "results_dir", lambda: tmp_path)
    monkeypatch.setattr(boardcli, "_audience", lambda args: "public-x")

    class A:
        board_cmd, public, profile, json = "status", False, "x", False
    assert boardcli.cmd_board(A(), {}) == 1                          # a model with no record
    _record(tmp_path, "a", {})
    assert boardcli.cmd_board(A(), {}) == 0
    assert "1 current, 0 changed, 0 missing" in capsys.readouterr().out
