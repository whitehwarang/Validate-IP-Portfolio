"""진입점: 기동, 포트 선택, 중복 실행 처리, 브라우저 실행, 종료 처리.

    python -m relay            # 일반 실행
    python -m relay --dev      # 개발 모드(index.html 수정 즉시 반영, 브라우저 자동 실행 안 함)
"""
from __future__ import annotations

import argparse
import http.client
import os
import sys
import tempfile
import threading
import urllib.parse
import webbrowser
from pathlib import Path

from . import APP_NAME_KO, __version__
from .config import MAX_RATE_PER_SEC, Config
from .security import key_format_ok, mask_key
from .server import INSTANCE_MARK, INSTANCE_PATH, RelayHTTPServer, RelayState, idle_watcher

OFFICIAL_UPSTREAM = "https://plus.kipris.or.kr"
# 실행 중 확인용 포트 파일. Windows의 TEMP는 사용자별이지만 POSIX의 /tmp는 공용이므로 사용자 번호를 붙인다.
LOCK_FILE = Path(tempfile.gettempdir()) / (
    f"ipv_relay_{os.getuid()}.port" if hasattr(os, "getuid") else "ipv_relay.port")


def _lock_owned_by_me(path: Path) -> bool:
    """다른 사용자가 만든 파일·링크는 믿지 않는다(POSIX). Windows는 TEMP가 사용자별이라 검사하지 않는다."""
    if not hasattr(os, "getuid"):
        return True
    try:
        st = path.lstat()
    except OSError:
        return False
    import stat
    return stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()


def read_lock() -> str | None:
    if not _lock_owned_by_me(LOCK_FILE):
        return None
    try:
        return LOCK_FILE.read_text().strip()
    except OSError:
        return None


def write_lock(port: int) -> None:
    """심볼릭 링크를 따라가지 않고, 다른 사용자 파일은 덮어쓰지 않는다."""
    try:
        if LOCK_FILE.is_symlink() or (LOCK_FILE.exists() and not _lock_owned_by_me(LOCK_FILE)):
            return
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(LOCK_FILE, flags, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(str(port))
    except OSError:
        pass


def local_test_upstream_ok(url: str) -> bool:
    """테스트용 업스트림은 http://127.0.0.1:포트 또는 http://localhost:포트 형태만 허용한다.
    문자열 앞부분만 보면 'http://127.0.0.1:@다른호스트'처럼 사용자 정보를 이용해 다른 호스트로 보낼 수 있다."""
    try:
        u = urllib.parse.urlsplit(url)
        port = u.port
    except ValueError:
        return False
    return (u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost") and port is not None
            and u.username is None and u.password is None and u.path in ("", "/")
            and not u.query and not u.fragment and "@" not in u.netloc)


def parse_args(argv=None) -> Config:
    p = argparse.ArgumentParser(prog="IPPortfolioValidator", description=APP_NAME_KO)
    p.add_argument("--port", type=int, default=8754, help="기본 포트(사용 중이면 자동 변경)")
    p.add_argument("--dev", action="store_true", help="개발 모드")
    p.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않음")
    p.add_argument("--rate", type=float, default=MAX_RATE_PER_SEC,
                   help=f"초당 최대 호출 수(최대 {MAX_RATE_PER_SEC:g})")
    p.add_argument("--concurrency", type=int, default=8, help="동시 요청 수(1~16)")
    p.add_argument("--idle-timeout", type=float, default=0.0,
                   help="화면 연결이 없을 때 자동 종료까지 대기 시간(분). 0이면 사용 안 함")
    p.add_argument("--proxy", default=None, help="수동 프록시 주소(예: http://proxy.example:8080)")
    p.add_argument("--cafile", default=None, help="추가로 신뢰할 CA 인증서 파일(PEM)")
    p.add_argument("--verbose", action="store_true", help="요청 경로를 콘솔에 표시(쿼리·Key 제외)")
    p.add_argument("--upstream", default=OFFICIAL_UPSTREAM, help=argparse.SUPPRESS)  # 테스트 전용
    a = p.parse_args(argv)
    if a.upstream != OFFICIAL_UPSTREAM and not local_test_upstream_ok(a.upstream):
        p.error("--upstream은 테스트용 로컬 주소(http://127.0.0.1:포트)만 허용됩니다.")
    cfg = Config(port=a.port, dev=a.dev, open_browser=not (a.no_browser or a.dev), rate_per_sec=a.rate,
                 max_concurrency=a.concurrency, idle_timeout_min=a.idle_timeout, proxy=a.proxy,
                 cafile=a.cafile, upstream_base=a.upstream, verbose=a.verbose)
    try:
        cfg.validate()
    except ValueError as e:
        p.error(str(e))
    return cfg


def existing_instance_port() -> int | None:
    """이미 실행 중인 중계기가 있으면 그 포트를 돌려준다."""
    try:
        port = int(read_lock() or "")
    except ValueError:
        return None
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1.5)
        conn.request("GET", INSTANCE_PATH, headers={"Host": f"127.0.0.1:{port}"})
        r = conn.getresponse()
        ok = r.status == 200 and r.read() == INSTANCE_MARK
        conn.close()
        return port if ok else None
    except OSError:
        return None


