"""Ocean: god rays and caustics from the surface, rising bubbles and a surge of light on the drop."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._kit import Particles, Scroller, mixc, tile_noise, upscale
from neondrop.backgrounds.base import Background
from neondrop.styles.base import FrameContext

LOW = 8  # god rays / water color
MID = 4  # caustics


@BACKGROUNDS.register
class Ocean(Background):
    name = "ocean"
    title = "Deep Ocean"
    description = ("Underwater: god rays and dancing caustics from the surface, bubbles that rise "
                   "with every kick and a surge of light on the drop.")
    default_logo_fx = ("pulse", "wobble")
    default_fx = ("ripple", "light-leak")
    vignette = 0.4

    n_snow = 260

    def setup(self) -> None:
        W, H = self.width, self.height
        self.lw, self.lh = max(8, W // LOW), max(8, H // LOW)
        self.mw, self.mh = max(8, W // MID), max(8, H // MID)
        p = self.palette
        # water colors: natural teal blended with the palette
        self.c_top = mixc(mixc((40, 200, 235), self.color(1), 0.22), (255, 255, 255), 0.2)
        self.c_mid = mixc(mixc((0, 80, 150), self.color(2), 0.25), (0, 0, 0), 0.25)
        self.c_deep = mixc(mixc((0, 10, 30), self.color(2), 0.15), (0, 0, 0), 0.4)
        self.c_ray = mixc(mixc((170, 250, 255), self.color(1), 0.3), (255, 255, 255), 0.2)
        self.c_glow = mixc(p[0], (255, 255, 255), 0.3)

        yy, xx = np.mgrid[0 : self.lh, 0 : self.lw].astype(np.float32)
        xn = xx / self.lw
        yn = yy / self.lw
        aspect = self.lh / self.lw
        depth = yn / aspect  # 0 at the surface, 1 at the bottom
        self.depth = depth
        g1 = np.clip(depth / 0.55, 0, 1)[..., None]
        g2 = np.clip((depth - 0.55) / 0.45, 0, 1)[..., None]
        self.water = (self.c_top * (1 - g1) + self.c_mid * g1) * (1 - g2) + self.c_deep * g2
        self.water *= (0.55 + 0.45 * np.exp(-depth * 1.8))[..., None]
        # god rays: angle from a light source above the frame
        self.src = (0.5, -0.45)
        self.xn, self.yn = xn, yn
        self.ray_fall = np.exp(-depth * 1.3)
        dx = xn - 0.5
        dy = yn - aspect / 2
        self.rad = np.sqrt(dx * dx + dy * dy)
        r_logo = self.logo_radius / W
        self.r_logo = r_logo
        self.calm = 1 - 0.4 * np.exp(-((self.rad / (r_logo * 1.25)) ** 2))
        self.halo = np.exp(-(((self.rad - r_logo * 1.2) / (r_logo * 0.6)) ** 2))

        # caustics: two ridged noise layers scrolling past each other (1/4 res)
        mw, mh = self.mw, self.mh
        n1 = tile_noise(mh, mw, mw / 3.0, self.seed + 31, beta=2.8)
        n2 = tile_noise(mh, mw, mw / 2.5, self.seed + 32, beta=2.8)
        self.ca = Scroller((1 - np.abs(2 * n1 - 1)) ** 7)
        self.cb = Scroller((1 - np.abs(2 * n2 - 1)) ** 7)
        my = np.arange(mh, dtype=np.float32)[:, None] / mh
        self.caust_fall = (np.exp(-my * 3.5) * 0.75 + 0.06)  # strongest near the surface
        mx = np.arange(mw, dtype=np.float32)[None, :] / mw
        self.mrad = np.sqrt((mx - 0.5) ** 2 + ((my - 0.5) * mh / mw) ** 2)

        self.bubbles = Particles()
        r = self.rng
        self.snow_x = r.uniform(0, 1, self.n_snow).astype(np.float32)
        self.snow_y = r.uniform(0, 1, self.n_snow).astype(np.float32)
        self.snow_z = r.uniform(0.2, 1.0, self.n_snow).astype(np.float32)
        self.snow_p = r.uniform(0, math.tau, self.n_snow).astype(np.float32)
        self.wave_t = -10.0
        self.time = 0.0
        self._spawn_bubbles(25, spread_y=True)

    # -- bubbles ------------------------------------------------------------------

    def _spawn_bubbles(self, n: int, spread_y: bool = False, burst: bool = False) -> None:
        if n <= 0:
            return
        r = self.rng
        W, H, s = self.width, self.height, self.s
        z = r.uniform(0.25, 1.0, n) ** 1.5  # depth: big + fast in front, small + slow behind
        if burst:
            ang = r.uniform(0, math.tau, n)
            dist = self.logo_radius * r.uniform(0.9, 1.3, n)
            x = self.cx + np.cos(ang) * dist
            y = self.cy + np.sin(ang) * dist
            sp = r.uniform(300, 900, n) * s
            vx, vy = np.cos(ang) * sp, np.sin(ang) * sp - 200 * s
        else:
            x = r.uniform(0, W, n)
            y = r.uniform(0, H, n) if spread_y else H + r.uniform(10, 120, n) * s
            vx = np.zeros(n)
            vy = -(60 + 200 * z) * s
        self.bubbles.spawn(x=x, y=y, vx=vx, vy=vy, size=(4 + 22 * z) * s, z=z,
                           seed=r.uniform(0, 100, n), life=r.uniform(4, 9, n))

    def _step_bubbles(self, ctx: FrameContext) -> None:
        b = self.bubbles
        if not len(b):
            return
        dt, s = ctx.dt, self.s
        b.age += dt
        rise = -(60 + 200 * b.z) * s * (1 + 0.6 * ctx.kick + 1.5 * ctx.drop)
        b.vy += (rise - b.vy) * min(1.0, dt * 2.5)
        b.vx *= 1 - min(1.0, dt * 2.0)
        b.x += (b.vx + np.sin(ctx.t * 3 + b.seed) * 30 * s * b.z) * dt
        b.y += b.vy * dt
        b.keep((b.y > -60 * s) & (b.age < b.life + 6))

    # -- frame --------------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        dt = ctx.dt
        self.time += dt * (1 + 0.5 * ctx.energy + 1.2 * ctx.drop)
        t = self.time
        if ctx.is_drop:
            self.wave_t = ctx.t
            self._spawn_bubbles(110, burst=True)
        if ctx.onset or ctx.kick > 0.85:
            self._spawn_bubbles(int(4 + 8 * ctx.kick))
        self._spawn_bubbles(int(self.rng.poisson(0.25 + 0.8 * ctx.energy)))
        self._step_bubbles(ctx)
        wave_age = ctx.t - self.wave_t
        surge = math.exp(-wave_age / 0.7) if wave_age >= 0 else 0.0

        # ---- water + god rays (1/8 res) ----
        sx = self.src[0] + 0.08 * math.sin(t * 0.13)
        ang = np.arctan2(self.xn - sx, self.yn - self.src[1])
        r1 = 0.5 + 0.5 * np.sin(ang * 31 + t * 0.35)
        r2 = 0.5 + 0.5 * np.sin(ang * 53 - t * 0.55 + 1.3)
        r3 = 0.5 + 0.5 * np.sin(ang * 17 + t * 0.21 + 4.0)
        rays = (r1 * r2) ** 2 * 0.9 + r3 ** 4 * 0.6
        ray_k = 0.55 + 0.35 * ctx.bass + 0.45 * ctx.kick + 1.4 * surge
        img = self.water * (0.85 + 0.25 * ctx.bass + 0.25 * surge)
        img = img + (rays * self.ray_fall * ray_k)[..., None] * self.c_ray * 0.55
        img *= self.calm[..., None]
        img += self.halo[..., None] * self.c_glow * (0.06 + 0.10 * ctx.bass + 0.25 * surge)
        low = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")

        # ---- soft depth-of-field particles (far marine snow, 1/8 res) ----
        gl = Image.new("RGB", low.size)
        gd = ImageDraw.Draw(gl)
        k = 1 / LOW
        sy = (self.snow_y - t * 0.006 * self.snow_z) % 1.0
        sxp = (self.snow_x + 0.01 * np.sin(t * 0.4 + self.snow_p)) % 1.0
        far = self.snow_z < 0.45
        for x, y, z in zip((sxp[far] * W).tolist(), (sy[far] * H).tolist(), self.snow_z[far].tolist()):
            r = (1.0 + 2.5 * (0.45 - z)) * s * k * 3
            v = int(50 + 70 * z)
            gd.ellipse((x * k - r, y * k - r, x * k + r, y * k + r), fill=(v, v + 10, v + 15))
        low = ImageChops.add(low, gl.filter(ImageFilter.GaussianBlur(0.8)))
        mid = low.resize((self.mw, self.mh), Image.BILINEAR)

        # ---- caustics + shockwave (1/4 res) ----
        mw, mh = self.mw, self.mh
        sp = mw / 9.0
        ca = self.ca.view(t * sp * 0.9, -t * sp * 0.35, mh, mw)
        cb = self.cb.view(-t * sp * 0.6 + 37, t * sp * 0.25 + 11, mh, mw)
        hh, ww = ca.shape
        caust = (ca * 0.35 + cb * 0.35 + ca * cb * 2.5) * self.caust_fall[:hh]
        light = caust * (0.45 + 0.35 * ctx.bass + 0.5 * ctx.kick + 0.7 * surge)
        if surge > 0.01:
            radius = self.r_logo + (1 - math.exp(-wave_age * 2.2)) * 1.3
            ring = np.exp(-(((self.mrad - radius) / (0.03 + 0.05 * wave_age)) ** 2)) * surge * 1.4
            light = light + ring[:hh, :ww]
        lt = np.empty((mh, mw), dtype=np.uint8)
        lt[:] = 0
        lt[:hh, :ww] = (255 * (1 - np.exp(-light))).astype(np.uint8)
        L = Image.fromarray(lt, "L")
        cr = self.c_ray * 0.8
        colored = Image.merge("RGB", [L.point([int(v * c / 255) for v in range(256)]) for c in cr])
        mid = ImageChops.add(mid, colored)
        frame = upscale(mid, (W, H))

        # ---- sharp: near marine snow, bubbles ----
        d = ImageDraw.Draw(frame)
        near = ~far
        pts = list(zip((sxp[near] * W).tolist(), (sy[near] * H).tolist()))
        v = int(150 + 60 * ctx.kick)
        d.point(pts, fill=(v, min(255, v + 25), min(255, v + 35)))
        b = self.bubbles
        if len(b):
            rim = mixc(self.c_ray, (255, 255, 255), 0.4)
            for x, y, r, z in zip(b.x.tolist(), b.y.tolist(), b.size.tolist(), b.z.tolist()):
                lum = 0.35 + 0.65 * z
                c = tuple(int(min(255, v * lum)) for v in rim)
                wdt = max(1, int(r * 0.12))
                d.ellipse((x - r, y - r, x + r, y + r), outline=c, width=wdt)
                hr = r * 0.28
                d.ellipse((x - r * 0.45 - hr, y - r * 0.45 - hr, x - r * 0.45 + hr, y - r * 0.45 + hr),
                          fill=tuple(min(255, int(v * 1.2)) for v in c))
        return frame


def smooth01(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)
