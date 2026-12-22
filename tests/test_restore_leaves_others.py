"""After a run the rig keeps what other programs loaded meanwhile: only this run's own models are unloaded."""
from __future__ import annotations

from _fakerig import FakeRig

from crucibleforge import studioforge
from crucibleforge.providers import Provider

MID, CHAT, LATER = "pub/subject/m-Q8_0", "pub/chat/m-Q8_0", "pub/embed/m-Q8_0"


def test_restore_unloads_only_what_this_run_loaded(monkeypatch):
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID, CHAT, LATER]) as rig:
        rig._put(CHAT, {"devices": [2]})
        prov = Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="", lease=True,
                        lease_devices=[0, 1], exact_on_lease=True, target_slots=4, kv_cache_type="q8_0")
        before = prov.snapshot()
        prov.switch_model(MID, 16384)
        rig._put(LATER, {"devices": [3]})               # another program's load, during the run
        prov.restore(before)
        assert set(rig.loaded) == {CHAT, LATER} and not rig.leases
        assert [r["path"].count(MID) for r in rig.calls("POST", "/unload")] == [1]     # by name, not by luck
        assert not [r for r in rig.calls("POST", "/unload") if LATER in r["path"]]


def test_our_model_in_use_by_somebody_is_left_loaded(caplog, monkeypatch):
    with FakeRig(models=[MID]) as rig:
        rig._put(MID, {"devices": [0]})
        rig.loaded[MID]["active_requests"] = 1
        prov = Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="")
        prov._plans, prov._own, prov._touched = {MID: {}}, {MID}, True
        monkeypatch.setattr(Provider, "_unload_own", lambda self, b, wait_idle_s, _f=Provider._unload_own: _f(self, b, 0))
        prov.restore([])
        assert MID in rig.loaded and "left loaded" in caplog.text
        rig.loaded[MID]["active_requests"] = 0
        prov.restore([])
        assert MID not in rig.loaded


def _prov(rig, **kw):
    return Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="", lease=True,
                    lease_devices=[0, 1], exact_on_lease=True, target_slots=4, kv_cache_type="q8_0", **kw)


def test_a_resident_somebody_else_loaded_and_this_run_only_used_stays(monkeypatch):
    """The run starts, another program loads the model, the run uses it as it is (the resident fast path)."""
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID]) as rig:
        prov = _prov(rig, use_resident=True)
        before = prov.snapshot()
        rig._put(MID, {"ctx_size": 16384, "parallel": 6, "devices": [2, 3]})
        prov.switch_model(MID, 16384)
        assert prov.loaded_plan_for(MID)["parallel"] == 6 and not rig.calls("POST", "/load")
        prov.restore(before)
        assert MID in rig.loaded and not rig.calls("POST", "/unload")


def test_our_model_evicted_and_loaded_again_by_somebody_else_stays(monkeypatch, caplog):
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID]) as rig:
        prov = _prov(rig)
        before = prov.snapshot()
        prov.switch_model(MID, 16384)
        rig.leases.clear()
        rig.loaded.clear()
        rig._put(MID, {"ctx_size": 65536, "parallel": 1, "devices": [2]})
        prov.restore(before)
        assert MID in rig.loaded and "somebody else's now" in caplog.text


def test_a_stopped_run_unloads_only_what_it_loaded(monkeypatch):
    from crucibleforge import stopflag
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID, CHAT]) as rig:
        prov = Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="", use_resident=True,
                        recommended_load=True)
        rig._put(CHAT, {"ctx_size": 16384, "parallel": 4, "devices": [2]})
        prov.switch_model(CHAT, 16384)              # used as it is
        prov._own.add(MID)                          # loaded by this run
        rig._put(MID, {"ctx_size": 16384, "parallel": 4, "devices": [0]})
        monkeypatch.setattr(stopflag, "ABORT", type("F", (), {"is_set": staticmethod(lambda: True)})())
        prov.restore([])
        assert set(rig.loaded) == {CHAT}


def test_one_unanswered_status_does_not_leave_our_model_loaded(monkeypatch):
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID]) as rig:
        prov = _prov(rig, use_resident=False)
        before = prov.snapshot()
        real, down = studioforge.loaded_plan, [1]

        def flaky(*a, **k):
            if down:
                down.pop()
                raise studioforge.StatusUnavailable("no answer")
            return real(*a, **k)
        monkeypatch.setattr(studioforge, "loaded_plan", flaky)
        prov.switch_model(MID, 16384)
        prov.restore(before)
        assert not rig.loaded


def test_our_model_loaded_again_by_another_client_in_the_same_shape_stays(monkeypatch):
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID]) as rig:
        prov = _prov(rig, use_resident=False)
        before = prov.snapshot()
        prov.switch_model(MID, 16384)
        rig.loaded[MID]["loaded_by"] = "somebody"
        prov._plans[MID]["loaded_by"] = "us"
        prov.restore(before)
        assert MID in rig.loaded
