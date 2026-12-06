"""Neon outline: a glowing neon tube traced around the logo's edge, pumping with the bass."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

from neondrop.logofx import LOGO_FX
from neondrop.logofx._util import add_rgb_at, hit as hit_level
from neondrop.logofx.base import LogoEffect, LogoState
from neondrop.styles.base import FrameContext


def _bump_lut(center: float, half: float) -> list[int]:
    """Lookup table: 255 where the blurred alpha is near `center` (a soft band = the tube)."""
    out = []
    for v in range(256):
        x = abs(v / 255 - center) / half
        # never light up where there is no logo at all (blurred alpha == 0): no boxy canvas edge
        out.append(int(255 * max(0.0, 1 - x * x) ** 1.5 * min(1.0, v / 10)))
    return out


@LOGO_FX.register
class NeonOutline(LogoEffect):
    name = "neon-outline"
    title = "Neon outline"
    description = "A glowing neon tube around the logo's edge in palette colors, pumping with the bass."

    DOWN = 3  # work at 1/3 resolution: the glow is soft anyway

    def setup(self) -> None:
        self.amp = 0.0
        self.ripple_t = -10.0
        # angle around the center (0..255), computed once and resized every frame
        n = 256
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) - (n - 1) / 2
        ang = (np.arctan2(yy, xx) / (2 * np.pi) + 0.5) * 256
        self.angle_map = Image.fromarray(np.clip(ang, 0, 255).astype(np.uint8), "L")
        pal = self.palette
        k = len(pal)
        self.ramp = []  # 256-entry cyclic palette gradient
        for v in range(256):
            pos = v / 256 * k
            i0 = int(pos) % k
            f = pos - int(pos)
            f = f * f * (3 - 2 * f)
            self.ramp.append(tuple(pal[i0][c] * (1 - f) + pal[(i0 + 1) % k][c] * f for c in range(3)))
        self.ramp_arr = np.array(self.ramp, dtype=np.float32)

    def _colors(self, w: int, h: int, t: float) -> np.ndarray:
        """Palette colors flowing around the logo (cyclic gradient by angle)."""
        ang = np.asarray(self.angle_map.resize((w, h), Image.NEAREST))
        shift = int(t * 0.12 * 256)
        return self.ramp_arr[(ang.astype(np.int32) + shift) & 255]

    def behind(self, ctx: FrameContext, frame: Image.Image, state: LogoState) -> Image.Image:
        if self.intensity <= 0:
            return frame
        hit = 0.45 * ctx.bass + 0.25 * ctx.drop + hit_level(ctx, 1.3, 0.9)
        self.amp = max(hit, self.amp * (0.82 ** (ctx.dt * 30)))
        if ctx.onset or ctx.is_drop:
            self.ripple_t = ctx.t
        p = min(1.6, self.amp) * min(2.0, self.intensity)
        img = state.image
        D = self.DOWN
        alpha = img.getchannel("A")
        if min(img.size) >= 2 * D:
            alpha = alpha.reduce(D)
        s = self.s / D
        pad = int((50 + 40 * p) * s) + 2
        aw, ah = alpha.size
        W, H = aw + 2 * pad, ah + 2 * pad
        a = Image.new("L", (W, H), 0)
        a.paste(alpha, (pad, pad))
        # blurred alpha: ~0.5 on the edge, falling off outside it; the tube is one level of it
        sigma = (4.0 + 3.0 * p) * s
        blur = a.filter(ImageFilter.GaussianBlur(max(0.6, sigma)))
        thick = 0.07 + 0.05 * min(1.5, p)
        tube = np.asarray(blur.point(_bump_lut(0.2, thick)), dtype=np.float32) / 255
        # kick ripple: a second, thinner line racing outward and fading
        rip = ctx.t - self.ripple_t
        ripple = None
        if rip < 0.45:
            x = rip / 0.45
            wide = a.filter(ImageFilter.GaussianBlur(max(1.0, (10 + 26 * p) * s)))
            level = 0.32 * (1 - x) ** 1.4 + 0.05
            ripple = np.asarray(wide.point(_bump_lut(level, 0.035 + 0.02 * x)), dtype=np.float32) / 255
            ripple *= (1 - x) ** 1.2 * min(1.0, 0.4 + p)
        glow_src = Image.fromarray((np.clip(tube, 0, 1) * 255).astype(np.uint8), "L")
        glow = np.asarray(glow_src.filter(ImageFilter.GaussianBlur(max(1.0, (9 + 8 * p) * s))), dtype=np.float32) / 255
        cols = self._colors(W, H, ctx.t)
        bright = 0.55 + 0.6 * min(1.5, p)
        core = tube * bright
        rgb = cols * (glow * (1.6 * bright))[..., None]
        rgb += (cols * 0.45 + 255 * 0.55) * core[..., None]  # white-hot tube center
        if ripple is not None:
            rgb += (cols * 0.6 + 255 * 0.4) * ripple[..., None]
        layer = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
        layer = layer.resize((W * D, H * D), Image.BILINEAR)
        return add_rgb_at(frame, layer, int(state.cx - layer.width / 2), int(state.cy - layer.height / 2))
