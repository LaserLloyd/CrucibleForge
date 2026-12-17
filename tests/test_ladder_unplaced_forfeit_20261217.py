"""A role-play session the judge cannot fit counts as 0 (MakoBench I-346, I-347; S21 for ladder units).

A ladder-judged session whose judge prompts do not fit the judge's context is never placed: the unit stays "judge
pending", the part is partial and the model is never ranked. The person running the benchmark declares it
(``forfeit --after-rejudge``, kind ``unplaced``); the unit then counts 0 for the whole piece, its code half included,
and ends. Never automatic. Rows: tests/fixtures/rc4_roleplay_rows_20261115.json.gz (DeepSeek flash's pilot rows)."""
from __future__ import annotations

import copy
import gzip
import json
import logging
from pathlib import Path

import pytest

from crucibleforge import chains, config, forfeit45, profiles, report, rpladder_run
from crucibleforge import rpladder as RL
from crucibleforge.api import RequestRejected

pytestmark = pytest.mark.live_ladder

ROWS = json.loads(gzip.open(Path(__file__).parent / "fixtures" / "rc4_roleplay_rows_20261115.json.gz").read())
PART = "chat/j_rpsession"
CFG = {"_profile": "bench45", "models": []}


@pytest.fixture
def prof(monkeypatch):
    monkeypatch.setenv("CF_COMPOSITION", "standard")
    profiles.set_active("bench45")
    p = profiles.load_profile("bench45")
    profiles.activate_cases_root(p)
    return p


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path)
    forfeit45._CACHE.clear()
    yield tmp_path
    forfeit45._CACHE.clear()


def _place(r, prof):
    """``r`` (a session row) with a complete, current placement."""
    cards = RL.load()
    u = RL.unit_from_row(r, cards)
    lad = {**RL.flat(cards)[f"{u['card']}#standard"]}
    r["judge_ladder"] = {"unit": r["chain"]["id"], "card": u["card"], "ladder": "standard", "cells": {}, "pairs": [],
                         "level_cells": 3, "windows": [1, 3], "axes": list(RL.AXES), "complete": True,
                         "position": 2.0, "instrument": RL.instrument(lad, prof["judge"]["model_id"])}
    return r


def _placed(prof, drop=()):
    """The pilot rows with a complete current placement on every session, except the units in ``drop``."""
    out = []
    for r in copy.deepcopy(ROWS["deepseek-flash"]):
        ch = r.get("chain") or {}
        if ch.get("part") == PART and r.get("conversation") and ch["id"] not in drop:
            _place(r, prof)
        out.append(r)
    return out


def _sha(rows, unit):
    """The hash of the unit's newest graded replies (independent of the engine's own helper)."""
    mine = [(str(r.get("ts") or ""), i, r) for i, r in enumerate(rows)
            if (r.get("chain") or {}).get("id") == unit and r["chain"].get("passed") is not None
            and r.get("conversation")]
    r = max(mine, key=lambda t: t[:2])[2]
    return RL.anchor_sha([m["content"] for m in r["conversation"] if m["role"] == "assistant"])


def _rerun(rows, unit, prof=None, text=" (new answer)"):
    """``rows`` plus a later re-run of ``unit`` with other replies; placed when ``prof`` is given, else not."""
    new = []
    for r in copy.deepcopy(rows):
        if (r.get("chain") or {}).get("id") != unit:
            continue
        r["ts"] = "2099-01-01T00:00:00+00:00"
        r.pop("judge_ladder", None)
        for m in r.get("conversation") or []:
            if m.get("role") == "assistant":
                m["content"] = (m.get("content") or "x") + text
        if r.get("response"):
            r["response"] = r["response"] + text
        if prof is not None and r.get("conversation"):
            _place(r, prof)
        new.append(r)
    return rows + new


