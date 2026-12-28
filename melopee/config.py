"""Settings stored as JSON in %APPDATA%\\Melopee."""

from __future__ import annotations

import dataclasses
import json
import logging
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import brand

log = logging.getLogger(__name__)

APP_DIR = Path(os.environ.get("APPDATA") or Path.home()) / brand.SLUG
CONFIG_PATH = APP_DIR / "config.json"
TOKEN_CACHE = APP_DIR / "token.json"
LOG_PATH = APP_DIR / "app.log"


def bring_over() -> bool:
    """First start under a new name: copies settings and login from the old folder, which stays as a backup."""
    old = APP_DIR.with_name(brand.OLD_SLUG) if brand.OLD_SLUG else None
    if old is None or CONFIG_PATH.exists() or not (old / CONFIG_PATH.name).exists():
        return False
    APP_DIR.mkdir(parents=True, exist_ok=True)
    for name in (TOKEN_CACHE.name, CONFIG_PATH.name):  # settings last: once they are there, it is done
        if (old / name).exists():
            tmp = APP_DIR / (name + ".tmp")
            shutil.copy2(old / name, tmp)
            tmp.replace(APP_DIR / name)
    return True


DEFAULT_REDIRECT_URI = "http://127.0.0.1:8888/callback"

# What the second button (labelled "recommend" in the firmware) does.
# Spotify removed the Recommendations API for new apps in Nov 2024, so it is not offered.
MULTI_MODES = {
    "play_playlist": "Play chosen playlist",
    "shuffle": "Toggle shuffle",
    "repeat": "Cycle repeat",
}

LED_MODES = {
    "rainbow": "Rainbow",
    "static": "Static",
    "per_key": "Per key",
    "music": "Music",
    "fire": "Fireplace",
    "off": "Off",
}
# Progress bar on the keyboard screen (firmware v4+); the index is what the firmware gets
PROGRESS_STYLES = {
    "off": "Off",
    "hairline": "Hairline",
    "framed": "Framed bar",
    "times": "Times + bar",
    "dotted": "Dotted track",
}

# Music mode: what colour each key has while it pulses with its part of the spectrum
MUSIC_STYLES = {
    "rainbow": "Rainbow",
    "keys": "Per-key colours",
    "single": "One colour",
}
KEY_NAMES = ["Like", "Multifunction", "Playlist", "Previous", "Play/Pause", "Next"]

VOLUME_MODES = {
    "system": "Windows volume",
    "spotify": "Spotify volume",
    "off": "Ignore knob",
}


CHOICES = {
    "multi_mode": MULTI_MODES, "volume_mode": VOLUME_MODES, "led_mode": LED_MODES, "music_style": MUSIC_STYLES,
    "progress_style": PROGRESS_STYLES, "text_accents": ("keep", "plain"), "text_cyrillic": ("auto", "latin", "keep"),
    "idle_lights": ("dim", "off", "keep"), "night_mode": ("dim", "off", "dark"), "reactive_scope": ("key", "all"),
    "play_effect": ("all", "key", "none"), "pause_effect": ("all", "key", "none"),
}


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_color(v) -> bool:
    return isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v) is not None


def _like(v, default) -> bool:
    """Is v the same kind of value as the default?"""
    if isinstance(default, bool):
        return isinstance(v, bool)
    if _is_number(default):
        return _is_number(v)
    return _is_color(v) if _is_color(default) else isinstance(v, str)


