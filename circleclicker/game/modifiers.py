"""Run modifiers (daily challenge twists) and the player's loadout from upgrades."""

import hashlib
import time
from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass(frozen=True)
class Modifiers:
    key: str = ""
    name: str = ""
    description: str = ""
    hearts: Optional[int] = None
    score: float = 1.0
    speed: float = 1.0
    spawn_gap: float = 1.0
    budget: float = 1.0
    weights: Dict[str, float] = field(default_factory=dict)
    fog: bool = False


NONE = Modifiers()

DAILY_MODIFIERS = (
    Modifiers("glass", "Glass Cannon", "One heart. Double score.", hearts=1, score=2.0),
    Modifiers("rush", "Rush Hour", "Enemies arrive faster and in bigger waves.", spawn_gap=0.7, budget=1.2, score=1.4),
    Modifiers("heavy", "Heavy Metal", "Tanks, hexagons and super tanks everywhere.", score=1.3,
              weights={"tank": 3.0, "hexagon": 2.5, "supertank": 2.0, "normal": 0.6}),
    Modifiers("fog", "Fog of War", "Enemies fade out unless your cursor is near.", fog=True, score=1.5),
    Modifiers("swarm", "Swarm Season", "Swarms and snakes galore.", score=1.3,
              weights={"swarm": 4.0, "snake": 2.5}),
    Modifiers("speed", "Speed Demon", "Everything moves 30% faster.", speed=1.3, score=1.4),
)


def today():
    return time.strftime("%Y-%m-%d")


def daily_seed(date_str):
    return int(hashlib.sha256(f"circle-clicker-{date_str}".encode()).hexdigest()[:12], 16)


def daily_modifier(date_str):
    return DAILY_MODIFIERS[daily_seed(date_str) % len(DAILY_MODIFIERS)]


@dataclass
class Loadout:
    """What the player's upgrades do in a run."""
    bonus_hearts: int = 0
    double_damage: bool = False
    aim_assist: bool = False
    assist_radius: int = 30
    combo_saver: bool = False
    lucky: bool = False
    overcharge: bool = False
    reticle: str = "cross"

    @classmethod
    def from_profile(cls, profile, settings):
        if profile is None:
            return cls(assist_radius=settings.assist_radius if settings else 30)
        return cls(
            bonus_hearts=profile.bonus_hearts,
            double_damage=profile.is_active("double_damage"),
            aim_assist=profile.is_active("click_helper"),
            assist_radius=settings.assist_radius if settings else 30,
            combo_saver=profile.is_active("combo_saver"),
            lucky=profile.is_active("lucky"),
            overcharge=profile.is_active("overcharge"),
            reticle=profile.reticle,
        )
