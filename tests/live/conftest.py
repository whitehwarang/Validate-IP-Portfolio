"""실제 KIPRIS Plus API 테스트 준비(사용자 승인 후에만 실행).

    KIPRIS_API_KEY=... IPV_LIVE_NUMBERS=등록번호,등록번호 python -m pytest -m live tests/live

- KIPRIS_API_KEY가 없으면 모든 테스트를 건너뛴다(실제 서버로 요청을 보내지 않음).
- Key는 환경변수로만 받고, 출력·파일에 남기지 않는다(마스킹 값만).
- 호출 상한: IPV_LIVE_MAX_CALLS(기본 20). 상한에 닿으면 나머지 테스트는 건너뛴다.
- 실제 응답은 저장하지 않는다. 권리자 명칭·주소를 출력하지 않는다.
"""
from __future__ import annotations

import importlib.util
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "fake_kipris"))

from live_util import KEY, MAX_CALLS  # noqa: E402

from relay.config import Config  # noqa: E402
from relay.server import RelayHTTPServer, RelayState  # noqa: E402

# tests/relay/conftest.py의 HTTP 도우미(RelayFixture)를 다른 모듈 이름으로 불러 재사용
_spec = importlib.util.spec_from_file_location("ipv_relay_test_helpers", ROOT / "tests" / "relay" / "conftest.py")
_helpers = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_helpers)
RelayFixture = _helpers.RelayFixture


class Budget:
    def __init__(self, limit: int):
        self.limit, self.used = limit, 0

    def take(self, n: int = 1):
        if self.used + n > self.limit:
            pytest.skip(f"호출 상한 {self.limit}회에 도달해 건너뜀")
        self.used += n


@pytest.fixture(scope="session")
def budget():
    b = Budget(MAX_CALLS)
    yield b
    print(f"\n[live] 실제 호출 {b.used}회 / 상한 {b.limit}회")


def _start(key: str):
    cfg = Config(port=0, open_browser=False, rate_per_sec=5)  # 실제 서버 부담을 줄이려 초당 5회
    state = RelayState(cfg, html_path=ROOT / "web" / "index.html")
    state.keys.set(key, "env")
    server = RelayHTTPServer(state, 0)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    return RelayFixture(state, server, None)


def _require_key():
    if not KEY:
        pytest.skip("KIPRIS_API_KEY가 없어 실제 API 테스트를 건너뜀(요청 보내지 않음)")


@pytest.fixture(scope="session")
def live_relay():
    _require_key()
    rf = _start(KEY)
    yield rf
    rf.server.shutdown()
    rf.server.server_close()


@pytest.fixture
def bad_key_relay():
    _require_key()  # 승인된 실제 API 테스트 실행 때만 실제 서버에 잘못된 Key 요청 1회
    rf = _start("synthetic_LIVEBADKEY_000000")
    yield rf
    rf.server.shutdown()
    rf.server.server_close()
