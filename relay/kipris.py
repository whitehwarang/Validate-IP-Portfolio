"""허용 오퍼레이션 매핑, 업스트림 호출, 호출 속도·동시성 제어, 재시도, 취소.

오퍼레이션과 파라미터는 API_SPEC.md(공식 명세 + 실측)로 확인한 것만 등록한다.
응답 본문은 바꾸지 않고 그대로 전달하며, 본문 안의 결과코드 해석은 index.html이 담당한다.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from . import __version__
from .config import Config
from .security import mask_key, scrub

# ---- 파라미터 검증 규칙 -------------------------------------------------
_RE = {
    "num13": re.compile(r"^\d{13}$"),
    "cust12": re.compile(r"^\d{12}$"),
    "bool": re.compile(r"^(true|false)$"),
    "lastvalue": re.compile(r"^[ACFGIJR]?$"),
    "page": re.compile(r"^[1-9]\d{0,4}$"),
    "rows": re.compile(r"^([1-9]\d{0,1}|[1-4]\d{2}|500)$"),  # 1~500
    "sort": re.compile(r"^[A-Z]{2,3}$"),
}

_TM_STATUS = ["application", "registration", "refused", "expiration", "withdrawal",
              "publication", "cancel", "abandonment"]
_TM_TYPE = ["trademark", "serviceMark", "businessEmblem", "collectiveMark", "geoOrgMark",
            "trademarkServiceMark", "certMark", "geoCertMark", "internationalMark"]
_TM_COMPOSITION = ["character", "figure", "compositionCharacter", "figureComposition", "fragrance",
                   "sound", "color", "colorMixed", "dimension", "hologram", "invisible", "motion",
                   "visual"]
_DS_STATUS = ["open", "rejection", "destroy", "cancle", "notice", "registration", "invalid",
              "abandonment"]
_DS_TYPE = ["etc", "part", "simi"]

_PAGING_NEW = {"pageNo": "page", "numOfRows": "rows", "sortSpec": "sort", "descSort": "bool"}


# ---- 업스트림 허용 목록 ----------------------------------------------------
# 중계기가 접속할 수 있는 외부 서비스. 오퍼레이션은 반드시 여기 등록된 업스트림 하나에 속한다.
# 향후 LLM 연계(지시서 §11)는 이 표에 항목을 추가하는 방식으로 확장한다. 그때는 외부 전송 동의,
# Key 보관, 요청·응답 크기 제한, 호스트 고정을 별도로 검증한다. 초기 버전에는 LLM 호스트를 넣지 않는다.
UPSTREAMS: dict[str, str] = {
    "kipris": "KIPRIS Plus (Config.upstream_base, 기본 https://plus.kipris.or.kr)",
}


@dataclass(frozen=True)
class Operation:
    name: str
    path: str  # 업스트림 경로(호스트 제외)
    key_param: str  # accessKey 또는 ServiceKey
    params: dict  # 허용 파라미터 → 검증 규칙 이름
    required: tuple = ()
    upstream: str = "kipris"  # UPSTREAMS의 키


def _op(name, path, key_param, params, required=()):
    return Operation(name, path, key_param, dict(params), tuple(required), "kipris")


OPERATIONS: dict[str, Operation] = {o.name: o for o in [
    # 등록사항(RegistrationService) — 권리 상태, 현재 권리자(특허고객번호), 순위(질권 등)
    _op("reg.info", "/openapi/rest/RegistrationService/registrationInfo", "accessKey",
        {"registrationNumber": "num13"}, ["registrationNumber"]),
    _op("reg.lastRightHolder", "/openapi/rest/RegistrationService/registrationLastRightHolderInfo",
        "accessKey", {"registrationNumber": "num13"}, ["registrationNumber"]),
    # 특허·실용
    _op("patent.search", "/kipo-api/kipi/patUtiModInfoSearchSevice/getAdvancedSearch", "ServiceKey",
        {"applicationNumber": "num13", "registerNumber": "num13", "applicant": "cust12",
         "patent": "bool", "utility": "bool", "lastvalue": "lastvalue", **_PAGING_NEW}),
    _op("patent.biblio", "/kipo-api/kipi/patUtiModInfoSearchSevice/getBibliographyDetailInfoSearch",
        "ServiceKey", {"applicationNumber": "num13"}, ["applicationNumber"]),
    _op("patent.cpc", "/openapi/rest/patUtiModInfoSearchSevice/patentCpcInfo", "accessKey",
        {"applicationNumber": "num13"}, ["applicationNumber"]),
    _op("patent.claim", "/openapi/rest/patUtiModInfoSearchSevice/patentClaimInfo", "accessKey",
        {"applicationNumber": "num13"}, ["applicationNumber"]),
    # 상표
    _op("trademark.search", "/kipo-api/kipi/trademarkInfoSearchService/getAdvancedSearch",
        "ServiceKey",
        {"applicationNumber": "num13", "registerNumber": "num13", "applicantName": "cust12",
         **{k: "bool" for k in _TM_STATUS + _TM_TYPE + _TM_COMPOSITION}, **_PAGING_NEW}),
    _op("trademark.goods", "/openapi/rest/trademarkInfoSearchService/trademarkDesignationGoodstInfo",
        "accessKey", {"applicationNumber": "num13"}, ["applicationNumber"]),
    _op("trademark.simcode", "/openapi/rest/trademarkInfoSearchService/trademarkSimilarityCodeInfo",
        "accessKey", {"applicationNumber": "num13"}, ["applicationNumber"]),
    # 디자인
    _op("design.search", "/kipo-api/kipi/designInfoSearchService/getAdvancedSearch", "ServiceKey",
        {"applicationNumber": "num13", "registrationNumber": "num13", "applicantName": "cust12",
         **{k: "bool" for k in _DS_STATUS + _DS_TYPE}, **_PAGING_NEW}),
]}

# 연결 테스트용 최소 호출(공식 문서 예시 출원번호)
TEST_CONNECTION = ("patent.search", [("applicationNumber", "1020050050026"), ("numOfRows", "1")])

KEY_PARAM_NAMES = {"accesskey", "servicekey"}


class RelayError(Exception):
    """중계기 공통 오류(errorCode는 SECURITY.md·API_SPEC.md의 표와 일치)."""

    def __init__(self, code: str, message: str, http_status: int = 502, detail: str = ""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.detail = detail


def validate_params(op: Operation, pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    seen = set()
    out = []
    for k, v in pairs:
        if k.lower() in KEY_PARAM_NAMES:
            raise RelayError("BAD_PARAMS", "API Key는 화면에서 직접 보낼 수 없습니다.", 400)
        if k not in op.params:
            raise RelayError("BAD_PARAMS", f"허용되지 않은 파라미터입니다: {k[:40]}", 400)
        if k in seen:
            raise RelayError("BAD_PARAMS", f"중복 파라미터입니다: {k}", 400)
        rule = _RE[op.params[k]]
        if not rule.match(v):
            raise RelayError("BAD_PARAMS", f"파라미터 형식이 올바르지 않습니다: {k}", 400)
        seen.add(k)
        out.append((k, v))
    missing = [r for r in op.required if r not in seen]
    if missing:
        raise RelayError("BAD_PARAMS", f"필수 파라미터 누락: {', '.join(missing)}", 400)
    return out


# ---- 호출 제어 -----------------------------------------------------------
class Cancelled(Exception):
    pass


class RateLimiter:
    """전역 호출 간격 제어(초당 rate회). 대기 중 취소 가능."""

    def __init__(self, rate_per_sec: float):
        self.interval = 1.0 / rate_per_sec
        self._lock = threading.Lock()
        self._next = 0.0

    def acquire(self, cancel: threading.Event | None = None) -> None:
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next)
            self._next = slot + self.interval
        while True:
            wait = slot - time.monotonic()
            if wait <= 0:
                return
            if cancel is not None and cancel.wait(min(wait, 0.2)):
                raise Cancelled()
            elif cancel is None:
                time.sleep(min(wait, 0.2))


class JobRegistry:
    """브라우저가 붙인 작업 ID별 취소 신호."""

    def __init__(self):
        self._lock = threading.Lock()
        self._jobs: dict[str, tuple[threading.Event, float]] = {}

    def event(self, job_id: str | None) -> threading.Event | None:
        if not job_id:
            return None
        with self._lock:
            self._gc()
            ev = self._jobs.get(job_id)
            if ev is None:
                ev = (threading.Event(), time.monotonic())
                self._jobs[job_id] = ev
            return ev[0]

    def cancel(self, job_id: str) -> None:
        ev = self.event(job_id)
        if ev:
            ev.set()

    def _gc(self):
        cutoff = time.monotonic() - 6 * 3600
        for k in [k for k, (_, t) in self._jobs.items() if t < cutoff]:
            del self._jobs[k]


_JOB_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def job_id_ok(job_id: str | None) -> bool:
    return job_id is None or bool(_JOB_RE.match(job_id))


@dataclass
class UpstreamResult:
    status: int
    content_type: str
    body: bytes
    attempts: int
    elapsed_ms: int


@dataclass
class Stats:
    calls: int = 0  # 업스트림으로 실제 나간 요청 수(재시도 포함)
    errors: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def add(self, calls=0, errors=0):
        with self.lock:
            self.calls += calls
            self.errors += errors


def _is_loopback_url(url: str) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """업스트림이 다른 주소로 보내도 따라가지 않는다(다른 호스트·HTTP 평문으로의 전환 방지).
    리디렉션 응답은 UPSTREAM_HTTP_ERROR(HTTP 3xx)로 처리된다."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class KiprisClient:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.limiter = RateLimiter(cfg.rate_per_sec)
        self.sem = threading.BoundedSemaphore(cfg.max_concurrency)
        self.jobs = JobRegistry()
        self.stats = Stats()
        ctx = ssl.create_default_context()
        if cfg.cafile:
            ctx.load_verify_locations(cfg.cafile)
        if cfg.proxy:
            proxies = {"https": cfg.proxy, "http": cfg.proxy}
        elif _is_loopback_url(cfg.upstream_base):
            proxies = {}  # 테스트용 가짜 서버
        else:
            proxies = urllib.request.getproxies()  # 환경변수 + Windows 레지스트리(시스템 프록시)
        self.proxies_in_use = bool(proxies)
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler(proxies), urllib.request.HTTPSHandler(context=ctx), _NoRedirect())

    def build_url(self, op: Operation, params: list[tuple[str, str]], key: str) -> str:
        q = urllib.parse.urlencode(params + [(op.key_param, key)])
        if op.upstream != "kipris":  # 현재 허용 업스트림은 KIPRIS Plus 하나뿐
            raise RelayError("OPERATION_NOT_ALLOWED", "허용되지 않은 업스트림입니다.", 403)
        return f"{self.cfg.upstream_base}{op.path}?{q}"

    def call(self, op_name: str, pairs: list[tuple[str, str]], key: str | None,
             job_id: str | None = None) -> UpstreamResult:
        op = OPERATIONS.get(op_name)
        if op is None:
            raise RelayError("OPERATION_NOT_ALLOWED", "허용되지 않은 조회 기능입니다.", 403)
        params = validate_params(op, pairs)
        if not key:
            raise RelayError("KEY_MISSING", "KIPRIS Plus API Key가 등록되지 않았습니다.", 400)
        url = self.build_url(op, params, key)
        cancel = self.jobs.event(job_id)
        started = time.monotonic()
        attempt = 0
        while True:
            attempt += 1
            if cancel is not None and cancel.is_set():
                raise RelayError("CANCELLED", "조회가 취소되었습니다.", 499)
            try:
                with self.sem:
                    self.limiter.acquire(cancel)
                    self.stats.add(calls=1)
                    status, ctype, body = self._fetch(url)
                body = redact_key(body, key)
                return UpstreamResult(status, ctype, body, attempt,
                                      int((time.monotonic() - started) * 1000))
            except Cancelled:
                raise RelayError("CANCELLED", "조회가 취소되었습니다.", 499) from None
            except RelayError as e:
                self.stats.add(errors=1)
                e.detail = scrub(e.detail, key)
                retryable = e.code in {"NETWORK_ERROR", "UPSTREAM_TIMEOUT"} or (
                    e.code == "UPSTREAM_HTTP_ERROR" and e.detail.startswith("HTTP 5"))
                if not retryable or attempt > self.cfg.max_retries:
                    raise
                delay = self.cfg.backoff_base * (2 ** (attempt - 1))
                if cancel is not None:
                    if cancel.wait(delay):
                        raise RelayError("CANCELLED", "조회가 취소되었습니다.", 499) from None
                else:
                    time.sleep(delay)

    def _fetch(self, url: str) -> tuple[int, str, bytes]:
        req = urllib.request.Request(url, headers={
            "User-Agent": f"IPPortfolioValidator/{__version__}",
            "Accept": "application/xml, text/xml, */*",
        })
        try:
            with self._opener.open(req, timeout=self.cfg.upstream_timeout) as r:
                body = r.read(self.cfg.max_response_bytes + 1)
                if len(body) > self.cfg.max_response_bytes:
                    raise RelayError("UPSTREAM_TOO_LARGE",
                                     "KIPRIS Plus 응답이 허용 크기를 넘었습니다.", 502)
                return r.status, r.headers.get("Content-Type", "text/xml"), body
        except RelayError:
            raise
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise RelayError("QUOTA_EXCEEDED",
                                 "KIPRIS Plus 호출 한도를 초과했습니다. 잠시 후 다시 시도하세요.",
                                 429, f"HTTP {e.code}") from None
            if e.code == 407:
                raise RelayError("PROXY_ERROR", "프록시 인증이 필요하거나 프록시가 요청을 거부했습니다.",
                                 502, f"HTTP {e.code}") from None
            raise RelayError("UPSTREAM_HTTP_ERROR",
                             f"KIPRIS Plus 서버가 오류를 반환했습니다(HTTP {e.code}).",
                             502, f"HTTP {e.code}") from None
        except (socket.timeout, TimeoutError):
            raise RelayError("UPSTREAM_TIMEOUT", "KIPRIS Plus 서버 응답이 지연되고 있습니다.",
                             504, "timeout") from None
        except urllib.error.URLError as e:
            raise classify_url_error(e) from None
        except ssl.SSLError as e:
            raise RelayError("TLS_ERROR", TLS_MESSAGE, 502, type(e).__name__) from None
        except OSError as e:
            raise classify_os_error(e) from None


