"""Draws a World: background, hazards, enemies, effects and the reticle."""

import math

import pygame

from .. import config as C
from ..game.entities import DrawCtx
from ..util import clamp, lerp_color
from .background import Background


class WorldView:
    def __init__(self, gfx):
        self.g = gfx
        self.background = Background()
        self.layer = pygame.Surface((C.WIDTH, C.HEIGHT)).convert() if pygame.display.get_surface() else pygame.Surface((C.WIDTH, C.HEIGHT))
        self.flash_surf = pygame.Surface((C.WIDTH, C.HEIGHT))
        self._vignette = None
        self._static = None

    # ------------------------------------------------------------------
    def vignette(self):
        if self._vignette is None:
            import numpy as np
            w, h = C.WIDTH, C.HEIGHT
            xs = np.linspace(-1, 1, w, dtype=np.float32)[:, None]
            ys = np.linspace(-1, 1, h, dtype=np.float32)[None, :]
            d = np.maximum(np.abs(xs) ** 6, np.abs(ys) ** 6) ** (1 / 6)
            a = np.clip((d - 0.72) / 0.28, 0, 1) ** 1.6 * 255
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            surf.fill((255, 50, 80, 0))
            alpha = pygame.surfarray.pixels_alpha(surf)
            alpha[:, :] = a.astype("uint8")
            del alpha
            self._vignette = surf.convert_alpha() if pygame.display.get_surface() else surf
        return self._vignette

    # ------------------------------------------------------------------
    def draw(self, screen, world, settings, t, dt, reticle_style="cross", show_reticle=True):
        g = self.g
        layer = self.layer
        dynamic = settings.dynamic_background
        self.background.update(dt, dynamic)
        self.background.draw(layer, t, dynamic)
        ctx = DrawCtx(layer, g, t, settings.reduced_flashing, world)

        for h in world.hazards:
            h.draw(ctx)
        for m in world.mines:
            m.draw(ctx)
        for f in world.flocks:
            f.draw(ctx)
        enemies = sorted(world.enemies, key=lambda e: (not e.boss, -e.r))
        for e in enemies:
            e.draw(ctx)
        for p in world.projectiles:
            p.draw(ctx)
        for p in world.pickups:
            p.draw(ctx)
        self._draw_fx(layer, world.fx)

        if world.freeze > 0:
            a = int(40 * clamp(world.freeze / 0.5, 0, 1))
            self.flash_surf.fill((90, 170, 255))
            self.flash_surf.set_alpha(a)
            layer.blit(self.flash_surf, (0, 0))

        shake = world.fx.shake if settings.screen_shake else 0.0
        if shake > 0.3:
            ox = int(math.sin(t * 91.0) * shake)
            oy = int(math.cos(t * 77.0) * shake)
            screen.fill(C.BG_TOP)
            screen.blit(layer, (ox, oy))
        else:
            screen.blit(layer, (0, 0))

        if show_reticle:
            self.draw_reticle(screen, world, t, reticle_style, settings)
        self._draw_overlays(screen, world, settings)

    def _draw_fx(self, surf, fx):
        g = self.g
        for x, y, vx, vy, life, max_life, size, color, _ in fx.particles:
            f = life / max_life
            r = max(0.5, round(size * (0.4 + 0.6 * f) * 2) / 2)
            g.circle(surf, (x, y), r, color, alpha=int(255 * min(1.0, f * 1.6)))
        for x, y, r0, r1, life, max_life, color, width in fx.rings:
            p = 1 - life / max_life
            ease = 1 - (1 - p) ** 3
            r = r0 + (r1 - r0) * ease
            a = int(255 * (1 - p) ** 1.5)
            if r > 150:
                col = lerp_color((0, 0, 0), color, (1 - p))
                pygame.draw.circle(surf, col, (int(x), int(y)), int(r), max(1, int(width * (1 - p) + 1)))
            else:
                g.circle(surf, (x, y), round(r / 3) * 3 + 1, color, width=max(1.0, round(width * (1 - p) * 2) / 2 + 1),
                         alpha=a)
        for x, y, text, color, life, max_life, size, vy in fx.texts:
            f = life / max_life
            a = int(255 * min(1.0, f * 2.2))
            g.text(surf, text, "display_bold", size, color, (x, y), anchor="center", alpha=a)

    def _draw_overlays(self, screen, world, settings):
        fx = world.fx
        if settings.reduced_flashing:
            strength = max(fx.vignette, fx.flash_alpha / 255.0)
            if strength > 0.02:
                v = self.vignette()
                v.set_alpha(int(200 * strength))
                screen.blit(v, (0, 0))
        else:
            if fx.flash_alpha > 1:
                self.flash_surf.fill(fx.flash_color)
                self.flash_surf.set_alpha(int(fx.flash_alpha * 0.55))
                screen.blit(self.flash_surf, (0, 0))
            if fx.vignette > 0.02:
                v = self.vignette()
                v.set_alpha(int(170 * fx.vignette))
                screen.blit(v, (0, 0))

    # ------------------------------------------------------------------
    def hovering_target(self, world):
        pad = world.loadout.assist_radius if world.loadout.aim_assist else 0.0
        world.click_pad = pad
        for p in world.pickups:
            if p.contains(world.rx, world.ry, pad):
                return True
        for e in world.enemies:
            if e.hittable() and e.contains(world.rx, world.ry, pad) and e.can_damage(world.rx, world.ry):
                return True
        return False

    def draw_reticle(self, screen, world, t, style, settings):
        g = self.g
        x, y = world.rx, world.ry
        if world.blind > 0:
            # scrambled reticle while blinded
            for i in range(10):
                a = t * 13 + i * 2.1
                rr = 10 + (i * 7 + int(t * 40)) % 22
                g.circle(screen, (x + math.cos(a) * rr, y + math.sin(a) * rr), 2.2, (255, 190, 100), alpha=200)
            g.text(screen, "BLINDED", "display_bold", 16, (255, 190, 100), (x, y + 34), anchor="center")
            return
        hot = self.hovering_target(world)
        col = C.ACCENT if hot else (245, 248, 255)
        alpha = 255
        if world.invuln > 0 and not world.over:
            alpha = 110 if int(t * 14) % 2 == 0 and not settings.reduced_flashing else 180
        if world.loadout.aim_assist:
            g.circle(screen, (x, y), world.loadout.assist_radius, C.ACCENT, width=1.5, alpha=70)
        size = 34 if hot else 38
        g.glow(screen, (x, y), 30, col, 0.25 if hot else 0.12)
        g.icon(screen, f"reticle_{style}", (x, y), size, col, alpha=alpha)
        if world.grabbed_by is not None:
            jitter = math.sin(t * 50) * 3
            g.arc_ticks(screen, (x + jitter, y), 30, clamp(world.grab_escape, 0, 1), (200, 130, 255), count=24,
                        dot_r=2.4, dim_color=(70, 60, 100))
            g.text(screen, "SHAKE TO ESCAPE", "display_bold", 16, (220, 170, 255), (x, y + 46), anchor="center")
        elif world.jail is not None:
            g.text(screen, "JAILED", "display_bold", 16, (220, 170, 255), (x, y + 34), anchor="center")
