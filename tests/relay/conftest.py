"""중계기 테스트 공통 준비: 가짜 KIPRIS 서버 + 중계기를 임의 포트로 띄운다(외부 통신 없음)."""
from __future__ import annotations

import http.client
import json
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "fake_kipris"))

import fake_server  # noqa: E402

from relay.config import Config  # noqa: E402
from relay.server import RelayHTTPServer, RelayState  # noqa: E402

TEST_KEY = "synthetic_TESTKEY_abcdef123456"  # 가짜 서버 전용 가상 Key


class RelayFixture:
    def __init__(self, state: RelayState, server: RelayHTTPServer, fake):
        self.state, self.server, self.fake = state, server, fake
        self.port = server.server_address[1]
        self.token = state.token
        self.origin = f"http://127.0.0.1:{self.port}"

    def request(self, method: str, path: str, *, headers: dict | None = None, body=None,
                token: bool = True, host: str | None = None, origin: str | None = "auto"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": host or f"127.0.0.1:{self.port}"}
        if token:
            h["X-IPV-Token"] = self.token
        if origin == "auto":
            if method != "GET":
                h["Origin"] = self.origin
        elif origin is not None:
            h["Origin"] = origin
        data = None
        if body is not None:
            data = json.dumps(body).encode() if not isinstance(body, bytes) else body
            h.setdefault("Content-Type", "application/json")
        h.update(headers or {})
        conn.request(method, path, body=data, headers=h)
        r = conn.getresponse()
        raw = r.read()
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        return r.status, hdrs, raw

    def api(self, method: str, path: str, **kw):
        status, hdrs, raw = self.request(method, path, **kw)
        ctype = hdrs.get("content-type", "")
        return status, hdrs, (json.loads(raw) if "json" in ctype else raw.decode("utf-8"))


def make_relay(**cfg_kw) -> RelayFixture:
    fake = fake_server.start(0)
    cfg = Config(port=0, upstream_base=f"http://127.0.0.1:{fake.server_address[1]}",
                 open_browser=False, backoff_base=0.05, **cfg_kw)
    state = RelayState(cfg, html_path=ROOT / "web" / "index.html")
    server = RelayHTTPServer(state, 0)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    return RelayFixture(state, server, fake)


@pytest.fixture
def relay():
    rf = make_relay()
    rf.state.keys.set(TEST_KEY, "env")
    yield rf
    rf.server.shutdown()
    rf.server.server_close()
    rf.fake.shutdown()
    rf.fake.server_close()


@pytest.fixture
def relay_factory():
    made = []

    def _make(key: str | None = TEST_KEY, **kw):
        rf = make_relay(**kw)
        if key:
            rf.state.keys.set(key, "env")
        made.append(rf)
        return rf
    yield _make
    for rf in made:
        rf.server.shutdown()
        rf.server.server_close()
        rf.fake.shutdown()
        rf.fake.server_close()
