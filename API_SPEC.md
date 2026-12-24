# API_SPEC.md — KIPRIS Plus API 명세·실측 결과

- 조사일: 2026-12-09(공식 명세), 실측: 2026-12-11(실제 Key, 구조 확인용 호출 90회, 응답 미보관). 최종 정리: 2026-12-11(v0.1.0)
- 조사 방법: KIPRIS Plus 포털 "데이터 상세 > 오퍼레이션" 화면이 내려주는 공식 명세(요청 주소, 입력값, 출력값, 샘플)를 직접 수집·정리. 공공데이터포털(data.go.kr) 목록, KIPRIS Plus FAQ 병행 확인.
- 상태 표기: **확인**(공식 문서로 확인) / **실측**(이 환경에서 실제 호출로 확인) / **미검증**(실제 API Key가 있어야 확인 가능)
- 이 문서의 샘플 값은 공식 문서 예시다. 실제 조회 데이터는 이 문서에 기록하지 않는다.

## 1. 출처

| 자료 | URL |
|---|---|
| 데이터 목록(API 50종) | https://plus.kipris.or.kr/portal/data/service/List.do?subTab=SC001&entYn=N&menuNo=200100 |
| 특허·실용 공개·등록공보 | https://plus.kipris.or.kr/portal/data/service/DBII_000000000000001/view.do?menuNo=200100 |
| 상표 출원 속보(상표 검색·서지) | https://plus.kipris.or.kr/portal/data/service/DBII_000000000000012/view.do?menuNo=200100 |
| 디자인 공보 | https://plus.kipris.or.kr/portal/data/service/DBII_000000000000008/view.do?menuNo=200100 |
| 등록사항(RegistrationService) | https://plus.kipris.or.kr/portal/data/service/DBII_000000000000015/view.do?menuNo=200100 |
| 권리자 변동 이력(RightHolderService, RightTransferService) | https://plus.kipris.or.kr/portal/data/service/DBII_000000000000541/view.do?menuNo=200100 |
| 대표 출원인(RpstApplicantService) | https://plus.kipris.or.kr/portal/data/service/DBII_000000000000020/view.do?menuNo=200100 |
| FAQ(호출 제한, 요금) | https://plus.kipris.or.kr/portal/bbs/Faq_info.do?bbsId=B0000019&menuNo=210190 |
| 공공데이터포털 등록사항 API | https://www.data.go.kr/data/15056882/openapi.do |

## 2. 공통 사항

