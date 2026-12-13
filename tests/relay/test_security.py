"""보안 시나리오: 접속 주소·출처·세션 토큰·허용 목록·Key 비노출·CORS 미허용."""
from __future__ import annotations

import re

import pytest

from relay import security
from relay.config import Config
from conftest import TEST_KEY


# ---- 접속 주소(Host) : DNS 리바인딩 방어 ----
@pytest.mark.parametrize("host", ["evil.example.com", "evil.example.com:{port}", "127.0.0.1:1",
                                  "0.0.0.0:{port}", "192.168.0.10:{port}", ""])
def test_host_header_rejected(relay, host):
    st, _, body = relay.api("GET", "/api/health", host=host.format(port=relay.port) or " ")
    assert st == 403 and body["errorCode"] == "HOST_REJECTED"


def test_host_rejected_for_html_too(relay):
    st, _, body = relay.api("GET", "/", host="attacker.test")
    assert st == 403


def test_localhost_host_allowed(relay):
    st, _, body = relay.api("GET", "/api/health", host=f"localhost:{relay.port}")
    assert st == 200 and body["ok"]


# ---- 출처(Origin) ----
@pytest.mark.parametrize("origin", ["https://evil.example.com", "http://127.0.0.1:1", "null",
                                    "https://127.0.0.1:{port}", "file://"])
def test_foreign_origin_rejected(relay, origin):
    st, _, body = relay.api("POST", "/api/key", body={"key": "x" * 10},
                            origin=origin.format(port=relay.port))
    assert st == 403 and body["errorCode"] == "ORIGIN_REJECTED"
    assert relay.state.keys.get() == TEST_KEY  # Key가 바뀌지 않았다


def test_same_origin_allowed(relay):
    st, _, body = relay.api("GET", "/api/health", origin=relay.origin)
    assert st == 200


# ---- 세션 토큰 ----
def test_missing_token_rejected(relay):
    st, _, body = relay.api("GET", "/api/health", token=False)
    assert st == 403 and body["errorCode"] == "TOKEN_INVALID"


def test_wrong_token_rejected(relay):
    st, _, body = relay.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000",
                            token=False, headers={"X-IPV-Token": "wrong"})
    assert st == 403 and body["errorCode"] == "TOKEN_INVALID"
    assert relay.fake.calls == []  # 업스트림 호출 없음


def test_token_injected_into_html_with_csp_nonce(relay):
    st, hdrs, html = relay.api("GET", "/")
    assert st == 200
    assert relay.token in html and "__IPV_TOKEN__" not in html and "__IPV_NONCE__" not in html
    csp = hdrs["content-security-policy"]
    nonce = re.search(r"'nonce-([^']+)'", csp).group(1)
    assert f'nonce="{nonce}"' in html
    assert "default-src 'none'" in csp and "connect-src 'self'" in csp and "unsafe-inline" not in csp
    # 요청마다 nonce가 바뀐다
    _, hdrs2, _ = relay.api("GET", "/")
    assert hdrs2["content-security-policy"] != csp


def test_security_headers_present(relay):
    _, hdrs, _ = relay.api("GET", "/")
    assert hdrs["x-content-type-options"] == "nosniff"
    assert hdrs["x-frame-options"] == "DENY"
    assert hdrs["referrer-policy"] == "no-referrer"
    assert hdrs["cache-control"] == "no-store"


# ---- CORS 미허용 ----
def test_no_cors_headers_anywhere(relay):
    for method, path in [("GET", "/"), ("GET", "/api/health"),
                         ("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")]:
        _, hdrs, _ = relay.request(method, path, origin=relay.origin)
        assert not any(k.startswith("access-control-") for k in hdrs), path


def test_preflight_options_refused(relay):
    st, hdrs, _ = relay.request("OPTIONS", "/api/kipris/reg.info", origin="https://evil.example.com",
                                headers={"Access-Control-Request-Method": "GET"})
    assert st == 405
    assert not any(k.startswith("access-control-") for k in hdrs)


# ---- 개방형 프록시 금지 ----
@pytest.mark.parametrize("path", [
    "/api/kipris/http://evil.example.com/",
    "/api/kipris/..%2F..%2Fetc",
    "/api/kipris/CorpBsApplicantService",
    "/api/kipris/reg.unknown",
    "/api/kipris/",
])
def test_operation_allowlist(relay, path):
    st, _, body = relay.api("GET", path)
    assert st in (403, 404)
    assert relay.fake.calls == []


