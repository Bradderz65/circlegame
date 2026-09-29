"""Small maths and file helpers shared across the game."""

import json
import math
import os
import tempfile
from pathlib import Path

TAU = math.tau


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def inv_lerp(a, b, v):
    if b == a:
        return 0.0
    return clamp((v - a) / (b - a), 0.0, 1.0)


def approach(current, target, rate, dt):
    """Frame-rate independent exponential smoothing towards ``target``."""
    return target + (current - target) * math.exp(-rate * dt)


def lerp_color(c1, c2, t):
    t = clamp(t, 0.0, 1.0)
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def scale_color(c, f):
    return (min(255, int(c[0] * f)), min(255, int(c[1] * f)), min(255, int(c[2] * f)))


def ease_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 1 - (1 - t) ** 3


def ease_out_back(t, s=1.70158):
    t = clamp(t, 0.0, 1.0) - 1
    return t * t * ((s + 1) * t + s) + 1


def ease_in_out(t):
    t = clamp(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def dist_sq(ax, ay, bx, by):
    dx = ax - bx
    dy = ay - by
    return dx * dx + dy * dy


def dist(ax, ay, bx, by):
    return math.hypot(ax - bx, ay - by)


def point_segment_dist(px, py, x1, y1, x2, y2):
    dx = x2 - x1
    dy = y2 - y1
    length_sq = dx * dx + dy * dy
    if length_sq < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = clamp(((px - x1) * dx + (py - y1) * dy) / length_sq, 0.0, 1.0)
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def angle_diff(a, b):
    """Smallest signed difference between two angles (radians)."""
    return (b - a + math.pi) % TAU - math.pi


def format_int(n):
    return f"{int(n):,}"


def format_time(seconds):
    seconds = max(0, int(math.ceil(seconds)))
    return f"{seconds // 60}:{seconds % 60:02d}"


# --------------------------------------------------------------------------
# JSON persistence
# --------------------------------------------------------------------------
def load_json(path, default):
    path = Path(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (OSError, ValueError) as exc:
        print(f"[save] could not read {path.name}: {exc}")
        return default


def save_json_atomic(path, data):
    """Write JSON via a temp file + rename so a crash never leaves a half file."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=str(path.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
        return True
    except OSError as exc:
        print(f"[save] could not write {path.name}: {exc}")
        try:
            os.unlink(tmp)
        except Exception:
            pass
        return False
