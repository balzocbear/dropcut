"""Fire: a roaring flame field, embers that burst upward on kicks and an eruption on the drop."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._kit import Particles, col, mixc, sample, sample2d, smoothstep, tile_noise, upscale
from neondrop.backgrounds.base import Background
from neondrop.styles.base import FrameContext

LOW = 8  # flame field resolution divider


@BACKGROUNDS.register
class Fire(Background):
    name = "fire"
    title = "Inferno"
    description = ("Inferno: a roaring wall of flames rises from the bottom, embers burst upward "
                   "on every kick and the fire erupts on the drop.")
    default_logo_fx = ("pulse", "shake")
    default_fx = ("camera-shake", "chroma-burst")
    vignette = 0.35

    def setup(self) -> None:
        W, H = self.width, self.height
        self.lw, self.lh = max(8, W // LOW), max(8, H // LOW)
        self.tex_a = tile_noise(256, 256, 64, self.seed + 21, beta=1.5)
        self.tex_b = tile_noise(256, 256, 28, self.seed + 22, beta=1.3)
        self.tex_s = tile_noise(256, 256, 90, self.seed + 23, beta=1.8)
        yy, xx = np.mgrid[0 : self.lh, 0 : self.lw].astype(np.float32)
        self.xn = xx / self.lw  # 0..1 across
        self.yn = yy / self.lw  # 0..aspect down
        self.ux = self.xn[0]
        self.uy = self.yn[:, 0]
        self.aspect = self.lh / self.lw
        self.yb = (self.lh - 1 - yy) / self.lh  # 0 at the bottom, 1 at the top
        edge = np.abs(self.xn - 0.5) * 2
        self.side = (0.55 + 0.9 * edge ** 2.2)  # flames climb higher on the sides: they frame the logo
        dx = (xx - self.lw / 2) / self.lw
        dy = (yy - self.lh / 2) / self.lw
        self.rad = np.sqrt(dx * dx + dy * dy)
        r_logo = self.logo_radius / W
        self.calm = 1 - 0.45 * np.exp(-((self.rad / (r_logo * 1.3)) ** 2))
        self.ring = np.exp(-(((self.rad - r_logo * 1.15) / (r_logo * 0.35)) ** 2))
        self.lut = self._make_lut()
        self.ring_c = (self.ring * self.calm)[..., None] * self.lut[150]  # warm glow framing the logo
        self.sparks = Particles()
        self.erupt_t = -10.0
        self.time = 0.0
        r = self.rng
        self.ash = r.uniform(0, 1, (3, 360)).astype(np.float32)  # x, y, speed of drifting ash
        self.c_ember = [mixc((255, 165, 55), self.palette[0], 0.3), mixc((255, 120, 40), self.palette[0], 0.2),
                        col((255, 190, 90))]

    def _make_lut(self) -> np.ndarray:
        """256-entry color ramp: smoke black -> deep red -> palette tinted orange -> white-hot."""
        p0, p1 = self.palette[0], self.color(1)
        stops = [
            (0.00, col((0, 0, 0))),
            (0.16, col((34, 4, 2))),
            (0.32, mixc((150, 22, 6), p0, 0.35)),
            (0.52, mixc((238, 92, 12), p0, 0.30)),
            (0.70, mixc((255, 168, 36), p1, 0.22)),
            (0.86, col((255, 226, 130))),
            (1.00, col((255, 252, 230))),
        ]
        lut = np.zeros((256, 3), dtype=np.float32)
        xs = np.linspace(0, 1, 256)
        for c in range(3):
            lut[:, c] = np.interp(xs, [s[0] for s in stops], [s[1][c] for s in stops])
        return lut

    # -- embers -----------------------------------------------------------------

    def _spawn(self, n: int, burst: float = 0.0, center: bool = False) -> None:
        if n <= 0:
            return
        r = self.rng
        W, H, s = self.width, self.height, self.s
        if center:
            x = self.cx + r.normal(0, 0.18 * W, n)
            y = H - r.uniform(0, 0.2 * H, n)
        else:
            x = r.uniform(-0.05 * W, 1.05 * W, n)
            y = H - r.uniform(0, 0.25 * H, n) * (0.4 + burst)
        speed = r.uniform(180, 520, n) * s * (1 + 1.6 * burst)
        ang = -math.pi / 2 + r.normal(0, 0.25 + 0.2 * burst, n)
        self.sparks.spawn(
            x=x, y=y, vx=np.cos(ang) * speed, vy=np.sin(ang) * speed,
            life=r.uniform(1.0, 2.8, n), size=r.uniform(0.6, 1.8, n) * (1 + 0.5 * burst),
            seed=r.uniform(0, 100, n), z=r.integers(0, 3, n),
        )

    def _step_sparks(self, ctx: FrameContext) -> None:
        p = self.sparks
        dt, s = ctx.dt, self.s
        if len(p):
            p.age += dt
            wob = np.sin(p.seed + ctx.t * (2.0 + (p.seed % 3)))
            p.vx += wob * 260 * s * dt
            p.vy -= 60 * s * dt  # hot air keeps lifting them
            p.vx *= 1 - 0.6 * dt
            p.vy *= 1 - 0.35 * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.keep((p.age < p.life) & (p.y > -40 * s))

    # -- frame --------------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        dt = ctx.dt
        self.time += dt * (1 + 0.6 * ctx.energy + 1.5 * ctx.drop)
        t = self.time
        if ctx.is_drop:
            self.erupt_t = ctx.t
            self._spawn(200, burst=1.0, center=True)
            self._spawn(90, burst=0.6)
        erupt = math.exp(-max(0.0, ctx.t - self.erupt_t) / 0.55) if ctx.t >= self.erupt_t else 0.0
        if ctx.onset or ctx.kick > 0.85:
            self._spawn(int(10 + 22 * ctx.kick), burst=0.35 * ctx.kick)
        self._spawn(int(self.rng.poisson(0.6 + 2.0 * ctx.energy)), burst=0.0)
        self._step_sparks(ctx)

        # ---- flame field (1/8 res) ----
        x, y = self.xn, self.yn
        ux, uy = self.ux, self.uy
        # heat shimmer: the whole field wobbles sideways, more as it rises
        sway = (np.sin(y * 9 + t * 2.3) * 0.016 + np.sin(y * 23 - t * 4.1) * 0.007) * (0.4 + self.yb)
        # flame tongues: noise stretched vertically and advected upward at two speeds
        a = sample2d(self.tex_a, (x + sway) * 170, (y + t * 0.62) * 62)
        b = sample(self.tex_b, ux * 300 + 40, (uy + t * 1.25) * 120)
        n = a * 0.62 + b * 0.48 - 0.05
        tall = sample(self.tex_s, ux * 90 + t * 9, np.array([t * 14.0], dtype=np.float32))[0]  # moving tall tongues
        height = (0.25 + 0.10 * ctx.bass + 0.08 * ctx.kick + 0.05 * ctx.energy + 0.95 * erupt)
        height = height * self.side * (0.75 + 0.6 * tall)[None, :]
        g = 1 - self.yb / np.maximum(height, 1e-3)
        flame = np.clip(g * 1.7 - (1 - n) * 1.55 + 0.2, 0, 1)
        heat = flame * np.sqrt(flame) * (0.86 + 0.2 * ctx.kick + 0.2 * erupt)
        # back layer: big, dim, slow flames far behind (depth)
        bk = sample(self.tex_a, ux * 70 + 100, (uy + t * 0.3) * 30)
        gb = 1 - self.yb / np.maximum(height * 1.9 + 0.08, 1e-3)
        back = np.clip(gb * 1.5 - (1 - bk) * 1.3, 0, 1) * 0.42
        heat = np.maximum(heat, back * (1 + 0.3 * ctx.bass))
        # smoke: slow dark clouds rising, lit from below by the fire
        sm = sample(self.tex_s, ux * 110 + t * 2, (uy + t * 0.16) * 70)
        glow_h = np.exp(-np.maximum(self.yb - height * 0.7, 0) / (0.22 + 0.2 * ctx.bass + 0.5 * erupt))
        idx = np.clip(heat * 255, 0, 255).astype(np.uint8)
        img = self.lut[idx]
        haze = 0.22 + 0.8 * glow_h + 0.25 * (1 - self.yb) ** 2
        smoke = smoothstep(0.42, 0.75, sm)
        amb = (haze * (0.35 + 0.65 * smoke)) * self.calm
        img += amb[..., None] * (self.lut[105] * (0.38 + 0.25 * ctx.bass + 0.35 * erupt))
        img *= (1 - 0.45 * smoke * (1 - glow_h))[..., None]  # dark smoke curls on top
        img += self.ring_c * (0.10 + 0.25 * ctx.kick + 0.5 * erupt)
        if erupt > 0.02:
            img += (np.exp(-(self.yb / (0.2 + 0.5 * erupt))) * erupt * 0.45)[..., None] * self.lut[215]
        low = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")

        # ---- ember glows (low res) ----
        p = self.sparks
        heat_p = np.clip(1 - p.age / p.life, 0, 1) if len(p) else np.zeros(0)
        k = 1 / LOW
        glow = Image.new("RGB", low.size)
        gd = ImageDraw.Draw(glow)
        data = np.stack([p.x, p.y, p.vx, p.vy, p.size, heat_p, p.z], 1).tolist() if len(p) else []
        for px, py, vx, vy, sz, h, ci in data:
            if h < 0.15:
                continue
            c = self._ember_color(h, int(ci), 0.5)
            r = (1.5 + sz) * s * k * 3
            gd.ellipse((px * k - r, py * k - r, px * k + r, py * k + r), fill=c)
        low = ImageChops.add(low.filter(ImageFilter.GaussianBlur(0.7)), glow.filter(ImageFilter.GaussianBlur(1.2)))
        frame = upscale(low, (W, H))

        # ---- sharp embers: motion-blurred streaks ----
        d = ImageDraw.Draw(frame)
        ax, ay, av = self.ash
        yy = (ay - t * (0.02 + 0.05 * av)) % 1.0
        xx = (ax + 0.02 * np.sin(t * (0.7 + av) + ay * 20)) % 1.0
        glowk = 0.4 + 0.6 * (1 - yy)  # ash glows more close to the fire
        for lvl in range(3):
            sel = (av * 3).astype(int) == lvl
            v = (110 + 70 * lvl) * (1 + 0.6 * ctx.kick + erupt)
            pts = list(zip((xx[sel] * W).tolist(), (yy[sel] * H).tolist()))
            c = self.lut[min(255, int(110 + 40 * lvl))] * v / 255 * float(glowk[sel].mean())
            d.point(pts, fill=tuple(int(min(255, x)) for x in c))
        streak = 0.035
        for px, py, vx, vy, sz, h, ci in data:
            if h <= 0.02:
                continue
            c = self._ember_color(h, int(ci), 1.0)
            w = max(1, int(sz * 2.2 * s * (0.5 + 0.5 * h)))
            d.line((px, py, px - vx * streak, py - vy * streak), fill=c, width=w)
        return frame

    def _ember_color(self, h: float, ci: int, k: float) -> tuple[int, int, int]:
        """Cooling ember: white-yellow when fresh, palette-tinted orange, then dim red."""
        base = self.c_ember[ci % len(self.c_ember)]
        if h > 0.6:
            c = base + (np.array((255, 250, 220)) - base) * ((h - 0.6) / 0.4)
        else:
            c = base * (0.35 + 0.65 * h / 0.6) * np.array((1.0, 0.7 + 0.3 * h / 0.6, 0.6 + 0.4 * h / 0.6))
        c = c * k * min(1.0, h * 3)
        return (int(min(255, c[0])), int(min(255, c[1])), int(min(255, c[2])))
