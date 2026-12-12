"""Phase 0 개념 검증용 최소 중계기 (최종 산출물 아님).

목적
- 브라우저 → 127.0.0.1 중계기 → KIPRIS Plus(HTTPS) 경로가 실제로 동작하는지 확인
- API Key를 중계기에서만 붙이고, 응답 본문은 바꾸지 않고 전달하는지 확인

사용법
    KIPRIS_API_KEY=... python poc/minimal_relay.py [port]
    curl "http://127.0.0.1:8765/api/kipris/registrationInfo?registrationNumber=1012345670000"

Key가 없으면 "DUMMY_INVALID"를 보내 KIPRIS의 인증 오류 응답(resultCode 30) 형태만 확인한다.
Phase 1에서 relay/ 패키지로 대체된다.
"""
from __future__ import annotations

import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# 공식 명세(plus.kipris.or.kr 데이터 상세 > 오퍼레이션)에서 확인한 것만 등록
OPS = {
    # name: (base URL, key param name, allowed params)
    "registrationInfo": (
        "https://plus.kipris.or.kr/openapi/rest/RegistrationService/registrationInfo",
        "accessKey",
        {"registrationNumber"},
    ),
    "registrationLastRightHolderInfo": (
        "https://plus.kipris.or.kr/openapi/rest/RegistrationService/registrationLastRightHolderInfo",
        "accessKey",
        {"registrationNumber"},
    ),
    "patentAdvancedSearch": (
        "https://plus.kipris.or.kr/kipo-api/kipi/patUtiModInfoSearchSevice/getAdvancedSearch",
        "ServiceKey",
        {"applicant", "rightHoler", "applicationNumber", "registerNumber", "lastvalue",
         "patent", "utility", "pageNo", "numOfRows"},
    ),
}

KEY = os.environ.get("KIPRIS_API_KEY") or "DUMMY_INVALID"


def mask(url: str) -> str:
    return url.replace(KEY, KEY[:4] + "****") if KEY else url


class H(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        u = urllib.parse.urlsplit(self.path)
        if not u.path.startswith("/api/kipris/"):
            return self._send(404, b"not found", "text/plain")
        op = u.path.rsplit("/", 1)[-1]
        if op not in OPS:
            return self._send(403, b"OPERATION_NOT_ALLOWED", "text/plain")
        base, keyname, allowed = OPS[op]
        q = urllib.parse.parse_qsl(u.query)
        if any(k not in allowed for k, _ in q):
            return self._send(400, b"BAD_PARAMS", "text/plain")
        q.append((keyname, KEY))
        url = base + "?" + urllib.parse.urlencode(q)
        print("upstream:", mask(url), file=sys.stderr)
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                body = r.read()
                ctype = r.headers.get("Content-Type", "text/xml")
                self._send(r.status, body, ctype)
        except urllib.error.HTTPError as e:
            self._send(502, f"UPSTREAM_HTTP_ERROR {e.code}".encode(), "text/plain")
        except Exception as e:  # noqa: BLE001
            self._send(502, f"NETWORK_ERROR {type(e).__name__}".encode(), "text/plain")

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # 요청 URL 로그에 Key가 남지 않도록 기본 로그 비활성
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"PoC relay on http://127.0.0.1:{port}/ (key set: {KEY != 'DUMMY_INVALID'})")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