| 항목 | 내용 | 상태 |
|---|---|---|
| 호스트 | `plus.kipris.or.kr` | 확인 |
| URL 체계 | (구) `/openapi/rest/{Service}/{operation}?...&accessKey=KEY` / (신) `/kipo-api/kipi/{Service}/{operation}?...&ServiceKey=KEY`. 오퍼레이션마다 문서상 체계가 다름 | 확인 |
| HTTPS | 공식 샘플은 `http://`이나 `https://`로 두 체계 모두 응답함 | **실측** |
| 인증 | Key를 **쿼리 파라미터**로 전달(`accessKey` 또는 `ServiceKey`). 헤더 방식 없음 → URL 로그 마스킹 필수 | 확인 |
| 응답 형식 | XML, UTF-8 (`text/xml;charset=utf-8`) | **실측** |
| 오류 응답 | HTTP 200 + 본문 `<header><resultCode>…</resultCode><resultMsg>…</resultMsg>` (신 체계는 `<successYN>N</successYN>` 추가) | **실측** |
| 결과코드 | 정상 `00`(구 체계 resultMsg `success`, 신 체계 `NORMAL SERVICE.`), 파라미터 오류 `10 INVALID_REQUEST_PARAMETER_ERROR`, 인증 오류 `30 SERVICE_KEY_IS_NOT_REGISTERED_ERROR` 실측. 결과 없음은 정상(00) + 검색은 totalCount 0, `registrationInfo`는 빈 `registrationInfo`(registrationRightInfo 없음)로 옴(실측). 형식이 틀린 등록번호도 00 + 빈 결과. 한도 초과 코드는 공식 표를 찾지 못함 → resultMsg 원문 표시 | 일부 실측 / 한도 초과 미검증 |
| 호출 제한 | 계정 기준 무료 초당 50회, 유료 초당 100회(초과 시 계정 차단, 해제는 전화·HelpDesk). **무료는 전 상품 합산 월 1,000회**(매월 1일 초기화). 유료 무제한: 1일 5,320원 / 1년 1,941,800원(API 1~2개 상품 50% 할인) | 확인(FAQ) |
| 상품 신청 | API 상품별로 이용 신청 필요. 무료 정책 상품은 별도 승인 없이 사용 | 확인(FAQ) |
| 페이지네이션 | 신 체계: `pageNo`, `numOfRows`(기본 20, 최대 500), 응답 `count/totalCount`. 구 체계: `docsStart`, `docsCount`(기본 30, 최대 500), 응답 `TotalSearchCount` | 확인 |
| 갱신주기 | 공보 일 단위, 등록사항 주 단위, 권리자 변동 이력 일 단위 | 확인 |
| 호출 IP·도메인 등록 | 문서·FAQ에 요구사항 없음 | 미검증 |
| 브라우저 직접 호출(CORS) | `Access-Control-Allow-Origin` 헤더 없음. Chromium에서 `blocked by CORS policy` 확인 → **로컬 중계기 필요** | **실측** |
| 중계기 경유 호출 | Phase 0 PoC(`poc/minimal_relay.py`)로 127.0.0.1 → HTTPS → KIPRIS 왕복, 응답 본문 무변경 전달, Key 마스킹 확인(더미 Key로 인증 오류 응답 수신) | **실측** |
| 해외 IP에서 접속 | 이 클라우드 환경(국외 추정)에서도 응답함 | 실측 |

## 3. 기능별 구현 가능 여부 (§5.1)

| 필요 기능 | 사용 API | 판단 |
|---|---|---|
| 번호 기반 권리 조회 | 특허 `getAdvancedSearch`(applicationNumber/registerNumber), 상표·디자인 `getAdvancedSearch`, 각 `getBibliographyDetailInfoSearch`(출원번호), `RegistrationService/registrationInfo`(등록번호) | **가능** |
| 현재 권리자 조회 (최초 출원인과 구분) | `RegistrationService/registrationLastRightHolderInfo` → `lastRightHolderName`. 출원인은 서지 `applicantInfo`로 별도 | **가능** (등록된 권리 한정) |
| 특허고객번호 조회 | `registrationLastRightHolderInfo/lastRightHolderNumber` = "최종권리자번호(특허고객번호)" | **가능** |
| 보유 권리 역조회 (특허고객번호 → 현재 보유 권리) | **직접 지원하는 API 없음.** `getAdvancedSearch`의 `applicant`는 "출원인명/특허고객번호"(출원인 기준), `rightHoler`/`regPrivilegeName`은 "등록권자명"(문서상 명칭만 예시) | **부분 가능 (대안 필요, §4)** |
| 권리 상태 | 검색 결과 `registerStatus`(공개·등록·거절·무효·소멸·취하·포기), `registrationRightInfo`의 `expirationDate`·`terminationDate`·`terminationCauseName` | **가능** |
| 권리 이전 정보 | `registrationRightHolderV2Info`(순위별 권리자·의무자, 순위관련자코드), `RightHolderService/rightHolderInfo`(순위관련자 특허고객번호), `RightTransferService/*` | **가능** |
| 공동소유 | `registrationInfo` / `registrationLastRightHolderInfo`가 공동권리자마다 `registrationLastRightHolderInfo` 요소를 하나씩 반환(고객번호·명칭). 지분 정보 필드는 없음 → 지분은 "확인 불가" | **실측** |
| 질권 | `registrationInfo`의 `registrationRightRankInfo`: 질권은 권리자란에 `documentName`=`질권설정등록` 또는 `근질권설정등록`. `disappearanceFlag`=`N`이면 유효, `Y`면 말소(뒤에 `질권등록의 말소등록` 순위가 붙음). 질권자는 같은 순위번호의 `registrationRightHolderInfoA`(`rankCorrelatorType`=권리자), 설정자는 의무자. 채권액 등 상세는 `registrationInformationV2` | **실측**(실제 질권 2건: 유효 1, 말소 1) |
| 기술정보 (명칭·요약·IPC·CPC·청구항) | 검색 결과에 명칭·IPC·초록 포함. `getBibliographyDetailInfoSearch`에 IPC·초록·청구항 포함. CPC는 `patentCpcInfo` | **가능** |
| 상표정보 (상품류·지정상품·유사군) | 검색 결과 `classificationCode`, `trademarkDesignationGoodstInfo`, `trademarkSimilarityCodeInfo` | **가능** |
| 디자인정보 (물품명·분류) | 검색 결과 `articleName`, `designMainClassification`, `getCreativeSummaryInfo`(창작의 요점) | **가능** |

