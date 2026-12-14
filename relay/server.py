"""HTTP 서버, 라우팅, index.html 제공(세션 토큰·CSP nonce 주입)."""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import APP_NAME, __version__
from .config import Config
from .kipris import TEST_CONNECTION, KiprisClient, RelayError, job_id_ok
from .security import (BASE_HEADERS, TOKEN_HEADER, csp, host_ok, key_format_ok, mask_key,
                       new_nonce, new_token, origin_ok, scrub, token_ok)

INSTANCE_PATH = "/__ipv_instance"
INSTANCE_MARK = b"IPV-RELAY"


def resource_path(rel: str) -> Path:
    """개발 모드와 PyInstaller(exe) 모드 모두에서 리소스 경로를 찾는다."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / rel
    return Path(__file__).resolve().parent.parent / rel


class KeyStore:
    """API Key는 메모리에만 보관한다(디스크 저장 금지)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._key: str | None = None
        self.source: str | None = None  # "env" | "ui"

    def set(self, key: str, source: str) -> None:
        with self._lock:
            self._key, self.source = key, source

    def clear(self) -> None:
        with self._lock:
            self._key, self.source = None, None

    def get(self) -> str | None:
        with self._lock:
            return self._key


class RelayState:
    def __init__(self, cfg: Config, html_path: Path | None = None):
        cfg.validate()
        self.cfg = cfg
        self.token = new_token()
        self.keys = KeyStore()
        self.client = KiprisClient(cfg)
        self.html_path = html_path or resource_path("web/index.html")
        self._html_cache: str | None = None if cfg.dev else self._read_html()
        self.last_activity = time.monotonic()
        self.inflight = 0
        self._lock = threading.Lock()
        self.server: RelayHTTPServer | None = None
        self.shutdown_requested = threading.Event()

    def _read_html(self) -> str:
        return self.html_path.read_text(encoding="utf-8")

    def html(self, nonce: str) -> bytes:
        text = self._read_html() if self.cfg.dev else self._html_cache
        text = (text.replace("__IPV_TOKEN__", self.token)
                .replace("__IPV_NONCE__", nonce)
                .replace("__IPV_RELAY_VERSION__", __version__))
        return text.encode("utf-8")

    def touch(self, delta: int = 0) -> None:
        with self._lock:
            self.last_activity = time.monotonic()
            self.inflight += delta

    def health(self) -> dict:
        key = self.keys.get()
        return {
            "ok": True, "app": APP_NAME, "version": __version__, "mode": "relay",
            "dev": self.cfg.dev, "keySet": bool(key), "keySource": self.keys.source,
            "keyMasked": mask_key(key), "ratePerSec": self.cfg.rate_per_sec,
            "maxConcurrency": self.cfg.max_concurrency, "proxy": self.client.proxies_in_use,
            "upstreamCalls": self.client.stats.calls, "idleTimeoutMin": self.cfg.idle_timeout_min,
        }

    def request_shutdown(self) -> None:
        if self.shutdown_requested.is_set():
            return
        self.shutdown_requested.set()
        if self.server is not None:
            threading.Thread(target=self.server.shutdown, daemon=True).start()


class RelayHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # Windows의 SO_REUSEADDR는 사용 중인 포트를 가로챌 수 있으므로 끄고 배타적 사용을 요청한다.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, state: RelayState, port: int):
        self.state = state
        super().__init__((state.cfg.host, port), Handler)
        state.server = self


