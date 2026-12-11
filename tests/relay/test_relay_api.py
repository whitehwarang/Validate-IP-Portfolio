"""중계 동작: 응답 무변경 전달, 재시도, 호출 속도 제한, 취소, 연결 테스트, 종료."""
from __future__ import annotations

import threading
import time

from conftest import TEST_KEY

from relay.kipris import RateLimiter


def test_passthrough_unchanged(relay):
    import fake_server
    st, hdrs, raw = relay.request("GET", "/api/kipris/reg.info?registrationNumber=1099900090000")
    assert st == 200
    assert raw.decode("utf-8") == fake_server.render(relay.fake.data, "reg.info",
                                                     {"registrationNumber": "1099900090000"})
    assert hdrs["x-ipv-upstream-status"] == "200" and hdrs["x-ipv-attempts"] == "1"
    assert relay.fake.calls == [("reg.info", {"registrationNumber": "1099900090000"})]


def test_each_operation_reaches_expected_upstream(relay):
    cases = {
        "reg.info": "registrationNumber=1099900010000",
        "reg.lastRightHolder": "registrationNumber=1099900010000",
        "patent.search": "applicant=120999900001&lastvalue=R&patent=true&utility=true&pageNo=1&numOfRows=500",
        "patent.biblio": "applicationNumber=1020189900001",
        "patent.cpc": "applicationNumber=1020189900001",
        "patent.claim": "applicationNumber=1020189900001",
        "trademark.search": "applicantName=120999900001&registration=true&trademark=true&character=true",
        "trademark.goods": "applicationNumber=4020209900002",
        "trademark.simcode": "applicationNumber=4020209900002",
        "design.search": "applicantName=120999900001&registration=true&etc=true",
    }
    for op, q in cases.items():
        st, _, raw = relay.request("GET", f"/api/kipris/{op}?{q}")
        assert st == 200, op
        assert b"<resultCode>00</resultCode>" in raw, op
    assert [c[0] for c in relay.fake.calls] == list(cases)
    # 허용 목록 = 위 오퍼레이션뿐(쓰지 않는 오퍼레이션은 열어 두지 않는다)
    from relay.kipris import OPERATIONS
    assert set(OPERATIONS) == set(cases)