## 4. 핵심 판단: 특허고객번호 기반 보유 권리 역조회

**결론: "특허고객번호를 넣으면 현재 보유 등록 권리 전체를 돌려주는" API는 없다.** 검색 API의 `applicant`(상표·디자인은 `applicantName`)에 특허고객번호를 넣을 수 있으나, 이는 **출원인 기준**이다.

### 4.1 실측 결과 (2026-12-11, 실제 Key, 특허 검색 `getAdvancedSearch`)

| 확인 내용 | 결과 |
|---|---|
| 고객번호 검색이 동작하는가 | 동작함. 출원인 고객번호로 검색 결과 반환 |
| **양수받은 권리가 고객번호 검색에 나오는가** | **나오지 않음.** 현재 권리자 고객번호 + 해당 등록번호로 검색 시 0건(유효 등록 권리 3건, 소멸 권리 1건 모두 동일) |
| 양도한 권리가 원 출원인의 고객번호 검색에 나오는가 | **나옴.** 이미 타인에게 이전된 권리도 원 출원인 고객번호로 검색됨 → 현재 권리자 검증으로 제외해야 함 |
| 검색 결과의 `applicantName` | 출원인(원 출원인) 표시. 현재 권리자 아님 |
| `rightHoler`(등록권자)에 고객번호 입력 | 0건. 명칭만 동작 |
| 등록권자명 검색 대상 | 등록된 권리만 해당(공개·거절·취하 상태는 0건). 출원인 필드를 검색하는 것은 아님 |
| **등록권자명 검색이 현재 권리자 기준인가** | **아님.** 등록 후 이전된 권리 3건(법인분할 2, 양도 1)이 새 권리자명과 **이전 권리자명 모두로** 검색됨. 소멸 권리 1건도 이전·이후 권리자명 모두로 검색됨 → 등록원부상 권리자 이력 전체가 검색 대상으로 보임 |
| 양도한 권리가 "고객번호 검색 ∩ 등록권자명 검색"에서 빠지는가 | **빠지지 않음.** 양도한 권리가 원 권리자의 고객번호 + 원 권리자명 동시 조건으로 1건 검색됨 |
| 권리자 명칭 표기 민감도 | 등록사항 API의 명칭 `주식회사 OO` 형태로는 0건, `(주)OO`·`OO` 형태로는 1건(실제 법인 1곳, 이름은 기록하지 않음). 명칭 표기에 따라 결과가 달라짐 |
| 규모 비교(대형 권리자 1곳, 등록 상태) | 고객번호 검색 18,701건 / 등록권자명 검색 19,279건 |
| 현재 권리자 | `registrationLastRightHolderInfo`가 최종권리자 고객번호·명칭 반환(실측) |

### 4.2 결론

- 어떤 검색 조건도 "현재 권리자" 기준이 아니다. 고객번호 검색은 출원인 기준, 등록권자명 검색은 권리자 이력 기준이다.
- 따라서 **현재 보유 여부는 권리별 등록사항 조회(`registrationLastRightHolderInfo` 또는 `registrationInfo`)로만 확정**할 수 있다. 검색 결과를 겹치는 방식으로 개별 조회를 생략할 수 없다(양도한 권리가 교집합에 남음).
- 등록권자명 검색은 양수받은 권리를 후보에 넣는 용도로만 쓸 수 있고, 명칭 표기 차이로 누락될 수 있다.

