"""VHS tape look: soft lifted blacks, scanlines, red/blue misregistration with color bleed,
a tracking band rolling down the picture, head-switching noise at the bottom, and a
tracking jolt on every kick."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import kick_strengths, since
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext


@SCREEN_FX.register
class VHS(ScreenEffect):
    name = "vhs"
    title = "VHS"
    description = "Retro tape look: scanlines, color bleed, tracking noise, jolts on kicks."

    def setup(self) -> None:
        self.kick_times = np.asarray(self.features.kick_times, dtype=float)
        self.kick_power = kick_strengths(self.features)
        k = min(1.0, self.intensity)
        # tape tone: lifted, slightly warm blacks, softly compressed highlights
        x = np.arange(256, dtype=np.float32)
        lut = []
        for lift, top in ((14, 242), (10, 238), (18, 232)):  # R, G, B
            y = lift * k + x * (1 - k) + (x / 255.0) ** 0.95 * (top - lift) * k
            lut += np.clip(y, 0, 255).astype(np.uint8).tolist()
        self.tone = lut
        dark = 1.0 - 0.22 * min(1.5, self.intensity)
        self.scan = np.clip(np.arange(256) * dark, 0, 255).astype(np.uint8)
        rng = np.random.default_rng(self.seed * 101 + 3)
        # pre-made noise strips for the tracking band (speckles, mostly black)
        self.noise = []
        w = self.width
        for _ in range(6):
            n = rng.random((max(2, int(48 * self.s)), w)) ** 40 * 230
            self.noise.append(n.astype(np.uint8))

    def jolt(self, ctx: FrameContext) -> float:
        dt, k = since(self.kick_times, ctx.t, 0.5 * ctx.dt)
        kick = 0.0
        if k >= 0 and dt < 0.3:
            kick = math.exp(-dt / 0.06) * (0.4 + 0.6 * float(self.kick_power[k]))
        return self.intensity * (kick + 1.3 * ctx.drop ** 4)

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return frame
        w, h, s = self.width, self.height, self.s
        jolt = self.jolt(ctx)
        rng = np.random.default_rng(self.seed * 1000003 + ctx.index)
        a = np.array(frame.point(self.tone))
        # red / blue misregistration with a bit of bleed (the colors smear to the right)
        shift = int(round((3 + 8 * min(1.5, jolt)) * s * min(1.5, self.intensity)))
        if 0 < shift < w // 4:
            r = a[:, :, 0]
            np.maximum(r[:, shift:], r[:, :-shift], out=r[:, shift:])  # red bleeds to the right
            bs = max(1, shift // 3)
            a[:, :-bs, 2] = a[:, bs:, 2]  # blue slips a little to the left
        # tracking band rolling down the picture: shifted, brighter, full of speckles
        band_h = max(2, int((34 + 50 * min(1.0, jolt)) * s))
        y0 = int(((ctx.t * 0.23 + rng.random() * 0.004) % 1.0) * (h + band_h)) - band_h
        self._shear_band(a, max(0, y0), min(h, y0 + band_h), (6 + 40 * jolt) * s, rng)
        # random horizontal tears; many more (and wider) on a kick jolt
        tears = int(rng.random() < 0.25 * self.intensity) + int(6 * min(1.5, jolt))
        for _ in range(tears):
            ty = int(rng.integers(0, h))
            th = int((4 + rng.random() * (12 + 60 * jolt)) * s)
            self._shear_band(a, ty, min(h, ty + th), (3 + 30 * jolt) * s * (rng.random() * 2 - 1), rng, noise=False)
        # head switching noise: the bottom lines of a tape frame are always torn
        hb = max(1, int(14 * s))
        self._shear_band(a, h - hb, h, 18 * s, rng)
        # kick jolt: the whole picture jumps a few lines
        if jolt > 0.35:
            dy = int(round(jolt * 10 * s * (1 if ctx.index % 2 else -1)))
            if dy:
                a = np.roll(a, dy, axis=0)
        # scanlines: every other line a bit darker
        a[1::2] = self.scan[a[1::2]]
        return Image.fromarray(a, "RGB")

    def _shear_band(self, a: np.ndarray, y0: int, y1: int, amount: float, rng: np.random.Generator,
                    noise: bool = True) -> None:
        if y1 <= y0:
            return
        band = a[y0:y1]
        dx = int(round(amount))
        if dx:
            band[:] = np.roll(band, dx, axis=1)
        if noise:
            strip = self.noise[int(rng.integers(len(self.noise)))]
            n = strip[np.arange(y1 - y0) % strip.shape[0]]
            off = int(rng.integers(0, a.shape[1]))
            n = np.roll(n, off, axis=1)[:, :, None]
            np.add(band, np.minimum(n, 255 - band), out=band)  # saturating add of the speckles
