"""On-disk cache of generated-case identity digests (4.5, 2026-11-21).

``version._content_view`` stamps a generated case with ``gen.content_digest``, which renders the case: every process
that built the case table rendered every generated instance (about a minute, two with the Fixes pack). This module
keeps each digest on disk. A hit returns the stored value of ``gen.content_digest`` for exactly the same inputs; a
miss, an unreadable or damaged entry computes it with ``gen.content_digest`` and rewrites the entry (write then
rename, so concurrent processes never read half an entry).

The key covers every input of the render:
* the bytes of every file under the source dirs the families import or read (the whole engine package with its
  data, the case trees with the ladder banks and the private ladder, the 4.1 archive, the profiles, the code bank
  sources), hashed whole rather than hand-picked, plus the ladder / case dirs in use when one lies outside them;
* the case as handed in (its generator block with every field, its id and any loader keys), the release seed,
  the interpreter version and platform, and every ``CRUCIBLEFORGE_*`` setting.
Only a family that is a module file of the generator package is cached (a family registered at run time, as tests
do, is not). Inside a running test the cache is off unless ``CRUCIBLEFORGE_DIGEST_CACHE`` names a directory (tests
patch family internals that no file hash can see).
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import platform
import sys
import threading
from pathlib import Path

#: the cache directory; "off" disables it
ENV = "CRUCIBLEFORGE_DIGEST_CACHE"
#: settings that only say where run state lives and cannot change a case: left out of the key
#: (a per-test quarantine store otherwise turned every warmed entry into a miss)
_ENV_NOT_KEYED = frozenset({ENV, "CRUCIBLEFORGE_QUARANTINE"})
ROOT = Path(__file__).resolve().parent.parent
#: every tree a family imports or reads (relative to ROOT)
SOURCE_DIRS = ("crucibleforge", "cases", "archive", "profiles", "codebank_src")
_RECIPE = 1

_FILE_MEMO: dict = {}           # (path, mtime_ns, size) -> sha256 of the bytes
_PIN = threading.local()
_LOCK = threading.Lock()


def clear_memo() -> None:
    with _LOCK:
        _FILE_MEMO.clear()


def _user_cache() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Caches")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "crucibleforge" / "digests"


def cache_dir() -> Path | None:
    v = os.environ.get(ENV)
    if v:
        return None if v.strip().lower() == "off" else Path(v)
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return None
    return _user_cache()


# ---------------------------------------------------------------- the key
def _file_sha(p: Path) -> str:
    st = p.stat()
    k = (str(p), st.st_mtime_ns, st.st_size)
    h = _FILE_MEMO.get(k)
    if h is None:
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        with _LOCK:
            _FILE_MEMO[k] = h
    return h


def _walk(top: Path) -> list[Path]:
    """Every file under ``top``, following symlinked directories (a checkout may link cases/private or
    profiles/private to another tree; rglob would skip them), each real directory once."""
    out, seen = [], set()
    for d, dirs, names in os.walk(top, followlinks=True):
        real = os.path.realpath(d)
        if real in seen:
            dirs[:] = []
            continue
        seen.add(real)
        dirs.sort()
        out += [Path(d) / n for n in names if os.path.isfile(os.path.join(d, n))]
    return out


def _tree_into(h, top: Path, label: str) -> None:
    if not top.exists():
        h.update(f"{label}\0absent\0".encode())
        return
    files = sorted(p for p in _walk(top) if "__pycache__" not in p.relative_to(top).parts
                   and p.suffix not in (".pyc", ".tmp"))
    for p in files:
        h.update(f"{label}/{p.relative_to(top).as_posix()}\0{_file_sha(p)}\0".encode())


def _extra_dirs() -> list[Path]:
    from . import config, ladder
    return [Path(d) for d in (config.CASES_DIR, config.PRIVATE_CASES_DIR, ladder.LADDER_DIR, *ladder.roots())]


#: what scoring a stored row can read besides SOURCE_DIRS: the calibration data, the release scripts and the locked
#: dependency set. Only :func:`scoring_fingerprint` covers them (the boot cache and release45's step markers key on
#: it); a case render does not read them, so the digest key (:func:`source_fingerprint`) leaves them out.
SCORING_DIRS = ("calibration", "scripts")
SCORING_FILES = ("uv.lock", "pyproject.toml")
#: where results live is not part of the engine: a scoring fingerprint is the same for any board directory
#: (the cli sets CRUCIBLEFORGE_RESULTS to the --results path, which made every board path its own cache)
#: settings that never change a score: where results live, how many worker processes a render uses (the parallel and
#: the serial bootstrap give the same samples), and where the config file is (its CONTENT is keyed where it is read:
#: the board table's per-model config view, the release markers' narrowed config)
_ENV_NOT_SCORING = frozenset({"CRUCIBLEFORGE_RESULTS", "CRUCIBLEFORGE_REPORT_WORKERS", "CRUCIBLEFORGE_CONFIG"})


def _fingerprint(env_skip: frozenset) -> str:
    h = hashlib.sha256()
    root = Path(ROOT)
    for d in SOURCE_DIRS:
        _tree_into(h, root / d, d)
    covered = [(root / d).resolve() for d in SOURCE_DIRS]
    for d in _extra_dirs():
        r = d.resolve()
        h.update(f"dir\0{r.as_posix()}\0".encode())
        if not any(r == c or c in r.parents for c in covered):
            _tree_into(h, r, f"extra:{r.as_posix()}")
    h.update(f"py\0{sys.version}\0{platform.system()}\0{platform.machine()}\0".encode())
    for k in sorted(os.environ):
        if k.startswith("CRUCIBLEFORGE_") and k not in env_skip:
            h.update(f"env\0{k}\0{os.environ[k]}\0".encode())
    return h.hexdigest()


def source_fingerprint() -> str:
    pinned = getattr(_PIN, "fp", None)
    if pinned is not None:
        return pinned
    return _fingerprint(_ENV_NOT_KEYED)


def scoring_fingerprint() -> str:
    """Everything the scoring of stored rows can depend on in the engine checkout: the source trees and settings of
    :func:`source_fingerprint` plus ``calibration/**``, ``scripts/**``, ``uv.lock`` and ``pyproject.toml``; never
    where the results live (``CRUCIBLEFORGE_RESULTS``). Computed once inside :func:`pinned`."""
    pin = getattr(_PIN, "fp", None) is not None
    if pin and getattr(_PIN, "sfp", None) is not None:
        return _PIN.sfp
    h = hashlib.sha256()
    h.update(f"base\0{_fingerprint(_ENV_NOT_KEYED | _ENV_NOT_SCORING)}\0".encode())
    root = Path(ROOT)
    for d in SCORING_DIRS:
        _tree_into(h, root / d, d)
    for f in SCORING_FILES:
        p = root / f
        h.update(f"file\0{f}\0{_file_sha(p) if p.is_file() else 'absent'}\0".encode())
    out = h.hexdigest()
    if pin:
        _PIN.sfp = out
    return out


@contextlib.contextmanager
def pinned():
    """Inside the block the source fingerprint is computed once (one case table build)."""
    if getattr(_PIN, "fp", None) is not None:
        yield
        return
    _PIN.fp = source_fingerprint()
    _PIN.sfp = None
    try:
        yield
    finally:
        _PIN.fp = None
        _PIN.sfp = None


def _state(case: dict) -> dict:
    """The case as it stands, without rendering a lazy one (an unrendered lazy case and its rendered self have the
    same digest: the render's keys are overwritten by the digest's own render)."""
    return dict(dict.items(case))


def _cacheable_family(gen_type) -> bool:
    from . import gen as _gen
    try:
        fam = _gen.get(gen_type)
    except Exception:  # noqa: BLE001
        return False
    name = getattr(fam, "__name__", "")
    f = getattr(fam, "__file__", None)
    if not (name.startswith(_gen.__name__ + ".") and f and sys.modules.get(name) is fam):
        return False
    gdir = Path(_gen.__file__).resolve().parent
    return Path(f).resolve().parent == gdir


def entry_key(case: dict) -> str | None:
    """The cache key of ``case`` (None = not cacheable: an unregistered or run-time family)."""
    from . import gen as _gen
    try:
        g = dict.get(case, "generator")
        if not isinstance(g, dict) or not _cacheable_family(g.get("type")):
            return None
        blob = json.dumps({"recipe": _RECIPE, "src": source_fingerprint(), "seed": _gen.release_seed(),
                           "case": _state(case)}, sort_keys=True, default=str)
    except Exception:  # noqa: BLE001 - no key: compute afresh
        return None
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def entry_path(key: str) -> Path | None:
    d = cache_dir()
    return None if d is None else d / key[:2] / f"{key}.json"


def _read(path: Path, key: str) -> str | None:
    try:
        e = json.loads(path.read_text(encoding="utf-8"))
        d = e.get("digest") if isinstance(e, dict) and e.get("key") == key else None
        if isinstance(d, str) and len(d) == 16 and all(ch in "0123456789abcdef" for ch in d):
            return d
    except Exception:  # noqa: BLE001 - absent, unreadable or damaged: recompute
        pass
    return None


def _write(path: Path, key: str, digest: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps({"key": key, "digest": digest}), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:  # noqa: BLE001 - an unwritable cache only costs the render next time
        with contextlib.suppress(Exception):
            tmp.unlink()


def digest(case: dict) -> str:
    """``gen.content_digest(case)``, from the cache when the same inputs were digested before."""
    from . import gen as _gen
    if cache_dir() is None:
        return _gen.content_digest(case)
    key = entry_key(case)
    path = entry_path(key) if key else None
    if path is None:
        return _gen.content_digest(case)
    hit = _read(path, key)
    if hit is not None:
        return hit
    d = _gen.content_digest(_state(case))
    _write(path, key, d)
    return d
