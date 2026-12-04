"""Glitch: RGB split, sliced scanlines and digital blocks, harder on kicks and drops."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from neondrop.palette import scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, LogoTransform, Style


@register
class Glitch(Style):
    name = "glitch"
    title = "Glitch"
    description = "RGB split, sliced scanlines and digital blocks that tear the frame on kicks and drops."

    bloom_strength = 0.8

    def setup(self) -> None:
        h = self.height
        self.scan = np.ones((h, 1, 1), dtype=np.float32)
        self.scan[::3] = 0.78

    def _intensity(self, ctx: FrameContext) -> float:
        return min(1.0, 0.08 + 0.55 * ctx.kick + 0.9 * ctx.drop + 0.2 * ctx.high)

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        d = ImageDraw.Draw(layer)
        rng = np.random.default_rng(ctx.index * 7919)
        g = self._intensity(ctx)
        # thin neon bars at fixed heights, brightness from the spectrum
        for i in range(12):
            y = self.height * (0.06 + 0.88 * i / 11)
            v = float(ctx.spectrum[i * 2])
            d.line((0, y, self.width, y), fill=scale(self.color(i), 0.08 + 0.35 * v), width=max(1, int(2 * self.s)))
        # random digital blocks
        for _ in range(int(2 + 18 * g)):
            w = rng.integers(20, 260) * self.s
            h = rng.integers(4, 40) * self.s
            x = rng.random() * self.width
            y = rng.random() * self.height
            d.rectangle((x, y, x + w, y + h), fill=scale(self.color(int(rng.integers(0, 4))), 0.3 + 0.7 * g))

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        jitter = (np.random.default_rng(ctx.index).random(2) - 0.5) * 40 * self.s * self._intensity(ctx)
        return LogoTransform(scale=1 + 0.08 * ctx.kick, dx=float(jitter[0]), dy=float(jitter[1]),
                             halo=0.2 + 0.5 * ctx.kick)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        g = self._intensity(ctx)
        a = np.asarray(frame, dtype=np.uint8).copy()
        rng = np.random.default_rng(ctx.index * 104729)

        # RGB split
        shift = int((4 + 34 * g) * self.s)
        a[..., 0] = np.roll(a[..., 0], -shift, axis=1)
        a[..., 2] = np.roll(a[..., 2], shift, axis=1)

        # horizontal slice displacement
        for _ in range(int(1 + 10 * g)):
            y0 = int(rng.integers(0, self.height - 8))
            hgt = int(rng.integers(6, max(8, int(120 * self.s))))
            dx = int((rng.random() - 0.5) * 160 * self.s * g)
            a[y0 : y0 + hgt] = np.roll(a[y0 : y0 + hgt], dx, axis=1)

        # inverted band on drops
        if ctx.drop > 0.5 and rng.random() < 0.5:
            y0 = int(rng.integers(0, self.height // 2))
            a[y0 : y0 + int(self.height * 0.08)] = 255 - a[y0 : y0 + int(self.height * 0.08)]

        a = (a * self.scan).astype(np.uint8)
        return Image.fromarray(a, "RGB")
