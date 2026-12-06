"""Camera shake: the whole frame jolts on kicks and quakes on the drop, with a hint of
rotation. The frame is zoomed in just enough that no black border ever shows."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import cover_scale, drop_frames, kick_strengths, since
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext

MIN_ANGLE = 0.35  # degrees: below this the (costly) rotation is skipped, nobody sees it


@SCREEN_FX.register
class CameraShake(ScreenEffect):
    name = "camera-shake"
    title = "Camera shake"
    description = "Whole-frame jolt with a slight tilt on kicks, a real quake on the drop."

    def setup(self) -> None:
        self.kick_times = np.asarray(self.features.kick_times, dtype=float)
        self.kick_power = kick_strengths(self.features)
        self.drop_times = np.asarray([d / self.features.fps for d in drop_frames(self.features)])

    def offsets(self, ctx: FrameContext) -> tuple[float, float, float, float]:
        """(dx, dy, angle, zoom) of the camera for this frame, deterministic.

        The zoom follows the shake envelope (not the instant offset), so it reads as a
        smooth punch-in that relaxes, instead of a jittery breathing."""
        dt, k = since(self.kick_times, ctx.t, 0.5 * ctx.dt)
        kick, phase = 0.0, 0.0
        if k >= 0 and dt < 0.5:
            kick = math.exp(-dt / 0.09) * (0.4 + 0.6 * float(self.kick_power[k]))
            phase = dt
        ddt, dk = since(self.drop_times, ctx.t, 0.5 * ctx.dt)
        drop = math.exp(-ddt / 0.35) if dk >= 0 and ddt < 2.5 else 0.0
        env = kick + 2.2 * drop
        amp = 20.0 * self.s * self.intensity * env
        if amp < 1.0 * self.s:
            return 0.0, 0.0, 0.0, 1.0
        rng = np.random.default_rng(self.seed * 1000003 + ctx.index)
        nx, ny, na = np.clip(rng.standard_normal(3), -1.6, 1.6)
        # a damped "thump" (each hit pushes the camera, then it springs back) plus jitter
        hit = k if kick >= 2.2 * drop else 10_000 + dk
        hrng = np.random.default_rng(abs(self.seed * 7 + hit))
        a0 = hrng.random() * 2 * math.pi
        osc_t = phase if kick >= 2.2 * drop else ddt
        spring = math.cos(2 * math.pi * 7.0 * osc_t)
        dx = amp * (0.75 * math.cos(a0) * spring + 0.45 * nx)
        dy = amp * (0.75 * math.sin(a0) * spring + 0.45 * ny)
        angle = 0.9 * self.intensity * env * (0.6 * spring * (1 if hrng.random() < 0.5 else -1) + 0.4 * na)
        angle = max(-4.0, min(4.0, angle))
        w, h = self.size
        bound = amp * (0.75 + 0.45 * 1.6)  # largest |dx| / |dy| this envelope can give
        max_angle = min(4.0, 0.9 * self.intensity * env * (0.6 + 0.4 * 1.6))
        zoom = cover_scale(w, h, max_angle if abs(angle) >= MIN_ANGLE else 0.0, bound, bound)
        return dx, dy, angle, zoom

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return frame
        dx, dy, angle, z = self.offsets(ctx)
        if z <= 1.0:
            return frame
        w, h = self.size
        if abs(angle) < MIN_ANGLE:
            # translation + zoom only: one resize with a source box (fast C path)
            cw, ch = w / z, h / z
            x0 = min(max(0.0, (w - cw) / 2 - dx / z), w - cw)
            y0 = min(max(0.0, (h - ch) / 2 - dy / z), h - ch)
            return frame.resize((w, h), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch), reducing_gap=None)
        a = math.radians(angle)
        ca, sa = math.cos(a) / z, math.sin(a) / z
        cx, cy = w / 2, h / 2
        # output pixel (x, y) samples the source at center + R/z * (p - center) - shift
        data = (ca, -sa, cx - ca * cx + sa * cy - dx / z,
                sa, ca, cy - sa * cx - ca * cy - dy / z)
        return frame.transform((w, h), Image.AFFINE, data, Image.BILINEAR)
