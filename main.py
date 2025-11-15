#!/usr/bin/env python3
"""
Circle Clicker Game - Main Entry Point

A dynamic circle-clicking game with multiple enemy types, difficulty levels,
and special effects. Split into organized modules for better maintainability.

Author: Split from original monolithic design
"""

import pygame
import random
import time
import os
import sys
from game_state import Game, GameState, GameMode
from game_config import *
from circle import CircleType
from ui_renderer import *
from audio_manager import AudioManager

def start_login_flow(game, target=None):
    """Prepare login screen with sensible defaults and open it."""
    game.login_target = target
    game.login_password = ''
    if getattr(game, 'current_username', None):
        game.login_username = game.current_username
        game.login_input_field = 'password'
    else:
        game.login_username = ''
        game.login_input_field = 'username'
    game.login_error = ''
    game.state = GameState.LOGIN


def handle_game_over_input(game, event, audio_manager):
    """Handle input during game over screen"""
    if event.type == pygame.KEYDOWN:
        if game.name_input_active:
            if event.key == pygame.K_RETURN:
                # Submit score for logged-in users without extra input
                name_to_use = None
                if getattr(game, 'current_username', None):
                    name_to_use = game.current_username.strip()
                elif game.player_name.strip():
                    name_to_use = game.player_name.strip()

                if name_to_use:
                    game.add_high_score(name_to_use, game.score, game.round_num - 1)
                    game.player_name = ""
                    game.name_input_active = False
                    game.state = GameState.MAIN_MENU
                    audio_manager.play_menu_music()
            elif event.key == pygame.K_BACKSPACE:
                game.player_name = game.player_name[:-1]
            elif event.key == pygame.K_ESCAPE:
                game.name_input_active = False
            else:
                if len(game.player_name) < 20 and event.unicode.isprintable():
                    game.player_name += event.unicode
        else:
            if event.key in (pygame.K_m, pygame.K_ESCAPE):
                if getattr(game, 'current_username', None):
                    game.add_high_score(game.current_username, game.score, game.round_num - 1)
                game.state = GameState.MAIN_MENU
                audio_manager.play_menu_music()

    elif event.type == pygame.MOUSEBUTTONDOWN and getattr(event, 'button', 1) == 1:
        if getattr(game, 'current_username', None):
            return
        input_box = game.name_input_rect
        if input_box is None:
            # Fallback to previous approximation if the rect hasn't been drawn yet
            box_width = int(350 * game.scale_factor)
            box_height = int(45 * game.scale_factor)
            input_y = int(320 * game.scale_factor)
            input_box = pygame.Rect(
                game.screen_width // 2 - box_width // 2,
                input_y + int(40 * game.scale_factor),
                box_width,
                box_height,
            )

        game.name_input_active = input_box.collidepoint(event.pos)

