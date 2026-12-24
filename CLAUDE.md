# CLAUDE.md — IP Portfolio Validator (지식재산권 가치평가 사전검증 시스템)

이 파일은 이후 세션에서도 같은 원칙을 지키기 위한 핵심 제약 요약이다. 원 지시서의 상세 내용이 우선한다.

**사용자 선호: 답변은 한국어 중심으로 한다**(코드 식별자·명령어는 원문 유지).

## 아키텍처 (변경 시 사용자 확인 필수)
- `web/index.html` = 서비스의 중심. 화면, 번호 정규화, 대표 권리자 산출, 비교·검증, 유사도, XML 파싱, 엑셀 생성 모두 여기.
  - HTML·CSS·JS 단일 파일. 외부 CDN·웹폰트·외부 스크립트 금지(인라인 포함만 허용, 버전 고정).
  - 핵심 로직은 DOM 비의존 `<script id="ipv-core">` 블록에 하나의 네임스페이스로 둔다(Node 테스트에서 추출 실행).
  - 전송 계층: `RelayTransport`(실제) / `MockTransport`(테스트 모드). 단독 실행 시 테스트 모드.
- `relay/` = 얇은 로컬 중계기(Python 표준 라이브러리 우선). HTML 제공 + 허용 목록 KIPRIS 오퍼레이션 중계만.
  - 127.0.0.1에만 바인딩. 세션 토큰·Host·Origin 검사. CORS 허용 헤더 내보내지 않음. 개방형 프록시 금지.
  - 분석 로직을 넣지 않는다. 자동 재시도는 중계기에서만.
- 배포: PyInstaller onefile Windows exe (Windows에서만 빌드 가능, 이 개발 환경은 Linux).

## API Key 보안
- Key를 소스·테스트·fixture·로그·커밋·문서·터미널 출력·엑셀에 남기지 않는다. 출력 시 앞 4자리만.
- 브라우저 저장소(localStorage 등)에 저장 금지. 중계기 메모리에만. 디스크 저장 금지.
- 개발 중 Key는 환경변수 `KIPRIS_API_KEY`로만. 대화창에 붙여넣으라고 요청하지 않는다.
- KIPRIS Plus는 Key를 쿼리 파라미터(`accessKey` 또는 `ServiceKey`)로 받는다 → URL 기록 시 반드시 마스킹.

## 실제 데이터 원칙
- 공식 명세(plus.kipris.or.kr 데이터 상세 > 오퍼레이션)로 확인한 URL·파라미터·응답 필드만 사용. 근거는 API_SPEC.md.
- 가상 데이터는 `synthetic_` 접두어 + 화면/엑셀 "테스트 데이터" 표시. 실제 응답 보관은 승인 후 `tests/fixtures_live/`(gitignore)만.
- 제공되지 않는 정보는 추정하지 않는다("확인 불가"로 표시, "없음"으로 표시 금지).
- 테스트를 실행하지 않고 통과로 기록하지 않는다. 못 한 것은 "미검증" + 사유.

## 사용자 확인 지점
Phase 0 완료 / 실제 API 테스트 직전(Key·번호·예상 호출 건수) / 아키텍처 변경 / 외부 패키지 추가 / 최종 exe 빌드 직전.

## 호출량 제약 (중요)
- 사용자는 호출 수 무제한 계정 사용(2026-12-11). 단위시간 제한은 있음: 유료 초당 100회(무료 50회). 초과 시 계정 차단 → 중계기에서 호출 간격 제어.
- 특허고객번호 검색은 **출원인 기준**, 등록권자명 검색은 **권리자 이력 기준**(실측, 이전 권리자명으로도 검색됨). 현재 권리자 기준 검색 없음 → 현재 보유는 권리별 등록사항 조회로만 확정. API_SPEC.md §4.
- 실제 API 테스트는 호출 상한을 두고, 실행 전 예상 호출 건수를 사용자에게 알린다.
- **사용자 결정(2026-12-11)**: 후보 수집은 특허고객번호 검색만(등록권자명 보조 검색 미사용), 후보 **전체**를 `registrationInfo`로 현재 권리자 확인, 호출 속도는 중계기 전역 **초당 50회 상한**(`relay/config.py` MAX_RATE_PER_SEC, 초과 설정 거부).

