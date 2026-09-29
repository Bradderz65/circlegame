"""Enemies with special attacks or rules: snakes, grabbers, shooters, jailers, chargers, bombers."""

import math

import pygame

from ..util import TAU, clamp, lerp_color, point_segment_dist
from .entities import ALIVE, BLOCKED, HIT, SERPENT, Enemy
from .hazards import Cage, Mine, Shard


def _dizzy_stars(ctx, x, y, r, t, alpha):
    for i in range(3):
        a = t * 5 + i * TAU / 3
        ctx.gfx.icon(ctx.surf, "star", (x + math.cos(a) * r * 0.9, y - r * 0.9 + math.sin(a) * r * 0.25), 14,
                     (255, 236, 140), alpha=int(230 * alpha))


class Snake(Enemy):
    kind = "snake"
    name = "Snake"
    color = (92, 224, 124)
    description = "A head trailed by segments. Destroy the segments from the tail forwards, then the head."
    tip = "The next segment to hit is outlined in white. Rare rainbow snakes are worth much more."
    base_radius = 22.0
    base_hp = 1
    base_speed = 205.0
    base_points = 60
    base_fuse = 12.0
    cost = 4.0
    avoid = 0.6
    knockback = 0.0
    size_varies = False
    segment_points = 10
    LENGTH_WEIGHTS = {3: 22, 4: 20, 5: 16, 6: 14, 7: 10, 8: 7, 9: 5, 10: 3, 11: 2, 12: 1, 13: 0.5, 14: 0.5}

    def __init__(self, world, x, y, length=None):
        super().__init__(world, x, y)
        rng = world.rng
        if length is None:
            lengths = list(self.LENGTH_WEIGHTS)
            length = rng.choices(lengths, weights=[self.LENGTH_WEIGHTS[k] for k in lengths])[0]
        self.length = length
        self.alive_segments = length
        self.seg_r = 17.0
        self.spacing = 30.0
        self.pattern = SERPENT
        self.rainbow = rng.random() < 0.05
        base = 60 + 15 * length if length <= 9 else 195 + 25 * (length - 9)
        if self.rainbow:
            base = int(base * 1.4)
            self.speed *= 1.1
        self.value = base
        self.fuse_total = (12.0 + 1.1 * length) * world.fuse_mult()
        self.fuse_left = self.fuse_total
        self.trail = [(self.x, self.y)]
        self.boost = 0.0
        self.boost_cd = 0.0
        # lay the initial trail out behind the head so segments start in a line
        back = self.heading + math.pi
        for i in range(1, (length + 2) * 3):
            self.trail.append((self.x + math.cos(back) * i * self.spacing / 3,
                               self.y + math.sin(back) * i * self.spacing / 3))
        self.cost = 4.0 + 0.3 * length
        self.threat = self.cost

    def think(self, dt):
        w = self.world
        if self.boost > 0:
            self.boost -= dt
            if self.boost <= 0:
                self.boost_cd = w.rng.uniform(2.0, 5.0)
        elif self.boost_cd > 0:
            self.boost_cd -= dt
        elif math.hypot(self.x - w.rx, self.y - w.ry) < 115:
            self.boost = w.rng.uniform(1.0, 2.2)

    def move(self, dt):
        self.steer(dt, speed=self.speed * (1.7 if self.boost > 0 else 1.0))
        lx, ly = self.trail[0]
        if (self.x - lx) ** 2 + (self.y - ly) ** 2 > 16:
            self.trail.insert(0, (self.x, self.y))
            max_points = (self.length + 3) * 4 + 20
            if len(self.trail) > max_points:
                del self.trail[max_points:]

    def segments(self):
        """Positions of the living segments, nearest-to-head first."""
        out = []
        need = self.alive_segments
        if need <= 0:
            return out
        target = self.spacing
        travelled = 0.0
        px, py = self.x, self.y
        for tx, ty in self.trail:
            seg = math.hypot(tx - px, ty - py)
            while seg > 0 and travelled + seg >= target:
                f = (target - travelled) / seg
                px, py = px + (tx - px) * f, py + (ty - py) * f
                seg = math.hypot(tx - px, ty - py)
                out.append((px, py))
                travelled = 0.0
                if len(out) >= need:
                    return out
            travelled += seg
            px, py = tx, ty
        while len(out) < need:  # trail too short (just spawned) - stack at the end
            out.append((px, py))
        return out

    def _tail_hit(self, px, py, pad):
        segs = self.segments()
        if not segs:
            return None
        tx, ty = segs[-1]
        if math.hypot(tx - px, ty - py) <= self.seg_r + pad:
            return tx, ty
        return None

    def contains(self, px, py, pad=0.0):
        if super().contains(px, py, pad):
            return True
        for sx, sy in self.segments():
            if math.hypot(sx - px, sy - py) <= self.seg_r + pad:
                return True
        return False

    def distance_score(self, px, py):
        best = math.hypot(self.x - px, self.y - py) / self.r
        for sx, sy in self.segments():
            best = min(best, math.hypot(sx - px, sy - py) / self.seg_r)
        return best

    def can_damage(self, px, py):
        if self.shielded:
            return False
        if self._tail_hit(px, py, self.world.click_pad) is not None:
            return True
        return self.alive_segments == 0 and super().contains(px, py, self.world.click_pad)

    def take_hit(self, damage, px, py):
        if self.shielded:
            return BLOCKED
        hit = self._tail_hit(px, py, self.world.click_pad)
        if hit is not None:
            self.alive_segments -= 1
            sx, sy = hit
            self.world.award_part(self, self.segment_points, sx, sy, self._seg_color(self.alive_segments))
            return HIT
        if self.alive_segments > 0:
            return BLOCKED
        return super().take_hit(damage, px, py)

    def nova_hit(self, damage):
        if not self.active:
            return None
        while damage > 0 and self.alive_segments > 0:
            self.alive_segments -= 1
            damage -= 1
        if damage > 0:
            return super().nova_hit(damage)
        self.flash = 0.09
        return HIT

    def _seg_color(self, i):
        if self.rainbow:
            hue = (self.age * 0.4 + i * 0.09) % 1.0
            c = pygame.Color(0)
            c.hsva = (hue * 360, 70, 100, 100)
            return (c.r, c.g, c.b)
        return lerp_color(self.color, (40, 120, 70), i / max(1, self.length))

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        a = int(255 * alpha)
        segs = self.segments()
        for i in range(len(segs) - 1, -1, -1):
            sx, sy = segs[i]
            col = self._seg_color(i)
            g.circle(ctx.surf, (sx, sy), self.seg_r * scale, col, alpha=a)
            g.circle(ctx.surf, (sx, sy), self.seg_r * scale, lerp_color(col, (255, 255, 255), 0.4), width=1.5, alpha=a)
        if segs and self.state == ALIVE:
            tx, ty = segs[-1]
            pulse = 0.5 + 0.5 * math.sin(self.age * 8)
            g.circle(ctx.surf, (tx, ty), self.seg_r + 4, (255, 255, 255), width=2.5, alpha=int((150 + 100 * pulse) * alpha))
        head_col = self._seg_color(0) if self.rainbow else self.color
        r = self.r * scale
        g.glow(ctx.surf, (self.x, self.y), r * 2, head_col, 0.35 * alpha)
        g.circle(ctx.surf, (self.x, self.y), r, head_col, alpha=a)
        if not segs and self.state == ALIVE:
            g.circle(ctx.surf, (self.x, self.y), r + 4, (255, 255, 255), width=2.5, alpha=a)
        h = math.atan2(self.vy, self.vx)
        for side in (-0.55, 0.55):
            ex = self.x + math.cos(h + side) * r * 0.55
            ey = self.y + math.sin(h + side) * r * 0.55
            g.circle(ctx.surf, (ex, ey), r * 0.2, (255, 255, 255), alpha=a)
            g.circle(ctx.surf, (ex + math.cos(h) * 1.5, ey + math.sin(h) * 1.5), r * 0.1, (20, 30, 20), alpha=a)