@pytest.mark.parametrize("query,code", [
    ("registrationNumber=1099900010000&accessKey=STOLEN", "BAD_PARAMS"),
    ("registrationNumber=1099900010000&ServiceKey=STOLEN", "BAD_PARAMS"),
    ("registrationNumber=1099900010000&servicekey=STOLEN", "BAD_PARAMS"),
    ("registrationNumber=1099900010000&url=http://evil", "BAD_PARAMS"),
    ("registrationNumber=1099900010000&registrationNumber=1099900020000", "BAD_PARAMS"),
    ("registrationNumber=10999000100", "BAD_PARAMS"),
    ("registrationNumber=1099900010000%26accessKey%3Dx", "BAD_PARAMS"),
    ("", "BAD_PARAMS"),
])
def test_parameter_validation(relay, query, code):
    st, _, body = relay.api("GET", f"/api/kipris/reg.info?{query}")
    assert st == 400 and body["errorCode"] == code
    assert relay.fake.calls == []


def test_oversized_body_rejected(relay):
    st, _, body = relay.api("POST", "/api/key", body=b"{" + b" " * 40000 + b"}")
    assert st == 413


def test_non_json_body_rejected(relay):
    st, _, body = relay.api("POST", "/api/key", body=b"key=abc", headers={"Content-Type": "text/plain"})
    assert st == 415


# ---- API Key 비노출 ----
def test_key_never_in_responses_or_console(relay, capsys):
    relay.state.cfg.verbose = True
    outs = []
    outs.append(relay.request("GET", "/api/health"))
    outs.append(relay.request("GET", "/api/kipris/reg.info?registrationNumber=1099900010000"))
    relay.fake.fail_next = [500, 500, 500]
    outs.append(relay.request("GET", "/api/kipris/reg.info?registrationNumber=1099900010000"))
    outs.append(relay.request("GET", "/"))
    secret = TEST_KEY
    for st, hdrs, raw in outs:
        assert secret.encode() not in raw
        assert secret not in " ".join(f"{k}:{v}" for k, v in hdrs.items())
    cap = capsys.readouterr()
    assert secret not in cap.out and secret not in cap.err
    # 가짜 서버 기록(업스트림 요청)에는 Key 파라미터가 따로 분리되어 있다
    assert all("accessKey" not in q and "ServiceKey" not in q for _, q in relay.fake.calls)


def test_health_shows_masked_key_only(relay):
    _, _, body = relay.api("GET", "/api/health")
    assert body["keySet"] is True and body["keySource"] == "env"
    assert body["keyMasked"] == TEST_KEY[:4] + "********"
    assert TEST_KEY not in str(body)


def test_key_set_and_clear(relay):
    st, _, body = relay.api("POST", "/api/key", body={"key": "synthetic_NEWKEY_987654"})
    assert st == 200 and body["keySource"] == "ui" and body["keyMasked"] == "synt********"
    assert "NEWKEY" not in str(body)
    st, _, body = relay.api("DELETE", "/api/key")
    assert st == 200 and body["keySet"] is False
    st, _, body = relay.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
    assert st == 400 and body["errorCode"] == "KEY_MISSING"


@pytest.mark.parametrize("bad", ["", "short", "has space inside!", "a" * 300, "키한글키한글키한글"])
def test_key_format_rejected(relay, bad):
    st, _, body = relay.api("POST", "/api/key", body={"key": bad})
    assert st == 400


def test_scrub_masks_key_params():
    s = security.scrub("https://x/y?a=1&accessKey=SECRET123&ServiceKey=SECRET456 SECRET789", "SECRET789")
    assert "SECRET123" not in s and "SECRET456" not in s and "SECRET789" not in s


def test_mask_key():
    assert security.mask_key("ABCDEFGHIJ") == "ABCD********"
    assert security.mask_key(None) == ""


# ---- 바인딩 주소 ----
@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.0.1", "localhost"])
def test_config_rejects_non_loopback_bind(host):
    with pytest.raises(ValueError):
        Config(host=host).validate()


@pytest.mark.parametrize("rate", [0, -1, 50.5, 100])
def test_config_rejects_rate_over_50(rate):
    with pytest.raises(ValueError):
        Config(rate_per_sec=rate).validate()


def test_server_socket_bound_to_loopback(relay):
    assert relay.server.server_address[0] == "127.0.0.1"


def test_upstream_allowlist_has_no_llm_hosts():
    """지시서 §11.2: 초기 버전의 허용 목록에는 어떤 LLM 호스트도 넣지 않는다."""
    from relay import kipris
    assert set(kipris.UPSTREAMS) == {"kipris"}
    assert all(op.upstream == "kipris" for op in kipris.OPERATIONS.values())
    text = " ".join(kipris.UPSTREAMS.values()).lower() + " " + Config().upstream_base.lower()
    for host in ("openai", "anthropic", "claude", "gemini", "googleapis", "generativelanguage"):
        assert host not in text
    assert Config().upstream_base == "https://plus.kipris.or.kr"


