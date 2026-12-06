"""Shared helpers for the screen effects (not an effect itself: the leading underscore
keeps it out of the auto-discovery)."""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops

from neondrop.analysis import Features
from neondrop.palette import RGB

INF = float("inf")


def since(times: np.ndarray, t: float, lead: float = 0.0) -> tuple[float, int]:
    """(seconds since the last event at or before `t + lead`, its index), or (inf, -1).

    `lead` (usually half a frame) lets an event that lands between two frames start on the
    frame where ``ctx.onset`` is True; the elapsed time is clamped to >= 0.
    """
    if len(times) == 0:
        return INF, -1
    k = int(np.searchsorted(times, t + lead + 1e-9, side="right")) - 1
    if k < 0:
        return INF, -1
    return max(0.0, t - float(times[k])), k


def kick_strengths(features: Features) -> np.ndarray:
    """0..1 strength of every kick (how loud the low end is when it lands)."""
    times = np.asarray(features.kick_times, dtype=float)
    if len(times) == 0:
        return np.zeros(0, dtype=np.float32)
    n = features.n_frames
    out = np.empty(len(times), dtype=np.float32)
    for j, t in enumerate(times):
        i = min(n - 1, max(0, int(round(t * features.fps))))
        lo, hi = i, min(n, i + 3)  # the envelope peaks a frame or two after the onset
        out[j] = 0.6 * float(features.bass[lo:hi].max()) + 0.4 * float(features.energy[lo:hi].max())
    return np.clip(out, 0.0, 1.0)


def drop_frames(features: Features) -> list[int]:
    return [int(round(t * features.fps)) for t in features.drop_times]


def smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return float(x >= e1)
    v = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return v * v * (3 - 2 * v)


def gain_lut(gain: float) -> list[int]:
    """Point LUT multiplying every channel by `gain` (clipped)."""
    return [min(255, int(v * gain + 0.5)) for v in range(256)] * 3


def tint_lut(color: RGB, gain: float = 1.0) -> list[int]:
    """Point LUT for an L/grey image turned RGB: v -> v * color / 255 * gain."""
    lut = []
    for c in color:
        k = c / 255.0 * gain
        lut += [min(255, int(v * k + 0.5)) for v in range(256)]
    return lut


def mix(a: RGB, b: RGB, t: float) -> RGB:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))  # type: ignore[return-value]


def warmest(palette: list[RGB]) -> RGB:
    """The palette color closest to a warm orange (for leaks and burns)."""
    def score(c: RGB) -> float:
        r, g, b = c
        return r * 1.0 + g * 0.35 - b * 0.8
    return max(palette, key=score)


@lru_cache(maxsize=32)
def ramp_lut(stops: tuple) -> list[int]:
    pos = np.array([p for p, _ in stops], dtype=np.float32)
    cols = np.array([c for _, c in stops], dtype=np.float32)
    x = np.linspace(0, 1, 256, dtype=np.float32)
    out = []
    for ch in range(3):
        out += np.clip(np.interp(x, pos, cols[:, ch]) + 0.5, 0, 255).astype(np.uint8).tolist()
    return out


def cover_scale(w: int, h: int, angle_deg: float, dx: float, dy: float) -> float:
    """Zoom needed so a frame rotated by `angle` and shifted by (dx, dy) leaves no border."""
    a = abs(math.radians(angle_deg))
    c, s = math.cos(a), math.sin(a)
    # the rotated, shifted view must fit inside the source rectangle
    kx = (w * c + h * s + 2 * abs(dx)) / w
    ky = (w * s + h * c + 2 * abs(dy)) / h
    return max(1.0, kx, ky) * 1.004  # a hair more: no 1-px border from rounding


def reduce_to(img: Image.Image, factor: int) -> Image.Image:
    """Fast box downscale that also works on tiny test frames."""
    w, h = img.size
    factor = max(1, min(factor, w // 4 or 1, h // 4 or 1))
    return img.reduce(factor) if factor > 1 else img.copy()


def upscale(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Smooth upscale of a soft low-res layer: bilinear to half size, then a cheap 2x.

    About 2x faster than one bilinear resize to full size; on blurry content the
    final nearest-neighbour step is invisible.
    """
    w, h = size
    if img.width * 2 >= w:
        return img.resize(size, Image.BILINEAR)
    half = img.resize((max(1, (w + 1) // 2), max(1, (h + 1) // 2)), Image.BILINEAR)
    out = half.resize((half.width * 2, half.height * 2), Image.NEAREST)
    return out if out.size == size else out.crop((0, 0, w, h))


def light_bbox(light: Image.Image, floor: int = 1) -> tuple[int, int, int, int] | None:
    """Bounding box of the pixels of a light layer brighter than `floor` (None if dark)."""
    probe = light.convert("L") if light.mode != "L" else light
    return probe.point(lambda v, f=floor: 255 if v > f else 0).getbbox()


def add_light(frame: Image.Image, light: Image.Image, mode: str = "screen",
              bbox: tuple[int, int, int, int] | None = None, inplace: bool = False) -> Image.Image:
    """Blend a low-resolution light layer onto the frame, only where it has light.

    The light is upscaled region by region, so a flare that covers a fifth of the
    screen costs a fifth of a full-frame blend. ``mode`` is "screen" (soft, never
    clips) or "add" (hot, burns to white). ``inplace=True`` pastes into `frame` itself
    (only for a frame the effect already copied: never mutate the frame it was given).
    """
    if bbox is None:
        bbox = light_bbox(light)
    if bbox is None:
        return frame
    W, H = frame.size
    kx, ky = W / light.width, H / light.height
    x0, y0 = int(bbox[0] * kx), int(bbox[1] * ky)
    x1, y1 = min(W, int(math.ceil(bbox[2] * kx))), min(H, int(math.ceil(bbox[3] * ky)))
    if x1 <= x0 or y1 <= y0:
        return frame
    rw, rh = x1 - x0, y1 - y0
    box = (x0 / kx, y0 / ky, x1 / kx, y1 / ky)
    if rw * rh > 200_000 and kx >= 3:
        # big soft area: bilinear to half size, then a cheap 2x (invisible on soft light)
        half = light.resize(((rw + 1) // 2, (rh + 1) // 2), Image.BILINEAR, box=box)
        region = half.resize((half.width * 2, half.height * 2), Image.NEAREST)
        if region.size != (rw, rh):
            region = region.crop((0, 0, rw, rh))
    else:
        region = light.resize((rw, rh), Image.BILINEAR, box=box)
    base = frame.crop((x0, y0, x1, y1))
    blended = ImageChops.screen(base, region) if mode == "screen" else ImageChops.add(base, region)
    out = frame if inplace else frame.copy()
    out.paste(blended, (x0, y0))
    return out
