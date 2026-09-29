"""Scene base class with shared widget handling and keyboard navigation."""

import math
import random

import pygame

from .. import config as C
from ..ui.widgets import Segmented, Slider, TextField


class Scene:
    """A screen. Scenes live on the app's stack; the top one gets input."""

    music = "menu"          # which music mode this scene wants (None = leave as is)
    cursor = "system"       # 'system' or 'hidden' (the game draws its own reticle)
    transparent = False     # draw the scene underneath first (overlays)
    hide_overlays_below = False  # when on top, skip other overlays under it

    def __init__(self, app):
        self.app = app
        self.widgets = []
        self.focus = -1
        self.time = 0.0
        self._dragging = None

    # -- lifecycle -----------------------------------------------------
    def enter(self):
        """Called when the scene becomes the top of the stack."""

    def exit(self):
        """Called when the scene leaves the top of the stack."""

    def layout(self):
        """(Re)build widgets."""

    # -- helpers ---------------------------------------------------------
    @property
    def g(self):
        return self.app.gfx

    def focusables(self):
        return [w for w in self.widgets if w.focusable and w.visible and w.enabled]

    def set_focus(self, widget):
        items = self.focusables()
        for w in self.widgets:
            w.focused = False
        if widget in items:
            widget.focused = True
            self.focus = items.index(widget)
        else:
            self.focus = -1

    def focused_widget(self):
        for w in self.widgets:
            if w.focused:
                return w
        return None

    def move_focus(self, step):
        items = self.focusables()
        if not items:
            return
        current = self.focused_widget()
        idx = items.index(current) if current in items else (-1 if step > 0 else 0)
        nxt = items[(idx + step) % len(items)]
        self.set_focus(nxt)
        self.app.audio.play("ui_move")

    def back(self):
        """Escape / back button."""
        self.app.pop()

    # -- events ----------------------------------------------------------
    def handle_event(self, event):
        app = self.app
        if event.type == pygame.MOUSEMOTION:
            app.keyboard_mode = False
            if self._dragging is not None:
                self._dragging.on_mouse_drag(event.pos)
            else:
                hovered = None
                for w in self.widgets:
                    if w.focusable and w.visible and w.enabled and w.contains(event.pos):
                        hovered = w
                if hovered is not None and not hovered.focused and not isinstance(self.focused_widget(), TextField):
                    self.set_focus(hovered)
                    app.audio.play("ui_move", 0.6)
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            app.keyboard_mode = False
            for w in reversed(self.widgets):
                if w.visible and w.enabled and w.on_mouse_down(event.pos):
                    if w.focusable:
                        self.set_focus(w)
                    self._dragging = w
                    if isinstance(w, (Slider, Segmented)):
                        app.audio.play("ui_move")
                    return True
            return False
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            w = self._dragging
            self._dragging = None
            if w is not None and w.on_mouse_up(event.pos):
                if not isinstance(w, (Slider, TextField)):
                    app.audio.play("ui_select")
                return True
            return False
        if event.type == pygame.KEYDOWN:
            focused = self.focused_widget()
            if event.key == pygame.K_ESCAPE:
                app.audio.play("ui_back")
                self.back()
                return True
            if isinstance(focused, TextField):
                if event.key == pygame.K_TAB:
                    self.move_focus(-1 if event.mod & pygame.KMOD_SHIFT else 1)
                    return True
                if event.key in (pygame.K_UP, pygame.K_DOWN):
                    self.move_focus(-1 if event.key == pygame.K_UP else 1)
                    return True
                if focused.on_key(event):
                    return True
                return False
            app.keyboard_mode = True
            if focused is not None and focused.on_key(event):
                app.audio.play("ui_move")
                return True
            if event.key in (pygame.K_DOWN, pygame.K_s) or (event.key == pygame.K_TAB and not event.mod & pygame.KMOD_SHIFT):
                self.move_focus(1)
                return True
            if event.key in (pygame.K_UP, pygame.K_w) or (event.key == pygame.K_TAB and event.mod & pygame.KMOD_SHIFT):
                self.move_focus(-1)
                return True
            if event.key in (pygame.K_RIGHT, pygame.K_d):
                self.move_focus(1)
                return True
            if event.key in (pygame.K_LEFT, pygame.K_a):
                self.move_focus(-1)
                return True
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                if focused is not None and focused.activate():
                    app.audio.play("ui_select")
                    return True
                items = self.focusables()
                if focused is None and items:
                    self.set_focus(items[0])
                    return True
        return False

    def update(self, dt):
        self.time += dt
        mouse = self.app.mouse_pos()
        for w in self.widgets:
            w.update(dt, mouse)

    def draw_widgets(self, surf):
        ring = self.app.keyboard_mode
        for w in self.widgets:
            if w.visible:
                w.draw(surf, self.g, focus_ring=ring and w.focused)

    def draw(self, surf):
        self.draw_widgets(surf)


class MenuBackdrop:
    """Shared animated background for menu screens: the arena background plus
    a few slow, softly glowing circles drifting behind the UI."""

    def __init__(self, app, count=7):
        self.app = app
        rng = random.Random(3)
        palette = [(255, 86, 110), (84, 164, 255), (255, 216, 74), (176, 108, 255), (96, 228, 162),
                   (255, 116, 184), (255, 148, 58), (96, 250, 222), (255, 96, 226)]
        self.orbs = []
        for i in range(count):
            self.orbs.append([rng.uniform(0, C.WIDTH), rng.uniform(0, C.HEIGHT), rng.uniform(-18, 18),
                              rng.uniform(-14, 14), rng.uniform(16, 44), palette[i % len(palette)],
                              rng.uniform(0, 6.28)])

    def update(self, dt):
        self.app.background.update(dt, self.app.settings.dynamic_background)
        for o in self.orbs:
            o[0] += o[2] * dt
            o[1] += o[3] * dt
            r = o[4]
            if o[0] < -r:
                o[0] = C.WIDTH + r
            elif o[0] > C.WIDTH + r:
                o[0] = -r
            if o[1] < -r:
                o[1] = C.HEIGHT + r
            elif o[1] > C.HEIGHT + r:
                o[1] = -r

    def draw(self, surf, t, dim=0.55):
        """``dim`` is how present the orbs are: ~0.55 on the title screens,
        lower behind busy screens so they never compete with the UI."""
        app = self.app
        app.background.draw(surf, t, app.settings.dynamic_background)
        g = app.gfx
        for x, y, vx, vy, r, col, ph in self.orbs:
            bob = 4 * math.sin(t * 0.8 + ph)
            g.glow(surf, (x, y + bob), r * 2.6, col, 0.28 * dim)
            g.circle(surf, (x, y + bob), r, col, alpha=int(60 * dim))
            g.circle(surf, (x, y + bob), r, col, width=2, alpha=int(110 * dim))
