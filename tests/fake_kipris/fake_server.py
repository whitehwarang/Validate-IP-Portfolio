"""가짜 KIPRIS Plus 서버 (테스트 전용).

- 데이터: tests/fake_kipris/synthetic_data.json (모두 synthetic_ 가상 데이터)
- 응답 XML 구조는 실제 API를 실측한 구조(API_SPEC.md)와 같은 경로·필드명을 쓴다.
- 중계기를 `--upstream http://127.0.0.1:{port}`로 띄우면 실제 KIPRIS 대신 이 서버를 호출한다.
- 실제 서비스 기능이 아니므로 web/index.html·relay에 포함되지 않는다.

실행: python tests/fake_kipris/fake_server.py [port]
"""
from __future__ import annotations

import json
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from xml.sax.saxutils import escape

DATA_PATH = Path(__file__).with_name("synthetic_data.json")
VALID_KEY_PREFIX = "synthetic_"  # 가짜 서버는 synthetic_로 시작하는 Key만 정상으로 본다.

OLD = "old"  # /openapi/rest, accessKey
NEW = "new"  # /kipo-api/kipi, ServiceKey

PATHS = {
    "/openapi/rest/RegistrationService/registrationInfo": ("reg.info", OLD),
    "/openapi/rest/RegistrationService/registrationLastRightHolderInfo": ("reg.lastRightHolder", OLD),
    "/kipo-api/kipi/patUtiModInfoSearchSevice/getAdvancedSearch": ("patent.search", NEW),
    "/kipo-api/kipi/patUtiModInfoSearchSevice/getBibliographyDetailInfoSearch": ("patent.biblio", NEW),
    "/openapi/rest/patUtiModInfoSearchSevice/patentCpcInfo": ("patent.cpc", OLD),
    "/openapi/rest/patUtiModInfoSearchSevice/patentClaimInfo": ("patent.claim", OLD),
    "/kipo-api/kipi/trademarkInfoSearchService/getAdvancedSearch": ("trademark.search", NEW),
    "/openapi/rest/trademarkInfoSearchService/trademarkDesignationGoodstInfo": ("trademark.goods", OLD),
    "/openapi/rest/trademarkInfoSearchService/trademarkSimilarityCodeInfo": ("trademark.simcode", OLD),
    "/kipo-api/kipi/designInfoSearchService/getAdvancedSearch": ("design.search", NEW),
}

TM_STATUS = ["application", "registration", "refused", "expiration", "withdrawal", "publication",
             "cancel", "abandonment"]
TM_TYPE = ["trademark", "serviceMark", "businessEmblem", "collectiveMark", "geoOrgMark",
           "trademarkServiceMark", "certMark", "geoCertMark", "internationalMark"]
TM_COMP = ["character", "figure", "compositionCharacter", "figureComposition", "fragrance", "sound",
           "color", "colorMixed", "dimension", "hologram", "invisible", "motion", "visual"]
DS_STATUS = ["open", "rejection", "destroy", "cancle", "notice", "registration", "invalid",
             "abandonment"]
DS_TYPE = ["etc", "part", "simi"]


