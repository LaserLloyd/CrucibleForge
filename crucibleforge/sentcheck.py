"""Is a stored single-turn pack row what this tree would send now?

Shared by the grader-stamp pass of ``crucibleforge.regrade`` and by ``tools/pack_rows_check.py``. It fails closed:
a sent field the row does not record, or that cannot be worked out from the config, is never "the same". It is
offline: no connection is opened and no key or environment variable of a provider entry is read."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from . import config, ladder, profiles, runner
from .conformance import _make_ctx, protocol_fingerprint
from .providers import HOSTED_TYPES, provider_for

#: sent fields every row of the current runner records
RECORDED = ("model_id", "provider", "protocol", "thinking", "thinking_setting", "effort", "seed", "temperature",
            "top_p", "max_tokens_sent", "load_ctx", "prompt", "system", "regime")
#: row keys that say the row is not a normal scored run (any true value): a smoke, escalation, recovery, thinking-off,
#: forfeited, re-drawn, probe, replayed, dry or interrupted one, or one whose prompt the server may have cut
NOT_NORMAL = ("smoke", "budget_rung", "recovery", "recovered", "reasoning_overflow", "thinking_fallback",
              "answered_thinking_off", "forfeit", "forfeited", "rerun", "probe", "replay", "dry", "dry_run",
              "not_reached", "ctx_refused", "drained", "stopped", "window", "spend_cap", "stream_cut", "failed",
              "early_stop", "context_overflow_possible")
#: provider-entry settings that change what is sent and that no row records
UNRECORDED_ENTRY = ("headers", "drop_params", "rename_params")
RERUN, UNVERIFIED = "RERUN", "UNVERIFIED"


def not_normal(row: dict) -> list[str]:
    """The markers on ``row`` that say it is not a normal scored run."""
    out = [k for k in NOT_NORMAL if row.get(k)]
    retry = row.get("empty_stop_retry")
    if retry and not isinstance(retry, dict):
        out.append("empty_stop_retry without its record")
    elif retry and retry.get("answered_thinking_off") and "answered_thinking_off" not in out:
        out.append("answered_thinking_off")
    if row.get("publishable") is False:
        out.append("publishable: false")
    return out


def _offline(cfg: dict) -> dict:
    """``cfg`` with every provider's key and header templates taken out, so building a provider reads neither."""
    out = dict(cfg)
    out["providers"] = {name: {k: v for k, v in (p or {}).items() if k not in ("api_key", "api_key_env", "headers")}
                        for name, p in (cfg.get("providers") or {}).items()}
    return out


