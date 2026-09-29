"""The arena background: a pre-rendered gradient with soft nebula and drifting stars."""

import math
import random

import numpy as np
import pygame

from .. import config
from ..gfx import _prepare


def _render_base(width, height, seed=7):
    """Gradient + soft colour blobs + vignette, rendered once with numpy."""
    xs = np.linspace(0, 1, width, dtype=np.float32)[:, None]
    ys = np.linspace(0, 1, height, dtype=np.float32)[None, :]
    top = np.array(config.BG_TOP, dtype=np.float32)
    bottom = np.array(config.BG_BOTTOM, dtype=np.float32)
    t = np.clip(ys * 0.85 + xs * 0.15, 0, 1)
    img = top[None, None, :] * (1 - t[..., None]) + bottom[None, None, :] * t[..., None]
    img = np.broadcast_to(img, (width, height, 3)).copy()
    rng = random.Random(seed)
    blobs = [((0.18, 0.28), 0.38, (34, 70, 140), 0.55), ((0.82, 0.72), 0.42, (90, 40, 130), 0.5),
             ((0.62, 0.12), 0.28, (20, 90, 120), 0.35), ((0.3, 0.85), 0.3, (70, 30, 90), 0.35)]
    aspect = width / height
    for (cx, cy), rad, col, strength in blobs:
        cx += rng.uniform(-0.04, 0.04)
        cy += rng.uniform(-0.04, 0.04)
        d2 = ((xs - cx) * aspect) ** 2 + (ys - cy) ** 2
        fall = np.exp(-d2 / (2 * (rad * 0.55) ** 2)) * strength
        img += fall[..., None] * (np.array(col, dtype=np.float32)[None, None, :] * 0.45)
    # vignette
    d = np.sqrt(((xs - 0.5) * 1.1) ** 2 + ((ys - 0.5) * 1.2) ** 2)
    vig = np.clip(1.0 - (d - 0.35) * 0.9, 0.55, 1.0)
    img *= vig[..., None]
    img = np.clip(img, 0, 255).astype(np.uint8)
    surf = pygame.Surface((width, height))
    pygame.surfarray.blit_array(surf, img)
    return surf


class Background:
    def __init__(self, width=config.WIDTH, height=config.HEIGHT, seed=7, star_count=110):
        self.width = width
        self.height = height
        self.base = _prepare(_render_base(width, height, seed), alpha=False)
        rng = random.Random(seed + 1)
        self.stars = []
        for _ in range(star_count):
            depth = rng.random()
            self.stars.append([
                rng.uniform(0, width), rng.uniform(0, height), depth,
                rng.uniform(0, math.tau), 0.6 + 1.4 * depth,
            ])
        self.drift_x = 6.0
        self.drift_y = 2.5

    def update(self, dt, dynamic=True):
        if not dynamic:
            return
        w, h = self.width, self.height
        for s in self.stars:
            speed = 0.3 + s[2] * 1.2
            s[0] = (s[0] - self.drift_x * speed * dt) % w
            s[1] = (s[1] - self.drift_y * speed * dt) % h

    def draw(self, surf, t, dynamic=True, dim=1.0):
        surf.blit(self.base, (0, 0))
        fill = surf.fill
        for x, y, depth, phase, size in self.stars:
            tw = 0.65 + 0.35 * math.sin(t * (0.8 + depth) + phase) if dynamic else 0.8
            v = int((70 + 150 * depth) * tw * dim)
            c = (v, min(255, v + 12), min(255, v + 30))
            sz = 2 if size > 1.4 else 1
            fill(c, (int(x), int(y), sz, sz))
