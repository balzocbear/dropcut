"""Kaleidoscope: a spinning neon mandala built from the spectrum."""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from neondrop import fx
from neondrop.palette import scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, LogoTransform, Style


@register
class Kaleidoscope(Style):
    name = "kaleidoscope"
    title = "Kaleidoscope"
    description = "A neon mandala built from the spectrum spins around the logo and multiplies on the drop."

    bloom_strength = 1.3

    def setup(self) -> None:
        self.rot = 0.0

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        d = ImageDraw.Draw(layer)
        sym = 12 if ctx.drop > 0.3 else 8
        self.rot += (0.25 + 0.8 * ctx.energy + 2.0 * ctx.drop) * ctx.dt * (1 if int(ctx.t / 8) % 2 == 0 else -1)
        base = self.logo_radius * (1.15 + 0.12 * ctx.kick)
        spec = ctx.spectrum
        layers = 5
        for L in range(layers):
            band = float(spec[min(len(spec) - 1, 2 + L * 6)])
            r0 = base * (1 + 0.45 * L) * (1 + 0.15 * ctx.drop)
            r1 = r0 + (40 + 220 * band) * self.s
            spread = math.pi / sym * (0.35 + 0.5 * band)
            color = scale(self.gradient(L / (layers - 1)), 0.35 + 0.9 * band + 0.4 * ctx.kick)
            twist = self.rot * (1 if L % 2 == 0 else -1.3) + L * 0.3
            tips = []
            for k in range(sym):
                a = twist + k * math.tau / sym
                tips.append((self.cx + math.cos(a) * r1, self.cy + math.sin(a) * r1))
                # diamond petal, mirrored by construction (symmetric around its axis)
                pts = [
                    (self.cx + math.cos(a) * r0, self.cy + math.sin(a) * r0),
                    (self.cx + math.cos(a - spread) * (r0 + r1) / 2, self.cy + math.sin(a - spread) * (r0 + r1) / 2),
                    (self.cx + math.cos(a) * r1, self.cy + math.sin(a) * r1),
                    (self.cx + math.cos(a + spread) * (r0 + r1) / 2, self.cy + math.sin(a + spread) * (r0 + r1) / 2),
                ]
                d.polygon(pts, outline=color, width=max(2, int((3 + 4 * band) * self.s)))
                if band > 0.55:  # filled core when the band is hot
                    d.polygon(pts[:1] + pts[1:2] + pts[2:3], fill=scale(color, 0.35))
            # star polygon linking every second tip: turns petals into a mandala
            star = [tips[(j * 3) % sym] for j in range(sym + 1)]
            d.line(star, fill=scale(color, 0.7), width=max(1, int(2 * self.s)))
            # dotted ring between layers
            rr = r1 + 12 * self.s
            for k in range(sym * 2):
                a = -twist + k * math.tau / (sym * 2)
                x, y = self.cx + math.cos(a) * rr, self.cy + math.sin(a) * rr
                pr = (2 + 5 * band) * self.s
                d.ellipse((x - pr, y - pr, x + pr, y + pr), fill=scale(self.color(L + 1), 0.4 + band))

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        return LogoTransform(scale=1 + 0.1 * ctx.kick + 0.05 * ctx.drop, halo=0.4 + 0.6 * ctx.kick)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        return fx.zoom(frame, 1 + 0.03 * ctx.kick + 0.05 * ctx.drop)