## 명령
- 중계기 실행(개발): `python -m relay --dev` (web/index.html을 매 요청 다시 읽음, 브라우저 자동 열림. `--no-browser`, `--port`, `--rate`(≤50), `--verbose`)
- 가짜 KIPRIS 서버: `python tests/fake_kipris/fake_server.py 8799` → 중계기 `--upstream http://127.0.0.1:8799` + `KIPRIS_API_KEY=synthetic_아무값`
- 가상 데이터 수정 후: `python tools/sync_synthetic.py` (원본 `tests/fake_kipris/synthetic_data.json` → index.html 내장본)
- JS 단위 테스트: `node tests/js/run.js [필터]` (index.html의 ipv-core 블록을 vm으로 실행, 외부 패키지 없음)
- Python 단위 테스트: `python -m pytest tests/relay` (가짜 KIPRIS로 중계기 보안·중계 동작)
- E2E 스모크: `NODE_PATH=$(npm root -g) node tests/e2e/smoke.js` (Playwright, 외부 통신 없음)
- 확정 평가 대상 홀드아웃 평가(사용자 승인 후, 목록 파일은 커밋 금지): `KIPRIS_API_KEY=... IPV_EVAL_FILE=<목록> [IPV_EVAL_DETAIL=1] node tests/live/eval.js` (출력은 그룹 A~E·번호·점수만)
- 실제 API 테스트(사용자 승인 후에만): `KIPRIS_API_KEY=... IPV_LIVE_NUMBERS=번호,번호 IPV_LIVE_MAX_CALLS=20 python -m pytest -m live tests/live`, 전체 흐름 `... IPV_LIVE_MAX_CALLS=300 [IPV_LIVE_SIM=1] node tests/live/flow.js`. Key 없으면 요청 없이 건너뜀. `IPV_LIVE_UPSTREAM=http://127.0.0.1:8799`로 가짜 서버 시험 가능
- E2E를 패키징 실행 파일로: `IPV_RELAY_BIN=<실행 파일> [IPV_DUMP=<json>] node tests/e2e/smoke.js` (개발 모드 결과와 엑셀 시트 값 비교)
- 릴리스 점검: `python tools/release_check.py --history --extra dist` (Key 값은 출력 안 함)
- 시험 패키징(Linux, 확인용): `python -m PyInstaller packaging/ipv.spec --noconfirm --clean` → `python packaging/smoke_test.py dist/IPPortfolioValidator_v0.1.0` (실행 파일 이름에 버전 포함)
- Windows exe 빌드: `powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1` (Windows에서만, 최종 빌드는 §20 릴리스 게이트 보고·사용자 승인 후)
- 아이콘 다시 만들기: `python tools/make_icon.py`
- Phase 0 PoC(참고용): `python poc/minimal_relay.py 8765`

