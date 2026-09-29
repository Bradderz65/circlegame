"""The game screen (also used for Sandbox), with the pause overlay."""

import random

import pygame

from .. import config as C
from ..game import catalog
from ..game import difficulty as D
from ..game import modifiers as M
from ..game.pickups import FREEZE, FRENZY, HEART, KEY, NOVA, PICKUP_INFO, Pickup
from ..game.world import World
from ..scores import ScoreEntry
from ..ui.hud import Hud
from ..ui.preview import EnemyPreview, snapshot
from ..ui.widgets import Button, draw_key_hints
from ..ui.world_view import WorldView
from ..util import format_int
from .base import Scene

SANDBOX_KEYS = [
    (pygame.K_1, "1", "normal"), (pygame.K_2, "2", "fast"), (pygame.K_3, "3", "small"),
    (pygame.K_4, "4", "shrinking"), (pygame.K_5, "5", "balloon"), (pygame.K_6, "6", "teleporter"),
    (pygame.K_7, "7", "ghost"), (pygame.K_8, "8", "swarm"), (pygame.K_9, "9", "tank"),
    (pygame.K_0, "0", "hexagon"), (pygame.K_q, "Q", "phaser"), (pygame.K_w, "W", "snake"),
    (pygame.K_e, "E", "orbiter"), (pygame.K_t, "T", "charger"), (pygame.K_y, "Y", "grabber"),
    (pygame.K_m, "M", "mimic"), (pygame.K_j, "J", "jailer"), (pygame.K_r, "R", "shooter"),
    (pygame.K_g, "G", "guardian"), (pygame.K_b, "B", "bomber"), (pygame.K_k, "K", "supertank"),
    (pygame.K_x, "X", "overseer"),
]

TUTORIAL_HINTS = {
    1: "Click circles before their timer ring runs out.",
    2: "Hits build a combo multiplier. Missing breaks it.",
    3: "Escaped enemies cost a heart. Watch the rings.",
}


class SandboxBar:
    """Clickable palette of every enemy for Sandbox mode."""

    def __init__(self, scene):
        self.scene = scene
        g = scene.g
        self.items = []
        n = len(SANDBOX_KEYS)
        size = 56
        gap = 8
        total = n * size + (n - 1) * gap
        x = (C.WIDTH - total) // 2
        y = C.HEIGHT - size - 20
        for key, label, kind in SANDBOX_KEYS:
            rect = pygame.Rect(x, y, size, size)
            self.items.append((rect, label, kind, snapshot(g, kind, size=size - 8)))
            x += size + gap
        self.rect = pygame.Rect(self.items[0][0].x - 14, y - 34, total + 28, size + 48)
        self.hover = None

    def hit(self, pos):
        for rect, label, kind, img in self.items:
            if rect.collidepoint(pos):
                return kind
        return None

    def draw(self, surf, mouse):
        g = self.scene.g
        g.panel(surf, self.rect, radius=18, fill=(14, 18, 34), border=C.BORDER, fill_alpha=225)
        self.hover = None
        for rect, label, kind, img in self.items:
            hov = rect.collidepoint(mouse)
            if hov:
                self.hover = kind
            g.panel(surf, rect, radius=12, fill=C.SURFACE_2 if hov else C.SURFACE, border=C.ACCENT if hov else C.BORDER)
            surf.blit(img, img.get_rect(center=rect.center))
            g.text(surf, label, "body_bold", 12, C.TEXT_DIM, (rect.x + 5, rect.y + 3))
        tip = catalog.CLASS_BY_KIND[self.hover].name if self.hover else \
            "Spawn: click or press the key  ·  O spinner  ·  P sweeper  ·  U power-up  ·  [ ] level  ·  Space pause  ·  C clear"
        g.text(surf, tip, "body_medium", 15, C.TEXT_DIM, (self.rect.centerx, self.rect.y + 16), anchor="center")


