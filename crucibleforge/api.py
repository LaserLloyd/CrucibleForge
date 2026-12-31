"""OpenAI-compatible streaming client (LM Studio, llama.cpp, DeepSeek, OpenRouter, ...) with real usage metrics.

Hard lessons from the v1 draft baked in:
- LM Studio answers HTTP 200 with a completion from WHATEVER model is loaded,
  even for a bogus/unloaded model id. Every response is therefore verified
  against the requested id and a WrongModelError is raised on mismatch —
  this exact failure silently zeroed the entire v1 judge run.
- Token counts come from the server's `usage` payload
  (stream_options.include_usage), never from chars/4 guessing.
- tok/s needs >= 2 completion tokens to be meaningful; otherwise None.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field

import httpx

from . import stopflag

log = logging.getLogger(__name__)

MAX_TRANSPORT_RETRIES = 3
RETRY_BACKOFF_S = 2.0
# A StudioForge priority hold (a chat/agent-tier model is LOADING, so our
# background traffic is refused) is a wait, not a failure: the load takes as
# long as a big model takes to come up, which is minutes, not the ~30 s the
# three transport retries above buy. Held requests therefore wait on their own
# budget and do not spend a retry — otherwise a chat-tier model warming up
# would score a run's worth of cases as transport failures and, three in a row,
# abort the model run outright.
PRIORITY_HOLD_WAIT_S = 600.0
# Fallback pause when a hold arrives with no hint (the server sends 15 s).
PRIORITY_HOLD_POLL_S = 15.0
# HTTP 429 (lead 2026-11-15): StudioForge's per-address credential lockout (1 s
# doubling to 300 s, code ``too_many_credential_attempts``) or one key's
# 20-a-minute cap (``key_rate_limited``). Waited out on Retry-After without
# spending a transport retry: each wait at most RATE_LIMIT_MAX_WAIT_S, all the
# waits of one call at most RATE_LIMIT_BUDGET_S; past that it is an ordinary
# transport error.
RATE_LIMIT_DEFAULT_S = 5.0
RATE_LIMIT_MAX_WAIT_S = 300.0
RATE_LIMIT_BUDGET_S = 900.0
RATE_LIMIT_CODES = ("too_many_credential_attempts", "key_rate_limited")


def rate_limit_wait(retry_after_s: float | None, waited_s: float) -> float:
    """The next 429 wait (Retry-After, else a back-off that doubles: 5, 5, 10, 20, 40 ... s; at most 300 s;
    never past the 15-minute budget). 0 = the budget is spent."""
    hint = (max(RATE_LIMIT_DEFAULT_S, waited_s) if retry_after_s is None
            else max(float(retry_after_s), 1.0))
    return max(0.0, min(hint, RATE_LIMIT_MAX_WAIT_S, RATE_LIMIT_BUDGET_S - waited_s))


def _billing_words(body: str) -> bool:
    from .preflight import _BILLING_RE      # lazy: preflight imports this module
    return bool(_BILLING_RE.search(body or ""))


def log_rate_limit(path: str, code: str | None, wait: float, waited_s: float) -> None:
    """One plain line per 429 wait: the path and the server's error code, never the key."""
    log.warning("HTTP 429 on %s (%s): waiting %.0fs (%.0fs of %.0fs spent)",
                path, code or "no error code", wait, waited_s, RATE_LIMIT_BUDGET_S)

# Thinking models (gemma `(think)`, deepseek/qwen `<think>`, qwen3
# `<|thinking|>`) emit CoT wrapped in these delimiters. When the server fails
# to extract reasoning into a separate channel (llama.cpp `auto` detection
# misses e.g. merged/abliterated qwen templates), the tags LEAK into content
# and corrupt tool-call JSON, instruction-following output and code. We strip
# them at the API boundary so every consumer (graders, judge, transcripts)
# sees only the actual response.
# gemma4 speaks a channel dialect: ``<|channel>thought`` … ``<channel|>``
# (the opener's channel name and its newline are part of the tag).
_THINK_TAGS = re.compile(
    r"<think>|</think>|<\|thinking\|>|<\|/thinking\|>|</\|thinking\|>|\(think\)"
    r"|<\|channel>[a-z_]*\n?|<channel\|>",
    re.IGNORECASE)


def _close_tags(tag: str) -> tuple[str, ...] | None:
    """Closing delimiters for an opening tag (lower-cased), None for a closer."""
    if tag == "<think>":
        return ("</think>",)
    if tag == "<|thinking|>":
        # qwen3's close token renders as `<|/thinking|>` in some templates
        # and `</|thinking|>` in others — accept both
        return ("<|/thinking|>", "</|thinking|>")
    if tag.startswith("<|channel>"):
        return ("<channel|>",)
    return None


def split_thinking(text: str) -> tuple[str, str]:
    """(visible answer, inline thinking). Same parsing as
    ``strip_thinking_tags`` but the thinking blocks are KEPT, not dropped:
    a provider that sends its reasoning inline in ``content`` (MiniMax-M3's
    ``<think>…</think>``) must still land it in ``reasoning_text``, or a reply
    that thought its whole budget away looks like an empty answer with no
    reasoning at all and overflow recovery never fires (minimax-m3 NX1,
    2026-09-24: 8000 tokens, finish=length, content and reasoning both "")."""
    if not text:
        return text, ""
    out: list[str] = []
    think: list[str] = []
    pos = 0
    while True:
        m = _THINK_TAGS.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        tag = m.group(0).lower()
        if tag == "(think)":
            out.append(text[pos:m.start()])
            close = _THINK_TAGS.search(text, m.end())
            if not close:
                think.append(text[m.end():])
                break
            think.append(text[m.end():close.start()])
            pos = close.end()
        elif (close_tags := _close_tags(tag)):
            out.append(text[pos:m.start()])
            ends = [e for e in (text.find(c, m.end()) for c in close_tags) if e >= 0]
            if not ends:
                think.append(text[m.end():])
                break
            end = min(ends)
            think.append(text[m.end():end])
            pos = end + len(close_tags[ends.index(end)])
        else:
            out.append(text[pos:m.start()])
            pos = m.end()
    return "".join(out), "\n".join(t.strip("\n") for t in think)


