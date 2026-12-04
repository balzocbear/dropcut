"""Thunderstrike: lightning bolts strike the logo on every kick."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PIL import Image, ImageDraw

from neondrop import fx
from neondrop.palette import mix, scale
from neondrop.styles import register
from neondrop.styles.base import FrameContext, LogoTransform, Style

Point = tuple[float, float]


@dataclass
class Bolt:
    born: float
    paths: list[list[Point]]
    color: tuple[int, int, int]
    power: float


@register
class Thunderstrike(Style):
    name = "thunderstrike"
    title = "Thunderstrike"
    description = "Lightning bolts strike the logo on every kick, an electric storm hits on the drop."

    life = 0.28
    bloom_strength = 1.6
    bloom_radius = 22.0

    def setup(self) -> None:
        self.bolts: list[Bolt] = []
        self.count = 0

    def _lightning(self, a: Point, b: Point, depth: int, rough: float) -> list[Point]:
        """Midpoint displacement: a jagged line from a to b."""
        pts = [a, b]
        for _ in range(depth):
            out = [pts[0]]
            for p, q in zip(pts, pts[1:]):
                mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
                length = math.hypot(q[0] - p[0], q[1] - p[1])
                nx, ny = -(q[1] - p[1]) / (length + 1e-6), (q[0] - p[0]) / (length + 1e-6)
                off = float(self.rng.normal(0, rough * length))
                out += [(mx + nx * off, my + ny * off), q]
            pts = out
        return pts

    def _strike(self, t: float, power: float) -> None:
        side = self.rng.random()
        if side < 0.6:  # from the top edge
            start = (float(self.rng.uniform(0, self.width)), -10.0)
        else:  # from a side edge
            start = (-10.0 if self.rng.random() < 0.5 else self.width + 10.0,
                     float(self.rng.uniform(0, self.height * 0.5)))
        ang = math.atan2(start[1] - self.cy, start[0] - self.cx)
        end = (self.cx + math.cos(ang) * self.logo_radius, self.cy + math.sin(ang) * self.logo_radius)
        main = self._lightning(start, end, 7, 0.22)
        paths = [main]
        for _ in range(int(self.rng.integers(1, 4))):  # side branches
            i = int(self.rng.integers(len(main) // 5, len(main) * 4 // 5))
            p = main[i]
            br_ang = ang + math.pi + float(self.rng.normal(0, 0.7))
            ln = float(self.rng.uniform(0.08, 0.2)) * self.height
            paths.append(self._lightning(p, (p[0] + math.cos(br_ang) * ln, p[1] + math.sin(br_ang) * ln), 5, 0.25))
        self.bolts.append(Bolt(t, paths, self.color(self.count), power))
        self.count += 1

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        if ctx.onset:
            for _ in range(1 + int(2 * ctx.bass)):
                self._strike(ctx.t, 0.7 + 0.5 * ctx.bass)
        if ctx.is_drop:
            for _ in range(7):
                self._strike(ctx.t, 1.4)
        self.bolts = [b for b in self.bolts if ctx.t - b.born < self.life]

        d = ImageDraw.Draw(layer)
        white = (255, 255, 255)
        for b in self.bolts:
            age = (ctx.t - b.born) / self.life
            flicker = 1.0 if (ctx.index % 2 == 0 or age < 0.3) else 0.55
            k = (1 - age) * b.power * flicker
            for j, path in enumerate(b.paths):
                main = j == 0
                d.line(path, fill=scale(b.color, k * 0.6), width=max(2, int((16 if main else 7) * self.s)))
                d.line(path, fill=scale(mix(b.color, white, 0.75), k * 1.3), width=max(1, int((4 if main else 2) * self.s)))

        # crackling electric ring around the logo
        n = 90
        amp = (4 + 26 * ctx.high + 30 * ctx.kick + 40 * ctx.drop) * self.s
        r = self.logo_radius * 1.05
        ring = []
        for i in range(n + 1):
            a = math.tau * i / n
            rr = r + float(self.rng.normal(0, 1)) * amp
            ring.append((self.cx + math.cos(a) * rr, self.cy + math.sin(a) * rr))
        d.line(ring, fill=scale(mix(self.color(0), white, 0.4), 0.5 + 0.8 * ctx.kick), width=max(1, int(3 * self.s)))

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        shake = (6 * ctx.kick + 16 * ctx.drop) * self.s
        return LogoTransform(scale=1 + 0.12 * ctx.kick, dx=float(self.rng.normal(0, 1)) * shake,
                             dy=float(self.rng.normal(0, 1)) * shake, halo=0.4 + 0.9 * ctx.kick)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        frame = fx.zoom(frame, 1 + 0.03 * ctx.kick + 0.04 * ctx.drop)
        strike = 0.25 * ctx.kick * ctx.hype + max(0.0, ctx.drop - 0.6) * 1.5
        return fx.flash(frame, mix(self.color(0), (255, 255, 255), 0.6), strike)
