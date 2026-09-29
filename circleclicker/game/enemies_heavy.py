"""Heavy enemies: several clicks each, and they change how you prioritise."""

import math

import pygame

from ..util import TAU, clamp, lerp_color
from .entities import ALIVE, BLOCKED, HIT, Enemy

COS30 = math.cos(math.pi / 6)


class Tank(Enemy):
    kind = "tank"
    name = "Tank"
    color = (142, 152, 180)
    description = "Armoured and slow. Takes several clicks. Later waves bring glowing and hyper variants."
    tip = "Hyper tanks are small and quick - but worth triple."
    base_radius = 42.0
    base_hp = 3
    base_speed = 100.0
    base_points = 50
    base_fuse = 14.0
    cost = 3.0
    avoid = 0.45
    knockback = 0.35
    hit_sound = "heavy"

    def __init__(self, world, x, y, variant=None):
        super().__init__(world, x, y)
        rng = world.rng
        wave = world.wave
        if variant is None:
            if (wave >= 14 or world.sandbox) and rng.random() < 0.2:
                variant = "hyper"
            elif (wave >= 12 or world.sandbox) and rng.random() < 0.3:
                variant = "glow"
            else:
                variant = "normal"
        self.variant = variant
        if variant == "hyper":
            self.r = 30.0
            self.max_hp = self.hp = world.scale_hp(rng.randint(5, 8))
            self.speed = 190.0 * world.speed_mult()
            self.value = 150
            self.color = (150, 152, 255)
            self.knockback = 0.6
        elif variant == "glow":
            self.max_hp = self.hp = world.scale_hp(rng.randint(5, 7))
            self.value = 100
            self.color = (112, 124, 255)
        if variant != "normal":
            self.fuse_total = self.base_fuse * world.fuse_mult() + 0.8 * (self.max_hp - self.base_hp)
            self.fuse_left = self.fuse_total

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        r = self.r * scale
        a = int(255 * alpha)
        if self.variant != "normal":
            pulse = 0.5 + 0.5 * math.sin(self.age * (6 if self.variant == "hyper" else 3.5))
            g.glow(ctx.surf, (self.x, self.y), r * 2.2, self.color, (0.4 + 0.4 * pulse) * alpha)
        g.circle(ctx.surf, (self.x, self.y), r, (54, 60, 82), alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r * 0.8, self.color, alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r * 0.46, lerp_color(self.color, (20, 24, 40), 0.45), alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r, lerp_color(self.color, (255, 255, 255), 0.4), width=2.5, alpha=a)
        rot = self.age * 0.6
        for i in range(6):
            ang = rot + i * TAU / 6
            g.circle(ctx.surf, (self.x + math.cos(ang) * r * 0.9, self.y + math.sin(ang) * r * 0.9), max(1.5, r * 0.07),
                     (220, 226, 240), alpha=a)


class SuperTank(Enemy):
    kind = "supertank"
    name = "Super Tank"
    color = (255, 78, 78)
    description = "A fortress that regenerates when left alone. At half health it arms a self-destruct."
    tip = "Once the countdown starts, finish it fast - the blast costs a heart."
    base_radius = 58.0
    base_hp = 22
    base_speed = 55.0
    base_points = 300
    base_fuse = 34.0
    cost = 8.0
    avoid = 0.2
    knockback = 0.08
    hit_sound = "heavy"
    size_varies = False

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        rng = world.rng
        self.max_hp = self.hp = world.scale_hp(rng.randint(20, 26))
        self.value = self.base_points
        self.since_hit = 0.0
        self.regen_timer = 0.0
        self.destruct = None
        self.destruct_total = {"easy": 6.0, "medium": 5.0, "hard": 4.2, "nightmare": 3.6}.get(world.diff.key, 5.0)
        self.beep_timer = 0.0

    def fuse_ticks(self):
        return self.destruct is None

    def on_damaged(self):
        self.since_hit = 0.0
        if self.destruct is None and self.hp <= self.max_hp // 2:
            self.destruct = self.destruct_total
            self.beep_timer = 0.0
            self.world.emit("destruct_armed", x=self.x)
            self.world.fx.text(self.x, self.y - self.r - 10, "SELF-DESTRUCT!", (255, 120, 120), size=26)

    def reward_multiplier(self):
        return 1.5 if self.destruct is not None else 1.0

    def think(self, dt):
        w = self.world
        self.since_hit += dt
        if self.destruct is not None:
            self.destruct -= dt
            progress = 1.0 - self.destruct / self.destruct_total
            self.beep_timer -= dt
            if self.beep_timer <= 0:
                w.emit("beep", x=self.x)
                self.beep_timer = max(0.1, 0.9 - 0.8 * progress)
            if self.destruct <= 0:
                w.explode(self)
            return
        if self.since_hit > 3.0 and self.hp < self.max_hp:
            self.regen_timer -= dt
            if self.regen_timer <= 0:
                self.hp += 1
                self.regen_timer = 0.5
                w.fx.text(self.x, self.y - self.r, "+1", (120, 240, 170), size=18, life=0.5)
        else:
            self.regen_timer = 0.5

    def move(self, dt):
        self.steer(dt, speed=self.speed * (1.6 if self.destruct is not None else 1.0))

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        r = self.r * scale
        a = int(255 * alpha)
        arming = self.destruct is not None
        pulse = 0.5 + 0.5 * math.sin(self.age * (14 if arming else 3))
        g.glow(ctx.surf, (self.x, self.y), r * 2.1, self.color, (0.45 + 0.35 * pulse) * alpha)
        g.polygon(ctx.surf, (self.x, self.y), 8, r * 1.08, self.age * 0.5, (86, 30, 40), alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r * 0.88, self.color, alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r * 0.55, (120, 24, 36), alpha=a)
        g.polygon(ctx.surf, (self.x, self.y), 8, r * 1.08, self.age * 0.5, (255, 170, 170), width=2, alpha=a)
        if arming:
            frac = clamp(self.destruct / self.destruct_total, 0, 1)
            g.arc_ticks(ctx.surf, (self.x, self.y), r * 0.7, frac, (255, 240, 200), count=24, dot_r=2.4, alpha=a)
            g.number(ctx.surf, f"{max(0.0, self.destruct):.1f}", "display_bold", 26, (255, 245, 230),
                     (self.x, self.y), anchor="center", alpha=a)
        elif self.since_hit > 3.0 and self.hp < self.max_hp:
            g.circle(ctx.surf, (self.x, self.y), r * 1.2, (120, 240, 170), width=2, alpha=int(120 * pulse * alpha))