class Branch:
    """What this tree would send for one model label: ``cfg`` with the profile already applied."""

    def __init__(self, cfg: dict, prof: dict, label: str):
        from . import cli                  # cli imports the regrade side of the engine; take it when used
        self.cli, self.cfg, self.prof, self.label = cli, cfg, prof, label
        self.entry = next((m for m in cfg.get("models") or [] if m.get("name") == label), None)
        self.now = self.ctx = self.provider = None
        if self.entry is not None:
            self.offline = _offline(cfg)        # held: the provider cache is keyed on the config object
            self.provider = provider_for(self.offline, self.entry)
            # no table of per-host maxima here: what a host allowed at run time is not this tree's constant
            self.provider.route_max_output = lambda _model_id: None
            self.provider._route_max_read = True            # the runner would read a route's listing for its maximum
            self.now = cli._conditions(self.offline, self.entry, False)
            self.ctx = _make_ctx(self.offline, self.entry, self.provider)

    def configured(self, key: str):
        """The provider entry's own ``key``, as written (nothing expanded)."""
        return ((self.cfg.get("providers") or {}).get(self.entry.get("provider")) or {}).get(key)

    def ceiling(self) -> int | None:
        """The output ceiling a run would clamp to: 0 = none, None = only the provider's listing says (not knowable
        offline: a hosted API with no ``max_output_tokens`` on the model or provider entry)."""
        if self.entry.get("max_output_tokens"):
            return int(self.entry["max_output_tokens"])
        if self.provider.type not in HOSTED_TYPES or not self.provider.is_hosted:
            return 0
        conf = self.provider.max_output_tokens
        if isinstance(conf, dict):
            conf = conf.get(self.entry.get("model_id"))
        return int(conf) if conf else None

    @classmethod
    def load(cls, cfg: dict, profile: str, label: str) -> "Branch":
        prof = profiles.load_profile(profile, cfg)
        return cls(profiles.apply_profile(prof, cfg)[0], prof, label)

    def case(self, raw: dict) -> tuple[dict, dict]:
        """(the case as a run would have it, its set file), from a case of ``ladder.inline_cases``."""
        case = copy.deepcopy(raw)
        spec = json.loads(Path(case["ladder_pack"]).read_text(encoding="utf-8"))
        ladder._stamp_set_limits(case, spec)
        if case.get("generator"):
            config._materialize_generated(case)
        return case, spec

    def request_extras(self) -> tuple[dict, str | None]:
        """(the extra request fields as the runner would send them now, the field made per call), built by the
        request code itself (:meth:`providers.Provider.request_extras`)."""
        body, _header, per_call = self.provider.request_extras(self.entry["model_id"], self.ctx.extra_body)
        return body, per_call

    def extra_body_differences(self, recorded: dict) -> list[str]:
        """The extra request fields that differ from what would be sent, each naming where the expected value
        came from."""
        body, per_call = self.request_extras()
        rig = self.ctx.rig_reasoning_format()
        out = []
        for name in sorted(set(body) | set(recorded)):
            if name == per_call:
                continue                    # a new value on every call: nothing to compare
            if name == "reasoning_format" and rig and name not in body:
                if recorded.get(name) in (None, rig):
                    continue                # added when the rig says the model thinks: not knowable here
                out.append(f"extra_body differs: {name} (expected from the engine)")
                continue
            if (name in body) != (name in recorded) or body.get(name) != recorded.get(name):
                out.append(f"extra_body differs: {name} (expected from {self.source(name)})")
        return out

    def source(self, name: str) -> str:
        """Where the expected value of one extra request field comes from."""
        configured = set(self.provider.extra_body or {}) | set(self.ctx.extra_body or {})
        engine_set = name == "reasoning_split" and self.provider.reasoning_replay
        return "configuration" if name in configured and not engine_set else "the engine"

    def sources(self) -> dict[str, str]:
        """{compared field: where its expected value comes from}."""
        out = {"model_id": "configuration", "provider": "configuration", "base_url": "configuration",
               "thinking": "configuration", "effort": "configuration", "sampler, temperature, top_p": "configuration",
               "max_tokens_sent": "configuration (the set's limit, capped by the model's)",
               "context": "configuration", "protocol": "the engine, from configuration", "seed": "the engine",
               "regime": "configuration (the profile)", "prompt, system, tools": "the engine (built from the case)",
               "grader stamp, case revision": "the engine"}
        body, per_call = self.request_extras()
        for name in sorted(set(body) | ({per_call} if per_call else set())):
            out[f"extra_body.{name}"] = "the engine (made per call)" if name == per_call else self.source(name)
        return out

    def limit(self, case: dict, window: int, ceiling: int = 0) -> int:
        """The reply limit sent for ``case``: the planned budget, under ``ceiling`` (0 = none)."""
        ctx = copy.copy(self.ctx)
        ctx.max_output, ctx.max_output_source = 0, None      # the plan before any ceiling; ``ceiling`` applies one
        if not self.entry.get("context_length"):
            ctx.ctx_len = window           # a served window the registry does not state
        sent = runner.planned_budget(ctx, case, int(case.get("max_tokens") or 1024))
        return min(sent, ceiling) if ceiling else sent


def _sent_sampler(s: dict) -> tuple:
    """What a sampler block says was sent: whether each case's own values were used, and the parameters."""
    from .report import _sampler_norm
    return s.get("source") == "case", _sampler_norm(s.get("params"))


def reply_limit_differences(row: dict, case: dict, branch: Branch, window: int,
                            recorded_ceiling: int | None = None) -> list:
    """[(RERUN or UNVERIFIED, reason)] on the reply limit alone. A limit sent equal to the planned one (before any
    ceiling), on a row with no clamp stamp, needs no ceiling. A clamped or lower limit needs the ceiling a run's
    record says was in force. A ceiling configured now applies too: it is what would be sent today."""
    sent = row.get("max_tokens_sent")
    if type(sent) is not int:
        return [(UNVERIFIED, "the row records no reply limit sent")]
    plan, configured = branch.limit(case, window), branch.ceiling()
    today = min(plan, configured) if configured else plan
    differs = lambda want: [(RERUN, f"reply limit {sent} sent, this branch sends {want}")]   # noqa: E731
    if sent > plan:
        return differs(today)
    if (row.get("budget_clamp") or sent < plan) and not recorded_ceiling:
        return [(UNVERIFIED, f"reply limit {sent} sent, {plan} planned, the row was clamped or sent less and no record "
                             "says which ceiling was in force")]
    want = min(plan, recorded_ceiling) if recorded_ceiling else plan
    if sent != want:
        return differs(want)
    return differs(today) if configured and sent != today else []


