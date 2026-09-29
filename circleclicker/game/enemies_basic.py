"""Light enemies: one or two clicks each, each with a single clear twist."""

import math

from ..util import TAU, clamp, lerp, lerp_color
from .entities import (ALIVE, BLOCKED, EVASIVE, FUSE_DANGER, FUSE_WARN, WANDER, ZIGZAG, Enemy)


class Normal(Enemy):
    kind = "normal"
    name = "Normal"
    description = "The classic circle. Pop it before its timer ring runs out."
    tip = "Timer rings appear when an enemy is about to escape. Escapes cost a heart."
    base_speed = 140.0


class Fast(Enemy):
    kind = "fast"
    name = "Fast"
    color = (84, 164, 255)
    description = "Quick and twitchy. Darts around in sharp zigzags."
    tip = "Lead your click slightly ahead of where it's heading."
    base_radius = 30.0
    base_speed = 250.0
    base_points = 15
    base_fuse = 8.0
    cost = 1.4
    avoid = 0.45

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        if self.pattern == WANDER and world.rng.random() < 0.6:
            self.pattern = ZIGZAG

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        sp = math.hypot(self.vx, self.vy)
        if sp > 40:
            ux, uy = self.vx / sp, self.vy / sp
            for i, f in enumerate((0.55, 0.3)):
                off = (i + 1) * self.r * 0.55
                g.circle(ctx.surf, (self.x - ux * off, self.y - uy * off), self.r * scale * (0.85 - 0.15 * i),
                         self.color, alpha=int(255 * alpha * f * 0.5))
        super().draw_body(ctx, scale, alpha)


class Small(Enemy):
    kind = "small"
    name = "Small"
    color = (255, 216, 74)
    description = "Tiny, bright and worth a lot for its size."
    tip = "Small targets reward a steady hand."
    base_radius = 19.0
    base_speed = 160.0
    base_points = 25
    base_fuse = 8.5
    cost = 1.4
    size_varies = False
    avoid = 0.5

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        r = self.r * scale
        g.glow(ctx.surf, (self.x, self.y), r * 2.8, self.color, 0.5 * alpha)
        g.circle(ctx.surf, (self.x, self.y), r, self.color, alpha=int(255 * alpha))
        g.circle(ctx.surf, (self.x - r * 0.3, self.y - r * 0.3), r * 0.3, (255, 255, 230), alpha=int(200 * alpha))


class Shrinking(Enemy):
    kind = "shrinking"
    name = "Shrinking"
    color = (255, 148, 58)
    description = "Shrinks steadily. When it vanishes it has escaped."
    tip = "Worth more the smaller it gets - if you dare to wait."
    base_radius = 42.0
    base_speed = 125.0
    base_points = 20
    base_fuse = 7.5
    cost = 1.5
    show_fuse = False
    min_radius = 9.0

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        self.start_r = self.r

    def think(self, dt):
        frac = self.fuse_fraction()
        self.r = lerp(self.min_radius, self.start_r, frac)

    def reward_multiplier(self):
        return 1.0 + 1.5 * (1.0 - self.fuse_fraction())

    def draw_body(self, ctx, scale, alpha):
        super().draw_body(ctx, scale, alpha)
        g = ctx.gfx
        frac = self.fuse_fraction()
        # the outline of its starting size, so you can see how far it has shrunk
        g.circle(ctx.surf, (self.x, self.y), self.start_r * scale, self.color, width=1.5,
                 alpha=int(70 * alpha * frac))


