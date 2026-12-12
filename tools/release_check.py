"""릴리스 게이트(지시서 §20) 자동 점검.

    python tools/release_check.py [--extra dist] [--history]

- API Key 검색: 환경변수 KIPRIS_API_KEY의 값으로 추적 파일(git ls-files)과 --extra 경로(빌드 산출물
  포함, 바이너리도 바이트 단위로)를 검색한다. --history를 주면 git 전체 이력도 검색한다.
  Key 값은 명령 인자로 넘기지 않고(git grep -f - 표준입력) 출력에도 찍지 않는다. 결과는 건수와 파일명만.
- index.html 외부 리소스 참조(script/link/img/iframe 등의 src·href, CSS url(), @import, 외부 fetch) 0건
- 중계기 127.0.0.1 바인딩 강제, 호출 속도 상한 50, CSP default-src 'none'
- 가상 데이터 내장본 동기화, 필수 문서 존재

자동으로 확인할 수 없는 항목(문서와 구현의 일치, 미검증 항목 정리, 사용자 승인)은 사람이 확인한다.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DOCS = ["README.md", "API_SPEC.md", "TEST_REPORT.md", "SECURITY.md", "ROADMAP.md", "THIRD_PARTY_LICENSES.md"]
# XLSX 내부 XML의 네임스페이스 식별자(불러오지 않는 문자열)
NS_HOSTS = ("schemas.openxmlformats.org", "purl.org", "www.w3.org")


def check_key(extra: list[str], history: bool) -> tuple[str, str]:
    key = os.environ.get("KIPRIS_API_KEY", "").strip()
    if not key:
        return "미검증", "환경변수 KIPRIS_API_KEY가 없어 검색하지 못함"
    needles = {key.encode(), urllib.parse.quote(key, safe="").encode(), urllib.parse.quote_plus(key).encode()}
    hits: list[str] = []
    try:
        tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.split(b"\0")
    except (OSError, subprocess.CalledProcessError):
        return "미검증", "git을 실행할 수 없어 저장소 검색을 하지 못함(git 설치 후 다시 실행)"
    files = [ROOT / f.decode() for f in tracked if f]
    for e in extra:
        p = Path(e)
        files += [x for x in p.rglob("*") if x.is_file()] if p.is_dir() else [p]
    for f in files:
        try:
            data = f.read_bytes()
        except OSError:
            continue
        if any(n in data for n in needles):
            hits.append(str(f.relative_to(ROOT) if f.is_relative_to(ROOT) else f))
    scope = f"추적 파일 {len(tracked) - 1}개" + (f" + 추가 경로 {', '.join(extra)}" if extra else "")
    if history:
        revs = subprocess.run(["git", "rev-list", "--all"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout.split()
        pat = "\n".join(n.decode() for n in needles) + "\n"
        for i in range(0, len(revs), 100):  # Windows 명령줄 길이 제한 때문에 나눠서 검색
            r = subprocess.run(["git", "grep", "-l", "-F", "-f", "-", *revs[i:i + 100]], cwd=ROOT, input=pat,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.stdout.strip():
                hits += ["(이력) " + line for line in r.stdout.split()]
        scope += f" + git 이력 커밋 {len(revs)}개"
    if hits:
        return "실패", f"{scope}에서 {len(hits)}건: " + ", ".join(hits[:10])
    return "통과", f"{scope}에서 0건"


def check_external(html: str) -> tuple[str, str]:
    bad = []
    for m in re.finditer(r"<(script|link|img|iframe|object|embed|audio|video|source|frame)\b[^>]*?\b(src|href)\s*=\s*['\"]?([^'\" >]+)", html, re.I):
        bad.append(m.group(0)[:80])
    for m in re.finditer(r"url\(\s*['\"]?(https?:)?//", html, re.I):
        bad.append(m.group(0))
    for m in re.finditer(r"@import", html):
        bad.append("@import")
    for m in re.finditer(r"(fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon)\s*\(\s*['\"`]\s*(https?:|wss?:)?//", html):
        bad.append(m.group(0))
    for m in re.finditer(r"https?://([^/\s\"'<>`)]+)", html):
        if m.group(1) not in NS_HOSTS:
            bad.append(m.group(0))
    return ("통과", "외부 리소스 참조 0건(XLSX XML 네임스페이스 식별자만 존재)") if not bad else ("실패", f"{len(bad)}건: " + "; ".join(bad[:5]))


def check_relay() -> list[tuple[str, str, str]]:
    from relay import kipris, security
    from relay.config import MAX_RATE_PER_SEC, Config
    out = []
    try:
        Config(host="0.0.0.0").validate()
        out.append(("127.0.0.1 바인딩 강제", "실패", "0.0.0.0 설정이 거부되지 않음"))
    except ValueError:
        out.append(("127.0.0.1 바인딩 강제", "통과", f"기본값 {Config().host}, 다른 주소 거부"))
    try:
        Config(rate_per_sec=MAX_RATE_PER_SEC + 1).validate()
        out.append(("호출 속도 상한", "실패", "상한 초과 설정이 거부되지 않음"))
    except ValueError:
        out.append(("호출 속도 상한", "통과", f"초당 {MAX_RATE_PER_SEC:g}회 초과 설정 거부"))
    c = security.csp("x")
    ok = "default-src 'none'" in c and "unsafe-inline" not in c and "connect-src 'self'" in c
    out.append(("CSP", "통과" if ok else "실패", c.split(";")[0] + ", connect-src 'self', unsafe-inline 없음" if ok else c))
    ups = set(kipris.UPSTREAMS)
    out.append(("업스트림 허용 목록", "통과" if ups == {"kipris"} else "실패", "KIPRIS Plus만(LLM 호스트 없음)" if ups == {"kipris"} else str(ups)))
    return out


def main() -> int:
    try:
        sys.stdout.reconfigure(errors="replace", line_buffering=True)
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", action="append", default=[], help="추가로 Key를 검색할 경로(예: dist)")
    ap.add_argument("--history", action="store_true", help="git 전체 이력도 검색")
    a = ap.parse_args()
    rows = []
    rows.append(("API Key 검색", *check_key(a.extra, a.history)))
    rows.append(("index.html 외부 리소스", *check_external((ROOT / "web" / "index.html").read_text(encoding="utf-8"))))
    rows += check_relay()
    sync = subprocess.run([sys.executable, "tools/sync_synthetic.py", "--check"], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    rows.append(("가상 데이터 내장본 동기화", "통과" if sync.returncode == 0 else "실패", sync.stdout.strip() or sync.stderr.strip()))
    missing = [d for d in DOCS if not (ROOT / d).is_file()]
    rows.append(("필수 문서", "통과" if not missing else "실패", "모두 있음" if not missing else "없음: " + ", ".join(missing)))
    w = max(len(r[0]) for r in rows)
    print("릴리스 게이트 자동 점검 (Key 값은 출력하지 않음)")
    for name, res, note in rows:
        print(f"  [{res}] {name.ljust(w)}  {note}")
    print("  [수동] 문서·구현 일치, 미검증 항목 정리, 사용자 승인은 사람이 확인")
    return 1 if any(r[1] == "실패" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
