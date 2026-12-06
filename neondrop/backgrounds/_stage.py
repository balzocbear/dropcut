"""Helpers shared by the manga, sport, cyber and club backgrounds (not a theme itself).

They follow the same recipe to stay fast at 1620x2880:

* soft things (haze, glows, beams) are computed in numpy at 1/4 or 1/8 resolution,
* the backdrop is assembled at 1/2 resolution, then blown up 2x with NEAREST
  (the content is soft, the 2x steps disappear in the final downscale),
* sharp things (lines, silhouettes, particles) are drawn with ImageDraw at full size.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image


def smoothstep(e0: float, e1: float, x):
    t = np.clip((np.asarray(x, dtype=np.float32) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def to_img(arr: np.ndarray) -> Image.Image:
    """float or uint8 HxWx3 array -> RGB image (clipped)."""
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def col(c, k: float = 1.0) -> np.ndarray:
    return np.array(c, dtype=np.float32) * k


def tint(c, k: float) -> tuple[int, int, int]:
    return tuple(int(max(0, min(255, v * k))) for v in c)  # type: ignore[return-value]


def lighten(c, t: float) -> tuple[int, int, int]:
    """Mix a color towards white."""
    return tuple(int(v + (255 - v) * t) for v in c)  # type: ignore[return-value]


def vivid(palette) -> tuple[int, int, int]:
    """The most saturated color of the palette (the 'accent')."""
    def sat(c):
        mx, mn = max(c), min(c)
        return (mx - mn) / max(1, mx) + mx / 2550
    return max(palette, key=sat)


class KickTrigger:
    """Turns the kick envelope into discrete events (one True per kick)."""

    def __init__(self, threshold: float = 0.5):
        self.threshold = threshold
        self.prev = 0.0
        self.count = 0

    def __call__(self, kick: float) -> bool:
        hit = kick >= self.threshold and kick > self.prev + 0.12
        self.prev = kick
        if hit:
            self.count += 1
        return hit


class DropClock:
    """Seconds since the last drop (a large number before the first drop)."""

    def __init__(self):
        self.t_drop = -1e9

    def __call__(self, ctx) -> float:
        if ctx.is_drop:
            self.t_drop = ctx.t
        return ctx.t - self.t_drop


def polar_grid(shape: tuple[int, int], origin: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    """Angle (radians, 0 = straight down, + towards +x) and distance of every cell of a
    (h, w) grid, seen from `origin` (x, y in grid cells)."""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dx, dy = xx - origin[0], yy - origin[1]
    return np.arctan2(dx, dy).astype(np.float32), np.hypot(dx, dy).astype(np.float32)


def cone(angle: np.ndarray, dist: np.ndarray, aim: float, width: float, length: float,
         falloff: float = 1.3) -> np.ndarray:
    """Soft light cone: 1 on its axis, gaussian across, fading with distance."""
    d = angle - aim
    d = (d + math.pi) % (2 * math.pi) - math.pi
    core = np.exp(-(d * (1.0 / width)) ** 2)
    return core * np.clip(1.0 - dist * (1.0 / length), 0.0, 1.0) ** falloff


def rotate_points(points, ang: float, cx: float, cy: float):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in points]


def tile_crop(tex: np.ndarray, x: float, y: float, h: int, w: int) -> np.ndarray:
    """A (h, w) window of a bigger texture, sliding with (x, y) (a plain slice: no copy)."""
    th, tw = tex.shape[:2]
    x0 = int(x) % max(1, tw - w + 1)
    y0 = int(y) % max(1, th - h + 1)
    return tex[y0:y0 + h, x0:x0 + w]


def rect(d, box, fill) -> None:
    """ImageDraw rectangle that tolerates boxes collapsed by tiny frame sizes."""
    x0, y0, x1, y1 = box
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    d.rectangle((x0, y0, x1, y1), fill=fill)
