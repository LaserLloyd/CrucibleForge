"""The judge's exact load speaks as the holder of the lease it runs under.

Production, 2026-12-21/22: 11 times, 0.2 s after the ladder judge's model came up, StudioForge refused an unload with 409
``lease_conflict``. ``JudgeClient.load`` first lets the provider lease and load the judge (holder ``crucibleforge``),
then asks for the instance's slot ladder with ``X-SF-Client: crucibleforge-judge-<name>``, a name that does not hold
that lease. The client ignored the refusal and went on with the old slot count."""
from __future__ import annotations

import pytest
from _fakerig import FakeRig

from crucibleforge import studioforge
from crucibleforge.judge import JudgeClient
from crucibleforge.providers import Provider

MID = "pub/judge/judge-Q8_0"


def _provider(rig, **kw):
    return Provider(name="rig", type="studioforge", base_url=rig.base_url, api_key="", lease=True,
                    lease_devices=[0, 1], exact_on_lease=True, target_slots=9, kv_cache_type="q8_0",
                    restore_residents=False, **kw)


@pytest.fixture
def rig(monkeypatch):
    monkeypatch.setattr(studioforge, "READY_POLL_S", 0.01)
    with FakeRig(models=[MID]) as r:
        yield r


def _judge(rig, monkeypatch, parallel):
    from crucibleforge import judge as J
    prov = _provider(rig)
    monkeypatch.setattr(J, "get_provider", lambda cfg, name: prov)
    cand = {"provider": "rig", "model_id": MID, "context_length": 16384, "instance_name": "x",
            "instance_devices": [0, 1], "instance_parallel": parallel}
    return prov, JudgeClient({"judge": {}}, cand)


def test_ladder_judge_reload_is_accepted_by_the_rig(rig, monkeypatch):
    prov, jc = _judge(rig, monkeypatch, [6, 5])
    jc.load()
    assert prov._lease is not None
    unloads = rig.calls("POST", "/unload")
    assert unloads, "the lease came up at 9 slots, the instance asks for 6: one reload"
    assert [u["status"] for u in unloads] == [200] * len(unloads)
    assert rig.loaded[MID]["plan"]["parallel"] == 6


def test_a_judge_lease_taken_under_its_own_name_keeps_that_name(rig):
    prov = _provider(rig)
    prov._lease = {"_lease_id": "lease1", "_holder": "crucibleforge-judge-x"}
    assert prov.mgmt_headers()["X-SF-Client"] == "crucibleforge-judge-x"
    assert prov.mgmt_headers(client_name="crucibleforge-judge")["X-SF-Client"] == "crucibleforge-judge-x"
    prov._lease = None
    assert prov.mgmt_headers()["X-SF-Client"] == studioforge.LEASE_HOLDER
    assert prov.mgmt_headers(client_name="crucibleforge-judge")["X-SF-Client"] == "crucibleforge-judge"


def _someone_elses(rig, ctx):
    rig._put(MID, {"ctx_size": ctx, "parallel": 9, "devices": [0, 1]})
    rig.leases["other"] = {"id": "other", "holder": "makobench", "devices": [0, 1], "model_ids": [MID]}


def test_a_refused_unload_keeps_a_resident_that_differs_only_in_slots(rig, caplog):
    _someone_elses(rig, 16384)
    live = studioforge.load_exact(MID, rig.base_url, "", {"X-SF-Client": "crucibleforge-judge-x"}, 16384, [6, 5])
    assert live["parallel"] == 9
    assert len(rig.calls("POST", "/unload")) == 1 and not rig.calls("POST", "/load")
    assert "refused to unload" in caplog.text and "makobench" in caplog.text


def test_a_refused_unload_of_another_shape_is_an_error_with_the_rigs_words(rig):
    _someone_elses(rig, 8192)
    with pytest.raises(studioforge.StudioForgeError) as e:
        studioforge.load_exact(MID, rig.base_url, "", {"X-SF-Client": "crucibleforge-judge-x"}, 16384, [6, 5])
    assert e.value.status == 409 and "makobench" in str(e.value)
    assert len(rig.calls("POST", "/unload")) == 1 and not rig.calls("POST", "/load")


