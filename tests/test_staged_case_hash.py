"""A staged pack case is stamped like the live one: going live must not orphan the rows made while it was staged."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from crucibleforge import config, digestcache, gen, ladder, version

# the default case table is the shipping one, read from the live ladder
pytestmark = [pytest.mark.shipping_default, pytest.mark.live_ladder]

#: one set per staged pack: (part, set number)
STAGED = [("work/c1_implied", 3), ("chat/h6_know", 4), ("chat/h6_know", 5), ("work/c2_trace", 3),
          ("work/c3_fix", 4)]
#: {case id: [case revision, grading revision]} of the default (non-staged) cases, as computed on the tree this
#: change left. Pinned by id: a staged set that goes live ADDS ids and leaves these as they are
PINS = Path(__file__).parent / "fixtures" / "default_case_table.json"


@pytest.fixture(autouse=True)
def _no_render_cache(monkeypatch):
    """Render every time: a cached digest (in memory, or the on-disk cache the variable names) would hide an edit
    made to a family in the test."""
    monkeypatch.setattr(gen, "_MAT_CACHE_ON", [False])
    monkeypatch.setenv(digestcache.ENV, "off")


def _stamps(tmp_path, part, n, status):
    """{id: (case revision, generation view, grading revision)} of one set file, copied with ``status``."""
    root = tmp_path / status / "ladder"
    (root / part).mkdir(parents=True, exist_ok=True)
    spec = json.loads((config.CASES_DIR / "ladder" / part / f"set-{n}.json").read_text(encoding="utf-8"))
    spec.pop("staged", None)
    spec["status"] = status
    (root / part / f"set-{n}.json").write_text(json.dumps(spec), encoding="utf-8")
    loaded = ladder.inline_cases(dirs=[root])
    assert loaded and all(bool(c.get("ladder_staged")) is (status == "staged") for c in loaded)
    table = version.case_table(cases_dir=tmp_path / status, ladder_dirs=[root])
    return {c["id"]: (table[c["id"]]["case"], version.generation_view(c), table[c["id"]]["grading"])
            for c in loaded}


@pytest.mark.parametrize("part,n", STAGED)
def test_a_staged_case_keeps_its_revision_when_it_goes_live(tmp_path, part, n):
    staged = _stamps(tmp_path, part, n, "staged")
    assert staged == _stamps(tmp_path, part, n, "live")


def _pin_problems(table: dict, default_ids: set, pins: dict) -> list[str]:
    """What moved against the pins: a pinned case that left the default set, or one whose revision changed."""
    out = [f"{i}: no longer a default case" for i in sorted(set(pins) - default_ids)]
    out += [f"{i}: {pins[i]} -> {[table[i]['case'], table[i]['grading']]}" for i in sorted(set(pins) & default_ids)
            if [table[i]["case"], table[i]["grading"]] != pins[i]]
    return out


def test_the_default_case_table_is_unchanged():
    ids = {c["id"] for c in config.load_cases() if not c.get("ladder_staged")}
    assert _pin_problems(version.case_table(), ids, json.loads(PINS.read_text(encoding="utf-8"))) == []


def test_the_pins_allow_added_ids_and_still_catch_a_change_or_a_loss():
    pins = {"a": ["1", "2"], "b": ["3", "4"]}
    table = {k: {"case": v[0], "grading": v[1]} for k, v in {**pins, "went-live": ["5", "6"]}.items()}
    assert _pin_problems(table, {"a", "b", "went-live"}, pins) == []
    assert _pin_problems(table, {"a", "went-live"}, pins) == ["b: no longer a default case"]
    moved = {**table, "a": {"case": "9", "grading": "2"}}
    assert _pin_problems(moved, {"a", "b"}, pins) == ["a: ['1', '2'] -> ['9', '2']"]
    assert len(json.loads(PINS.read_text(encoding="utf-8"))) == 570


def test_a_changed_task_text_still_changes_a_staged_revision(tmp_path, monkeypatch):
    part, n = "chat/h6_know", 4
    before = _stamps(tmp_path, part, n, "staged")
    family = gen.get("onestore")
    render = family.materialize

    def edited(*a, **kw):
        out = render(*a, **kw)
        return {**out, "prompt": out["prompt"] + " One more sentence."}

    monkeypatch.setattr(family, "materialize", edited)
    after = _stamps(tmp_path, part, n, "staged")
    assert all(after[i][0] != before[i][0] for i in before)
    assert after == _stamps(tmp_path, part, n, "live")     # the edited text too is stamped alike either way
