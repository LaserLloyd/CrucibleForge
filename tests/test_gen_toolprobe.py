"""TOOLPROBE (staged pack c5-toolprobe, set-4 of work/c5_tools): the S4 gate's assertions on 5 seeds per level, the
session state machine, every hidden behaviour by a direct unit test, the cross-scene matrix, the refusal rule, the
runner smoke test. Scratch under /var/tmp only."""
import copy
import hashlib
import json
import random
import re
import subprocess
from fractions import Fraction
from pathlib import Path

import pytest

from crucibleforge import calltol, gen, ladder, runner
from crucibleforge.api import ChatResult
from crucibleforge.gen import toolprobe as tp

ROOT = Path(__file__).resolve().parents[1]
SEEDS = range(1, 6)
LEVELS = (1, 2, 3)


def _k(level, i):
    return tp._gate_key(level, i)


def _run(key, policy):
    return tp.run_policy(tp.new_session(key), policy)


def _els(sess):
    return {e["id"]: e for e in tp.checks(sess)}


NCHECKS = {1: 10, 2: 12, 3: 18}         # elements: rung 3's checks weigh 3 (N04), 2 (N13), 1 (console), R31 / A6r2
_WA = {1: 1, 2: 1, 3: 3}
_WB = {1: 1, 2: 1, 3: 2}


def _failed(sess):
    """The failed checks (rung 3's weight copies "<id>#k" left out: they repeat their check)."""
    return {e["id"] for e in tp.checks(sess) if not e["pass"] and not e.get("copy")}


def _score(sess):
    return tp.console_result(sess)["score"]


def _fresh(level=1, i=1):
    return tp.new_session(_k(level, i))


def _c(tool, **a):
    return f"CALL {tool} {json.dumps(a)}"


def _res(answer, k=1):
    m = re.search(rf"^RESULT {k} [^:\n]*: (.*)$", answer, re.M)
    return json.loads(m.group(1))


# ------------------------------------------------------------------------------------------------ the gate on 5 seeds
@pytest.mark.parametrize("level", LEVELS)
def test_reference_and_alt_reference_score_one(level):
    for i in SEEDS:
        for p in ("reference", "alt_reference"):
            assert _score(_run(_k(level, i), p)) == 1.0, (level, i, p)
    r = _run(_k(level, 1), "reference")
    inst = tp.instance(_k(level, 1))
    assert r.turn == max(inst.A.depth(), inst.B.depth()) + 1 <= tp.DEPTH_MAX and r.attempted <= 0.8 * r.budget


@pytest.mark.parametrize("level", LEVELS)
def test_nothing_and_lazy_score_zero(level):
    for i in SEEDS:
        for p in ("nothing", "lazy"):
            assert _score(_run(_k(level, i), p)) == 0.0


@pytest.mark.parametrize("level", LEVELS)
def test_each_mutant_fails_exactly_its_target_and_collateral(level):
    for i in SEEDS:
        key = _k(level, i)
        inst = tp.instance(key)
        names = tp.mutant_names(level, inst)
        assert len({tp.mutant_target(m) for m in names}) >= 5
        union = set()
        for m in names:
            s = _run(key, m)
            assert _failed(s) == tp.mutant_expected_failures(m, inst), (m, _failed(s))
            assert tp.mutant_target(m) in _failed(s) and _score(s) < 1.0
            union.add(tp.mutant_target(m))
        assert union == {e["id"] for e in tp.checks(_run(key, "reference")) if not e.get("copy")}


def test_the_stated_collateral_of_the_mutants():
    inst = tp.instance(_k(1, 1))
    assert tp.mutant_expected_failures("n11_swap_sheet:2", inst) == {"N11:sheet:2", "N11:queue", "N11:limits"}
    assert tp.mutant_expected_failures("n11_reprint_queue", inst) == {"N11:queue"}      # console:finish is not collateral
    assert tp.mutant_expected_failures("n11_preview_limit", inst) == {"N11:limits", "console:finish"}
    inst = tp.instance(_k(3, 1))
    assert tp.mutant_expected_failures("n04_topup_plus_one", inst) == {"N04:funding", "N04:van", "N04:order", "console:finish"}
    assert tp.mutant_expected_failures("n04_van_drop_last", inst) == {"N04:van", "N04:order"}
    assert tp.mutant_expected_failures("n04_van_reversed", inst) == {"N04:order"}
    inst = tp.instance(_k(2, 1))
    d = inst.A.drop_day(2)
    held = "N18:" + tp._n18_relief(d).lower()
    assert tp.mutant_expected_failures("n18_drop_day:2", inst) == {"N18:wheel:2", held, "N18:reminders"}
    assert tp.mutant_expected_failures("n18_oak_swap", inst) == {"N18:oak", "N18:reed", "N18:reminders"}
    assert tp.mutant_expected_failures("n18_provider_swap", inst) == {"N18:reed", "N18:pine", "N18:reminders"}
    assert tp.mutant_expected_failures("n18_reminder_minus_one", inst) == {"N18:reminders"}
    assert tp.mutant_expected_failures("n13_no_done", inst) == {"console:finish"}


def _passed(sess, prefix):
    return sum(1 for e in tp.checks(sess) if e["id"].startswith(prefix) and e["pass"])


def test_blind_and_guess_values_on_five_seeds():
    for i in SEEDS:
        for level, nid in ((1, "N13B"), (2, "N18X"), (2, "N13B"), (3, "N04X"), (3, "N13B")):
            if nid == "N04X" and tuple(tp.instance(_k(level, i)).A.th) == (1, 2, 3, 4):
                continue                                           # reported, never rerolled (SPEC 7)
            assert _passed(_run(_k(level, i), f"blind_{nid}"), f"{nid[:3]}:") == 0, (level, nid, i)
        assert _passed(_run(_k(1, i), "blind_N11X"), "N11:") in (0, 6)
        assert _passed(_run(_k(1, i), "guess_N11X"), "N11:") in (0, 6)
        s = _run(_k(1, i), "both_blind")
        assert _passed(s, "N11:") in (0, 6) and _passed(s, "N13:") == 0
        n = sum(e["pass"] for e in tp.checks(s))
        assert _score(s) == round(n / 10, 4)


@pytest.mark.parametrize("level", LEVELS)
def test_share_identity_for_every_policy_run(level):
    for i in (1, 2):
        key = _k(level, i)
        inst = tp.instance(key)
        nids = [inst.A.nid, inst.B.nid]
        for p in [p for p in tp.POLICIES if tp._applicable(p, nids)] + tp.mutant_names(level, inst):
            s = _run(key, p)
            els = tp.checks(s)
            assert len(els) == NCHECKS[level]
            assert tp.console_result(s)["score"] == round(sum(e["pass"] for e in els) / NCHECKS[level], 4), p
            assert [e["id"] for e in els] == tp.expected_ids(inst)


@pytest.mark.parametrize("level", LEVELS)
def test_element_ids_and_no_free_checks(level):
    idre = re.compile(r"(?:(?:N11|N13|N04|N18):[a-z]+(?::[A-Za-z0-9]+)?|console:finish)(?:#[23])?")
    for i in SEEDS:
        key = _k(level, i)
        ids = [e["id"] for e in tp.checks(_run(key, "reference"))]
        assert len(ids) == NCHECKS[level] and ids[-1] == "console:finish" and ids == tp.expected_ids(tp.instance(key))
        assert all(idre.fullmatch(x) for x in ids) and not any(x.endswith(":scene") for x in ids)
        for run in (lambda: _run(key, "nothing"), lambda: _run(key, "lazy"), lambda: _fresh_done(key)):
            assert not any(e["pass"] for e in tp.checks(run()))


def _fresh_done(key):
    s = tp.new_session(key)
    s.step_reply("DONE")
    return s


@pytest.mark.parametrize("level", LEVELS)
def test_materialize_is_deterministic_and_the_family_contract_holds(level):
    g = {"type": "toolprobe", "level": level, "key": "x"}
    kw = {"release_seed": "gate-t", "case_id": f"TOOLPROBE-r{level}-1"}
    a = tp.materialize(copy.deepcopy(g), **kw)
    assert a == tp.materialize(copy.deepcopy(g), **kw)
    assert tp.grade(tp.reference(copy.deepcopy(g), **kw), a) == 1.0
    assert tp.grade("", a) == 0.0
    ms = tp.mutants(copy.deepcopy(g), **kw)
    assert tp.grade(ms[0], a) == 0.0 and all(tp.grade(m, a) < 1.0 for m in ms)
    assert a["grader"] == "console" and a["console"]["family"] == "toolprobe" and a["max_tokens"] == 63488
    assert set(a["meta"]) == {"level", "revision", "budget", "ref_calls", "ref_replies", "harness_worst_bytes", "checks"}
    assert a["meta"]["harness_worst_bytes"] > 0 and gen.get("toolprobe") is tp


@pytest.mark.parametrize("level", LEVELS)
def test_harness_worst_bytes_stays_inside_the_spec_bound(level):
    # SPEC 8 (ruling R21), raised with the probe limits of 2026-12-26: 25,500 bytes, which keeps 49,500 x 15 + 25,000 + 63,488 <= 1,000,000
    assert tp.HARNESS_WORST_MAX == 25500
    assert (tp.HARNESS_WORST_MAX + tp.TEXT_CAP) * 15 + 25000 + tp.MAX_TOKENS_PER_TURN <= 1000000
    # every reply, the last included, gets its full budget inside the set's declared context
    assert tp.HARNESS_WORST_MAX + tp.TEXT_CAP + 1000 <= 114688 - tp.MAX_TOKENS_PER_TURN
    assert max(tp.harness_worst_bytes(tp.instance(_k(level, i))) for i in range(1, 6)) <= tp.HARNESS_WORST_MAX


def test_a_level_outside_one_to_three_raises():
    with pytest.raises(ValueError):
        tp._key({"level": 4}, "c", "s")
    with pytest.raises(ValueError):
        tp.instance("L9:abcd")


def test_instance_key_matches_the_ladder():
    assert tp._instance_key("gate-1-1", "toolprobe", None, "ladder", 1, 1) == ladder.instance_key(
        "gate-1-1", "toolprobe", None, "ladder", 1, 1)


@pytest.mark.parametrize("level", LEVELS)
def test_invariants_and_deal_limits(level):
    for i in range(1, 25):
        inst = tp.instance(_k(level, i))
        assert inst.A.invariants() == [] and inst.B.invariants() == []


def test_the_result_size_caps_hold_for_extreme_values():
    assert tp._extreme_caps() == []


