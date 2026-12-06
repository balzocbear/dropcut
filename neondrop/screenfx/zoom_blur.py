"""Radial zoom blur: the frame smears outwards from the center on kicks, hard on the drop."""

from __future__ import annotations

import numpy as np
from PIL import Image

from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import gain_lut, kick_strengths, reduce_to, since, upscale
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext

PASSES = 4  # each pass doubles the zoomed copies: 2**4 = 16 taps for 4 resizes
DOWN = 4  # the blur is computed at 1/4 resolution (it is blurry anyway)


@SCREEN_FX.register
class ZoomBlur(ScreenEffect):
    name = "zoom-blur"
    title = "Zoom blur"
    description = "Radial speed blur bursting from the center on kicks, huge on the drop."

    def setup(self) -> None:
        self.kick_times = np.asarray(self.features.kick_times, dtype=float)
        self.kick_power = kick_strengths(self.features)
        # sharp center, blurred edges: the zoom blur is zero at the center anyway, and the
        # mask keeps the logo crisp instead of showing the low-res copy there
        w, h = self.width, self.height
        sw, sh = max(1, w // 8), max(1, h // 8)
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        d = np.hypot((xx + 0.5) / sw - 0.5, ((yy + 0.5) / sh - 0.5) * h / w) / 0.5
        m = np.clip((d - 0.22) / 0.6, 0, 1)
        m = m * m * (3 - 2 * m)
        self.mask = Image.fromarray((m * 255).astype(np.uint8), "L").resize(self.size, Image.BILINEAR)

    def amount(self, ctx: FrameContext) -> float:
        dt, k = since(self.kick_times, ctx.t, 0.5 * ctx.dt)
        kick = 0.0
        if k >= 0 and dt < 0.3:
            kick = np.exp(-dt / 0.07) * (0.45 + 0.55 * float(self.kick_power[k]))
        drop = ctx.drop ** 4  # the drop envelope is long: make the blur snap back faster
        return self.intensity * (0.55 * kick + 1.1 * drop)

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        a = self.amount(ctx)
        if self.intensity <= 0 or a < 0.03:
            return frame
        small = reduce_to(frame, DOWN)
        sw, sh = small.size
        reach = 1.0 + min(0.7, 0.33 * a)  # zoom of the farthest copy
        acc = small
        # blend the image with a zoomed copy of itself, doubling the zoom step each time:
        # after n passes it holds 2**n evenly spread copies (a smooth streak, not ghosts)
        for i in range(PASSES):
            z = reach ** (2 ** i / 2 ** PASSES)
            cw, ch = sw / z, sh / z
            box = ((sw - cw) / 2, (sh - ch) / 2, (sw + cw) / 2, (sh + ch) / 2)
            acc = Image.blend(acc, acc.resize((sw, sh), Image.BILINEAR, box=box), 0.5)
        # light streaks: brighten the smear a little, it reads as speed light, not as defocus
        acc = acc.point(gain_lut(min(1.5, 1.05 + 0.25 * a)))
        blurred = upscale(acc, self.size)
        strength = min(1.0, 0.45 + a)
        mask = self.mask if strength >= 0.999 else self.mask.point(lambda v, s=strength: int(v * s))
        return Image.composite(blurred, frame, mask)
