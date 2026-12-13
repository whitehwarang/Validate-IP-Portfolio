# 지식재산권 가치평가 사전검증 시스템 (IP Portfolio Validator) v0.1.0

의뢰인이 가치평가 대상으로 제출한 특허·실용신안·상표·디자인 번호를 KIPRIS Plus API로 조회해 **현재 권리자**를 확인하고, 대표 권리자가 보유한 전체 유효 등록 권리와 비교해 제출 오류·미제출 권리를 찾아 주는 PC용 프로그램입니다. 미제출 권리 중 제출 권리와 기술적으로 가까운 권리를 정량 유사도로 추천하고, 결과를 엑셀(10개 시트)로 내려받습니다.

- 실행 파일 하나(`IPPortfolioValidator_v0.1.0.exe`)로 동작합니다. 실행하면 이 PC 안에서만 쓰는 작은 중계 프로그램(로컬 중계기)이 켜지고 브라우저 화면이 열립니다.
- 외부로 나가는 데이터는 KIPRIS Plus 조회 요청뿐입니다. 사용 통계·자동 업데이트·외부 AI 호출이 없습니다.
- 결과는 KIPRIS Plus 응답을 바탕으로 한 **사전검증 자료**이며 공식 등록원부 확인을 대체하지 않습니다.

---

## 1. 사용자 안내

### 1.1 준비: KIPRIS Plus API Key

