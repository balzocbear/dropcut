"""Synthwave: retro sun, mountains and a neon grid that scrolls to the tempo."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from neondrop import fx
from neondrop.palette import mix, scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, LogoTransform, Style


@register
class Synthwave(Style):
    name = "synthwave"
    title = "Synthwave"
    description = "Retro striped sun, mountains and a neon grid racing to the tempo. Pure 80s cheat code."

    bloom_strength = 0.9
    bloom_radius = 24.0
    vignette = 0.45

    def setup(self) -> None:
        self.horizon = self.height * 0.66
        # sky: dark at the top, palette glow at the horizon; floor: near black
        h, w = self.height // 4, self.width // 4
        t = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        hz = self.horizon / self.height
        top = np.array((6, 4, 16), dtype=np.float32)
        glow = np.array(mix(self.color(0), (0, 0, 0), 0.55), dtype=np.float32)
        sky = top + (glow - top) * np.clip(t / hz, 0, 1) ** 2.5
        floor = np.array((5, 3, 12), dtype=np.float32)
        col = np.where(t <= hz, sky, floor)  # (h, 3)
        img = np.repeat(col[:, None, :], w, axis=1)
        self.sky = Image.fromarray(img.astype(np.uint8), "RGB").resize(self.size, Image.BILINEAR)
        # mountain silhouette, generated once
        xs = np.linspace(0, self.width, 18)
        peaks = self.horizon - self.rng.uniform(0.02, 0.12, len(xs)) * self.height
        peaks[[0, -1]] = self.horizon - 0.02 * self.height
        self.mountains = [(0, self.horizon)] + list(zip(xs.tolist(), peaks.tolist())) + [(self.width, self.horizon)]
        self.scroll = 0.0

    def background(self, ctx: FrameContext) -> Image.Image:
        return self.sky

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        d = ImageDraw.Draw(layer)
        w, hz, s = self.width, self.horizon, self.s

        # sun with horizontal cut-outs, sitting on the horizon behind the logo
        r = self.width * (0.36 + 0.03 * ctx.bass + 0.04 * ctx.drop)
        scy = self.cy  # the sun sits right behind the logo
        top_c, bot_c = self.color(1), self.color(0)
        step = max(2.0, r / 60)
        y = scy - r
        while y < min(hz, scy + r):
            half = max(0.0, r**2 - (y + step / 2 - scy) ** 2) ** 0.5
            col = scale(mix(top_c, bot_c, (y - scy + r) / (2 * r)), 0.42 + 0.22 * ctx.kick + 0.2 * ctx.drop)
            d.rectangle((self.cx - half, y, self.cx + half, min(y + step, hz)), fill=col)
            y += step
        # stripes cut into the lower half of the sun (they widen downwards)
        for k in range(6):
            yy = scy + r * (0.05 + 0.16 * k)
            gap = (3 + 3 * k) * s
            if yy < hz:
                d.rectangle((self.cx - r, yy, self.cx + r, min(hz, yy + gap)), fill=(0, 0, 0))

        # mountains hide the bottom of the sun
        d.polygon(self.mountains, fill=(0, 0, 0))
        d.line(self.mountains, fill=scale(self.color(2), 0.5 + 0.5 * ctx.high), width=max(1, int(3 * s)))

        # perspective grid on the floor
        bps = (ctx.tempo or 120) / 60
        self.scroll = (self.scroll + ctx.dt * bps * (0.5 + 0.8 * ctx.energy + 1.5 * ctx.drop)) % 1.0
        grid = scale(self.color(0), 0.55 + 0.6 * ctx.kick + 0.5 * ctx.drop)
        floor_h = self.height - hz
        for i in range(14):
            z = (i + 1 - self.scroll) / 14  # 0 = horizon, 1 = camera
            y = hz + floor_h * z**2.2
            d.line((0, y, w, y), fill=scale(grid, 0.3 + 0.9 * z), width=max(1, int((1 + 3 * z) * s)))
        for k in range(-12, 13):
            x_far = self.cx + k * w * 0.035
            x_near = self.cx + k * w * 0.32
            d.line((x_far, hz, x_near, self.height), fill=scale(grid, 0.8), width=max(1, int(2 * s)))
        d.line((0, hz, w, hz), fill=scale(self.color(1), 1.2), width=max(2, int(4 * s)))

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        return LogoTransform(scale=1 + 0.10 * ctx.kick + 0.06 * ctx.drop, halo=0.15 + 0.3 * ctx.kick)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        return fx.zoom(frame, 1 + 0.025 * ctx.kick + 0.04 * ctx.drop)
