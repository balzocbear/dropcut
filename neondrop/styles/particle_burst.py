"""Particle Burst: particles explode from the logo on kicks, a storm on drops."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from neondrop.styles import register
from neondrop.styles.base import FrameContext, Style


@register
class ParticleBurst(Style):
    name = "particle-burst"
    title = "Particle Burst"
    description = "Sparks explode out of the logo on every kick, and a full storm hits on drops."

    max_particles = 2500

    def setup(self) -> None:
        self.pos = np.zeros((0, 2), dtype=np.float32)
        self.vel = np.zeros((0, 2), dtype=np.float32)
        self.life = np.zeros(0, dtype=np.float32)
        self.max_life = np.zeros(0, dtype=np.float32)
        self.size_ = np.zeros(0, dtype=np.float32)
        self.cidx = np.zeros(0, dtype=np.int32)

    def _emit(self, n: int, speed: float, radius: float) -> None:
        n = min(n, self.max_particles - len(self.life))
        if n <= 0:
            return
        a = self.rng.random(n) * math.tau
        r = radius * (0.9 + 0.2 * self.rng.random(n))
        pos = np.stack([self.cx + np.cos(a) * r, self.cy + np.sin(a) * r], axis=1)
        v = speed * self.s * (0.4 + self.rng.random(n))
        vel = np.stack([np.cos(a) * v, np.sin(a) * v], axis=1)
        life = 0.6 + 1.2 * self.rng.random(n)
        self.pos = np.concatenate([self.pos, pos.astype(np.float32)])
        self.vel = np.concatenate([self.vel, vel.astype(np.float32)])
        self.life = np.concatenate([self.life, life.astype(np.float32)])
        self.max_life = np.concatenate([self.max_life, life.astype(np.float32)])
        self.size_ = np.concatenate([self.size_, (2 + 6 * self.rng.random(n)).astype(np.float32)])
        self.cidx = np.concatenate([self.cidx, self.rng.integers(0, len(self.palette), n).astype(np.int32)])

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        ring = self.logo_radius * 1.05
        if ctx.onset:
            self._emit(int(60 + 140 * ctx.bass), 900 + 600 * ctx.energy, ring)
        if ctx.is_drop:
            self._emit(900, 1800, ring)
        if ctx.high > 0.4:  # gentle sparkle stream from the highs
            self._emit(int(6 * ctx.high), 300, ring * 1.2)

        # physics
        dt = ctx.dt
        self.pos += self.vel * dt
        self.vel *= 0.12**dt  # drag
        self.vel[:, 1] += 120 * self.s * dt  # light gravity
        self.life -= dt
        alive = self.life > 0
        for name in ("pos", "vel", "life", "max_life", "size_", "cidx"):
            setattr(self, name, getattr(self, name)[alive])

        d = ImageDraw.Draw(layer)
        fade = self.life / self.max_life
        boost = 0.8 + 0.6 * ctx.energy
        palette = np.array(self.palette, dtype=np.float32)
        colors = np.clip(palette[self.cidx] * (fade * boost)[:, None], 0, 255).astype(np.uint8)
        radii = self.size_ * self.s * (0.5 + 0.5 * fade)
        for (x, y), r, c in zip(self.pos, radii, colors):
            d.ellipse((x - r, y - r, x + r, y + r), fill=(int(c[0]), int(c[1]), int(c[2])))

        # soft ring that marks where particles are born
        r = ring * (1 + 0.08 * ctx.kick)
        d.ellipse((self.cx - r, self.cy - r, self.cx + r, self.cy + r),
                  outline=tuple(int(v * (0.2 + 0.5 * ctx.kick)) for v in self.color(0)),
                  width=max(2, int(4 * self.s)))
