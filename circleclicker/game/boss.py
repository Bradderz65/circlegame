"""The Overseer - a multi-phase boss that appears every tenth wave."""

import math

import pygame

from ..util import TAU, clamp, lerp_color
from .entities import ALIVE, BLOCKED, Enemy
from .hazards import Cage, Shard

PHASES = (
    # (open time, closed time, summon every, volley every, cage every, speed mult)
    (2.4, 1.5, 6.5, None, None, 1.0),
    (1.9, 1.3, 7.5, 4.2, None, 1.2),
    (1.5, 1.0, 8.5, 3.2, 7.0, 1.6),
)


class Overseer(Enemy):
    kind = "overseer"
    name = "The Overseer"
    color = (255, 70, 124)
    description = "A boss that arrives every tenth wave. It can only be hurt through its eye, and only while the eye is open."
    tip = "It summons help and gets angrier as it weakens. Keep an eye on the eye."
    base_radius = 92.0
    base_hp = 45
    base_speed = 70.0
    base_points = 2000
    base_fuse = 0.0
    cost = 0.0
    avoid = 0.0
    knockback = 0.0
    boss = True
    shieldable = False
    show_fuse = False
    uses_patterns = False
    size_varies = False
    hit_sound = "heavy"
    eye_radius = 36.0
    top_margin = 110.0  # stay clear of the boss health bar

    def __init__(self, world, x, y, number=1):
        super().__init__(world, x, y)
        self.number = number
        # bosses scale with difficulty more gently than regular enemies
        hp_mult = 1.0 + (world.diff.hp - 1.0) * 0.5
        self.max_hp = self.hp = max(10, int(round((42 + 18 * (number - 1)) * hp_mult)))
        self.value = self.base_points * number
        self.fuse_total = 0.0
        self.fuse_left = 0.0
        self.phase_index = 0
        self.eye_open = True
        self.eye_timer = PHASES[0][0]
        self.eye_amount = 1.0
        self.summon_timer = 3.0
        self.volley_timer = 3.0
        self.cage_timer = 4.0
        self.plate_rot = 0.0

    def fuse_ticks(self):
        return False

    @property
    def phase(self):
        return PHASES[self.phase_index]

    def think(self, dt):
        w = self.world
        self.plate_rot += dt * (0.3 + 0.25 * self.phase_index)
        # eye rhythm
        self.eye_timer -= dt
        if self.eye_timer <= 0:
            self.eye_open = not self.eye_open
            self.eye_timer = self.phase[0] if self.eye_open else self.phase[1]
        target = 1.0 if self.eye_open else 0.0
        self.eye_amount += (target - self.eye_amount) * (1 - math.exp(-14 * dt))
        if self.state != ALIVE:
            return
        _, _, summon_every, volley_every, cage_every, _ = self.phase
        self.summon_timer -= dt
        if self.summon_timer <= 0:
            self.summon_timer = summon_every
            w.boss_summon(self)
        if volley_every:
            self.volley_timer -= dt
            if self.volley_timer <= 0:
                self.volley_timer = volley_every
                self._volley()
        if cage_every:
            self.cage_timer -= dt
            if self.cage_timer <= 0:
                self.cage_timer = cage_every
                if w.count_cages() < 2 and w.jail is None:
                    ang = math.atan2(w.ry - self.y, w.rx - self.x)
                    w.add_projectile(Cage(w, self.x, self.y, ang, 320 * w.diff.projectile))
                    w.emit("cage", x=self.x)

    def _volley(self):
        w = self.world
        base = math.atan2(w.ry - self.y, w.rx - self.x)
        n = 5 if self.phase_index == 1 else 7
        spread = 0.95
        for i in range(n):
            ang = base - spread / 2 + spread * i / (n - 1)
            w.add_projectile(Shard(w, self.x + math.cos(ang) * self.r, self.y + math.sin(ang) * self.r, ang,
                                   330 * w.diff.projectile))
        w.emit("shoot", x=self.x)

    def move(self, dt):
        self.steer(dt, speed=self.speed * self.phase[5], avoid=0.0)

    def _eye_hit(self, px, py, pad):
        return math.hypot(px - self.x, py - self.y) <= self.eye_radius + 4 + pad

    def can_damage(self, px, py):
        return self.eye_open and self.eye_amount > 0.5 and self._eye_hit(px, py, self.world.click_pad)

    def take_hit(self, damage, px, py):
        if not self.can_damage(px, py):
            return BLOCKED
        result = super().take_hit(damage, px, py)
        self._check_phase()
        return result

    def nova_hit(self, damage):
        result = super().nova_hit(damage)
        self._check_phase()
        return result

    def _check_phase(self):
        frac = self.hp / self.max_hp
        new_phase = 0 if frac > 0.66 else 1 if frac > 0.33 else 2
        if new_phase > self.phase_index and self.hp > 0:
            self.phase_index = new_phase
            self.eye_open = False
            self.eye_timer = 1.2
            self.world.boss_phase(self)

    def draw_body(self, ctx, scale, alpha):
        g = ctx.gfx
        w = self.world
        r = self.r * scale
        a = int(255 * alpha)
        rage = self.phase_index / 2
        rim = lerp_color(self.color, (255, 150, 60), rage)
        pulse = 0.5 + 0.5 * math.sin(self.age * (2 + 3 * rage))
        g.glow(ctx.surf, (self.x, self.y), r * 2.0, rim, (0.4 + 0.3 * pulse) * alpha)
        g.circle(ctx.surf, (self.x, self.y), r, (34, 14, 30), alpha=a)
        # armour plates
        for i in range(10):
            ang = self.plate_rot + i * TAU / 10
            px = self.x + math.cos(ang) * r * 0.86
            py = self.y + math.sin(ang) * r * 0.86
            g.polygon(ctx.surf, (px, py), 4, r * 0.16, ang, lerp_color(rim, (60, 20, 40), 0.35), alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r, rim, width=3, alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r * 0.62, (58, 20, 44), alpha=a)
        # the eye
        er = self.eye_radius * scale
        open_amt = self.eye_amount
        if open_amt > 0.05:
            g.circle(ctx.surf, (self.x, self.y), er * (0.3 + 0.7 * open_amt), (250, 240, 244), alpha=a)
            dx = clamp((w.rx - self.x) / 500, -1, 1) * er * 0.4
            dy = clamp((w.ry - self.y) / 500, -1, 1) * er * 0.4
            g.circle(ctx.surf, (self.x + dx, self.y + dy), er * 0.42 * open_amt, rim, alpha=a)
            g.circle(ctx.surf, (self.x + dx, self.y + dy), er * 0.18 * open_amt, (20, 8, 16), alpha=a)
            if self.eye_open:
                g.circle(ctx.surf, (self.x, self.y), er + 5, (255, 255, 255), width=2, alpha=int(120 * pulse * alpha))
        if open_amt < 0.95:
            lid = int(3 + 3 * (1 - open_amt))
            pygame.draw.line(ctx.surf, rim, (int(self.x - er), int(self.y)), (int(self.x + er), int(self.y)), lid)
