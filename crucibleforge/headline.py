"""The board headline (suite 3.9): a rough, exponential score with a margin
of error, and tie groups — "is model A better than model B?" (the maintainer
2026-10-28: "I really just want to know which model is better than another").

Points
------
Each category (profile ``scores:`` — Coding/Work, Chat, NSFW) is out of 10
points and is the sum of its sub-scores' points (share x max, whole-number
maxima). A category's raw ``P`` (0-100 on the standard test, + 0.5 x a
bonus pack's share above it) maps to the headline ``S``:

- ``P <= 100``: ``S = P / 10``           (93 % -> 9.3; the standard test tops out at 10)
- ``P >  100``: ``S = 10 + 2 * (1 - 2 ** (-(P - 100) / 50))``
  (125 % -> 10.6, 150 % -> 11.0, 200 % -> 11.5, asymptote 12): every step
  above 10 costs exponentially more bonus points.

Overall (profile ``headline.overall``): ``sum`` (the maintainer 2026-10-28) = the sum
of the in-total categories' S (Coding/Work + Chat: max 20, 24 with packs);
``mean`` = S of the mean P (the earlier rule). NSFW (``in_total: false``) is
never added.

Margin of error
---------------
A two-level stratified bootstrap: the case ids of every stratum (each
sub-score's declared cases, then each (tier, category)) are resampled with
replacement, and inside every drawn case its repeats are resampled with
replacement too (generation noise, not only item sampling; EVAL-FABLE S7).
Multi-turn rows travel with their repeat. The model's rows are rebuilt from
the draw and the FULL scoring runs again (component weights, the pack gates
recomputed on the resampled standard score, the 0.5 pack weight), then S /
points are taken. ``±m`` = half the LEVEL (90 %) interval, rounded to 0.1,
at least 0.1. Fixed seed: the same rows give the same board.

Who is better
-------------
Paired: the same draws (cases AND repeat slots) are applied to both models,
so ``S_A - S_B`` per resample is a paired difference. A model is TIED with
the one ranked directly above it when that difference's interval contains
0. Rank labels "1", "2=", "2="...: a tie group is a chain of ADJACENT ties
(A≈B and B≈C put A, B, C in one group even when A beats C).
"""
from __future__ import annotations

import math
import hashlib
import random

#: bootstrap resamples per model (>= 1000) and the fixed seed
RESAMPLES = 1000
SEED = 20261028
#: two-sided interval used for ±m and for tie decisions (default; the
#: profile's ``headline.level`` is passed explicitly)
LEVEL = 0.90
#: a gate is "near" when between these shares of the resamples pass it
NEAR_GATE = (0.05, 0.95)
#: one point above 100 % halves the remaining headroom every 50 points
BONUS_HALF_LIFE = 50.0
BONUS_SPAN = 2.0

#: the legacy score keys (a profile's ``scores:`` block replaces them:
#: tiers.score_keys)
AREAS = ("code", "reason", "chat")


#: 4.0 capability classes (the maintainer 2026-10-31: "general categories based on how
#: capable they are"): the first band whose floor Overall (/20, sum mode)
#: reaches. Set from the 4.0 board (REPORT.md); profile ``headline.classes``
#: overrides. A model with no Overall (partial) has no class.
CLASSES = {"S": 16.0, "A": 13.0, "B": 10.0, "C": 0.0}
#: LEAN: (Chat - board median Chat) - (Coding - board median Coding) at least
#: this far from 0 (Fable concept review 2026-10-31)
LEAN_GAP = 1.5


def capability_class(overall: float | None, prof: dict | None = None) -> str | None:
    if overall is None:
        return None
    bands = ((prof or {}).get("headline") or {}).get("classes") or CLASSES
    for name, floor in sorted(bands.items(), key=lambda kv: -float(kv[1])):
        if overall >= float(floor):
            return str(name)
    return None


def board_medians(pairs: list[tuple]) -> tuple[float, float] | None:
    """(median Chat, median Coding) over the models with both measured."""
    import statistics
    both = [(a, b) for a, b in pairs if a is not None and b is not None]
    if not both:
        return None
    return (statistics.median(a for a, _ in both), statistics.median(b for _, b in both))


def lean(chat: float | None, code: float | None, prof: dict | None = None,
         medians: tuple[float, float] | None = None) -> str | None:
    """"chat-leaning" / "code-leaning" when (Chat - median) - (Coding - median)
    is at least the gap from 0, else "balanced"; None when either is
    unmeasured. ``medians`` = (median Chat, median Coding) of the board
    (None: no centring)."""
    if chat is None or code is None:
        return None
    gap = float(((prof or {}).get("headline") or {}).get("lean_gap", LEAN_GAP))
    mc, mk = medians or (0.0, 0.0)
    d = (chat - mc) - (code - mk)
    if d >= gap:
        return "chat-leaning"
    if -d >= gap:
        return "code-leaning"
    return "balanced"