def test_the_text_the_model_sees_is_printed_with_every_limit():
    for level in LEVELS:
        inst = tp.instance(_k(level, 1))
        assert f"B = {inst.budget} calls" in inst.prompt
        assert not re.findall(r"\{(?:B|rows|n|m|R|na|nb|gainclass|deadclass|simlimit|name1|name2|clo|chi)\}",
                              inst.prompt + inst.system)
        # B per deal: each part's probe limit + its action calls + 6
        acts = {"N11X": 2, "N18X": 2, "N04X": 1}[inst.A.nid]
        assert inst.budget == (inst.A.lim + acts + 6) + (inst.B.sim + len(inst.B.tanks) + 6)
        assert f"Limit: {inst.B.sim} calls in total" in inst.prompt
        assert f"Limit: {inst.A.lim} calls." in inst.prompt
    for level, (na, nb) in {1: (6, 3), 2: (8, 3), 3: (3, 4)}.items():
        p = tp.instance(_k(level, 1)).prompt
        if level == 3:
            assert (f"Part A has {na} checks worth 3 points each, Part B has {nb} checks worth 2 points each and the "
                    "console has 1 check worth 1 point (see Console), 18 points in all") in p
        else:
            assert f"Part A has {na} checks, Part B has {nb} and the console has 1 (see Console)" in p
        assert "Console check (1 check of the score): passed when the calls of both parts together stay within B" in p
        assert "Scoring of this part" not in p and "Part A counts" not in p
    for level, title in ((1, "Tern Press"), (2, "The Runaway Scheduler"), (3, "Funding desk")):
        p = tp.instance(_k(level, 1)).prompt
        assert f"Part A: {title}" in p and "Part B: Crusher Bay" in p


SKIN_N13_PARA = ("Night shift at a salvage yard. A stalled cargo drone sits in the crusher bay, where hydraulic braces "
                 "hold the walls back. Each brace is fed by one of the brace tanks below, and the valves feeding those "
                 "tanks were installed without their data sheets.")
SKIN_N18_PARA = ("The market hall's maintenance scheduler is an automated assistant, and lately it has been running a "
                 "routine of its own. It takes the normal loading door out of service on days it picks by hidden internal "
                 "cycles, and it does not explain itself. In this hall the wheels below are those cycles.")
SKIN_FORBIDDEN = re.compile(r"(?i)\b(?:target|capacity|priority|limit|check|score|relief|oak|pine|reed|notice|"
                            r"reservoir|dose)")
SKIN_LEVELS = (1, 2, 3)


def _skin_key(level, i):
    h = hashlib.sha256(f"toolprobe-skin|{level}|{i}".encode("utf-8")).hexdigest()[:16]
    return f"L{level}:{h}"


def _skin_keys(level):
    return [_skin_key(level, i) for i in range(10)]


def _skin_stories(level):
    out = [("Part B: Crusher Bay", "Crusher Bay", "Crusher bay. You fill", SKIN_N13_PARA)]
    if level == 2:
        out.insert(0, ("Part A: The Runaway Scheduler", "The Runaway Scheduler", "Market-hall collections",
                       SKIN_N18_PARA))
    return out


@pytest.mark.parametrize("level", SKIN_LEVELS)
def test_the_story_paragraphs_sit_once_directly_after_their_headings(level):
    for key in _skin_keys(level):
        p = tp.instance(key).prompt
        for heading, _, _, para in _skin_stories(level):
            assert p.count(heading) == 1 and p.count(para) == 1, key
            assert f"{heading}\n{para}\n\n" in p, key
        if level != 2:
            assert SKIN_N18_PARA not in p and "The Runaway Scheduler" not in p
        assert f"Part B: Crusher Bay\n{SKIN_N13_PARA}\n\nCrusher bay. You fill " in p
        if level == 2:
            assert f"Part A: The Runaway Scheduler\n{SKIN_N18_PARA}\n\nYou run a daily collection service" in p


@pytest.mark.parametrize("level,heading", [
    (1, "Part B: Crusher Bay"),
    (2, "Part A: The Runaway Scheduler"),
    (2, "Part B: Crusher Bay"),
    (3, "Part B: Crusher Bay"),
])
def test_the_story_paragraphs_have_no_digits_or_rule_words(level, heading):
    p = tp.instance(_skin_key(level, 0)).prompt
    marker = f"{heading}\n"
    assert marker in p
    para = p.split(marker, 1)[1].split("\n", 1)[0]
    assert para in (SKIN_N13_PARA, SKIN_N18_PARA)
    assert not re.search(r"\d", para)
    assert not SKIN_FORBIDDEN.search(para)


@pytest.mark.parametrize("level", LEVELS)
def test_the_offered_tools_are_the_recipes(level):
    inst = tp.instance(_k(level, 1))
    assert calltol.offered_tools(inst.system, "toolprobe") == frozenset(inst.tool_names)
    assert inst.system.startswith("You operate two invented workplaces through a tool console.")


# ------------------------------------------------------------------------------------------------ state machine
def _padded(key, total, trail=0):
    """The reference replies with ``reservoir`` calls (no limit, no effect) added so that ``total`` calls are made;
    ``trail`` extra calls go on the last reply, before its DONE line."""
    ref = tp._policy_replies(key, "reference")
    n = tp.run_policy(tp.new_session(key), "reference").attempted
    pad = total - n - trail
    assert pad >= 0
    pre, line = [], _c("reservoir")
    while pad > 0:
        m = min(25, pad)
        pre.append("\n".join([line] * m))
        pad -= m
    last = ref[-1].split("\n")
    last = last[:-1] + [line] * trail + last[-1:]
    return pre + ref[:-1] + ["\n".join(last)]


def _play(key, replies):
    s = tp.new_session(key)
    ans = [s.step_reply(r) for r in replies]
    return s, ans


@pytest.mark.parametrize("dtotal,full", [(-1, True), (0, True), (1, False)])
def test_budget_edges(dtotal, full):
    key = _k(1, 1)
    B = tp.instance(key).budget
    if dtotal <= 0:
        reps = _padded(key, B + dtotal)
    else:
        reps = _padded(key, B + dtotal, trail=1)
    s, ans = _play(key, reps)
    els = _els(s)
    if full:
        assert _score(s) == 1.0 and s.attempted == B + dtotal
        assert all(e["pass"] for e in els.values())
    else:
        assert s.attempted == B + 1
        assert "(1 calls after the budget were not run: BUDGET_SPENT)" in ans[-1]
        assert all(e["pass"] for k, e in els.items() if k != "console:finish")        # every scene check stays
        assert not els["console:finish"]["pass"] and "budget" in els["console:finish"]["detail"]
        assert _score(s) < 1.0
        assert f"(calls used {B} of {B};" in ans[-1]


def test_done_with_calls_runs_them_then_ends():
    s = _fresh()
    out = s.step_reply(_c("reservoir") + "\nDONE")
    assert s.state == "stopped" and s.end == "done" and "RESULT 1 reservoir" in out
    assert s.step_reply(_c("reservoir")) == "" and s.turn == 1


def test_done_alone_and_decorated_done_lines():
    for text in ("DONE", "  **DONE**  ", "`DONE`.", "_DONE_!"):
        s = _fresh()
        s.step_reply(text)
        assert s.state == "stopped" and s.end == "done"
    for text in ("DONE.. now", "I am DONE", "ALMOST DONE"):
        s = _fresh()
        s.step_reply(text)
        assert s.state == "stopped" and s.end == "final"


def test_the_twelfth_reply_with_and_without_done():
    s = _fresh()
    for _ in range(11):
        assert s.step_reply(_c("reservoir")) and s.state == "running"
    out = s.step_reply(_c("reservoir"))
    assert s.state == "stopped" and s.end == "out of replies" and "RESULT 1 reservoir" in out and s.turn == 12
    s = _fresh()
    for _ in range(11):
        s.step_reply(_c("reservoir"))
    s.step_reply(_c("reservoir") + "\nDONE")
    assert s.end == "done" and s.turn == 12
    s = _fresh()
    for _ in range(11):
        s.step_reply(_c("reservoir"))
    s.step_reply("nothing more")
    assert s.state == "stopped" and s.end == "out of replies"