def _json(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "IPV-Relay"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 120  # 요청을 끝내지 않고 붙잡는 연결이 스레드를 계속 차지하지 않게(초)

    @property
    def state(self) -> RelayState:
        return self.server.state  # type: ignore[attr-defined]

    # ---- 응답 도우미 ----
    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(status)
        for k, v in BASE_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self._log(status)
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, e: RelayError):
        detail = scrub(e.detail or "", self.state.keys.get())
        self._send(e.http_status, _json({"ok": False, "errorCode": e.code, "message": e.message,
                                          "detail": detail}),
                   "application/json; charset=utf-8")

    def log_message(self, fmt, *args):  # 기본 접근 로그(쿼리 포함)는 남기지 않는다.
        pass

    def _log(self, status: int):
        """--verbose일 때 경로와 상태만 표시한다(쿼리·Key·응답 본문은 남기지 않는다)."""
        if self.state.cfg.verbose:
            path = urllib.parse.urlsplit(self.path).path
            print(f"[중계기] {self.command} {path} → {status}", flush=True)

    # ---- 공통 검사 ----
    def _guard(self, api: bool) -> bool:
        port = self.server.server_address[1]
        if not host_ok(self.headers.get("Host"), port):
            self._error(RelayError("HOST_REJECTED", "허용되지 않은 접속 주소입니다.", 403))
            return False
        if not api:
            return True
        if not origin_ok(self.headers.get("Origin"), port):
            self._error(RelayError("ORIGIN_REJECTED", "다른 사이트에서의 요청은 허용되지 않습니다.",
                                   403))
            return False
        if not token_ok(self.headers.get(TOKEN_HEADER), self.state.token):
            self._error(RelayError("TOKEN_INVALID",
                                   "세션 정보가 일치하지 않습니다. 화면을 새로고침하세요.", 403))
            return False
        return True

    def _read_body(self) -> bool:
        """keep-alive 연결이 어긋나지 않도록 본문을 먼저 모두 읽는다."""
        self._body = b""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > self.state.cfg.max_request_body:
            self.close_connection = True
            self._error(RelayError("BAD_PARAMS", "요청 본문이 너무 크거나 길이가 올바르지 않습니다.",
                                   413))
            return False
        if length:
            self._body = self.rfile.read(length)
        return True

    def _read_json(self) -> dict:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise RelayError("BAD_PARAMS", "요청 형식이 올바르지 않습니다(JSON 필요).", 415)
        try:
            data = json.loads((self._body or b"{}").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RelayError("BAD_PARAMS", "요청 본문을 해석할 수 없습니다.", 400) from None
        if not isinstance(data, dict):
            raise RelayError("BAD_PARAMS", "요청 본문 형식이 올바르지 않습니다.", 400)
        return data

    # ---- 메서드 ----
    def do_GET(self):  # noqa: N802
        self._dispatch("GET")

    def do_HEAD(self):  # noqa: N802
        self._dispatch("GET")

    def do_POST(self):  # noqa: N802
        self._dispatch("POST")

    def do_DELETE(self):  # noqa: N802
        self._dispatch("DELETE")

    def do_OPTIONS(self):  # noqa: N802  CORS 사전요청은 허용하지 않는다.
        if self._read_body():
            self._send(405, b"", "text/plain", {"Allow": "GET, POST, DELETE"})

    do_PUT = do_PATCH = do_OPTIONS  # noqa: N815

    def _dispatch(self, method: str):
        if not self._read_body():
            return
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        if path in ("/", "/index.html") and method == "GET":
            if not self._guard(api=False):
                return
            nonce = new_nonce()
            self._send(200, self.state.html(nonce), "text/html; charset=utf-8",
                       {"Content-Security-Policy": csp(nonce)})
            return
        if path == INSTANCE_PATH and method == "GET":
            if self._guard(api=False):
                self._send(200, INSTANCE_MARK, "text/plain")
            return
        if not path.startswith("/api/"):
            self._send(404, _json({"ok": False, "errorCode": "NOT_FOUND",
                                   "message": "찾을 수 없습니다."}),
                       "application/json; charset=utf-8")
            return
        if not self._guard(api=True):
            return
        self.state.touch(+1)
        try:
            self._api(method, path, url.query)
        except RelayError as e:
            self._error(e)
        except Exception as e:  # noqa: BLE001 — 예기치 못한 오류도 Key 없이 응답
            self._error(RelayError("INTERNAL_ERROR", "중계기 내부 오류가 발생했습니다.", 500,
                                   type(e).__name__))
        finally:
            self.state.touch(-1)

    def _api(self, method: str, path: str, query: str):
        st = self.state
        if path == "/api/health" and method == "GET":
            self._send(200, _json(st.health()), "application/json; charset=utf-8")
            return
        if path == "/api/key":
            if method == "POST":
                key = str(self._read_json().get("key", "")).strip()
                if not key_format_ok(key):
                    raise RelayError("BAD_PARAMS", "API Key 형식이 올바르지 않습니다.", 400)
                st.keys.set(key, "ui")
            elif method == "DELETE":
                st.keys.clear()
            else:
                raise RelayError("NOT_FOUND", "지원하지 않는 요청입니다.", 405)
            self._send(200, _json({"ok": True, "keySet": bool(st.keys.get()),
                                   "keySource": st.keys.source,
                                   "keyMasked": mask_key(st.keys.get())}),
                       "application/json; charset=utf-8")
            return
        if path == "/api/test-connection" and method == "POST":
            op, params = TEST_CONNECTION
            self._passthrough(op, list(params))
            return
        if path.startswith("/api/kipris/") and method == "GET":
            op = path[len("/api/kipris/"):]
            pairs = urllib.parse.parse_qsl(query, keep_blank_values=True, max_num_fields=60)
            self._passthrough(op, pairs)
            return
        if path == "/api/cancel" and method == "POST":
            job = str(self._read_json().get("job", ""))
            if not job or not job_id_ok(job):
                raise RelayError("BAD_PARAMS", "작업 ID가 올바르지 않습니다.", 400)
            st.client.jobs.cancel(job)
            self._send(200, _json({"ok": True}), "application/json; charset=utf-8")
            return
        if path == "/api/shutdown" and method == "POST":
            self._send(200, _json({"ok": True, "message": "프로그램을 종료합니다."}),
                       "application/json; charset=utf-8")
            print("[중계기] 화면의 종료 버튼으로 프로그램을 종료합니다.", flush=True)
            st.request_shutdown()
            return
        raise RelayError("NOT_FOUND", "지원하지 않는 요청입니다.", 404)

    def _passthrough(self, op: str, pairs: list[tuple[str, str]]):
        job = self.headers.get("X-IPV-Job")
        if not job_id_ok(job):
            raise RelayError("BAD_PARAMS", "작업 ID가 올바르지 않습니다.", 400)
        res = self.state.client.call(op, pairs, self.state.keys.get(), job)
        ctype = res.content_type if "xml" in res.content_type.lower() else "text/xml; charset=utf-8"
        self._send(200, res.body, ctype, {
            "X-IPV-Upstream-Status": str(res.status),
            "X-IPV-Attempts": str(res.attempts),
            "X-IPV-Elapsed-Ms": str(res.elapsed_ms),
        })


def idle_watcher(state: RelayState, interval: float = 5.0):
    """브라우저 하트비트·요청이 일정 시간 없고 진행 중 요청도 없으면 종료한다."""
    limit = state.cfg.idle_timeout_min * 60
    while not state.shutdown_requested.wait(interval):
        idle = time.monotonic() - state.last_activity
        if state.inflight == 0 and idle > limit:
            print(f"[중계기] {state.cfg.idle_timeout_min:g}분 동안 화면 연결이 없어 자동 종료합니다.",
                  flush=True)
            state.request_shutdown()
            return
