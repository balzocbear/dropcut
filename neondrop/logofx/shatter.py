"""Shatter: on the drop the logo explodes into spinning shards, then snaps back together."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from neondrop.logofx import LOGO_FX
from neondrop.logofx.base import LogoEffect, LogoState
from neondrop.palette import mix
from neondrop.styles.base import FrameContext

DURATION = 1.05  # seconds from explosion to reassembled
JOLT = 0.28  # seconds of a small crack on a big kick


@dataclass
class Shard:
    img: Image.Image  # RGBA piece, cut from the logo
    ox: float  # piece center relative to the logo center, at cut size
    oy: float
    vx: float  # flight direction * distance factor (in units of the logo size)
    vy: float
    spin: float  # degrees at full flight
    depth: float  # grows a bit while flying (toward the camera)
    hot: Image.Image | None = None  # palette-tinted version, shown while flying


def _rot_scale(img: Image.Image, angle: float, scale: float) -> Image.Image:
    """Rotate (degrees, counter-clockwise) and scale in a single affine resampling."""
    if abs(angle) < 0.5 and abs(scale - 1) < 0.02:
        return img
    w, h = img.size
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    W = max(1, int(math.ceil((abs(w * c) + abs(h * s)) * scale)))
    H = max(1, int(math.ceil((abs(w * s) + abs(h * c)) * scale)))
    # output -> input mapping: inverse rotation, then inverse scale, around the centers
    ic, inv = (w / 2, h / 2), 1 / max(1e-6, scale)
    ac, bc = c * inv, -s * inv
    cc, dc = s * inv, c * inv
    ox, oy = W / 2, H / 2
    coeffs = (ac, bc, ic[0] - ac * ox - bc * oy, cc, dc, ic[1] - cc * ox - dc * oy)
    return img.transform((W, H), Image.AFFINE, coeffs, Image.BILINEAR)


def _smooth(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


@LOGO_FX.register
class Shatter(LogoEffect):
    name = "shatter"
    title = "Shatter"
    description = "The logo explodes into spinning shards on the drop and reassembles; cracks on big kicks."

    def setup(self) -> None:
        self.shards: list[Shard] = []
        self.t0 = -100.0
        self.kind = ""  # "drop" or "jolt"
        self.cut_w = 1
        self.kicks = 0
        self.sparks: np.ndarray | None = None
        self.has_drops = bool(getattr(self.features, "drop_times", None))

    # -- cutting -----------------------------------------------------------------

    def _cut(self, img: Image.Image, cols: int, rows: int) -> list[Shard]:
        w, h = img.size
        bbox = img.getchannel("A").getbbox()
        if not bbox:
            return []
        x0, y0, x1, y1 = bbox
        bw, bh = x1 - x0, y1 - y0
        # jittered grid -> two triangles per cell (irregular, glass-like)
        gx = np.linspace(x0, x1, cols + 1)
        gy = np.linspace(y0, y1, rows + 1)
        pts = np.zeros((rows + 1, cols + 1, 2))
        for j in range(rows + 1):
            for i in range(cols + 1):
                jx = 0 if i in (0, cols) else self.rng.uniform(-0.38, 0.38) * bw / cols
                jy = 0 if j in (0, rows) else self.rng.uniform(-0.38, 0.38) * bh / rows
                pts[j, i] = (gx[i] + jx, gy[j] + jy)
        shards = []
        cxi, cyi = w / 2, h / 2
        rad = max(bw, bh) / 2
        for j in range(rows):
            for i in range(cols):
                a, b, c, d = pts[j, i], pts[j, i + 1], pts[j + 1, i + 1], pts[j + 1, i]
                tris = ((a, b, c), (a, c, d)) if self.rng.random() < 0.5 else ((a, b, d), (b, c, d))
                for tri in tris:
                    xs = [p[0] for p in tri]
                    ys = [p[1] for p in tri]
                    bx0, by0 = int(math.floor(min(xs))), int(math.floor(min(ys)))
                    bx1, by1 = int(math.ceil(max(xs))) + 1, int(math.ceil(max(ys))) + 1
                    piece = img.crop((bx0, by0, bx1, by1))
                    mask = Image.new("L", piece.size, 0)
                    ImageDraw.Draw(mask).polygon([(x - bx0, y - by0) for x, y in tri], fill=255)
                    alpha = ImageChops.multiply(piece.getchannel("A"), mask)
                    if not alpha.getbbox():
                        continue
                    piece.putalpha(alpha)
                    col = mix(self.color(int(self.rng.integers(len(self.palette)))), (255, 255, 255), 0.25)
                    lut = [int(v * c / 255) for c in col for v in range(256)] + list(range(256))
                    hot = piece.point(lut)
                    pcx, pcy = sum(xs) / 3, sum(ys) / 3
                    ox, oy = pcx - cxi, pcy - cyi
                    r = math.hypot(ox, oy) / max(1.0, rad)
                    ang = math.atan2(oy, ox) + self.rng.normal(0, 0.35)
                    dist = (0.35 + 0.9 * r) * self.rng.uniform(0.7, 1.3)
                    shards.append(Shard(
                        img=piece,
                        ox=(bx0 + bx1) / 2 - cxi, oy=(by0 + by1) / 2 - cyi,
                        vx=math.cos(ang) * dist, vy=math.sin(ang) * dist,
                        spin=float(self.rng.normal(0, 260)), depth=float(self.rng.uniform(0.0, 0.5)), hot=hot,
                    ))
        return shards

    # -- hooks ---------------------------------------------------------------------

    def _trigger(self, ctx: FrameContext) -> str:
        since = ctx.t - self.t0
        if ctx.onset:
            self.kicks += 1
        if ctx.is_drop:
            return "drop"
        if not self.has_drops and ctx.onset and since > 6.0 and self.kicks >= 4:
            return "drop"  # no drop in this clip: explode on a kick every few seconds anyway
        active = since < (DURATION if self.kind == "drop" else JOLT)
        if ctx.onset and ctx.kick > 0.85 and not active and since > 1.4 and ctx.energy > 0.35:
            return "jolt"
        return ""

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return img
        kind = self._trigger(ctx)
        if kind:
            self.kind, self.t0 = kind, ctx.t
            n = 5 if kind == "drop" else 3
            self.shards = self._cut(img, n, n)
            self.cut_w = max(1, img.width)
            if kind == "drop":
                m = 70
                ang = self.rng.uniform(0, 2 * math.pi, m)
                spd = self.rng.uniform(0.3, 1.0, m) ** 0.7
                self.sparks = np.stack([np.cos(ang) * spd, np.sin(ang) * spd,
                                        self.rng.integers(0, len(self.palette), m)], axis=1)
        since = ctx.t - self.t0
        dur = DURATION if self.kind == "drop" else JOLT
        if not self.shards or since >= dur:
            return img
        # the shards are drawn in front(): hide the intact logo meanwhile
        return Image.new("RGBA", img.size, (0, 0, 0, 0))

    def front(self, ctx: FrameContext, frame: Image.Image, state: LogoState) -> Image.Image:
        if self.intensity <= 0 or not self.shards:
            return frame
        u = ctx.t - self.t0
        dur = DURATION if self.kind == "drop" else JOLT
        if u >= dur:
            return frame
        k = state.image.width / self.cut_w
        size = self.cut_w * k
        if self.kind == "drop":
            if u < 0.26:
                g = 1 - (1 - u / 0.26) ** 3  # bang
            elif u < 0.42:
                g = 1 + 0.1 * (u - 0.26) / 0.16  # drift
            else:
                g = 1.1 * (1 - _smooth((u - 0.42) / (dur - 0.42))) ** 1.4  # pulled back together
            reach = 0.42 * size * min(2.2, self.intensity)
            spin_k = min(2.0, self.intensity)
        else:
            x = u / dur
            g = math.sin(math.pi * x) * (1 - x) * 1.6
            reach = 0.03 * size * min(2.0, self.intensity)
            spin_k = 0.0  # a crack only shifts the pieces
        if self.kind == "drop" and self.sparks is not None and u < 0.7:
            frame = self._draw_sparks(frame, state, u, size)
        for sh in self.shards:
            px = state.cx + sh.ox * k + sh.vx * reach * g
            py = state.cy + sh.oy * k + sh.vy * reach * g
            piece = sh.img
            if self.kind == "drop" and sh.hot is not None:
                # flying shards glow in palette colors, cooling back as they land
                piece = sh.hot if g > 0.6 else Image.blend(sh.img, sh.hot, g / 0.6) if g > 0.02 else sh.img
            sc = k * (1 + sh.depth * g * 0.5) if self.kind == "drop" else k
            piece = _rot_scale(piece, sh.spin * g * spin_k, sc)
            frame.paste(piece, (int(px - piece.width / 2), int(py - piece.height / 2)), piece)
        return frame

    def _draw_sparks(self, frame: Image.Image, state: LogoState, u: float, size: float) -> Image.Image:
        # hot debris streaks flying out of the blast (drawn straight on the frame: cheap)
        reach = size * 1.1 * min(2.0, self.intensity)
        fade = max(0.0, 1 - u / 0.7) ** 1.5
        d = ImageDraw.Draw(frame)
        e0 = 1 - (1 - min(1.0, u / 0.6)) ** 2
        e1 = 1 - (1 - min(1.0, max(0.0, u - 0.06) / 0.6)) ** 2
        width = max(1, int(4 * self.s))
        cx, cy = state.cx, state.cy
        for vx, vy, ci in self.sparks:
            col = mix(self.color(int(ci)), (255, 255, 255), 0.55)
            r0, r1 = (0.25 + e1 * 0.9) * reach, (0.25 + e0 * 0.9) * reach
            # fade toward the frame color: blend the streak color with what is under its head
            hx, hy = int(cx + vx * r1), int(cy + vy * r1)
            if 0 <= hx < frame.width and 0 <= hy < frame.height:
                under = frame.getpixel((hx, hy))
                col = mix(under, col, fade)
            d.line((cx + vx * r0, cy + vy * r0, cx + vx * r1, cy + vy * r1), fill=col, width=width)
        return frame