class Balloon(Enemy):
    kind = "balloon"
    name = "Balloon"
    color = (255, 116, 184)
    description = "Inflates over time and bursts when full, costing you a heart."
    tip = "Pop it early for a bonus - small balloons pay the most."
    base_radius = 22.0
    base_speed = 85.0
    base_points = 20
    base_fuse = 7.0
    cost = 1.5
    avoid = 0.4
    show_fuse = False
    size_varies = False
    max_radius = 74.0

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        self.start_r = self.r

    def think(self, dt):
        grow = 1.0 - self.fuse_fraction()
        self.r = lerp(self.start_r, self.max_radius, grow ** 0.8)

    def move(self, dt):
        # drift gently upward like a balloon
        self.steer(dt)
        self.vy -= 18 * dt

    def reward_multiplier(self):
        return 1.0 + 2.0 * self.fuse_fraction()

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        r = self.r * scale
        grow = 1.0 - self.fuse_fraction()
        jitter = 0.0
        if grow > 0.75 and self.state == ALIVE:
            jitter = math.sin(self.age * 60) * (grow - 0.75) * 10
        x, y = self.x + jitter, self.y
        col = lerp_color(self.color, (255, 70, 90), max(0.0, grow - 0.6) * 2)
        a = int(255 * alpha)
        g.glow(ctx.surf, (x, y), r * 1.7, col, 0.3 * alpha)
        g.polygon(ctx.surf, (x, y + r * 0.98), 3, r * 0.2, math.pi, col, alpha=a)
        g.circle(ctx.surf, (x, y), r, col, alpha=a)
        g.circle(ctx.surf, (x - r * 0.35, y - r * 0.38), r * 0.22, (255, 235, 245), alpha=int(170 * alpha))
        g.circle(ctx.surf, (x, y), r, lerp_color(col, (255, 255, 255), 0.4), width=2, alpha=a)


class Teleporter(Enemy):
    kind = "teleporter"
    name = "Teleporter"
    color = (176, 108, 255)
    description = "Blinks away when your cursor gets close. Sometimes splits in two when popped."
    tip = "It flickers just before it teleports - click during the flicker."
    base_radius = 32.0
    base_speed = 140.0
    base_points = 25
    base_fuse = 10.0
    cost = 2.0

    def __init__(self, world, x, y, generation=0, max_generations=None):
        super().__init__(world, x, y)
        rng = world.rng
        self.generation = generation
        self.max_generations = max_generations if max_generations is not None else (1 if rng.random() < 0.6 else 2)
        if generation:
            self.r *= 0.72 ** generation
            self.fuse_total *= 0.8
            self.fuse_left = self.fuse_total
        d = world.diff.key
        self.range = {"easy": 110, "medium": 130, "hard": 145, "nightmare": 160}.get(d, 130)
        self.cooldown_base = {"easy": 2.8, "medium": 2.2, "hard": 1.8, "nightmare": 1.5}.get(d, 2.2)
        self.cooldown = rng.uniform(0.6, 1.2)
        self.charging = 0.0
        self.ghost = None  # (x, y, t) afterimage

    def think(self, dt):
        w = self.world
        if self.ghost:
            gx, gy, gt = self.ghost
            gt -= dt
            self.ghost = (gx, gy, gt) if gt > 0 else None
        self.cooldown -= dt
        if self.charging > 0:
            self.charging -= dt
            if self.charging <= 0:
                self._teleport()
            return
        if self.cooldown <= 0 and self.state == ALIVE:
            dx = self.x - w.rx
            dy = self.y - w.ry
            if dx * dx + dy * dy < self.range * self.range:
                self.charging = 0.24

    def _teleport(self):
        w = self.world
        self.ghost = (self.x, self.y, 0.35)
        x, y = w.random_point(margin=self.r + 40, away_from=(w.rx, w.ry), min_dist=320)
        self.x, self.y = x, y
        self.vx *= 0.3
        self.vy *= 0.3
        self.cooldown = self.cooldown_base * w.rng.uniform(0.8, 1.25)
        w.emit("teleport", x=x)
        w.fx.ring(x, y, self.r * 2.2, self.r, self.color, life=0.25, width=2)

    def on_death(self):
        w = self.world
        if self.generation >= self.max_generations:
            return
        rng = w.rng
        chance = 0.25 if self.max_generations == 2 else 0.2
        chance += {"easy": 0.004, "medium": 0.006, "hard": 0.01, "nightmare": 0.018}.get(w.diff.key, 0.006) * (w.wave - 1)
        if w.sandbox:
            chance = 1.0
        if rng.random() < min(0.75, chance):
            for i in range(2):
                a = rng.uniform(0, TAU)
                child = Teleporter(w, self.x + math.cos(a) * self.r * 0.6, self.y + math.sin(a) * self.r * 0.6,
                                   generation=self.generation + 1, max_generations=self.max_generations)
                w.add_enemy(child)
            w.fx.text(self.x, self.y - self.r, "SPLIT!", self.color, size=22)

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        if self.ghost:
            gx, gy, gt = self.ghost
            g.circle(ctx.surf, (gx, gy), self.r * (1 + (0.35 - gt)), self.color, width=2, alpha=int(400 * gt * alpha))
        a = alpha
        if self.charging > 0 and not ctx.reduced_flash:
            a *= 0.35 + 0.65 * (0.5 + 0.5 * math.sin(self.age * 60))
        super().draw_body(ctx, scale, a)
        r = self.r * scale
        spin = self.age * 3
        for i in range(3):
            ang = spin + i * TAU / 3
            g.circle(ctx.surf, (self.x + math.cos(ang) * r * 0.5, self.y + math.sin(ang) * r * 0.5), r * 0.14,
                     (240, 225, 255), alpha=int(220 * a))


