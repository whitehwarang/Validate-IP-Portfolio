"""실제 API 테스트 설정값(환경변수). Key 값은 출력하지 않는다."""
import os

KEY = os.environ.get("KIPRIS_API_KEY", "").strip()
MAX_CALLS = int(os.environ.get("IPV_LIVE_MAX_CALLS", "20"))
NUMBERS = [n.strip().replace("-", "") for n in os.environ.get("IPV_LIVE_NUMBERS", "").split(",") if n.strip()]
