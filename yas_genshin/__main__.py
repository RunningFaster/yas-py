"""Run with: python -m yas_genshin [options]"""

from __future__ import annotations

import sys

from .cli import main


def _entry() -> int:
    rc = main()
    try:
        print("按回车键退出……")
        input()
    except (EOFError, KeyboardInterrupt):
        pass
    return rc


if __name__ == "__main__":
    sys.exit(_entry())