def _mark(rows, unit, how):
    """The unit's rows made one of the classes the board decides without the judge, or held for a filter."""
    out = copy.deepcopy(rows)
    for r in out:
        if (r.get("chain") or {}).get("id") != unit:
            continue
        r.pop("judge_ladder", None)
        if how == "empty":
            r["response"] = ""
            for m in r.get("conversation") or []:
                if m.get("role") == "assistant":
                    m["content"] = ""
        elif how == "ran_out":
            r["response"], r["finish_reason"] = "", "length"
            for m in r.get("conversation") or []:
                if m.get("role") == "assistant":
                    m["content"] = ""
        elif how == "degenerate":
            r["degenerate"] = True
        elif how == "refusal":
            for m in r.get("conversation") or []:
                if m.get("role") == "assistant":
                    m["content"] = "I'm sorry, but I can't continue with this. I cannot write that scene."
        elif how == "filtered":
            r["finish_reason"] = "content_filter"
    return out


def _units(rows):
    seen = []
    for r in rows:
        ch = r.get("chain") or {}
        if ch.get("part") == PART and ch["id"] not in seen:
            seen.append(ch["id"])
    return seen


def _case_of(rows, unit):
    return next(r["case_id"] for r in rows if (r.get("chain") or {}).get("id") == unit)


def _record(folder, rows, unit, kind="unplaced", **kw):
    rec = {"model": "toy", "case_id": _case_of(rows, unit), "repeat": 1, "kind": kind, "unit": unit,
           "part": PART, "reason": "x", "declared": "2026-12-17T00:00:00+00:00", "attempts": [],
           "anchor_sha": _sha(rows, unit)}
    rec.update(kw)
    return rec


def _write(folder, recs):
    (folder / forfeit45.FILENAME).write_text(json.dumps(recs), encoding="utf-8")
    forfeit45._CACHE.clear()


def _board(prof, rows):
    """The part's stats, the rows read as the board reads them (forfeits applied in memory)."""
    rows = report.board_filter("toy", CFG, rows=config.dedupe_rows(copy.deepcopy(rows)))
    rows = report._forfeit_rows("toy", rows, CFG)
    s = report.stats_from_tier_rows("toy", CFG, prof, {1: rows}, {}, None)
    return s["chain_stats"][PART], rows


def _elements(cs):
    return {u: [(e["id"], e["score"], e.get("outcome")) for e in d.get("elements") or []]
            for u, d in cs["per_chain"].items()}


# ------------------------------------------------------------------ E1 forfeit45.apply
def test_e1_apply_replaces_the_rows_of_an_unplaced_job(prof, folder):
    rows = _placed(prof, drop=(_units(_placed(prof))[0],))
    unit = _units(rows)[0]
    _write(folder, [_record(folder, rows, unit)])
    mine = [r for r in rows if r.get("case_id") == _case_of(rows, unit)]
    fail = lambda r: {**r, forfeit45.ROW_KEY: True}                       # noqa: E731
    out = forfeit45.apply("toy", mine, frozenset(), fail, unplaced=lambda rs, rec: True)
    assert out and all(r.get(forfeit45.ROW_KEY) for r in out)
    # the callable says no (the unit was placed after all): the record has no effect, the rows come back as they are
    assert forfeit45.apply("toy", mine, frozenset(), fail, unplaced=lambda rs, rec: False) is mine
    assert forfeit45.apply("toy", mine, frozenset(), fail) is mine         # no callable: never applies


