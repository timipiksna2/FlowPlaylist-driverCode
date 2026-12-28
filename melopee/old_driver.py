"""Is the keyboard's original driver (FlowPlaylist) running as well?

Its installer adds a Windows service, "FlowPlaylist", that starts the hidden hid_control.exe with every start of
Windows. Both programs then answer each key press: the original's "Could not like" shows up before our "Liked",
Play/Pause runs twice, and so on. Stopping a service needs administrator rights, so we only notice it and say so.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes as wt

EXES = ("hid_control.exe",)


class _Entry(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", wt.LONG), ("dwFlags", wt.DWORD),
                ("szExeFile", wt.WCHAR * 260)]


_k32 = ctypes.WinDLL("kernel32")
_k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
_k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
_k32.Process32FirstW.argtypes = _k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(_Entry)]
_k32.CloseHandle.argtypes = [wt.HANDLE]


def running(names=EXES) -> bool:
    """Sees programs of other users and of Windows itself too, without special rights."""
    snap = _k32.CreateToolhelp32Snapshot(0x2, 0)  # all processes
    if snap is None or snap == wt.HANDLE(-1).value:
        return False
    try:
        entry = _Entry(dwSize=ctypes.sizeof(_Entry))
        more = _k32.Process32FirstW(snap, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() in names:
                return True
            more = _k32.Process32NextW(snap, ctypes.byref(entry))
        return False
    finally:
        _k32.CloseHandle(snap)
