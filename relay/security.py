"""Host·Origin·세션 토큰 검사, 마스킹, 보안 헤더."""
from __future__ import annotations

import hmac
import re
import secrets

TOKEN_HEADER = "X-IPV-Token"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_nonce() -> str:
    return secrets.token_urlsafe(18)


def allowed_hosts(port: int) -> set[str]:
    return {f"127.0.0.1:{port}", f"localhost:{port}"}


def host_ok(host_header: str | None, port: int) -> bool:
    """DNS 리바인딩 방지: Host 헤더가 자기 주소일 때만 처리."""
    if not host_header:
        return False
    return host_header.strip().lower() in allowed_hosts(port)


def origin_ok(origin_header: str | None, port: int) -> bool:
    """Origin 헤더가 있으면 자기 출처만 허용. 없으면(동일 출처 GET 등) 통과."""
    if origin_header is None:
        return True
    o = origin_header.strip().lower()
    return o in {f"http://{h}" for h in allowed_hosts(port)}


def token_ok(sent: str | None, expected: str) -> bool:
    if not sent:
        return False
    return hmac.compare_digest(sent.encode(), expected.encode())


_KEY_RE = re.compile(r"^[A-Za-z0-9+/=_\-%.]{8,256}$")


def key_format_ok(key: str) -> bool:
    return bool(_KEY_RE.match(key or ""))


def mask_key(key: str | None) -> str:
    if not key:
        return ""
    return key[:4] + "*" * 8


def scrub(text: str, secret: str | None) -> str:
    """문자열에서 Key와 Key 파라미터 값을 제거한다(로그·오류 메시지용)."""
    if not text:
        return text
    if secret:
        text = text.replace(secret, mask_key(secret))
    return re.sub(r"(?i)((?:accessKey|ServiceKey)=)[^&\s\"']+", r"\1****", text)


def csp(nonce: str) -> str:
    return "; ".join([
        "default-src 'none'",
        f"script-src 'nonce-{nonce}'",
        f"style-src 'nonce-{nonce}'",
        "img-src 'self' data: blob:",
        "connect-src 'self'",
        "worker-src blob:",
        "font-src 'none'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    ])


BASE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}
