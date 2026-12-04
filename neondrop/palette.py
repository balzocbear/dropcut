"""Color palettes: parsing, presets and interpolation helpers."""

from __future__ import annotations

import re

RGB = tuple[int, int, int]

PRESETS: dict[str, list[str]] = {
    "neon": ["#ff2bd6", "#00e5ff", "#7c4dff"],
    "sunset": ["#ff5f6d", "#ffc371", "#c86dd7"],
    "acid": ["#b6ff00", "#00ffa3", "#f9f871"],
    "ice": ["#00d2ff", "#e0f7ff", "#3a7bd5"],
    "fire": ["#ff3d00", "#ffb300", "#ff006e"],
    "vapor": ["#ff71ce", "#01cdfe", "#05ffa1", "#b967ff"],
    "gold": ["#ffd700", "#ff8c00"],
    "mono": ["#ffffff", "#8a8a8a"],
}

DEFAULT_PALETTE = "neon"
_HEX = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})$")


class PaletteError(ValueError):
    pass


def hex_to_rgb(value: str) -> RGB:
    match = _HEX.match(value.strip())
    if not match:
        raise PaletteError(f"Invalid color {value!r}: use hex like #ff00aa")
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    return tuple(int(digits[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_hex(color: RGB) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color)


def parse_palette(value: str | list[str] | None) -> list[RGB]:
    """Parse a preset name, a comma separated string or a list of hex colors.

    A palette must contain 2 to 4 colors.
    """
    if value is None or value == "":
        value = DEFAULT_PALETTE
    if isinstance(value, str):
        key = value.strip().lower()
        if key in PRESETS:
            items = PRESETS[key]
        else:
            items = [v for v in re.split(r"[,\s]+", value.strip()) if v]
    else:
        items = list(value)
    if not 2 <= len(items) <= 4:
        raise PaletteError(
            f"A palette needs 2 to 4 colors (got {len(items)}). "
            f"Presets: {', '.join(PRESETS)}"
        )
    return [hex_to_rgb(c) for c in items]


def scale(color: RGB, k: float) -> RGB:
    """Multiply a color by k (useful on additive layers: k is brightness)."""
    k = max(0.0, k)
    return tuple(min(255, int(c * k)) for c in color)  # type: ignore[return-value]


def mix(a: RGB, b: RGB, t: float) -> RGB:
    t = min(1.0, max(0.0, t))
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def gradient(colors: list[RGB], t: float) -> RGB:
    """Sample a palette as a continuous gradient, t in [0, 1]."""
    t = min(1.0, max(0.0, t))
    if len(colors) == 1:
        return colors[0]
    pos = t * (len(colors) - 1)
    i = min(int(pos), len(colors) - 2)
    return mix(colors[i], colors[i + 1], pos - i)
