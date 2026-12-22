"""A small STATEFUL fake StudioForge for tests: leases, loads, unloads and streamed chat on an ephemeral loopback port.

``_fakesf.py`` answers fixed routes; this one keeps state, because the bugs it is for are about state: who holds a
lease, and what the server does with a management call from somebody else. The holder rule is StudioForge's own (D55 /
D91): a lease-held model is unloaded only for a caller whose ``X-SF-Client`` is absent, is the lease's holder, or is
exactly the holder's family root; anything else is 409 ``lease_conflict``.

    with FakeRig(models=["pub/repo/m"]) as rig:
        ... Provider(base_url=rig.base_url) ...
        rig.calls("POST", "/unload")

Never points at a real StudioForge; never uses a fixed port unless a caller names one.
"""
import http.server
import json
import threading
from urllib.parse import unquote

FAMILY = "crucibleforge"


class FakeRig:
    def __init__(self, models=(), port=0, ctx=16384, reply="ok", max_slots=99):
        self.max_slots = max_slots      # a wider load is refused with 507
        self.models = list(models)
        self.leases, self.loaded, self.requests = {}, {}, []
        self.default_ctx, self.reply = ctx, reply
        self._n, self._lock = 0, threading.RLock()
        rig = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _go(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}") if n else {}
                path = unquote(self.path.split("?", 1)[0])
                client = self.headers.get("X-SF-Client")
                with rig._lock:
                    code, out = rig.answer(self.command, path, body, client)
                    rig.requests.append({"method": self.command, "path": path, "body": body, "client": client,
                                         "status": code})
                raw = out if isinstance(out, bytes) else json.dumps(out).encode()
                self.send_response(code)
                self.send_header("Content-Type", "text/event-stream" if isinstance(out, bytes) else "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            do_GET = do_POST = do_DELETE = do_PATCH = _go

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}/v1"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()

    def calls(self, method, suffix):
        return [r for r in self.requests if r["method"] == method and r["path"].endswith(suffix)]

    @staticmethod
    def _refuse(code, name, msg):
        return code, {"error": {"code": name, "message": msg}}

    def _put(self, mid, body):
        old = self.loaded.get(mid)
        if old and old["plan"]["ctx_size"] == body.get("ctx_size"):
            return                                  # already loaded at that context: kept as it is
        self.loaded[mid] = {"model_id": mid, "state": "ready", "active_requests": 0, "plan": {
            "devices": body.get("devices") or [0, 1], "ctx_size": body.get("ctx_size") or self.default_ctx,
            "parallel": body.get("parallel") or 9, "kv_cache_type": body.get("kv_cache_type") or "f16"}}

    def answer(self, method, path, body, client):
        if path == "/v1/models":
            return 200, {"data": [{"id": m, "studioforge": {"state": "loaded" if m in self.loaded else "not-loaded"}}
                                  for m in self.models]}
        if path == "/api/status":
            return 200, {"loaded": list(self.loaded.values()), "leases": list(self.leases.values())}
        if path == "/api/gpus":
            return 200, {"gpus": [{"index": i} for i in range(4)]}
        if path == "/v1/chat/completions":
            ev = [{"model": body["model"], "choices": [{"delta": {"content": self.reply}}]},
                  {"model": body["model"], "choices": [{"delta": {}, "finish_reason": "stop"}],
                   "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}}]
            return 200, ("".join(f"data: {json.dumps(e)}\n\n" for e in ev) + "data: [DONE]\n\n").encode()
        if path == "/api/leases" and method == "GET":
            return 200, {"leases": list(self.leases.values())}
        if path == "/api/leases":
            for le in self.leases.values():
                if set(le["devices"]) & set(body["devices"]):
                    return self._refuse(409, "lease_conflict", f"already leased: lease {le['id']} ({le['holder']})")
            self._n += 1
            le = {"id": f"lease{self._n}", "holder": body.get("holder"), "devices": body["devices"],
                  "model_ids": body.get("model_ids") or []}
            self.leases[le["id"]] = le
            return 200, le
        if path.startswith("/api/leases/"):
            lid = path.split("/")[3]
            if lid not in self.leases:
                return self._refuse(404, "lease_not_found", f"no lease {lid}")
            if method == "DELETE":
                self.leases.pop(lid)        # the model stays loaded, as on the real server
            return 200, {"ok": True}
        if path.startswith("/api/models/"):
            mid, _, verb = path[len("/api/models/"):].rpartition("/")
            if verb == "unload":
                for le in self.leases.values():
                    if mid in le["model_ids"] and client not in (None, le["holder"], FAMILY):
                        return self._refuse(409, "lease_conflict", f"Refusing to unload '{mid}': lease {le['id']} "
                                            f"({le['holder']}) holds CUDA {le['devices']}.")
                return 200, {"unloaded": self.loaded.pop(mid, None) is not None}
            if verb == "load" and int(body.get("parallel") or 1) > self.max_slots:
                return self._refuse(507, "insufficient_vram", f"{body['parallel']} slots do not fit")
            if verb in ("load", "load-recommended"):
                self._put(mid, body)
                return 200, {"plan": self.loaded[mid]["plan"]}
        return self._refuse(404, "not_found", path)
