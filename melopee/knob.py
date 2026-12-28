"""Volume-knob calibration (used for keyboards on the original / v2 firmware; v3+ does it itself).

The potentiometer is an "audio taper" type, built as two straight sections: at half rotation
it reads only ~15 % of its range. Calibration records the reading at the bottom, the middle
and the top, and maps them to 0, 50 and 100 with two straight lines. A 1 % dead zone at each
end makes fully down / up always exactly 0 / 100 despite noise. Same maths as the firmware.
"""

from __future__ import annotations


def calibrate(raw: int, lo: int = 0, mid: int = 50, hi: int = 100) -> int:
    if hi == lo or not (min(lo, hi) < mid < max(lo, hi)):
        return raw
    dead = 0.01 * (hi - lo)
    lo, hi = lo + dead, hi - dead
    t = (raw - lo) / (mid - lo)  # 0..1 on the first section; also works if the knob is reversed
    pct = 50 * t if t <= 1 else 50 + 50 * (raw - mid) / (hi - mid)
    return round(min(100.0, max(0.0, pct)))
