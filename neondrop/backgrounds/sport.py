"""Sport: big night game in an arena. Floodlights, camera flashes, LED ribbons, confetti."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from neondrop import fx
from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._stage import (rect, DropClock, KickTrigger, lighten, polar_grid, smoothstep,
                                         tile_crop, tint, to_img)
from neondrop.backgrounds.base import Background
from neondrop.palette import mix
from neondrop.styles.base import FrameContext

# vertical layout, relative to the frame height
ROOF = 0.065
RIBBON_TOP = (0.228, 0.242)  # upper LED ribbon (balcony front)
RIBBON = (0.538, 0.566)  # main LED fascia between stands and floor
FLOOR = 0.566
VANISH = 0.43  # vanishing point of the court
COURT_HALF = 0.30  # court half width (fraction of W) at the far baseline
LAMP = (255, 248, 232)


@BACKGROUNDS.register
class Sport(Background):
    name = "sport"
    title = "Sport Arena"
    description = ("Big night game in an arena: floodlights sweep through the haze, the crowd "
                   "flashes on every kick, LED ribbons run and confetti explodes on the drop.")
    default_logo_fx = ("pulse", "shine")
    default_fx = ("lens-flare", "camera-shake")
    vignette = 0.3

    # -- geometry ----------------------------------------------------------------

    def _proj(self, X: float, z: float) -> tuple[float, float]:
        """World point on the court (X in court half widths, z = depth, 1 = far baseline)."""
        H, W = self.height, self.width
        f = (FLOOR - VANISH) * H
        return self.cx + X * COURT_HALF * W / z, VANISH * H + f / z

    def setup(self) -> None:
        W, H, s, rng = self.width, self.height, self.s, self.rng
        pal = self.palette
        self.hw, self.hh = hw, hh = max(8, W // 2), max(8, H // 2)
        self.qw, self.qh = qw, qh = max(8, W // 8), max(8, H // 8)

        # ---- static backdrop at half resolution ------------------------------------
        yy, xx = np.mgrid[0:hh, 0:hw].astype(np.float32)
        yn, xn = yy / hh, xx / hw
        back = np.zeros((hh, hw, 3), dtype=np.float32)
        roof = np.array((5, 6, 12), np.float32)
        stands = np.array((13, 15, 26), np.float32)
        back[:] = roof
        st = (yn >= ROOF) & (yn < FLOOR)
        lift = smoothstep(ROOF, RIBBON[0], yn)[..., None]
        back = np.where(st[..., None], stands * (0.6 + 0.8 * lift), back)
        # floor: dark glossy court, painted zones found by inverse perspective
        f = (FLOOR - VANISH) * hh
        fl = yn >= FLOOR
        z = np.where(fl, f / np.maximum(1.0, yy - VANISH * hh), 99.0)
        X = (xx - hw / 2) * z / (COURT_HALF * hw)
        inside = fl & (np.abs(X) <= 1.0) & (z <= 1.0)
        key = inside & (np.abs(X) <= 0.32) & (z >= 0.8)
        circle = inside & (np.hypot(X, (z - 0.55) * 2.2) <= 0.3)
        base_floor = np.array((7, 8, 14), np.float32)
        paint = np.array(mix(pal[0], (12, 13, 22), 0.9), np.float32)
        paint2 = np.array(mix(pal[1 % len(pal)], (10, 10, 18), 0.8), np.float32)
        floor = base_floor + np.zeros_like(back)
        floor = np.where(inside[..., None], paint, floor)
        floor = np.where((key | circle)[..., None], paint2, floor)
        sheen = smoothstep(FLOOR, FLOOR + 0.12, yn) * (1 - smoothstep(FLOOR + 0.12, 1.0, yn))
        floor = floor * (0.8 + 0.5 * sheen[..., None]) * (
            0.7 + 0.5 * np.exp(-((xn - 0.5) / 0.3) ** 2)[..., None])
        back = np.where(fl[..., None], floor, back)
        self.back = to_img(back)
        del yy, xx, yn, xn, back, floor, z, X

        # crowd: rows of heads, smaller and darker towards the roof
        d = ImageDraw.Draw(self.back)
        self.seats: list[tuple[float, float]] = []  # full-res positions, for camera flashes
        y = ROOF * hh + 2
        tints = [mix(c, (46, 48, 60), 0.75) for c in pal] + [(64, 60, 58), (48, 50, 58), (40, 40, 46)]
        while y < RIBBON[0] * hh:
            depth = (y / hh - ROOF) / (RIBBON[0] - ROOF)
            sp = max(1.5, (2.2 + 7.5 * depth ** 1.3) * s)
            r = sp * 0.45
            x = -rng.random() * sp
            lum = 0.22 + 0.45 * depth
            if RIBBON_TOP[0] * hh - sp < y < RIBBON_TOP[1] * hh + sp:
                y += sp
                continue
            while x < hw + sp:
                c = tints[int(rng.integers(len(tints)))]
                k = lum * (0.45 + 0.7 * rng.random())
                jx, jy = (rng.random() - 0.5) * sp * 0.5, (rng.random() - 0.5) * sp * 0.4
                d.ellipse((x + jx - r, y + jy - r, x + jx + r, y + jy + r * 1.25), fill=tint(c, k))
                if rng.random() < 0.5:
                    self.seats.append(((x + jx) * 2, (y + jy) * 2))
                x += sp * (0.95 + 0.2 * rng.random())
            y += sp * 0.92
        # aisles: stairs cutting the stands in perspective
        for k in range(-5, 6):
            x0 = hw / 2 + k * hw * 0.17
            x1 = hw / 2 + k * hw * 0.27
            d.line([(x0, ROOF * hh), (x1, RIBBON[0] * hh)], fill=(6, 7, 12), width=max(1, int(4 * s)))
        # balcony front under the upper ribbon, and the roof truss
        rect(d, (0, RIBBON_TOP[1] * hh, hw, RIBBON_TOP[1] * hh + 5 * s), (4, 4, 8))
        for k in range(14):
            xk = k * hw / 13
            d.line([(xk, 0), (xk + hw * 0.05, ROOF * hh)], fill=(16, 18, 28), width=max(1, int(2 * s)))
        d.line([(0, ROOF * hh * 0.6), (hw, ROOF * hh * 0.6)], fill=(18, 20, 30), width=max(1, int(3 * s)))

        # ---- soft light fields at 1/8 resolution -------------------------------------
        self.sources = []
        for side in (-1, 1):
            for j, (fxp, fyp) in enumerate(((0.07, 0.035), (0.25, 0.022))):
                x = W / 2 + side * (0.5 - fxp) * W
                y = fyp * H
                ang, dist = polar_grid((qh, qw), (x / 8, y / 8))
                aim = -side * (0.36 + 0.2 * j)
                fall = (np.clip(1.0 - dist / (qh * 1.15), 0.0, 1.0) ** 1.3).astype(np.float32)
                self.sources.append(dict(x=x, y=y, ang=ang, fall=fall, aim=aim, side=side,
                                         ph=rng.random() * 6.28, w=0.045 + 0.012 * j))
        self.haze = fx.value_noise((qw * 2, qh * 2), octaves=3, seed=self.seed + 5).astype(np.float32)
        qy, qx = np.mgrid[0:qh, 0:qw].astype(np.float32)
        self.q_y, self.q_x = qy, qx
        self.lamp_glow = sum(np.exp(-((qx - sr["x"] / 8) ** 2 + (qy - sr["y"] / 8) ** 2) / (2 * (7 * s) ** 2 + 1))
                             for sr in self.sources)
        ry0, ry1 = RIBBON[0] * qh, RIBBON[1] * qh
        prof = np.where(qy < ry0, np.exp(-((ry0 - qy) / (0.05 * qh)) ** 2),
                        np.where(qy > ry1, np.exp(-((qy - ry1) / (0.11 * qh)) ** 2), 1.0))
        self.ribbon_spill = prof.astype(np.float32)
        # glossy floor: long vertical reflections of the floodlight banks
        fl0 = FLOOR * qh
        self.floor_refl = sum(
            np.exp(-((qx - sr["x"] / 8) / (0.035 * qw)) ** 2) * np.clip((qy - fl0) / (0.03 * qh), 0, 1)
            * np.exp(-np.maximum(0.0, qy - fl0) / (0.16 * qh)) for sr in self.sources).astype(np.float32)

        # LED ribbon pixel texture (dot matrix)
        self.r_rows = (int(RIBBON[0] * hh), max(int(RIBBON[0] * hh) + 2, int(RIBBON[1] * hh)))
        self.t_rows = (int(RIBBON_TOP[0] * hh), max(int(RIBBON_TOP[0] * hh) + 2, int(RIBBON_TOP[1] * hh)))
        pitch = max(2, int(round(3 * s)))
        self.led_x = np.arange(hw, dtype=np.float32) / hw
        gx = (np.arange(hw) % pitch) < pitch - 1
        self.led_mask_cols = gx.astype(np.float32) * 0.65 + 0.35
        self.pitch = pitch

        self.pal_arr = np.array(pal, dtype=np.float32)
        rh = min(hh - self.r_rows[1], int(0.2 * hh))
        self.refl_lut = [int(v * 0.42) for v in range(256)] * 3
        fade = np.linspace(1.0, 0.0, max(1, rh), dtype=np.float32) ** 1.5
        self.refl_fade = Image.fromarray((np.repeat(fade[:, None], hw, 1) * 255).astype(np.uint8), "L").convert("RGB")
        self.kicks = KickTrigger()
        self.drop_clock = DropClock()
        self.confetti = np.zeros((0, 9), dtype=np.float32)  # x y vx vy w h phase spin color
        self.conf_colors = list(pal) + [(255, 255, 255), (255, 214, 64), lighten(pal[0], 0.4)]
        self.streaks: list[list[float]] = []
        self.flash_bank: list[tuple[float, float, float]] = []

    # -- pieces --------------------------------------------------------------------

    def _ribbon(self, rows: tuple[int, int], ctx: FrameContext, speed: float, flash: float, offset: float):
        h = rows[1] - rows[0]
        x = self.led_x
        n = len(self.pal_arr)
        t = ctx.t
        # running chevrons in palette colors, with a bright sweep on every beat
        u = (x * 6.0 - t * speed + offset) % 1.0
        chev = (u < 0.5).astype(np.float32)
        idx = ((x * 6.0 - t * speed + offset) // 1).astype(int) % n
        base = self.pal_arr[idx] * (0.55 + 0.45 * chev[:, None])
        sweep = np.exp(-((x - ((ctx.beat_phase * 1.4 - 0.2))) / 0.06) ** 2)[:, None]
        if ctx.drop > 0.05:  # rainbow run after the drop
            idx2 = ((x * 14 - t * speed * 3) // 1).astype(int) % n
            base = base * (1 - ctx.drop) + self.pal_arr[idx2] * ctx.drop * 1.2
        row = base * (0.55 + 0.3 * ctx.energy) + 255 * (0.5 * sweep + flash)
        row *= self.led_mask_cols[:, None]
        band = np.repeat(row[None, :, :], h, axis=0)
        band[(np.arange(h) % self.pitch) == self.pitch - 1] *= 0.4
        band[0] *= 0.3
        band[-1] *= 0.3
        return to_img(band)

    def _spawn_confetti(self, n_center: int, n_top: int) -> None:
        rng, W, H, s = self.rng, self.width, self.height, self.s
        parts = []
        if n_center:
            a = rng.random(n_center) * 2 * math.pi
            v = (0.35 + 1.1 * rng.random(n_center) ** 0.7) * W * 1.4
            vx, vy = np.cos(a) * v, np.sin(a) * v - 0.5 * H
            x = self.cx + np.cos(a) * self.logo_radius * 0.6
            y = self.cy + np.sin(a) * self.logo_radius * 0.6
            parts.append(np.stack([x, y, vx, vy], 1))
        if n_top:
            x = rng.random(n_top) * W
            y = -rng.random(n_top) * H * 0.4
            vx = (rng.random(n_top) - 0.5) * W * 0.2
            vy = (0.1 + 0.2 * rng.random(n_top)) * H
            parts.append(np.stack([x, y, vx, vy], 1))
        p = np.concatenate(parts, 0)
        n = len(p)
        extra = np.stack([
            (12 + 12 * rng.random(n)) * s, (6 + 5 * rng.random(n)) * s,
            rng.random(n) * 6.28, (4 + 10 * rng.random(n)) * np.sign(rng.random(n) - 0.5),
            rng.integers(0, len(self.conf_colors), n).astype(np.float32)], 1)
        self.confetti = np.concatenate([self.confetti, np.concatenate([p, extra], 1).astype(np.float32)], 0)

    # -- frame ---------------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        rng = self.rng
        hit = self.kicks(ctx.kick)
        since = self.drop_clock(ctx)
        if ctx.is_drop:
            self._spawn_confetti(int(260), int(220))
        power = 0.35 + 0.25 * ctx.energy + 0.45 * ctx.kick + 0.6 * ctx.drop

        # ---- soft light (1/8 res) ---------------------------------------------------
        t = ctx.t
        haze = tile_crop(self.haze, t * 6, t * 2.5, self.qh, self.qw)
        haze = 0.35 + 0.9 * haze
        acc = np.zeros((self.qh, self.qw, 3), dtype=np.float32)
        light = np.zeros((self.qh, self.qw), dtype=np.float32)
        hits = []
        for i, sr in enumerate(self.sources):
            sweep = 0.16 * math.sin(t * 0.55 + sr["ph"]) + 0.06 * math.sin(t * 1.3 + i)
            aim = sr["aim"] + sweep * (1 + 0.6 * ctx.drop)
            k = 1.0 / (sr["w"] * (1 + 0.25 * ctx.kick))
            dd = (sr["ang"] - aim) * k
            light += np.exp(-dd * dd) * sr["fall"]
            hy = 0.83 * H
            hits.append((sr["x"] + math.tan(aim) * (hy - sr["y"]), hy))
        acc += (light * haze * power * 150)[..., None] * (np.array(LAMP, np.float32) / 255)
        acc += (self.lamp_glow * (110 + 120 * ctx.kick + 120 * ctx.drop))[..., None] * (
            np.array(LAMP, np.float32) / 255)
        acc += (self.floor_refl * (40 + 50 * power))[..., None] * (np.array(LAMP, np.float32) / 255)
        led_col = self.pal_arr[int(t * 2) % len(self.pal_arr)]
        flash = 0.55 * ctx.kick ** 2 + 0.8 * max(0.0, ctx.drop - 0.4)
        acc += (self.ribbon_spill * (0.35 + 0.4 * ctx.energy + flash))[..., None] * led_col * 0.45
        soft = to_img(acc).resize((self.hw, self.hh), Image.BILINEAR)

        # ---- half-res backdrop + LED ribbons ----------------------------------------------
        half = ImageChops.add(self.back, soft)
        half.paste(self._ribbon(self.r_rows, ctx, 0.6, flash, 0.0), (0, self.r_rows[0]))
        half.paste(self._ribbon(self.t_rows, ctx, -0.4, flash * 0.7, 0.37), (0, self.t_rows[0]))
        # glossy floor: a blurred, darkened mirror image of the stands and the ribbon
        fy = self.r_rows[1]
        rh = min(self.hh - fy, int(0.2 * self.hh))
        if rh > 4:
            src = half.crop((0, fy - rh, self.hw, fy)).reduce(4).transpose(Image.FLIP_TOP_BOTTOM)
            refl = src.resize((self.hw, rh), Image.BILINEAR).point(self.refl_lut)
            refl = ImageChops.multiply(refl, self.refl_fade)
            half.paste(ImageChops.add(half.crop((0, fy, self.hw, fy + rh)), refl), (0, fy))
        frame = half.resize((W, H), Image.NEAREST)
        d = ImageDraw.Draw(frame)

        # ---- court lines -------------------------------------------------------------------
        accent = self.palette[0]
        line_c = mix((150, 156, 170), lighten(accent, 0.35), min(1.0, 0.5 * ctx.kick + ctx.drop))
        lw = lambda z: max(1, int(round(2.6 * s / z * 0.55)))  # noqa: E731
        P = self._proj
        zs = np.linspace(1.0, 0.18, 24)
        for X in (-1.0, 1.0):  # sidelines
            for z0, z1 in zip(zs[:-1], zs[1:]):
                d.line([P(X, z0), P(X, z1)], fill=line_c, width=lw(z1))
        d.line([P(-1.0, 1.0), P(1.0, 1.0)], fill=line_c, width=lw(1.0))  # far baseline
        d.line([P(-1.4, 0.55), P(1.4, 0.55)], fill=line_c, width=lw(0.55))  # midcourt
        glow = min(1.0, 0.8 * ctx.kick + ctx.drop)
        if glow > 0.05:  # the center circle lights up like an LED court
            ring = [P(0.3 * math.cos(a), 0.55 + 0.3 * math.sin(a) / 2.2) for a in np.linspace(0, 2 * math.pi, 49)]
            d.line(ring, fill=tint(accent, 0.5 + 0.5 * glow), width=max(1, int(lw(0.55) * (2 + 4 * glow))))
        for rad, zc in ((0.3, 0.55), (0.1, 0.55)):  # center circle
            pts = [P(rad * math.cos(a), zc + rad * math.sin(a) / 2.2) for a in np.linspace(0, 2 * math.pi, 49)]
            d.line(pts, fill=line_c, width=lw(zc))
        key = [P(-0.32, 1.0), P(-0.32, 0.8), P(0.32, 0.8), P(0.32, 1.0)]
        d.line(key, fill=line_c, width=lw(0.8))
        arc = [P(0.85 * math.cos(a), 1.0 - 0.85 * math.sin(a) / 2.2 * 0.9) for a in np.linspace(0.05, math.pi - 0.05, 33)]
        d.line(arc, fill=line_c, width=lw(0.8))

        # ---- motion streaks racing along the floor ---------------------------------------
        if hit or rng.random() < 0.15 + 0.4 * ctx.energy:
            for _ in range(1 + 3 * int(hit) + 6 * int(ctx.is_drop)):
                self.streaks.append([(rng.random() - 0.5) * 3.4, 1.0 + 0.3 * rng.random(),
                                     0.05 + 0.1 * rng.random(), float(rng.integers(len(self.palette)))])
        speed = (1.2 + 1.5 * ctx.energy + 2.5 * ctx.drop) * ctx.dt
        keep = []
        for sk in self.streaks:
            sk[1] -= speed * sk[1]  # perspective: they speed up when they come closer
            z_head = sk[1]
            if z_head < 0.12:
                continue
            keep.append(sk)
            z_tail = z_head + sk[2]
            c = lighten(self.color(int(sk[3])), 0.3)
            ax, ay = P(sk[0], z_head)
            bx, by = P(sk[0], min(1.6, z_tail))
            w0 = 7 * s * 0.35 / z_head
            nx, ny = ay - by, bx - ax  # normal, for a tapered comet shape
            ln = max(1e-3, math.hypot(nx, ny))
            nx, ny = nx / ln, ny / ln
            for k, cc in ((1.0, tint(c, 0.45)), (0.45, lighten(c, 0.55))):
                d.polygon([(bx, by), (ax + nx * w0 * k, ay + ny * w0 * k), (ax - nx * w0 * k, ay - ny * w0 * k)], fill=cc)
        self.streaks = keep[-40:]

        # ---- floodlight banks ----------------------------------------------------------------
        for sr in self.sources:
            bw, bh = 46 * s, 22 * s
            x0, y0 = sr["x"] - bw / 2, sr["y"] - bh / 2
            rect(d, (x0 - 3 * s, y0 - 3 * s, x0 + bw + 3 * s, y0 + bh + 3 * s), (20, 20, 26))
            lamp = tint(LAMP, min(1.0, 0.75 + 0.5 * power))
            r = 4.2 * s
            for gx in range(4):
                for gy in range(2):
                    px, py = x0 + (gx + 0.5) * bw / 4, y0 + (gy + 0.5) * bh / 2
                    d.ellipse((px - r, py - r, px + r, py + r), fill=lamp)
            if ctx.kick > 0.3 or ctx.drop > 0.3:  # star glint
                L = (40 + 90 * max(ctx.kick, ctx.drop)) * s
                gl = tint(LAMP, 0.5 + 0.5 * max(ctx.kick, ctx.drop))
                d.line([(sr["x"] - L, sr["y"]), (sr["x"] + L, sr["y"])], fill=gl, width=max(1, int(2 * s)))
                d.line([(sr["x"], sr["y"] - L * 0.6), (sr["x"], sr["y"] + L * 0.6)], fill=gl, width=max(1, int(2 * s)))

        # ---- camera flashes in the crowd -----------------------------------------------------
        n = int(4 + 10 * ctx.energy + 45 * ctx.kick ** 1.5 + 110 * ctx.drop ** 1.5)
        if self.seats and n:
            idx = rng.integers(0, len(self.seats), n)
            for k in idx:
                x, y = self.seats[k]
                depth = (y / H - ROOF) / (RIBBON[0] - ROOF)
                r = (1.5 + 2.5 * depth) * s
                L = r * (2.5 + 3 * rng.random())
                d.line([(x - L, y), (x + L, y)], fill=(200, 210, 230), width=max(1, int(r * 0.5)))
                d.line([(x, y - L), (x, y + L)], fill=(200, 210, 230), width=max(1, int(r * 0.5)))
                d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255))

        # ---- confetti ---------------------------------------------------------------------
        cf = self.confetti
        if len(cf):
            dt = ctx.dt
            cf[:, 2] *= (1 - 2.2 * dt)
            cf[:, 3] = cf[:, 3] * (1 - 2.2 * dt) + 0.55 * H * dt
            cf[:, 3] = np.minimum(cf[:, 3], 0.16 * H + np.abs(cf[:, 2]) * 0.1)
            cf[:, 2] += np.sin(cf[:, 6] * 0.7 + ctx.t * 3) * W * 0.25 * dt
            cf[:, 0] += cf[:, 2] * dt
            cf[:, 1] += cf[:, 3] * dt
            cf[:, 6] += cf[:, 7] * dt
            cf = cf[(cf[:, 1] < H + 30 * s) & (cf[:, 0] > -60 * s) & (cf[:, 0] < W + 60 * s)]
            self.confetti = cf
            for x, y, _vx, _vy, w, h, ph, _sp, ci in cf:
                if y < -20 * s:
                    continue
                flip = math.cos(ph * 1.7)
                ca, sa = math.cos(ph), math.sin(ph)
                hw2, hh2 = w / 2, h / 2 * max(0.15, abs(flip))
                pts = [(x + ca * dx - sa * dy, y + sa * dx + ca * dy)
                       for dx, dy in ((-hw2, -hh2), (hw2, -hh2), (hw2, hh2), (-hw2, hh2))]
                c = self.conf_colors[int(ci)]
                d.polygon(pts, fill=c if flip > 0 else tint(c, 0.55))
        return frame
