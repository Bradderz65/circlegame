"""Render every screen of the game headlessly and save PNGs.

    python tools/screenshots.py [output_dir]

Uses a throwaway data directory, so your real profiles and scores are never
touched. Also works as an end-to-end smoke test: it clicks and types its way
through the real scenes exactly like a player would.
"""

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
if "CIRCLECLICKER_DATA_DIR" not in os.environ:
    os.environ["CIRCLECLICKER_DATA_DIR"] = tempfile.mkdtemp(prefix="circleclicker-shots-")

import pygame  # noqa: E402

from circleclicker.app import App  # noqa: E402
from circleclicker.game import difficulty as D  # noqa: E402
from circleclicker.scores import ScoreEntry  # noqa: E402


class Driver:
    """Feeds synthetic input into an App and steps it at a fixed rate."""

    def __init__(self, out):
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.app = App(headless=True)
        self.app.fake_mouse = (800, 450)
        self.shots = []

    def step(self, seconds=0.0, events=None, fps=60):
        app = self.app
        app.step(1 / fps, events or [])
        n = int(seconds * fps)
        for _ in range(n):
            app.step(1 / fps, [])

    def move(self, pos, seconds=0.05):
        self.app.fake_mouse = pos
        self.step(seconds, [pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))])

    def click(self, pos, seconds=0.3):
        self.app.fake_mouse = pos
        down = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1)
        up = pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1)
        self.step(0, [pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0))])
        self.step(0, [down])
        self.step(seconds, [up])

    def key(self, k, mod=0, unicode="", seconds=0.3):
        self.step(seconds, [pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod, unicode=unicode, scancode=0)])

    def type(self, text):
        for ch in text:
            self.step(0, [pygame.event.Event(pygame.KEYDOWN, key=ord(ch.lower()) if ch.isalnum() else 0, mod=0,
                                             unicode=ch, scancode=0)])

    def click_button(self, text, seconds=0.4):
        for w in self.app.scene.widgets:
            if getattr(w, "text", None) == text and w.visible:
                self.click(w.rect.center, seconds)
                return
        raise AssertionError(f"no button {text!r} on {type(self.app.scene).__name__}")

    def shot(self, name):
        path = self.out / f"{len(self.shots):02d}_{name}.png"
        pygame.image.save(self.app.screen, str(path))
        self.shots.append(path)
        print("saved", path.name)


def scene_name(d):
    return type(d.app.scene).__name__


