#!/usr/bin/env python3
"""Offline CLI for the evaluated Tree authoring Skill."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

from aicard_tree.cli import main

if __name__ == '__main__':
    raise SystemExit(main())