GRABBER_DISGUISES = [(255, 86, 110), (84, 164, 255), (176, 108, 255), (255, 148, 58), (255, 216, 74), (142, 152, 180)]


class Grabber(Enemy):
    kind = "grabber"
    name = "Grabber"
    color = (170, 80, 255)
    description = "Disguised as another circle. It stalks your cursor and drags it around when it catches you."
    tip = "Shake the mouse or click rapidly to break free. It's dazed for a moment afterwards."
    base_radius = 30.0
    base_hp = 2
    base_speed = 150.0
    base_points = 75
    base_fuse = 14.0
    cost = 3.0

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        rng = world.rng
        self.disguise = rng.choice(GRABBER_DISGUISES)
        self.mode = "wander"
        self.mode_timer = rng.uniform(2.0, 4.5)
        self.windup_total = {"easy": 0.55, "medium": 0.42, "hard": 0.3, "nightmare": 0.22}.get(world.diff.key, 0.42)
        self.drag_target = (x, y)

    def fuse_ticks(self):
        return self.mode not in ("grab", "windup")

    def think(self, dt):
        w = self.world
        self.mode_timer -= dt
        d = math.hypot(self.x - w.rx, self.y - w.ry)
        if self.mode == "wander":
            if self.mode_timer <= 0 and not w.grabbed_by and not w.status_locked():
                self.mode = "stalk"
                self.mode_timer = 4.5
        elif self.mode == "stalk":
            if w.grabbed_by or w.status_locked():
                self.mode, self.mode_timer = "wander", 2.0
            elif d < self.r + 16:
                self.mode = "windup"
                self.mode_timer = self.windup_total
            elif self.mode_timer <= 0:
                self.mode, self.mode_timer = "wander", w.rng.uniform(2.5, 4.5)
        elif self.mode == "windup":
            if d > self.r + 60:
                self.mode, self.mode_timer = "stalk", 2.0
            elif self.mode_timer <= 0:
                if w.start_grab(self):
                    self.mode = "grab"
                    self.drag_target = w.random_point(margin=120)
                else:
                    self.mode, self.mode_timer = "wander", 2.0
        elif self.mode == "grab":
            if math.hypot(self.x - self.drag_target[0], self.y - self.drag_target[1]) < 40:
                self.drag_target = w.random_point(margin=120)
        elif self.mode == "stunned":
            if self.mode_timer <= 0:
                self.mode, self.mode_timer = "wander", w.rng.uniform(3.5, 5.5)

    def released(self):
        self.mode = "stunned"
        self.mode_timer = 1.6

    def move(self, dt):
        w = self.world
        if self.mode in ("stalk", "windup"):
            dx, dy = w.rx - self.x, w.ry - self.y
            d = math.hypot(dx, dy) or 1.0
            spd = self.speed * (1.7 if self.mode == "stalk" else 0.6)
            tx, ty = dx / d * spd, dy / d * spd
            k = 1.0 - math.exp(-6.0 * dt)
            self.vx += (tx - self.vx) * k
            self.vy += (ty - self.vy) * k
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.keep_inside()
        elif self.mode == "grab":
            dx, dy = self.drag_target[0] - self.x, self.drag_target[1] - self.y
            d = math.hypot(dx, dy) or 1.0
            spd = 280.0
            k = 1.0 - math.exp(-4.0 * dt)
            self.vx += (dx / d * spd - self.vx) * k
            self.vy += (dy / d * spd - self.vy) * k
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.keep_inside()
        elif self.mode == "stunned":
            self.vx *= math.exp(-5 * dt)
            self.vy *= math.exp(-5 * dt)
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.keep_inside()
        else:
            self.steer(dt)

    def can_damage(self, px, py):
        return self.mode != "grab" and not self.shielded

    def take_hit(self, damage, px, py):
        if self.mode == "grab":
            return BLOCKED
        return super().take_hit(damage, px, py)

    def on_death(self):
        if self.world.grabbed_by is self:
            self.world.release_grab()

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        w = self.world
        r = self.r * scale
        a = int(255 * alpha)
        grabbing = self.mode == "grab"
        col = self.color if grabbing or self.mode == "stunned" else self.disguise
        if grabbing:
            for i in range(3):
                off = math.sin(self.age * 9 + i * 2) * 10
                pygame.draw.aaline(ctx.surf, self.color, (self.x + off, self.y - off), (w.rx, w.ry))
            g.glow(ctx.surf, (self.x, self.y), r * 2.4, self.color, 0.6 * alpha)
        else:
            g.glow(ctx.surf, (self.x, self.y), r * 1.9, col, 0.35 * alpha)
        g.circle(ctx.surf, (self.x, self.y), r, col, alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r, lerp_color(col, (255, 255, 255), 0.5), width=2, alpha=a)
        # the tell: a mouth that opens as it hunts you
        open_amt = {"wander": 0.08, "stalk": 0.35, "windup": 0.8, "grab": 1.0, "stunned": 0.2}[self.mode]
        mw = r * 0.9
        mh = max(2.0, r * 0.6 * open_amt)
        pygame.draw.ellipse(ctx.surf, (26, 10, 40), (int(self.x - mw / 2), int(self.y + r * 0.1 - mh / 2), int(mw), int(mh)))
        ex = clamp((w.rx - self.x) / 300, -1, 1) * r * 0.15
        ey = clamp((w.ry - self.y) / 300, -1, 1) * r * 0.15
        g.circle(ctx.surf, (self.x + ex, self.y - r * 0.35 + ey), r * 0.14, (255, 255, 255), alpha=a)
        if self.mode == "windup":
            p = 1 - clamp(self.mode_timer / self.windup_total, 0, 1)
            g.circle(ctx.surf, (self.x, self.y), r * (1.6 - 0.6 * p), self.color, width=2, alpha=int(220 * alpha))
        if self.mode == "stunned":
            _dizzy_stars(ctx, self.x, self.y, r, self.age, alpha)


