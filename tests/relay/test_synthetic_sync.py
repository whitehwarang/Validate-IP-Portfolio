"""가상 데이터 원본(JSON)과 index.html 내장본이 같은지, 가상 데이터 표기 원칙을 지키는지 확인."""
from __future__ import annotations

import json
import subprocess
import sys

from conftest import ROOT


def test_index_html_embeds_current_synthetic_data():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "sync_synthetic.py"), "--check"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stdout + r.stderr


def test_synthetic_names_are_prefixed():
    data = json.loads((ROOT / "tests" / "fake_kipris" / "synthetic_data.json").read_text("utf-8"))
    for c in data["customers"].values():
        assert c["name"].startswith("synthetic_") and c["address"].startswith("synthetic_")
    for r in data["rights"]:
        assert r["id"].startswith("synthetic_") and r["title"].startswith("synthetic_")
        if r.get("registrationNumber"):
            assert r["registrationNumber"][2:5] == "999", r["id"]  # 실제 미사용 구간
        assert r["applicationNumber"][6:8] == "99", r["id"]