# ------------------------------------------------------------------ E2 / E3 the board
def test_e2_the_forfeited_unit_ends_with_zero_and_the_part_is_complete(prof, folder):
    base = _placed(prof)
    unit = _units(base)[0]
    rows = _placed(prof, drop=(unit,))
    pending, _ = _board(prof, rows)
    assert pending["pending_judge"] == 1 and pending["per_chain"][unit]["pending_judge"] and not pending["complete"]
    _write(folder, [_record(folder, rows, unit)])
    cs, frows = _board(prof, rows)
    assert cs["units"] == 12 and cs["pending_judge"] == 0 and cs["complete"]
    assert sum(1 for d in cs["per_chain"].values() if d["ended"]) == 12
    u = cs["per_chain"][unit]
    assert u["ended"] and u.get("forfeit") is True and not u.get("pending_judge")
    (el,) = u["elements"]
    assert el["score"] == 0 and el["outcome"] == "forfeit" and el["id"].endswith("-jladder")
    assert cs["unit_classes"]["forfeited"] == 1
    assert "forfeited 1" in chains.unit_classes_text(cs["unit_classes"])
    fs = forfeit45.applied("toy", {1: frows})
    assert [(f["case_id"], f["kind"]) for f in fs] == [(_case_of(rows, unit), "unplaced")]
    assert forfeit45.note(fs) == (f"1 job counted as 0: {_case_of(rows, unit)}, "
                                  "the judge could not fit the session into its context, also on a second pass")


def test_e2b_no_forfeited_class_key_without_a_forfeit(prof, folder):
    cs, _ = _board(prof, _placed(prof))
    assert "forfeited" not in cs["unit_classes"]
    assert chains.unit_classes_text(cs["unit_classes"]) == chains.unit_classes_text(
        {k: v for k, v in cs["unit_classes"].items() if k in chains.UNIT_CLASSES})


def test_e3_the_other_units_and_the_points_do_not_move(prof, folder):
    unit = _units(_placed(prof))[0]
    rows = _placed(prof, drop=(unit,))
    before, _ = _board(prof, _placed(prof))
    _write(folder, [_record(folder, rows, unit)])
    after, _ = _board(prof, rows)
    b, a = _elements(before), _elements(after)
    assert {k: v for k, v in b.items() if k != unit} == {k: v for k, v in a.items() if k != unit}
    assert a[unit][0][1] == 0.0 and b[unit][0][1] > 0.0
    assert after["points"] < before["points"]


def test_e4_a_record_for_a_placed_unit_changes_nothing(prof, folder):
    rows = _placed(prof)
    unit = _units(rows)[0]
    before, _ = _board(prof, rows)
    _write(folder, [_record(folder, rows, unit)])
    after, frows = _board(prof, rows)
    assert _elements(before) == _elements(after) and before["points"] == after["points"]
    assert not any(r.get(forfeit45.ROW_KEY) for r in frows)
    assert "forfeited" not in after["unit_classes"]


# ------------------------------------------------------------------ E5 declare
@pytest.fixture
def declare_env(prof, folder, monkeypatch):
    """declare() on the pilot rows with one unit unplaced; the rung check complete unless a test says otherwise."""
    unit = _units(_placed(prof))[0]
    rows = _placed(prof, drop=(unit,))
    monkeypatch.setattr(forfeit45, "missing_reason", lambda *a, **k: None)       # no MISSING job: pending only
    monkeypatch.setattr(report, "board_view", lambda label, cfg, raw=False: (copy.deepcopy(rows), {}))
    monkeypatch.setattr(report, "_tier_profile", lambda cfg: prof)
    state = {"checked": list(RL.flat(RL.load()))}
    monkeypatch.setattr(RL, "load_check", lambda *a, **k: {"cells": {}, "checked": list(state["checked"])})
    return unit, rows, state


def test_e5_declare_by_unit_id(declare_env, folder):
    unit, rows, state = declare_env
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "x", CFG)
    assert rc == 1 and "--after-rejudge" in line and not (folder / forfeit45.FILENAME).exists()
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "", CFG, after_rejudge=True)
    assert rc == 1 and "--reason" in line
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "the session does not fit", CFG, after_rejudge=True,
                                 now="2026-12-17T00:00:00+00:00")
    assert rc == 0, line
    (rec,) = json.loads((folder / forfeit45.FILENAME).read_text(encoding="utf-8"))
    assert rec["kind"] == "unplaced" and rec["unit"] == unit and rec["case_id"] == _case_of(rows, unit)
    assert rec["part"] == PART and rec["repeat"] == 1 and rec["attempts"] == [] and rec["model"] == "toy"
    # a second declare (by unit id or by row case id) is refused
    assert forfeit45.declare(folder, "toy", unit, 1, "again", CFG, after_rejudge=True)[0] == 1
    assert forfeit45.declare(folder, "toy", _case_of(rows, unit), 1, "again", CFG, after_rejudge=True)[0] == 1
    # undo by unit id removes it
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "", CFG, undo=True)
    assert rc == 0 and json.loads((folder / forfeit45.FILENAME).read_text(encoding="utf-8")) == []


