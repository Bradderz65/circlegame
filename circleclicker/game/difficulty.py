"""Difficulty presets and game modes."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Difficulty:
    key: str
    name: str
    blurb: str
    hearts: int          # starting (and maximum) hearts before upgrades
    speed: float         # enemy movement speed multiplier
    fuse: float          # how long enemies take to escape
    budget: float        # threat budget per wave
    hp: float            # enemy health multiplier
    hazard: float        # spinners / pipes frequency
    unlock_shift: int    # enemies unlock this many waves earlier (negative) or later
    score: float         # score multiplier - harder difficulties pay more
    spawn_gap: float     # delay between spawn groups
    projectile: float    # projectile speed multiplier
    status: float        # duration multiplier for blind / jail / grab effects
    avoid: float         # how strongly enemies dodge the cursor
    pipe_start: int      # first wave pipes can sweep across
    spinner_start: int   # first wave spinners can appear
    color: tuple


EASY = Difficulty(
    key="easy", name="Easy", blurb="Relaxed pace, generous timers.",
    hearts=5, speed=0.80, fuse=1.40, budget=0.80, hp=0.80, hazard=0.55, unlock_shift=2,
    score=0.75, spawn_gap=1.20, projectile=0.85, status=0.75, avoid=0.7,
    pipe_start=8, spinner_start=6, color=(96, 228, 162),
)
MEDIUM = Difficulty(
    key="medium", name="Medium", blurb="The intended challenge.",
    hearts=4, speed=1.00, fuse=1.00, budget=1.00, hp=1.00, hazard=1.00, unlock_shift=0,
    score=1.00, spawn_gap=1.00, projectile=1.00, status=1.00, avoid=1.0,
    pipe_start=6, spinner_start=4, color=(88, 206, 255),
)
HARD = Difficulty(
    key="hard", name="Hard", blurb="Faster, tougher, less forgiving.",
    hearts=3, speed=1.12, fuse=0.9, budget=1.15, hp=1.25, hazard=1.3, unlock_shift=-1,
    score=1.35, spawn_gap=0.92, projectile=1.2, status=1.2, avoid=1.2,
    pipe_start=4, spinner_start=3, color=(255, 170, 72),
)
NIGHTMARE = Difficulty(
    key="nightmare", name="Nightmare", blurb="For the truly precise.",
    hearts=3, speed=1.25, fuse=0.8, budget=1.35, hp=1.45, hazard=1.6, unlock_shift=-2,
    score=1.80, spawn_gap=0.85, projectile=1.4, status=1.4, avoid=1.4,
    pipe_start=3, spinner_start=2, color=(255, 88, 118),
)

DIFFICULTIES = (EASY, MEDIUM, HARD, NIGHTMARE)
BY_KEY = {d.key: d for d in DIFFICULTIES}


def get(key: str) -> Difficulty:
    return BY_KEY.get((key or "").lower(), MEDIUM)


# Game modes
ENDLESS = "endless"
TIMED = "timed"
DAILY = "daily"
SANDBOX = "sandbox"

MODE_NAMES = {ENDLESS: "Endless", TIMED: "Timed", DAILY: "Daily", SANDBOX: "Sandbox"}
TIME_LIMITS = (30, 60, 90, 120, 180, 240, 300)
