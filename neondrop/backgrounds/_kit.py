"""Shared helpers for the procedural background themes (space, fire, ocean, luxury, anime).

Everything soft is computed at low resolution with numpy, then upscaled once; sharp things
(stars, sparks, bubbles, petals) are drawn at full resolution with ImageDraw.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from neondrop.palette import RGB


def tile_noise(h: int, w: int, feature: float, seed: int = 0, beta: float = 1.6) -> np.ndarray:
    """Seamless (tileable) fractal noise in 0..1, shape (h, w).

    Built by shaping white noise in the frequency domain, so it wraps around on both axes:
    ``feature`` is the size of the biggest blobs in pixels, ``beta`` the roughness
    (higher = smoother, fewer small details).
    """
    rng = np.random.default_rng(seed)
    white = rng.standard_normal((h, w))
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f0 = 1.0 / max(2.0, feature)
    amp = np.where(f > 0, (np.maximum(f, f0) / f0) ** (-beta), 0.0)
    amp *= np.exp(-(f / 0.35) ** 2)  # no pixel-level aliasing
    n = np.real(np.fft.ifft2(np.fft.fft2(white) * amp))
    n = (n - n.mean()) / (n.std() + 1e-9)
    return np.clip(0.5 + 0.2 * n, 0.0, 1.0).astype(np.float32)


def sample(tex: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    """Bilinear, wrapping lookup of a tileable texture on a separable grid.

    ``xs`` (w,) and ``ys`` (h,) are texel coordinates (any float, they wrap); returns (h, w)
    (or (h, w, c) for a (H, W, c) texture). Cheap: 4 gathers, no full coordinate arrays.
    """
    H, W = tex.shape[:2]
    x0 = np.floor(xs)
    y0 = np.floor(ys)
    fx = (xs - x0).astype(np.float32)
    fy = (ys - y0).astype(np.float32)
    x0 = x0.astype(np.int64) % W
    y0 = y0.astype(np.int64) % H
    x1 = (x0 + 1) % W
    y1 = (y0 + 1) % H
    r0 = tex[y0]
    r1 = tex[y1]
    if tex.ndim == 3:
        fx = fx[None, :, None]
        fy = fy[:, None, None]
    else:
        fx = fx[None, :]
        fy = fy[:, None]
    top = r0[:, x0] * (1 - fx) + r0[:, x1] * fx
    bot = r1[:, x0] * (1 - fx) + r1[:, x1] * fx
    return top * (1 - fy) + bot * fy


def sample2d(tex: np.ndarray, xx: np.ndarray, yy: np.ndarray) -> np.ndarray:
    """Bilinear, wrapping lookup at arbitrary 2D coordinates (for domain warping)."""
    H, W = tex.shape[:2]
    x0 = np.floor(xx)
    y0 = np.floor(yy)
    fx = (xx - x0).astype(np.float32)
    fy = (yy - y0).astype(np.float32)
    x0 = x0.astype(np.int64) % W
    y0 = y0.astype(np.int64) % H
    x1 = (x0 + 1) % W
    y1 = (y0 + 1) % H
    a = tex[y0, x0]
    b = tex[y0, x1]
    c = tex[y1, x0]
    d = tex[y1, x1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def col(c: RGB | tuple[float, float, float]) -> np.ndarray:
    return np.asarray(c, dtype=np.float32)


def mixc(a, b, t: float) -> np.ndarray:
    return col(a) * (1 - t) + col(b) * t


def to_image(arr: np.ndarray) -> Image.Image:
    """float RGB array in 0..255 -> PIL image (clipped)."""
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def colorize(v: np.ndarray, c) -> np.ndarray:
    """(h, w) scalar field times an RGB color -> (h, w, 3)."""
    return v[..., None] * col(c)


def grid(w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    """Normalized coordinates: x in 0..1 across, y in 0..h/w down (square pixels)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx / w, yy / w


@lru_cache(maxsize=32)
def soft_sprite(radius: int, hardness: float = 0.0, ring: float = 0.0) -> Image.Image:
    """Grayscale ("L") round sprite of diameter 2*radius+1: a glow, a disc or a bokeh ring.

    hardness 0 = gaussian-like glow, 1 = flat disc with a soft edge; ring > 0 brightens the rim
    (out-of-focus bokeh look).
    """
    r = max(1, int(radius))
    yy, xx = np.mgrid[-r : r + 1, -r : r + 1].astype(np.float32)
    d = np.sqrt(xx * xx + yy * yy) / r
    if hardness <= 0:
        v = np.clip(1 - d, 0, 1) ** 2.2
    else:
        edge = max(0.04, 1 - hardness)
        v = np.clip((1 - d) / edge, 0, 1)
        v = v * (1 - ring + ring * np.clip(d, 0, 1) ** 3 * 1.6)
    return Image.fromarray(np.clip(v * 255, 0, 255).astype(np.uint8), "L")


