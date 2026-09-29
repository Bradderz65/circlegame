"""Procedural sound effects (vectorised with numpy) and a crossfading music player.

If the mixer can't start (no audio device, missing libraries) the game keeps
running silently - every method is a no-op when ``enabled`` is False.
"""

import math
import random
import time

import numpy as np
import pygame

from . import config

SR = 44100
MUSIC_END_EVENT = pygame.USEREVENT + 7
POP_STEPS = 12


# ----------------------------------------------------------------------
# Synthesis primitives
# ----------------------------------------------------------------------
def _n(duration):
    return max(1, int(duration * SR))


def _t(n):
    return np.arange(n, dtype=np.float32) / SR


def _sweep(f0, f1, n, curve="exp"):
    x = np.linspace(0.0, 1.0, n, dtype=np.float32)
    if curve == "exp" and f0 > 0 and f1 > 0:
        return f0 * (f1 / f0) ** x
    return f0 + (f1 - f0) * x


def _osc(freq, kind="sine"):
    phase = np.cumsum(freq, dtype=np.float64) * (2 * math.pi / SR)
    if kind == "sine":
        return np.sin(phase).astype(np.float32)
    if kind == "square":
        return np.tanh(np.sin(phase) * 4.0).astype(np.float32) * 0.8
    if kind == "saw":
        return (2.0 * ((phase / (2 * math.pi)) % 1.0) - 1.0).astype(np.float32) * 0.8
    if kind == "triangle":
        return (2.0 * np.abs(2.0 * ((phase / (2 * math.pi)) % 1.0) - 1.0) - 1.0).astype(np.float32)
    raise ValueError(kind)


def _env(n, decay=8.0, attack=0.004):
    t = _t(n)
    env = np.exp(-t * decay)
    a = max(1, int(attack * SR))
    env[:a] *= np.linspace(0.0, 1.0, a, dtype=np.float32)
    # short release so the tail never clicks
    r = min(n, int(0.006 * SR))
    env[-r:] *= np.linspace(1.0, 0.0, r, dtype=np.float32)
    return env.astype(np.float32)


def _noise(n, seed=1, smooth=1):
    rng = np.random.default_rng(seed)
    x = rng.uniform(-1, 1, n).astype(np.float32)
    if smooth > 1:
        kernel = np.ones(smooth, dtype=np.float32) / smooth
        x = np.convolve(x, kernel, mode="same")
        x /= max(1e-6, float(np.max(np.abs(x))))
    return x


def _tone(f0, f1, duration, kind="sine", decay=8.0, vol=1.0, curve="exp"):
    n = _n(duration)
    return _osc(_sweep(f0, f1, n, curve), kind) * _env(n, decay) * vol


def _seq(notes, note_len, kind="sine", decay=10.0, vol=1.0, overlap=1.6):
    """Arpeggio: notes (Hz) spaced ``note_len`` apart, each ringing a little longer."""
    total = _n(note_len * (len(notes) - 1) + note_len * overlap)
    out = np.zeros(total, dtype=np.float32)
    for i, f in enumerate(notes):
        start = _n(note_len * i) if i else 0
        part = _tone(f, f, note_len * overlap, kind, decay, vol)
        end = min(total, start + len(part))
        out[start:end] += part[: end - start]
    return out


def _mix(*parts):
    n = max(len(p) for p in parts)
    out = np.zeros(n, dtype=np.float32)
    for p in parts:
        out[: len(p)] += p
    return out


def _note(semitones_from_a4):
    return 440.0 * 2 ** (semitones_from_a4 / 12.0)


def _to_sound(wave, gain=1.0):
    wave = np.asarray(wave, dtype=np.float32) * gain
    peak = float(np.max(np.abs(wave))) if wave.size else 0.0
    if peak > 0.98:
        wave = wave / peak * 0.98
    pcm = (wave * 32767).astype(np.int16)
    channels = 2
    init = pygame.mixer.get_init()
    if init:
        channels = init[2]
    if channels == 2:
        pcm = np.ascontiguousarray(np.column_stack((pcm, pcm)))
    return pygame.sndarray.make_sound(pcm)