class Shooter(Enemy):
    kind = "shooter"
    name = "Shooter"
    color = (74, 124, 246)
    description = "Spins up when you get close, then fires a ring of shards and turns invisible. Shards blind your reticle."
    tip = "Hit it hard while it's spinning up, then keep your cursor away from the shards."
    base_radius = 40.0
    base_hp = 5
    base_speed = 60.0
    base_points = 120
    base_fuse = 16.0
    cost = 4.0
    avoid = 0.2
    knockback = 0.3

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        self.mode = "idle"
        self.mode_timer = 0.0
        self.cooldown = world.rng.uniform(0.5, 1.5)
        self.spin_total = {"easy": 0.8, "medium": 0.6, "hard": 0.46, "nightmare": 0.36}.get(world.diff.key, 0.6)
        self.turret = 0.0
        self.turret_speed = 0.6

    def fuse_ticks(self):
        return self.mode != "invisible"

    def hittable(self):
        return self.mode != "invisible" and super().hittable()

    def think(self, dt):
        w = self.world
        self.cooldown -= dt
        self.mode_timer -= dt
        target_speed = 0.6
        if self.mode == "idle":
            if self.cooldown <= 0 and math.hypot(self.x - w.rx, self.y - w.ry) < 330:
                self.mode = "spin"
                self.mode_timer = self.spin_total
        elif self.mode == "spin":
            target_speed = 14.0
            if self.mode_timer <= 0:
                self._fire()
                self.mode = "after"
                self.mode_timer = 1.1
        elif self.mode == "after":
            if self.mode_timer <= 0:
                self.mode = "invisible"
                self.mode_timer = w.rng.uniform(2.0, 3.2)
        elif self.mode == "invisible":
            if self.mode_timer <= 0:
                self.x, self.y = w.random_point(margin=self.r + 30, away_from=(w.rx, w.ry), min_dist=350)
                self.mode = "idle"
                self.cooldown = 2.5
                w.fx.ring(self.x, self.y, self.r * 2, self.r, self.color, life=0.3)
        self.turret_speed += (target_speed - self.turret_speed) * (1 - math.exp(-5 * dt))
        self.turret += self.turret_speed * dt

    def _fire(self):
        w = self.world
        rng = w.rng
        n = rng.randint(6, 9)
        offset = rng.uniform(0, TAU)
        speed = 290.0 * w.diff.projectile
        for i in range(n):
            ang = offset + i * TAU / n + rng.uniform(-0.12, 0.12)
            w.add_projectile(Shard(w, self.x + math.cos(ang) * self.r, self.y + math.sin(ang) * self.r, ang,
                                   speed * rng.uniform(0.9, 1.1)))
        w.emit("shoot", x=self.x)

    def move(self, dt):
        if self.mode == "spin":
            self.vx *= math.exp(-6 * dt)
            self.vy *= math.exp(-6 * dt)
            return
        self.steer(dt)

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        if self.mode == "invisible":
            shimmer = 0.5 + 0.5 * math.sin(self.age * 7)
            g.circle(ctx.surf, (self.x, self.y), self.r, self.color, width=1.5, alpha=int(28 * shimmer * alpha))
            return
        r = self.r * scale
        a = int(255 * alpha)
        if self.mode == "spin":
            g.glow(ctx.surf, (self.x, self.y), r * 2.4, (255, 176, 72), 0.6 * alpha)
        super().draw_body(ctx, scale, alpha)
        for i in range(3):
            ang = self.turret + i * TAU / 3
            g.triangle(ctx.surf, (self.x + math.cos(ang) * r * 0.62, self.y + math.sin(ang) * r * 0.62), r * 0.24, ang,
                       (255, 190, 100) if self.mode == "spin" else (210, 225, 255), alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r * 0.25, (20, 30, 70), alpha=a)


