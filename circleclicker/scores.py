"""Leaderboard storage (high_scores.json).

Entries keep the original fields (``round_reached``, a display ``difficulty``
string and the assist flags) alongside the new ones, so the file stays readable
by the original game and old files load here.
"""

import re
import time
from dataclasses import dataclass, field
from typing import List, Optional

from . import config
from .game import difficulty as D
from .util import load_json, save_json_atomic

KEEP_PER_CATEGORY = 25
_LEGACY_RE = re.compile(r"^\s*(\w+)\s*\((\w+)\)\s*(?:(\d+)s)?")


@dataclass
class ScoreEntry:
    name: str
    score: int
    wave: int
    difficulty: str = "medium"
    mode: str = D.ENDLESS
    time_limit: int = 0
    accuracy: float = 0.0
    max_combo: int = 0
    kills: int = 0
    assists: List[str] = field(default_factory=list)
    date: str = ""
    daily: str = ""

    @property
    def category(self):
        return (self.difficulty, self.mode, self.time_limit if self.mode == D.TIMED else 0,
                self.daily if self.mode == D.DAILY else "")

    def display_difficulty(self):
        name = D.get(self.difficulty).name
        text = f"{name} ({D.MODE_NAMES.get(self.mode, 'Endless')})"
        if self.mode == D.TIMED:
            text += f" {self.time_limit}s"
        return text

    def to_json(self):
        return {
            # legacy-compatible fields
            "name": self.name,
            "score": int(self.score),
            "round_reached": int(self.wave),
            "difficulty": self.display_difficulty(),
            "click_radius_helper": "aim" in self.assists,
            "pipes_disabled": "no_pipes" in self.assists,
            "spinners_disabled": "no_spinners" in self.assists,
            "keys": 0,
            # v2 fields
            "v": 2,
            "diff": self.difficulty,
            "mode": self.mode,
            "time_limit": int(self.time_limit),
            "accuracy": round(float(self.accuracy), 4),
            "max_combo": int(self.max_combo),
            "kills": int(self.kills),
            "assists": list(self.assists),
            "date": self.date,
            "daily": self.daily,
        }

    @classmethod
    def from_json(cls, data: dict) -> Optional["ScoreEntry"]:
        try:
            name = str(data["name"])
            score = int(data["score"])
        except (KeyError, TypeError, ValueError):
            return None
        if data.get("v") == 2:
            return cls(
                name=name, score=score, wave=int(data.get("round_reached", 0)),
                difficulty=D.get(data.get("diff", "medium")).key,
                mode=data.get("mode", D.ENDLESS),
                time_limit=int(data.get("time_limit", 0) or 0),
                accuracy=float(data.get("accuracy", 0.0) or 0.0),
                max_combo=int(data.get("max_combo", 0) or 0),
                kills=int(data.get("kills", 0) or 0),
                assists=list(data.get("assists", []) or []),
                date=str(data.get("date", "")),
                daily=str(data.get("daily", "")),
            )
        # Legacy entry: "Medium (Endless)" / "Hard (Timed) 60s"
        diff_key, mode, limit = "medium", D.ENDLESS, 0
        m = _LEGACY_RE.match(str(data.get("difficulty", "")))
        if m:
            diff_key = D.get(m.group(1)).key
            mode = D.TIMED if m.group(2).lower() == "timed" else D.ENDLESS
            limit = int(m.group(3)) if (m.group(3) and mode == D.TIMED) else 0
        assists = []
        if data.get("click_radius_helper"):
            assists.append("aim")
        if data.get("pipes_disabled"):
            assists.append("no_pipes")
        if data.get("spinners_disabled"):
            assists.append("no_spinners")
        return cls(name=name, score=score, wave=int(data.get("round_reached", 0) or 0),
                   difficulty=diff_key, mode=mode, time_limit=limit, assists=assists)


class Leaderboard:
    def __init__(self, path=None):
        self.path = path or config.data_path(config.SCORES_FILE)
        raw = load_json(self.path, [])
        self.entries: List[ScoreEntry] = []
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict):
                    entry = ScoreEntry.from_json(item)
                    if entry is not None:
                        self.entries.append(entry)
        self._sort()

    def _sort(self):
        self.entries.sort(key=lambda e: (-e.score, -e.wave))

    def save(self):
        return save_json_atomic(self.path, [e.to_json() for e in self.entries])

    def top(self, difficulty, mode, time_limit=0, daily="", limit=10) -> List[ScoreEntry]:
        cat = (difficulty, mode, time_limit if mode == D.TIMED else 0, daily if mode == D.DAILY else "")
        return [e for e in self.entries if e.category == cat][:limit]

    def personal_best(self, name, difficulty, mode, time_limit=0, daily="") -> Optional[ScoreEntry]:
        for e in self.top(difficulty, mode, time_limit, daily, limit=10_000):
            if e.name.lower() == name.lower():
                return e
        return None

    def submit(self, entry: ScoreEntry):
        """Add a run. Keeps one best entry per player per category.

        Returns (rank or None, is_personal_best).
        """
        if not entry.date:
            entry.date = time.strftime("%Y-%m-%d")
        existing = None
        for e in self.entries:
            if e.category == entry.category and e.name.lower() == entry.name.lower():
                existing = e
                break
        improved = existing is None or entry.score > existing.score or (
            entry.score == existing.score and entry.wave > existing.wave)
        if improved:
            if existing is not None:
                self.entries.remove(existing)
            self.entries.append(entry)
            self._sort()
            self._trim(entry.category)
            self.save()
        ranked = self.top(entry.difficulty, entry.mode, entry.time_limit, entry.daily, limit=KEEP_PER_CATEGORY)
        rank = None
        for i, e in enumerate(ranked):
            if e is entry or (not improved and e is existing):
                rank = i + 1
                break
        return rank, improved

    def _trim(self, category):
        in_cat = [e for e in self.entries if e.category == category]
        for extra in in_cat[KEEP_PER_CATEGORY:]:
            self.entries.remove(extra)

    def clear(self):
        self.entries = []
        self.save()
