"""Shockwave ripple: a refracting ring expands from the center on every kick (two rings,
bigger and faster, on the drop), bending the image and catching a bright rim of light."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import drop_frames, kick_strengths, since
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext

LIFE = 0.5  # seconds a kick ring lives
DROP_LIFE = 0.85


@SCREEN_FX.register
class Ripple(ScreenEffect):
    name = "ripple"
    title = "Ripple"
    description = "Refracting shockwave rings expanding from the center on kicks and the drop."

    def setup(self) -> None:
        f = self.features
        self.kick_times = np.asarray(f.kick_times, dtype=float)
        self.kick_power = kick_strengths(f)
        self.drop_times = np.asarray([d / f.fps for d in drop_frames(f)])
        w, h = self.size
        # every pixel sorted by its distance to the center: the pixels of a ring are then
        # one contiguous slice, found with a binary search (no full-frame math per frame)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        dx, dy = (xx - w / 2 + 0.5).ravel(), (yy - h / 2 + 0.5).ravel()
        r = np.hypot(dx, dy)
        order = np.argsort(r, kind="stable").astype(np.int32)
        self.order = order
        self.r = r[order]
        inv = 1.0 / np.maximum(self.r, 1e-3)
        self.nx = dx[order] * inv  # unit vector pointing away from the center
        self.ny = dy[order] * inv
        self.px = (order % w).astype(np.float32)
        self.py = (order // w).astype(np.float32)
        self.r_max = float(self.r[-1])
        c = np.array(self.color(1 if len(self.palette) > 1 else 0), dtype=np.float32)
        self.rim_color = (0.55 * c + 0.45 * 255.0) * 0.75  # hot, slightly tinted

    def rings(self, ctx: FrameContext) -> list[tuple[float, float, float, float]]:
        """(radius, half width, displacement px, rim light 0..1) of the live rings.

        The displacement stays below ~0.2 x the half width, so the image bends like
        through a lens but never folds over itself (which looks broken, not cool)."""
        s, k = self.s, self.intensity
        ddt, j = since(self.drop_times, ctx.t, 0.5 * ctx.dt)
        if j >= 0 and ddt < DROP_LIFE:
            out = []
            for lag, gain in ((0.0, 1.0), (0.18, 0.55)):  # a big wave and an echo
                t = ddt - lag
                life = t / (DROP_LIFE - lag)
                if t < 0 or life >= 1:
                    continue
                radius = (200 + 1300 * (1 - math.exp(-t / 0.32))) * s
                half = (110 + 70 * life) * s
                fade = (1 - life) ** 1.2
                out.append((radius, half, 0.2 * half * min(1.6, k) * gain * fade, min(1.0, 0.9 * k * gain * fade)))
            return out
        dt, i = since(self.kick_times, ctx.t, 0.5 * ctx.dt)
        if i >= 0 and dt < LIFE:
            p = 0.45 + 0.55 * float(self.kick_power[i])
            life = dt / LIFE
            radius = (200 + 900 * (1 - math.exp(-dt / 0.22))) * s
            half = (75 + 45 * life) * s
            fade = (1 - life) ** 1.5
            return [(radius, half, 0.2 * half * min(1.6, k) * p * fade, min(1.0, 0.6 * k * p * fade))]
        return []

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return frame
        rings = [rg for rg in self.rings(ctx) if (rg[2] >= 1.2 * self.s or rg[3] >= 0.08) and rg[0] - rg[1] < self.r_max]
        if not rings:
            return frame
        w, h = self.size
        arr = np.array(frame)  # one writable copy; pixels are moved inside it
        # one 3-byte element per pixel: gathering / scattering whole pixels is ~2x faster
        pix = arr.reshape(-1, 3).view("V3").ravel()
        for radius, half, disp, rim in rings:
            lo = int(np.searchsorted(self.r, np.float32(radius - half)))  # float32: no 2M-element upcast
            hi = int(np.searchsorted(self.r, np.float32(radius + half)))
            if hi <= lo:
                continue
            u = (self.r[lo:hi] - radius) * np.float32(1.0 / half)  # -1 inner edge .. 1 outer
            env = 1.0 - u * u
            env *= env
            # u * (1 - u^2)^2 is an S-shaped bump: pixels ahead of the crest are pulled
            # inwards, behind it pushed out -> a lens. (x3.5 makes its peak ~1)
            d = u * env
            d *= np.float32(3.5 * disp)
            sx = self.px[lo:hi] + d * self.nx[lo:hi]
            sy = self.py[lo:hi] + d * self.ny[lo:hi]
            np.clip(sx, 0, w - 1, out=sx)
            np.clip(sy, 0, h - 1, out=sy)
            moved = np.take(pix, sy.astype(np.int32) * w + sx.astype(np.int32))
            if rim >= 0.03:
                # a thin, hot rim on the crest, tinted with the palette: the wave catches
                # the light, even over pure black
                glow = env * env
                glow *= glow  # (1-u^2)^8: a sharp line with soft falloff
                rgb = moved.view(np.uint8).reshape(-1, 3).astype(np.int16)
                rgb += (glow[:, None] * self.rim_color * np.float32(rim)).astype(np.int16)
                moved = np.minimum(rgb, 255).astype(np.uint8).view("V3").ravel()
            pix[self.order[lo:hi]] = moved
        return Image.fromarray(arr, "RGB")
