"""The real GUI handler on an ephemeral loopback port, with a synthetic registry in a temp folder."""
import http.client
import json
import threading
from http.server import ThreadingHTTPServer

import yaml

from crucibleforge import config
from crucibleforge.gui import server as srv

REGISTRY = {
    "providers": {
        "fake": {"type": "openai", "base_url": "http://127.0.0.1:9/v1", "concurrency": 2},
        "rig": {"type": "studioforge", "base_url": "http://127.0.0.1:9/v1", "lease": True, "lease_devices": [0, 1],
                "headers": {"X-MCP-Pin": "${CF_TEST_PIN}"}},
        "hosted": {"type": "openai", "base_url": "https://hosted.invalid/v1", "api_key_env": "CF_TEST_KEY"}},
    "defaults": {"context_length": 32768},
    "judge": {"candidates": [{"provider": "rig", "model_id": "pub/judge"}]},
    "models": [{"name": "alpha", "provider": "fake", "model_id": "pub/alpha", "context_length": 32768},
               {"name": "cloudy", "provider": "hosted", "model_id": "vendor/big"}]}


class Gui:
    def __init__(self, tmp_path, monkeypatch, token=None):
        monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "results")
        monkeypatch.setenv("CRUCIBLEFORGE_RESULTS", str(tmp_path / "results"))
        (tmp_path / "results").mkdir(exist_ok=True)
        self.path = tmp_path / "models.yaml"
        self.path.write_text(yaml.safe_dump(REGISTRY), encoding="utf-8")
        monkeypatch.setattr(srv, "JOB", srv.Job())
        handler = type("H", (srv.Handler,), {"app": srv.App(str(self.path), token, require_token=bool(token))})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def req(self, method, path, body=None, **headers):
        """(status, headers, parsed body). Header names are given with _ for -."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {k.replace("_", "-"): v for k, v in headers.items()}
        if method == "POST":
            h.setdefault("Sec-Fetch-Site", "same-origin")
        c.request(method, path, body=None if body is None else json.dumps(body), headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            return r.status, r.headers, json.loads(raw)
        except ValueError:
            return r.status, r.headers, raw.decode("utf-8", "replace")

    def registry(self):
        return yaml.safe_load(self.path.read_text(encoding="utf-8"))
