#!/usr/bin/env python3
"""Circle Clicker - launch the game.

    python main.py

Requires Python 3.8+, pygame 2.1+ and numpy (see requirements.txt).
"""

import sys

if sys.version_info < (3, 8):
    sys.exit("Circle Clicker needs Python 3.8 or newer.")

try:
    import numpy  # noqa: F401
    import pygame  # noqa: F401
except ImportError as exc:
    sys.exit(f"Missing dependency: {exc.name}. Install everything with:  pip install -r requirements.txt")

from circleclicker.app import main

if __name__ == "__main__":
    sys.exit(main())
