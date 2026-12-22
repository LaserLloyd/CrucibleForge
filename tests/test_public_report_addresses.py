"""``report --public``: no file of a public board quotes an address of the machine it was made on."""
from __future__ import annotations

import json

import pytest
from test_board41_public_golden_20261115 import ROWS

from crucibleforge import config, report


def test_a_failed_runs_error_text_is_scrubbed_in_every_public_file(tmp_path, monkeypatch):
    res = tmp_path / "results"
    res.mkdir()
    label = sorted(ROWS)[0]
    (res / f"transcripts_{label}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in ROWS[label]),
                                                    encoding="utf-8")
    error = 'unreachable at http://rig.tail1234.ts.net:1234/v1 ("refused"), then 192.0.2.9:1234 and gpu-box.local: ' \
            'already leased: lease 0a1b2c3d4e5f (otherprogram) holds CUDA [1]'
    (res / f"meta_{label}.json").write_text(json.dumps({"label": label, "failed": True, "error": error}),
                                            encoding="utf-8")
    monkeypatch.setattr(config, "RESULTS_DIR", res)
    out = tmp_path / "public"
    report.generate(None, write=True, public=True, out_dir=out, cfg={})
    for name in ("report.md", "failures.md", "report.json", "report.html"):
        text = (out / name).read_text(encoding="utf-8")
        assert not [x for x in ("tail1234", "192.0.2.9", "gpu-box", "otherprogram", "CUDA") if x in text], name
    json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert "run FAILED" in (out / "failures.md").read_text(encoding="utf-8")
    # the operator's own board keeps the address: it is what they need to fix it
    report.generate(None, write=True, cfg={})
    assert "tail1234" in (res / "failures.md").read_text(encoding="utf-8")


def test_a_public_board_keeps_the_engines_own_stop_reasons_and_nothing_else():
    keep = ["stopped (SIGTERM)", "stopped: spend cap reached ($5.61 of the $6.00 run cap)"]
    tok = report._PUBLIC_WORDS.set(True)
    try:
        assert [report.shown_error(t) for t in keep] == keep
        assert "otherprogram" not in report.shown_error("stopped: lease refused, otherprogram holds the card")
        meta = {"error": "x at otherprogram", "ladder": [{"error": keep[0]}, {"error": "otherprogram"}], "ctx": 1}
        got = report._public_errors(meta)
        assert "otherprogram" not in json.dumps(got) and got["ladder"][0]["error"] == keep[0] and got["ctx"] == 1
    finally:
        report._PUBLIC_WORDS.reset(tok)
    assert report.shown_error("x at otherprogram") == "x at otherprogram"


def test_home_folders_are_scrubbed():
    from crucibleforge.templates.board.render_html import scrub
    who, bs = "someone", chr(92)
    home, users = "/" + "home/", bs + "Users" + bs
    for t in (f"no space: {home}{who}/bench/results/x.jsonl", f"/var{home}{who}/x", f"/Users/{who}/x",
              f"C:{users}{who}{bs}x"):
        assert "someone" not in scrub(t) and "[path]" in scrub(t)
    assert scrub("the home page and /var/log/x") == "the home page and /var/log/x"


FILES = ("report.md", "failures.md", "report.json", "report.html")
#: real formats of the client around invented server words
REFUSALS = [
    'HTTP 507: {"error":{"message":"Cannot load: 12.1 GiB is used by otherprogram.exe (pid 4242) on CUDA 1"}}',
    'HTTP 503: {"error":{"message":"otherprogram/chat-7b is busy (1 in flight)","code":"model_busy"}}',
    'HTTP 409: {"error":{"message":"CUDA 1 is in use by otherprogram"}}',
    "HTTP 409: gpu_leased by otherprogram",
    "requested 'm' but server answered from 'otherprogram/m'",
    "lease 0a1b2c3d4e5f (otherprogram) holds CUDA [1]",
]
WINDOWS = [
    "lease refused (HTTP 409): already leased: lease 0a1b (otherprogram) holds CUDA [1]",
    "lease refused (HTTP 409): {'message': 'otherprogram holds CUDA [1]'}",
    "profile load of pub/m rejected (HTTP 409: {'error': 'otherprogram'})",
    "will not evict a serving model after waiting 900s: otherprogram-7b (1 active, ready)",
    'warm-up of pub/m failed: HTTP 503: {\n "error": {\n  "message": "otherprogram (is) loading"}}',
    "render lease(s) [('otherprogram', [1])] still stand on [1] after 240s vacate wait",
]


