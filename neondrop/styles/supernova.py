"""Supernova: god rays blaze behind the logo and a star explodes on the drop."""

from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from neondrop import fx
from neondrop.palette import mix, scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, LogoTransform, Style


@register
class Supernova(Style):
    name = "supernova"
    title = "Supernova"
    description = "God rays blaze out from behind the logo, and on the drop a star explodes in a blinding shockwave."

    n_rays = 36
    bloom_strength = 1.5
    bloom_radius = 34.0

    def setup(self) -> None:
        self.rot = 0.0
        self.novas: list[float] = []

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        if ctx.is_drop:
            self.novas.append(ctx.t)
        self.novas = [t for t in self.novas if ctx.t - t < 1.6]
        self.rot += (0.05 + 0.25 * ctx.energy + 0.8 * ctx.drop) * ctx.dt

        # rays are drawn small and blurred, like light through haze
        k = 4
        small = Image.new("RGB", (self.width // k, self.height // k))
        d = ImageDraw.Draw(small)
        cx, cy = self.cx / k, self.cy / k
        reach = math.hypot(self.width, self.height) / k
        spec = ctx.spectrum
        for i in range(self.n_rays):
            v = float(spec[(i * 7) % len(spec)])
            a = self.rot + i * math.tau / self.n_rays
            spread = (0.025 + 0.03 * v) * (1 + ctx.drop)
            length = reach * (0.35 + 0.55 * v + 0.3 * ctx.kick + 0.6 * ctx.drop)
            color = scale(self.color(i), 0.25 + 0.7 * v + 0.4 * ctx.kick + 0.6 * ctx.drop)
            d.polygon([(cx, cy),
                       (cx + math.cos(a - spread) * length, cy + math.sin(a - spread) * length),
                       (cx + math.cos(a + spread) * length, cy + math.sin(a + spread) * length)], fill=color)
        small = small.filter(ImageFilter.GaussianBlur(4 * self.s))
        layer.paste(ImageChops.add(layer, small.resize(self.size, Image.BILINEAR)))

        d = ImageDraw.Draw(layer)
        white = (255, 255, 255)
        # hot core behind the logo
        core = self.logo_radius * (1.0 + 0.15 * ctx.bass + 0.25 * ctx.drop)
        d.ellipse((self.cx - core, self.cy - core, self.cx + core, self.cy + core),
                  fill=scale(mix(self.color(0), white, 0.3), 0.25 + 0.3 * ctx.kick + 0.5 * ctx.drop))
        # nova shells
        diag = math.hypot(self.width, self.height) / 2
        for t0 in self.novas:
            age = (ctx.t - t0) / 1.6
            for j, lag in enumerate((0.0, 0.08, 0.16)):
                e = max(0.0, age - lag)
                r = self.logo_radius + (1 - (1 - e) ** 3) * diag * 1.2
                fade = (1 - age) ** 1.4
                d.ellipse((self.cx - r, self.cy - r, self.cx + r, self.cy + r),
                          outline=scale(mix(self.color(j), white, 0.5), fade * 1.4),
                          width=max(2, int((30 - 8 * j) * (1 - age) * self.s) + 2))

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        return LogoTransform(scale=1 + 0.1 * ctx.kick + 0.15 * ctx.drop, halo=0.6 + 0.6 * ctx.kick + ctx.drop)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        frame = fx.zoom(frame, 1 + 0.03 * ctx.kick + 0.06 * ctx.drop)
        return fx.flash(frame, (255, 255, 255), max(0.0, ctx.drop - 0.75) * 2.0)
