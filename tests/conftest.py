"""Shared test setup: headless SDL, an isolated data folder, and world helpers."""

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import pygame  # noqa: E402
import pytest  # noqa: E402

from circleclicker import config as C  # noqa: E402
from circleclicker.game import difficulty as D  # noqa: E402
from circleclicker.game.entities import ALIVE  # noqa: E402
from circleclicker.game.world import World  # noqa: E402

DT = 1 / 60


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Every test gets its own empty save folder - real saves are never touched."""
    monkeypatch.setattr(C, "DATA_DIR", tmp_path)
    return tmp_path


@pytest.fixture(scope="session")
def display():
    pygame.init()
    screen = pygame.display.set_mode((C.WIDTH, C.HEIGHT))
    yield screen


@pytest.fixture(scope="session")
def gfx(display):
    from circleclicker.gfx import Gfx
    return Gfx()


def quiet_world(difficulty="medium", seed=3, wave=12, **kw):
    """A world with rules running but no director - tests place enemies themselves."""
    w = World(D.get(difficulty), D.ENDLESS, seed=seed, **kw)
    w.wave = wave
    w.director.phase = "active"
    w.director.update = lambda dt: None
    return w


def spawn(w, kind, x=800.0, y=450.0, ready=True):
    """Spawn one enemy (or a flock) at a spot, optionally skipping the spawn-in animation."""
    created = w.spawn_kind(kind, x, y)
    if ready:
        for e in created:
            e.state = ALIVE
            e.age = max(e.age, 0.5)
    return created


def aim(w, x, y):
    """Put the reticle exactly at (x, y)."""
    w.set_mouse(x, y)
    w.mouse_warped(x, y)
    w.rx, w.ry = float(x), float(y)


def step(w, seconds, dt=DT):
    for _ in range(int(round(seconds / dt))):
        w.update(dt)


def freeze_enemies(w):
    """Stop enemy movement so hit-tests are deterministic."""
    for e in w.enemies:
        e.speed = 0.0
        e.vx = e.vy = 0.0
        e.avoid = 0.0


def events(w):
    return [name for name, _ in w.drain_events()]
