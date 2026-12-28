"""Equalizer-style bars driven by the real Windows output level.

Windows only gives one overall level (no frequency spectrum, and Spotify no longer offers
audio analysis), so each bar follows that level with its own wobble and speed. The result
moves with the music, drops in quiet parts and goes flat when nothing plays.
"""

from __future__ import annotations

import math
import random
import time

from PIL import Image, ImageDraw

from . import brand


class Bars:
    def __init__(self, count: int = 7) -> None:
        self.levels = [0.08] * count
        self._phase = [random.uniform(0, math.tau) for _ in range(count)]
        self._speed = [random.uniform(5.0, 11.0) for _ in range(count)]
        self._env = 0.0
        self._t0 = time.monotonic()

    def update(self, peak: float | None, playing: bool) -> list[float]:
        """peak: 0..1 from the meter, or None if unavailable (then a calm idle animation)."""
        t = time.monotonic() - self._t0
        if not playing:
            target_env = 0.0
        elif peak is None:
            target_env = 0.55
        else:
            target_env = min(1.0, math.sqrt(peak) * 1.15)  # sqrt: quiet music still visible
        # fast attack, slower release
        self._env += (target_env - self._env) * (0.6 if target_env > self._env else 0.15)
        for i in range(len(self.levels)):
            wobble = 0.5 + 0.5 * math.sin(t * self._speed[i] + self._phase[i])
            jitter = random.uniform(0.55, 1.0)
            target = 0.08 + 0.92 * self._env * (0.12 + 0.88 * wobble) * jitter
            k = 0.55 if target > self.levels[i] else 0.25
            self.levels[i] += (target - self.levels[i]) * k
        return self.levels


def tray_heights(levels: list[float], px: int) -> tuple[int, ...]:
    """Bar heights in whole pixels; the same heights mean the same icon."""
    return tuple(max(1, round(px * 0.06), round(lv * (px - 2))) for lv in levels[:5])


def tray_frame(heights: tuple[int, ...], px: int) -> Image.Image:
    """Tray icon while music plays: bars in the accent colour. Drawn at exactly the size Windows
    shows, with whole pixels, so the bars are sharp."""
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    n = len(heights)
    bw = max(1, round(px / 8))
    gap = max(1, (px - n * bw) // (n - 1))
    x = (px - n * bw - (n - 1) * gap) // 2
    for h in heights:
        box = [x, px - 1 - h, x + bw - 1, px - 2]
        d.rounded_rectangle(box, radius=bw // 4, fill=brand.ACCENT) if h > 2 else d.rectangle(box, fill=brand.ACCENT)
        x += bw + gap
    return img