def load_data(path: Path = DATA_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------- 데이터 해석 ----------------
def current_holders(r: dict) -> list[str]:
    holders = list(r.get("applicants", []))
    for t in sorted(r.get("transfers", []), key=lambda t: t["date"]):
        holders = list(t["to"])
    return holders


def status_of(r: dict) -> str:
    if r.get("status"):
        return r["status"]
    if r.get("termination"):
        return "소멸"
    return "등록" if r.get("registrationNumber") else "공개"


def ranks_of(r: dict) -> list[dict]:
    """등록원부 순위 목록(권리란·권리자란)을 시간 순으로 만든다."""
    reg_date = r["registrationDate"]
    ranks = [
        {"no": 1, "part": "권리란", "doc": "설정등록", "date": reg_date, "cause": "", "flag": "N",
         "code": "0030101", "holders": [], "obligors": []},
        {"no": 1, "part": "권리자란", "doc": "설정등록", "date": reg_date, "cause": "", "flag": "N",
         "code": "0030101", "holders": list(r.get("applicants", [])), "obligors": []},
    ]
    events = [("t", t["date"], t) for t in r.get("transfers", [])]
    for p in r.get("pledges", []):
        events.append(("p", p["date"], p))
        if p.get("released"):
            events.append(("pr", p["released"], p))
    events.sort(key=lambda e: e[1])
    holders = list(r.get("applicants", []))
    no = 1
    pledge_rank: dict[int, dict] = {}
    for kind, date, ev in events:
        no += 1
        if kind == "t":
            ranks.append({"no": no, "part": "권리자란", "doc": "권리의 전부이전등록", "date": date,
                          "cause": ev.get("cause", "양도"), "flag": "N", "code": "0030202",
                          "holders": list(ev["to"]), "obligors": list(holders)})
            holders = list(ev["to"])
        elif kind == "p":
            rk = {"no": no, "part": "권리자란", "doc": ev["documentName"], "date": date,
                  "cause": ev.get("cause", ""), "flag": "Y" if ev.get("released") else "N",
                  "code": "0030312", "holders": [ev["pledgee"]], "obligors": list(holders)}
            pledge_rank[id(ev)] = rk
            ranks.append(rk)
        else:
            ranks.append({"no": no, "part": "권리자란", "doc": "질권등록의 말소등록", "date": date,
                          "cause": "해지", "flag": "N", "code": "0030315", "holders": [],
                          "obligors": []})
    return ranks


def find_right(data: dict, *, app: str | None = None, reg: str | None = None) -> dict | None:
    for r in data["rights"]:
        if app and r.get("applicationNumber") == app:
            return r
        if reg and r.get("registrationNumber") == reg:
            return r
    return None


def names(data: dict, custs: list[str]) -> str:
    return "|".join(data["customers"][c]["name"] for c in custs)


def matches_applicant(data: dict, r: dict, q: str) -> bool:
    q = q.strip()
    if not q:
        return True
    for c in r.get("applicants", []):
        if q == c or q in data["customers"][c]["name"]:
            return True
    return False


# ---------------- XML 렌더링 ----------------
def el(tag: str, value="") -> str:
    return f"<{tag}>{escape(str(value))}</{tag}>"


def wrap_old(items_xml: str, code="00", msg="success") -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><response><header>'
            f"{el('resultCode', code)}{el('resultMsg', msg)}</header>"
            f"<body><items>{items_xml}</items></body></response>")


def wrap_new(body_xml: str, count: dict | None = None, code="00", msg="NORMAL SERVICE.") -> str:
    yn = "Y" if code == "00" else "N"
    head = (f"<header>{el('requestMsgID')}{el('responseTime', '2026-01-01 00:00:00.000')}"
            f"{el('responseMsgID')}{el('successYN', yn)}{el('resultCode', code)}"
            f"{el('resultMsg', msg)}</header>")
    cnt = ""
    if count is not None:
        cnt = ("<count>" + el("numOfRows", count["numOfRows"]) + el("pageNo", count["pageNo"])
               + el("totalCount", count["totalCount"]) + "</count>")
    return f'<?xml version="1.0" encoding="UTF-8"?><response>{head}<body>{body_xml}</body>{cnt}</response>'


def error_xml(scheme: str, code: str, msg: str) -> str:
    if scheme == OLD:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><response><header>'
                f"{el('resultCode', code)}{el('resultMsg', msg)}</header><body/></response>")
    return wrap_new("", None, code, msg)


def last_holder_xml(data: dict, r: dict) -> str:
    out = ""
    for c in current_holders(r):
        cu = data["customers"][c]
        out += ("<registrationLastRightHolderInfo>" + el("lastRightHolderNumber", c)
                + el("lastRightHolderName", cu["name"]) + el("lastRightHolderAddress", cu["address"])
                + el("lastRightHolderCountry", cu.get("country", "KR"))
                + "</registrationLastRightHolderInfo>")
    return out