class Jailer(Enemy):
    kind = "jailer"
    name = "Jailer"
    color = (198, 124, 255)
    description = "Fires cages at your cursor. A cage that hits you traps your reticle in a box for a few seconds."
    tip = "Watch for the warning pulse, then sidestep. Sometimes drops a key."
    base_radius = 36.0
    base_hp = 5
    base_speed = 150.0
    base_points = 100
    base_fuse = 16.0
    cost = 4.0
    avoid = 0.5

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        self.cooldown = world.rng.uniform(1.0, 2.0)
        self.cooldown_total = {"easy": 5.5, "medium": 4.5, "hard": 3.8, "nightmare": 3.2}.get(world.diff.key, 4.5)
        self.warning = 0.0

    def think(self, dt):
        w = self.world
        self.cooldown -= dt
        if self.warning > 0:
            self.warning -= dt
            if self.warning <= 0:
                self._fire()
            return
        if (self.cooldown <= 0 and w.count_cages() < 2 and w.jail is None
                and math.hypot(self.x - w.rx, self.y - w.ry) < 400):
            self.warning = 0.8

    def _fire(self):
        w = self.world
        rng = w.rng
        ang = math.atan2(w.ry - self.y, w.rx - self.x) + rng.uniform(-0.22, 0.22)
        speed = 300.0 * w.diff.projectile
        w.add_projectile(Cage(w, self.x, self.y, ang, speed))
        if w.wave >= 20 and rng.random() < 0.4:
            w.add_projectile(Cage(w, self.x, self.y, rng.uniform(0, TAU), speed * 0.85))
        self.cooldown = self.cooldown_total * rng.uniform(0.85, 1.2)
        w.emit("cage", x=self.x)

    def on_death(self):
        w = self.world
        if w.rng.random() < 0.2 * w.luck:
            w.drop_key(self.x, self.y)

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        r = self.r * scale
        a = int(255 * alpha)
        if self.warning > 0:
            p = 1 - self.warning / 0.8
            g.glow(ctx.surf, (self.x, self.y), r * (2 + p), self.color, (0.4 + 0.5 * p) * alpha)
            g.circle(ctx.surf, (self.x, self.y), r * (1.9 - 0.9 * p), self.color, width=2.5, alpha=int(230 * alpha))
        super().draw_body(ctx, scale, alpha)
        col = (60, 20, 90)
        for i in (-1, 0, 1):
            off = i * r * 0.36
            half = math.sqrt(max(0.0, (r * 0.78) ** 2 - off * off))
            pygame.draw.line(ctx.surf, col, (int(self.x + off), int(self.y - half)), (int(self.x + off), int(self.y + half)), 3)
            pygame.draw.line(ctx.surf, col, (int(self.x - half), int(self.y + off)), (int(self.x + half), int(self.y + off)), 3)