def main():
    """Main game loop"""
    # Initialize pygame and create game instance
    pygame.init()
    
    game = Game()
    audio_manager = AudioManager(game)
    running = True
    show_high_scores = False
    
    # Start with menu music
    audio_manager.play_menu_music()

    while running:
        # Get all events
        events = pygame.event.get()
        
        # Update audio manager with events
        audio_manager.update(events)
        
        for event in events:
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:
                # Close tutorial popup on any keypress
                if game.show_click_radius_tutorial:
                    game.show_click_radius_tutorial = False
                    continue  # Don't process other key events when closing tutorial
                
                # Global F11 toggle for fullscreen
                if event.key == pygame.K_F11:
                    game.toggle_fullscreen()

                # Global Ctrl+Plus to increase level by 1 (works on any difficulty)
                elif (event.key == pygame.K_PLUS or event.key == pygame.K_EQUALS) and (event.mod & pygame.KMOD_CTRL):
                    if game.state == GameState.PLAYING or game.state == GameState.SANDBOX:
                        game.next_round()
                
                # Global Ctrl+Q to toggle quick pipe spawning mode
                elif event.key == pygame.K_q and (event.mod & pygame.KMOD_CTRL):
                    if game.state == GameState.PLAYING or game.state == GameState.SANDBOX:
                        game.force_quick_pipes = not game.force_quick_pipes
                        # Show a brief message about the toggle
                        status = "ON" if game.force_quick_pipes else "OFF"
                        print(f"Quick Pipe Mode: {status}")

                elif game.state == GameState.MAIN_MENU:
                    if show_high_scores:
                        if event.key == pygame.K_ESCAPE:
                            show_high_scores = False
                    elif game.show_accessibility_menu:
                        # Handle accessibility menu input only; do not update main menu selection
                        option_count = max(1, len(getattr(game, 'accessibility_option_rects', [])))
                        if event.key == pygame.K_ESCAPE:
                            game.show_accessibility_menu = False
                        elif event.key in (pygame.K_UP, pygame.K_w):
                            game.accessibility_menu_index = (game.accessibility_menu_index - 1) % option_count
                        elif event.key in (pygame.K_DOWN, pygame.K_s):
                            game.accessibility_menu_index = (game.accessibility_menu_index + 1) % option_count
                        elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                            # Toggle selected option
                            if game.accessibility_menu_index < option_count:
                                _, key = game.accessibility_option_rects[game.accessibility_menu_index]
                                old_value = game.accessibility[key]
                                game.accessibility[key] = not game.accessibility[key]
                                game.save_accessibility_settings()
                                
                                try:
                                    play_sound(BEEP_SOUND)
                                except Exception:
                                    pass
                                
                                # Show tutorial popup if click radius helper was just enabled
                                if key == 'click_radius_helper' and not old_value and game.accessibility[key]:
                                    game.show_click_radius_tutorial = True
                                    game.click_radius_tutorial_start_time = time.time()
                                
                                # Handle music setting toggle
                                elif key == 'music_enabled':
                                    if game.accessibility[key]:  # Music was just enabled
                                        # Start appropriate music based on current state
                                        if game.state == GameState.MAIN_MENU:
                                            audio_manager.play_menu_music()
                                        elif game.state in [GameState.PLAYING, GameState.SANDBOX]:
                                            audio_manager.play_game_music()
                                    else:  # Music was just disabled
                                        # Stop any currently playing music
                                        if pygame.mixer.music.get_busy():
                                            pygame.mixer.music.stop()
                    else:
                        # Main menu selection/navigation keys
                        if event.key in (pygame.K_UP, pygame.K_w):
                            from ui_renderer import get_main_menu_buttons
                            total = len(get_main_menu_buttons(game))  # number of buttons
                            game.menu_selected_index = (getattr(game, 'menu_selected_index', 0) - 1) % total
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                        elif event.key in (pygame.K_DOWN, pygame.K_s):
                            from ui_renderer import get_main_menu_buttons
                            total = len(get_main_menu_buttons(game))
                            game.menu_selected_index = (getattr(game, 'menu_selected_index', 0) + 1) % total
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                        elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                            idx = getattr(game, 'menu_selected_index', 0)
                            from ui_renderer import get_main_menu_buttons
                            buttons = get_main_menu_buttons(game)
                            action = buttons[idx][2] if 0 <= idx < len(buttons) else None
                            if action == 'play':
                                game.state = GameState.DIFFICULTY_SELECT
                            elif action == 'sandbox':
                                game.start_sandbox_mode()
                                audio_manager.play_game_music()
                            elif action == 'store':
                                game.state = GameState.STORE
                            elif action == 'scores':
                                show_high_scores = True
                            elif action == 'user_settings':
                                game.state = GameState.USER_SETTINGS
                            elif action == 'accessibility':
                                game.state = GameState.ACCESSIBILITY_LOGIN
                            elif action == 'logout':
                                # Log out and return to login screen
                                game.current_username = None
                                game.state = GameState.LOGIN
                                game.login_username = ''
                                game.login_password = ''
                                game.login_error = ''
                                game.login_input_field = 'username'
                            elif action == 'quit':
                                running = False
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                        elif event.key == pygame.K_SPACE:
                            # Quick Play hotkey
                            game.state = GameState.DIFFICULTY_SELECT
                        elif event.key == pygame.K_s:
                            game.start_sandbox_mode()
                            audio_manager.play_game_music()
                        elif event.key == pygame.K_h:
                            show_high_scores = True
                        elif event.key == pygame.K_a:
                            game.state = GameState.ACCESSIBILITY_LOGIN
                        elif event.key == pygame.K_q:
                            running = False

                elif game.state == GameState.LOGIN:
                    # Handle login typing
                    if event.key == pygame.K_ESCAPE:
                        # Exit game if trying to escape login at startup
                        running = False
                    elif event.key == pygame.K_TAB:
                        game.login_input_field = 'password' if getattr(game, 'login_input_field', 'username') == 'username' else 'username'
                    elif event.key == pygame.K_RETURN:
                        # Attempt verify or create
                        if game.verify_or_create_user(game.login_username.strip(), game.login_password):
                            # Always go to main menu after successful login
                            game.state = GameState.MAIN_MENU
                            # Clear transient inputs
                            game.login_username = ''
                            game.login_password = ''
                            game.login_error = ''
                        else:
                            # Keep state; error shown in UI
                            pass
                    elif event.key == pygame.K_BACKSPACE:
                        if getattr(game, 'login_input_field', 'username') == 'username':
                            game.login_username = game.login_username[:-1]
                        else:
                            game.login_password = game.login_password[:-1]
                    else:
                        # Append printable characters
                        if event.unicode and event.unicode.isprintable():
                            if getattr(game, 'login_input_field', 'username') == 'username':
                                if len(game.login_username) < 32:
                                    game.login_username += event.unicode
                            else:
                                if len(game.login_password) < 64:
                                    game.login_password += event.unicode

                elif game.state == GameState.ACCESSIBILITY_LOGIN:
                    # Handle accessibility login typing
                    if event.key == pygame.K_ESCAPE:
                        game.state = GameState.MAIN_MENU
                        game.accessibility_login_password = ''
                        game.accessibility_login_error = ''
                    elif event.key == pygame.K_RETURN:
                        # Check password
                        if game.accessibility_login_password == "1379":
                            game.show_accessibility_menu = True
                            game.state = GameState.MAIN_MENU
                            game.accessibility_login_password = ''
                            game.accessibility_login_error = ''
                        else:
                            game.accessibility_login_error = "Incorrect password"
                    elif event.key == pygame.K_BACKSPACE:
                        game.accessibility_login_password = game.accessibility_login_password[:-1]
                    else:
                        # Append printable characters
                        if event.unicode and event.unicode.isprintable():
                            if len(game.accessibility_login_password) < 64:
                                game.accessibility_login_password += event.unicode

                elif game.state == GameState.STORE:
                    if event.key == pygame.K_ESCAPE:
                        game.state = GameState.MAIN_MENU

                elif game.state == GameState.USER_SETTINGS:
                    # Handle user settings menu input
                    option_count = max(1, len(getattr(game, 'user_settings_option_rects', [])))
                    if event.key == pygame.K_ESCAPE:
                        game.state = GameState.MAIN_MENU
                    elif event.key in (pygame.K_UP, pygame.K_w):
                        game.user_settings_menu_index = (game.user_settings_menu_index - 1) % option_count
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        game.user_settings_menu_index = (game.user_settings_menu_index + 1) % option_count
                    elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                        # Toggle selected option
                        if game.user_settings_menu_index < option_count:
                            _, key = game.user_settings_option_rects[game.user_settings_menu_index]
                            game.user_settings[key] = not game.user_settings[key]
                            
                            # Sync with accessibility settings for click radius helper
                            if key == 'click_radius_helper_enabled':
                                game.accessibility['click_radius_helper'] = game.user_settings[key]
                                if game.user_settings[key]:
                                    game.show_click_radius_tutorial = True
                                    game.click_radius_tutorial_start_time = time.time()
                            
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass

                elif game.state == GameState.DIFFICULTY_SELECT:
                    if event.key == pygame.K_UP:
                        difficulties = list(game.difficulty.__class__)
                        current_index = difficulties.index(game.difficulty)
                        game.difficulty = difficulties[(current_index - 1) % len(difficulties)]
                    elif event.key == pygame.K_DOWN:
                        difficulties = list(game.difficulty.__class__)
                        current_index = difficulties.index(game.difficulty)
                        game.difficulty = difficulties[(current_index + 1) % len(difficulties)]
                    elif event.key == pygame.K_m:
                        game.state = GameState.MAIN_MENU
                        audio_manager.play_menu_music()
                    elif event.key == pygame.K_ESCAPE:
                        game.state = GameState.MAIN_MENU
                        audio_manager.play_menu_music()

                elif game.state == GameState.TIME_SELECT:
                    if event.key == pygame.K_UP:
                        modes = list(GameMode)
                        current_index = modes.index(game.game_mode)
                        game.game_mode = modes[(current_index - 1) % len(modes)]
                    elif event.key == pygame.K_DOWN:
                        modes = list(GameMode)
                        current_index = modes.index(game.game_mode)
                        game.game_mode = modes[(current_index + 1) % len(modes)]
                    elif event.key == pygame.K_LEFT and game.game_mode == GameMode.TIMED:
                        game.time_limit = max(30, game.time_limit - 30)
                    elif event.key == pygame.K_RIGHT and game.game_mode == GameMode.TIMED:
                        game.time_limit = min(300, game.time_limit + 30)
                    elif event.key == pygame.K_RETURN:
                        game.start_new_game()
                        audio_manager.play_game_music()
                    elif event.key == pygame.K_ESCAPE:
                        game.state = GameState.DIFFICULTY_SELECT

                elif game.state == GameState.PLAYING:
                    if event.key == pygame.K_ESCAPE:
                        game.state = GameState.GAME_OVER
                        if getattr(game, 'current_username', None):
                            # Immediately record score for logged-in player
                            game.add_high_score(game.current_username.strip(), game.score, game.round_num - 1)
                            game.player_name = ""
                            game.state = GameState.MAIN_MENU
                            audio_manager.play_menu_music()
                        else:
                            game.name_input_active = True
                        play_sound(GAME_OVER_SOUND)
                    elif event.key == pygame.K_TAB:
                        game.show_ui = not game.show_ui
                    elif event.key == pygame.K_v:
                        game.show_volume_help = not game.show_volume_help
                    # Volume controls
                    elif event.key == pygame.K_UP:
                        game.master_volume = min(2.0, game.master_volume + 0.1)
                        game.update_tank_volumes()
                    elif event.key == pygame.K_DOWN:
                        game.master_volume = max(0.0, game.master_volume - 0.1)
                        game.update_tank_volumes()
                    elif event.key == pygame.K_LEFT:
                        game.tank_volume = max(0.0, game.tank_volume - 0.1)
                        game.update_tank_volumes()
                    elif event.key == pygame.K_RIGHT:
                        game.tank_volume = min(3.0, game.tank_volume + 0.1)
                        game.update_tank_volumes()
                    # Click radius controls (only when accessibility feature is enabled)
                    elif event.key == pygame.K_EQUALS:  # + key (= key, shift for +)
                        if game.accessibility.get('click_radius_helper', False):
                            game.click_radius = min(game.max_click_radius, game.click_radius + 5)
                            game.save_accessibility_settings()
                            print(f"Click radius increased to {game.click_radius}px")
                    elif event.key == pygame.K_MINUS:  # - key
                        if game.accessibility.get('click_radius_helper', False):
                            game.click_radius = max(game.min_click_radius, game.click_radius - 5)
                            game.save_accessibility_settings()
                            print(f"Click radius decreased to {game.click_radius}px")

                elif game.state == GameState.SANDBOX:
                    if event.key == pygame.K_ESCAPE:
                        game.state = GameState.MAIN_MENU
                        audio_manager.play_menu_music()
                    elif event.key == pygame.K_TAB:
                        game.show_ui = not game.show_ui
                    elif event.key == pygame.K_v:
                        game.show_volume_help = not game.show_volume_help
                    # Volume controls
                    elif event.key == pygame.K_UP:
                        game.master_volume = min(2.0, game.master_volume + 0.1)
                        game.update_tank_volumes()
                    elif event.key == pygame.K_DOWN:
                        game.master_volume = max(0.0, game.master_volume - 0.1)
                        game.update_tank_volumes()
                    elif event.key == pygame.K_LEFT:
                        game.tank_volume = max(0.0, game.tank_volume - 0.1)
                        game.update_tank_volumes()
                    elif event.key == pygame.K_RIGHT:
                        game.tank_volume = min(3.0, game.tank_volume + 0.1)
                        game.update_tank_volumes()
                    # Click radius controls (only when accessibility feature is enabled)
                    elif event.key == pygame.K_EQUALS:  # + key (= key, shift for +)
                        if game.accessibility.get('click_radius_helper', False):
                            game.click_radius = min(game.max_click_radius, game.click_radius + 5)
                            game.save_accessibility_settings()
                            print(f"Click radius increased to {game.click_radius}px")
                    elif event.key == pygame.K_MINUS:  # - key
                        if game.accessibility.get('click_radius_helper', False):
                            game.click_radius = max(game.min_click_radius, game.click_radius - 5)
                            game.save_accessibility_settings()
                            print(f"Click radius decreased to {game.click_radius}px")
                    elif event.key == pygame.K_1:
                        game.spawn_sandbox_circle(CircleType.NORMAL)
                    elif event.key == pygame.K_2:
                        game.spawn_sandbox_circle(CircleType.FAST)
                    elif event.key == pygame.K_3:
                        game.spawn_sandbox_circle(CircleType.TELEPORTING)
                    elif event.key == pygame.K_4:
                        game.spawn_sandbox_circle(CircleType.SHRINKING)
                    elif event.key == pygame.K_5:
                        game.spawn_sandbox_circle(CircleType.SMALL)
                    elif event.key == pygame.K_6:
                        game.spawn_sandbox_circle(CircleType.GHOST)
                    elif event.key == pygame.K_7:
                        game.spawn_sandbox_circle(CircleType.TANK)
                    elif event.key == pygame.K_8:
                        game.spawn_sandbox_circle(CircleType.SUPERTANK)
                    elif event.key == pygame.K_9:
                        game.spawn_sandbox_circle(CircleType.HEXAGON)
                    elif event.key == pygame.K_0:
                        game.spawn_sandbox_circle(CircleType.CURSOR_GRABBER)
                    elif event.key == pygame.K_s:
                        game.spawn_sandbox_circle(CircleType.SNAKE)
                    elif event.key == pygame.K_r:
                        game.spawn_sandbox_circle(CircleType.SHOOTER)
                    elif event.key == pygame.K_j:
                        game.spawn_sandbox_circle(CircleType.JAILER)
                    elif event.key == pygame.K_o:
                        # Spawn spinning obstacle (unless disabled)
                        if not game.accessibility.get('disable_spinners', False):
                            game.spawn_sandbox_obstacle()  # Spawn spinning obstacle
                    elif event.key == pygame.K_c:
                        # Clean up all tank hum sounds before clearing
                        for circle in game.circles:
                            circle.cleanup_sounds()
                        game.circles.clear()  # Clear all circles
                        game.obstacles.clear()  # Clear spinning obstacles
                        game.pipe_obstacles.clear()  # Clear pipe obstacles
                    elif event.key == pygame.K_p:
                        # Spawn a new pipe obstacle in sandbox mode with warning flash (unless disabled)
                        if not game.accessibility.get('disable_pipes', False):
                            if game.accessibility.get('pipe_warning_flash', True):
                                # Show warning flash before spawning pipe
                                game.pipe_warning_flash_alpha = 100
                                # Use a timer to spawn the pipe after the flash
                                pygame.time.set_timer(pygame.USEREVENT + 1, 500)  # 500ms delay
                            else:
                                # Spawn immediately if flash is disabled
                                from pipe_obstacle import PipeObstacle

                                pipe_settings = game.difficulty_settings[game.difficulty]["pipe_settings"]
                                pipe = PipeObstacle(game.screen_width, game.screen_height, game.scale_factor)

                                # Randomize gap height (±20%)
                                gap_height_base = pipe_settings["gap_height"] * game.scale_factor
                                pipe.gap_height = random.uniform(0.8 * gap_height_base, 1.2 * gap_height_base)

                                # Randomize width/thickness
                                min_width = 40 * game.scale_factor
                                max_width = 80 * game.scale_factor
                                pipe.width = random.uniform(min_width, max_width)
                                pipe.x = -pipe.width  # Start fully off-screen

                                # Apply speed multipliers and vertical speed variability
                                pipe.speed *= pipe_settings["speed_multiplier"]
                                min_vert_speed, max_vert_speed = pipe_settings["vertical_speed_range"]
                                pipe.vertical_speed = random.uniform(min_vert_speed, max_vert_speed)

                                game.pipe_obstacles.append(pipe)
                                
                                # If quick pipe mode is enabled, trigger automatic next spawn
                                if game.force_quick_pipes:
                                    game.pending_pipe_spawn = True
                                    game.schedule_next_pipe_spawn()
                    elif event.key == pygame.K_SPACE:
                        game.sandbox_paused = not game.sandbox_paused  # Toggle pause

                elif game.state == GameState.GAME_OVER:
                    handle_game_over_input(game, event, audio_manager)

            elif event.type == pygame.USEREVENT + 1:
                # Timer event for delayed pipe spawn in sandbox mode
                pygame.time.set_timer(pygame.USEREVENT + 1, 0)  # Clear the timer
                
                # Check if pipes are disabled before spawning
                if not game.accessibility.get('disable_pipes', False):
                    from pipe_obstacle import PipeObstacle

                    pipe_settings = game.difficulty_settings[game.difficulty]["pipe_settings"]
                    pipe = PipeObstacle(game.screen_width, game.screen_height, game.scale_factor)

                    gap_height_base = pipe_settings["gap_height"] * game.scale_factor
                    pipe.gap_height = random.uniform(0.8 * gap_height_base, 1.2 * gap_height_base)

                    min_width = 40 * game.scale_factor
                    max_width = 80 * game.scale_factor
                    pipe.width = random.uniform(min_width, max_width)
                    pipe.x = -pipe.width

                    pipe.speed *= pipe_settings["speed_multiplier"]
                    min_vert_speed, max_vert_speed = pipe_settings["vertical_speed_range"]
                    pipe.vertical_speed = random.uniform(min_vert_speed, max_vert_speed)

                    game.pipe_obstacles.append(pipe)
                    
                    # If quick pipe mode is enabled, trigger automatic next spawn
                    if game.force_quick_pipes:
                        game.pending_pipe_spawn = True
                        game.schedule_next_pipe_spawn()
                
            elif event.type == pygame.MOUSEBUTTONDOWN:
                left_click = getattr(event, 'button', 1) == 1
                if game.show_accessibility_menu and left_click:
                    # Toggle option if clicked
                    for idx, (rect, key) in enumerate(getattr(game, 'accessibility_option_rects', [])):
                        if rect.collidepoint(event.pos):
                            old_value = game.accessibility[key]
                            game.accessibility[key] = not game.accessibility[key]
                            game.accessibility_menu_index = idx
                            game.save_accessibility_settings()
                            
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                            
                            # Show tutorial popup if click radius helper was just enabled
                            if key == 'click_radius_helper' and not old_value and game.accessibility[key]:
                                game.show_click_radius_tutorial = True
                                game.click_radius_tutorial_start_time = time.time()
                            break
                    # Reset buttons
                    if hasattr(game, 'reset_scores_rect') and game.reset_scores_rect.collidepoint(event.pos):
                        game.reset_high_scores()
                        print("High scores reset.")
                        try:
                            game.reset_feedback = { 'msg': 'High scores reset', 'until': time.time() + 2.0 }
                        except Exception:
                            pass
                    elif hasattr(game, 'reset_all_rect') and game.reset_all_rect.collidepoint(event.pos):
                        game.reset_all_progress()
                        print("All progress reset.")
                        try:
                            game.reset_feedback = { 'msg': 'All progress reset', 'until': time.time() + 2.0 }
                        except Exception:
                            pass
                    # Admin key management buttons
                    if hasattr(game, 'admin_user_rects'):
                        for username, rect, action in game.admin_user_rects:
                            if rect.collidepoint(event.pos):
                                if action == 'add':
                                    if game.admin_modify_user_keys(username, 10):
                                        print(f"Added 10 keys to {username}")
                                        try:
                                            game.reset_feedback = { 'msg': f'Gave 10 keys to {username}', 'until': time.time() + 2.0 }
                                            play_sound(COIN_SOUND)
                                        except Exception:
                                            pass
                                elif action == 'remove':
                                    if game.admin_modify_user_keys(username, -10):
                                        print(f"Removed 10 keys from {username}")
                                        try:
                                            game.reset_feedback = { 'msg': f'Removed 10 keys from {username}', 'until': time.time() + 2.0 }
                                            play_sound(HIT_SOUND)
                                        except Exception:
                                            pass
                                break
                elif (game.state == GameState.PLAYING or game.state == GameState.SANDBOX) and left_click:
                    game.handle_click(event.pos)
                elif game.state == GameState.GAME_OVER and left_click:
                    handle_game_over_input(game, event, audio_manager)
                elif game.state == GameState.STORE and left_click:
                    # Handle store interactions
                    clicked_buy = False
                    if hasattr(game, 'store_buy_rects'):
                        for rect, item_id in game.store_buy_rects:
                            if rect.collidepoint(event.pos):
                                clicked_buy = True
                                if item_id == 'bonus_heart':
                                    if game.purchase_bonus_life():
                                        try:
                                            play_sound(COIN_SOUND)
                                        except Exception:
                                            pass
                                    else:
                                        try:
                                            if not hasattr(game, 'store_shake') or not isinstance(getattr(game, 'store_shake'), dict):
                                                game.store_shake = {}
                                            import time as _t
                                            game.store_shake[item_id] = _t.time() + 0.5
                                        except Exception:
                                            pass
                                elif item_id == 'click_helper':
                                    if game.purchase_click_radius_helper():
                                        try:
                                            play_sound(COIN_SOUND)
                                        except Exception:
                                            pass
                                    else:
                                        try:
                                            if not hasattr(game, 'store_shake') or not isinstance(getattr(game, 'store_shake'), dict):
                                                game.store_shake = {}
                                            import time as _t
                                            game.store_shake[item_id] = _t.time() + 0.5
                                        except Exception:
                                            pass
                                elif item_id == 'double_damage':
                                    if game.purchase_double_damage():
                                        try:
                                            play_sound(COIN_SOUND)
                                        except Exception:
                                            pass
                                    else:
                                        try:
                                            if not hasattr(game, 'store_shake') or not isinstance(getattr(game, 'store_shake'), dict):
                                                game.store_shake = {}
                                            import time as _t
                                            game.store_shake[item_id] = _t.time() + 0.5
                                        except Exception:
                                            pass
                                break
                    if not clicked_buy and hasattr(game, 'store_back_rect') and game.store_back_rect.collidepoint(event.pos):
                        game.state = GameState.MAIN_MENU
                        game.store_message = ""
                elif game.state == GameState.USER_SETTINGS and left_click:
                    # Handle user settings menu interactions
                    if hasattr(game, 'user_settings_option_rects'):
                        for idx, (rect, key) in enumerate(game.user_settings_option_rects):
                            if rect.collidepoint(event.pos):
                                game.user_settings[key] = not game.user_settings[key]
                                game.user_settings_menu_index = idx
                                
                                # Sync with accessibility settings for click radius helper
                                if key == 'click_radius_helper_enabled':
                                    game.accessibility['click_radius_helper'] = game.user_settings[key]
                                    if game.user_settings[key]:
                                        game.show_click_radius_tutorial = True
                                        game.click_radius_tutorial_start_time = time.time()
                                
                                try:
                                    play_sound(BEEP_SOUND)
                                except Exception:
                                    pass
                                break
                    
                    # Back button
                    if hasattr(game, 'user_settings_back_rect') and game.user_settings_back_rect.collidepoint(event.pos):
                        game.state = GameState.MAIN_MENU
                elif (game.state == GameState.MAIN_MENU and not show_high_scores and not game.show_accessibility_menu and left_click):
                    # Handle button clicks on redesigned main menu
                    try:
                        from ui_renderer import get_main_menu_buttons
                        buttons = get_main_menu_buttons(game)
                        for label, rect, action in buttons:
                            if rect.collidepoint(event.pos):
                                if action == 'play':
                                    game.state = GameState.DIFFICULTY_SELECT
                                elif action == 'sandbox':
                                    game.start_sandbox_mode()
                                    audio_manager.play_game_music()
                                elif action == 'store':
                                    game.state = GameState.STORE
                                elif action == 'scores':
                                    show_high_scores = True
                                elif action == 'user_settings':
                                    game.state = GameState.USER_SETTINGS
                                elif action == 'accessibility':
                                    game.state = GameState.ACCESSIBILITY_LOGIN
                                elif action == 'logout':
                                    # Log out and return to login screen
                                    game.current_username = None
                                    game.state = GameState.LOGIN
                                    game.login_username = ''
                                    game.login_password = ''
                                    game.login_error = ''
                                    game.login_input_field = 'username'
                                elif action == 'quit':
                                    running = False
                                # Play a soft click/beep if available
                                try:
                                    play_sound(BEEP_SOUND)
                                except Exception:
                                    pass
                                break
                    except Exception:
                        pass
                elif game.state == GameState.LOGIN and left_click:
                    # Click inside login fields/buttons
                    # Select from previous players
                    for rect, pname in getattr(game, 'login_player_rects', []):
                        if rect.collidepoint(event.pos):
                            game.login_username = pname
                            game.login_password = ''
                            game.login_input_field = 'password'
                            game.login_error = ''
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                            break
                    if hasattr(game, 'login_username_rect') and game.login_username_rect.collidepoint(event.pos):
                        game.login_input_field = 'username'
                    elif hasattr(game, 'login_password_rect') and game.login_password_rect.collidepoint(event.pos):
                        game.login_input_field = 'password'
                    elif hasattr(game, 'login_submit_rect') and game.login_submit_rect.collidepoint(event.pos):
                        if game.verify_or_create_user(game.login_username.strip(), game.login_password):
                            # Always go to main menu after successful login
                            game.state = GameState.MAIN_MENU
                            game.login_username = ''
                            game.login_password = ''
                            game.login_error = ''
                        # else: error displayed
                    elif hasattr(game, 'login_back_rect') and game.login_back_rect.collidepoint(event.pos):
                        # Back button at login = quit game
                        running = False
                elif game.state == GameState.ACCESSIBILITY_LOGIN and left_click:
                    # Handle clicks in accessibility login
                    if hasattr(game, 'accessibility_login_password_rect') and game.accessibility_login_password_rect.collidepoint(event.pos):
                        # Clicked password field - focus it (already focused)
                        pass
                    elif hasattr(game, 'accessibility_login_submit_rect') and game.accessibility_login_submit_rect.collidepoint(event.pos):
                        # Submit button
                        if game.accessibility_login_password == "1379":
                            game.show_accessibility_menu = True
                            game.state = GameState.MAIN_MENU
                            game.accessibility_login_password = ''
                            game.accessibility_login_error = ''
                        else:
                            game.accessibility_login_error = "Incorrect password"
                    elif hasattr(game, 'accessibility_login_back_rect') and game.accessibility_login_back_rect.collidepoint(event.pos):
                        # Back button
                        game.state = GameState.MAIN_MENU
                        game.accessibility_login_password = ''
                        game.accessibility_login_error = ''
                elif game.state == GameState.STORE and left_click:
                    if hasattr(game, 'store_back_rect') and game.store_back_rect.collidepoint(event.pos):
                        game.state = GameState.MAIN_MENU
                elif game.state == GameState.DIFFICULTY_SELECT and left_click:
                    # Mouse click to select difficulty and proceed to mode selection
                    for rect, diff in getattr(game, 'difficulty_option_rects', []):
                        if rect.collidepoint(event.pos):
                            if game.difficulty != diff:
                                game.difficulty = diff
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                            game.state = GameState.TIME_SELECT
                            break
                elif game.state == GameState.TIME_SELECT and left_click:
                    # Mouse click to select mode or adjust time
                    for rect, mode in getattr(game, 'mode_option_rects', []):
                        if rect.collidepoint(event.pos):
                            game.game_mode = mode
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                            # Start immediately like main menu actions
                            game.start_new_game()
                            audio_manager.play_game_music()
                            break
                    # Adjust time by clicking left/right halves of the config panel
                    if game.game_mode == GameMode.TIMED and hasattr(game, 'time_cfg_rect'):
                        cfg = game.time_cfg_rect
                        if cfg.collidepoint(event.pos):
                            if event.pos[0] < cfg.centerx:
                                game.time_limit = max(30, game.time_limit - 30)
                            else:
                                game.time_limit = min(300, game.time_limit + 30)
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                
            elif event.type == pygame.MOUSEMOTION:
                # Hover selection for main menu buttons (syncs keyboard selection)
                if game.state == GameState.MAIN_MENU and not show_high_scores and not game.show_accessibility_menu:
                    try:
                        from ui_renderer import get_main_menu_buttons
                        buttons = get_main_menu_buttons(game)
                        hovered_action = None
                        hovered_index = None
                        for idx, (label, rect, action) in enumerate(buttons):
                            if rect.collidepoint(event.pos):
                                hovered_action = action
                                hovered_index = idx
                                break
                        if not hasattr(game, 'menu_hover_action'):
                            game.menu_hover_action = None
                        if hovered_action != getattr(game, 'menu_hover_action', None):
                            game.menu_hover_action = hovered_action
                            if hovered_index is not None:
                                game.menu_selected_index = hovered_index
                            # Play hover beep
                            try:
                                play_sound(BEEP_SOUND)
                            except Exception:
                                pass
                    except Exception:
                        pass
                elif game.state == GameState.MAIN_MENU and game.show_accessibility_menu:
                    # Hover selection for accessibility menu
                    hovered_index = None
                    for idx, (rect, key) in enumerate(getattr(game, 'accessibility_option_rects', [])):
                        if rect.collidepoint(event.pos):
                            hovered_index = idx
                            if getattr(game, 'accessibility_hover_index', None) != idx:
                                game.accessibility_hover_index = idx
                                game.accessibility_menu_index = idx
                                try:
                                    play_sound(BEEP_SOUND)
                                except Exception:
                                    pass
                            break
                elif game.state == GameState.USER_SETTINGS:
                    # Hover selection for user settings menu
                    hovered_index = None
                    for idx, (rect, key) in enumerate(getattr(game, 'user_settings_option_rects', [])):
                        if rect.collidepoint(event.pos):
                            hovered_index = idx
                            if getattr(game, 'user_settings_hover_index', None) != idx:
                                game.user_settings_hover_index = idx
                                game.user_settings_menu_index = idx
                                try:
                                    play_sound(BEEP_SOUND)
                                except Exception:
                                    pass
                            break
                elif game.state == GameState.DIFFICULTY_SELECT:
                    # Hover selection with beep like main menu
                    hovered_index = None
                    for idx, (rect, diff) in enumerate(getattr(game, 'difficulty_option_rects', [])):
                        if rect.collidepoint(event.pos):
                            hovered_index = idx
                            if getattr(game, 'difficulty_hover_index', None) != idx:
                                game.difficulty_hover_index = idx
                                game.difficulty = diff
                                try:
                                    play_sound(BEEP_SOUND)
                                except Exception:
                                    pass
                            break
                elif game.state == GameState.TIME_SELECT:
                    hovered_index = None
                    for idx, (rect, mode) in enumerate(getattr(game, 'mode_option_rects', [])):
                        if rect.collidepoint(event.pos):
                            hovered_index = idx
                            if getattr(game, 'mode_hover_index', None) != idx:
                                game.mode_hover_index = idx
                                game.game_mode = mode
                                try:
                                    play_sound(BEEP_SOUND)
                                except Exception:
                                    pass
                            break

        # Update game state
        game.update()
        
        # Update tutorial popup timer
        if game.show_click_radius_tutorial:
            if time.time() - game.click_radius_tutorial_start_time >= game.click_radius_tutorial_duration:
                game.show_click_radius_tutorial = False

        # Render appropriate screen
        if game.state == GameState.MAIN_MENU:
            if show_high_scores:
                draw_high_scores(game)
            elif game.show_accessibility_menu:
                draw_accessibility_menu(game)
            else:
                draw_main_menu(game)
        elif game.state == GameState.DIFFICULTY_SELECT:
            draw_difficulty_select(game)
        elif game.state == GameState.TIME_SELECT:
            draw_time_select(game)
        elif game.state == GameState.PLAYING:
            draw_game(game)
        elif game.state == GameState.SANDBOX:
            draw_sandbox(game)
        elif game.state == GameState.LOGIN:
            draw_login(game)
        elif game.state == GameState.ACCESSIBILITY_LOGIN:
            draw_accessibility_login(game)
        elif game.state == GameState.STORE:
            draw_store(game)
        elif game.state == GameState.USER_SETTINGS:
            draw_user_settings(game)
        elif game.state == GameState.GAME_OVER:
            draw_game_over(game)
        
        # Draw tutorial popup on top of everything if active
        if game.show_click_radius_tutorial:
            draw_click_radius_tutorial_popup(game)

        pygame.display.flip()
        game.clock.tick(game.target_fps)

    pygame.quit()

if __name__ == "__main__":
    main()
