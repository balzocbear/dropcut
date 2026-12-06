"""Chroma burst: on every kick the red, green and blue layers fly apart radially (each
channel zoomed by a different amount) with a small zoom punch, then snap back together."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import kick_strengths, since
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext


def _zoom_box(w: int, h: int, z: float) -> tuple[float, float, float, float]:
    cw, ch = w / z, h / z
    return ((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2)


@SCREEN_FX.register
class ChromaBurst(ScreenEffect):
    name = "chroma-burst"
    title = "Chroma burst"
    description = "RGB layers burst apart radially with a zoom punch on kicks, wide on the drop."

    def setup(self) -> None:
        self.kick_times = np.asarray(self.features.kick_times, dtype=float)
        self.kick_power = kick_strengths(self.features)

    def amount(self, ctx: FrameContext) -> tuple[float, float]:
        """(channel split as a zoom fraction, zoom punch)."""
        dt, k = since(self.kick_times, ctx.t, 0.5 * ctx.dt)
        kick = 0.0
        if k >= 0 and dt < 0.4:
            kick = math.exp(-dt / 0.075) * (0.45 + 0.55 * float(self.kick_power[k]))
        drop = ctx.drop ** 5  # long drop envelope -> a short, sharp burst
        split = self.intensity * (0.022 * kick + 0.04 * drop)
        punch = self.intensity * (0.025 * kick + 0.03 * drop)
        return min(0.12, split), min(0.15, punch)

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return frame
        split, punch = self.amount(ctx)
        w, h = self.size
        if split * min(w, h) < 4.0:  # under ~2 px of fringe at the edges: idle
            return frame
        r, g, b = frame.split()
        # small punches are folded into the split only (2 resizes instead of 3)
        base = 1.0 + punch if punch * min(w, h) >= 6.0 else 1.0
        # red flies outwards the most, blue stays widest: a lens dispersion look
        r = r.resize((w, h), Image.BILINEAR, box=_zoom_box(w, h, base * (1 + split)))
        g = g.resize((w, h), Image.BILINEAR, box=_zoom_box(w, h, base * (1 + split * 0.45)))
        if base > 1.0:
            b = b.resize((w, h), Image.BILINEAR, box=_zoom_box(w, h, base))
        return Image.merge("RGB", (r, g, b))
