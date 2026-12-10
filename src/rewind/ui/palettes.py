"""Theme data (Qt-free so it can be unit-tested): two hand-tuned base palettes + five accent colours.

Dark ("Neo's Noir") and Light ("Daylight") are designed separately - the light theme is not an inversion: it uses
warm-neutral surfaces, softer borders, deeper accent shades and darker status colours so contrast holds on white.
Accent colour (nav selection, primary buttons, toggles, focus, tabs) is separate from status colours (ok/red/amber).
"""
from __future__ import annotations

import re


class Palette:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def keys(self):
        return set(self.__dict__)


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in c)


def mix(a: str, b: str, t: float) -> str:
    ca, cb = _rgb(a), _rgb(b)
    return _hex([ca[i] + (cb[i] - ca[i]) * t for i in range(3)])


def alpha(h: str, a: float) -> tuple[int, int, int, int]:
    r, g, b = _rgb(h)
    return (r, g, b, int(255 * a))


def luminance(h: str) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(h)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


DARK = dict(
    name="Neo's Noir", dark=True,
    page="#090a0c", window="#151515", frame="#2a2b2e", sidebar="#110d0e", card_a="#161317", card_b="#0f0d10",
    card_deep="#0a0809", tile="#131114", chip="#1d1a1c", chip_hover="#27232a", border=(255, 255, 255, 18), divider=(255, 255, 255, 22),
    text="#ffffff", text2="#c9c7c8", muted="#8c8a8b", faint="#5d5b5c",
    green="#10d09b", red="#ef5a45", amber="#f2b24a", blue="#67c8f8", purple="#c78cff",
    track="#363639", fill="#e2e3e4", gauge_track="#20262c", toggle_off="#777576", table_alt="#141214",
    on_accent="#03120c", banner_bg="#6b4e00", banner_text="#fff3d1", knob="#ffffff", scrim=(0, 0, 0, 150),
    art_a="#7d4fb0", art_b="#9a78d8", art_warm="#e0a070",
)
LIGHT = dict(
    name="Daylight", dark=False,
    page="#e8ebf0", window="#f4f6f9", frame="#d3d8e0", sidebar="#ffffff", card_a="#ffffff", card_b="#f9fafc",
    card_deep="#eef1f6", tile="#ffffff", chip="#edf0f5", chip_hover="#e1e6ee", border=(16, 24, 40, 30), divider=(16, 24, 40, 22),
    text="#10151c", text2="#38414e", muted="#5f6b7a", faint="#98a2b3",
    green="#0c8f66", red="#c9301f", amber="#a86a08", blue="#1668b8", purple="#6f42cc",
    track="#d9dee6", fill="#1b2430", gauge_track="#e1e6ed", toggle_off="#aab2bf", table_alt="#f5f7fa",
    on_accent="#ffffff", banner_bg="#fff0c2", banner_text="#5c3d00", knob="#ffffff", scrim=(16, 24, 40, 110),
    art_a="#9d78e0", art_b="#8e66d6", art_warm="#d28a4e",
)

# accent name -> (on dark, on light)
ACCENTS = {
    "Emerald": ("#10d09b", "#087f5b"),
    "Azure": ("#4da3ff", "#1b66d1"),
    "Violet": ("#a98bff", "#6a3dcc"),
    "Amber": ("#f2b24a", "#9c5f00"),
    "Rose": ("#ff6f91", "#c42654"),
}
DEFAULT_ACCENT = "Emerald"


def build(mode_dark: bool, accent: str = DEFAULT_ACCENT) -> Palette:
    base = dict(DARK if mode_dark else LIGHT)
    acc = ACCENTS.get(accent, ACCENTS[DEFAULT_ACCENT])[0 if mode_dark else 1]
    base.update(
        accent=acc,
        accent_dark=mix(acc, "#000000", 0.38 if mode_dark else 0.18),
        accent_soft=alpha(acc, 0.17 if mode_dark else 0.12),
        accent_hover=alpha(acc, 0.09 if mode_dark else 0.07),
        nav_active_a=mix(base["sidebar"], acc, 0.20 if mode_dark else 0.12),
        nav_active_b=mix(base["sidebar"], acc, 0.07 if mode_dark else 0.05),
        nav_active_border=acc,
        help_border=mix(base["sidebar"], acc, 0.45),
        accent_name=accent if accent in ACCENTS else DEFAULT_ACCENT,
    )
    return Palette(**base)


def rgba_css(c) -> str:
    return f"rgba({c[0]},{c[1]},{c[2]},{c[3] / 255:.2f})" if isinstance(c, tuple) else c


_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def is_hex(v) -> bool:
    return isinstance(v, str) and bool(_HEX.match(v))
