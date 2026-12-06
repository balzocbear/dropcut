"""Shine: a bright diagonal light sweep glides across the logo on kicks."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from neondrop.logofx import LOGO_FX
from neondrop.logofx._util import add_rgb_at, colorize
from neondrop.logofx.base import LogoEffect, LogoState
from neondrop.palette import mix
from neondrop.styles.base import FrameContext

SWEEP = 0.40  # seconds for one pass


@LOGO_FX.register
class Shine(LogoEffect):
    name = "shine"
    title = "Shine"
    description = "A glossy diagonal light sweep across the logo, fired on kicks and the drop."

    def setup(self) -> None:
        self.start = -10.0
        self.power = 0.0
        self.count = 0
        self.glow: Image.Image | None = None
        self.glow_ref = 1

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        self.glow = None
        if self.intensity <= 0:
            return img
        since = ctx.t - self.start
        # fire on a kick (not while a sweep is still running), always on the drop
        if ctx.is_drop or (ctx.onset and since > SWEEP * 0.9 and ctx.kick > 0.3):
            self.start, since = ctx.t, 0.0
            self.power = min(1.4, 0.75 + 0.5 * ctx.kick + 0.6 * ctx.drop)
            self.count += 1
        u = since / SWEEP
        if u >= 1.0:
            return img
        w, h = img.size
        e = 0.7 * u + 0.3 * u * u * (3 - 2 * u)
        env = min(1.0, u * 6) * min(1.0, (1 - u) * 4)  # fade in / out at the ends of the pass
        power = env * self.power * min(1.5, self.intensity)
        # the band masks are smooth: compute them at 1/4 size, then let Pillow upscale them
        D = 4 if min(w, h) >= 16 else 1
        sw, sh = max(1, w // D), max(1, h // D)
        diag = sw + sh
        pos = (-0.12 + 1.24 * e) * diag
        width = 0.11 * diag
        d = np.arange(diag, dtype=np.float32)
        band = np.exp(-((d - pos) / width) ** 2) + 0.55 * np.exp(-((d - pos + 1.9 * width) / (0.28 * width)) ** 2)
        halo = np.exp(-((d - pos) / (3.2 * width)) ** 2)
        xs, ys = np.arange(sw), np.arange(sh)
        # alternate the sweep direction between hits
        idx = (xs[None, :] + ys[:, None]) if self.count % 2 else ((sw - 1 - xs)[None, :] + ys[:, None])
        m_small = np.clip(band[idx] * power, 0, 1)
        h_small = halo[idx] * (0.75 * env * min(1.0, self.power) * min(1.0, self.intensity))
        m_img = Image.fromarray((m_small * 255).astype(np.uint8), "L").resize((w, h), Image.BILINEAR)
        h_img = Image.fromarray((h_small * 255).astype(np.uint8), "L").resize((w, h), Image.BILINEAR)
        r, g, b, alpha = img.split()
        rgb = Image.merge("RGB", (r, g, b))
        # a colored halo rides around the white core: on a white logo the core reads against it
        tint = mix(self.color(1), (255, 255, 255), 0.25)
        tinted = ImageChops.multiply(rgb, Image.new("RGB", (w, h), tint))
        rgb = Image.composite(tinted, rgb, h_img)
        rgb = Image.composite(Image.new("RGB", (w, h), (255, 255, 255)), rgb, m_img)
        out = Image.merge("RGBA", (*rgb.split(), alpha))
        # spill light: a soft glow of the lit part of the logo, added in front
        a_small = np.asarray(alpha.resize((sw, sh), Image.BOX) if D > 1 else alpha, dtype=np.float32)
        lit = Image.fromarray(np.clip(m_small * a_small * 0.8, 0, 255)
                              .astype(np.uint8), "L")
        rad = max(1.0, 0.025 * max(w, h) / D)
        p = int(3 * rad) + 1  # room for the glow to spill past the logo's canvas
        padded = Image.new("L", (lit.width + 2 * p, lit.height + 2 * p), 0)
        padded.paste(lit, (p, p))
        padded = padded.filter(ImageFilter.GaussianBlur(rad))
        f = w / max(1, lit.width)
        gw, gh = int(round(padded.width * f)), int(round(padded.height * f))
        self.glow = colorize(padded.resize((gw, gh), Image.BILINEAR), mix(self.color(1), (255, 255, 255), 0.45), 1.7)
        self.glow_ref = w
        return out

    def front(self, ctx: FrameContext, frame: Image.Image, state: LogoState) -> Image.Image:
        if self.glow is None:
            return frame
        g = self.glow
        if state.image.width != self.glow_ref:  # another effect resized the logo after us: follow it
            k = state.image.width / max(1, self.glow_ref)
            g = g.resize((max(1, int(g.width * k)), max(1, int(g.height * k))), Image.BILINEAR)
        return add_rgb_at(frame, g, int(state.cx - g.width / 2), int(state.cy - g.height / 2))