class Ghost(Enemy):
    kind = "ghost"
    name = "Ghost"
    color = (206, 216, 240)
    description = "Fades and shrinks as your cursor approaches."
    tip = "Watch where it is going before you close in."
    base_radius = 34.0
    base_speed = 140.0
    base_points = 30
    base_fuse = 9.0
    cost = 2.0
    avoid = 0.35

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        self.fade = 0.0
        self.base_r = self.r
        if world.rng.random() < 0.35:
            self.pattern = EVASIVE

    def think(self, dt):
        w = self.world
        d = math.hypot(self.x - w.rx, self.y - w.ry)
        target = clamp(1.0 - (d - 45) / 150.0, 0.0, 1.0)
        self.fade += (target - self.fade) * (1 - math.exp(-8 * dt))
        self.r = self.base_r * (1.0 - 0.3 * self.fade)

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        vis = alpha * (0.62 - 0.5 * self.fade)
        r = self.r * scale
        a = int(255 * vis)
        g.circle(ctx.surf, (self.x, self.y), r, self.color, alpha=int(a * 0.8))
        g.circle(ctx.surf, (self.x, self.y), r, (255, 255, 255), width=1.5, alpha=a)
        eye_dx = clamp((self.world.rx - self.x) / 400, -1, 1) * r * 0.12
        eye_dy = clamp((self.world.ry - self.y) / 400, -1, 1) * r * 0.12
        for sx in (-1, 1):
            g.circle(ctx.surf, (self.x + sx * r * 0.32 + eye_dx, self.y - r * 0.12 + eye_dy), r * 0.13,
                     (40, 48, 80), alpha=a)


class Phaser(Enemy):
    kind = "phaser"
    name = "Phaser"
    color = (156, 255, 120)
    description = "Shifts in and out of phase on a rhythm. It can only be hit while solid."
    tip = "Learn the rhythm - the ring shows when it will solidify."
    base_radius = 32.0
    base_speed = 170.0
    base_points = 40
    base_fuse = 11.0
    cost = 2.0

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        d = world.diff.key
        self.solid_time = {"easy": 1.6, "medium": 1.25, "hard": 1.05, "nightmare": 0.9}.get(d, 1.25)
        self.phase_time = {"easy": 0.9, "medium": 1.05, "hard": 1.15, "nightmare": 1.25}.get(d, 1.05)
        self.solid = True
        self.cycle = self.solid_time * world.rng.uniform(0.5, 1.0)

    def think(self, dt):
        self.cycle -= dt
        if self.cycle <= 0:
            self.solid = not self.solid
            self.cycle = self.solid_time if self.solid else self.phase_time

    def can_damage(self, px, py):
        return self.solid and not self.shielded

    def take_hit(self, damage, px, py):
        if not self.solid:
            return BLOCKED
        return super().take_hit(damage, px, py)

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        r = self.r * scale
        total = self.solid_time if self.solid else self.phase_time
        frac = clamp(self.cycle / total, 0, 1)
        if self.solid:
            super().draw_body(ctx, scale, alpha)
            g.arc_ticks(ctx.surf, (self.x, self.y), r * 0.55, frac, (30, 60, 20), count=12, dot_r=2, alpha=int(200 * alpha))
        else:
            g.circle(ctx.surf, (self.x, self.y), r, self.color, alpha=int(40 * alpha))
            g.arc_ticks(ctx.surf, (self.x, self.y), r, 1.0, self.color, count=20, dot_r=2.2, alpha=int(200 * alpha))
            g.arc_ticks(ctx.surf, (self.x, self.y), r * 0.55, 1 - frac, self.color, count=12, dot_r=2,
                        alpha=int(200 * alpha))


