"""New run setup: mode, difficulty and (for timed runs) the time limit - on one screen."""

import pygame

from .. import config as C
from ..game import difficulty as D
from ..game import modifiers as M
from ..ui.widgets import Button, Segmented, draw_header, draw_key_hints
from ..util import approach, format_int, lerp_color
from .base import MenuBackdrop, Scene


class DifficultyCard(Button):
    def __init__(self, rect, diff, scene):
        super().__init__(rect, diff.name, lambda: scene.pick(diff))
        self.diff = diff
        self.scene = scene
        self.sel = 0.0

    def update(self, dt, mouse):
        super().update(dt, mouse)
        self.sel = approach(self.sel, 1.0 if self.scene.difficulty is self.diff else 0.0, 14.0, dt)

    def draw(self, surf, g, focus_ring=False):
        r = self.rect.move(0, -int(6 * self.hover))
        d = self.diff
        locked = not self.enabled
        fill = lerp_color(C.SURFACE, C.SURFACE_2, max(self.hover * 0.7, self.sel))
        border = lerp_color(C.BORDER, d.color, self.sel) if not locked else C.BORDER
        g.panel(surf, r, radius=20, fill=fill, border=border, border_width=2 if self.sel > 0.5 else 1, shadow=self.sel > 0.5)
        if focus_ring:
            self.draw_focus(surf, g, 20)
        col = d.color if not locked else C.TEXT_FAINT
        g.circle(surf, (r.x + 40, r.y + 44), 14, col)
        g.circle(surf, (r.x + 40, r.y + 44), 21, col, width=2, alpha=150)
        g.text(surf, d.name, "display_bold", 30, C.TEXT if not locked else C.TEXT_FAINT, (r.x + 72, r.y + 44), anchor="midleft")
        g.text_block(surf, d.blurb, "body", 17, C.TEXT_DIM, (r.x + 28, r.y + 88), r.w - 56)
        y = r.y + 150
        g.text(surf, "HEARTS", "body_semibold", 12, C.TEXT_FAINT, (r.x + 28, y))
        hearts = d.hearts + self.scene.bonus_hearts
        for i in range(hearts):
            g.icon(surf, "heart", (r.x + 36 + i * 24, y + 32), 20, (255, 92, 124))
        g.text(surf, "SCORE", "body_semibold", 12, C.TEXT_FAINT, (r.x + 28, y + 62))
        g.text(surf, f"x{d.score:g}", "display_bold", 24, col, (r.x + 28, y + 80))
        best = self.scene.best_for(d)
        if best:
            g.text(surf, f"Best {format_int(best.score)}", "body_medium", 15, C.TEXT_DIM, (r.right - 24, y + 88),
                   anchor="topright")


class SetupScene(Scene):
    def __init__(self, app, mode=None):
        super().__init__(app)
        s = app.settings
        self.mode = mode or (s.last_mode if s.last_mode in (D.ENDLESS, D.TIMED) else D.ENDLESS)
        self.difficulty = D.get(s.last_difficulty)
        self.time_limit = s.last_time_limit if s.last_time_limit in D.TIME_LIMITS else 90
        self.backdrop = MenuBackdrop(app)
        self.today = M.today()
        prof = app.profile
        self.bonus_hearts = prof.bonus_hearts if prof else 0

    def layout(self):
        self.widgets = []
        self.mode_seg = Segmented((80, 190, 560, 52), [(D.ENDLESS, "Endless"), (D.TIMED, "Timed"), (D.DAILY, "Daily")],
                                  lambda: self.mode, self.set_mode, size=19)
        self.widgets.append(self.mode_seg)
        self.cards = []
        x = 80
        w = (C.WIDTH - 160 - 3 * 24) // 4
        for d in D.DIFFICULTIES:
            card = DifficultyCard((x, 290, w, 300), d, self)
            if self.mode == D.DAILY:
                card.enabled = d is D.MEDIUM
            self.cards.append(card)
            x += w + 24
        self.widgets += self.cards
        self.time_seg = Segmented((80, 660, 760, 52), [(t, f"{t}s") for t in D.TIME_LIMITS], lambda: self.time_limit,
                                  self.set_time, size=18)
        self.time_seg.visible = self.mode == D.TIMED
        self.widgets.append(self.time_seg)
        self.start_btn = Button((C.WIDTH - 380, 740, 300, 64), "Start run", self.start, style="primary", icon="play", size=24)
        self.back_btn = Button((80, 750, 160, 50), "Back", self.back, style="ghost", icon="arrow_left", size=19)
        self.widgets += [self.start_btn, self.back_btn]
        self.set_focus(self.start_btn)

    def set_mode(self, mode):
        if mode == self.mode:
            return
        self.mode = mode
        if mode == D.DAILY:
            self.difficulty = D.MEDIUM
        focus = self.start_btn
        self.layout()
        self.set_focus(self.mode_seg if focus else self.start_btn)

    def set_time(self, t):
        self.time_limit = t

    def pick(self, diff):
        if self.mode == D.DAILY and diff is not D.MEDIUM:
            return
        if self.difficulty is diff:
            self.start()
        self.difficulty = diff

    def best_for(self, d):
        prof = self.app.profile
        if prof is None or prof.is_guest:
            return None
        if self.mode == D.DAILY:
            return self.app.leaderboard.personal_best(prof.name, d.key, D.DAILY, daily=self.today)
        return self.app.leaderboard.personal_best(prof.name, d.key, self.mode,
                                                  self.time_limit if self.mode == D.TIMED else 0)

    def start(self):
        s = self.app.settings
        if self.mode != D.DAILY:
            s.last_mode = self.mode
            s.last_difficulty = self.difficulty.key
        s.last_time_limit = self.time_limit
        s.save()
        from .play import PlayScene
        self.app.replace(PlayScene(self.app, mode=self.mode, difficulty=self.difficulty, time_limit=self.time_limit))

    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)

    def draw(self, surf):
        g = self.g
        self.backdrop.draw(surf, self.time, dim=0.35)
        draw_header(surf, g, "New run", "Pick a mode and a difficulty. Harder difficulties pay more points.")
        self.draw_widgets(surf)
        if self.mode == D.TIMED:
            g.text(surf, "TIME LIMIT", "body_semibold", 13, C.TEXT_FAINT, (82, 634))
        info = {
            D.ENDLESS: "Survive as many waves as you can. Every 10th wave brings a boss.",
            D.TIMED: "Score as much as you can before the clock runs out.",
            D.DAILY: "Today's challenge - the same seed and twist for everyone.",
        }[self.mode]
        g.text(surf, info, "body", 18, C.TEXT_DIM, (668, 216), anchor="midleft")
        if self.mode == D.DAILY:
            mod = M.daily_modifier(self.today)
            rect = pygame.Rect(80, 620, 760, 96)
            g.panel(surf, rect, radius=16, fill=(40, 32, 12), border=C.GOLD, fill_alpha=200)
            g.icon(surf, "calendar", (rect.x + 40, rect.centery), 30, C.GOLD)
            g.text(surf, f"{mod.name}", "display_bold", 24, C.GOLD, (rect.x + 76, rect.y + 20))
            g.text(surf, f"{mod.description}  Score x{mod.score:g}", "body", 17, C.TEXT_DIM, (rect.x + 76, rect.y + 56))
        draw_key_hints(surf, g, [("←→", "Choose"), ("Tab", "Next"), ("Enter", "Start"), ("Esc", "Back")])
