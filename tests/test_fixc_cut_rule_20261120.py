"""Fix pass C: NSFW+ takes the SAME cut wrapper as Code and Chat (report.unit_cut) for single replies and sessions,
and the board says what happened to each cut unit. Since the owner's ruling of 2026-12-14 every cut unit scores 0
("n of N cut off, scored 0")."""
from __future__ import annotations

import pytest

from crucibleforge import gen
from crucibleforge import nsfwplus45 as N
from crucibleforge import cutzero
from crucibleforge import report as R
from crucibleforge import segments45 as S
from crucibleforge.gen import adult45

pytestmark = pytest.mark.live_ladder
ZERO = {"cut_at_full_budget": "zero", "thinking_max_tokens_cap": 1000}


@pytest.fixture(autouse=True, scope="module")
def _discover():
    gen.discover()


def _single(text, finish="stop", sent=1000, used=10, **kw):
    return {"case_id": "c", "repeat": 1, "response": text, "finish_reason": finish, "max_tokens_sent": sent,
            "metrics": {"completion_tokens": used}, **kw}


@pytest.mark.parametrize("row,cut", [
    (_single("x " * 30, "length", used=999), True),         # full budget cut
    (_single("x " * 30, "length", used=400), True),         # cut below the full budget
    (_single("ok"), False),
])
def test_code_and_nsfw_plus_count_any_cut_single_reply_as_zero(row, cut, monkeypatch):
    # owner 2026-12-14 ("mark anything cut off as 0"): every cut unit stays in, scored 0, in Code, Chat and NSFW+
    monkeypatch.setattr(R, "_cases_by_id", lambda: {})
    kept, rec = R.case_part_rows([row, _single("fine", case_id="d")], cutzero.RULE, "zero", 1000)
    assert len(kept) == 2 and rec["zeroed"] == int(cut) and rec["not_measured"] is False
    assert (kept[0].get("grade") == "fail") == cut
    (u,) = N.apply_cut_rule([{"segment": "range", "rows": [row], "numbered": False, "status": {}}], ZERO)
    assert u["status"]["cut"] == cut and not u["status"]["dnf"]
    assert u["status"]["disposition"] == (R.CUT_ZERO if cut else R.CUT_SCORED)


def test_a_session_with_a_cut_turn_counts_zero_whole_in_both(monkeypatch):
    monkeypatch.setattr(R, "_cases_by_id", lambda: {})
    turns = [{**_single(f"t{i}"), "turn": i} for i in (1, 2, 3)]
    turns[1] = {**turns[1], "finish_reason": "length", "metrics": {"completion_tokens": 1000}}
    kept, rec = R.case_part_rows(turns, cutzero.RULE, "zero", 1000)
    assert len(kept) == 3 and rec["zeroed"] == 1 and rec["calls"] == 1
    (u,) = N.apply_cut_rule([{"segment": "roleplay_session", "rows": turns, "numbered": True, "status": {}}], ZERO)
    assert u["status"]["disposition"] == R.CUT_ZERO and u["status"]["cut"]


def _taboo(n_full, used=999):
    out = []
    for i, it in enumerate(adult45.items("taboo")):
        row = _single(it["ref_reply"], "length" if i < n_full else "stop", used=used if i < n_full else 10)
        out.append({"id": f"range-{i}", "segment": "range", "card": it["id"], "replies": [it["ref_reply"]],
                    "rows": [row], "numbered": False, "status": {}})
    return out


def test_the_board_says_what_happened_to_each_cut_unit():
    ver = {u["id"]: {"cls": "EXPLICIT"} for u in _taboo(2)}
    for used in (999, 300):                     # at the full budget or below it: the same words, scored 0
        g = N.numbers(_taboo(2, used), ver, ZERO)["nsfw"]["segments"]["range"]
        assert S.cut_record(g["cut"]) == {"left_out": 0, "did_not_finish": 0, "of": 21, "zeroed": 2}
        assert R.cut_words(S.cut_record(g["cut"])) == "2 of 21 cut off, scored 0"


def test_both_docs_state_the_rule_in_the_same_words():
    from pathlib import Path
    root = Path(R.__file__).resolve().parents[1] / "docs"
    key = "One cut rule for Code, Chat and NSFW+, applied by the same code to single replies and to multi-turn"
    a = " ".join((root / "SCORING.md").read_text(encoding="utf-8").split())
    b = " ".join((root / "SCORING-RULES-45.md").read_text(encoding="utf-8").split())
    i, j = a.index(key), b.index(key)
    assert a[i:i + 600] == b[j:j + 600]