### 4.3 구현 방식 검토(결정 전 기록)

1. 후보 수집: 고객번호 검색(등록 상태) + 선택적으로 등록권자명 검색.
2. 후보 전부 현재 권리자 검증(권리당 1회). 서버 부하 완화: 낮은 호출 속도 기본값, 세션 캐시, 실행 전 예상 호출 수 확인, 중간 취소, 상한 초과 시 "검증 미완료" 표시.

한계(화면·엑셀에 명시 예정):
- 고객번호 검색만 쓰면 양수받은 권리는 누락된다.
- 등록권자명 보조 검색을 써도 명칭 표기 차이로 누락될 수 있어 **완전성 보장 불가** 표시.
- 법인·사업자등록번호 → 특허고객번호 API(`CorpBsApplicantService`)는 존재하나, 지시서 §2.6에 따라 사용하지 않는다.
- 대안(범위 외): 등록사항 BULK 데이터(권리자) 구매 후 로컬 색인 — 대형 권리자에서 API 부하 없이 현재 권리자 판별 가능.

### 4.4 확정 사항 (2026-12-11 사용자 결정)

- 후보 수집: **특허고객번호 검색만** 사용(등록권자명 보조 검색 미사용). 양수받은 권리 누락 가능성을 화면·엑셀에 안내.
- 현재 권리자 확인: **후보 전체**를 `registrationInfo`로 확인(권리당 1회). 양도한 권리는 이 단계에서 제외.
- 호출 속도: 중계기 전역 **초당 50회 상한**.

### 4.5 권리 종류별 후보 검색 조건 (실측)

| 종류 | 오퍼레이션 | 필수 조건 |
|---|---|---|
| 특허·실용 | `patUtiModInfoSearchSevice/getAdvancedSearch` | `applicant={고객번호}`, `lastvalue=R`, `patent`·`utility` 선택 |
| 상표 | `trademarkInfoSearchService/getAdvancedSearch` | `applicantName={고객번호}`, 권리구분 플래그 중 `registration=true`(나머지 false), **상표유형 플래그 9종과 표장구성 플래그 13종 중 각 1개 이상 true 필수**(모두 false/미입력 시 resultCode 10). 상표 출원번호 접두 `40`·`41`·`45`·`50` 등 확인 |
| 디자인 | `designInfoSearchService/getAdvancedSearch` | `applicantName={고객번호}`, `registration=true`(나머지 false), **디자인 유형 플래그 `etc`·`part`·`simi` 필요**(없으면 resultCode 10) |

`registrationInfo`는 특허·실용·상표·디자인 등록번호 모두 동작(실측). 상표·디자인은 `titleOfInvention`이 비어 있어 명칭은 검색 결과(`title`, `articleName`)를 사용.

### 4.6 양수 권리 보완: 원출원인 고객번호 검색 (2026-12-24 추가)

고객번호 검색이 출원인 기준이라 양수 권리가 빠지는 한계(§4.2)를 **고객번호 검색만으로** 줄인다(등록권자명 검색 미사용 결정 유지).

- 제출 권리 중 대표 권리자가 보유하고 권리 이전 기록이 있는 특허·실용신안(양수 권리)의 서지 `patent.biblio`에서 출원인 고객번호(`applicantInfoArray/applicantInfo/code`, 12자리, 실측)를 읽는다(권리당 1회, 6단계에서 재사용).
- 그 번호(원출원인)로도 고객번호 검색을 하고, 찾은 후보도 `registrationInfo`로 현재 권리자를 확인해 **대표 권리자가 보유한 것만** 미제출로 집계한다. 보유 판단에는 원출원인 번호를 쓰지 않는다.
- 원출원인의 등록 권리(선택 종류 합계)가 100건 이하면 자동 선택, 넘으면 표시만 하고 사용자가 고른다(대학·대기업처럼 큰 출처에서 1건 양수한 경우 호출 낭비 방지).
- 확정 평가 대상 55건 홀드아웃 평가에서 후보 수집 재현율 58.2% → 96.4%(TEST_REPORT §9). 남는 누락은 제출하지 않은 출처에서 양수한 권리, 양수 상표·디자인(서지 출원인 정보를 쓰지 않음).

