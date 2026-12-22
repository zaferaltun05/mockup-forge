import json
import threading
import urllib.error
import urllib.request

import pytest

from mockupforge.server import create_server


class Client:
    """Minimal HTTP client; returns (status, body) for errors too."""

    def __init__(self, server):
        self.server = server
        self.base = f"http://127.0.0.1:{server.server_address[1]}"
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(self, method, path, body=None, headers=None):
        kind = "application/octet-stream" if isinstance(body, bytes) else "application/json"
        data = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data, {"Content-Type": kind, **(headers or {})}, method=method)
        try:
            with self._opener.open(req, timeout=60) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def json(self, method, path, body=None):
        status, data = self.request(method, path, body)
        return status, json.loads(data)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCKUPFORGE_QUIET", "1")
    server = create_server(port=0, data_dir=tmp_path / "data")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Client(server)
    server.shutdown()
    server.server_close()