def build_waves():
    """All effects as float arrays. Kept separate from pygame so it can be tested."""
    w = {}
    for step in range(POP_STEPS):
        k = 2 ** (step / 12.0)
        body = _tone(520 * k, 1040 * k, 0.09, "sine", decay=22, vol=0.55)
        click = _tone(2400 * k, 1800 * k, 0.012, "triangle", decay=120, vol=0.25)
        w[f"pop{step}"] = _mix(body, click)
    w["hit"] = _tone(340, 230, 0.06, "triangle", decay=40, vol=0.45)
    w["heavy"] = _mix(_tone(150, 85, 0.12, "saw", decay=24, vol=0.45), _noise(_n(0.05), 3, 6) * _env(_n(0.05), 60) * 0.2)
    w["miss"] = _tone(170, 120, 0.06, "sine", decay=45, vol=0.22)
    w["blocked"] = _mix(_tone(1900, 1900, 0.18, "sine", decay=26, vol=0.3), _tone(2870, 2870, 0.14, "sine", decay=34, vol=0.18))
    w["damage"] = _mix(_tone(240, 70, 0.38, "square", decay=9, vol=0.5),
                       _noise(_n(0.25), 5, 8) * _env(_n(0.25), 14) * 0.45)
    w["escape"] = _tone(640, 180, 0.3, "saw", decay=9, vol=0.38)
    w["heart"] = _seq([_note(3), _note(7), _note(10), _note(15)], 0.06, "sine", decay=10, vol=0.45)
    w["key"] = _mix(_tone(988, 988, 0.07, "square", decay=18, vol=0.28),
                    np.concatenate([np.zeros(_n(0.07), np.float32), _tone(1319, 1319, 0.26, "square", decay=9, vol=0.28)]))
    w["powerup"] = _tone(300, 1300, 0.28, "square", decay=6, vol=0.3)
    shimmer = _osc(_sweep(1800, 2600, _n(0.6)) * (1 + 0.02 * np.sin(_t(_n(0.6)) * 60)), "sine")
    w["freeze"] = _mix(shimmer * _env(_n(0.6), 5) * 0.28, _tone(900, 700, 0.5, "triangle", decay=6, vol=0.2))
    w["nova"] = _mix(_noise(_n(0.55), 7, 30) * _env(_n(0.55), 6) * 0.55, _tone(160, 40, 0.5, "sine", decay=6, vol=0.6))
    w["frenzy"] = _seq([_note(0), _note(4), _note(7), _note(12), _note(16)], 0.045, "square", decay=14, vol=0.22)
    w["wave_start"] = _seq([_note(-2), _note(5)], 0.12, "triangle", decay=6, vol=0.4, overlap=2.5)
    w["wave_clear"] = _seq([_note(0), _note(4), _note(7), _note(12)], 0.08, "triangle", decay=7, vol=0.42, overlap=2.2)
    w["new_enemy"] = _mix(_tone(110, 110, 0.5, "saw", decay=5, vol=0.25), _tone(1661, 1568, 0.35, "sine", decay=7, vol=0.25))
    alarm = np.concatenate([_tone(660, 660, 0.18, "square", decay=4, vol=0.28),
                            _tone(495, 495, 0.18, "square", decay=4, vol=0.28)] * 2)
    w["boss"] = alarm
    w["beep"] = _tone(1250, 1250, 0.08, "sine", decay=10, vol=0.35)
    w["explosion"] = _mix(_noise(_n(0.8), 11, 40) * _env(_n(0.8), 4.5) * 0.8, _tone(120, 28, 0.7, "sine", decay=4, vol=0.8))
    w["teleport"] = _tone(380, 2200, 0.12, "sine", decay=14, vol=0.3)
    w["shoot"] = _tone(950, 280, 0.12, "square", decay=18, vol=0.2)
    w["cage"] = _mix(_tone(180, 520, 0.22, "saw", decay=10, vol=0.28), _tone(90, 90, 0.2, "sine", decay=10, vol=0.3))
    wob = _sweep(300, 140, _n(0.3)) * (1 + 0.25 * np.sin(_t(_n(0.3)) * 70))
    w["grab"] = _osc(wob, "triangle") * _env(_n(0.3), 8) * 0.4
    w["charge"] = _tone(180, 900, 0.7, "saw", decay=1.2, vol=0.18, curve="lin")
    w["dash"] = _noise(_n(0.28), 13, 12) * _env(_n(0.28), 9) * 0.5
    w["mine"] = _tone(760, 760, 0.045, "square", decay=40, vol=0.2)
    w["defuse"] = _tone(900, 1500, 0.08, "sine", decay=25, vol=0.3)
    w["game_over"] = _seq([_note(3), _note(-2), _note(-9)], 0.18, "triangle", decay=4, vol=0.45, overlap=2)
    w["highscore"] = _seq([_note(0), _note(4), _note(7), _note(12), _note(16), _note(19)], 0.07, "square", decay=6, vol=0.2, overlap=3)
    w["ui_move"] = _tone(1500, 1500, 0.025, "sine", decay=90, vol=0.12)
    w["ui_select"] = _mix(_tone(900, 900, 0.035, "sine", decay=60, vol=0.2),
                          np.concatenate([np.zeros(_n(0.035), np.float32), _tone(1350, 1350, 0.06, "sine", decay=40, vol=0.2)]))
    w["ui_back"] = _tone(900, 600, 0.06, "sine", decay=40, vol=0.2)
    w["ui_error"] = _tone(150, 130, 0.16, "square", decay=12, vol=0.22)
    w["purchase"] = _mix(w["key"], np.concatenate([np.zeros(_n(0.12), np.float32), w["heart"]]))
    w["combo_up"] = _tone(700, 1500, 0.1, "sine", decay=18, vol=0.28)
    w["pickup"] = _tone(900, 1300, 0.08, "triangle", decay=25, vol=0.3)
    return w


