#!/usr/bin/env python3
"""
Simple audio test to simulate game startup and check if music plays correctly.
"""

import pygame
import time
import sys
import os

# Add the current directory to path so we can import our modules
sys.path.insert(0, os.path.dirname(__file__))

from audio_manager import AudioManager
from game_config import *

class MockGame:
    """Minimal mock game object for testing"""
    def __init__(self):
        self.accessibility = {'music_enabled': True}
        self.clock = pygame.time.Clock()

def test_game_audio():
    """Test audio playback in a game-like scenario"""
    print("Testing game audio playback...")

    # Initialize pygame
    pygame.init()

    # Create mock game
    game = MockGame()

    # Create audio manager
    audio_manager = AudioManager(game)

    if not audio_manager.mp3_supported:
        print("MP3 support not available, cannot test music playback")
        return

    print("Starting menu music...")
    audio_manager.play_menu_music()

    # Simulate game loop for 10 seconds
    start_time = time.time()
    while time.time() - start_time < 10:
        dt = game.clock.tick(60)

        # Create fake events list (empty for this test)
        events = []

        # Update audio manager
        audio_manager.update(events)

        # Check status every second
        if int(time.time() - start_time) % 1 == 0 and time.time() - start_time > 1:
            busy = pygame.mixer.music.get_busy()
            volume = pygame.mixer.music.get_volume()
            track = audio_manager.current_track
            print(f"Time: {int(time.time() - start_time)}s - Busy: {busy}, Volume: {volume:.3f}, Track: {os.path.basename(track) if track else 'None'}")

        time.sleep(0.1)  # Small delay to not spam output

    print("Stopping music...")
    audio_manager.stop()

    pygame.quit()
    print("Test complete.")

if __name__ == "__main__":
    test_game_audio()
