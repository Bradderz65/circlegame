"""In-game HUD: score, combo, wave progress, hearts, keys, banners and toasts."""

import math

import pygame

from .. import config as C
from ..game import world as W
from ..game.pickups import FREEZE, FRENZY, PICKUP_INFO
from ..util import approach, clamp, ease_out_back, ease_out_cubic, format_int, format_time, lerp_color

CARD_RECT = pygame.Rect(28, C.HEIGHT - 158, 470, 128)
TIER_COLORS = [(200, 210, 235), (88, 206, 255), (96, 228, 162), (255, 210, 96), (255, 120, 220)]


class Hud:
    def __init__(self, gfx):
        self.g = gfx
        self.score_shown = 0.0
        self.banner = None      # dict(title, sub, color, t, total)
        self.toasts = []        # dict(text, color, icon, t, total)
        self.card = None        # dict(preview, name, desc, t, total, new)
        self.heart_pulse = 0.0
        self.combo_pop = 0.0
        self.keys_pop = 0.0
        self.alpha = 1.0
        self.card_alpha = 1.0
        self.visible = True

    # ------------------------------------------------------------------
    def show_banner(self, title, sub="", color=C.TEXT, duration=1.6):
        self.banner = {"title": title, "sub": sub, "color": color, "t": 0.0, "total": duration}

    def toast(self, text, color=C.TEXT, icon=None, duration=2.6):
        for t in self.toasts:
            if t["text"] == text:
                t["t"] = 0.0
                return
        self.toasts.append({"text": text, "color": color, "icon": icon, "t": 0.0, "total": duration})
        if len(self.toasts) > 4:
            self.toasts.pop(0)

    def show_card(self, preview, name, desc, new=True, duration=5.5):
        self.card = {"preview": preview, "name": name, "desc": desc, "t": 0.0, "total": duration, "new": new}

    def on_damage(self):
        self.heart_pulse = 1.0

    def on_combo_tier(self):
        self.combo_pop = 1.0

    def on_key(self):
        self.keys_pop = 1.0

    # ------------------------------------------------------------------
    def update(self, dt, world):
        self.score_shown = approach(self.score_shown, world.score, 12.0, dt)
        if abs(self.score_shown - world.score) < 1:
            self.score_shown = world.score
        if self.banner:
            self.banner["t"] += dt
            if self.banner["t"] >= self.banner["total"]:
                self.banner = None
        for t in self.toasts:
            t["t"] += dt
        self.toasts = [t for t in self.toasts if t["t"] < t["total"]]
        if self.card:
            self.card["t"] += dt
            self.card["preview"].update(dt)
            if self.card["t"] >= self.card["total"]:
                self.card = None
        self.heart_pulse = max(0.0, self.heart_pulse - dt * 2.5)
        self.combo_pop = max(0.0, self.combo_pop - dt * 3.0)
        self.keys_pop = max(0.0, self.keys_pop - dt * 2.5)
        near_top = world.ry < 150
        self.alpha = approach(self.alpha, 0.3 if near_top else 1.0, 10.0, dt)
        # the discovery card gets out of the way when you aim underneath it
        under_card = self.card is not None and CARD_RECT.inflate(60, 60).collidepoint(world.rx, world.ry)
        self.card_alpha = approach(self.card_alpha, 0.2 if under_card else 1.0, 10.0, dt)

    # ------------------------------------------------------------------
    def draw(self, surf, world, keys=None, t=0.0):
        g = self.g
        if self.visible:
            a = self.alpha
            self._draw_score(surf, world, a)
            self._draw_wave(surf, world, a, t)
            self._draw_hearts(surf, world, keys, a, t)
        self._draw_banner(surf)
        self._draw_toasts(surf)
        self._draw_card(surf)

    def _draw_score(self, surf, world, a):
        g = self.g
        g.text(surf, "SCORE", "body_semibold", 13, C.TEXT_FAINT, (34, 22), alpha=int(255 * a))
        g.number(surf, format_int(self.score_shown), "display_bold", 44, C.TEXT, (32, 36), alpha=int(255 * a))
        if world.combo >= 2:
            tier = W.combo_tier(world.combo)
            col = TIER_COLORS[min(tier, len(TIER_COLORS) - 1)]
            mult = world.combo_mult
            pop = ease_out_back(1 - self.combo_pop) if self.combo_pop > 0 else 1.0
            label = f"x{mult}"
            lw = g.text_size(label, "display_bold", 22)[0]
            cw = g.number_width(str(world.combo), "display", 18)
            w = lw + cw + 64
            rect = pygame.Rect(32, 92, w, 34)
            g.pill(surf, rect, (22, 28, 50), border=col, fill_alpha=230, alpha=int(255 * a))
            g.text(surf, label, "display_bold", int(22 * (0.8 + 0.2 * pop)), col, (rect.x + 14, rect.centery), anchor="midleft",
                   alpha=int(255 * a))
            g.number(surf, str(world.combo), "display", 18, C.TEXT, (rect.x + 22 + lw, rect.centery), anchor="midleft",
                     alpha=int(255 * a))
            g.text(surf, "hits", "body", 14, C.TEXT_FAINT, (rect.x + 26 + lw + cw, rect.centery + 1), anchor="midleft",
                   alpha=int(255 * a))
            frac = clamp(world.combo_timer / W.COMBO_WINDOW, 0, 1)
            bar = pygame.Rect(rect.x + 12, rect.bottom + 5, int((rect.w - 24) * frac), 3)
            if bar.w > 0:
                g.pill(surf, bar, col, alpha=int(200 * a))
        if world.frenzy > 0:
            g.text(surf, "FRENZY  x2", "display_bold", 18, PICKUP_INFO[FRENZY][1], (34, 140), alpha=int(255 * a))

    def _draw_wave(self, surf, world, a, t):
        g = self.g
        cx = C.WIDTH // 2
        y = 20
        if world.timed:
            col = C.DANGER if world.time_left <= 10 else C.TEXT
            g.number(surf, format_time(world.time_left), "display_bold", 40, col, (cx, y - 4), anchor="midtop",
                     alpha=int(255 * a))
            y += 46
        if world.sandbox:
            g.text(surf, f"SANDBOX  ·  LEVEL {world.wave}", "display", 20, C.TEXT_DIM, (cx, y), anchor="midtop",
                   alpha=int(255 * a))
            return
        d = world.director
        elite = d.elite
        label = f"WAVE {max(1, world.wave)}"
        col = C.GOLD if elite else C.TEXT_DIM
        if elite:
            label = f"ELITE · {label}"
        boss = world.boss
        if boss is not None:
            g.text(surf, boss.name.upper(), "display_bold", 20, (255, 140, 170), (cx, y), anchor="midtop",
                   alpha=int(255 * a))
            bw = 560
            rect = pygame.Rect(cx - bw // 2, y + 30, bw, 12)
            frac = clamp(boss.hp / boss.max_hp, 0, 1)
            g.pill(surf, rect, (40, 20, 34), border=(120, 50, 80), alpha=int(255 * a))
            if frac > 0:
                g.pill(surf, pygame.Rect(rect.x, rect.y, max(12, int(bw * frac)), rect.h),
                       lerp_color((255, 150, 60), (255, 70, 124), frac), alpha=int(255 * a))
            for mark in (0.33, 0.66):
                x = rect.x + int(bw * mark)
                pygame.draw.line(surf, (20, 10, 16), (x, rect.y), (x, rect.bottom - 1), 2)
            return
        g.text(surf, label, "display", 22, col, (cx, y), anchor="midtop", alpha=int(255 * a))
        bw = 300
        rect = pygame.Rect(cx - bw // 2, y + 34, bw, 6)
        g.pill(surf, rect, C.SURFACE_3, alpha=int(255 * a))
        frac = wave_progress(world)
        if frac > 0:
            g.pill(surf, pygame.Rect(rect.x, rect.y, max(6, int(bw * frac)), rect.h), C.GOLD if elite else C.ACCENT,
                   alpha=int(255 * a))
        remaining = world.enemies_remaining
        if d.phase == "active" and remaining:
            g.text(surf, f"{remaining} left", "body", 14, C.TEXT_FAINT, (cx, y + 46), anchor="midtop", alpha=int(255 * a))

    def _draw_hearts(self, surf, world, keys, a, t):
        g = self.g
        size = 30
        gap = 36
        n = world.max_hearts
        x = C.WIDTH - 34 - (n - 1) * gap
        y = 38
        for i in range(n):
            full = i < world.hearts
            s = size
            if i == world.hearts and self.heart_pulse > 0:
                s = int(size * (1 + 0.35 * self.heart_pulse))
            if full and world.hearts == 1 and not world.over:
                s = int(size * (1 + 0.08 * math.sin(t * 8)))
            g.icon(surf, "heart" if full else "heart_empty", (x + i * gap, y), s,
                   (255, 92, 124) if full else (90, 80, 110), alpha=int(255 * a))
        row = y + 38
        if keys is not None:
            pop = 1 + 0.3 * self.keys_pop
            txt = format_int(keys)
            tw = g.number_width(txt, "display_bold", 22)
            g.number(surf, txt, "display_bold", 22, C.GOLD, (C.WIDTH - 32, row), anchor="midright", alpha=int(255 * a))
            g.icon(surf, "key", (C.WIDTH - 50 - tw, row), int(24 * pop), C.GOLD, alpha=int(255 * a))
            row += 34
        for kind, remaining, total in ((FREEZE, world.freeze, 4.0 * world.powerup_scale),
                                       (FRENZY, world.frenzy, 8.0 * world.powerup_scale)):
            if remaining > 0:
                name, col, icon, _ = PICKUP_INFO[kind]
                cx = C.WIDTH - 48
                g.circle(surf, (cx, row + 6), 17, (22, 26, 44), alpha=int(230 * a))
                g.icon(surf, icon, (cx, row + 6), 20, col, alpha=int(255 * a))
                g.arc_ticks(surf, (cx, row + 6), 22, remaining / total, col, count=16, dot_r=1.8, alpha=int(255 * a))
                g.text(surf, name.upper(), "body_semibold", 13, col, (cx - 30, row + 6), anchor="midright",
                       alpha=int(255 * a))
                row += 46

    def _draw_banner(self, surf):
        b = self.banner
        if not b:
            return
        g = self.g
        p = b["t"] / b["total"]
        fade_in = clamp(b["t"] / 0.25, 0, 1)
        fade_out = clamp((b["total"] - b["t"]) / 0.35, 0, 1)
        a = min(fade_in, fade_out)
        scale = 0.9 + 0.1 * ease_out_cubic(fade_in)
        size = int(80 * scale)
        cy = int(C.HEIGHT * 0.36)
        g.text(surf, b["title"], "display_bold", size, b["color"], (C.WIDTH // 2, cy), anchor="center", alpha=int(255 * a))
        if b["sub"]:
            g.text(surf, b["sub"], "body_medium", 24, C.TEXT_DIM, (C.WIDTH // 2, cy + 58), anchor="center",
                   alpha=int(255 * a))

    def _draw_toasts(self, surf):
        g = self.g
        y = C.HEIGHT - 70
        for t in reversed(self.toasts):
            a = min(clamp(t["t"] / 0.2, 0, 1), clamp((t["total"] - t["t"]) / 0.4, 0, 1))
            tw = g.text_size(t["text"], "body_semibold", 20)[0]
            iw = 30 if t["icon"] else 0
            w = tw + iw + 44
            rise = (1 - ease_out_cubic(clamp(t["t"] / 0.25, 0, 1))) * 16
            rect = pygame.Rect(C.WIDTH // 2 - w // 2, int(y - 22 + rise), w, 44)
            g.pill(surf, rect, (20, 25, 46), border=t["color"], fill_alpha=235, alpha=int(255 * a))
            x = rect.x + 22
            if t["icon"]:
                g.icon(surf, t["icon"], (x + 11, rect.centery), 22, t["color"], alpha=int(255 * a))
                x += iw
            g.text(surf, t["text"], "body_semibold", 20, C.TEXT, (x, rect.centery), anchor="midleft", alpha=int(255 * a))
            y -= 54

    def _draw_card(self, surf):
        c = self.card
        if not c:
            return
        g = self.g
        a = min(clamp(c["t"] / 0.3, 0, 1), clamp((c["total"] - c["t"]) / 0.5, 0, 1)) * self.card_alpha
        slide = (1 - ease_out_cubic(clamp(c["t"] / 0.35, 0, 1))) * -40
        rect = CARD_RECT.move(int(slide), 0)
        g.panel(surf, rect, radius=18, fill=(18, 22, 42), border=C.BORDER_BRIGHT, fill_alpha=240, alpha=int(255 * a), shadow=True)
        box = pygame.Rect(rect.x + 14, rect.y + 14, 100, 100)
        c["preview"].draw(surf, box, alpha=a)
        x = box.right + 16
        if c["new"]:
            badge = pygame.Rect(x, rect.y + 16, 50, 22)
            g.pill(surf, badge, C.GOLD, alpha=int(255 * a))
            g.text(surf, "NEW", "body_bold", 13, (40, 26, 4), badge.center, anchor="center", alpha=int(255 * a))
            g.text(surf, c["name"], "display_bold", 24, C.TEXT, (badge.right + 10, badge.centery), anchor="midleft",
                   alpha=int(255 * a))
        else:
            g.text(surf, c["name"], "display_bold", 24, C.TEXT, (x, rect.y + 16), alpha=int(255 * a))
        lines = g.wrap(c["desc"], "body", 16, rect.right - x - 16)
        yy = rect.y + 48
        for line in lines[:3]:
            g.text(surf, line, "body", 16, C.TEXT_DIM, (x, yy), alpha=int(255 * a))
            yy += 21


def wave_progress(world):
    d = world.director
    if d.phase == "clear":
        return 1.0
    if d.phase != "active":
        return 0.0
    total = max(0.001, d.wave_budget(world.wave) * (0.3 if world.boss else 1.0))
    alive = sum(e.threat for e in world.enemies if e.counts and e.active)
    left = max(0.0, d.budget) + alive + sum(1.0 for _ in d.queue)
    return clamp(1.0 - left / total, 0.0, 1.0)
