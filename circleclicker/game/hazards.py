"""Projectiles (shards, cages), mines and arena hazards (spinners, sweepers)."""

import math

import pygame

from ..gfx import _prepare
from ..util import TAU, clamp, lerp_color

HAZARD_RED = (255, 84, 116)
HAZARD_DARK = (120, 26, 52)


class Shard:
    """Fired by shooters. Touching one blinds the reticle for a moment."""

    color = (255, 176, 72)

    def __init__(self, world, x, y, angle, speed):
        self.world = world
        self.x = x
        self.y = y
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed
        self.size = 10.0
        self.life = 5.0
        self.bounces = 2
        self.spent = False

    def update(self, dt):
        self.life -= dt
        if self.spent:
            self.life = min(self.life, 0.15)
        self.x += self.vx * dt
        self.y += self.vy * dt
        w = self.world
        if self.x < 0 or self.x > w.width:
            self.vx = -self.vx
            self.x = clamp(self.x, 0, w.width)
            self.bounces -= 1
        if self.y < 0 or self.y > w.height:
            self.vy = -self.vy
            self.y = clamp(self.y, 0, w.height)
            self.bounces -= 1
        if self.bounces < 0:
            self.life = min(self.life, 0.3)
        return self.life > 0

    def touches(self, rx, ry):
        if self.spent or self.life < 0.2:
            return False
        dx = self.x - rx
        dy = self.y - ry
        rr = self.size + 5
        return dx * dx + dy * dy < rr * rr

    def draw(self, ctx):
        a = clamp(self.life / 0.3, 0, 1)
        ctx.gfx.glow(ctx.surf, (self.x, self.y), 22, self.color, 0.45 * a)
        ctx.gfx.triangle(ctx.surf, (self.x, self.y), self.size, math.atan2(self.vy, self.vx), self.color,
                         alpha=int(255 * a))


class Cage:
    """Fired by jailers. On contact it becomes a jail box that traps the reticle."""

    color = (196, 128, 255)

    def __init__(self, world, x, y, angle, speed):
        self.world = world
        self.x = x
        self.y = y
        self.vx = math.cos(angle) * speed
        self.vy = math.sin(angle) * speed
        self.size = 16.0
        self.life = 6.0
        self.bounces = 3
        self.jailed = False
        self.jail_size = 0.0
        self.jail_target = 0.0
        self.jail_time = 0.0
        self.fade = 0.0

    def update(self, dt):
        if self.jailed:
            self.jail_size += (self.jail_target - self.jail_size) * (1 - math.exp(-14 * dt))
            self.jail_time -= dt
            if self.jail_time <= 0:
                self.fade += dt
                return self.fade < 0.4
            return True
        self.life -= dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.size = min(46.0, self.size + 36.0 * dt)
        half = self.size / 2
        w = self.world
        if self.x < half or self.x > w.width - half:
            self.vx = -self.vx
            self.x = clamp(self.x, half, w.width - half)
            self.bounces -= 1
        if self.y < half or self.y > w.height - half:
            self.vy = -self.vy
            self.y = clamp(self.y, half, w.height - half)
            self.bounces -= 1
        if self.bounces < 0:
            self.life = min(self.life, 0.25)
        return self.life > 0

    def touches(self, rx, ry):
        if self.jailed or self.life < 0.2:
            return False
        half = self.size / 2 + 4
        return abs(self.x - rx) < half and abs(self.y - ry) < half

    def lock(self, rx, ry, size, duration):
        self.jailed = True
        self.x, self.y = rx, ry
        self.jail_size = self.size
        self.jail_target = size
        self.jail_time = duration
        self.jail_total = max(0.01, duration)
        w = self.world
        half = size / 2
        self.x = clamp(self.x, half, w.width - half)
        self.y = clamp(self.y, half, w.height - half)

    @property
    def holding(self):
        return self.jailed and self.jail_time > 0

    def bounds(self):
        half = max(12.0, self.jail_size / 2 - 6)
        return self.x - half, self.y - half, self.x + half, self.y + half

    def draw(self, ctx):
        surf = ctx.surf
        if not self.jailed:
            a = int(255 * clamp(self.life / 0.25, 0, 1))
            _draw_bars(surf, self.x, self.y, self.size, self.color, 3, 2, a)
            return
        a = 1.0 - clamp(self.fade / 0.4, 0, 1)
        s = self.jail_size
        ctx.gfx.panel(surf, (int(self.x - s / 2), int(self.y - s / 2), int(s), int(s)), radius=10,
                      fill=self.color, border=self.color, border_width=3, fill_alpha=38,
                      border_alpha=230, alpha=int(255 * a))
        _draw_bars(surf, self.x, self.y, s, self.color, 7, 3, int(255 * a), skip_edges=True)
        if self.jail_time > 0:
            frac = clamp(self.jail_time / self.jail_total, 0, 1)
            w = s * frac
            pygame.draw.rect(surf, self.color, (int(self.x - w / 2), int(self.y + s / 2 + 8), int(w), 4),
                             border_radius=2)