def test_unknown_upstream_refused():
    import dataclasses
    from relay import kipris
    op = dataclasses.replace(kipris.OPERATIONS["reg.info"], upstream="llm")
    client = kipris.KiprisClient(Config())
    with pytest.raises(kipris.RelayError) as e:
        client.build_url(op, [("registrationNumber", "1012345670000")], "synthetic_x")
    assert e.value.code == "OPERATION_NOT_ALLOWED"


def test_upstream_body_key_redacted():
    """방어용: 업스트림이 Key를 응답에 되돌려 보내도 화면으로 전달하지 않는다."""
    from relay.kipris import redact_key
    key = "synthetic_ECHO+KEY/abc=="
    import urllib.parse
    body = f"<x>{key}</x><y>{urllib.parse.quote(key, safe='')}</y><z>{urllib.parse.quote_plus(key)}</z>".encode()
    out = redact_key(body, key)
    assert key.encode() not in out
    assert urllib.parse.quote(key, safe="").encode() not in out and urllib.parse.quote_plus(key).encode() not in out
    assert out.count(b"synt********") == 3
    assert redact_key(b"<ok/>", key) == b"<ok/>"


# ---- 보안 점검(2026-12-13)으로 추가 ----------------------------------------

@pytest.mark.parametrize("url,ok", [
    ("http://127.0.0.1:8799", True),
    ("http://localhost:8799/", True),
    ("http://127.0.0.1:@evil.example.com", False),       # 사용자 정보로 다른 호스트 지정
    ("http://127.0.0.1:8799@evil.example.com", False),
    ("http://localhost.evil.example.com:80", False),
    ("http://127.0.0.1:8799/path", False),
    ("https://127.0.0.1:8799", False),
    ("http://127.0.0.1", False),                          # 포트 없음
    ("http://127.0.0.1:99999", False),                    # 잘못된 포트
])
def test_test_upstream_must_be_local(url, ok):
    from relay.__main__ import local_test_upstream_ok
    assert local_test_upstream_ok(url) is ok


def test_upstream_cli_rejects_userinfo_bypass():
    from relay.__main__ import parse_args
    with pytest.raises(SystemExit):
        parse_args(["--upstream", "http://127.0.0.1:@evil.example.com", "--no-browser"])


def test_upstream_redirect_not_followed(relay_factory):
    """업스트림이 다른 주소로 리디렉션해도 따라가지 않는다(Key가 붙은 요청이 다른 곳으로 가거나 그 응답이 화면에 전달되지 않음)."""
    import http.server
    import threading
    hits = []

    class Target(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass

    target = http.server.HTTPServer(("127.0.0.1", 0), Target)
    threading.Thread(target=target.serve_forever, daemon=True).start()
    loc = f"http://127.0.0.1:{target.server_address[1]}/steal"

    class Redir(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", loc)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass

    redir = http.server.HTTPServer(("127.0.0.1", 0), Redir)
    threading.Thread(target=redir.serve_forever, daemon=True).start()
    try:
        rf = relay_factory()
        rf.state.client.cfg.upstream_base = f"http://127.0.0.1:{redir.server_address[1]}"
        rf.state.client.cfg.max_retries = 0
        st, _, body = rf.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
        assert st == 502 and body["errorCode"] == "UPSTREAM_HTTP_ERROR" and "302" in body["detail"]
        assert hits == []
    finally:
        target.shutdown()
        redir.shutdown()


def test_csp_has_no_worker_or_data_images(relay):
    st, hdrs, _ = relay.request("GET", "/", token=False)
    pol = hdrs["content-security-policy"]
    assert "worker-src 'none'" in pol and "data:" not in pol and "blob:" not in pol


def test_idle_connections_time_out():
    from relay.server import Handler
    assert Handler.timeout and Handler.timeout <= 300


@pytest.mark.skipif(not hasattr(__import__("os"), "getuid"), reason="POSIX 전용(Windows TEMP는 사용자별)")
def test_lock_file_is_per_user_and_ignores_foreign_or_symlink(tmp_path, monkeypatch):
    import os
    import relay.__main__ as m
    lock = tmp_path / f"ipv_relay_{os.getuid()}.port"
    monkeypatch.setattr(m, "LOCK_FILE", lock)
    m.write_lock(8754)
    assert lock.read_text() == "8754" and (lock.stat().st_mode & 0o077) == 0
    assert m.read_lock() == "8754"
    # 심볼릭 링크는 따라가 덮어쓰지 않고, 읽지도 않는다
    lock.unlink()
    victim = tmp_path / "victim.txt"
    victim.write_text("keep")
    lock.symlink_to(victim)
    m.write_lock(9999)
    assert victim.read_text() == "keep"
    assert m.read_lock() is None
    assert m.existing_instance_port() is None
