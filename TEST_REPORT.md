# TEST_REPORT.md — 시험 결과 (v0.1.0)

- 기록 원칙: 실행한 시험만 "통과/실패"로 적고, 실행하지 못한 것은 "미검증"과 사유를 적는다. 가상 데이터(`synthetic_`) 시험과 실제 API 결과를 구분한다. 실제 권리자 정보는 남기지 않는다.
- 최종 실행: 2026-12-12 (Linux 전체 재실행 + GitHub Actions Windows 실행 48902144145, 커밋 b28e9e4)

## 1. 실행 환경

| 항목 | 값 |
|---|---|
| OS | Linux 6.18 (클라우드 개발 컨테이너) + **Windows: GitHub Actions `windows-latest`**(Windows Server 2025 이미지, 영문 로캘, Python 3.13.17). 한글 Windows 10/11 실제 PC는 아님 |
| Python | 3.13.18 (중계기는 표준 라이브러리만 사용) |
| Node.js | 22.23.5 (JS 단위 테스트, 외부 npm 패키지 없음) |
| 브라우저 | Playwright 1.63.0 + Chromium(헤드리스), 로캘 C.UTF-8 |
| 빌드 도구 | PyInstaller 6.22.3, pytest 9.1.1, openpyxl 3.1.5(XLSX 열림 확인용) |
| 네트워크 | 외부는 `plus.kipris.or.kr` 등 일부 호스트만 허용, HTTPS 프록시 경유 |

## 2. 실행 명령과 결과