def bind(state: RelayState, preferred: int) -> RelayHTTPServer:
    try:
        return RelayHTTPServer(state, preferred)
    except OSError:
        print(f"[안내] 기본 포트 {preferred}이(가) 사용 중이어서 다른 포트를 사용합니다.", flush=True)
        return RelayHTTPServer(state, 0)


def _safe_console() -> None:
    """콘솔·파이프 인코딩이 한글을 못 쓰는 환경(예: 영문 Windows에서 출력 리디렉션)에서도 죽지 않게 한다."""
    # 실행 파일은 PYTHONIOENCODING 등 환경변수를 무시하므로 여기서 정한다. 콘솔 창(WriteConsoleW)이나
    # 한글 코드 페이지는 그대로 두고, 한글을 못 쓰는 인코딩(예: 영문 Windows의 cp1252 리디렉션)일 때만 UTF-8로 바꾼다.
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        try:
            "가".encode(stream.encoding or "ascii")
            ok = True
        except (UnicodeEncodeError, LookupError):
            ok = False
        try:
            if ok:
                stream.reconfigure(errors="replace", line_buffering=True)  # 파이프·파일로 받아도 줄마다 바로 보이게
            else:
                stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except (AttributeError, ValueError):
            pass


def main(argv=None) -> int:
    _safe_console()
    cfg = parse_args(argv)
    if not cfg.dev:
        port = existing_instance_port()
        if port:
            url = f"http://127.0.0.1:{port}/"
            print(f"[안내] 프로그램이 이미 실행 중입니다. 기존 화면을 엽니다: {url}", flush=True)
            if cfg.open_browser:
                webbrowser.open(url)
            return 0

    state = RelayState(cfg)
    env_key = os.environ.get("KIPRIS_API_KEY", "").strip()
    if env_key:
        if key_format_ok(env_key):
            state.keys.set(env_key, "env")
        else:
            print("[주의] 환경변수 KIPRIS_API_KEY의 형식이 올바르지 않아 사용하지 않습니다.", flush=True)

    server = bind(state, cfg.port)
    port = server.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    if not cfg.dev:
        write_lock(port)

    line = "=" * 64
    print(line)
    print(f" {APP_NAME_KO} (IP Portfolio Validator) v{__version__}")
    print(line)
    print(f" 접속 주소 : {url}")
    print(f" 실행 모드 : {'개발 모드' if cfg.dev else '실제 조회 모드'}")
    print(f" API Key   : {'환경변수에서 불러옴 (' + mask_key(env_key) + ')' if state.keys.get() else '화면에서 입력하세요'}")
    print(f" 호출 제한 : 초당 {cfg.rate_per_sec:g}회, 동시 {cfg.max_concurrency}건")
    if cfg.idle_timeout_min:
        print(f" 자동 종료 : 화면 연결이 {cfg.idle_timeout_min:g}분 동안 없으면 종료")
    print(line)
    print(" 종료 방법 : 이 창을 닫거나 Ctrl+C를 누르세요. 화면의 [프로그램 종료] 버튼도 됩니다.")
    print(line, flush=True)

    if cfg.idle_timeout_min > 0:
        threading.Thread(target=idle_watcher, args=(state,), daemon=True).start()
    if cfg.open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\n[중계기] Ctrl+C 입력으로 종료합니다.", flush=True)
    finally:
        server.server_close()
        state.keys.clear()
        if not cfg.dev:
            try:
                if read_lock() == str(port):
                    LOCK_FILE.unlink()
            except OSError:
                pass
    print("[중계기] 종료되었습니다.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