class Audio:
    MIN_INTERVAL = 0.028  # the same effect never re-triggers faster than this

    def __init__(self, settings):
        self.settings = settings
        self.enabled = False
        self.sounds = {}
        self._last_play = {}
        self._music_mode = None      # 'menu' | 'game' | None
        self._current_track = None
        self._pending = None
        self._pending_timer = 0.0
        self._playlist = []
        self._playlist_index = 0
        self._init_mixer()
        if self.enabled:
            try:
                for name, wave in build_waves().items():
                    self.sounds[name] = _to_sound(wave)
            except Exception as exc:  # pragma: no cover - depends on the platform
                print(f"[audio] could not build sounds: {exc}")
                self.sounds = {}

    def _init_mixer(self):
        try:
            if not pygame.mixer.get_init():
                for buf in (512, 1024, 2048):
                    try:
                        pygame.mixer.init(SR, -16, 2, buf)
                        break
                    except pygame.error:
                        continue
            if pygame.mixer.get_init():
                pygame.mixer.set_num_channels(32)
                pygame.mixer.music.set_endevent(MUSIC_END_EVENT)
                self.enabled = True
        except (pygame.error, NotImplementedError, AttributeError) as exc:
            print(f"[audio] disabled: {exc}")
            self.enabled = False

    # ------------------------------------------------------------------
    # Effects
    # ------------------------------------------------------------------
    def play(self, name, volume=1.0, x=None):
        if not self.enabled:
            return
        sound = self.sounds.get(name)
        if sound is None:
            return
        now = time.perf_counter()
        if now - self._last_play.get(name, 0.0) < self.MIN_INTERVAL:
            return
        self._last_play[name] = now
        vol = self.settings.master_volume * self.settings.sfx_volume * volume
        if vol <= 0.001:
            return
        channel = sound.play()
        if channel is not None:
            if x is None:
                channel.set_volume(vol)
            else:
                pan = max(-1.0, min(1.0, (x / config.WIDTH - 0.5) * 2)) * 0.45
                channel.set_volume(vol * (1 - max(0.0, pan)), vol * (1 + min(0.0, pan)))

    def pop(self, combo_tier, x=None, volume=1.0):
        step = max(0, min(POP_STEPS - 1, combo_tier))
        self.play(f"pop{step}", volume, x)

    # ------------------------------------------------------------------
    # Music
    # ------------------------------------------------------------------
    def _music_volume(self):
        if not self.settings.music_enabled:
            return 0.0
        return self.settings.master_volume * self.settings.music_volume

    def apply_volumes(self):
        if not self.enabled:
            return
        if not self.settings.music_enabled:
            self.stop_music()
            return
        try:
            pygame.mixer.music.set_volume(self._music_vol_curve())
        except pygame.error:
            pass
        if self._music_mode and not pygame.mixer.music.get_busy() and self._pending is None:
            mode, self._music_mode = self._music_mode, None
            self.music(mode)

    def _music_vol_curve(self):
        # perceptual curve: slider halfway sounds roughly half as loud
        return self._music_volume() ** 1.6

    def music(self, mode):
        """Switch to 'menu' or 'game' music (no-op if that mode is already playing)."""
        if not self.enabled or mode == self._music_mode:
            return
        self._music_mode = mode
        if not self.settings.music_enabled:
            return
        if mode == "menu":
            track = config.ASSETS_DIR / config.MUSIC_MENU
            self._switch(track, loop=True)
        else:
            self._playlist = [config.ASSETS_DIR / t for t in config.MUSIC_GAME]
            self._playlist = [p for p in self._playlist if p.exists()]
            random.shuffle(self._playlist)
            self._playlist_index = 0
            if self._playlist:
                self._switch(self._playlist[0], loop=False)

    def _switch(self, track, loop):
        if not track.exists():
            return
        try:
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.fadeout(650)
                self._pending = (track, loop)
                self._pending_timer = 0.7
            else:
                self._start(track, loop)
        except pygame.error:
            pass

    def _start(self, track, loop):
        try:
            pygame.mixer.music.load(str(track))
            pygame.mixer.music.set_volume(self._music_vol_curve())
            pygame.mixer.music.play(-1 if loop else 0, fade_ms=1400)
            self._current_track = track
        except pygame.error as exc:
            print(f"[audio] could not play {track.name}: {exc}")
            self._current_track = None

    def stop_music(self):
        if not self.enabled:
            return
        self._pending = None
        try:
            pygame.mixer.music.fadeout(400)
        except pygame.error:
            pass
        self._current_track = None

    def update(self, dt):
        if not self.enabled or self._pending is None:
            return
        self._pending_timer -= dt
        if self._pending_timer <= 0 or not pygame.mixer.music.get_busy():
            track, loop = self._pending
            self._pending = None
            self._start(track, loop)

    def handle_event(self, event):
        if event.type != MUSIC_END_EVENT or not self.enabled:
            return
        if self._pending is not None or self._music_mode != "game" or not self._playlist:
            return
        if not self.settings.music_enabled:
            return
        # A fade-out during a track switch also posts this event; by the time it
        # is handled the next track is already playing, so ignore it.
        if pygame.mixer.music.get_busy():
            return
        self._playlist_index = (self._playlist_index + 1) % len(self._playlist)
        self._start(self._playlist[self._playlist_index], loop=False)
