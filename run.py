"""Top-level launcher for PyInstaller (absolute import, no relative-import issue)."""
import sys
from rdc_quote_checker.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
