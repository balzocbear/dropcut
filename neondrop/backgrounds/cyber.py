"""Cyber: a futuristic HUD. Rotating rings around the logo, data rain, holo panels, neon floor."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._stage import rect, DropClock, KickTrigger, lighten, smoothstep, tint, to_img
from neondrop.backgrounds.base import Background
from neondrop.palette import mix
from neondrop.styles.base import FrameContext

HORIZON = 0.665


@BACKGROUNDS.register
class Cyber(Background):
    name = "cyber"
    title = "Cyber HUD"
    description = ("Futuristic HUD: rings and ticks spin around the logo with the spectrum, data rain, "
                   "holographic panels, a neon grid floor and a glitch storm on the drop.")
    default_logo_fx = ("hologram", "rgb-split")
    default_fx = ("chroma-burst", "vhs")
    vignette = 0.4

    def setup(self) -> None:
        W, H, s, rng = self.width, self.height, self.s, self.rng
        pal = self.palette
        self.c_main = pal[1 % len(pal)]  # the HUD color
        self.c_acc = pal[0]  # warnings, highlights
        self.c_deep = pal[2 % len(pal)]
        self.hw, self.hh = hw, hh = max(8, W // 2), max(8, H // 2)
        self.gw, self.gh = max(8, W // 4), max(8, H // 4)  # glow layer
        self.qw, self.qh = qw, qh = max(8, W // 8), max(8, H // 8)

        # ---- static backdrop (half res): deep gradient + faint hex mesh ---------------
        yy = np.linspace(0, 1, hh, dtype=np.float32)[:, None, None]
        top = np.array(mix(self.c_deep, (2, 3, 10), 0.92), np.float32)
        mid = np.array(mix(self.c_deep, (4, 6, 16), 0.78), np.float32)
        floor = np.array((2, 3, 8), np.float32)
        sky = top + (mid - top) * smoothstep(0.0, HORIZON, yy)
        grad = np.where(yy < HORIZON, sky, floor + (mid - floor) * np.exp(-(yy - HORIZON) / 0.06))
        back = to_img(np.broadcast_to(grad, (hh, hw, 3)).copy())
        hexl = Image.new("L", (hw, hh), 0)
        dh = ImageDraw.Draw(hexl)
        r = max(4.0, 26 * s)
        hx, hy = r * 1.5, r * math.sqrt(3)
        for i in range(int(hw / hx) + 2):
            for j in range(int(HORIZON * hh / hy) + 2):
                x = i * hx
                y = j * hy + (hy / 2 if i % 2 else 0)
                pts = [(x + r * math.cos(a), y + r * math.sin(a)) for a in np.arange(7) * math.pi / 3]
                dh.line(pts, fill=255, width=1)
        yy2, xx2 = np.mgrid[0:hh, 0:hw].astype(np.float32)
        dist = np.hypot((xx2 - hw / 2) / hw, (yy2 - hh * 0.5) / hh * 1.6)
        fade = smoothstep(0.18, 0.6, dist) * (1 - smoothstep(HORIZON - 0.12, HORIZON, yy2 / hh)) * 0.16
        hexa = np.asarray(hexl, dtype=np.float32) / 255 * fade
        back = np.asarray(back, dtype=np.float32) + hexa[..., None] * np.array(self.c_main, np.float32)
        self.back = to_img(back)
        del yy2, xx2, dist, fade, hexa, back

        # ---- soft fields (1/8 res) ------------------------------------------------------
        qy, qx = np.mgrid[0:qh, 0:qw].astype(np.float32)
        self.q_y = qy / qh
        hz = HORIZON
        self.horizon_glow = np.exp(-((self.q_y - hz) / 0.035) ** 2) + 0.5 * np.exp(-((self.q_y - hz) / 0.12) ** 2)
        self.horizon_glow *= 0.6 + 0.4 * np.exp(-((qx / qw - 0.5) / 0.35) ** 2)
        self.center_glow = np.exp(-(((qx - qw / 2) / (0.36 * qw)) ** 2 + ((qy - qh / 2) / (0.2 * qw)) ** 2))

        # ---- data rain glyph fields (half res) -------------------------------------------
        u = max(1, int(round(2.2 * s)))
        self.u = u
        self.ncols, self.nrows = max(1, hw // (4 * u)), max(1, hh // (6 * u))
        glyphs = rng.random((32, 5, 3)) < 0.55
        glyphs[:, 0, 1] |= True
        def field(seed):
            g = np.random.default_rng(seed).integers(0, 32, (self.nrows, self.ncols))
            cells = np.zeros((self.nrows, self.ncols, 6, 4), dtype=np.uint8)
            cells[:, :, :5, :3] = glyphs[g] * 255
            img = cells.transpose(0, 2, 1, 3).reshape(self.nrows * 6, self.ncols * 4)
            return np.repeat(np.repeat(img, u, 0), u, 1)
        self.fields = [field(self.seed + 1), field(self.seed + 2)]
        self.rain_w, self.rain_h = self.fields[0].shape[1], self.fields[0].shape[0]
        nc = self.ncols
        self.col_on = rng.random(nc) < 0.7
        self.col_speed = 6 + 16 * rng.random(nc)
        self.col_len = 6 + rng.integers(0, 18, nc)
        self.col_off = rng.random(nc) * 200
        self.col_depth = 0.35 + 0.65 * rng.random(nc)
        rr, cc = np.mgrid[0:self.nrows, 0:nc].astype(np.float32)
        cxn, cyn = (cc + 0.5) / nc - 0.5, (rr + 0.5) / self.nrows
        keep = smoothstep(0.17, 0.36, np.hypot(cxn * 1.0, (cyn - 0.5) * 0.56 * H / W))
        keep *= 1 - smoothstep(HORIZON - 0.15, HORIZON - 0.02, cyn)
        self.rain_keep = keep
        # rows below the horizon never get rain: skip them
        live = np.nonzero(keep.max(axis=1) > 0.001)[0]
        self.rain_rows = int(live.max()) + 1 if len(live) else 1
        self.field_imgs = [Image.fromarray(np.ascontiguousarray(f[: self.rain_rows * 6 * u]), "L")
                           for f in self.fields]

        # ---- holographic panels -------------------------------------------------------------
        self.panels = [
            dict(box=(0.05, 0.085, 0.37, 0.205), kind="bars", seed=1),
            dict(box=(0.63, 0.13, 0.95, 0.235), kind="wave", seed=2),
            dict(box=(0.06, 0.74, 0.33, 0.83), kind="text", seed=3),
            dict(box=(0.68, 0.77, 0.94, 0.86), kind="radar", seed=4),
        ]
        self.kicks = KickTrigger()
        self.drop_clock = DropClock()
        self.shocks: list[float] = []
        self.pulses: list[float] = []
        self.readout_seed = 0

    # -- drawing helpers ------------------------------------------------------------------

    def _hud(self, d: ImageDraw.ImageDraw, k: float, ctx: FrameContext, glow: bool) -> None:
        """Rings, ticks and the spectrum ring around the logo. k = scale of the target layer."""
        s, R = self.s * k, self.logo_radius * k
        cx, cy = self.cx * k, self.cy * k
        t = ctx.t
        main, acc = self.c_main, self.c_acc
        grow = 1.0 + 0.05 * ctx.kick + 0.06 * ctx.drop
        R *= grow
        bright = min(1.0, 0.55 + 0.3 * ctx.energy + 0.4 * ctx.kick + 0.4 * ctx.drop)
        wmul = 3.0 if glow else 1.0
        def W(x):
            return max(1, int(round(x * s * wmul)))
        def circ(r, color, width, start=0.0, end=360.0):
            box = (cx - r, cy - r, cx + r, cy + r)
            if end - start >= 359.9:
                d.ellipse(box, outline=color, width=width)
            else:
                d.arc(box, start, end, fill=color, width=width)

        circ(R * 1.08, tint(main, 0.45 * bright), W(1.5))
        rot = (t * 50 * (1 + 0.8 * ctx.energy)) % 360
        for j in range(3):  # three long arcs
            a0 = rot + j * 120
            circ(R * 1.17, tint(main, bright), W(5), a0, a0 + 78)
        rot2 = (-t * 22) % 360
        for j in range(2):
            a0 = rot2 + j * 180
            circ(R * 1.24, tint(acc, 0.85 * bright), W(2.5), a0, a0 + 34)
        if not glow:  # ticks
            n = 96
            r0, r1, r2 = R * 1.29, R * 1.33, R * 1.37
            base = math.radians((t * 8) % 360)
            c_major, c_minor = tint(main, 0.95 * bright), tint(main, 0.5 * bright)
            for i in range(n):
                a = base + i * 2 * math.pi / n
                ca, sa = math.cos(a), math.sin(a)
                ro = r2 if i % 8 == 0 else r1
                c = c_major if i % 8 == 0 else c_minor
                d.line([(cx + ca * r0, cy + sa * r0), (cx + ca * ro, cy + sa * ro)], fill=c, width=W(1.6))
        # spectrum ring: 64 bars, the 32 bands mirrored left / right
        spec = np.asarray(ctx.spectrum, dtype=np.float32)
        if spec.size == 0:
            spec = np.zeros(32, np.float32)
        spec = spec / (float(spec.max()) + 0.2) * (0.6 + 0.6 * ctx.energy)
        nb = 64
        r0 = R * 1.45
        for i in range(nb):
            half = i if i < nb // 2 else nb - 1 - i
            v = float(spec[min(len(spec) - 1, int(half * len(spec) / (nb // 2)))])
            a = -math.pi / 2 + (i + 0.5) * 2 * math.pi / nb
            ln = R * (0.03 + 0.34 * v ** 0.9) * (1 + 0.4 * ctx.drop)
            ca, sa = math.cos(a), math.sin(a)
            c = mix(main, lighten(acc, 0.2), min(1.0, v * 1.3))
            d.line([(cx + ca * r0, cy + sa * r0), (cx + ca * (r0 + ln), cy + sa * (r0 + ln))],
                   fill=tint(c, 0.6 + 0.5 * bright), width=W(5.5))
        # outer frame arcs with gaps, slowly turning the other way
        rot3 = (-t * 12) % 360
        for j in range(4):
            a0 = rot3 + j * 90 + 8
            circ(R * 1.98, tint(main, 0.6 * bright), W(2), a0, a0 + 62)
        # kick shock rings
        for t0 in self.shocks:
            age = (t - t0) / 0.4
            if 0 <= age < 1:
                circ(R * (1.2 + 1.5 * age ** 0.6), tint(lighten(main, 0.3), (1 - age) * 1.1),
                     W(6 * (1 - age) + 1))

    def _brackets(self, d: ImageDraw.ImageDraw, ctx: FrameContext) -> None:
        s, R = self.s, self.logo_radius
        cx, cy = self.cx, self.cy
        e = R * (1.72 + 0.04 * ctx.kick)
        L = R * 0.28
        c = tint(self.c_acc, 0.8 + 0.2 * ctx.kick)
        w = max(1, int(4 * s))
        ey = e * 1.12
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = cx + sx * e, cy + sy * ey
                d.line([(x - sx * L, y), (x, y), (x, y - sy * L)], fill=c, width=w, joint="curve")
        # side rails with ticks, like an aiming reticle
        for sx in (-1, 1):
            x0, x1 = cx + sx * R * 2.05, cx + sx * (self.width / 2 - 14 * s)
            d.line([(x0, cy), (x1, cy)], fill=tint(self.c_main, 0.55), width=max(1, int(2 * s)))
            for k in range(6):
                x = x0 + (x1 - x0) * k / 5
                h = (10 if k % 5 == 0 else 5) * s
                d.line([(x, cy - h), (x, cy + h)], fill=tint(self.c_main, 0.7), width=max(1, int(2 * s)))
        # readouts: little blocks of "text" that change on every beat
        rng = np.random.default_rng(self.readout_seed)
        for sx in (-1, 1):
            x = cx + sx * e - (R * 0.55 if sx > 0 else 0)
            y = cy + ey + 14 * s
            for row in range(3):
                xx = x
                for _ in range(int(rng.integers(3, 7))):
                    wdt = (6 + 16 * rng.random()) * s
                    if xx + wdt > x + R * 0.55:
                        break
                    col = self.c_acc if rng.random() < 0.2 else tint(self.c_main, 0.75)
                    rect(d, (xx, y, xx + wdt, y + 6 * s), col)
                    xx += wdt + 5 * s
                y += 12 * s

    def _floor(self, d: ImageDraw.ImageDraw, k: float, ctx: FrameContext, glow: bool,
               since: float) -> None:
        W, H = self.width * k, self.height * k
        s = self.s * k
        hy = HORIZON * H
        cx = W / 2
        f = (H - hy) * 0.35
        wmul = 2.5 if glow else 1.0
        main = self.c_main
        bright = 0.55 + 0.25 * ctx.energy + 0.35 * ctx.kick + 0.5 * ctx.drop
        z_near, z_far = 0.35, 14.0
        def P(X, z):
            return cx + X * W * 0.18 / z, hy + f / z
        for i in range(-24, 25, 2 if glow else 1):  # rails towards the horizon
            X = i * 0.5
            x0, y0 = P(X, z_far)
            x1, y1 = P(X, z_near)
            c = tint(main, bright * (0.5 if i % 4 else 0.95))
            d.line([(x0, y0), (x1, y1)], fill=c, width=max(1, int(round(1.6 * s * wmul))))
        speed = 2.2 + 3.0 * ctx.energy + 4 * ctx.drop
        step = 0.5
        ph = (ctx.t * speed) % step
        z = z_near - ph
        while z < z_far:
            if z > 0.05:
                y = hy + f / z
                near = min(1.0, 1.4 / z)
                c = tint(main, bright * (0.2 + 0.8 * near) * min(1.0, (z_far - z) / 4))
                d.line([(0, y), (W, y)], fill=c, width=max(1, int(round((0.8 + 2.2 * near) * s * wmul))))
            z += step
        for t0 in self.pulses:  # scan pulse racing to the camera after each kick
            age = (ctx.t - t0) / 0.45
            if 0 <= age < 1:
                y = hy + (H - hy) * age ** 1.8
                c = lighten(self.c_acc, 0.25 + 0.4 * (1 - age))
                d.line([(0, y), (W, y)], fill=tint(c, 1 - age * 0.6), width=max(1, int((3 + 6 * age) * s * wmul)))
        d.line([(0, hy), (W, hy)], fill=lighten(main, 0.5), width=max(1, int(2 * s * wmul)))

    def _panel(self, d: ImageDraw.ImageDraw, p: dict, ctx: FrameContext, alpha: float) -> None:
        W, H, s = self.width, self.height, self.s
        x0, y0, x1, y1 = p["box"][0] * W, p["box"][1] * H, p["box"][2] * W, p["box"][3] * H
        main = tint(self.c_main, alpha)
        acc = tint(self.c_acc, alpha)
        c = 14 * s
        w = max(1, int(2 * s))
        d.line([(x0 + c, y0), (x1, y0), (x1, y1 - c), (x1 - c, y1), (x0, y1), (x0, y0 + c), (x0 + c, y0)],
               fill=main, width=w)
        rect(d, (x0 + c + 4 * s, y0 + 5 * s, x0 + (x1 - x0) * 0.45, y0 + 11 * s), acc)
        rect(d, (x1 - 30 * s, y0 + 5 * s, x1 - 8 * s, y0 + 11 * s), main)
        ix0, iy0, ix1, iy1 = x0 + 10 * s, y0 + 20 * s, x1 - 10 * s, y1 - 10 * s
        spec = np.asarray(ctx.spectrum, dtype=np.float32)
        if spec.size == 0:
            spec = np.zeros(32, np.float32)
        if p["kind"] == "bars":
            n = 16
            bw = (ix1 - ix0) / n
            for i in range(n):
                v = float(spec[int(i * len(spec) / n)])
                top = iy1 - (iy1 - iy0) * min(1.0, 0.08 + v)
                rect(d, (ix0 + i * bw + 1, top, ix0 + (i + 0.7) * bw, iy1), acc if v > 0.75 else main)
        elif p["kind"] == "wave":
            pts = []
            n = 48
            amp = (iy1 - iy0) * 0.42 * (0.3 + 0.7 * ctx.energy + 0.5 * ctx.kick)
            for i in range(n + 1):
                u = i / n
                v = math.sin(u * 18 + ctx.t * 9) * 0.6 + math.sin(u * 41 - ctx.t * 13) * 0.4 * ctx.high
                pts.append((ix0 + u * (ix1 - ix0), (iy0 + iy1) / 2 + v * amp))
            d.line(pts, fill=lighten(main, 0.2), width=max(1, int(2 * s)))
            d.line([(ix0, (iy0 + iy1) / 2), (ix1, (iy0 + iy1) / 2)], fill=tint(main, 0.4), width=1)
        elif p["kind"] == "text":
            rng = np.random.default_rng(p["seed"] * 100 + int(ctx.t * 6))
            y = iy0
            while y < iy1 - 6 * s:
                x = ix0
                while True:
                    wdt = (5 + 20 * rng.random()) * s
                    if x + wdt > ix1:
                        break
                    rect(d, (x, y, x + wdt, y + 5 * s), acc if rng.random() < 0.12 else main)
                    x += wdt + 5 * s
                y += 11 * s
        else:  # radar
            r = min(ix1 - ix0, iy1 - iy0) / 2
            ccx, ccy = (ix0 + ix1) / 2, (iy0 + iy1) / 2
            for rr in (r, r * 0.6):
                d.ellipse((ccx - rr, ccy - rr, ccx + rr, ccy + rr), outline=main, width=max(1, int(1.5 * s)))
            a = ctx.t * 3.0
            d.line([(ccx, ccy), (ccx + math.cos(a) * r, ccy + math.sin(a) * r)], fill=lighten(main, 0.3),
                   width=max(1, int(2 * s)))
            rng = np.random.default_rng(p["seed"])
            for _ in range(5):
                ba, br = rng.random() * 6.28, rng.random() * r * 0.9
                lit = ((a - ba) % (2 * math.pi)) < 1.2
                bx, by = ccx + math.cos(ba) * br, ccy + math.sin(ba) * br
                rb = 3 * s
                d.ellipse((bx - rb, by - rb, bx + rb, by + rb), fill=acc if lit else tint(main, 0.4))

    # -- frame --------------------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        rng = self.rng
        hit = self.kicks(ctx.kick)
        since = self.drop_clock(ctx)
        if hit or ctx.is_drop:
            self.shocks.append(ctx.t)
            self.pulses.append(ctx.t)
            self.readout_seed += 1
        if int(ctx.t * 2.13) != int((ctx.t - ctx.dt) * 2.13):
            self.readout_seed += 1
        self.shocks = [t0 for t0 in self.shocks if ctx.t - t0 < 0.4]
        self.pulses = [t0 for t0 in self.pulses if ctx.t - t0 < 0.45]

        # ---- soft light (1/8) ----------------------------------------------------------
        main = np.array(self.c_main, np.float32)
        acc = np.array(self.c_acc, np.float32)
        soft = (self.horizon_glow * (0.45 + 0.3 * ctx.energy + 0.5 * ctx.drop))[..., None] * acc * 0.8
        soft += (self.center_glow * (0.22 + 0.3 * ctx.kick + 0.3 * ctx.drop))[..., None] * main
        scan_y = (ctx.t * 0.23) % 1.3 - 0.15
        soft += (np.exp(-((self.q_y - scan_y) / 0.012) ** 2) * 0.22)[..., None] * main
        # glow layer at 1/8: the soft fields + thick copies of the floor grid and the HUD, blurred
        glow = to_img(soft)
        gd = ImageDraw.Draw(glow)
        self._floor(gd, 0.125, ctx, True, since)
        self._hud(gd, 0.125, ctx, True)
        glow = glow.filter(ImageFilter.GaussianBlur(max(0.8, 2.2 * s)))
        half = ImageChops.add(self.back, glow.resize((self.hw, self.hh), Image.BILINEAR))

        # ---- data rain (half res) --------------------------------------------------------
        nr = self.nrows
        period = nr + self.col_len + 12
        head = (self.col_off + ctx.t * self.col_speed * (1 + 0.8 * ctx.energy + 1.5 * ctx.drop)) % period
        rows = np.arange(nr, dtype=np.float32)[:, None]
        dist = head[None, :] - rows
        frac = np.clip(1 - dist / self.col_len[None, :], 0.0, 1.0)
        trail = np.where((dist >= 0) & (dist < self.col_len[None, :]), frac ** 1.6, 0.0)
        live = self.col_on[None, :] * self.col_depth[None, :] * self.rain_keep
        inten = trail * live * (0.8 + 0.5 * ctx.kick)
        hr = np.floor(head).astype(int)
        hc = np.nonzero((hr < nr) & self.col_on)[0]
        hc = [c for c in hc if self.rain_keep[hr[c], c] > 0.3]
        head_cells = [(c, hr[c]) for c in hc]
        u = self.u
        rows_used = self.rain_rows
        grid = Image.fromarray((np.clip(inten[:rows_used], 0, 1) * 255).astype(np.uint8), "L")
        grid = grid.resize((self.rain_w, rows_used * 6 * u), Image.NEAREST)
        fld = self.field_imgs[int(ctx.t * 7) % 2]
        # glyphs are stamped through masks (the backdrop is dark there): one color, white heads
        half.paste(self.c_main, (0, 0), ImageChops.multiply(grid, fld))


        # holo panel glass: a faint tint with scanlines
        flick = 1.0
        if since < 0.6:
            flick = 0.4 + 0.6 * float(rng.random() < 0.6)
        for p in self.panels:
            bx = [int(v * self.hw) if i % 2 == 0 else int(v * self.hh) for i, v in enumerate(p["box"])]
            reg = half.crop(bx)
            a = np.asarray(reg, dtype=np.uint16)
            tintv = (main * 0.10 * flick).astype(np.uint16)
            a = np.minimum(a + tintv, 255)
            a[1::2] = a[1::2] * 3 // 4
            half.paste(Image.fromarray(a.astype(np.uint8), "RGB"), bx[:2])

        frame = half.resize((W, H), Image.NEAREST)
        d = ImageDraw.Draw(frame)
        self._floor(d, 1.0, ctx, False, since)
        hcol = lighten(self.c_main, 0.8)
        for c, r in head_cells:  # bright heads of the data rain
            x, y = c * 8 * u, r * 12 * u
            rect(d, (x, y, x + 6 * u - 1, y + 10 * u - 1), hcol)
        for p in self.panels:
            self._panel(d, p, ctx, 0.9 * flick)
        self._brackets(d, ctx)
        self._hud(d, 1.0, ctx, False)

        # ---- glitch storm after the drop ------------------------------------------------------
        g = max(0.0, 1.0 - since / 0.7) if since >= 0 else 0.0
        if g > 0.02 or (ctx.kick > 0.9 and rng.random() < 0.3):
            g = max(g, 0.25)
            frame = self._glitch(frame, g)
        return frame

    def _glitch(self, frame: Image.Image, g: float) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        rng = self.rng
        for _ in range(int(3 + 10 * g)):
            h = int((6 + 80 * rng.random() ** 2) * s * (0.5 + g))
            y = int(rng.random() * (H - h))
            dx = int((rng.random() - 0.5) * 160 * s * g)
            if h < 1 or dx == 0:
                continue
            band = frame.crop((0, y, W, y + h))
            if rng.random() < 0.4:  # split the color channels on this band
                r, gg, b = band.split()
                off = int(abs(dx) * 0.5) + 1
                r = ImageChops.offset(r, off, 0)
                b = ImageChops.offset(b, -off, 0)
                band = Image.merge("RGB", (r, gg, b))
            frame.paste(ImageChops.offset(band, dx, 0), (0, y))
        if rng.random() < 0.35 * g:  # a few inverted blocks
            for _ in range(3):
                bw, bh = int(rng.random() * W * 0.4) + 2, int(rng.random() * 50 * s) + 2
                x, y = int(rng.random() * (W - bw)), int(rng.random() * (H - bh))
                blk = frame.crop((x, y, x + bw, y + bh))
                frame.paste(ImageChops.invert(blk), (x, y))
        return frame
