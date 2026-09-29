"""The game world: owns every entity and all the rules of a run.

The world is pure simulation - it never touches the display or the mixer.
It reports what happened through ``events`` (a list of (name, data) tuples)
which the play scene turns into sounds and UI.
"""

import math
import random

from .. import config
from ..util import clamp
from . import catalog
from . import difficulty as D
from .director import Director
from .effects import Effects
from .entities import BLOCKED, EVASIVE, GONE, HIT, KILL, MISS, ORBIT, SERPENT, WANDER, ZIGZAG
from .hazards import Cage, Shard, Sweeper
from .modifiers import NONE, Loadout
from .pickups import FREEZE, FRENZY, HEART, KEY, NOVA, Pickup

COMBO_TIERS = ((0, 1), (10, 2), (30, 3), (60, 4), (120, 5))
COMBO_WINDOW = 3.2
IFRAMES = 1.3
BLIND_TIME = 1.5
JAIL_TIME = 2.6
GRAB_TIME = 3.6
GRACE_FUSE = 2.0   # losing a heart pushes every enemy timer back this much...
GRACE_HOLD = 2.0   # ...and holds the next spawn, so one slip doesn't snowball
BOSS_ESCORT_FUSE = 1.8


def combo_multiplier(combo):
    mult = 1
    for threshold, m in COMBO_TIERS:
        if combo >= threshold:
            mult = m
    return mult


def combo_tier(combo):
    tier = 0
    for i, (threshold, _) in enumerate(COMBO_TIERS):
        if combo >= threshold:
            tier = i
    return tier