class Mimic(Enemy):
    kind = "mimic"
    name = "Mimic"
    color = (178, 170, 255)
    description = "Copies your cursor's movement. Chasing it just pushes it away."
    tip = "Pin it against a wall, then strike."
    base_radius = 32.0
    base_hp = 2
    base_speed = 60.0
    base_points = 55
    base_fuse = 12.0
    cost = 2.5
    avoid = 0.0
    uses_patterns = False
    knockback = 0.3

    def move(self, dt):
        w = self.world
        gain = {"easy": 0.72, "medium": 0.82, "hard": 0.88, "nightmare": 0.92}.get(w.diff.key, 0.82)
        tx = w.cursor_vx * gain
        ty = w.cursor_vy * gain
        # gentle drift so it never sits perfectly still
        tx += math.cos(self.heading + self.age * 0.7) * self.speed
        ty += math.sin(self.heading + self.age * 0.7) * self.speed
        sp = math.hypot(tx, ty)
        cap = 950.0
        if sp > cap:
            tx *= cap / sp
            ty *= cap / sp
        k = 1.0 - math.exp(-14.0 * dt)
        self.vx += (tx - self.vx) * k
        self.vy += (ty - self.vy) * k
        self.x += self.vx * dt
        self.y += self.vy * dt
        r = self.r
        self.x = clamp(self.x, r, w.width - r)
        self.y = clamp(self.y, r, w.height - r)

    def draw_body(self, ctx, scale, alpha):
        super().draw_body(ctx, scale, alpha)
        g = ctx.gfx
        r = self.r * scale
        w = self.world
        a = int(255 * alpha)
        ox = clamp(w.cursor_vx / 900, -1, 1) * r * 0.35
        oy = clamp(w.cursor_vy / 900, -1, 1) * r * 0.35
        g.circle(ctx.surf, (self.x + ox, self.y + oy), r * 0.36, (40, 36, 90), alpha=a)
        g.circle(ctx.surf, (self.x + ox, self.y + oy), r * 0.36, (240, 238, 255), width=2, alpha=a)


