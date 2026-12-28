"""USB HID link to the keyboard. Protocol: see PROTOCOL.md in the repo root."""

from __future__ import annotations

import logging
import struct
import threading
import time

import hid

log = logging.getLogger(__name__)

VENDOR_IDS = (0x239A, 0x2E8A)  # Adafruit TinyUSB default, Raspberry Pi
VENDOR_USAGE_PAGE = 0xFF00
REPORT_SIZE = 64
MAX_TEXT_BYTES = REPORT_SIZE - 1  # one byte for the command character
MAX_DISPLAY_CHARS = 46  # the original app never sent longer track text
ACK_TEXT = "request finnished"  # sic: exactly what the original app sends

# Order of bytes 0..5 in the input report.
BUTTONS = ("like", "multi", "playlist", "previous", "pause", "next")
DEBOUNCE_S = 0.15       # the original firmware reports every bounce of the contacts
DEBOUNCE_OWN_S = 0.04   # ours has filtered them already: a really fast double press must count


class Disconnected(Exception):
    pass


def fit_text(text: str, limit: int = MAX_TEXT_BYTES, max_chars: int | None = None) -> bytes:
    """UTF-8 encode, shortening with '...' on a character boundary if needed."""
    if max_chars is not None and len(text) > max_chars:
        text = text[: max_chars - 3].rstrip() + "..."
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return raw
    cut = raw[: limit - 3].decode("utf-8", errors="ignore").rstrip()
    return cut.encode("utf-8") + b"..."


def find_keyboard_path() -> bytes | None:
    for d in hid.enumerate():
        if d["vendor_id"] not in VENDOR_IDS:
            continue
        if d.get("usage_page") == VENDOR_USAGE_PAGE or d.get("interface_number") == 2:
            return d["path"]
    return None


