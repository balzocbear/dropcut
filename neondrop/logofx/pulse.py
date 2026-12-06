"""Pulse: the classic beat — the logo grows on every kick (the style's own pulse)."""

from __future__ import annotations

from neondrop.logofx import LOGO_FX
from neondrop.logofx.base import LogoEffect
from neondrop.styles.base import FrameContext, LogoTransform


@LOGO_FX.register
class Pulse(LogoEffect):
    name = "pulse"
    title = "Pulse"
    description = "The classic beat: the logo punches bigger on every kick."

    def transform(self, ctx: FrameContext, tr: LogoTransform) -> LogoTransform:
        # the style already pulses; intensity only scales that pulse up or down
        extra = (tr.scale - 1.0) * (self.intensity - 1.0)
        tr.scale = max(0.2, tr.scale + extra)
        return tr