def redact_key(body: bytes, key: str) -> bytes:
    """방어용: 업스트림 응답 본문에 Key(원문·URL 인코딩)가 섞여 오면 마스킹한다. 평소에는 본문을 바꾸지 않는다."""
    if not key:
        return body
    for form in {key, urllib.parse.quote(key, safe=""), urllib.parse.quote_plus(key)}:
        b = form.encode("utf-8")
        if b and b in body:
            body = body.replace(b, mask_key(key).encode("utf-8"))
    return body


TLS_MESSAGE = ("보안 연결(SSL) 인증서를 확인할 수 없습니다. 기관·회사 네트워크의 SSL 검사 장비가 "
               "원인일 수 있습니다. 전산 담당자에게 문의하거나 --cafile 옵션으로 기관 인증서를 지정하세요.")


def classify_url_error(e: urllib.error.URLError) -> RelayError:
    reason = e.reason
    if isinstance(reason, (ssl.SSLCertVerificationError, ssl.SSLError)):
        return RelayError("TLS_ERROR", TLS_MESSAGE, 502, type(reason).__name__)
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return RelayError("UPSTREAM_TIMEOUT", "KIPRIS Plus 서버 응답이 지연되고 있습니다.", 504,
                          "timeout")
    if isinstance(reason, OSError):
        return classify_os_error(reason)
    text = str(reason)
    if "Tunnel connection failed" in text or "proxy" in text.lower():
        return RelayError("PROXY_ERROR", "프록시 서버를 통해 KIPRIS Plus에 연결하지 못했습니다.", 502,
                          text[:200])
    return RelayError("NETWORK_ERROR", "KIPRIS Plus 서버에 연결할 수 없습니다.", 502, text[:200])


def classify_os_error(e: OSError) -> RelayError:
    text = str(e)
    if "Tunnel connection failed" in text:
        return RelayError("PROXY_ERROR", "프록시 서버를 통해 KIPRIS Plus에 연결하지 못했습니다.", 502,
                          text[:200])
    if isinstance(e, socket.gaierror):
        return RelayError("NETWORK_ERROR",
                          "KIPRIS Plus 서버 주소를 찾을 수 없습니다. 인터넷 연결을 확인하세요.", 502,
                          type(e).__name__)
    return RelayError("NETWORK_ERROR", "KIPRIS Plus 서버에 연결할 수 없습니다.", 502,
                      f"{type(e).__name__}: {text[:200]}")