def _draw_bars(surf, cx, cy, size, color, count, width, alpha, skip_edges=False):
    if alpha <= 0:
        return
    half = size / 2
    col = (*color[:3], max(0, min(255, alpha)))
    tmp_needed = alpha < 255
    target = surf
    ox = oy = 0
    if tmp_needed:
        target = pygame.Surface((int(size) + 4, int(size) + 4), pygame.SRCALPHA)
        ox = cx - half - 2
        oy = cy - half - 2
    for i in range(count):
        if skip_edges and (i == 0 or i == count - 1):
            continue
        t = i / (count - 1)
        x = cx - half + t * size - ox
        y = cy - half + t * size - oy
        pygame.draw.line(target, col, (x, cy - half - oy), (x, cy + half - oy), width)
        pygame.draw.line(target, col, (cx - half - ox, y), (cx + half - ox, y), width)
    if tmp_needed:
        surf.blit(target, (int(ox), int(oy)))


class Mine:
    """Dropped by bombers. Armed mines hurt the reticle; click one to defuse it."""

    color = (255, 96, 84)

    def __init__(self, world, x, y, owner=None):
        self.world = world
        self.x = x
        self.y = y
        self.owner = owner
        self.r = 15.0
        self.age = 0.0
        self.arm_time = 0.7
        self.life = 9.0
        self.done = False
        self.defused = False

    @property
    def armed(self):
        return self.age >= self.arm_time and not self.done

    def update(self, dt):
        self.age += dt
        if self.done:
            self.life = min(self.life, 0.25)
        self.life -= dt
        return self.life > 0

    def touches(self, rx, ry):
        if not self.armed:
            return False
        dx = self.x - rx
        dy = self.y - ry
        rr = self.r + 4
        return dx * dx + dy * dy < rr * rr

    def contains(self, px, py, pad=0.0):
        if self.done:
            return False
        rr = self.r + 8 + pad
        dx = self.x - px
        dy = self.y - py
        return dx * dx + dy * dy <= rr * rr

    def draw(self, ctx):
        g = ctx.gfx
        fade = clamp(self.life / 0.25, 0, 1) if (self.done or self.life < 0.25) else 1.0
        a = int(255 * fade)
        rot = self.age * 1.5
        g.polygon(ctx.surf, (self.x, self.y), 8, self.r + 5, rot, (70, 30, 38), alpha=a, star=0.72)
        g.circle(ctx.surf, (self.x, self.y), self.r, (58, 26, 34), alpha=a)
        g.circle(ctx.surf, (self.x, self.y), self.r, self.color, width=2, alpha=a)
        if self.armed:
            blink = 0.5 + 0.5 * math.sin(self.age * 10)
            g.glow(ctx.surf, (self.x, self.y), 26, self.color, 0.5 * blink * fade)
            g.circle(ctx.surf, (self.x, self.y), 5, lerp_color(self.color, (255, 255, 255), blink * 0.5), alpha=a)
        else:
            p = clamp(self.age / self.arm_time, 0, 1)
            g.arc_ticks(ctx.surf, (self.x, self.y), self.r + 7, p, self.color, count=12, dot_r=1.8, alpha=a)


