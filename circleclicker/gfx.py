"""Rendering helpers with aggressive caching.

Every shape here is rendered once (anti-aliased, using signed distance fields
or supersampling) and cached, so a frame is mostly cheap blits instead of
per-frame surface allocation and software drawing.
"""

import math
from collections import OrderedDict

import numpy as np
import pygame

from . import config

FONT_FILES = {
    "display": "Oxanium-SemiBold.ttf",
    "display_bold": "Oxanium-Bold.ttf",
    "display_medium": "Oxanium-Medium.ttf",
    "body": "Outfit-Regular.ttf",
    "body_medium": "Outfit-Medium.ttf",
    "body_semibold": "Outfit-SemiBold.ttf",
    "body_bold": "Outfit-Bold.ttf",
}

SUPERSAMPLE = 4


class LRU:
    __slots__ = ("cap", "data")

    def __init__(self, cap):
        self.cap = cap
        self.data = OrderedDict()

    def get(self, key):
        value = self.data.get(key)
        if value is not None:
            self.data.move_to_end(key)
        return value

    def put(self, key, value):
        self.data[key] = value
        self.data.move_to_end(key)
        if len(self.data) > self.cap:
            self.data.popitem(last=False)
        return value

    def __len__(self):
        return len(self.data)

    def clear(self):
        self.data.clear()


def _prepare(surface, alpha=True):
    """Convert to the display format when a display exists (much faster blits)."""
    if pygame.display.get_init() and pygame.display.get_surface() is not None:
        try:
            return surface.convert_alpha() if alpha else surface.convert()
        except pygame.error:
            return surface
    return surface


def _alpha_surface(w, h, color, alpha_arr):
    """Build an SRCALPHA surface of one colour with the given alpha (float 0..1, shape w,h)."""
    surf = pygame.Surface((max(1, w), max(1, h)), pygame.SRCALPHA)
    surf.fill((color[0], color[1], color[2], 0))
    a = pygame.surfarray.pixels_alpha(surf)
    a[:, :] = np.clip(alpha_arr * 255.0 + 0.5, 0, 255).astype(np.uint8)
    del a
    return surf


def _grid(w, h):
    xs = np.arange(w, dtype=np.float32)[:, None] + 0.5
    ys = np.arange(h, dtype=np.float32)[None, :] + 0.5
    return xs, ys


def round_rect_sdf(w, h, r, inset=0.0):
    """Signed distance (px) to a rounded rectangle filling a w x h canvas."""
    xs, ys = _grid(w, h)
    hw = w / 2.0 - inset
    hh = h / 2.0 - inset
    r = max(0.0, min(r - inset, hw, hh))
    qx = np.abs(xs - w / 2.0) - (hw - r)
    qy = np.abs(ys - h / 2.0) - (hh - r)
    outside = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2)
    inside = np.minimum(np.maximum(qx, qy), 0)
    return outside + inside - r


