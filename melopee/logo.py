"""The app's logo (assets/logo.png): the boy with headphones.

Used for the window, the tray and Melopee.exe (through icon.ico). The header shows assets/lockup.png,
the same icon with the name drawn beside it. Both come from the design system.
"""

from __future__ import annotations

import io
import logging
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import brand

log = logging.getLogger(__name__)

LOGO_PNG = Path(__file__).resolve().parent / "assets" / "logo.png"
LOCKUP_PNG = LOGO_PNG.with_name("lockup.png")
GREEN = brand.ACCENT  # only for the drawn fallback
# Every size Windows asks for at 100-200 % display scaling (taskbar 24 px at 100 %, title bar 16,
# Alt+Tab and Explorer 32/48 ...). A missing size gets scaled from another one, which looks blurry.
ICO_PX = [16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 128, 256]


@lru_cache(maxsize=1)
def _source() -> Image.Image:
    try:
        img = Image.open(LOGO_PNG).convert("RGBA")
    except OSError:
        log.warning("Logo %s missing; drawing it instead", LOGO_PNG)
        img = _drawn(300)
    side = max(img.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    return square


def _drawn(px: int) -> Image.Image:
    """Fallback with the same shapes: a heart top left and a note on the right."""
    s = px * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    P = lambda u, v: (u * s, v * s)  # noqa: E731
    d.ellipse([P(0.05, 0.06), P(0.30, 0.30)], fill=GREEN)  # heart: two lobes and a point
    d.ellipse([P(0.25, 0.06), P(0.50, 0.30)], fill=GREEN)
    d.polygon([P(0.06, 0.21), P(0.49, 0.21), P(0.30, 0.46), P(0.25, 0.46)], fill=GREEN)
    d.ellipse([P(0.27, 0.62), P(0.73, 0.98)], fill=GREEN)  # note head, stem, flag
    d.rounded_rectangle([P(0.58, 0.03), P(0.74, 0.85)], radius=s * 0.05, fill=GREEN)
    d.rounded_rectangle([P(0.58, 0.03), P(0.96, 0.20)], radius=s * 0.06, fill=GREEN)
    return img.resize((px, px), Image.LANCZOS)


def logo(px: int = 256, margin: float = 0.0) -> Image.Image:
    """The logo on a transparent square of px pixels, scaled straight from the full-size image.
    Small sizes get a light sharpen so the edges stay crisp instead of soft."""
    inner = max(1, round(px * (1 - 2 * margin)))
    img = _source().resize((inner, inner), Image.LANCZOS)
    if inner <= 64:
        rgb = img.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.8, percent=50, threshold=1))
        rgb.putalpha(img.getchannel("A"))
        img = rgb
    if inner == px:
        return img
    out = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    out.alpha_composite(img, ((px - inner) // 2, (px - inner) // 2))
    return out


@lru_cache(maxsize=4)
def ensure_ico(path: Path) -> Path:
    """Write icon.ico from the logo, only if it changed (the launcher .exe is rebuilt when it does).
    Drawing it takes ~0.2 s, so a note next to it says which logo it was made from."""
    note = path.with_suffix(".source")
    try:
        st = LOGO_PNG.stat()
        want = f"{st.st_size}|{st.st_mtime_ns}|{ICO_PX}"
        if path.exists() and note.exists() and note.read_text() == want:
            return path
    except OSError:
        want = ""
    buf = io.BytesIO()
    frames = [logo(n) for n in ICO_PX]
    frames[-1].save(buf, format="ICO", sizes=[(n, n) for n in ICO_PX], append_images=frames[:-1])
    data = buf.getvalue()
    try:
        if not path.exists() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            log.info("Icon %s updated", path)
        if want:
            note.write_text(want)
    except OSError as e:
        log.warning("Could not write %s: %s", path, e)
    return path


_icons: list[int] = []  # icon handles in use by windows; Windows needs them to stay alive


def set_window_icon(hwnd: int, ico: Path) -> None:
    """Give a window icons at exactly the sizes Windows draws them, from icon.ico.

    Tk only hands Windows a 16 px and a 32 px icon. The taskbar draws 24 px at 100 % scaling (36 at
    150 % ...), so it shrinks the 32 px one, which blurs it. Here the big icon is the taskbar size
    and the small one the title-bar size, both for the window's own DPI."""
    import ctypes
    from ctypes import wintypes

    u = ctypes.windll.user32
    u.LoadImageW.restype = wintypes.HANDLE
    u.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                             wintypes.UINT]
    u.SendMessageW.restype = ctypes.c_ssize_t
    u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    try:
        dpi = u.GetDpiForWindow(hwnd) or 96
    except AttributeError:
        dpi = 96
    small = round(16 * dpi / 96)
    big = round(24 * dpi / 96)  # the Windows 11 taskbar's icon size
    for which, px in ((0, small), (1, big)):  # ICON_SMALL, ICON_BIG
        h = u.LoadImageW(None, str(ico), 1, px, px, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if h:
            _icons.append(h)
            u.SendMessageW(hwnd, 0x80, which, h)  # WM_SETICON
