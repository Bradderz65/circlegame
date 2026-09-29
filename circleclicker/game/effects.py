"""Lightweight visual effects: particles, rings, floating text, shake and flashes.

Effects are plain data updated by the world and drawn by the renderer. Counts
are capped so a chaotic moment can never tank the frame rate.
"""

import math

from ..util import lerp_color

MAX_PARTICLES = 420
MAX_RINGS = 48
MAX_TEXTS = 40


class Effects:
    def __init__(self, rng):
        self.rng = rng
        # particle: [x, y, vx, vy, life, max_life, size, color, drag]
        self.particles = []
        # ring: [x, y, r0, r1, life, max_life, color, width]
        self.rings = []
        # text: [x, y, text, color, life, max_life, size, vy]
        self.texts = []
        self.shake = 0.0
        self.flash_alpha = 0.0
        self.flash_color = (255, 80, 110)
        self.vignette = 0.0          # red edge pulse (used when flashes are reduced)
        self.vignette_color = (255, 60, 90)

    def clear(self):
        self.particles.clear()
        self.rings.clear()
        self.texts.clear()
        self.shake = 0.0
        self.flash_alpha = 0.0
        self.vignette = 0.0

    # ------------------------------------------------------------------
    def burst(self, x, y, color, count=16, speed=260.0, size=4.0, life=0.55, spread=math.tau,
              angle=0.0, drag=3.2):
        rng = self.rng
        room = MAX_PARTICLES - len(self.particles)
        count = min(count, room)
        for _ in range(count):
            a = angle + (rng.random() - 0.5) * spread
            s = speed * (0.35 + rng.random() * 0.75)
            lf = life * (0.6 + rng.random() * 0.6)
            c = lerp_color(color, (255, 255, 255), int(rng.random() * 4) * 0.1)
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s, lf, lf,
                                   size * (0.6 + rng.random() * 0.7), c, drag])

    def sparks(self, x, y, color, count=6):
        self.burst(x, y, color, count=count, speed=320, size=2.6, life=0.28, drag=6)

    def ring(self, x, y, r0, r1, color, life=0.4, width=3.0):
        if len(self.rings) >= MAX_RINGS:
            self.rings.pop(0)
        self.rings.append([x, y, r0, r1, life, life, color, width])

    def text(self, x, y, text, color, size=26, life=0.9, vy=-70.0):
        if len(self.texts) >= MAX_TEXTS:
            self.texts.pop(0)
        self.texts.append([x, y, text, color, life, life, size, vy])

    def add_shake(self, amount):
        self.shake = min(18.0, self.shake + amount)

    def flash(self, color, alpha=90):
        self.flash_color = color
        self.flash_alpha = max(self.flash_alpha, alpha)

    def pulse_vignette(self, amount=1.0, color=(255, 60, 90)):
        self.vignette = max(self.vignette, amount)
        self.vignette_color = color

    # ------------------------------------------------------------------
    def update(self, dt):
        if self.particles:
            alive = []
            for p in self.particles:
                p[4] -= dt
                if p[4] > 0:
                    k = math.exp(-p[8] * dt)
                    p[2] *= k
                    p[3] *= k
                    p[0] += p[2] * dt
                    p[1] += p[3] * dt
                    alive.append(p)
            self.particles = alive
        if self.rings:
            self.rings = [r for r in self.rings if _dec(r, 4, dt)]
        if self.texts:
            kept = []
            for t in self.texts:
                t[4] -= dt
                if t[4] > 0:
                    t[1] += t[7] * dt
                    t[7] *= math.exp(-2.5 * dt)
                    kept.append(t)
            self.texts = kept
        self.shake = max(0.0, self.shake - dt * 40.0)
        self.flash_alpha = max(0.0, self.flash_alpha - dt * 420.0)
        self.vignette = max(0.0, self.vignette - dt * 1.8)


def _dec(item, idx, dt):
    item[idx] -= dt
    return item[idx] > 0