# ------------------------------------------------------- one slot count, one load
def _cfg(rig, slots=(8, 6, 4), **prov):
    return {"providers": {"rig": {"type": "studioforge", "base_url": rig.base_url, "lease": True,
                                  "lease_devices": [0, 1], "exact_on_lease": True, "use_resident": False,
                                  "min_slots": 8, "target_slots": 9, "kv_cache_type": "q8_0",
                                  "widen_devices": "never", **prov}},
            "models": [], "defaults": {},
            "judge": {"candidates": [{"name": "j", "provider": "rig", "model_id": MID, "context_length": 16384,
                                      "instance_name": "x", "instance_devices": [0, 1],
                                      "instance_parallel": list(slots)}]}}


def _loads(rig):
    return [(r["body"].get("parallel"), r["body"].get("kv_cache_type")) for r in rig.calls("POST", "/load")]


def test_the_judge_phase_loads_the_judge_once_at_its_own_slot_count(rig):
    """It used to load 9 slots (target_slots) and then again 8 (instance_parallel). The second load, the one that
    judged, named no KV cache type; that stays, so stored and new verdicts come from the same arithmetic."""
    from crucibleforge import judge as J
    cfg = _cfg(rig)
    lease = J.acquire_judge_lease(cfg)
    jc = JudgeClient(cfg, J.select_judge(cfg, set()))
    jc.load()
    assert lease["_holder"] == "crucibleforge-judge-x"
    assert _loads(rig) == [(8, None)] and not rig.calls("POST", "/unload")
    assert jc.concurrency == 8 and rig.loaded[MID]["plan"]["kv_cache_type"] == "f16"
    assert {r["client"] for r in rig.calls("POST", "/load")} == {"crucibleforge-judge-x"}


def test_the_ladder_judge_loads_once_with_the_runs_kv_type(rig):
    """No judge lease: the provider leases as the run. Its reload was refused (409) and ignored, so it judged at 9
    slots with the run's KV type; now it loads the judge's own slot count, once, with the same KV type."""
    from crucibleforge import judge as J
    cfg = _cfg(rig)
    JudgeClient(cfg, J.select_judge(cfg, set())).load()
    assert _loads(rig) == [(8, "q8_0")] and not rig.calls("POST", "/unload")
    assert not [r for r in rig.requests if r["status"] == 409]


def test_a_narrower_judge_is_not_reloaded_by_the_second_check(rig):
    from crucibleforge import judge as J
    rig.max_slots = 6
    cfg = _cfg(rig)
    jc = JudgeClient(cfg, J.select_judge(cfg, set()))
    jc.load()
    assert _loads(rig) == [(8, "q8_0"), (6, "q8_0")] and jc.concurrency == 6
    assert not rig.calls("POST", "/unload")


def test_the_same_model_as_a_subject_keeps_the_runs_slot_count(rig):
    from crucibleforge.providers import get_provider
    prov = get_provider(_cfg(rig), "rig")
    prov.switch_model(MID, 40960)
    assert _loads(rig) == [(9, "q8_0")]


def test_a_lost_judge_lease_is_taken_again_in_the_judges_name(rig):
    from crucibleforge import judge as J
    cfg = _cfg(rig, force_evict=True)
    lease = J.acquire_judge_lease(cfg)
    jc = JudgeClient(cfg, J.select_judge(cfg, set()))
    jc.load()
    rig.leases.clear()
    rig.loaded.clear()
    assert jc.provider._touch_lease_once(lease) is False
    jc.load()
    again = rig.calls("POST", "/api/leases")[-1]["body"]
    assert again["holder"] == "crucibleforge-judge-x" and again["force"] is False
    assert _loads(rig) == [(8, None), (8, None)]


@pytest.mark.parametrize("code", [403, 409, 503])
def test_every_refused_unload_is_read(rig, monkeypatch, code):
    _someone_elses(rig, 8192)
    real = studioforge._mgmt

    def mgmt(method, base, key, hdrs, path, **kw):
        if path.endswith("/unload"):
            return code, {"error": {"message": "not now"}}
        return real(method, base, key, hdrs, path, **kw)
    monkeypatch.setattr(studioforge, "_mgmt", mgmt)
    with pytest.raises(studioforge.StudioForgeError, match="not now"):
        studioforge.load_exact(MID, rig.base_url, "", {}, 16384, [6, 5])
    assert not rig.calls("POST", "/load")


