"""Vortex: a spiral galaxy pulled into the logo that blows apart on the drop."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from neondrop import fx
from neondrop.palette import scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, LogoTransform, Style


@register
class Vortex(Style):
    name = "vortex"
    title = "Vortex"
    description = "A spiral galaxy gets sucked into the logo, spins faster with the energy and explodes on the drop."

    n = 1400
    arms = 4
    bloom_strength = 1.4

    def setup(self) -> None:
        self.r_min = self.logo_radius * 0.9
        self.r_max = math.hypot(self.width, self.height) * 0.55
        self.r = self.rng.uniform(self.r_min, self.r_max, self.n).astype(np.float32)
        arm = self.rng.integers(0, self.arms, self.n)
        # particles sit on logarithmic spiral arms, with some scatter
        self.a = (arm * math.tau / self.arms + np.log(self.r / self.r_min) * 1.6
                  + self.rng.normal(0, 0.18, self.n)).astype(np.float32)
        self.cidx = arm % len(self.palette)
        self.size_ = self.rng.uniform(1.5, 4.5, self.n).astype(np.float32)

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        old_r, old_a = self.r.copy(), self.a.copy()
        spin = (0.6 + 1.6 * ctx.energy + 2.5 * ctx.drop) * ctx.dt
        self.a += spin * (self.r_min / self.r) ** 0.5 * 3.0
        # pulled in normally, blown outward right after a drop
        pull = (0.08 + 0.25 * ctx.energy) * self.r * ctx.dt
        push = 3.5 * ctx.drop**2 * self.r * ctx.dt
        self.r += push - pull
        inside = self.r < self.r_min
        if inside.any():  # reborn at the edge
            self.r[inside] = self.r_max * self.rng.uniform(0.8, 1.0, int(inside.sum()))
            old_r[inside] = self.r[inside]
            old_a[inside] = self.a[inside]
        far = self.r > self.r_max * 1.3
        self.r[far] = self.rng.uniform(self.r_min, self.r_max, int(far.sum()))
        old_r[far] = self.r[far]

        x0 = self.cx + np.cos(old_a) * old_r
        y0 = self.cy + np.sin(old_a) * old_r
        x1 = self.cx + np.cos(self.a) * self.r
        y1 = self.cy + np.sin(self.a) * self.r
        closeness = 1 - (self.r - self.r_min) / (self.r_max - self.r_min)
        d = ImageDraw.Draw(layer)
        boost = 0.5 + 0.6 * ctx.energy + 0.6 * ctx.kick
        for i in range(self.n):
            c = float(np.clip(closeness[i], 0, 1))
            color = scale(self.color(int(self.cidx[i])), boost * (0.3 + 0.9 * c))
            d.line((float(x0[i]), float(y0[i]), float(x1[i]), float(y1[i])), fill=color,
                   width=max(1, int(self.size_[i] * self.s * (0.6 + c))))

        # accretion ring hugging the logo
        r = self.r_min * (1.02 + 0.06 * ctx.kick)
        d.ellipse((self.cx - r, self.cy - r, self.cx + r, self.cy + r),
                  outline=scale(self.color(1), 0.6 + 0.8 * ctx.kick), width=max(2, int(6 * self.s)))

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        return LogoTransform(scale=1 + 0.1 * ctx.kick + 0.12 * ctx.drop, angle=4 * math.sin(ctx.t * 2) * ctx.hype,
                             halo=0.5 + 0.7 * ctx.kick)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        return fx.zoom(frame, 1 + 0.03 * ctx.kick + 0.06 * ctx.drop)
