"""I-73 (2026-11-30): a model that sends an id as a list must get an error reply, never crash the run."""
from crucibleforge.gen import toolgap


def _world():
    for key in ("L3:t1", "L1:t1", "L2:t1"):
        try:
            return toolgap.World(toolgap.instance(key))
        except Exception:
            continue
    raise AssertionError("no toolgap instance could be built")


def test_a_list_as_reservation_id_is_a_bad_request_not_a_crash():
    w = _world()
    res = w.call("release", {"reservation_id": ["RS-1"]})
    assert res.get("error") == "BAD_REQUEST"
    assert w.calls[-1]["ok"] is False


def test_lists_in_other_id_fields_are_bad_requests():
    w = _world()
    for name, args in (("get_order", {"order_id": ["O-1"]}),
                       ("get_address", {"address_id": {"id": "A-1"}}),
                       ("ship", {"order_id": ["O-1"], "address_id": "A-1", "reservation_ids": [["RS-1"]], "idem": "k"})):
        res = w.call(name, args)
        assert "error" in res, (name, res)


def test_a_well_formed_unknown_id_still_answers_not_found():
    w = _world()
    assert w.call("release", {"reservation_id": "RS-999"}).get("error") == "NOT_FOUND"
