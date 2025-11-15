import random
import math
import pygame

from game_config import RED, WHITE, GREEN
import game_config  # Access global GAME_INSTANCE for difficulty
from circle import Difficulty

class Obstacle:
    """Spinning wind-turbine style obstacle that damages the player cursor on contact."""

    def __init__(self, x: float, y: float, scale: float, screen_w: int, screen_h: int):
        self.x = x
        self.y = y
        self.screen_w = screen_w
        self.screen_h = screen_h

        # Movement with random speed variation (0.8x to 1.5x base speed)
        angle = random.uniform(0, 2 * math.pi)
        speed_base = 1.5 * random.uniform(0.8, 1.5)

        # Difficulty-based speed multiplier
        difficulty_speed_mult = {
            Difficulty.EASY: 1.0,
            Difficulty.MEDIUM: 1.15,
            Difficulty.HARD: 1.3,
            Difficulty.NIGHTMARE: 1.5,
        }
        try:
            current_difficulty = game_config.GAME_INSTANCE.difficulty
            speed_base *= difficulty_speed_mult.get(current_difficulty, 1.0)
        except AttributeError:
            # GAME_INSTANCE may not be initialised (e.g., during unit tests)
            pass

        self.vx = math.cos(angle) * speed_base * scale
        self.vy = math.sin(angle) * speed_base * scale

        # Visuals with size variation (80% to 140%)
        size_variation = random.uniform(0.8, 1.4)  # 80% to 140% size
        self.scale = scale * size_variation
        self.blade_len = 40 * self.scale
        self.blade_width = max(3, int(6 * self.scale))
        self.rotation = random.uniform(0, 2 * math.pi)
        self.spin_speed = 0.15  # radians per frame

        # Bounding radius for simple collision check
        self.radius = self.blade_len

    # ---------------------------------------------------------------------
    # Update & Draw
    # ---------------------------------------------------------------------
    # No more expiration - obstacles last until the round ends

    def update(self):
        """Move and rotate the obstacle. Bounce off screen edges."""
        self.x += self.vx
        self.y += self.vy
        self.rotation += self.spin_speed

        # Bounce
        if self.x - self.radius < 0 or self.x + self.radius > self.screen_w:
            self.vx *= -1
        if self.y - self.radius < 0 or self.y + self.radius > self.screen_h:
            self.vy *= -1

    def draw(self, surface: pygame.Surface):
        """Render 3 red blades with white outline."""
        # Pre-compute blade end points
        for i in range(3):  # 3-bladed turbine
            angle = self.rotation + i * (2 * math.pi / 3)
            ex = self.x + math.cos(angle) * self.blade_len
            ey = self.y + math.sin(angle) * self.blade_len
            
            # Draw white outline
            pygame.draw.line(
                surface, 
                WHITE, 
                (self.x, self.y), 
                (ex, ey), 
                self.blade_width + 2
            )
            # Draw red blade
            pygame.draw.line(
                surface, 
                RED, 
                (self.x, self.y), 
                (ex, ey), 
                self.blade_width
            )
        
        # Draw center circle
        pygame.draw.circle(
            surface, 
            RED, 
            (int(self.x), int(self.y)), 
            int(self.blade_width * 1.1)
        )
