# -*- mode: python ; coding: utf-8 -*-
# PyInstaller onefile 설정. 실행: pyinstaller packaging/ipv.spec (저장소 루트에서)
# Windows exe는 Windows에서만 만들 수 있다(교차 빌드 불가). Linux에서는 같은 설정으로 시험 빌드만 한다.
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent  # noqa: F821 (PyInstaller가 SPECPATH를 넣어 준다)
IS_WIN = sys.platform == "win32"
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "relay" / "__init__.py").read_text(encoding="utf-8")).group(1)

a = Analysis(  # noqa: F821
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "web" / "index.html"), "web")],
    hiddenimports=[],
    excludes=["tkinter", "unittest", "pydoc", "test", "lib2to3", "sqlite3", "asyncio"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, a.binaries, a.datas, [],
    name=f"IPPortfolioValidator_v{VERSION}",  # 지시서 §16.1 파일명 형식
    console=True,            # 검은 창: 실행 상태·종료 안내 표시(닫으면 종료)
    upx=False,               # 백신 오탐을 줄이기 위해 압축하지 않는다
    debug=False, strip=False,
    icon=str(ROOT / "packaging" / "icon.ico") if IS_WIN else None,
    version=str(ROOT / "packaging" / "version_info.txt") if IS_WIN else None,
)
