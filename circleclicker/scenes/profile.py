"""Profile select / sign in / create."""

import math

import pygame

from .. import config as C
from ..progression import guest_profile
from ..ui.widgets import Button, TextField, draw_key_hints
from ..util import format_int, lerp_color
from .base import MenuBackdrop, Scene

AVATAR_COLORS = [(255, 86, 110), (84, 164, 255), (255, 216, 74), (176, 108, 255), (96, 228, 162),
                 (255, 148, 58), (96, 250, 222), (255, 116, 184)]


def avatar_color(name):
    return AVATAR_COLORS[sum(ord(c) for c in name.lower()) % len(AVATAR_COLORS)]


def draw_logo(surf, g, x, y, t, scale=1.0):
    """The animated three-ring mark plus the wordmark."""
    cx, cy = x + int(60 * scale), y + int(60 * scale)
    for i, (r, col) in enumerate(((56, C.ACCENT), (39, (255, 86, 110)), (22, C.GOLD))):
        rr = r * scale * (1 + 0.03 * math.sin(t * 2 + i))
        g.glow(surf, (cx, cy), rr * 1.6, col, 0.25)
        g.circle(surf, (cx, cy), rr, col, width=5 * scale)
    g.circle(surf, (cx, cy), 6 * scale, (245, 248, 255))
    tx = x + int(150 * scale)
    g.text(surf, "CIRCLE", "display_bold", int(58 * scale), C.TEXT, (tx, cy - int(4 * scale)), anchor="bottomleft")
    g.text(surf, "CLICKER", "display_bold", int(58 * scale), C.ACCENT, (tx, cy - int(10 * scale)), anchor="topleft")


class ProfileCard(Button):
    def __init__(self, rect, name, info, on_click):
        super().__init__(rect, name, on_click)
        self.name = name
        self.info = info
        self.selected = False

    def draw(self, surf, g, focus_ring=False):
        r = self.rect
        active = self.selected or self.hover > 0.05
        fill = lerp_color(C.SURFACE, C.SURFACE_2, max(self.hover, 1.0 if self.selected else 0.0))
        border = C.ACCENT if self.selected else lerp_color(C.BORDER, C.BORDER_BRIGHT, self.hover)
        g.panel(surf, r, radius=14, fill=fill, border=border, border_width=2 if self.selected else 1)
        if focus_ring and not self.selected:
            self.draw_focus(surf, g, 14)
        col = avatar_color(self.name)
        g.circle(surf, (r.x + 38, r.centery), 22, col)
        g.text(surf, self.name[:1].upper(), "display_bold", 24, (14, 16, 30), (r.x + 38, r.centery + 1), anchor="center")
        g.text(surf, self.name, "body_semibold", 22, C.TEXT, (r.x + 74, r.centery - 11), anchor="midleft")
        g.text(surf, self.info, "body", 15, C.TEXT_DIM if active else C.TEXT_FAINT, (r.x + 74, r.centery + 13),
               anchor="midleft")
        g.icon(surf, "arrow_right", (r.right - 26, r.centery), 18, C.TEXT_DIM if active else C.TEXT_FAINT)


