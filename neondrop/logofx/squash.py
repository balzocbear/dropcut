"""Squash: cartoon squash-and-stretch — the logo hops between beats and lands squashed on each kick."""

from __future__ import annotations

import math

from PIL import Image

from neondrop.logofx import LOGO_FX
from neondrop.logofx.base import LogoEffect
from neondrop.styles.base import FrameContext, LogoTransform


@LOGO_FX.register
class Squash(LogoEffect):
    name = "squash"
    title = "Squash"
    description = "Cartoon bounce: lands wide and flat on every kick, then springs up tall."

    def setup(self) -> None:
        self.last_kick = -10.0
        self.power = 0.0
        self.q = 0.0

    def transform(self, ctx: FrameContext, tr: LogoTransform) -> LogoTransform:
        if self.intensity <= 0:
            self.q = 0.0
            return tr
        if ctx.onset or ctx.is_drop:
            self.last_kick = ctx.t
            self.power = min(1.4, 0.55 + 0.6 * ctx.kick + 0.4 * ctx.bass + 0.5 * ctx.drop)
        tau = ctx.t - self.last_kick
        # damped spring: wide on impact (q > 0), tall on the rebound (q < 0), settled before the next beat
        self.q = self.power * 0.12 * math.exp(-tau / 0.13) * math.cos(2 * math.pi * 3.6 * tau)
        self.q *= min(2.2, self.intensity)
        # hop: a small parabolic jump between beats, landing on the beat
        p = ctx.beat_phase
        hop = 4 * p * (1 - p) * (0.3 + 0.7 * min(1.0, ctx.energy * 1.4 + ctx.drop))
        tr.dy -= hop * 34 * self.s * min(2.0, self.intensity)
        return tr

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        q = self.q
        if abs(q) < 0.004:
            return img
        q = max(-0.45, min(0.6, q))
        sx = 1 + q
        sy = 1 / (1 + q * 0.9)  # roughly keeps the area: cartoon "volume"
        w, h = img.size
        nw, nh = max(1, int(round(w * sx))), max(1, int(round(h * sy)))
        squashed = img.resize((nw, nh), Image.BILINEAR)
        # keep the bottom of the logo planted (it "lands" on the floor): the canvas grows
        # symmetrically, the content sits on the original bottom edge
        H = max(h, 2 * nh - h)
        W = nw
        out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bottom = (H + h) // 2
        out.paste(squashed, (0, bottom - nh))
        return out
