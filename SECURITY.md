# SECURITY.md — 보안 설계와 점검 결과 (v0.1.0, 2026-12-11)

이 프로그램은 사용자 PC에서만 동작하는 로컬 중계기(`relay/`)와 화면(`web/index.html`)으로 이루어집니다. 외부로 나가는 통신은 중계기가 KIPRIS Plus(`https://plus.kipris.or.kr`)로 보내는 조회 요청뿐입니다.

## 1. 위협 모델과 대응 (지시서 §3.2)

| 위협 | 대응(구현 위치) | 검사 |
|---|---|---|
| 같은 네트워크의 다른 PC가 중계기에 접근 | `127.0.0.1`에만 바인딩. `Config.validate()`가 다른 주소를 거부(`relay/config.py`). Windows에서는 `SO_EXCLUSIVEADDRUSE`로 포트 가로채기 방지, `SO_REUSEADDR` 끔 | `test_server_socket_bound_to_loopback`, `test_config_rejects_non_loopback_bind`, `release_check.py` |
| 사용자가 연 다른 웹사이트가 브라우저로 중계기 호출(CSRF) | 기동 때 무작위 세션 토큰(`secrets.token_urlsafe`) 생성 → index.html 제공 시 주입 → 모든 `/api/*` 요청의 `X-IPV-Token` 헤더를 상수 시간 비교. 사용자 지정 헤더라 다른 출처는 사전 요청(preflight) 없이 보낼 수 없고, preflight(OPTIONS)는 거부. `Origin` 헤더가 있으면 자기 출처만 허용 | `test_missing_token_rejected`, `test_wrong_token_rejected`, `test_foreign_origin_rejected`, `test_preflight_options_refused`, E2E "타 출처 fetch 차단" |
| DNS 리바인딩 | `Host` 헤더가 `127.0.0.1:{포트}` 또는 `localhost:{포트}`일 때만 처리(HTML 제공 포함) | `test_host_header_rejected`, `test_host_rejected_for_html_too` |
| 다른 출처에서 응답 읽기 | CORS 허용 헤더(`Access-Control-Allow-*`)를 어떤 응답에도 내보내지 않음. `Cross-Origin-Resource-Policy: same-origin`, `Cross-Origin-Opener-Policy: same-origin`, `X-Frame-Options: DENY` | `test_no_cors_headers_anywhere` |
| 개방형 프록시 악용 | 업스트림 허용 목록(`UPSTREAMS` = KIPRIS Plus 하나), 오퍼레이션 허용 목록 10개, 오퍼레이션별 파라미터·형식 허용 목록, 중복 파라미터 거부, 브라우저가 보낸 Key 파라미터 거부. 임의 URL·호스트를 받는 기능 없음. `--upstream`(테스트용)은 URL을 해석해 `http://127.0.0.1:포트`·`http://localhost:포트`만 허용(사용자 정보·경로로 다른 호스트를 지정하는 형태 거부). 업스트림의 HTTP 리디렉션은 따라가지 않음(다른 호스트·HTTP 평문 전환 방지) | `test_test_upstream_must_be_local`, `test_upstream_cli_rejects_userinfo_bypass`, `test_upstream_redirect_not_followed`, `test_operation_allowlist`, `test_parameter_validation`, `test_upstream_allowlist_has_no_llm_hosts`, `test_unknown_upstream_refused`, `test_each_operation_reaches_expected_upstream`(허용 목록 = 사용 목록) |
| 화면 내 스크립트 삽입 | CSP nonce 기반: `default-src 'none'; script-src 'nonce-…'; style-src 'nonce-…'; connect-src 'self'; img-src 'self'; worker-src 'none'; font-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`(`unsafe-inline` 없음). HTML에 인라인 이벤트·`style=` 속성 없음. 외부 문자열(KIPRIS 응답, 입력값, 파일)은 `textContent`로만 넣음(`innerHTML` 미사용). `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer` | `test_token_injected_into_html_with_csp_nonce`, `test_security_headers_present`, `test_csp_has_no_worker_or_data_images`, E2E(CSP 위반·콘솔 오류 0건, 악성 HTML 입력이 실행·렌더링되지 않음) |
| 엑셀 수식 주입 | `= + - @ 탭 CR`로 시작하는 문자열 앞에 `'`를 붙이고, 모든 셀을 문자열(inlineStr)로 저장. 수식 요소 없음. 숫자형 번호도 문자열 저장 | `xlsx.test.js`(수식 0개, 문자열 형식), `scenarios.test.js` 시나리오 26 |
| 과도한 요청·응답 | 요청을 끝내지 않는 연결은 120초 뒤 끊음, 요청 본문 16KB 상한, 업스트림 타임아웃 30초, 응답 20MB 상한(`UPSTREAM_TOO_LARGE`), 전역 동시 요청 8개, 전역 호출 간격(초당 50회 상한, 초과 설정 거부) | `test_oversized_body_rejected`, `test_idle_connections_time_out`, `test_rate_limiter_spacing`, `test_relay_rate_limit_end_to_end`, `test_config_rejects_rate_over_50` |
| KIPRIS 계정 차단(초당 한도 초과) | 중계기 전역 호출 간격 제어(기본·상한 초당 50회). 429는 재시도하지 않고 `QUOTA_EXCEEDED`로 알림. 재시도는 네트워크 오류·타임아웃·5xx에만 지수 백오프 최대 2회 | `test_no_retry_on_4xx_and_429`, `test_retry_on_5xx_then_success`, `test_retry_gives_up` |
| 실행 중 확인용 포트 파일 위조·심볼릭 링크 | Windows는 사용자별 TEMP. POSIX 공용 `/tmp`에서는 사용자 번호를 붙인 이름, 본인 소유 일반 파일만 읽음, 심볼릭 링크를 따라가 쓰지 않음(`O_NOFOLLOW`), 권한 600 | `test_lock_file_is_per_user_and_ignores_foreign_or_symlink`, `smoke_test.py` '잠금 파일 생성(사용자 전용)' |
| 다운로드 파일 이름 | 대표 권리자 명칭의 경로 구분자·예약 문자·제어 문자를 `_`로 바꾸고 30자로 자름 | 코드 검토 |
| Key 노출 | 아래 §2 | §3 |

