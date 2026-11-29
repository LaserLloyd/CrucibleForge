"""I-73 (2026-11-30): a model that sends an id as a list must get an error reply, never crash the run.
The guard lives in the runner (outside the grader-stamp closure), so stored toolgap rows keep their stamp."""
import pytest

from crucibleforge import runner
from crucibleforge.gen import toolgap


def _session():
    s = toolgap.Session(toolgap.instance("L3:t1"))
    runner._guard_tool_types(s)
    return s


def test_without_the_guard_a_list_id_crashes():
    w = toolgap.World(toolgap.instance("L3:t1"))
    with pytest.raises(TypeError):
        w.call("release", {"reservation_id": ["RS-1"]})


def test_a_list_as_reservation_id_is_a_bad_request_not_a_crash():
    s = _session()
    out = s.step_reply('CALL release {"reservation_id": ["RS-1"]}')
    assert "BAD_REQUEST" in out
    assert s.world.calls[-1]["ok"] is False


def test_lists_in_other_id_fields_are_bad_requests():
    s = _session()
    for name, args in (("get_order", {"order_id": ["O-1"]}),
                       ("get_address", {"address_id": {"id": "A-1"}}),
                       ("ship", {"order_id": ["O-1"], "address_id": "A-1", "reservation_ids": [["RS-1"]], "idem": "k"})):
        assert "error" in s.world.call(name, args), name


def test_a_well_formed_unknown_id_still_answers_not_found():
    s = _session()
    assert s.world.call("release", {"reservation_id": "RS-999"}).get("error") == "NOT_FOUND"


def test_the_guard_is_applied_once():
    s = _session()
    first = s.world.call
    runner._guard_tool_types(s)
    assert s.world.call is first