## 진행 상태 (2026-12-24)
- Phase 0~6 완료(문서: README, API_SPEC, TEST_REPORT, SECURITY, ROADMAP, THIRD_PARTY_LICENSES). 실제 API 시험 완료(pytest 7/7, flow.js 2회, TEST_REPORT §4). Windows 시험 빌드·검증 통과(GitHub Actions, 2026-12-12). 확정 평가 대상 홀드아웃 평가·개선 루프 완료(2026-12-24, 후보 수집 재현율 58→96%, 추가 검토 이상 재현율 20→69%, TEST_REPORT §9). 남은 것: 실제 한글 Windows PC 확인, 최종 exe 릴리스(§20 보고·승인 후).
- 이 개발 환경은 `PYTHONUNBUFFERED=1`이 설정되어 출력 버퍼링 문제가 가려진다. 하위 프로세스 출력 대기 시험은 `env -u PYTHONUNBUFFERED`로도 돌려 본다.
- Windows 빌드·검증은 GitHub Actions `build-windows`(이 브랜치 push 시 자동, `packaging/ci_windows.py`가 결과를 실행 주석으로 남김 → `gh api repos/{owner}/{repo}/check-runs/{job_id}/annotations`로 읽음. 로그·아티팩트 다운로드 호스트는 이 환경에서 막힘).
- 저장소가 SHA-256 객체 형식이라 `actions/checkout` 사용 불가 → 워크플로에서 git으로 직접 체크아웃.
- 중계 허용 목록 = 화면이 쓰는 10개 오퍼레이션(`test_each_operation_reaches_expected_upstream`이 일치 검사). 새 오퍼레이션은 API_SPEC.md §6과 가짜 서버·`IPV.mock`에 함께 추가.
- 유사도: 텍스트 코사인에 제곱근 보정. 가중치 기본값은 지시서 값(30/20/35/15). **임계값 기본값 55/45/35, 추천 점수 = 유사도 × 잔존 존속기간 계수(12년 이상 1.0 ~ 0년 0.6, 상표 제외)** — 2026-12-24 확정 평가 대상 5개사 55건 홀드아웃 평가로 조정(TEST_REPORT §9). 분할·변경 출원 관계(등록사항 원출원번호)는 최소 '추가 검토'.
- 후보 수집 확장(2026-12-24): 제출 양수 특허·실용의 원출원인 고객번호(서지 applicantInfo/code)로도 고객번호 검색, 등록 100건 이하 자동 선택(`E.EXPAND_AUTO_MAX`). 보유 판단(`compare`의 custs)에는 대표 권리자 번호만 쓴다(원출원인 번호 넣지 말 것). 등록권자명 검색 미사용 결정은 유지.
- 질권 정보는 평가셋에서 누설 신호(이미 담보로 잡힌 목록)라 추천 점수에 쓰지 않는다.

## 코드 구조 메모
- index.html 스크립트 블록: `ipv-synthetic`(JSON 가상 데이터) → `ipv-core`(IPV 네임스페이스: util, xml, num, input, csv, kipris, mock, transport …) → `ipv-ui`(DOM).
- CSP는 nonce 기반(`'unsafe-inline'` 없음): HTML에 `style=` 속성·인라인 이벤트 핸들러를 쓰지 않는다. 외부 문자열은 textContent로만.
- 중계기가 `__IPV_TOKEN__`·`__IPV_NONCE__`·`__IPV_RELAY_VERSION__`을 치환한다. 토큰 미치환(file://) = 테스트 모드(MockTransport).
- `IPV.mock`(JS)과 `tests/fake_kipris/fake_server.py`(Python)는 같은 요청에 바이트 단위로 같은 XML을 낸다(tests/js/kipris.test.js가 검사). 한쪽을 고치면 다른 쪽도 고친다.

## 외부 패키지(승인됨)
- PyInstaller 6.22.3 (2026-12-11 승인, 빌드 전용, GPL-2.0-or-later + 부트로더 예외) + 의존성 altgraph 0.17.5(MIT), pyinstaller-hooks-contrib 2026.11. `packaging/requirements-build.txt`에 고정.
- pytest 9.1.1은 개발·빌드 검증용(실행 파일에 미포함).

## 개발 환경 메모
- 이 클라우드 세션은 Linux. 네트워크는 `plus.kipris.or.kr`, `www.kipris.or.kr`, `www.data.go.kr`만 허용(개인 환경 "Validate-IP-Portfolio").
- 프록시 경유로 HTTPS만 가능(HTTP 평문 요청은 프록시가 차단). KIPRIS Plus API는 HTTPS로 동작 확인.