def test_the_judge_phase_never_keeps_a_judge_with_another_kv_type(rig):
    """A ladder judge that was killed leaves its model loaded with the run's KV type, in every other respect what the
    judge phase asks for."""
    from crucibleforge import judge as J
    rig._put(MID, {"ctx_size": 16384, "parallel": 8, "devices": [0, 1], "kv_cache_type": "q8_0"})
    cfg = _cfg(rig)
    J.acquire_judge_lease(cfg)
    jc = JudgeClient(cfg, J.select_judge(cfg, set()))
    jc.load()
    assert rig.loaded[MID]["plan"]["kv_cache_type"] == "f16" and _loads(rig) == [(8, None)]
    jc.load()                                                       # its own load is kept
    assert _loads(rig) == [(8, None)]


def test_a_judge_on_fewer_cards_than_the_lease_loads_once(rig):
    from crucibleforge import judge as J
    cfg = _cfg(rig, lease_devices=[0, 1, 2, 3])
    JudgeClient(cfg, J.select_judge(cfg, set())).load()
    assert _loads(rig) == [(8, "q8_0")] and rig.loaded[MID]["plan"]["devices"] == [0, 1]


def test_a_released_judge_lease_leaves_no_name_behind(rig):
    from crucibleforge import judge as J
    cfg = _cfg(rig, force_evict=True)
    lease = J.acquire_judge_lease(cfg)
    prov = lease["_provider"]
    rig.leases.clear()
    prov._touch_lease_once(lease)
    prov.release_lease()
    prov.switch_model(MID, 40960)
    assert rig.calls("POST", "/api/leases")[-1]["body"]["holder"] == studioforge.LEASE_HOLDER


def test_a_load_call_that_timed_out_is_not_asked_again_by_the_second_check(rig, monkeypatch):
    """The second check names no KV type: a reload there would change what the ladder judge judges with."""
    from crucibleforge import judge as J
    real = studioforge._mgmt

    def mgmt(method, base, key, hdrs, path, **kw):
        if path.endswith("/load") and kw["json"]["parallel"] == 8:
            raise studioforge.StatusUnavailable("timed out")
        return real(method, base, key, hdrs, path, **kw)
    monkeypatch.setattr(studioforge, "_mgmt", mgmt)
    cfg = _cfg(rig)
    JudgeClient(cfg, J.select_judge(cfg, set())).load()
    assert _loads(rig) == [(6, "q8_0")]


def test_the_ladder_judge_leases_the_judges_own_cards(rig):
    from crucibleforge import judge as J
    cfg = _cfg(rig, lease_devices=[2, 3])
    JudgeClient(cfg, J.select_judge(cfg, set())).load()
    assert rig.calls("POST", "/api/leases")[0]["body"]["devices"] == [0, 1]
    assert _loads(rig) == [(8, "q8_0")]


def test_a_foreign_judge_in_use_is_waited_for_never_cut(rig):
    from crucibleforge import judge as J
    rig._put(MID, {"ctx_size": 16384, "parallel": 8, "devices": [0, 1], "kv_cache_type": "q8_0"})
    rig.loaded[MID]["active_requests"] = 2
    cfg = _cfg(rig, wait_busy_s=0.05)
    J.acquire_judge_lease(cfg)
    with pytest.raises(studioforge.StudioForgeError, match="still answering"):
        JudgeClient(cfg, J.select_judge(cfg, set())).load()
    assert not rig.calls("POST", "/unload")


def test_the_ladder_judge_still_asks_an_image_server_for_the_judges_cards(rig, monkeypatch):
    from crucibleforge import judge as J
    asked = []
    monkeypatch.setattr(studioforge, "vacate_render_leases", lambda b, k, h, devices, mcp: asked.append((devices, mcp)))
    cfg = _cfg(rig, render_vacate_mcp="http://127.0.0.1:9/mcp")
    JudgeClient(cfg, J.select_judge(cfg, set())).load()
    assert asked == [([0, 1], "http://127.0.0.1:9/mcp")]
