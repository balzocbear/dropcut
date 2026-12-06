"""Final "finishing" pass applied to every frame, like a colorist would.

It runs once per frame at the output resolution, after the style and the logo:

* saturation boost, so neon colors survive TikTok's re-encoding
* a soft S-curve for contrast (deep blacks, punchy highlights)
* chromatic aberration (red/blue split) that kicks with the bass
* fine film grain, which also hides color banding; pure black stays clean

Everything uses Pillow's C routines on 8-bit images, so it costs a few ms per frame.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageChops, ImageEnhance

from neondrop.styles.base import FrameContext


def _tone_lut(contrast: float) -> list[int]:
    """256-entry S-curve: a blend between identity and smoothstep."""
    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    smooth = x * x * (3 - 2 * x)
    y = x + (smooth - x) * contrast
    lut = np.clip(y * 255 + 0.5, 0, 255).astype(np.uint8).tolist()
    return lut * 3  # same curve on R, G and B


class Finisher:
    """Color grade + lens effects. Create once per render, call `apply` per frame."""

    def __init__(self, size: tuple[int, int], seed: int = 0, saturation: float = 1.15,
                 contrast: float = 0.22, grain: float = 14.0, aberration: float = 1.0, grain_tiles: int = 4):
        self.width, self.height = size
        self.s = self.width / 1080.0
        self.saturation = saturation
        self.lut = _tone_lut(contrast)
        self.aberration = aberration
        rng = np.random.default_rng(seed + 1)
        # Grain tiles centered on mid-grey, blended with "soft light": mid-grey changes nothing,
        # and black stays black, so dark backgrounds don't get grey speckles.
        self.grain = []
        for _ in range(grain_tiles if grain > 0 else 0):
            n = np.clip(128 + rng.standard_normal((self.height, self.width), dtype=np.float32) * grain, 0, 255)
            self.grain.append(Image.fromarray(n.astype(np.uint8), "L").convert("RGB"))

    def apply(self, frame: Image.Image, ctx: FrameContext) -> Image.Image:
        if self.saturation != 1.0:
            frame = ImageEnhance.Color(frame).enhance(self.saturation)
        frame = frame.point(self.lut)

        # red/blue split: always a hint of it, much more on kicks and drops
        # (kept small: a few px is "lens", more turns every thin line into a rainbow)
        k = int(round((0.6 + 1.2 * ctx.kick + 1.2 * ctx.drop) * self.s * self.aberration))
        if 0 < k < self.width // 8:
            a = np.array(frame)  # writable copy
            a[:, k:, 0] = a[:, :-k, 0]
            a[:, :-k, 2] = a[:, k:, 2]
            frame = Image.fromarray(a, "RGB")

        if self.grain:
            frame = ImageChops.soft_light(frame, self.grain[ctx.index % len(self.grain)])
        return frame