def stamp(img: Image.Image, sprite: Image.Image, x: float, y: float, color, amount: float = 1.0) -> None:
    """Additively stamp a grayscale sprite tinted by `color` at (x, y) (center) on an RGB image."""
    if amount <= 0.004:
        return
    w, h = sprite.size
    x0, y0 = int(x - w / 2), int(y - h / 2)
    if x0 >= img.width or y0 >= img.height or x0 + w <= 0 or y0 + h <= 0:
        return
    c = tuple(max(0, min(255, int(v * amount))) for v in color)
    region = img.crop((x0, y0, x0 + w, y0 + h))
    tint = Image.new("RGB", (w, h), c)
    from PIL import ImageChops

    region = ImageChops.add(region, ImageChops.multiply(tint, sprite.convert("RGB")))
    img.paste(region, (x0, y0))


def add_arrays(base: np.ndarray, layer: Image.Image) -> np.ndarray:
    return base + np.asarray(layer, dtype=np.float32)


def blur(img: Image.Image, radius: float) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(max(0.5, radius))) if radius > 0.3 else img


class Particles:
    """Structure-of-arrays particle pool: x, y, vx, vy, age, life, size, kind, spin + extras."""

    FIELDS = ("x", "y", "vx", "vy", "age", "life", "size", "seed", "z", "rot", "vrot")

    def __init__(self) -> None:
        for f in self.FIELDS:
            setattr(self, f, np.zeros(0, dtype=np.float32))

    def __len__(self) -> int:
        return len(self.x)

    def spawn(self, **kw: np.ndarray) -> None:
        n = len(next(iter(kw.values())))
        for f in self.FIELDS:
            v = kw.get(f, np.zeros(n, dtype=np.float32))
            setattr(self, f, np.concatenate([getattr(self, f), np.asarray(v, dtype=np.float32)]))

    def keep(self, mask: np.ndarray) -> None:
        for f in self.FIELDS:
            setattr(self, f, getattr(self, f)[mask])


def envelope(age: float, attack: float, decay: float) -> float:
    """0 -> 1 in `attack` seconds, then exponential-ish fall over `decay` seconds."""
    if age < 0:
        return 0.0
    if age < attack:
        return age / attack
    return math.exp(-(age - attack) / decay)


def draw_ctx(img: Image.Image) -> ImageDraw.ImageDraw:
    return ImageDraw.Draw(img)


def upscale(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Fast smooth upscale of a soft low-res image: bilinear to half size, then a cheap 2x."""
    w, h = size
    if img.size == size:
        return img
    if w >= 4 * img.width and w % 2 == 0 and h % 2 == 0:
        return img.resize((w // 2, h // 2), Image.BILINEAR).resize(size, Image.NEAREST)
    return img.resize(size, Image.BILINEAR)


def shift_rows(a: np.ndarray, n: int) -> np.ndarray:
    """Shift an array down by n rows (up if negative) without wrapping (zeros enter)."""
    if n == 0:
        return a
    out = np.zeros_like(a)
    if n > 0:
        out[n:] = a[:-n]
    else:
        out[:n] = a[-n:]
    return out


class Scroller:
    """A tileable texture that can be scrolled by fractional offsets very cheaply.

    The texture is stored tiled 2x2, so a window at any offset is a plain slice (no gather);
    the fractional part is a bilinear blend of 4 slices with constant weights.
    """

    def __init__(self, tex: np.ndarray):
        self.h, self.w = tex.shape[:2]
        self.tiled = np.concatenate([np.concatenate([tex, tex], 1)] * 2, 0).astype(np.float32)

    def view(self, ox: float, oy: float, h: int, w: int) -> np.ndarray:
        """Window of size (h, w) whose top-left corner is at texel (ox, oy) (wraps)."""
        h = min(h, self.h)
        w = min(w, self.w)
        ix, iy = math.floor(ox), math.floor(oy)
        fx, fy = ox - ix, oy - iy
        ix %= self.w
        iy %= self.h
        T = self.tiled
        a = T[iy : iy + h, ix : ix + w]
        b = T[iy : iy + h, ix + 1 : ix + 1 + w]
        c = T[iy + 1 : iy + 1 + h, ix : ix + w]
        d = T[iy + 1 : iy + 1 + h, ix + 1 : ix + 1 + w]
        return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy
