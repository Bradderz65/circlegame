import math
import pygame


class Key:
    def __init__(self, x: float, y: float, scale_factor: float = 1.0):
        self.x = x
        self.y = y
        self.scale_factor = scale_factor
        self.radius = int(12 * scale_factor)
        self.spawn_time = pygame.time.get_ticks()

    def is_clicked(self, pos) -> bool:
        dx = self.x - pos[0]
        dy = self.y - pos[1]
        return (dx * dx + dy * dy) <= (self.radius * self.radius)

    def draw(self, surface):
        t = (pygame.time.get_ticks() - self.spawn_time) / 1000.0
        bob = math.sin(t * 4) * (3 * self.scale_factor)
        cx = int(self.x)
        cy = int(self.y + bob)

        glow_radius = int(self.radius * 1.6)
        glow_surface = pygame.Surface((glow_radius * 2, glow_radius * 2), pygame.SRCALPHA)
        pygame.draw.circle(glow_surface, (255, 255, 120, 70), (glow_radius, glow_radius), glow_radius)
        surface.blit(glow_surface, (cx - glow_radius, cy - glow_radius))

        key_color = (255, 215, 0)
        outline_color = (230, 180, 0)

        ring_r = max(6, int(6 * self.scale_factor))
        pygame.draw.circle(surface, key_color, (cx, cy), ring_r)
        pygame.draw.circle(surface, outline_color, (cx, cy), ring_r, 2)
        hole_r = max(2, int(2 * self.scale_factor))
        pygame.draw.circle(surface, (0, 0, 0), (cx, cy), hole_r)

        shaft_len = int(18 * self.scale_factor)
        shaft_w = max(3, int(3 * self.scale_factor))
        shaft_rect = pygame.Rect(cx + ring_r, cy - shaft_w // 2, shaft_len, shaft_w)
        pygame.draw.rect(surface, key_color, shaft_rect)
        pygame.draw.rect(surface, outline_color, shaft_rect, 1)

        tooth_w = max(3, int(3 * self.scale_factor))
        tooth_h = max(5, int(5 * self.scale_factor))
        t1 = pygame.Rect(cx + ring_r + shaft_len - int(8 * self.scale_factor), cy, tooth_w, tooth_h)
        t2 = pygame.Rect(cx + ring_r + shaft_len - int(14 * self.scale_factor), cy - tooth_h, tooth_w, tooth_h)
        pygame.draw.rect(surface, key_color, t1)
        pygame.draw.rect(surface, key_color, t2)
        pygame.draw.rect(surface, outline_color, t1, 1)
        pygame.draw.rect(surface, outline_color, t2, 1)
