"""RGB split: the logo tears into red / green / blue copies on kicks, then snaps back."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from neondrop.logofx import LOGO_FX
from neondrop.logofx._util import Noise1D, shift2d, hit as hit_level
from neondrop.logofx.base import LogoEffect
from neondrop.styles.base import FrameContext


@LOGO_FX.register
class RGBSplit(LogoEffect):
    name = "rgb-split"
    title = "RGB split"
    description = "The logo tears into red, green and blue copies on every kick, then re-converges."

    def setup(self) -> None:
        self.dir_noise = Noise1D(self.seed * 13 + 5)
        self.amp = 0.0
        self.angle = self.rng.uniform(0, 2 * math.pi)

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return img
        if ctx.onset or ctx.is_drop:  # every hit tears in a new direction
            self.angle = self.rng.uniform(-0.6, 0.6) + (0 if self.rng.random() < 0.6 else math.pi / 2)
        hit = hit_level(ctx, 1.3, 1.2) + 0.03 * ctx.bass
        self.amp = max(hit, self.amp * (0.72 ** (ctx.dt * 30)))
        d = self.amp * self.intensity * 24 * self.s
        if d < 0.6:
            return img
        ang = self.angle + 0.5 * self.dir_noise(ctx.t * 3)
        ox, oy = int(round(d * math.cos(ang))), int(round(d * math.sin(ang)))
        pad = max(abs(ox), abs(oy)) + 1
        a = np.asarray(img)
        h, w = a.shape[:2]
        big = np.zeros((h + 2 * pad, w + 2 * pad, 4), dtype=np.uint8)
        big[pad:pad + h, pad:pad + w] = a
        alpha = big[..., 3].astype(np.uint16)
        # premultiplied channels: each output channel comes from exactly one copy
        pm = [(big[..., c].astype(np.uint16) * alpha // 255).astype(np.uint8) for c in range(3)]
        al = big[..., 3]
        r = shift2d(pm[0], ox, oy)
        b = shift2d(pm[2], -ox, -oy)
        ar = shift2d(al, ox, oy)
        ab = shift2d(al, -ox, -oy)
        out_a = np.maximum(np.maximum(ar, ab), al)
        out = np.empty_like(big)
        safe = np.maximum(out_a, 1).astype(np.uint16)
        out[..., 0] = np.minimum(255, r.astype(np.uint16) * 255 // safe)
        out[..., 1] = np.minimum(255, pm[1].astype(np.uint16) * 255 // safe)
        out[..., 2] = np.minimum(255, b.astype(np.uint16) * 255 // safe)
        out[..., 3] = out_a
        return Image.fromarray(out, "RGBA")
