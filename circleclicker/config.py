"""Global constants: paths, logical resolution and the colour palette."""

import os
from pathlib import Path

# The whole game is simulated and drawn on a fixed logical canvas. SDL scales it
# to the window/monitor on the GPU, so every player gets the same arena size and
# the CPU cost of a frame does not depend on the monitor resolution.
WIDTH = 1600
HEIGHT = 900
TITLE = "Circle Clicker"

GAME_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = GAME_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"

# Save files live next to the game (same place as the original version) so
# existing accounts and scores carry over. Tests point this somewhere else.
DATA_DIR = Path(os.environ.get("CIRCLECLICKER_DATA_DIR", GAME_DIR))


def data_path(name: str) -> Path:
    return DATA_DIR / name


USERS_FILE = "users.json"
SCORES_FILE = "high_scores.json"
SETTINGS_FILE = "settings.json"
LEGACY_ACCESSIBILITY_FILE = "accessibility_settings.json"

MUSIC_MENU = "Neon Stillness.mp3"
MUSIC_GAME = ("Echoes in the Void.mp3", "Neon Currents.mp3")

ADMIN_CODE = "1379"

# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------
BG_TOP = (9, 12, 26)
BG_BOTTOM = (20, 12, 40)

SURFACE = (19, 24, 44)
SURFACE_2 = (27, 34, 60)
SURFACE_3 = (37, 46, 78)
BORDER = (46, 57, 94)
BORDER_BRIGHT = (78, 94, 146)

TEXT = (234, 239, 255)
TEXT_DIM = (156, 167, 201)
TEXT_FAINT = (98, 110, 146)

ACCENT = (88, 206, 255)
ACCENT_DEEP = (40, 120, 200)
GOLD = (255, 210, 96)
DANGER = (255, 88, 118)
SUCCESS = (96, 228, 162)
WARNING = (255, 170, 72)

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
