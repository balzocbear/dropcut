"""Tilt 3D: the logo rocks in perspective with the beat and snaps to a new angle on kicks."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from neondrop.logofx import LOGO_FX
from neondrop.logofx.base import LogoEffect
from neondrop.styles.base import FrameContext


def perspective_coeffs(dst: list[tuple[float, float]], src: list[tuple[float, float]]) -> list[float]:
    """Coefficients for Image.transform(PERSPECTIVE): maps output points `dst` to input points `src`."""
    m = []
    rhs = []
    for (x, y), (u, v) in zip(dst, src):
        m.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        m.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        rhs += [u, v]
    return np.linalg.solve(np.array(m, dtype=np.float64), np.array(rhs, dtype=np.float64)).tolist()


@LOGO_FX.register
class Tilt3D(LogoEffect):
    name = "tilt-3d"
    title = "Tilt 3D"
    description = "Pseudo-3D perspective: the logo rocks with the beat and snaps to a new angle on kicks."

    def setup(self) -> None:
        # two damped springs (rotation around the x and y axes, in radians)
        self.rx = self.ry = 0.0
        self.vx = self.vy = 0.0
        self.sign = 1.0

    def _step(self, ctx: FrameContext) -> None:
        bpm = ctx.tempo if ctx.tempo and ctx.tempo > 30 else 120.0
        beat_t = ctx.t * bpm / 60.0
        k_int = self.intensity
        # slow rocking: one sway every two beats, a nod every four
        base_y = 0.22 * math.sin(math.pi * beat_t) * (0.5 + 0.5 * min(1.0, ctx.energy * 1.5))
        base_x = 0.12 * math.sin(math.pi * beat_t / 2 + 0.7)
        if ctx.onset or ctx.is_drop:
            self.sign = -self.sign
            punch = (0.75 + 0.35 * ctx.drop) * (1.5 if ctx.is_drop else 1.0)
            self.vy += self.sign * 9.0 * punch
            self.vx += float(self.rng.uniform(-1, 1)) * 6.0 * punch
        # springs pulled toward the slow rocking
        dt = ctx.dt
        for _ in range(2):  # two sub-steps keep the spring stable at low fps
            h = dt / 2
            ax = -90.0 * (self.rx - base_x) - 9.0 * self.vx
            ay = -90.0 * (self.ry - base_y) - 9.0 * self.vy
            self.vx += ax * h
            self.vy += ay * h
            self.rx += self.vx * h
            self.ry += self.vy * h
        lim = 0.7
        self.rx = max(-lim, min(lim, self.rx))
        self.ry = max(-lim, min(lim, self.ry))
        self._ax = self.rx * k_int
        self._ay = self.ry * k_int

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return img
        self._step(ctx)
        ax, ay = max(-1.2, min(1.2, self._ax)), max(-1.2, min(1.2, self._ay))
        if abs(ax) < 0.004 and abs(ay) < 0.004:
            return img
        w, h = img.size
        hw, hh = w / 2, h / 2
        f = 1.6 * max(w, h)  # camera distance: moderate, punchy perspective
        cx, sx = math.cos(ax), math.sin(ax)
        cy, sy = math.cos(ay), math.sin(ay)
        corners = [(-hw, -hh), (-hw, hh), (hw, hh), (hw, -hh)]
        proj = []
        for x, y in corners:
            # rotate around y (left/right), then x (up/down)
            x1, z1 = x * cy, -x * sy
            y2, z2 = y * cx - z1 * sx, y * sx + z1 * cx
            k = f / (f + z2)
            proj.append((x1 * k, y2 * k))
        ex = max(abs(p[0]) for p in proj)
        ey = max(abs(p[1]) for p in proj)
        W, H = int(math.ceil(2 * ex)) + 2, int(math.ceil(2 * ey)) + 2
        dst = [(p[0] + W / 2, p[1] + H / 2) for p in proj]
        src = [(0, 0), (0, h), (w, h), (w, 0)]
        out = img.transform((W, H), Image.PERSPECTIVE, perspective_coeffs(dst, src), Image.BILINEAR)
        # light: the face turning away from the camera gets a touch darker
        shade = 1.0 - 0.12 * min(1.0, abs(ay) + 0.5 * abs(ax))
        if shade < 0.995:  # one lookup table: RGB darker, alpha untouched
            lut = [int(v * shade) for v in range(256)] * 3 + list(range(256))
            out = out.point(lut)
        return out