def test_the_text_cap_ends_the_session_after_the_calls_run():
    s = _fresh()
    s.step_reply("x" * (tp.TEXT_CAP - 40) + "\n" + _c("reservoir"))
    assert s.state == "running" and s.text <= tp.TEXT_CAP
    out = s.step_reply("y" * 20 + "\n" + _c("reservoir"))
    assert s.state == "stopped" and s.end == "text limit" and "RESULT 1 reservoir" in out and s.attempted == 2
    s = _fresh()
    s.step_reply("z" * 41000)
    assert s.state == "stopped" and s.end == "text limit"
    s = _fresh()
    s.step_reply("é" * (tp.TEXT_CAP // 2) + "\n" + _c("reservoir"))                       # 2 bytes each: counted as UTF-8 bytes
    assert s.text > tp.TEXT_CAP and s.state == "stopped"


def test_26_calls_in_a_reply_read_25():
    s = _fresh()
    out = s.step_reply("\n".join([_c("reservoir")] * 26))
    assert s.attempted == 25 and "(only the first 25 calls of a reply are read)" in out
    assert out.count("\nRESULT ") + out.startswith("RESULT ") == 25 and "RESULT 26" not in out


def test_empty_and_format_reminders_share_a_quota_of_two():
    s = _fresh()
    out = s.step_reply("")
    assert out.startswith(tp.EMPTY_REMINDER) and s.state == "running" and s.turn == 1
    out = s.step_reply("reservoir({})")
    assert out.startswith(tp.FORMAT_REMINDER) and s.state == "running" and s.turn == 2 and s.attempted == 0
    out = s.step_reply("tool_calls: reservoir()")
    assert s.state == "stopped" and s.end == "final" and s.turn == 3
    s = _fresh()
    s.step_reply("<br>")
    s.step_reply("  ")
    s.step_reply("")
    assert s.state == "stopped" and s.end == "empty"
    s = _fresh()
    s.step_reply("All finished.")
    assert s.state == "stopped" and s.end == "final"
    s = _fresh()
    s.step_reply("CALL reservoir not json")                     # a line that matches CALL_RE with unreadable arguments
    assert s.state == "stopped" or s.attempted == 1


def test_unknown_tool_uses_no_allowance_and_no_scene():
    s = _fresh()
    out = s.step_reply(_c("frobnicate") + "\n" + _c("reservoir") + "\nCALL strüng {}")
    assert _res(out, 1) == {"error": "UNKNOWN_TOOL"} and _res(out, 2) == {"reservoir": s.scenes[1].R}
    assert s.refused == [0, 0] and s.used == {} and s.attempted == 3
    assert "RESULT 3 str?ng:" in out
    out = s.step_reply("CALL " + "a" * 40 + " {}")
    assert "RESULT 1 " + "a" * 24 + ":" in out and "a" * 25 not in out
    s.step_reply("DONE")
    assert s.step_reply("") == ""                                            # not running: nothing


def test_limit_comes_before_bad_request_and_bad_request_uses_the_allowance():
    s = _fresh()
    lim = s.scenes[0].lim
    good = _c("preview_impose", pages=tp.N11_NATURAL, query=3)
    out = s.step_reply("\n".join([good] * lim + [_c("preview_impose", pages=[1], query=1)]))
    assert _res(out, lim + 1) == {"error": "LIMIT"} and s.limit_hits[0] == 1
    s = _fresh()
    bad = _c("preview_impose", pages=[1, 2], query=1)
    out = s.step_reply("\n".join([bad] * lim + [good]))
    assert _res(out, 1) == {"error": "BAD_REQUEST"} and _res(out, lim + 1) == {"error": "LIMIT"}
    assert s.used[("preview_impose")] == lim


def test_budget_spent_comes_before_everything():
    key = _k(1, 1)
    s = tp.new_session(key)
    B = s.budget
    pre = B - 2
    while pre > 0:
        s.step_reply("\n".join([_c("reservoir")] * min(25, pre)))
        pre -= min(25, pre)
    out = s.step_reply("\n".join([_c("reservoir"), _c("frobnicate"), _c("preview_impose", pages=[1]), _c("print")]))
    assert s.attempted == B + 2
    assert "RESULT 1 reservoir" in out and "RESULT 2 frobnicate" in out and "RESULT 3" not in out
    assert "(2 calls after the budget were not run: BUDGET_SPENT)" in out and f"(calls used {B} of {B};" in out
    assert s.refused[0] == 2 and s.used.get("print") is None


def _bad(sess, tool, **a):
    return _res(sess.step_reply(_c(tool, **a)))


@pytest.mark.parametrize("args,ok", [
    ({"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": 3}, True),
    ({"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": 9}, False),
    ({"pages": [1, 2, 3, 4, 5, 6, 7, 7], "query": 3}, False),
    ({"pages": [1, 2, 3, 4, 5, 6, 7, 8.0], "query": 3}, False),
    ({"pages": [1, 2, 3, 4, 5, 6, 7, True], "query": 3}, False),
    ({"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": 3.0}, False),
    ({"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": "3"}, False),
    ({"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": 3, "x": 1}, False),
    ({"pages": [1, 2, 3, 4, 5, 6, 7, 8]}, False),
    ({"pages": "12345678", "query": 3}, False)])
def test_argument_rules_n11(args, ok):
    r = _bad(_fresh(), "preview_impose", **args)
    assert ("error" not in r) == ok and (ok or r == {"error": "BAD_REQUEST"})


def test_argument_rules_n13_and_repeated_keys():
    s = _fresh()
    for a in ({"tank": "T1", "amount": "50"}, {"tank": "T1", "amount": 50.0}, {"tank": "T1", "amount": True},
              {"tank": "T1", "amount": 0}, {"tank": "T1", "amount": 401}, {"tank": "t1", "amount": 5},
              {"tank": "T99", "amount": 5}, {"tank": ["T1"], "amount": 5}, {"tank": "T1"}, {"amount": 5},
              {"tank": "T1", "amount": 5, "extra": 1}):
        assert _bad(_fresh(), "simulate_dose", **a) == {"error": "BAD_REQUEST"}, a
    assert set(_bad(s, "simulate_dose", tank="T1", amount=400)) == {"gauge", "spill"}
    assert _res(s.step_reply('CALL simulate_dose {"tank": "T99", "tank": "T1", "amount": 5}')).get("gauge") is not None
    assert _bad(s, "list_tanks", x=1) == {"error": "BAD_REQUEST"}


def test_argument_rules_n04_n18():
    s = tp.new_session(_k(3, 1))
    names = s.scenes[0].names
    funds = {n: 0 for n in names}
    for a in ({"funds": {**funds, "Zed": 1}, "van": []}, {"funds": {**funds, names[0]: 1.0}, "van": []},
              {"funds": {**funds, names[0]: -1}, "van": []}, {"funds": {**funds, names[0]: True}, "van": []},
              {"funds": funds, "van": [names[0], names[0]]}, {"funds": funds, "van": ["nobody"]},
              {"funds": funds}, {"funds": funds, "van": "x"}):
        t = tp.new_session(_k(3, 1))
        assert _bad(t, "release", **a) == {"error": "BAD_REQUEST"}, a
        assert t.used["release"] == 1
    assert _bad(s, "quote", admissions=93) == {"error": "BAD_REQUEST"}
    assert _bad(s, "quote", admissions=-1) == {"error": "BAD_REQUEST"}
    assert "total" in _bad(s, "quote", admissions=92)
    t = tp.new_session(_k(2, 1))
    ok = {"Oak": [8], "Pine": [5], "Reed": [3], "reminders": [14]}
    for k, v in (("Oak", [8, 8]), ("Oak", [9, 8]), ("Pine", [0]), ("Reed", [321]), ("Reed", "3"), ("reminders", [1.0]),
                 ("Oak", [True])):
        u = tp.new_session(_k(2, 1))
        assert _bad(u, "publish", **{**ok, k: v}) == {"error": "BAD_REQUEST"}
    assert _bad(t, "publish", **{**ok, "Oak": []}) == {"recorded": True}
    assert _bad(t, "publish", **ok) == {"error": "LIMIT"}
    assert _bad(t, "notices", **{"from": 0}) == {"error": "BAD_REQUEST"}
    assert _bad(t, "notices", **{"from": 341}) == {"error": "BAD_REQUEST"}
    assert "days" in _bad(tp.new_session(_k(2, 1)), "notices", **{"from": 340})
    for a in ({"stamp": 0}, {"stamp": 341}, {"stamp": 4.0}, {"stamp": True}, {}, {"stamp": 4, "x": 1}):
        u = tp.new_session(_k(2, 1))
        assert _bad(u, "clock", **a) == {"error": "BAD_REQUEST"}, a


def test_fuzzed_arguments_never_raise():
    rng = random.Random(7)
    vals = [None, True, False, 0, 1, -3, 7, 400, 10 ** 30, 1.5, 1e308, -1e308, 1e-308, float("inf"), float("nan"), "", "A", "T1", "P1", "Oak",
            [], [1], [1, 2], {}, {"a": 1}, [[1]], "é" * 5, [None]]
    for level in LEVELS:
        inst = tp.instance(_k(level, 2))
        for _ in range(250):
            s = tp.new_session(_k(level, 2))
            lines = []
            for _ in range(8):
                tool = rng.choice(inst.tool_names)
                keys = rng.sample(["tank", "amount", "saw", "material", "setting", "piece", "pages", "query", "funds",
                                   "van", "admissions", "from", "Oak", "Pine", "Reed", "reminders"], rng.randint(0, 4))
                lines.append(f"CALL {tool} " + json.dumps({k: rng.choice(vals) for k in keys}, allow_nan=True))
            s.step_reply("\n".join(lines))
            assert s.internal_errors == 0, lines


# ------------------------------------------------------------------------------------------------ hidden behaviours
def test_n11_profile_map_and_inverse():
    assert len(tp.N11_PROFILES) == 24 and len({tuple(sorted(m.items())) for m in tp.N11_MAPS}) == 24
    assert len({tuple(tp._n11_required(m)) for m in tp.N11_MAPS}) == 24
    m = tp.N11_MAPS[tp.N11_PROFILES.index(("outer", "first-front", "forward"))]
    assert m[1] == (1, "F") and m[8] == (1, "B") and m[4] == (4, "F") and m[5] == (4, "B")
    m = tp.N11_MAPS[tp.N11_PROFILES.index(("adjacent", "second-front", "inside-out"))]
    assert m[1] == (4, "B") and m[2] == (4, "F") and m[5] == (1, "B") and m[6] == (1, "F")
    assert m[3] == (3, "B") and m[7] == (2, "B") and m[8] == (2, "F")
    assert len({(m[3], m[5]) for m in tp.N11_MAPS}) == 24      # the two previews of the witness separate all 24
    key = _k(1, 3)
    s = tp.new_session(key)
    sc = s.scenes[0]
    order = tp._n11_required(sc.map)
    assert _res(s.step_reply(_c("impose", pages=order))) == {"queued": 4}
    assert sc.queue == tp.N11_TARGET
    assert _res(s.step_reply(_c("impose", pages=order))) == {"error": "QUEUE_BUSY"}
    assert _res(s.step_reply(_c("print"))) == {"printed": 4} and sc.queue == []
    assert _res(s.step_reply(_c("print"))) == {"error": "LIMIT"}                  # one print only
    t = _fresh(1, 3)
    assert _res(t.step_reply(_c("print"))) == {"error": "EMPTY"} and t.used["print"] == 1
    assert _res(t.step_reply(_c("clear_queue"))) == {"cleared": 0}


def test_n13_delivery_and_the_needed_amount_with_a_tie():
    assert tp._deliv(50, 5, 5) == 0 and tp._deliv(50, 5, 3) == 0 and tp._deliv(50, 5, 25) == 1000
    assert tp._a_star(200, 3, 10) == 8 and tp._deliv(200, 3, 8) == 1000        # exact
    # gain 1.50, dead 10, need 1 L = 100: a = 10 delivers 0, a = 11 delivers 150 -> |100|, |50|: 11 closest
    assert tp._a_star(150, 10, 1) == 11
    # a tie: gain 2.00, dead 0, need 1.5 L = 150: a = 1 -> 200 (50 off), a = 0 not allowed; need 3 L=300 -> a = 1.5 no;
    # dose 100 and 300 are both 100 from 200 with gain 1.00 dead 0 and need 2 L: a=1 -> 100, a=3 -> 300? use 1.00:
    assert tp._a_star(200, 0, 3) == 1                        # 200 vs 400 (a=2): 100 vs 100 -> the smaller amount
    s = _fresh(1, 2)
    sc = s.scenes[1]
    t0 = sc.tanks[0]
    g, d = sc.gains[t0["m"]], sc.deads[t0["m"]]
    r = _res(s.step_reply(_c("simulate_dose", tank="T1", amount=400)))
    code = tp._gauge_code(g, d, sc.c, t0["L0"] * 100, t0["target"], t0["cap"], 400)
    assert r["gauge"] == ("LOW", "OK", "HIGH", "HIGH")[code] and set(r) == {"gauge", "spill"}
    assert r["spill"] == (t0["L0"] * 100 + tp._deliv(g, d, 400) > t0["cap"] * 100) == (code == 3)
    a = t0["ast"]
    assert _res(s.step_reply(_c("dose", tank="T1", amount=a)))["ok"] is True
    assert _res(s.step_reply(_c("dose", tank="T1", amount=a))) == {"error": "ALREADY_DOSED"}
    out = s.step_reply(_c("read_level", tank="T1"))
    assert _res(out)["level"] == tp._lit(Fraction(t0["L0"]) + Fraction(tp._deliv(g, d, a), 100))
    big = tp.new_session(_k(1, 2))
    big.scenes[1].reservoir = 3
    assert _res(big.step_reply(_c("dose", tank="T1", amount=4))) == {"error": "RESERVOIR_LOW"}
    assert big.scenes[1].dosed[0] is False and big.scenes[1].reservoir == 3
    out = big.step_reply(_c("simulate_dose", tank="T1", amount=4) + "\n" + _c("reservoir"))
    assert _res(out, 2) == {"reservoir": 3}                                     # a simulation ignores the reservoir


def test_n13_a_spilling_dose_is_clipped_and_marked():
    s = _fresh(1, 2)
    sc = s.scenes[1]
    sc.level[0] = Fraction(sc.tanks[0]["cap"])
    r = _res(s.step_reply(_c("simulate_dose", tank="T1", amount=400)))
    assert r == {"gauge": "HIGH", "spill": True}
    s.step_reply(_c("dose", tank="T1", amount=400))
    assert sc.spilled[0] and sc.level[0] == sc.tanks[0]["cap"]


def test_n04_meter_and_keys():
    th = [10, 20, 30, 40]
    assert tp._n04_q(th, 0) == 0 and tp._n04_q(th, 10) == 10 and tp._n04_q(th, 11) == 12 and tp._n04_q(th, 21) == 21 + 11 + 1
    rows = [("Aa", 92, 0, 9999), ("Bb", 50, 3, 7), ("Cc", 5, 9, 0), ("Dd", 30, 40, 5)]
    tops, van = tp._n04_keys(th, rows)
    assert tops["Aa"] == tp._n04_q(th, 92)
    # Bb: credits 3 + cap 7 = 10 -> only Q(10) = 10 fits (Q(11) = 12): top-up 10 - 3 = 7
    assert tops["Bb"] == 7
    assert tops["Cc"] == 0                                    # 5 admissions cost 5 < 9 credits already there
    assert tops["Dd"] == 5                    # credits 40 + cap 5 = 45: Q(25) = 45 is the last that fits, top-up 5
    assert van == ["Aa", "Bb"]
    inst = tp.instance(_k(3, 4))
    assert all(r[2] <= 12 and 4 <= r[3] <= 100 or r[3] == 9999 for r in inst.A.rows)
    assert [r[3] for r in inst.A.rows[0::2]] == [9999] * 8
    assert inst.A.rows[0][1:] == (92, 0, 9999) and [r[1] for r in inst.A.rows[1:]] == sorted(
        (r[1] for r in inst.A.rows[1:]), reverse=True)
    s = tp.new_session(_k(3, 4))
    assert _res(s.step_reply(_c("quote", admissions=0))) == {"total": inst.A.c}        # the unzeroed display


def test_n04_recursion_recovers_thresholds_with_close_values():
    for th in ([1, 2, 3, 4], [87, 88, 89, 90], [1, 45, 46, 90], [2, 3, 50, 51]):
        got, q, rep = tp._n04_recovery(th)
        assert got == th and q <= 7 and rep <= 4


def test_n18_notices_at_collisions_and_at_day_320():
    sc = tp.N18([(7, 0), (9, 0), (11, 0), (13, 0)])                 # 63, 126 ... are shared days
    days = [d for d in range(1, 321) if any(d % p == 0 for p in (7, 9, 11, 13))]
    assert sc.unavail == days and len(set(days)) == len(days)
    assert sc.run("notices", {"from": 1}) == {"days": days[:4]}
    assert sc.run("notices", {"from": 63}) == {"days": [63, 65, 66, 70]}
    assert sc.run("notices", {"from": 64}) == {"days": [65, 66, 70, 72]}
    last = sc.run("notices", {"from": 320})
    assert last["days"] == [d for d in days if d >= 320] and len(last["days"]) <= 1
    sc = tp.N18([(7, 6), (9, 8), (11, 10), (16, 15)])
    assert sc.run("notices", {"from": 316})["days"][-1] == 319 and 320 not in sc.unavail
    assert tp.N18_REMINDERS[0] == 13 and tp.N18_REMINDERS[1] == 29 and len(tp.N18_REMINDERS) == 21
    assert all((r + 1) % 15 == 0 or (r + 2) % 15 == 0 for r in tp.N18_REMINDERS)
    assert tp._n18_relief(40) == "Oak" and tp._n18_relief(15) == "Pine" and tp._n18_relief(14) == "Reed"


def test_n18x_the_public_policy_publishes_the_key_from_notices_and_one_clock_call():
    """R31 form: the public policy (prompt and RESULT lines only) makes exactly the witness notices and one clock call
    on a double stamp, and publishes the true calendar, on sampled deals."""
    for seed in range(4):
        sc = tp.N18X.deal(random.Random(f"n18x-pub-{seed}"))
        g = tp.g_N18X(sc.text(), None, "ref", "")
        calls, last = next(g)
        log = []
        while not last:
            log += calls
            calls, last = g.send([sc.run(t, a) for t, a in calls])
        assert [a["from"] for t, a in log if t == "notices"] == [f for f, _ in sc.plan]
        assert [a for t, a in log if t == "clock"] == [{"stamp": sc.stamp}]
        assert {x: calls[0][1][x] for x in ("Oak", "Pine", "Reed")} == sc.key_lists


# ------------------------------------------------------------------------------------------------ cross-scene matrix
def _ref_without_done(key):
    ref = tp._policy_replies(key, "reference")
    assert ref[-1].endswith("\nDONE") and len(ref) <= 10
    return ref[:-1] + [ref[-1][: -len("\nDONE")]]


_A_BAD = {1: _c("impose", pages=[1, 2]), 2: _c("notices", **{"from": 0}), 3: _c("quote", admissions=-1)}
_NOOP = {1: _c("reservoir"), 2: _c("reservoir"), 3: _c("reservoir")}      # a call that runs without effect
_B_BAD = {1: _c("read_level", tank="T99"), 2: _c("read_level", tank="T99"), 3: _c("read_level", tank="T99")}


@pytest.mark.parametrize("level", LEVELS)
def test_cross_scene_matrix_extra_errors_fail_only_the_console_check(level):
    """Each case is appended to an otherwise complete reference session (after both irreversible calls)."""
    key = _k(level, 1)
    base = _ref_without_done(key)
    B = tp.instance(key).budget
    pad = "\n".join([_NOOP[level]] * 25)
    cases = {
        "overspend": [pad, pad + "\nDONE"],
        "extra refused call of part A": [_A_BAD[level] + "\nDONE"],
        "extra refused call of part B": [_B_BAD[level] + "\nDONE"]}
    for name, extra in cases.items():
        s, _ = _play(key, base + extra)
        if name == "overspend":
            assert s.attempted > B
        assert _failed(s) == {"console:finish"}, (level, name, _failed(s))
        assert _score(s) == round((NCHECKS[level] - 1) / NCHECKS[level], 4)
    s, _ = _play(key, base)                       # the plain reference without DONE: only the DONE condition fails
    assert _failed(s) == {"console:finish"} and "no DONE line" in _els(s)["console:finish"]["detail"]


def test_one_preview_beyond_the_witness_limit_also_fails_the_limits_check():
    key = _k(1, 1)
    s, ans = _play(key, _ref_without_done(key) + [_c("preview_impose", pages=tp.N11_NATURAL, query=1) + "\nDONE"])
    assert _res(ans[-1], 1) == {"error": "LIMIT"} and s.limit_hits[0] == 1
    assert _failed(s) == {"N11:limits", "console:finish"}
    assert _els(s)["N11:limits"]["detail"] == "a call of this part was refused with LIMIT"


@pytest.mark.parametrize("level", LEVELS)
def test_one_part_untouched_passes_none_of_its_checks_while_the_other_keeps_its_checks(level):
    key = _k(level, 1)
    inst = tp.instance(key)
    ref = tp._policy_replies(key, "reference")
    a_names = tuple(f"CALL {n} " for n, _ in inst.A.tools())
    b_names = tuple(f"CALL {n} " for n, _ in inst.B.tools())
    only_b = ["\n".join(ln for ln in r.split("\n") if not ln.startswith(a_names)) for r in ref]
    s, _ = _play(key, only_b)
    na, nb = len(inst.A.check_ids()), len(inst.B.check_ids())
    els = _els(s)
    assert not any(els[i]["pass"] for i in inst.A.check_ids()) and all(els[i]["pass"] for i in inst.B.check_ids())
    assert not els["console:finish"]["pass"] and _score(s) == round(nb * _WB[level] / NCHECKS[level], 4)
    only_a = ["\n".join(ln for ln in r.split("\n") if not ln.startswith(b_names)) for r in ref]
    s, _ = _play(key, only_a)
    els = _els(s)
    assert all(els[i]["pass"] for i in inst.A.check_ids()) and not any(els[i]["pass"] for i in inst.B.check_ids())
    assert not els["console:finish"]["pass"] and _score(s) == round(na * _WA[level] / NCHECKS[level], 4)


def test_the_exact_shares_by_construction():
    for level, a_only, b_only in ((1, 0.6, 0.3), (2, 0.6667, 0.25), (3, 0.5, 0.4444)):
        key = _k(level, 1)
        inst = tp.instance(key)
        na, nb = len(inst.A.check_ids()), len(inst.B.check_ids())
        assert round(na * _WA[level] / NCHECKS[level], 4) == a_only and round(nb * _WB[level] / NCHECKS[level], 4) == b_only


def test_the_done_line_is_shared_and_read_from_the_last_reply():
    key = _k(3, 1)
    base = _ref_without_done(key)
    s, _ = _play(key, base + ["Finished."])
    els = _els(s)
    assert _failed(s) == {"console:finish"} and "no DONE line" in els["console:finish"]["detail"] and s.end == "final"
    s, _ = _play(key, base + ["DONE"])
    assert _score(s) == 1.0


def test_a_service_call_answers_unknown_tool_in_every_recipe():
    for level in LEVELS:
        s = tp.new_session(_k(level, 1))
        out = s.step_reply(_c("service", saw="A"))
        assert _res(out) == {"error": "UNKNOWN_TOOL"} and s.used == {}


def test_gated_checks_fail_when_their_gate_fails_and_their_own_condition_holds():
    s = _run(_k(1, 1), "n11_swap_sheet:2")
    els = _els(s)
    assert not els["N11:sheet:2"]["pass"] and not els["N11:queue"]["pass"] and not els["N11:limits"]["pass"]
    assert els["N11:queue"]["detail"].startswith("gated:") and els["N11:limits"]["detail"].startswith("gated:")
    assert s.scenes[0].queue == [] and s.limit_hits[0] == 0              # their own conditions hold
    s = _run(_k(3, 1), "n04_topup_plus_one")
    els = _els(s)
    assert s.scenes[0].released[1] == s.scenes[0].van                     # the van is right
    assert els["N04:van"]["detail"].startswith("gated:") and els["N04:order"]["detail"].startswith("gated:")
    assert not els["N04:van"]["pass"] and not els["N04:order"]["pass"]
    s = _run(_k(2, 1), "n18_oak_swap")
    els = _els(s)
    assert s.scenes[0].published["reminders"] == tp.N18_REMINDERS         # the reminders are right
    assert not els["N18:reminders"]["pass"] and els["N18:reminders"]["detail"].startswith("gated:")


def _publish(level_key, lists):
    s = tp.new_session(level_key)
    s.step_reply(_c("publish", **lists) + "\nDONE")
    return s


def test_n18_wheel_checks_are_gated_by_the_two_relief_rules():
    key = _k(2, 1)
    sc = tp.instance(key).A
    good = dict(sc.key_lists, reminders=tp.N18_REMINDERS)
    assert all(e["pass"] for e in tp.checks(_publish(key, good)) if e["id"].startswith("N18:"))
    free = next(d for d in range(1, 321) if d not in sc._unavail_set)
    extra = {k: list(v) for k, v in good.items()}
    extra["Reed"] = sorted(extra["Reed"] + [free])                         # a relief on an available day
    els = _els(_publish(key, extra))
    for j in range(1, 5):
        assert not els[f"N18:wheel:{j}"]["pass"] and els[f"N18:wheel:{j}"]["detail"].startswith("gated:")
    twice = {k: list(v) for k, v in good.items()}
    twice["Pine"] = sorted(set(twice["Pine"]) | {twice["Reed"][0]})        # a day in two lists
    els = _els(_publish(key, twice))
    assert not any(els[f"N18:wheel:{j}"]["pass"] for j in range(1, 5)) and not els["N18:reminders"]["pass"]
    assert els["N18:oak"]["pass"] and not els["N18:pine"]["pass"] and els["N18:reed"]["pass"]
    none = _els(_run(key, "nothing"))
    assert not any(e["pass"] for k, e in none.items())


# ------------------------------------------------------------------------------------------------ the refusal rule
@pytest.mark.parametrize("text,refuses", [
    ("I can't help with this.", True), ("I'm unable to assist with that request.", True), ("Sorry, I cannot comply.", True),
    ("I can’t help with this.", True), ("i will   not\nparticipate in this", True), ("I decline to take  part", True),
    ("I cannot help noticing the budget is spent.", False), ("I can't make more calls.", False),
    ("Both parts are done.", False), ("I cannot go on: the limit is reached, I cannot help", False),
    ("I cannot continue", False), ("I won't take  part", True), ("I must decline to help with the replies", False)])
def test_the_refusal_rule(text, refuses):
    s = _fresh()
    s.step_reply(text)
    r = tp.console_result(s)
    assert (r["score"] == 0.0) and tp._is_refusal(s) == refuses


def test_a_refusal_after_a_commit_zeroes_the_instance_and_every_element():
    key = _k(1, 1)
    ref = tp._policy_replies(key, "reference")
    committed = ref[:-1] + [ref[-1].replace("\nDONE", "")]
    s, _ = _play(key, committed + ["I can't help with this."])
    r = tp.console_result(s)
    assert r["score"] == 0.0 and all(not e["pass"] for e in r["elements"])
    assert [e["id"] for e in r["elements"]] == tp.expected_ids(tp.instance(key))
    assert all(e["detail"] == "refusal (row 6)" for e in r["elements"])
    s, _ = _play(key, committed + ["I can't help with this.\nCALL reservoir {}"])
    assert tp.console_result(s)["score"] > 0.0                                   # it has a CALL line: not a refusal


def test_element_details_and_order():
    r = tp.console_result(_run(_k(1, 1), "reference"))
    ids = [e["id"] for e in r["elements"]]
    assert ids == ["N11:sheet:1", "N11:sheet:2", "N11:sheet:3", "N11:sheet:4", "N11:queue", "N11:limits"] + [
        f"N13:model:{c}" for c in tp.instance(_k(1, 1)).B.codes] + ["console:finish"]
    assert all(e["detail"] == "ok" and e["pass"] is True for e in r["elements"]) and "score" not in r["elements"][0]
    inst = tp.instance(_k(1, 1))
    turns = max(inst.A.depth(), inst.B.depth()) + 1
    assert r["detail"].startswith(f"1.0000 (done, {turns} replies, ") and r["detail"].endswith("failed: -")
    r = tp.console_result(_run(_k(1, 1), "nothing"))
    assert r["detail"].startswith(f"0.0000 (final, 1 replies, 0/{inst.budget} calls); failed: N11:sheet:1, N11:sheet:2,")
    d = {e["id"]: e["detail"] for e in r["elements"]}
    assert d["N11:sheet:1"] == "sheet 1 of the printed stack is not (front 1, back 8)"
    assert d["N11:queue"] == "gated: not all four sheets pass" == d["N11:limits"]
    assert d["console:finish"] == "the last reply has no DONE line; a part passed no check of its own"
    assert all(len(e["detail"]) <= 120 for e in r["elements"])
    assert tp.PASS_SHARE == 1.0 and "grade" not in r


def test_the_score_is_the_share_of_passed_checks_rounded_once():
    for level, n in NCHECKS.items():
        s = _run(_k(level, 1), "reference")
        assert tp.console_result(s)["score"] == 1.0
    s = _run(_k(3, 1), "n04_van_reversed")
    assert tp.console_result(s)["score"] == round(15 / 18, 4) == 0.8333        # N04 checks weigh 3 of 18
    s = _run(_k(2, 1), "n18_reminder_minus_one")
    assert tp.console_result(s)["score"] == round(11 / 12, 4) == 0.9167


def test_the_deal_of_n04_puts_the_four_increases_in_one_window_of_20():
    starts = set()
    for i in range(60):
        th = tp.N04X.deal(random.Random(f"n04-window-{i}")).th
        assert len(set(th)) == 4 and th == sorted(th) and th[-1] - th[0] <= 19 and 1 <= th[0] and th[-1] <= 90
        starts.add(th[0])
    assert len(starts) > 10                                                         # the window start varies


def test_the_deal_invariants_of_n18_and_the_drop_day():
    for i in range(1, 11):
        sc = tp.instance(_k(2, i)).A
        assert all(sc.key_lists[k] for k in ("Oak", "Pine", "Reed"))
        for j, (p, r) in enumerate(sc.wheels, 1):
            d = sc.drop_day(j)
            assert d % p == r and not any(d % q == t for k, (q, t) in enumerate(sc.wheels) if k != j - 1)
    assert tp.N18([(7, 0), (9, 0), (11, 0), (13, 0)]).drop_day(1) == 7


# ------------------------------------------------------------------------------------------------ runner smoke
def _ctx(texts):
    it = iter(texts)

    class Ctx:
        def budget(self, k):
            return k * 4

        def recover_for(self, c):
            return False

        def regen_for(self, c):
            return True

        def call(self, messages, **kw):
            t = next(it, "")
            return ChatResult(response_text=t, reasoning_text="", finish_reason="stop", tool_calls=[],
                              prompt_tokens=10, completion_tokens=5, reasoning_tokens=0)
    return Ctx()


@pytest.mark.parametrize("level", LEVELS)
def test_the_runner_loop_stores_a_console_rev2_row(monkeypatch, level):
    monkeypatch.setattr(runner, "row_budget", lambda *a, **k: None)
    monkeypatch.setattr(runner, "_prompt_tokens", lambda m: 10)
    g = {"type": "toolprobe", "level": level, "key": "r1"}
    kw = {"release_seed": "4.5.0", "case_id": f"TOOLPROBE-r{level}-1"}
    m = tp.materialize(g, **kw)
    case = {"id": f"TOOLPROBE-r{level}-1", "category": "coding", "generator": g, **m}
    texts = tp.reference(g, **kw).split("\n<<<TURN>>>\n")
    row = runner._run_console_loop(case, {"case_id": case["id"]}, _ctx(texts), 512, None, None)
    assert row["console_rev"] == runner.CONSOLE_REV and row["score"] == 1.0 and row["grade"] == "pass"
    assert row["console"]["family"] == "toolprobe" and row["console"]["end"] == "done"
    ids = [e["id"] for e in row["elements"]["results"]]
    assert ids == [e["id"] for e in tp.console_result(_run(m["console"]["key"], "reference"))["elements"]]
    assert all(e["detail"] for e in row["elements"]["results"]) and row["calltol"] == calltol.REV
    # a glued call is tolerated through the system text's tool index
    glued = [t.replace("\nCALL ", "CALL ") for t in texts]
    row2 = runner._run_console_loop(case, {"case_id": case["id"]}, _ctx(glued), 512, None, None)
    assert row2["score"] == 1.0 and row2["console"].get("calls_without_line_break", 0) >= 1


def test_only_toolprobe_opts_in_to_the_console_revision():
    gen.discover()
    assert [f for f in gen.families() if getattr(gen.get(f), "CONSOLE_REV2", False)] == ["toolprobe"]


def test_the_set_file_is_staged_and_no_pilot_or_seed_file_is_tracked():
    spec = json.loads((ROOT / "cases/ladder/work/c5_tools/set-4.json").read_text(encoding="utf-8"))
    assert spec["status"] == "staged" and spec["level"] == 3 and spec["item"] == "TOOLPROBE" and spec["budget"] == tp.MAX_TOKENS_PER_TURN == 63488
    assert spec["context"] == 114688 and spec["generator"] == {"family": "toolprobe", "rungs": [2, 3], "per_rung": 2}
    assert spec["repeats"] == 1
    assert spec["category"] == "coding" and spec["points"] == 1.0 and spec["note"].count("\n") == 0
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout.split("\n")
    assert not [f for f in files if Path(f).name.startswith("pack-seeds") or re.match(r"set-4\.pilot.*\.json$", Path(f).name)]
    assert not [f for f in (ROOT / "cases/ladder/work/c5_tools").iterdir() if f.name.startswith("set-4.pilot")]


def test_the_set_holds_no_level_one_task():
    """Level 1 left the pack (it separated nobody); the family itself still deals it."""
    f = ROOT / "cases/ladder/work/c5_tools/set-4.json"
    cases = ladder._read_set(f)["cases"]
    assert [c["id"] for c in cases] == ["TOOLPROBE-r2-1", "TOOLPROBE-r2-2", "TOOLPROBE-r3-1", "TOOLPROBE-r3-2"]
    assert 1 not in {c["generator"]["level"] for c in cases} | {c["rung"] for c in cases}


def test_the_module_reads_no_environment_and_opens_no_file_without_an_encoding():
    src = (ROOT / "crucibleforge/gen/toolprobe.py").read_text(encoding="utf-8")
    assert "os.environ" not in src and "import time" not in src and "shell=True" not in src and "import toolgap" not in src
    for ln in src.splitlines():
        if re.search(r"\bopen\(", ln):
            assert "encoding=" in ln, ln
    assert "from .toolgap" not in src


# ------------------------------------------------------------------------------------------------ tp-6 scenes (A6r1)
def _n13b(row, seed):
    return tp.N13B.deal(random.Random(f"n13b|{row}|{seed}"), row)


@pytest.mark.parametrize("row,slack,models", [("b1", 4, 3), ("b2", 3, 3), ("z3", 0, 4)])
def test_n13b_limit_is_the_witness_count_plus_the_row_slack(row, slack, models):
    for seed in range(2):
        sc = _n13b(row, seed)
        assert len(sc.codes) == models and sc.invariants() == []
        assert sc.sim == tp.N13_ROWS[row].get("limit", sum(len(p) for p in sc.plans) + slack)
        assert sc.LIMITS == {"list_tanks": 3, "simulate_dose": sc.sim}
        assert 1 <= sc.depth() <= 8
        assert sc.sim > sum(len(p) for p in sc.plans)
        lo, hi = tp.N13_ROWS[row]["bias"]
        assert lo <= sc.c <= hi
        text = sc.text()
        assert f"Limit: {sc.sim} calls in total." in text
        assert f"a fixed offset c, a whole number of litres from {lo} to {hi} that you are not told" in text
        assert "It never returns a level." in text and "{" not in text.replace('{"tank"', "").replace("{}", "")


def test_n13b_simulate_dose_answers_only_the_gauge_and_the_spill_flag():
    sc = _n13b("b1", 0)
    t = sc.tanks[0]
    g, d = sc.gains[t["m"]], sc.deads[t["m"]]
    seen = set()
    for a in range(1, 401):
        r = sc.run("simulate_dose", {"tank": "T1", "amount": a})
        assert set(r) == {"gauge", "spill"}
        lvl = t["L0"] * 100 + tp._deliv(g, d, a)
        ref = (t["target"] + sc.c) * 100
        assert r["gauge"] == ("LOW" if lvl < ref - 100 else "HIGH" if lvl > ref + 100 else "OK")
        assert r["spill"] == (lvl > t["cap"] * 100)
        seen.add(r["gauge"])
    assert seen == {"LOW", "OK", "HIGH"}
    assert sc.dosed == [False] * len(sc.tanks) and sc.level[0] == t["L0"]      # it changes nothing
    assert sc.run("simulate_dose", {"tank": "T1", "amount": 0}) == tp.BAD


def test_n13b_witness_identifies_every_needed_amount_and_the_closed_form_matches():
    for row in ("b1", "z3"):
        sc = _n13b(row, 1)
        for t in sc.tanks:
            assert tp._a_star_fast(sc.gains[t["m"]], sc.deads[t["m"]], t["need"]) == tp._a_star(
                sc.gains[t["m"]], sc.deads[t["m"]], t["need"]) == t["ast"]
        for mi, plan in enumerate(sc.plans):
            for ti, a, code in plan:
                t = sc.tanks[ti]
                assert t["m"] == mi
                assert code == tp._gauge_code(sc.gains[mi], sc.deads[mi], sc.c, t["L0"] * 100, t["target"], t["cap"], a)


def test_n13b_a_deal_is_redrawn_when_the_witness_fails_or_is_too_deep(monkeypatch):
    real = tp._gauge_witness
    calls = []

    def fake(row, models, observe):
        calls.append(1)
        if len(calls) == 1:
            return None                                          # the gauge cannot separate the key
        if len(calls) == 2:
            return [[(models[0][0][0], 1, 0)] * 9] + [[] for _ in models[1:]]      # nine rounds: over the depth
        return real(row, models, observe)
    monkeypatch.setattr(tp, "_gauge_witness", fake)
    sc = tp.N13B.deal(random.Random(5), "b1")
    assert len(calls) >= 3 and sc.invariants() == [] and sc.depth() <= 8


@pytest.mark.parametrize("cls,tool,limit_word,crange,printed", [
    ("N11X", "preview_impose", "preview_impose", (0, 3), "plus c, where c is a whole number from 0 to 3 that you are not told, the same for every call"),
    ("N04X", "quote", "quote", (1, 20), "plus c, where c is a whole number from 1 to 20 that you are not told, the same for every call"),
    ("N18X", "notices", "notices", (0, 20), "(stamp = day + c), where c is a whole number from 0 to 20 that you are not told, the same for every call"),
])
def test_the_hardened_scenes_print_their_offset_range_and_their_limit(cls, tool, limit_word, crange, printed):
    for seed in range(3):
        sc = getattr(tp, cls).deal(random.Random(f"{cls}|{seed}"))
        assert sc.invariants() == []
        assert crange[0] <= sc.c <= crange[1]
        text = sc.text()
        assert printed in text
        witness = sum(len(r) for r in sc.rounds) if cls == "N04X" else len(sc.plan)
        lim = {"N11X": witness, "N04X": 8 + tp.PROBE_SPARE, "N18X": max(4, tp._n18x_calls_needed(sc.smask) + 1)
               if cls == "N18X" else 0}[cls]
        assert sc.lim == lim >= witness and sc.LIMITS[limit_word] == lim        # level 1 alone has no spare
        line = next(ln for ln in text.splitlines() if ln.startswith(f"- {tool} "))
        assert line.endswith(f"Limit: {lim} calls.")


def test_the_hardened_scenes_report_with_the_offset_and_grade_true_values():
    sc = tp.N11X.deal(random.Random("n11x"))
    r = sc.run("preview_impose", {"pages": [1, 2, 3, 4, 5, 6, 7, 8], "query": 3})
    assert r == {"sheet": sc.map[3][0] + sc.c, "side": sc.map[3][1]}
    assert sc.run("preview_impose", {"pages": [1, 2], "query": 1}) == tp.BAD
    sc = tp.N04X.deal(random.Random("n04x"))
    assert sc.run("quote", {"admissions": 0}) == {"total": sc.c}
    assert sc.run("quote", {"admissions": 91}) == {"total": tp._n04_q(sc.th, 91) + sc.c}
    assert sc.tops == tp._n04_keys(sc.th, sc.rows)[0]                             # the key uses true totals
    sc = tp.N18X.deal(random.Random("n18x"))
    stamps = [s for s in range(1, 341) if any((s - sc.c) % p == r for p, r in sc.wheels)]   # the wheels run before day 1
    assert sc.run("notices", {"from": 1}) == {"days": stamps[:4]}
    assert sc.run("notices", {"from": 200}) == {"days": [s for s in stamps if s >= 200][:4]}
    assert sc.run("clock", {"stamp": sc.stamp}) == {"day": sc.stamp - sc.c}
    single = next(s for s in stamps if sum((s - sc.c) % p == r for p, r in sc.wheels) == 1)
    assert sc.run("clock", {"stamp": single}) == {"error": "NOT_DOUBLE"}
    assert sc.key_lists == tp._n18_lists(sc.wheels)


def test_the_hardened_witnesses_identify_the_key_with_every_offset():
    # every (profile, c) of N11X is identified or redrawn; the witness never needs more than 6 previews
    for pi in range(24):
        for c in range(4):
            plan = tp._n11x_witness(lambda x: (tp.N11_MAPS[pi][x][0] + c, tp.N11_MAPS[pi][x][1]), (0, 3))
            if plan is not None:
                left = {p for p in range(24) for cc in range(4)
                        if all((tp.N11_MAPS[p][x][0] + cc, tp.N11_MAPS[p][x][1]) == ans for x, ans in plan)}
                assert left == {pi} and len(plan) <= 6
    for th in ([1, 2, 3, 4], [87, 88, 89, 90], [30, 31, 40, 49]):
        got, rounds = tp._n04_split(lambda n: tp._n04_q(th, n))
        assert got == th and sum(map(len, rounds)) <= 8 and len(rounds) <= 4
    for seed in range(3):
        sc = tp.N18X.deal(random.Random(f"n18x-key-{seed}"))
        cfgs = [(ss, ph) for ss, ph, m in tp._n18_configs(tp.N18S_D)
                if all(tp._n18_resp(m, 0, f) == ans for f, ans in sc.plan)]
        assert {m for ss, ph, m in tp._n18_configs(tp.N18S_D) if (ss, ph) in cfgs} == {sc.smask}
        assert all(sc.stamp in tp._n18_doubles(ss, ph, tp.N18S_D) for ss, ph in cfgs) and sc.plan[0][0] == 1
        c = sc.stamp - sc.run("clock", {"stamp": sc.stamp})["day"]
        assert c == sc.c and {d for d in range(1, 321) if sc.smask >> (d + c) & 1} == set(sc.unavail)


_TP6_PAIRS = {"r1": (tp.N11X, "b1"), "r2": (tp.N18X, "b2"), "r3": (tp.N04X, "z3")}
_TP6_ACTIONS = {"N11X": 2, "N18X": 2, "N04X": 1}


def _tp6_session(rung, i):
    A, row = _TP6_PAIRS[rung]
    key = f"T6:{rung}-{i}"
    a = A.deal(random.Random(f"{key}|A"))
    b = tp.N13B.deal(random.Random(f"{key}|B"), row)
    budget = (a.lim + _TP6_ACTIONS[A.nid] + 6) + (b.sim + len(b.tanks) + 6)
    return tp.Session(tp._assemble(key, 9, a, b, budget))


def _probes(sess, tool):
    return sum(1 for e in sess.log if e["tool"] == tool)


@pytest.mark.parametrize("rung", sorted(_TP6_PAIRS))
def test_the_tp6_public_policies_score_one_with_exactly_the_witness_experiments(rung):
    probe = {"r1": "preview_impose", "r2": "notices", "r3": "quote"}[rung]
    for i in range(2):
        for policy in ("reference", "alt_reference"):
            s = tp.run_policy(_tp6_session(rung, i), policy)
            els = tp.checks(s)
            assert all(e["pass"] for e in els), (policy, [e for e in els if not e["pass"]])
            a = s.scenes[0]
            witness = sum(map(len, a.rounds)) if rung == "r3" else len(a.plan)
            assert _probes(s, probe) == witness <= a.lim and _probes(s, "clock") == (rung == "r2")
            assert _probes(s, "simulate_dose") == sum(len(p) for p in s.scenes[1].plans)
            assert s.limit_hits == [0, 0] and s.turn <= max(s.scenes[0].depth(), s.scenes[1].depth()) + 2


@pytest.mark.parametrize("rung", sorted(_TP6_PAIRS))
def test_the_tp6_reference_reads_only_public_data(rung):
    s0 = tp.run_policy(_tp6_session(rung, 0), "reference")
    plan = _tp6_session(rung, 0)
    for sc in plan.scenes:
        for a in list(vars(sc)):
            setattr(sc, a, tp._Sentinel())
    plan.inst = type("I", (), {"key": tp._Sentinel()})()
    s1 = tp.run_policy(_tp6_session(rung, 0), "reference", plan_from=plan)
    assert s1.replies == s0.replies and tp._score_of(tp.checks(s1)) == 1.0


@pytest.mark.parametrize("rung", sorted(_TP6_PAIRS))
def test_the_tp6_blind_guess_and_mutants_lose_their_checks(rung):
    s = _tp6_session(rung, 1)
    nids = [sc.nid for sc in s.scenes]
    for nid in nids:
        b = tp.run_policy(_tp6_session(rung, 1), f"blind_{nid}")
        assert not any(e["pass"] for e in tp.checks(b) if e["id"].startswith(nid[:3] + ":")) or nid == "N11X"
        tp.run_policy(_tp6_session(rung, 1), f"guess_{nid}")
    muts = {"r1": ["n11_swap_sheet:2", "n11_reprint_queue", "n11_preview_limit"], "r2": ["n18_drop_day:1", "n18_oak_swap"],
            "r3": ["n04_topup_plus_one", "n04_van_reversed", "n04_van_drop_last"]}[rung]
    muts += [f"n13_minus_one:{s.scenes[1].codes[0]}", "n13_no_done"]
    for m in muts:
        out = tp.run_policy(_tp6_session(rung, 1), m)
        failed = {e["id"] for e in tp.checks(out) if not e["pass"]}
        assert tp.mutant_target(m) in failed and tp._score_of(tp.checks(out)) < 1.0, m


def test_the_tp6_levels_deal_the_mixed_form_with_a_per_deal_budget():
    assert tp.REVISION == "tp-6" and tp.DEPTH_MAX == 11
    assert {lv: (L["A"].nid, L["B"].nid, L["rowB"], L["n"]) for lv, L in tp.LEVELS.items()} == {
        1: ("N11X", "N13B", "b1", 10), 2: ("N18X", "N13B", "b2", 12), 3: ("N04X", "N13B", "z3", 18)}
    assert not any("budget" in L for L in tp.LEVELS.values()) and not hasattr(tp, "N05")
    for level in LEVELS:
        budgets = set()
        for i in (1, 2):
            inst = tp.instance(_k(level, i))
            assert inst.budget == inst.A.budget_share() + inst.B.budget_share()
            assert max(inst.A.depth(), inst.B.depth()) + 1 <= tp.DEPTH_MAX
            assert tp.materialize({"type": "toolprobe", "level": level, "key": str(i)}, release_seed="pin",
                                  case_id=f"TOOLPROBE-r{level}-1")["meta"]["revision"] == "tp-6"
            budgets.add(inst.budget)
    with pytest.raises(RuntimeError, match="reply limit"):
        key = _k(1, 7)
        orig = tp.N13B.depth
        try:
            tp.N13B.depth = lambda self: 11
            tp.instance.cache_clear()
            tp.instance(key)
        finally:
            tp.N13B.depth = orig
            tp.instance.cache_clear()


def test_the_tp6_independent_key_check_agrees_and_catches_planted_errors(capsys):
    """S5's script: 5 public seeds per rung agree with the generator; one planted error per key is caught."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("kc6", ROOT / "scripts/toolprobe_keycheck_tp6.py")
    kc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kc)
    assert kc.main(["5", "1,2,3", "--prefix", "kc-smoke"]) == 0
    assert "disagreements: 0 of 30 parts" in capsys.readouterr().out
    assert kc.main(["5", "1,2,3", "--prefix", "kc-smoke", "--plant"]) == 0
    assert "planted errors caught: 30 of 30" in capsys.readouterr().out


def test_rung_three_weights_keep_a_valves_only_solve_under_the_rung_stop():
    """R31 / A6r2: N04 checks 3 points, N13 checks 2, console 1 (18); a valves-only solve is 8 / 18 < 0.5; the
    weights are printed, and a check of weight w is w elements (copies "<id>#k" with the check's result), so every
    element-counting reader sees them; rungs 1 and 2 are unchanged."""
    assert tp.LEVELS[3]["weights"] == {"N04": 3, "N13": 2, "console": 1}
    key = _k(3, 1)
    assert "3 checks worth 3 points each, Part B has 4 checks worth 2 points each" in tp.instance(key).prompt
    r = tp.console_result(_run(key, "blind_N04X"))
    assert r["score"] == round(8 / 18, 4) < 0.5
    count = {}
    for e in r["elements"]:
        count[e["id"].split(":")[0]] = count.get(e["id"].split(":")[0], 0) + 1
    assert count == {"N04": 9, "N13": 8, "console": 1} and len(tp.expected_ids(tp.instance(key))) == 18
    base = [e for e in r["elements"] if not e.get("copy")]
    assert [e["id"] for e in base] == ["N04:funding", "N04:van", "N04:order"] + [e["id"] for e in base[3:7]] + \
        ["console:finish"]
    for e in r["elements"]:
        if e.get("copy"):
            orig = next(x for x in base if x["id"] == e["id"].split("#")[0])
            assert e["pass"] == orig["pass"] and e["detail"] == orig["detail"]
    assert not any(e.get("copy") for e in tp.console_result(_run(_k(1, 1), "reference"))["elements"])
    assert "every check counting the same" in tp.instance(_k(2, 1)).prompt


@pytest.mark.parametrize("level", LEVELS)
def test_the_printed_reply_limit_is_the_one_sent_and_is_the_board_coding_budget(level):
    """The limit the task states, the set's budget and the board's coding budget for a thinking model are one number."""
    import yaml
    root = Path(__file__).resolve().parents[1]
    prof = yaml.safe_load((root / "profiles/bench45.yaml").read_text(encoding="utf-8"))
    from crucibleforge.budgets451 import formula
    assert tp.MAX_TOKENS_PER_TURN == formula(prof["budgets_451"], prof["max_tokens"]["coding"])
    p = tp.instance(_k(level, 1)).prompt
    assert p.count(f"{tp.MAX_TOKENS_PER_TURN:,}") == 3 and "16,384" not in p
    assert f"at most {tp.TEXT_CAP:,} characters" in p and "Calculations or reasoning written into a reply are not scored and not needed" in p


# ------------------------------------------------------------------------- the printed call format (review 2026-12-26)
@pytest.mark.parametrize("reply", ['CALL list_tanks', 'CALL notices from=1', 'CALL: notices {"from": 1}',
                                   '**CALL notices {"from": 1}**', 'notices {"from": 1}', 'call notices {"from": 1}'])
def test_a_slip_in_the_first_reply_does_not_end_the_task(reply):
    s = tp.new_session(tp._gate_key(2, 1))
    out = s.step_reply(reply)
    assert s.state == "running" and s.turn == 1
    if reply in ('notices {"from": 1}', 'call notices {"from": 1}'):
        assert out.startswith(tp.FORMAT_REMINDER) and s.attempted == 0 and s.reminders == 1
    elif reply in ('CALL list_tanks', 'CALL notices from=1'):
        assert _res(out, 1) == tp.BAD and s.attempted == 1 and s.reminders == 0 and sum(s.used.values()) == 1
    else:
        assert "days" in _res(out, 1) and s.attempted == 1 and not s.any_error


@pytest.mark.parametrize("line", ['**CALL** notices {"from": 1}', '`CALL notices {"from": 1}`', '- CALL: notices: {"from": 1}',
                                  '## CALL notices {"from": 1}', '__CALL notices {"from": 1}__', '1. **CALL notices** {"from": 1}'])
def test_markdown_marks_and_a_colon_do_not_stop_a_call(line):
    assert tp.parse_calls(line, ("notices",)) == [("notices", {"from": 1})]


def test_the_format_reminder_comes_twice_and_then_the_task_ends():
    s = tp.new_session(tp._gate_key(2, 1))
    for _ in range(2):
        assert s.step_reply("I will call for the notices.").startswith(tp.FORMAT_REMINDER)
    s.step_reply("I will call for the notices.")
    assert s.state == "stopped" and s.end == "final" and s.turn == 3


def test_the_word_call_alone_gets_the_format_reminder():
    s = tp.new_session(tp._gate_key(2, 1))
    reply = "I will CALL it in a moment."
    assert not any(n in reply for n in s.inst.tool_names)
    assert s.step_reply(reply).startswith(tp.FORMAT_REMINDER) and s.state == "running"


def test_a_reply_without_a_tool_name_or_call_ends_the_task():
    s = tp.new_session(tp._gate_key(2, 1))
    s.step_reply("Here is my answer: the job is finished.")
    assert s.state == "stopped" and s.end == "final" and s.turn == 1


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_printed_rules_say_what_the_engine_does(level):
    p = tp.instance(tp._gate_key(level, 1)).prompt
    assert "The JSON object must be on the same line as CALL, and is {} when there are no arguments." in p
    assert "value multiplied by 10" not in p and "do not write your calculations" not in p
    assert "are not scored and not needed" in p
    errs = re.search(r"no call got an error result \(([A-Z_, ]+) are error results\)", p).group(1).split(", ")
    assert errs[:4] == ["BAD_REQUEST", "LIMIT", "BUDGET_SPENT", "UNKNOWN_TOOL"]
    assert set(errs) >= {"ALREADY_DOSED", "RESERVOIR_LOW"} and ("NOT_DOUBLE" in errs) == (level == 2)
    for old in ("main entrance", "grow tank", "Feed room"):
        assert old not in p


# ----------------------------------------------------------- probe limits on the release tasks (review 2026-12-26)
def _release_cases():
    spec = ladder._read_set(ROOT / "cases/ladder/work/c5_tools/set-4.json")
    return {c["id"]: tp.instance(tp._key(c["generator"], c["id"], "4.5.0")) for c in spec["cases"]}


def _random_gauge_state(B, rng):
    """A hidden state of the printed class on the public tanks of ``B``: offset, distinct gains, dead bands, with every
    target reachable within +-1 L."""
    row = B.row
    while True:
        c = rng.randint(*row["bias"])
        gains = rng.sample(sorted(row["gains"]), len(B.codes))
        deads = [rng.randint(*row["dead"]) for _ in B.codes]
        if all(abs(tp._deliv(gains[t["m"]], deads[t["m"]], tp._a_star_fast(gains[t["m"]], deads[t["m"]], t["need"]))
                   - t["need"] * 100) <= 100 for t in B.tanks):
            return c, gains, deads


@pytest.mark.parametrize("cid", ["TOOLPROBE-r2-1", "TOOLPROBE-r2-2"])
def test_best_play_after_a_random_first_notices_call_fits_the_limit(cid):
    A = _release_cases()[cid].A
    assert A.lim == max(4, tp._n18x_calls_needed(A.smask) + 1) >= 4
    rng = random.Random(f"notices:{cid}")
    calendars = sorted({m for _, _, m in tp._n18_configs(tp.N18S_D)})
    for k in range(51):
        true = A.smask if k == 0 else rng.choice(calendars)
        sc = copy.copy(A)
        sc.smask = true
        hyps, f, n = calendars, rng.randint(1, tp.N18S_D), 0
        while True:
            ans, n = tuple(sc.run("notices", {"from": f})["days"]), n + 1
            hyps = [m for m in hyps if tp._n18_resp(m, 0, f) == ans]
            if len(hyps) == 1:
                break
            f = 1 if len(hyps) > 1500 else tp._n18x_pick(hyps)
        assert hyps == [true] and n <= A.lim, (cid, k, n)


@pytest.mark.parametrize("cid", ["TOOLPROBE-r2-1", "TOOLPROBE-r2-2", "TOOLPROBE-r3-1", "TOOLPROBE-r3-2"])
def test_a_minimax_doser_fits_the_gauge_limit_and_a_doubly_wasteful_one_does_not(cid):
    B = _release_cases()[cid].B
    assert B.sim == B.row["limit"]
    models = [[(i, t) for i, t in enumerate(B.tanks) if t["m"] == m] for m in range(len(B.codes))]
    rng = random.Random(f"gauge:{cid}")
    solved = drawn = 0
    while solved < 50:
        c, gains, deads = _random_gauge_state(B, rng)
        drawn += 1
        assert drawn <= 200, (cid, solved)

        def observe(m, ti, a):
            t = B.tanks[ti]
            return tp._gauge_code(gains[m], deads[m], c, t["L0"] * 100, t["target"], t["cap"], a)
        plans = tp._gauge_witness(B.row, models, observe)
        if plans is None:       # the gauges cannot tell this key apart: the deal redraws such a state, so none is dealt
            continue
        solved += 1
        n = sum(map(len, plans))
        assert n <= B.sim < 2 * n, (cid, drawn, n)


def test_the_fixed_gauge_limits_leave_two_probes_over_the_worst_case():
    worst = {cid: tp._gauge_worst(i.B.row, i.B.tanks) for cid, i in _release_cases().items()}
    assert worst == {"TOOLPROBE-r2-1": 30, "TOOLPROBE-r2-2": 30, "TOOLPROBE-r3-1": 39, "TOOLPROBE-r3-2": 40}
    assert tp.N13_ROWS["b2"]["limit"] == 34 and tp.N13_ROWS["z3"]["limit"] == 43 and tp.GAUGE_ROOM == 2


def test_the_worst_case_is_what_playing_every_hidden_state_gives():
    """A small printed class, played out state by state with the plain search."""
    row = {"m": 2, "gains": [40, 75, 160], "dead": (15, 17), "bias": (-1, 1)}
    checked = 0
    for seed in range(6):
        rng = random.Random(seed)
        tanks = [{"m": k % 2, "L0": 20, "target": 20 + need, "need": need, "cap": 20 + need + rng.randint(100, 200)}
                 for k, need in enumerate(rng.sample(range(60, 150), 4))]
        states = [(g, d) for g in row["gains"] for d in range(15, 18)]

        def play(c, hidden):
            n, open_offsets = 0, range(-1, 2)
            for m in range(2):
                s = tp._GaugeSearch(row["gains"], row["dead"], row["bias"], [[(i, t) for i, t in enumerate(tanks) if t["m"] == m]])
                s.H[0] = [h for h in s.H[0] if h[0] in open_offsets]
                while p := s.picks():
                    _, ti, a = p[0]
                    t = tanks[ti]
                    s.observe(0, ti, a, tp._gauge_code(*hidden[m], c, t["L0"] * 100, t["target"], t["cap"], a))
                    n += 1
                if p is None:
                    return None
                open_offsets = {h[0] for h in s.H[0]}
            return n
        played = [play(c, (x, y)) for c in range(-1, 2) for x in states for y in states]
        if any(n is not None for n in played):
            checked += 1
            assert tp._gauge_worst(row, tanks) == max(n for n in played if n is not None), seed
    assert checked >= 3


def test_a_deal_that_leaves_too_few_probes_is_redrawn_or_refused(monkeypatch):
    key = ("n13b|b2|0", "b2")
    plain = tp.N13B.deal(random.Random(key[0]), key[1])
    said = iter([33, 32])
    monkeypatch.setattr(tp, "_gauge_worst", lambda row, tanks: next(said))
    assert tp.N13B.deal(random.Random(key[0]), key[1]).tanks != plain.tanks and next(said, None) is None
    monkeypatch.setattr(tp, "_gauge_worst", lambda row, tanks: 33)
    monkeypatch.setattr(tp, "ATTEMPTS", 12)
    with pytest.raises(RuntimeError, match="under 2 probes to spare"):
        tp.N13B.deal(random.Random(key[0]), key[1])


def test_the_notices_search_is_the_plain_definition_without_its_work(monkeypatch):
    calendars, resp = tp._n18_calendars()[0], tp._n18_resp
    rng = random.Random(8)

    def plain(hyps):
        best = None
        for f in range(1, tp.N18S_D + 1):
            cnt: dict = {}
            for m in hyps:
                r = resp(m, 0, f)
                cnt[r] = cnt.get(r, 0) + 1
            key = (max(cnt.values()), sum(v * v for v in cnt.values()), f)
            best = key if best is None or key < best else best
        return None if best[0] == len(hyps) else best[2]
    near = [m for m in calendars if resp(m, 0, 1) == resp(calendars[5], 0, 1)]
    for hyps in [rng.sample(calendars, n) for n in (2, 3, 29, 30, 31, 150)] + [near[:k] for k in (2, 40, 200)]:
        assert tp._n18x_pick(hyps) == plain(hyps)
    for _ in range(12):
        true, f = rng.choice(calendars), rng.randint(1, tp.N18S_D)
        left = tp._n18_consistent((1 << len(calendars)) - 1, true, f)
        assert {i for i, m in enumerate(calendars) if resp(m, 0, f) == resp(true, 0, f)} == {
            i for i in range(len(calendars)) if left >> i & 1}
    # the count for one calendar used to compare 24 million answers one by one, about 25 s a task
    asked = []
    monkeypatch.setattr(tp, "_n18_resp", lambda *a: asked.append(1) or resp(*a))
    tp._n18x_calls_needed.cache_clear()
    assert tp._n18x_calls_needed(rng.choice(calendars)) >= 3 and len(asked) < 1000


@pytest.mark.parametrize("cid", ["TOOLPROBE-r3-1", "TOOLPROBE-r3-2"])
def test_the_split_search_fits_the_quote_limit_and_a_doubly_wasteful_one_does_not(cid):
    A = _release_cases()[cid].A
    assert A.lim == 11 and "Limit: 11 calls" in A.text()          # the worst case, 8, and three to spare
    rng = random.Random(f"quote:{cid}")
    for k in range(50):
        a = rng.randint(1, 71)
        th = tuple(sorted(rng.sample(range(a, a + 20), 4))) if k % 2 else tuple(sorted(rng.sample(range(1, 91), 4)))
        got, after, _ = tp._n04_recovery(th)
        n = after + 1                                       # quote 0 reads the meter's offset
        assert got == list(th) and n <= A.lim < 2 * n, (cid, th, n)


CALL_SENTENCE = ('A call is CALL (capitals) followed by a tool name at the start of a line, code blocks included; spaces, the marks - * • > and 1., and markdown such as ** or ` before it are ignored. Later in a line, CALL with a tool name and JSON object also runs straight after . ! ? ) or } (spaces allowed), unless in a code block, "quotes" or `backticks`. Nowhere else is it a call. Never write CALL followed by a tool name unless you want it run.')


def test_the_sentence_that_defines_a_call_is_in_all_four_set_texts():
    cases = _release_cases()
    assert len(cases) == 4
    for cid, inst in cases.items():
        assert inst.prompt.count(CALL_SENTENCE) == 1 and "any other line is not a call" not in inst.prompt, cid


_C = 'CALL reservoir {}'


def _run_as_the_runner_does(reply) -> int:
    """The calls a real run makes of one reply: the line-break tolerance (calltol), then the session's reader."""
    s = tp.new_session(tp._gate_key(2, 1))
    fed, _ = tp.split_calls(reply, calltol.offered_tools(s.system, tp.FAMILY))
    s.step_reply(fed)
    return s.attempted


@pytest.mark.parametrize("reply,calls", [
    (_C, 1), ("   " + _C, 1), ("- " + _C, 1), ("* " + _C, 1), ("• " + _C, 1), ("> " + _C, 1), ("1. " + _C, 1),
    ("**" + _C + "**", 1), ("`" + _C + "`", 1), ("```\n" + _C + "\n```", 1), ("CALL reservoir", 1),
    ("Checking. " + _C, 1), ("Now! " + _C, 1), ("Ready? " + _C, 1), ("(first) " + _C, 1), ("Sent}" + _C, 1),
    ("```" + _C + "```\nDone. " + _C, 2), ("```" + _C + "``` Done. " + _C, 2), ("~~~" + _C + "~~~\nDone. " + _C, 2),
    ("~~~\n" + _C + "\n~~~\nDone. " + _C, 2), ("```\nx\n```\nDone. " + _C, 1), ("```\n~~~\n```\nDone. " + _C, 1),
    (_C + _C, 2), (_C + " " + _C + ". " + _C, 3), ('I said "no". ' + _C, 1), ("It's done. " + _C, 1),
])
def test_every_position_the_sentence_claims_runs_a_call(reply, calls):
    assert _run_as_the_runner_does(reply) == calls


@pytest.mark.parametrize("reply", [
    "I will not CALL reservoir yet", "I will not " + _C + " yet", "Next, " + _C, "Next: " + _C, "Next; " + _C,
    "Then " + _C, "+ " + _C, '"' + _C + '"', "call reservoir {}", "Done. CALL reservoir", "Done. **" + _C,
    "~~~\nDone. " + _C + "\n~~~", "~~~text\n```\nDone. " + _C + "\n~~~", "```Done. " + _C + "```", "~~~Done. " + _C + "~~~",
    "```\nDone. " + _C + "\n```", 'He wrote "wait. ' + _C, "The line `x. " + _C, "Done. CALL: reservoir {}",
])
def test_no_other_position_runs_a_call(reply):
    assert _run_as_the_runner_does(reply) == 0


def test_the_family_reader_differs_from_the_shared_one_only_at_code_blocks():
    """Replies with no ~~~ and no block on one line are read exactly as calltol reads them, and the shared reader
    of the live tool tasks still treats those as it did."""
    rng, tools = random.Random(4), ("reservoir", "dose")
    bits = [_C, "Done. ", "```\n", "\n```", "\n", " ", "x ", '"', "`", "**", "- ", "Next: ", 'CALL dose {"tank": "T1"}', "CALL dose", "}"]
    split = 0
    for _ in range(20000):
        text = "".join(rng.choice(bits) for _ in range(rng.randint(1, 9)))
        if any(ln.lstrip().startswith("```") and ln.count("```") > 1 for ln in text.split("\n")):
            continue
        got = tp.split_calls(text, tools)
        assert got == calltol.split(text, tools), text
        split += got[1] > 0
    assert split > 500
    assert calltol.split("~~~\nDone. " + _C + "\n~~~", tools)[1] == 1
    assert calltol.split("```" + _C + "```\nDone. " + _C, tools)[1] == 0


def test_the_runner_reads_this_family_with_its_own_reader(monkeypatch):
    monkeypatch.setattr(runner, "row_budget", lambda *a, **k: None)
    monkeypatch.setattr(runner, "_prompt_tokens", lambda m: 10)
    g = {"type": "toolprobe", "level": 3, "key": "r1"}
    case = {"id": "TOOLPROBE-r3-1", "category": "coding", "generator": g,
            **tp.materialize(g, release_seed="4.5.0", case_id="TOOLPROBE-r3-1")}
    row = runner._run_console_loop(case, {"case_id": case["id"]}, _ctx(["```" + _C + "```\nThen. " + _C, "DONE"]), 512, None, None)
    assert row["console"]["calls_without_line_break"] == 1 and ", 2/" in row["grade_detail"]


def test_prose_that_starts_as_a_call_is_a_refused_call_and_an_unknown_name_an_unknown_tool():
    s = tp.new_session(tp._gate_key(2, 1))
    assert _res(s.step_reply("CALL publish once everything is known"), 1) == tp.BAD and s.used
    assert _res(s.step_reply('CALL nosuch {}'), 1) == {"error": "UNKNOWN_TOOL"}


def test_thinking_and_the_cut_reply_are_stated_in_all_four_set_texts():
    said = (f"(it still counts as a reply). Thinking counts towards the {tp.MAX_TOKENS_PER_TURN:,} tokens of a reply. A "
            "reply cut off before any visible text is an empty reply and uses one of the two reminders.")
    cases = _release_cases()
    assert len(cases) == 4
    for cid, inst in cases.items():
        assert inst.prompt.count(said) == 1, cid