def strip_thinking_tags(text: str) -> str:
    """Remove thinking blocks from a completion before any parsing.

    Handles deepseek/qwen `<think>...</think>`, qwen3 `<|thinking|>...`
    `<|/thinking|>`, gemma `(think) ... (think)` (same delimiter opens and
    closes) and gemma4 `<|channel>thought ... <channel|>`. A truncated, unclosed opening tag drops the remainder — an
    unfinished thinking block is reasoning, never an answer. Stray closing
    tags (`</think>` with no opener) are dropped as bare tokens. Idempotent.
    """
    if not text:
        return text
    out: list[str] = []
    pos = 0
    while True:
        m = _THINK_TAGS.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        tag = m.group(0).lower()
        if tag == "(think)":
            # gemma: the same delimiter opens AND closes the thinking block
            out.append(text[pos:m.start()])
            close = _THINK_TAGS.search(text, m.end())
            if not close:
                break  # unclosed: reasoning runs to the end of the text
            pos = close.end()
        elif (close_tags := _close_tags(tag)):
            out.append(text[pos:m.start()])
            ends = [e for e in (text.find(c, m.end()) for c in close_tags) if e >= 0]
            if not ends:
                break  # unclosed: drop the remainder
            end = min(ends)
            pos = end + len(close_tags[ends.index(end)])
        else:
            # stray closer (</think>, <|/thinking|>) — drop just the tag
            out.append(text[pos:m.start()])
            pos = m.end()
    return "".join(out)


def in_reasoning_flag(response: str | None, reasoning: str | None, tool_calls) -> bool:
    """The transcript's ``answered_in_reasoning`` stamp: no content, no tool
    call, but a reasoning channel. The same formula on every row kind
    (single, multi-turn session turn, tool loop); it records WHERE the text
    was, not whether it counts — a finish=length row carries it too and is
    never read as an answer (see :func:`reasoning_answer`)."""
    return (not (response or "").strip() and not tool_calls
            and bool((reasoning or "").strip()))


def reasoning_answer(response: str | None, reasoning: str | None,
                     finish_reason: str | None, tool_calls) -> str:
    """The answer a FINISHED reply left in the reasoning channel, or "".

    Policy (the single-turn one, ``ChatResult.scoreable_text`` /
    ``runner._answer_view``): a reply that ended normally (finish=stop) with
    EMPTY content, no tool call and a non-empty reasoning channel is a
    misrouted answer (a template that never closed its think block, or a
    server that put the whole reply in reasoning_content) — the reasoning
    text, thinking tags stripped, is read as the answer and the row is
    stamped ``answered_in_reasoning``. It applies only after the runner's
    own empty-reply retry / recovery ladder has had its go.

    Never for finish=length: a cut-off chain of thought was never delivered
    (an overflow stays an empty generation). Never for a missing finish
    reason (a dropped stream) or a content filter: only a reply the server
    says it finished. Content wins whenever there is any."""
    if finish_reason != "stop" or (response or "").strip() or tool_calls:
        return ""
    return strip_thinking_tags((reasoning or "").strip()).strip()


def completion_with_reasoning(usage: dict) -> int | None:
    """``usage.completion_tokens`` with the reasoning included. Most OpenAI-shape servers count the
    reasoning inside completion_tokens; xAI reports it beside it (total = prompt + completion + reasoning,
    billed at the output rate; 2026-11-14 a Grok row read 7 completion / 231 reasoning). Detected from the
    usage itself, never by provider name: when total_tokens equals prompt + completion + reasoning (and
    reasoning > 0), the reasoning is added so cost, the spend cap and answer_tokens see what was billed."""
    ct = usage.get("completion_tokens")
    rt = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
    pt, tt = usage.get("prompt_tokens"), usage.get("total_tokens")
    if (isinstance(ct, int) and isinstance(rt, int) and rt > 0 and isinstance(pt, int)
            and isinstance(tt, int) and tt == pt + ct + rt):
        return ct + rt
    return ct


def estimate_reasoning_tokens(completion_tokens: int | None, reasoning: str | None,
                              answer: str | None) -> int | None:
    """The reasoning share of an exact ``completion_tokens`` count, split by characters (None when
    there is no count or no reasoning). Labelled "estimated" wherever it is stored."""
    rc, ac = len((reasoning or "").strip()), len((answer or "").strip())
    if not completion_tokens or not rc:
        return None
    return int(round(completion_tokens * rc / (rc + ac)))


def row_answer(row: dict) -> str:
    """A stored transcript row's effective answer: its content, else the
    reasoning-channel answer under :func:`reasoning_answer`'s policy. Derived
    from the raw fields (not the stamp), so rows written before the
    multi-turn paths stamped ``answered_in_reasoning`` read the same.

    4.5 (``empty_stop``, the owner: grade only the response given): a row stamped ``empty_stop``
    (written only under the profile switch ``empty_stop_rule``, on a reply still empty after
    its regenerate) is an EMPTY reply: the reasoning channel is never read as its answer.
    Rows without the stamp (every 4.1 row) read exactly as before."""
    resp = row.get("response") or ""
    if resp.strip():
        return resp
    if row.get("empty_stop"):
        return ""
    return reasoning_answer(resp, row.get("reasoning"), row.get("finish_reason"),
                            row.get("tool_calls"))


class TransportError(RuntimeError):
    """Server unreachable / HTTP error / stream died."""


class StreamStalled(TransportError):
    """No bytes at all from the server for ``stall_s`` seconds mid-request: a
    stuck connection or a wedged slot, not a slow model (a model that is
    still generating streams tokens continuously). Not retried — the case is
    recorded as errored and the run moves on."""


class KeepaliveStall(StreamStalled):
    """The connection is alive but the request is not: for longer than
    :func:`keepalive_ceiling` (the time a full allowance of silent thinking
    takes, never below ``stall_s * KEEPALIVE_STALL_FACTOR``) the server sent only SSE
    comment lines (xAI writes ``: keepalive`` every 15 s while a request waits
    or reasons), no ``data:`` event at all. The byte-level read timeout never
    fires on such a stream, so without this a stuck request held its worker
    for as long as the server kept the socket open (45 min to hours, grok-4.7
    2026-11-22). Not retried, like every stall."""


#: floor of the keep-alive-only ceiling: stall_s x this.
KEEPALIVE_STALL_FACTOR = 2.0
#: Hidden reasoning sends no data events (xAI streams none of it), so time to the first event tracks the
#: reasoning: grok-4.7 single-call rows think silently at 43 tok/s (5th percentile) to 65 tok/s (median), and
#: good stored rows sat silent up to 902 s. The ceiling allows a full allowance at a conservative rate ...
SILENT_THINK_TOK_S = 40.0
#: ... times the overrun xAI allows: reasoning is not held to max_tokens (stored rows: 58,824 at 24,576 = 2.4x,
#: 78,708 at 65,536 = 1.2x).
SILENT_THINK_OVERRUN = 2.5
#: 4.5.1 (PLAN-451-LIMITS step 3): the keep-alive ceiling never exceeds this many seconds -- the profile's
#: ``escalation_max_wall_s``, about twice the slowest good grok-4.7 row (1,243 s silent)
KEEPALIVE_MAX_S = 2700.0


def _is_xai_host(base_url: str) -> bool:
    from urllib.parse import urlparse
    return (urlparse(base_url).hostname or "").lower() == "api.x.ai"