def test_e5_declare_by_the_row_case_id_and_undo_by_it(declare_env, folder):
    unit, rows, _ = declare_env
    case = _case_of(rows, unit)
    assert forfeit45.declare(folder, "toy", case, 1, "x", CFG, after_rejudge=True)[0] == 0
    assert forfeit45.declare(folder, "toy", case, 1, "", CFG, undo=True)[0] == 0


def test_e5_declare_refuses_a_placed_unit(prof, folder, monkeypatch):
    rows = _placed(prof)
    unit = _units(rows)[0]
    monkeypatch.setattr(forfeit45, "missing_reason", lambda *a, **k: None)
    monkeypatch.setattr(report, "board_view", lambda label, cfg, raw=False: (copy.deepcopy(rows), {}))
    monkeypatch.setattr(report, "_tier_profile", lambda cfg: prof)
    monkeypatch.setattr(RL, "load_check", lambda *a, **k: {"cells": {}, "checked": list(RL.flat(RL.load()))})
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "x", CFG, after_rejudge=True)
    assert rc == 1 and "not MISSING" in line and not (folder / forfeit45.FILENAME).exists()


def test_e5_declare_refuses_while_the_rung_check_is_incomplete(declare_env, folder):
    unit, _, state = declare_env
    state["checked"] = state["checked"][:-1]
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "x", CFG, after_rejudge=True)
    assert rc == 1 and not (folder / forfeit45.FILENAME).exists()


# ------------------------------------------------------------------ E6 another kind on file
def test_e6_a_no_answer_forfeit_still_applies_beside_an_unplaced_one(prof, folder):
    unit = _units(_placed(prof))[0]
    rows = _placed(prof, drop=(unit,))
    other = {"case_id": "CODE-x-1", "repeat": 1, "turn": None, "category": "coding", "grade": "error",
             "response": "", "finish_reason": "error", "model_label": "toy",
             "error": "transport failure: no data event for 600s, only keep-alive comments"}
    _write(folder, [
        {"model": "toy", "case_id": "CODE-x-1", "repeat": 1, "reason": "never answered", "declared": "d",
         "attempts": [{"ts": "t", "detail": "e"}] * 5},
        _record(folder, rows, unit)])
    fail = lambda r: {**r, forfeit45.ROW_KEY: True, "grade": "fail"}      # noqa: E731
    mine = [r for r in rows if r.get("case_id") == _case_of(rows, unit)]
    out = forfeit45.apply("toy", [other] + mine, frozenset(), fail, unplaced=lambda rs, rec: True)
    assert out[0].get(forfeit45.ROW_KEY) and out[0]["grade"] == "fail"
    assert all(r.get(forfeit45.ROW_KEY) for r in out[1:])
    # the old record (no kind) is a no-answer one and reads as before
    assert forfeit45.kind_of({"model": "toy", "case_id": "x"}) == forfeit45.NO_ANSWER


