"""Code-protected admin tools: hazard switches, key grants and data resets."""

import pygame

from .. import config as C
from ..ui.widgets import Button, TextField, Toggle, draw_header, draw_key_hints
from ..util import format_int
from .base import MenuBackdrop, Scene

ROWS = 6


class AdminScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.unlocked = False
        self.backdrop = MenuBackdrop(app)
        self.message = ""
        self.message_col = C.TEXT
        self.message_t = 0.0
        self.armed = None       # which reset is waiting for a second click
        self.armed_t = 0.0
        self.scroll = 0

    # ------------------------------------------------------------------
    def layout(self):
        self.widgets = []
        self.back_btn = Button((C.WIDTH - 240, 64, 160, 50), "Back", self.back, style="ghost", icon="arrow_left", size=19)
        if not self.unlocked:
            cx = C.WIDTH // 2
            self.code = TextField((cx - 220, 380, 440, 58), "Admin code", password=True, max_len=12,
                                  on_submit=self.unlock, label="Code")
            self.go_btn = Button((cx - 220, 466, 440, 56), "Unlock", self.unlock, style="primary", icon="lock")
            self.widgets = [self.code, self.go_btn, self.back_btn]
            self.set_focus(self.code)
            return
        s = self.app.settings
        x, w = 80, 640
        self.widgets += [
            Toggle((x, 236, w, 64), "Disable sweepers", lambda: s.disable_pipes, self._setter("disable_pipes"),
                   desc="No sweeping walls. Runs are marked on the leaderboard."),
            Toggle((x, 312, w, 64), "Disable spinners", lambda: s.disable_spinners, self._setter("disable_spinners"),
                   desc="No roaming blades. Runs are marked on the leaderboard."),
        ]
        names = self.app.accounts.names()
        self.scroll = max(0, min(self.scroll, len(names) - ROWS))
        self.rows = names[self.scroll:self.scroll + ROWS]
        for i, name in enumerate(self.rows):
            y = 236 + i * 64
            self.widgets.append(Button((1300, y + 8, 80, 44), "-10", lambda n=name: self.keys(n, -10), style="ghost",
                                       size=17))
            self.widgets.append(Button((1392, y + 8, 80, 44), "+10", lambda n=name: self.keys(n, 10), size=17))
        self.lb_btn = Button((x, 560, 310, 54), self._label("leaderboard", "Reset leaderboard"),
                             lambda: self.reset("leaderboard"), style="danger", size=18)
        self.all_btn = Button((x + 330, 560, 310, 54), self._label("all", "Reset all progress"),
                              lambda: self.reset("all"), style="danger", size=18)
        self.widgets += [self.lb_btn, self.all_btn, self.back_btn]
        if self.focused_widget() is None:
            self.set_focus(self.widgets[0])

    def _label(self, key, text):
        return "Click again to confirm" if self.armed == key else text

    def _setter(self, name):
        def setter(v):
            setattr(self.app.settings, name, v)
            self.app.settings.save()
        return setter

    def say(self, text, col=C.TEXT):
        self.message = text
        self.message_col = col
        self.message_t = 3.0

    # ------------------------------------------------------------------
    def unlock(self):
        if self.code.value == C.ADMIN_CODE:
            self.unlocked = True
            self.app.audio.play("ui_select")
            self.layout()
        else:
            self.code.error = True
            self.code.value = ""
            self.app.audio.play("ui_error")
            self.say("Wrong code.", C.DANGER)

    def keys(self, name, amount):
        if self.app.accounts.modify_keys(name, amount):
            self.app.audio.play("purchase" if amount > 0 else "ui_move")
            rec = self.app.accounts.users[self.app.accounts.find(name)]
            self.say(f"{name} now has {format_int(rec.get('keys', 0))} keys.", C.SUCCESS)

    def reset(self, what):
        if self.armed != what:
            self.armed = what
            self.armed_t = 3.0
            self.app.audio.play("ui_error")
            self._relabel()
            return
        self.armed = None
        self.app.leaderboard.clear()
        if what == "leaderboard":
            self.say("Leaderboard cleared.", C.SUCCESS)
            self._relabel()
            return
        self.app.accounts.delete_all()
        self.app.sign_out()
        self.app.settings.last_profile = ""
        self.app.settings.save()
        from .profile import ProfileScene
        self.app.switch(ProfileScene(self.app))

    def _relabel(self):
        self.lb_btn.text = self._label("leaderboard", "Reset leaderboard")
        self.all_btn.text = self._label("all", "Reset all progress")

    # ------------------------------------------------------------------
    def handle_event(self, event):
        if self.unlocked and event.type == pygame.MOUSEWHEEL:
            names = self.app.accounts.names()
            new = max(0, min(self.scroll - event.y, len(names) - ROWS))
            if new != self.scroll:
                self.scroll = new
                self.layout()
            return True
        return super().handle_event(event)

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        self.message_t = max(0.0, self.message_t - dt)
        if self.armed:
            self.armed_t -= dt
            if self.armed_t <= 0:
                self.armed = None
                self._relabel()

    def draw(self, surf):
        g = self.g
        self.backdrop.draw(surf, self.time, dim=0.3)
        draw_header(surf, g, "Admin tools", icon="lock")
        if not self.unlocked:
            g.text(surf, "Enter the admin code to continue.", "body", 20, C.TEXT_DIM, (C.WIDTH // 2, 300), anchor="center")
            self.draw_widgets(surf)
        else:
            g.text(surf, "HAZARDS", "body_semibold", 13, C.TEXT_FAINT, (96, 206))
            g.text(surf, "DANGER ZONE", "body_semibold", 13, C.DANGER, (96, 530))
            panel = pygame.Rect(820, 190, 700, 64 * ROWS + 70)
            g.panel(surf, panel, radius=20, fill=(16, 20, 38), border=C.BORDER, fill_alpha=230)
            g.text(surf, "PROFILE KEYS", "body_semibold", 13, C.TEXT_FAINT, (panel.x + 28, panel.y + 18))
            if not self.rows:
                g.text(surf, "No profiles yet", "body", 18, C.TEXT_FAINT, (panel.centerx, panel.centery), anchor="center")
            accounts = self.app.accounts
            for i, name in enumerate(self.rows):
                y = 236 + i * 64 + 30
                rec = accounts.users.get(name, {})
                g.text(surf, name, "body_semibold", 20, C.TEXT, (panel.x + 28, y), anchor="midleft")
                g.icon(surf, "key", (panel.x + 330, y), 20, C.GOLD)
                g.number(surf, format_int(rec.get("keys", 0)), "display_bold", 22, C.GOLD, (panel.x + 348, y),
                         anchor="midleft")
            total = len(accounts.names())
            if total > ROWS:
                g.text(surf, f"{self.scroll + 1}-{self.scroll + len(self.rows)} of {total}  ·  scroll for more", "body", 14,
                       C.TEXT_FAINT, (panel.x + 28, panel.bottom - 22), anchor="midleft")
            self.draw_widgets(surf)
        if self.message_t > 0:
            a = min(1.0, self.message_t / 0.4)
            g.text(surf, self.message, "body_semibold", 19, self.message_col, (C.WIDTH // 2, C.HEIGHT - 96),
                   anchor="center", alpha=int(255 * a))
        draw_key_hints(surf, g, [("Tab", "Next"), ("Enter", "Select"), ("Esc", "Back")])