def run(out):
    d = Driver(out)
    app = d.app
    # a couple of existing profiles and some scores so the screens have content
    for name, keys in (("Brad", 34), ("Steve", 12), ("Mia", 3)):
        prof, _ = app.accounts.create(name, "pw")
        prof.add_keys(keys)
        prof.save()
    import random
    rng = random.Random(4)
    for i, name in enumerate(["Brad", "Steve", "Mia", "Nova", "Kai", "Robin", "Jules", "Sam", "Ada", "Lee"]):
        app.leaderboard.submit(ScoreEntry(name=name, score=int(90000 / (i + 1) + rng.randint(0, 900)),
                                          wave=max(3, 26 - 2 * i), difficulty="medium", mode=D.ENDLESS,
                                          accuracy=rng.uniform(0.6, 0.95), max_combo=rng.randint(20, 160),
                                          kills=rng.randint(80, 600), date="2026-09-2" + str(i % 9),
                                          assists=["aim_assist"] if i == 6 else []))

    from circleclicker.scenes.profile import ProfileScene
    app.run_first = None
    app.switch(ProfileScene(app), fade=False)
    d.step(1.0)
    d.shot("profiles")
    d.click_button("New profile")
    d.type("Alex")
    d.step(0.2)
    d.shot("create_profile")
    d.key(pygame.K_TAB)
    d.type("secret")
    d.key(pygame.K_RETURN, seconds=0.8)
    assert scene_name(d) == "MenuScene", scene_name(d)
    app.profile.add_keys(40)
    app.profile.save()
    d.move((300, 280), 0.6)
    d.shot("menu")

    # --- run setup
    d.key(pygame.K_SPACE, seconds=0.6)
    assert scene_name(d) == "SetupScene"
    d.shot("setup_endless")
    app.scene.set_mode(D.TIMED)
    d.step(0.4)
    d.shot("setup_timed")
    app.scene.set_mode(D.DAILY)
    d.step(0.4)
    d.shot("setup_daily")
    app.scene.set_mode(D.ENDLESS)
    d.step(0.1)

    # --- play
    d.click_button("Start run", 0.2)
    assert scene_name(d) == "PlayScene"
    play = app.scene
    d.move((800, 500), 2.3)
    d.shot("play_wave1_intro")
    d.step(2.5)
    d.shot("play_wave1")

    w = play.world
    w.director.begin_wave(14)
    for kind in ("normal", "fast", "tank", "hexagon", "snake", "orbiter", "ghost", "phaser", "charger", "swarm",
                 "guardian", "balloon"):
        w.spawn_kind(kind)
    w.combo = 34
    w.max_combo = 34
    w.score = 48210
    d.step(1.6)
    d.shot("play_wave14")
    # pop something to show effects
    for e in list(w.enemies):
        if e.kind in ("normal", "fast") and e.hittable():
            d.move((int(e.x), int(e.y)), 0)
            d.click((int(e.x), int(e.y)), 0)
    d.step(0.08)
    d.shot("play_hits")

    d.key(pygame.K_ESCAPE, seconds=0.4)
    assert scene_name(d) == "PauseScene"
    d.shot("pause")
    d.click_button("Settings", 0.4)
    d.shot("settings_ingame")
    d.key(pygame.K_ESCAPE, seconds=0.2)
    d.key(pygame.K_ESCAPE, seconds=0.2)
    assert scene_name(d) == "PlayScene"

    # boss
    for e in list(w.enemies):
        e.vanish()
    w.flocks.clear()
    w.director.begin_wave(20)
    d.step(4.0)
    d.shot("play_boss")

    # end the run -> results
    d.key(pygame.K_ESCAPE, seconds=0.3)
    d.click_button("End run", 0.8)
    assert scene_name(d) == "ResultsScene", scene_name(d)
    d.step(1.5)
    d.shot("results")
    d.click_button("Main menu", 0.8)
    assert scene_name(d) == "MenuScene", scene_name(d)

    # --- store
    d.key(pygame.K_u, seconds=0.6)
    assert scene_name(d) == "StoreScene"
    d.shot("store")
    d.click(app.scene.widgets[0].rect.center, 0.4)
    d.click(app.scene.widgets[1].rect.center, 0.6)
    d.shot("store_bought")
    d.key(pygame.K_ESCAPE, seconds=0.5)

    # --- leaderboard
    d.key(pygame.K_l, seconds=0.6)
    d.shot("leaderboard")
    d.key(pygame.K_ESCAPE, seconds=0.5)

    # --- codex
    d.key(pygame.K_c, seconds=0.6)
    for kind in ("tank", "snake", "orbiter"):
        app.profile.mark_seen(kind)
    app.scene.layout()
    app.scene.select("orbiter")
    d.step(1.2)
    d.shot("codex")
    app.scene.select("mimic")
    d.step(0.3)
    d.shot("codex_locked")
    app.scene.set_tab("other")
    d.step(0.4)
    d.shot("codex_other")
    d.key(pygame.K_ESCAPE, seconds=0.5)

    # --- settings + admin
    d.key(pygame.K_o, seconds=0.6)
    d.shot("settings_audio")
    app.scene.set_tab("display")
    d.step(0.3)
    d.shot("settings_display")
    app.scene.set_tab("gameplay")
    d.step(0.3)
    d.shot("settings_gameplay")
    d.click_button("Admin tools", 0.6)
    d.shot("admin_locked")
    d.type("1379")
    d.key(pygame.K_RETURN, seconds=0.4)
    d.shot("admin")
    d.key(pygame.K_ESCAPE, seconds=0.5)
    d.key(pygame.K_ESCAPE, seconds=0.5)
    assert scene_name(d) == "MenuScene", scene_name(d)

    # --- sandbox
    d.key(pygame.K_s, seconds=0.6)
    assert scene_name(d) == "PlayScene"
    for k in (pygame.K_1, pygame.K_9, pygame.K_w, pygame.K_e, pygame.K_g, pygame.K_b, pygame.K_x):
        d.key(k, seconds=0.1)
    d.move((800, 420), 2.5)
    d.shot("sandbox")
    return d.shots


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "screenshots")
    shots = run(out)
    print(f"{len(shots)} screenshots in {out}")
