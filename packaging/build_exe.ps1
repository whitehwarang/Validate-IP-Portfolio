# Windows exe 빌드 스크립트 (Windows PowerShell 5.1 이상, Python 3.11~3.13 64비트)
# 사용: 저장소 루트에서  powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
# 결과: dist\IPPortfolioValidator.exe  (빌드 후 스모크 테스트 자동 실행, 외부 통신 없음)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

Write-Host "[1/4] 빌드 전용 가상환경 준비 (.venv-build)"
if (-not (Test-Path ".venv-build")) { python -m venv .venv-build }
$py = ".\.venv-build\Scripts\python.exe"
& $py -m pip install --upgrade pip | Out-Null
& $py -m pip install -r packaging\requirements-build.txt

Write-Host "[2/4] 단위 테스트(중계기)"
& $py -m pip install pytest==9.1.1 | Out-Null
& $py -m pytest -q tests\relay
if ($LASTEXITCODE -ne 0) { throw "테스트 실패: 빌드를 중단합니다." }

Write-Host "[3/4] PyInstaller onefile 빌드"
& $py -m PyInstaller packaging\ipv.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "빌드 실패" }

Write-Host "[4/4] 실행 파일 스모크 테스트"
& $py packaging\smoke_test.py dist\IPPortfolioValidator.exe
if ($LASTEXITCODE -ne 0) { throw "스모크 테스트 실패" }

$hash = (Get-FileHash dist\IPPortfolioValidator.exe -Algorithm SHA256).Hash
Write-Host "완료: dist\IPPortfolioValidator.exe  SHA-256 $hash"
