"""Profiles (accounts), keys, upgrades, stats and achievements.

The users.json format is a superset of the original one: the legacy fields
(``keys``, ``bonus_lives``, ``double_damage``, ``click_radius_helper``) are
still read and kept up to date, so old saves load and the old version of the
game can still read new saves.
"""

import base64
import hashlib
import hmac
import os
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from . import config
from .util import load_json, save_json_atomic

PBKDF2_ITERATIONS = 200_000
MAX_NAME_LEN = 16
MAX_PASSWORD_LEN = 64


# --------------------------------------------------------------------------
# Upgrades
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Upgrade:
    key: str
    name: str
    description: str
    base_cost: int
    max_level: int = 1
    toggleable: bool = False       # can be switched on/off after purchase
    cost_step: int = 0             # extra cost per level already owned
    cosmetic: bool = False
    icon: str = ""

    def cost(self, level: int) -> int:
        return self.base_cost + self.cost_step * level


UPGRADES: List[Upgrade] = [
    Upgrade("bonus_heart", "Extra Heart", "Start every run with one more heart.",
            base_cost=2, cost_step=1, max_level=5, icon="heart"),
    Upgrade("click_helper", "Aim Assist", "Clicks also land on targets just outside your reticle. "
            "Set the radius in Settings.", base_cost=6, toggleable=True, icon="assist"),
    Upgrade("double_damage", "Double Damage", "Every click deals 2 damage.",
            base_cost=6, toggleable=True, icon="damage"),
    Upgrade("combo_saver", "Combo Shield", "Your first miss in each wave doesn't break your combo.",
            base_cost=5, toggleable=True, icon="shield"),
    Upgrade("lucky", "Lucky Charm", "Keys and power-ups drop 50% more often.",
            base_cost=8, toggleable=True, icon="clover"),
    Upgrade("overcharge", "Overcharge", "Power-ups last 50% longer.",
            base_cost=5, toggleable=True, icon="bolt"),
    Upgrade("reticle_ring", "Ring Reticle", "A clean circular reticle.",
            base_cost=2, cosmetic=True, icon="reticle_ring"),
    Upgrade("reticle_dot", "Dot Reticle", "A minimal dot with a soft halo.",
            base_cost=2, cosmetic=True, icon="reticle_dot"),
    Upgrade("reticle_diamond", "Diamond Reticle", "Sharp corners for sharp shooters.",
            base_cost=3, cosmetic=True, icon="reticle_diamond"),
]
UPGRADES_BY_KEY: Dict[str, Upgrade] = {u.key: u for u in UPGRADES}
RETICLES = ("cross", "ring", "dot", "diamond")


# --------------------------------------------------------------------------
# Achievements - small goals that pay out keys
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Achievement:
    key: str
    name: str
    description: str
    reward: int
    check: Callable[[dict], bool]


def _run(stat, cond):
    return lambda r: cond(r.get(stat, 0))


ACHIEVEMENTS: List[Achievement] = [
    Achievement("first_blood", "First Pop", "Pop your first circle.", 1, _run("kills", lambda v: v >= 1)),
    Achievement("wave_5", "Warming Up", "Reach wave 5 in any run.", 1, _run("wave", lambda v: v >= 5)),
    Achievement("wave_10", "Double Digits", "Reach wave 10 in any run.", 2, _run("wave", lambda v: v >= 10)),
    Achievement("wave_20", "Veteran", "Reach wave 20 in any run.", 3, _run("wave", lambda v: v >= 20)),
    Achievement("combo_50", "In The Zone", "Reach a 50 hit combo.", 2, _run("max_combo", lambda v: v >= 50)),
    Achievement("combo_150", "Untouchable", "Reach a 150 hit combo.", 4, _run("max_combo", lambda v: v >= 150)),
    Achievement("boss", "Giant Slayer", "Defeat the Overseer.", 3, _run("bosses", lambda v: v >= 1)),
    Achievement("sharpshooter", "Sharpshooter", "Finish a run past wave 5 with 90%+ accuracy.", 3,
                lambda r: r.get("wave", 0) > 5 and r.get("accuracy", 0) >= 0.9),
    Achievement("hard_10", "Hardened", "Reach wave 10 on Hard or Nightmare.", 3,
                lambda r: r.get("wave", 0) >= 10 and r.get("difficulty") in ("hard", "nightmare")),
    Achievement("nightmare_15", "Nightmare Fuel", "Reach wave 15 on Nightmare.", 5,
                lambda r: r.get("wave", 0) >= 15 and r.get("difficulty") == "nightmare"),
    Achievement("score_25k", "Big Numbers", "Score 25,000 in a single run.", 2, _run("score", lambda v: v >= 25_000)),
    Achievement("score_100k", "Six Figures", "Score 100,000 in a single run.", 4, _run("score", lambda v: v >= 100_000)),
]
ACHIEVEMENTS_BY_KEY = {a.key: a for a in ACHIEVEMENTS}