class Spinner:
    """A spinning blade that roams the arena. Touching it costs a heart."""

    color = HAZARD_RED
    cause = "spinner"

    def __init__(self, world, x, y):
        self.world = world
        rng = world.rng
        self.x = x
        self.y = y
        size = rng.uniform(0.85, 1.3)
        self.blade = 42.0 * size
        speed = rng.uniform(110, 165) * (0.9 + 0.2 * world.diff.hazard)
        a = rng.uniform(0, TAU)
        self.vx = math.cos(a) * speed
        self.vy = math.sin(a) * speed
        self.rot = rng.uniform(0, TAU)
        self.spin = rng.choice((-1, 1)) * rng.uniform(4.0, 6.0)
        self.age = 0.0
        self.materialize = 1.1
        self.retiring = False
        self.fade = 0.0

    @property
    def dangerous(self):
        return self.age >= self.materialize and not self.retiring

    def retire(self):
        self.retiring = True

    def update(self, dt):
        self.age += dt
        self.rot += self.spin * dt
        if self.retiring:
            self.fade += dt
            return self.fade < 0.5
        w = self.world
        self.x += self.vx * dt
        self.y += self.vy * dt
        b = self.blade
        if self.x < b or self.x > w.width - b:
            self.vx = -self.vx
            self.x = clamp(self.x, b, w.width - b)
        if self.y < b or self.y > w.height - b:
            self.vy = -self.vy
            self.y = clamp(self.y, b, w.height - b)
        return True

    def touches(self, rx, ry):
        if not self.dangerous:
            return False
        dx = self.x - rx
        dy = self.y - ry
        rr = self.blade * 0.88
        return dx * dx + dy * dy < rr * rr

    def draw(self, ctx):
        g = ctx.gfx
        if self.retiring:
            a = 1.0 - clamp(self.fade / 0.5, 0, 1)
        elif self.age < self.materialize:
            p = self.age / self.materialize
            a = 0.25 + 0.35 * p
            g.circle(ctx.surf, (self.x, self.y), self.blade * (1.25 - 0.25 * p), self.color, width=2,
                     alpha=int(160 * p))
        else:
            a = 1.0
        g.glow(ctx.surf, (self.x, self.y), self.blade * 1.5, self.color, 0.3 * a)
        g.polygon(ctx.surf, (self.x, self.y), 3, self.blade, self.rot, self.color, alpha=int(255 * a), star=0.28)
        g.polygon(ctx.surf, (self.x, self.y), 3, self.blade * 0.62, self.rot, (255, 190, 200),
                  alpha=int(120 * a), star=0.3)
        g.circle(ctx.surf, (self.x, self.y), self.blade * 0.2, (255, 235, 240), alpha=int(255 * a))


_SWEEPER_TEXTURES = {}
_EDGE_BARS = {}


def _edge_bar(height):
    bar = _EDGE_BARS.get(height)
    if bar is None:
        bar = pygame.Surface((10, height))
        bar.fill(HAZARD_RED)
        _EDGE_BARS[height] = bar
    return bar


def _sweeper_texture(width, height):
    key = (int(width), int(height))
    tex = _SWEEPER_TEXTURES.get(key)
    if tex is None:
        w, h = key
        tex = pygame.Surface((w, h), pygame.SRCALPHA)
        tex.fill((*HAZARD_DARK, 235))
        stripe = pygame.Surface((w, h), pygame.SRCALPHA)
        for y in range(-w, h + w, 26):
            pygame.draw.polygon(stripe, (*HAZARD_RED, 70), [(0, y), (w, y - w * 0.6), (w, y - w * 0.6 + 11), (0, y + 11)])
        tex.blit(stripe, (0, 0))
        pygame.draw.rect(tex, (*HAZARD_RED, 255), (0, 0, 3, h))
        pygame.draw.rect(tex, (*HAZARD_RED, 255), (w - 3, 0, 3, h))
        tex = _prepare(tex)
        _SWEEPER_TEXTURES[key] = tex
        if len(_SWEEPER_TEXTURES) > 24:
            _SWEEPER_TEXTURES.pop(next(iter(_SWEEPER_TEXTURES)))
    return tex


