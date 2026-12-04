"""Shockwave: every kick fires an expanding ring; drops shake the whole screen."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PIL import Image, ImageChops, ImageDraw

from neondrop.palette import mix, scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, LogoTransform, Style


@dataclass
class Wave:
    born: float
    color: tuple[int, int, int]
    power: float
    speed: float


@register
class Shockwave(Style):
    name = "shockwave"
    title = "Shockwave"
    description = "Every kick fires an expanding shockwave; drops flash and shake the screen."

    life = 1.3

    def setup(self) -> None:
        self.waves: list[Wave] = []
        self.count = 0

    def _spawn(self, t: float, power: float, speed: float) -> None:
        self.waves.append(Wave(t, self.color(self.count), power, speed))
        self.count += 1

    def background(self, ctx: FrameContext) -> Image.Image:
        bg = super().background(ctx)
        if ctx.drop > 0.6:  # short white-ish flash right on the drop
            flash = scale(mix(self.palette[0], (255, 255, 255), 0.6), (ctx.drop - 0.6) * 0.9)
            bg = ImageChops.add(bg, Image.new("RGB", self.size, flash))
        return bg

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        if ctx.onset:
            self._spawn(ctx.t, 0.6 + 0.4 * ctx.bass, 1.0)
        if ctx.is_drop:
            for k in range(3):
                self._spawn(ctx.t - k * 0.08, 1.4, 1.3 + 0.2 * k)
        self.waves = [w for w in self.waves if ctx.t - w.born < self.life]

        d = ImageDraw.Draw(layer)
        diag = math.hypot(self.width, self.height) / 2
        for w in self.waves:
            age = (ctx.t - w.born) / self.life
            if age < 0:
                continue
            ease = 1 - (1 - age) ** 3
            r = self.logo_radius * 0.9 + ease * diag * w.speed
            fade = (1 - age) ** 1.5 * w.power
            width = max(2, int((26 * (1 - age) + 3) * self.s * w.power))
            d.ellipse((self.cx - r, self.cy - r, self.cx + r, self.cy + r),
                      outline=scale(w.color, fade), width=width)

        # steady core ring that pumps with the bass
        r = self.logo_radius * (1.05 + 0.15 * ctx.bass)
        d.ellipse((self.cx - r, self.cy - r, self.cx + r, self.cy + r),
                  outline=scale(self.color(1), 0.4 + 0.6 * ctx.energy), width=max(2, int(6 * self.s)))

    def _shake(self, ctx: FrameContext) -> tuple[float, float]:
        amount = (14 * ctx.drop + 5 * ctx.kick * ctx.hype) * self.s
        return (math.sin(ctx.t * 91.0) * amount, math.cos(ctx.t * 77.0) * amount)

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        dx, dy = self._shake(ctx)
        return LogoTransform(scale=1 + 0.14 * ctx.kick + 0.08 * ctx.drop, dx=dx, dy=dy,
                             halo=0.3 + 0.7 * ctx.kick)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        dx, dy = self._shake(ctx)
        if abs(dx) < 1 and abs(dy) < 1:
            return frame
        return ImageChops.offset(frame, int(dx * 0.6), int(dy * 0.6))
