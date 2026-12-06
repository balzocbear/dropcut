"""Film light leaks: warm, palette-tinted glows drifting along the edges of the frame,
flaring up on kicks and blooming on the drop."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageFilter

from neondrop import fx
from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import add_light, kick_strengths, mix, ramp_lut, since, warmest
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext

DOWN = 6  # leaks are drawn at 1/6 resolution: they are pure soft light
LEAKS = 3


@SCREEN_FX.register
class LightLeak(ScreenEffect):
    name = "light-leak"
    title = "Light leak"
    description = "Warm film light leaks drifting at the edges, flaring on kicks and the drop."

    def setup(self) -> None:
        self.kick_times = np.asarray(self.features.kick_times, dtype=float)
        self.kick_power = kick_strengths(self.features)
        self.sw, self.sh = max(4, self.width // DOWN), max(4, self.height // DOWN)
        rng = np.random.default_rng(self.seed * 31 + 5)
        warm = warmest(self.palette)
        amber = (255, 138, 46)
        colors = [mix(amber, warm, 0.25), self.color(1), mix(self.color(0), amber, 0.4)]
        self.leaks = []
        for j in range(LEAKS):
            tex = self._texture(rng, colors[j % len(colors)], j)
            # brightness centroid: that is the point we pin to the edge of the frame
            lum = np.asarray(tex.convert("L"), dtype=np.float32) ** 2
            tot = max(1e-6, float(lum.sum()))
            yy, xx = np.mgrid[0:tex.height, 0:tex.width]
            centroid = (float((lum * xx).sum() / tot), float((lum * yy).sum() / tot))
            # side of the frame it lives on, speed and phase of its drift
            self.leaks.append((tex, centroid, j % 4 if j < 2 else int(rng.integers(4)),
                               0.07 + 0.08 * rng.random(), rng.random() * 2 * math.pi))

    def _texture(self, rng: np.random.Generator, color, j: int) -> Image.Image:
        """An organic glow: a few stretched, tilted soft blobs broken up by smooth noise,
        colored with a ramp from black through the leak color to a hot, almost white core."""
        size = int(self.sw * (0.7 + 0.25 * rng.random()))
        hgt = int(size * (1.5 + 0.5 * rng.random()))
        yy, xx = np.mgrid[0:hgt, 0:size].astype(np.float32)
        nx, ny = (xx / size - 0.5) * 2, (yy / hgt - 0.5) * 2
        g = np.zeros_like(nx)
        for _ in range(4):
            ox, oy = rng.normal(0, 0.18), rng.normal(0, 0.3)
            ang = rng.normal(0, 0.5)  # tilted streaks, like light sneaking through a gap
            ca, sa = math.cos(ang), math.sin(ang)
            u = (nx - ox) * ca + (ny - oy) * sa
            v = -(nx - ox) * sa + (ny - oy) * ca
            sx, sy = 0.18 + 0.2 * rng.random(), 0.35 + 0.35 * rng.random()
            g += (0.5 + 0.5 * rng.random()) * np.exp(-(u / sx) ** 2 - (v / sy) ** 2)
        noise = fx.value_noise((size, hgt), octaves=3, seed=self.seed * 13 + j)
        g *= 0.35 + 0.9 * noise ** 1.3
        g *= np.clip(1.15 - np.hypot(nx, ny), 0, 1) ** 0.7  # always fades out before the edge
        g = np.clip(g / max(1e-6, float(g.max())), 0, 1)
        img = Image.fromarray((g * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(size * 0.03))
        hot = mix(color, (255, 244, 225), 0.7)
        lut = ramp_lut(((0.0, (0, 0, 0)), (0.12, (0, 0, 0)), (0.4, mix((0, 0, 0), color, 0.6)),
                        (0.72, color), (1.0, hot)))
        return img.convert("RGB").point(lut)

    def flare(self, ctx: FrameContext) -> float:
        dt, k = since(self.kick_times, ctx.t, 0.5 * ctx.dt)
        kick = 0.0
        if k >= 0 and dt < 0.6:
            kick = math.exp(-dt / 0.14) * (0.5 + 0.5 * float(self.kick_power[k]))
        return 0.9 * kick + 1.1 * ctx.drop ** 1.5

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return frame
        flare = self.flare(ctx)
        gain = self.intensity * (0.42 + 0.18 * ctx.hype + flare)
        if gain < 0.02:
            return frame
        sw, sh = self.sw, self.sh
        lut = [min(255, int(v * gain)) for v in range(256)] * 3
        t = ctx.t
        frame = frame.copy()  # one copy, then each leak is pasted into it in place
        for tex, (gx, gy), side, speed, phase in self.leaks:
            u = math.sin(phase + speed * t * 2 * math.pi) * 0.5 + 0.5  # 0..1 along the edge
            out = (0.14 - 0.14 * min(1.0, flare)) * tex.width  # how far the core sits outside
            if side == 0:  # left
                cx, cy = -out, (0.1 + 0.8 * u) * sh
            elif side == 1:  # right
                cx, cy = sw + out, (0.1 + 0.8 * (1 - u)) * sh
            elif side == 2:  # top
                cx, cy = (0.1 + 0.8 * u) * sw, -out
            else:  # bottom
                cx, cy = (0.1 + 0.8 * (1 - u)) * sw, sh + out
            box = (int(cx - gx), int(cy - gy))
            region = (max(0, box[0]), max(0, box[1]),
                      min(sw, box[0] + tex.width), min(sh, box[1] + tex.height))
            if region[2] <= region[0] or region[3] <= region[1]:
                continue
            part = tex.crop((region[0] - box[0], region[1] - box[1],
                             region[2] - box[0], region[3] - box[1])).point(lut)
            # each leak is blended on its own: two thin strips at the edges cost much less
            # than one blend spanning the whole frame
            canvas = Image.new("RGB", (sw, sh))
            canvas.paste(part, region[:2])
            add_light(frame, canvas, "screen", inplace=True)
        return frame