## 5. 호출량 추정 (구현 기준)

N = 제출 권리 수, M = 후보(고객번호 검색 결과) 수, K = 미제출 보유 권리 수, P = 검색 페이지 수(500건 단위)

| 단계 | 호출 수 | 화면 표시 |
|---|---|---|
| 제출 권리 조회 | 등록번호 입력 1회(`reg.info`), 출원번호 입력 2회(검색 + `reg.info`), 상표·디자인 등록번호는 명칭 확인 검색 1회 추가 | 3단계 버튼 옆 예상 호출 수 |
| 원출원인 확인 | 제출한 양수 특허·실용 × 1(`patent.biblio`, 6단계에서 재사용) | 4단계 진행 표시 |
| 후보 건수 확인 | (대표 고객번호 + 원출원인 고객번호) × 권리 종류 수 × 1(첫 페이지) | 4단계 표(원출원인은 선택 상자) |
| 후보 수집 | 나머지 페이지 (P−1) × 종류 | 4단계 예상 호출·소요 시간 |
| 현재 권리자 확인 | M × 1(`reg.info`, 제출분과 겹치면 캐시 재사용). 선택한 원출원인의 등록 권리도 M에 포함 | 같은 곳 |
| 유사도 자료(기본) | 제출 특허·실용 서지 N₁ × 1(`patent.biblio`), 상표 지정상품 × 1(`trademark.goods`) | 6단계 예상 호출 수(이미 받은 자료 제외) |
| 청구항(선택) | 미제출 특허·실용 K × 1(`patent.claim`) | 체크 시 반영 |
| CPC(선택) | (제출 + 미제출 특허·실용) × 1(`patent.cpc`) | 체크 시 반영 |

예: 특허만, 등록번호 20건, 후보 150건 → 조회 20 + 검색 1 + 확인 약 130(제출분 20건은 캐시) ≈ 151회, 유사도 기본 +20회, 청구항 포함 시 미제출 수만큼 추가. 사용자는 호출 수 무제한 계정을 사용(2026-12-11 확인)하므로 월 한도는 문제되지 않으며, 초당 한도를 넘지 않도록 중계기 전역 **초당 50회** 상한으로 호출 간격을 제어한다. 같은 세션에서 같은 요청은 다시 보내지 않는다(캐시). 대형 권리자는 확인 호출이 수만 회가 될 수 있어 실행 전 예상 호출·소요 시간을 보여 주고 진행률·취소를 제공한다.

## 6. 중계기 오퍼레이션 매핑표 (구현 기준, `relay/kipris.py`)

브라우저는 `/api/kipris/{op}`만 호출한다. 업스트림 호스트는 `https://plus.kipris.or.kr` 하나뿐(`UPSTREAMS`). Key 파라미터(`accessKey`·`ServiceKey`)는 중계기만 붙이며 브라우저가 보내면 `BAD_PARAMS`로 거부한다. 표에 없는 오퍼레이션은 `OPERATION_NOT_ALLOWED`(403).

