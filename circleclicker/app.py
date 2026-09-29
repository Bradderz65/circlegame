"""Application shell: window, main loop, scene stack and shared services."""

import os
import sys
import time

import pygame

from . import __version__
from . import config as C
from .audio import Audio
from .gfx import Gfx
from .progression import AccountStore
from .scores import Leaderboard
from .settings import Settings
from .ui.background import Background

BLANK_CURSOR = ((8, 8), (0, 0), (0,) * 8, (0,) * 8)


def _make_icon():
    surf = pygame.Surface((64, 64), pygame.SRCALPHA)
    for r, col in ((30, C.ACCENT), (21, (255, 86, 110)), (11, C.GOLD)):
        pygame.draw.circle(surf, col, (32, 32), r)
        pygame.draw.circle(surf, (12, 16, 30), (32, 32), r - 4)
    pygame.draw.circle(surf, (245, 248, 255), (32, 32), 4)
    return surf


class App:
    def __init__(self, headless=False):
        # The original game forced SDL_AUDIODRIVER=alsa, which breaks audio on
        # Windows, macOS and PipeWire setups - let SDL pick the right driver.
        if not headless:
            os.environ.setdefault("SDL_VIDEO_CENTERED", "1")
        pygame.init()
        self.headless = headless
        self.settings = Settings.load()
        self.screen = None
        self.vsync_active = False
        self._create_display()
        pygame.display.set_caption(C.TITLE)
        try:
            pygame.display.set_icon(_make_icon())
        except pygame.error:
            pass
        pygame.key.set_repeat(320, 40)
        self.clock = pygame.time.Clock()
        self.gfx = Gfx()
        self.audio = Audio(self.settings)
        self.accounts = AccountStore()
        self.leaderboard = Leaderboard()
        self.background = Background()
        self.profile = None
        self.stack = []
        self.running = True
        self.keyboard_mode = False
        self.fps = 0.0
        self._fps_acc = 0.0
        self._fps_frames = 0
        self.frame_ms = 0.0
        self._transition = None  # dict(phase, t, action)
        self._veil = pygame.Surface((C.WIDTH, C.HEIGHT)).convert()
        self._veil.fill((6, 8, 16))
        self._cursor_mode = None
        self.time = 0.0
        self.version = __version__
        self.fake_mouse = None  # tests and tools drive the mouse through this

    # ------------------------------------------------------------------
    # Display
    # ------------------------------------------------------------------
    def _create_display(self):
        flags = pygame.SCALED
        if self.settings.fullscreen and not self.headless:
            flags |= pygame.FULLSCREEN
        try:
            self.screen = pygame.display.set_mode((C.WIDTH, C.HEIGHT), flags, vsync=1 if self.settings.vsync else 0)
            self.vsync_active = bool(self.settings.vsync)
        except pygame.error:
            self.screen = pygame.display.set_mode((C.WIDTH, C.HEIGHT), flags)
            self.vsync_active = False

    def toggle_fullscreen(self):
        self.settings.fullscreen = not self.settings.fullscreen
        ok = False
        try:
            ok = pygame.display.toggle_fullscreen() != 0
        except pygame.error:
            ok = False
        if not ok:
            self._create_display()
        self.settings.save()

    def apply_vsync(self):
        self._create_display()

    # ------------------------------------------------------------------
    # Scenes
    # ------------------------------------------------------------------
    @property
    def scene(self):
        return self.stack[-1] if self.stack else None

    def _activate(self, scene):
        scene.layout()
        scene.enter()
        if scene.music:
            self.audio.music(scene.music)

    def push(self, scene, fade=False):
        def action():
            if self.scene:
                self.scene.exit()
            self.stack.append(scene)
            self._activate(scene)
        self._run(action, fade)

    def pop(self, fade=False):
        def action():
            if self.stack:
                self.stack.pop().exit()
            if self.scene:
                self.scene.layout()
                self.scene.enter()
                if self.scene.music:
                    self.audio.music(self.scene.music)
            else:
                self.running = False
        self._run(action, fade)

    def switch(self, scene, fade=True):
        """Replace the whole stack with ``scene``."""
        def action():
            while self.stack:
                self.stack.pop().exit()
            self.stack.append(scene)
            self._activate(scene)
        self._run(action, fade)

    def replace(self, scene, fade=True):
        """Replace the top scene."""
        def action():
            if self.stack:
                self.stack.pop().exit()
            self.stack.append(scene)
            self._activate(scene)
        self._run(action, fade)

    def transition(self, action, fade=True):
        """Run ``action`` (any stack changes) behind a single fade."""
        self._run(action, fade)

    def _run(self, action, fade):
        if fade and not self.headless:
            self._transition = {"phase": "out", "t": 0.0, "action": action}
        else:
            action()

    def quit(self):
        self.running = False

    # ------------------------------------------------------------------
    # Profile
    # ------------------------------------------------------------------
    def sign_in(self, profile):
        self.profile = profile
        if not profile.is_guest:
            self.settings.last_profile = profile.name
            self.settings.save()
            self.accounts.touch(profile)

    def sign_out(self):
        self.profile = None

    # ------------------------------------------------------------------
    # Input helpers
    # ------------------------------------------------------------------
    def mouse_pos(self):
        if self.fake_mouse is not None:
            return self.fake_mouse
        return pygame.mouse.get_pos()

    def warp_mouse(self, x, y):
        if self.fake_mouse is not None:
            self.fake_mouse = (int(x), int(y))
            return
        try:
            pygame.mouse.set_pos((int(x), int(y)))
        except pygame.error:
            pass

    def _apply_cursor(self):
        scene = self.scene
        mode = scene.cursor if scene else "system"
        if self._transition:
            mode = self._cursor_mode or mode
        if mode == self._cursor_mode:
            return
        self._cursor_mode = mode
        try:
            if mode == "hidden":
                pygame.mouse.set_cursor(*BLANK_CURSOR)
                pygame.event.set_grab(True)
            else:
                pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_ARROW)
                pygame.event.set_grab(False)
            pygame.mouse.set_visible(True)
        except pygame.error:
            pass

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self, first_scene):
        self.switch(first_scene, fade=False)
        while self.running:
            self.step()
        self.shutdown()

    def step(self, dt=None, events=None):
        """One frame. ``dt``/``events`` can be injected (tests)."""
        if dt is None:
            cap = self.settings.fps_cap
            raw = self.clock.tick(cap if cap else 0) / 1000.0
        else:
            raw = dt
        start = time.perf_counter()
        dt = min(raw, 0.05)
        self.time += dt
        self._fps_acc += raw
        self._fps_frames += 1
        if self._fps_acc >= 0.5:
            self.fps = self._fps_frames / self._fps_acc
            self._fps_acc = 0.0
            self._fps_frames = 0

        for event in (events if events is not None else pygame.event.get()):
            self.dispatch(event)

        self.audio.update(dt)
        if self._transition:
            tr = self._transition
            tr["t"] += dt
            if tr["phase"] == "out" and tr["t"] >= 0.12:
                tr["action"]()
                tr["phase"] = "in"
                tr["t"] = 0.0
            elif tr["phase"] == "in" and tr["t"] >= 0.16:
                self._transition = None
        scene = self.scene
        if scene is None:
            self.running = False
            return
        # hold the outgoing scene still while it fades out
        if not (self._transition and self._transition["phase"] == "out"):
            scene.update(dt)
        self._apply_cursor()
        self.draw()
        self.frame_ms = (time.perf_counter() - start) * 1000.0
        if not self.headless:
            pygame.display.flip()

    def dispatch(self, event):
        if event.type == pygame.QUIT:
            self.running = False
            return
        self.audio.handle_event(event)
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F11 or (event.key == pygame.K_RETURN and event.mod & pygame.KMOD_ALT):
                self.toggle_fullscreen()
                return
            if event.key == pygame.K_F3:
                self.settings.show_fps = not self.settings.show_fps
                self.settings.save()
                return
        if self._transition and self._transition["phase"] == "out":
            return
        if self.scene:
            self.scene.handle_event(event)

    def draw(self):
        screen = self.screen
        # draw any transparent overlays on top of the scene below them
        idx = len(self.stack) - 1
        while idx > 0 and self.stack[idx].transparent:
            idx -= 1
        top = self.scene
        for scene in self.stack[idx:]:
            if scene is not top and scene.transparent and getattr(top, "hide_overlays_below", False):
                continue
            scene.draw(screen)
        if self._transition:
            tr = self._transition
            if tr["phase"] == "out":
                a = min(1.0, tr["t"] / 0.12)
            else:
                a = max(0.0, 1.0 - tr["t"] / 0.16)
            if a > 0:
                self._veil.set_alpha(int(255 * a))
                screen.blit(self._veil, (0, 0))
        if self.settings.show_fps:
            txt = f"{self.fps:5.0f} FPS  {self.frame_ms:4.1f} ms"
            self.gfx.panel(screen, (C.WIDTH - 196, C.HEIGHT - 40, 180, 28), radius=8, fill=(10, 12, 22), border=C.BORDER,
                           fill_alpha=200)
            self.gfx.number(screen, txt, "body_semibold", 15, C.SUCCESS if self.fps > 100 else C.WARNING,
                            (C.WIDTH - 106, C.HEIGHT - 26), anchor="center")

    def shutdown(self):
        try:
            self.settings.save()
        except Exception:
            pass
        pygame.quit()


def main():
    app = App()
    from .scenes.profile import ProfileScene
    app.run(ProfileScene(app))
    return 0


if __name__ == "__main__":
    sys.exit(main())
