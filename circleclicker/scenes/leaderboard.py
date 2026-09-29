"""Leaderboard browser."""

import pygame

from .. import config as C
from ..game import difficulty as D
from ..game import modifiers as M
from ..ui.widgets import Button, Segmented, draw_header, draw_key_hints
from ..util import format_int
from .base import MenuBackdrop, Scene

MEDALS = [(255, 210, 96), (205, 214, 232), (224, 150, 96)]


class LeaderboardScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        s = app.settings
        self.mode = s.last_mode if s.last_mode in (D.ENDLESS, D.TIMED) else D.ENDLESS
        self.diff = D.get(s.last_difficulty).key
        self.limit = s.last_time_limit if s.last_time_limit in D.TIME_LIMITS else 90
        self.backdrop = MenuBackdrop(app)
        self.today = M.today()

    def layout(self):
        self.widgets = []
        self.mode_seg = Segmented((80, 180, 480, 50), [(D.ENDLESS, "Endless"), (D.TIMED, "Timed"), (D.DAILY, "Daily")],
                                  lambda: self.mode, self._set_mode)
        self.diff_seg = Segmented((590, 180, 640, 50), [(d.key, d.name) for d in D.DIFFICULTIES], lambda: self.diff,
                                  self._set_diff)
        self.diff_seg.visible = self.mode != D.DAILY
        self.time_seg = Segmented((80, 244, 760, 46), [(t, f"{t}s") for t in D.TIME_LIMITS], lambda: self.limit,
                                  lambda v: setattr(self, "limit", v), size=17)
        self.time_seg.visible = self.mode == D.TIMED
        self.back_btn = Button((C.WIDTH - 240, 64, 160, 50), "Back", self.back, style="ghost", icon="arrow_left", size=19)
        self.widgets = [self.mode_seg, self.diff_seg, self.time_seg, self.back_btn]
        self.set_focus(self.mode_seg)

    def _set_mode(self, m):
        self.mode = m
        self.layout()

    def _set_diff(self, d):
        self.diff = d

    def rows(self):
        lb = self.app.leaderboard
        if self.mode == D.DAILY:
            return lb.top("medium", D.DAILY, daily=self.today, limit=10)
        return lb.top(self.diff, self.mode, self.limit if self.mode == D.TIMED else 0, limit=10)

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)

    def draw(self, surf):
        g = self.g
        self.backdrop.draw(surf, self.time, dim=0.3)
        draw_header(surf, g, "Leaderboard", icon="trophy")
        self.draw_widgets(surf)
        draw_key_hints(surf, g, [("←→", "Change"), ("Tab", "Next"), ("Esc", "Back")])
        top = 318 if self.mode == D.TIMED else 262
        table = pygame.Rect(80, top, C.WIDTH - 160, C.HEIGHT - top - 80)
        g.panel(surf, table, radius=20, fill=(16, 20, 38), border=C.BORDER, fill_alpha=235)
        cols = [("#", 40), ("Player", 110), ("Score", 520), ("Wave", 760), ("Accuracy", 900), ("Combo", 1060),
                ("Date", 1200)]
        hy = table.y + 24
        for label, x in cols:
            g.text(surf, label.upper(), "body_semibold", 13, C.TEXT_FAINT, (table.x + x, hy))
        rows = self.rows()
        me = self.app.profile.name.lower() if self.app.profile and not self.app.profile.is_guest else None
        if not rows:
            title = "No scores yet" if self.mode != D.DAILY else "No one has played today's challenge yet"
            g.text(surf, title, "display_bold", 26, C.TEXT_DIM, (table.centerx, table.centery - 20), anchor="center")
            g.text(surf, "Finish a run to claim the top spot.", "body", 18, C.TEXT_FAINT, (table.centerx, table.centery + 20),
                   anchor="center")
            return
        row_h = min(48, (table.h - 104) // 10)
        y = table.y + 56
        for i, e in enumerate(rows):
            r = pygame.Rect(table.x + 12, y, table.w - 24, row_h - 4)
            mine = me is not None and e.name.lower() == me
            if mine:
                g.panel(surf, r, radius=10, fill=(20, 44, 64), border=C.ACCENT, fill_alpha=220)
            elif i % 2 == 0:
                g.panel(surf, r, radius=10, fill=C.SURFACE_2, border=None, fill_alpha=110)
            cy = r.centery
            if i < 3:
                g.circle(surf, (table.x + 48, cy), 13, MEDALS[i])
                g.text(surf, str(i + 1), "display_bold", 16, (30, 24, 10), (table.x + 48, cy + 1), anchor="center")
            else:
                g.text(surf, str(i + 1), "display_bold", 18, C.TEXT_DIM, (table.x + 48, cy), anchor="center")
            g.text(surf, e.name, "body_semibold", 20, C.ACCENT if mine else C.TEXT, (table.x + 110, cy), anchor="midleft")
            if e.assists:
                name_w = g.text_size(e.name, "body_semibold", 20)[0]
                g.icon(surf, "assist", (table.x + 124 + name_w, cy), 18, C.TEXT_FAINT)
            g.number(surf, format_int(e.score), "display_bold", 22, C.TEXT, (table.x + 520, cy), anchor="midleft")
            g.number(surf, str(e.wave), "display", 20, C.TEXT_DIM, (table.x + 760, cy), anchor="midleft")
            acc = f"{100 * e.accuracy:.0f}%" if e.accuracy else "-"
            g.number(surf, acc, "display", 20, C.TEXT_DIM, (table.x + 900, cy), anchor="midleft")
            g.number(surf, str(e.max_combo) if e.max_combo else "-", "display", 20, C.TEXT_DIM, (table.x + 1060, cy),
                     anchor="midleft")
            g.text(surf, e.date or "-", "body", 16, C.TEXT_FAINT, (table.x + 1200, cy), anchor="midleft")
            y += row_h
        g.icon(surf, "assist", (table.x + 24, table.bottom - 22), 16, C.TEXT_FAINT)
        g.text(surf, "Run used aim assist or had hazards turned off", "body", 14, C.TEXT_FAINT, (table.x + 40, table.bottom - 22),
               anchor="midleft")