class Flock:
    """Shared state for a swarm: a wandering target point and one shared fuse.

    When the fuse runs out every surviving drone leaves, but the player only
    loses a single heart for the whole flock.
    """

    def __init__(self, world, x, y):
        self.world = world
        self.tx = x
        self.ty = y
        self.heading = world.rng.uniform(0, TAU)
        self.turn_timer = 0.0
        self.drones = []
        self.fuse_total = SwarmDrone.base_fuse * world.fuse_mult()
        self.fuse_left = self.fuse_total
        self.escaped = False

    @property
    def alive(self):
        return any(d.active for d in self.drones)

    def update(self, dt):
        w = self.world
        rng = w.rng
        if not self.alive:
            return False
        if any(d.state == ALIVE for d in self.drones):
            self.fuse_left -= dt
        if self.fuse_left <= 0 and not self.escaped:
            self.escaped = True
            first = True
            for d in self.drones:
                if d.active:
                    if first:
                        d.escape()
                        first = False
                    else:
                        d.escape(silent=True)
            return False
        self.turn_timer -= dt
        if self.turn_timer <= 0:
            self.heading += rng.uniform(-1.6, 1.6)
            self.turn_timer = rng.uniform(0.6, 1.5)
        speed = 165 * w.speed_mult()
        self.tx += math.cos(self.heading) * speed * dt
        self.ty += math.sin(self.heading) * speed * dt
        m = 140
        if self.tx < m or self.tx > w.width - m or self.ty < m or self.ty > w.height - m:
            self.heading = math.atan2(w.height / 2 - self.ty, w.width / 2 - self.tx) + rng.uniform(-0.6, 0.6)
            self.tx = clamp(self.tx, m, w.width - m)
            self.ty = clamp(self.ty, m, w.height - m)
        return True

    def draw(self, ctx):
        live = [d for d in self.drones if d.state == ALIVE]
        if not live:
            return
        frac = clamp(self.fuse_left / self.fuse_total, 0, 1)
        if frac >= 0.6:
            return
        cx = sum(d.x for d in live) / len(live)
        cy = sum(d.y for d in live) / len(live)
        spread = max(math.hypot(d.x - cx, d.y - cy) for d in live)
        danger = frac < 0.25
        col = FUSE_DANGER if danger else lerp_color(FUSE_DANGER, FUSE_WARN, (frac - 0.25) / 0.35)
        a = 200
        if danger and not ctx.reduced_flash:
            a = int(130 + 100 * (0.5 + 0.5 * math.sin(ctx.t * 18)))
        ctx.gfx.arc_ticks(ctx.surf, (cx, cy), spread + 22, frac, col, count=28, dot_r=2.0, alpha=a,
                          dim_color=(70, 78, 110))


class SwarmDrone(Enemy):
    kind = "swarm"
    name = "Swarm"
    color = (96, 250, 222)
    description = "A flock of tiny drones that scatter from your cursor. Each drone is one click."
    tip = "Great for building combo. If the flock escapes you lose only one heart."
    base_radius = 13.0
    base_speed = 190.0
    base_points = 8
    base_fuse = 18.0
    cost = 0.45
    avoid = 0.0
    collides = False
    uses_patterns = False
    size_varies = False
    show_fuse = False
    flock_size = (4, 7)

    def __init__(self, world, x, y, flock=None):
        super().__init__(world, x, y)
        self.flock = flock
        if flock is not None:
            flock.drones.append(self)

    def fuse_ticks(self):
        return False  # the flock owns the fuse

    def move(self, dt):
        w = self.world
        f = self.flock
        tx, ty = (f.tx, f.ty) if f else (w.width / 2, w.height / 2)
        dx = tx - self.x
        dy = ty - self.y
        d = math.hypot(dx, dy) or 1.0
        spd = self.speed
        ax = dx / d * spd * min(1.0, d / 60)
        ay = dy / d * spd * min(1.0, d / 60)
        # scatter from the reticle
        rx = self.x - w.rx
        ry = self.y - w.ry
        rd2 = rx * rx + ry * ry
        rad = 110.0
        if 1 < rd2 < rad * rad:
            rd = math.sqrt(rd2)
            f_ = (1 - rd / rad) * spd * 0.85 * w.diff.avoid
            ax += rx / rd * f_
            ay += ry / rd * f_
        # separation between drones
        if f:
            for o in f.drones:
                if o is self or not o.active:
                    continue
                ox = self.x - o.x
                oy = self.y - o.y
                od2 = ox * ox + oy * oy
                if 0.01 < od2 < 900:
                    od = math.sqrt(od2)
                    ax += ox / od * (30 - od) * 9
                    ay += oy / od * (30 - od) * 9
        k = 1.0 - math.exp(-5.0 * dt)
        self.vx += (ax - self.vx) * k
        self.vy += (ay - self.vy) * k
        sp = math.hypot(self.vx, self.vy)
        cap = spd * 1.5
        if sp > cap:
            self.vx *= cap / sp
            self.vy *= cap / sp
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.keep_inside()

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        ang = math.atan2(self.vy, self.vx)
        g.glow(ctx.surf, (self.x, self.y), self.r * 2.6, self.color, 0.4 * alpha)
        g.triangle(ctx.surf, (self.x, self.y), self.r * scale * 1.05, ang, self.color, alpha=int(255 * alpha))

    def draw_overlays(self, ctx, alpha):
        pass
