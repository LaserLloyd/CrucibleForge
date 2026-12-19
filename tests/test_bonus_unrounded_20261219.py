"""The Code and Chat bonus counts the pack points earned, unrounded (F7): the card's value minus its standard value
(P - T1), never the section score rounded to 0.1 (S) minus the unrounded standard."""
import pytest

from crucibleforge import headline as H
from crucibleforge import report, resolution45
from crucibleforge import totals45 as T
from test_board_fixb import PROF, _stats, write_passing_marks


def _run(tmp_path, monkeypatch, work, chat=(9.0, 9.0), ladder=None, rtr=None):
    """One model through _apply_segments45 with the headline set the way summarize sets it: P = the card value,
    S = round(P, 1), T1 = the standard. ``work`` / ``chat`` = (P, T1). ``ladder`` = an extra scored ladder set."""
    write_passing_marks(tmp_path)
    monkeypatch.setattr(report, "results_dir", lambda: tmp_path)
    if rtr is not None:
        monkeypatch.setattr(report, "run_to_run_result", lambda: rtr)
    st = _stats(0.0, 0.0)
    m = st["m1"]
    hl = m["headline"]
    for key, (p, t1) in (("work", work), ("chat", chat)):
        hl["P"][key], hl["S"][key], hl["T1"][key] = p, round(p, 1), t1
    # the part c1_implied holds the ladder points above its standard (so the segment split has a home)
    lad = m["scorecard"]["ladder"]["work"]["c1_implied"]
    lad.update({"max": 1.0, "points": 1.0})
    if ladder:
        lad["sets"] = [{"n": 1, "points": ladder, "share": 1.0, "state": "scored"}]
    report._apply_segments45(["m1"], st, PROF, None)
    return st["m1"]


def _kinds(m, sec):
    return [p["kind"] for p in m["totals45"][sec]["packs"]]


def test_1_no_pack_just_under_a_step_has_no_bonus(tmp_path, monkeypatch):
    m = _run(tmp_path, monkeypatch, (7.96, 7.96))
    tb = m["segments45"]
    assert tb["code"]["pack_points"] == 0 and tb["code"]["pack_sources"]["ladder"] == 0
    t = m["totals45"]["code"]
    assert t["bonus"] == 0 and t["total"] == t["standard"] and "other" not in _kinds(m, "code")


def test_2_real_points_are_counted_exactly(tmp_path, monkeypatch):
    m = _run(tmp_path, monkeypatch, (8.43, 7.93), ladder=0.5)
    sec = m["segments45"]["code"]
    src = sec["pack_sources"]
    assert src["ladder"] == pytest.approx(0.5, abs=1e-6)
    # engine and Fixes packs, if the fixture's parts open any, come on top; the sum is the section's bonus
    assert sec["pack_points"] == pytest.approx(src["ladder"] + src["engine"] + src["fixes"] + src["chat_packs"], abs=1e-4)
    listed = sum(p["points"] for p in m["totals45"]["code"]["packs"] if p["kind"] != "other")
    assert sec["pack_points"] == pytest.approx(listed, abs=1e-4)


def test_3_a_small_pack_earned_is_not_rounded_away(tmp_path, monkeypatch):
    m = _run(tmp_path, monkeypatch, (8.03, 8.00), ladder=0.03)
    assert m["segments45"]["code"]["pack_points"] == pytest.approx(0.03, abs=1e-6)
    assert m["totals45"]["code"]["bonus"] == pytest.approx(0.03, abs=1e-6)


def test_4_totals_and_order_follow_the_true_bonus(tmp_path, monkeypatch):
    a = _run(tmp_path, monkeypatch, (7.96, 7.96))          # no pack, the old code gave it 0.04
    b = _run(tmp_path, monkeypatch, (8.03, 8.00))          # 0.03 earned, the old code gave it 0
    # _apply_segments45 already applies the totals: never apply them a second time
    assert b["headline"]["sort"] - a["headline"]["sort"] == pytest.approx(0.03, abs=1e-6)
    assert a["totals45"]["overall"]["bonus"] == 0
    assert b["totals45"]["overall"]["bonus"] == pytest.approx(0.03, abs=1e-6)
    # identical standard points in the two models: the one that earned a pack ranks above the one that did not
    assert b["headline"]["sort"] > a["headline"]["sort"]


