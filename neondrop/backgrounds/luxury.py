"""Luxury: black marble with gold veins, drifting gold bokeh, light sweeps and a gold dust burst."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._kit import Particles, col, mixc, soft_sprite, stamp, tile_noise
from neondrop.backgrounds.base import Background
from neondrop.styles.base import FrameContext

LOW = 4  # bokeh / light layer resolution divider
FIELD = 8  # soft light math (numpy) resolution divider
GOLD = (222, 168, 78)


@BACKGROUNDS.register
class Luxury(Background):
    name = "luxury"
    title = "Black & Gold"
    description = ("Premium black and gold: glossy marble with gold veins, drifting gold bokeh, "
                   "an elegant light sweep on kicks and a burst of gold dust on the drop.")
    default_logo_fx = ("shine",)
    default_fx = ("lens-flare",)
    vignette = 0.5

    n_bokeh = 34
    n_glints = 70

    def setup(self) -> None:
        W, H, s = self.width, self.height, self.s
        self.lw, self.lh = max(8, W // LOW), max(8, H // LOW)
        # metal color: gold, tinted by the palette (a gold palette stays pure gold)
        self.metal = mixc(GOLD, self.palette[0], 0.25)
        self.metal2 = mixc(GOLD, self.palette[-1], 0.22)
        self.hi = mixc(self.metal, (255, 245, 225), 0.5)
        self.cmat = np.stack([self.metal * 0.9, self.hi, self.hi]).astype(np.float32)
        self._make_marble()

        self.fw, self.fh = max(8, W // FIELD), max(8, H // FIELD)
        yy, xx = np.mgrid[0 : self.fh, 0 : self.fw].astype(np.float32)
        self.xn = xx / self.fw
        self.yn = yy / self.fw
        self.aspect = self.fh / self.fw
        dx = self.xn - 0.5
        dy = self.yn - self.aspect / 2
        self.rad = np.sqrt(dx * dx + dy * dy)
        self.r_logo = self.logo_radius / W
        self.halo = np.exp(-(((self.rad - self.r_logo * 1.12) / (self.r_logo * 0.45)) ** 2))
        self.diag = (self.xn * 0.80 + self.yn * 0.60)  # sweep axis

        r = self.rng
        n = self.n_bokeh
        self.bx = r.uniform(0, 1, n)
        self.by = r.uniform(0, 1, n)
        self.bz = r.uniform(0, 1, n)  # 0 far (small, dim) .. 1 near (big, blurry)
        self.bp = r.uniform(0, math.tau, n)
        self.bc = r.integers(0, 3, n)
        m = self.n_glints
        self.gx = r.uniform(0, 1, m)
        self.gy = r.uniform(0, 1, m)
        self.gp = r.uniform(0, math.tau, m)
        self.gf = r.uniform(0.6, 1.6, m)
        self.dust = Particles()
        self.sweeps: list[float] = []
        self.last_sweep = -10.0
        self.burst_t = -10.0
        self.time = 0.0
        self._sprites: dict[int, Image.Image] = {}

    def _make_marble(self) -> None:
        """Static glossy black marble with thin gold veins (computed at 1/2 res, upscaled once)."""
        W, H = self.width, self.height
        hw, hh = max(8, W // 2), max(8, H // 2)
        warp1 = tile_noise(hh, hw, hw / 1.5, self.seed + 41, beta=2.2)
        warp2 = tile_noise(hh, hw, hw / 6.0, self.seed + 42, beta=1.7)
        cloud = tile_noise(hh, hw, hw / 3.0, self.seed + 43, beta=1.8)
        yy, xx = np.mgrid[0:hh, 0:hw].astype(np.float32)
        u = xx / hw
        v = yy / hw
        w = warp1 * 2.0 + warp2 * 0.12
        p1 = np.sin((u * 0.9 + v * 0.55) * 1.9 + w * 1.7)
        p2 = np.sin((u * -0.5 + v * 0.8) * 2.2 + w * 2.4 + 1.7)
        p3 = np.sin((u * 0.3 + v * 0.9) * 3.3 + w * 2.0 + 0.6)
        vein_gold = np.clip(1 - np.abs(p1) * 32, 0, 1) * smooth(np.clip(cloud * 2.4 - 0.5, 0, 1))
        vein_gold = np.maximum(vein_gold, np.clip(1 - np.abs(p3) * 60, 0, 1) * 0.55 * cloud)
        vein_soft = np.clip(1 - np.abs(p2) * 6, 0, 1) ** 2 * cloud
        base = col((9, 8, 8)) + col((20, 17, 14)) * (cloud ** 2)[..., None]
        img = base + col((34, 31, 30)) * vein_soft[..., None] * 0.7
        img += self.metal * vein_gold[..., None] * 0.55
        # glossy diagonal sheen baked in (very subtle)
        sheen = np.exp(-(((u * 0.8 - v * 0.35) - 0.15) / 0.35) ** 2) * 0.35
        img *= (1 + sheen)[..., None]
        half = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
        self.marble = half
        lw, lh = max(8, W // FIELD), max(8, H // FIELD)
        vg = Image.fromarray(np.clip(vein_gold * 255, 0, 255).astype(np.uint8), "L")
        self.vein_low = np.asarray(vg.resize((lw, lh), Image.BILINEAR), dtype=np.float32) / 255

    def _sprite(self, r: int) -> Image.Image:
        r = max(2, int(r))
        if r not in self._sprites:
            self._sprites[r] = soft_sprite(r, hardness=0.82, ring=0.55)
        return self._sprites[r]

    # -- gold dust ------------------------------------------------------------------

    def _burst(self, n: int) -> None:
        r = self.rng
        s = self.s
        ang = r.uniform(0, math.tau, n)
        sp = (r.uniform(0.2, 1.0, n) ** 0.7) * 1500 * s
        start = self.logo_radius * r.uniform(0.6, 1.0, n)
        self.dust.spawn(x=self.cx + np.cos(ang) * start, y=self.cy + np.sin(ang) * start,
                        vx=np.cos(ang) * sp, vy=np.sin(ang) * sp - 150 * s,
                        life=r.uniform(1.2, 3.2, n), size=r.uniform(0.8, 2.6, n),
                        seed=r.uniform(0, 100, n), z=r.integers(0, 3, n))

    def _step_dust(self, ctx: FrameContext) -> None:
        p = self.dust
        if not len(p):
            return
        dt, s = ctx.dt, self.s
        p.age += dt
        drag = math.exp(-2.6 * dt)
        p.vx *= drag
        p.vy = p.vy * drag + 120 * s * dt  # slowly falls like glitter
        p.x += p.vx * dt
        p.y += p.vy * dt
        p.keep(p.age < p.life)

    # -- frame ------------------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        dt = ctx.dt
        self.time += dt * (1 + 0.4 * ctx.energy + 1.5 * ctx.drop)
        t = self.time
        if ctx.is_drop:
            self.burst_t = ctx.t
            self._burst(420)
            self.sweeps.append(ctx.t)
        if (ctx.onset or ctx.kick > 0.85) and ctx.t - self.last_sweep > 0.35:
            self.sweeps.append(ctx.t)
            self.last_sweep = ctx.t
        self.sweeps = [t0 for t0 in self.sweeps if ctx.t - t0 < 0.9]
        self._step_dust(ctx)
        burst = math.exp(-(ctx.t - self.burst_t) / 0.5) if ctx.t >= self.burst_t else 0.0

        # ---- light layer (1/4 res): soft pool of light, sweeps, glinting veins, ring glow ----
        lx = 0.5 + 0.25 * math.sin(t * 0.21)
        ly = self.aspect * (0.35 + 0.15 * math.sin(t * 0.17 + 1))
        pool = np.exp(-(((self.xn - lx) ** 2 + (self.yn - ly) ** 2) / 0.18)) * (0.12 + 0.08 * ctx.bass)
        sweep = np.zeros_like(pool)
        for t0 in self.sweeps:
            age = (ctx.t - t0) / 0.9
            pos = -0.3 + age * 2.0
            sweep += np.exp(-(((self.diag - pos) / 0.07) ** 2)) * (1 - age) ** 1.5
        glow = pool + sweep * 0.42 + self.halo * (0.05 + 0.10 * ctx.kick + 0.35 * burst)
        veins = self.vein_low * (0.25 + 0.2 * ctx.bass + sweep * 2.2 + 1.2 * burst)
        fl = (np.exp(-(self.rad / (0.1 + 0.5 * (1 - burst))) ** 2) * (burst * 0.8) if burst > 0.01
              else np.zeros_like(glow))
        img = np.stack([glow, veins, fl], -1) @ self.cmat
        low = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
        low = low.resize((self.lw, self.lh), Image.BILINEAR)

        # ---- gold bokeh (out of focus discs, depth of field) ----
        k = 1 / LOW
        cols = [self.metal, self.metal2, self.hi]
        for i in range(self.n_bokeh):
            z = self.bz[i]
            x = (self.bx[i] + 0.012 * math.sin(t * 0.3 + self.bp[i]) + t * 0.004 * (0.3 + z)) % 1.15 - 0.075
            y = (self.by[i] - t * 0.010 * (0.3 + z)) % 1.15 - 0.075
            rad = (14 + 70 * z ** 1.5) * s * k
            tw = 0.55 + 0.45 * math.sin(t * 0.9 + self.bp[i])
            amt = (0.10 + 0.22 * (1 - z)) * tw * (1 + 0.5 * ctx.kick + 1.2 * burst)
            stamp(low, self._sprite(int(rad)), x * self.lw, y * self.lh, cols[self.bc[i]], amt)
        # dust glow
        p = self.dust
        if len(p):
            gl = Image.new("RGB", low.size)
            gd = ImageDraw.Draw(gl)
            fade = np.clip(1 - p.age / p.life, 0, 1)
            for x, y, sz, f, ci in zip(p.x.tolist(), p.y.tolist(), p.size.tolist(), fade.tolist(), p.z.tolist()):
                c = tuple(int(v * 0.5 * f) for v in cols[int(ci)])
                r = (2 + sz * 2) * s * k
                gd.ellipse((x * k - r, y * k - r, x * k + r, y * k + r), fill=c)
            low = ImageChops.add(low, gl.filter(ImageFilter.GaussianBlur(1.5)))
        # add the light to the marble at half size, then a cheap 2x (the light is soft anyway)
        half = ImageChops.add(self.marble, low.resize(self.marble.size, Image.BILINEAR))
        frame = half.resize((W, H), Image.NEAREST) if half.size != (W, H) else half

        # ---- sharp: logo frame rings, sparkles, dust ----
        d = ImageDraw.Draw(frame)
        R = self.logo_radius * (1.12 + 0.02 * ctx.kick + 0.05 * burst)
        ring_c = tuple(int(min(255, v * (0.55 + 0.25 * ctx.kick + 0.5 * burst))) for v in self.metal)
        d.ellipse((self.cx - R, self.cy - R, self.cx + R, self.cy + R), outline=ring_c, width=max(1, int(2.2 * s)))
        R2 = R * 1.05
        thin = tuple(int(v * 0.45) for v in ring_c)
        d.ellipse((self.cx - R2, self.cy - R2, self.cx + R2, self.cy + R2), outline=thin, width=max(1, int(1 * s)))
        # a glint that travels around the ring
        a0 = math.degrees(t * 0.9) % 360
        d.arc((self.cx - R, self.cy - R, self.cx + R, self.cy + R), a0, a0 + 28,
              fill=tuple(int(v) for v in self.hi), width=max(1, int(3 * s)))
        d.arc((self.cx - R, self.cy - R, self.cx + R, self.cy + R), a0 + 180, a0 + 195,
              fill=tuple(int(v * 0.8) for v in self.hi), width=max(1, int(2.5 * s)))

        # twinkling glints (4-point stars)
        for i in range(self.n_glints):
            ph = math.sin(ctx.t * 2.2 * self.gf[i] + self.gp[i])
            v = max(0.0, ph) ** 8 + 0.6 * ctx.kick * (i % 3 == 0) + 0.8 * burst
            if v < 0.08:
                continue
            x = self.gx[i] * W
            y = ((self.gy[i] - t * 0.006) % 1.0) * H
            L = (3 + 14 * min(v, 1.5)) * s
            c = tuple(int(min(255, cc * min(1.0, v))) for cc in self.hi)
            d.line((x - L, y, x + L, y), fill=c, width=1)
            d.line((x, y - L * 0.7, x, y + L * 0.7), fill=c, width=1)
            r = 1.2 * s
            d.ellipse((x - r, y - r, x + r, y + r), fill=c)
        if len(p):
            fade = np.clip(1 - p.age / p.life, 0, 1)
            spark = 0.5 + 0.5 * np.sin(p.seed * 7 + ctx.t * 18)
            for x, y, sz, f, sp, ci in zip(p.x.tolist(), p.y.tolist(), p.size.tolist(), fade.tolist(),
                                           spark.tolist(), p.z.tolist()):
                lum = f * (0.5 + 0.7 * sp)
                c = tuple(int(min(255, v * lum)) for v in cols[int(ci)])
                r = sz * s
                d.ellipse((x - r, y - r, x + r, y + r), fill=c)
        return frame


def smooth(x: np.ndarray) -> np.ndarray:
    return x * x * (3 - 2 * x)