def areas(prof: dict | None) -> tuple[str, ...]:
    from . import tiers as _tiers
    return tuple(_tiers.score_keys(prof))


def part_keys(prof: dict | None) -> tuple[str, ...]:
    from . import tiers as _tiers
    return tuple(f"{d['key']}/{p['key']}" for d in _tiers.scores(prof)
                 for p in d.get("parts") or [])


def keys(prof: dict | None) -> tuple[str, ...]:
    """Every headline key: the categories, then each sub-score "<cat>/<part>"."""
    return areas(prof) + part_keys(prof)


def part_max(prof: dict | None) -> dict[str, float]:
    from . import tiers as _tiers
    return {f"{d['key']}/{p['key']}": p["weight"] for d in _tiers.scores(prof)
            for p in d.get("parts") or []}


def overall_mode(prof: dict | None) -> str:
    return str(((prof or {}).get("headline") or {}).get("overall") or "mean")


def scale(p: float | None) -> float | None:
    """Raw percent (0-200) -> headline S (0-12, unrounded)."""
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return None
    p = max(0.0, float(p))
    if p <= 100.0:
        return p / 10.0
    return 10.0 + BONUS_SPAN * (1.0 - 2.0 ** (-(p - 100.0) / BONUS_HALF_LIFE))


def unscale(s: float) -> float:
    """Inverse of :func:`scale` (S < 12)."""
    if s <= 10.0:
        return s * 10.0
    return 100.0 - BONUS_HALF_LIFE * math.log2(1.0 - (s - 10.0) / BONUS_SPAN)


