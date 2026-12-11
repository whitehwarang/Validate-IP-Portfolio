"""PyInstaller 진입점: python -m relay와 같은 동작."""
import sys

from relay.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