class Gfx:
    def __init__(self):
        if not pygame.font.get_init():
            pygame.font.init()
        self._fonts = {}
        self._digit_adv = {}
        self._text = LRU(900)
        self._shapes = LRU(2500)
        self._glows = LRU(400)
        self._panels = LRU(260)
        self._icons = LRU(400)

    # ------------------------------------------------------------------
    # Fonts & text
    # ------------------------------------------------------------------
    def font(self, family, size):
        key = (family, int(size))
        f = self._fonts.get(key)
        if f is None:
            path = config.FONTS_DIR / FONT_FILES.get(family, FONT_FILES["body"])
            try:
                f = pygame.font.Font(str(path), int(size))
            except (OSError, pygame.error, FileNotFoundError):
                f = pygame.font.Font(None, int(size * 1.25))
            self._fonts[key] = f
        return f

    def text_surface(self, text, family, size, color):
        key = (text, family, int(size), tuple(color[:3]))
        surf = self._text.get(key)
        if surf is None:
            surf = self.font(family, size).render(str(text), True, color[:3])
            surf = self._text.put(key, _prepare(surf))
        return surf

    def text(self, surface, text, family, size, color, pos, anchor="topleft", alpha=255):
        surf = self.text_surface(text, family, size, color)
        rect = surf.get_rect(**{anchor: (int(pos[0]), int(pos[1]))})
        if alpha < 255:
            surf.set_alpha(max(0, int(alpha)))
            surface.blit(surf, rect)
            surf.set_alpha(255)
        else:
            surface.blit(surf, rect)
        return rect

    def text_size(self, text, family, size):
        return self.font(family, size).size(str(text))

    def wrap(self, text, family, size, max_width):
        """Greedy word wrap. Returns a list of lines."""
        font = self.font(family, size)
        lines = []
        for paragraph in str(text).split("\n"):
            words = paragraph.split(" ")
            line = ""
            for word in words:
                trial = word if not line else f"{line} {word}"
                if font.size(trial)[0] <= max_width or not line:
                    line = trial
                else:
                    lines.append(line)
                    line = word
            lines.append(line)
        return lines

    def text_block(self, surface, text, family, size, color, pos, max_width, line_gap=1.3, alpha=255):
        lines = self.wrap(text, family, size, max_width)
        x, y = pos
        step = int(size * line_gap)
        for line in lines:
            if line:
                self.text(surface, line, family, size, color, (x, y), alpha=alpha)
            y += step
        return y

    def _digit_advance(self, family, size):
        key = (family, int(size))
        adv = self._digit_adv.get(key)
        if adv is None:
            font = self.font(family, size)
            adv = max(font.size(d)[0] for d in "0123456789")
            self._digit_adv[key] = adv
        return adv

    def number_width(self, text, family, size):
        adv = self._digit_advance(family, size)
        font = self.font(family, size)
        return sum(adv if ch.isdigit() else font.size(ch)[0] for ch in str(text))

    def number(self, surface, text, family, size, color, pos, anchor="topleft", alpha=255):
        """Draw text with fixed-width digits so counters don't jitter."""
        text = str(text)
        adv = self._digit_advance(family, size)
        width = self.number_width(text, family, size)
        height = self.font(family, size).get_height()
        rect = pygame.Rect(0, 0, width, height)
        setattr(rect, anchor, (int(pos[0]), int(pos[1])))
        x = rect.x
        for ch in text:
            glyph = self.text_surface(ch, family, size, color)
            if ch.isdigit():
                gx = x + (adv - glyph.get_width()) // 2
                step = adv
            else:
                gx = x
                step = glyph.get_width()
            if alpha < 255:
                glyph.set_alpha(int(alpha))
            surface.blit(glyph, (gx, rect.y))
            if alpha < 255:
                glyph.set_alpha(255)
            x += step
        return rect

    # ------------------------------------------------------------------
    # Circles and rings (analytic anti-aliasing)
    # ------------------------------------------------------------------
    def circle_sprite(self, r, color, width=0):
        rq = max(0.5, round(r * 2) / 2)
        wq = round(width * 2) / 2 if width else 0
        key = ("c", rq, tuple(color[:3]), wq)
        spr = self._shapes.get(key)
        if spr is None:
            size = int(math.ceil(rq * 2 + 4))
            xs, ys = _grid(size, size)
            c = size / 2.0
            d = np.sqrt((xs - c) ** 2 + (ys - c) ** 2)
            if wq:
                alpha = np.clip(np.minimum(rq - d, d - (rq - wq)) + 0.5, 0, 1)
            else:
                alpha = np.clip(rq - d + 0.5, 0, 1)
            spr = self._shapes.put(key, _prepare(_alpha_surface(size, size, color, alpha)))
        return spr

    def circle(self, surface, center, r, color, width=0, alpha=255):
        if r < 0.5 or alpha <= 0:
            return
        spr = self.circle_sprite(r, color, width)
        spr.set_alpha(int(alpha))
        w = spr.get_width()
        surface.blit(spr, (int(center[0] - w / 2 + 0.5), int(center[1] - w / 2 + 0.5)))

    def arc_ticks(self, surface, center, r, fraction, color, count=24, dot_r=2.2, alpha=255,
                  dim_color=None, start=-math.pi / 2):
        """A ring of dots; the first ``fraction`` of them are lit (a timer ring)."""
        lit = int(math.ceil(max(0.0, min(1.0, fraction)) * count))
        cx, cy = center
        step = math.tau / count
        on = self.circle_sprite(dot_r, color)
        off = self.circle_sprite(dot_r * 0.8, dim_color) if dim_color else None
        on.set_alpha(int(alpha))
        if off is not None:
            off.set_alpha(int(alpha * 0.5))
        half_on = on.get_width() / 2
        half_off = off.get_width() / 2 if off is not None else 0
        for i in range(count):
            a = start + i * step
            x = cx + math.cos(a) * r
            y = cy + math.sin(a) * r
            if i < lit:
                surface.blit(on, (int(x - half_on + 0.5), int(y - half_on + 0.5)))
            elif off is not None:
                surface.blit(off, (int(x - half_off + 0.5), int(y - half_off + 0.5)))

    # ------------------------------------------------------------------
    # Glow (additive)
    # ------------------------------------------------------------------
    def glow_sprite(self, r, color, strength=1.0):
        rq = max(2, int(r))
        sq = round(max(0.05, min(1.5, strength)) * 10) / 10
        key = (rq, tuple(color[:3]), sq)
        spr = self._glows.get(key)
        if spr is None:
            size = rq * 2
            xs, ys = _grid(size, size)
            d = np.sqrt((xs - rq) ** 2 + (ys - rq) ** 2) / rq
            fall = np.clip(1.0 - d, 0, 1) ** 2.2 * sq
            rgb = np.zeros((size, size, 3), dtype=np.float32)
            for i in range(3):
                rgb[:, :, i] = fall * color[i]
            surf = pygame.Surface((size, size))
            pygame.surfarray.blit_array(surf, np.clip(rgb, 0, 255).astype(np.uint8))
            spr = self._glows.put(key, _prepare(surf, alpha=False))
        return spr

    def glow(self, surface, center, r, color, strength=1.0):
        if r < 2 or strength <= 0.02:
            return
        spr = self.glow_sprite(r, color, strength)
        w = spr.get_width()
        surface.blit(spr, (int(center[0] - w / 2), int(center[1] - w / 2)),
                     special_flags=pygame.BLEND_RGB_ADD)

    # ------------------------------------------------------------------
    # Polygons (supersampled, cached by quantised rotation)
    # ------------------------------------------------------------------
    def polygon_sprite(self, sides, r, rotation, color, width=0, steps=72, star=0.0, inner=0.0):
        rot_q = int(round((rotation % (math.tau / sides)) / (math.tau / sides) * steps)) % steps
        rq = max(1.0, round(r * 2) / 2)
        wq = round(width * 2) / 2 if width else 0
        iq = round(inner * 2) / 2 if inner else 0
        key = ("p", sides, rq, rot_q, tuple(color[:3]), wq, steps, star, iq)
        spr = self._shapes.get(key)
        if spr is None:
            angle = rot_q / steps * (math.tau / sides)
            size = int(math.ceil(rq * 2 + 4 + wq))
            ss = SUPERSAMPLE
            big = pygame.Surface((size * ss, size * ss), pygame.SRCALPHA)
            big.fill((color[0], color[1], color[2], 0))
            c = size * ss / 2
            def ring_points(radius):
                pts = []
                n = sides * (2 if star else 1)
                for i in range(n):
                    a = angle + i * math.tau / n - math.pi / 2
                    rr = radius * ss * (star if (star and i % 2) else 1.0)
                    pts.append((c + math.cos(a) * rr, c + math.sin(a) * rr))
                return pts

            pts = ring_points(rq)
            if wq:
                pygame.draw.polygon(big, (*color[:3], 255), pts, max(1, int(wq * ss)))
            else:
                pygame.draw.polygon(big, (*color[:3], 255), pts)
                if iq:
                    # punch out the middle to leave a band of even thickness
                    pygame.draw.polygon(big, (color[0], color[1], color[2], 0), ring_points(iq))
            spr = pygame.transform.smoothscale(big, (size, size))
            spr = self._shapes.put(key, _prepare(spr))
        return spr

    def polygon(self, surface, center, sides, r, rotation, color, width=0, alpha=255, star=0.0, inner=0.0):
        spr = self.polygon_sprite(sides, r, rotation, color, width, star=star, inner=inner)
        spr.set_alpha(int(alpha))
        w = spr.get_width()
        surface.blit(spr, (int(center[0] - w / 2 + 0.5), int(center[1] - w / 2 + 0.5)))

    def triangle(self, surface, center, size, angle, color, alpha=255):
        """A dart-shaped triangle pointing along ``angle``."""
        steps = 64
        aq = int(round((angle % math.tau) / math.tau * steps)) % steps
        sq = max(2, int(size))
        key = ("t", sq, aq, tuple(color[:3]))
        spr = self._shapes.get(key)
        if spr is None:
            a = aq / steps * math.tau
            ss = SUPERSAMPLE
            dim = int(sq * 3)
            big = pygame.Surface((dim * ss, dim * ss), pygame.SRCALPHA)
            big.fill((color[0], color[1], color[2], 0))
            c = dim * ss / 2
            base = [(1.3, 0.0), (-0.6, -0.55), (-0.3, 0.0), (-0.6, 0.55)]
            pts = []
            for px, py in base:
                x = (px * math.cos(a) - py * math.sin(a)) * sq * ss
                y = (px * math.sin(a) + py * math.cos(a)) * sq * ss
                pts.append((c + x, c + y))
            pygame.draw.polygon(big, (*color[:3], 255), pts)
            spr = self._shapes.put(key, _prepare(pygame.transform.smoothscale(big, (dim, dim))))
        spr.set_alpha(int(alpha))
        w = spr.get_width()
        surface.blit(spr, (int(center[0] - w / 2), int(center[1] - w / 2)))

    # ------------------------------------------------------------------
    # Panels (rounded rects with border and soft shadow)
    # ------------------------------------------------------------------
    def panel_surface(self, w, h, radius, fill, border=None, border_width=1, fill_alpha=255,
                      border_alpha=255):
        key = (int(w), int(h), radius, tuple(fill[:3]), tuple(border[:3]) if border else None,
               border_width, fill_alpha, border_alpha)
        surf = self._panels.get(key)
        if surf is None:
            w, h = max(2, int(w)), max(2, int(h))
            d_out = round_rect_sdf(w, h, radius)
            a_out = np.clip(0.5 - d_out, 0, 1)
            if border and border_width > 0:
                d_in = round_rect_sdf(w, h, radius, inset=border_width)
                a_in = np.clip(0.5 - d_in, 0, 1)
                ba = np.clip(a_out - a_in, 0, 1) * (border_alpha / 255.0)
                fa = a_in * (fill_alpha / 255.0)
                total = ba + fa * (1 - ba)
                safe = np.where(total > 1e-6, total, 1)
                rgb = np.zeros((w, h, 3), dtype=np.float32)
                for i in range(3):
                    rgb[:, :, i] = (border[i] * ba + fill[i] * fa * (1 - ba)) / safe
                surf = pygame.Surface((w, h), pygame.SRCALPHA)
                pygame.surfarray.pixels3d(surf)[:, :, :] = np.clip(rgb, 0, 255).astype(np.uint8)
                alpha = pygame.surfarray.pixels_alpha(surf)
                alpha[:, :] = np.clip(total * 255 + 0.5, 0, 255).astype(np.uint8)
                del alpha
            else:
                surf = _alpha_surface(w, h, fill, a_out * (fill_alpha / 255.0))
            surf = self._panels.put(key, _prepare(surf))
        return surf

    def shadow_surface(self, w, h, radius, blur=18, alpha=110):
        key = ("shadow", int(w), int(h), radius, blur, alpha)
        surf = self._panels.get(key)
        if surf is None:
            pad = blur * 2
            W, H = int(w) + pad * 2, int(h) + pad * 2
            xs, ys = _grid(W, H)
            hw, hh = w / 2.0, h / 2.0
            r = min(radius, hw, hh)
            qx = np.abs(xs - W / 2.0) - (hw - r)
            qy = np.abs(ys - H / 2.0) - (hh - r)
            d = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2) + np.minimum(np.maximum(qx, qy), 0) - r
            a = np.clip(1 - (d + blur * 0.3) / blur, 0, 1) ** 2 * (alpha / 255.0)
            surf = self._panels.put(key, _prepare(_alpha_surface(W, H, (0, 0, 0), a)))
        return surf

    def panel(self, surface, rect, radius=16, fill=config.SURFACE, border=config.BORDER, border_width=1,
              fill_alpha=255, border_alpha=255, shadow=False, alpha=255):
        rect = pygame.Rect(rect)
        if shadow:
            sh = self.shadow_surface(rect.w, rect.h, radius)
            pad = (sh.get_width() - rect.w) // 2
            sh.set_alpha(int(alpha))
            surface.blit(sh, (rect.x - pad, rect.y - pad + 8))
        surf = self.panel_surface(rect.w, rect.h, radius, fill, border, border_width, fill_alpha, border_alpha)
        surf.set_alpha(int(alpha))
        surface.blit(surf, rect.topleft)
        return rect

    def pill(self, surface, rect, fill, border=None, fill_alpha=255, alpha=255):
        rect = pygame.Rect(rect)
        return self.panel(surface, rect, radius=rect.h // 2, fill=fill, border=border,
                          border_width=1 if border else 0, fill_alpha=fill_alpha, alpha=alpha)

    # ------------------------------------------------------------------
    # Icons
    # ------------------------------------------------------------------
    def icon(self, surface, name, center, size, color, alpha=255):
        key = (name, int(size), tuple(color[:3]))
        spr = self._icons.get(key)
        if spr is None:
            spr = self._icons.put(key, _prepare(_draw_icon(name, int(size), color)))
        spr.set_alpha(int(alpha))
        surface.blit(spr, spr.get_rect(center=(int(center[0]), int(center[1]))))

    def clear(self):
        for cache in (self._text, self._shapes, self._glows, self._panels, self._icons):
            cache.clear()


