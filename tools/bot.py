"""A human-like bot that plays the real simulation, used for balancing and tests.

    python tools/bot.py --difficulty medium --skill average --runs 5

It is deliberately *not* superhuman. It has to:

* notice things (a reaction time before it commits to a new target),
* move the mouse like a person (Fitts' law timing and a minimum-jerk path),
* track moving targets with some lag and hand jitter,
* click at a limited rate, and
* sometimes fail to notice hazards (by skill level).

It never touches game internals other than reading positions and states the
player can see on screen, moving the mouse and clicking.
"""

import argparse
import math
import os
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from circleclicker.game import difficulty as D  # noqa: E402
from circleclicker.game import modifiers as M  # noqa: E402
from circleclicker.game.entities import ALIVE  # noqa: E402
from circleclicker.game.hazards import Cage, Shard, Spinner, Sweeper  # noqa: E402
from circleclicker.game.world import World  # noqa: E402
from circleclicker.util import clamp, point_segment_dist  # noqa: E402

SKILLS = {
    #          reaction  Fitts a/b     hand jitter  tracking lag  min click gap  prediction  notices hazards
    # Fitts' law constants are in the range measured for mouse pointing
    # (a ~ 50-120 ms, b ~ 90-170 ms/bit); reaction times ~ 180-300 ms.
    # ``rush`` is how often it clicks at the end of a flick without checking.
    "casual": dict(react=0.30, a=0.10, b=0.165, sigma=6.0, tau=0.13, click_gap=0.19, predict=0.35, alert=0.55,
                   confirm=0.09, rush=0.35),
    "average": dict(react=0.25, a=0.08, b=0.135, sigma=4.6, tau=0.10, click_gap=0.15, predict=0.55, alert=0.75,
                    confirm=0.07, rush=0.28),
    "skilled": dict(react=0.21, a=0.065, b=0.11, sigma=3.4, tau=0.08, click_gap=0.115, predict=0.75, alert=0.9,
                    confirm=0.05, rush=0.2),
    "expert": dict(react=0.18, a=0.05, b=0.095, sigma=2.5, tau=0.065, click_gap=0.09, predict=0.9, alert=0.97,
                   confirm=0.035, rush=0.15),
}


