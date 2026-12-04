"""Smoke Club: drifting colored haze and moving spotlights, like a dark club."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from neondrop import fx
from neondrop.palette import scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, Style


@register
class SmokeClub(Style):
    name = "smoke-club"
    title = "Smoke Club"
    description = "Colored haze drifts through moving spotlights that swing to the beat, like a dark club."

    bloom_strength = 1.0
    bloom_radius = 40.0
    vignette = 0.7

    def setup(self) -> None:
        # smoke is simulated at low resolution then upscaled: it is blurry anyway
        self.sw, self.sh = max(16, self.width // 6), max(16, self.height // 6)
        seed = int(self.rng.integers(0, 1 << 30))
        self.noise_a = fx.value_noise((self.sw * 2, self.sh * 2), octaves=4, seed=seed)
        self.noise_b = fx.value_noise((self.sw * 2, self.sh * 2), octaves=3, seed=seed + 1)
        self.c0 = np.array(self.color(0), dtype=np.float32)
        self.c1 = np.array(self.color(1), dtype=np.float32)
        # beams fade out towards the bottom of the frame
        fall = np.linspace(1.0, 0.15, self.height // 4, dtype=np.float32) ** 1.3
        fall = np.repeat(fall[:, None], self.width // 4, axis=1)
        self.falloff = Image.fromarray((fall * 255).astype(np.uint8), "L").convert("RGB")
        self.lights = [(self.width * x, self.height * 0.01) for x in (0.15, 0.5, 0.85)]

    def background(self, ctx: FrameContext) -> Image.Image:
        t = ctx.t
        ax, ay = int(t * 9) % self.sw, int(t * 4) % self.sh
        bx, by = int(-t * 6) % self.sw, int(t * 7) % self.sh
        a = self.noise_a[ay : ay + self.sh, ax : ax + self.sw]
        b = self.noise_b[by : by + self.sh, bx : bx + self.sw]
        density = np.clip((a * 0.6 + b * 0.4) ** 1.6, 0, 1)[..., None]
        mixc = self.c0 * (1 - b[..., None]) + self.c1 * b[..., None]
        light = 0.45 + 0.5 * ctx.hype + 0.45 * ctx.kick + 0.6 * ctx.drop
        img = np.clip(density * mixc * light, 0, 255).astype(np.uint8)
        return Image.fromarray(img, "RGB").resize(self.size, Image.BICUBIC)

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        # beams are drawn small and blurred, so they look volumetric and soft
        k = 4
        small = Image.new("RGB", (self.width // k, self.height // k))
        d = ImageDraw.Draw(small)
        bps = (ctx.tempo or 120) / 60
        length = self.height * 1.15 / k
        for i, (x, y) in enumerate(self.lights):
            x, y = x / k, y / k
            swing = 0.45 * math.sin(ctx.t * bps * math.pi / 4 + i * 2.1)
            a = math.pi / 2 + swing
            spread = 0.09 + 0.05 * ctx.bass
            p1 = (x + math.cos(a - spread) * length, y + math.sin(a - spread) * length)
            p2 = (x + math.cos(a + spread) * length, y + math.sin(a + spread) * length)
            brightness = 0.30 + 0.30 * ctx.energy + 0.45 * ctx.kick + 0.5 * ctx.drop
            d.polygon([(x, y), p1, p2], fill=scale(self.color(i), brightness))
        small = small.filter(ImageFilter.GaussianBlur(10 * self.s))
        small = ImageChops.multiply(small, self.falloff)
        layer.paste(ImageChops.add(layer, small.resize(self.size, Image.BILINEAR)))
        # light sources
        d = ImageDraw.Draw(layer)
        for i, (x, y) in enumerate(self.lights):
            r = (22 + 10 * ctx.kick) * self.s
            d.ellipse((x - r, y - r, x + r, y + r), fill=scale(self.color(i), 1.3))
