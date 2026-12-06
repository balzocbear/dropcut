"""Anime / manga impact frames: a few frames of inverted, posterized black & white with
radial speed lines on the drop and on the hardest kicks, then straight back to color."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import drop_frames, kick_strengths, ramp_lut
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext

# looks, in the order they play after a hit
NEGATIVE = 0  # white paper, black ink: the classic "flash" impact
INK = 1  # black, accent-colored midtones, white highlights
NEGATIVE_ACCENT = 2  # paper tinted by the accent color


@SCREEN_FX.register
class ImpactFrame(ScreenEffect):
    name = "impact-frame"
    title = "Impact frame"
    description = "Manga-style inverted black & white flash frames with speed lines on the drop."

    def setup(self) -> None:
        f = self.features
        n = f.n_frames
        self.plan: dict[int, tuple[int, int]] = {}  # frame -> (look, lines texture)
        if self.intensity <= 0:
            return
        seq = [NEGATIVE, INK, NEGATIVE_ACCENT] if self.intensity >= 0.75 else [NEGATIVE, INK]
        for d in drop_frames(f):
            for k, look in enumerate(seq):
                if 0 <= d + k < n:
                    self.plan[d + k] = (look, k % 2)
        # the hardest kicks get a single-frame (or two at high intensity) hit, spaced out so
        # it stays special: more and closer together as the intensity grows
        if self.intensity >= 0.5 and len(f.kick_times):
            power = kick_strengths(f)
            hype = np.array([f.hype[min(n - 1, int(round(t * f.fps)))] for t in f.kick_times])
            score = power * (0.5 + 0.5 * hype)
            thr = float(np.quantile(score, max(0.0, 0.92 - 0.12 * self.intensity)))
            gap = 3.2 / self.intensity
            last = -1e9
            busy = sorted(self.plan)
            for t, sc in zip(f.kick_times, score):
                i = int(round(t * f.fps))
                if sc < thr or sc < 0.45 or t - last < gap or any(abs(i - b) < gap * f.fps for b in busy):
                    continue
                last = t
                self.plan[i] = (INK, i % 2)
                if self.intensity >= 1.5 and i + 1 < n:
                    self.plan[i + 1] = (NEGATIVE, (i + 1) % 2)
        if not self.plan:
            return
        self.lines = [self._speed_lines(v) for v in range(2)]
        dark, light = (0, 0, 0), (255, 255, 255)
        acc = self._accent()
        self.luts = {
            NEGATIVE: ramp_lut(((0.0, light), (0.55, light), (0.62, (40, 40, 40)), (1.0, dark))),
            INK: ramp_lut(((0.0, dark), (0.16, dark), (0.24, acc), (0.62, acc), (0.72, light), (1.0, light))),
            NEGATIVE_ACCENT: ramp_lut(((0.0, light), (0.3, acc), (0.6, acc), (0.68, dark), (1.0, dark))),
        }

    def _accent(self) -> tuple[int, int, int]:
        # the most saturated palette color: reads best against pure black and white
        def sat(c):
            return max(c) - min(c)
        return max(self.palette, key=sat)

    def _speed_lines(self, variant: int) -> Image.Image:
        """White radial speed lines on black (L), leaving the center clear for the logo."""
        w, h = self.size
        rng = np.random.default_rng(self.seed * 7919 + variant)
        img = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(img)
        cx, cy = w / 2, h / 2
        far = math.hypot(w, h)
        count = 150
        for k in range(count):
            a = (k + rng.random() * 0.8) / count * 2 * math.pi
            r0 = (0.30 + 0.35 * rng.random() ** 1.5) * w  # inner end, varied: a manga burst
            half = (0.0025 + 0.009 * rng.random()) * 2 * math.pi / 2 * 0.2
            pts = [(cx + math.cos(a) * r0, cy + math.sin(a) * r0),
                   (cx + math.cos(a - half) * far, cy + math.sin(a - half) * far),
                   (cx + math.cos(a + half) * far, cy + math.sin(a + half) * far)]
            d.polygon(pts, fill=255)
        return img

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0 or ctx.index not in self.plan:
            return frame
        look, var = self.plan[ctx.index]
        gray = frame.convert("L")
        # stretch the levels: neon on black has few bright pixels, push them to the ink
        gray = gray.point(lambda v: min(255, int(v * 1.6)))
        lines = self.lines[var]
        if look == INK:
            gray = ImageChops.lighter(gray, lines)  # white lines in the black
        else:
            gray = ImageChops.lighter(gray, lines.point(lambda v: v * 3 // 4))  # -> dark ink lines
        out = gray.convert("RGB").point(self.luts[look])
        alpha = min(1.0, self.intensity)
        return out if alpha >= 0.999 else Image.blend(frame, out, alpha)