DEFAULT_STATS = {
    "runs": 0, "kills": 0, "clicks": 0, "hits": 0, "time_played": 0.0,
    "best_score": 0, "best_wave": 0, "best_combo": 0, "keys_earned": 0, "bosses": 0,
}


# --------------------------------------------------------------------------
# Password hashing (identical parameters to the original game)
# --------------------------------------------------------------------------
def hash_password(password: str, salt_b64: Optional[str] = None):
    if salt_b64 is None:
        salt_b64 = base64.b64encode(os.urandom(16)).decode("utf-8")
    salt = base64.b64decode(salt_b64.encode("utf-8"))
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return salt_b64, base64.b64encode(digest).decode("utf-8")


def validate_name(name: str) -> Optional[str]:
    name = name.strip()
    if not name:
        return "Enter a name."
    if len(name) > MAX_NAME_LEN:
        return f"Names can be up to {MAX_NAME_LEN} characters."
    if name.lower() == "guest":
        return "That name is reserved."
    if not all(ch.isalnum() or ch in " _-." for ch in name):
        return "Use letters, numbers, spaces, _ - or ."
    return None


# --------------------------------------------------------------------------
# Profile
# --------------------------------------------------------------------------
class Profile:
    """One player's saved data. Guests get a Profile that never saves."""

    def __init__(self, name: str, record: dict, store: Optional["AccountStore"] = None):
        self.name = name
        self.record = record
        self.store = store
        _normalize_record(record)

    @property
    def is_guest(self) -> bool:
        return self.store is None

    # -- currency ------------------------------------------------------
    @property
    def keys(self) -> int:
        return int(self.record.get("keys", 0))

    def add_keys(self, amount: int):
        self.record["keys"] = max(0, self.keys + int(amount))
        if amount > 0:
            self.record["stats"]["keys_earned"] += int(amount)

    # -- upgrades ------------------------------------------------------
    def level(self, key: str) -> int:
        return int(self.record["upgrades"].get(key, 0))

    def owns(self, key: str) -> bool:
        return self.level(key) > 0

    def is_active(self, key: str) -> bool:
        """Owned and (for toggleable upgrades) switched on."""
        if not self.owns(key):
            return False
        up = UPGRADES_BY_KEY.get(key)
        if up and up.toggleable:
            return bool(self.record["equipped"].get(key, True))
        return True

    def set_active(self, key: str, value: bool):
        if self.owns(key):
            self.record["equipped"][key] = bool(value)
            self._sync_legacy()

    def next_cost(self, key: str) -> Optional[int]:
        up = UPGRADES_BY_KEY[key]
        lvl = self.level(key)
        if lvl >= up.max_level:
            return None
        return up.cost(lvl)

    def purchase(self, key: str):
        """Returns (ok, message)."""
        if self.is_guest:
            return False, "Sign in to buy upgrades."
        up = UPGRADES_BY_KEY.get(key)
        if up is None:
            return False, "Unknown item."
        cost = self.next_cost(key)
        if cost is None:
            return False, "Already owned." if up.max_level == 1 else "Maxed out."
        if self.keys < cost:
            return False, f"You need {cost - self.keys} more key{'s' if cost - self.keys != 1 else ''}."
        self.record["keys"] = self.keys - cost
        self.record["upgrades"][key] = self.level(key) + 1
        if up.toggleable:
            self.record["equipped"][key] = True
        if up.cosmetic:
            self.record["reticle"] = key.split("_", 1)[1]
        self._sync_legacy()
        self.save()
        return True, f"{up.name} unlocked!"

    @property
    def bonus_hearts(self) -> int:
        return self.level("bonus_heart")

    @property
    def reticle(self) -> str:
        style = self.record.get("reticle", "cross")
        if style != "cross" and not self.owns(f"reticle_{style}"):
            return "cross"
        return style if style in RETICLES else "cross"

    def set_reticle(self, style: str):
        if style == "cross" or self.owns(f"reticle_{style}"):
            self.record["reticle"] = style

    # -- codex / tutorial ----------------------------------------------
    def has_seen(self, kind: str) -> bool:
        return kind in self.record["codex"]

    def mark_seen(self, kind: str) -> bool:
        if kind in self.record["codex"]:
            return False
        self.record["codex"].append(kind)
        return True

    @property
    def stats(self) -> dict:
        return self.record["stats"]

    def best_for(self, leaderboard, difficulty, mode, time_limit=0):
        best = leaderboard.personal_best(self.name, difficulty, mode, time_limit)
        return best

    # -- run results ---------------------------------------------------
    def record_run(self, summary: dict) -> List[Achievement]:
        """Fold a finished run into lifetime stats. Returns newly earned achievements."""
        stats = self.record["stats"]
        stats["runs"] += 1
        stats["kills"] += int(summary.get("kills", 0))
        stats["clicks"] += int(summary.get("clicks", 0))
        stats["hits"] += int(summary.get("hits", 0))
        stats["time_played"] = round(stats["time_played"] + float(summary.get("time", 0.0)), 1)
        stats["bosses"] += int(summary.get("bosses", 0))
        if summary.get("ranked", True):
            stats["best_score"] = max(stats["best_score"], int(summary.get("score", 0)))
            stats["best_wave"] = max(stats["best_wave"], int(summary.get("wave", 0)))
        stats["best_combo"] = max(stats["best_combo"], int(summary.get("max_combo", 0)))

        earned = []
        run_view = dict(summary)
        run_view["bosses"] = stats["bosses"]
        for ach in ACHIEVEMENTS:
            if ach.key in self.record["achievements"]:
                continue
            try:
                ok = ach.check(run_view)
            except Exception:
                ok = False
            if ok:
                self.record["achievements"].append(ach.key)
                self.add_keys(ach.reward)
                earned.append(ach)
        self.save()
        return earned

    def _sync_legacy(self):
        rec = self.record
        rec["bonus_lives"] = self.level("bonus_heart")
        rec["double_damage"] = self.is_active("double_damage")
        rec["click_radius_helper"] = self.owns("click_helper")

    def save(self):
        if self.store is not None:
            self._sync_legacy()
            self.store.save()