| 계층 | 명령 | 결과 |
|---|---|---|
| JS 단위(핵심 로직) | `node tests/js/run.js` | **통과 97 / 97** (번호 정규화, 입력·CSV·XLSX 읽기, XML 해석, KIPRIS 응답 해석, JS↔Python 가짜 응답 바이트 일치 24건, 전송 계층, 검증 엔진, 엑셀, 유사도, LLM 인터페이스, 시나리오 보강) |
| Python 단위(중계기) | `python -m pytest -q` | **통과 93 / 93** (보안 검사(2026-12-13 보안 점검 14건 추가: 테스트 업스트림 우회, 리디렉션, CSP, 연결 시간 제한, 포트 파일), 허용 목록, 파라미터 검증, 재시도, 호출 속도, 취소, Key 마스킹, 오류 분류, 기동·포트) |
| 통합(E2E) | `NODE_PATH=$(npm root -g) node tests/e2e/smoke.js` | **통과 4 / 4** — ① 실제 조회 모드(중계기 + 가짜 KIPRIS): 연결 테스트, 환경변수 Key 마스킹, 화면 Key 입력 후 소스에 미노출, 2~6단계 전체 흐름, 추천·재계산·선택 다운로드, 엑셀 10개 시트(openpyxl), CSP 위반·콘솔 오류 0건 ② 테스트 모드(file://): LLM 설정 비활성, 악성 입력 비실행, 전체 흐름 ③ 다른 출처 fetch 차단 ④ 종료 버튼으로 중계기 종료·콘솔 Key 미노출 |
| 실제 API(pytest) | `python -m pytest -m live tests/live` | **통과 7 / 7** (실제 KIPRIS Plus, 호출 7회, 상한 20) — 연결, 잘못된 Key → 결과코드 30, 등록사항 구조 5건. Key 없이 실행하면 7건 모두 요청 없이 건너뜀 |
| 실제 API(전체 흐름) | `node tests/live/flow.js` | **통과(2회)** — §4. 실제 제출 목록 11건으로 2~6단계 전 과정 완료(호출 42회 / 102회). 실행기 자체는 가짜 KIPRIS 서버로도 시험(가상 제출 17건 → 호출 37회) |
| 패키징(Linux 시험 빌드) | `python -m PyInstaller packaging/ipv.spec …` → `python packaging/smoke_test.py dist/IPPortfolioValidator_v0.1.0` | **통과 14 / 14** (기동, 잠금 파일 생성(사용자 전용), 화면 제공·토큰/CSP 주입, 환경변수 Key 마스킹, 중계 호출, 잘못된 토큰 거부, 중복 실행 감지, 종료 버튼, 잠금 파일 정리, Ctrl+C 종료, 기본 인코딩 출력 리디렉션, _MEI 임시 폴더 정리, 종료 후 프로세스 잔류 없음, 콘솔 Key 미노출). `PYTHONUNBUFFERED` 없이 실행 |
| 개발 ↔ 패키징 결과 비교 | `IPV_RELAY_BIN=… IPV_DUMP=… node tests/e2e/smoke.js` | **통과(Linux, Windows)** — 같은 입력으로 만든 엑셀 10개 시트 값(조회 일시·버전·호출 수 행 제외)이 같음 |
| 릴리스 점검 | `python tools/release_check.py --history --extra <dist>` | **통과** — 실제 Key 값으로 검색 0건(추적 파일 55개·git 이력 커밋 20개·Linux 시험 빌드), 외부 리소스 0건, 바인딩·속도 상한·CSP·업스트림 허용 목록·가상 데이터 동기화. Windows 실행에서는 Key가 없어 Key 검색만 '미검증'(나머지 통과). Windows exe는 Key 없는 CI에서 빌드되어 Key가 들어갈 경로가 없음 |
| Windows exe 빌드·검증 | GitHub Actions `build-windows` → `packaging/ci_windows.py`(`build_exe.ps1` 전체 실행 포함) | **통과**(실행 48902144145): pytest 79/79(win32), JS 97/97, PyInstaller 빌드, 실행 파일 스모크 **12/12**(Ctrl+C 제외 전 항목), 브라우저 E2E 개발 모드 4/4·실행 파일 4/4, 엑셀 10개 시트 값 일치. `IPPortfolioValidator_v0.1.0.exe` 9.4MB, SHA-256 `5b530b2c1b04356923370bc25922aadf12399971721c4de52b927db643d53054`(시험 빌드, 최종 릴리스 아님), 기동 1.01~1.02초 |
| Windows 시험 중 발견·수정 | 같은 실행 | ① 출력 리디렉션 시 버퍼링으로 안내 문구가 늦게 보임 → 줄 단위 출력 ② 영문 Windows 리디렉션에서 한글이 `?`로 깨짐(실행 파일은 PYTHONIOENCODING 무시) → 한글 불가 인코딩일 때만 UTF-8 ③ 시험 도구의 cp1252 디코딩·파일 쓰기 ④ PowerShell 7에서 5.1 실행 시 Get-FileHash 미인식 → Python으로 해시 ⑤ SHA-256 객체 형식 저장소라 actions/checkout 불가 → git 직접 체크아웃 |

## 3. 시나리오별 결과 (지시서 §17.3)

근거의 테스트 이름은 `파일 › 테스트명` 형식(JS는 `tests/js/*.test.js`, Python은 `tests/relay/*.py`).

| # | 상황 | 결과 | 근거 |
|---|---|---|---|
| 1 | 동일 권리자 특허 10건 | 통과 | scenarios › 시나리오 1 (후보 1위, 일치율 100%, 자동 확정 없음) |
| 2 | 동일 권리자 8 + 타인 2 | 통과 | scenarios › 시나리오 2 (타인 소유 2건, 일치율 80%) |
| 3 | 잘못된 번호 | 통과 | normalize 테스트, engine › 분류(번호 오류·조회 결과 없음), E2E |
| 4 | 동일 번호 반복 | 통과 | input › 중복 제거 시 원본 위치 보존, engine › 분류(중복 제출 표시) |
| 5 | 출원번호·등록번호 중복 입력 | 통과(수정 후) | scenarios › 시나리오 5. 처음에는 두 행으로 세어 제출 비율이 부풀려지는 결함 발견 → 한 권리로 합치도록 수정(§6) |
| 6 | 최초 출원인 ≠ 현재 권리자 | 통과 | engine › 분류(P06: 타사 출원 → 대표 권리자 양수, 현재 권리자 기준 정상 + '양수 권리' 표시) |
| 7 | 양도한 특허 입력 | 통과 | engine › 분류(P05 → 타인 소유), engine › 양도한 권리가 미제출 후보에서 빠짐 |
| 8 | 양수한 특허 보유 | **부분 통과(API 제약)** | scenarios › 시나리오 8: 제출한 양수 권리는 정상·전체 보유에 포함. **제출하지 않은 양수 권리는 검출 불가** — KIPRIS 고객번호 검색이 출원인 기준(API_SPEC.md §4, 사용자 결정 2026-12-11). 화면·엑셀에 한계 안내 |
| 9 | 소멸된 특허 | 통과 | engine › 분류(등록료불납 → 권리 상태 이상), 존속기간 경과 → 확인 필요 |
| 10 | 공동소유 | 통과 | engine › 분류(공동소유 보조 표시, 지분 '확인 불가') |
| 11 | 공동소유 제외 선택 | 통과 | engine › 단독소유만: 공동소유 권리는 범위 제외 |
| 12 | 질권 설정 | 통과 | engine › 분류(유효 근질권, 질권자 표시, 말소 이력 구분), E2E 상세 펼치기 |
| 13 | 질권 정보 미제공 | 통과 | engine › 질권 정보: 등록원부 순위 정보 없으면 확인 불가 |
| 14 | 권리자 건수 동률 | 통과 | engine › 대표 권리자 후보 동률 표시(자동 선택 안 함) |
| 15 | 동일 명칭 복수 고객번호 | 통과 | engine › 가상 제출 목록 전체 흐름(같은 명칭 다른 번호 표시), 분류(확인 필요, 자동 합산 없음) |
| 16 | 미제출 유효 특허 | 통과 | engine › 미제출: 보유 중인 유효 권리만, E2E(미제출 5건) |
| 17 | 유사 특허 미제출 | 통과 | sim › 가상 데이터 추천(영상 인식 특허 1위, 추가 검토 이상), E2E(1위 10-9990003) |
| 18 | 관련 없는 특허 미제출 | 통과 | sim › 같은 테스트(무관 특허 낮은 점수), 시나리오 24 데이터 |
| 19 | 요약·청구항 일부 누락 | 통과 | scenarios › 시나리오 19, sim › 자료 없는 항목 제외·재정규화·충족률 50% 미만 분석 불가 |
| 20 | 특허·상표·디자인 복수 선택 | 통과 | engine › 조회 범위 제외: 선택하지 않은 권리 종류, E2E(전체 선택 → 후보 14건) |
| 21 | API 호출 한도 초과 | 통과(모사) / 실제 코드 미검증(일부러 초과하지 않음) | pytest test_no_retry_on_4xx_and_429(429 → QUOTA_EXCEEDED, 재시도 없음), scenarios › 시나리오 21(구분 오류·미검증 표시·재조회 시 실패분만 다시 호출). KIPRIS 본문 결과코드의 한도 초과 값은 공식 표가 없어 미검증 |
| 22 | index.html 단독 실행 | 통과 | E2E ② 테스트 모드(배너, 가상 데이터, 파일명·시트 '테스트 데이터') |
| 23 | 전체 보유 권리 일부 조회 실패 | 통과 | scenarios › 시나리오 23, engine › 제출 비율: 조회 실패가 있으면 산출하지 않음 |
| 24 | 대량 보유 권리 분석 | 통과 | scenarios › 시나리오 24: 제출 100 × 미제출 3,000(30만 쌍) **4.3초**, 50건마다 화면 양보(진행 알림 61회). 결과 표 100건 단위 페이지 |
| 25 | 엑셀 다운로드 | 통과 | scenarios › 시나리오 25(시트 행 수 = 화면 집계), xlsx › 10개 시트 openpyxl 열림·수식 0개, E2E 다운로드 |
| 26 | 악성 HTML·수식 문자열 | 통과 | scenarios › 시나리오 26, xlsx › 수식 주입 방지, E2E(입력 HTML 비실행·비렌더링) |
| 27 | Windows exe 실행 | 통과(CI Windows) / 실제 PC 미검증 | smoke_test 12/12, E2E 실행 파일 4/4(Windows Server 2025). 더블클릭 실행·SmartScreen·한글 Windows는 실제 PC 확인 필요 |
| 28 | 다른 출처에서 `/api` 호출 | 통과 | test_foreign_origin_rejected, test_preflight_options_refused, test_no_cors_headers_anywhere, E2E ③ |
| 29 | 세션 토큰 누락·불일치 | 통과 | test_missing_token_rejected, test_wrong_token_rejected, smoke_test(실행 파일) |
| 30 | Host 헤더 변조 | 통과 | test_host_header_rejected, test_host_rejected_for_html_too |
| 31 | 허용 목록 외 요청 | 통과 | test_operation_allowlist, test_parameter_validation, test_unknown_upstream_refused, 허용 목록 = 사용 목록 확인 |
| 32 | API Key 노출 검사 | 통과(Linux, Windows exe 콘솔) | test_key_never_in_responses_or_console, test_health_shows_masked_key_only, test_upstream_body_key_redacted, E2E(화면 소스·콘솔), smoke_test, release_check(저장소·이력·시험 빌드 0건). 엑셀은 Key를 다루지 않음 |
| 33 | 기본 포트 사용 중 | 통과(Linux·Windows Python) | test_startup › test_port_in_use_falls_back_to_free_port(Windows에서는 SO_EXCLUSIVEADDRUSE로 점유 포트 가로채기 방지 포함) |
| 34 | exe 중복 실행 | 통과(Linux, Windows exe) | smoke_test '중복 실행 감지'(기존 화면을 열고 새로 켜지 않음) |
| 35 | 종료(콘솔 닫기, Ctrl+C, 종료 버튼) | 부분 통과 | 종료 버튼·잠금 파일 정리·_MEI 정리·프로세스 잔류 없음: Linux·Windows exe 통과. Ctrl+C: Linux 통과. **Windows의 Ctrl+C·콘솔 창 닫기는 미검증**(CI에 대화형 콘솔 없음) |
| 36 | 인터넷 차단 | 통과(모사) | test_network_error_classified(닫힌 포트 → NETWORK_ERROR). 화면은 중계기가 로컬에서 제공하므로 인터넷과 무관하게 열림(E2E). 실제 PC 네트워크 차단은 미검증 |
| 37 | KIPRIS 지연·5xx | 통과 | test_retry_on_5xx_then_success, test_retry_gives_up, 타임아웃 분류 |
| 38 | 사내 프록시·SSL 검사 | 통과(모사) / 실제 환경 미검증 | test_proxy_auth_error_classified(로컬 407 프록시 → PROXY_ERROR), test_tls_error_classified(인증서 검증 실패 → TLS_ERROR, --cafile 안내). 실제 사내망은 재현 불가 |
| 39 | Python 미설치 Windows PC | **미검증** | CI 러너에는 Python이 설치되어 있음(onefile은 내장 Python만 쓰지만 클린 PC 확인 필요) |
| 40 | 개발 모드 ↔ exe 모드 동일 입력 | 통과(Linux, Windows) | §2 개발 ↔ 패키징 결과 비교(엑셀 시트 값 동일) |
| 41 | KIPRIS 응답 한글 인코딩 | 통과 | 실제 응답 UTF-8 실측(API_SPEC.md §2), test_passthrough_unchanged(본문 무변경 전달), E2E 한글 표시·한글 파일명 |

## 4. 실제 API 시험

| 구분 | 내용 | 결과 |
|---|---|---|
| 구조 실측(Phase 0~2) | 사용자 Key(환경변수)로 공식 명세 확인용 호출 **누계 90회**: 고객번호 검색 기준, 등록권자명 검색 기준, 공동소유·질권 표현, 상표·디자인 검색 필수 플래그, 결과 없음·형식 오류 응답, HTTPS 동작 | 결과는 API_SPEC.md §2~§4에 구조만 기록. 응답 미보관. 실측 중 구조 확인 스크립트가 실제 권리자 명칭 1건과 발명 명칭을 터미널에 출력한 일이 있어(저장 안 함) 출력 필드를 줄였음 |
| 시험 번호 선정 | 사용자 위임("스스로 해볼 수 있는 방법으로", 2026-12-11). 공개 등록 특허에서 한 권리자의 등록 특허 8건 + 같은 권리의 출원번호 1건(중복 입력) + 다른 권리자 1건 + 없는 번호 1건 = 11건. 번호·명칭은 이 문서에 남기지 않음 | 탐색 호출 11회 |
| 자동화된 실제 API 테스트 | `tests/live/test_live_relay.py`, 중계기 초당 5회 제한, 호출 상한 20 | **통과 7 / 7**, 호출 7회 |
| 전체 흐름 ① 특허·실용신안 + 유사도 | `flow.js`, 상한 150, 중계기 초당 50회 | **완료** 호출 42회, 10.7초. 분류: 정상 8, 타인 소유 1, 조회 결과 없음 1, 미제출 18(질권 표시 14, 중복 제출 1, 공동소유 4, 양도로 제외 3). 제출 비율 30.8%. 유사도: 추가 평가 권장 2, 추가 검토 1, 참고 7, 낮음 8(최고 93점) |
| 전체 흐름 ② 4종 전체 + 청구항 + CPC | `flow.js`, 상한 200 | **완료** 호출 102회, 18.3초. 후보 40건, 정상 8, 미제출 29, 보유 37, 대표 권리자 일치율 88.9%, 제출 비율 21.6%. 자료 확보: IPC·요약·청구항·CPC 26/26, 상표 유사군·류 3/3. 같은 종류 제출 권리가 없는 상표·디자인 11건은 '분석 불가'(설계대로) |
| 실측으로 찾은 결함 | 같은 권리를 출원번호·등록번호로 함께 넣으면 대표 권리자 건수가 2로 세어져 일치율이 90%로 나옴 | `aggregateHolders`에서 등록번호 기준으로 한 번만 세도록 수정(88.9%), 시나리오 5 시험 보강 |
| 누계 | 실제 호출 약 252회(구조 실측 90 + 오늘 162). 응답 미보관, 권리자 정보 미기록 | 초당 상한 위반 없음(중계기 제어) |

## 5. 성능

| 항목 | 결과 | 비고 |
|---|---|---|
| 유사도 30만 쌍 | 4.3초(Node 22, 단일 스레드) | 50건마다 양보해 화면 멈춤 방지. Web Worker는 ROADMAP |
| 호출 속도 제어 | 설정 속도로 간격 유지 | test_rate_limiter_spacing, test_relay_rate_limit_end_to_end |
| 예상 호출·소요 시간 | 4단계에 표시(초당 50회 기준) | E2E에서 문구 확인 |
| 대량 결과 표 | 100건 단위 페이지, 정렬·검색·필터 | 화면 |
| 실행 파일 크기 | Windows 9.4MB, Linux 12.2MB (시험 빌드) | |
| 기동 시간 | Windows 1.01~1.02초, Linux 0.30~0.38초 (시험 빌드, 각 3회, 실행 → 화면 응답) | Windows CI 러너 기준. 백신 검사가 있는 기관 PC는 더 길 수 있음 |

## 6. 발견한 오류와 해결

| 오류 | 원인 | 해결 |
|---|---|---|
| XML 혼합 내용 순서가 뒤바뀜 | 텍스트를 자식보다 먼저 이어 붙임 | 순서 보존 '#text' 자식 노드 |
| 취소 시 부분 결과 소실 | 동시성 풀이 예외를 던짐 | 부분 결과 + `aborted` 표시 반환 |
| 공동소유·질권 권리가 '확인 필요'로 분류 | 보조 속성을 주 분류로 처리 | 정상 + 보조 표시(지시서 §9.2) |
| 다운로드 파일 이름이 'download' | 컨테이너 로캘이 비어 Chromium이 한글 파일명을 버림 | E2E를 UTF-8 로캘로 실행(Windows 무관) |
| XLSX 빈 `<definedNames>` | Excel에서 오류 가능 | 요소 제거 |
| 띄어쓰기 차이에 약한 텍스트 유사도 | 공백 포함 n-gram | 공백 제거 후 2·3-gram |
| 같은 뜻 다른 표현의 점수가 낮음(초기 임계값 척도와 불일치) | 문자 n-gram 코사인 특성 | 텍스트 항목에 제곱근 보정(순위 불변, 미검증 보정으로 명시) |
| 공통 키워드 '해상도' → '해상' | 조사 '도' 제거 | 조사 제거 예외 명사 목록 |
| **출원번호·등록번호 중복 입력이 2건으로 집계** | 번호 단위 중복만 제거 | 같은 등록번호로 확인되면 한 행으로 합치고 '중복 제출' 표시 |
| 쓰지 않는 중계 오퍼레이션 3개가 허용 목록에 남음 | Phase 0 초안 유지 | 제거, 허용 목록 = 사용 목록 시험 추가 |
| 업스트림 응답 본문의 Key 방어 없음 | 본문 무변경 원칙 | Key가 섞여 오면 마스킹(`redact_key`) |
| 실행 파일 이름에 버전 없음 | spec 이름 고정 | `IPPortfolioValidator_v{버전}` |
| 사용자 Windows PC 빌드에서 JS 테스트 2건 실패(2026-12-13 사용자 보고) | JS 테스트가 `python3`를 고정 호출(Windows에서는 Store 바로가기라 실행 안 됨), 빌드 가상환경에 openpyxl 없음. CI 러너에는 둘 다 있어 드러나지 않음 | Python 경로를 `PYTHON` 환경변수 → Windows `python` 순으로 찾고, build_exe.ps1이 빌드 가상환경 Python을 지정. openpyxl이 없으면 해당 1건은 통과가 아닌 '미검증'으로 표시. CI는 openpyxl 있는 Python으로 한 번 더 실행 |

## 7. 미검증 항목과 사유

| 항목 | 사유 | 검증 방법 |
|---|---|---|
| 실제 Windows PC에서 exe(27의 더블클릭·SmartScreen, 35의 Ctrl+C·창 닫기, 39) | CI 러너는 비대화형·Python 설치됨·영문 로캘 | 한글 Windows 10/11 PC에서 README.md §2.5의 8단계 절차 |
| KIPRIS 한도 초과 결과코드 | 공식 표 없음, 일부러 한도를 넘기지 않음 | 실제 발생 시 resultMsg 원문 표시로 대응 |
| 상표·디자인 고객번호 검색의 출원인 기준 여부 | 특허만 비교 실측(상표·디자인은 검색·조회 동작만 확인) | 양수 상표·디자인이 있는 권리자로 비교 |
| 사내 프록시·SSL 검사 실제 환경 | 재현 환경 없음 | 기관 PC에서 연결 테스트 |
| Excel 프로그램에서 파일 열기 | 이 환경에 Excel 없음(openpyxl로 구조 확인) | Windows Excel에서 열어 시트·서식 확인 |
| 유사도 보정·임계값의 타당성 | 실제 가치평가 데이터 없음 | ROADMAP §2 |

## 8. 릴리스 게이트 (지시서 §20) 현황

| 항목 | 상태 |
|---|---|
| JS 단위, Python 단위 테스트 전부 통과 | 충족 (97 / 93) |
| 통합 테스트 통과 | 충족 (E2E 4/4, 개발↔패키징 비교: Linux·Windows) |
| 보안 시나리오 28~32 | 충족 |
| 실제 API 테스트 결과 기록 | 충족(§4: pytest 7/7, 전체 흐름 2회) |
| API Key 검색 0건(저장소·이력·빌드 산출물) | 충족(저장소·이력·Linux 시험 빌드). Windows exe는 Key 없는 CI 빌드 |
| index.html 외부 리소스 0건 | 충족 |
| 127.0.0.1 바인딩 | 충족 |
| 문서와 구현 일치 | 이번 정리에서 대조(허용 목록 표는 코드에서 생성) |
| 미검증 항목과 사유 정리 | 충족(§7) |
| Windows exe 빌드·스모크·E2E | 충족(CI Windows). 실제 PC 확인 항목은 §7 |
| 사용자 승인 | **대기**(최종 릴리스 빌드 전) |