def render_reg_info(data: dict, reg: str) -> str:
    r = find_right(data, reg=reg)
    if r is None or not r.get("registrationNumber"):
        return wrap_old("<registrationInfo></registrationInfo>")
    term = r.get("termination") or {}
    title = r["title"] if r["kind"] in ("patent", "utility") else ""
    cls = r["ipc"][0] if r.get("ipc") else ""
    info = ("<registrationRightInfo>" + el("registrationNumber", r["registrationNumber"])
            + el("regReferenceNumber") + el("registrationDate", r["registrationDate"])
            + el("assessmentDate") + el("expirationDate", r.get("expirationDate", ""))
            + el("terminationCauseName", term.get("cause", ""))
            + el("terminationDate", term.get("date", ""))
            + el("applicationNumber", r["applicationNumber"]) + el("appReferenceNumber")
            + el("applicationDate", r["applicationDate"]) + el("publicationNumber")
            + el("publicationDate") + el("originalApplicationNumber", r.get("originalApplicationNumber", ""))
            + el("classCode", cls) + el("titleOfInvention", title)
            + el("titleOfInventionEng") + el("claimCount", len(r.get("claims", [])))
            + "</registrationRightInfo>")
    ranks = ranks_of(r)
    ha = hb = rk = ""
    for k in ranks:
        if k["part"] == "권리자란":
            for i, c in enumerate(k["holders"], 1):
                cu = data["customers"][c]
                ha += ("<registrationRightHolderInfoA>" + el("rankNumber", k["no"])
                       + el("rankCorrelatorSerialNumber", i) + el("rankCorrelatorType", "권리자")
                       + el("rankCorrelatorName", cu["name"])
                       + el("rankCorrelatorAddress", cu["address"]) + "</registrationRightHolderInfoA>")
            for i, c in enumerate(k["obligors"], 1):
                cu = data["customers"][c]
                ha += ("<registrationRightHolderInfoA>" + el("rankNumber", k["no"])
                       + el("rankCorrelatorSerialNumber", i) + el("rankCorrelatorType", "의무자")
                       + el("rankCorrelatorName", cu["name"])
                       + el("rankCorrelatorAddress", cu["address"]) + "</registrationRightHolderInfoA>")
            hb += ("<registrationRightHolderInfoB>" + el("rankNumber", k["no"])
                   + el("documentName", k["doc"]) + el("receiptDate", k["date"])
                   + el("registrationCauseName", k["cause"]) + el("indicationOfEvent")
                   + "</registrationRightHolderInfoB>")
        rk += ("<registrationRightRankInfo>" + el("rankNumber", k["no"])
               + el("pertinentPartition", k["part"]) + el("documentName", k["doc"])
               + el("originalRegistrationNumber") + el("registrationPurpose")
               + el("registrationDate", k["date"]) + el("registrationCauseName", k["cause"])
               + el("registrationCauseDate") + el("receiptNumber", "synthetic_0")
               + el("receiptDate", k["date"]) + el("disappearanceFlag", k["flag"])
               + el("disappearanceCauseName") + el("disappearanceDate")
               + el("documentCode", k["code"]) + "</registrationRightRankInfo>")
    holder = f"<registrationRightHolderInfo>{ha}{hb}</registrationRightHolderInfo>"
    return wrap_old(f"<registrationInfo>{info}{holder}{rk}{last_holder_xml(data, r)}</registrationInfo>")


def render_last_holder(data: dict, reg: str) -> str:
    r = find_right(data, reg=reg)
    return wrap_old(last_holder_xml(data, r) if r and r.get("registrationNumber") else "")


def page_of(items: list, q: dict, default_rows: int = 20) -> tuple[list, dict]:
    rows = int(q.get("numOfRows") or default_rows)
    page = int(q.get("pageNo") or 1)
    sl = items[(page - 1) * rows: page * rows]
    return sl, {"numOfRows": rows, "pageNo": page, "totalCount": len(items)}


def is_true(q: dict, k: str) -> bool:
    return q.get(k, "").lower() == "true"


