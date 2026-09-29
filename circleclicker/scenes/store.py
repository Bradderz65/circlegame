"""Upgrades store. Owned upgrades can be switched on and off here too."""

import math

import pygame

from .. import config as C
from ..progression import UPGRADES
from ..ui.widgets import Button, Widget, draw_header, draw_key_hints
from ..util import approach, lerp_color
from .base import MenuBackdrop, Scene


class StoreCard(Widget):
    def __init__(self, rect, upgrade, scene):
        super().__init__(rect)
        self.up = upgrade
        self.scene = scene
        self.shake = 0.0

    def activate(self):
        return self.scene.act(self)

    def on_mouse_down(self, pos):
        if self.contains(pos):
            self.pressed = True
            return True
        return False

    def on_mouse_up(self, pos):
        was = self.pressed
        self.pressed = False
        if was and self.contains(pos):
            return self.activate()
        return False

    def update(self, dt, mouse):
        super().update(dt, mouse)
        self.shake = max(0.0, self.shake - dt * 2.5)

    def state(self):
        prof = self.scene.app.profile
        up = self.up
        if prof is None or prof.is_guest:
            return "guest", None
        lvl = prof.level(up.key)
        cost = prof.next_cost(up.key)
        if up.cosmetic:
            if lvl:
                return ("in_use" if prof.reticle == up.key.split("_", 1)[1] else "use"), None
            return ("buy" if prof.keys >= cost else "poor"), cost
        if up.toggleable and lvl:
            return ("on" if prof.is_active(up.key) else "off"), None
        if cost is None:
            return "maxed", None
        return ("buy" if prof.keys >= cost else "poor"), cost

    def draw(self, surf, g, focus_ring=False):
        up = self.up
        dx = int(math.sin(self.shake * 40) * 8 * self.shake)
        r = self.rect.move(dx, -int(4 * self.hover))
        state, cost = self.state()
        owned = state in ("on", "off", "maxed", "use", "in_use") or (self.scene.level(up) > 0)
        border = C.SUCCESS if state in ("on", "in_use") else lerp_color(C.BORDER, C.BORDER_BRIGHT, self.hover)
        g.panel(surf, r, radius=20, fill=lerp_color(C.SURFACE, C.SURFACE_2, self.hover), border=border,
                border_width=2 if state in ("on", "in_use") else 1)
        if focus_ring:
            self.draw_focus(surf, g, 20)
        icon_col = C.GOLD if not up.cosmetic else C.ACCENT
        g.circle(surf, (r.x + 50, r.y + 50), 30, (30, 34, 58))
        g.icon(surf, up.icon, (r.x + 50, r.y + 50), 34, icon_col)
        g.text(surf, up.name, "display_bold", 23, C.TEXT, (r.x + 96, r.y + 22))
        g.text_block(surf, up.description, "body", 16, C.TEXT_DIM, (r.x + 96, r.y + 58), r.w - 124, line_gap=1.25)
        # footer action
        fy = r.bottom - 32
        if up.max_level > 1:
            lvl = self.scene.level(up)
            for i in range(up.max_level):
                g.circle(surf, (r.x + 34 + i * 18, fy), 5.5, C.GOLD if i < lvl else (70, 76, 104))
            owned = False
        if state == "guest":
            g.text(surf, "Sign in to buy", "body_medium", 16, C.TEXT_FAINT, (r.x + 28, fy), anchor="midleft")
        elif state in ("buy", "poor"):
            pill = pygame.Rect(r.right - 150, fy - 20, 124, 40)
            col = C.GOLD if state == "buy" else C.SURFACE_3
            g.pill(surf, pill, col)
            fg = (40, 26, 4) if state == "buy" else C.TEXT_FAINT
            g.icon(surf, "key", (pill.x + 28, pill.centery), 20, fg)
            g.text(surf, f"Buy  {cost}", "body_bold", 18, fg, (pill.x + 44, pill.centery), anchor="midleft")
            if state == "poor":
                need = cost - self.scene.app.profile.keys
                g.text(surf, f"{need} more key{'s' if need != 1 else ''}", "body", 15, C.TEXT_FAINT, (pill.x - 12, fy),
                       anchor="midright")
            elif owned:
                g.text(surf, "Owned", "body_medium", 15, C.SUCCESS, (r.x + 28, fy), anchor="midleft")
        elif state in ("on", "off"):
            g.text(surf, "Active" if state == "on" else "Switched off", "body_semibold", 16,
                   C.SUCCESS if state == "on" else C.TEXT_FAINT, (r.x + 28, fy), anchor="midleft")
            track = pygame.Rect(r.right - 80, fy - 14, 52, 28)
            on = state == "on"
            g.pill(surf, track, C.ACCENT if on else C.SURFACE_3)
            g.circle(surf, (track.x + (38 if on else 14), track.centery), 10.5, (245, 248, 255))
        elif state == "maxed":
            g.text(surf, "Maxed out", "body_semibold", 16, C.SUCCESS, (r.x + 28, fy), anchor="midleft")
        elif state == "use":
            pill = pygame.Rect(r.right - 120, fy - 20, 94, 40)
            g.pill(surf, pill, C.SURFACE_3, border=C.BORDER_BRIGHT)
            g.text(surf, "Use", "body_bold", 18, C.TEXT, pill.center, anchor="center")
        elif state == "in_use":
            g.text(surf, "In use", "body_semibold", 16, C.SUCCESS, (r.x + 28, fy), anchor="midleft")


class StoreScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.backdrop = MenuBackdrop(app)
        self.message = ""
        self.message_col = C.TEXT
        self.message_t = 0.0
        self.key_pop = 0.0

    def level(self, up):
        prof = self.app.profile
        return prof.level(up.key) if prof and not prof.is_guest else 0

    def layout(self):
        self.widgets = []
        cols = 3
        w = (C.WIDTH - 160 - 2 * 24) // cols
        h = 176
        for i, up in enumerate(UPGRADES):
            x = 80 + (i % cols) * (w + 24)
            y = 190 + (i // cols) * (h + 18)
            self.widgets.append(StoreCard((x, y, w, h), up, self))
        prof = self.app.profile
        if prof is not None and not prof.is_guest:
            self.cross_btn = Button((C.WIDTH - 690, 64, 210, 50), "Default reticle", self.default_reticle, style="ghost",
                                    icon="reticle_cross", size=17)
            self.cross_btn.visible = prof.reticle != "cross"
            self.widgets.append(self.cross_btn)
        self.back_btn = Button((C.WIDTH - 240, 64, 160, 50), "Back", self.back, style="ghost", icon="arrow_left", size=19)
        self.widgets.append(self.back_btn)
        if self.focused_widget() is None:
            self.set_focus(self.widgets[0])

    def default_reticle(self):
        prof = self.app.profile
        prof.set_reticle("cross")
        prof.save()
        self.layout()

    def say(self, text, col):
        self.message = text
        self.message_col = col
        self.message_t = 2.6

    def act(self, card):
        prof = self.app.profile
        up = card.up
        audio = self.app.audio
        if prof is None or prof.is_guest:
            card.shake = 1.0
            audio.play("ui_error")
            self.say("Sign in to a profile to buy upgrades.", C.DANGER)
            return True
        state, cost = card.state()
        if state in ("on", "off"):
            prof.set_active(up.key, state == "off")
            prof.save()
            audio.play("ui_select")
            self.say(f"{up.name} {'on' if state == 'off' else 'off'}.", C.TEXT)
            return True
        if state == "use":
            prof.set_reticle(up.key.split("_", 1)[1])
            prof.save()
            audio.play("ui_select")
            self.layout()
            return True
        if state in ("in_use", "maxed"):
            return True
        ok, msg = prof.purchase(up.key)
        if ok:
            audio.play("purchase")
            self.key_pop = 1.0
            self.say(msg, C.SUCCESS)
            self.layout()
        else:
            card.shake = 1.0
            audio.play("ui_error")
            self.say(msg, C.DANGER)
        return True

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        self.message_t = max(0.0, self.message_t - dt)
        self.key_pop = max(0.0, self.key_pop - dt * 2)

    def draw(self, surf):
        g = self.g
        self.backdrop.draw(surf, self.time, dim=0.3)
        draw_header(surf, g, "Upgrades", "Spend keys from your runs. Switch owned upgrades on or off any time.", icon="cart")
        prof = self.app.profile
        if prof is not None and not prof.is_guest:
            txt = str(prof.keys)
            tw = g.number_width(txt, "display_bold", 26)
            pill = pygame.Rect(0, 64, tw + 78, 50)
            pill.right = self.back_btn.rect.x - 16
            g.pill(surf, pill, (40, 32, 12), border=C.GOLD, fill_alpha=200)
            g.icon(surf, "key", (pill.x + 28, pill.centery), int(24 * (1 + 0.25 * self.key_pop)), C.GOLD)
            g.number(surf, txt, "display_bold", 26, C.GOLD, (pill.x + 48, pill.centery), anchor="midleft")
        self.draw_widgets(surf)
        if self.message_t > 0:
            a = min(1.0, self.message_t / 0.4)
            g.text(surf, self.message, "body_semibold", 19, self.message_col, (C.WIDTH // 2, C.HEIGHT - 84),
                   anchor="center", alpha=int(255 * a))
        else:
            g.text(surf, "Earn keys from wave milestones, the Overseer, jailers, super tanks and achievements.", "body",
                   16, C.TEXT_FAINT, (C.WIDTH // 2, C.HEIGHT - 84), anchor="center")
        draw_key_hints(surf, g, [("Arrows", "Browse"), ("Enter", "Buy / toggle"), ("Esc", "Back")])
