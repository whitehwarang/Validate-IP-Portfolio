# THIRD_PARTY_LICENSES.md — 외부 라이브러리·패키지

## 1. 실행 파일·화면에 포함되는 것

| 이름 | 버전 | 라이선스 | 용도 |
|---|---|---|---|
| Python 표준 라이브러리(인터프리터 포함) | 빌드에 쓴 Python 버전(3.11~3.13) | PSF License Agreement (Python Software Foundation License) | 로컬 중계기 실행. PyInstaller가 실행 파일 안에 인터프리터와 표준 라이브러리 일부를 넣음 |
| PyInstaller 부트로더 | 6.22.3 | GPL-2.0-or-later + 부트로더 예외(Bootloader Exception) | 단일 exe 실행 시 압축 해제·실행. 예외 조항에 따라 생성된 실행 파일은 GPL 의무 없이 배포 가능 |

`web/index.html`은 외부 라이브러리·폰트·스크립트를 포함하지 않습니다. ZIP·XLSX 생성, XML 해석, 유사도 계산은 모두 직접 구현했습니다. 아이콘(`packaging/icon.ico`)은 `tools/make_icon.py`로 직접 그린 도안입니다.

Windows 실행 파일에는 PyInstaller가 Python 런타임과 함께 Microsoft Visual C++ 런타임 DLL(Python 배포판에 포함된 `vcruntime140.dll` 등)을 넣을 수 있습니다. 이 DLL은 Python 배포판의 재배포 조건(Microsoft Visual C++ Redistributable 사용 조건)을 따릅니다. 최종 Windows 빌드 후 포함 파일 목록을 확인해 이 표를 갱신합니다(미검증: Windows 빌드 전).

## 2. 빌드에만 쓰는 것 (실행 파일에 포함되지 않음)

| 이름 | 버전 | 라이선스 | 용도 |
|---|---|---|---|
| PyInstaller | 6.22.3 | GPL-2.0-or-later + 부트로더 예외 | exe 빌드(`packaging/requirements-build.txt`) |
| altgraph | 0.17.5 | MIT | PyInstaller 의존성(모듈 그래프) |
| pyinstaller-hooks-contrib | 2026.11 | GPL-2.0-or-later / Apache-2.0(파일별 이중) | PyInstaller 의존성(패키지 훅) |

## 3. 개발·테스트에만 쓰는 것 (실행 파일에 포함되지 않음)

| 이름 | 버전 | 라이선스 | 용도 |
|---|---|---|---|
| pytest | 9.1.1 | MIT | 중계기 단위 테스트(`requirements-dev.txt`) |
| Node.js | 22.x | MIT | 화면 핵심 로직 단위 테스트 실행(외부 npm 패키지 없음) |
| Playwright (Node.js) | 1.63.0 | Apache-2.0 | 브라우저 E2E 테스트 |
| Chromium | Playwright 1.63.0 번들 | BSD-3-Clause 등(Chromium 라이선스) | E2E 테스트용 헤드리스 브라우저 |
| openpyxl | 3.1.5 | MIT | 테스트에서 생성한 XLSX가 열리는지 검증 |

## 4. 외부 서비스

| 서비스 | 용도 | 조건 |
|---|---|---|
| KIPRIS Plus Open API (한국특허정보원) | 권리 조회 | 사용자가 발급받은 API Key와 KIPRIS Plus 이용 약관·호출 제한을 따름 |