| op (중계기) | 업스트림 경로 | Key 파라미터 | 허용 파라미터 | 화면 용도 |
|---|---|---|---|---|
| `reg.info` | `/openapi/rest/RegistrationService/registrationInfo` | accessKey | registrationNumber | 제출 권리 등록사항(현재 권리자·상태·순위·질권), 후보 현재 권리자 확인 |
| `reg.lastRightHolder` | `/openapi/rest/RegistrationService/registrationLastRightHolderInfo` | accessKey | registrationNumber | 예비(화면 미사용, 가짜 서버·테스트 지원) |
| `patent.search` | `/kipo-api/kipi/patUtiModInfoSearchSevice/getAdvancedSearch` | ServiceKey | applicationNumber, registerNumber, applicant, patent, utility, lastvalue, pageNo, numOfRows, sortSpec, descSort | 번호 조회(출원↔등록), 고객번호 후보 검색 |
| `patent.biblio` | `/kipo-api/kipi/patUtiModInfoSearchSevice/getBibliographyDetailInfoSearch` | ServiceKey | applicationNumber | 제출 특허 IPC·요약·청구항(유사도) |
| `patent.cpc` | `/openapi/rest/patUtiModInfoSearchSevice/patentCpcInfo` | accessKey | applicationNumber | CPC(유사도, 선택 시) |
| `patent.claim` | `/openapi/rest/patUtiModInfoSearchSevice/patentClaimInfo` | accessKey | applicationNumber | 미제출 특허 청구항(유사도, 선택 시) |
| `trademark.search` | `/kipo-api/kipi/trademarkInfoSearchService/getAdvancedSearch` | ServiceKey | applicationNumber, registerNumber, applicantName, 권리구분 8종(application, registration, refused, expiration, withdrawal, publication, cancel, abandonment), 상표유형 9종(trademark, serviceMark, businessEmblem, collectiveMark, geoOrgMark, trademarkServiceMark, certMark, geoCertMark, internationalMark), 표장구성 13종(character, figure, compositionCharacter, figureComposition, fragrance, sound, color, colorMixed, dimension, hologram, invisible, motion, visual), pageNo, numOfRows, sortSpec, descSort | 번호 조회·명칭, 고객번호 후보 검색 |
| `trademark.goods` | `/openapi/rest/trademarkInfoSearchService/trademarkDesignationGoodstInfo` | accessKey | applicationNumber | 지정상품·유사군(상표 유사도) |
| `trademark.simcode` | `/openapi/rest/trademarkInfoSearchService/trademarkSimilarityCodeInfo` | accessKey | applicationNumber | 예비(화면 미사용, 가짜 서버·테스트 지원) |
| `design.search` | `/kipo-api/kipi/designInfoSearchService/getAdvancedSearch` | ServiceKey | applicationNumber, registrationNumber, applicantName, 상태 8종(open, rejection, destroy, cancle, notice, registration, invalid, abandonment), 유형 3종(etc, part, simi), pageNo, numOfRows, sortSpec, descSort | 번호 조회·명칭, 고객번호 후보 검색 |

파라미터 형식 검사: 13자리 번호(`^\d{13}$`), 특허고객번호 12자리, 불리언 `true|false`, `lastvalue` 한 글자(A·C·F·G·I·J·R 또는 빈 값), `pageNo` 1~99999, `numOfRows` 1~500, 중복 파라미터 거부. 각 경로는 공식 샘플 URL과 대조했다. 허용 목록 10개 오퍼레이션 모두 실제 Key로 응답을 받아 해석까지 확인했다(실측, 2026-12-11 전체 흐름 시험: `patent.cpc`·`patent.claim` 26/26건, `trademark.goods` 3/3건 자료 확보 — TEST_REPORT.md §4). 디자인 상태 플래그 철자(`cancle`)는 공식 문서 표기 그대로다.

Phase 0 초안에 있던 `reg.rightHolderV2`·`reg.infoV2`·`rightHolder.info`·`design.biblio`와 `rightHoler`·`regPrivilegeName`(등록권자명) 파라미터는 화면에서 쓰지 않으므로(사용자 결정: 고객번호 검색만 사용) 허용 목록에서 뺐다.

### 6.1 화면이 쓰는 응답 필드(실측 경로)

