"""Hyperdrive: warp-speed starfield that jumps to lightspeed on the drop."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from neondrop import fx
from neondrop.palette import mix, scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, LogoTransform, Style


@register
class Hyperdrive(Style):
    name = "hyperdrive"
    title = "Hyperdrive"
    description = "Warp-speed starfield that punches on every kick and jumps to lightspeed on the drop."

    n_stars = 700
    bloom_strength = 1.3
    bloom_radius = 18.0

    def setup(self) -> None:
        n = self.n_stars
        self.x = self.rng.uniform(-1, 1, n).astype(np.float32)
        self.y = self.rng.uniform(-1, 1, n).astype(np.float32)
        self.z = self.rng.uniform(0.05, 1, n).astype(np.float32)
        self.c = self.rng.integers(0, len(self.palette), n)

    def _project(self, z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        f = self.width * 0.35
        return self.cx + self.x / z * f, self.cy + self.y / z * f

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        speed = 0.25 + 1.2 * ctx.energy + 1.5 * ctx.kick + 6.0 * ctx.drop
        old_z = self.z.copy()
        self.z -= speed * ctx.dt
        # stars that passed the camera respawn far away
        dead = self.z < 0.02
        if dead.any():
            k = int(dead.sum())
            self.x[dead] = self.rng.uniform(-1, 1, k)
            self.y[dead] = self.rng.uniform(-1, 1, k)
            self.z[dead] = 1.0
            old_z[dead] = 1.0
        # slow roll of the whole field
        cs, sn = math.cos(0.002 + 0.01 * ctx.hype), math.sin(0.002 + 0.01 * ctx.hype)
        self.x, self.y = self.x * cs - self.y * sn, self.x * sn + self.y * cs

        trail = 1.0 + 3.0 * ctx.drop + 1.0 * ctx.kick  # longer streaks when faster
        x0, y0 = self._project(np.minimum(1.0, self.z + (old_z - self.z) * trail))
        x1, y1 = self._project(self.z)
        d = ImageDraw.Draw(layer)
        white = (255, 255, 255)
        for i in range(self.n_stars):
            near = 1.0 - float(self.z[i])
            color = scale(mix(self.color(int(self.c[i])), white, 0.3 + 0.5 * ctx.drop), 0.3 + 1.1 * near)
            width = max(1, int((1 + 5 * near**2) * self.s))
            d.line((float(x0[i]), float(y0[i]), float(x1[i]), float(y1[i])), fill=color, width=width)

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        return LogoTransform(scale=1 + 0.12 * ctx.kick + 0.1 * ctx.drop, halo=0.4 + 0.6 * ctx.kick + 0.8 * ctx.drop)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        frame = fx.zoom(frame, 1 + 0.035 * ctx.kick + 0.05 * ctx.drop)
        return fx.flash(frame, mix(self.color(1), (255, 255, 255), 0.7), max(0.0, ctx.drop - 0.7) * 2.5)