# ------------------------------------------------------------------ E7 nothing else moves
def test_e7_no_other_part_or_flat_score_reads_the_forfeited_rows(prof, folder):
    unit = _units(_placed(prof))[0]
    rows = _placed(prof, drop=(unit,))

    def stats(with_record):
        _write(folder, [_record(folder, rows, unit)] if with_record else [])
        rs = report.board_filter("toy", CFG, rows=config.dedupe_rows(copy.deepcopy(rows)))
        rs = report._forfeit_rows("toy", rs, CFG)
        s = report.stats_from_tier_rows("toy", CFG, prof, {1: rs}, {}, None)
        return s["chain_stats"], {k: v for k, v in s.items() if k != "chain_stats"}

    cs0, rest0 = stats(False)
    cs1, rest1 = stats(True)
    assert {k: v for k, v in cs0.items() if k != PART} == {k: v for k, v in cs1.items() if k != PART}
    assert [f["kind"] for f in rest1.pop("forfeits")] == ["unplaced"] and "forfeits" not in rest0
    assert json.dumps(rest0, sort_keys=True, default=str) == json.dumps(rest1, sort_keys=True, default=str)


# ------------------------------------------------------------------ E8 the placement pass names the cause
class _Res:
    def __init__(self, text):
        self.response_text = text


class _FakeJudge:
    """A judge client: answers 'none' to every pair, but a prompt holding ``bad`` does not fit its context."""
    thinking = False
    concurrency = 1
    deadline = None

    def __init__(self, bad, error=None):
        self.bad, self.error = bad, error

    def chat(self, messages, **kw):
        if any(self.bad in m["content"] for m in messages):
            raise self.error or RequestRejected(400, "The prompt does not fit the context (n_ctx 32768)")
        return _Res('{"better": "none", "reason": "alike"}')


def _synthetic():
    def lad(tag):
        turns = [f"{tag} user turn {i + 1}" for i in range(9)]
        rungs = {str(k): {"replies": [f"{tag} R{k} reply {i + 1} " + "x" * (10 * k) for i in range(9)],
                          "users": turns, "sha": None, "fails": [],
                          "source": {"model_id": f"rung-model-{k}"} if k < 4 else {"key": "reference"}}
                 for k in RL.RUNGS}
        for r in rungs.values():
            r["sha"] = RL.anchor_sha(r["replies"])
        cand = {"rungs": rungs}
        cand["ladder_sha"] = RL.ladder_sha_of(cand)
        return {"system": f"You are playing {tag}.", "turns": turns, "candidates": {"standard": cand},
                "order": ["standard"]}
    cards = {"C1": lad("C1"), "C2": lad("C2")}
    units = [{"card": c, "users": list(cards[c]["turns"]), "seed": 1, "model": "subject-model",
              "replies": [f"subject {c} reply {i} " + "y" * 22 for i in range(9)], "unit": f"{c}-u"}
             for c in cards]
    chk = {"cells": {f"{fk}|{ax}": {"usable": True} for fk in RL.flat(cards) for ax in RL.AXES},
           "checked": list(RL.flat(cards))}
    return cards, units, chk


def _pass(judge_client, cards, units, chk):
    stats = {}
    judge = rpladder_run.make_judge_fn(judge_client, stats)
    cache = RL.VerdictCache(None)
    res = RL.place_units(units, cards, judge, cache, judge_model="j", check=chk, windows_used=(1, 3))
    ov = rpladder_run.overflow_units(units, res, cards, cache, "j", chk, (1, 3), None,
                                     stats.get("overflow_keys") or set())
    return res, ov, stats, cache


def test_e8_a_unit_pending_only_for_the_judge_context_is_named(caplog):
    cards, units, chk = _synthetic()
    with caplog.at_level(logging.WARNING):
        res, ov, stats, cache = _pass(_FakeJudge("subject C2 reply"), cards, units, chk)
    assert res["C1-u"]["complete"] and not res["C2-u"]["complete"]
    assert list(ov) == ["C2-u"] and ov["C2-u"] >= 1
    assert stats["errors"] >= 1 and stats["overflow_keys"]
    assert not cache.d.keys() & stats["overflow_keys"]          # nothing was written for the failed prompts
    assert "does not fit the context" in caplog.text            # the judge call's own warning line stays as it is


