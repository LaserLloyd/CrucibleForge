"""The board table: one finished record per board model, added once, from which the board is put together.

A board render does two kinds of work. Most of it belongs to one model alone: its rows are filtered, scored and
bootstrapped (``report.board_stats``'s per-model loop and the row-reading steps of ``report._headline``). The rest
compares the models: ranks, rank intervals, ties, "clearly better", separation, the board medians, the pooled
run-to-run spread single-run models borrow. Before the table, every render did the first kind again for every model;
on a board of fifty models that was over an hour for one added row.

The table keeps the first kind. ``board add`` runs the full report's own code for the named models with a recorder
on (:class:`Session`, mode ``record``): it stores each model's state at the end of the per-model loop and the
result of every row-reading step after it, each under a key over that step's other inputs. ``board render`` runs the
same report code over every record with the recorder in ``replay`` mode: the per-model loop is taken from the
records, each row-reading step returns its stored result, and everything that compares models is computed afresh
by the report's own functions. No step has a second implementation, and a render never reads a stored row: a
model's rows are a stand-in that knows their number and refuses to be read (:class:`TableRows`).

Never silently wrong:
* a row-reading step whose other inputs differ from the ones the record was made with (a changed mark result, a
  changed config entry of that model, another profile) stops the render (:class:`TableStale`), naming the model
  and the step; ``board add`` of that model (or ``board rescore --all``) recomputes it;
* ``board status`` compares every record with the board's files: a model whose rows, meta, judge or reader store
  or forfeits changed (re-judged, forfeited, re-run), a model with no record, a record with no model, and a record
  made by other scoring sources (``digestcache.scoring_fingerprint``) are listed. A later engine commit does not make
  a record stale: it is the record of what the model scored when it was tested. Only a deliberate
  ``board rescore`` recomputes.

A record is ``<results>/board-table/<audience>/<label>.json.gz`` (audience ``public-<profile>`` or
``private-<profile>``, as ``report --public`` and ``report`` render), written whole and replaced atomically.
"""
from __future__ import annotations

import contextlib
import gzip
import hashlib
import json
import math
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

FORMAT = 1
DIRNAME = "board-table"


class TableError(BaseException):
    """Base of the table's refusals. A BaseException on purpose: the report guards many optional steps with
    ``except Exception`` (a pack never breaks the standard numbers); a table refusal must stop the render instead of
    becoming one of those steps' error notes."""


class TableStale(TableError):
    """A row-reading step's inputs differ from the ones the model's record was made with."""


class TableMissing(TableError):
    """A model on the board has no record, or a record has no stored result for a step the render needs."""


class TableRowsRead(TableError):
    """Something tried to read a model's stored rows during a table render."""


def _replayed_error(name: str, msg: str) -> Exception:
    """The exception a step raised when its record was made, raised again on replay with the same type name and
    message (the report's guards print ``f"{type(e).__name__}: {e}"``)."""
    return type(name, (Exception,), {})(msg)


class TableRows:
    """Stands in for a model's rows during a table render: its length is known (``if rows:`` and ``len`` work),
    reading any row raises :class:`TableRowsRead`."""

    __slots__ = ("label", "n")

    def __init__(self, label: str, n: int):
        self.label, self.n = label, int(n)

    def __len__(self) -> int:
        return self.n

    def __bool__(self) -> bool:
        return self.n > 0

    def _refuse(self, *_a, **_k):
        raise TableRowsRead(f"{self.label}: a table render read the model's stored rows")

    __iter__ = __getitem__ = __contains__ = __reversed__ = _refuse

    def __repr__(self) -> str:
        return f"TableRows({self.label!r}, {self.n})"


# ---------------------------------------------------------------- a lossless JSON form of report values
_TAG = "__cf__"


def encode(x, _seen: dict | None = None, _ids: list | None = None):
    """``x`` as JSON-ready data that :func:`decode` turns back into an equal value of the same types: tuples, sets,
    dicts with non-string keys and shared references (the same dict or list reached twice) survive."""
    seen = {} if _seen is None else _seen
    ids = [0] if _ids is None else _ids
    if x is None or isinstance(x, (bool, int, str)):
        return x
    if isinstance(x, float):
        if math.isfinite(x):
            return x
        return {_TAG: "x", "v": repr(x)}
    if isinstance(x, (dict, list)):
        k = id(x)
        if k in seen:
            return {_TAG: "r", "i": seen[k][0]}
        ids[0] += 1
        seen[k] = (ids[0], x)                       # keep x alive so its id is not reused during this pass
        n = ids[0]
        if isinstance(x, list):
            return {_TAG: "l", "i": n, "v": [encode(v, seen, ids) for v in x]}
        if all(isinstance(kk, str) for kk in x) and _TAG not in x:
            return {_TAG: "m", "i": n, "v": {kk: encode(v, seen, ids) for kk, v in x.items()}}
        return {_TAG: "d", "i": n, "v": [[encode(kk, seen, ids), encode(v, seen, ids)] for kk, v in x.items()]}
    if isinstance(x, tuple):
        return {_TAG: "t", "v": [encode(v, seen, ids) for v in x]}
    if isinstance(x, (set, frozenset)):
        items = [encode(v, seen, ids) for v in x]
        items.sort(key=lambda v: json.dumps(v, sort_keys=True))
        return {_TAG: "s" if isinstance(x, set) else "f", "v": items}
    raise TypeError(f"board table: cannot store a value of type {type(x).__name__}")


