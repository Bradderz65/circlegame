"""Enemy base class: movement, escape fuse, hit reactions and shared visuals."""

import math

import pygame

from ..util import TAU, angle_diff, clamp, ease_out_back, lerp_color

SPAWNING, ALIVE, DYING, ESCAPING, GONE = range(5)

SPAWN_TIME = 0.42
DEATH_TIME = 0.26
ESCAPE_TIME = 0.5

# movement patterns
WANDER, ZIGZAG, ORBIT, SERPENT, EVASIVE = "wander", "zigzag", "orbit", "serpent", "evasive"

FUSE_WARN = (255, 196, 92)
FUSE_DANGER = (255, 76, 104)
SHIELD_COLOR = (110, 240, 210)

# Click results
MISS, HIT, KILL, BLOCKED = "miss", "hit", "kill", "blocked"


class DrawCtx:
    __slots__ = ("surf", "gfx", "t", "reduced_flash", "world")

    def __init__(self, surf, gfx, t, reduced_flash=False, world=None):
        self.surf = surf
        self.gfx = gfx
        self.t = t
        self.reduced_flash = reduced_flash
        self.world = world


class Enemy:
    kind = "normal"
    name = "Normal"
    description = "A basic circle. Pop it before its timer ring runs out."
    tip = ""
    color = (255, 86, 110)
    base_radius = 34.0
    base_hp = 1
    base_speed = 150.0
    base_points = 10
    base_fuse = 9.0
    cost = 1.0
    avoid = 0.3            # cursor avoidance strength (0 = ignores the cursor)
    knockback = 1.0        # 0 = immovable
    shieldable = True
    boss = False
    counts = True          # counts towards "enemies remaining"
    collides = True        # takes part in soft body separation
    show_fuse = True
    uses_patterns = True
    size_varies = True
    hit_sound = "hit"
    top_margin = 0.0        # extra space kept clear at the top of the arena

    def __init__(self, world, x, y):
        self.world = world
        self.id = world.next_id()
        self.x = float(x)
        self.y = float(y)
        rng = world.rng
        scale = 1.0
        if self.size_varies and world.wave >= 8:
            roll = rng.random()
            scale = 0.85 if roll < 0.2 else 1.15 if roll < 0.4 else 1.0
        self.r = self.base_radius * scale
        self.max_hp = world.scale_hp(self.base_hp)
        self.hp = self.max_hp
        self.speed = self.base_speed * world.speed_mult()
        self.value = int(round(self.base_points * (1 + 0.3 * max(0, self.max_hp - self.base_hp))))
        self.fuse_total = self.base_fuse * world.fuse_mult() + 0.8 * max(0, self.max_hp - self.base_hp)
        self.fuse_left = self.fuse_total
        self.heading = rng.uniform(0, TAU)
        self.vx = math.cos(self.heading) * self.speed * 0.4
        self.vy = math.sin(self.heading) * self.speed * 0.4
        self.turn = 0.0
        self.turn_timer = 0.0
        self.pattern = world.pick_pattern() if self.uses_patterns else WANDER
        self.seed_phase = rng.uniform(0, TAU)
        self.state = SPAWNING
        self.age = 0.0
        self.timer = 0.0
        self.flash = 0.0
        self.shielded = False
        self.threat = self.cost

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------
    @property
    def active(self):
        return self.state in (SPAWNING, ALIVE)

    @property
    def gone(self):
        return self.state == GONE

    def hittable(self):
        return self.state == ALIVE or (self.state == SPAWNING and self.age > 0.15)

    def fuse_fraction(self):
        return clamp(self.fuse_left / self.fuse_total, 0.0, 1.0) if self.fuse_total > 0 else 1.0

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------
    def update(self, dt):
        self.age += dt
        if self.flash > 0:
            self.flash = max(0.0, self.flash - dt)
        st = self.state
        if st == SPAWNING:
            if self.age >= SPAWN_TIME:
                self.state = ALIVE
            self.think(dt)
            self.move(dt)
        elif st == ALIVE:
            if self.fuse_total > 0 and self.fuse_ticks():
                self.fuse_left -= dt
                if self.fuse_left <= 0:
                    self.fuse_left = 0
                    self.escape()
                    return
            self.think(dt)
            self.move(dt)
        elif st in (DYING, ESCAPING):
            self.timer -= dt
            if self.timer <= 0:
                self.state = GONE

    def fuse_ticks(self):
        return True

    def think(self, dt):
        """Per-type behaviour (timers, attacks). Movement lives in ``move``."""

    def move(self, dt):
        self.steer(dt)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def steer(self, dt, speed=None, avoid=None):
        w = self.world
        rng = w.rng
        spd = self.speed if speed is None else speed
        pattern = self.pattern

        self.turn_timer -= dt
        if self.turn_timer <= 0:
            if pattern == ZIGZAG:
                self.heading += (1 if rng.random() < 0.5 else -1) * rng.uniform(1.0, 1.9)
                self.turn = 0.0
                self.turn_timer = rng.uniform(0.35, 0.8)
            elif pattern == ORBIT:
                if self.turn == 0.0 or rng.random() < 0.25:
                    self.turn = (1 if rng.random() < 0.5 else -1) * rng.uniform(1.5, 2.5)
                self.turn_timer = rng.uniform(1.5, 3.5)
            else:
                self.turn = rng.uniform(-1.4, 1.4)
                self.turn_timer = rng.uniform(0.5, 1.5)
        self.heading += self.turn * dt

        h = self.heading
        if pattern == SERPENT:
            h += math.sin(self.age * 4.2 + self.seed_phase) * 0.85
        dx = math.cos(h) * spd
        dy = math.sin(h) * spd

        # dodge the reticle
        a = (self.avoid if avoid is None else avoid) * w.diff.avoid
        if a > 0:
            rad = 165.0 if pattern == EVASIVE else 130.0
            if pattern == EVASIVE:
                a *= 1.6
            rx = self.x - w.rx
            ry = self.y - w.ry
            d2 = rx * rx + ry * ry
            if 1.0 < d2 < rad * rad:
                d = math.sqrt(d2)
                f = (1.0 - d / rad) * a * spd * 1.5
                dx += rx / d * f
                dy += ry / d * f
                if pattern == EVASIVE:
                    # sidestep when the cursor lunges at us
                    approach_speed = -(w.cursor_vx * rx + w.cursor_vy * ry) / d
                    if approach_speed > 500:
                        side = 1 if (self.id % 2) else -1
                        dx += -ry / d * spd * 1.3 * side
                        dy += rx / d * spd * 1.3 * side

        # keep clear of the walls
        m = 70.0 + self.r
        near_wall = False
        W, H = w.width, w.height
        top = self.top_margin
        if self.x < m:
            dx += (m - self.x) / m * spd * 1.6
            near_wall = True
        elif self.x > W - m:
            dx -= (self.x - (W - m)) / m * spd * 1.6
            near_wall = True
        if self.y < top + m:
            dy += (top + m - self.y) / m * spd * 1.6
            near_wall = True
        elif self.y > H - m:
            dy -= (self.y - (H - m)) / m * spd * 1.6
            near_wall = True
        if near_wall:
            target = math.atan2(dy, dx)
            self.heading += angle_diff(self.heading, target) * min(1.0, 3.0 * dt)

        k = 1.0 - math.exp(-6.0 * dt)
        self.vx += (dx - self.vx) * k
        self.vy += (dy - self.vy) * k
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.keep_inside()

    def keep_inside(self):
        w = self.world
        r = self.r
        if self.x < r:
            self.x = r
            self.vx = abs(self.vx)
            self.heading = math.atan2(self.vy, self.vx)
        elif self.x > w.width - r:
            self.x = w.width - r
            self.vx = -abs(self.vx)
            self.heading = math.atan2(self.vy, self.vx)
        if self.y < r + self.top_margin:
            self.y = r + self.top_margin
            self.vy = abs(self.vy)
            self.heading = math.atan2(self.vy, self.vx)
        elif self.y > w.height - r:
            self.y = w.height - r
            self.vy = -abs(self.vy)
            self.heading = math.atan2(self.vy, self.vx)

    def push_from(self, px, py, strength=260.0):
        if self.knockback <= 0:
            return
        dx = self.x - px
        dy = self.y - py
        d = math.hypot(dx, dy) or 1.0
        self.vx += dx / d * strength * self.knockback
        self.vy += dy / d * strength * self.knockback

    # ------------------------------------------------------------------
    # Hit testing & damage
    # ------------------------------------------------------------------
    def contains(self, px, py, pad=0.0):
        rr = self.r + pad
        dx = self.x - px
        dy = self.y - py
        return dx * dx + dy * dy <= rr * rr

    def distance_score(self, px, py):
        """Lower = better click target when several overlap."""
        return math.hypot(self.x - px, self.y - py) / max(4.0, self.r)

    def can_damage(self, px, py):
        return not self.shielded

    def take_hit(self, damage, px, py):
        """Apply a click. Returns HIT, KILL or BLOCKED."""
        if self.shielded:
            return BLOCKED
        self.hp -= damage
        self.flash = 0.09
        if self.hp <= 0:
            self.die()
            return KILL
        self.push_from(px, py)
        self.on_damaged()
        return HIT

    def on_damaged(self):
        pass

    def nova_hit(self, damage):
        """Damage from a Nova power-up: ignores shields, phases and armour rules."""
        if not self.active:
            return None
        self.hp -= damage
        self.flash = 0.09
        if self.hp <= 0:
            self.die()
            return KILL
        self.on_damaged()
        return HIT

    def die(self):
        if self.state in (DYING, ESCAPING, GONE):
            return
        self.state = DYING
        self.timer = DEATH_TIME
        self.on_death()

    def on_death(self):
        pass

    def escape(self, silent=False):
        """Leave the arena. Costs the player a heart unless ``silent``."""
        if self.state not in (SPAWNING, ALIVE):
            return
        self.state = ESCAPING
        self.timer = ESCAPE_TIME
        if not silent:
            self.world.on_escape(self)

    def vanish(self):
        """Remove without reward or penalty (end of wave clean-up, nova on bosses...)."""
        if self.state in (SPAWNING, ALIVE):
            self.state = DYING
            self.timer = DEATH_TIME

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def anim(self):
        """(scale, alpha 0..1) for spawn / death / escape animations."""
        st = self.state
        if st == SPAWNING:
            p = clamp(self.age / SPAWN_TIME, 0.0, 1.0)
            return ease_out_back(p), min(1.0, p * 3.0)
        if st == DYING:
            p = 1.0 - clamp(self.timer / DEATH_TIME, 0.0, 1.0)
            return 1.0 + 0.3 * p, 1.0 - p
        if st == ESCAPING:
            p = 1.0 - clamp(self.timer / ESCAPE_TIME, 0.0, 1.0)
            return max(0.0, 1.0 - p * p), 1.0
        return 1.0, 1.0

    def draw(self, ctx):
        if self.state == GONE:
            return
        scale, alpha = self.anim()
        if scale <= 0.02 or alpha <= 0.01:
            return
        if scale != 1.0:
            scale = round(scale * 16) / 16  # a few discrete sizes keep the sprite cache small
        alpha *= self.world.visibility(self)
        self.draw_body(ctx, scale, alpha)
        if self.flash > 0 and self.state in (ALIVE, SPAWNING):
            ctx.gfx.circle(ctx.surf, (self.x, self.y), self.r * scale, (255, 255, 255),
                           alpha=int(200 * (self.flash / 0.09) * alpha))
        if self.state == ESCAPING:
            p = 1.0 - clamp(self.timer / ESCAPE_TIME, 0.0, 1.0)
            ctx.gfx.circle(ctx.surf, (self.x, self.y), self.r * (1 + p * 1.2), FUSE_DANGER, width=3,
                           alpha=int(220 * (1 - p)))
        if self.state == ALIVE:
            self.draw_overlays(ctx, alpha)

    def draw_body(self, ctx, scale, alpha):
        r = self.r * scale
        g = ctx.gfx
        a = int(255 * alpha)
        g.glow(ctx.surf, (self.x, self.y), r * 1.9, self.color, 0.35 * alpha)
        g.circle(ctx.surf, (self.x, self.y), r, self.color, alpha=a)
        g.circle(ctx.surf, (self.x, self.y), r * 0.62, lerp_color(self.color, (255, 255, 255), 0.25), alpha=int(a * 0.5))
        g.circle(ctx.surf, (self.x, self.y), r, lerp_color(self.color, (255, 255, 255), 0.55), width=2, alpha=a)

    def draw_overlays(self, ctx, alpha):
        g = ctx.gfx
        extra = 0.0
        if self.show_fuse and self.fuse_total > 0:
            frac = self.fuse_fraction()
            if frac < 0.6:
                danger = frac < 0.25
                col = FUSE_DANGER if danger else lerp_color(FUSE_DANGER, FUSE_WARN, (frac - 0.25) / 0.35)
                a = 255
                if danger and not ctx.reduced_flash:
                    a = int(150 + 105 * (0.5 + 0.5 * math.sin(ctx.t * 18)))
                count = int(clamp(self.r * 0.62, 14, 30))
                g.arc_ticks(ctx.surf, (self.x, self.y), self.r + 9, frac, col, count=count,
                            dot_r=2.3, alpha=int(a * alpha), dim_color=(70, 78, 110))
                extra = 6.0
        if self.max_hp > 1 and not self.boss:
            self.draw_hp(ctx, alpha, extra)
        if self.shielded:
            g.circle(ctx.surf, (self.x, self.y), self.r + 12, SHIELD_COLOR, alpha=int(34 * alpha))
            g.circle(ctx.surf, (self.x, self.y), self.r + 12, SHIELD_COLOR, width=2.5,
                     alpha=int((150 + 60 * math.sin(ctx.t * 6)) * alpha))

    def draw_hp(self, ctx, alpha, extra=0.0):
        g = ctx.gfx
        y = self.y + self.r + 11 + extra
        if self.max_hp <= 8:
            spacing = 9
            x0 = self.x - (self.max_hp - 1) * spacing / 2
            for i in range(self.max_hp):
                on = i < self.hp
                g.circle(ctx.surf, (x0 + i * spacing, y), 3.1 if on else 2.4,
                         (240, 244, 255) if on else (80, 88, 120), alpha=int(230 * alpha))
        else:
            w = max(40, self.r * 1.6)
            x = self.x - w / 2
            frac = clamp(self.hp / self.max_hp, 0, 1)
            pygame.draw.rect(ctx.surf, (40, 46, 70), (int(x), int(y - 2), int(w), 5), border_radius=2)
            pygame.draw.rect(ctx.surf, lerp_color(FUSE_DANGER, (120, 240, 170), frac),
                             (int(x), int(y - 2), max(2, int(w * frac)), 5), border_radius=2)
