#!/usr/bin/env python3
"""
Quick test to check initial audio setup in the game.
"""

import pygame
import sys
import os

# Add the current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from game_state import Game
from audio_manager import AudioManager
from game_config import *

def quick_audio_test():
    """Test just the initial audio setup"""
    print("Quick audio test starting...")

    # Initialize pygame like the main game does
    pygame.init()

    game = Game()
    audio_manager = AudioManager(game)

    # Try to play menu music
    print("Attempting to play menu music...")
    audio_manager.play_menu_music()

    # Let it run for 2 seconds
    import time
    start_time = time.time()
    while time.time() - start_time < 2:
        # Update audio manager with empty events
        audio_manager.update([])
        time.sleep(0.1)

    print("Test complete, stopping music...")
    audio_manager.stop()
    pygame.quit()

if __name__ == "__main__":
    quick_audio_test()