def keepalive_ceiling(stall_s: float | None, max_tokens: int | None,
                      max_wall_s: float | None = None) -> float | None:
    """Seconds a stream may send only keep-alive comments before it counts as stuck: the time
    ``max_tokens x SILENT_THINK_OVERRUN`` tokens take at ``SILENT_THINK_TOK_S``, never below
    ``stall_s x KEEPALIVE_STALL_FACTOR`` and never above the row's wall-clock ceiling. None (never cut)
    without stall_s."""
    if not stall_s:
        return None
    cap = max(stall_s * KEEPALIVE_STALL_FACTOR,
              max(0, int(max_tokens or 0)) * SILENT_THINK_OVERRUN / SILENT_THINK_TOK_S)
    cap = min(cap, KEEPALIVE_MAX_S)
    return min(cap, max_wall_s) if max_wall_s else cap


class RowTimeout(TransportError):
    """The request passed its total wall-clock ceiling (``max_wall_s``) —
    used for judge calls, whose per-row budget keeps one looping verdict from
    holding the judge phase. Not retried."""


class Aborted(TransportError):
    """The process is stopping (SIGTERM -> stopflag.ABORT): the request was
    not started, or its stream was dropped between chunks. Never retried;
    the runner records no row for it (the job stays pending)."""


class WindowClosed(TransportError):
    """The run's time window closed (``bench-all --until``: ``deadline``
    passed) while the request was in flight or before it started. Never
    retried; like ``Aborted`` the caller records no row for it — the job
    stays pending for the next run (review B1)."""


class RequestRejected(TransportError):
    """HTTP 4xx other than 408/429: the request itself is wrong (bad model id,
    unsupported parameter, auth). Retrying verbatim cannot help — callers
    that can adapt (e.g. drop response_format) do so on this type."""

    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body}")
        self.status = status
        self.body = body


class ProviderFiltered(RequestRejected):
    """A JUDGE call the judge's provider refused on content grounds (OpenRouter HTTP 400 "your prompt was flagged",
    a moderation / content-policy refusal), sometimes relayed inside the SSE stream. Raised only for a judge call
    (spend.judge_role): the identical prompt is refused again, so it is never retried; the judge records the row as
    not judged (the judge's provider refused or filtered it), never as the model's refusal. A model's own call keeps
    the plain transport path."""


#: provider words for a content refusal of the REQUEST (judge calls only, see ProviderFiltered)
_FILTER_MARKERS = ("flagged", "moderation", "content policy", "content_policy", "usage policy",
                   "content_filter", "content filter", "safety system")


def _judge_filtered(status: int | None, body: str) -> bool:
    if status not in (None, 400, 403):
        return False
    if status is None and str(_error_code(body) or "") not in ("400", "403"):
        return False
    if not any(m in (body or "").lower() for m in _FILTER_MARKERS):
        return False
    from . import spend
    return spend.is_judge()


class ProtocolRejected(TransportError):
    """A vendor-protocol refusal of the HARNESS's request shape, not of the
    model's work: the native Anthropic Messages API answering HTTP 400 about
    the conversation's thinking blocks / signatures (anthropic_native.py drops
    thinking from the replayed history for parity with the compat layer). Not
    a RequestRejected on purpose: the runner grades a mid-episode 400 as the
    model's work, and this must never score — it is stored as an errored
    transport row (excluded, pending). Never retried (the identical request
    gets the identical answer)."""

    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status} (harness protocol): {body}")
        self.status = status
        self.body = body


class GenerationRejected(TransportError):
    """The server could not deliver what the model generated — e.g. llama-server
    answers HTTP 500 "Failed to parse tool call arguments as JSON" when the
    model emits malformed tool-call arguments. That is a property of the
    model's OUTPUT, not of the transport: retrying the identical request
    reproduces it (deterministic at temperature 0), and it must be scored as a
    failed case rather than abort a whole model run (joyfox-35b-rp lost two
    full runs to exactly this on 2026-08-19)."""


# Server-side messages that mean "your model produced something I can't
# deliver" rather than "I am broken". Matched case-insensitively on the body.
_GENERATION_REJECT_MARKERS = (
    "failed to parse tool call",
    "failed to parse tool_call",
    "invalid tool call",
    "tool call arguments",
    # llama-server cannot build a tool/reasoning parser for the model's chat
    # template (HTTP 400, sometimes relayed inside a 5xx/SSE error): that case
    # is ERRORED (runner._generation_reject_kind), the run goes on
    # (precog-123b aborted a whole run on three of these in a row)
    "unable to generate parser",
)


class ModelOutputInvalid(TransportError):
    """A server's definitive answer that the MODEL's own output could not be parsed (llama-server HTTP 500 "The
    model produced output that does not match the expected <name> format"). Unlike :class:`GenerationRejected` it
    is retried like any transport error (a sampled reply may parse the next time); once the retries are used up the
    runner scores the reply as a miss (runner.MODEL_OUTPUT_INVALID), never an errored row, and it never counts
    toward the consecutive-failure abort. A connection error or any other 5xx stays a transport error."""


#: server words for "the model's own output could not be parsed" (matched lowercase on a 5xx / SSE error body)
_MODEL_OUTPUT_MARKERS = (
    "model produced output",                 # llama-server: "...that does not match the expected <x> format"
    "failed to parse the model output",
    "failed to parse model output",
    "could not parse the model output",
    "could not parse model output",
    "unable to parse the model output",
    "unable to parse model output",
)


def model_output_invalid(text) -> bool:
    """Whether a server error message says the model's own output could not be parsed."""
    low = str(text or "").lower()
    return any(m in low for m in _MODEL_OUTPUT_MARKERS)


class RateLimited(TransportError):
    """HTTP 429 (or an SSE error carrying a rate-limit code): the server asks the
    caller to wait ``retry_after_s`` (None = not said). Waited out by
    ``stream_chat_retried`` on its own budget, without spending a retry."""

    def __init__(self, msg: str, *, status: int | None = 429,
                 retry_after_s: float | None = None, code: str | None = None):
        super().__init__(msg)
        self.status = status
        self.retry_after_s = retry_after_s
        self.code = code


class VramContention(TransportError):
    """The server could not place the model right now (StudioForge 507
    ``insufficient_vram`` / 503 with ``retry_after_s``): a resident is busy or
    the window does not fit. Carries the server's own wait hint and per-mode
    suggestions so callers wait the right amount instead of a blind backoff."""

    def __init__(self, msg: str, *, status: int | None = None,
                 retry_after_s: float | None = None, suggestions=None, body: str = ""):
        super().__init__(msg)
        self.status = status
        self.retry_after_s = retry_after_s
        self.suggestions = suggestions
        self.body = body