class Hexagon(Enemy):
    kind = "hexagon"
    name = "Hexagon"
    color = (255, 96, 226)
    description = "When your cursor comes near it opens up and centres itself on you. Only its edge can be hit."
    tip = "Click the rim, not the middle. Back off and it closes again."
    base_radius = 40.0
    base_hp = 3
    base_speed = 150.0
    base_points = 45
    base_fuse = 13.0
    cost = 3.0
    avoid = 0.4
    knockback = 0.25
    uses_patterns = False

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        d = world.diff.key
        self.band = {"easy": 17.0, "medium": 14.0, "hard": 12.0, "nightmare": 10.0}.get(d, 14.0)
        self.open_range = {"easy": 170.0, "medium": 190.0, "hard": 205.0, "nightmare": 220.0}.get(d, 190.0)
        self.openness = 0.0
        self.rot = world.rng.uniform(0, TAU)

    @property
    def hollow(self):
        return self.openness > 0.5

    def think(self, dt):
        w = self.world
        self.rot += 0.45 * dt
        d = math.hypot(self.x - w.rx, self.y - w.ry)
        target = 1.0 if d < self.open_range else 0.0
        self.openness += (target - self.openness) * (1 - math.exp(-9 * dt))

    def move(self, dt):
        w = self.world
        if self.hollow:
            dx = w.rx - self.x
            dy = w.ry - self.y
            d = math.hypot(dx, dy)
            spd = self.speed * 1.25
            tx = dx / d * spd * min(1.0, d / 40) if d > 1 else 0.0
            ty = dy / d * spd * min(1.0, d / 40) if d > 1 else 0.0
            k = 1.0 - math.exp(-5.0 * dt)
            self.vx += (tx - self.vx) * k
            self.vy += (ty - self.vy) * k
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.keep_inside()
        else:
            self.steer(dt)

    def _edge_distance(self, px, py):
        dx = px - self.x
        dy = py - self.y
        d = math.hypot(dx, dy)
        phi = math.atan2(dy, dx)
        rel = (phi - (self.rot - math.pi / 2 + math.pi / 6)) % (math.pi / 3)
        delta = rel if rel <= math.pi / 6 else rel - math.pi / 3
        c = math.cos(delta)
        boundary = self.r * COS30 / c
        return (d - boundary) * c

    def contains(self, px, py, pad=0.0):
        e = self._edge_distance(px, py)
        if self.hollow:
            return abs(e) <= self.band / 2 + pad
        return e <= pad

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        r = self.r * scale
        a = int(255 * alpha)
        o = self.openness
        g.glow(ctx.surf, (self.x, self.y), r * 2.0, self.color, 0.35 * alpha)
        half_band = self.band / 2 / COS30
        if o < 0.98:
            g.polygon(ctx.surf, (self.x, self.y), 6, r, self.rot, self.color, alpha=int(a * (1 - o)))
            g.polygon(ctx.surf, (self.x, self.y), 6, r * 0.55, self.rot, lerp_color(self.color, (255, 255, 255), 0.3),
                      alpha=int(a * 0.55 * (1 - o)))
        if o > 0.02:
            g.polygon(ctx.surf, (self.x, self.y), 6, r + half_band, self.rot, self.color, alpha=int(a * o),
                      inner=max(1.0, r - half_band))
            g.polygon(ctx.surf, (self.x, self.y), 6, max(1.0, r - half_band), self.rot, self.color, alpha=int(30 * o * alpha))