def decode(x, _refs: dict | None = None):
    refs = {} if _refs is None else _refs
    if not isinstance(x, (dict, list)):
        return x
    if isinstance(x, list):                         # only inside "v" of a tagged node
        return [decode(v, refs) for v in x]
    t = x.get(_TAG)
    if t == "r":
        return refs[x["i"]]
    if t == "l":
        out: list = []
        refs[x["i"]] = out
        out.extend(decode(v, refs) for v in x["v"])
        return out
    if t == "m":
        out_m: dict = {}
        refs[x["i"]] = out_m
        for kk, v in x["v"].items():
            out_m[kk] = decode(v, refs)
        return out_m
    if t == "d":
        out_d: dict = {}
        refs[x["i"]] = out_d
        for kk, v in x["v"]:
            out_d[decode(kk, refs)] = decode(v, refs)
        return out_d
    if t == "t":
        return tuple(decode(v, refs) for v in x["v"])
    if t == "s":
        return {decode(v, refs) for v in x["v"]}
    if t == "f":
        return frozenset(decode(v, refs) for v in x["v"])
    if t == "x":
        return float(x["v"])
    raise ValueError(f"board table: unknown stored node {t!r}")


# ---------------------------------------------------------------- keys
class _NoKey(Exception):
    pass


def _canon(h, x, memo: dict, legacy: bool = False) -> None:
    """Feed ``x`` into ``h`` in a form that does not depend on the process (set and dict order, string hashing).
    A container seen before in this pass (the shared draws, the profile) is hashed once and referenced by digest."""
    if x is None or isinstance(x, (bool, int, float, str, bytes)):
        h.update(f"{type(x).__name__}\0{x!r}\0".encode())
        return
    if isinstance(x, TableRows):
        h.update(f"rows\0{x.label}\0{x.n}\0".encode())
        return
    k = id(x)
    d = memo.get(k)
    if d is None:
        sub = hashlib.sha256()
        if isinstance(x, dict):
            items = []
            for kk, vv in x.items():
                if kk == "_path" and not legacy:
                    continue        # where a config or profile was loaded from, never its content: a table moves
                kh = hashlib.sha256()
                _canon(kh, kk, memo, legacy)
                items.append((kh.hexdigest(), vv))
            items.sort(key=lambda t: t[0])
            sub.update(f"dict\0{len(items)}\0".encode())
            for kd, vv in items:
                sub.update(kd.encode())
                _canon(sub, vv, memo, legacy)
        elif isinstance(x, (list, tuple)):
            sub.update(f"{type(x).__name__}\0{len(x)}\0".encode())
            for v in x:
                _canon(sub, v, memo, legacy)
        elif isinstance(x, (set, frozenset)):
            hs = []
            for v in x:
                vh = hashlib.sha256()
                _canon(vh, v, memo, legacy)
                hs.append(vh.hexdigest())
            sub.update(f"set\0{len(hs)}\0{''.join(sorted(hs))}".encode())
        else:
            raise _NoKey(type(x).__name__)
        d = sub.hexdigest()
        memo[k] = d
        memo[("keep", k)] = x
    h.update(d.encode())


def digest(x, memo: dict | None = None, legacy: bool = False) -> str:
    """``legacy``: the key the first board-table commit made, which also hashed where a profile was loaded from;
    replay accepts it so a table made before the change still renders from the checkout that made it."""
    h = hashlib.sha256()
    try:
        _canon(h, x, {} if memo is None else memo, legacy)
    except _NoKey as e:
        raise TypeError(f"board table: cannot key a value of type {e}") from None
    return h.hexdigest()[:32]


