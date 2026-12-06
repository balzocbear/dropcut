"""Anamorphic lens flare: long horizontal streaks from the bright parts of the picture,
a glare on the brightest spot and a trail of colored ghosts mirrored through the center,
all flaring up on kicks and the drop."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import add_light, kick_strengths, mix, reduce_to, since, tint_lut
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext

DOWN = 4  # the flare is built at 1/4 resolution: it is all soft light
# ghosts: (position along the light -> center axis, 0 = light, 1 = center, 2 = mirrored),
#         (diameter relative to the frame width), (strength), (ring or disc)
GHOSTS = ((0.55, 0.05, 0.8, False), (1.35, 0.10, 0.5, True), (1.7, 0.035, 0.9, False),
          (2.15, 0.16, 0.35, True), (-0.6, 0.06, 0.45, True), (-1.1, 0.025, 0.8, False))


def _soft_disc(d: int, ring: bool) -> Image.Image:
    d = max(3, d)
    yy, xx = np.mgrid[0:d, 0:d].astype(np.float32)
    r = np.hypot(xx - (d - 1) / 2, yy - (d - 1) / 2) / (d / 2)
    if ring:
        v = np.exp(-((r - 0.82) / 0.12) ** 2) + 0.18 * np.clip(1 - r, 0, 1)
    else:
        v = np.clip(1 - r, 0, 1) ** 0.6 * (0.55 + 0.45 * np.clip(r / 0.9, 0, 1) ** 4)  # brighter rim
    v *= np.clip((1 - r) / 0.08, 0, 1)  # anti-aliased edge
    return Image.fromarray((np.clip(v, 0, 1) * 255).astype(np.uint8), "L")


@SCREEN_FX.register
class LensFlare(ScreenEffect):
    name = "lens-flare"
    title = "Lens flare"
    description = "Anamorphic streak flares and ghosts from the brightest spot, flaring on kicks."

    def setup(self) -> None:
        self.kick_times = np.asarray(self.features.kick_times, dtype=float)
        self.kick_power = kick_strengths(self.features)
        self.sw, self.sh = max(4, self.width // DOWN), max(4, self.height // DOWN)
        sw, sh = self.sw, self.sh
        # streak color: anamorphic lenses flare blue; lean it toward the palette's first color
        self.streak_color = mix((80, 160, 255), self.color(0), 0.2)
        # the core streak through the light: thin, long, fading toward its ends
        L, H = sw * 2, max(3, int(sh * 0.035))
        xx = np.linspace(-1, 1, L, dtype=np.float32)[None, :]
        yy = np.linspace(-1, 1, H, dtype=np.float32)[:, None]
        core = np.exp(-(yy / 0.28) ** 2) * (1 - np.abs(xx)) ** 2.2
        self.core = Image.fromarray((core * 255).astype(np.uint8), "L").convert("RGB").point(
            tint_lut(mix(self.streak_color, (255, 255, 255), 0.45)))
        H2 = max(5, int(sh * 0.12))
        yy2 = np.linspace(-1, 1, H2, dtype=np.float32)[:, None]
        soft = np.exp(-(yy2 / 0.45) ** 2) * (1 - np.abs(xx)) ** 1.3 * 0.8
        self.soft = Image.fromarray((soft * 255).astype(np.uint8), "L").convert("RGB").point(
            tint_lut(self.streak_color))
        # glare: a round glow with a hot center
        g = max(5, int(sw * 0.5))
        yy, xx = np.mgrid[0:g, 0:g].astype(np.float32)
        r = np.hypot(xx - (g - 1) / 2, yy - (g - 1) / 2) / (g / 2)
        glare = np.clip(1 - r, 0, 1) ** 3 + 0.6 * np.clip(1 - r * 4, 0, 1)
        self.glare = Image.fromarray((np.clip(glare, 0, 1) * 255).astype(np.uint8), "L").convert("RGB").point(
            tint_lut(mix(self.color(0), (255, 255, 255), 0.6)))
        self.ghosts = []
        for k, (pos, dia, strength, ring) in enumerate(GHOSTS):
            spr = _soft_disc(int(dia * sw), ring)
            color = mix(self.color(k + 1), (255, 255, 255), 0.15)
            self.ghosts.append((pos, spr.convert("RGB").point(tint_lut(color, strength))))
        self.drift = np.random.default_rng(self.seed * 17 + 1).random() * 2 * math.pi

    def flare(self, ctx: FrameContext) -> float:
        dt, k = since(self.kick_times, ctx.t, 0.5 * ctx.dt)
        kick = 0.0
        if k >= 0 and dt < 0.5:
            kick = math.exp(-dt / 0.12) * (0.5 + 0.5 * float(self.kick_power[k]))
        return kick + 1.2 * ctx.drop ** 2

    def light_source(self, small: Image.Image) -> tuple[float, float, float]:
        """(x, y, brightness 0..1) of the brightest area, from a tiny copy of the frame.

        A centroid of the very brightest pixels, pulled toward the center: stable from
        frame to frame (no jumping flare), and it still tracks a moving light."""
        tiny = reduce_to(small, 10).convert("L")
        a = np.asarray(tiny, dtype=np.float32) / 255.0
        wgt = a ** 8
        tot = float(wgt.sum())
        peak = float(a.max())
        cx, cy = (tiny.width - 1) / 2, (tiny.height - 1) / 2
        if tot < 1e-6:
            x, y = cx, cy
        else:
            yy, xx = np.mgrid[0:tiny.height, 0:tiny.width]
            x, y = float((wgt * xx).sum() / tot), float((wgt * yy).sum() / tot)
            x, y = cx + (x - cx) * 0.7, cy + (y - cy) * 0.7
        kx, ky = small.width / tiny.width, small.height / tiny.height
        return (x + 0.5) * kx, (y + 0.5) * ky, peak

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return frame
        flare = self.flare(ctx)
        gain = self.intensity * (0.3 + 0.15 * ctx.hype + 0.9 * flare)
        if gain < 0.03:
            return frame
        sw, sh = self.sw, self.sh
        small = frame.resize((sw, sh), Image.BOX) if frame.width // sw != DOWN else reduce_to(frame, DOWN)
        lx, ly, peak = self.light_source(small)
        gain *= 0.4 + 0.6 * peak  # a dark frame flares less
        glut = [min(255, int(v * gain)) for v in range(256)] * 3

        frame = frame.copy()  # one copy, then every light is pasted into it in place
        # 1) glare and the anamorphic streaks through the light (each its own thin band)
        for spr in (self.glare, self.soft, self.core):
            box = (int(lx - spr.width / 2), int(ly - spr.height / 2))
            layer = Image.new("RGB", (sw, sh))
            layer.paste(spr.point(glut), box)
            add_light(frame, layer, "screen", inplace=True)

        # 2) ghosts strung along a slowly turning line through the light, like the
        #    reflections between lens elements; each blended on its own
        ang = self.drift + 0.35 * math.sin(ctx.t * 0.4) + math.pi * 0.62
        dx, dy = math.cos(ang) * sw * 0.42, math.sin(ang) * sw * 0.42
        for pos, spr in self.ghosts:
            gx, gy = lx + dx * pos, ly + dy * pos
            box = (int(gx - spr.width / 2), int(gy - spr.height / 2))
            if box[0] >= sw or box[1] >= sh or box[0] + spr.width <= 0 or box[1] + spr.height <= 0:
                continue
            layer = Image.new("RGB", (sw, sh))
            layer.paste(spr.point(glut), box)
            add_light(frame, layer, "screen", inplace=True)
        return frame