class ProfileScene(Scene):
    PANEL = pygame.Rect(900, 118, 560, 664)

    def __init__(self, app):
        super().__init__(app)
        self.mode = "list"  # list | password | create
        self.selected = None
        self.error = ""
        self.scroll = 0
        self.backdrop = MenuBackdrop(app)
        last = app.settings.last_profile
        if last and app.accounts.find(last):
            self.selected = app.accounts.find(last)

    # ------------------------------------------------------------------
    def layout(self):
        self.widgets = []
        p = self.PANEL
        x = p.x + 36
        w = p.w - 72
        if self.mode == "list":
            names = self.app.accounts.names()
            y = p.y + 110
            visible = names[self.scroll:self.scroll + 6]
            for name in visible:
                card = ProfileCard((x, y, w, 70), name, self._info(name), on_click=lambda n=name: self._pick(n))
                self.widgets.append(card)
                y += 80
            if not names:
                y += 10
            self.new_btn = Button((x, p.bottom - 150, w, 56), "New profile", self._start_create, style="primary",
                                  icon="plus")
            self.guest_btn = Button((x, p.bottom - 84, (w - 12) // 2, 50), "Play as guest", self._guest, style="ghost",
                                    size=19)
            self.quit_btn = Button((x + (w + 12) // 2, p.bottom - 84, (w - 12) // 2, 50), "Quit", self.app.quit,
                                   style="ghost", size=19, icon="exit")
            self.widgets += [self.new_btn, self.guest_btn, self.quit_btn]
            focus = None
            for wdg in self.widgets:
                if isinstance(wdg, ProfileCard) and wdg.name == self.selected:
                    focus = wdg
            self.set_focus(focus or (self.widgets[0] if names else self.new_btn))
        elif self.mode == "password":
            self.card = ProfileCard((x, p.y + 110, w, 70), self.selected, self._info(self.selected), on_click=None)
            self.card.selected = True
            self.card.focusable = False
            self.pw = TextField((x, p.y + 240, w, 58), "Password", password=True, max_len=64, on_submit=self._sign_in,
                                label="Password")
            self.go_btn = Button((x, p.y + 330, w, 56), "Sign in", self._sign_in, style="primary", icon="play")
            self.back_btn = Button((x, p.bottom - 84, w, 50), "Choose a different profile", self._to_list, style="ghost",
                                   size=19)
            self.widgets = [self.card, self.pw, self.go_btn, self.back_btn]
            self.set_focus(self.pw)
        else:
            self.name_field = TextField((x, p.y + 140, w, 58), "Your name", max_len=16, label="Name",
                                        on_submit=lambda: self.set_focus(self.pw))
            self.pw = TextField((x, p.y + 250, w, 58), "Choose a password", password=True, max_len=64,
                                on_submit=self._create, label="Password")
            self.go_btn = Button((x, p.y + 340, w, 56), "Create profile", self._create, style="primary", icon="check")
            self.back_btn = Button((x, p.bottom - 84, w, 50), "Cancel", self._to_list, style="ghost", size=19)
            self.widgets = [self.name_field, self.pw, self.go_btn, self.back_btn]
            self.set_focus(self.name_field)

    def _info(self, name):
        prof = self.app.accounts.get(name)
        if prof is None:
            return ""
        best = prof.stats.get("best_score", 0)
        return f"{prof.keys} keys  ·  best {format_int(best)}" if best else f"{prof.keys} keys  ·  no runs yet"

    # ------------------------------------------------------------------
    def _pick(self, name):
        self.selected = name
        self.mode = "password"
        self.error = ""
        self.layout()

    def _to_list(self):
        self.mode = "list"
        self.error = ""
        self.layout()

    def _start_create(self):
        self.mode = "create"
        self.error = ""
        self.layout()

    def _guest(self):
        self.app.sign_in(guest_profile())
        self._enter_menu()

    def _sign_in(self):
        prof, err = self.app.accounts.verify(self.selected, self.pw.value)
        if prof is None:
            self.error = err
            self.pw.error = True
            self.pw.value = ""
            self.app.audio.play("ui_error")
            return
        self.app.audio.play("ui_select")
        self.app.sign_in(prof)
        self._enter_menu()

    def _create(self):
        prof, err = self.app.accounts.create(self.name_field.value, self.pw.value)
        if prof is None:
            self.error = err
            self.app.audio.play("ui_error")
            if "password" in err.lower():
                self.pw.error = True
            else:
                self.name_field.error = True
            return
        self.app.audio.play("purchase")
        self.app.sign_in(prof)
        self._enter_menu()

    def _enter_menu(self):
        from .menu import MenuScene
        self.app.switch(MenuScene(self.app))

    def back(self):
        if self.mode != "list":
            self._to_list()
        else:
            self.app.quit()

    def handle_event(self, event):
        if event.type == pygame.MOUSEWHEEL and self.mode == "list":
            n = len(self.app.accounts.names())
            new = max(0, min(max(0, n - 6), self.scroll - event.y))
            if new != self.scroll:
                self.scroll = new
                self.layout()
            return True
        return super().handle_event(event)

    # ------------------------------------------------------------------
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)

    def draw(self, surf):
        g = self.g
        t = self.time
        self.backdrop.draw(surf, t)
        draw_logo(surf, g, 130, 300, t, 1.25)
        g.text(surf, "Fast. Precise. Addictive.", "body_medium", 26, C.GOLD, (135, 470))
        g.text_block(surf, "Pop circles before they escape, chain hits into combos and survive the waves. "
                           "New enemies arrive as you go deeper.", "body", 20, C.TEXT_DIM, (135, 520), 560)
        p = self.PANEL
        g.panel(surf, p, radius=24, fill=(16, 20, 38), border=C.BORDER, fill_alpha=235, shadow=True)
        if self.mode == "list":
            g.text(surf, "Who's playing?", "display_bold", 32, C.TEXT, (p.x + 36, p.y + 34))
            n = len(self.app.accounts.names())
            sub = "Choose your profile" if n else "Create a profile to save keys, upgrades and scores."
            g.text(surf, sub, "body", 17, C.TEXT_DIM, (p.x + 36, p.y + 76))
            if n > 6:
                g.text(surf, f"{self.scroll + 1}-{min(n, self.scroll + 6)} of {n}  ·  scroll for more", "body", 14,
                       C.TEXT_FAINT, (p.centerx, p.bottom - 166), anchor="center")
        elif self.mode == "password":
            g.text(surf, "Welcome back", "display_bold", 32, C.TEXT, (p.x + 36, p.y + 34))
            g.text(surf, "Enter your password to continue", "body", 17, C.TEXT_DIM, (p.x + 36, p.y + 76))
        else:
            g.text(surf, "New profile", "display_bold", 32, C.TEXT, (p.x + 36, p.y + 34))
            g.text(surf, "Keys, upgrades and scores are saved to your profile.", "body", 17, C.TEXT_DIM,
                   (p.x + 36, p.y + 76))
        self.draw_widgets(surf)
        if self.error:
            anchor_w = self.pw
            g.text(surf, self.error, "body_medium", 17, C.DANGER, (anchor_w.rect.x + 2, anchor_w.rect.bottom + 8))
        hints = [("Enter", "Select"), ("Tab", "Next field"), ("Esc", "Back" if self.mode != "list" else "Quit")]
        draw_key_hints(surf, g, hints)