# ----------------------------------------------------------------------
# Icon drawing (supersampled vector shapes)
# ----------------------------------------------------------------------
def _draw_icon(name, size, color):
    ss = SUPERSAMPLE
    S = size * ss
    big = pygame.Surface((S, S), pygame.SRCALPHA)
    big.fill((color[0], color[1], color[2], 0))
    col = (*color[:3], 255)
    c = S / 2
    u = S / 24.0  # icons are designed on a 24-unit grid

    def pt(x, y):
        return (x * u, y * u)

    if name == "heart":
        pygame.draw.circle(big, col, pt(8.2, 9), 5.2 * u)
        pygame.draw.circle(big, col, pt(15.8, 9), 5.2 * u)
        pygame.draw.polygon(big, col, [pt(3.2, 10.6), pt(20.8, 10.6), pt(12, 21)])
    elif name == "heart_empty":
        pygame.draw.circle(big, col, pt(8.2, 9), 5.2 * u, max(1, int(1.6 * u)))
        pygame.draw.circle(big, col, pt(15.8, 9), 5.2 * u, max(1, int(1.6 * u)))
        pygame.draw.lines(big, col, False, [pt(3.4, 10.8), pt(12, 20.6), pt(20.6, 10.8)], max(1, int(1.8 * u)))
        # erase the inner overlap so it reads as an outline
        inner = (color[0], color[1], color[2], 0)
        pygame.draw.circle(big, inner, pt(8.2, 9), 3.6 * u)
        pygame.draw.circle(big, inner, pt(15.8, 9), 3.6 * u)
        pygame.draw.polygon(big, inner, [pt(5.2, 10.4), pt(18.8, 10.4), pt(12, 18.2)])
    elif name == "key":
        pygame.draw.circle(big, col, pt(7.5, 12), 5.2 * u, max(1, int(2.2 * u)))
        pygame.draw.rect(big, col, (*pt(11.5, 10.8), 10 * u, 2.6 * u))
        pygame.draw.rect(big, col, (*pt(17.4, 13), 2.4 * u, 3.6 * u))
        pygame.draw.rect(big, col, (*pt(20.2, 13), 1.9 * u, 2.6 * u))
    elif name == "star":
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            rr = (10.5 if i % 2 == 0 else 4.4) * u
            pts.append((c + math.cos(a) * rr, c + 1.0 * u + math.sin(a) * rr))
        pygame.draw.polygon(big, col, pts)
    elif name == "play":
        pygame.draw.polygon(big, col, [pt(7, 4.5), pt(19.5, 12), pt(7, 19.5)])
    elif name == "pause":
        pygame.draw.rect(big, col, (*pt(6, 5), 4.2 * u, 14 * u), border_radius=int(u))
        pygame.draw.rect(big, col, (*pt(13.8, 5), 4.2 * u, 14 * u), border_radius=int(u))
    elif name == "trophy":
        pygame.draw.rect(big, col, (*pt(7, 3.5), 10 * u, 9 * u), border_bottom_left_radius=int(5 * u),
                         border_bottom_right_radius=int(5 * u))
        pygame.draw.circle(big, col, pt(6.5, 7.5), 3.2 * u, max(1, int(1.5 * u)))
        pygame.draw.circle(big, col, pt(17.5, 7.5), 3.2 * u, max(1, int(1.5 * u)))
        pygame.draw.rect(big, col, (*pt(10.8, 12), 2.4 * u, 5 * u))
        pygame.draw.rect(big, col, (*pt(7, 17.5), 10 * u, 3 * u), border_radius=int(u))
    elif name == "gear":
        pygame.draw.circle(big, col, (c, c), 7.2 * u)
        for i in range(8):
            a = i * math.pi / 4
            x, y = c + math.cos(a) * 8.6 * u, c + math.sin(a) * 8.6 * u
            pygame.draw.circle(big, col, (x, y), 2.4 * u)
        pygame.draw.circle(big, (color[0], color[1], color[2], 0), (c, c), 3.2 * u)
    elif name == "book":
        pygame.draw.rect(big, col, (*pt(4, 4), 7.4 * u, 16 * u), border_radius=int(1.5 * u))
        pygame.draw.rect(big, col, (*pt(12.6, 4), 7.4 * u, 16 * u), border_radius=int(1.5 * u))
    elif name == "cart":
        pygame.draw.lines(big, col, False, [pt(2.5, 4.5), pt(6, 4.5), pt(8.5, 15), pt(19, 15), pt(21, 7.5), pt(7, 7.5)],
                          max(1, int(2 * u)))
        pygame.draw.circle(big, col, pt(9.5, 19), 2 * u)
        pygame.draw.circle(big, col, pt(17.5, 19), 2 * u)
    elif name == "user":
        pygame.draw.circle(big, col, pt(12, 8), 4.6 * u)
        pygame.draw.ellipse(big, col, (*pt(4, 14), 16 * u, 12 * u))
    elif name == "exit":
        pygame.draw.rect(big, col, (*pt(4, 4), 9 * u, 16 * u), max(1, int(2 * u)), border_radius=int(1.5 * u))
        pygame.draw.line(big, col, pt(10, 12), pt(20, 12), max(1, int(2.2 * u)))
        pygame.draw.polygon(big, col, [pt(21.5, 12), pt(16.5, 7.5), pt(16.5, 16.5)])
    elif name == "sandbox":
        pygame.draw.rect(big, col, (*pt(4, 12), 7 * u, 7 * u), border_radius=int(1.5 * u))
        pygame.draw.circle(big, col, pt(16.5, 15.5), 3.8 * u)
        pygame.draw.polygon(big, col, [pt(12, 3.5), pt(16.5, 10.5), pt(7.5, 10.5)])
    elif name == "calendar":
        pygame.draw.rect(big, col, (*pt(3.5, 5), 17 * u, 15 * u), max(1, int(2 * u)), border_radius=int(2 * u))
        pygame.draw.rect(big, col, (*pt(3.5, 5), 17 * u, 5 * u), border_top_left_radius=int(2 * u),
                         border_top_right_radius=int(2 * u))
        pygame.draw.rect(big, col, (*pt(7, 2.5), 2.2 * u, 4 * u))
        pygame.draw.rect(big, col, (*pt(14.8, 2.5), 2.2 * u, 4 * u))
        pygame.draw.rect(big, col, (*pt(12.5, 13), 4 * u, 4 * u))
    elif name == "clock":
        pygame.draw.circle(big, col, (c, c), 9.5 * u, max(1, int(2 * u)))
        pygame.draw.line(big, col, (c, c), pt(12, 6.5), max(1, int(2 * u)))
        pygame.draw.line(big, col, (c, c), pt(16, 13.5), max(1, int(2 * u)))
    elif name == "infinity":
        pygame.draw.ellipse(big, col, (*pt(2.5, 7), 10 * u, 10 * u), max(1, int(2.2 * u)))
        pygame.draw.ellipse(big, col, (*pt(11.5, 7), 10 * u, 10 * u), max(1, int(2.2 * u)))
    elif name == "lock":
        pygame.draw.rect(big, col, (*pt(5, 10.5), 14 * u, 10.5 * u), border_radius=int(2 * u))
        pygame.draw.circle(big, col, pt(12, 10), 5 * u, max(1, int(2.2 * u)))
    elif name == "check":
        pygame.draw.lines(big, col, False, [pt(5, 12.5), pt(10, 17.5), pt(19.5, 6.5)], max(1, int(2.8 * u)))
    elif name == "shield":
        pygame.draw.polygon(big, col, [pt(12, 2.5), pt(20, 5.5), pt(19, 13), pt(12, 21.5), pt(5, 13), pt(4, 5.5)])
    elif name == "assist":
        pygame.draw.circle(big, col, (c, c), 9 * u, max(1, int(1.6 * u)))
        pygame.draw.circle(big, col, (c, c), 3 * u)
        for a in range(4):
            ang = a * math.pi / 2
            pygame.draw.line(big, col, (c + math.cos(ang) * 5.5 * u, c + math.sin(ang) * 5.5 * u),
                             (c + math.cos(ang) * 11.5 * u, c + math.sin(ang) * 11.5 * u), max(1, int(1.8 * u)))
    elif name == "damage":
        pygame.draw.polygon(big, col, [pt(12, 2), pt(14.5, 9.5), pt(22, 12), pt(14.5, 14.5), pt(12, 22),
                                       pt(9.5, 14.5), pt(2, 12), pt(9.5, 9.5)])
    elif name == "bolt":
        pygame.draw.polygon(big, col, [pt(13.5, 2), pt(5, 13.5), pt(11, 13.5), pt(9.5, 22), pt(19, 9.5),
                                       pt(12.8, 9.5)])
    elif name == "clover":
        for dx, dy in ((0, -4.2), (4.2, 0), (0, 4.2), (-4.2, 0)):
            pygame.draw.circle(big, col, pt(12 + dx, 11 + dy), 4.2 * u)
        pygame.draw.line(big, col, pt(12, 12), pt(15, 22), max(1, int(1.8 * u)))
    elif name == "snowflake":
        for a in range(6):
            ang = a * math.pi / 3
            x2, y2 = c + math.cos(ang) * 10 * u, c + math.sin(ang) * 10 * u
            pygame.draw.line(big, col, (c, c), (x2, y2), max(1, int(2 * u)))
            for side in (-1, 1):
                bx, by = c + math.cos(ang) * 6 * u, c + math.sin(ang) * 6 * u
                pygame.draw.line(big, col, (bx, by), (bx + math.cos(ang + side * 0.8) * 3.2 * u,
                                                      by + math.sin(ang + side * 0.8) * 3.2 * u), max(1, int(1.6 * u)))
    elif name == "nova":
        pygame.draw.circle(big, col, (c, c), 4.5 * u)
        pygame.draw.circle(big, col, (c, c), 9.5 * u, max(1, int(1.8 * u)))
        for a in range(8):
            ang = a * math.pi / 4 + math.pi / 8
            pygame.draw.circle(big, col, (c + math.cos(ang) * 7 * u, c + math.sin(ang) * 7 * u), 1.1 * u)
    elif name == "frenzy":
        pygame.draw.polygon(big, col, [pt(12, 2), pt(15, 9), pt(22.5, 9.5), pt(16.5, 14.5), pt(18.5, 22),
                                       pt(12, 17.8), pt(5.5, 22), pt(7.5, 14.5), pt(1.5, 9.5), pt(9, 9)])
    elif name.startswith("reticle_"):
        style = name.split("_", 1)[1]
        _draw_reticle_shape(big, style, c, c, 9.5 * u, col, u)
    elif name == "arrow_left":
        pygame.draw.polygon(big, col, [pt(15, 4), pt(7, 12), pt(15, 20)])
    elif name == "restart":
        lw = max(1, int(2.4 * u))
        rect = pygame.Rect(0, 0, 16 * u, 16 * u)
        rect.center = (c, c + 0.5 * u)
        pygame.draw.arc(big, col, rect, math.radians(-10), math.radians(250), lw)
        pygame.draw.polygon(big, col, [pt(12.5, 1.5), pt(17.5, 4.8), pt(12.5, 8.5)])
    elif name == "wall":
        pygame.draw.rect(big, col, (*pt(9, 2), 6 * u, 7.5 * u), border_radius=int(1.2 * u))
        pygame.draw.rect(big, col, (*pt(9, 14.5), 6 * u, 7.5 * u), border_radius=int(1.2 * u))
        for y in (11, 13):
            pygame.draw.circle(big, col, pt(12, y), 0.9 * u)
    elif name == "arrow_right":
        pygame.draw.polygon(big, col, [pt(9, 4), pt(17, 12), pt(9, 20)])
    elif name == "plus":
        pygame.draw.rect(big, col, (*pt(10.6, 4), 2.8 * u, 16 * u), border_radius=int(u))
        pygame.draw.rect(big, col, (*pt(4, 10.6), 16 * u, 2.8 * u), border_radius=int(u))
    elif name == "minus":
        pygame.draw.rect(big, col, (*pt(4, 10.6), 16 * u, 2.8 * u), border_radius=int(u))
    elif name == "skull":
        pygame.draw.circle(big, col, pt(12, 10), 8 * u)
        pygame.draw.rect(big, col, (*pt(7.5, 14), 9 * u, 6.5 * u), border_radius=int(1.5 * u))
        hole = (color[0], color[1], color[2], 0)
        pygame.draw.circle(big, hole, pt(9, 10.5), 2.2 * u)
        pygame.draw.circle(big, hole, pt(15, 10.5), 2.2 * u)
    else:  # fallback dot
        pygame.draw.circle(big, col, (c, c), 8 * u)
    return pygame.transform.smoothscale(big, (size, size))


def _draw_reticle_shape(surf, style, cx, cy, r, col, u):
    lw = max(1, int(1.8 * u))
    if style == "ring":
        pygame.draw.circle(surf, col, (cx, cy), r, lw)
        pygame.draw.circle(surf, col, (cx, cy), 1.6 * u)
    elif style == "dot":
        pygame.draw.circle(surf, col, (cx, cy), 3.2 * u)
        pygame.draw.circle(surf, (*col[:3], 110), (cx, cy), r * 0.8, max(1, int(1.1 * u)))
    elif style == "diamond":
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        pygame.draw.polygon(surf, col, pts, lw)
        pygame.draw.circle(surf, col, (cx, cy), 1.6 * u)
    else:  # cross
        gap = r * 0.35
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(surf, col, (cx + dx * gap, cy + dy * gap), (cx + dx * r, cy + dy * r), lw)
        pygame.draw.circle(surf, col, (cx, cy), 1.5 * u)
