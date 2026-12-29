"""A stored pack row that is exactly what the current tree would send, for the regrade and row-check tests."""
from __future__ import annotations

import copy
import json

from crucibleforge import config, grader_stamp, ladder, runner, sentcheck, version
from crucibleforge.conformance import protocol_fingerprint

WINDOW = 140000


def write_config(path, **model):
    path.write_text(json.dumps({
        "providers": {"p": {"type": "openai", "base_url": "http://127.0.0.1:9/v1"}}, "defaults": {},
        "models": [{"name": "m", "provider": "p", "model_id": "stub-model", "context_length": WINDOW, **model}],
        "judge": {"samples": 1, "candidates": [{"name": "j", "provider": "p", "model_id": "j"}]}}), encoding="utf-8")
    return path


def branch(cfg_path):
    return sentcheck.Branch.load(config.load_config(str(cfg_path)), "bench45", "m")


def raw_case(cid):
    return copy.deepcopy({c["id"]: c for c in ladder.inline_cases()}[cid])


def good_row(b, cid, **over):
    raw = raw_case(cid)
    case = b.case(raw)[0]
    temperature, top_p = b.ctx.sampling(case)
    row = {"bench_run_id": "r", "case_id": cid, "category": case["category"], "repeat": 1, "turn": None,
           "profile": "bench45", "model_label": "m", "prompt": case.get("prompt"), "system": case.get("system"),
           "response": "no idea", "finish_reason": "stop", "grade": "pass", "score": 1.0,
           "ts": "2026-01-01T00:00:00+00:00", "model_id": "stub-model", "provider": "p",
           "protocol": protocol_fingerprint(b.cfg, b.entry, b.provider, b.ctx), "thinking": True, "thinking_setting": b.now["thinking"],
           "effort": b.now["effort"], "seed": runner.writer_seed(case, 1, temperature), "temperature": temperature,
           "top_p": top_p, "max_tokens_sent": min(b.limit(case, WINDOW), int(b.entry.get("max_output_tokens") or 10**9)), "load_ctx": WINDOW,
           "case_revision": version._h8(version._content_view(raw)), **grader_stamp.fields_for(case),
           "regime": b.ctx.regime_stamp()["regime"], "reasoning_format": None, "metrics": {"completion_tokens": 3}}
    row.update(over)
    return row