def render_patent_search(data: dict, q: dict) -> str:
    kinds = []
    if "patent" not in q and "utility" not in q:
        kinds = ["patent", "utility"]
    else:
        kinds = [k for k in ("patent", "utility") if is_true(q, k)]
    out = []
    for r in data["rights"]:
        if r["kind"] not in kinds:
            continue
        if q.get("applicationNumber") and r["applicationNumber"] != q["applicationNumber"]:
            continue
        if q.get("registerNumber") and r.get("registrationNumber") != q["registerNumber"]:
            continue
        if q.get("applicant") and not matches_applicant(data, r, q["applicant"]):
            continue
        st = status_of(r)
        if q.get("lastvalue") == "R" and st != "등록":
            continue
        out.append(r)
    out.sort(key=lambda r: r["applicationNumber"])
    sl, cnt = page_of(out, q)
    body = ""
    for i, r in enumerate(sl, 1):
        body += ("<item>" + el("applicantName", names(data, r["applicants"]))
                 + el("applicationDate", r["applicationDate"])
                 + el("applicationNumber", r["applicationNumber"])
                 + el("astrtCont", r.get("abstract", "")) + el("bigDrawing") + el("drawing")
                 + el("indexNo", (cnt["pageNo"] - 1) * cnt["numOfRows"] + i)
                 + el("inventionTitle", r["title"]) + el("ipcNumber", "|".join(r.get("ipc", [])))
                 + el("openDate", r.get("openDate", "")) + el("openNumber")
                 + el("publicationDate") + el("publicationNumber")
                 + el("registerDate", r.get("registrationDate", ""))
                 + el("registerNumber", r.get("registrationNumber", ""))
                 + el("registerStatus", status_of(r)) + "</item>")
    return wrap_new(f"<items>{body}</items>", cnt)


def render_patent_biblio(data: dict, q: dict) -> str:
    r = find_right(data, app=q.get("applicationNumber"))
    if r is None or r["kind"] not in ("patent", "utility"):
        return wrap_new("<item></item>", {"numOfRows": 1, "pageNo": 1, "totalCount": 0})
    summ = ("<biblioSummaryInfoArray><biblioSummaryInfo>"
            + el("applicationDate", r["applicationDate"]) + el("applicationFlag", "국내출원")
            + el("applicationNumber", r["applicationNumber"]) + el("claimCount", len(r.get("claims", [])))
            + el("examinerName") + el("finalDisposal", "등록결정" if r.get("registrationNumber") else "")
            + el("inventionTitle", r["title"]) + el("inventionTitleEng")
            + el("openDate", r.get("openDate", "")) + el("openNumber")
            + el("publicationDate") + el("publicationNumber")
            + el("registerDate", r.get("registrationDate", ""))
            + el("registerNumber", r.get("registrationNumber", ""))
            + el("registerStatus", status_of(r)) + el("translationSubmitDate")
            + "</biblioSummaryInfo></biblioSummaryInfoArray>")
    ipc = "<ipcInfoArray>" + "".join(
        "<ipcInfo>" + el("ipcDate") + el("ipcNumber", x) + "</ipcInfo>" for x in r.get("ipc", [])
    ) + "</ipcInfoArray>"
    ab = ("<abstractInfoArray><abstractInfo>" + el("astrtCont", r.get("abstract", ""))
          + "</abstractInfo></abstractInfoArray>")
    cl = "<claimInfoArray>" + "".join(
        "<claimInfo>" + el("claim", c) + "</claimInfo>" for c in r.get("claims", [])
    ) + "</claimInfoArray>"
    ap = "<applicantInfoArray>" + "".join(
        "<applicantInfo>" + el("address", data["customers"][c]["address"]) + el("code", c)
        + el("country", "대한민국") + el("engName") + el("name", data["customers"][c]["name"])
        + "</applicantInfo>" for c in r.get("applicants", [])
    ) + "</applicantInfoArray>"
    return wrap_new(f"<item>{summ}{ipc}{ab}{cl}{ap}</item>",
                    {"numOfRows": 1, "pageNo": 1, "totalCount": 1})