class Charger(Enemy):
    kind = "charger"
    name = "Charger"
    color = (255, 112, 52)
    description = "Locks onto your position, then dashes across the arena. Getting hit by the dash costs a heart."
    tip = "When the red line appears, move off it. It's dazed after each dash."
    base_radius = 30.0
    base_hp = 2
    base_speed = 125.0
    base_points = 60
    base_fuse = 14.0
    cost = 3.0

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        self.mode = "roam"
        self.mode_timer = world.rng.uniform(2.0, 4.0)
        self.aim_total = {"easy": 1.1, "medium": 0.9, "hard": 0.75, "nightmare": 0.62}.get(world.diff.key, 0.9)
        self.dir = (1.0, 0.0)
        self.dash_speed = 1500.0
        self.hit_player = False

    def fuse_ticks(self):
        return self.mode in ("roam", "dizzy")

    def think(self, dt):
        w = self.world
        self.mode_timer -= dt
        if self.mode == "roam" and self.mode_timer <= 0:
            dx, dy = w.rx - self.x, w.ry - self.y
            d = math.hypot(dx, dy)
            if d > 60:
                self.dir = (dx / d, dy / d)
                self.mode = "aim"
                self.mode_timer = self.aim_total
                w.emit("charge", x=self.x)
            else:
                self.mode_timer = 0.5
        elif self.mode == "aim" and self.mode_timer <= 0:
            self.mode = "dash"
            self.hit_player = False
            w.emit("dash", x=self.x)
        elif self.mode == "dizzy" and self.mode_timer <= 0:
            self.mode = "roam"
            self.mode_timer = w.rng.uniform(3.0, 5.0)

    def move(self, dt):
        w = self.world
        if self.mode == "aim":
            self.vx *= math.exp(-10 * dt)
            self.vy *= math.exp(-10 * dt)
            return
        if self.mode == "dash":
            ox, oy = self.x, self.y
            self.x += self.dir[0] * self.dash_speed * dt
            self.y += self.dir[1] * self.dash_speed * dt
            if not self.hit_player and point_segment_dist(w.rx, w.ry, ox, oy, self.x, self.y) < self.r + 6:
                self.hit_player = True
                w.damage_player("dash", self.x, self.y)
            if self.x < self.r or self.x > w.width - self.r or self.y < self.r or self.y > w.height - self.r:
                self.x = clamp(self.x, self.r, w.width - self.r)
                self.y = clamp(self.y, self.r, w.height - self.r)
                self.mode = "dizzy"
                self.mode_timer = 1.4
                self.vx = self.vy = 0.0
                w.fx.add_shake(4)
                w.fx.sparks(self.x, self.y, self.color, 10)
            return
        if self.mode == "dizzy":
            return
        self.steer(dt)

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        w = self.world
        r = self.r * scale
        a = int(255 * alpha)
        if self.mode == "aim" and self.state == ALIVE:
            p = 1 - clamp(self.mode_timer / self.aim_total, 0, 1)
            # dotted telegraph line to the wall
            dx, dy = self.dir
            length = _ray_length(self.x, self.y, dx, dy, w.width, w.height)
            step = 22
            n = int(length / step)
            flick = ctx.reduced_flash or (int(ctx.t * 12) % 2 == 0)
            col = (255, 80, 90)
            for i in range(1, n):
                t = i * step
                g.circle(ctx.surf, (self.x + dx * t, self.y + dy * t), 3.2 if flick else 2.4, col,
                         alpha=int((120 + 120 * p) * alpha))
            jitter = math.sin(self.age * 70) * 2.5 * p
            g.glow(ctx.surf, (self.x, self.y), r * 2.2, col, (0.3 + 0.5 * p) * alpha)
            self._draw_core(ctx, self.x + jitter, self.y, r, a)
            return
        if self.mode == "dash":
            for i in range(1, 4):
                g.circle(ctx.surf, (self.x - self.dir[0] * i * r * 0.7, self.y - self.dir[1] * i * r * 0.7), r * (1 - i * 0.2),
                         self.color, alpha=int(a * (0.4 - i * 0.1)))
        self._draw_core(ctx, self.x, self.y, r, a)
        if self.mode == "dizzy":
            _dizzy_stars(ctx, self.x, self.y, r, self.age, alpha)

    def _draw_core(self, ctx, x, y, r, a):
        g = ctx.gfx
        g.glow(ctx.surf, (x, y), r * 1.9, self.color, 0.35 * a / 255)
        g.circle(ctx.surf, (x, y), r, self.color, alpha=a)
        ang = math.atan2(self.dir[1], self.dir[0]) if self.mode in ("aim", "dash") else math.atan2(self.vy, self.vx)
        g.triangle(ctx.surf, (x + math.cos(ang) * r * 0.1, y + math.sin(ang) * r * 0.1), r * 0.45, ang, (255, 236, 220), alpha=a)
        g.circle(ctx.surf, (x, y), r, (255, 200, 170), width=2, alpha=a)


