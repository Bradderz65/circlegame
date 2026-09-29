"""Live enemy previews: a tiny arena with one enemy and a demo cursor.

Used by the codex and the "new enemy" cards so players can *see* what an
enemy does instead of only reading about it.
"""

import math

import pygame

from .. import config as C
from ..game import catalog
from ..game import difficulty as D
from ..game.entities import DrawCtx
from ..game.world import World


class EnemyPreview:
    def __init__(self, gfx, kind, arena=None, demo_cursor=True, wave=12, aspect=1.0):
        self.g = gfx
        self.kind = kind
        cls = catalog.CLASS_BY_KIND[kind]
        base = getattr(cls, "base_radius", 30)
        if kind == "snake":
            size = 300
        elif kind == "orbiter":
            size = 260
        elif kind == "overseer":
            size = 380
        else:
            size = max(200, int(base * 5))
        self.size = arena or size
        # a wide preview box gets a wide arena, so nothing is squashed
        self.w = int(self.size * max(1.0, aspect))
        self.h = int(self.size / min(1.0, aspect))
        self.demo_cursor = demo_cursor
        self.world = World(D.MEDIUM, D.SANDBOX, seed=sum(map(ord, kind)), sandbox_wave=wave)
        self.world.width = self.w
        self.world.height = self.h
        self.surface = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        self._scaled = None
        self.t = 0.0
        self.respawn = 0.0
        self._spawn()

    def _spawn(self):
        w = self.world
        w.enemies.clear()
        w.flocks.clear()
        w.projectiles.clear()
        w.mines.clear()
        created = catalog.create(w, self.kind, self.w / 2, self.h / 2)
        for e in created:
            e.top_margin = 0.0
            e.fuse_total = 0.0
            e.fuse_left = 0.0
            w.add_enemy(e)
        for f in w.flocks:
            f.fuse_total = f.fuse_left = 1e9

    def _cursor(self):
        if not self.demo_cursor:
            return -5000.0, -5000.0
        t = self.t * 0.6
        return self.w / 2 + math.cos(t) * self.w * 0.38, self.h / 2 + math.sin(t * 1.3) * self.h * 0.34

    def update(self, dt):
        dt = min(dt, 1 / 20)
        self.t += dt
        w = self.world
        cx, cy = self._cursor()
        w.mx, w.my = cx, cy
        w.update(dt)
        w.drain_events()
        w.blind = 0.0
        if w.grabbed_by is not None and w.t % 3 < dt:
            w.release_grab()
        alive = [e for e in w.enemies if e.active]
        if not alive:
            self.respawn += dt
            if self.respawn > 0.8:
                self.respawn = 0.0
                self._spawn()

    def draw(self, target, rect, alpha=1.0, background=True):
        rect = pygame.Rect(rect)
        g = self.g
        if background:
            g.panel(target, rect, radius=14, fill=(12, 15, 30), border=C.BORDER, alpha=int(255 * alpha))
        surf = self.surface
        surf.fill((0, 0, 0, 0))
        ctx = DrawCtx(surf, g, self.t, False, self.world)
        w = self.world
        for m in w.mines:
            m.draw(ctx)
        for e in sorted(w.enemies, key=lambda e: -e.r):
            e.draw(ctx)
        for p in w.projectiles:
            p.draw(ctx)
        if self.demo_cursor:
            g.icon(surf, "reticle_cross", (w.rx, w.ry), 30, (235, 240, 255), alpha=200)
        inner = rect.inflate(-6, -6)
        # uniform scale, centred - never stretched
        k = min(inner.w / self.w, inner.h / self.h)
        size = (max(1, int(self.w * k)), max(1, int(self.h * k)))
        if size != (self.w, self.h):
            if self._scaled is None or self._scaled.get_size() != size:
                self._scaled = pygame.Surface(size, pygame.SRCALPHA)
            img = pygame.transform.smoothscale(surf, size, self._scaled)
        else:
            img = surf
        img.set_alpha(int(255 * alpha))
        target.blit(img, img.get_rect(center=inner.center))


def snapshot(gfx, kind, size=96, warmup=0.6, max_scale=1.0):
    """A still, centred image of an enemy (for grids of thumbnails).

    The drawing is cropped to its visible pixels and scaled to fit. Small
    enemies are not blown up past their real size, so the grid still shows
    which enemies are big and which are small."""
    prev = EnemyPreview(gfx, kind, demo_cursor=False)
    steps = int(warmup / (1 / 60))
    for _ in range(steps):
        prev.update(1 / 60)
    w = prev.world
    w.photo = True
    for e in w.enemies:            # hold still in the middle for the photo
        e.vx = e.vy = 0.0
    full = pygame.Surface((prev.w, prev.h), pygame.SRCALPHA)
    prev.draw(full, (-3, -3, prev.w + 6, prev.h + 6), background=False)
    bounds = full.get_bounding_rect(min_alpha=8)
    img = pygame.Surface((size, size), pygame.SRCALPHA)
    if bounds.w == 0 or bounds.h == 0:
        return img
    crop = full.subsurface(bounds)
    fit = size * 0.84 / max(bounds.w, bounds.h)
    k = min(fit, max_scale * size / 84)
    scaled = pygame.transform.smoothscale(crop, (max(1, int(bounds.w * k)), max(1, int(bounds.h * k))))
    img.blit(scaled, scaled.get_rect(center=(size // 2, size // 2)))
    return img
