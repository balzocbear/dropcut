"""Wobble: liquid / jelly waves running through the logo, their amplitude riding the bass."""

from __future__ import annotations

import math

from PIL import Image

from neondrop.logofx import LOGO_FX
from neondrop.logofx._util import pad_centered, hit as hit_level
from neondrop.logofx.base import LogoEffect
from neondrop.styles.base import FrameContext

GRID = 14  # mesh cells per side: smooth enough, and Pillow's MESH transform is fast


@LOGO_FX.register
class Wobble(LogoEffect):
    name = "wobble"
    title = "Wobble"
    description = "Liquid jelly waves through the logo; they swell with the bass and splash on kicks."

    def setup(self) -> None:
        self.amp = 0.0
        self.phase = 0.0

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return img
        target = 0.18 * ctx.bass + 0.9 * hit_level(ctx, 1.4, 1.3)
        # jelly: fast attack, slower wobbly release
        k = 1.0 if target > self.amp else 1 - 0.85 ** (ctx.dt * 30)
        self.amp += (target - self.amp) * k
        self.phase += ctx.dt * (5.0 + 6.0 * ctx.energy + 6.0 * ctx.drop)
        w, h = img.size
        a = self.amp * self.intensity * 0.055 * max(w, h)
        if a < 0.5:
            return img
        pad = int(a) + 2
        src = pad_centered(img, pad)
        W, H = src.size
        ph = self.phase
        lam_x, lam_y = 0.55 * H, 0.65 * W  # wavelengths: about two waves across the logo

        def disp(x: float, y: float) -> tuple[float, float]:
            # sample position for output point (x, y); edges of the canvas stay put
            ex = math.sin(math.pi * min(1.0, max(0.0, x / W)))
            ey = math.sin(math.pi * min(1.0, max(0.0, y / H)))
            fade = (ex * ey) ** 0.35
            ox = a * math.sin(2 * math.pi * y / lam_x + ph) + 0.35 * a * math.sin(2 * math.pi * y / (lam_x * 0.43) - 1.7 * ph)
            oy = 0.8 * a * math.sin(2 * math.pi * x / lam_y + 1.3 * ph + 1.0)
            return x + ox * fade, y + oy * fade

        xs = [W * i / GRID for i in range(GRID + 1)]
        ys = [H * j / GRID for j in range(GRID + 1)]
        pts = [[disp(x, y) for x in xs] for y in ys]
        mesh = []
        for j in range(GRID):
            for i in range(GRID):
                box = (int(xs[i]), int(ys[j]), int(xs[i + 1]), int(ys[j + 1]))
                p00, p10 = pts[j][i], pts[j][i + 1]
                p01, p11 = pts[j + 1][i], pts[j + 1][i + 1]
                # quad: upper-left, lower-left, lower-right, upper-right
                mesh.append((box, (*p00, *p01, *p11, *p10)))
        return src.transform(src.size, Image.MESH, mesh, Image.BILINEAR)
