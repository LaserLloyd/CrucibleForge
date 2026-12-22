"""A GPU lease that ended on the rig is noticed, and the next load takes a new one instead of running without."""
from __future__ import annotations

import pytest
from _fakerig import FakeRig

from crucibleforge import studioforge
from crucibleforge.providers import Provider

MID = "pub/subject/model-Q8_0"


@pytest.fixture
def held(monkeypatch):
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID]) as rig:
        prov = Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="", lease=True,
                        lease_devices=[0, 1], exact_on_lease=True, target_slots=4, kv_cache_type="q8_0")
        prov.switch_model(MID, 16384)
        yield rig, prov


def test_a_standing_lease_is_kept(held):
    rig, prov = held
    lease = prov._lease
    assert prov._touch_lease_once(lease) is True and prov._lease is lease


def test_a_lost_lease_is_dropped_and_taken_again_before_the_reload(held, caplog):
    rig, prov = held
    old = prov._lease["_lease_id"]
    rig.leases.clear()                      # idled out on the rig; the model went with it
    rig.loaded.clear()
    assert prov._touch_lease_once(prov._lease) is False
    assert prov._lease is None and "is gone from the rig" in caplog.text
    prov.switch_model(MID, 16384)
    assert prov._lease["_lease_id"] != old and list(rig.leases) == [prov._lease["_lease_id"]]


def test_an_unreadable_rig_is_not_a_lost_lease(held, monkeypatch):
    rig, prov = held
    lease = prov._lease

    def down(*a, **k):
        raise studioforge.StatusUnavailable("no answer")
    monkeypatch.setattr(studioforge, "_mgmt", down)
    assert prov._touch_lease_once(lease) is True and prov._lease is lease


def test_a_lease_lost_while_the_model_loads_is_taken_again(monkeypatch):
    """The keepalive drops the lease in the middle of a load: one more try under a new lease, never a load without."""
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID]) as rig:
        prov = Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="", lease=True,
                        lease_devices=[0, 1], exact_on_lease=True, target_slots=4, kv_cache_type="q8_0")
        real, lost = studioforge.wait_ready, []

        def wait(*a, **k):
            if not lost:
                lost.append(1)
                rig.leases.clear()
                prov._touch_lease_once(prov._lease)
            return real(*a, **k)
        monkeypatch.setattr(studioforge, "wait_ready", wait)
        prov.switch_model(MID, 16384)
        assert prov._lease and list(rig.leases) == [prov._lease["_lease_id"]]
        assert not rig.calls("POST", "/load-recommended") and len(rig.calls("POST", "/load")) == 1


def test_a_late_touch_of_an_old_lease_keeps_the_keepalive_of_the_new_one(held):
    rig, prov = held
    old = dict(prov._lease, _lease_id="gone")
    assert prov._touch_lease_once(old) is True and prov._lease is not None


def test_a_model_that_came_up_after_its_lease_ended_is_unloaded_at_the_end(monkeypatch):
    """The lease ends late in the load and somebody else takes the cards: the retry is refused, and the model this
    run loaded must not stay on them."""
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID]) as rig:
        prov = Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="", lease=True,
                        lease_devices=[0, 1], exact_on_lease=True, target_slots=4, kv_cache_type="q8_0",
                        wait_busy_s=0.0)
        before = prov.snapshot()
        real = Provider._remember_plan

        def remember(self, model_id, live=None):
            real(self, model_id, live=live)
            rig.leases.clear()
            prov._touch_lease_once(prov._lease)
            rig.leases["x"] = {"id": "x", "holder": "other", "devices": [0, 1], "model_ids": []}
        monkeypatch.setattr(Provider, "_remember_plan", remember)
        with pytest.raises(studioforge.StudioForgeError):
            prov.switch_model(MID, 16384)
        assert MID in rig.loaded
        prov.restore(before)
        assert MID not in rig.loaded


def test_no_width_is_asked_for_after_the_lease_ended(monkeypatch):
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID], max_slots=2) as rig:
        prov = Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="", lease=True,
                        lease_devices=[0, 1], exact_on_lease=True, target_slots=4, kv_cache_type="q8_0")
        real, seen = studioforge._mgmt, []

        def mgmt(method, base, key, hdrs, path, **kw):
            out = real(method, base, key, hdrs, path, **kw)
            if path.endswith("/load"):
                seen.append((kw["json"]["parallel"], bool(rig.leases)))
                if len(seen) == 1:
                    rig.leases.clear()
                    prov._touch_lease_once(prov._lease)
            return out
        monkeypatch.setattr(studioforge, "_mgmt", mgmt)
        prov.switch_model(MID, 16384)
        assert seen == [(4, True), (4, True), (3, True), (2, True)]
