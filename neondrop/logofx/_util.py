"""Small helpers shared by the logo effects (not an effect: the registry skips ``_`` modules)."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image


class Noise1D:
    """Smooth 1D value noise in -1..1 (cubic interpolation of a random table)."""

    def __init__(self, seed: int, n: int = 512):
        self.table = np.random.default_rng(seed).uniform(-1, 1, n)
        self.n = n

    def __call__(self, x: float) -> float:
        i = math.floor(x)
        f = x - i
        a = self.table[i % self.n]
        b = self.table[(i + 1) % self.n]
        u = f * f * (3 - 2 * f)
        return float(a + (b - a) * u)


def pad_centered(img: Image.Image, px: int, py: int | None = None) -> Image.Image:
    """Grow an RGBA image by the same amount on both sides (keeps the logo centered)."""
    py = px if py is None else py
    if px <= 0 and py <= 0:
        return img
    out = Image.new("RGBA", (img.width + 2 * px, img.height + 2 * py), (0, 0, 0, 0))
    out.paste(img, (px, py))
    return out


def shift2d(a: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """Shift an array by (dx, dy) pixels, filling with zeros (no wrap-around)."""
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    if abs(dx) >= w or abs(dy) >= h:
        return out
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = a[ys, xs]
    return out


def add_rgb_at(frame: Image.Image, layer: Image.Image, x: int, y: int) -> Image.Image:
    """Additively blend an RGB `layer` onto `frame` with its top-left corner at (x, y), clipped."""
    fw, fh = frame.size
    lw, lh = layer.size
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(fw, x + lw), min(fh, y + lh)
    if x1 <= x0 or y1 <= y0:
        return frame
    if (x0, y0, x1, y1) != (x, y, x + lw, y + lh):
        layer = layer.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    region = np.asarray(frame.crop((x0, y0, x1, y1)))
    lay = np.asarray(layer)
    out = np.subtract(255, region, dtype=np.uint8)
    np.minimum(lay, out, out=out)
    out += region
    frame.paste(Image.fromarray(out, "RGB"), (x0, y0))
    return frame


def colorize(alpha: Image.Image, color: tuple[int, int, int], gain: float = 1.0) -> Image.Image:
    """RGB image = color * alpha * gain (a glowing silhouette)."""
    lut = [min(255, int(v * gain * c / 255)) for c in color for v in range(256)]
    return Image.merge("RGB", (alpha, alpha, alpha)).point(lut)


def ease_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def hit(ctx, kick_pow: float = 1.3, drop_w: float = 1.2) -> float:
    """Bass "hit" level: spikes on kicks (harder during the drop) and right on the drop.

    ``ctx.drop`` decays slowly (seconds), so it is sharpened: only the first ~0.3 s after
    the drop count as a hit; later it just makes the kicks hit harder.
    """
    return ctx.kick ** kick_pow * (1 + 0.6 * ctx.drop) + drop_w * ctx.drop ** 8
