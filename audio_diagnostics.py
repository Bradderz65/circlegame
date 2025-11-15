#!/usr/bin/env python3
"""
Audio Diagnostics Script for Circle Game
Run this script to diagnose audio issues on different Linux distributions.
"""

import pygame
import os
import sys

# Force ALSA driver for testing
os.environ['SDL_AUDIODRIVER'] = 'alsa'

def test_mixer_configs():
    """Test different pygame mixer configurations"""
    print("Testing pygame mixer configurations...")

    configs = [
        {'frequency': 44100, 'size': -16, 'channels': 2, 'buffer': 2048},
        {'frequency': 44100, 'size': -16, 'channels': 2, 'buffer': 1024},
        {'frequency': 44100, 'size': -16, 'channels': 2, 'buffer': 512},
        {'frequency': 48000, 'size': -16, 'channels': 2, 'buffer': 2048},
    ]

    for i, config in enumerate(configs):
        try:
            pygame.mixer.init(**config)
            print(f"✓ Config {i+1} successful: {config}")
            pygame.mixer.quit()
        except Exception as e:
            print(f"✗ Config {i+1} failed: {config} - {e}")

def test_mp3_loading():
    """Test loading MP3 files"""
    print("\nTesting MP3 file loading...")

    # Initialize mixer with default config
    try:
        pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=2048)
    except Exception as e:
        print(f"Failed to initialize mixer: {e}")
        return

    assets_dir = os.path.join(os.path.dirname(__file__), 'assets')
    test_files = [
        'Neon Stillness.mp3',
        'Echoes in the Void.mp3',
        'Neon Currents.mp3'
    ]

    for filename in test_files:
        filepath = os.path.join(assets_dir, filename)
        if os.path.exists(filepath):
            try:
                pygame.mixer.music.load(filepath)
                print(f"✓ Successfully loaded: {filename}")
            except Exception as e:
                print(f"✗ Failed to load: {filename} - {e}")
        else:
            print(f"✗ File not found: {filename}")

    pygame.mixer.quit()

def check_system_info():
    """Print system audio information"""
    print("\nSystem Information:")
    print(f"Python version: {sys.version}")
    print(f"Pygame version: {pygame.version.ver}")

    # Check environment variables
    audio_env_vars = ['SDL_AUDIODRIVER', 'AUDIODEV', 'PULSE_SERVER', 'ALSA_DEFAULT']
    print("\nRelevant environment variables:")
    for var in audio_env_vars:
        value = os.environ.get(var)
        if value:
            print(f"{var}={value}")
        else:
            print(f"{var}=<not set>")

def main():
    print("Circle Game Audio Diagnostics")
    print("=" * 40)

    pygame.init()

    check_system_info()
    test_mixer_configs()
    test_mp3_loading()

    pygame.quit()

    print("\nDiagnostics complete.")
    print("If MP3 loading fails, try installing SDL_mixer MP3 support:")
    print("  Fedora: sudo dnf install SDL2_mixer-devel mpg123-devel")
    print("  Ubuntu/Debian: sudo apt install libsdl2-mixer-dev mpg123")

if __name__ == "__main__":
    main()
