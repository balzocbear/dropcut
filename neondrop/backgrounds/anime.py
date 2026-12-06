"""Anime sky: pastel gradient, drifting cumulus clouds, a glowing sun and falling sakura petals."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._kit import Particles, col, mixc, smoothstep, soft_sprite, stamp, tile_noise, upscale
from neondrop.backgrounds.base import Background
from neondrop.styles.base import FrameContext

LOW = 8  # sky + sun
MID = 4  # clouds + soft petals
SUB = 4  # sub-pixel steps of the cloud drift

# petal outline (unit size, pointing up): rounded teardrop with the little notch at the tip
_T = np.linspace(0, math.tau, 14, endpoint=False)
_PX = 0.55 * np.sin(_T) * (1 - 0.25 * np.cos(_T))
_PY = -np.cos(_T) * 0.9 + 0.1
_NOTCH = np.exp(-((np.angle(np.exp(1j * _T)) / 0.35) ** 2))  # around the top (t = 0)
_PY = _PY + 0.32 * _NOTCH
PETAL = np.stack([_PX, _PY], 1).astype(np.float32)


@BACKGROUNDS.register
class Anime(Background):
    name = "anime"
    title = "Anime Sky"
    description = ("Anime sky: pastel gradient, soft drifting clouds, a glowing sun and sakura petals "
                   "that swirl on kicks and explode into a petal storm on the drop.")
    default_logo_fx = ("pulse", "squash")
    default_fx = ("impact-frame", "light-leak")
    vignette = 0.18

    n_petals = 120

    def setup(self) -> None:
        W, H, s = self.width, self.height, self.s
        self.lw, self.lh = max(8, W // LOW), max(8, H // LOW)
        self.mw, self.mh = max(8, W // MID), max(8, H // MID)
        p = self.palette
        pastel = lambda c, k=0.55: mixc(c, (255, 255, 255), k)  # noqa: E731
        self.c_zenith = mixc(pastel(self.color(2), 0.2), (40, 95, 230), 0.6)
        self.c_mid = mixc(pastel(self.color(1), 0.3), (110, 175, 250), 0.55)
        self.c_horizon = mixc(pastel(p[0], 0.45), (255, 196, 205), 0.45)
        self.c_sun = col((255, 250, 235))
        self.c_flash = mixc((255, 255, 255), p[0], 0.3) * 0.55
        self.c_petal = mixc((255, 176, 198), p[0], 0.25)
        self.c_petal_hi = mixc(self.c_petal, (255, 255, 255), 0.55)
        self.c_petal_lo = mixc(self.c_petal, (200, 90, 140), 0.25)

        # ---- sky (1/8 res) ----
        yy, xx = np.mgrid[0 : self.lh, 0 : self.lw].astype(np.float32)
        xn, yn = xx / self.lw, yy / self.lw
        self.aspect = self.lh / self.lw
        v = yn / self.aspect
        g1 = smoothstep(0.0, 0.55, v)[..., None]
        g2 = smoothstep(0.45, 1.0, v)[..., None]
        self.sky = (self.c_zenith * (1 - g1) + self.c_mid * g1) * (1 - g2) + self.c_horizon * g2
        self.sun = (0.76, 0.20 * self.aspect)
        dx, dy = xn - self.sun[0], yn - self.sun[1]
        self.sun_d = np.sqrt(dx * dx + dy * dy)
        self.sun_a = np.arctan2(dy, dx)
        cx, cy = xn - 0.5, yn - self.aspect / 2
        self.rad = np.sqrt(cx * cx + cy * cy)
        self.r_logo = self.logo_radius / W
        self.halo = np.exp(-((self.rad / (self.r_logo * 1.25)) ** 2))
        # deeper, saturated sky behind the logo keeps a white logo readable
        self.sky_h = self.sky * (1 - 0.30 * self.halo[..., None]) + self.halo[..., None] * col(p[0]) * 0.22
        self.c_light = mixc(self.c_sun, self.c_horizon, 0.15) * 0.55

        # ---- clouds: horizontally tiling strips, pre-lit (1/4 res) ----
        self.layers = [
            self._make_clouds(0.70, 0.18, 0.55, self.seed + 51, scale=0.55, shade=0.82),   # far, horizon
            self._make_clouds(0.80, 0.26, 0.85, self.seed + 52, scale=0.8, shade=0.9),     # mid
            self._make_clouds(0.94, 0.30, 1.0, self.seed + 53, scale=1.15, shade=1.0),     # near, bottom
            self._make_clouds(0.04, 0.16, 0.7, self.seed + 54, scale=0.9, shade=0.95, top=True),  # top wisps
        ]
        self.speeds = [3.0, 7.0, 13.0, 5.0]  # pixels/s at 1/4 res per 1080 px

        self.petals = Particles()
        self._spawn_petals(self.n_petals, anywhere=True)
        self.flash_t = -10.0
        self.time = 0.0
        self.wind = 1.0
        r = self.rng
        self.lines = r.uniform(0, math.tau, 70)
        self.ghosts = [(0.35, 0.10, 0), (0.62, 0.05, 1), (1.25, 0.16, 2), (1.6, 0.07, 0)]

    def _make_clouds(self, y_center: float, height: float, alpha: float, seed: int, scale: float,
                     shade: float, top: bool = False) -> dict:
        mw, mh = self.mw, self.mh
        sh = max(4, int(mh * height))
        tw = mw * 2
        n = tile_noise(sh * 2, tw, mw * 0.30 * scale, seed, beta=2.3)[:sh]
        n2 = tile_noise(sh * 2, tw, mw * 0.10 * scale, seed + 7, beta=2.0)[:sh]
        yy = np.linspace(0, 1, sh, dtype=np.float32)[:, None]
        if top:
            prof = 1 - smoothstep(0.0, 1.0, yy)  # wisps hanging from the top
        else:
            # puffy tops, flatter bottoms
            prof = smoothstep(0.05, 0.7, yy) - smoothstep(0.8, 1.0, yy) * 0.8
        cover = n * 1.0 + n2 * 0.12 + prof * 0.5 - 0.95
        env = smoothstep(0.0, 0.18, yy) * (1 - smoothstep(0.82, 1.0, yy))
        a = smoothstep(0.0, 0.07, cover) * alpha * env
        # light from the sun (above-right): brighter where cover grows toward the light
        from scipy.ndimage import gaussian_filter

        sm = gaussian_filter(cover, max(1.0, mw / 120), mode="wrap")
        dd = max(1, mw // 30)
        occl = np.roll(np.roll(sm, dd, 0), -dd, 1)  # cover between this point and the sun
        lit = 1 - smoothstep(-0.05, 0.25, occl) * 0.75
        lit = lit * (0.75 + 0.25 * (1 - yy))
        dark = mixc(self.c_mid, (120, 110, 170), 0.45) * shade
        bright = mixc((255, 255, 255), self.c_horizon, 0.12)
        rgb = dark * (1 - lit[..., None]) + bright * lit[..., None]
        rim = np.clip(1 - smoothstep(0.0, 0.05, cover), 0, 1) * (a > 0)
        rgb += col((255, 230, 210)) * rim[..., None] * 0.25
        y0 = int(mh * y_center - sh / 2) if not top else 0
        rgba = np.dstack([np.clip(rgb, 0, 255), np.clip(a * 255, 0, 255)]).astype(np.float32)
        rgba = np.concatenate([rgba, rgba], 1)
        # 4 sub-pixel shifted copies: smooth slow drift without resampling every frame
        imgs = []
        for q in range(SUB):
            f = q / SUB
            shifted = rgba * (1 - f) + np.roll(rgba, -1, 1) * f
            imgs.append(Image.fromarray(shifted.astype(np.uint8), "RGBA"))
        return {"imgs": imgs, "y0": y0, "w": tw, "h": sh}

    # -- petals -----------------------------------------------------------------------

    def _spawn_petals(self, n: int, anywhere: bool = False, burst: bool = False) -> None:
        if n <= 0:
            return
        r = self.rng
        W, H, s = self.width, self.height, self.s
        z = r.uniform(0, 1, n)
        if burst:
            ang = r.uniform(0, math.tau, n)
            d0 = self.logo_radius * r.uniform(0.7, 1.1, n)
            x, y = self.cx + np.cos(ang) * d0, self.cy + np.sin(ang) * d0
            sp = r.uniform(500, 1800, n) * s * (0.5 + z)
            vx, vy = np.cos(ang) * sp, np.sin(ang) * sp
        else:
            if anywhere:
                x, y = r.uniform(0, W, n), r.uniform(0, H, n)
            else:
                x = r.uniform(-0.3 * W, W, n)
                y = -r.uniform(20, 200, n) * s
            vx = np.zeros(n)
            vy = np.zeros(n)
        self.petals.spawn(x=x, y=y, vx=vx, vy=vy, z=z, size=(9 + 26 * z ** 1.6) * s,
                          rot=r.uniform(0, math.tau, n), vrot=r.normal(0, 1.6, n),
                          seed=r.uniform(0, 100, n), life=r.uniform(0.7, 1.4, n))

    def _step_petals(self, ctx: FrameContext, swirl: float) -> None:
        p = self.petals
        if not len(p):
            return
        dt, s = ctx.dt, self.s
        depth = 0.45 + 0.9 * p.z
        tx = (70 + 120 * self.wind) * s * depth + np.sin(ctx.t * p.life * 1.7 + p.seed) * 60 * s
        ty = (55 + 40 * self.wind) * s * depth
        # swirl around the logo on kicks: tangential + outward push
        if swirl > 0.01:
            dx, dy = p.x - self.cx, p.y - self.cy
            d = np.sqrt(dx * dx + dy * dy) + 1e-3
            k = swirl * 900 * s * np.exp(-d / (self.width * 0.7))
            p.vx += (-dy / d * k + dx / d * k * 0.6) * dt * 6
            p.vy += (dx / d * k + dy / d * k * 0.6) * dt * 6
        ease = min(1.0, dt * 1.8)
        p.vx += (tx - p.vx) * ease
        p.vy += (ty - p.vy) * ease
        p.x += p.vx * dt
        p.y += p.vy * dt
        p.rot += p.vrot * dt * (1 + 2 * swirl)
        p.age += dt
        W, H = self.width, self.height
        margin = 80 * s
        p.keep((p.y < H + margin) & (p.x < W + margin) & (p.x > -0.4 * W) & (p.y > -0.5 * H))

    def _petal_polys(self, p: Particles) -> np.ndarray:
        """(n, k, 2) outlines of all petals: rotated, and squashed by their flip (3D tumble)."""
        fx = np.maximum(0.18, np.abs(np.cos(p.rot * 1.3 + p.seed)))
        px = PETAL[None, :, 0] * (p.size * fx)[:, None]
        py = PETAL[None, :, 1] * p.size[:, None]
        c, s_ = np.cos(p.rot)[:, None], np.sin(p.rot)[:, None]
        return np.stack([p.x[:, None] + px * c - py * s_, p.y[:, None] + px * s_ + py * c], -1)

    # -- frame ------------------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        dt = ctx.dt
        self.time += dt * (1 + 0.5 * ctx.energy + 1.5 * ctx.drop)
        t = self.time
        if ctx.is_drop:
            self.flash_t = ctx.t
            self._spawn_petals(260, burst=True)
        flash_age = ctx.t - self.flash_t
        flash = math.exp(-flash_age / 0.10) if flash_age >= 0 else 0.0
        lines = max(0.0, 1 - flash_age / 0.7) if flash_age >= 0 else 0.0
        self.wind += ((1.0 + 2.5 * ctx.drop + 0.8 * ctx.energy) - self.wind) * min(1.0, dt * 2)
        want = self.n_petals * (1 + 0.8 * ctx.energy)
        if len(self.petals) < want:
            self._spawn_petals(int(self.rng.poisson(2 + 3 * ctx.energy)))
        swirl = ctx.kick if (ctx.kick > 0.3) else 0.0
        self._step_petals(ctx, swirl * 0.8 + ctx.drop * 0.3)

        # ---- sky + sun (1/8 res) ----
        sun_k = 1 + 0.35 * ctx.kick + 0.3 * ctx.bass + 0.6 * ctx.drop
        core = np.exp(-(self.sun_d / 0.06) ** 2) * 1.4 + np.exp(-self.sun_d / 0.22) * 0.55
        ra = self.sun_a
        rays = (0.5 + 0.5 * np.sin(ra * 9 + t * 0.25)) ** 4 * 0.7 + (0.5 + 0.5 * np.sin(ra * 15 - t * 0.4 + 1)) ** 6 * 0.5
        rays *= np.exp(-self.sun_d / 0.45) * (0.35 + 0.25 * ctx.bass + 0.6 * ctx.drop)
        light = (core + rays) * sun_k
        img = self.sky_h * (1 + 0.06 * ctx.bass) + light[..., None] * self.c_light
        low = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
        mid = low.resize((self.mw, self.mh), Image.BILINEAR)

        # ---- clouds (1/4 res, parallax): pre-lit RGBA strips, shifted by sub-pixel amounts ----
        bob = ctx.kick * 0.6 + ctx.drop * 1.5
        for li, (L, sp) in enumerate(zip(self.layers, self.speeds)):
            off = (t * sp * s * (1 + 0.3 * self.wind) * (self.mw / 270)) % L["w"]
            i0 = int(off)
            q = min(SUB - 1, int((off - i0) * SUB))
            strip = L["imgs"][q].crop((i0, 0, i0 + self.mw, L["h"]))
            if ctx.kick > 0.05 or flash > 0.01:
                kb = 1 + 0.15 * ctx.kick + 0.4 * flash
                r_, g_, b_, a_ = strip.split()
                lut = [min(255, int(v * kb)) for v in range(256)]
                strip = Image.merge("RGBA", (r_.point(lut), g_.point(lut), b_.point(lut), a_))
            mid.paste(strip, (0, L["y0"] + int(round(bob * (li + 1)))), strip)
        if flash > 0.01:
            mid = fx_flash(mid, self.c_flash * flash)

        # lens ghosts along the line from the sun through the center
        k = 1 / MID
        sx, sy = self.sun[0] * W, self.sun[1] * W
        for dist, rad, ci in self.ghosts:
            gx = sx + (self.cx - sx) * dist * 2
            gy = sy + (self.cy - sy) * dist * 2
            spr = soft_sprite(max(2, int(rad * W * k)), hardness=0.7, ring=0.4)
            stamp(mid, spr, gx * k, gy * k, mixc(self.color(ci), (255, 255, 255), 0.4),
                  0.10 + 0.10 * ctx.kick + 0.3 * ctx.drop)

        # petal outlines for every petal at once (numpy), in full-res coordinates
        p = self.petals
        polys = self._petal_polys(p) if len(p) else np.zeros((0, len(PETAL), 2), np.float32)
        z = p.z
        flip = np.cos(p.rot * 1.3 + p.seed) if len(p) else np.zeros(0)
        # far petals: small, hazy, drawn straight on the 1/4 res layer (soft once upscaled)
        far_c = tuple(int(v) for v in mixc(self.c_petal, self.c_mid, 0.35))
        md = ImageDraw.Draw(mid)
        for poly in (polys[z < 0.3] * k).tolist():
            md.polygon([tuple(q) for q in poly], fill=far_c)
        # very near petals: big and out of focus (blurred mask)
        near = z > 0.88
        if near.any():
            mk = Image.new("L", mid.size)
            nd = ImageDraw.Draw(mk)
            for poly in (polys[near] * k).tolist():
                nd.polygon([tuple(q) for q in poly], fill=255)
            near_c = tuple(int(v) for v in mixc(self.c_petal, self.c_petal_hi, 0.4))
            mid.paste(near_c, (0, 0), mk.filter(ImageFilter.BoxBlur(max(1, int(2 * s)))))
        frame = upscale(mid, (W, H))

        # ---- sharp layer: speed lines, mid-depth petals ----
        d = ImageDraw.Draw(frame)
        if lines > 0.01:
            R0 = self.logo_radius * 1.5
            Rmax = math.hypot(W, H)
            for i, a in enumerate(self.lines):
                a2 = a + 0.012 * math.sin(i * 1.7)
                w = (0.004 + 0.006 * ((i * 7) % 5) / 5) * lines
                r0 = R0 * (1 + 0.6 * ((i * 13) % 7) / 7)
                pts = [(self.cx + math.cos(a2) * r0, self.cy + math.sin(a2) * r0),
                       (self.cx + math.cos(a2 - w) * Rmax, self.cy + math.sin(a2 - w) * Rmax),
                       (self.cx + math.cos(a2 + w) * Rmax, self.cy + math.sin(a2 + w) * Rmax)]
                d.polygon(pts, fill=(255, 255, 255))
        sel = (z >= 0.3) & (z <= 0.88)
        lo, hi, base = self.c_petal_lo, self.c_petal_hi, self.c_petal
        for poly, fl in zip(polys[sel].tolist(), flip[sel].tolist()):
            c = base + ((hi - base) * min(1.0, fl) if fl > 0 else (lo - base) * min(1.0, -fl))
            d.polygon([tuple(q) for q in poly], fill=(int(c[0]), int(c[1]), int(c[2])))
        return frame


def fx_flash(img: Image.Image, color: np.ndarray) -> Image.Image:
    """Add a constant color to the whole image (lookup tables, fast)."""
    return img.point([min(255, v + int(c)) for c in color for v in range(256)])
