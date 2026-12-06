"""Manga: a shonen manga panel. Ink focus lines, screentone, splatter and impact frames."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from neondrop import fx
from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds._stage import rect, DropClock, KickTrigger, smoothstep, vivid
from neondrop.backgrounds.base import Background
from neondrop.styles.base import FrameContext

PAPER = (246, 242, 231)
INK = (14, 13, 16)


def _halftone(shape, pitch: float, angle: float, ox: float = 0.0) -> np.ndarray:
    """Distance (in pixels) from every pixel to the nearest dot center of a rotated grid."""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ca, sa = math.cos(angle), math.sin(angle)
    u = (xx * ca + yy * sa + ox) / pitch
    v = (-xx * sa + yy * ca) / pitch
    du = (u - np.round(u)) * pitch
    dv = (v - np.round(v)) * pitch
    return np.hypot(du, dv)


def _dots(dist: np.ndarray, tone: np.ndarray, pitch: float) -> np.ndarray:
    """Anti-aliased dot coverage 0..1 for a tone 0..1 (area of the dot ~ tone)."""
    r = pitch * 0.56 * np.sqrt(np.clip(tone, 0, 1.15))
    return np.clip(r - dist + 0.5, 0.0, 1.0) * (tone > 0.02)


@BACKGROUNDS.register
class Manga(Background):
    name = "manga"
    title = "Manga"
    description = ("Shonen manga panel: ink focus lines rush to the logo, screentone, splatter on "
                   "every kick and an inverted impact frame on the drop.")
    default_logo_fx = ("shake",)
    default_fx = ("impact-frame", "camera-shake")
    vignette = 0.12

    def setup(self) -> None:
        W, H, s = self.width, self.height, self.s
        rng = self.rng
        c0 = self.palette[0]
        self.accent = c0 if (max(c0) - min(c0)) > 0.35 * max(1, max(c0)) else vivid(self.palette)
        self.m = m = int(26 * s) + 2  # margin for the shake
        bh, bw = H + 2 * m, W + 2 * m

        # paper: warm off-white, soft fibers + fine static grain
        small = (max(8, bw // 4), max(8, bh // 4))
        fib = fx.value_noise(small, octaves=4, seed=self.seed + 11)
        fib = np.asarray(Image.fromarray((fib * 255).astype(np.uint8), "L").resize((bw, bh), Image.BILINEAR),
                         dtype=np.float32) / 255.0
        grain = rng.standard_normal((bh, bw)).astype(np.float32)
        lum = np.clip((fib - 0.5) * 14 + grain * 3.5 + 128, 0, 255).astype(np.uint8)
        del fib, grain
        lum_img = Image.fromarray(lum, "L")
        # paper color = PAPER + (lum - 128), done with one lookup table per channel
        paper = Image.merge("RGB", [lum_img.point([max(0, min(255, c + v - 128)) for v in range(256)])
                                    for c in PAPER])

        # screentone: gray dots in the corners, accent dots rising from the bottom
        yy, xx = np.mgrid[0:bh, 0:bw].astype(np.float32)
        rx = (xx - bw / 2) / (bw / 2)
        ry = (yy - bh / 2) / (bh / 2)
        rn = np.sqrt(rx * rx * 1.15 + ry * ry * 0.9)
        p1, p2 = max(3.0, 10 * s), max(4.0, 15 * s)
        d1 = _halftone((bh, bw), p1, math.radians(45))
        d2 = _halftone((bh, bw), p2, math.radians(15), ox=p2 * 0.3)
        diag = np.clip((xx / bw - yy / bh * 0.55 + 0.1), 0, 1)  # a diagonal sky band, top right
        tone_g = smoothstep(0.68, 1.45, rn) * 0.8 + smoothstep(0.62, 1.0, diag) * 0.35 * (yy < bh * 0.45)
        tone_a = smoothstep(0.7, 1.04, yy / bh) * (0.55 + 0.45 * smoothstep(0.0, 1.0, np.abs(rx)))
        edge = smoothstep(0.35, 1.2, rn)
        del yy, xx, rx, ry, diag
        ink = Image.new("RGB", (bw, bh), INK)
        acc = Image.new("RGB", (bw, bh), self.accent)
        self.bases = []
        for boost in (0.0, 0.3):
            a = _dots(d2, tone_a * (0.9 + boost * 1.3) + boost * 0.2 * edge, p2)
            g = _dots(d1, tone_g + boost * 0.6 * edge, p1)
            out = Image.composite(acc, paper, Image.fromarray((a * 255).astype(np.uint8), "L"))
            out = Image.composite(ink, out, Image.fromarray((g * 255).astype(np.uint8), "L"))
            self.bases.append(out)
        del rn, d1, d2, tone_a, tone_g, edge, paper, ink, acc

        self.splat_shapes = [self._make_splat(int(rng.integers(0, 1 << 30))) for _ in range(8)]
        self.stroke_sprites = [self._make_stroke(int(rng.integers(0, 1 << 30)), ang)
                               for ang in (-24, 17, -8, 32)]
        self.kicks = KickTrigger()
        self.drop_clock = DropClock()
        self.splats: list[dict] = []
        self.strokes: list[dict] = []
        self.regen = 0
        self._new_lines()
        self._new_burst()

    # -- pre-rendered ink ------------------------------------------------------

    @staticmethod
    def _make_splat(seed: int):
        """An ink splat as vector shapes in units of its core radius: (polygons, circles)."""
        rng = np.random.default_rng(seed)
        polys, dots = [], []
        n = 40
        ph = rng.random(4) * 6.28
        pts = []
        for i in range(n):
            a = i / n * 2 * math.pi
            r = 0.8 + 0.12 * math.sin(3 * a + ph[0]) + 0.1 * math.sin(5 * a + ph[1]) + 0.12 * rng.random()
            pts.append((math.cos(a) * r, math.sin(a) * r))
        polys.append(pts)
        for _ in range(int(rng.integers(9, 16))):  # spikes with a droplet at the end
            a = rng.random() * 2 * math.pi
            ln = 1.3 + 1.4 * rng.random()
            wd = 0.06 + 0.12 * rng.random()
            px, py = math.cos(a), math.sin(a)
            polys.append([(-py * wd, px * wd), (px * ln, py * ln), (py * wd, -px * wd)])
            dr = wd * (0.9 + rng.random())
            dots.append((px * (ln + dr * 1.6), py * (ln + dr * 1.6), dr))
        for _ in range(int(rng.integers(12, 24))):  # satellite drops
            a = rng.random() * 2 * math.pi
            rr = 1.2 + 1.6 * rng.random()
            dots.append((math.cos(a) * rr, math.sin(a) * rr, 0.03 + 0.09 * rng.random() ** 2))
        return polys, dots

    def _make_stroke(self, seed: int, angle_deg: float) -> Image.Image:
        """A dry-brush swoosh: many bristles along a curved path, breaking up towards the tail."""
        rng = np.random.default_rng(seed)
        L = max(32, int(self.width * 1.25))
        T = max(8, int(self.width * 0.17))
        im = Image.new("L", (L, T * 3), 0)
        d = ImageDraw.Draw(im)
        nb = 26
        steps = 70
        bend = T * (0.4 + 0.5 * rng.random())
        for j in range(nb):
            o = (j / (nb - 1)) * 2 - 1
            wid = max(1, int(T / nb * (1.4 + rng.random())))
            gap_seed = rng.random(steps)
            for k in range(steps - 1):
                u0, u1 = k / steps, (k + 1) / steps
                # bristles break up towards the end, outer ones earlier
                e = min(1.0, max(0.0, (u0 - 0.45) / 0.55))
                if gap_seed[k] < e * e * (3 - 2 * e) * (0.6 + 0.6 * abs(o)):
                    continue
                th0 = math.sin(math.pi * min(1, u0 * 1.6) ** 0.7) * (1 - 0.55 * u0)
                th1 = math.sin(math.pi * min(1, u1 * 1.6) ** 0.7) * (1 - 0.55 * u1)
                y0 = T * 1.5 + math.sin(u0 * math.pi) * bend - bend / 2 + o * T / 2 * th0
                y1 = T * 1.5 + math.sin(u1 * math.pi) * bend - bend / 2 + o * T / 2 * th1
                d.line([(u0 * L, y0), (u1 * L, y1)], fill=255, width=wid)
        im = im.filter(ImageFilter.GaussianBlur(max(0.4, 0.7 * self.s)))
        im = im.rotate(angle_deg, resample=Image.BILINEAR, expand=True)
        return im.crop(im.getbbox() or (0, 0, im.width, im.height))

    # -- per-kick randomization -------------------------------------------------

    def _new_lines(self) -> None:
        rng = np.random.default_rng(self.seed * 7919 + self.regen)
        n = 190
        self.l_theta = np.sort(rng.random(n) * 2 * math.pi)
        self.l_inner = 1.18 + 1.5 * rng.random(n) ** 1.6
        self.l_width = 1.5 + 30 * rng.random(n) ** 3.2
        self.l_rank = rng.permutation(n) / n  # lines with low rank are drawn first when calm
        self.l_accent = rng.random(n)

    def _new_burst(self) -> None:
        rng = np.random.default_rng(self.seed * 31 + self.regen)
        n = 22
        self.b_jit = 0.85 + 0.35 * rng.random(n)
        self.b_rot = rng.random() * 2 * math.pi

    def _spawn_splat(self, t: float, big: bool = False) -> None:
        rng = self.rng
        R = self.logo_radius
        for _ in range(20):
            x, y = rng.random() * self.width, rng.random() * self.height
            if math.hypot(x - self.cx, y - self.cy) > R * 1.7:
                break
        self.splats.append(dict(
            i=int(rng.integers(len(self.splat_shapes))), x=x, y=y, t0=t,
            k=(0.55 + 0.6 * rng.random()) * (1.35 if big else 1.0) * 70 * self.s,
            accent=rng.random() < 0.3, rot=rng.random() * 2 * math.pi,
        ))

    # -- frame -----------------------------------------------------------------

    def render(self, ctx: FrameContext) -> Image.Image:
        W, H, s, R = self.width, self.height, self.s, self.logo_radius
        cx, cy = self.cx, self.cy
        rng = self.rng
        hit = self.kicks(ctx.kick)
        since = self.drop_clock(ctx)
        impact = since < 0.1 or 0.15 <= since < 0.21
        dropping = since < 1.2

        if hit or ctx.is_drop:
            self.regen += 1
            self._new_lines()
            self._new_burst()
            for _ in range(1 + int(rng.random() < 0.5) + (5 if ctx.is_drop else 0)):
                self._spawn_splat(ctx.t, big=ctx.is_drop)
            if ctx.is_drop or self.kicks.count % 4 == 1:
                self.strokes.append(dict(i=int(rng.integers(len(self.stroke_sprites))), t0=ctx.t,
                                         accent=ctx.is_drop or rng.random() < 0.5,
                                         dx=(rng.random() - 0.5) * W * 0.3, dy=(rng.random() - 0.5) * H * 0.35))

        level = 1 if (ctx.kick > 0.45 or ctx.drop > 0.45) else 0
        amp = (9 * ctx.kick + 20 * ctx.drop) * s
        sx = int(rng.normal() * amp) if amp > 0.5 else 0
        sy = int(rng.normal() * amp) if amp > 0.5 else 0
        m = self.m
        sx, sy = max(-m, min(m, sx)), max(-m, min(m, sy))
        frame = self.bases[level].crop((m + sx, m + sy, m + sx + W, m + sy + H))
        d = ImageDraw.Draw(frame)
        ccx, ccy = cx + sx * 0.5, cy + sy * 0.5

        # brush strokes (behind everything)
        for st in self.strokes:
            age = ctx.t - st["t0"]
            spr = self.stroke_sprites[st["i"]]
            reveal = min(1.0, age / 0.09)
            if age > 0.5:
                continue
            w = max(1, int(spr.width * reveal))
            mask = spr if w >= spr.width else spr.crop((0, 0, w, spr.height))
            color = self.accent if st["accent"] else INK
            frame.paste(color, (int(ccx - spr.width / 2 + st["dx"]), int(ccy - spr.height / 2 + st["dy"])), mask)
        self.strokes = [st for st in self.strokes if ctx.t - st["t0"] < 0.5][-2:]

        # focus lines: thin ink wedges rushing to the center, "boiling" every frame
        boil = np.random.default_rng(ctx.index * 977 + self.seed)
        n = len(self.l_theta)
        busy = min(1.0, 0.5 + 0.45 * ctx.energy + 0.35 * ctx.kick + 0.6 * ctx.drop)
        pull = 1.0 - 0.22 * ctx.kick - 0.18 * ctx.drop
        thick = (1.0 + 0.6 * ctx.kick + 1.2 * (ctx.drop if dropping else 0)) * s
        far = math.hypot(W, H) * 0.62
        jit_r = 1 + 0.07 * (boil.random(n) - 0.5)
        jit_w = 0.75 + 0.5 * boil.random(n)
        spin = 0.02 * math.sin(ctx.t * 0.7)
        acc_share = 0.07 + 0.22 * ctx.drop
        for i in range(n):
            if self.l_rank[i] > busy:
                continue
            th = self.l_theta[i] + spin
            r0 = R * self.l_inner[i] * pull * jit_r[i]
            half = self.l_width[i] * thick * jit_w[i] / (2 * far)
            ca, sa = math.cos(th), math.sin(th)
            pts = [(ccx + ca * r0, ccy + sa * r0),
                   (ccx + math.cos(th - half) * far, ccy + math.sin(th - half) * far),
                   (ccx + math.cos(th + half) * far, ccy + math.sin(th + half) * far)]
            d.polygon(pts, fill=self.accent if self.l_accent[i] < acc_share else INK)

        # ink splatter: vector shapes, they land fast and vanish on a hard cut (manga timing)
        for sp in self.splats:
            age = ctx.t - sp["t0"]
            k = sp["k"] * (0.65 + 0.35 * min(1.0, age / 0.07))
            ca, sa = math.cos(sp["rot"]) * k, math.sin(sp["rot"]) * k
            x0, y0 = sp["x"] + sx, sp["y"] + sy
            color = self.accent if sp["accent"] else INK
            polys, dots = self.splat_shapes[sp["i"]]
            for poly in polys:
                d.polygon([(x0 + x * ca - y * sa, y0 + x * sa + y * ca) for x, y in poly], fill=color)
            for x, y, r in dots:
                px, py, rr = x0 + x * ca - y * sa, y0 + x * sa + y * ca, r * k
                d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=color)
        self.splats = [sp for sp in self.splats if ctx.t - sp["t0"] < 0.6][-8:]

        if impact:  # impact frame: the whole page flips to negative
            frame = ImageOps.invert(frame.convert("L")).convert("RGB")
            d = ImageDraw.Draw(frame)

        # the burst behind the logo: accent print slightly off register + solid ink
        n = len(self.b_jit)
        grow = 1.0 + 0.10 * ctx.kick + 0.12 * ctx.drop
        rot = self.b_rot + ctx.t * 0.15
        def burst(scale: float, ox: float, oy: float):
            pts = []
            for i in range(2 * n):
                a = rot + i * math.pi / n
                r = R * scale * grow * (1.36 * self.b_jit[i // 2] if i % 2 == 0 else 1.06)
                pts.append((ccx + ox + math.cos(a) * r, ccy + oy + math.sin(a) * r))
            return pts
        off = (5 + 6 * ctx.kick) * s
        d.polygon(burst(1.1, off, off), fill=self.accent)
        d.polygon(burst(1.0, 0, 0), fill=INK)
        rr = R * 1.0 * grow
        lw = max(1, int(3 * s))
        d.ellipse((ccx - rr, ccy - rr, ccx + rr, ccy + rr), outline=(70, 68, 74), width=lw)

        # the panel: white gutter and a bold ink border (inverted on impact frames)
        g = int(20 * s)
        bw = max(1, int(7 * s))
        gutter = INK if impact else PAPER
        rect(d, (0, 0, W, g), gutter)
        rect(d, (0, H - g, W, H), gutter)
        rect(d, (0, 0, g, H), gutter)
        rect(d, (W - g, 0, W, H), gutter)
        d.rectangle((g, g, W - g, H - g), outline=PAPER if impact else INK, width=bw)
        return frame
