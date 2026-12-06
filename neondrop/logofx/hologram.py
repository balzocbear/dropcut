"""Hologram: the logo becomes a flickering sci-fi projection: tint, scanlines, glitch lines."""

from __future__ import annotations

import numpy as np
from PIL import Image

from neondrop.logofx import LOGO_FX
from neondrop.logofx._util import hit as hit_level
from neondrop.logofx.base import LogoEffect
from neondrop.palette import mix
from neondrop.styles.base import FrameContext


@LOGO_FX.register
class Hologram(LogoEffect):
    name = "hologram"
    title = "Hologram"
    description = "Sci-fi projection: tinted, scanlined and flickering, glitching harder on kicks."

    def setup(self) -> None:
        # a cool palette color reads best as a hologram: pick the one closest to cyan
        def coolness(c):
            return c[1] + c[2] - 1.2 * c[0]

        self.tint = np.array(mix(max(self.palette, key=coolness), (255, 255, 255), 0.18), dtype=np.float32)
        self.tint2 = np.array(min(self.palette, key=coolness), dtype=np.float32)
        self.amp = 0.0

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return img
        k_int = min(1.0, self.intensity)
        hit = hit_level(ctx, 1.2, 1.2)
        self.amp = max(hit, self.amp * (0.7 ** (ctx.dt * 30)))
        g = self.amp * self.intensity
        a = np.asarray(img)
        h, w = a.shape[:2]
        # every row gets one color: tint drift x scanlines x sweeping band (cheap, per row)
        rows = np.arange(h, dtype=np.float32)
        drift = (0.5 + 0.5 * np.sin(rows / max(1, h) * 5.0 - ctx.t * 1.7))[:, None]
        rowcol = self.tint * (1 - 0.35 * drift) + self.tint2 * (0.35 * drift)
        period = max(2.0, 7.5 * self.s)
        scan = 0.5 + 0.5 * np.cos((rows + ctx.t * 60 * self.s) * (2 * np.pi / period))
        lines = 1 - (0.45 + 0.2 * min(1.5, g)) * scan ** 3
        band_pos = (1 - (ctx.t * 0.45) % 1.3) * h
        band = 1 + 0.6 * np.exp(-((rows - band_pos) / (0.05 * h)) ** 2)
        rowcol = rowcol * (lines * band)[:, None] / 255.0
        # brightness of the logo -> hologram color
        lum = np.asarray(img.convert("L"), dtype=np.float32)
        lum *= 0.95
        lum += 0.25 * 255
        rgb = lum[..., None] * rowcol[:, None, :]
        if k_int < 1:
            rgb *= k_int
            rgb += a[..., :3].astype(np.float32) * (1 - k_int)
        # flicker: steady-ish between hits, stuttering on kicks
        r = self.rng.random()
        flick = 1 - k_int * (0.08 * r + (0.45 * r if r < 0.25 * min(1.5, g) else 0))
        amul = (1 - 0.18 * k_int) * flick
        alpha = a[..., 3]
        # thin glitch lines: rows that jump sideways and light up, more on kicks
        n_lines = int(self.rng.poisson(0.6 + 5 * g))
        if n_lines:
            alpha = alpha.copy()
            for _ in range(n_lines):
                y0 = int(self.rng.integers(0, h))
                lh = max(1, int(self.s * self.rng.integers(1, 5) * 1.5))
                dx = int(self.rng.normal(0, 0.06 + 0.06 * g) * w)
                rgb[y0:y0 + lh] = np.roll(rgb[y0:y0 + lh], dx, axis=1) * 1.6
                alpha[y0:y0 + lh] = np.roll(alpha[y0:y0 + lh], dx, axis=1)
        out = np.empty_like(a)
        np.clip(rgb, 0, 255, out=rgb)
        out[..., :3] = rgb
        out[..., 3] = (alpha * amul).astype(np.uint8)
        return Image.fromarray(out, "RGBA")
