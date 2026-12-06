"""Space: drifting nebula, a ringed planet and a starfield that jumps to warp on the drop."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._kit import (col, mixc, sample, sample2d, shift_rows, smoothstep, tile_noise,
                                       to_image, upscale)
from neondrop.backgrounds.base import Background
from neondrop.palette import mix
from neondrop.styles.base import FrameContext

LOW = 8  # nebula math and star glows are done at 1/8 resolution


@BACKGROUNDS.register
class Space(Background):
    name = "space"
    title = "Deep Space"
    description = ("Deep space: glowing nebula clouds, a ringed planet and twinkling stars "
                   "that streak into hyperspace on the drop.")
    default_logo_fx = ("pulse", "hologram")
    default_fx = ("zoom-blur", "lens-flare")
    vignette = 0.45

    n_stars = 420
    n_dust = 1600

    def setup(self) -> None:
        W, H = self.width, self.height
        self.lw, self.lh = max(8, W // LOW), max(8, H // LOW)
        seed = self.seed
        self.tex_a = tile_noise(512, 512, 200, seed + 1, beta=1.9)
        self.tex_b = tile_noise(512, 512, 70, seed + 2, beta=1.5)
        self.tex_c = tile_noise(256, 256, 140, seed + 3, beta=2.2)
        self.tex_d = tile_noise(512, 512, 110, seed + 4, beta=1.7)
        # normalized low-res coordinates (x: 0..1 across the width)
        self.ux = np.arange(self.lw, dtype=np.float32) / self.lw
        self.uy = np.arange(self.lh, dtype=np.float32) / self.lw
        yy, xx = np.mgrid[0 : self.lh, 0 : self.lw].astype(np.float32)
        dx = (xx - self.lw / 2) / self.lw
        dy = (yy - self.lh / 2) / self.lw
        self.rad = np.sqrt(dx * dx + dy * dy)
        r_logo = self.logo_radius / W
        # calm zone behind the logo, and a soft frame of light just around it
        self.calm = (1 - 0.55 * np.exp(-((self.rad / (r_logo * 1.25)) ** 2)))[..., None]
        self.halo = np.exp(-(((self.rad - r_logo * 1.25) / (r_logo * 0.55)) ** 2))[..., None]
        # vertical depth gradient (slightly lighter at the top)
        self.depth = (0.6 + 0.4 * (1 - yy / self.lh))[..., None]

        p = self.palette
        self.c_a = col(p[0])
        self.c_b = col(self.color(1))
        self.c_c = col(self.color(2))
        self.c_deep = mixc(self.color(2), (0, 0, 0), 0.9) + col((2, 2, 6))

        self._make_planet()
        self.lit = (self.depth * self.calm)[..., 0]
        self.base_f = self.lit
        self.halo = self.halo[..., 0]
        self.zero = np.zeros_like(self.lit)
        self.cmat = np.stack([self.c_deep, self.c_a, self.c_b, self.c_c,
                              mixc(self.color(0), (255, 255, 255), 0.5),
                              self.c_a * 0.10 + self.c_b * 0.05, self.rim_c,
                              col((255, 255, 255))]).astype(np.float32)
        self._make_stars()
        self.flash_t = -10.0
        self.warp = 0.0
        self.time = 0.0
        self.drift = 0.0

    # -- planet ---------------------------------------------------------------

    def _make_planet(self) -> None:
        """Pre-render a ringed planet (RGBA, full res) and its atmosphere glow (low res)."""
        W, H = self.width, self.height
        R = 0.46 * W
        self.p_center = (0.10 * W, H - 0.04 * W)  # bottom-left, half in frame
        top = max(0, int(self.p_center[1] - 1.12 * R))
        box_w, box_h = int(W), int(H - top)
        yy, xx = np.mgrid[0:box_h, 0:box_w].astype(np.float32)
        px = (xx - self.p_center[0]) / R
        py = (yy + top - self.p_center[1]) / R
        d2 = px * px + py * py
        inside = d2 < 1
        z = np.sqrt(np.clip(1 - d2, 0, 1))
        light = np.array([0.80, -0.55, 0.12], dtype=np.float32)
        light /= np.linalg.norm(light)
        lam = np.clip(px * light[0] + py * light[1] + z * light[2], 0, 1)
        # surface: latitude bands + swirls (tilted planet)
        tilt = 0.35
        ly = py * math.cos(tilt) - px * math.sin(tilt)
        lx = px * math.cos(tilt) + py * math.sin(tilt)
        lat = np.arcsin(np.clip(ly, -1, 1))
        lon = np.arctan2(lx, np.maximum(z, 1e-3))
        bands_tex = tile_noise(256, 256, 60, self.seed + 9, beta=1.4)
        swirl = sample2d(bands_tex, lon * 70 + 30 * np.sin(lat * 9), lat * 22 * 8)
        bands = 0.5 + 0.5 * np.sin(lat * 26 + swirl * 6)
        c1 = mixc(self.color(2), (30, 30, 40), 0.55)
        c2 = mixc(self.color(1), (200, 200, 220), 0.25)
        surf = c1 * (1 - bands[..., None]) * 0.55 + c2 * bands[..., None] * 0.55
        shade = (lam ** 0.8)[..., None]
        fres = ((1 - z) ** 3)[..., None]
        rim_c = mixc(self.color(1), (255, 255, 255), 0.35)
        rgb = surf * (0.04 + 0.96 * shade) + rim_c * fres * (0.25 + 1.6 * np.clip(lam + 0.15, 0, 1)[..., None])
        planet_a = np.clip((1 - np.sqrt(d2)) * R / 1.5, 0, 1) * inside

        # ring (tilted ellipse annulus)
        ang = 0.38
        rx = px * math.cos(ang) - py * math.sin(ang)
        ry = px * math.sin(ang) + py * math.cos(ang)
        rr = np.sqrt(rx * rx + (ry / 0.22) ** 2)
        ring_noise = tile_noise(1, 1024, 30, self.seed + 11, beta=1.0)[0]
        idx = np.clip(((rr - 1.25) / 0.95) * 1023, 0, 1023).astype(np.int32)
        band = 0.35 + ring_noise[idx] * 1.1
        ring_a = smoothstep(1.25, 1.32, rr) * (1 - smoothstep(2.05, 2.2, rr)) * np.clip(band, 0, 1)
        ring_a *= 0.55
        ring_c = mixc(self.color(0), (255, 235, 215), 0.35) * 0.8
        # the ring is lit except where the planet shadows it (behind, toward the light)
        ring_rgb = ring_c[None, None, :] * (0.35 + 0.65 * np.clip(rx * 0.5 + 0.7, 0, 1))[..., None]
        front = ry > 0
        back_a = ring_a * ~front
        front_a = ring_a * front
        # composite: back ring, planet over it, front ring on top
        a1 = back_a * (1 - planet_a)
        out_rgb = ring_rgb * a1[..., None] + rgb * planet_a[..., None]
        out_a = a1 + planet_a
        out_rgb = out_rgb * (1 - front_a[..., None]) + ring_rgb * front_a[..., None]
        out_a = out_a * (1 - front_a) + front_a
        safe = np.maximum(out_a, 1e-4)[..., None]
        rgba = np.dstack([np.clip(out_rgb / safe, 0, 255), np.clip(out_a * 255, 0, 255)]).astype(np.uint8)
        self.planet = Image.fromarray(rgba, "RGBA")
        bb = self.planet.getchannel("A").getbbox() or (0, 0, 1, 1)
        self.planet = self.planet.crop(bb)
        self.planet_pos = (bb[0], top + bb[1])
        # atmosphere glow (low res, added every frame with the bass)
        lw, lh = self.lw, self.lh
        yy, xx = np.mgrid[0:lh, 0:lw].astype(np.float32)
        gx = (xx * LOW - self.p_center[0]) / R
        gy = (yy * LOW - self.p_center[1]) / R
        gd = np.sqrt(gx * gx + gy * gy)
        lit = np.clip((gx * light[0] + gy * light[1]) / np.maximum(gd, 1e-3) * 0.8 + 0.4, 0, 1)
        self.atmo = (np.exp(-np.maximum(gd - 1, 0) / 0.06) * (gd > 0.97) * lit).astype(np.float32)
        self.atmo_wide = (np.exp(-np.maximum(gd - 1, 0) / 0.35) * lit).astype(np.float32)
        self.rim_c = rim_c

    # -- stars ----------------------------------------------------------------

    def _make_stars(self) -> None:
        r = self.rng
        n = self.n_stars
        self.F = 0.55 * self.width
        self.sz = r.uniform(0.25, 3.0, n).astype(np.float32)
        u = r.uniform(0, self.width, n)
        v = r.uniform(0, self.height, n)
        self.sx = ((u - self.cx) * self.sz / self.F).astype(np.float32)
        self.sy = ((v - self.cy) * self.sz / self.F).astype(np.float32)
        self.s_phase = r.uniform(0, math.tau, n).astype(np.float32)
        self.s_freq = r.uniform(1.5, 5.0, n).astype(np.float32)
        tint = r.random(n)
        pal = [mix(c, (255, 255, 255), 0.55) for c in self.palette] + [(255, 255, 255)] * 3
        self.s_col = np.array([pal[int(t * len(pal)) % len(pal)] for t in tint], dtype=np.float32)
        # far dust: static tiny points that drift a little (parallax) and twinkle in groups
        m = self.n_dust
        self.dx = r.uniform(0, 1, m).astype(np.float32)
        self.dy = r.uniform(0, 1, m).astype(np.float32)
        self.dgrp = r.integers(0, 4, m)
        self.ddepth = r.uniform(0.2, 1.0, m).astype(np.float32)

    def _respawn(self, idx: np.ndarray) -> None:
        r = self.rng
        k = len(idx)
        z = r.uniform(2.2, 3.0, k).astype(np.float32)
        u = r.uniform(0, self.width, k)
        v = r.uniform(0, self.height, k)
        self.sz[idx] = z
        self.sx[idx] = (u - self.cx) * z / self.F
        self.sy[idx] = (v - self.cy) * z / self.F

    # -- frame ----------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        dt = ctx.dt
        self.time += dt * (1 + 2.5 * ctx.drop)
        t = self.time
        if ctx.is_drop:
            self.flash_t = ctx.t
        flash = max(0.0, 1 - (ctx.t - self.flash_t) / 0.6) ** 2
        target_warp = min(1.0, ctx.drop * 1.4)
        self.warp += (target_warp - self.warp) * min(1.0, dt * (14 if target_warp > self.warp else 3))
        warp = self.warp

        # ---- nebula (low res) ----
        ux, uy = self.ux, self.uy
        zoom = 1 + 0.04 * ctx.kick + 0.10 * warp
        cxn, cyn = 0.5, self.lh / self.lw / 2
        zx = (ux - cxn) / zoom + cxn
        zy = (uy - cyn) / zoom + cyn
        a = sample(self.tex_a, zx * 300 + t * 6, zy * 300 + t * 2.5)
        b = sample(self.tex_b, zx * 420 - t * 9, zy * 420 + t * 4)
        c = sample(self.tex_c, zx * 120 + t * 1.5, zy * 120 - t * 1.0)
        d = sample(self.tex_d, zx * 360 + 200 - t * 3, zy * 360 + t * 7)
        dens = smoothstep(0.30, 0.85, a * 0.75 + b * 0.35 - 0.05)
        f2 = 1 - np.abs(2 * d - 1)
        f2 *= f2
        fil = f2 * f2 * f2 * dens  # bright filaments
        dust = 1 - 0.75 * smoothstep(0.5, 0.72, b * 0.6 + d * 0.5)
        hue = smoothstep(0.3, 0.7, c)
        bright = 0.55 + 0.55 * ctx.bass + 0.35 * ctx.kick + 0.9 * ctx.drop + 0.6 * flash
        k = self.lit * dust * bright  # depth * calm zone
        d16 = dens * np.sqrt(dens) * k * 0.62
        fb = d16 * hue
        atmo_k = 0.8 + 0.6 * ctx.bass + 0.8 * ctx.kick + 1.2 * ctx.drop
        bob = int(round((math.sin(ctx.t * 0.35) * 6 + 10 * ctx.drop) * s))
        atmo = shift_rows(self.atmo_wide * (0.10 * atmo_k) + self.atmo * (0.16 + 0.27 * ctx.bass + 0.43 * ctx.kick
                                                                          + 0.63 * ctx.drop), bob // LOW)
        fields = [self.base_f, d16 - fb, fb, fil * k * 0.55, fil * fil * k * 0.5,
                  self.halo * (0.5 + ctx.bass + 1.5 * ctx.drop), atmo]
        if flash > 0:
            fields.append(np.exp(-(self.rad / (0.15 + 0.6 * (1 - flash))) ** 2) * flash)
        else:
            fields.append(self.zero)
        img = np.stack(fields, -1) @ self.cmat

        low = to_image(img)

        # ---- stars: glow pass at low res ----
        speed = 0.06 + 0.12 * ctx.energy + 0.5 * ctx.kick + 9.0 * warp
        self.sz -= speed * dt
        z = self.sz
        px = self.cx + self.sx / z * self.F
        py = self.cy + self.sy / z * self.F
        dead = (z < 0.12) | (px < -50 * s) | (px > W + 50 * s) | (py < -50 * s) | (py > H + 50 * s)
        if dead.any():
            self._respawn(np.nonzero(dead)[0])
            z = self.sz
            px = self.cx + self.sx / z * self.F
            py = self.cy + self.sy / z * self.F
        trail = 0.004 + speed * 0.045
        zt = z + trail
        tx = self.cx + self.sx / zt * self.F
        ty = self.cy + self.sy / zt * self.F
        tw = 0.65 + 0.35 * np.sin(ctx.t * self.s_freq + self.s_phase)
        fade_in = np.clip((3.0 - z) / 0.6, 0, 1)
        lum = np.clip(1.25 / z, 0, 1.6) * tw * fade_in * (0.75 + 0.6 * ctx.kick + 0.4 * warp)
        size = np.clip(2.6 / z, 0.6, 5.5) * s

        k = 1 / LOW
        glow = Image.new("RGB", low.size)
        gd = ImageDraw.Draw(glow)
        order = np.argsort(-z)
        streak = warp > 0.05 or speed > 0.6
        cols = np.clip(self.s_col * lum[:, None], 0, 255).astype(np.uint8)
        gcols = (cols * 0.6).astype(np.uint8)
        P = np.stack([px, py, tx, ty, size, lum], 1)[order].tolist()
        C = cols[order].tolist()
        G = gcols[order].tolist()
        for (x, y, x2, y2, sz, L), c, g in zip(P, C, G):
            if L < 0.3:
                continue
            if streak:
                gd.line((x * k, y * k, x2 * k, y2 * k), fill=tuple(g), width=max(1, int(sz * k * 2)))
            elif L > 0.7:
                r = sz * k * 1.4
                gd.ellipse((x * k - r, y * k - r, x * k + r, y * k + r), fill=tuple(g))
        low = ImageChops.add(low, glow.filter(ImageFilter.GaussianBlur(1.0)))
        frame = upscale(low, (W, H))

        # ---- far dust: tiny points with parallax drift ----
        d = ImageDraw.Draw(frame)
        self.drift += dt * (0.004 + 0.02 * warp)
        fy = ((self.dy + self.drift * self.ddepth) % 1.0) * H
        fx = self.dx * W
        for g in range(4):
            sel = self.dgrp == g
            tw_g = 0.55 + 0.45 * math.sin(ctx.t * (1.3 + g * 0.7) + g * 1.7)
            v = int(min(255, (70 + 120 * tw_g) * (1 + 0.5 * ctx.kick)))
            pts = list(zip(fx[sel].tolist(), fy[sel].tolist()))
            d.point(pts, fill=(v, v, min(255, v + 20)))

        # ---- near stars: sharp cores / warp streaks ----
        kick_sp = 4 + 4 * ctx.kick
        for (x, y, x2, y2, sz, L), c in zip(P, C):
            if L < 0.05:
                continue
            c = tuple(c)
            r = sz * 0.5
            if streak:
                d.line((x, y, x2, y2), fill=c, width=max(1, int(r * 1.6)))
            else:
                d.ellipse((x - r, y - r, x + r, y + r), fill=c)
                if L > 1.0 and r > 1.2 * s:  # diffraction spikes on the brightest stars
                    sp = r * kick_sp
                    cc = tuple(int(v * 0.6) for v in c)
                    d.line((x - sp, y, x + sp, y), fill=cc, width=1)
                    d.line((x, y - sp, x, y + sp), fill=cc, width=1)
        # ---- planet (pre-rendered, gentle drift) ----
        frame.paste(self.planet, (self.planet_pos[0], self.planet_pos[1] + bob), self.planet)
        return frame