def _normalize_record(rec: dict):
    rec.setdefault("keys", 0)
    try:
        rec["keys"] = max(0, int(rec["keys"]))
    except (TypeError, ValueError):
        rec["keys"] = 0
    ups = rec.setdefault("upgrades", {})
    equipped = rec.setdefault("equipped", {})
    # Legacy purchases from the original game
    legacy_hearts = int(rec.get("bonus_lives", 0) or 0)
    if legacy_hearts > ups.get("bonus_heart", 0):
        ups["bonus_heart"] = legacy_hearts
    if rec.get("double_damage") and not ups.get("double_damage"):
        ups["double_damage"] = 1
        equipped.setdefault("double_damage", True)
    if rec.get("click_radius_helper") and not ups.get("click_helper"):
        ups["click_helper"] = 1
        equipped.setdefault("click_helper", True)
    stats = rec.setdefault("stats", {})
    for key, value in DEFAULT_STATS.items():
        stats.setdefault(key, value)
    rec.setdefault("codex", [])
    rec.setdefault("achievements", [])
    rec.setdefault("reticle", "cross")
    rec.setdefault("tutorial_done", False)
    rec.setdefault("created_at", int(time.time()))


def guest_profile() -> Profile:
    return Profile("Guest", {}, None)


# --------------------------------------------------------------------------
# Account store (users.json)
# --------------------------------------------------------------------------
class AccountStore:
    def __init__(self, path=None):
        self.path = path or config.data_path(config.USERS_FILE)
        raw = load_json(self.path, {})
        self.users: Dict[str, dict] = raw if isinstance(raw, dict) else {}
        for rec in self.users.values():
            if isinstance(rec, dict):
                _normalize_record(rec)
        self.users = {k: v for k, v in self.users.items() if isinstance(v, dict)}

    def save(self):
        return save_json_atomic(self.path, self.users)

    def names(self) -> List[str]:
        """Profiles, most recently played first."""
        return sorted(self.users, key=lambda n: -float(self.users[n].get("last_played", 0) or 0))

    def find(self, name: str) -> Optional[str]:
        name = name.strip()
        if name in self.users:
            return name
        low = name.lower()
        for existing in self.users:
            if existing.lower() == low:
                return existing
        return None

    def create(self, name: str, password: str):
        """Returns (profile or None, error message)."""
        name = name.strip()
        err = validate_name(name)
        if err:
            return None, err
        if self.find(name):
            return None, "That name is taken."
        if len(password) < 1:
            return None, "Choose a password."
        if len(password) > MAX_PASSWORD_LEN:
            return None, "That password is too long."
        salt, digest = hash_password(password)
        self.users[name] = {"salt": salt, "password_hash": digest, "keys": 0,
                            "created_at": int(time.time())}
        _normalize_record(self.users[name])
        self.save()
        return Profile(name, self.users[name], self), ""

    def verify(self, name: str, password: str):
        """Returns (profile or None, error message)."""
        real = self.find(name)
        if real is None:
            return None, "No profile with that name."
        rec = self.users[real]
        try:
            _, digest = hash_password(password, rec.get("salt", ""))
        except (ValueError, TypeError):
            return None, "This profile's data is damaged."
        if not hmac.compare_digest(digest, rec.get("password_hash", "")):
            return None, "Incorrect password."
        return Profile(real, rec, self), ""

    def get(self, name: str) -> Optional[Profile]:
        real = self.find(name)
        if real is None:
            return None
        return Profile(real, self.users[real], self)

    def touch(self, profile: Profile):
        if not profile.is_guest:
            profile.record["last_played"] = time.time()
            self.save()

    def modify_keys(self, name: str, amount: int) -> bool:
        real = self.find(name)
        if real is None:
            return False
        rec = self.users[real]
        rec["keys"] = max(0, int(rec.get("keys", 0)) + int(amount))
        self.save()
        return True

    def delete_all(self):
        self.users = {}
        self.save()
