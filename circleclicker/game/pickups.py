"""Collectable pickups: keys and power-ups."""

import math

from ..util import clamp

KEY, HEART, FREEZE, NOVA, FRENZY = "key", "heart", "freeze", "nova", "frenzy"

PICKUP_INFO = {
    KEY: ("Key", (255, 210, 96), "key", "Spend keys on upgrades."),
    HEART: ("Heart", (255, 96, 128), "heart", "Restores one heart."),
    FREEZE: ("Freeze", (130, 214, 255), "snowflake", "Slows every enemy and projectile."),
    NOVA: ("Nova", (255, 236, 150), "nova", "Deals 2 damage to everything on screen and clears projectiles."),
    FRENZY: ("Frenzy", (255, 120, 220), "frenzy", "Double points, and misses don't break your combo."),
}


class Pickup:
    radius = 24.0

    def __init__(self, world, kind, x, y, life=8.0):
        self.world = world
        self.kind = kind
        margin = 60
        self.x = clamp(x, margin, world.width - margin)
        self.y = clamp(y, margin, world.height - margin)
        self.life = life
        self.age = 0.0
        self.taken = False
        self.vy = -60.0

    def update(self, dt):
        self.age += dt
        self.life -= dt
        self.y += self.vy * dt
        self.vy *= math.exp(-4 * dt)
        return self.life > 0 and not self.taken

    def contains(self, px, py, pad=0.0):
        rr = self.radius + 6 + pad
        dx = self.x - px
        dy = self.y - py
        return dx * dx + dy * dy <= rr * rr

    def draw(self, ctx):
        name, color, icon, _ = PICKUP_INFO[self.kind]
        g = ctx.gfx
        appear = clamp(self.age / 0.25, 0, 1)
        a = 1.0
        if self.life < 2.0 and not ctx.reduced_flash:
            a = 0.35 + 0.65 * (0.5 + 0.5 * math.cos(self.age * 16))
        elif self.life < 2.0:
            a = 0.4 + 0.6 * clamp(self.life / 2.0, 0, 1)
        bob = math.sin(self.age * 3.2) * 4
        cx, cy = self.x, self.y + bob
        r = self.radius * (0.6 + 0.4 * appear)
        g.glow(ctx.surf, (cx, cy), r * 2.4, color, 0.55 * a)
        g.circle(ctx.surf, (cx, cy), r, (22, 26, 44), alpha=int(235 * a))
        g.circle(ctx.surf, (cx, cy), r, color, width=2.5, alpha=int(255 * a))
        g.icon(ctx.surf, icon, (cx, cy), int(r * 1.15), color, alpha=int(255 * a))
        frac = clamp(self.life / 8.0, 0, 1)
        g.arc_ticks(ctx.surf, (cx, cy), r + 7, frac, color, count=16, dot_r=1.7, alpha=int(200 * a))