class PlayScene(Scene):
    music = "game"
    cursor = "hidden"

    def __init__(self, app, mode=D.ENDLESS, difficulty=D.MEDIUM, time_limit=90):
        super().__init__(app)
        self.mode = mode
        self.difficulty = difficulty
        self.time_limit = time_limit
        prof = app.profile
        self.profile = prof if (prof is not None and not prof.is_guest) else None
        s = app.settings
        mods = M.NONE
        seed = None
        self.daily = ""
        if mode == D.DAILY:
            self.daily = M.today()
            mods = M.daily_modifier(self.daily)
            seed = M.daily_seed(self.daily)
            self.difficulty = D.MEDIUM
        self.loadout = M.Loadout.from_profile(prof if (prof and not prof.is_guest) else None, s)
        self.world = World(self.difficulty, mode, seed=seed, loadout=self.loadout, mods=mods,
                           time_limit=time_limit, disable_pipes=s.disable_pipes, disable_spinners=s.disable_spinners)
        self.view = WorldView(app.gfx)
        self.hud = Hud(app.gfx)
        self.sandbox = mode == D.SANDBOX
        self.bar = SandboxBar(self) if self.sandbox else None
        self.paused = False
        self.ending = None
        self.finished = False
        self.shown_cards = set()
        self.tutorial = bool(self.profile and not self.profile.record.get("tutorial_done") and s.show_hints
                             and not self.sandbox)
        self.first_escape_hint = s.show_hints
        self.world.start()
        if self.sandbox:
            self.hud.show_banner("SANDBOX", "Spawn anything. Nothing can hurt you here.", C.ACCENT, 2.2)

    # ------------------------------------------------------------------
    def enter(self):
        self.paused = False
        mx, my = self.app.mouse_pos()
        self.world.mouse_warped(mx, my)

    def pause(self):
        if self.ending is not None or self.finished:
            return
        self.paused = True
        self.app.push(PauseScene(self.app, self))

    # ------------------------------------------------------------------
    def handle_event(self, event):
        w = self.world
        app = self.app
        if event.type in (pygame.WINDOWFOCUSLOST,) and not self.sandbox:
            self.pause()
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.ending is not None:
                return True
            if self.bar is not None and self.bar.rect.collidepoint(event.pos) and self.hud.visible:
                kind = self.bar.hit(event.pos)
                if kind:
                    self._sandbox_spawn(kind)
                return True
            w.click()
            return True
        if event.type != pygame.KEYDOWN:
            return False
        key = event.key
        if key == pygame.K_ESCAPE or (key == pygame.K_p and not self.sandbox):
            self.pause()
            return True
        if key == pygame.K_TAB:
            self.hud.visible = not self.hud.visible
            return True
        if (key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS)) and event.mod & pygame.KMOD_CTRL:
            if not self.sandbox:
                w.skip_wave()
                self.hud.toast("Wave skipped - this run won't be ranked", C.WARNING)
            return True
        if self.sandbox:
            return self._sandbox_key(event)
        return False

    def _sandbox_key(self, event):
        w = self.world
        key = event.key
        for k, label, kind in SANDBOX_KEYS:
            if key == k:
                self._sandbox_spawn(kind)
                return True
        if key == pygame.K_SPACE:
            self.paused = not self.paused
            self.hud.toast("Paused" if self.paused else "Resumed", C.TEXT)
        elif key == pygame.K_c:
            for e in w.enemies:
                e.vanish()
            w.projectiles.clear()
            w.mines.clear()
            w.hazards.clear()
            w.pickups.clear()
            w.flocks.clear()
            w.boss = None
            w.jail = None
            if w.grabbed_by:
                w.release_grab()
        elif key == pygame.K_o:
            if not self.app.settings.disable_spinners:
                from ..game.hazards import Spinner
                x, y = w.random_point(margin=90, away_from=(w.rx, w.ry), min_dist=320, avoid_enemies=False)
                w.hazards.append(Spinner(w, x, y))
        elif key == pygame.K_p:
            if not self.app.settings.disable_pipes:
                w.spawn_sweeper()
        elif key == pygame.K_u:
            kind = random.choice([HEART, FREEZE, NOVA, FRENZY, KEY])
            x, y = w.random_point(margin=120, away_from=(w.rx, w.ry), min_dist=150)
            w.pickups.append(Pickup(w, kind, x, y))
        elif key == pygame.K_LEFTBRACKET:
            w.wave = max(1, w.wave - 1)
        elif key == pygame.K_RIGHTBRACKET:
            w.wave = min(60, w.wave + 1)
        else:
            return False
        return True

    def _sandbox_spawn(self, kind):
        w = self.world
        if kind == "overseer":
            if w.boss is not None and w.boss.active:
                self.hud.toast("Only one Overseer at a time", C.WARNING)
                return
            created = w.spawn_kind(kind, C.WIDTH / 2, 230)
            w.boss = created[0]
        else:
            w.spawn_kind(kind)
        self.app.audio.play("pickup", 0.5)

    # ------------------------------------------------------------------
    def update(self, dt):
        super().update(dt)
        self._dt = dt
        app = self.app
        w = self.world
        if w.warp_to is not None:
            x, y = w.warp_to
            w.warp_to = None
            app.warp_mouse(x, y)
            w.mouse_warped(x, y)
        mx, my = app.mouse_pos()
        w.set_mouse(mx, my)
        if self.paused and self.sandbox:
            self.hud.update(dt, w)
            return
        if self.ending is not None:
            self.ending -= dt
            w.update(dt * 0.3)
            self._process_events()
            self.hud.update(dt, w)
            if self.ending <= 0 and not self.finished:
                self.finish_run()
            return
        w.update(dt)
        self._process_events()
        self.hud.update(dt, w)
        if w.over and self.ending is None:
            self.ending = 1.6
            if w.over_reason == "time":
                self.hud.show_banner("TIME'S UP", f"{format_int(w.score)} points", C.GOLD, 1.6)
            else:
                self.hud.show_banner("GAME OVER", f"Wave {w.wave}", C.DANGER, 1.6)

    def _add_keys(self, n):
        if n <= 0:
            return
        if self.profile is not None and not self.sandbox:
            self.profile.add_keys(n)
            self.profile.save()
        self.hud.on_key()

    def _process_events(self):
        a = self.app.audio
        hud = self.hud
        w = self.world
        for name, data in w.drain_events():
            x = data.get("x")
            if name == "hit":
                a.play("heavy" if data.get("heavy") else "hit", 0.8, x)
            elif name == "kill":
                a.pop(data.get("tier", 0), x)
                if data.get("boss"):
                    a.play("explosion")
            elif name == "part":
                a.pop(min(11, w.combo // 6), x, 0.6)
            elif name == "miss":
                a.play("miss", 0.8, x)
            elif name == "blocked":
                a.play("blocked", 0.7, x)
            elif name == "escape":
                a.play("escape", 0.9, x)
                if self.first_escape_hint and w.escapes == 1:
                    hud.toast("An enemy escaped - that costs a heart", C.DANGER, "heart")
            elif name == "damage":
                a.play("damage")
                hud.on_damage()
            elif name == "heart_gain":
                a.play("heart")
            elif name == "key":
                a.play("key", 1.0, x)
                self._add_keys(1)
            elif name == "keys_awarded":
                a.play("purchase")
                self._add_keys(data["amount"])
                hud.toast(f"+{data['amount']} keys  ·  {data['reason']}", C.GOLD, "key")
            elif name == "powerup":
                kind = data["kind"]
                a.play({FREEZE: "freeze", NOVA: "nova", FRENZY: "frenzy"}.get(kind, "powerup"))
                nm, col, icon, desc = PICKUP_INFO[kind]
                hud.toast(f"{nm}!  {desc}", col, icon, 2.2)
            elif name == "pickup_spawn":
                a.play("pickup", 0.6)
            elif name == "wave_start":
                self._on_wave_start(data)
            elif name == "wave_clear":
                a.play("wave_clear")
                sub = f"+{format_int(data['bonus'])} bonus"
                if data["flawless"]:
                    sub = "Flawless!  " + sub
                hud.show_banner(f"WAVE {data['wave']} CLEAR", sub, C.SUCCESS, 1.8)
                if data.get("keys"):
                    self._add_keys(data["keys"])
                    hud.toast(f"+{data['keys']} key  ·  wave {data['wave']} milestone", C.GOLD, "key")
            elif name == "boss_spawn":
                a.play("boss")
                hud.show_banner("THE OVERSEER", "Hit its eye while it's open", (255, 110, 150), 2.4)
            elif name == "boss_phase":
                a.play("new_enemy")
            elif name == "boss_down":
                hud.show_banner("OVERSEER DEFEATED", "+3 keys", C.GOLD, 2.4)
            elif name == "rush":
                a.play("new_enemy")
                hud.toast("Rush incoming!", C.WARNING, "bolt", 1.8)
            elif name == "spawn":
                self._maybe_card(data["kind"])
            elif name == "pipe_warning":
                a.play("charge", 0.5)
                if self.app.settings.pipe_warning and not self.app.settings.reduced_flashing:
                    w.fx.flash((100, 120, 255), 50)
            elif name == "combo_tier":
                a.play("combo_up")
                hud.on_combo_tier()
            elif name == "combo_saved":
                a.play("blocked")
            elif name == "grabbed":
                a.play("grab")
            elif name == "struggle":
                a.play("hit", 0.35)
            elif name == "freed":
                a.play("ui_select")
            elif name == "jailed":
                a.play("cage")
            elif name == "blinded":
                a.play("ui_error")
            elif name in ("teleport", "shoot", "cage", "charge", "dash", "mine", "defuse", "beep", "explosion"):
                a.play(name, 0.8 if name != "explosion" else 1.0, x)
            elif name == "destruct_armed":
                a.play("beep")
            elif name == "time_tick":
                a.play("beep", 0.6)
            elif name == "game_over":
                a.play("game_over")
            elif name == "skipped":
                pass

    def _on_wave_start(self, data):
        a = self.app.audio
        hud = self.hud
        n = data["wave"]
        new = data.get("new") or []
        if data.get("boss"):
            hud.show_banner(f"WAVE {n}", "Boss wave", (255, 110, 150), 1.5)
        elif data.get("elite"):
            hud.show_banner(f"WAVE {n}", "Elite wave - tougher enemies", C.GOLD, 1.5)
        else:
            sub = ""
            if new:
                names = ", ".join(catalog.CLASS_BY_KIND[k].name for k in new)
                sub = f"New: {names}"
            hud.show_banner(f"WAVE {n}", sub, C.TEXT, 1.5)
        a.play("new_enemy" if new else "wave_start")
        if self.tutorial and n in TUTORIAL_HINTS:
            hud.toast(TUTORIAL_HINTS[n], C.ACCENT, "assist", 4.5)

    def _maybe_card(self, kind):
        if kind in self.shown_cards or self.sandbox:
            return
        self.shown_cards.add(kind)
        prof = self.profile
        is_new = prof is not None and prof.mark_seen(kind)
        if is_new or (prof is None and kind != "normal" and self.world.wave == self.world.director.unlocks.get(kind, -1)):
            cls = catalog.CLASS_BY_KIND[kind]
            self.hud.show_card(EnemyPreview(self.g, kind), cls.name, cls.description, new=True)
            if is_new and kind not in ("normal",):
                self.app.audio.play("new_enemy", 0.6)

    # ------------------------------------------------------------------
    def finish_run(self, via_menu=False):
        """Record the run and show results."""
        if self.finished:
            return
        self.finished = True
        w = self.world
        summary = w.summary()
        rank = None
        best = False
        earned = []
        prof = self.profile
        if prof is not None and not self.sandbox:
            if w.ranked and w.score > 0:
                entry = ScoreEntry(name=prof.name, score=w.score, wave=w.wave, difficulty=w.diff.key, mode=self.mode,
                                   time_limit=int(self.time_limit) if self.mode == D.TIMED else 0,
                                   accuracy=w.accuracy, max_combo=w.max_combo, kills=w.kills, assists=list(w.assists),
                                   daily=self.daily)
                rank, best = self.app.leaderboard.submit(entry)
            if self.tutorial:
                prof.record["tutorial_done"] = True
            earned = prof.record_run(summary)
            if earned:
                self.app.audio.play("highscore")
        if self.sandbox:
            self.app.pop(fade=True)
            return
        from .results import ResultsScene
        snapshot_surface = self.render_snapshot()
        self.app.replace(ResultsScene(self.app, summary, rank=rank, personal_best=best, achievements=earned,
                                      snapshot=snapshot_surface, replay=(self.mode, self.difficulty, self.time_limit),
                                      guest=prof is None))

    # ------------------------------------------------------------------
    def draw(self, surf):
        w = self.world
        t = self.time
        show_reticle = not (self.bar is not None and self.hud.visible and self.bar.rect.collidepoint((w.rx, w.ry)))
        self.view.draw(surf, w, self.app.settings, t, self._frame_dt(), self.loadout.reticle, show_reticle=show_reticle)
        keys = self.profile.keys if self.profile is not None else None
        self.hud.draw(surf, w, keys, t)
        if self.bar is not None and self.hud.visible:
            self.bar.draw(surf, (w.mx, w.my))
            if not show_reticle:
                self.g.icon(surf, "reticle_dot", (w.mx, w.my), 26, C.ACCENT)
        if self.paused and self.sandbox:
            self.g.text(surf, "PAUSED", "display_bold", 40, C.TEXT, (C.WIDTH // 2, 120), anchor="center")

    def render_snapshot(self):
        """The arena as it looks right now, without overlays (for the results backdrop)."""
        surf = pygame.Surface((C.WIDTH, C.HEIGHT))
        self.view.draw(surf, self.world, self.app.settings, self.time, 0.0, self.loadout.reticle, show_reticle=False)
        return surf

    def _frame_dt(self):
        return getattr(self, "_dt", 1 / 60)


class PauseScene(Scene):
    transparent = True
    music = None

    def __init__(self, app, play):
        super().__init__(app)
        self.play = play
        self.veil = pygame.Surface((C.WIDTH, C.HEIGHT))
        self.veil.fill((6, 8, 18))
        self.veil.set_alpha(170)

    def layout(self):
        cx = C.WIDTH // 2
        x = cx - 190
        y = 330
        self.widgets = [
            Button((x, y, 380, 58), "Resume", self.resume, style="primary", icon="play"),
            Button((x, y + 70, 380, 58), "Settings", self.settings, icon="gear"),
        ]
        if not self.play.sandbox:
            self.widgets.append(Button((x, y + 140, 380, 58), "Restart", self.restart, icon="restart"))
            self.widgets.append(Button((x, y + 210, 380, 58), "End run", self.end_run, style="danger", icon="exit"))
        else:
            self.widgets.append(Button((x, y + 140, 380, 58), "Leave sandbox", self.end_run, style="danger", icon="exit"))
        self.set_focus(self.widgets[0])

    def resume(self):
        self.app.pop()

    def back(self):
        self.resume()

    def settings(self):
        from .settings_scene import SettingsScene
        self.app.push(SettingsScene(self.app, in_game=True))

    def restart(self):
        p = self.play
        app = self.app

        def action():
            app.stack.pop().exit()      # this pause overlay
            app.stack.pop().exit()      # the old run
            app.stack.append(PlayScene(app, p.mode, p.difficulty, p.time_limit))
            app._activate(app.stack[-1])
        app.transition(action)

    def end_run(self):
        self.app.pop()
        self.play.finish_run(via_menu=True)

    def draw(self, surf):
        g = self.g
        surf.blit(self.veil, (0, 0))
        cx = C.WIDTH // 2
        panel = pygame.Rect(cx - 250, 170, 500, 470 if not self.play.sandbox else 400)
        g.panel(surf, panel, radius=24, fill=(16, 20, 38), border=C.BORDER, fill_alpha=245, shadow=True)
        g.text(surf, "Paused", "display_bold", 44, C.TEXT, (cx, 214), anchor="midtop")
        w = self.play.world
        if not self.play.sandbox:
            info = f"Wave {w.wave}   ·   {format_int(w.score)} pts   ·   {100 * w.accuracy:.0f}% accuracy"
            g.text(surf, info, "body_medium", 17, C.TEXT_DIM, (cx, 274), anchor="midtop")
        self.draw_widgets(surf)
        draw_key_hints(surf, g, [("Esc", "Resume"), ("Tab", "Hide HUD in game"), ("F11", "Fullscreen")])
