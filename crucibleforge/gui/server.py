"""HTTP server for the CrucibleForge GUI (stdlib only).

Endpoints (JSON unless noted):
  GET  /                      index.html
  GET  /static/<file>         app assets
  GET  /api/state             config path, providers, models, judge, cases, run status
  GET  /api/providers?refresh=1   liveness per provider (cached 30 s)
  GET  /api/discover?provider=X   model ids the provider serves
  GET  /api/log?since=N       log lines after sequence N
  GET  /api/report            report.md (+ rendered html)
  GET  /api/report.json       report.json
  GET  /api/pairwise          pairwise.md
  GET  /api/rows?model=L[&case=ID][&failed=1][&slim=1]   transcript rows; slim: every row, without the long texts
  GET  /api/cases[?categories=a,b][&quick=1]    the questions; quick lists generated ones without building them
  POST /api/run               {models, categories, difficulty, smoke, fresh, samples,
                               judge, then_judge, then_report}
  POST /api/judge             {models, samples, force, judge}
  POST /api/report            {}
  POST /api/pairwise          {models, categories, judge}
  POST /api/stop              cooperative stop
  POST /api/models            add {name, provider, model_id, context_length, price_in, price_out, extra_body}
  POST /api/models/update     {name, enabled?, context_length?, price?, delete?}
  POST /api/providers         add/update {name, type, base_url, api_key_env, api_key, concurrency, headers}
  POST /api/providers/test    {name} → alive + first few model ids
  POST /api/judge-candidates  {candidates: [...]} replace list

Security: loopback binding needs no token unless --token, $CRUCIBLEFORGE_GUI_TOKEN or a
stored <data dir>/gui_token exists; any other
host REQUIRES a token (auto-generated when omitted). The token is presented
once as ?token= (sets an HttpOnly SameSite=Strict cookie) or as the
X-CrucibleForge-Token header. State-changing POSTs additionally require a
same-origin request (Sec-Fetch-Site / Origin) — fail closed.

The token can also be stored in <data dir>/gui_token (`crucibleforge gui token
show|rotate`) and reset from the filesystem with a RESET_LOGIN sentinel file
read once at start (accounts.py). No HTTP endpoint touches either: the token
can only be changed by someone who can run a command or write a file on the
machine.
"""
from __future__ import annotations

import collections
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import accounts
from .. import config as cfgmod
from ..config import ConfigError, load_cases, load_config, resolve_models, save_config
from .markdown import md_to_html

log = logging.getLogger("crucibleforge.gui")
STATIC_DIR = Path(__file__).parent / "static"
LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
#: the page's own files only, never inside another site's frame (inline style attributes are used, inline script is not)
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
_TOKEN_IN_URL = re.compile(r"([?&]token=)[^&\s]*")


# ------------------------------------------------------------ log capture

class _RingLog(logging.Handler):
    def __init__(self, maxlen=5000):
        super().__init__()
        self.buf: collections.deque = collections.deque(maxlen=maxlen)
        self.seq = 0
        # NOTE: logging.Handler owns ``self.lock`` (an RLock taken by handle());
        # a separate name avoids shadowing it with a non-reentrant lock.
        self._buflock = threading.Lock()
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s",
                                            "%H:%M:%S"))

    def emit(self, record):
        try:
            line = self.format(record)
        except Exception:
            return
        with self._buflock:
            self.seq += 1
            self.buf.append((self.seq, line))

    def since(self, n: int) -> tuple[int, list[str]]:
        with self._buflock:
            lines = [l for s, l in self.buf if s > n]
            return self.seq, lines


RING = _RingLog()


# --------------------------------------------------------------- job state

