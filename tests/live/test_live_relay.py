"""중계기 ↔ 실제 KIPRIS Plus (사용자 승인 후 실행). 응답 구조만 확인하고 내용은 출력하지 않는다."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

import pytest

from live_util import KEY, NUMBERS

pytestmark = pytest.mark.live


def _code(xml: str) -> str:
    m = re.search(r"<resultCode>([^<]*)</resultCode>", xml)
    return m.group(1) if m else ""


def test_connection(live_relay, budget):
    budget.take()
    status, _, body = live_relay.api("POST", "/api/test-connection", body={})
    assert status == 200
    assert _code(body) == "00"
    assert KEY not in body


def test_bad_key_is_code_30(bad_key_relay, budget):
    budget.take()
    status, _, body = bad_key_relay.api("POST", "/api/test-connection", body={})
    assert status == 200
    assert _code(body) == "30"


@pytest.mark.parametrize("idx", range(5))
def test_registration_info_structure(live_relay, budget, idx):
    regs = [n for n in NUMBERS if len(n) == 13 and n.endswith("0000")]
    if idx >= len(regs):
        pytest.skip("IPV_LIVE_NUMBERS에 등록번호가 더 없음")
    budget.take()
    status, _, body = live_relay.api("GET", f"/api/kipris/reg.info?registrationNumber={regs[idx]}")
    assert status == 200 and KEY not in body
    assert _code(body) == "00"
    root = ET.fromstring(body.encode("utf-8"))
    info = root.find("./body/items/registrationInfo")
    assert info is not None
    if info.find("registrationRightInfo") is None:
        pytest.skip("등록사항 없음(번호 확인 필요) — 구조 검사 생략")
    holders = info.findall("registrationLastRightHolderInfo")
    assert holders, "최종권리자 정보 없음"
    for h in holders:
        assert re.fullmatch(r"\d{12}", (h.findtext("lastRightHolderNumber") or "").strip()), "특허고객번호 형식"
        assert (h.findtext("lastRightHolderName") or "").strip(), "최종권리자 명칭 없음"