def test_5_no_pack_point_means_no_pack_noise_in_the_range(tmp_path, monkeypatch):
    rtr = {"n": {}, "by_model": {}, "pooled": {"code_packs": 0.35, "chat_packs": 0.5},
           "pooled_df": {"code_packs": 4, "chat_packs": 4}, "pooled_by": {"code_packs": ["x"], "chat_packs": ["x"]}}
    m = _run(tmp_path, monkeypatch, (7.96, 7.96), rtr=rtr)
    t = m["totals45"]["code"]
    assert t["accuracy"]["half"] == t["standard_accuracy"]["half"]
    assert "no pack points, so no pack noise" in t["accuracy"]["basis"]
    assert t["bonus"] == 0
    ov = m["totals45"]["overall"]
    assert T.pack_sd(ov["accuracy"], ov["standard_accuracy"]) == 0.0
    # the same model with an earned pack does carry the pooled spread
    m2 = _run(tmp_path, monkeypatch, (8.03, 8.00), rtr=rtr)
    t2 = m2["totals45"]["code"]
    assert t2["accuracy"]["half"] > t2["standard_accuracy"]["half"]


@pytest.mark.parametrize("work,ladder", [((7.96, 7.96), None), ((8.43, 7.93), 0.5), ((8.03, 8.00), 0.03)])
def test_6_single_run_rows_carry_no_other_pack_points_line(tmp_path, monkeypatch, work, ladder):
    # F7 residue; the replicated rows' own "other pack points" line (F6) stays
    m = _run(tmp_path, monkeypatch, work, ladder=ladder)
    sec = m["segments45"]["code"]
    assert "other" not in _kinds(m, "code") and not sec.get("pack_points_unassigned")
    assert sum(g.get("pack_points") or 0.0 for g in sec["segments"].values()) == pytest.approx(sec["pack_points"], abs=1e-4)
    assert sum(sec["pack_sources"].values()) == pytest.approx(sec["pack_points"], abs=1e-4)


def test_7_replicate_path_reads_the_exact_per_run_points(tmp_path, monkeypatch):
    runs = []
    for work in ((7.96, 7.96), (8.03, 8.00)):
        m = _run(tmp_path, monkeypatch, work)
        m["measured"] = report.seg45_measured(m)
        runs.append(resolution45.report_points({"measured": m["measured"]})["code_packs"])
    assert runs == [pytest.approx(0.0, abs=1e-6), pytest.approx(0.03, abs=1e-6)]
    m = _run(tmp_path, monkeypatch, (7.96, 7.96))
    rtr = {"n": {"m1": {"code_packs": 2, "code": 2}}, "means": {"m1": {"code_packs": sum(runs) / 2, "code": 5.0}},
           "ranges": {}}
    report._replicate_means45("m1", m, rtr)
    assert m["segments45"]["code"]["pack_points"] == pytest.approx(0.015, abs=1e-6)


def test_8_a_headline_without_p_raises_with_label_and_key(tmp_path, monkeypatch):
    write_passing_marks(tmp_path)
    monkeypatch.setattr(report, "results_dir", lambda: tmp_path)
    st = _stats()
    del st["m1"]["headline"]["P"]
    with pytest.raises(ValueError) as e:
        report._apply_segments45(["m1"], st, PROF, None)
    assert "m1" in str(e.value) and "work" in str(e.value)


def test_9_ladder_step_points_unit():
    assert T.ladder_step_points(8.43, 7.93) == pytest.approx(0.5)
    assert T.ladder_step_points(7.96, 7.96) == 0
    assert T.ladder_step_points(None, 7.0) == 0 and T.ladder_step_points(7.0, None) == 0
    assert T.ladder_step_points(7.9, 7.96) == 0


def test_10_guard_the_display_rounding_stays():
    """Passes before and after: summarize keeps S rounded to one decimal for printing and P unrounded."""
    card = {"work": 7.96, "chat": 9.04, "total": 17.0, "units": "points", "t1": {"work": 7.96, "chat": 9.04}}
    out = H.summarize(card, None, PROF)
    assert out["S"]["work"] == 8.0 and out["P"]["work"] == 7.96
    assert out["S"]["chat"] == 9.0 and out["P"]["chat"] == 9.04