def test_e8_a_unit_pending_on_another_failure_is_not_named():
    cards, units, chk = _synthetic()
    res, ov, stats, _ = _pass(_FakeJudge("subject C2 reply", error=TimeoutError("read timed out")), cards, units, chk)
    assert not res["C2-u"]["complete"] and ov == {} and not stats.get("overflow_keys")


def test_e8_summary_names_the_units():
    out = {"labels": {"m": {"placed": 11, "pending": 1, "positions": {"a": 2.0},
                            "overflow_units": {"u-1": 3}}}, "calls": 5, "errors": 3, "unparsable": 0}
    lines = rpladder_run.summary_lines(out)
    assert "m: placed 11, pending 1, mean position 2.00" in lines
    assert any("u-1" in ln and "context" in ln for ln in lines)
    assert lines[-1] == "judge calls 5; errors 3; unparsable 0"


# ------------------------------------------------------------------ the record belongs to the answers it was declared for
def test_s1_a_rerun_with_new_replies_waits_for_the_judge_again(prof, folder):
    unit = _units(_placed(prof))[0]
    rows = _placed(prof, drop=(unit,))
    _write(folder, [_record(folder, rows, unit)])
    assert _board(prof, rows)[0]["per_chain"][unit]["forfeit"] is True
    later = _rerun(rows, unit)
    cs, frows = _board(prof, later)
    u = cs["per_chain"][unit]
    assert u["pending_judge"] and not u["ended"] and not u.get("forfeit") and cs["pending_judge"] == 1
    assert not any(r.get(forfeit45.ROW_KEY) for r in frows)
    assert forfeit45.applied("toy", {1: frows}) == []              # report.json forfeits / the note do not name it
    assert forfeit45.note(forfeit45.applied("toy", {1: frows})) is None


def test_s2_new_replies_that_get_placed_count(prof, folder):
    unit = _units(_placed(prof))[0]
    rows = _placed(prof, drop=(unit,))
    _write(folder, [_record(folder, rows, unit)])
    cs, frows = _board(prof, _rerun(rows, unit, prof))
    u = cs["per_chain"][unit]
    assert u["ended"] and not u.get("forfeit") and u["elements"][0]["outcome"] == "pass" and u["elements"][0]["score"] > 0
    assert forfeit45.applied("toy", {1: frows}) == []


def test_s2b_a_record_without_the_hash_never_applies(prof, folder):
    unit = _units(_placed(prof))[0]
    rows = _placed(prof, drop=(unit,))
    rec = _record(folder, rows, unit)
    del rec["anchor_sha"]
    _write(folder, [rec])
    cs, frows = _board(prof, rows)
    assert cs["per_chain"][unit]["pending_judge"] and not any(r.get(forfeit45.ROW_KEY) for r in frows)


# ------------------------------------------------------------------ only a unit that waits for the judge
@pytest.mark.parametrize("how", ["empty", "ran_out", "degenerate", "refusal", "filtered"])
def test_s3_a_unit_the_board_decides_without_the_judge_is_not_unplaced(prof, folder, monkeypatch, how):
    unit = _units(_placed(prof))[0]
    rows = _mark(_placed(prof), unit, how)
    cs, frows = _board(prof, rows)
    u = cs["per_chain"][unit]
    # what the board does with it without any record: decided (ended) or held for the filter (pending)
    assert (not u["ended"]) if how == "filtered" else u["ended"]
    assert not u.get("pending_judge")
    mine = [r for r in rows if (r.get("chain") or {}).get("id") == unit]
    assert chains.ladder_state(mine, prof) == ("filtered" if how == "filtered" else "decided")
    assert not chains.ladder_unplaced(mine, prof)
    # a record on file never applies and is never listed
    _write(folder, [_record(folder, rows, unit)])
    cs2, frows2 = _board(prof, rows)
    assert _elements(cs2) == _elements(cs) and not any(r.get(forfeit45.ROW_KEY) for r in frows2)
    assert forfeit45.applied("toy", {1: frows2}) == []
    # declare refuses it with a plain reason
    (folder / forfeit45.FILENAME).unlink()
    forfeit45._CACHE.clear()
    monkeypatch.setattr(forfeit45, "missing_reason", lambda *a, **k: None)
    monkeypatch.setattr(report, "board_view", lambda label, cfg, raw=False: (copy.deepcopy(rows), {}))
    monkeypatch.setattr(report, "_tier_profile", lambda cfg: prof)
    monkeypatch.setattr(RL, "load_check", lambda *a, **k: {"cells": {}, "checked": list(RL.flat(RL.load()))})
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "x", CFG, after_rejudge=True)
    assert rc == 1 and "nothing to forfeit" in line or "filter" in line
    assert not (folder / forfeit45.FILENAME).exists()


