"""A small widget kit: buttons, toggles, sliders, segmented pickers, text fields.

Widgets draw themselves with the shared Gfx caches and animate their hover
state. Keyboard focus is handled by the scene (see scenes.base.Scene).
"""

import math

import pygame

from .. import config as C
from ..util import approach, clamp, lerp_color


class Widget:
    focusable = True

    def __init__(self, rect):
        self.rect = pygame.Rect(rect)
        self.visible = True
        self.enabled = True
        self.hover = 0.0
        self.hovered = False
        self.focused = False
        self.pressed = False

    def contains(self, pos):
        return self.visible and self.rect.collidepoint(pos)

    def update(self, dt, mouse):
        self.hovered = self.enabled and self.contains(mouse)
        target = 1.0 if (self.hovered or self.focused) else 0.0
        self.hover = approach(self.hover, target, 16.0, dt)

    def on_mouse_down(self, pos):
        return False

    def on_mouse_up(self, pos):
        return False

    def on_mouse_drag(self, pos):
        pass

    def on_key(self, event):
        """Keyboard input while focused. Return True if consumed."""
        return False

    def activate(self):
        pass

    def draw(self, surf, g, focus_ring=False):
        pass

    def draw_focus(self, surf, g, radius=12):
        if self.focused:
            r = self.rect.inflate(8, 8)
            g.panel(surf, r, radius=radius + 4, fill=C.ACCENT, border=C.ACCENT, border_width=2, fill_alpha=0,
                    border_alpha=200)


