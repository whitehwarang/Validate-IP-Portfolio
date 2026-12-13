# Windows exe 빌드 스크립트 (Windows PowerShell 5.1 이상, Python 3.11~3.13 64비트)
# 사용: 저장소 루트에서  powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
# 결과: dist\IPPortfolioValidator_v{버전}.exe  (빌드 후 스모크 테스트·릴리스 점검 자동 실행, 외부 통신 없음)
# 어느 단계든 실패하면 중단한다(지시서 §16.2).
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$version = (Select-String -Path relay\__init__.py -Pattern '__version__ = "([^"]+)"').Matches[0].Groups[1].Value
$exe = "dist\IPPortfolioValidator_v$version.exe"

Write-Host "[1/6] 빌드 전용 가상환경 준비 (.venv-build)"
if (-not (Test-Path ".venv-build")) { python -m venv .venv-build }
$py = ".\.venv-build\Scripts\python.exe"
& $py -m pip install --upgrade pip | Out-Null
& $py -m pip install -r packaging\requirements-build.txt -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "패키지 설치 실패" }

Write-Host "[2/6] 단위 테스트 (중계기 pytest, 화면 로직 Node.js)"
& $py -m pytest -v tests\relay
if ($LASTEXITCODE -ne 0) { throw "중계기 테스트 실패: 빌드를 중단합니다." }
if (Get-Command node -ErrorAction SilentlyContinue) {
  # JS 테스트가 부르는 Python을 빌드 가상환경으로 고정한다(Windows의 python3는 Store 바로가기일 수 있음).
  $env:PYTHON = (Resolve-Path $py).Path
  node tests\js\run.js
  if ($LASTEXITCODE -ne 0) { throw "JS 테스트 실패: 빌드를 중단합니다." }
} else { Write-Warning "Node.js가 없어 JS 단위 테스트를 건너뜀(TEST_REPORT에 미검증으로 기록)" }

Write-Host "[3/6] PyInstaller onefile 빌드"
if (Test-Path $exe) { Remove-Item $exe }
& $py -m PyInstaller packaging\ipv.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "빌드 실패" }

Write-Host "[4/6] 실행 파일 스모크 테스트 (기동, /api/health, 화면 제공, 종료 후 잔류 없음)"
& $py packaging\smoke_test.py $exe
if ($LASTEXITCODE -ne 0) { throw "스모크 테스트 실패" }

Write-Host "[5/6] 릴리스 점검 (Key 검색: 저장소·이력·dist, 외부 리소스, 바인딩)"
& $py tools\release_check.py --history --extra dist
if ($LASTEXITCODE -ne 0) { throw "릴리스 점검 실패" }

Write-Host "[6/6] 결과"
$item = Get-Item $exe
# Get-FileHash는 PowerShell 7에서 5.1을 띄우면 모듈 경로 문제로 못 찾는 경우가 있어 Python으로 계산한다.
$hash = (& $py -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest().upper())" $exe).Trim()
Write-Host ("완료: {0}  크기 {1:N1} MB" -f $exe, ($item.Length / 1MB))
Write-Host "SHA-256 $hash"