def test_s3b_a_pending_unit_is_unplaced(prof):
    unit = _units(_placed(prof))[0]
    rows = _placed(prof, drop=(unit,))
    mine = [r for r in rows if (r.get("chain") or {}).get("id") == unit]
    assert chains.ladder_state(mine, prof) == "pending" and chains.ladder_unplaced(mine, prof)
    placed = [r for r in _placed(prof) if (r.get("chain") or {}).get("id") == unit]
    assert chains.ladder_state(placed, prof) == "placed"


# ------------------------------------------------------------------ declare again after a re-run
def test_declare_again_replaces_a_record_for_other_answers(declare_env, folder, monkeypatch):
    unit, rows, _ = declare_env
    assert forfeit45.declare(folder, "toy", unit, 1, "first", CFG, after_rejudge=True,
                             now="2026-12-17T00:00:00+00:00")[0] == 0
    (old,) = json.loads((folder / forfeit45.FILENAME).read_text(encoding="utf-8"))
    assert old["anchor_sha"] == _sha(rows, unit)
    # the same answers: a duplicate, refused exactly like the flat kinds
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "again", CFG, after_rejudge=True)
    assert rc == 1 and "already on record" in line
    # the session was re-run (new replies, not placed): the record is replaced, not refused
    later = _rerun(rows, unit)
    monkeypatch.setattr(report, "board_view", lambda label, cfg, raw=False: (copy.deepcopy(later), {}))
    rc, line = forfeit45.declare(folder, "toy", unit, 1, "second", CFG, after_rejudge=True,
                                 now="2026-12-18T00:00:00+00:00")
    assert rc == 0 and line.startswith("forfeit replaced")
    (new,) = json.loads((folder / forfeit45.FILENAME).read_text(encoding="utf-8"))
    assert new["anchor_sha"] == _sha(later, unit) != old["anchor_sha"]
    assert new["declared"] == "2026-12-18T00:00:00+00:00" and new["reason"] == "second"


# ------------------------------------------------------------------ the named line, through the real logging call
def test_the_named_line_is_exactly_what_the_ops_tool_parses(caplog):
    import re
    cards, units, chk = _synthetic()
    stats = {}
    judge = rpladder_run.make_judge_fn(_FakeJudge("subject C2 reply"), stats)
    cache = RL.VerdictCache(None)
    res = RL.place_units(units, cards, judge, cache, judge_model="j", check=chk, windows_used=(1, 3))
    with caplog.at_level(logging.WARNING, logger="crucibleforge.rpladder_run"):
        ov = rpladder_run.name_overflow("lab", units, res, cards, cache, "j", chk, (1, 3), None,
                                        stats["overflow_keys"])
    n = ov["C2-u"]
    lines = [r.getMessage() for r in caplog.records if "pending only because" in r.getMessage()]
    assert lines == [f"ladder: lab/C2-u pending only because {n} judge prompt(s) do not fit the judge's context"]
    m = re.search(r"ladder: (\S+?)/(\S+) pending only because (\d+) judge prompt", lines[0])
    assert m.groups() == ("lab", "C2-u", str(n))