def _render(tmp_path, monkeypatch, rows=None, meta=None):
    """(public texts, the operator's texts) of one model whose errored row is printed on the operator's board."""
    res = tmp_path / "results"
    res.mkdir()
    label = "deepseek-r1-0528-8b"
    all_rows = [dict(r) for r in ROWS[label]]
    if rows:
        i = next(i for i, r in enumerate(all_rows) if r.get("category") == "tooluse")
        all_rows[i] = {**all_rows[i], "grade": "error", "error_kind": "transport", "response": "", "error": rows,
                       "grade_detail": rows[:300]}
    (res / f"transcripts_{label}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in all_rows), encoding="utf-8")
    (res / f"meta_{label}.json").write_text(json.dumps({"label": label, **(meta or {})}), encoding="utf-8")
    monkeypatch.setattr(config, "RESULTS_DIR", res)
    out = tmp_path / "public"
    report.generate(None, write=True, public=True, out_dir=out, cfg={})
    public = {n: (out / n).read_text(encoding="utf-8") for n in FILES}
    report.generate(None, write=True, cfg={})
    return public, {n: (res / n).read_text(encoding="utf-8") for n in FILES}


@pytest.mark.parametrize("text", REFUSALS)
def test_no_public_file_quotes_a_servers_refusal_from_a_row(tmp_path, monkeypatch, text):
    public, own = _render(tmp_path, monkeypatch, rows="transport failure: " + text)
    assert "otherprogram" in own["failures.md"] + own["report.json"], "the row is not printed: the test proves nothing"
    assert not [n for n, t in public.items() if "otherprogram" in t]


@pytest.mark.parametrize("why", WINDOWS)
def test_no_public_file_quotes_a_refusal_from_the_window_warning(tmp_path, monkeypatch, why):
    warn = (f"the rig would not serve the wide window 98304 ({why}); this round runs at 77824 and each fixed budget "
            "that no longer fits is clamped and stamped (budget_clamp)")         # runner's own words
    public, own = _render(tmp_path, monkeypatch, meta={"warnings": [warn]})
    assert "otherprogram" in own["report.json"]
    assert not [n for n, t in public.items() if "otherprogram" in t]
    assert "wide window 98304; this round runs at 77824" in public["report.json"]


def test_a_model_copys_placement_names_nobody_else(tmp_path, monkeypatch):
    plan = {"loaded_by": "api:/api/models/{id}/load (otherprogram)", "placement": {
        "copies": [{"name": "b", "died": "did not come up: otherprogram holds CUDA [1]"}],
        "notes": ["copy b dropped: otherprogram holds CUDA [1]"]}}
    public, _ = _render(tmp_path, monkeypatch, meta={"plan": plan, "rounds": [{"plan": plan}]})
    assert not [n for n, t in public.items() if "otherprogram" in t]
    shown = {"api:/load (crucibleforge)": "api:/load (crucibleforge)", "otherprogram": "another client",
             "jit:/v1/chat (otherprogram)": "jit:/v1/chat", "client otherprogram": "another client"}
    assert {k: report._public_errors({"loaded_by": k})["loaded_by"] for k in shown} == shown


def test_the_clients_own_words_about_a_stream_stay():
    for t in ("transport failure: no data event for 2700s, only keep-alive comments (ceiling 2700s, after 2702s)",
              "transport failure: no data from the server for 600s (stalled after 610s)"):
        assert report._no_server_text(t) == t


@pytest.mark.parametrize("text,gone", [
    ("cannot reach 192." + "168.3.4.", "168.3"), ("host_192." + "168.3.4_x", "168.3"), ("version 100." + "101.2.3", "100.1"),
    ("at 10." + "1.2.3:8080, then", "1.2.3"), ("[fd7a:115c:a1e0::1234]:1234 refused", "fd7a"),
    ("fe80::1%eth0 refused", "fe80"), ("at 2001:db8::7 refused", "2001"), ("[::1]:8080", "::1")])
def test_addresses_are_scrubbed_in_every_form(text, gone):
    from crucibleforge.templates.board.render_html import scrub
    assert gone not in scrub(text) and "[host]" in scrub(text)


@pytest.mark.parametrize("text", ["version 1.26.8.28", "version 10.2.3", "8.5 of 10.0", "at 12:30:45 on 2026-12-23",
                                  "std::vector", "[1:2:3]", "a[::2]", "a[1::2]", "a[::10]", "2024::x", "qwen3.8-27b-q8_0"])
def test_ordinary_text_is_left_alone(text):
    from crucibleforge.templates.board.render_html import scrub
    assert scrub(text) == text


def test_no_public_file_quotes_the_reason_of_an_unreadable_verdict(tmp_path, monkeypatch):
    res = tmp_path / "results"
    res.mkdir()
    for label in ROWS:
        rows = [{**r, "judge": {"judge_failed": True, "judge_error": "HTTP 409: lease l1 (otherprogram) holds CUDA"}}
                if r.get("judge") else r for r in ROWS[label]]
        (res / f"transcripts_{label}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setattr(config, "RESULTS_DIR", res)
    out = tmp_path / "public"
    report.generate(None, write=True, public=True, out_dir=out, cfg={})
    texts = {n: (out / n).read_text(encoding="utf-8") for n in ("report.md", "failures.md", "report.json", "report.html")}
    assert "verdict unparsable, excluded" in texts["report.json"]
    assert not [n for n, t in texts.items() if "otherprogram" in t]
    report.generate(None, write=True, cfg={})
    assert "otherprogram" in (res / "report.json").read_text(encoding="utf-8")
