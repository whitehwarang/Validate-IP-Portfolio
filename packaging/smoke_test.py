"""빌드한 실행 파일 스모크 테스트(외부 통신 없음: 가짜 KIPRIS 서버 사용).

실행: python packaging/smoke_test.py <실행 파일 경로>
확인: 화면 제공(토큰·CSP 주입), 환경변수 Key 마스킹, 중계 호출, 토큰 거부, 중복 실행 감지,
      종료 버튼(API)·Ctrl+C(POSIX) 종료, 잠금 파일 정리, 콘솔에 Key 미노출,
      시스템 기본 인코딩으로 출력 리디렉션 시 기동·종료, 임시 압축 해제 폴더(_MEI) 정리, 종료 후 프로세스 잔류 없음

실행 파일의 출력은 파이프가 아니라 임시 파일로 받는다. Windows onefile은 부트로더와 본체 두 프로세스라
파이프를 쓰면 한쪽이 남았을 때 읽기가 끝나지 않을 수 있기 때문이다. 모든 대기에는 시간 제한이 있다.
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


def req(port, method, path, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    h = {"Host": f"127.0.0.1:{port}"}
    h.update(headers or {})
    c.request(method, path, body=b"{}" if method == "POST" else None, headers=h)
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read()


def wait_http(port: int, timeout: float = 30) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if req(port, "GET", "/")[0] == 200:
                return True
        except OSError:
            time.sleep(0.3)
    return False


def shutdown(port: int) -> int:
    _, _, body = req(port, "GET", "/")
    m = re.search(r"const TOKEN = '([^']+)'", body.decode("utf-8"))
    st, _, _ = req(port, "POST", "/api/shutdown", {"X-IPV-Token": m.group(1) if m else "", "Origin": f"http://127.0.0.1:{port}",
                                                   "Content-Type": "application/json"})
    return st


def kill_tree(p: subprocess.Popen) -> None:
    if p.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    p.kill()
    try:
        p.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


class Proc:
    """실행 파일 하나. 출력은 임시 파일로 받는다."""

    def __init__(self, binary: str, args: list[str], env: dict, tmp: str, name: str):
        self.log = os.path.join(tmp, f"{name}.log")
        self._fh = open(self.log, "wb")
        self.p = subprocess.Popen([binary, *args], env=env, stdout=self._fh, stderr=subprocess.STDOUT)

    def out(self) -> str:
        with open(self.log, "rb") as fh:
            return fh.read().decode("utf-8", "replace")

    def wait_text(self, text: str, timeout: float = 30) -> bool:
        t0 = time.time()
        while time.time() - t0 < timeout:
            if text in self.out():
                return True
            if self.p.poll() is not None:
                return text in self.out()
            time.sleep(0.2)
        return False

    def wait(self, timeout: float = 20) -> int | None:
        try:
            rc = self.p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(self.p)
            rc = None
        if not self._fh.closed:
            self._fh.close()
        return rc


def leftover_processes(binary: str) -> list[str]:
    """종료 후 같은 이름의 프로세스가 남았는지(onefile은 부트로더+본체 2개 프로세스)."""
    name = os.path.basename(binary)
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH", "/FI", f"IMAGENAME eq {name}"],
                             capture_output=True, text=True, errors="replace", timeout=30).stdout
        return [l for l in out.splitlines() if l.lower().startswith(f'"{name.lower()}"')]
    out = subprocess.run(["ps", "-eo", "pid,args"], capture_output=True, text=True, errors="replace", timeout=30).stdout
    found = []
    for l in out.splitlines()[1:]:
        parts = l.split(None, 2)
        if len(parts) >= 2 and os.path.basename(parts[1]) == name:  # 실행 파일 자신만(명령줄 문자열 포함은 제외)
            found.append(l)
    return found


def lock_files(tmp: str) -> list[str]:
    return [n for n in os.listdir(tmp) if n.startswith("ipv_relay") and n.endswith(".port")]


def lock_files_private(tmp: str) -> bool:
    """실행 중 확인용 포트 파일이 있고, POSIX에서는 사용자 번호가 붙은 이름·본인 전용 권한인지."""
    names = lock_files(tmp)
    if len(names) != 1:
        return False
    if hasattr(os, "getuid"):
        st = os.stat(os.path.join(tmp, names[0]))
        return names[0] == f"ipv_relay_{os.getuid()}.port" and (st.st_mode & 0o077) == 0
    return True


def step(msg: str) -> None:
    print(f"[smoke] {msg}", flush=True)


def main(binary: str) -> int:
    try:
        sys.stdout.reconfigure(line_buffering=True, errors="replace")
    except (AttributeError, ValueError):
        pass
    fake = fake_server.start(0)
    upstream = f"http://127.0.0.1:{fake.server_address[1]}"
    tmp = tempfile.mkdtemp(prefix="ipv_smoke_")
    env = dict(os.environ, KIPRIS_API_KEY=KEY, TMPDIR=tmp, TEMP=tmp, TMP=tmp, PYTHONIOENCODING="utf-8")
    base = ["--no-browser", "--upstream", upstream]
    res: dict[str, bool] = {}
    outs: list[str] = []
    procs: list[Proc] = []
    try:
        step("기동")
        port = free_port()
        main_p = Proc(binary, base + ["--port", str(port)], env, tmp, "main")
        procs.append(main_p)
        started = main_p.wait_text("종료 방법", 60) and wait_http(port, 30)
        res["기동(안내 문구·화면 응답)"] = started
        if not started:
            raise RuntimeError("기동 실패: " + main_p.out()[-2000:])

        res["잠금 파일 생성(사용자 전용)"] = lock_files_private(tmp)
        step("화면·Key·중계·토큰")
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

        step("중복 실행")
        dup = Proc(binary, ["--no-browser"], env, tmp, "dup")
        procs.append(dup)
        rc = dup.wait(60)
        res["중복 실행 감지"] = rc == 0 and "이미 실행 중" in dup.out()

        step("종료 버튼(API)")
        st, _, _ = req(port, "POST", "/api/shutdown", {"X-IPV-Token": tok, "Origin": f"http://127.0.0.1:{port}",
                                                       "Content-Type": "application/json"})
        rc = main_p.wait(20)
        res["종료 버튼(API)으로 종료"] = st == 200 and rc == 0 and "종료되었습니다" in main_p.out()
        res["잠금 파일 정리"] = not lock_files(tmp)

        if os.name == "posix":
            step("Ctrl+C")
            port2 = free_port()
            c = Proc(binary, base + ["--port", str(port2)], env, tmp, "ctrlc")
            procs.append(c)
            c.wait_text("종료 방법", 60)
            c.p.send_signal(signal.SIGINT)
            rc = c.wait(20)
            res["Ctrl+C 종료"] = rc == 0 and "종료되었습니다" in c.out()

        # 시스템 기본 인코딩(PYTHONIOENCODING 없음)으로 출력을 리디렉션해도 기동·종료되는지(영문 Windows 등)
        step("기본 인코딩 리디렉션")
        env_plain = {k: v for k, v in env.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8", "PYTHONUNBUFFERED")}
        port4 = free_port()
        plain = Proc(binary, base + ["--port", str(port4)], env_plain, tmp, "plain")
        procs.append(plain)
        ok4 = plain.wait_text("종료 방법", 60) and wait_http(port4, 30)
        st4 = shutdown(port4) if ok4 else 0
        rc4 = plain.wait(20)
        res["기본 인코딩 출력 리디렉션에서 기동·종료"] = ok4 and st4 == 200 and rc4 == 0 and "Traceback" not in plain.out()

        step("정리 상태")
        time.sleep(1.5)
        res["임시 압축 해제 폴더(_MEI) 정리"] = not [n for n in os.listdir(tmp) if n.startswith("_MEI")]
        left = leftover_processes(binary)
        res["종료 후 프로세스 잔류 없음"] = not left
        if left:
            print("  잔류: " + " | ".join(left), flush=True)
    except Exception as e:  # noqa: BLE001 - 어느 단계에서든 결과를 남기고 실패로 끝낸다
        print(f"[smoke] 오류: {type(e).__name__}: {e}", flush=True)
        res["예외 없이 완료"] = False
    finally:
        for pr in procs:
            kill_tree(pr.p)
            pr.wait(5)
            outs.append(pr.out())
        fake.shutdown()
    res["콘솔에 Key 미노출"] = KEY not in "".join(outs) and KEY[10:] not in "".join(outs)
    for k, v in res.items():
        print(("  ok   " if v else "  FAIL ") + k)
    ok = all(res.values())
    print(f"\n실행 파일 스모크: {'통과' if ok else '실패'} {sum(res.values())}/{len(res)}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("사용법: python packaging/smoke_test.py <실행 파일 경로>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