def _ray_length(x, y, dx, dy, w, h):
    ts = []
    if dx > 1e-6:
        ts.append((w - x) / dx)
    elif dx < -1e-6:
        ts.append(-x / dx)
    if dy > 1e-6:
        ts.append((h - y) / dy)
    elif dy < -1e-6:
        ts.append(-y / dy)
    return max(0.0, min(ts)) if ts else 0.0


class Bomber(Enemy):
    kind = "bomber"
    name = "Bomber"
    color = (236, 98, 72)
    description = "Leaves a trail of mines. Armed mines cost a heart if your cursor touches them."
    tip = "Click a mine to defuse it. Popping the Bomber defuses all of its mines."
    base_radius = 34.0
    base_hp = 3
    base_speed = 120.0
    base_points = 80
    base_fuse = 16.0
    cost = 3.5
    avoid = 0.4

    def __init__(self, world, x, y):
        super().__init__(world, x, y)
        self.drop_total = {"easy": 3.6, "medium": 3.0, "hard": 2.6, "nightmare": 2.2}.get(world.diff.key, 3.0)
        self.drop_timer = self.drop_total * world.rng.uniform(0.4, 0.8)

    def think(self, dt):
        w = self.world
        if self.state != ALIVE:
            return
        self.drop_timer -= dt
        if self.drop_timer <= 0:
            self.drop_timer = self.drop_total * w.rng.uniform(0.85, 1.2)
            own = sum(1 for m in w.mines if m.owner is self and not m.done)
            if own < 3 and len(w.mines) < 8 and math.hypot(self.x - w.rx, self.y - w.ry) > 90:
                w.mines.append(Mine(w, self.x, self.y, owner=self))
                w.emit("mine", x=self.x)

    def on_death(self):
        w = self.world
        for m in w.mines:
            if m.owner is self and not m.done:
                m.done = True
                m.defused = True
                w.award_part(self, 5, m.x, m.y, (255, 200, 170))

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        r = self.r * scale
        a = int(255 * alpha)
        g.glow(ctx.surf, (self.x, self.y), r * 1.9, self.color, 0.35 * alpha)
        g.circle(ctx.surf, (self.x, self.y), r, (48, 30, 36), alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r, self.color, width=3, alpha=a)
        g.circle(ctx.surf, (self.x - r * 0.3, self.y - r * 0.3), r * 0.22, (120, 90, 96), alpha=a)
        cx, cy = self.x + r * 0.45, self.y - r * 0.85
        pygame.draw.rect(ctx.surf, (90, 70, 76), (int(cx - 5), int(cy - 2), 10, 8), border_radius=2)
        spark = 0.5 + 0.5 * math.sin(self.age * 30)
        g.glow(ctx.surf, (cx, cy - 6), 16, (255, 200, 80), (0.5 + 0.5 * spark) * alpha)
        g.circle(ctx.surf, (cx, cy - 6), 3.5, (255, 240, 180), alpha=a)
