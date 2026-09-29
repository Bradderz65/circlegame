"""Settings: audio, display and comfort options, plus the admin entry point."""

import pygame

from .. import config as C
from ..settings import FPS_CAPS
from ..ui.widgets import Button, Segmented, Slider, Toggle, draw_header, draw_key_hints
from .base import MenuBackdrop, Scene

TABS = [("audio", "Audio"), ("display", "Display"), ("gameplay", "Gameplay")]


class SettingsScene(Scene):
    hide_overlays_below = True

    def __init__(self, app, in_game=False):
        super().__init__(app)
        self.tab = "audio"
        self.in_game = in_game
        self.backdrop = MenuBackdrop(app)
        self.music = None if in_game else "menu"
        self.veil = pygame.Surface((C.WIDTH, C.HEIGHT))
        self.veil.fill((6, 8, 18))
        self.veil.set_alpha(225)

    @property
    def s(self):
        return self.app.settings

    def _set(self, name):
        def setter(v):
            setattr(self.s, name, v)
            self.s.save()
            if name in ("master_volume", "music_volume", "sfx_volume", "music_enabled"):
                self.app.audio.apply_volumes()
            if name == "sfx_volume":
                self.app.audio.play("pop5")
        return setter

    def _get(self, name):
        return lambda: getattr(self.s, name)

    def layout(self):
        self.widgets = []
        self.tabs = Segmented((80, 176, 480, 50), TABS, lambda: self.tab, self.set_tab, size=18)
        self.widgets.append(self.tabs)
        x, w = 80, 760
        y = 262
        row = 76
        if self.tab == "audio":
            self.widgets += [
                Slider((x, y, w, 70), "Master volume", self._get("master_volume"), self._set("master_volume")),
                Slider((x, y + row, w, 70), "Music volume", self._get("music_volume"), self._set("music_volume")),
                Slider((x, y + 2 * row, w, 70), "Sound effects", self._get("sfx_volume"), self._set("sfx_volume")),
                Toggle((x, y + 3 * row, w, 64), "Music", self._get("music_enabled"), self._set("music_enabled"),
                       desc="Turn the soundtrack on or off"),
            ]
        elif self.tab == "display":
            caps = [(c, f"{c}" if c else "Max") for c in FPS_CAPS]
            self.widgets += [
                Toggle((x, y, w, 64), "Fullscreen", self._get("fullscreen"), lambda v: self.app.toggle_fullscreen(),
                       desc="Also F11 or Alt+Enter"),
                Toggle((x, y + row, w, 64), "V-Sync", self._get("vsync"), self._set_vsync,
                       desc="Match your monitor's refresh rate - no tearing"),
                Toggle((x, y + 2 * row, w, 64), "Show FPS", self._get("show_fps"), self._set("show_fps"),
                       desc="Frame rate counter in the corner (F3)"),
                Toggle((x, y + 3 * row, w, 64), "Animated background", self._get("dynamic_background"),
                       self._set("dynamic_background"), desc="Drifting, twinkling stars"),
            ]
            self.fps_seg = Segmented((x, y + 4 * row + 30, w, 50), caps, self._get("fps_cap"), self._set("fps_cap"), size=17)
            self.widgets.append(self.fps_seg)
        else:
            self.widgets += [
                Toggle((x, y, w, 64), "Screen shake", self._get("screen_shake"), self._set("screen_shake"),
                       desc="Shake the arena on hits and explosions"),
                Toggle((x, y + row, w, 64), "Reduce flashing", self._get("reduced_flashing"), self._set("reduced_flashing"),
                       desc="Replace screen flashes and blinking with gentle edge glows"),
                Toggle((x, y + 2 * row, w, 64), "Sweeper warning flash", self._get("pipe_warning"), self._set("pipe_warning"),
                       desc="Tint the screen when a sweeper is about to enter"),
                Toggle((x, y + 3 * row, w, 64), "Hints", self._get("show_hints"), self._set("show_hints"),
                       desc="Tips during your first runs"),
                Slider((x, y + 4 * row, w, 70), "Aim assist radius", self._get("assist_radius"), self._set_radius,
                       lo=10, hi=100, step=5, fmt=lambda v: f"{int(v)} px"),
            ]
        self.admin_btn = Button((C.WIDTH - 420, C.HEIGHT - 130, 340, 54), "Admin tools", self.admin, style="ghost",
                                icon="lock", size=19)
        self.admin_btn.visible = not self.in_game
        self.back_btn = Button((C.WIDTH - 240, 64, 160, 50), "Back", self.back, style="ghost", icon="arrow_left", size=19)
        self.widgets += [self.admin_btn, self.back_btn]
        self.set_focus(self.tabs)

    def _set_vsync(self, v):
        self.s.vsync = v
        self.s.save()
        self.app.apply_vsync()

    def _set_radius(self, v):
        self.s.assist_radius = int(v)
        self.s.save()

    def set_tab(self, tab):
        if tab != self.tab:
            self.tab = tab
            self.layout()

    def admin(self):
        from .admin import AdminScene
        self.app.push(AdminScene(self.app), fade=True)

    def update(self, dt):
        super().update(dt)
        if not self.in_game:
            self.backdrop.update(dt)

    def draw(self, surf):
        g = self.g
        if self.in_game:
            # the paused game is underneath - keep it visible but dim
            surf.blit(self.veil, (0, 0))
        else:
            self.backdrop.draw(surf, self.time, dim=0.3)
        draw_header(surf, g, "Settings", icon="gear")
        self.draw_widgets(surf)
        if self.tab == "display":
            g.text(surf, "FRAME RATE LIMIT", "body_semibold", 13, C.TEXT_FAINT, (82, self.fps_seg.rect.y - 22))
        side = pygame.Rect(900, 262, 620, 300)
        g.panel(surf, side, radius=20, fill=(16, 20, 38), border=C.BORDER, fill_alpha=220)
        tips = {
            "audio": ("Sound", "Every effect is generated on the fly. Pops rise in pitch as your combo grows."),
            "display": ("Performance", f"The game renders at {C.WIDTH}x{C.HEIGHT} and your graphics card scales it to "
                                        "your screen, so it runs the same everywhere. V-Sync is on by default."),
            "gameplay": ("Comfort", "Aim assist is an upgrade from the store - buy it, then set its radius here. "
                                    "Runs that use aim assist are marked on the leaderboard."),
        }[self.tab]
        g.text(surf, tips[0], "display_bold", 24, C.TEXT, (side.x + 28, side.y + 26))
        g.text_block(surf, tips[1], "body", 18, C.TEXT_DIM, (side.x + 28, side.y + 70), side.w - 56, line_gap=1.4)
        if self.tab == "display":
            g.text(surf, f"Currently {self.app.fps:.0f} FPS", "body_semibold", 18, C.SUCCESS, (side.x + 28, side.bottom - 44))
        draw_key_hints(surf, g, [("↑↓", "Move"), ("←→", "Adjust"), ("Enter", "Toggle"), ("Esc", "Back")])

    # Settings is a transparent overlay when opened from the pause menu
    @property
    def transparent(self):
        return self.in_game