class Keyboard:
    def __init__(self) -> None:
        self._dev = None
        self._lock = threading.Lock()
        self._buttons = [0] * len(BUTTONS)
        self._last_press = [0.0] * len(BUTTONS)
        self._volume: int | None = None
        self.fw_version = 0  # 0 = original firmware; 2+ = our firmware (per-key LEDs, Cyrillic font)
        self.knob_raw: int | None = None  # firmware v3+: 12-bit knob reading
        self.stats: dict | None = None  # firmware v6+: usage statistics (see _decode)
        self.watchdog_reset = False  # firmware v7+: the keyboard's last restart came from its watchdog

    @property
    def connected(self) -> bool:
        return self._dev is not None

    @property
    def volume(self) -> int | None:
        return self._volume

    def open(self) -> bool:
        path = find_keyboard_path()
        if path is None:
            return False
        dev = hid.device()
        try:
            dev.open_path(path)
        except OSError as e:
            log.warning("Found keyboard but could not open it: %s", e)
            return False
        self._dev = dev
        self._buttons = [0] * len(BUTTONS)
        self._volume = None
        self.fw_version = 0
        self.stats = None
        self.watchdog_reset = False
        log.info("Keyboard connected")
        # The firmware sends one input report, then waits for a '7' acknowledgement before
        # it sends the next. Ack once up front in case it is still waiting from an earlier session.
        self.ack()
        self.send("1", "")  # ask for a report so we learn the knob position
        return True

    def close(self) -> None:
        with self._lock:
            if self._dev is not None:
                try:
                    self._dev.close()
                except Exception:
                    pass
                self._dev = None
                log.info("Keyboard disconnected")

    def send(self, cmd: str, text: str, max_chars: int | None = None) -> None:
        self._write(cmd.encode() + fit_text(text, max_chars=max_chars))

    def _write(self, data: bytes) -> None:
        payload = (b"\0" + data).ljust(REPORT_SIZE + 1, b"\0")
        with self._lock:
            if self._dev is None:
                raise Disconnected()
            try:
                n = self._dev.write(payload)
            except (OSError, ValueError) as e:
                n = -1
                log.debug("write failed: %s", e)
        if n is None or n < 0:
            self.close()
            raise Disconnected()

    def set_track(self, artist: str, title: str) -> None:
        # A single space clears a line (an empty string would too, but this matches the original app).
        self.send("2", artist or " ", MAX_DISPLAY_CHARS)
        self.send("3", title or " ", MAX_DISPLAY_CHARS)

    def set_picture(self, title: bool, width: int, rows: int, bits: bytes) -> None:
        """'I' (firmware v8+): the title or the artist as a picture, in parts (see picture.py)."""
        for at in range(0, len(bits), 57):
            self._write(struct.pack("<cBHBH", b"I", title, width, rows, at) + bits[at:at + 57])

    def notify(self, text: str) -> None:
        """Pop-up for 2.5 s. Firmware puts the first word on line 1 and the rest on line 2
        when the text is wider than the screen, so keep it short (about 14 characters per line)."""
        self.send("4", text)

    def ack(self) -> None:
        """Tell the firmware the last report was handled, so it may send the next one."""
        self.send("7", ACK_TEXT)

    def set_lights(self, mode_or_color: str, brightness: int) -> None:
        """'5' = "Rainbow" or a colour like "#1DB954"; '6' = brightness 0..100 as text."""
        self.send("5", mode_or_color)
        self.send("6", str(max(0, min(100, int(brightness)))))

    def set_key_colors(self, colors) -> None:
        """'8' (firmware v2+): one colour per key, in key order."""
        self.send("8", ",".join(colors))

    def set_knob_calibration(self, lo: int, mid: int, hi: int) -> None:
        """'C' (firmware v3+): raw readings at fully down / middle / fully up; 0,0,0 = default."""
        self.send("C", f"{lo},{mid},{hi}")

    def set_progress(self, pos_ms: int, len_ms: int, playing: bool) -> None:
        """'P' (firmware v4+): song position; the keyboard keeps counting while playing."""
        self.send("P", f"{max(0, int(pos_ms))},{max(0, int(len_ms))},{1 if playing else 0}")

    def set_progress_style(self, style: int, flags: int) -> None:
        """'S' (firmware v4+): 0 off, 1 hairline, 2 framed, 3 times + bar, 4 dotted, 5 framed test (v5).

        flags: bit0 alternate with artist; v5: bit1 hide elapsed, bit2 hide remaining, bit3 whole length."""
        self.send("S", f"{style},{flags}")

    def set_clock(self, secs: int, h24: bool) -> None:
        """'T' (firmware v7+): local time as seconds since midnight; also the app's heartbeat."""
        self.send("T", f"{int(secs) % 86400},{1 if h24 else 0}")

    def set_screen(self, mode: int) -> None:
        """'D' (firmware v7+): 0 song, 1 clock, 2 off (pop-ups still show)."""
        self.send("D", str(int(mode)))

    def set_light_scale(self, pct: int) -> None:
        """'L' (firmware v7+): light level in % on top of the brightness; not saved, fades in ~1 s."""
        self.send("L", str(max(0, min(100, int(pct)))))

    def goodbye(self) -> None:
        """'Q' (firmware v7+): the app is closing; the keyboard shows 'App not running' at once."""
        self.send("Q", "")

    def set_brightness(self, brightness: int) -> None:
        self.send("6", str(max(0, min(100, int(brightness)))))

    def read_events(self, timeout_ms: int = 30) -> list[tuple[str, object]]:
        """Returns [('button', name) | ('volume', 0..100)]. Button events fire on press only."""
        with self._lock:
            if self._dev is None:
                raise Disconnected()
            try:
                data = self._dev.read(REPORT_SIZE, timeout_ms)
            except (OSError, ValueError) as e:
                data = None
                log.debug("read failed: %s", e)
        if data is None:
            self.close()
            raise Disconnected()
        if not data:
            return []
        log.debug("report %s", list(data[:8]))
        self.ack()
        if len(data) < 7:
            return []
        return self._decode(data)

    def _decode(self, data) -> list[tuple[str, object]]:
        events: list[tuple[str, object]] = []
        now = time.monotonic()
        if len(data) > 8 and data[8] != self.fw_version:
            self.fw_version = data[8]
            log.info("Keyboard firmware version %s", self.fw_version or "original")
        if self.fw_version >= 3 and len(data) > 11:
            self.knob_raw = data[10] | data[11] << 8
        if self.fw_version >= 6 and len(data) > 24:
            self.stats = {
                "busy": data[12],                                   # % of the time doing real work
                "free_kb": data[13] | data[14] << 8,
                "total_kb": data[15] | data[16] << 8,
                "temp": data[17] - 256 if data[17] > 127 else data[17],  # °C
                "uptime": data[18] | data[19] << 8 | data[20] << 16 | data[21] << 24,  # s
                "loops_k": data[22] | data[23] << 8,                # main-loop passes per second / 1000
                "mhz": data[24],
                "at": now,
            }
        if self.fw_version >= 7 and len(data) > 25:
            self.watchdog_reset = data[25] == 1
        new = [1 if b else 0 for b in data[: len(BUTTONS)]]
        pause = DEBOUNCE_OWN_S if self.fw_version >= 2 else DEBOUNCE_S
        for i, (old, cur) in enumerate(zip(self._buttons, new)):
            if cur and not old and now - self._last_press[i] >= pause:
                self._last_press[i] = now
                events.append(("button", BUTTONS[i]))
        self._buttons = new

        vol = max(0, min(100, int(data[6])))
        if self._volume is None:
            self._volume = vol  # first report: just learn the position
        elif vol != self._volume:
            self._volume = vol
            events.append(("volume", vol))
        return events
