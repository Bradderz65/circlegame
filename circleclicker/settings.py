"""Player settings, persisted to settings.json."""

from dataclasses import asdict, dataclass, fields

from . import config
from .util import clamp, load_json, save_json_atomic

FPS_CAPS = (60, 120, 144, 165, 240, 0)  # 0 = unlimited


@dataclass
class Settings:
    # Audio
    master_volume: float = 0.8
    music_volume: float = 0.45
    sfx_volume: float = 0.8
    music_enabled: bool = True
    # Display
    fullscreen: bool = False
    vsync: bool = True
    fps_cap: int = 240
    show_fps: bool = False
    # Comfort / accessibility
    screen_shake: bool = True
    reduced_flashing: bool = False
    pipe_warning: bool = True
    dynamic_background: bool = True
    show_hints: bool = True
    assist_radius: int = 30
    # Gameplay overrides (admin only - they flag scores)
    disable_pipes: bool = False
    disable_spinners: bool = False
    # Remembered choices
    last_profile: str = ""
    last_difficulty: str = "medium"
    last_mode: str = "endless"
    last_time_limit: int = 90

    def sanitize(self):
        self.master_volume = clamp(float(self.master_volume), 0.0, 1.0)
        self.music_volume = clamp(float(self.music_volume), 0.0, 1.0)
        self.sfx_volume = clamp(float(self.sfx_volume), 0.0, 1.0)
        self.assist_radius = int(clamp(int(self.assist_radius), 10, 100))
        if self.fps_cap not in FPS_CAPS:
            self.fps_cap = 240
        return self

    # ------------------------------------------------------------------
    @classmethod
    def load(cls):
        path = config.data_path(config.SETTINGS_FILE)
        raw = load_json(path, None)
        settings = cls()
        if isinstance(raw, dict):
            names = {f.name for f in fields(cls)}
            for key, value in raw.items():
                if key in names:
                    expected = type(getattr(settings, key))
                    try:
                        setattr(settings, key, expected(value))
                    except (TypeError, ValueError):
                        pass
        else:
            settings._import_legacy()
        return settings.sanitize()

    def _import_legacy(self):
        """Carry over options from the original accessibility_settings.json."""
        legacy = load_json(config.data_path(config.LEGACY_ACCESSIBILITY_FILE), None)
        if not isinstance(legacy, dict):
            return
        acc = legacy.get("accessibility", {}) or {}
        mapping = {
            "pipe_warning_flash": "pipe_warning",
            "dynamic_background": "dynamic_background",
            "disable_pipes": "disable_pipes",
            "disable_spinners": "disable_spinners",
            "music_enabled": "music_enabled",
        }
        for old, new in mapping.items():
            if old in acc:
                setattr(self, new, bool(acc[old]))
        if "click_radius" in legacy:
            try:
                self.assist_radius = int(legacy["click_radius"])
            except (TypeError, ValueError):
                pass

    def save(self):
        self.sanitize()
        return save_json_atomic(config.data_path(config.SETTINGS_FILE), asdict(self))
