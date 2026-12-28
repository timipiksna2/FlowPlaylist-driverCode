"""A branded launcher: .venv\\Scripts\\Melopee.exe.

Windows names a program in Task Manager (Processes, Startup apps) after the description stored in
its .exe. The app runs through the venv's pythonw.exe, whose description is "Python". So we keep a
copy of that small venv launcher under our own name and write our own description ("Melopee")
and icon into the copy with the Windows resource API. Nothing is downloaded. The copy
behaves exactly like pythonw.exe: it starts the venv's Python without a console window.
"""

from __future__ import annotations

import ctypes
import logging
import struct
import sys
from ctypes import wintypes
from pathlib import Path

from . import __version__, brand

log = logging.getLogger(__name__)

NAME = brand.SLUG + ".exe"
DESCRIPTION = brand.NAME
RT_ICON, RT_GROUP_ICON, RT_VERSION = 3, 14, 16
LANG_EN_US = 1033


def _source() -> Path:
    exe = Path(sys.executable)
    return exe.with_name("pythonw.exe") if exe.with_name("pythonw.exe").exists() else exe


def path() -> Path:
    return _source().with_name(NAME)


# ---- version resource -------------------------------------------------------------------------

def _pad(b: bytes) -> bytes:
    return b + b"\0" * (-len(b) % 4)


def _node(key: str, value: bytes = b"", children: bytes = b"", text: bool = False) -> bytes:
    """One VS_VERSIONINFO-style block: header, key, padding, value, padding, children.
    Every child passed in must already be padded to 4 bytes."""
    b = _pad(struct.pack("<HHH", 0, 0, 0) + (key + "\0").encode("utf-16-le")) + value
    if children:
        b = _pad(b) + children
    value_len = len(value) // 2 if text else len(value)  # text: in characters, with the final \0
    return struct.pack("<HHH", len(b), value_len, 1 if text else 0) + b[6:]


def _version_info() -> bytes:
    nums = [int(x) for x in __version__.split("-")[0].split(".")] + [0, 0, 0]
    ms, ls = nums[0] << 16 | nums[1], nums[2] << 16
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x00010000, ms, ls, ms, ls, 0x3F, 0, 0x00040004, 1, 0, 0, 0)
    strings = {
        "CompanyName": brand.NAME,
        "FileDescription": DESCRIPTION,
        "FileVersion": __version__,
        "InternalName": brand.SLUG,
        "OriginalFilename": NAME,
        "ProductName": DESCRIPTION,
        "ProductVersion": __version__,
    }
    table = b"".join(_pad(_node(k, (v + "\0").encode("utf-16-le"), text=True)) for k, v in strings.items())
    string_file_info = _node("StringFileInfo", children=_pad(_node("040904B0", children=table, text=True)), text=True)
    var = _node("Translation", struct.pack("<HH", 0x0409, 0x04B0))
    var_file_info = _node("VarFileInfo", children=_pad(var), text=True)
    return _node("VS_VERSION_INFO", fixed, _pad(string_file_info) + _pad(var_file_info))


# ---- icon resource ------------------------------------------------------------------------------

def _icon_resources(ico: Path) -> tuple[bytes, list[tuple[int, bytes]]]:
    """.ico file -> (RT_GROUP_ICON data, [(id, RT_ICON data)])."""
    data = ico.read_bytes()
    _, _, count = struct.unpack_from("<HHH", data, 0)
    group = struct.pack("<HHH", 0, 1, count)
    images = []
    for i in range(count):
        w, h, colors, res, planes, bits, size, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        group += struct.pack("<BBBBHHIH", w, h, colors, res, planes, bits, size, i + 1)
        images.append((i + 1, data[offset:offset + size]))
    return group, images


