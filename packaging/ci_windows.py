"""GitHub Actions(Windows)에서 빌드·검증을 실행하고 결과를 주석(::notice/::error)과 작업 요약으로 남긴다.

실행: python packaging/ci_windows.py            (저장소 루트, Windows)
순서: build_exe.ps1(가상환경·pytest·JS·PyInstaller·스모크·릴리스 점검) → 기동 시간 측정
      → 브라우저 E2E(개발 모드 / 실행 파일) → 두 결과의 엑셀 시트 값 비교
외부 통신: 패키지 설치뿐(가짜 KIPRIS 서버 사용, 실제 API Key 미사용).
실행 결과의 개인정보·Key는 없다(가상 데이터만 사용).
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "packaging"))
sys.path.insert(0, str(ROOT / "tests" / "fake_kipris"))

notes: list[tuple[str, str, str]] = []  # (level, title, message)


def run(cmd, env=None, timeout=1800) -> tuple[int, str]:
    """출력을 실시간으로 로그에 남기며 실행한다. 시간 초과 시 프로세스 트리를 끝내고 -9를 돌려준다."""
    import threading
    p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    buf: list[str] = []

    def pump():
        for raw in iter(p.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip("\r\n")
            buf.append(line)
            print(line, flush=True)

    t = threading.Thread(target=pump, daemon=True)
    t.start()
    try:
        rc = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"[ci] 시간 초과({timeout}초): {cmd}", flush=True)
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        p.kill()
        rc = -9
    t.join(10)
    if t.is_alive():
        print("[ci] 프로세스는 끝났지만 하위 프로세스가 출력 핸들을 잡고 있음(잔류 프로세스 의심)", flush=True)
        buf.append("[ci] 잔류 하위 프로세스 의심")
    return rc, "\n".join(buf)


def add(level: str, title: str, lines: list[str]) -> None:
    notes.append((level, title, "\n".join(lines)))


def esc(s: str) -> str:
    return s.replace("%", "%25").replace("\r", "").replace("\n", "%0A")


def esc_prop(s: str) -> str:
    return esc(s).replace(":", "%3A").replace(",", "%2C")


def build() -> str | None:
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("PSModulePath", None)  # PowerShell 7의 모듈 경로가 5.1에 섞이지 않게(사용자가 직접 실행하는 환경과 같게)
    rc, out = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", r"packaging\build_exe.ps1"], env, 1500)
    summary = []
    m = re.search(r"(\d+) passed(?:, (\d+) \w+)*", out)
    summary.append("pytest(중계기): " + (m.group(0) if m else "결과 줄 없음"))
    m = re.search(r"JS 테스트: [^\n]+", out)
    summary.append(m.group(0) if m else "JS 테스트: 결과 줄 없음")
    m = re.search(r"실행 파일 스모크: [^\n]+", out)
    summary.append(m.group(0) if m else "실행 파일 스모크: 결과 줄 없음")
    summary += [l.strip() for l in out.splitlines() if re.match(r"\s+(ok|FAIL)\s{2,}", l) and "›" not in l]
    summary += [l.strip() for l in out.splitlines() if re.match(r"\s+\[(통과|실패|미검증)\]", l)]
    add("notice" if rc == 0 else "error", f"build_exe.ps1 종료 코드 {rc}", summary)
    exes = sorted(glob.glob(str(ROOT / "dist" / "IPPortfolioValidator_v*.exe")))
    return exes[-1] if rc == 0 and exes else None


def startup_times(exe: str) -> None:
    import fake_server
    from smoke_test import free_port, shutdown, wait_http
    fake = fake_server.start(0)
    up = f"http://127.0.0.1:{fake.server_address[1]}"
    tmp = tempfile.mkdtemp(prefix="ipv_ci_")
    env = dict(os.environ, KIPRIS_API_KEY="synthetic_CIKEY_1234567890", TEMP=tmp, TMP=tmp)
    times = []
    try:
        for _ in range(3):
            port = free_port()
            t0 = time.perf_counter()
            p = subprocess.Popen([exe, "--no-browser", "--port", str(port), "--upstream", up], env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            ok = wait_http(port, 60)
            times.append(time.perf_counter() - t0 if ok else None)
            if ok:
                shutdown(port)
            try:
                p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                p.kill()
    finally:
        fake.shutdown()
    data = Path(exe).read_bytes()
    lines = [f"파일: {Path(exe).name}", f"크기: {len(data) / 1048576:.1f} MB",
             "SHA-256: " + hashlib.sha256(data).hexdigest(),
             "기동(화면 응답까지) 초: " + ", ".join("실패" if t is None else f"{t:.2f}" for t in times)]
    add("notice" if None not in times else "error", "실행 파일 정보", lines)


def js_with_openpyxl() -> None:
    """빌드 가상환경에는 openpyxl이 없어 엑셀 검사 JS 시험이 미검증이 되므로, openpyxl이 있는 Python으로 한 번 더 돌린다."""
    rc, out = run(["node", "tests/js/run.js"], dict(os.environ, PYTHON=sys.executable, PYTHONIOENCODING="utf-8"), 600)
    m = re.search(r"JS 테스트: [^\n]+", out)
    line = m.group(0) if m else f"종료 코드 {rc}"
    add("notice" if rc == 0 and "미검증" not in line else "error", "JS 단위 테스트(openpyxl 있는 Python)", [line])


def e2e(exe: str | None) -> None:
    npm_root = subprocess.run("npm root -g", shell=True, capture_output=True, text=True, errors="replace").stdout.strip()
    tmp = Path(tempfile.mkdtemp(prefix="ipv_e2e_"))
    base = dict(os.environ, NODE_PATH=npm_root, PYTHON=sys.executable, PYTHONIOENCODING="utf-8")
    res = []
    rc1, out1 = run(["node", "tests/e2e/smoke.js"], dict(base, IPV_DUMP=str(tmp / "dev.json")), 600)
    res.append(("개발 모드", rc1, out1))
    if exe:
        rc2, out2 = run(["node", "tests/e2e/smoke.js"], dict(base, IPV_DUMP=str(tmp / "exe.json"), IPV_RELAY_BIN=exe), 600)
        res.append(("실행 파일", rc2, out2))
    lines, bad = [], False
    for name, rc, out in res:
        m = re.search(r"E2E (스모크: 통과 \d+|실패:[^\n]*)", out)
        lines.append(f"{name}: " + (m.group(0) if m else f"종료 코드 {rc}"))
        lines += ["  " + l.strip() for l in out.splitlines() if l.startswith("  ok ")]
        bad |= rc != 0
    if exe and all(rc == 0 for _, rc, _ in res):
        a = json.loads((tmp / "dev.json").read_text(encoding="utf-8"))
        b = json.loads((tmp / "exe.json").read_text(encoding="utf-8"))
        same = a == b
        lines.append(f"엑셀 시트 값 비교(개발 모드 vs 실행 파일): {'일치' if same else '불일치'} (시트 {len(a)}개)")
        bad |= not same
    add("error" if bad else "notice", "브라우저 E2E(Windows, Chromium)", lines)


def main() -> int:
    try:
        sys.stdout.reconfigure(errors="replace", line_buffering=True)
    except (AttributeError, ValueError):
        pass
    exe = build()
    if exe:
        startup_times(exe)
    js_with_openpyxl()
    e2e(exe)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    for level, title, msg in notes:
        print(f"::{level} title={esc_prop(title)}::{esc(msg)}", flush=True)
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            for level, title, msg in notes:
                fh.write(f"### {'✅' if level == 'notice' else '❌'} {title}\n\n```\n{msg}\n```\n\n")
    return 0 if exe and all(l == "notice" for l, _, _ in notes) else 1


if __name__ == "__main__":
    sys.exit(main())