class Bot:
    def __init__(self, world, skill="average", seed=0):
        self.w = world
        self.p = dict(SKILLS[skill])
        self.skill = skill
        self.rng = random.Random(seed)
        self.target = None
        self.decide_at = 0.0
        self.move = None           # (t0, duration, x0, y0, x1, y1)
        self.last_click = -1.0
        self.shake_phase = 0.0
        self.noticed = {}          # hazard id -> bool (did we notice it at all?)
        self.x, self.y = world.mx, world.my
        self.jx = self.jy = 0.0    # hand jitter (smoothed noise)
        self.over_since = None     # when the cursor started overlapping the target
        self.flick_done = False    # already decided whether to click at the end of this flick

    # ------------------------------------------------------------------
    # Perception helpers
    # ------------------------------------------------------------------
    def _sees(self, obj):
        """Hazards are noticed after a reaction time - and sometimes quite a bit later."""
        key = id(obj)
        if key not in self.noticed:
            late = 0.0 if self.rng.random() < self.p["alert"] else self.rng.uniform(0.4, 1.2)
            self.noticed[key] = self.w.t + self.p["react"] + late
        return self.w.t >= self.noticed[key]

    def aim_point(self, e):
        """Where to click on ``e`` right now: (x, y, tolerance, wait)."""
        w = self.w
        kind = e.kind
        if kind == "snake" and getattr(e, "alive_segments", 0) > 0:
            segs = e.segments()
            if segs:
                x, y = segs[-1]
                return x, y, e.seg_r * 0.8, False
        if kind == "orbiter" and e.sats:
            pos = e.sat_positions()
            x, y, _ = min(pos, key=lambda s: math.hypot(s[0] - self.x, s[1] - self.y))
            return x, y, e.sat_radius * 0.8, False
        if kind == "hexagon":
            # aim at the rim on our side; when open it chases the cursor, so a
            # quick flick outward then click is the human strategy
            ang = math.atan2(self.y - e.y, self.x - e.x)
            rim = e.r * 0.93
            return e.x + math.cos(ang) * rim, e.y + math.sin(ang) * rim, e.band * 0.45, False
        if kind == "overseer":
            return e.x, e.y, e.eye_radius * 0.8, not (e.eye_open and e.eye_amount > 0.5)
        if kind == "phaser":
            return e.x, e.y, e.r * 0.75, not e.solid
        if kind == "shooter" and not e.hittable():
            return e.x, e.y, e.r * 0.7, True
        if kind == "charger" and e.mode == "dash":
            return e.x, e.y, e.r * 0.7, True
        return e.x, e.y, e.r * 0.75, False

    def fuse_of(self, e):
        flock = getattr(e, "flock", None)
        if flock is not None:
            return flock.fuse_left
        if e.boss or e.fuse_total <= 0:
            return 30.0
        return e.fuse_left

    def choose_target(self):
        w = self.w
        best, best_score = None, 1e9
        for e in w.enemies:
            if not e.hittable():
                continue
            if w.visibility(e) < 0.25 and math.hypot(e.x - self.x, e.y - self.y) > 260:
                continue  # ghosts and fog: can't target what you can't see
            x, y, tol, wait = self.aim_point(e)
            dist = math.hypot(x - self.x, y - self.y)
            travel = self.p["a"] + self.p["b"] * math.log2(1 + dist / max(8.0, 2 * tol / 0.8))
            score = min(self.fuse_of(e), 9.0) + travel * 4.0 + 0.35 * (e.hp - 1)
            if e.kind == "guardian":
                score -= 3.0
            if e.kind == "grabber" and e.mode in ("stalk", "windup"):
                score -= 4.0
            if e.kind in ("jailer", "shooter", "bomber"):
                score -= 1.0
            if e.boss:
                score += 1.5
            if wait:
                score += 3.0
            if e.shielded:
                score += 12.0
            if self._danger_at(x, y, 30.0):
                score += 20.0
            if score < best_score:
                best, best_score = e, score
        for pk in w.pickups:
            dist = math.hypot(pk.x - self.x, pk.y - self.y)
            score = 1.5 + dist / 400.0
            if score < best_score:
                best, best_score = pk, score
        return best

    # ------------------------------------------------------------------
    # Hazards
    # ------------------------------------------------------------------
    def _danger_at(self, x, y, margin):
        w = self.w
        for h in w.hazards:
            if isinstance(h, Spinner) and h.age > 0.6 and not h.retiring:
                if math.hypot(h.x - x, h.y - y) < h.blade * 0.9 + margin:
                    return True
        for m in w.mines:
            if not m.done and math.hypot(m.x - x, m.y - y) < m.r + 6 + margin:
                return True
        return False

    def avoid(self, px, py):
        """Push a desired cursor position away from hazards we have noticed."""
        w = self.w
        ox = oy = 0.0
        for h in w.hazards:
            if not self._sees(h):
                continue
            if isinstance(h, Spinner) and not h.retiring:
                dx, dy = px - h.x, py - h.y
                d = math.hypot(dx, dy) or 1.0
                safe = h.blade * 0.9 + 55
                if d < safe:
                    ox += dx / d * (safe - d) * 1.4
                    oy += dy / d * (safe - d) * 1.4
            elif isinstance(h, Sweeper):
                # will the wall reach us soon? then slide into the gap
                ahead = h.x + (h.width / 2) - px
                if h.direction < 0:
                    ahead = -ahead
                eta = -ahead / max(1.0, h.speed)
                if -0.1 < eta < 0.8 or h.touches(px, py) or (h.warn > 0 and abs(ahead) < 400):
                    top = h.gap_y - h.gap / 2 + 26
                    bottom = h.gap_y + h.gap / 2 - 26
                    if not (top < py < bottom):
                        oy += clamp(h.gap_y, top, bottom) - py
        for m in w.mines:
            if m.done or not self._sees(m):
                continue
            dx, dy = px - m.x, py - m.y
            d = math.hypot(dx, dy) or 1.0
            safe = m.r + 34
            if d < safe:
                ox += dx / d * (safe - d)
                oy += dy / d * (safe - d)
        for p in w.projectiles:
            if isinstance(p, (Shard, Cage)) and self._sees(p) and self.rng.random() < 0.5:
                dx, dy = px - p.x, py - p.y
                d = math.hypot(dx, dy) or 1.0
                if d < 110:
                    # step sideways relative to its travel direction
                    vx, vy = getattr(p, "vx", 0.0), getattr(p, "vy", 0.0)
                    sp = math.hypot(vx, vy) or 1.0
                    side = 1 if (dx * -vy + dy * vx) > 0 else -1
                    ox += -vy / sp * 70 * side
                    oy += vx / sp * 70 * side
        for e in w.enemies:
            if e.kind == "charger" and e.mode in ("aim", "dash") and self._sees(e):
                x1 = e.x + e.dir[0] * 2000
                y1 = e.y + e.dir[1] * 2000
                if point_segment_dist(px, py, e.x, e.y, x1, y1) < e.r + 40:
                    ox += -e.dir[1] * 110
                    oy += e.dir[0] * 110
            if e.kind == "grabber" and e.mode == "windup" and self._sees(e) and self.target is not e:
                dx, dy = px - e.x, py - e.y
                d = math.hypot(dx, dy) or 1.0
                ox += dx / d * 90
                oy += dy / d * 90
        return px + ox, py + oy

    def _respect_walls(self, nx, ny):
        """Don't drag the cursor through a sweeper wall - go round via the gap."""
        for h in self.w.hazards:
            if not isinstance(h, Sweeper) or h.warn > 0.3 or not self._sees(h):
                continue
            left, right = h.x - 12, h.x + h.width + 12
            top = h.gap_y - h.gap / 2 + 22
            bottom = h.gap_y + h.gap / 2 - 22
            crossing = (self.x < left and nx > left) or (self.x > right and nx < right) or left <= nx <= right
            if crossing and not (top < ny < bottom):
                nx = self.x if not (left <= self.x <= right) else nx
                ny = self.y + clamp(h.gap_y - self.y, -40, 40)
        return nx, ny

    # ------------------------------------------------------------------
    # Motor control
    # ------------------------------------------------------------------
    def _plan_move(self, tx, ty, tol):
        self.flick_done = False
        dist = math.hypot(tx - self.x, ty - self.y)
        width = max(8.0, 2 * tol / 0.8)  # the visible target size
        dur = self.p["a"] + self.p["b"] * math.log2(1 + dist / width)
        # endpoint scatter grows with distance (speed-accuracy trade-off)
        s = self.p["sigma"] + 0.012 * dist
        ex = tx + self.rng.gauss(0, s)
        ey = ty + self.rng.gauss(0, s)
        self.move = (self.w.t, dur, self.x, self.y, ex, ey)

    def step(self, dt):
        w = self.w
        p = self.p
        t = w.t
        # hand jitter: smoothed noise
        k = 1 - math.exp(-dt / 0.05)
        self.jx += (self.rng.gauss(0, p["sigma"] * 0.6) - self.jx) * k
        self.jy += (self.rng.gauss(0, p["sigma"] * 0.6) - self.jy) * k

        if w.grabbed_by is not None:
            # shake the mouse hard and click - what players actually do
            self.shake_phase += dt * 2 * math.pi * 7
            amp = 70
            self.x = clamp(w.grabbed_by.x + math.sin(self.shake_phase) * amp, 0, w.width)
            self.y = clamp(w.grabbed_by.y + math.cos(self.shake_phase * 0.7) * amp * 0.4, 0, w.height)
            w.set_mouse(self.x, self.y)
            if t - self.last_click > p["click_gap"]:
                self.last_click = t
                w.click()
            self.target = None
            return

        tgt = self.target
        alive = tgt is not None and (tgt.active if hasattr(tgt, "active") else not tgt.taken)
        if hasattr(tgt, "hittable") and alive and not tgt.hittable():
            alive = False
        if not alive:
            if tgt is not None:
                # we saw it go - pick the next one after a (shortened, planned) reaction
                self.decide_at = t + p["react"] * 0.6
            self.target = None
            self.move = None
        if self.target is None and t >= self.decide_at:
            self.target = self.choose_target()
            self.move = None
            if self.target is None:
                self.decide_at = t + 0.1

        # desired cursor position
        wait = True
        tol = 10.0
        if self.target is not None:
            tgt = self.target
            if hasattr(tgt, "hittable"):
                ax, ay, tol, wait = self.aim_point(tgt)
                vx, vy = tgt.vx, tgt.vy
            else:
                ax, ay, tol, wait = tgt.x, tgt.y, tgt.radius * 0.7, False
                vx = vy = 0.0
            if self.move is None:
                # lead a moving target by part of the expected travel time
                dist = math.hypot(ax - self.x, ay - self.y)
                est = p["a"] + p["b"] * math.log2(1 + dist / max(8.0, 2 * tol / 0.8))
                lead = p["predict"] * est
                self._plan_move(ax + vx * lead, ay + vy * lead, tol)
            t0, dur, x0, y0, x1, y1 = self.move
            u = clamp((t - t0) / dur, 0.0, 1.0)
            if u < 1.0:
                s = u * u * u * (10 - 15 * u + 6 * u * u)  # minimum-jerk profile
                dx, dy = x0 + (x1 - x0) * s, y0 + (y1 - y0) * s
            else:
                # smooth pursuit with lag and some prediction
                kk = 1 - math.exp(-dt / p["tau"])
                dx = self.x + (ax + vx * p["predict"] * p["tau"] - self.x) * kk
                dy = self.y + (ay + vy * p["predict"] * p["tau"] - self.y) * kk
        else:
            dx, dy = self.x, self.y
        dx, dy = self.avoid(dx, dy)
        dx, dy = self._respect_walls(dx, dy)
        self.x = clamp(dx, 0, w.width)
        self.y = clamp(dy, 0, w.height)
        w.set_mouse(self.x + self.jx, self.y + self.jy)

        # click when we *see* the cursor over something we can hurt, after a
        # short perceptual delay (so fast movers still cause honest misses)
        if self.target is None or wait or w.blind > 0:
            self.over_since = None
            return
        tgt = self.target
        if (self.move is not None and not self.flick_done and t - self.move[0] >= self.move[1]
                and t - self.last_click >= p["click_gap"]):
            # end of a flick: sometimes people click on "it should be there"
            self.flick_done = True
            if self.rng.random() < p["rush"]:
                self.last_click = t
                w.click()
                return
        if hasattr(tgt, "hittable"):
            over = tgt.contains(w.rx, w.ry, 0.0) and tgt.can_damage(w.rx, w.ry)
            if tgt.kind == "hexagon" and not tgt.hollow:
                over = False  # it opens as we arrive - wait for the rim
        else:
            over = tgt.contains(w.rx, w.ry)
        if not over:
            self.over_since = None
            return
        if self.over_since is None:
            self.over_since = t
        if t - self.over_since < p["confirm"] or t - self.last_click < p["click_gap"]:
            return
        self.last_click = t
        self.over_since = None
        w.click()