## 2. API Key 처리 흐름

1. 입력: 화면 1단계 입력란(`type=password`) → `POST /api/key`(JSON, 토큰·Origin 검사) 또는 실행 시 환경변수 `KIPRIS_API_KEY`.
2. 보관: 중계기 프로세스 메모리에만 보관(`KeyStore`). 디스크·브라우저 저장소(localStorage·sessionStorage·쿠키)에 저장하지 않음. 화면 입력란은 등록 직후 비움. 프로그램 종료·[삭제] 시 메모리에서 지움.
3. 사용: 중계기가 업스트림 URL을 만들 때만 쿼리 파라미터(`accessKey`/`ServiceKey`)로 붙임. KIPRIS Plus는 헤더 인증을 지원하지 않아 Key가 URL에 들어가므로, 통신은 **HTTPS로만** 하고(공식 샘플은 http이나 https 동작 실측) URL을 기록하지 않음.
4. 표시: 화면·응답·콘솔에는 앞 4자리 + `********`만(`mask_key`). 오류 메시지·예외 문자열은 `scrub()`로 Key 값과 `accessKey=`/`ServiceKey=` 값을 지운 뒤 내보냄. 기본 접근 로그는 끔(`log_message` 무력화), `--verbose`도 경로·상태만 표시.
5. 응답: `/api/*` 응답에 `Cache-Control: no-store`. KIPRIS 응답 본문은 그대로 전달하되, 방어용으로 본문에 Key(원문·URL 인코딩)가 섞여 오면 마스킹한다(`redact_key`, `test_upstream_body_key_redacted`). 실제 응답에 Key가 없는지는 실제 API 테스트(`tests/live`, 승인 후)에서도 검사한다.
6. 엑셀: Key를 다루지 않음. 오류 시트의 사유는 중계기가 이미 지운 메시지만 사용.

LLM 연계(향후): 설정 영역은 비활성이며 Key 입력란은 입력 불가. 저장·전송하지 않음. 중계기 허용 목록에 LLM 호스트가 없음(시험으로 확인). 향후 켤 때는 외부 전송 동의, Key 메모리 보관, 허용 목록 추가 범위를 별도로 검증한다(ROADMAP.md).

## 3. 점검 결과 (2026-12-11, Linux 개발 환경)