class PriorityHold(VramContention):
    """StudioForge 503 ``priority_hold``: a chat- (tier 1) or agent-tier (2)
    model is loading, and loads plus inference for worse-tier models are held
    off until it is serving (StudioForge D46/D48). Purely transient — the
    holder is named in ``model_id``/``priority`` — so it is waited out rather
    than counted as a case failure. Before the code existed this arrived as a
    generic ``model_busy`` 503, which is why it stays a VramContention: older
    rigs give us the same retry hint under a different name."""

    def __init__(self, msg: str, *, model_id: str | None = None,
                 priority: int | None = None, **kw):
        super().__init__(msg, **kw)
        self.model_id = model_id
        self.priority = priority

    def holder(self) -> str:
        who = self.model_id or "an unnamed model"
        return f"{who} (tier {self.priority})" if self.priority else who


def _error_holders(body: str) -> list[dict]:
    """The dicts a structured error body may hang its detail off: the envelope,
    ``error`` inside it, and StudioForge's additive ``error.studioforge``."""
    try:
        data = json.loads(body)
    except (TypeError, ValueError):
        # the SSE path wraps the error object: "server error: {...}"
        i = (body or "").find("{")
        if i < 0:
            return []
        try:
            data = json.loads(body[i:])
        except ValueError:
            return []
    holders = [data]
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            holders.append(err)
            if isinstance(err.get("studioforge"), dict):
                holders.append(err["studioforge"])
    return [h for h in holders if isinstance(h, dict)]


def _parse_error_hints(body: str) -> tuple[float | None, object]:
    """(retry_after_s, suggestions) from a JSON error body, if any."""
    holders = _error_holders(body)
    ra = None
    sugg = None
    for h in holders:
        if isinstance(h, dict):
            if ra is None and h.get("retry_after_s") is not None:
                try:
                    ra = float(h["retry_after_s"])
                except (TypeError, ValueError):
                    pass
            if sugg is None and h.get("suggestions") is not None:
                sugg = h["suggestions"]
    return ra, sugg


def _parse_priority_hold(body: str) -> dict | None:
    """``{model_id, priority}`` when the body is a StudioForge ``priority_hold``
    refusal, else None. The code is authoritative (it is stable); the holder
    details are best-effort, since only the message is guaranteed prose."""
    holders = _error_holders(body)
    if not any(h.get("code") == "priority_hold" for h in holders):
        return None
    for h in holders:
        hold = h.get("priority_hold")
        if isinstance(hold, dict):
            return hold
        busy = h.get("busy")
        if isinstance(busy, dict) and isinstance(busy.get("priority_hold"), dict):
            return busy["priority_hold"]
    return {}


def _error_code(body: str) -> str | None:
    """The stable ``error.code`` from a structured error body, or None. This
    is what the rig-integration contract says to branch on —
    never on prose — and it is the only signal available on the SSE-embedded
    error path, where the transport status code itself is None."""
    for h in _error_holders(body):
        if h.get("code"):
            return h["code"]
    return None


def _busy_models(body: str) -> list | None:
    """The ``busy_models`` hint on a 507: models that WOULD free the VRAM but
    are mid-request elsewhere. Its presence is what turns a 507 from "the box
    is full" into "the box is busy, not full"."""
    for h in _error_holders(body):
        bm = h.get("busy_models")
        if isinstance(bm, list):
            return bm
    return None


class VramExhausted(TransportError):
    """StudioForge 507 that is genuinely full, not merely busy: no
    ``busy_models`` hint and no retry hint. Per the rig-integration contract,
    retrying unchanged cannot succeed — this is terminal,
    never retried by ``stream_chat_retried``. Carries ``suggestions`` /
    ``max_ctx_that_fits`` for the caller to act on (shorten the request,
    reload narrower, or stand down)."""

    def __init__(self, msg: str, *, status: int | None = None, suggestions=None, body: str = ""):
        super().__init__(msg)
        self.status = status
        self.suggestions = suggestions
        self.body = body


def classify_server_error(status: int | None, body: str,
                          retry_after_header: str | None = None) -> TransportError:
    """Map a 5xx / SSE error payload to the right TransportError subclass.

    Branches on the structured ``error.code`` only — never on prose (the
    rig-integration contract). A 507 ``insufficient_vram`` is
    genuinely full and terminal UNLESS it also carries ``busy_models``
    (residents that would free the VRAM but are mid-request — the box is
    busy, not full) or a retry hint (``retry_after_s`` / ``Retry-After``), in
    which case waiting is correct and it is treated the same as a 503."""
    low = (body or "").lower()
    msg = f"HTTP {status}: {body[:500]}" if status else body[:500]
    if any(m in low for m in _GENERATION_REJECT_MARKERS):
        return GenerationRejected(msg)
    if model_output_invalid(low):
        return ModelOutputInvalid(msg)
    if _judge_filtered(status, body):
        return ProviderFiltered(status or 400, body[:500])
    ra, sugg = _parse_error_hints(body)
    if ra is None and retry_after_header:
        try:
            ra = float(retry_after_header)
        except ValueError:
            pass
    code = _error_code(body)
    if (status == 429 or code in RATE_LIMIT_CODES) and not _billing_words(body):
        # a hosted 429 that says the quota/credit is spent is billing, not a
        # wait: it keeps the plain transport path (and the stored row reads
        # "pending" through preflight.billing_error_row, as before)
        return RateLimited(msg, status=status, retry_after_s=ra, code=code)
    hold = _parse_priority_hold(body)
    if hold is not None:
        return PriorityHold(msg, status=status, retry_after_s=ra, suggestions=sugg, body=body,
                            model_id=hold.get("model_id"), priority=hold.get("priority"))
    if code == "insufficient_vram" or status == 507:
        # Structured fields decide this, never prose. The
        # SSE-embedded error path never carries a transport status (status is
        # None there), so ``code`` alone must be enough to recognise it.
        # busy_models non-empty means the box is busy, not full: the models
        # that would free the VRAM are mid-request elsewhere, so waiting is
        # correct. A retry hint (server-computed) means the same. Neither one
        # present means genuinely full (or a lease refusal, e.g. gpu_leased,
        # that never got as far as arithmetic) — retrying unchanged cannot
        # succeed.
        if _busy_models(body) or ra is not None:
            return VramContention(msg, status=status, retry_after_s=ra, suggestions=sugg, body=body)
        return VramExhausted(msg, status=status, suggestions=sugg, body=body)
    if status == 503:
        return VramContention(msg, status=status, retry_after_s=ra, suggestions=sugg, body=body)
    return TransportError(msg)


class WrongModelError(RuntimeError):
    """The server answered with a different model than requested."""


@dataclass
class ChatResult:
    response_text: str = ""
    reasoning_text: str = ""
    tool_calls: list = field(default_factory=list)
    served_model: str | None = None
    finish_reason: str | None = None
    ttft_s: float | None = None
    gen_s: float | None = None
    total_s: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    # "server" = usage.completion_tokens_details.reasoning_tokens; "estimated" = the server's exact
    # completion_tokens split by the reasoning channel's share of the generated characters
    # (llama.cpp reports no split; R23 2026-11-13: cost is captured per row in thinking-on tokens)
    reasoning_tokens_source: str | None = None
    # tokens of an earlier, discarded call that was still billed (the empty-reply
    # retry); priced into cost_usd but kept OUT of the speed metrics.
    # completion_tokens already includes reasoning tokens (OpenAI usage shape),
    # so reasoning is never billed on top.
    billed_extra_prompt_tokens: int = 0
    billed_extra_completion_tokens: int = 0
    # WHERE the reasoning arrived: "channel" (the reasoning_content delta
    # field), "inline" (<think> blocks inside the content), or None (no
    # reasoning at all). The conformance check reports it (c2): a model whose
    # reasoning rides in a channel the harness does not replay loses its
    # chain between turns.
    reasoning_source: str | None = None
    tok_per_s: float | None = None
    prompt_tok_per_s: float | None = None
    # set by the runner when the answer came from a reasoning-overflow
    # recovery pass (see runner._Ctx.call); None for a plain completion
    recovery: dict | None = None
    # Prompt-cache split of ``prompt_tokens`` (native Anthropic Messages API,
    # 2026-11-11). ``prompt_tokens`` stays the TOTAL input (uncached + cache
    # write + cache read) so token and speed columns compare across providers;
    # these two only price it. None = the provider reports no split.
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    billed_extra_cache_read_tokens: int = 0
    billed_extra_cache_write_tokens: int = 0
    # native Anthropic stop_reason when it does not map 1:1 (``refusal``)
    native_stop_reason: str | None = None
    # what the provider says it billed for THIS call, when it says so (xAI's
    # ``usage.cost_in_usd_ticks``, 1 tick = 1e-10 USD): it knows its own cache
    # discount and long-prompt tier, so the spend ledger books it over the
    # token x list-price estimate. None = not reported.
    provider_cost_usd: float | None = None

    def scoreable_text(self) -> str:
        """The model's effective answer. Thinking models sometimes emit the
        whole answer in the reasoning channel with empty content.
        Thinking tags are stripped from whichever channel is used."""
        if self.finish_reason == "length" and not self.response_text.strip():
            # an unfinished thinking block is reasoning, never an answer
            return ""
        return strip_thinking_tags(
            self.response_text.strip() or self.reasoning_text.strip())


def extract_cached_tokens(usage: dict | None) -> int | None:
    """Cached (prompt-cache hit) input tokens from an OpenAI-shape ``usage``,
    or None when the provider names none. ``prompt_tokens`` is always the
    total, so this is a subset of it. Shapes (CACHING-PROVIDERS.md):
    OpenAI/xAI/OpenRouter/MiniMax ``prompt_tokens_details.cached_tokens``;
    DeepSeek ``prompt_cache_hit_tokens``; Responses-style
    ``input_tokens_details.cached_tokens``. UNVERIFIED shapes parsed
    tolerantly: Moonshot's top-level ``cached_tokens``, Anthropic-style
    ``cache_read_input_tokens``."""
    if not isinstance(usage, dict):
        return None

    def num(v):
        try:
            return max(0, int(v))
        except (TypeError, ValueError):
            return None

    for outer in ("prompt_tokens_details", "input_tokens_details"):
        d = usage.get(outer)
        if isinstance(d, dict) and num(d.get("cached_tokens")) is not None:
            return num(d.get("cached_tokens"))
    for k in ("prompt_cache_hit_tokens", "cached_tokens", "cache_read_input_tokens"):
        if num(usage.get(k)) is not None:
            return num(usage.get(k))
    return None


#: xAI bills in ticks of 1e-10 USD (``usage.cost_in_usd_ticks``)
USD_PER_TICK = 1e-10


def provider_cost_usd(usage: dict | None) -> float | None:
    """The call's billed USD as the provider reports it, or None: xAI's ``cost_in_usd_ticks``, or OpenRouter's
    ``cost`` (USD, its own figure for the call: 4.5.1, the list price x tokens differed from the key's usage).
    A non-numeric or negative value is ignored."""
    if not isinstance(usage, dict):
        return None
    v = usage.get("cost_in_usd_ticks")
    if not isinstance(v, bool) and isinstance(v, (int, float)) and v >= 0:
        return float(v) * USD_PER_TICK
    v = usage.get("cost")
    if not isinstance(v, bool) and isinstance(v, (int, float)) and v >= 0:
        return float(v)
    return None


def _stall_watchdog(resp, started: dict, stall_s: float) -> None:
    """From the first byte of the answer on, cut the connection after ``stall_s`` seconds of silence (the socket's
    own read timeout is then the longer queue limit, see ``first_byte_s``). Shutting the socket down wakes the
    reading thread, which reports a stall (``started["cut"]``)."""
    import socket as _socket
    try:
        sock = resp.extensions["network_stream"].get_extra_info("socket")
    except (KeyError, AttributeError):
        sock = None
    if sock is None:
        return

    def watch():
        while not started.get("done"):
            time.sleep(min(0.25, stall_s / 4))
            t = started.get("t")
            if t is not None and not started.get("done") and time.perf_counter() - t > stall_s:
                started["cut"] = True
                try:
                    sock.shutdown(_socket.SHUT_RDWR)
                except OSError:
                    pass
                return
    threading.Thread(target=watch, name="stall-watchdog", daemon=True).start()


_LAST = threading.local()


def note_reply(reply) -> None:
    """Set this thread's last reply. Provider.chat calls it with None before every request and with the reply after
    it, so a request that fails never leaves the reply of an earlier one (another turn, another case) behind."""
    _LAST.reply = reply


def last_reply():
    """The reply to this thread's latest request (a job's requests run in one thread), or None when that request
    brought none."""
    return getattr(_LAST, "reply", None)


def clean_text(s: str) -> str:
    """``s`` without lone surrogates (half an emoji, which a stream can cut or a model can escape): the two halves of
    a split pair are joined, a half with no partner becomes U+FFFD. Such a string cannot be written as UTF-8, so one
    in a reply used to end the run when the row was stored. Any other text is returned unchanged."""
    try:
        s.encode("utf-8")
        return s
    except UnicodeEncodeError:
        return s.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _merge_tool_call_deltas(raw_deltas: list[dict]) -> list[dict]:
    calls: dict[int, dict] = {}
    for d in raw_deltas:
        if not isinstance(d, dict):
            continue
        idx = d.get("index")
        idx = idx if isinstance(idx, int) else 0        # missing or null: one call, as before
        slot = calls.setdefault(idx, {"id": None, "name": "", "arguments": ""})
        if d.get("id"):
            slot["id"] = d["id"]
        fn = d.get("function") or {}
        if fn.get("name"):
            slot["name"] += clean_text(str(fn["name"]))
        if fn.get("arguments"):
            a = fn["arguments"]         # some servers send the parsed object instead of its JSON text
            slot["arguments"] += a if isinstance(a, str) else json.dumps(a)
    for slot in calls.values():
        slot["arguments"] = clean_text(slot["arguments"])
    return [calls[k] for k in sorted(calls)]