1. [KIPRIS Plus](https://plus.kipris.or.kr) 회원 가입 후 로그인합니다.
2. 다음 API 상품을 이용 신청합니다: 특허·실용 공개·등록공보, 상표, 디자인, 등록사항(RegistrationService).
3. 마이페이지에서 발급된 API Key(접근키)를 확인합니다.

호출 제한: KIPRIS Plus 계정 기준 초당 호출 수 제한이 있어(무료 50회, 유료 100회, 초과 시 계정 차단) 이 프로그램은 **초당 50회 이하**로만 호출합니다. 무료 계정은 월 호출 수 한도가 있으니 4단계의 예상 호출 수를 확인한 뒤 실행하세요.

### 1.2 실행

1. `IPPortfolioValidator_v0.1.0.exe`를 더블클릭합니다. 검은 창(중계기)이 열리고 잠시 후 브라우저 화면이 자동으로 열립니다.
2. 브라우저가 열리지 않으면 검은 창에 표시된 주소(예: `http://127.0.0.1:8754/`)를 브라우저 주소창에 붙여넣습니다.
3. 이미 실행 중이면 새로 켜지 않고 기존 화면을 엽니다. 기본 포트가 사용 중이면 다른 포트로 켜고 그 주소를 검은 창에 안내합니다.

API Key 입력 방법(둘 중 하나):
- 화면 1단계의 API Key 칸에 입력하고 [등록] → [연결 테스트]. Key는 중계기 메모리에만 있고 프로그램을 끄면 지워집니다(브라우저·파일에 저장하지 않음).
- 미리 환경변수 `KIPRIS_API_KEY`에 넣어 두면 실행할 때 자동으로 불러옵니다(화면에 "환경변수에서 불러옴"과 앞 4자리만 표시).

  ```bash
  setx KIPRIS_API_KEY "발급받은_Key"
  ```
  (Windows 명령 프롬프트. 설정 후 새로 연 창에서 실행해야 적용됩니다.)

### 1.3 사용 순서

| 단계 | 하는 일 |
|---|---|
| 1. KIPRIS Plus 연결 | Key 등록, 연결 테스트(조회 1회) |
| 2. 번호 입력 | 출원번호(`10-2019-1234567`)·등록번호(`10-1234567`, `1012345670000`)를 붙여넣거나 CSV·XLSX 선택 → [번호 확인]. 중복·형식 오류·엑셀 지수 표기 손상(`1.02E+12`)을 표시하고, 출원/등록 구분이 모호하면 직접 고릅니다 |
| 3. 대표 권리자 확인 | [제출 권리 조회]로 제출 권리의 등록사항(현재 권리자=등록원부 최종권리자)을 조회합니다. 특허고객번호별 일치 건수·일치율을 보고 대표 권리자를 선택해 확정합니다(자동 확정하지 않음, 같은 명칭이라도 고객번호가 다르면 자동 합산하지 않음) |
| 4. 보유 권리 수집 | 권리 종류(특허·실용·상표·디자인)와 공동소유 포함 여부를 고르고 [후보 건수 확인] → 예상 호출 수·소요 시간 확인 → [전체 확인 시작]. 특허고객번호 검색으로 후보를 모은 뒤 **후보 전체의 현재 권리자를 권리별로 확인**합니다. 언제든 취소할 수 있습니다 |
| 5. 검증 결과 | 정상 / 타인 소유 / 권리 상태 이상 / 조회 결과 없음 / 번호 오류 / 확인 필요 / 조회 실패(미검증) / 조회 범위 제외 / 미제출 보유 권리로 분류합니다. 공동소유·질권·양수 권리·중복 제출은 보조 표시로 함께 보여 줍니다. 실패한 건만 다시 조회할 수 있습니다. [엑셀 다운로드] |
| 6. 연관 권리 추천 | 미제출 보유 권리를 제출 권리와 정량 비교해 유사도 순으로 보여 줍니다. 가중치·임계값을 바꾸면 추가 호출 없이 다시 계산합니다. 추가 평가 검토 대상을 체크해 따로 내려받을 수 있습니다 |

엑셀 시트: 01_검증요약, 02_대표권리자, 03_제출권리, 04_오류의심, 05_전체보유권리, 06_미제출권리, 07_연관권리추천, 08_추가평가검토, 09_권리관계, 10_조회오류.

### 1.4 종료

검은 창을 닫거나, 검은 창에서 Ctrl+C를 누르거나, 화면 오른쪽 위 [프로그램 종료]를 누릅니다. 세 방법 모두 중계기 프로세스가 남지 않습니다(Linux 시험 빌드로 확인, Windows는 미검증 — TEST_REPORT.md).

### 1.5 SmartScreen·백신 경고

코드 서명이 없는 exe는 처음 실행할 때 Windows SmartScreen("Windows의 PC 보호") 경고나 백신 오탐이 생길 수 있습니다.

- 사용자: 배포처가 공개한 SHA-256 해시와 내려받은 파일의 해시가 같은지 확인한 뒤 [추가 정보] → [실행]을 누릅니다.

  ```bash
  certutil -hashfile IPPortfolioValidator_v0.1.0.exe SHA256
  ```
- 배포 측 조치: ① 코드 서명 인증서로 서명(아래 2.6), ② 릴리스마다 SHA-256 해시 공개, ③ 기관 보안 담당자에게 파일 해시 기준 예외 등록 요청. 빌드는 UPX 압축을 쓰지 않아 오탐 가능성을 줄였습니다.

### 1.6 사내망(프록시·SSL 검사)

연결 테스트가 `PROXY_ERROR` 또는 `TLS_ERROR`로 실패하면 사내 프록시나 SSL 검사 장비 때문일 수 있습니다. 시스템 프록시 설정은 자동으로 사용합니다. 필요하면 명령 프롬프트에서 다음처럼 실행합니다(이 부분은 사내망에서 재현하지 못해 미검증입니다).

```bash
IPPortfolioValidator_v0.1.0.exe --proxy http://프록시주소:포트 --cafile C:\경로\사내CA.pem
```

### 1.7 알려진 제약

- **양수받은 권리 누락 가능**: KIPRIS Plus에는 "현재 권리자 기준" 보유 권리 검색이 없습니다. 특허고객번호 검색은 **출원인 기준**이라 다른 사람에게서 양수받은 권리는 미제출 목록에 나오지 않을 수 있습니다(제출한 양수 권리는 정상 확인). 이미 양도한 권리는 검색되지만 권리별 현재 권리자 확인으로 제외합니다. (API_SPEC.md §4)
- 공동소유 **지분**은 KIPRIS Plus가 제공하지 않아 "확인 불가"로 표시합니다. 질권은 등록원부 순위 정보로 확인하며, 순위 정보가 없으면 "확인 불가"입니다.
- 데이터 기준일은 API 응답에 없어 "확인 불가"로 표시합니다(공식 갱신주기: 등록사항 주 단위, 공보 일 단위).
- 유사도 점수와 추천 임계값은 초기 설정값으로 실제 가치평가 데이터로 검증된 기준이 아니며, 경제적 가치·권리범위·침해·담보 적격성을 뜻하지 않습니다. 상표·디자인은 이미지 비교 없이 분류·명칭 기초 연관성만 계산합니다.
- LLM(외부 AI) 연계는 향후 지원 예정이며 현재는 호출하지 않습니다.
- KIPRIS 웹 상세 화면 링크는 공식 형식을 확인하지 못해 넣지 않았습니다(번호 복사 버튼 제공).

### 1.8 테스트 모드

`index.html` 파일만 브라우저로 열면 노란 "테스트 모드 · 가상 데이터" 표시와 함께 내장 가상 데이터(`synthetic_`)로만 동작합니다. 실제 KIPRIS를 조회하지 않으며, 엑셀 파일 이름과 모든 시트에 "테스트 데이터"가 표시됩니다.

---

## 2. 개발자 안내

### 2.1 구조

```
web/index.html     화면 + 모든 분석 로직(단일 파일, 외부 리소스 없음)
                   <script id="ipv-synthetic">  가상 데이터(JSON)
                   <script id="ipv-core">       DOM 비의존 핵심 로직(IPV 네임스페이스) — Node 테스트에서 추출 실행
                   <script id="ipv-ui">         화면 제어
relay/             로컬 중계기(Python 표준 라이브러리만): HTML 제공 + 허용 목록 KIPRIS 오퍼레이션 중계
tests/js           핵심 로직 단위 테스트(Node.js, 외부 패키지 없음)
tests/relay        중계기 단위 테스트(pytest + 가짜 KIPRIS 서버)
tests/fake_kipris  가짜 KIPRIS 서버와 가상 데이터 원본(synthetic_data.json)
tests/e2e          브라우저 통합 테스트(Playwright)
tests/live         실제 API 테스트(사용자 승인·Key 필요)
packaging/         PyInstaller spec, 버전 정보, 아이콘, 빌드·스모크 스크립트
tools/             가상 데이터 동기화, 아이콘 생성, 릴리스 점검
```

자세한 설계 원칙은 `CLAUDE.md`, 보안은 `SECURITY.md`, API 명세는 `API_SPEC.md`를 보세요.

### 2.2 개발 모드 실행

Python 3.11 이상(표준 라이브러리만 사용).

```bash
python -m relay --dev
```

`--dev`는 `web/index.html`을 요청마다 다시 읽고 브라우저를 자동으로 열지 않습니다. 옵션: `--port`, `--rate`(≤50), `--concurrency`(1~16), `--no-browser`, `--proxy`, `--cafile`, `--idle-timeout`(분), `--verbose`(요청 경로만 표시, 쿼리·Key 제외).

가짜 KIPRIS 서버로 외부 통신 없이 실행:

```bash
python tests/fake_kipris/fake_server.py 8799
```

```bash
KIPRIS_API_KEY=synthetic_dev python -m relay --dev --upstream http://127.0.0.1:8799
```

가상 데이터를 고친 뒤에는 내장본을 맞춥니다.

```bash
python tools/sync_synthetic.py
```

### 2.3 테스트

```bash
node tests/js/run.js
```

```bash
python -m pytest -q
```

```bash
NODE_PATH=$(npm root -g) node tests/e2e/smoke.js
```

E2E는 Node.js용 Playwright와 Chromium이 필요합니다. `IPV_RELAY_BIN=<실행 파일 경로>`를 주면 패키징된 실행 파일로 같은 흐름을 검사하고, `IPV_DUMP=<json 경로>`를 주면 엑셀 시트 값을 저장해 개발 모드 결과와 비교할 수 있습니다.

### 2.4 실제 API 테스트 (사용자 승인 후)

실제 Key와 실제 번호로 실행하므로 실행 전 예상 호출 수를 확인하고 승인받은 뒤 돌립니다. 응답은 저장하지 않고 건수·분류만 출력합니다.

```bash
KIPRIS_API_KEY=... IPV_LIVE_NUMBERS="등록번호,등록번호" IPV_LIVE_MAX_CALLS=20 python -m pytest -m live tests/live
```

```bash
KIPRIS_API_KEY=... IPV_LIVE_NUMBERS="번호,번호,..." IPV_LIVE_MAX_CALLS=300 IPV_LIVE_KINDS=patent IPV_LIVE_SIM=1 node tests/live/flow.js
```

`flow.js`는 화면과 같은 핵심 로직으로 전체 흐름(조회 → 대표 권리자 → 후보 수집 → 현재 권리자 확인 → 유사도)을 돌리며, 단계마다 예상 호출 수가 상한을 넘으면 그 단계 전에 멈춥니다. `IPV_LIVE_UPSTREAM=http://127.0.0.1:8799`와 가상 Key를 주면 가짜 서버로 먼저 시험할 수 있습니다.

### 2.5 exe 빌드 (Windows)

Windows 10/11 64비트, Python 3.11~3.13 64비트, (선택) Node.js 22. 저장소 루트에서:

```bash
powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
```

순서: 빌드용 가상환경 → 고정 버전 설치(`packaging/requirements-build.txt`, `requirements-dev.txt`) → 단위 테스트(pytest, Node가 있으면 JS) → PyInstaller onefile 빌드 → 스모크 테스트(기동, `/api/health`, 화면 제공, 잘못된 토큰 거부, 중복 실행, 종료 후 잔류 없음, 콘솔 Key 미노출) → 릴리스 점검(`tools/release_check.py`) → 크기·SHA-256 출력. 어느 단계든 실패하면 중단합니다. 결과: `dist\IPPortfolioValidator_v0.1.0.exe`.

JS 테스트 중 엑셀 파일 구조 검사 1건은 Python `openpyxl`이 있어야 실행됩니다. 빌드 가상환경에는 설치하지 않으므로 이 1건은 "미검증"으로 표시되고 빌드는 계속됩니다(실패가 아님). 직접 확인하려면 `.venv-build\Scripts\python.exe -m pip install openpyxl==3.1.5` 후 다시 빌드합니다.

GitHub Actions `.github/workflows/build-windows.yml`도 있습니다(개발 브랜치 push 또는 수동 실행, 실제 Key·실제 API 테스트 미사용). 단위 테스트·빌드·실행 파일 스모크·릴리스 점검·브라우저 E2E(개발 모드와 실행 파일의 엑셀 결과 비교)를 실행하고 exe를 아티팩트로 올립니다.

Windows 검증 절차(빌드 후 TEST_REPORT.md에 기록):
1. exe 더블클릭 → 브라우저 자동 실행, 상단 "실제 조회 모드" 표시 확인.
2. Key 등록 → [연결 테스트] 성공.
3. 같은 exe를 한 번 더 실행 → 새 창 없이 기존 화면이 열리는지 확인.
4. 8754 포트를 다른 프로그램이 쓰는 상태에서 실행 → 다른 포트 안내 확인.
5. 검은 창 닫기 / Ctrl+C / [프로그램 종료] 각각 후 작업 관리자에 `IPPortfolioValidator` 프로세스가 남지 않는지 확인.
6. 인터넷을 끈 상태에서 실행 → 화면은 열리고 연결 테스트가 `NETWORK_ERROR`로 원인 표시.
7. Python이 설치되지 않은 PC에서 실행.
8. `python tools/release_check.py --history --extra dist` (Key 검색 0건).

Linux에서도 같은 spec으로 시험 빌드할 수 있습니다(동작 확인용, 배포용 아님).

```bash
python -m PyInstaller packaging/ipv.spec --noconfirm --clean
```

```bash
python packaging/smoke_test.py dist/IPPortfolioValidator_v0.1.0
```

### 2.6 코드 서명(문서화만)

서명은 배포 측 인증서가 필요해 이번 범위에서 수행하지 않았습니다. 인증서(EV 권장)를 받은 뒤 Windows SDK의 signtool로 서명하고 확인합니다.

```bash
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /a dist\IPPortfolioValidator_v0.1.0.exe
```

```bash
signtool verify /pa /v dist\IPPortfolioValidator_v0.1.0.exe
```

서명 후 SHA-256 해시가 바뀌므로 해시는 서명 뒤에 다시 계산해 공개합니다.

### 2.7 릴리스 점검

```bash
python tools/release_check.py --history --extra dist
```

환경변수 `KIPRIS_API_KEY` 값으로 추적 파일·git 이력·빌드 산출물을 검색(Key는 출력하지 않음)하고, index.html 외부 리소스 참조, 127.0.0.1 바인딩 강제, 호출 속도 상한, CSP, 업스트림 허용 목록, 가상 데이터 동기화, 필수 문서를 확인합니다.

## 3. 라이선스

저장소 라이선스는 `LICENSE`를 보세요. 사용한 외부 패키지는 `THIRD_PARTY_LICENSES.md`에 있습니다.