def render_patent_cpc(data: dict, q: dict) -> str:
    r = find_right(data, app=q.get("applicationNumber"))
    items = "" if r is None else "".join(
        "<patentCpcInfo>" + el("CooperativepatentclassificationNumber", c)
        + el("CooperativepatentclassificationDate") + "</patentCpcInfo>" for c in r.get("cpc", []))
    return wrap_old(items)


def render_patent_claim(data: dict, q: dict) -> str:
    r = find_right(data, app=q.get("applicationNumber"))
    items = "" if r is None else "".join(
        "<claimInfo>" + el("claim", c) + "</claimInfo>" for c in r.get("claims", []))
    return wrap_old(items)


TM_STATUS_OF = {"등록": "registration", "소멸": "expiration", "공개": "publication", "출원": "application"}
DS_STATUS_OF = {"등록": "registration", "소멸": "destroy", "공개": "open", "출원": "open"}


def render_tm_search(data: dict, q: dict) -> str:
    # 실측: 권리구분·상표유형·표장구성 플래그가 각각 1개 이상 true가 아니면 resultCode 10
    if not (any(is_true(q, k) for k in TM_STATUS) and any(is_true(q, k) for k in TM_TYPE)
            and any(is_true(q, k) for k in TM_COMP)):
        return error_xml(NEW, "10", "INVALID_REQUEST_PARAMETER_ERROR")
    out = []
    for r in data["rights"]:
        if r["kind"] != "trademark":
            continue
        if q.get("applicationNumber") and r["applicationNumber"] != q["applicationNumber"]:
            continue
        if q.get("registerNumber") and r.get("registrationNumber") != q["registerNumber"]:
            continue
        if q.get("applicantName") and not matches_applicant(data, r, q["applicantName"]):
            continue
        if not is_true(q, TM_STATUS_OF.get(status_of(r), "application")):
            continue
        out.append(r)
    out.sort(key=lambda r: r["applicationNumber"])
    sl, cnt = page_of(out, q)
    body = ""
    for i, r in enumerate(sl, 1):
        body += ("<item>" + el("agentName") + el("appReferenceNumber")
                 + el("applicantName", names(data, r["applicants"]))
                 + el("applicationDate", r["applicationDate"])
                 + el("applicationNumber", r["applicationNumber"])
                 + el("applicationStatus", status_of(r)) + el("bigDrawing")
                 + el("classificationCode", "|".join(r.get("tmClass", []))) + el("drawing")
                 + el("fullText") + el("indexNo", i) + el("publicationDate") + el("publicationNumber")
                 + el("regPrivilegeName", names(data, current_holders(r)))
                 + el("registrationDate", r.get("registrationDate", ""))
                 + el("registrationNumber", r.get("registrationNumber", ""))
                 + el("title", r["title"]) + el("viennaCode") + "</item>")
    return wrap_new(f"<items>{body}</items>", cnt)


def render_tm_goods(data: dict, q: dict) -> str:
    r = find_right(data, app=q.get("applicationNumber"))
    items = "" if r is None else "".join(
        "<trademarkDesignationGoodstInfo>" + el("DesignationGoodsSerialNumber", i)
        + el("DesignationGoodsClassificationInformationCode", g["cls"])
        + el("SimilargroupCode", g["sim"]) + el("DesignationGoodsHangeulName", g["name"])
        + el("DesignationGoodsEnglishsentenceName") + "</trademarkDesignationGoodstInfo>"
        for i, g in enumerate(r.get("goods", []), 1))
    return wrap_old(items)


def render_tm_simcode(data: dict, q: dict) -> str:
    r = find_right(data, app=q.get("applicationNumber"))
    codes = [] if r is None else sorted({g["sim"] for g in r.get("goods", [])})
    return wrap_old("".join("<trademarkSimilarityCodeInfo>" + el("SimilargroupCode", c)
                            + "</trademarkSimilarityCodeInfo>" for c in codes))


