"""Small, fast image effects shared by the styles (Pillow + numpy)."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from neondrop.palette import RGB


def black(size: tuple[int, int]) -> Image.Image:
    return Image.new("RGB", size, (0, 0, 0))


def add(a: Image.Image, b: Image.Image) -> Image.Image:
    """Additive blend (light on light), clipped at white.

    Same result as ImageChops.add, about 2x faster: min(b, 255 - a) + a never overflows uint8.
    """
    if a.mode != "RGB" or b.mode != "RGB":
        return ImageChops.add(a, b)
    av = np.asarray(a)
    out = np.subtract(255, av, dtype=np.uint8)
    np.minimum(np.asarray(b), out, out=out)
    out += av
    return Image.fromarray(out, "RGB")


#: (downscale factor, radius multiplier, weight) of each glow layer: a tight core plus wide halos,
#: like light scattering in a camera lens. The core keeps the classic glow, the halos add depth.
BLOOM_LEVELS = ((4, 1.0, 0.95), (8, 2.5, 0.40), (16, 6.0, 0.25))


def bloom(layer: Image.Image, strength: float = 1.0, radius: float = 24.0) -> Image.Image:
    """Add a soft multi-layer glow around bright pixels.

    Each glow layer is blurred at low resolution (1/4, 1/8, 1/16), which looks the same
    and is much faster, then the layers are stacked from the widest to the tightest.
    """
    if strength <= 0:
        return layer
    w, h = layer.size
    small = layer.reduce(4) if min(w, h) >= 8 else layer.resize((max(1, w // 4), max(1, h // 4)))
    base = small.size
    acc = np.zeros((base[1], base[0], 3), dtype=np.float32)
    for div, mult, weight in BLOOM_LEVELS:
        size = (max(1, w // div), max(1, h // div))
        lvl = small if size == base else small.resize(size, Image.BILINEAR)
        lvl = lvl.filter(ImageFilter.GaussianBlur(max(1.0, radius * mult / div)))
        if size != base:
            lvl = lvl.resize(base, Image.BICUBIC)
        acc += np.asarray(lvl, dtype=np.float32) * weight
    acc *= strength
    glow = Image.fromarray(np.clip(acc, 0, 255).astype(np.uint8), "RGB")
    # smooth upscale to half size, then a cheap 2x: the glow is blurry, the steps are invisible
    glow = glow.resize((max(1, w // 2), max(1, h // 2)), Image.BILINEAR).resize((w, h), Image.NEAREST)
    return add(layer, glow)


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
    if img.mode != "RGB":
        return ImageChops.add(img, Image.new(img.mode, img.size, c))
    # adding a constant is a lookup table per channel: much faster than a full image add
    return img.point([min(255, v + ch) for ch in c for v in range(256)])
