"""Small, fast image effects shared by the styles (Pillow + numpy)."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from neondrop.palette import RGB


def black(size: tuple[int, int]) -> Image.Image:
    return Image.new("RGB", size, (0, 0, 0))


def add(a: Image.Image, b: Image.Image) -> Image.Image:
    """Additive blend (light on light), clipped at white."""
    return ImageChops.add(a, b)


def bloom(layer: Image.Image, strength: float = 1.0, radius: float = 24.0) -> Image.Image:
    """Add a soft glow around bright pixels.

    The blur runs on a quarter-size copy, which looks the same and is ~10x faster.
    """
    if strength <= 0:
        return layer
    w, h = layer.size
    small = layer.resize((max(1, w // 4), max(1, h // 4)), Image.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(max(1.0, radius / 4)))
    glow = small.resize((w, h), Image.BILINEAR)
    if strength != 1.0:
        glow = Image.eval(glow, lambda v: min(255, int(v * strength)))
    return ImageChops.add(layer, glow)


@lru_cache(maxsize=8)
def _radial_mask(size: tuple[int, int], cx: float, cy: float, reach: float) -> np.ndarray:
    """1 at (cx, cy), fading to 0 at `reach` (relative to the image diagonal)."""
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.hypot(xx - cx * w, yy - cy * h) / (np.hypot(w, h) * reach)
    return np.clip(1.0 - d, 0.0, 1.0) ** 2


def radial_gradient(size: tuple[int, int], inner: RGB, outer: RGB = (0, 0, 0),
                    center: tuple[float, float] = (0.5, 0.5), reach: float = 0.6) -> Image.Image:
    """Radial gradient, computed at quarter resolution then upscaled."""
    w, h = size
    small = (max(1, w // 4), max(1, h // 4))
    mask = _radial_mask(small, center[0], center[1], reach)[..., None]
    inner_a = np.array(inner, dtype=np.float32)
    outer_a = np.array(outer, dtype=np.float32)
    img = (outer_a + (inner_a - outer_a) * mask).astype(np.uint8)
    return Image.fromarray(img, "RGB").resize(size, Image.BILINEAR)


@lru_cache(maxsize=4)
def _vignette_mask(size: tuple[int, int], amount: float) -> Image.Image:
    w, h = size
    small = (max(1, w // 8), max(1, h // 8))
    yy, xx = np.mgrid[0 : small[1], 0 : small[0]].astype(np.float32)
    d = np.hypot((xx / small[0] - 0.5) * 1.2, yy / small[1] - 0.5) / 0.75
    mask = np.clip(1.0 - amount * d**2, 0, 1)
    return Image.fromarray((mask * 255).astype(np.uint8), "L").resize(size, Image.BILINEAR).convert("RGB")


def vignette(img: Image.Image, amount: float = 0.6) -> Image.Image:
    return ImageChops.multiply(img, _vignette_mask(img.size, amount))


def value_noise(size: tuple[int, int], octaves: int = 4, seed: int = 0) -> np.ndarray:
    """Tileable-looking smooth noise in 0..1, built by stacking upscaled random grids."""
    rng = np.random.default_rng(seed)
    w, h = size
    acc = np.zeros((h, w), dtype=np.float32)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        cells = (max(2, w // (64 >> o)), max(2, h // (64 >> o)))
        grid = (rng.random((cells[1], cells[0])) * 255).astype(np.uint8)
        layer = np.asarray(Image.fromarray(grid, "L").resize((w, h), Image.BICUBIC), dtype=np.float32) / 255
        acc += layer * amp
        total += amp
        amp *= 0.5
    acc /= total
    return (acc - acc.min()) / max(1e-6, acc.max() - acc.min())


def zoom(img: Image.Image, factor: float) -> Image.Image:
    """Zoom into the center (factor > 1). Used for the "punch" on kicks."""
    if factor <= 1.001:
        return img
    w, h = img.size
    cw, ch = w / factor, h / factor
    box = ((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2)
    return img.resize((w, h), Image.BILINEAR, box=box)


def flash(img: Image.Image, color: tuple[int, int, int], amount: float) -> Image.Image:
    """Add a full-screen flash of `color` scaled by `amount` (0..1)."""
    if amount <= 0.01:
        return img
    c = tuple(min(255, int(v * amount)) for v in color)
    return ImageChops.add(img, Image.new("RGB", img.size, c))