def stream_chat(base_url: str, api_key: str, model: str, messages: list[dict], *,
                max_tokens: int, temperature: float | None = 0.0,
                top_p: float | None = 1.0,
                seed: int = 42, tools: list | None = None,
                response_format: dict | None = None,
                reasoning_format: str | None = None,
                extra_body: dict | None = None,
                headers: dict | None = None,
                priority: int | None = None,
                verify_model: bool = True,
                timeout: float = 900.0,
                stall_s: float | None = None,
                first_byte_s: float | None = None,
                max_wall_s: float | None = None,
                deadline: float | None = None,
                rename_params: dict | None = None,
                drop_params: list | tuple | None = None,
                wire: str = "openai") -> ChatResult:
    """One streaming chat completion with timing + real token usage.

    wire="anthropic" (provider type ``anthropic``, 2026-11-11): the request
    goes to the native Messages API instead — see anthropic_native.py for the
    translation and the parity decisions. Same ChatResult, same exceptions.

    rename_params / drop_params (provider config, 2026-11-06): vendor quirks on
    the request body, applied last. OpenAI's reasoning models (gpt-5+, o-series)
    refuse ``max_tokens`` (rename it to ``max_completion_tokens``) and any
    non-default ``top_p``/``temperature`` (drop them).

    reasoning_format (llama.cpp server param, e.g. "deepseek") forces CoT
    extraction into the reasoning_content channel instead of inline thinking
    tags in content. Only sent when the registry configures it per model.
    extra_body merges arbitrary provider/model-specific request fields
    (e.g. {"reasoning_format": "deepseek"} or OpenRouter routing hints).
    verify_model=False relaxes the served-model check for hosted APIs that
    answer with a canonical/aliased model name (mismatch is logged, not fatal).
    priority (StudioForge D48: 1 chat / 2 agent / 3 background;
    anything else is a 400) tiers THIS request's admission and the JIT load it
    triggers, upwards only — the rig-integration contract
    says send it in every StudioForge body; None omits the key (other
    OpenAI-compatible backends don't know it).
    stall_s: raise StreamStalled when the server sends nothing for this long
    (a generous safety net for stuck connections — it never cuts a model
    that is still producing). first_byte_s: the limit BEFORE the server's first byte of the answer, when it
    differs (a local server with fewer slots than requests in flight holds the rest in its queue, silent; that
    wait is not a stall: 4.5.1, a 2-slot StudioForge at 120 tok/s was aborted on three 300 s queue waits). The
    stall clock starts at the first byte. max_wall_s: raise RowTimeout past this total.
    deadline: an absolute ``time.time()``; past it the request is dropped
    with WindowClosed (the run's time window, not this row's fault).
    """
    if wire == "anthropic":
        from . import anthropic_native
        return anthropic_native.stream_messages(
            base_url, api_key, model, messages, max_tokens=max_tokens, tools=tools,
            headers=headers, verify_model=verify_model, timeout=timeout, stall_s=stall_s,
            max_wall_s=max_wall_s, deadline=deadline)
    if wire != "openai":
        raise ValueError(f"unknown wire protocol {wire!r}")
    body: dict = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "seed": seed,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    # None = "as deployed": the server's / vendor's own sampler applies, the
    # way every production client on this box calls the model (suite 3.8.0)
    if temperature is not None:
        body["temperature"] = temperature
    if top_p is not None:
        body["top_p"] = top_p
    if priority is not None:
        body["priority"] = int(priority)
    if tools:
        body["tools"] = _with_array_items(tools)
    if response_format:
        body["response_format"] = response_format
    if reasoning_format:
        body["reasoning_format"] = reasoning_format
    if extra_body:
        for k, v in extra_body.items():
            body.setdefault(k, v)
    for old, new in (rename_params or {}).items():
        if old in body:
            body[new] = body.pop(old)
    for k in (drop_params or ()):
        body.pop(k, None)

    r = ChatResult()
    text_parts: list[str] = []
    reasoning_parts: list[str] = []
    raw_tool_deltas: list[dict] = []
    usage: dict = {}
    first_tok_t = last_tok_t = None
    t0 = time.perf_counter()

    if deadline and time.time() >= deadline:
        raise WindowClosed("the run's time window closed: request not started")
    window_s = (max(1.0, deadline - time.time()) + 1.0) if deadline else None
    read_timeout = min(x for x in (timeout, stall_s, max_wall_s, window_s) if x)
    # before the first byte: the (longer) queue limit when one is given; the stall clock starts at the first byte
    wait_timeout = min(x for x in (timeout, first_byte_s or stall_s, max_wall_s, window_s) if x)
    started = {"yes": False}
    try:
        with httpx.Client(timeout=httpx.Timeout(wait_timeout, connect=15)) as http:
            hdrs = {"Content-Type": "application/json", **(headers or {})}
            if api_key:
                hdrs["Authorization"] = f"Bearer {api_key}"
            with http.stream(
                "POST", f"{base_url}/chat/completions", json=body,
                headers=hdrs,
            ) as resp:
                if resp.status_code >= 400:
                    err = resp.read().decode(errors="replace")[:4000]
                    if 400 <= resp.status_code < 500 and resp.status_code not in (408, 429):
                        if any(m in err.lower() for m in _GENERATION_REJECT_MARKERS):
                            raise GenerationRejected(f"HTTP {resp.status_code}: {err[:500]}")
                        if _judge_filtered(resp.status_code, err):
                            raise ProviderFiltered(resp.status_code, err[:500])
                        raise RequestRejected(resp.status_code, err[:500])
                    raise classify_server_error(resp.status_code, err,
                                                resp.headers.get("Retry-After"))
                buffer = ""
                st = {"sse": False, "done": False, "usage": {}, "progress_t": time.perf_counter()}
                # Only xAI hangs with keep-alive comments and no data. Elsewhere comment lines are
                # real progress (StudioForge ": loading" / ": prefilling", DeepSeek ": keep-alive"
                # while queued) and keep the request alive, as before 82a8034.
                idle_cap = (keepalive_ceiling(stall_s, max_tokens, max_wall_s)
                            if _is_xai_host(base_url) else None)

                def _line(line: str) -> None:
                    nonlocal first_tok_t, last_tok_t
                    line = line.strip()
                    if not line.startswith("data: "):
                        return
                    st["sse"] = True
                    st["progress_t"] = time.perf_counter()
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        st["done"] = True
                        return
                    try:
                        data = json.loads(data_str)
                    except json.JSONDecodeError:
                        return
                    if data.get("error"):
                        raise classify_server_error(
                            None, f"server error: {json.dumps(data['error'])[:2000]}")
                    if data.get("model"):
                        r.served_model = data["model"]
                    if data.get("usage"):
                        st["usage"] = data["usage"]
                    now = time.perf_counter()
                    for choice in data.get("choices", []):
                        delta = choice.get("delta", {})
                        content = delta.get("content")
                        if content:
                            if first_tok_t is None:
                                first_tok_t = now
                            text_parts.append(content)
                            last_tok_t = now
                        reasoning = delta.get("reasoning_content") or delta.get("reasoning")
                        if reasoning:
                            if first_tok_t is None:
                                first_tok_t = now
                            reasoning_parts.append(reasoning)
                            last_tok_t = now
                        if delta.get("tool_calls"):
                            if first_tok_t is None:
                                first_tok_t = now
                            last_tok_t = now
                            raw_tool_deltas.extend(delta["tool_calls"])
                        if choice.get("finish_reason"):
                            r.finish_reason = choice["finish_reason"]

                if wait_timeout != read_timeout:
                    # the socket's own timeout is the (long) queue limit; from the first byte on, a watchdog
                    # holds the stall limit: silence on a request the server has STARTED answering
                    _stall_watchdog(resp, started, read_timeout)
                for raw_chunk in resp.iter_text():
                    started["t"] = time.perf_counter()
                    started["yes"] = True
                    if stopflag.ABORT.is_set():
                        raise Aborted("stopping: stream dropped")
                    if stopflag.CUT.is_set():
                        raise WindowClosed("drain ceiling reached: stream cut")
                    if max_wall_s and time.perf_counter() - t0 > max_wall_s:
                        raise RowTimeout(f"request exceeded its {max_wall_s:.0f}s wall-clock ceiling")
                    if deadline and time.time() >= deadline:
                        raise WindowClosed("the run's time window closed: request dropped")
                    buffer += raw_chunk
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        _line(line)
                    idle = time.perf_counter() - st["progress_t"]
                    if idle_cap and idle > idle_cap:
                        raise KeepaliveStall(
                            f"no data event for {idle:.0f}s, only keep-alive comments "
                            f"(ceiling {idle_cap:.0f}s, after {time.perf_counter() - t0:.0f}s)")
                if buffer.strip():
                    # a last ``data:`` line without its newline (review N1)
                    _line(buffer)
                usage = st["usage"]
                if not st["sse"]:
                    # server answered 200 with a non-SSE body (error JSON)
                    raise TransportError("no SSE data in 200 response")
                answered = raw_tool_deltas or split_thinking("".join(text_parts))[0].strip()
                if not r.finish_reason and not (answered and (usage or st["done"])):
                    # the server closed the stream before saying it was done:
                    # whatever arrived is a fragment, not the model's answer
                    # (2026-10-29: an empty MiniMax row was scored 0). After an
                    # ANSWER or a tool call, ``[DONE]`` or a token count IS the
                    # server saying so (N1). After reasoning alone neither is
                    # (2026-11-02, ``[DONE]``: MiniMax rows with 9k-48k chars of
                    # reasoning and no answer were scored as failed answers;
                    # 2027-01-01: the same with a token count).
                    raise TransportError("stream dropped before a finish_reason"
                                         + (", with no answer" if usage else " or usage"))
    except (WrongModelError, TransportError):
        raise  # RequestRejected is a TransportError
    except httpx.ReadTimeout as e:
        waited = time.perf_counter() - t0
        if deadline and time.time() >= deadline:
            raise WindowClosed("the run's time window closed: request dropped") from e
        if max_wall_s and waited >= max_wall_s * 0.99:
            raise RowTimeout(f"request exceeded its {max_wall_s:.0f}s wall-clock ceiling") from e
        if stall_s and not started["yes"] and wait_timeout != read_timeout:
            raise StreamStalled(f"no answer started within {wait_timeout:.0f}s (the request waited in the "
                                f"server's queue or the server is stuck)") from e
        if stall_s:
            raise StreamStalled(f"no data from the server for {read_timeout:.0f}s "
                                f"(stalled after {waited:.0f}s)") from e
        raise TransportError(str(e) or "read timeout") from e
    except Exception as e:
        if started.get("cut"):
            raise StreamStalled(f"no data from the server for {read_timeout:.0f}s after the answer started "
                                f"(stalled after {time.perf_counter() - t0:.0f}s)") from e
        raise TransportError(str(e)) from e
    finally:
        started["done"] = True

    r.total_s = time.perf_counter() - t0
    # Strip thinking tags at the boundary — every grader, the judge and the
    # transcript consume response_text, so a leaked (think)/<think> block can
    # never corrupt tool-call JSON, instruct checks or code extraction.
    visible, inline_thinking = split_thinking(clean_text("".join(text_parts)))
    r.response_text = visible.strip()
    r.reasoning_text = clean_text("".join(reasoning_parts))
    if inline_thinking.strip() and not r.reasoning_text.strip():
        # reasoning sent inline in content (MiniMax-M3): it IS the reasoning
        # channel for overflow detection, recovery and the transcript
        r.reasoning_text = inline_thinking
    # WHERE the reasoning came from: the reasoning_content delta field or
    # inline <think> blocks in the content. The conformance check reports it
    # (c2) -- a model whose chain rides in a channel the harness does not
    # replay loses it between turns.
    if any(p.strip() for p in reasoning_parts):
        r.reasoning_source = "channel"
    elif inline_thinking.strip():
        r.reasoning_source = "inline"
    r.tool_calls = _merge_tool_call_deltas(raw_tool_deltas)
    r.ttft_s = (first_tok_t - t0) if first_tok_t else None

    r.prompt_tokens = usage.get("prompt_tokens")
    r.completion_tokens = usage.get("completion_tokens")
    r.reasoning_tokens = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
    if r.reasoning_tokens is not None:
        r.reasoning_tokens_source = "server"
        r.completion_tokens = completion_with_reasoning(usage)
    else:
        est = estimate_reasoning_tokens(r.completion_tokens, r.reasoning_text, r.response_text)
        if est is not None:
            r.reasoning_tokens, r.reasoning_tokens_source = est, "estimated"
    # prompt-cache hits of an OpenAI-shape provider (None = field absent).
    # cache_write_tokens stays None: only the native Anthropic path reports
    # writes, and None tells the pricer to charge list, not Claude defaults.
    r.cache_read_tokens = extract_cached_tokens(usage)
    r.provider_cost_usd = provider_cost_usd(usage)
    if first_tok_t and last_tok_t and last_tok_t > first_tok_t:
        r.gen_s = last_tok_t - first_tok_t
        if r.completion_tokens and r.completion_tokens >= 2:
            # first token lands at first_tok_t, so gen_s covers the remaining n-1
            r.tok_per_s = (r.completion_tokens - 1) / r.gen_s
    if r.prompt_tokens and r.ttft_s and r.ttft_s > 0:
        # upper-bound approximation: TTFT = queueing + prompt processing
        r.prompt_tok_per_s = r.prompt_tokens / r.ttft_s

    # The load-bearing check: LM Studio serves 200s from the wrong model.
    # Fail CLOSED — if a real completion arrived but the server never told us
    # which model produced it, we cannot prove it was the requested one, and a
    # silent wrong-model run was the #1 defect of v1. Only enforce once we've
    # actually seen output (an empty stream is handled as a TransportError above).
    produced_output = bool(r.response_text or r.reasoning_text or r.tool_calls)
    if verify_model:
        if produced_output and not r.served_model:
            raise WrongModelError(
                f"server returned no model identifier for a completion of {model!r} "
                f"(cannot verify it was the requested model)")
        if r.served_model and r.served_model != model:
            raise WrongModelError(
                f"requested {model!r} but server answered from {r.served_model!r}")
    elif r.served_model and r.served_model != model:
        # hosted APIs alias ids (e.g. a dated snapshot) — record, don't fail
        log.debug("served model %r differs from requested %r (verify_model off)",
                  r.served_model, model)

    return r


