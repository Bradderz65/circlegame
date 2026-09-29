"""End-of-run results."""

import pygame

from .. import config as C
from ..game import difficulty as D
from ..ui.widgets import Button, draw_key_hints
from ..util import clamp, ease_out_cubic, format_int, format_time
from .base import Scene


def blur(surface, factor=10):
    w, h = surface.get_size()
    small = pygame.transform.smoothscale(surface, (max(1, w // factor), max(1, h // factor)))
    return pygame.transform.smoothscale(small, (w, h))


class ResultsScene(Scene):
    def __init__(self, app, summary, rank=None, personal_best=False, achievements=(), snapshot=None, replay=None,
                 guest=False):
        super().__init__(app)
        self.summary = summary
        self.rank = rank
        self.personal_best = personal_best
        self.achievements = list(achievements)
        self.replay = replay
        self.guest = guest
        self.bg = blur(snapshot) if snapshot is not None else None
        self.veil = pygame.Surface((C.WIDTH, C.HEIGHT))
        self.veil.fill((6, 8, 18))
        self.veil.set_alpha(175)
        if personal_best and summary.get("ranked"):
            app.audio.play("highscore")

    def layout(self):
        cx = C.WIDTH // 2
        self.again = Button((cx - 310, 760, 300, 60), "Play again", self.play_again, style="primary", icon="play", size=22)
        self.menu = Button((cx + 10, 760, 300, 60), "Main menu", self.to_menu, icon="arrow_left", size=22)
        self.widgets = [self.again, self.menu]
        self.set_focus(self.again)

    def play_again(self):
        from .play import PlayScene
        mode, diff, limit = self.replay
        self.app.replace(PlayScene(self.app, mode, diff, limit))

    def to_menu(self):
        self.app.pop(fade=True)

    def back(self):
        self.to_menu()

    def handle_event(self, event):
        if event.type == pygame.KEYDOWN and event.key == pygame.K_r:
            self.play_again()
            return True
        return super().handle_event(event)

    def draw(self, surf):
        g = self.g
        if self.bg is not None:
            surf.blit(self.bg, (0, 0))
        else:
            self.app.background.draw(surf, self.time)
        surf.blit(self.veil, (0, 0))
        s = self.summary
        cx = C.WIDTH // 2
        p = ease_out_cubic(clamp(self.time / 1.2, 0, 1))
        title = {"time": "TIME'S UP", "hearts": "GAME OVER"}.get(s.get("reason"), "RUN COMPLETE")
        diff = D.get(s["difficulty"])
        mode = D.MODE_NAMES.get(s["mode"], "")
        g.text(surf, title, "display_bold", 30, C.TEXT_DIM, (cx, 90), anchor="midtop")
        g.text(surf, f"{diff.name}  ·  {mode}", "body_medium", 18, diff.color, (cx, 134), anchor="midtop")
        g.number(surf, format_int(s["score"] * p), "display_bold", 110, C.TEXT, (cx, 170), anchor="midtop")
        badges = []
        if self.personal_best and s.get("ranked"):
            badges.append(("NEW BEST", C.GOLD, (40, 26, 4)))
        if self.rank:
            badges.append((f"RANK #{self.rank}", C.ACCENT, (8, 20, 36)))
        if not s.get("ranked") and not self.guest:
            badges.append(("UNRANKED", C.SURFACE_3, C.TEXT))
        if self.guest:
            badges.append(("GUEST - NOT SAVED", C.SURFACE_3, C.TEXT))
        if badges:
            widths = [g.text_size(b[0], "body_bold", 15)[0] + 30 for b in badges]
            total = sum(widths) + 12 * (len(badges) - 1)
            x = cx - total // 2
            for (text, bgc, fgc), w in zip(badges, widths):
                r = pygame.Rect(x, 306, w, 32)
                g.pill(surf, r, bgc)
                g.text(surf, text, "body_bold", 15, fgc, r.center, anchor="center")
                x += w + 12
        keys = s["keys"] + sum(a.reward for a in self.achievements)
        stats = [
            ("Wave", str(s["wave"])),
            ("Accuracy", f"{100 * s['accuracy']:.0f}%"),
            ("Best combo", str(s["max_combo"])),
            ("Pops", format_int(s["kills"])),
            ("Time", format_time(s["time"])),
            ("Keys", f"+{keys}" if not self.guest else "-"),
        ]
        card_w = 190
        gap = 16
        total = len(stats) * card_w + (len(stats) - 1) * gap
        x = cx - total // 2
        for i, (label, value) in enumerate(stats):
            delay = clamp((self.time - 0.2 - i * 0.07) / 0.35, 0, 1)
            r = pygame.Rect(x, 376 + int((1 - ease_out_cubic(delay)) * 20), card_w, 110)
            g.panel(surf, r, radius=16, fill=(18, 22, 42), border=C.BORDER, fill_alpha=235, alpha=int(255 * delay))
            g.text(surf, label.upper(), "body_semibold", 13, C.TEXT_FAINT, (r.centerx, r.y + 20), anchor="midtop",
                   alpha=int(255 * delay))
            g.number(surf, value, "display_bold", 36, C.GOLD if label == "Keys" else C.TEXT, (r.centerx, r.y + 46),
                     anchor="midtop", alpha=int(255 * delay))
            x += card_w + gap
        y = 520
        if self.achievements:
            g.text(surf, "ACHIEVEMENTS UNLOCKED", "body_semibold", 14, C.SUCCESS, (cx, y), anchor="midtop")
            y += 30
            for ach in self.achievements[:3]:
                r = pygame.Rect(cx - 330, y, 660, 52)
                g.panel(surf, r, radius=14, fill=(16, 40, 34), border=C.SUCCESS, fill_alpha=220)
                g.icon(surf, "star", (r.x + 30, r.centery), 24, C.GOLD)
                g.text(surf, ach.name, "body_semibold", 19, C.TEXT, (r.x + 56, r.centery - 9), anchor="midleft")
                g.text(surf, ach.description, "body", 15, C.TEXT_DIM, (r.x + 56, r.centery + 12), anchor="midleft")
                g.text(surf, f"+{ach.reward}", "display_bold", 20, C.GOLD, (r.right - 46, r.centery), anchor="midright")
                g.icon(surf, "key", (r.right - 26, r.centery), 20, C.GOLD)
                y += 60
        elif self.guest:
            g.text(surf, "Create a profile to save scores, earn keys and unlock upgrades.", "body_medium", 18,
                   C.TEXT_DIM, (cx, 560), anchor="midtop")
        self.draw_widgets(surf)
        draw_key_hints(surf, g, [("Enter", "Select"), ("R", "Play again"), ("Esc", "Menu")])