def _existing(exe: Path, rtype: int) -> list[tuple[object, int]]:
    """[(name or id, language)] of the exe's resources of one type."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    NameProc = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    LangProc = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD,
                                  ctypes.c_void_p)
    k32.LoadLibraryExW.restype = ctypes.c_void_p
    k32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD]
    k32.EnumResourceNamesW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, NameProc, ctypes.c_void_p]
    k32.EnumResourceLanguagesW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, LangProc,
                                           ctypes.c_void_p]
    k32.FreeLibrary.argtypes = [ctypes.c_void_p]
    mod = k32.LoadLibraryExW(str(exe), None, 0x2 | 0x20)  # LOAD_LIBRARY_AS_DATAFILE | ..._IMAGE_RESOURCE
    if not mod:
        return []
    found: list[tuple[object, int]] = []

    def on_lang(_m, _t, name, lang, _p):
        found.append((name, lang))
        return True

    lang_cb = LangProc(on_lang)

    def on_name(m, t, name, _p):
        k32.EnumResourceLanguagesW(m, t, ctypes.c_void_p(name), lang_cb, None)
        return True

    k32.EnumResourceNamesW(mod, ctypes.c_void_p(rtype), NameProc(on_name), None)
    k32.FreeLibrary(mod)
    return [(n if n < 0x10000 else ctypes.wstring_at(n), lang) for n, lang in found]


def _write_resources(exe: Path, ico: Path | None) -> None:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.BeginUpdateResourceW.restype = ctypes.c_void_p
    k32.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    k32.EndUpdateResourceW.argtypes = [ctypes.c_void_p, wintypes.BOOL]
    k32.UpdateResourceW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD,
                                    ctypes.c_void_p, wintypes.DWORD]
    old = {t: _existing(exe, t) for t in (RT_VERSION, RT_GROUP_ICON, RT_ICON)}
    h = k32.BeginUpdateResourceW(str(exe), False)
    if not h:
        raise ctypes.WinError(ctypes.get_last_error())

    def res_name(n):
        return ctypes.c_void_p(n) if isinstance(n, int) else ctypes.c_wchar_p(n)

    def put(rtype, name, lang, data: bytes | None):
        buf = ctypes.create_string_buffer(data, len(data)) if data else None
        if not k32.UpdateResourceW(h, ctypes.c_void_p(rtype), res_name(name), lang, buf, len(data) if data else 0):
            raise ctypes.WinError(ctypes.get_last_error())

    try:
        for name, lang in old[RT_VERSION]:
            put(RT_VERSION, name, lang, None)
        put(RT_VERSION, 1, LANG_EN_US, _version_info())
        if ico and ico.exists():
            for t in (RT_GROUP_ICON, RT_ICON):
                for name, lang in old[t]:
                    put(t, name, lang, None)
            group, images = _icon_resources(ico)
            for i, img in images:
                put(RT_ICON, i, LANG_EN_US, img)
            put(RT_GROUP_ICON, 1, LANG_EN_US, group)
    except Exception:
        k32.EndUpdateResourceW(h, True)  # discard
        raise
    if not k32.EndUpdateResourceW(h, False):
        raise ctypes.WinError(ctypes.get_last_error())


def ensure() -> Path | None:
    """Create or update Melopee.exe next to pythonw.exe. Returns its path, or None if that
    isn't possible (then callers use pythonw.exe)."""
    from .config import APP_DIR
    from .logo import ensure_ico

    ico = APP_DIR / "icon.ico"
    ensure_ico(ico)  # only rewritten when the logo changes, so the stamp below stays put otherwise
    if getattr(sys, "frozen", False):  # built as a program of its own (public edition): nothing to rename
        return Path(sys.executable)
    src, dst = _source(), path()
    stamp = dst.with_suffix(".version")
    icon_id = f"{ico.stat().st_size}|{ico.stat().st_mtime_ns}" if ico.exists() else "-"
    want = f"{__version__}|{src.stat().st_size}|{src.stat().st_mtime_ns}|{icon_id}"
    try:
        if dst.exists() and stamp.exists() and stamp.read_text() == want:
            return dst
        tmp = dst.with_suffix(".tmp.exe")
        tmp.write_bytes(src.read_bytes())
        _write_resources(tmp, ico)
        old = dst.with_suffix(".old.exe")
        try:
            old.unlink(missing_ok=True)  # left over from an earlier update
        except OSError:
            pass  # still running from it
        try:
            tmp.replace(dst)
        except PermissionError:
            # The app is running from it right now. A running .exe can't be overwritten but can be
            # renamed: move it aside (deleted on a later start) and put the new one in its place.
            try:
                if old.exists():
                    old.unlink()
                dst.replace(old)
                tmp.replace(dst)
            except OSError:
                tmp.unlink(missing_ok=True)
                return dst if dst.exists() else None
        stamp.write_text(want)
        log.info("Launcher %s ready", dst)
        return dst
    except Exception:  # noqa: BLE001
        log.exception("Could not create %s; using pythonw.exe", dst)
        return dst if dst.exists() else None