class Sweeper:
    """A wall with a moving gap that sweeps across the arena (the old 'pipes')."""

    cause = "sweeper"

    def __init__(self, world, warn_time=1.3):
        self.world = world
        rng = world.rng
        d = world.diff
        # a thin, quick wall: it splits the arena for a few seconds at most
        self.width = rng.uniform(40, 58)
        base_gap = {"easy": 270, "medium": 240, "hard": 215, "nightmare": 195}.get(d.key, 240)
        self.gap = rng.uniform(0.92, 1.12) * base_gap
        self.direction = 1 if rng.random() < 0.5 else -1
        self.speed = rng.uniform(300, 380) * (0.9 + 0.1 * d.hazard)
        self.gap_speed = rng.uniform(40, 110) * (0.8 + 0.2 * d.hazard) * (1 if rng.random() < 0.5 else -1)
        self.gap_y = rng.uniform(self.gap / 2 + 40, world.height - self.gap / 2 - 40)
        self.x = -self.width if self.direction > 0 else world.width
        self.warn = warn_time
        self.warn_total = max(0.01, warn_time)

    @property
    def warning(self):
        return self.warn > 0

    def update(self, dt):
        w = self.world
        if self.warn > 0:
            self.warn -= dt
            return True
        self.x += self.speed * self.direction * dt
        self.gap_y += self.gap_speed * dt
        lo = self.gap / 2 + 20
        hi = w.height - self.gap / 2 - 20
        if self.gap_y < lo:
            self.gap_y = lo
            self.gap_speed = abs(self.gap_speed)
        elif self.gap_y > hi:
            self.gap_y = hi
            self.gap_speed = -abs(self.gap_speed)
        if self.direction > 0:
            return self.x < w.width + 10
        return self.x > -self.width - 10

    def touches(self, rx, ry):
        if self.warn > 0:
            return False
        if not (self.x - 3 <= rx <= self.x + self.width + 3):
            return False
        top = self.gap_y - self.gap / 2
        bottom = self.gap_y + self.gap / 2
        return not (top + 3 < ry < bottom - 3)

    def draw(self, ctx):
        surf = ctx.surf
        w = self.world
        top = int(self.gap_y - self.gap / 2)
        bottom = int(self.gap_y + self.gap / 2)
        if self.warn > 0:
            # edge telegraph showing where the wall will enter and where the gap is
            p = 1 - self.warn / self.warn_total
            pulse = 0.5 + 0.5 * math.sin(p * 22)
            edge_x = 0 if self.direction > 0 else w.width - 10
            a = int(90 + 120 * pulse)
            bar = _edge_bar(w.height)
            bar.set_alpha(a)
            if top > 0:
                surf.blit(bar, (edge_x, 0), area=pygame.Rect(0, 0, 10, top))
            if bottom < w.height:
                surf.blit(bar, (edge_x, bottom), area=pygame.Rect(0, 0, 10, w.height - bottom))
            arrow_x = 26 if self.direction > 0 else w.width - 26
            ctx.gfx.icon(surf, "arrow_right" if self.direction > 0 else "arrow_left", (arrow_x, self.gap_y), 26,
                         HAZARD_RED, alpha=a)
            return
        x = int(self.x)
        wd = int(self.width)
        tex = _sweeper_texture(wd, w.height)
        if top > 0:
            surf.blit(tex, (x, 0), area=pygame.Rect(0, w.height - top, wd, top))
            pygame.draw.rect(surf, HAZARD_RED, (x, top - 4, wd, 4))
        if bottom < w.height:
            h = w.height - bottom
            surf.blit(tex, (x, bottom), area=pygame.Rect(0, 0, wd, h))
            pygame.draw.rect(surf, HAZARD_RED, (x, bottom, wd, 4))