def test_kipris_error_code_passed_through(relay_factory):
    rf = relay_factory(key="NOT_SYNTHETIC_KEY_123")
    st, _, raw = rf.request("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
    assert st == 200 and b"<resultCode>30</resultCode>" in raw


def test_retry_on_5xx_then_success(relay):
    relay.fake.fail_next = [503, 502]
    st, hdrs, raw = relay.request("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
    assert st == 200 and hdrs["x-ipv-attempts"] == "3"
    assert len(relay.fake.calls) == 3


def test_retry_gives_up(relay):
    relay.fake.fail_next = [500, 500, 500, 500]
    st, _, body = relay.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
    assert st == 502 and body["errorCode"] == "UPSTREAM_HTTP_ERROR"
    assert len(relay.fake.calls) == 3  # 최초 1 + 재시도 2


def test_no_retry_on_4xx_and_429(relay):
    relay.fake.fail_next = [404]
    st, _, body = relay.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
    assert body["errorCode"] == "UPSTREAM_HTTP_ERROR" and len(relay.fake.calls) == 1
    relay.fake.fail_next = [429]
    st, _, body = relay.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
    assert st == 429 and body["errorCode"] == "QUOTA_EXCEEDED" and len(relay.fake.calls) == 2


def test_network_error_classified(relay_factory):
    rf = relay_factory()
    rf.state.client.cfg.upstream_base = "http://127.0.0.1:9"  # 닫힌 포트
    rf.state.client.cfg.max_retries = 0
    st, _, body = rf.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
    assert st == 502 and body["errorCode"] == "NETWORK_ERROR"
    assert TEST_KEY not in str(body)


def test_rate_limiter_spacing():
    lim = RateLimiter(50.0)
    t0 = time.monotonic()
    for _ in range(51):
        lim.acquire()
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.98  # 51번째 호출은 1초 뒤 (초당 50회 이하)


def test_relay_rate_limit_end_to_end(relay_factory):
    rf = relay_factory(rate_per_sec=20.0, max_concurrency=8)
    stamps = []
    lock = threading.Lock()
    orig = rf.state.client._fetch

    def spy(url):
        with lock:
            stamps.append(time.monotonic())
        return orig(url)
    rf.state.client._fetch = spy

    def one():
        rf.request("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
    ths = [threading.Thread(target=one) for _ in range(25)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    stamps.sort()
    assert len(stamps) == 25
    # 어떤 1초 구간에도 20회를 넘지 않는다
    for i in range(len(stamps)):
        in_window = [s for s in stamps if stamps[i] <= s < stamps[i] + 1.0]
        assert len(in_window) <= 20 + 1  # 경계 오차 1건 허용
    assert stamps[-1] - stamps[0] >= (25 - 1) / 20 - 0.05


def test_cancel_job_stops_waiting_calls(relay_factory):
    rf = relay_factory(rate_per_sec=2.0, max_concurrency=4)
    results = []

    def one():
        st, _, body = rf.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000",
                             headers={"X-IPV-Job": "job_cancel_1"})
        results.append(body if isinstance(body, dict) else {"ok": True})
    ths = [threading.Thread(target=one) for _ in range(6)]
    [t.start() for t in ths]
    time.sleep(0.3)
    st, _, body = rf.api("POST", "/api/cancel", body={"job": "job_cancel_1"})
    assert st == 200
    [t.join(timeout=10) for t in ths]
    cancelled = [r for r in results if r.get("errorCode") == "CANCELLED"]
    assert len(cancelled) >= 3
    assert len(rf.fake.calls) <= 3


def test_bad_job_id_rejected(relay):
    st, _, body = relay.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000",
                            headers={"X-IPV-Job": "bad job!"})
    assert st == 400


def test_test_connection(relay):
    st, _, raw = relay.request("POST", "/api/test-connection")
    assert st == 200 and b"<resultCode>00</resultCode>" in raw
    assert relay.fake.calls[0][0] == "patent.search"


def test_health_fields(relay):
    _, _, h = relay.api("GET", "/api/health")
    assert h["mode"] == "relay" and h["ratePerSec"] == 50.0 and h["proxy"] is False


def test_instance_probe(relay):
    st, _, raw = relay.request("GET", "/__ipv_instance", token=False)
    assert st == 200 and raw == b"IPV-RELAY"


def test_unknown_path_404(relay):
    st, _, _ = relay.request("GET", "/etc/passwd", token=False)
    assert st == 404


def test_shutdown(relay_factory):
    rf = relay_factory()
    st, _, body = rf.api("POST", "/api/shutdown", body={})
    assert st == 200 and body["ok"]
    assert rf.state.shutdown_requested.wait(2)


def test_tls_error_classified():
    """사내 SSL 검사 장비 등으로 인증서 검증 실패 → TLS_ERROR(안내 문구 포함). 시나리오 38(모사)."""
    import ssl
    import urllib.error
    from relay.kipris import classify_url_error
    e = classify_url_error(urllib.error.URLError(ssl.SSLCertVerificationError("self-signed certificate in chain")))
    assert e.code == "TLS_ERROR" and "--cafile" in e.message


def test_proxy_auth_error_classified(relay_factory, monkeypatch):
    """프록시가 인증 요구(407) → PROXY_ERROR. 로컬 가짜 프록시로 모사(시나리오 38)."""
    for k in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(k, raising=False)
    import http.server
    import threading

    class P(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(407)
            self.send_header("Proxy-Authenticate", 'Basic realm="x"')
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass
    proxy = http.server.ThreadingHTTPServer(("127.0.0.1", 0), P)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    try:
        rf = relay_factory(proxy=f"http://127.0.0.1:{proxy.server_address[1]}")
        rf.state.client.cfg.max_retries = 0
        rf.state.client.cfg.upstream_base = "http://kipris.invalid"  # 프록시를 거치도록 루프백이 아닌 가상 호스트
        st, _, body = rf.api("GET", "/api/kipris/reg.info?registrationNumber=1099900010000")
        assert st == 502 and body["errorCode"] == "PROXY_ERROR"
        assert TEST_KEY not in str(body)
    finally:
        proxy.shutdown()
        proxy.server_close()
