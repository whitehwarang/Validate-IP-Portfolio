"""tests/fake_kipris/synthetic_data.json(원본)을 web/index.html의 ipv-synthetic 블록에 넣는다.

가상 데이터의 원본은 JSON 파일 하나이며, 화면(테스트 모드)과 가짜 KIPRIS 서버가 같은 데이터를 쓴다.
JSON을 고친 뒤 이 스크립트를 실행한다. 동기화 여부는 tests/relay/test_synthetic_sync.py가 검사한다.

실행: python tools/sync_synthetic.py [--check]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JSON_PATH = ROOT / "tests" / "fake_kipris" / "synthetic_data.json"
HTML_PATH = ROOT / "web" / "index.html"
BLOCK = re.compile(r'(<script type="application/json" id="ipv-synthetic">)(.*?)(</script>)', re.S)


def compact_json() -> str:
    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # HTML 안에서 </script>가 생기지 않도록 '<'를 이스케이프한다.
    return text.replace("<", "\\u003c")


def embedded(html: str) -> str | None:
    m = BLOCK.search(html)
    return m.group(2) if m else None


def main(argv: list[str]) -> int:
    html = HTML_PATH.read_text(encoding="utf-8")
    want = compact_json()
    if "--check" in argv:
        ok = embedded(html) == want
        print("동기화됨" if ok else "동기화 필요: python tools/sync_synthetic.py")
        return 0 if ok else 1
    if not BLOCK.search(html):
        print("index.html에 ipv-synthetic 블록이 없습니다.", file=sys.stderr)
        return 2
    html = BLOCK.sub(lambda m: m.group(1) + want + m.group(3), html, count=1)
    HTML_PATH.write_text(html, encoding="utf-8")
    print("web/index.html에 가상 데이터를 넣었습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
