"""Shake: nervous camera-style jolts of the logo on every kick, a quake on the drop."""

from __future__ import annotations

from neondrop.logofx import LOGO_FX
from neondrop.logofx._util import Noise1D, hit as hit_level
from neondrop.logofx.base import LogoEffect
from neondrop.styles.base import FrameContext, LogoTransform


@LOGO_FX.register
class Shake(LogoEffect):
    name = "shake"
    title = "Shake"
    description = "Nervous camera shake on every kick, a full quake on the drop."

    def setup(self) -> None:
        self.nx = Noise1D(self.seed * 7 + 1)
        self.ny = Noise1D(self.seed * 7 + 2)
        self.na = Noise1D(self.seed * 7 + 3)
        self.amp = 0.0

    def transform(self, ctx: FrameContext, tr: LogoTransform) -> LogoTransform:
        if self.intensity <= 0:
            return tr
        # hit envelope: jumps on kicks, falls fast (a bit faster than the kick itself)
        hit = hit_level(ctx, 1.6, 1.6) + 0.06 * ctx.bass
        self.amp = max(hit, self.amp * (0.80 ** (ctx.dt * 30)))
        a = self.amp * self.intensity
        f = 14.0 + 10.0 * ctx.drop  # Hz: nervous, faster in the drop
        u = ctx.t * f
        tr.dx += a * 26 * self.s * self.nx(u)
        tr.dy += a * 22 * self.s * self.ny(u + 31.7)
        tr.angle += a * 3.2 * self.na(u * 0.8 + 77.1)
        return tr
