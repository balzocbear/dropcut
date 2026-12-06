"""Club: inside a packed club. LED wall, moving-head beams in the haze, a crowd with hands up."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from neondrop import fx
from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._stage import rect, DropClock, KickTrigger, lighten, polar_grid, tile_crop, tint, to_img
from neondrop.backgrounds.base import Background
from neondrop.styles.base import FrameContext

TRUSS = 0.035
WALL = (0.045, 0.075, 0.955, 0.6)  # x0, y0, x1, y1 relative
ROWS = ((0.82, 0.52, 0.42), (0.875, 0.74, 0.16), (0.95, 1.05, 0.0))  # y, scale, how much the haze lights them  # y, scale, color


@BACKGROUNDS.register
class Club(Background):
    name = "club"
    title = "Club Night"
    description = ("Inside a packed club: an LED wall pulses with the spectrum, moving heads cut "
                   "through the haze, the crowd jumps on every kick and strobes go off on the drop.")
    default_logo_fx = ("pulse", "echo")
    default_fx = ("strobe", "zoom-blur")
    vignette = 0.35

    def setup(self) -> None:
        W, H, s, rng = self.width, self.height, self.s, self.rng
        pal = self.palette
        self.hw, self.hh = hw, hh = max(8, W // 2), max(8, H // 2)
        self.qw, self.qh = qw, qh = max(8, W // 8), max(8, H // 8)
        self.pal_arr = np.array(pal, dtype=np.float32)

        # ---- LED wall geometry (half res) ----------------------------------------------
        x0, y0, x1, y1 = WALL
        self.wall_box = (int(x0 * hw), int(y0 * hh), int(x1 * hw), int(y1 * hh))
        ww = self.wall_box[2] - self.wall_box[0]
        wh = self.wall_box[3] - self.wall_box[1]
        self.cols = 22
        pitch = max(2, ww // self.cols)
        self.cols = max(4, ww // pitch)
        self.rows = max(4, wh // pitch)
        ww, wh = self.cols * pitch, self.rows * pitch
        bx = (hw - ww) // 2
        self.wall_box = (bx, self.wall_box[1], bx + ww, self.wall_box[1] + wh)
        self.pitch = pitch
        rr, cc = np.mgrid[0:self.rows, 0:self.cols].astype(np.float32)
        self.cell_x = (cc + 0.5) / self.cols - 0.5  # -0.5..0.5
        self.cell_y = (rr + 0.5) / self.rows  # 0..1 top to bottom
        # cells behind the logo stay dimmer
        wall_cy = (self.cy / 2 - self.wall_box[1]) / wh
        aspect = wh / ww
        self.cell_dist = np.hypot(self.cell_x, (self.cell_y - wall_cy) * aspect)
        self.logo_dim = 1 - 0.6 * np.exp(-(self.cell_dist / 0.28) ** 2)

        # ---- static backdrop (half res): dark room, wall frame, truss ---------------------
        back = Image.new("RGB", (hw, hh), (3, 3, 7))
        d = ImageDraw.Draw(back)
        wb = self.wall_box
        rect(d, (wb[0] - 6 * s, wb[1] - 6 * s, wb[2] + 6 * s, wb[3] + 6 * s), (10, 10, 14))
        ty = TRUSS * hh
        th = 10 * s
        rect(d, (0, ty - th, hw, ty + th), (18, 18, 24))
        n = 28
        for i in range(n):
            xa, xb = i * hw / n, (i + 1) * hw / n
            d.line([(xa, ty - th), (xb, ty + th)], fill=(40, 40, 50), width=max(1, int(1.5 * s)))
            d.line([(xa, ty + th), (xb, ty - th)], fill=(40, 40, 50), width=max(1, int(1.5 * s)))
        d.line([(0, ty - th), (hw, ty - th)], fill=(60, 60, 72), width=max(1, int(2 * s)))
        d.line([(0, ty + th), (hw, ty + th)], fill=(60, 60, 72), width=max(1, int(2 * s)))
        self.back = back

        # ---- moving heads (beams at 1/8 res) -----------------------------------------------
        self.heads = []
        for i in range(6):
            x = W * (0.1 + 0.8 * i / 5)
            y = TRUSS * H + 26 * s
            ang, dist = polar_grid((qh, qw), (x / 8, y / 8))
            fall = (np.clip(1 - dist / (qh * 1.1), 0, 1) ** 1.1).astype(np.float32)
            self.heads.append(dict(x=x, y=y, ang=ang, fall=fall, up=False, aim=0.0, i=i))
        for i in range(3):  # floor fixtures behind the crowd, shooting up
            x = W * (0.2 + 0.6 * i / 2)
            y = H * 0.79
            ang, dist = polar_grid((qh, qw), (x / 8, y / 8))
            ang = ang - math.pi  # 0 = straight up
            ang = (ang + math.pi) % (2 * math.pi) - math.pi
            fall = (np.clip(1 - dist / (qh * 0.9), 0, 1) ** 1.2).astype(np.float32)
            self.heads.append(dict(x=x, y=y, ang=ang, fall=fall, up=True, aim=0.0, i=i + 6))
        self.haze = fx.value_noise((qw * 2, qh * 2), octaves=3, seed=self.seed + 3).astype(np.float32)
        qy, qx = np.mgrid[0:qh, 0:qw].astype(np.float32)
        self.q_y = qy / qh
        self.logo_shade = (1 - 0.55 * np.exp(-(((qx - qw / 2) / (0.3 * qw)) ** 2
                                                 + ((qy - qh / 2) / (0.3 * qw)) ** 2))).astype(np.float32)
        self.crowd_glow = np.exp(-((self.q_y - 0.79) / 0.07) ** 2).astype(np.float32)
        self.wall_q = tuple(int(v / 4) for v in self.wall_box)  # wall box at 1/8 res

        # ---- crowd ---------------------------------------------------------------------------
        self.people = []
        for row, (yr, k, colr) in enumerate(ROWS):
            n = int((14 if row == 2 else 20 if row == 1 else 28) * max(0.6, W / H * 16 / 9))
            xs = (np.arange(n) + 0.5 + (rng.random(n) - 0.5) * 0.6) / n
            for x in xs:
                pose = int(rng.choice([0, 1, 1, 1, 2, 2, 3, 3, 3, 4], 1)[0])
                self.people.append(dict(
                    x=x * W, y=yr * H + (rng.random() - 0.5) * 18 * s * k, k=k * (0.88 + 0.24 * rng.random()),
                    row=row, lit=colr, pose=pose, ph=rng.random() * 6.28, amp=0.6 + 0.6 * rng.random(),
                    lag=rng.random() * 0.25, sway=rng.random() * 6.28))
        self.kick_hist = [0.0] * 8
        self.kicks = KickTrigger()
        self.drop_clock = DropClock()
        self.pattern = 0

    # -- LED wall content --------------------------------------------------------------------

    def _wall(self, ctx: FrameContext, since: float) -> np.ndarray:
        x, y, t = self.cell_x, self.cell_y, ctx.t
        pal = self.pal_arr
        n = len(pal)
        spec = np.asarray(ctx.spectrum, dtype=np.float32)
        if spec.size == 0:
            spec = np.zeros(32, np.float32)
        spec = spec / (float(spec.max()) + 0.25)
        p = self.pattern % 4
        if p == 0:  # mirrored spectrum bars rising from the bottom of the wall
            band = np.clip((np.abs(x) * 2 * (len(spec) - 1)).astype(int), 0, len(spec) - 1)
            lvl = spec[band] * (0.7 + 0.5 * ctx.energy)
            on = (1 - y) < lvl
            ci = (y * n * 0.999).astype(int)
            out = pal[ci] * on[..., None] * (0.55 + 0.45 * (1 - y))[..., None]
        elif p == 1:  # rings expanding from the center
            r = self.cell_dist
            wave = np.sin((r * 14 - t * 7) ) * 0.5 + 0.5
            ring = wave ** 6
            ci = ((r * 6 - t) % n).astype(int)
            out = pal[ci] * (0.15 + ring * (0.7 + 0.6 * ctx.kick))[..., None]
        elif p == 2:  # diagonal palette stripes
            u = (x * 3 + y * 2 - t * 0.9)
            ci = (np.floor(u * 2) % n).astype(int)
            stripe = (np.sin(u * math.pi * 2) * 0.5 + 0.5) ** 2
            out = pal[ci] * (0.2 + 0.8 * stripe)[..., None] * (0.6 + 0.5 * ctx.bass)
        else:  # sparkle field
            rng = np.random.default_rng(int(t * 12))
            spark = rng.random(x.shape) < (0.08 + 0.35 * ctx.kick)
            ci = rng.integers(0, n, x.shape)
            out = pal[ci] * (0.12 + spark * 0.9)[..., None]
        base = pal[(np.floor(x * 2 + y * 1.5 + t * 0.3) % n).astype(int)] * (0.10 + 0.06 * np.sin(y * 9 - t * 2))[..., None]
        out = np.maximum(out, base) * (0.6 + 0.4 * ctx.energy + 0.5 * ctx.kick)
        if since < 1.0:  # the drop: white flash, then a strobing checkerboard
            flash = 0.42 * max(0.0, 1 - since / 0.25)
            chk = ((np.floor(x * self.cols) + np.floor(y * self.rows) + int(t * 16)) % 2)[..., None]
            out = out * (1 - flash) + 255 * flash + chk * 255 * 0.3 * max(0.0, 1 - since)
        return out * self.logo_dim[..., None]

    # -- crowd -------------------------------------------------------------------------------

    def _person(self, d: ImageDraw.ImageDraw, p: dict, ctx: FrameContext, fill, grow: float, dy: float,
                lift: float, rim_pass: bool = False) -> None:
        u = p["k"] * self.s * grow
        x, y = p["x"], p["y"] + dy
        hr = 25 * u
        hy = y - 40 * u
        sh_y = hy + 42 * u
        d.ellipse((x - hr * 0.92, hy - hr, x + hr * 0.92, hy + hr), fill=fill)
        rect(d, (x - 9 * u, hy, x + 9 * u, sh_y), fill)  # neck
        bot = self.height + 5
        d.polygon([(x - 46 * u, sh_y + 8 * u), (x - 30 * u, sh_y - 4 * u), (x + 30 * u, sh_y - 4 * u),
                   (x + 46 * u, sh_y + 8 * u), (x + 54 * u, bot), (x - 54 * u, bot)], fill=fill)
        pose = p["pose"]
        beat = ctx.beat_phase
        pump = math.sin(beat * 2 * math.pi + p["ph"]) * 0.5 + 0.5
        aw = max(1, int(17 * u))
        for side in (-1, 1):
            sx, sy = x + side * 36 * u, sh_y + 2 * u
            if pose == 0 or (pose == 2 and side == -1) or (pose == 4 and side == 1):
                continue  # arm down, hidden by the crowd in front
            if pose == 1:  # V shape, waving
                a = math.radians(28 + 10 * pump) * side
                L1, L2 = 62 * u, 58 * u
                ex, ey = sx + math.sin(a) * L1, sy - math.cos(a) * L1
                b = a + side * math.radians(8 * pump)
                hx, hy2 = ex + math.sin(b) * L2, ey - math.cos(b) * L2
            elif pose == 2 or pose == 4:  # fist pump / phone up
                a = math.radians(12 + 8 * pump) * side
                ex, ey = sx + math.sin(a) * 58 * u, sy - math.cos(a) * 58 * u - 12 * u * lift
                hx, hy2 = ex - side * 6 * u, ey - (56 + 14 * pump) * u - 10 * u * lift
            else:  # both straight up, clapping above the head
                a = math.radians(14 - 10 * pump) * side
                ex, ey = sx + math.sin(a) * 60 * u, sy - math.cos(a) * 60 * u
                hx, hy2 = x + side * (10 + 24 * (1 - pump)) * u, ey - 56 * u
            if p["row"] == 2:  # round elbows and fists only where they are big enough to see
                d.line([(sx, sy), (ex, ey), (hx, hy2)], fill=fill, width=aw, joint="curve")
                r = aw * 0.62
                d.ellipse((hx - r, hy2 - r, hx + r, hy2 + r), fill=fill)
            else:
                d.line([(sx, sy), (ex, ey), (hx, hy2)], fill=fill, width=aw)
            if pose == 4 and not rim_pass:
                pw, ph = 6 * u, 11 * u  # phone screen
                rect(d, (hx - pw, hy2 - ph * 2.0, hx + pw, hy2 - ph * 0.3), (170, 190, 235))

    def _crowd(self, d: ImageDraw.ImageDraw, ctx: FrameContext, rim) -> None:
        self.kick_hist = self.kick_hist[1:] + [ctx.kick]
        row_top = {}
        for p in self.people:  # far rows are lit by the haze, the front row is pure black
            p["color"] = tint(rim, p["lit"] * (0.5 + 0.3 * ctx.energy))
            row_top[p["row"]] = (p["y"] - 6 * self.s * p["k"], p["color"])
        for p in self.people:
            if p["row"] in row_top:  # fill the gaps between the bodies of a row: a solid crowd
                y0, colr = row_top.pop(p["row"])
                rect(d, (0, y0, self.width, self.height), colr)
            lag = min(len(self.kick_hist) - 1, int(p["lag"] / max(1e-3, ctx.dt)))
            k = self.kick_hist[-1 - lag]
            jump = k * p["amp"] * (1 + 0.6 * ctx.drop)
            dy = -jump * 34 * self.s * p["k"] + math.sin(ctx.t * 2.1 + p["sway"]) * 4 * self.s * p["k"]
            if p["row"] == 2:  # backlight from the wall: a colored rim on top of the silhouette
                rk = 0.55 + 0.45 * ctx.energy + 0.3 * ctx.kick
                self._person(d, p, ctx, tint(rim, rk), 1.0, dy - 3.5 * self.s * p["k"], jump, rim_pass=True)
            self._person(d, p, ctx, p["color"], 1.0, dy, jump)

    # -- frame -----------------------------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s = self.width, self.height, self.s
        hit = self.kicks(ctx.kick)
        since = self.drop_clock(ctx)
        if hit and self.kicks.count % 8 == 0 or ctx.is_drop:
            self.pattern += 1

        cells = self._wall(ctx, since)
        cells_img = to_img(cells)
        mean = cells.reshape(-1, 3).mean(0)
        rim = tuple(int(v) for v in np.clip(mean * 2.2 + 30, 0, 255))

        # ---- soft light at 1/8: beams in the haze + wall spill + glow behind the crowd -------
        t = ctx.t
        haze = 0.3 + 0.95 * tile_crop(self.haze, t * 5, -t * 3, self.qh, self.qw)
        groups: dict[int, np.ndarray] = {}  # beam intensity summed per palette color
        p = self.pattern % 3
        power = 0.55 + 0.3 * ctx.energy + 0.4 * ctx.kick + 0.6 * ctx.drop
        bps = (ctx.tempo or 120) / 60
        for hd in self.heads:
            i = hd["i"]
            ph = t * bps * math.pi / 4
            if hd["up"]:
                target = (0.35 * math.sin(ph + i) * (1 if p != 1 else 0.3)) + (0.25 if i % 2 else -0.25) * (p == 2)
                width = 0.04
            elif p == 0:  # fan sweeping
                target = (i - 2.5) * 0.12 + 0.35 * math.sin(ph)
                width = 0.03
            elif p == 1:  # crossing
                target = -(i - 2.5) * 0.16 + 0.15 * math.sin(ph * 2 + i)
                width = 0.028
            else:  # everything aims at the logo, breathing
                target = math.atan2(self.cx - hd["x"], self.cy - hd["y"]) + 0.12 * math.sin(ph * 2 + i)
                width = 0.024
            hd["aim"] += (target - hd["aim"]) * min(1.0, 8 * ctx.dt)
            k = 1.0 / (width * (1 + 0.5 * ctx.drop))
            dd = (hd["ang"] - hd["aim"]) * k
            ci = (i + int(t * bps / 2)) % len(self.pal_arr)
            beam = np.exp(-dd * dd) * hd["fall"]
            beam *= power * (0.75 if hd["up"] else 1.0)
            groups[ci] = groups[ci] + beam if ci in groups else beam
        strobe = 0.15 if (since < 1.2 and int(t * 15) % 2) else 1.0
        light = np.zeros((self.qh, self.qw, 3), dtype=np.float32)
        for ci, g in groups.items():
            c = self.pal_arr[ci]
            if since < 1.5:
                c = c * 0.85 + 45
            light += (g * haze * strobe)[..., None] * c
        # the LED wall lights the room
        wq = self.wall_q
        spill = Image.new("RGB", (self.qw, self.qh))
        spill.paste(cells_img.resize((max(1, wq[2] - wq[0]), max(1, wq[3] - wq[1])), Image.BILINEAR), wq[:2])
        spill = spill.filter(ImageFilter.GaussianBlur(max(1.0, 9 * s)))
        light += np.asarray(spill, dtype=np.float32) * (0.55 + 0.3 * haze[..., None])
        light += self.crowd_glow[..., None] * mean * (1.2 + 0.8 * ctx.kick)
        light *= self.logo_shade[..., None]  # keep the logo readable, even in the strobes
        soft = to_img(light).resize((self.hw, self.hh), Image.BILINEAR)

        # ---- half res: room + LED wall --------------------------------------------------------
        half = self.back.copy()
        hd_ = ImageDraw.Draw(half)
        wb, pt = self.wall_box, self.pitch
        g = max(1, pt * 0.16)
        rgb = np.asarray(cells_img)
        lit = rgb.max(axis=2) > 6
        for r, c in zip(*np.nonzero(lit)):  # one LED tile per cell, a dark gap around it
            x0, y0 = wb[0] + c * pt + g, wb[1] + r * pt + g
            hd_.rectangle((x0, y0, x0 + pt - 2 * g, y0 + pt - 2 * g), fill=tuple(rgb[r, c].tolist()))
        half = ImageChops.add(half, soft)
        frame = half.resize((W, H), Image.NEAREST)
        d = ImageDraw.Draw(frame)

        # fixtures on the truss
        for hd in self.heads:
            x, y = hd["x"], hd["y"]
            if hd["up"]:
                continue
            bw = 20 * s
            d.rounded_rectangle((x - bw, y - 30 * s, x + bw, y - 4 * s), radius=6 * s, fill=(28, 28, 34))
            r = 11 * s
            c = lighten(tuple(int(v) for v in self.pal_arr[hd["i"] % len(self.pal_arr)]), 0.6)
            d.ellipse((x - r, y - r, x + r, y + r), fill=c)

        # strobe: full white flashes right after the drop (the crowd stays black on top)
        strobe = 0.0
        if since < 1.0 and int(t * 15) % 2 == 0:
            strobe = 0.42 * (1.0 - since)
        strobe = max(strobe, 0.35 * ctx.kick ** 3 * min(1.0, ctx.drop * 3))
        if strobe > 0.02:
            frame = fx.flash(frame, (255, 255, 255), strobe)
            d = ImageDraw.Draw(frame)

        self._crowd(d, ctx, rim)
        return frame