| 응답 | 경로 | 쓰는 값 |
|---|---|---|
| 등록사항 `reg.info` | `response/body/items/registrationInfo` | `registrationRightInfo`(출원·등록번호/일자, 존속기간 만료일, 소멸일·소멸원인, 명칭, 원출원번호 `originalApplicationNumber`: 분할·변경 출원일 때만 값, 실측), `registrationLastRightHolderInfo`(최종권리자 고객번호·명칭, 공동권리자는 요소 반복), `registrationRightRankInfo`(순위번호, 서류명, 말소 여부 `disappearanceFlag`), `registrationRightHolderInfo/registrationRightHolderInfoA`(순위 관련자: 권리자/의무자, 명칭), `registrationRightHolderInfoB`(순위별 원인: 양도·질권설정 등). 등록사항이 없으면 빈 `registrationInfo` |
| 신 체계 검색 | `response/header`(`successYN`, `resultCode`, `resultMsg`), `body/items/item`, `count/totalCount` | 특허: applicationNumber, registerNumber, registerStatus, inventionTitle, ipcNumber(`|` 구분), astrtCont, applicantName, 일자들. 상표: applicationNumber, registrationNumber, applicationStatus, title, classificationCode. 디자인: applicationNumber, registrationNumber, applicationStatus, articleName, designMainClassification |
| 특허 서지 `patent.biblio` | `body/item/biblioSummaryInfoArray/biblioSummaryInfo`, `ipcInfoArray/ipcInfo`, `abstractInfoArray/abstractInfo/astrtCont`, `claimInfoArray/claimInfo/claim`, `applicantInfoArray/applicantInfo`(`code`=출원인 특허고객번호, `name`) | 명칭, IPC, 요약, 청구항, 원출원인 고객번호(§4.6). 같은 응답의 `inventorInfoArray`·`familyInfoArray`·`priorityInfoArray`·`priorArtDocumentsInfoArray`·`rndInfoArray`(국가R&D)도 실측했으나 평가 대상과 비대상을 구분하지 못해(TEST_REPORT §9.3) 쓰지 않는다 |
| 구 체계 | `response/header/resultCode`, `body/items/…` | CPC(`patent.cpc`), 청구항(`patent.claim`), 지정상품·유사군(`trademark.goods`) |

## 7. 번호 체계 (문서 예시 기준)

| 구분 | 형식 | 예 |
|---|---|---|
| 출원번호 | 13자리: 권리코드 2 + 연도 4 + 일련번호 7 | 특허 `10`, 실용 `20`, 디자인 `30`, 상표 `40` (예: 1020050050026) |
| 등록번호 | 13자리: 권리코드 2 + 등록번호 7 + `0000` | 2000642310000, 4007360880000 |
| 특허고객번호 | 12자리 숫자 | 219990043221 |

## 8. 미검증 항목 (2026-12-11 기준)

| 항목 | 상태 | 영향과 처리 |
|---|---|---|
| 한도 초과 시 resultCode/resultMsg | 미검증(공식 표 없음, 일부러 한도를 넘기는 시험은 하지 않음) | HTTP 429면 중계기가 `QUOTA_EXCEEDED`, 본문 결과코드면 resultMsg 원문을 `KIPRIS_{코드}`로 표시하고 '조회 실패(미검증)'로 남김. 재조회 가능 |
| 상표·디자인 고객번호 검색이 특허와 같은 출원인 기준인지 | 미검증(특허만 비교 실측. 상표·디자인은 검색·조회 동작만 실측) | 같은 한계를 가정하고 화면·엑셀에 '양수받은 권리 누락 가능'을 공통 안내 |
| KIPRIS 웹 상세 화면 링크 형식 | 미검증(공식 딥링크 형식 미확인) | 결과 화면·엑셀에 링크 열을 두지 않음(번호 복사 버튼 제공) |
| 데이터 기준일 | API 응답에 기준일 필드 없음 | 엑셀에 '확인 불가'와 공식 갱신주기(등록사항 주 단위, 공보 일 단위)를 표시 |
| 호출 IP·도메인 등록 요구 | 문서에 요구 없음, 국외 IP에서도 응답(실측) | 해당 없음 |

완료된 실측: 고객번호 검색 동작과 양도 권리 포함(§4.1), 등록권자명 검색 기준(권리자 이력, §4.1), 공동소유 복수 반환, 질권 서류명·말소 표시(§3), 상표·디자인 검색 필수 플래그와 결과 필드(§4.5), 결과 없음·형식 오류 번호의 응답(§2).
