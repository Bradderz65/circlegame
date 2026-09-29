"""Main menu."""

import pygame

from .. import config as C
from ..game import difficulty as D
from ..game import modifiers as M
from ..progression import ACHIEVEMENTS
from ..ui.widgets import Button, draw_key_hints
from ..util import approach, format_int, lerp_color
from .base import MenuBackdrop, Scene
from .profile import avatar_color, draw_logo


class NavItem(Button):
    def __init__(self, rect, text, on_click, icon, hint=""):
        super().__init__(rect, text, on_click, icon=icon)
        self.hint = hint
        self.shift = 0.0

    def update(self, dt, mouse):
        super().update(dt, mouse)
        self.shift = approach(self.shift, 1.0 if (self.focused or self.hovered) else 0.0, 14.0, dt)

    def draw(self, surf, g, focus_ring=False):
        r = self.rect
        s = self.shift
        if s > 0.01:
            g.panel(surf, r, radius=14, fill=C.SURFACE_2, border=C.BORDER, fill_alpha=int(200 * s),
                    border_alpha=int(255 * s))
            bar = pygame.Rect(r.x + 8, r.y + 14, 4, r.h - 28)
            g.pill(surf, bar, C.ACCENT, alpha=int(255 * s))
        col = lerp_color(C.TEXT_DIM, C.TEXT, s)
        icol = lerp_color(C.TEXT_FAINT, C.ACCENT, s)
        x = r.x + 30 + int(8 * s)
        g.icon(surf, self.icon, (x + 13, r.centery), 26, icol)
        g.text(surf, self.text, "body_semibold", 26, col, (x + 42, r.centery), anchor="midleft")
        if self.hint:
            g.text(surf, self.hint, "body_medium", 15, lerp_color(C.TEXT_FAINT, C.TEXT_DIM, s),
                   (r.right - 20, r.centery), anchor="midright")


class MenuScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.backdrop = MenuBackdrop(app)
        self.today = M.today()
        self.daily = M.daily_modifier(self.today)

    def layout(self):
        items = [
            ("Play", self.play, "play", "Space"),
            ("Sandbox", self.sandbox, "sandbox", "S"),
            ("Upgrades", self.store, "cart", "U"),
            ("Leaderboard", self.scores, "trophy", "L"),
            ("Codex", self.codex, "book", "C"),
            ("Settings", self.settings, "gear", "O"),
            ("Switch profile", self.switch_profile, "user", ""),
            ("Quit", self.app.quit, "exit", "Q"),
        ]
        self.widgets = []
        y = 250
        for text, fn, icon, hint in items:
            self.widgets.append(NavItem((90, y, 470, 60), text, fn, icon, hint))
            y += 66
        prof = self.app.profile
        self.daily_btn = Button((1004, 670, 220, 50), "Play daily", self.play_daily, style="gold", icon="calendar", size=19)
        self.widgets.append(self.daily_btn)
        if prof is not None and prof.is_guest:
            self.create_btn = Button((1250, 670, 250, 50), "Create profile", self.switch_profile, style="secondary",
                                     icon="user", size=19)
            self.widgets.append(self.create_btn)
        if self.focused_widget() is None:
            self.set_focus(self.widgets[0])

    # -- actions --------------------------------------------------------
    def play(self):
        from .setup import SetupScene
        self.app.push(SetupScene(self.app), fade=True)

    def play_daily(self):
        from .setup import SetupScene
        self.app.push(SetupScene(self.app, mode=D.DAILY), fade=True)

    def sandbox(self):
        from .play import PlayScene
        self.app.push(PlayScene(self.app, mode=D.SANDBOX), fade=True)

    def store(self):
        from .store import StoreScene
        self.app.push(StoreScene(self.app), fade=True)

    def scores(self):
        from .leaderboard import LeaderboardScene
        self.app.push(LeaderboardScene(self.app), fade=True)

    def codex(self):
        from .codex import CodexScene
        self.app.push(CodexScene(self.app), fade=True)

    def settings(self):
        from .settings_scene import SettingsScene
        self.app.push(SettingsScene(self.app), fade=True)

    def switch_profile(self):
        from .profile import ProfileScene
        self.app.sign_out()
        self.app.switch(ProfileScene(self.app))

    def back(self):
        self.app.quit()

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and not event.mod & (pygame.KMOD_CTRL | pygame.KMOD_ALT):
            shortcuts = {pygame.K_SPACE: self.play, pygame.K_s: self.sandbox, pygame.K_u: self.store,
                         pygame.K_l: self.scores, pygame.K_h: self.scores, pygame.K_c: self.codex,
                         pygame.K_o: self.settings, pygame.K_q: self.app.quit}
            if event.key == pygame.K_SPACE and self.app.keyboard_mode and self.focused_widget() is not None:
                return super().handle_event(event)
            fn = shortcuts.get(event.key)
            if fn is not None:
                self.app.audio.play("ui_select")
                fn()
                return True
        return super().handle_event(event)

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)

    # -- drawing ---------------------------------------------------------
    def draw(self, surf):
        g = self.g
        t = self.time
        self.backdrop.draw(surf, t)
        draw_logo(surf, g, 80, 70, t, 0.85)
        self._draw_profile(surf)
        self._draw_daily(surf)
        self.draw_widgets(surf)
        g.text(surf, f"v{self.app.version}", "body", 14, C.TEXT_FAINT, (C.WIDTH - 24, C.HEIGHT - 20), anchor="bottomright")
        draw_key_hints(surf, g, [("↑↓", "Navigate"), ("Enter", "Select"), ("F11", "Fullscreen"), ("Esc", "Quit")],
                       x=90, y=C.HEIGHT - 40)

    def _draw_profile(self, surf):
        g = self.g
        prof = self.app.profile
        rect = pygame.Rect(980, 110, 540, 300)
        g.panel(surf, rect, radius=22, fill=(16, 20, 38), border=C.BORDER, fill_alpha=235, shadow=True)
        name = prof.name if prof else "Guest"
        col = avatar_color(name)
        g.circle(surf, (rect.x + 62, rect.y + 64), 34, col)
        g.text(surf, name[:1].upper(), "display_bold", 36, (14, 16, 30), (rect.x + 62, rect.y + 66), anchor="center")
        g.text(surf, name, "display_bold", 32, C.TEXT, (rect.x + 114, rect.y + 36))
        if prof is None or prof.is_guest:
            g.text(surf, "Playing as a guest", "body_medium", 17, C.TEXT_DIM, (rect.x + 116, rect.y + 78))
            g.text_block(surf, "Guest runs aren't saved - no keys, upgrades or leaderboard entries. "
                               "Create a profile to keep your progress.", "body", 17, C.TEXT_FAINT,
                         (rect.x + 30, rect.y + 130), rect.w - 60)
            return
        g.icon(surf, "key", (rect.x + 126, rect.y + 90), 22, C.GOLD)
        g.text(surf, f"{prof.keys} keys", "body_semibold", 18, C.GOLD, (rect.x + 144, rect.y + 90), anchor="midleft")
        s = prof.stats
        acc = f"{100 * s['hits'] / s['clicks']:.0f}%" if s["clicks"] else "-"
        stats = [("Best score", format_int(s["best_score"])), ("Best wave", str(s["best_wave"] or "-")),
                 ("Runs", format_int(s["runs"])), ("Accuracy", acc)]
        x0 = rect.x + 30
        cw = (rect.w - 60) // 4
        for i, (label, value) in enumerate(stats):
            x = x0 + i * cw
            g.text(surf, label.upper(), "body_semibold", 12, C.TEXT_FAINT, (x, rect.y + 138))
            g.number(surf, value, "display_bold", 28, C.TEXT, (x, rect.y + 158))
        got = len(prof.record["achievements"])
        g.text(surf, "ACHIEVEMENTS", "body_semibold", 12, C.TEXT_FAINT, (x0, rect.y + 222))
        g.text(surf, f"{got} / {len(ACHIEVEMENTS)}", "body_semibold", 15, C.TEXT_DIM, (rect.right - 30, rect.y + 222),
               anchor="topright")
        bar = pygame.Rect(x0, rect.y + 248, rect.w - 60, 8)
        g.pill(surf, bar, C.SURFACE_3)
        if got:
            g.pill(surf, pygame.Rect(bar.x, bar.y, max(8, int(bar.w * got / len(ACHIEVEMENTS))), bar.h), C.SUCCESS)

    def _draw_daily(self, surf):
        g = self.g
        rect = pygame.Rect(980, 440, 540, 300)
        g.panel(surf, rect, radius=22, fill=(16, 20, 38), border=C.BORDER, fill_alpha=235, shadow=True)
        g.icon(surf, "calendar", (rect.x + 44, rect.y + 46), 30, C.GOLD)
        g.text(surf, "Daily Challenge", "display_bold", 26, C.TEXT, (rect.x + 72, rect.y + 30))
        g.text(surf, self.today, "body_medium", 16, C.TEXT_FAINT, (rect.right - 30, rect.y + 38), anchor="topright")
        g.text(surf, self.daily.name, "body_semibold", 22, C.GOLD, (rect.x + 30, rect.y + 92))
        g.text_block(surf, self.daily.description + "  Same seed for everyone today, on Medium.", "body", 17,
                     C.TEXT_DIM, (rect.x + 30, rect.y + 126), rect.w - 60)
        prof = self.app.profile
        best = None
        if prof is not None and not prof.is_guest:
            best = self.app.leaderboard.personal_best(prof.name, "medium", D.DAILY, daily=self.today)
        text = f"Your best today: {format_int(best.score)}" if best else "Not played yet today"
        g.text(surf, text, "body_medium", 16, C.TEXT_FAINT, (rect.x + 30, rect.y + 196))
