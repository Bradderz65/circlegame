"""The wave director: decides what spawns, when, and how hard each wave is.

Each wave gets a threat *budget* that grows with the wave number and the
difficulty. Enemies cost budget according to how dangerous they are. Spawns
come in small groups, paced by a timer and by a *pressure cap* (the total
threat allowed on screen at once), so waves build tension without ever
flooding the screen - and when the arena is empty the next group comes
straight away, so there is no dead time.

Every 5th wave is an elite wave (heavier enemies), every 10th brings the
Overseer. New enemy types are introduced one or two at a time with a banner.
"""

import math

from . import catalog
from .hazards import Spinner, Sweeper


class Director:
    def __init__(self, world):
        self.world = world
        self.phase = "idle"   # idle | intro | active | clear
        self.timer = 0.0
        self.budget = 0.0
        self.spawn_timer = 0.0
        self.queue = []
        self.new_kinds = []
        self.elite = False
        self.boss_pending = False
        self.active_time = 0.0
        self.pipe_times = []
        self.spinner_count = 0
        self.rush_at = None
        self.rush_left = 0
        self.rush_timer = 0.0
        d = world.diff
        self.unlocks = catalog.unlock_schedule(d)

    # ------------------------------------------------------------------
    # Tuning curves
    # ------------------------------------------------------------------
    def wave_budget(self, n):
        w = self.world
        return (5.0 + 2.1 * n + 0.045 * n * n) * w.diff.budget * w.mods.budget

    def pressure_cap(self, n):
        """Most threat allowed on screen at once."""
        w = self.world
        return min(30.0, 2.4 + 0.62 * n) * math.sqrt(w.diff.budget * w.mods.budget)

    def spawn_gap(self, n):
        w = self.world
        return max(0.5, 2.0 - 0.045 * n) * w.diff.spawn_gap * w.mods.spawn_gap

    def hold(self, seconds):
        """Delay the next spawn (used for breathing room after the player is hit)."""
        self.spawn_timer = max(self.spawn_timer, seconds)

    @property
    def intro_time(self):
        return 0.9 if self.world.timed else 1.5

    @property
    def clear_time(self):
        return 1.3 if self.world.timed else 2.3

    # ------------------------------------------------------------------
    def begin_wave(self, n):
        w = self.world
        rng = w.rng
        w.wave = n
        self.phase = "intro"
        self.timer = self.intro_time
        self.active_time = 0.0
        self.boss_pending = n % 10 == 0
        self.elite = n % 5 == 0 and not self.boss_pending
        self.budget = self.wave_budget(n) * (0.3 if self.boss_pending else 1.0)
        self.new_kinds = [s.kind for s in catalog.SPECS if self.unlocks[s.kind] == n]
        self.queue = list(self.new_kinds)
        self.spawn_timer = 0.3

        # hazards for this wave
        d = w.diff
        self.spinner_count = 0
        if not w.settings_disable("spinners") and n >= d.spinner_start:
            p = min(0.6, 0.22 + 0.035 * (n - d.spinner_start)) * math.sqrt(d.hazard)
            if rng.random() < p:
                self.spinner_count = 1
                if n >= d.spinner_start + 6 and rng.random() < 0.4:
                    self.spinner_count += 1
                if n >= d.spinner_start + 14 and rng.random() < 0.35:
                    self.spinner_count += 1
                if self.boss_pending:
                    self.spinner_count = min(1, self.spinner_count)
        self.pipe_times = []
        if not w.settings_disable("pipes") and n >= d.pipe_start and not self.boss_pending:
            p = min(0.6, 0.2 + 0.025 * (n - d.pipe_start)) * math.sqrt(d.hazard)
            if rng.random() < p:
                t = rng.uniform(3.0, 7.0)
                sweeps = 1 + (n >= d.pipe_start + 6 and rng.random() < 0.45) + (n >= d.pipe_start + 14 and rng.random() < 0.35)
                for _ in range(sweeps):
                    self.pipe_times.append(t)
                    if rng.random() < 0.3:
                        self.pipe_times.append(t + 0.9)
                    t += rng.uniform(6.0, 12.0)
        self.rush_at = None
        self.rush_left = 0
        if n >= 6 and not self.boss_pending and rng.random() < 0.15:
            self.rush_at = rng.uniform(6.0, 14.0)
        w.on_wave_start(n, self.new_kinds, boss=self.boss_pending, elite=self.elite)

    # ------------------------------------------------------------------
    def update(self, dt):
        w = self.world
        if self.phase == "intro":
            self.timer -= dt
            if self.timer <= 0:
                self.phase = "active"
                for _ in range(self.spinner_count):
                    x, y = w.random_point(margin=90, away_from=(w.rx, w.ry), min_dist=320, avoid_enemies=False)
                    w.hazards.append(Spinner(w, x, y))
        elif self.phase == "active":
            self.active_time += dt
            self._update_hazards()
            self._update_boss()
            self._update_rush(dt)
            self._update_spawns(dt)
            if self._wave_done():
                self.phase = "clear"
                self.timer = self.clear_time
                w.on_wave_clear(w.wave)
        elif self.phase == "clear":
            self.timer -= dt
            if self.timer <= 0:
                self.begin_wave(w.wave + 1)

    def _update_hazards(self):
        w = self.world
        while self.pipe_times and self.active_time >= self.pipe_times[0]:
            self.pipe_times.pop(0)
            if not w.settings_disable("pipes"):
                w.spawn_sweeper()

    def _update_boss(self):
        w = self.world
        if self.boss_pending and self.active_time >= 1.2:
            self.boss_pending = False
            x = w.rng.uniform(w.width * 0.3, w.width * 0.7)
            for e in catalog.create(w, catalog.BOSS_CLASS.kind, x, 230):
                w.add_enemy(e)
                w.boss = e
            w.emit("boss_spawn")

    def _update_rush(self, dt):
        w = self.world
        if self.rush_at is not None and self.active_time >= self.rush_at:
            self.rush_at = None
            self.rush_left = w.rng.randint(5, 8)
            self.rush_timer = 0.0
            w.emit("rush")
        if self.rush_left > 0:
            self.rush_timer -= dt
            if self.rush_timer <= 0:
                self.rush_timer = 0.14
                self.rush_left -= 1
                cheap = [s.kind for s in catalog.SPECS if s.cheap and self.unlocks[s.kind] <= w.wave and s.kind != "swarm"]
                w.spawn_kind(w.rng.choice(cheap))

    def _alive_counted(self):
        return [e for e in self.world.enemies if e.counts and e.active]

    def _wave_done(self):
        if self.budget > 0.001 or self.queue or self.boss_pending or self.rush_left > 0:
            return False
        if self.rush_at is not None:
            return False
        return not self._alive_counted()

    def _update_spawns(self, dt):
        w = self.world
        if self.budget <= 0.001 and not self.queue:
            return
        alive = self._alive_counted()
        self.spawn_timer -= dt
        if not alive and self.world.invuln <= 0:
            self.spawn_timer = min(self.spawn_timer, 0.25)
        if self.spawn_timer > 0:
            return
        threat = sum(e.threat for e in alive)
        n = w.wave
        if threat >= self.pressure_cap(n) and alive:
            self.spawn_timer = 0.2
            return
        rng = w.rng
        group = 1
        if n >= 4 and rng.random() < 0.35:
            group += 1
        if n >= 10 and rng.random() < 0.3:
            group += 1
        if n >= 18 and rng.random() < 0.3:
            group += 1
        if self.queue:
            group = 1  # introduce new enemies on their own
        for _ in range(group):
            kind = self.queue.pop(0) if self.queue else self._choose_kind()
            if kind is None:
                self.budget = 0.0
                break
            spec = catalog.SPECS_BY_KIND[kind]
            self.budget -= spec.cost
            w.spawn_kind(kind)
            if self.budget <= 0.001 and not self.queue:
                break
        self.spawn_timer = self.spawn_gap(n) * rng.uniform(0.75, 1.25)

    def _choose_kind(self):
        w = self.world
        n = w.wave
        counts = {}
        for e in w.enemies:
            if e.active:
                counts[e.kind] = counts.get(e.kind, 0) + 1
        flocks = sum(1 for f in w.flocks if f.alive)
        options = []
        weights = []
        for spec in catalog.SPECS:
            unlock = self.unlocks[spec.kind]
            if unlock > n:
                continue
            if spec.cost > self.budget + 0.6:
                continue
            alive = flocks if spec.kind == "swarm" else counts.get(spec.kind, 0)
            if alive >= spec.max_alive:
                continue
            weight = catalog.spawn_weight(spec, n, unlock)
            if self.elite and spec.heavy:
                weight *= 2.2
            weight *= w.mods.weights.get(spec.kind, 1.0)
            if weight > 0:
                options.append(spec.kind)
                weights.append(weight)
        if not options:
            return "normal" if self.budget >= 0.6 else None
        return w.rng.choices(options, weights=weights)[0]
