"""Heartbeat: a double "lub-dub" pulse locked to the beat."""

from __future__ import annotations

import math

from neondrop.logofx import LOGO_FX
from neondrop.logofx.base import LogoEffect
from neondrop.styles.base import FrameContext, LogoTransform


@LOGO_FX.register
class Heartbeat(LogoEffect):
    name = "heartbeat"
    title = "Heartbeat"
    description = "A double lub-dub pulse locked to the beat, harder with the bass."

    def transform(self, ctx: FrameContext, tr: LogoTransform) -> LogoTransform:
        if self.intensity <= 0:
            return tr
        p = ctx.beat_phase
        # lub on the beat, a softer dub right after; sharp attack, quick release
        lub = math.exp(-p / 0.07) if p >= 0 else 0.0
        q = p - 0.22
        dub = 0.65 * math.exp(-q / 0.08) if q >= 0 else 0.65 * math.exp(-(q / 0.025) ** 2)
        drive = 0.35 + 0.65 * min(1.0, ctx.bass + 0.5 * ctx.kick) + 0.6 * ctx.drop
        tr.scale *= 1 + self.intensity * 0.09 * drive * (lub + dub)
        tr.halo += self.intensity * 0.3 * drive * (lub + dub)
        return tr
