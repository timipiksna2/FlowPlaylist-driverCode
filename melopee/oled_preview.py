"""Approximate picture of the keyboard's 128x32 screen for the app's progress-bar preview.

Same layouts as drawTrack() in the firmware; fonts are close Windows equivalents of the
firmware's u8g2 fonts, so letter shapes differ slightly from the real screen.
"""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from . import picture
from .text import for_display

W, H = 128, 32
_fonts: dict = {}


def _font(size: int):
    if size not in _fonts:
        try:
            _fonts[size] = ImageFont.truetype("arialbd.ttf", size)
        except OSError:
            _fonts[size] = ImageFont.load_default()
    return _fonts[size]


def shorten(s: str, n: int) -> str:
    return s if len(s) <= n else s[:n - 1] + "…"


def _mmss(ms: int, minus: bool = False, hours: bool = False) -> str:
    """m:ss, or h:mm:ss when the whole song (podcast, audiobook) is an hour or longer."""
    s = ms // 1000
    sign = '-' if minus else ''
    if hours:
        return f"{sign}{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"
    return f"{sign}{s // 60}:{s % 60:02d}"


def render(style: str, alt: bool, title: str, artist: str, pos_ms: int, len_ms: int,
           show_artist_phase: bool = False, elapsed: bool = True, remaining: bool = True,
           whole: bool = False, accents: str = "keep", cyrillic: str = "keep") -> Image.Image:
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    d.fontmode = "1"
    p = pos_ms / len_ms if len_ms else 0

    artist_top = {"hairline": 18, "framed": 16, "dotted": 18}.get(style, 19)  # as in drawTrack()

    def txt(x, baseline, s, size):
        shown = for_display(picture.without_emoji(s), accents, cyrillic)
        is_title = baseline <= 14
        if picture.needed(shown):  # the very picture the keyboard gets
            rows, top = (picture.TITLE, 0) if is_title else (picture.ARTIST, artist_top)
            w, bits = picture.draw(shown, rows)
            if w:
                img.paste(Image.frombytes("1", (w, rows), bits, "raw", "1;R"), (0, top))
            return
        s = shorten(shown, 18 if is_title else 24)
        d.text((x, baseline), s, font=_font(size), fill=1, anchor="ls")

    if style == "hairline":
        txt(0, 14, title, 14); txt(0, 27, artist, 9)
        d.line([0, 31, max(0, round(p * 128) - 1), 31], fill=1)
    elif style == "framed":
        txt(0, 12, title, 12); txt(0, 25, artist, 9)
        d.rectangle([0, 28, 127, 31], outline=1)
        if int(p * 126) > 0:
            d.rectangle([1, 29, int(p * 126), 30], fill=1)
    elif style == "times":
        txt(0, 14, title, 14)
        if alt and show_artist_phase:
            txt(0, 29, artist, 10)
        else:
            now_s, len_s = pos_ms // 1000, (len_ms + 500) // 1000
            hrs = len_s >= 3600
            a = _mmss(now_s * 1000, hours=hrs) if elapsed else ""
            b = (_mmss(len_s * 1000, hours=hrs) if whole else _mmss(max(0, len_s - now_s) * 1000, True, hrs)) \
                if remaining else ""
            f = _font(11)

            def tight(x, s, draw):  # like tightStr() in the firmware: spaced by ink, not by digit width
                start = x
                for i, ch in enumerate(s):
                    l, _, r, _ = f.getbbox(ch, anchor="ls")
                    if draw:
                        d.text((x - l, 32), ch, font=f, fill=1, anchor="ls")
                    x += r - l
                    if i + 1 < len(s):
                        x += 1 if ":" in (ch, s[i + 1]) else 2
                return x - start

            def room(s):  # the widest these times get in this song, so the bar's ends stay where they are
                wide = max("0123456789", key=lambda ch: tight(0, ch, False))
                return tight(0, "".join(wide if ch.isdigit() else ch for ch in s), False)

            bw = tight(0, b, False) if b else 0
            if a:
                tight(0, a, True)
            if b:
                tight(128 - bw, b, True)
            x0 = int(room(_mmss(len_s * 1000, hours=hrs))) + 4 if a else 1
            x1 = int(128 - (bw if whole else room(_mmss(len_s * 1000, True, hrs))) - 4) if b else 126
            xp = x0 + round(p * (x1 - x0))
            d.line([x0, 26, x1, 26], fill=1)
            d.rectangle([x0, 25, xp, 27], fill=1)
            d.rectangle([xp - 1, 23, xp + 1, 29], fill=1)
    elif style == "dotted":
        txt(0, 14, title, 14); txt(0, 27, artist, 9)
        for x in range(0, 128, 2):
            d.point((x, 31), fill=1)
        if int(p * 128) > 0:
            d.rectangle([0, 30, int(p * 128) - 1, 31], fill=1)
    else:
        txt(0, 14, title, 14); txt(0, 29, artist, 10)
    return img


def to_rgb(img: Image.Image, scale: int = 3) -> Image.Image:
    """Enlarge with a visible pixel grid, OLED-style."""
    big = Image.new("RGB", (W * scale, H * scale), (6, 8, 14))
    d = ImageDraw.Draw(big)
    px = img.load()
    gap = 1 if scale >= 3 else 0
    for y in range(H):
        for x in range(W):
            if px[x, y]:
                d.rectangle([x * scale, y * scale, x * scale + scale - 1 - gap, y * scale + scale - 1 - gap],
                            fill=(205, 225, 255))
    return big