class Button(Widget):
    STYLES = {
        "primary": (C.ACCENT, (140, 225, 255), (8, 20, 36)),
        "secondary": (C.SURFACE_2, C.SURFACE_3, C.TEXT),
        "ghost": (C.SURFACE, C.SURFACE_2, C.TEXT_DIM),
        "danger": ((150, 40, 64), (200, 60, 88), C.TEXT),
        "gold": (C.GOLD, (255, 228, 150), (40, 26, 4)),
    }

    def __init__(self, rect, text, on_click=None, style="secondary", icon=None, size=22, sub=None,
                 hotkey=None, align="center"):
        super().__init__(rect)
        self.text = text
        self.on_click = on_click
        self.style = style
        self.icon = icon
        self.size = size
        self.sub = sub
        self.hotkey = hotkey
        self.align = align
        self.flash = 0.0

    def activate(self):
        if self.enabled and self.on_click:
            self.flash = 1.0
            self.on_click()
            return True
        return False

    def on_mouse_down(self, pos):
        if self.enabled and self.contains(pos):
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
        self.flash = max(0.0, self.flash - dt * 4)

    def draw(self, surf, g, focus_ring=False):
        if not self.visible:
            return
        base, hover_col, text_col = self.STYLES.get(self.style, self.STYLES["secondary"])
        if not self.enabled:
            base, hover_col, text_col = C.SURFACE, C.SURFACE, C.TEXT_FAINT
        fill = lerp_color(base, hover_col, self.hover)
        border = lerp_color(C.BORDER, C.BORDER_BRIGHT, self.hover) if self.style in ("secondary", "ghost") else fill
        rect = self.rect.move(0, 1 if self.pressed else 0)
        fill_alpha = 255 if self.style != "ghost" else int(90 + 120 * self.hover)
        g.panel(surf, rect, radius=min(14, rect.h // 2), fill=fill, border=border, border_width=1, fill_alpha=fill_alpha)
        if self.flash > 0:
            g.panel(surf, rect, radius=min(14, rect.h // 2), fill=(255, 255, 255), border=None, fill_alpha=int(70 * self.flash))
        if focus_ring:
            self.draw_focus(surf, g, radius=min(14, rect.h // 2))
        family = "body_semibold"
        tw, th = g.text_size(self.text, family, self.size)
        icon_w = int(self.size * 1.15) if self.icon else 0
        gap = 10 if self.icon else 0
        total = icon_w + gap + tw
        if self.align == "left":
            x = rect.x + 18
        else:
            x = rect.centerx - total // 2
        cy = rect.centery if not self.sub else rect.centery - 9
        if self.icon:
            g.icon(surf, self.icon, (x + icon_w // 2, cy), icon_w, text_col)
        g.text(surf, self.text, family, self.size, text_col, (x + icon_w + gap, cy), anchor="midleft")
        if self.sub:
            g.text(surf, self.sub, "body", 15, lerp_color(text_col, C.TEXT_FAINT, 0.4),
                   (x + icon_w + gap, cy + 20), anchor="midleft")
        if self.hotkey:
            g.text(surf, self.hotkey, "body_medium", 14, C.TEXT_FAINT, (rect.right - 16, rect.centery), anchor="midright")


class Toggle(Widget):
    def __init__(self, rect, label, getter, setter, desc=None, enabled=True):
        super().__init__(rect)
        self.label = label
        self.getter = getter
        self.setter = setter
        self.desc = desc
        self.enabled = enabled
        self.knob = 1.0 if getter() else 0.0

    def activate(self):
        if self.enabled:
            self.setter(not self.getter())
            return True
        return False

    def on_mouse_down(self, pos):
        if self.enabled and self.contains(pos):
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
        self.knob = approach(self.knob, 1.0 if self.getter() else 0.0, 18.0, dt)

    def draw(self, surf, g, focus_ring=False):
        r = self.rect
        if self.hover > 0.01:
            g.panel(surf, r, radius=12, fill=C.SURFACE_2, border=None, fill_alpha=int(150 * self.hover))
        if focus_ring:
            self.draw_focus(surf, g)
        col = C.TEXT if self.enabled else C.TEXT_FAINT
        cy = r.centery if not self.desc else r.centery - 10
        g.text(surf, self.label, "body_medium", 20, col, (r.x + 16, cy), anchor="midleft")
        if self.desc:
            g.text(surf, self.desc, "body", 15, C.TEXT_FAINT, (r.x + 16, cy + 22), anchor="midleft")
        sw, sh = 52, 28
        track = pygame.Rect(r.right - sw - 16, r.centery - sh // 2, sw, sh)
        on_col = C.ACCENT if self.enabled else C.SURFACE_3
        g.pill(surf, track, lerp_color(C.SURFACE_3, on_col, self.knob))
        kx = track.x + 14 + (sw - 28) * self.knob
        g.circle(surf, (kx, track.centery), 10.5, (245, 248, 255) if self.enabled else C.TEXT_FAINT)


class Slider(Widget):
    def __init__(self, rect, label, getter, setter, lo=0.0, hi=1.0, step=0.05, fmt=None, on_change=None):
        super().__init__(rect)
        self.label = label
        self.getter = getter
        self.setter = setter
        self.lo = lo
        self.hi = hi
        self.step = step
        self.fmt = fmt or (lambda v: f"{int(round(v * 100))}%")
        self.dragging = False
        self.on_change = on_change

    def _track(self):
        r = self.rect
        return pygame.Rect(r.x + 16, r.bottom - 22, r.w - 32, 6)

    def _set_from_x(self, x):
        t = self._track()
        frac = clamp((x - t.x) / max(1, t.w), 0, 1)
        v = self.lo + frac * (self.hi - self.lo)
        v = round(v / self.step) * self.step
        self._set(v)

    def _set(self, v):
        v = clamp(v, self.lo, self.hi)
        if abs(v - self.getter()) > 1e-9:
            self.setter(v)
            if self.on_change:
                self.on_change(v)

    def on_mouse_down(self, pos):
        if self.contains(pos):
            self.dragging = True
            self._set_from_x(pos[0])
            return True
        return False

    def on_mouse_up(self, pos):
        was = self.dragging
        self.dragging = False
        return was

    def on_mouse_drag(self, pos):
        if self.dragging:
            self._set_from_x(pos[0])

    def on_key(self, event):
        if event.key in (pygame.K_LEFT, pygame.K_a):
            self._set(self.getter() - self.step)
            return True
        if event.key in (pygame.K_RIGHT, pygame.K_d):
            self._set(self.getter() + self.step)
            return True
        return False

    def draw(self, surf, g, focus_ring=False):
        r = self.rect
        if self.hover > 0.01 or self.dragging:
            g.panel(surf, r, radius=12, fill=C.SURFACE_2, border=None, fill_alpha=int(150 * max(self.hover, 0.6 if self.dragging else 0)))
        if focus_ring:
            self.draw_focus(surf, g)
        g.text(surf, self.label, "body_medium", 20, C.TEXT, (r.x + 16, r.y + 12))
        v = self.getter()
        g.text(surf, self.fmt(v), "body_semibold", 18, C.ACCENT, (r.right - 16, r.y + 13), anchor="topright")
        t = self._track()
        frac = (v - self.lo) / (self.hi - self.lo) if self.hi > self.lo else 0
        g.pill(surf, t, C.SURFACE_3)
        if frac > 0:
            g.pill(surf, pygame.Rect(t.x, t.y, max(t.h, int(t.w * frac)), t.h), C.ACCENT)
        g.circle(surf, (t.x + t.w * frac, t.centery), 9 + 2 * self.hover, (245, 248, 255))


class Segmented(Widget):
    def __init__(self, rect, options, getter, setter, size=18):
        super().__init__(rect)
        self.options = options  # [(value, label)]
        self.getter = getter
        self.setter = setter
        self.size = size
        self.sel_x = None

    def _cells(self):
        n = len(self.options)
        w = self.rect.w / n
        return [pygame.Rect(int(self.rect.x + i * w) + 3, self.rect.y + 3, int(w) - 6, self.rect.h - 6) for i in range(n)]

    def _index(self):
        v = self.getter()
        for i, (val, _) in enumerate(self.options):
            if val == v:
                return i
        return 0

    def on_mouse_down(self, pos):
        if not self.contains(pos):
            return False
        for (val, _), cell in zip(self.options, self._cells()):
            if cell.inflate(6, 6).collidepoint(pos):
                self.setter(val)
                return True
        return True

    def on_key(self, event):
        i = self._index()
        if event.key in (pygame.K_LEFT, pygame.K_a):
            self.setter(self.options[(i - 1) % len(self.options)][0])
            return True
        if event.key in (pygame.K_RIGHT, pygame.K_d):
            self.setter(self.options[(i + 1) % len(self.options)][0])
            return True
        return False

    def update(self, dt, mouse):
        super().update(dt, mouse)
        target = self._cells()[self._index()].x
        self.sel_x = target if self.sel_x is None else approach(self.sel_x, target, 20.0, dt)

    def draw(self, surf, g, focus_ring=False):
        g.panel(surf, self.rect, radius=self.rect.h // 2, fill=C.SURFACE, border=C.BORDER)
        if focus_ring:
            self.draw_focus(surf, g, radius=self.rect.h // 2)
        cells = self._cells()
        idx = self._index()
        sel = cells[idx].copy()
        if self.sel_x is not None:
            sel.x = int(self.sel_x)
        g.pill(surf, sel, C.SURFACE_3, border=C.BORDER_BRIGHT)
        for i, ((val, label), cell) in enumerate(zip(self.options, cells)):
            col = C.TEXT if i == idx else C.TEXT_DIM
            g.text(surf, label, "body_semibold", self.size, col, cell.center, anchor="center")


class TextField(Widget):
    def __init__(self, rect, placeholder="", password=False, max_len=16, on_submit=None, label=None):
        super().__init__(rect)
        self.value = ""
        self.placeholder = placeholder
        self.password = password
        self.max_len = max_len
        self.on_submit = on_submit
        self.label = label
        self.t = 0.0
        self.error = False

    def on_mouse_down(self, pos):
        return self.contains(pos)

    def on_key(self, event):
        if event.key == pygame.K_BACKSPACE:
            if event.mod & pygame.KMOD_CTRL:
                self.value = ""
            else:
                self.value = self.value[:-1]
            self.error = False
            return True
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.on_submit:
                self.on_submit()
            return True
        if event.key == pygame.K_v and event.mod & (pygame.KMOD_CTRL | pygame.KMOD_META):
            return True
        ch = event.unicode
        if ch and ch.isprintable() and len(self.value) < self.max_len and event.key not in (pygame.K_TAB,):
            self.value += ch
            self.error = False
            return True
        return False

    def activate(self):
        if self.on_submit:
            self.on_submit()
            return True
        return False

    def update(self, dt, mouse):
        super().update(dt, mouse)
        self.t += dt

    def draw(self, surf, g, focus_ring=False):
        r = self.rect
        if self.label:
            g.text(surf, self.label.upper(), "body_semibold", 13, C.TEXT_FAINT, (r.x + 2, r.y - 22))
        border = C.DANGER if self.error else (C.ACCENT if self.focused else lerp_color(C.BORDER, C.BORDER_BRIGHT, self.hover))
        g.panel(surf, r, radius=12, fill=C.SURFACE, border=border, border_width=2 if self.focused else 1)
        shown = ("•" * len(self.value)) if self.password else self.value
        x = r.x + 16
        if shown:
            rect = g.text(surf, shown, "body_medium", 22, C.TEXT, (x, r.centery), anchor="midleft")
            caret_x = rect.right + 2
        else:
            g.text(surf, self.placeholder, "body", 20, C.TEXT_FAINT, (x, r.centery), anchor="midleft")
            caret_x = x
        if self.focused and int(self.t * 2) % 2 == 0:
            pygame.draw.rect(surf, C.ACCENT, (caret_x, r.centery - 12, 2, 24))


class Label(Widget):
    focusable = False

    def __init__(self, pos, text, family="body", size=18, color=C.TEXT_DIM, anchor="topleft"):
        super().__init__((pos[0], pos[1], 1, 1))
        self.pos = pos
        self.text = text
        self.family = family
        self.size = size
        self.color = color
        self.anchor = anchor

    def draw(self, surf, g, focus_ring=False):
        g.text(surf, self.text, self.family, self.size, self.color, self.pos, anchor=self.anchor)


def draw_header(surf, g, title, subtitle=None, x=80, y=64, icon=None):
    if icon:
        g.icon(surf, icon, (x + 18, y + 26), 34, C.ACCENT)
        x += 52
    g.text(surf, title, "display_bold", 46, C.TEXT, (x, y))
    if subtitle:
        g.text(surf, subtitle, "body", 20, C.TEXT_DIM, (x, y + 62))


def draw_key_hints(surf, g, hints, y=None, x=None):
    """Footer of keyboard hints: [("Esc", "Back"), ("Enter", "Select")]."""
    y = C.HEIGHT - 44 if y is None else y
    total = 0
    parts = []
    for key, label in hints:
        kw = g.text_size(key, "body_semibold", 14)[0] + 16
        lw = g.text_size(label, "body", 15)[0]
        parts.append((key, label, kw, lw))
        total += kw + 8 + lw + 26
    total -= 26
    cx = (C.WIDTH - total) // 2 if x is None else x
    for key, label, kw, lw in parts:
        g.panel(surf, (cx, y - 13, kw, 26), radius=7, fill=C.SURFACE_2, border=C.BORDER)
        g.text(surf, key, "body_semibold", 14, C.TEXT_DIM, (cx + kw // 2, y), anchor="center")
        g.text(surf, label, "body", 15, C.TEXT_FAINT, (cx + kw + 8, y), anchor="midleft")
        cx += kw + 8 + lw + 26


def fmt_seconds(v):
    return f"{int(v)}s"


def pulse(t, speed=3.0):
    return 0.5 + 0.5 * math.sin(t * speed)