class Job:
    def __init__(self):
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.kind: str | None = None
        self.started: float | None = None
        self.finished: float | None = None
        self.error: str | None = None
        self.result = None
        self.stop_event = threading.Event()

    def running(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def status(self) -> dict:
        return {"running": self.running(), "kind": self.kind,
                "started": self.started, "finished": self.finished,
                "error": self.error, "result": self.result, "stopped": self.stop_event.is_set()}

    def start(self, kind: str, fn):
        with self.lock:
            if self.running():
                raise RuntimeError(f"a {self.kind} job is already running")
            self.kind, self.started, self.finished = kind, time.time(), None
            self.error, self.result = None, None
            self.stop_event.clear()

            def _wrap():
                try:
                    self.result = fn()
                except SystemExit as e:  # runner uses SystemExit for hard aborts
                    self.error = str(e) or "aborted"
                    log.error("%s aborted: %s", kind, self.error)
                except Exception as e:  # noqa: BLE001
                    self.error = f"{type(e).__name__}: {e}"
                    log.error("%s failed: %s\n%s", kind, e, traceback.format_exc())
                finally:
                    self.finished = time.time()

            self.thread = threading.Thread(target=_wrap, name=f"crucibleforge-{kind}", daemon=True)
            self.thread.start()


JOB = Job()


def start_writing_job(kind: str, fn) -> None:
    """Start a job that appends to the results folder, under the folder's write lock (writelock.py), as every writing
    CLI command does. Without it a GUI run beside a CLI run generated the same rows twice (a hosted model is paid
    twice), and on Windows two writers lose each other's rows."""
    from .. import writelock
    if JOB.running():
        raise RuntimeError(f"a {JOB.kind} job is already running")
    results = cfgmod.results_dir()
    try:
        lock = writelock.acquire(results, f"gui ({kind})")
    except writelock.ResultsBusy:
        try:
            holder = writelock.lock_path(results).read_text(encoding="utf-8").strip()[:200]
        except (OSError, UnicodeError):
            holder = ""
        raise RuntimeError("another CrucibleForge command is writing this results folder"
                           + (f" ({holder})" if holder else "")
                           + ". Wait for it to finish or stop it, then try again") from None

    def _locked():
        try:
            return fn()
        finally:
            writelock.release(lock)
    try:
        JOB.start(kind, _locked)
    except BaseException:
        writelock.release(lock)
        raise


class App:
    """Config + cached provider liveness, shared by request handlers."""

    def __init__(self, cfg_path: str | None, token: str | None, require_token: bool):
        self.cfg_path = cfg_path
        self.token = token
        self.require_token = require_token
        self.lock = threading.Lock()
        self._alive: dict[str, tuple[float, bool]] = {}
        self.cfg = load_config(cfg_path)

    def reload(self):
        with self.lock:
            from ..providers import clear_cache
            clear_cache()
            self.cfg = load_config(self.cfg_path)
            return self.cfg

    def save(self):
        try:
            with self.lock:
                save_config(self.cfg, self.cfg["_path"])    # validates first: a refused change is not written
        except ConfigError:
            self.reload()                                   # ... and does not stay in memory either
            raise
        return self.reload()

    def provider_alive(self, name: str, refresh: bool = False) -> bool:
        from ..providers import get_provider
        now = time.time()
        hit = self._alive.get(name)
        if hit and not refresh and now - hit[0] < 30:
            return hit[1]
        try:
            ok = get_provider(self.cfg, name).alive()
        except Exception:
            ok = False
        self._alive[name] = (now, ok)
        return ok

    # -------------------------------------------------------------- state
    def state(self) -> dict:
        cfg = self.cfg
        from ..providers import get_provider
        from ..version import revision
        provs = []
        for name, p in cfg["providers"].items():
            try:
                prov = get_provider(cfg, name)
                key_env = p.get("api_key_env")
                provs.append({"name": name, "type": prov.type, "base_url": prov.base_url,
                              "concurrency": prov.concurrency,
                              "concurrency_set": p.get("concurrency"),      # None = not in models.yaml
                              "api_key_env": key_env,
                              "key_set": bool(prov.api_key) if key_env else None,
                              "alive": self._alive.get(name, (0, None))[1]})
            except Exception as e:  # noqa: BLE001
                provs.append({"name": name, "error": str(e)})
        models = [{"name": m["name"], "provider": m["provider"], "model_id": m["model_id"],
                   "context_length": m.get("context_length"),
                   "enabled": m.get("enabled", True), "price": m.get("price"),
                   "tags": m.get("tags", []), "extra_body": m.get("extra_body")}
                  for m in cfg["models"]]
        cases = load_cases()
        by_cat: dict[str, dict] = {}
        for c in cases:     # dict.get: a generated bonus question is counted, not built (all of them take over a minute)
            d = by_cat.setdefault(c["category"], {"total": 0, "hard": 0, "smoke": 0})
            d["total"] += 1
            d["hard"] += dict.get(c, "difficulty") == "hard"
            d["smoke"] += bool(dict.get(c, "smoke"))
        results = cfgmod.results_dir()
        have = sorted(p.stem.removeprefix("transcripts_")
                      for p in results.glob("transcripts_*.jsonl"))
        from .. import chains
        from ..profiles import active_name, list_profiles, load_profile, profile_judge
        profs = []
        for name in list_profiles(cfg):
            try:
                pr = load_profile(name, cfg)
                # what a run asks: the profile's own list plus one entry per chain, as apply_profile adds them (it is
                # not called here: it also switches the process to that profile, under a run that may be going)
                asked = collections.Counter({k: len(v) for k, v in pr["cases"].items()})
                chained = chains.chain_cases(pr) if pr.get("chains") else []
                asked.update(c["category"] for c in chained)
                profs.append({"name": name, "description": pr.get("description", ""),
                              "n_cases": sum(len(v) for v in pr["cases"].values()),
                              "asked": dict(asked), "chains": len(chained), "judge": profile_judge(pr),
                              "categories": list(pr["cases"].keys())})
            except Exception as e:  # noqa: BLE001
                profs.append({"name": name, "description": f"invalid: {e}", "n_cases": 0})
        try:
            bench_judge = _bench_judge(cfg)[1]
        except ConfigError:
            bench_judge = None
        return {"config_path": cfg.get("_path"), "results_dir": str(results),
                "profiles": profs, "default_profile": active_name(cfg),
                "revision": revision(cfg), "providers": provs, "models": models,
                "judge": cfg["judge"], "bench_judge": bench_judge,
                "categories": cfgmod.CATEGORIES,
                "cases": by_cat, "n_cases": len(cases),
                "results_models": have,
                "report_exists": (results / "report.md").exists(),
                "job": JOB.status(),
                "legacy": bool(cfg.get("_upgraded_from_v2"))}


def _bench_judge(cfg: dict):
    """(cfg with the bench profile's budgets applied, the profile's judge).

    The same choice ``crucibleforge judge`` makes (``cli._apply_profile_arg``):
    the judge the bench profile names is the only one whose verdicts count on
    the board; ``judge.candidates`` is just the fallback walk."""
    from ..profiles import active_name, apply_profile, load_profile, profile_judge
    prof = load_profile(active_name(cfg), cfg)
    cfg2, _ = apply_profile(prof, cfg)
    return cfg2, profile_judge(prof)


# --------------------------------------------------------------- handler

def _json_bytes(obj) -> bytes:
    return json.dumps(obj, default=str).encode()


class Handler(BaseHTTPRequestHandler):
    app: App = None  # set by serve()
    server_version = "crucibleforge-gui/3"
    timeout = 60        # seconds one connection may keep a thread waiting for its request

    def log_message(self, fmt, *args):  # quiet access log → debug, never the ?token= of a first visit
        log.debug("http %s", _TOKEN_IN_URL.sub(r"\1[token]", fmt % args))

    # ---------------------------------------------------------- plumbing
    def _send(self, code: int, body: bytes, ctype="application/json; charset=utf-8",
              extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200, extra=None):
        self._send(code, _json_bytes(obj), extra=extra)

    def _err(self, code: int, msg: str):
        self._json({"error": msg}, code)

    def _cookie_token(self) -> str | None:
        raw = self.headers.get("Cookie", "")
        for part in raw.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "crucibleforge_token":
                return v
        return None

    def _authed(self, query: dict) -> bool:
        tok = self.app.token
        if not tok:
            return True
        cand = (self.headers.get("X-CrucibleForge-Token") or self._cookie_token()
                or (query.get("token") or [None])[0])
        # bytes: compare_digest raises on a non-ASCII str, which dropped the connection without an answer
        return bool(cand) and hmac.compare_digest(str(cand).encode("utf-8", "replace"), tok.encode("utf-8", "replace"))

    def _host_ok(self) -> bool:
        """DNS rebinding: a web page can point its own host name at 127.0.0.1, and its requests then count as
        same-origin here. With no token set that page could add a provider at its own address, name any environment
        variable as its key and have the key sent there. So without a token only this computer's own names are
        answered; with one, the page lacks the cookie and nothing more is needed."""
        if self.app.token:
            return True
        raw = (self.headers.get("Host") or "").strip()
        try:
            host = urlparse("//" + raw).hostname or ""
        except ValueError:
            return False
        return host in LOOPBACK_HOSTS

    def _refused(self) -> bool:
        if self._host_ok():
            return False
        self._err(403, "this address is not one of this computer's own names (127.0.0.1, localhost). To reach the "
                       "GUI under another name, set an access token: crucibleforge gui token rotate, then restart it")
        return True

    def _same_origin(self) -> bool:
        """State-changing requests must come from our own page (CSRF guard)."""
        sfs = self.headers.get("Sec-Fetch-Site")
        if sfs:
            return sfs in ("same-origin", "none")
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if origin:
            return urlparse(origin).netloc == host
        # non-browser client with the token header: allow
        return bool(self.headers.get("X-CrucibleForge-Token"))

    def _read_json(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 <= n <= 2_000_000:
            raise ValueError("body too large, or its length is not valid")
        raw = self.rfile.read(n) if n else b"{}"
        data = json.loads(raw or b"{}")
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        return data

    # ------------------------------------------------------------- routes
    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        path = u.path
        if self._refused():
            return None
        if path == "/" or path == "/index.html":
            if not self._authed(q):
                return self._send(401, b"<h1>401</h1><p>Open the URL printed by <code>crucibleforge gui</code> (it carries the access token), or read the token with <code>crucibleforge gui token show</code>.</p>",
                                  "text/html; charset=utf-8")
            if self.app.token and q.get("token"):
                # keep the token in the cookie only: the address bar, history and bookmarks get the plain address
                return self._send(303, b"", "text/plain; charset=utf-8", {
                    "Location": "/", "Set-Cookie": ("crucibleforge_token=" + self.app.token +
                                                    "; HttpOnly; SameSite=Strict; Path=/")})
            body = (STATIC_DIR / "index.html").read_bytes()
            return self._send(200, body, "text/html; charset=utf-8")
        if path.startswith("/static/"):
            name = os.path.basename(path)  # no traversal
            # the copy of ThemeForge, its optional parts one folder deeper; its records are not served
            folder = next((d for d in ("ui-theme", "ui-theme/parts") if path == f"/static/{d}/{name}"), None)
            shared = folder is not None
            f = (STATIC_DIR / folder if shared else STATIC_DIR) / name
            if not f.is_file() or (shared and f.suffix not in (".js", ".css", ".svg")):
                return self._err(404, "not found")
            ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
            return self._send(200, f.read_bytes(), ctype + ("; charset=utf-8" if ctype.startswith("text") or "javascript" in ctype else ""))
        if not path.startswith("/api/"):
            return self._err(404, "not found")
        if not self._authed(q):
            return self._err(401, "unauthorized")
        try:
            return self._api_get(path, q)
        except ConfigError as e:
            return self._err(400, str(e))
        except Exception as e:  # noqa: BLE001
            log.error("GET %s failed: %s\n%s", path, e, traceback.format_exc())
            return self._err(500, f"{type(e).__name__}: {e}")

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if self._refused():
            return None
        if not self._authed(q):
            return self._err(401, "unauthorized")
        if not self._same_origin():
            return self._err(403, "cross-site request refused")
        try:
            data = self._read_json()
            return self._api_post(u.path, data)
        except ConfigError as e:
            return self._err(400, str(e))
        except (ValueError, KeyError) as e:
            return self._err(400, f"bad request: {e}")
        except RuntimeError as e:
            return self._err(409, str(e))
        except Exception as e:  # noqa: BLE001
            log.error("POST %s failed: %s\n%s", u.path, e, traceback.format_exc())
            return self._err(500, f"{type(e).__name__}: {e}")

    # -------------------------------------------------------------- GET api
    def _api_get(self, path, q):
        app = self.app
        if path == "/api/state":
            return self._json(app.state())
        if path == "/api/providers":
            refresh = q.get("refresh", ["0"])[0] == "1"
            out = {n: app.provider_alive(n, refresh) for n in app.cfg["providers"]}
            return self._json(out)
        if path == "/api/discover":
            from ..providers import get_provider
            name = q.get("provider", [""])[0]
            prov = get_provider(app.cfg, name)
            ids = sorted(prov.list_models(refresh=True))
            return self._json({"provider": name, "models": ids})
        if path == "/api/log":
            since = int(q.get("since", ["0"])[0])
            seq, lines = RING.since(since)
            return self._json({"seq": seq, "lines": lines, "job": JOB.status()})
        if path == "/api/report":
            p = cfgmod.results_dir() / "report.md"
            if not p.exists():
                return self._json({"md": "", "html": "<p class='muted'>No report yet — run a benchmark.</p>"})
            md = p.read_text(encoding="utf-8")
            return self._json({"md": md, "html": md_to_html(md),
                               "mtime": p.stat().st_mtime})
        if path == "/api/report.json":
            p = cfgmod.results_dir() / "report.json"
            return self._send(200, p.read_bytes() if p.exists() else b"{}")
        if path == "/api/pairwise":
            p = cfgmod.results_dir() / "pairwise.md"
            md = p.read_text(encoding="utf-8") if p.exists() else ""
            return self._json({"md": md, "html": md_to_html(md) if md else ""})
        if path == "/api/rows":
            from ..config import load_transcripts
            label = q.get("model", [""])[0]
            case = q.get("case", [None])[0]
            failed = q.get("failed", ["0"])[0] == "1"
            rows = load_transcripts(label)
            if case:
                rows = [r for r in rows if r.get("case_id") == case]
            if failed:
                rows = [r for r in rows if r.get("grade") == "fail"
                        or (r.get("judge") or {}).get("refused")]
            rows.sort(key=lambda r: (r.get("category", ""), r.get("case_id", ""),
                                     r.get("repeat", 0), r.get("turn") or 0))
            keys = ("bench_run_id", "case_id", "category", "difficulty", "repeat", "turn", "grade", "grade_detail",
                    "finish_reason", "truncated", "metrics", "judge", "cost_usd", "skipped")
            if q.get("slim", ["0"])[0] == "1":
                # the page's table holds every answer; it asks for one question's texts when a row is opened
                slim = [{**{k: r.get(k) for k in keys}, "prompt": (r.get("prompt") or "")[:400]} for r in rows]
            else:
                slim = [{k: r.get(k) for k in keys + ("prompt", "response", "reasoning", "tool_calls", "system")}
                        for r in rows[:500]]
            return self._json({"model": label, "n": len(rows), "rows": slim})
        if path == "/api/cases":
            cats = q.get("categories", [None])[0]
            cases = load_cases([c for c in cats.split(",")] if cats else None)
            unbuilt = []
            if q.get("quick", ["0"])[0] == "1":     # the page lists these first and asks for the full list after it
                unbuilt = [{"id": c["id"], "category": c["category"], "difficulty": "", "grader": "", "smoke": False,
                            "prompt": "", "unbuilt": True} for c in cases if not getattr(c, "rendered", True)]
                cases = [c for c in cases if getattr(c, "rendered", True)]
            slim = [{"id": c["id"], "category": c["category"],
                     "difficulty": c.get("difficulty", "medium"),
                     "grader": c.get("grader") or c.get("rubric") or
                     ("tool_loop" if c.get("tool_script") else "-"),
                     "smoke": bool(c.get("smoke")),
                     "prompt": (c.get("prompt") or (c.get("turns") or [""])[0]
                                or (c.get("tool_script") or [{}])[0].get("user", ""))[:400]}
                    for c in cases]
            return self._json({"cases": slim + unbuilt})
        return self._err(404, "no such endpoint")

    # ------------------------------------------------------------- POST api
    def _api_post(self, path, data):
        app = self.app
        if path == "/api/stop":
            if not JOB.running():
                raise RuntimeError("nothing is running")
            from ..runner import STOP
            STOP.set()
            JOB.stop_event.set()
            return self._json({"ok": True, "job": JOB.status()})

        if path == "/api/run":
            cfg = app.reload()
            models = data.get("models") or []
            entries = resolve_models(cfg, ",".join(models) if models else "all")
            if not entries:
                raise ValueError("no models selected")
            from ..cli import _unpriced_hosted
            unpriced = _unpriced_hosted(cfg, entries)
            if unpriced:
                raise ConfigError(f"no price is set for the hosted model(s) {', '.join(unpriced)}, so the run's cost "
                                  "could not be counted and every call would be refused. Edit the model under Settings, "
                                  "Models and give it its price per million tokens (0 and 0 for a free endpoint), or "
                                  "add `price:` to it in models.yaml")
            cats = data.get("categories") or None
            diffs = data.get("difficulty") or None
            smoke = bool(data.get("smoke"))
            judge_override = data.get("judge") or None
            # one benchmark: the bench profile unless another is named
            from ..profiles import active_name, apply_profile, load_profile, profile_judge
            prof = load_profile(data.get("profile") or active_name(cfg), cfg)
            cfg, cases = apply_profile(prof, cfg, smoke=smoke)
            whole = len(cases)
            if cats:
                cases = [c for c in cases if c["category"] in set(cats)]
            if diffs:
                cases = [c for c in cases if c.get("difficulty", "medium") in set(diffs)]
            judge_override = judge_override or profile_judge(prof)
            if not cases:
                raise ValueError("no cases match that selection")
            fresh = bool(data.get("fresh"))
            if fresh and len(cases) < whole:        # the CLI refuses the same pair (_refuse_fresh_with_filter)
                raise ValueError("'fresh' archives a model's whole result set, not only the selected categories or "
                                 "difficulties: tick them all, or untick 'fresh' to re-run just these")
            samples = data.get("samples")
            then_judge = bool(data.get("then_judge", True))
            then_report = bool(data.get("then_report", True))
            skip_link = bool(data.get("no_link_check"))
            labels = [e["name"] for e in entries]

            def _do():
                from ..runner import run_models
                from ..cli import _LmStudioGuard, _archive_labels
                if not skip_link:
                    from ..preflight import check_link_health
                    check_link_health(cfg, entries)
                if JOB.stop_event.is_set():     # run_models starts with a clean STOP: a stop pressed now was lost
                    return {"run": {}, "stopped": "before the first request"}
                if fresh:
                    _archive_labels(labels)
                guard = _LmStudioGuard(cfg, entries)
                try:
                    summary = run_models(cfg, entries, cases, smoke=smoke)
                finally:
                    guard.restore()
                out = {"run": summary}
                try:
                    if then_judge and not JOB.stop_event.is_set():
                        from ..judge import run_judge
                        out["judge"] = run_judge(cfg, labels, samples=(1 if smoke else samples),
                                                 judge_override=judge_override,
                                                 stop=JOB.stop_event)
                finally:
                    # the report is written even when judging fails — the
                    # objective results are already worth reading
                    if then_report:
                        from ..report import generate
                        generate(None)
                        out["report"] = "written"
                return out
            start_writing_job("run", _do)
            return self._json({"ok": True, "job": JOB.status(),
                               "models": labels, "n_cases": len(cases)})

        if path == "/api/judge":
            cfg, bench_judge = _bench_judge(app.reload())
            judge_pick = data.get("judge") or bench_judge
            models = data.get("models") or []
            entries = resolve_models(cfg, ",".join(models) if models else None)
            labels = [e["name"] for e in entries] if models else [
                p.stem.removeprefix("transcripts_")
                for p in cfgmod.results_dir().glob("transcripts_*.jsonl")]

            def _do():
                from ..judge import run_judge
                from ..report import generate
                r = run_judge(cfg, labels, force=bool(data.get("force")),
                              samples=data.get("samples"),
                              judge_override=judge_pick,
                              stop=JOB.stop_event)
                generate(None)
                return {"judge": r, "report": "written"}
            start_writing_job("judge", _do)
            return self._json({"ok": True, "job": JOB.status()})

        if path == "/api/report":
            from ..report import generate
            app.reload()
            md = generate(data.get("models") or None)
            return self._json({"ok": True, "html": md_to_html(md), "md": md})

        if path == "/api/pairwise":
            cfg = app.reload()
            models = data.get("models") or []
            if len(models) < 2:
                raise ValueError("pairwise needs at least 2 models")
            cats = data.get("categories") or ["rp", "nsfw", "story"]

            def _do():
                from ..pairwise import run_pairwise, render_pairwise_md
                res = run_pairwise(cfg, models, cats, judge_override=data.get("judge") or None,
                                   stop=JOB.stop_event)
                (cfgmod.results_dir() / "pairwise.md").write_text(render_pairwise_md(res),
                                                                  encoding="utf-8")
                return {"pairwise": {"n_pairings": res.get("n_pairings")}}
            JOB.start("pairwise", _do)
            return self._json({"ok": True, "job": JOB.status()})

        if path == "/api/models":
            cfg = app.reload()
            name = str(data["name"]).strip()
            if not name or any(m["name"] == name for m in cfg["models"]):
                raise ValueError("model name missing or already exists")
            why = cfgmod.label_problem(name) or ("holds a comma, which separates names in --models"
                                                 if "," in name else None)
            if why:
                raise ValueError(f"model name {name!r} {why}")
            if data["provider"] not in cfg["providers"]:
                raise ValueError("unknown provider")
            if not str(data.get("model_id") or "").strip():
                raise ValueError("model id missing: the id the provider serves the model under")
            entry = {"name": name, "provider": data["provider"],
                     "model_id": str(data["model_id"]).strip(),
                     "context_length": int(data.get("context_length") or 32768)}
            if data.get("price_in") not in (None, "") or data.get("price_out") not in (None, ""):
                entry["price"] = {"input": float(data.get("price_in") or 0),
                                  "output": float(data.get("price_out") or 0)}
            if data.get("extra_body"):
                eb = data["extra_body"]
                entry["extra_body"] = json.loads(eb) if isinstance(eb, str) else dict(eb)
            if data.get("tags"):
                entry["tags"] = [t.strip() for t in str(data["tags"]).split(",") if t.strip()]
            cfg["models"].append(entry)
            app.save()
            return self._json({"ok": True})

        if path == "/api/models/update":
            cfg = app.reload()
            name = data["name"]
            idx = next((i for i, m in enumerate(cfg["models"]) if m["name"] == name), None)
            if idx is None:
                raise ValueError("unknown model")
            if data.get("delete"):
                cfg["models"].pop(idx)
            else:
                m = cfg["models"][idx]
                if "enabled" in data:
                    m["enabled"] = bool(data["enabled"])
                if data.get("context_length"):
                    m["context_length"] = int(data["context_length"])
                elif "context_length" in data:
                    m.pop("context_length", None)       # the field was emptied: the default counts again
                if "price" in data:
                    if data["price"]:       # the form holds two numbers: cache_read, basis and the like stay
                        m["price"] = {**(m.get("price") or {}),
                                      "input": float(data["price"].get("input", 0)),
                                      "output": float(data["price"].get("output", 0))}
                    else:
                        m.pop("price", None)
                if "extra_body" in data:
                    eb = data["extra_body"]
                    if eb:
                        m["extra_body"] = json.loads(eb) if isinstance(eb, str) else dict(eb)
                    else:
                        m.pop("extra_body", None)
            app.save()
            return self._json({"ok": True})

        if path == "/api/providers":
            cfg = app.reload()
            name = str(data["name"]).strip()
            if not name:
                raise ValueError("provider name required")
            if data.get("delete"):
                used = [m["name"] for m in cfg["models"] if m["provider"] == name]
                used += [f"judge candidate {c.get('model_id')}" for c in cfg["judge"].get("candidates") or []
                         if c.get("provider") == name]
                if used:
                    raise ValueError(f"provider {name} is still used by {', '.join(used)}: remove those first")
                cfg["providers"].pop(name, None)
                app.save()
                return self._json({"ok": True})
            url = str(data["base_url"]).strip().rstrip("/")
            if urlparse(url).scheme not in ("http", "https") or not urlparse(url).hostname:
                raise ValueError(f"base URL {url!r} must look like http://host:port/v1 or https://host/v1")
            # an edit changes the fields of the form and keeps every other setting of the entry (lease, headers,
            # extra_body ...); it used to replace the entry, which dropped a rig's lease settings without a word
            p = {**(cfg["providers"].get(name) or {}), "type": data.get("type") or "openai", "base_url": url}
            if data.get("api_key_env"):
                p["api_key_env"] = str(data["api_key_env"]).strip()
                p.pop("api_key", None)
            elif data.get("api_key"):
                p.pop("api_key_env", None)
                key = str(data["api_key"])
                if p["type"] == "openai" and len(key) > 12:
                    raise ValueError("remote API keys must be given as an environment "
                                     "variable name (api_key_env), not a literal key")
                p["api_key"] = key
            elif "api_key_env" in data:
                p.pop("api_key_env", None)          # the field was emptied; a literal key is never shown, so it stays
            if data.get("concurrency"):
                p["concurrency"] = int(data["concurrency"])
            if data.get("headers"):
                h = data["headers"]
                p["headers"] = json.loads(h) if isinstance(h, str) else dict(h)
            cfg["providers"][name] = p
            app.save()
            return self._json({"ok": True})

        if path == "/api/providers/test":
            from ..providers import get_provider
            app.reload()
            name = data["name"]
            prov = get_provider(app.cfg, name)
            alive = prov.alive()
            self.app._alive[name] = (time.time(), alive)
            ids = sorted(prov.list_models(refresh=True))[:50] if alive else []
            probe = None
            if alive and data.get("model_id"):
                try:
                    r = prov.chat(str(data["model_id"]), [{"role": "user", "content": "Say OK."}],
                                  max_tokens=64, temperature=0.0)
                    probe = {"ok": True, "text": r.response_text[:80],
                             "served_model": r.served_model,
                             "ttft_ms": round((r.ttft_s or 0) * 1000)}
                except Exception as e:  # noqa: BLE001
                    probe = {"ok": False, "error": str(e)[:300]}
            # a server that answers 401/403 counts as reachable: say which key it wants or rejected (`status` does too)
            from ..cli import _auth_wall_note
            note = _auth_wall_note(app.cfg, prov, prov.auth_wall())
            if note and app.cfg["providers"][name].get("api_key_env") and not prov.api_key:
                note += ". The GUI reads the environment it was started with: restart it after setting the key"
            return self._json({"alive": alive, "models": ids, "n_models": len(ids),
                               "probe": probe, "note": note})

        if path == "/api/judge-candidates":
            cfg = app.reload()
            cands = data.get("candidates")
            if not isinstance(cands, list):
                raise ValueError("candidates must be a list")
            clean, left = [], list(cfg["judge"].get("candidates") or [])
            for c in cands:
                if not c.get("provider") or not c.get("model_id"):
                    continue
                if c["provider"] not in cfg["providers"]:
                    raise ValueError(f"unknown provider {c['provider']}")
                # an entry that is moved keeps its other settings (name, price, extra_body ...)
                same = [o for o in left if (o.get("provider"), o.get("model_id")) == (c["provider"], c["model_id"])]
                was = next((o for o in same if o == c), same[0] if same else {})
                if was:
                    left.remove(was)
                if was == c:
                    clean.append(was)
                    continue
                d = {**was, "provider": c["provider"], "model_id": c["model_id"]}
                for key, kind in (("context_length", int), ("thinking", bool)):
                    if c.get(key):
                        d[key] = kind(c[key])
                    elif key in c:
                        d.pop(key, None)
                clean.append(d)
            cfg["judge"]["candidates"] = clean
            if data.get("samples"):
                cfg["judge"]["samples"] = int(data["samples"])
            app.save()
            return self._json({"ok": True})

        return self._err(404, "no such endpoint")


# ------------------------------------------------------------------ serve

def serve(cfg_path: str | None, host: str = "127.0.0.1", port: int = 8777,
          token: str | None = None, open_browser: bool = True) -> int:
    loopback = host in LOOPBACK_HOSTS
    # Lockout recovery + the stored token (crucibleforge/accounts.py). Done
    # here, once, before the socket exists: no request can reach this code.
    data_dir = accounts.data_dir_for(cfg_path)
    note = accounts.consume_reset_sentinel(data_dir)
    if note:
        log.warning(note)
        print(note)
    generated = False
    problem = accounts.stored_token_problem(data_dir)
    if problem:
        log.warning(problem)
        print(f"warning: {problem}")
    if token:
        print("GUI access token given with --token (not logged)")
    else:
        token, source = accounts.effective_token(data_dir)
        if token:
            where = f"${accounts.ENV_TOKEN}" if source == "env" else str(accounts.token_path(data_dir))
            print(f"GUI access token loaded from {where} "
                  "(run `crucibleforge gui token show`)")
    if token and not accounts.valid_token(token):
        msg = ("the GUI access token has characters outside A-Z a-z 0-9 . _ ~ - (or is "
               "shorter than 12); it works as a header but a ?token= URL or cookie may not")
        log.warning(msg)
        print(f"warning: {msg}")
    if not loopback and not token:
        token = secrets.token_urlsafe(24)
        generated = True
        print("non-loopback bind: generated access token (pass it as ?token=…)")
    app = App(cfg_path, token, require_token=bool(token))
    Handler.app = app
    logging.getLogger().addHandler(RING)
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    url = f"http://{host if host != '0.0.0.0' else '127.0.0.1'}:{port}/"
    # A token that was only just generated has no other place to be read from,
    # so the log carries it. A configured one (flag, env, gui_token) is a
    # secret the operator already holds: never write it into the log (the
    # container log outlives the process); `gui token show` prints it.
    print(f"CrucibleForge GUI: {url + '?token=' + token if generated else url}")
    print(f"config: {app.cfg.get('_path')}   results: {cfgmod.results_dir()}")
    if open_browser and loopback:
        try:
            webbrowser.open(url + f"?token={token}" if token else url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
    finally:
        httpd.server_close()
    return 0