def render_ds_search(data: dict, q: dict) -> str:
    if not any(is_true(q, k) for k in DS_TYPE):
        return error_xml(NEW, "10", "INVALID_REQUEST_PARAMETER_ERROR")
    out = []
    for r in data["rights"]:
        if r["kind"] != "design":
            continue
        if q.get("applicationNumber") and r["applicationNumber"] != q["applicationNumber"]:
            continue
        if q.get("registrationNumber") and r.get("registrationNumber") != q["registrationNumber"]:
            continue
        if q.get("applicantName") and not matches_applicant(data, r, q["applicantName"]):
            continue
        if any(is_true(q, k) for k in DS_STATUS) and \
                not is_true(q, DS_STATUS_OF.get(status_of(r), "open")):
            continue
        out.append(r)
    out.sort(key=lambda r: r["applicationNumber"])
    sl, cnt = page_of(out, q)
    body = ""
    for i, r in enumerate(sl, 1):
        body += ("<item>" + el("agentName") + el("appReferenceNumber")
                 + el("applicantName", names(data, r["applicants"]))
                 + el("applicationDate", r["applicationDate"])
                 + el("applicationNumber", r["applicationNumber"])
                 + el("applicationStatus", status_of(r)) + el("articleName", r.get("articleName", ""))
                 + el("designMainClassification", r.get("designClass", "")) + el("designNumber")
                 + el("dsShpClssCd") + el("fullText") + el("imagePath") + el("imagePathLarge")
                 + el("inventorName") + el("number", i) + el("openDate") + el("openNumber")
                 + el("publicationDate") + el("publicationNumber")
                 + el("registrationDate", r.get("registrationDate", ""))
                 + el("registrationNumber", r.get("registrationNumber", "")) + "</item>")
    return wrap_new(f"<items>{body}</items>", cnt)


def render(data: dict, op: str, q: dict) -> str:
    if op == "reg.info":
        return render_reg_info(data, q.get("registrationNumber", ""))
    if op == "reg.lastRightHolder":
        return render_last_holder(data, q.get("registrationNumber", ""))
    return {
        "patent.search": render_patent_search, "patent.biblio": render_patent_biblio,
        "patent.cpc": render_patent_cpc, "patent.claim": render_patent_claim,
        "trademark.search": render_tm_search, "trademark.goods": render_tm_goods,
        "trademark.simcode": render_tm_simcode, "design.search": render_ds_search,
    }[op](data, q)


# ---------------- HTTP 서버 ----------------
class FakeKipris(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = 0, data: dict | None = None):
        self.data = data or load_data()
        self.calls: list[tuple[str, dict]] = []  # (op, Key를 제외한 파라미터)
        self.lock = threading.Lock()
        self.fail_next: list[int] = []  # 테스트용: 다음 요청들에 돌려줄 HTTP 상태
        self.delay = 0.0
        super().__init__(("127.0.0.1", port), _Handler)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, status: int, text: str):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/xml;charset=UTF-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        srv: FakeKipris = self.server  # type: ignore[assignment]
        url = urllib.parse.urlsplit(self.path)
        if url.path not in PATHS:
            self._send(404, "<error>not found</error>")
            return
        op, scheme = PATHS[url.path]
        q = dict(urllib.parse.parse_qsl(url.query, keep_blank_values=True))
        key = q.pop("accessKey" if scheme == OLD else "ServiceKey", "")
        with srv.lock:
            srv.calls.append((op, dict(q)))
            fail = srv.fail_next.pop(0) if srv.fail_next else None
        if srv.delay:
            import time
            time.sleep(srv.delay)
        if fail:
            self._send(fail, "<error>synthetic failure</error>")
            return
        if not key.startswith(VALID_KEY_PREFIX):
            self._send(200, error_xml(scheme, "30", "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"))
            return
        try:
            self._send(200, render(srv.data, op, q))
        except (ValueError, KeyError):
            self._send(200, error_xml(scheme, "10", "INVALID_REQUEST_PARAMETER_ERROR"))


def start(port: int = 0) -> FakeKipris:
    srv = FakeKipris(port)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
    s = FakeKipris(p)
    print(f"[가짜 KIPRIS] http://127.0.0.1:{s.server_address[1]}  (Key는 synthetic_로 시작해야 정상 응답)", flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