| 점검 | 결과 | 근거 |
|---|---|---|
| 보안 시나리오 28~32(다른 출처, 토큰, Host 변조, 허용 목록 외 요청, Key 노출) | 통과 | `python -m pytest -q`(93건 통과), E2E 4건 통과 — TEST_REPORT.md |
| Key 검색: 추적 파일·git 이력 전체·Linux 시험 빌드 산출물 | 0건 | `python tools/release_check.py --history --extra <dist>` (환경변수 값으로 검색, 값은 출력하지 않음. 가짜 Key를 심은 파일로 검출 동작도 확인) |
| 콘솔·응답·화면 소스에 Key | 미노출 | `test_key_never_in_responses_or_console`, E2E(화면 소스에 입력 Key 없음, 종료 후 콘솔 출력 검사), `smoke_test.py`(실행 파일 콘솔) |
| index.html 외부 리소스 참조 | 0건 | `release_check.py`(XLSX XML 네임스페이스 식별자만 존재, 불러오지 않음) |
| 브라우저 저장소 사용 | 없음 | 코드에 `localStorage`·`sessionStorage`·`document.cookie` 사용 없음 |
| 개인정보 수집 | 주민·법인·사업자등록번호를 받지 않음, `CorpBsApplicantService` 미사용 | 코드·허용 목록 |
| 실제 응답 보관 | 하지 않음 | 실제 API 테스트는 건수·분류만 출력. 보관이 필요하면 승인 후 `tests/fixtures_live/`(gitignore)만 사용 |
| Windows exe에서 토큰 거부·Key 마스킹·콘솔 Key 미노출·127.0.0.1 바인딩·다른 출처 차단 | 통과(GitHub Actions Windows) | `smoke_test.py` 12/12, E2E 실행 파일 4/4. Windows에서는 `SO_EXCLUSIVEADDRUSE`로 같은 포트 가로채기 방지. 실제 기관 PC(백신·프록시)는 미검증 |

## 4. 알려진 한계

- 같은 PC의 다른 로컬 프로그램(악성코드 등)은 루프백 주소로 중계기에 접속할 수 있습니다. 세션 토큰이 HTML에만 들어 있어 토큰 없이 API를 쓸 수는 없지만, 같은 사용자 권한으로 실행 중인 악성코드는 범위 밖입니다.
- 사내 SSL 검사 환경에서 `--cafile`로 추가 CA를 신뢰하게 하면 그 CA를 발급한 장비가 통신 내용(Key 포함)을 볼 수 있습니다. 기관 정책에 따라 사용하세요.
- exe는 코드 서명이 없습니다(README.md §2.6).

## 5. 취약점 제보

저장소 관리자에게 비공개로 알려 주세요. 제보에 실제 API Key를 포함하지 마세요.

## 5. 보안 점검 기록

| 일자 | 범위 | 발견 | 조치 |
|---|---|---|---|
| 2026-12-13 | 중계기 전체, index.html(DOM 삽입·저장소·다운로드·엑셀), 빌드·CI 스크립트 | ① `--upstream` 검사가 문자열 앞부분만 봐서 `http://127.0.0.1:@다른호스트` 형태로 Key를 다른 호스트에 보낼 수 있었음(명령행 인자를 바꿀 수 있어야 가능) ② 업스트림 HTTP 리디렉션을 자동으로 따라감 ③ POSIX 공용 `/tmp`의 포트 파일을 다른 사용자가 위조하거나 심볼릭 링크로 다른 파일을 덮어쓰게 할 수 있음(Windows는 해당 없음) ④ 요청을 끝내지 않는 로컬 연결이 스레드를 계속 차지할 수 있음 ⑤ CSP에 쓰지 않는 `data:`·`blob:` 이미지·worker 허용 ⑥ 다운로드 파일 이름에 제어 문자 허용 | 모두 수정, 시험 추가(pytest 79 → 93). innerHTML·eval·브라우저 저장소 사용 없음, Key는 로그·응답·엑셀에 없음을 다시 확인 |
| 2026-12-24 | 평가 하네스(`tests/live/eval.js`)와 이번 기능 추가분(원출원인 확장, 의뢰 기업명, 추천 점수) | 새 외부 호출 경로 없음(기존 허용 오퍼레이션 `patent.biblio`·검색·`reg.info`만 사용). 의뢰 기업명은 화면 메모리·엑셀에만 쓰고 저장·전송하지 않음. 평가 하네스는 회사명·권리자 명칭·응답을 출력·저장하지 않고 그룹을 A~E로만 표시, 평가 목록 파일은 저장소에 넣지 않음. 평가 중 캐시는 세션 메모리 전용 중계(개발 환경 임시 도구, 저장소 미포함)로 디스크 저장 없음 | 해당 없음(점검 결과 문제 없음) |