def quantile(sorted_vals: list[float], q: float) -> float:
    """Linear-interpolated quantile of an already sorted list."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = q * (n - 1)
    i = int(math.floor(pos))
    j = min(i + 1, n - 1)
    return sorted_vals[i] + (sorted_vals[j] - sorted_vals[i]) * (pos - i)


def interval(samples: list[float], level: float = LEVEL) -> tuple[float | None, float | None]:
    vals = sorted(v for v in samples if v is not None)
    if not vals:
        return None, None
    a = (1.0 - level) / 2.0
    return quantile(vals, a), quantile(vals, 1.0 - a)


def margin(samples: list[float], level: float = LEVEL) -> float | None:
    """±m: half the ``level`` interval of the samples, rounded to 0.1, >= 0.1."""
    lo, hi = interval(samples, level)
    if lo is None:
        return None
    return max(0.1, round((hi - lo) / 2.0, 1))


def fmt_s(s: float | None, m: float | None = None, html: bool = False) -> str:
    """"**9**.3 ± 0.4" (markdown) or "<b>9</b>.3 ± 0.4" (html): the integer
    part is the main number."""
    if s is None:
        return "-"
    txt = f"{s:.1f}"
    whole, dec = txt.split(".")
    head = f"<b class=\"s-main\">{whole}</b>.{dec}" if html else f"**{whole}**.{dec}"
    if m is None:
        return head
    return f"{head} ± {m:.1f}"


# ----------------------------------------------------------- strata / draws

def strata(prof: dict, sc: dict, allowed: set[str] | None) -> dict[tuple[int, str], list[str]]:
    """{(tier, stratum): sorted case ids} from the PROFILE (so every model
    gets the same draws). Declared sub-score case lists first (a sub-score
    never loses all its cases in a resample), then every other tier-1 case
    by the category its weights feed, then the packs per (tier, category);
    perf (unscored) is left out. ``allowed`` = the board's case ids
    (hidden/private ones already removed on a public board)."""
    from . import report as _r
    from . import tiers as _tiers
    out: dict[tuple[int, str], list[str]] = {}
    w1 = _tiers.tier_scoring(sc, prof, 1)
    placed: set[str] = set()
    declared = _r.declared_case_sets(prof, None) if prof.get("scores") else {}
    for d in _tiers.scores(prof):
        for name in [f"{d['key']}/{p['key']}" for p in d.get("parts") or []] + [d["key"]]:
            for i in sorted(declared.get(name) or ()):
                if i in placed or (allowed is not None and i not in allowed):
                    continue
                placed.add(i)
                out.setdefault((1, name), []).append(i)
    for cat, ids in (prof.get("cases") or {}).items():
        wk = _tiers.weight_keys([cat])
        for area in areas(prof):
            if wk & set(w1.get(_tiers.group_of(prof, area)) or {}):
                out.setdefault((1, area), []).extend(
                    i for i in ids or [] if (allowed is None or i in allowed) and i not in placed)
                break
    if prof.get("chains") and not prof.get("routing"):
        # 4.5 fixed set (rc2, lead 2026-11-14): every generated part's units (chain / flat item /
        # multi-item prompt) are a stratum of their own, drawn with replacement; chains.section_stats
        # counts a unit drawn k times k times. Without this the generated parts never moved in a
        # resample and read the 0.1 floor. Per PART, not per set: a part's sets are few units each
        # (3 TRACEVM per level), where a per-set bootstrap shrinks the spread by (n-1)/n; per part it
        # matches the part's element / unit SE (chains.section_stats). A routed profile's units depend
        # on its route: its margins are scale45's.
        from . import chains as _chains
        # a part with se_cluster: card (rc3's judged parts, two writer seeds per card): the CARD is the
        # unit -- one id per card here, and section_stats gives the card's every seed that draw's count
        rep = _chains.card_reps(prof)
        for c in _chains.chain_cases(prof):
            if rep.get(c["id"], c["id"]) == c["id"]:
                out.setdefault((1, f"{c['chain_spec']['part']}@units"), []).append(c["id"])
    if prof.get("scores"):
        # the points board: every ladder set is a stratum of its own
        for key, seq in _r._ladder_sets(prof).items():
            for st_ in seq:
                out.setdefault((1 + st_["n"], key), []).extend(
                    i for i in st_["cases"] if allowed is None or i in allowed)
    elif _tiers.enabled(prof):
        for tier in _tiers.TIERS:
            for area, cats in _tiers.tier_lists(prof, tier).items():
                for ids in cats.values():
                    out.setdefault((tier, area), []).extend(
                        i for i in ids if allowed is None or i in allowed)
    return {k: sorted(set(v)) for k, v in out.items() if v}


def draws(st: dict[tuple[int, str], list[str]], n: int = RESAMPLES,
          seed: int = SEED, per_stratum: bool = False) -> list[dict[str, list[int]]]:
    """``n`` resamples: each is {case id: [one repeat-draw seed per copy]}
    over every stratum (a stratum of k cases draws k ids with replacement;
    each drawn copy carries a seed that picks its repeats). ``per_stratum=False`` (the default) is the legacy
    single shared stream, bit for bit (the 4.1 board); a 4.5 render passes :func:`per_stratum` of its profile."""
    if not per_stratum:
        rnd = random.Random(seed)
        out = []
        ks = sorted(st)
        for _ in range(n):
            draw: dict[str, list[int]] = {}
            for k in ks:
                ids = st[k]
                for _ in ids:
                    cid = ids[rnd.randrange(len(ids))]
                    draw.setdefault(cid, []).append(rnd.getrandbits(32))
            out.append(draw)
        return out
    # one seeded stream per stratum (tier, name): a pack stratum, or an id added to another stratum, never
    # shifts the numbers any other stratum draws. Each stratum draws all n resamples, then they are
    # assembled per index in sorted-key order. Prefix-stable in n.
    per: list[list[list[tuple[str, int]]]] = []
    for k in sorted(st):
        ids = st[k]
        if not ids:
            continue
        rnd = random.Random(stratum_seed(seed, k))
        per.append([[(ids[rnd.randrange(len(ids))], rnd.getrandbits(32)) for _ in ids] for _ in range(n)])
    out = []
    for i in range(n):
        draw: dict[str, list[int]] = {}
        for s_ in per:
            for cid, sd in s_[i]:
                draw.setdefault(cid, []).append(sd)
        out.append(draw)
    return out


def per_stratum(prof) -> bool:
    """The stream mode of a render: per-stratum streams for a profile with the 4.5 score tree (``segments45``),
    the legacy shared stream for everything else (the 4.1 ``bench`` board stays byte-identical)."""
    return bool((prof or {}).get("segments45"))


def stratum_seed(seed: int, key) -> int:
    """The stream seed of one stratum (or one named unit): sha256 of ``seed|tier|name``."""
    tier, name = key if isinstance(key, tuple) else ("", key)
    return int(hashlib.sha256(f"{seed}|{tier}|{name}".encode()).hexdigest()[:16], 16)


def identity_draw(st: dict[tuple[int, str], list[str]]) -> dict[str, list[None]]:
    """Every case once, its repeats as observed (the point estimate)."""
    return {cid: [None] for ids in st.values() for cid in ids}


def resample_rows(rows: list[dict], draw: dict, stratified: set[str],
                  two_level: bool = True) -> list[dict]:
    """The rows of one resample. A case drawn k times contributes k copies
    (copy j tagged ``_boot_k = j``, so per-case aggregates — code bank
    tasks, deep-RP cases — count it k times). With ``two_level`` each copy
    also resamples its repeats with replacement from its seed: repeat slot
    i takes the rows of a random observed repeat (tagged ``_boot_r = i``,
    the original ``repeat`` kept so a cached per-row score stays valid; a
    session's turns travel with their repeat). A copy seed of None keeps the
    observed repeats. Rows of cases outside every stratum (perf) pass
    through unchanged. ``draw`` values may also be plain counts (int)."""
    by_case: dict[str, list[dict]] = {}
    out = []
    for r in rows:
        cid = r.get("case_id")
        if cid not in stratified:
            out.append(r)
        else:
            by_case.setdefault(cid, []).append(r)
    for cid, crow in by_case.items():
        copies = draw.get(cid, 0)
        if isinstance(copies, int):
            copies = [None] * copies
        reps = sorted({r.get("repeat") for r in crow}, key=lambda x: (x is None, x or 0))
        by_rep: dict = {}
        for r in crow:
            by_rep.setdefault(r.get("repeat"), []).append(r)
        for j, cseed in enumerate(copies):
            if cseed is None or not two_level or len(reps) < 2:
                chosen = list(enumerate(reps))
                resampled = False
            else:
                rr = random.Random(cseed)
                chosen = [(i, reps[rr.randrange(len(reps))]) for i in range(len(reps))]
                resampled = True
            for i, rep in chosen:
                for r in by_rep[rep]:
                    if j == 0 and not resampled:
                        out.append(r)
                        continue
                    nr = dict(r)
                    if j:
                        nr["_boot_k"] = j
                    if resampled:
                        nr["_boot_r"] = i
                    out.append(nr)
    return out


# ----------------------------------------------------------- per model

def point(card: dict, prof: dict | None = None) -> dict:
    """Raw values from a (tier) scorecard: {category: P (0-200), "<cat>/<part>":
    P of the sub-score's standard share (0-100), "overall": the card total}."""
    from . import tiers as _tiers
    p = {a: card.get(_tiers.group_of(prof, a)) for a in areas(prof)}
    for score, parts in (card.get("parts") or {}).items():
        for pk, v in parts.items():
            p[f"{score}/{pk}"] = v
    p["overall"] = card.get("total")
    p["_units"] = card.get("units")
    return p


def display(p: dict, prof: dict | None) -> dict:
    """Headline values from raw ones: categories -> S, sub-scores -> points
    (share x max), overall -> sum of the in-total S (``overall: sum``) or S
    of the mean P (``mean``)."""
    from . import tiers as _tiers
    if p.get("_units") == "points":
        # the points board: categories and sub-scores ARE points (ladder sets
        # add +1 each; no exponential map), Overall is already the sum
        return {k: p.get(k) for k in keys(prof) + ("overall",)}
    out = {a: scale(p.get(a)) for a in areas(prof)}
    for k, mx in part_max(prof).items():
        v = p.get(k)
        out[k] = None if v is None else v / 100.0 * mx
    if overall_mode(prof) == "sum":
        vals = [out.get(k) for k in _tiers.total_keys(prof)]
        out["overall"] = None if (not vals or any(v is None for v in vals)) else sum(vals)
    else:
        out["overall"] = scale(p.get("overall"))
    return out


def boot_model(rows_by_tier: dict[int, list[dict]], label: str, cfg: dict | None,
               meta: dict | None, era: dict | None, prof: dict, sc: dict,
               st: dict, mults: list[dict], two_level: bool = True,
               precision: dict | None = None) -> dict:
    """Headline samples per key (headline.display) and the pack-gate pass
    counts for one model. ``precision`` (lane-j, :func:`model_precision`) adds the measured judge term to judged
    parts and the run-to-run excess to every key it names; without it the samples are exactly as before."""
    from . import report as _r
    stratified = {i for ids in st.values() for i in ids}
    samples = {a: [] for a in keys(prof) + ("overall",)}
    base = {a: [] for a in samples} if precision else None
    gate_pass: dict[str, int] = {}
    qsd = question_sds(prof)
    # independent per model (a label-keyed stream): the question x model part of a shared question
    # does not cancel in a paired difference, so it is never drawn the same for two models
    qrnd = random.Random(f"{SEED}:{label}") if qsd else None
    jsd = {k: v for k, v in ((precision or {}).get("judge_sd") or {}).items() if v}
    jrnd = random.Random(f"{SEED}:judge:{label}") if jsd else None
    with _r.boot_mode():
        for draw in mults:
            _r.boot_set_mult({cid: (c if isinstance(c, int) else len(c)) for cid, c in draw.items()})
            by_t = {t: resample_rows(rows_by_tier.get(t) or [], draw, stratified, two_level)
                    for t in (1, 2, 3)}
            s = _r.stats_from_tier_rows(label, cfg, prof, by_t, meta, era)
            card = _r.tier_scorecard(s, sc, prof)
            v = display(point(card, prof), prof)
            if qsd:
                _add_question_noise(v, card, prof, qsd, qrnd)
            if base is not None:
                for a in base:
                    base[a].append(v.get(a))
            if jsd:
                _add_question_noise(v, card, prof, jsd, jrnd)
            for a in samples:
                samples[a].append(v.get(a))
            for area, e in (card.get("tiers") or {}).items():
                st2 = (e.get("state") or {}).get(2)
                if st2 in ("scored", "pending", "na_ctx"):
                    gate_pass[area] = gate_pass.get(area, 0) + 1
            for cat, parts in (card.get("ladder") or {}).items():
                for pk, det in parts.items():
                    if det.get("sets") and det["sets"][0]["state"] != "locked":
                        k = f"{cat}/{pk}"
                        gate_pass[k] = gate_pass.get(k, 0) + 1
    out = {"samples": samples, "gate_pass": gate_pass, "n": len(mults)}
    if precision:
        out["samples_items"] = base
        out["precision"] = _add_run_excess(samples, base, precision, label)
    return out


# ----------------------------------------------------------- lane-j: judge and run-to-run terms
#: z of the two-sided 90% interval (the margins' level)
Z90 = 1.6448536269514722


def _sd(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5


def _add_run_excess(samples: dict, base: dict, precision: dict, label: str) -> dict:
    """Run-to-run term: a replicate whole run varies what one run's bootstrap cannot (the same items, a new
    draw of every generation and judge call). Each key's run-to-run SD (points) is compared with its own
    within-run spread (items + repeats); only the EXCESS variance is drawn into the samples, so the margin is
    the larger of the two, never their double count (REVIEW-HOLISTIC finding 5). Returns the components."""
    rsd = (precision or {}).get("run_sd") or {}
    rnd = random.Random(f"{SEED}:run:{label}")
    comp = {}
    for k in samples:
        b = _sd(base.get(k) or [])
        r = rsd.get(k)
        comp[k] = {"items_repeats_sd": b, "run_sd": r, "run_source": (precision.get("run_source") or {}).get(k),
                   "judge_sd": (precision.get("judge_pts") or {}).get(k),
                   "judge_source": (precision.get("judge_source") or {}).get(k)}
        if r is None or b is None or r <= b:
            continue
        ex = (r * r - b * b) ** 0.5
        samples[k] = [None if v is None else v + rnd.gauss(0.0, ex) for v in samples[k]]
    return comp


def model_precision(label: str, prof: dict | None, marks: dict | None, runs: dict | None) -> dict | None:
    """The measured precision inputs of one model (None = nothing measured):
    ``judge_sd`` {part: share sd} for _add_question_noise (judged parts; the model's own measurement, else the
    part's pooled one), ``judge_pts`` {key: points} (parts, their score and Overall, independent parts in
    quadrature), ``run_sd`` {key: points} (the model's own replicate SD with at least two runs, else the pooled
    SD of the models that have them) and the source of each term."""
    from . import tiers as _tiers
    mx = part_max(prof)
    jsd, jsrc = {}, {}
    for part, e in ((marks or {}).get("parts") or {}).items():
        if part not in mx:
            continue
        own = (e.get("judge_sd") or {}).get(label)
        v = own if own is not None else e.get("judge_sd_pooled")
        if v:
            jsd[part] = float(v)
            jsrc[part] = f"measured ({e.get('reader') or 'second reader'})" + ("" if own is not None else ", pooled")
    jpts = {k: v * mx[k] for k, v in jsd.items()}
    tot = set(_tiers.total_keys(prof)) if prof else set()
    sec2: dict[str, float] = {}
    for k, v in jpts.items():
        sec2[k.split("/", 1)[0]] = sec2.get(k.split("/", 1)[0], 0.0) + v * v
    for sec, v2 in sec2.items():
        jpts[sec] = v2 ** 0.5
        jsrc[sec] = "measured (its judged parts)"
    ov2 = sum(v2 for sec, v2 in sec2.items() if sec in tot)
    if ov2:
        jpts["overall"], jsrc["overall"] = ov2 ** 0.5, "measured (its judged parts)"
    rsd, rsrc = {}, {}
    r = runs or {}
    own = (r.get("by_model") or {}).get(label) or {}
    n_own = int((r.get("runs") or {}).get(label) or 0)
    for k, v in (r.get("pooled") or {}).items():
        if v is not None:
            rsd[k], rsrc[k] = float(v), f"pooled ({r.get('pooled_models', '?')} models)"
    if n_own >= 2:
        for k, v in own.items():
            if v is not None:
                rsd[k], rsrc[k] = float(v), f"own ({n_own} runs)"
    if not jsd and not rsd:
        return None
    return {"judge_sd": jsd, "judge_pts": jpts, "judge_source": jsrc, "run_sd": rsd, "run_source": rsrc}


def precision_block(boot: dict, key: str, level: float = LEVEL) -> dict | None:
    """report.json's margin components for one key (points, half-widths at ``level``): items and repeats (the
    bootstrap), judge, run-to-run, and the printed total = sqrt(max(items, run)^2 + judge^2)."""
    comp = ((boot or {}).get("precision") or {}).get(key)
    if comp is None:
        return None
    lo, hi = interval((boot.get("samples_items") or {}).get(key) or [], level)
    ir = None if lo is None else (hi - lo) / 2.0
    z = Z90 if abs(level - 0.90) < 1e-9 else _z(level)
    j = None if comp.get("judge_sd") is None else z * comp["judge_sd"]
    rr = None if comp.get("run_sd") is None else z * comp["run_sd"]
    gen = max(x for x in (ir, rr, 0.0) if x is not None)
    tot = (gen * gen + (j or 0.0) ** 2) ** 0.5
    return {"items_repeats": _r3(ir), "judge": _r3(j), "judge_source": comp.get("judge_source"),
            "run_to_run": _r3(rr), "run_source": comp.get("run_source"), "combined": _r3(tot),
            "rule": "sqrt(max(items_repeats, run_to_run)^2 + judge^2)"}


def _r3(x):
    return None if x is None else round(x, 3)


def _z(level: float) -> float:
    from statistics import NormalDist
    return NormalDist().inv_cdf(0.5 + level / 2.0)


def question_sds(prof: dict | None) -> dict[str, float]:
    """{"<score>/<part>": sd} for the parts that declare ``question_sd`` (a share, 0-1): the
    spread between questions of the kind the part samples, which a part resting on one or a few
    stored questions cannot measure from its own rows (five repeats of one program measure the
    model's repeat noise only). The bootstrap adds it to the part in every resample."""
    out = {}
    for key, sec in ((prof or {}).get("scores") or {}).items():
        for pk, p in ((sec or {}).get("parts") or {}).items():
            if not isinstance(p, dict):
                continue
            # judge_sd (4.5 adult page, lead 2026-11-14): the judge's repeat spread on the part's share (two
            # reads of the same reply disagree by this much); it joins the question spread as independent
            q, j = float(p.get("question_sd") or 0), float(p.get("judge_sd") or 0)
            if q or j:
                out[f"{key}/{pk}"] = (q * q + j * j) ** 0.5
    return out


def _no_scaling(prof: dict | None) -> bool:
    from . import report as _r
    return _r.no_scaling(prof)


def _add_question_noise(v: dict, card: dict, prof: dict | None, qsd: dict[str, float],
                        rnd: random.Random) -> None:
    """One resample's question draw: part += z x sd x max; its score moves by the same points
    times the score's scale-up over pending parts (standard / sum of measured part points), and
    an in-total score moves Overall. Ladder gates are not re-decided on it."""
    from . import tiers as _tiers
    mx = part_max(prof)
    tot = set(_tiers.total_keys(prof)) if prof else set()
    for k, sd in qsd.items():
        if v.get(k) is None or k not in mx:
            continue
        d = rnd.gauss(0.0, sd) * mx[k]
        v[k] += d
        sec = k.split("/", 1)[0]
        if v.get(sec) is None:
            continue
        sub = (card.get("subscores") or {}).get(sec) or {}
        t1 = (card.get("t1") or {}).get(_tiers.group_of(prof, sec))
        std = sub.get("standard")
        f = (t1 / std) if t1 is not None and std else 1.0
        if _no_scaling(prof):
            f = 1.0     # rc4 (pending_scaling: none): a score is never scaled, so neither is its margin draw
        v[sec] += d * f
        if sec in tot and v.get("overall") is not None:
            v["overall"] += d * f


def part_units(card: dict) -> dict:
    """{part key: {zeroed, of}} for every part whose scorer kept a cut record under the cut-is-zero rule (the record
    carries ``zeroed``), clean parts included: the denominator the board's runaway count needs (segments45). Empty for
    a card scored under the older rules."""
    return {f"{cat}/{pk}": {"zeroed": int(det["cut"].get("zeroed") or 0), "of": int(det["cut"].get("of") or 0)}
            for cat, parts in (card.get("ladder") or {}).items()
            for pk, det in parts.items() if "zeroed" in (det.get("cut") or {})}


def summarize(card: dict, boot: dict | None, prof: dict | None,
              level: float = LEVEL) -> dict:
    """The headline block stored in stats[label]["headline"]: raw ``P``,
    ``S`` (categories + overall, one decimal), ``pts`` (sub-score points),
    ``m`` (± on the same scale), ``interval`` and ``near_gate``."""
    from . import tiers as _tiers
    p = point(card, prof)
    v = display(p, prof)
    # step 8 (review A F3/F4): the old tree's replicate means are gone; a replicated 4.5 model is shown at the mean
    # of its runs on the board's own scale (report._replicate_means45)
    out = {"P": p, "S": {}, "pts": {}, "max": part_max(prof), "m": {}, "interval": {},
           "near_gate": [], "overall_mode": overall_mode(prof),
           # unrounded overall: the board's sort key
           "sort": v.get("overall"),
           # the standard-test (T1) percent per category, before any pack bonus
           "T1": {a: (card.get("t1") or {}).get(_tiers.group_of(prof, a)) for a in areas(prof)}}
    for a in keys(prof) + ("overall",):
        x = v.get(a)
        (out["pts"] if "/" in a else out["S"])[a] = None if x is None else round(x, 1)
        if boot and x is not None:
            sm = boot["samples"][a]
            out["m"][a] = margin(sm, level)
            lo, hi = interval(sm, level)
            out["interval"][a] = (round(lo, 2), round(hi, 2)) if lo is not None else None
            pb = precision_block(boot, a, level)
            if pb is not None:
                # lane-j: the printed margin never falls below its analytic combination (a judged part never
                # prints a margin smaller than its judge term, whatever the draws did)
                floor = round(pb["combined"], 1)
                if out["m"][a] is not None and floor > out["m"][a]:
                    out["m"][a] = floor
                pb["printed"] = out["m"][a]
                out.setdefault("precision", {})[a] = pb
        else:
            out["m"][a] = None
    out["maxed"] = card.get("maxed") or {}
    if card.get("measured_max") is not None:
        # rc4 (report.no_scaling): each score's measured maximum and its named pending points (points_cell)
        out["unscaled"] = {k: {"of": v, "pending": (card.get("pending_points") or {}).get(k) or []}
                           for k, v in card["measured_max"].items()}
        out["unvalidated"] = card.get("unvalidated") or {}
        out["provisional"] = list(card.get("provisional") or [])
    if card.get("overall_of") is not None:
        out["overall_of"] = card["overall_of"]          # report.rank_parts45: the board is short of its maximum
    if card.get("other_judge"):
        out["other_judge"] = dict(card["other_judge"])  # D13: parts placed by a judge other than the profile's
    if card.get("unranked_why"):
        # rc4: a model with rows missing is not ranked; its Overall says why (report.unranked_why)
        out["not_ranked"] = card["unranked_why"]
        if card.get("overall_measured"):
            out["overall_measured"] = card["overall_measured"]
    # 3.10 D3: rows a sub-score dropped (unparsable verdicts) — "partial"
    out["excluded"] = dict(card.get("excluded") or {})
    # categories with standard rows still missing (report.points_scorecard, S3)
    out["partial"] = list(card.get("partial") or [])
    out["reached"] = {f"{cat}/{pk}": det.get("reached", 0)
                      for cat, parts in (card.get("ladder") or {}).items()
                      for pk, det in parts.items()}
    # harness v2 (review B3): unlocked packs with no score yet, per sub-score
    out["unrun"] = dict(card.get("ladder_unrun") or {})
    # 4.5 routed: a pack-only part's element mean (report.points_scorecard), shown apart
    out["pack_mean"] = dict(card.get("pack_mean") or {})
    # 4.5: a case part with too many cut replies is "not measured" (report.case_part_rows): {key: cut share}
    # (a part the route cannot run carries its reason instead: report.route_cannot_run)
    out["not_measured"] = {f"{cat}/{pk}": ((det.get("ran_out") or {}).get("not_run")
                                           or (det.get("ran_out") or {}).get("share"))
                           for cat, parts in (card.get("ladder") or {}).items()
                           for pk, det in parts.items() if det.get("not_measured")}
    # R1 (fix round 2026-11-18): per part {cut, of, empty} (report.points_scorecard): "not measured (n of m replies cut)"
    cuts = {f"{cat}/{pk}": det["cut"] for cat, parts in (card.get("ladder") or {}).items()
            for pk, det in parts.items() if (det.get("cut") or {}).get("cut") or (det.get("cut") or {}).get("empty")
            or (det.get("cut") or {}).get("zeroed")}
    dnf = {f"{cat}/{pk}": det["did_not_finish"] for cat, parts in (card.get("ladder") or {}).items()
           for pk, det in parts.items() if det.get("did_not_finish")}
    if dnf:                      # absent unless the profile says cut_at_full_budget: zero and a reply did not finish
        out["did_not_finish"] = dnf
    if cuts:                     # absent when nothing was cut or empty (a 4.1 board's data stays byte-identical)
        out["cut"] = cuts
    units = part_units(card)
    if units:                    # 4.5 only: every part's {zeroed, of}, clean parts too (segments45.runaway45)
        out["units45"] = units
    if boot and prof and card.get("units") == "points":
        for cat, parts in (card.get("ladder") or {}).items():
            for pk, det in parts.items():
                if not det.get("sets"):
                    continue
                k = f"{cat}/{pk}"
                share = boot["gate_pass"].get(k, 0) / max(1, boot["n"])
                if NEAR_GATE[0] < share < NEAR_GATE[1]:
                    from . import ladder as _ladder
                    out["near_gate"].append({"area": k, "tier": 1, "pass_share": round(share, 2),
                                             "gate": 100 * _ladder.unlock_share(prof)})
    elif boot and prof:
        for area in areas(prof):
            if area not in _tiers.tier_lists(prof, 2):
                continue
            share = boot["gate_pass"].get(area, 0) / max(1, boot["n"])
            if NEAR_GATE[0] < share < NEAR_GATE[1]:
                out["near_gate"].append({"area": area, "tier": 2, "pass_share": round(share, 2),
                                         "gate": _tiers.gate(prof, 2, area)})
    return out


def paired(a: dict, b: dict, key: str = "overall", level: float = LEVEL) -> dict | None:
    """S_a - S_b over the shared resamples: {lo, hi, tied, n}."""
    sa, sb = a["samples"][key], b["samples"][key]
    diffs = [x - y for x, y in zip(sa, sb) if x is not None and y is not None]
    if not diffs:
        return None
    lo, hi = interval(diffs, level)
    return {"lo": lo, "hi": hi, "tied": lo <= 0.0 <= hi, "n": len(diffs)}


def rank_groups(ranked: list[str], boots: dict[str, dict], s_point: dict[str, float | None],
                key: str = "overall", level: float = LEVEL) -> tuple[dict[str, str], list[dict]]:
    """Rank labels ("1", "2=", ...) and the adjacent-pair readout over
    ``ranked`` (already in board order). A group is a chain of adjacent ties.
    Models without a score, or without a bootstrap, get "-"."""
    labels: dict[str, str] = {}
    pairs: list[dict] = []
    scored = [l for l in ranked if s_point.get(l) is not None and l in boots]
    group_start: dict[str, int] = {}
    for i, l in enumerate(scored):
        if i == 0:
            group_start[l] = 1
            continue
        prev = scored[i - 1]
        d = paired(boots[prev], boots[l], key, level)
        tied = bool(d and d["tied"])
        group_start[l] = group_start[prev] if tied else i + 1
        pairs.append({"a": prev, "b": l, "tied": tied, "level": level,
                      "diff": round((s_point[prev] or 0) - (s_point[l] or 0), 2),
                      "lo": None if not d else round(d["lo"], 2),
                      "hi": None if not d else round(d["hi"], 2)})
    sizes: dict[int, int] = {}
    for g in group_start.values():
        sizes[g] = sizes.get(g, 0) + 1
    for l in ranked:
        g = group_start.get(l)
        labels[l] = "-" if g is None else (f"{g}=" if sizes[g] > 1 else str(g))
    return labels, pairs


def readout(p: dict) -> str:
    sym = "≈" if p["tied"] else "beats"
    pct = round(100 * p.get("level", LEVEL))
    rng = ("" if p.get("lo") is None
           else f" (paired {pct}% interval {p['lo']:+.1f} to {p['hi']:+.1f})")
    return f"{p['a']} {sym} {p['b']}{rng}"


def gen_draws(st: dict, n: int, seed: int, per_stratum: bool = False) -> list[dict]:
    """Draws that keep every case once and resample only its repeats (moved here from report.py so the stamped
    module holds every variance-component draw). ``per_stratum=False`` = the legacy 41e3172 stream."""
    if not per_stratum:
        rnd = random.Random(seed + 7)
        ids = sorted({i for v in st.values() for i in v})
        return [{cid: [rnd.getrandbits(32)] for cid in ids} for _ in range(n)]
    ids = sorted({i for v in st.values() for i in v})
    per = {}
    for cid in ids:
        rnd = random.Random(stratum_seed(seed + 7, ("case", cid)))
        per[cid] = [rnd.getrandbits(32) for _ in range(n)]
    return [{cid: [per[cid][i]] for cid in ids} for i in range(n)]
