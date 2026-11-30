#!/usr/bin/env python3
"""Launcher: python3 profile.py <command>. Standard library only; reads and writes only inside git-rewind-data/."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from wprof.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