def stream_chat_retried(base_url: str, api_key: str, model: str, messages: list[dict],
                        **kwargs) -> ChatResult:
    """Retry transport failures with backoff. WrongModelError is NOT retried
    here — the caller must fix server state (reload the model) first. A
    StudioForge ``priority_hold`` 503 is not a failure at all: it is waited out
    on its own budget (``PRIORITY_HOLD_WAIT_S``), and only a hold outlasting
    that budget is handed on as an error. ``VramExhausted`` (a genuinely full
    507 — no ``busy_models``, no retry hint) is likewise NOT retried: per the
    rig-integration contract, retrying unchanged cannot
    succeed — the caller must shorten the request or stand down."""
    last_err: Exception | None = None
    held_s = 0.0
    limited_s = 0.0
    attempt = 0
    # spend-cap hooks (providers.Provider.chat): ``pre_send`` runs before EVERY
    # attempt (a retry is a new bill), ``on_billed_error`` after an attempt
    # that was billed but raised
    pre_send = kwargs.pop("pre_send", None)
    on_billed_error = kwargs.pop("on_billed_error", None)

    def _billed(exc):
        if on_billed_error is not None and not isinstance(
                exc, (Aborted, WindowClosed, RequestRejected, VramExhausted, PriorityHold,
                      VramContention, WrongModelError, RateLimited)):
            on_billed_error(exc)

    while attempt < MAX_TRANSPORT_RETRIES:
        attempt += 1
        if stopflag.ABORT.is_set():
            raise Aborted("stopping: request not started")
        if stopflag.CUT.is_set():
            raise WindowClosed("drain ceiling reached: request not started")
        if pre_send is not None:
            pre_send()
        try:
            return stream_chat(base_url, api_key, model, messages, **kwargs)
        except (WrongModelError, RequestRejected, GenerationRejected, VramExhausted,
                StreamStalled, RowTimeout, Aborted, WindowClosed, ProtocolRejected) as e:
            _billed(e)
            # retrying an identical bad request / bad generation / full VRAM
            # cannot succeed, and a stalled or over-budget row must not cost
            # the run its ceiling three times over
            raise
        except RateLimited as e:
            # A credential lockout or a key's rate cap: the server says how
            # long. Waited out WITHOUT spending a transport retry (so it never
            # becomes an errored row or feeds the consecutive-error abort while
            # it lasts); past the budget it is an ordinary transport error.
            last_err = e
            wait = rate_limit_wait(e.retry_after_s, limited_s)
            if wait <= 0:
                log.error("HTTP 429 (%s) still standing after %.0fs of waiting — giving up",
                          e.code or "no error code", limited_s)
                raise
            log_rate_limit("/chat/completions", e.code, wait, limited_s)
            if stopflag.sleep(wait, time.sleep):
                raise Aborted("stopping: rate-limit wait abandoned") from e
            limited_s += wait
            attempt -= 1
        except PriorityHold as e:
            # Somebody's chat/agent model is loading. Wait it out on the hold
            # budget WITHOUT spending a transport retry: this is the server
            # working as designed, not an error, and the run continues once the
            # load finishes. Only an implausibly long hold falls through to the
            # ordinary handling below.
            last_err = e
            hint = max(float(e.retry_after_s or PRIORITY_HOLD_POLL_S), 1.0)
            wait = min(hint, PRIORITY_HOLD_WAIT_S - held_s)
            if held_s >= PRIORITY_HOLD_WAIT_S or wait <= 0:
                log.error("priority hold by %s still standing after %.0fs — giving up",
                          e.holder(), held_s)
                raise
            log.info("priority hold by %s, waiting %.0fs (%.0fs of %.0fs budget spent)",
                     e.holder(), wait, held_s, PRIORITY_HOLD_WAIT_S)
            if stopflag.sleep(wait, time.sleep):
                raise Aborted("stopping: priority-hold wait abandoned") from e
            held_s += wait
            attempt -= 1
        except TransportError as e:
            last_err = e
            _billed(e)
            if attempt < MAX_TRANSPORT_RETRIES:
                wait = RETRY_BACKOFF_S * (2 ** (attempt - 1))
                if isinstance(e, VramContention) and e.retry_after_s:
                    # the server said how long the busy resident needs
                    wait = max(wait, min(float(e.retry_after_s), 120.0))
                log.warning("transport retry %d/%d in %.1fs: %s",
                            attempt, MAX_TRANSPORT_RETRIES, wait, str(e)[:300])
                if stopflag.sleep(wait, time.sleep):
                    raise Aborted("stopping: transport retry abandoned") from e
    assert last_err is not None
    raise last_err


def server_alive(base_url: str, api_key: str, headers: dict | None = None) -> bool:
    hdrs = dict(headers or {})
    if api_key:
        hdrs["Authorization"] = f"Bearer {api_key}"
    try:
        with httpx.Client(timeout=10) as http:
            resp = http.get(f"{base_url}/models", headers=hdrs)
            return resp.status_code == 200
    except Exception:
        return False


def _with_array_items(schema):
    """A copy of the tool schemas where every ``type: array`` without ``items`` gets ``items: {}``.
    llama.cpp's chat templates (and Python jinja2) read ``param_spec['items']``; a missing key falls
    back to the dict's own ``items`` method and the template crashes with HTTP 500 (rig 2026-11-07).
    ``{}`` is the JSON-Schema spelling of "any item", so the meaning is unchanged."""
    if isinstance(schema, list):
        return [_with_array_items(x) for x in schema]
    if not isinstance(schema, dict):
        return schema
    out = {k: _with_array_items(v) for k, v in schema.items()}
    t = out.get("type")
    if (t == "array" or (isinstance(t, list) and "array" in t)) and "items" not in out:
        out["items"] = {}
    return out
