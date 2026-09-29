"""Enemy catalogue: unlock waves, spawn weights and caps for the wave director."""

from dataclasses import dataclass

from .boss import Overseer
from .enemies_basic import (Balloon, Fast, Flock, Ghost, Mimic, Normal, Phaser, Shrinking, Small, SwarmDrone,
                            Teleporter)
from .enemies_heavy import Guardian, Hexagon, Orbiter, SuperTank, Tank
from .enemies_special import Bomber, Charger, Grabber, Jailer, Shooter, Snake


@dataclass(frozen=True)
class Spec:
    kind: str
    cls: type
    unlock: int          # first wave on Medium
    weight: float        # relative spawn weight once fully ramped in
    max_alive: int       # cap on simultaneous copies (flocks for swarms)
    heavy: bool = False  # favoured on elite waves
    cheap: bool = False  # used for rush events

    @property
    def cost(self):
        if self.cls is SwarmDrone:
            return SwarmDrone.cost * 5.5
        return self.cls.cost


SPECS = (
    Spec("normal", Normal, 1, 8.0, 99, cheap=True),
    Spec("fast", Fast, 2, 3.0, 99, cheap=True),
    Spec("small", Small, 3, 3.0, 99, cheap=True),
    Spec("shrinking", Shrinking, 4, 2.5, 99),
    Spec("balloon", Balloon, 5, 2.3, 5),
    Spec("teleporter", Teleporter, 6, 2.5, 99),
    Spec("ghost", Ghost, 7, 2.3, 99),
    Spec("swarm", SwarmDrone, 8, 1.2, 2, cheap=True),
    Spec("tank", Tank, 9, 2.2, 5, heavy=True),
    Spec("hexagon", Hexagon, 11, 2.0, 4, heavy=True),
    Spec("phaser", Phaser, 12, 1.8, 6),
    Spec("orbiter", Orbiter, 13, 1.5, 3),
    Spec("snake", Snake, 14, 1.4, 2),
    Spec("charger", Charger, 15, 1.5, 3),
    Spec("grabber", Grabber, 16, 1.2, 2),
    Spec("mimic", Mimic, 17, 1.3, 2),
    Spec("jailer", Jailer, 18, 1.0, 2, heavy=True),
    Spec("shooter", Shooter, 19, 1.0, 2, heavy=True),
    Spec("guardian", Guardian, 21, 1.0, 2, heavy=True),
    Spec("bomber", Bomber, 22, 1.0, 2, heavy=True),
    Spec("supertank", SuperTank, 23, 0.6, 1, heavy=True),
)
SPECS_BY_KIND = {s.kind: s for s in SPECS}
BOSS_CLASS = Overseer

# Everything that can appear in the codex, in display order
CODEX_ORDER = [s.kind for s in SPECS] + [Overseer.kind]
CLASS_BY_KIND = {s.kind: s.cls for s in SPECS}
CLASS_BY_KIND[Overseer.kind] = Overseer


def unlock_wave(spec, difficulty):
    if spec.kind == "normal":
        return 1
    return max(2 if spec.kind == "fast" else 1, spec.unlock + difficulty.unlock_shift)


def unlock_schedule(difficulty):
    """First wave for every enemy on this difficulty.

    New enemies arrive one per wave (two on the harder settings, which
    compress the schedule) and never on a boss wave, so every introduction
    gets the player's full attention."""
    per_wave = 1 if difficulty.unlock_shift >= 0 else 2
    taken = {}
    out = {}
    for spec in sorted(SPECS, key=lambda s: s.unlock):
        wave = unlock_wave(spec, difficulty)
        if spec.kind != "normal":
            while wave % 10 == 0 or taken.get(wave, 0) >= per_wave:
                wave += 1
        taken[wave] = taken.get(wave, 0) + 1
        out[spec.kind] = wave
    return out


def spawn_weight(spec, wave, unlock):
    since = wave - unlock
    if spec.kind == "normal":
        return max(1.2, 8.0 - 0.45 * wave)
    weight = spec.weight * min(1.0, 0.45 + 0.18 * since)
    if spec.kind == "supertank":
        weight *= min(1.6, 1.0 + 0.06 * since)
    return weight


def create(world, kind, x, y):
    """Instantiate an enemy (or a whole flock) of ``kind``. Returns the new enemies."""
    if kind == "swarm":
        rng = world.rng
        flock = Flock(world, x, y)
        n = rng.randint(*SwarmDrone.flock_size)
        drones = []
        for i in range(n):
            ang = i / n * 6.283
            drones.append(SwarmDrone(world, x + 30 * rng.uniform(-1, 1), y + 30 * rng.uniform(-1, 1), flock=flock))
        world.flocks.append(flock)
        return drones
    if kind == Overseer.kind:
        world.boss_count += 1
        return [Overseer(world, x, y, number=world.boss_count)]
    cls = CLASS_BY_KIND[kind]
    return [cls(world, x, y)]