class World:
    def __init__(self, difficulty=D.MEDIUM, mode=D.ENDLESS, seed=None, loadout=None, mods=NONE,
                 time_limit=0, disable_pipes=False, disable_spinners=False, sandbox_wave=10):
        self.diff = difficulty
        self.mode = mode
        self.sandbox = mode == D.SANDBOX
        self.timed = mode == D.TIMED
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.rng = random.Random(self.seed)
        self.mods = mods or NONE
        self.loadout = loadout or Loadout()
        self.width = config.WIDTH
        self.height = config.HEIGHT
        self._disable = {"pipes": disable_pipes, "spinners": disable_spinners}
        self._ids = 0

        # player
        self.max_hearts = (self.mods.hearts if self.mods.hearts is not None else difficulty.hearts) + (
            0 if self.mods.hearts is not None else self.loadout.bonus_hearts)
        self.hearts = self.max_hearts
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.combo_timer = 0.0
        self.clicks = 0
        self.hits = 0
        self.misses = 0
        self.kills = 0
        self.escapes = 0
        self.keys_earned = 0
        self.bosses_defeated = 0
        self.invuln = 0.0
        self.wave_damage = 0
        self.combo_saver_used = False
        self.over = False
        self.over_reason = ""
        self.photo = False  # thumbnails: skip big auras
        self.ranked = not self.sandbox
        self.assists = []
        if self.loadout.aim_assist:
            self.assists.append("aim")
        if disable_pipes:
            self.assists.append("no_pipes")
        if disable_spinners:
            self.assists.append("no_spinners")
        self.luck = 1.5 if self.loadout.lucky else 1.0
        self.powerup_scale = 1.5 if self.loadout.overcharge else 1.0

        # reticle (the in-game cursor)
        self.mx = self.width / 2
        self.my = self.height / 2
        self.rx = self.mx
        self.ry = self.my
        self._last_mouse = None
        self.cursor_vx = 0.0
        self.cursor_vy = 0.0
        self.blind = 0.0
        self.jail = None
        self.grabbed_by = None
        self.grab_left = 0.0
        self.grab_escape = 0.0
        self.warp_to = None          # the scene moves the OS cursor here after a grab/jail
        self.click_pad = 0.0

        # entities
        self.enemies = []
        self.flocks = []
        self.projectiles = []
        self.mines = []
        self.hazards = []
        self.pickups = []
        self.boss = None
        self.boss_count = 0
        self.fx = Effects(random.Random(self.seed + 7919))  # visuals never consume gameplay randomness
        self.events = []

        # power-ups
        self.freeze = 0.0
        self.frenzy = 0.0
        self.pity = 0.0

        # time
        self.t = 0.0
        self.time_limit = float(time_limit) if self.timed else 0.0
        self.time_left = self.time_limit
        self._last_warn_second = None

        self.wave = sandbox_wave if self.sandbox else 0
        self.director = Director(self)
        self.new_kinds_seen = []

    # ------------------------------------------------------------------
    # Setup / helpers used by entities
    # ------------------------------------------------------------------
    def start(self):
        if not self.sandbox:
            self.director.begin_wave(1)

    def next_id(self):
        self._ids += 1
        return self._ids

    def settings_disable(self, what):
        return self._disable.get(what, False)

    def emit(self, name, **data):
        self.events.append((name, data))

    def speed_mult(self):
        return self.diff.speed * self.mods.speed * (1.0 + min(0.55, 0.022 * max(0, self.wave - 1)))

    def fuse_mult(self):
        return self.diff.fuse * max(0.72, 1.0 - 0.008 * max(0, self.wave - 1))

    def scale_hp(self, base):
        if base <= 1:
            return 2 if self.wave >= 25 else 1
        hp = max(1, int(round(base * self.diff.hp)))
        if self.wave > 20:
            hp += (self.wave - 13) // 8
        return hp

    def pick_pattern(self):
        n = self.wave
        rng = self.rng
        if n < 3:
            pool = (WANDER, WANDER, WANDER, ZIGZAG)
        elif n < 6:
            pool = (WANDER, WANDER, ZIGZAG, ORBIT, SERPENT)
        elif n < 10:
            pool = (WANDER, ZIGZAG, ORBIT, SERPENT, SERPENT)
        else:
            pool = (WANDER, ZIGZAG, ORBIT, SERPENT, EVASIVE) + ((EVASIVE, ZIGZAG) if n >= 14 else ())
        return rng.choice(pool)

    def random_point(self, margin=60.0, away_from=None, min_dist=0.0, avoid_enemies=True, tries=24):
        rng = self.rng
        best = None
        best_score = -1e9
        top = margin + 40  # leave room under the HUD
        for _ in range(tries):
            x = rng.uniform(margin, self.width - margin)
            y = rng.uniform(top, self.height - margin)
            score = 0.0
            if away_from is not None:
                d = math.hypot(x - away_from[0], y - away_from[1])
                score += min(d, min_dist * 1.5) - (1000 if d < min_dist else 0)
            if avoid_enemies:
                near = min((math.hypot(x - e.x, y - e.y) - e.r for e in self.enemies if e.active), default=400)
                score += min(near, 150) - (600 if near < 30 else 0)
            if score > best_score:
                best, best_score = (x, y), score
                if (away_from is None or math.hypot(x - away_from[0], y - away_from[1]) >= min_dist) and (
                        not avoid_enemies or score > 100):
                    break
        return best

    def visibility(self, enemy):
        if not self.mods.fog or enemy.boss:
            return 1.0
        d = math.hypot(enemy.x - self.rx, enemy.y - self.ry)
        return clamp(1.25 - d / 380.0, 0.16, 1.0)

    def status_locked(self):
        return self.blind > 0 or self.jail is not None or self.grabbed_by is not None

    def count_cages(self):
        return sum(1 for p in self.projectiles if isinstance(p, Cage))

    def jail_duration(self):
        return JAIL_TIME * self.diff.status

    @property
    def aim_assist_active(self):
        return self.loadout.aim_assist

    @property
    def combo_mult(self):
        return combo_multiplier(self.combo)

    @property
    def accuracy(self):
        total = self.hits + self.misses
        return self.hits / total if total else 0.0

    @property
    def phase(self):
        return self.director.phase

    @property
    def enemies_remaining(self):
        return sum(1 for e in self.enemies if e.counts and e.active)

    # ------------------------------------------------------------------
    # Spawning
    # ------------------------------------------------------------------
    def add_enemy(self, enemy):
        boss = self.boss
        if boss is not None and boss.active and not enemy.boss and enemy.fuse_total > 0:
            # your attention is on the boss - its escorts give you longer
            enemy.fuse_total *= BOSS_ESCORT_FUSE
            enemy.fuse_left = enemy.fuse_total
        self.enemies.append(enemy)
        if enemy.kind not in self.new_kinds_seen:
            self.new_kinds_seen.append(enemy.kind)

    def spawn_kind(self, kind, x=None, y=None):
        if x is None:
            margin = 90 if kind != "supertank" else 120
            x, y = self.random_point(margin=margin, away_from=(self.rx, self.ry), min_dist=260)
        created = catalog.create(self, kind, x, y)
        for e in created:
            self.add_enemy(e)
        if created:
            self.emit("spawn", kind=kind, x=x)
        return created

    def add_projectile(self, p):
        self.projectiles.append(p)

    def spawn_sweeper(self, warn=1.3):
        self.hazards.append(Sweeper(self, warn_time=warn))
        self.emit("pipe_warning")

    def boss_summon(self, boss):
        rng = self.rng
        pool = [k for k in ("normal", "fast", "small", "teleporter", "ghost") if self.director.unlocks.get(k, 99) <= self.wave]
        alive = sum(1 for e in self.enemies if e.active and not e.boss)
        count = 2 if alive < 4 else 1 if alive < 7 else 0
        for i in range(count):
            ang = rng.uniform(0, math.tau)
            x = clamp(boss.x + math.cos(ang) * (boss.r + 50), 60, self.width - 60)
            y = clamp(boss.y + math.sin(ang) * (boss.r + 50), 100, self.height - 60)
            self.spawn_kind(rng.choice(pool or ["normal"]), x, y)
        self.fx.ring(boss.x, boss.y, boss.r, boss.r * 1.8, boss.color, life=0.5)

    def boss_phase(self, boss):
        self.fx.add_shake(10)
        self.fx.ring(boss.x, boss.y, boss.r, boss.r * 3, (255, 150, 90), life=0.7, width=5)
        self.fx.text(boss.x, boss.y - boss.r - 20, "ENRAGED", (255, 150, 90), size=34, life=1.4)
        self.emit("boss_phase", phase=boss.phase_index)

    def drop_key(self, x, y):
        if self.sandbox:
            return
        self.pickups.append(Pickup(self, KEY, x, y, life=8.0))
        self.emit("pickup_spawn", kind=KEY)

    # ------------------------------------------------------------------
    # Player input
    # ------------------------------------------------------------------
    def set_mouse(self, x, y):
        self.mx = clamp(float(x), 0.0, self.width)
        self.my = clamp(float(y), 0.0, self.height)

    def mouse_warped(self, x, y):
        """Called by the scene after it moves the OS cursor."""
        self.mx, self.my = float(x), float(y)
        self._last_mouse = (self.mx, self.my)

    def click(self):
        """Handle a left click at the reticle."""
        if self.over or self.director.phase == "idle" and not self.sandbox:
            return None
        if self.grabbed_by is not None:
            self.grab_escape += 0.2
            self.emit("struggle")
            return None
        if self.blind > 0:
            self.emit("blinded_click")
            return None
        px, py = self.rx, self.ry
        self.clicks += 1
        pad = self.loadout.assist_radius if self.loadout.aim_assist else 0.0
        self.click_pad = pad

        # pickups first: small, valuable and short-lived
        for p in self.pickups:
            if not p.taken and p.contains(px, py, pad):
                self._collect(p)
                return "pickup"

        # then mines (defuse)
        for m in self.mines:
            if m.contains(px, py, pad * 0.5):
                m.done = True
                m.defused = True
                self.hits += 1
                self._bump_combo()
                self.award_part(None, 10, m.x, m.y, (255, 200, 170))
                self.fx.sparks(m.x, m.y, m.color, 8)
                self.emit("defuse", x=m.x)
                return HIT

        candidates = []
        for e in self.enemies:
            if e.hittable() and e.contains(px, py, pad):
                candidates.append((e.distance_score(px, py), e))
        if not candidates:
            self._miss(px, py)
            return MISS
        candidates.sort(key=lambda c: c[0])
        target = None
        for _, e in candidates:
            if e.can_damage(px, py):
                target = e
                break
        if target is None:
            self.fx.sparks(px, py, (200, 230, 255), 5)
            self.emit("blocked", x=px)
            return BLOCKED
        damage = 2 if self.loadout.double_damage else 1
        result = target.take_hit(damage, px, py)
        if result == BLOCKED:
            self.fx.sparks(px, py, (200, 230, 255), 5)
            self.emit("blocked", x=px)
            return BLOCKED
        self.hits += 1
        self._bump_combo()
        if result == KILL:
            self._on_kill(target)
        else:
            self.fx.sparks(px, py, target.color, 6)
            self.emit("hit", x=px, kind=target.kind, heavy=target.hit_sound == "heavy")
        return result

    def _miss(self, px, py):
        self.misses += 1
        self.fx.ring(px, py, 4, 22, (150, 160, 200), life=0.22, width=2)
        self.emit("miss", x=px)
        if self.frenzy > 0:
            return
        if self.loadout.combo_saver and not self.combo_saver_used and self.combo > 0:
            self.combo_saver_used = True
            self.fx.text(px, py - 30, "COMBO SHIELD", (130, 214, 255), size=20)
            self.emit("combo_saved")
            return
        self._break_combo()

    def _bump_combo(self):
        old_tier = combo_tier(self.combo)
        self.combo += 1
        self.max_combo = max(self.max_combo, self.combo)
        self.combo_timer = COMBO_WINDOW
        new_tier = combo_tier(self.combo)
        if new_tier > old_tier:
            self.emit("combo_tier", tier=new_tier, mult=combo_multiplier(self.combo))

    def _break_combo(self):
        if self.combo >= 5:
            self.emit("combo_lost", combo=self.combo)
        self.combo = 0
        self.combo_timer = 0.0

    def _points(self, base):
        mult = self.diff.score * self.mods.score * self.combo_mult * (2 if self.frenzy > 0 else 1)
        return max(1, int(round(base * mult)))

    def award_part(self, enemy, base_points, x, y, color):
        pts = self._points(base_points)
        self.score += pts
        self.fx.burst(x, y, color, count=10, speed=220, size=3.5, life=0.4)
        self.fx.text(x, y - 16, f"+{pts}", color, size=20, life=0.6)
        self.emit("part", x=x, points=pts)
        return pts

    def _on_kill(self, enemy, cause="click"):
        mult = getattr(enemy, "reward_multiplier", None)
        base = enemy.value * (mult() if mult else 1.0)
        pts = self._points(base)
        self.score += pts
        self.kills += 1
        size = enemy.r
        self.fx.burst(enemy.x, enemy.y, enemy.color, count=int(clamp(size * 0.6, 12, 40)),
                      speed=180 + size * 5, size=3 + size * 0.08)
        self.fx.ring(enemy.x, enemy.y, size * 0.8, size * 2.0, enemy.color, life=0.35, width=3)
        text_col = (255, 236, 150) if self.combo_mult > 1 or self.frenzy > 0 else (240, 244, 255)
        self.fx.text(enemy.x, enemy.y - size - 8, f"+{pts}", text_col, size=24 if pts < 500 else 32)
        if size > 50:
            self.fx.add_shake(6 if not enemy.boss else 16)
        self.emit("kill", x=enemy.x, kind=enemy.kind, points=pts, tier=min(11, self.combo // 6), boss=enemy.boss)
        if enemy.boss:
            self._on_boss_down(enemy)
        elif not self.sandbox:
            self._maybe_drop(enemy)

    def _on_boss_down(self, boss):
        self.bosses_defeated += 1
        if self.boss is boss:
            self.boss = None
        self.fx.burst(boss.x, boss.y, boss.color, count=80, speed=700, size=6, life=1.2)
        self.fx.burst(boss.x, boss.y, (255, 240, 200), count=40, speed=400, size=4, life=1.0)
        self.fx.ring(boss.x, boss.y, boss.r, boss.r * 5, (255, 220, 180), life=0.9, width=6)
        self.fx.flash((255, 220, 200), 140)
        if not self.sandbox:
            self.keys_earned += 3
            self.emit("keys_awarded", amount=3, reason="Overseer defeated")
        self.emit("boss_down")
        for e in self.enemies:  # minions flee when the boss falls
            if e.active and e is not boss:
                e.vanish()
                self.fx.burst(e.x, e.y, e.color, count=8, speed=160)

    def _maybe_drop(self, enemy):
        rng = self.rng
        if enemy.kind == "supertank" and rng.random() < 0.35 * self.luck:
            self.drop_key(enemy.x, enemy.y)
            return
        if rng.random() < 0.004 * self.luck:
            self.drop_key(enemy.x, enemy.y)
            return
        chance = 0.012 * self.luck + (0.25 if self.pity > 40.0 else 0.0)
        if rng.random() < chance:
            self._spawn_powerup(enemy.x, enemy.y)

    def _spawn_powerup(self, x, y):
        rng = self.rng
        options = [FREEZE, NOVA, FRENZY]
        weights = [2.0, 1.5, 2.0]
        if self.hearts < self.max_hearts:
            options.append(HEART)
            weights.append(3.0 if self.hearts <= 1 else 1.5)
        kind = rng.choices(options, weights=weights)[0]
        self.pickups.append(Pickup(self, kind, x, y, life=8.0))
        self.pity = 0.0
        self.emit("pickup_spawn", kind=kind)

    def _collect(self, p):
        p.taken = True
        self.hits += 1
        self.fx.ring(p.x, p.y, p.radius, p.radius * 2.6, (255, 255, 255), life=0.3, width=2)
        if p.kind == KEY:
            self.keys_earned += 1
            self.fx.text(p.x, p.y - 30, "+1 KEY", (255, 210, 96), size=24)
            self.emit("key", x=p.x)
        elif p.kind == HEART:
            if self.hearts < self.max_hearts:
                self.hearts += 1
                self.fx.text(p.x, p.y - 30, "+1 HEART", (255, 110, 140), size=24)
            else:
                self.score += self._points(250)
            self.emit("heart_gain", x=p.x)
        elif p.kind == FREEZE:
            self.freeze = 4.0 * self.powerup_scale
            self.fx.flash((130, 214, 255), 60)
            self.emit("powerup", kind=FREEZE)
        elif p.kind == FRENZY:
            self.frenzy = 8.0 * self.powerup_scale
            self.emit("powerup", kind=FRENZY)
        elif p.kind == NOVA:
            self._nova(p.x, p.y)
            self.emit("powerup", kind=NOVA)

    def _nova(self, x, y):
        self.fx.ring(x, y, 20, 1400, (255, 236, 150), life=0.6, width=8)
        self.fx.flash((255, 240, 190), 90)
        self.fx.add_shake(8)
        for e in list(self.enemies):
            if not e.active:
                continue
            if e.nova_hit(3 if e.boss else 2) == KILL:
                self._on_kill(e, cause="nova")
        for p in self.projectiles:
            if isinstance(p, Shard):
                p.spent = True
            elif isinstance(p, Cage) and not p.jailed:
                p.life = min(p.life, 0.2)
        for m in self.mines:
            if not m.done:
                m.done = True
                self.award_part(None, 5, m.x, m.y, (255, 200, 170))

    # ------------------------------------------------------------------
    # Status effects on the reticle
    # ------------------------------------------------------------------
    def start_grab(self, grabber):
        if self.grabbed_by is not None or self.jail is not None or self.over:
            return False
        self.grabbed_by = grabber
        self.grab_left = GRAB_TIME * self.diff.status
        self.grab_escape = 0.0
        self._break_combo()
        self.fx.add_shake(5)
        self.emit("grabbed")
        return True

    def release_grab(self):
        g = self.grabbed_by
        if g is None:
            return
        self.grabbed_by = None
        if g.active:
            g.released()
        self.warp_to = (self.rx, self.ry)
        self.emit("freed")

    def _apply_blind(self):
        self.blind = BLIND_TIME * self.diff.status
        self._break_combo()
        self.emit("blinded")

    def _apply_jail(self, cage):
        size = self.rng.uniform(170, 240)
        cage.lock(self.rx, self.ry, size, JAIL_TIME * self.diff.status)
        self.jail = cage
        self._break_combo()
        self.emit("jailed")

    # ------------------------------------------------------------------
    # Damage
    # ------------------------------------------------------------------
    def damage_player(self, cause, x=None, y=None):
        if self.invuln > 0 or self.over:
            return False
        self.invuln = IFRAMES
        self.wave_damage += 1
        self._break_combo()
        self.fx.add_shake(12)
        self.fx.flash((255, 60, 90), 110)
        self.fx.pulse_vignette(1.0)
        if self.sandbox:
            self.emit("damage", cause=cause, x=x)
            return True
        self.hearts -= 1
        self.emit("damage", cause=cause, x=x)
        if self.hearts <= 0:
            self.hearts = 0
            self._game_over("hearts")
            return True
        for e in self.enemies:
            if e.active and e.fuse_total > 0:
                e.fuse_left = min(e.fuse_total, e.fuse_left + GRACE_FUSE)
        for f in self.flocks:
            f.fuse_left = min(f.fuse_total, f.fuse_left + GRACE_FUSE)
        self.director.hold(GRACE_HOLD)
        return True

    def on_escape(self, enemy):
        self.escapes += 1
        self.fx.text(enemy.x, enemy.y - enemy.r - 10, "ESCAPED", (255, 96, 120), size=24)
        self.fx.ring(enemy.x, enemy.y, enemy.r, enemy.r * 2.4, (255, 76, 104), life=0.5, width=4)
        self.emit("escape", x=enemy.x, kind=enemy.kind)
        self.damage_player("escape", enemy.x, enemy.y)

    def explode(self, enemy):
        """A super tank's self-destruct completing."""
        self.fx.burst(enemy.x, enemy.y, (255, 160, 80), count=60, speed=620, size=5, life=0.9)
        self.fx.ring(enemy.x, enemy.y, enemy.r, enemy.r * 4, (255, 180, 90), life=0.7, width=6)
        self.fx.add_shake(16)
        self.emit("explosion", x=enemy.x)
        enemy.vanish()
        self.invuln = 0.0  # the blast always lands
        self.damage_player("explosion", enemy.x, enemy.y)

    def _game_over(self, reason):
        if self.over:
            return
        self.over = True
        self.over_reason = reason
        if self.grabbed_by is not None:
            self.release_grab()
        self.emit("game_over", reason=reason)

    # ------------------------------------------------------------------
    # Wave hooks (called by the director)
    # ------------------------------------------------------------------
    def on_wave_start(self, n, new_kinds, boss=False, elite=False):
        self.wave_damage = 0
        self.combo_saver_used = False
        self.emit("wave_start", wave=n, new=list(new_kinds), boss=boss, elite=elite)

    def on_wave_clear(self, n):
        bonus = int(20 * n * self.diff.score * self.mods.score)
        flawless = self.wave_damage == 0
        if flawless:
            bonus = int(bonus * 1.5)
        self.score += bonus
        keys = 0
        if n % 5 == 0:
            keys = 1
            self.keys_earned += 1
        for h in self.hazards:
            if hasattr(h, "retire"):
                h.retire()
        for p in self.projectiles:
            if isinstance(p, Shard):
                p.spent = True
            elif isinstance(p, Cage) and not p.jailed:
                p.life = min(p.life, 0.2)
        for m in self.mines:
            m.done = True
        self.emit("wave_clear", wave=n, bonus=bonus, flawless=flawless, keys=keys)

    def skip_wave(self):
        """Debug: jump to the next wave. Marks the run as unranked."""
        if self.sandbox:
            return
        self.ranked = False
        for e in self.enemies:
            e.vanish()
        self.director.budget = 0.0
        self.director.queue.clear()
        self.director.boss_pending = False
        self.director.rush_at = None
        self.director.rush_left = 0
        self.boss = None
        self.director.phase = "clear"
        self.director.timer = 0.1
        self.emit("skipped")

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------
    def update(self, dt):
        if dt <= 0:
            return
        self.t += dt
        self._update_reticle(dt)
        if self.over:
            # the world keeps animating (slow-mo handled by the scene) but no rules run
            self._update_entities(dt, rules=False)
            self.fx.update(dt)
            return

        self.invuln = max(0.0, self.invuln - dt)
        self.blind = max(0.0, self.blind - dt)
        self.freeze = max(0.0, self.freeze - dt)
        self.frenzy = max(0.0, self.frenzy - dt)
        if self.director.phase == "active":
            self.pity += dt
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self._break_combo()

        if self.timed:
            self.time_left = max(0.0, self.time_left - dt)
            sec = int(math.ceil(self.time_left))
            if sec <= 10 and sec != self._last_warn_second and sec > 0:
                self._last_warn_second = sec
                self.emit("time_tick", seconds=sec)
            if self.time_left <= 0:
                self._game_over("time")

        if not self.sandbox:
            self.director.update(dt)
        self._update_entities(dt, rules=True)
        self.fx.update(dt)

    def _update_reticle(self, dt):
        if self._last_mouse is None:
            self._last_mouse = (self.mx, self.my)
        dx = self.mx - self._last_mouse[0]
        dy = self.my - self._last_mouse[1]
        self._last_mouse = (self.mx, self.my)
        k = 1.0 - math.exp(-18.0 * dt)
        self.cursor_vx += (dx / dt - self.cursor_vx) * k
        self.cursor_vy += (dy / dt - self.cursor_vy) * k

        g = self.grabbed_by
        if g is not None:
            if not g.active:
                self.release_grab()
            else:
                self.grab_escape += math.hypot(dx, dy) / 900.0
                self.grab_left -= dt
                self.rx, self.ry = g.x, g.y
                if self.grab_escape >= 1.0 or self.grab_left <= 0:
                    self.release_grab()
                return
        if self.jail is not None:
            if not self.jail.holding:
                self.jail = None
                self.warp_to = (self.rx, self.ry)
                self.emit("unjailed")
            else:
                x0, y0, x1, y1 = self.jail.bounds()
                self.rx = clamp(self.mx, x0, x1)
                self.ry = clamp(self.my, y0, y1)
                return
        self.rx, self.ry = self.mx, self.my

    def _update_entities(self, dt, rules=True):
        edt = dt * (0.3 if self.freeze > 0 else 1.0)
        hdt = dt * (0.5 if self.freeze > 0 else 1.0)

        for f in self.flocks:
            f.update(edt)
        if self.flocks:
            self.flocks = [f for f in self.flocks if f.alive]

        guardians = [e for e in self.enemies if e.kind == "guardian" and e.active]
        for e in self.enemies:
            if e.shieldable and guardians:
                sh = False
                for g in guardians:
                    reach = g.shield_radius + e.r * 0.5
                    if (e.x - g.x) ** 2 + (e.y - g.y) ** 2 <= reach * reach:
                        sh = True
                        break
                e.shielded = sh
            else:
                e.shielded = False
            e.update(edt)
        self._separate()
        if any(e.state == GONE for e in self.enemies):
            self.enemies = [e for e in self.enemies if e.state != GONE]
        if self.boss is not None and self.boss.state == GONE:
            self.boss = None

        rx, ry = self.rx, self.ry
        kept = []
        for p in self.projectiles:
            if p.update(edt):
                kept.append(p)
                if rules and p.touches(rx, ry):
                    if isinstance(p, Shard):
                        p.spent = True
                        if self.blind <= 0:
                            self._apply_blind()
                    elif isinstance(p, Cage) and self.jail is None and self.grabbed_by is None:
                        self._apply_jail(p)
        self.projectiles = kept

        kept = []
        for m in self.mines:
            if m.update(dt):
                kept.append(m)
                if rules and m.touches(rx, ry):
                    m.done = True
                    self.fx.burst(m.x, m.y, (255, 140, 90), count=26, speed=420, size=4)
                    self.fx.ring(m.x, m.y, 10, 90, (255, 140, 90), life=0.4, width=4)
                    self.emit("explosion", x=m.x, small=True)
                    self.damage_player("mine", m.x, m.y)
        self.mines = kept

        kept = []
        for h in self.hazards:
            if h.update(hdt):
                kept.append(h)
                if rules and h.touches(rx, ry):
                    self.damage_player(h.cause, rx, ry)
        self.hazards = kept

        if self.pickups:
            self.pickups = [p for p in self.pickups if p.update(dt)]

    def _separate(self):
        """Soft body separation using a coarse grid (keeps it O(n))."""
        cell = 140.0
        grid = {}
        bodies = [e for e in self.enemies if e.collides and e.active]
        if len(bodies) < 2:
            return
        for e in bodies:
            key = (int(e.x // cell), int(e.y // cell))
            grid.setdefault(key, []).append(e)
        for e in bodies:
            cx, cy = int(e.x // cell), int(e.y // cell)
            for gx in (cx - 1, cx, cx + 1):
                for gy in (cy - 1, cy, cy + 1):
                    for o in grid.get((gx, gy), ()):
                        if o.id <= e.id:
                            continue
                        dx = o.x - e.x
                        dy = o.y - e.y
                        min_d = (e.r + o.r) * 1.04
                        d2 = dx * dx + dy * dy
                        if d2 >= min_d * min_d:
                            continue
                        d = math.sqrt(d2) or 0.01
                        overlap = min_d - d
                        nx, ny = (dx / d, dy / d) if d > 0.01 else (1.0, 0.0)
                        me = e.r * e.r * (8 if e.boss else 1)
                        mo = o.r * o.r * (8 if o.boss else 1)
                        total = me + mo
                        push_e = overlap * mo / total
                        push_o = overlap * me / total
                        e.x -= nx * push_e
                        e.y -= ny * push_e
                        o.x += nx * push_o
                        o.y += ny * push_o
                        rv = (o.vx - e.vx) * nx + (o.vy - e.vy) * ny
                        if rv < 0:
                            imp = rv * 0.8
                            e.vx += nx * imp * mo / total
                            e.vy += ny * imp * mo / total
                            o.vx -= nx * imp * me / total
                            o.vy -= ny * imp * me / total

    def drain_events(self):
        ev = self.events
        self.events = []
        return ev

    # ------------------------------------------------------------------
    def summary(self):
        return {
            "score": self.score,
            "wave": self.wave,
            "kills": self.kills,
            "clicks": self.hits + self.misses,
            "hits": self.hits,
            "accuracy": self.accuracy,
            "max_combo": self.max_combo,
            "keys": self.keys_earned,
            "time": self.t,
            "bosses": self.bosses_defeated,
            "difficulty": self.diff.key,
            "mode": self.mode,
            "ranked": self.ranked,
            "reason": self.over_reason,
            "escapes": self.escapes,
        }