def cfg_view(cfg, label):
    """The part of the loaded config one model's work reads: every top-level key except ``models`` and
    ``providers``, the model entries named ``label`` and the provider entries those name (measured on the
    fast-board branch: a model's work reads its own entry and provider, the non-model keys, and of every other model
    entry only its name). Queueing a model or stamping another model's settings leaves it unchanged."""
    if not isinstance(cfg, dict):
        return cfg
    out = {k: v for k, v in cfg.items() if k not in ("models", "providers", "_path")}
    own: list = []
    if "models" in cfg:
        ms = cfg["models"]
        if isinstance(ms, list):
            own = [m for m in ms if isinstance(m, dict) and m.get("name") == label]
            out["models"] = own
        else:
            out["models"] = ms
    if "providers" in cfg:
        pv = cfg["providers"]
        if isinstance(pv, dict):
            names = {m.get("provider") for m in own}
            out["providers"] = {k: v for k, v in pv.items() if k in names}
        else:
            out["providers"] = pv
    return out


# ---------------------------------------------------------------- what a record was made from
def _sha_file(p: Path) -> str:
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()
    except FileNotFoundError:
        return "absent"


def model_files(results: Path, label: str) -> dict[str, Path]:
    """The board files that belong to one model."""
    return {"rows": results / f"transcripts_{label}.jsonl", "meta": results / f"meta_{label}.json",
            "judge": results / "judge45" / f"{label}.jsonl", "readers": results / "readers45" / f"{label}.jsonl"}


def board_files(results: Path) -> dict[str, Path]:
    """Board-level files a model's row-reading steps read (mark results); in every step key and in the stamp."""
    return {"marks": results / "marks45.json"}


def input_hashes(results: Path, label: str, cfg) -> dict[str, str]:
    """Content hashes of everything of this model a record is made from: its files, its forfeit records, its part of
    the config. A difference from the record's own = the model was re-judged, forfeited, re-run or re-configured."""
    out = {k: _sha_file(p) for k, p in model_files(results, label).items()}
    from . import forfeit45
    try:
        recs = forfeit45.records_for(label)
        out["forfeits"] = digest([recs[k] for k in sorted(recs, key=lambda k: (str(k[0]),
                                                                              k[1] if k[1] is not None else -1))])
    except Exception as e:  # noqa: BLE001 - an unreadable forfeit file is a difference, never a silent pass
        out["forfeits"] = f"error:{type(e).__name__}"
    out["config"] = digest(cfg_view(cfg, label))
    return out


def board_hashes(results: Path) -> dict[str, str]:
    return {k: _sha_file(p) for k, p in board_files(results).items()}


def engine_commit() -> str:
    from . import digestcache
    try:
        r = subprocess.run(["git", "-C", str(digestcache.ROOT), "rev-parse", "--short=12", "HEAD"],
                           capture_output=True, text=True, timeout=20)
        return r.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


# ---------------------------------------------------------------- the recorder
class Session:
    """Record or replay the per-model work of one render. ``mode`` is ``record`` or ``replay``.

    record: :meth:`put_entry` keeps each model's per-model state, :meth:`call` runs each row-reading step and keeps
    its result under the key of its other inputs. replay: :meth:`entry` and :meth:`call` hand them back; a key that
    differs raises :class:`TableStale`."""

    def __init__(self, mode: str, results: Path, records: dict | None = None):
        assert mode in ("record", "replay")
        self.mode, self.results = mode, Path(results)
        self.records: dict = records or {}          # label -> record (replay: decoded, read-only)
        self.calls: dict = {}                       # label -> {step: {"key", "value"}}   (record)
        self.entries: dict = {}                     # label -> encoded entry                (record)
        self.memo: dict = {}                        # shared digest memo of this pass
        self.legacy_memo: dict = {}                 # the same for the legacy key (see :func:`digest`)
        self._board = None

    def board_key(self) -> str:
        if self._board is None:
            self._board = digest(board_hashes(self.results))
        return self._board

    def key(self, parts) -> str:
        return digest((self.board_key(), parts), self.memo)

    # per-model state at the end of the loop
    def put_entry(self, label: str, kind: str, payload) -> None:
        self.entries[label] = {"kind": kind, "payload": encode(payload)}

    def entry(self, label: str) -> tuple[str, object]:
        rec = self.records.get(label)
        if rec is None:
            raise TableMissing(f"{label}: no record in the board table (board add {label})")
        return rec["entry"]["kind"], decode(rec["entry"]["payload"])

    # row-reading steps
    def call(self, label: str, step: str, parts, fn):
        k = self.key(parts)
        if self.mode == "record":
            try:
                v = fn()
            except Exception as e:  # noqa: BLE001 - recorded, then raised as before (the caller's guard decides)
                self.calls.setdefault(label, {})[step] = {"key": k, "raised": [type(e).__name__, str(e)]}
                raise
            self.calls.setdefault(label, {})[step] = {"key": k, "value": encode(v)}
            return v
        rec = self.records.get(label)
        got = ((rec or {}).get("calls") or {}).get(step)
        if got is None:
            raise TableMissing(f"{label}: the record holds no result for step {step!r} "
                               f"(made by another engine or for another board; board add {label})")
        if got["key"] != k and got["key"] != digest((self.board_key(), parts), self.legacy_memo, legacy=True):
            raise TableStale(f"{label}: step {step!r} has other inputs than when the record was made "
                             f"(a mark result, this model's config entry or the profile changed); "
                             f"board add {label} recomputes it")
        if "raised" in got:
            raise _replayed_error(*got["raised"])
        return decode(got["value"])

    def has(self, label: str, step: str) -> bool:
        return step in (((self.records.get(label) or {}).get("calls")) or {})

    @property
    def replay(self) -> bool:
        return self.mode == "replay"