@dataclass
class Config:
    client_id: str = ""
    redirect_uri: str = DEFAULT_REDIRECT_URI
    add_playlist_id: str = ""
    add_playlist_name: str = ""
    play_playlist_id: str = ""
    play_playlist_name: str = ""
    multi_mode: str = "play_playlist"
    volume_mode: str = "system"
    poll_seconds: float = 1.0
    kind_chosen: bool = False       # which keyboard it is was asked (at the first start) or set
    rgb: bool = True                # False: the older keyboard, whose green lights no software can change
    led_mode: str = "rainbow"
    led_color: str = brand.ACCENT
    led_brightness: int = 50
    led_keys: list = dataclasses.field(default_factory=lambda: [brand.ACCENT] * 6)  # per-key colours
    text_accents: str = "keep"      # keep | plain   (č → c)
    text_cyrillic: str = "auto"     # auto | latin | keep  (auto: as-is if the firmware has the font)
    show_actions: bool = True       # pop-up on the keyboard for play/pause/next/previous
    off_on_sleep: bool = True       # lights + display off when the PC sleeps or shuts down
    off_on_screen_off: bool = False # ... and also whenever the screen turns off
    # Resting (firmware v7): after this many minutes without music (0 = never) ...
    idle_minutes: int = 5
    idle_lights: str = "dim"        # dim | off | keep
    idle_clock: bool = True         # ... the screen shows a clock
    # Night hours (firmware v7)
    night_on: bool = False
    night_start: int = 23           # hour the night starts
    night_end: int = 7              # hour it ends
    night_mode: str = "dim"         # dim | off (lights off) | dark (lights and screen off)
    config_version: int = 2
    # Effects (need firmware v2: the app animates per-key colours)
    reactive_keys: bool = False     # a key lights up when it is pressed
    reactive_scope: str = "key"     # key (only the pressed key) | all (every key)
    reactive_wave: bool = False     # the flash spreads out from the pressed key like a wave
    play_wave: bool = False         # same for the music-starts flash (from the Play/Pause key)
    pause_wave: bool = False
    reactive_color: str = "#FFFFFF"
    play_effect: str = "key"        # all | key | none
    play_color: str = brand.ACCENT
    pause_effect: str = "key"
    pause_color: str = "#FF3B30"
    # Volume-knob calibration: raw readings at the bottom, middle and top (see knob.py)
    knob_lo: int = 0
    knob_mid: int = 50
    knob_hi: int = 100
    # Firmware v3+ calibrates the knob itself; raw 12-bit readings [down, middle, up], None = not set
    knob_fw: list | None = None
    tray_animation: bool = True     # tray icon shows moving bars while music plays
    audio_graph: bool = True        # the window shows the music's spectrum under Now Playing
    update_check: bool = True       # look for a new version of the app once a day (the downloaded program only)
    update_found: str = ""          # a newer version that wasn't installed yet
    update_checked_at: float = 0.0  # when it last did (Unix time)
    on_top: bool = False            # the window stays in front of all others (the pin at the top)
    guide_open: bool = False        # the Guide drawer was open when the app last closed
    custom_colors: list = dataclasses.field(default_factory=list)  # colours picked with "Custom...", newest first
    fx_brightness: int = 80         # brightness of effect flashes (0..100)
    # An effect colour is "#RRGGBB", "invert" (opposite of the current light) or "perkey" (the list below)
    reactive_color_keys: list = dataclasses.field(default_factory=lambda: ["#FFFFFF"] * 6)
    play_color_keys: list = dataclasses.field(default_factory=lambda: [brand.ACCENT] * 6)
    pause_color_keys: list = dataclasses.field(default_factory=lambda: ["#FF3B30"] * 6)
    music_style: str = "rainbow"    # rainbow | keys | single  (led_mode "music")
    like_light: bool = False        # Like key colour shows whether the current song is liked
    like_on_color: str = "#FF3B30"
    like_off_color: str = "#FFFFFF"
    progress_style: str = "framed"  # see PROGRESS_STYLES
    progress_alt: bool = True       # "times" layout alternates with the artist name
    progress_elapsed: bool = True   # "times": show elapsed time on the left (firmware v5+)
    progress_remaining: bool = True  # "times": show the time on the right (firmware v5+)
    progress_whole: bool = False    # "times": right side shows the whole length instead of "-remaining"
    # Per-key brightness of the normal lights, % of the main brightness (100 = same as the others)
    led_key_bright: list = dataclasses.field(default_factory=lambda: [100] * 6)
    # Per effect (reactive / play / pause): brightness per key (%), and keys that keep their own colour
    # (only their brightness changes: 100 % = unchanged)
    reactive_color_bright: list = dataclasses.field(default_factory=lambda: [100] * 6)
    play_color_bright: list = dataclasses.field(default_factory=lambda: [100] * 6)
    pause_color_bright: list = dataclasses.field(default_factory=lambda: [100] * 6)
    # the single colour of each effect (kept while the effect is set to per key / opposite)
    reactive_color_one: str = "#FFFFFF"
    play_color_one: str = brand.ACCENT
    pause_color_one: str = "#FF3B30"
    reactive_color_skip: list = dataclasses.field(default_factory=lambda: [False] * 6)
    play_color_skip: list = dataclasses.field(default_factory=lambda: [False] * 6)
    pause_color_skip: list = dataclasses.field(default_factory=lambda: [False] * 6)
    window_pos: list | None = None  # where the window was last: [x, y] in real pixels

    @classmethod
    def load(cls) -> "Config":
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a settings file")
        except FileNotFoundError:
            log.warning("No settings file at %s, using defaults", CONFIG_PATH)
            return cls()
        except (OSError, ValueError) as e:
            log.warning("Could not read %s (%s), using defaults", CONFIG_PATH, e)
            try:  # the next save would overwrite it: keep a copy to rescue settings from
                CONFIG_PATH.replace(CONFIG_PATH.with_suffix(".damaged.json"))
            except OSError:
                pass
            return cls()
        known = {f.name for f in dataclasses.fields(cls)}
        cfg = cls(**{k: v for k, v in data.items() if k in known})
        cfg._repair()
        if "kind_chosen" not in data:  # set up with an older version: that keyboard has been working
            cfg.kind_chosen = bool(cfg.client_id)
        if data.get("config_version", 1) < 2:
            cfg.text_cyrillic = "auto"  # 'latin' was the old default, not a choice
        return cfg

    def _repair(self) -> None:
        """Puts the default in place of anything that can't be right (file edited by hand, older app)."""
        fresh = Config()
        for f in dataclasses.fields(self):
            value, default = getattr(self, f.name), getattr(fresh, f.name)
            if f.name in CHOICES:
                ok = value in CHOICES[f.name]
            elif f.name in ("knob_fw", "window_pos"):
                size = 3 if f.name == "knob_fw" else 2
                ok = value is None or (isinstance(value, list) and len(value) == size and all(_is_number(v) for v in value))
            elif f.name == "custom_colors":
                ok = isinstance(value, list) and all(_is_color(v) for v in value)
            elif isinstance(default, list):  # one entry per key
                ok = isinstance(value, list) and len(value) == 6 and all(_like(v, default[0]) for v in value)
            elif f.name in ("reactive_color", "play_color", "pause_color"):
                ok = _is_color(value) or value in ("invert", "perkey")
            else:
                ok = _like(value, default)
            if not ok:
                log.warning("Settings: %s was %r, using %r", f.name, value, default)
                setattr(self, f.name, default)
        for name in ("led_brightness", "fx_brightness"):
            setattr(self, name, max(0, min(100, int(getattr(self, name)))))
        self.idle_minutes, self.night_start, self.night_end = (
            max(0, int(self.idle_minutes)), int(self.night_start) % 24, int(self.night_end) % 24)

    def save(self) -> None:
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            tmp = CONFIG_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(dataclasses.asdict(self), indent=2), encoding="utf-8")
            tmp.replace(CONFIG_PATH)
        except Exception:
            log.exception("Could not save settings to %s", CONFIG_PATH)
            raise

    @property
    def shows_liked(self) -> bool:
        """The Like key's light tells whether the song is liked."""
        return self.like_light and self.rgb

    def copy(self) -> "Config":
        return dataclasses.replace(self)
