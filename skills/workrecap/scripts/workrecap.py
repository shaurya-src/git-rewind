#!/usr/bin/env python3
"""Launcher: python3 workrecap.py <command>. Standard library only; needs the `gh` CLI for GitHub access."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from wr.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