def sent_differences(row: dict, case: dict, branch: Branch, recorded_ceiling: int | None = None,
                     plan_limit: bool = False) -> list:
    """[(RERUN or UNVERIFIED, reason)] why ``row`` is not known to be what ``branch`` would send for ``case`` (from
    :meth:`Branch.case`); [] = the same. ``recorded_ceiling``: the output ceiling a run's record says was in force,
    used only when the config cannot say. ``plan_limit``: judge the reply limit by
    :func:`reply_limit_differences` (the row check)."""
    if branch.entry is None:
        return [(UNVERIFIED, "the model label is not in the config: the settings cannot be checked")]
    if case.get("turns") or case.get("multi_items") or case.get("console"):
        return [(RERUN, "multi-turn task: it cannot be regraded or verified")]
    marked = [(RERUN, f"not a normal scored run: {m}") for m in not_normal(row)]
    repeat = row.get("repeat")
    if type(repeat) is not int:
        marked.append((RERUN, f"repeat is not a whole number: {repeat!r}"))
    missing = [k for k in RECORDED if k not in row and not (plan_limit and k == "max_tokens_sent")]
    if missing:
        return marked + [(RERUN, f"the row records no {', '.join(missing)}")]
    now, out = branch.now, []
    if now["protocol"] is None or now["effort"] is None:
        return marked + [(RERUN, "the request settings cannot be resolved from the config")]
    protocol = row["protocol"]
    sampler = protocol.get("sampler") if isinstance(protocol, dict) else None
    if not isinstance(sampler, dict) or not isinstance(sampler.get("params"), dict):
        return marked + [(RERUN, "the row records no protocol with a sampler")]
    if row["prompt"] != case.get("prompt") or (row["system"] or None) != (case.get("system") or None):
        out.append("task text sha256 differs")
    if (case.get("tools") or row.get("tools")) and row.get("tools") != case.get("tools"):
        out.append("tools differ (or the row records none)")
    if row["model_id"] != now["model_id"]:
        out.append("model id differs")
    if row["provider"] != now["provider"]:
        out.append("provider differs")
    if branch.cli._resume_protocol(protocol) != now["protocol"]:
        out.append("request protocol differs")
    want_sampler = protocol_fingerprint(branch.cfg, branch.entry, branch.provider, branch.ctx)["sampler"]
    if _sent_sampler(sampler) != _sent_sampler(want_sampler):
        out.append("sampler differs")
    if row["thinking_setting"] != now["thinking"] or (now["thinking"] is False and row["thinking"] is True):
        out.append("thinking differs")
    if str(row["effort"]) != now["effort"]:
        out.append("reasoning effort differs")
    temperature, top_p = branch.ctx.sampling(case)
    if (row["temperature"], row["top_p"]) != (temperature, top_p):
        out.append("temperature or top_p differs")
    if type(repeat) is int and row["seed"] != runner.writer_seed(case, repeat or 1, temperature):
        out.append("seed differs")
    stamped = branch.ctx.regime_stamp()
    if row["regime"] != stamped.get("regime"):
        out.append("regime differs")
    fmt, rig = stamped.get("reasoning_format"), branch.ctx.rig_reasoning_format()
    if fmt is None and rig:
        allowed = (None, rig)               # added when the rig says the model thinks: not knowable here
    else:
        allowed = (fmt,)
    if row.get("reasoning_format") not in allowed:
        out.append("reasoning_format differs")
    window = row["load_ctx"]
    stated = branch.entry.get("context_length")
    limit_unknown = []
    if not isinstance(window, int) or (stated and window != int(stated)):
        out.append(f"context {window} differs from the model's {stated}")
    elif window < int(case.get("min_context") or 0):
        out.append(f"context {window} is below the set's {case['min_context']}")
    elif plan_limit:
        limit_unknown = reply_limit_differences(row, case, branch, window, recorded_ceiling)
    else:
        ceiling, how = branch.ceiling(), ""
        if ceiling is None and recorded_ceiling:
            ceiling, how = recorded_ceiling, " (under the ceiling recorded for the run)"
        want = branch.limit(case, window, ceiling or 0)
        sent = row["max_tokens_sent"]
        if sent != want and (ceiling is not None or not isinstance(sent, int) or sent > want):
            out.append(f"reply limit {sent} sent, this branch sends {want}{how}")
        elif ceiling is None:
            limit_unknown.append((UNVERIFIED, "reply limit not checkable offline: no max_output_tokens is configured, "
                                              "only the provider's listing gives the ceiling, and no record says which "
                                              "was in force"))
    if not stated and isinstance(window, int):
        limit_unknown.append((UNVERIFIED, f"context {window} not checkable: the model entry states no context_length, so "
                                          "what this branch would load is not known"))
    return marked + [(RERUN, d) for d in out] + limit_unknown
