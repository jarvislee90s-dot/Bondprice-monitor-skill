"""Module entry point for `python -m bondmon`."""
from __future__ import annotations

import sys


def main() -> int:
    from bondmon.cli import main as cli_main

    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
