"""Neon Pulse: glowing rings and a circular spectrum that breathe with the bass."""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from neondrop.palette import scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, Style


@register
class NeonPulse(Style):
    name = "neon-pulse"
    title = "Neon Pulse"
    description = "Glowing neon rings and a circular spectrum that breathe with the bass."

    bars = 72

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        d = ImageDraw.Draw(layer)
        s, cx, cy = self.s, self.cx, self.cy
        base = self.logo_radius * (1.0 + 0.10 * ctx.bass + 0.10 * ctx.kick)

        # circular spectrum, mirrored so it is symmetric left/right
        spec = ctx.spectrum
        half = self.bars // 2
        inner = base * 1.12
        for i in range(self.bars):
            k = i if i < half else self.bars - 1 - i
            v = float(spec[int(k / half * (len(spec) - 1))])
            length = (18 + 220 * v**1.5 * (0.6 + 0.6 * ctx.energy)) * s
            a = -math.pi / 2 + 2 * math.pi * i / self.bars
            x0, y0 = cx + math.cos(a) * inner, cy + math.sin(a) * inner
            x1, y1 = cx + math.cos(a) * (inner + length), cy + math.sin(a) * (inner + length)
            color = scale(self.gradient(k / half), 0.55 + 0.6 * v)
            d.line((x0, y0, x1, y1), fill=color, width=max(2, int(7 * s)))

        # concentric rings
        for j, factor in enumerate((1.0, 1.55, 2.05)):
            r = base * factor * (1 + 0.06 * j * ctx.kick)
            brightness = 0.35 + 0.5 * ctx.energy + 0.6 * ctx.kick * (j == 2) + 0.4 * ctx.drop
            width = max(2, int((4 + 10 * ctx.bass) * s / (1 + 0.4 * j)))
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=scale(self.color(j), brightness), width=width)

        # orbiting dots on the outer ring, speed follows the tempo
        speed = (ctx.tempo or 120) / 60 * 0.5
        r = base * 2.05 * (1 + 0.12 * ctx.kick)
        for j in range(len(self.palette)):
            a = ctx.t * speed * math.tau / 4 + j * math.tau / len(self.palette)
            x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
            pr = (8 + 10 * ctx.kick) * s
            d.ellipse((x - pr, y - pr, x + pr, y + pr), fill=self.color(j))
