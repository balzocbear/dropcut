"""Laser Storm: club lasers that sweep with the music and strobe on drops."""

from __future__ import annotations

import math

from PIL import Image, ImageDraw

from neondrop.palette import mix, scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, Style


@register
class LaserStorm(Style):
    name = "laser-storm"
    title = "Laser Storm"
    description = "Club lasers fan out from the corners, sweep to the tempo and strobe on drops."

    bloom_strength = 1.4
    bloom_radius = 20.0

    def setup(self) -> None:
        w, h = self.width, self.height
        # (x, y, base angle pointing roughly at the center, sweep range)
        self.emitters = [
            (0, h, -math.pi / 4, 0.55),
            (w, h, -3 * math.pi / 4, 0.55),
            (0, 0, math.pi / 4, 0.45),
            (w, 0, 3 * math.pi / 4, 0.45),
            (w / 2, h, -math.pi / 2, 0.9),
        ]
        self.phases = self.rng.random(len(self.emitters)) * math.tau

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        d = ImageDraw.Draw(layer)
        reach = math.hypot(self.width, self.height) * 1.2
        bps = (ctx.tempo or 120) / 60
        fan = 2 + int(4 * ctx.hype) + (3 if ctx.drop > 0.3 else 0)
        strobe = ctx.drop > 0.25 and ctx.beat_phase < 0.25
        flicker = 0.7 + 0.3 * ctx.high

        for e, (x, y, base, sweep) in enumerate(self.emitters):
            if e >= 2 + int(3 * ctx.hype) and ctx.drop < 0.3:
                continue  # fewer emitters in calm parts
            centre = base + sweep * math.sin(ctx.t * bps * math.pi / 2 + self.phases[e])
            spread = 0.10 + 0.25 * ctx.mid
            color = self.color(e)
            for k in range(fan):
                a = centre + spread * (k - (fan - 1) / 2)
                x1, y1 = x + math.cos(a) * reach, y + math.sin(a) * reach
                brightness = flicker * (0.45 + 0.5 * ctx.energy + 0.5 * ctx.kick)
                if strobe:
                    brightness = 1.4
                beam = mix(color, (255, 255, 255), 0.35) if strobe else color
                d.line((x, y, x1, y1), fill=scale(beam, brightness * 0.35), width=max(3, int(14 * self.s)))
                d.line((x, y, x1, y1), fill=scale(beam, brightness), width=max(1, int(3 * self.s)))
            # hot spot at the emitter
            r = (10 + 12 * ctx.kick) * self.s
            d.ellipse((x - r, y - r, x + r, y + r), fill=scale(color, 1.2))

        # horizontal scan line sweeping on the beat
        yline = self.height * (0.2 + 0.6 * (0.5 + 0.5 * math.sin(ctx.t * bps * math.pi)))
        d.line((0, yline, self.width, yline), fill=scale(self.color(1), 0.25 + 0.5 * ctx.high),
               width=max(1, int(2 * self.s)))