class Guardian(Enemy):
    kind = "guardian"
    name = "Guardian"
    color = (96, 234, 192)
    description = "Projects a shield that makes nearby enemies immune to clicks."
    tip = "Take the Guardian out first - its shield drops the moment it pops."
    base_radius = 34.0
    base_hp = 3
    base_speed = 105.0
    base_points = 70
    base_fuse = 16.0
    cost = 3.5
    shieldable = False
    shield_radius = 215.0
    avoid = 0.4

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        w = self.world
        if self.state == ALIVE and not w.photo:
            g.circle(ctx.surf, (self.x, self.y), self.shield_radius, self.color, alpha=int(16 * alpha))
            g.circle(ctx.surf, (self.x, self.y), self.shield_radius, self.color, width=1.5,
                     alpha=int((60 + 30 * math.sin(self.age * 3)) * alpha))
            for e in w.enemies:
                if e.shielded and e.active:
                    d = math.hypot(e.x - self.x, e.y - self.y)
                    if d <= self.shield_radius + e.r * 0.5:
                        pygame.draw.aaline(ctx.surf, self.color, (self.x, self.y), (e.x, e.y))
        super().draw_body(ctx, scale, alpha)
        r = self.r * scale
        g.polygon(ctx.surf, (self.x, self.y), 6, r * 0.56, 0.0, (20, 60, 52), alpha=int(255 * alpha))
        g.polygon(ctx.surf, (self.x, self.y), 6, r * 0.56, 0.0, (220, 255, 245), width=2, alpha=int(255 * alpha))


class Orbiter(Enemy):
    kind = "orbiter"
    name = "Orbiter"
    color = (255, 164, 214)
    description = "A core protected by orbiting satellites. The core can only be hit once they're gone."
    tip = "Track the satellites as they swing round - each one is worth points."
    base_radius = 26.0
    base_hp = 1
    base_speed = 90.0
    base_points = 60
    base_fuse = 15.0
    cost = 3.0
    avoid = 0.3
    knockback = 0.2
    size_varies = False
    sat_radius = 12.0
    sat_points = 15

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        n = 4 if world.diff.key in ("hard", "nightmare") else 3
        self.orbit = 66.0
        self.spin = (1 if world.rng.random() < 0.5 else -1) * 1.9 * math.sqrt(world.speed_mult())
        base = world.rng.uniform(0, TAU)
        self.sats = [base + i * TAU / n for i in range(n)]

    def sat_positions(self):
        a0 = self.age * self.spin
        return [(self.x + math.cos(a0 + s) * self.orbit, self.y + math.sin(a0 + s) * self.orbit, s)
                for s in self.sats]

    def _sat_hit(self, px, py, pad):
        best = None
        best_d = 1e9
        for sx, sy, s in self.sat_positions():
            d = math.hypot(sx - px, sy - py)
            if d <= self.sat_radius + pad and d < best_d:
                best, best_d = (sx, sy, s), d
        return best

    def contains(self, px, py, pad=0.0):
        if self._sat_hit(px, py, pad) is not None:
            return True
        return super().contains(px, py, pad)

    def distance_score(self, px, py):
        best = math.hypot(self.x - px, self.y - py) / self.r
        for sx, sy, _ in self.sat_positions():
            best = min(best, math.hypot(sx - px, sy - py) / self.sat_radius)
        return best

    def can_damage(self, px, py):
        if self.shielded:
            return False
        if self._sat_hit(px, py, self.world.click_pad) is not None:
            return True
        return not self.sats

    def take_hit(self, damage, px, py):
        if self.shielded:
            return BLOCKED
        sat = self._sat_hit(px, py, self.world.click_pad)
        if sat is not None:
            sx, sy, s = sat
            self.sats.remove(s)
            self.world.award_part(self, self.sat_points, sx, sy, (255, 235, 245))
            if not self.sats:
                self.world.fx.ring(self.x, self.y, self.r, self.r * 2.2, self.color, life=0.3)
            return HIT
        if self.sats:
            return BLOCKED
        return super().take_hit(damage, px, py)

    def nova_hit(self, damage):
        if not self.active:
            return None
        while damage > 0 and self.sats:
            self.sats.pop()
            damage -= 1
        if damage > 0:
            return super().nova_hit(damage)
        self.flash = 0.09
        return HIT

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        a = int(255 * alpha)
        if self.sats:
            g.circle(ctx.surf, (self.x, self.y), self.orbit, self.color, width=1, alpha=int(60 * alpha))
        super().draw_body(ctx, scale, alpha)
        if self.sats:
            g.circle(ctx.surf, (self.x, self.y), self.r * scale * 0.45, (80, 40, 70), alpha=a)
            g.icon(ctx.surf, "lock", (self.x, self.y), int(self.r * 0.7), (255, 230, 245), alpha=a)
        for sx, sy, _ in self.sat_positions():
            g.glow(ctx.surf, (sx, sy), self.sat_radius * 2.6, self.color, 0.5 * alpha)
            g.circle(ctx.surf, (sx, sy), self.sat_radius * scale, (255, 236, 246), alpha=a)
            g.circle(ctx.surf, (sx, sy), self.sat_radius * scale, self.color, width=2, alpha=a)