# ---------------------------------------------------------------- storage
def audience_name(public: bool, profile: str | None) -> str:
    return f"{'public' if public else 'private'}-{profile or 'default'}"


def table_dir(results: Path, audience: str) -> Path:
    return Path(results) / DIRNAME / audience


def _safe(label: str) -> str:
    if not label or "/" in label or label.startswith(".") or "\0" in label:
        raise ValueError(f"board table: unusable label {label!r}")
    return label


def record_path(results: Path, audience: str, label: str) -> Path:
    return table_dir(results, audience) / f"{_safe(label)}.json.gz"


def write_record(results: Path, audience: str, rec: dict) -> Path:
    p = record_path(results, audience, rec["label"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    data = json.dumps(rec, separators=(",", ":"), allow_nan=False).encode("utf-8")
    with open(tmp, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=6, mtime=0) as f:
        f.write(data)
    os.replace(tmp, p)
    return p


def read_record(p: Path) -> dict:
    with gzip.open(p, "rb") as f:
        rec = json.loads(f.read().decode("utf-8"))
    if rec.get("format") != FORMAT:
        raise TableMissing(f"{p.name}: record format {rec.get('format')} (this engine reads {FORMAT})")
    return rec


def load_table(results: Path, audience: str) -> dict[str, dict]:
    d = table_dir(results, audience)
    out = {}
    for p in sorted(d.glob("*.json.gz")) if d.is_dir() else []:
        rec = read_record(p)
        out[rec["label"]] = rec
    return out


def remove_record(results: Path, audience: str, label: str) -> bool:
    p = record_path(results, audience, label)
    with contextlib.suppress(FileNotFoundError):
        p.unlink()
        return True
    return False


def make_record(label: str, audience: str, profile: str | None, session: Session, cfg, extra: dict) -> dict:
    from . import digestcache
    return {
        "format": FORMAT, "label": label, "audience": audience, "profile": profile,
        "scoring_fingerprint": digestcache.scoring_fingerprint(), "engine_commit": engine_commit(),
        "computed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": input_hashes(session.results, label, cfg), "board_inputs": board_hashes(session.results),
        "entry": session.entries[label], "calls": session.calls.get(label, {}), **extra,
    }


def status_rows(results: Path, audience: str, cfg, board_labels: list[str]) -> list[dict]:
    """One line per record and per board model without one: label, state, stamp, and what differs."""
    from . import digestcache
    fp = digestcache.scoring_fingerprint()
    bh = board_hashes(results)
    table = load_table(results, audience)
    out = []
    for label in sorted(set(table) | set(board_labels)):
        rec = table.get(label)
        if rec is None:
            out.append({"label": label, "state": "missing", "why": ["on the board, no record"]})
            continue
        why = []
        if label not in board_labels:
            why.append("no longer on the board")
        else:
            now = input_hashes(results, label, cfg)
            why += [f"{k} changed" for k in sorted(set(now) | set(rec.get("inputs") or {}))
                    if now.get(k) != (rec.get("inputs") or {}).get(k)]
        why += [f"board {k} changed" for k in sorted(bh) if bh.get(k) != (rec.get("board_inputs") or {}).get(k)]
        stale_src = rec.get("scoring_fingerprint") != fp
        state = ("changed" if why else "current")
        out.append({"label": label, "state": state, "why": why, "other_scoring": stale_src,
                    "scoring_fingerprint": rec.get("scoring_fingerprint"), "engine_commit": rec.get("engine_commit"),
                    "computed_at": rec.get("computed_at"), "kind": (rec.get("entry") or {}).get("kind"),
                    "summary": rec.get("summary")})
    return out
