"""A pack level is a promise about order: ``ladder.states`` walks only the levels that exist, so a part that lacks a
level would open the one above it at once. In every part, a set of level L > 1 therefore needs a set of each lower
level beside it, and a live set needs live ones (a staged set is left out of a run and locks nothing)."""
from __future__ import annotations

import pytest

from crucibleforge import ladder

pytestmark = pytest.mark.live_ladder      # the real cases/ladder packs (conftest guard)


#: gaps older than this rule, as (part, set number, missing level): the three staged NSFW+ writing sets (levels 3 to 5)
#: have no level 2 beside them. Named one by one, so that no new gap gets in and a closed one is taken off the list.
KNOWN_GAPS = {("nsfw/nsfw_writing", 3, 2), ("nsfw/nsfw_writing", 4, 2), ("nsfw/nsfw_writing", 5, 2)}


def missing_levels():
    """[(part, set number, level missing below it)] over every set file that is staged or live."""
    parts: dict = {}
    for key, n, _path, spec in ladder._readable_sets(None, include_drafts=False):
        parts.setdefault(key, []).append((n, int(spec.get("level", n)), ladder.is_staged(spec)))
    assert parts, "no ladder sets found"
    out = []
    for key, sets in sorted(parts.items()):
        for n, level, staged in sets:
            below = {lv for _, lv, st in sets if staged or not st}
            out += [(key, n, lv) for lv in range(1, level) if lv not in below]
    return out


def test_every_pack_level_has_every_level_under_it():
    assert set(missing_levels()) == KNOWN_GAPS
