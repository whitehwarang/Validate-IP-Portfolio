"""빌드한 실행 파일 스모크 테스트(외부 통신 없음: 가짜 KIPRIS 서버 사용).

실행: python packaging/smoke_test.py <실행 파일 경로>
확인: 화면 제공(토큰·CSP 주입), 환경변수 Key 마스킹, 중계 호출, 토큰 거부, 중복 실행 감지,
      종료 버튼(API)·Ctrl+C(POSIX) 종료, 잠금 파일 정리, 콘솔에 Key 미노출
"""
from __future__ import annotations

import http.client
import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "fake_kipris"))
import fake_server  # noqa: E402

KEY = "synthetic_PKGKEY_1234567890"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def launch(binary: str, port: int, upstream: str, env: dict) -> tuple[subprocess.Popen, list[str]]:
    p = subprocess.Popen([binary, "--no-browser", "--port", str(port), "--upstream", upstream], env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                         errors="replace")
    lines: list[str] = []
    t0 = time.time()
    while time.time() - t0 < 30:
        line = p.stdout.readline()
        if not line and p.poll() is not None:
            break
        lines.append(line)
        if "종료 방법" in line:
            break
    return p, lines


def req(port, method, path, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    h = {"Host": f"127.0.0.1:{port}"}
    h.update(headers or {})
    c.request(method, path, body=b"{}" if method == "POST" else None, headers=h)
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read()


def main(binary: str) -> int:
    fake = fake_server.start(0)
    upstream = f"http://127.0.0.1:{fake.server_address[1]}"
    tmp = tempfile.mkdtemp(prefix="ipv_smoke_")
    env = dict(os.environ, KIPRIS_API_KEY=KEY, TMPDIR=tmp, TEMP=tmp, TMP=tmp, PYTHONIOENCODING="utf-8")
    res: dict[str, bool] = {}
    port = free_port()
    p, lines = launch(binary, port, upstream, env)
    try:
        st, hd, body = req(port, "GET", "/")
        html = body.decode("utf-8")
        m = re.search(r"const TOKEN = '([^']+)'", html)
        tok = m.group(1) if m else ""
        res["화면 제공·토큰/CSP 주입"] = (st == 200 and "__IPV_TOKEN__" not in html and bool(tok)
                                   and "nonce-" in hd.get("Content-Security-Policy", ""))
        st, _, b = req(port, "GET", "/api/health", {"X-IPV-Token": tok})
        h = json.loads(b)
        res["환경변수 Key 마스킹"] = st == 200 and h["keySource"] == "env" and h["keyMasked"] == KEY[:4] + "********"
        st, _, b = req(port, "GET", "/api/kipris/reg.info?registrationNumber=1099900090000", {"X-IPV-Token": tok})
        res["중계 호출"] = st == 200 and b"<resultCode>00</resultCode>" in b
        st, _, _ = req(port, "GET", "/api/health", {"X-IPV-Token": "bad"})
        res["잘못된 토큰 거부"] = st == 403
        p2 = subprocess.run([binary, "--no-browser"], env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=60)
        res["중복 실행 감지"] = p2.returncode == 0 and "이미 실행 중" in p2.stdout
        st, _, _ = req(port, "POST", "/api/shutdown", {"X-IPV-Token": tok, "Origin": f"http://127.0.0.1:{port}",
                                                       "Content-Type": "application/json"})
        out = p.communicate(timeout=20)[0]
        lines.append(out)
        res["종료 버튼(API)으로 종료"] = st == 200 and p.returncode == 0
        res["잠금 파일 정리"] = not os.path.exists(os.path.join(tmp, "ipv_relay.port"))
        if os.name == "posix":
            port2 = free_port()
            p3, l3 = launch(binary, port2, upstream, env)
            p3.send_signal(signal.SIGINT)
            l3.append(p3.communicate(timeout=20)[0])
            lines += l3
            res["Ctrl+C 종료"] = p3.returncode == 0 and "종료되었습니다" in "".join(l3)
        res["콘솔에 Key 미노출"] = KEY not in "".join(lines) and KEY[10:] not in "".join(lines)
    finally:
        if p.poll() is None:
            p.kill()
        fake.shutdown()
    for k, v in res.items():
        print(("  ok   " if v else "  FAIL ") + k)
    ok = all(res.values())
    print(f"\n실행 파일 스모크: {'통과' if ok else '실패'} {sum(res.values())}/{len(res)}")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("사용법: python packaging/smoke_test.py <실행 파일 경로>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
