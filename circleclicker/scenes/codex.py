"""Codex: every enemy (unlocked as you meet them), power-ups and hazards."""

import math

import pygame

from .. import config as C
from ..game import catalog
from ..game import difficulty as D
from ..game.pickups import PICKUP_INFO
from ..ui.preview import EnemyPreview, snapshot
from ..ui.widgets import Button, Segmented, Widget, draw_header, draw_key_hints
from ..util import lerp_color
from .base import MenuBackdrop, Scene

HAZARDS = [
    ("spinner", "Spinner", (255, 84, 116), "A spinning blade that roams the arena during some waves. Touching it costs a heart."),
    ("sweeper", "Sweeper", (255, 84, 116), "A wall that sweeps across the screen. Slip through its moving gap. The edge of the "
                                          "screen lights up where it will enter."),
    ("mine", "Mine", (255, 96, 84), "Dropped by Bombers. Armed mines cost a heart on contact - click one to defuse it."),
    ("shard", "Shard", (255, 176, 72), "Fired by Shooters and the Overseer. A shard blinds your reticle for a moment."),
    ("cage", "Cage", (196, 128, 255), "Fired by Jailers. It locks your reticle inside a box for a few seconds."),
]
HAZARD_ICONS = {"spinner": "damage", "sweeper": "wall", "mine": "nova", "shard": "bolt", "cage": "lock"}

# fuller descriptions than the short in-game toasts
PICKUP_TEXT = {
    "key": "Dropped by Jailers and Super Tanks, and awarded for wave milestones, bosses and achievements. "
           "Click it before it fades, then spend keys on upgrades.",
    "heart": "Restores one heart. Hearts turn up more often when you're down to your last one. "
             "At full health it's worth bonus points instead.",
    "freeze": "Slows every enemy to a crawl and halves the speed of shards, cages and hazards for 4 seconds.",
    "nova": "A shockwave that deals 2 damage to everything on screen and wipes out shards, cages and mines.",
    "frenzy": "For 8 seconds every point is doubled and misses don't break your combo.",
}


class CodexCell(Widget):
    def __init__(self, rect, key, scene, thumb=None, locked=False, color=(255, 255, 255), icon=None, label=""):
        super().__init__(rect)
        self.key = key
        self.scene = scene
        self.thumb = thumb
        self.locked = locked
        self.color = color
        self.icon = icon
        self.label = label

    def on_mouse_down(self, pos):
        if self.contains(pos):
            self.scene.select(self.key)
            return True
        return False

    def activate(self):
        self.scene.select(self.key)
        return True

    def draw(self, surf, g, focus_ring=False):
        r = self.rect
        sel = self.scene.selected == self.key
        border = C.ACCENT if sel else lerp_color(C.BORDER, C.BORDER_BRIGHT, self.hover)
        g.panel(surf, r, radius=16, fill=lerp_color(C.SURFACE, C.SURFACE_2, max(self.hover, 1.0 if sel else 0)),
                border=border, border_width=2 if sel else 1)
        if focus_ring and not sel:
            self.draw_focus(surf, g, 16)
        if self.locked:
            g.circle(surf, (r.centerx, r.centery - 8), 26, (36, 42, 70))
            g.text(surf, "?", "display_bold", 30, C.TEXT_FAINT, (r.centerx, r.centery - 7), anchor="center")
        elif self.thumb is not None:
            surf.blit(self.thumb, self.thumb.get_rect(center=(r.centerx, r.centery - 10)))
        elif self.icon:
            g.circle(surf, (r.centerx, r.centery - 10), 28, (26, 30, 52))
            g.icon(surf, self.icon, (r.centerx, r.centery - 10), 32, self.color)
        g.text(surf, "???" if self.locked else self.label, "body_semibold", 14, C.TEXT_FAINT if self.locked else C.TEXT_DIM,
               (r.centerx, r.bottom - 16), anchor="center")


class CodexScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.tab = "enemies"
        self.backdrop = MenuBackdrop(app)
        self.thumbs = {}
        for kind in catalog.CODEX_ORDER:
            self.thumbs[kind] = snapshot(app.gfx, kind, size=84)
        self.selected = catalog.CODEX_ORDER[0]
        self.preview = None
        self._make_preview()

    def known(self, kind):
        prof = self.app.profile
        if prof is None or prof.is_guest:
            return True
        return prof.has_seen(kind)

    def layout(self):
        self.widgets = []
        self.tabs = Segmented((80, 176, 520, 48), [("enemies", "Enemies"), ("other", "Power-ups & hazards")],
                              lambda: self.tab, self.set_tab, size=17)
        self.widgets.append(self.tabs)
        cols = 6
        size = 124
        gap = 14
        x0, y0 = 80, 246
        if self.tab == "enemies":
            for i, kind in enumerate(catalog.CODEX_ORDER):
                cls = catalog.CLASS_BY_KIND[kind]
                x = x0 + (i % cols) * (size + gap)
                y = y0 + (i // cols) * (size + gap)
                self.widgets.append(CodexCell((x, y, size, size), kind, self, thumb=self.thumbs[kind],
                                              locked=not self.known(kind), label=cls.name))
        else:
            items = [(k, info[0], info[1], info[2]) for k, info in PICKUP_INFO.items()]
            items += [(k, name, col, None) for k, name, col, _ in HAZARDS]
            icons = HAZARD_ICONS
            for i, (key, name, col, icon) in enumerate(items):
                x = x0 + (i % cols) * (size + gap)
                y = y0 + (i // cols) * (size + gap)
                self.widgets.append(CodexCell((x, y, size, size), key, self, color=col, icon=icon or icons.get(key, "star"),
                                              label=name))
        self.back_btn = Button((C.WIDTH - 240, 64, 160, 50), "Back", self.back, style="ghost", icon="arrow_left", size=19)
        self.widgets.append(self.back_btn)
        for w in self.widgets:
            if isinstance(w, CodexCell) and w.key == self.selected:
                self.set_focus(w)
                break
        else:
            self.set_focus(self.tabs)

    def set_tab(self, tab):
        if tab == self.tab:
            return
        self.tab = tab
        self.selected = catalog.CODEX_ORDER[0] if tab == "enemies" else "key"
        self._make_preview()
        self.layout()
        self.set_focus(self.tabs)

    def select(self, key):
        if key != self.selected:
            self.selected = key
            self._make_preview()
            self.app.audio.play("ui_move", 0.6)

    def _make_preview(self):
        if self.selected in catalog.CLASS_BY_KIND and self.known(self.selected):
            self.preview = EnemyPreview(self.g, self.selected, aspect=512 / 280)
        else:
            self.preview = None

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        focused = self.focused_widget()
        if isinstance(focused, CodexCell) and focused.key != self.selected and self.app.keyboard_mode:
            self.select(focused.key)
        if self.preview is not None:
            self.preview.update(dt)

    def draw(self, surf):
        g = self.g
        self.backdrop.draw(surf, self.time, dim=0.3)
        draw_header(surf, g, "Codex", icon="book")
        if self.tab == "enemies":
            prof = self.app.profile
            if prof is not None and not prof.is_guest:
                seen = sum(1 for k in catalog.CODEX_ORDER if prof.has_seen(k))
                g.text(surf, f"{seen} / {len(catalog.CODEX_ORDER)} discovered", "body_medium", 18, C.TEXT_DIM,
                       (620, 200), anchor="midleft")
        self.draw_widgets(surf)
        self._draw_detail(surf)
        draw_key_hints(surf, g, [("Arrows", "Browse"), ("Esc", "Back")])

    def _draw_detail(self, surf):
        g = self.g
        panel = pygame.Rect(960, 176, 560, 640)
        g.panel(surf, panel, radius=22, fill=(16, 20, 38), border=C.BORDER, fill_alpha=240, shadow=True)
        key = self.selected
        x = panel.x + 32
        if key in catalog.CLASS_BY_KIND:
            cls = catalog.CLASS_BY_KIND[key]
            box = pygame.Rect(panel.x + 24, panel.y + 24, panel.w - 48, 280)
            if not self.known(key):
                g.panel(surf, box, radius=14, fill=(12, 15, 30), border=C.BORDER)
                g.icon(surf, "lock", box.center, 48, C.TEXT_FAINT)
                g.text(surf, "Not discovered yet", "display_bold", 28, C.TEXT_DIM, (x, box.bottom + 26))
                spec = catalog.SPECS_BY_KIND.get(key)
                when = f"First appears around wave {spec.unlock} on Medium." if spec else "Appears every tenth wave."
                g.text_block(surf, when + " Meet it in a run to unlock its entry.", "body", 18, C.TEXT_FAINT,
                             (x, box.bottom + 74), panel.w - 64)
                return
            if self.preview is not None:
                self.preview.draw(surf, box)
            y = box.bottom + 22
            g.text(surf, cls.name, "display_bold", 32, cls.color, (x, y))
            y += 50
            y = g.text_block(surf, cls.description, "body", 18, C.TEXT, (x, y), panel.w - 64, line_gap=1.35)
            if cls.tip:
                y += 6
                g.icon(surf, "star", (x + 9, y + 11), 16, C.GOLD)
                y = g.text_block(surf, cls.tip, "body", 17, C.TEXT_DIM, (x + 26, y), panel.w - 90, line_gap=1.35)
            spec = catalog.SPECS_BY_KIND.get(key)
            stats = [("Health", str(cls.base_hp) if key != "snake" else "1 + segments"),
                     ("Points", str(cls.base_points)),
                     ("First wave", str(spec.unlock) if spec else "10")]
            sy = panel.bottom - 86
            cw = (panel.w - 64) // 3
            for i, (label, value) in enumerate(stats):
                g.text(surf, label.upper(), "body_semibold", 12, C.TEXT_FAINT, (x + i * cw, sy))
                g.text(surf, value, "display_bold", 24, C.TEXT, (x + i * cw, sy + 20))
        else:
            if key in PICKUP_INFO:
                name, col, icon, desc = PICKUP_INFO[key]
                desc = PICKUP_TEXT.get(key, desc)
                kind_label = "Power-up" if key != "key" else "Pickup"
            else:
                entry = next(h for h in HAZARDS if h[0] == key)
                _, name, col, desc = entry
                icon = HAZARD_ICONS[key]
                kind_label = "Hazard"
            box = pygame.Rect(panel.x + 24, panel.y + 24, panel.w - 48, 220)
            g.panel(surf, box, radius=14, fill=(12, 15, 30), border=C.BORDER)
            pulse = 0.5 + 0.5 * math.sin(self.time * 3)
            g.glow(surf, box.center, 90, col, 0.35 + 0.2 * pulse)
            g.circle(surf, box.center, 52, (24, 28, 50))
            g.circle(surf, box.center, 52, col, width=3)
            g.icon(surf, icon, box.center, 56, col)
            y = box.bottom + 24
            g.text(surf, kind_label.upper(), "body_semibold", 13, C.TEXT_FAINT, (x, y))
            g.text(surf, name, "display_bold", 32, col, (x, y + 20))
            g.text_block(surf, desc, "body", 18, C.TEXT, (x, y + 72), panel.w - 64, line_gap=1.35)
