#!/usr/bin/env python3
"""Launcher used by the skill: runs the bundled package without pip install."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from figma_reader.cli import main  # noqa: E402

main()