# ----------------------------------------------------------------------
def play(difficulty="medium", skill="average", seed=1, mode=D.ENDLESS, max_time=1200.0, time_limit=90, dt=1 / 60,
         mods=None, loadout=None):
    diff = D.get(difficulty)
    world = World(diff, mode, seed=seed, time_limit=time_limit, mods=mods or M.NONE, loadout=loadout)
    world.start()
    bot = Bot(world, skill, seed=seed * 31 + 7)
    causes = Counter()
    wave_times = {}
    wave_started = 0.0
    events = Counter()
    while not world.over and world.t < max_time:
        bot.step(dt)
        world.update(dt)
        for name, data in world.drain_events():
            events[name] += 1
            if name == "damage":
                causes[data.get("cause", "?")] += 1
            elif name == "wave_start":
                wave_started = world.t
            elif name == "wave_clear":
                wave_times[data["wave"]] = world.t - wave_started
    return {
        "difficulty": difficulty, "skill": skill, "seed": seed, "wave": world.wave, "score": world.score,
        "time": world.t, "accuracy": world.accuracy, "max_combo": world.max_combo, "kills": world.kills,
        "causes": dict(causes), "wave_times": wave_times, "over": world.over, "events": dict(events),
        "hearts": world.hearts,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--difficulty", "-d", default="medium", choices=[d.key for d in D.DIFFICULTIES] + ["all"])
    ap.add_argument("--skill", "-s", default="average", choices=list(SKILLS) + ["all"])
    ap.add_argument("--runs", "-n", type=int, default=5)
    ap.add_argument("--max-time", type=float, default=1500.0)
    ap.add_argument("--timed", type=int, default=0, help="play timed mode with this limit (seconds)")
    args = ap.parse_args()
    diffs = [d.key for d in D.DIFFICULTIES] if args.difficulty == "all" else [args.difficulty]
    skills = list(SKILLS) if args.skill == "all" else [args.skill]
    for diff in diffs:
        for skill in skills:
            t0 = time.perf_counter()
            results = [play(diff, skill, seed=s + 1, max_time=args.max_time,
                            mode=D.TIMED if args.timed else D.ENDLESS, time_limit=args.timed or 90)
                       for s in range(args.runs)]
            waves = [r["wave"] for r in results]
            causes = Counter()
            for r in results:
                causes.update(r["causes"])
            acc = statistics.mean(r["accuracy"] for r in results)
            mins = statistics.mean(r["time"] for r in results) / 60
            print(f"{diff:>9} {skill:>7}: waves {sorted(waves)} median {statistics.median(waves):>4}  "
                  f"score {statistics.median(r['score'] for r in results):>8.0f}  acc {acc:.0%}  "
                  f"{mins:4.1f} min/run  hearts lost to {dict(causes.most_common())}  "
                  f"[{time.perf_counter() - t0:.1f}s]", flush=True)


if __name__ == "__main__":
    main()
