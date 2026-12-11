"""중계기 설정값. 명령행 인자로 일부 덮어쓸 수 있다."""
from __future__ import annotations

import dataclasses

# KIPRIS Plus 계정 기준 초당 호출 한도(유료 100, 무료 50). 사용자 요청에 따라 50을 상한으로 고정.
MAX_RATE_PER_SEC = 50.0


@dataclasses.dataclass
class Config:
    host: str = "127.0.0.1"  # 외부 인터페이스 바인딩 금지. 변경 불가(검증에서 강제)
    port: int = 8754  # 기본 포트. 사용 중이면 빈 포트 자동 선택
    upstream_base: str = "https://plus.kipris.or.kr"
    rate_per_sec: float = MAX_RATE_PER_SEC  # 전역 호출 간격 제어
    max_concurrency: int = 8  # 동시에 진행되는 업스트림 요청 수
    upstream_timeout: float = 30.0  # 초
    max_retries: int = 2  # 네트워크 오류·타임아웃·5xx에 한해 재시도
    backoff_base: float = 1.0  # 지수 백오프 기본(초): 1, 2, 4 ...
    max_request_body: int = 16 * 1024  # 브라우저 → 중계기 요청 본문 상한
    max_response_bytes: int = 20 * 1024 * 1024  # 업스트림 응답 상한
    idle_timeout_min: float = 0.0  # 0이면 자동 종료 비활성. 브라우저 하트비트가 없을 때 종료(분)
    dev: bool = False  # 개발 모드: index.html을 매 요청 디스크에서 읽음
    open_browser: bool = True
    proxy: str | None = None  # 수동 프록시(예: http://proxy.example:8080). 없으면 시스템/환경 설정 사용
    cafile: str | None = None  # 사내 SSL 검사 장비 등 추가 CA 인증서 파일(PEM)
    verbose: bool = False  # 요청 경로 콘솔 표시(쿼리·Key 제외)

    def validate(self) -> None:
        if self.host != "127.0.0.1":
            raise ValueError("중계기는 127.0.0.1에만 바인딩할 수 있습니다.")
        if not (0 < self.rate_per_sec <= MAX_RATE_PER_SEC):
            raise ValueError(f"호출 속도는 0 초과 {MAX_RATE_PER_SEC:g} 이하여야 합니다.")
        if not (1 <= self.max_concurrency <= 16):
            raise ValueError("동시 요청 수는 1~16 사이여야 합니다.")
        if not (0 <= self.port <= 65535):
            raise ValueError("포트 번호가 올바르지 않습니다.")
