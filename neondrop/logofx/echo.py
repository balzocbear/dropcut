"""Echo: glowing ghost trails of the logo, tinted with the palette, left behind on every hit."""

from __future__ import annotations

from collections import deque

from PIL import Image, ImageChops

from neondrop.logofx import LOGO_FX
from neondrop.logofx._util import add_rgb_at, colorize, hit as hit_level
from neondrop.logofx.base import LogoEffect, LogoState
from neondrop.styles.base import FrameContext

HISTORY = 10  # frames kept
GHOSTS = 5  # ghosts drawn (every other frame of the history)


@LOGO_FX.register
class Echo(LogoEffect):
    name = "echo"
    title = "Echo"
    description = "Neon ghost trails: fading, palette-tinted copies of the logo's past positions."

    def setup(self) -> None:
        self.hist: deque[tuple[Image.Image, float, float, int, int]] = deque(maxlen=HISTORY)
        self.prev: tuple[float, float, float] | None = None
        self.amp = 0.0

    def behind(self, ctx: FrameContext, frame: Image.Image, state: LogoState) -> Image.Image:
        if self.intensity <= 0:
            return frame
        img = state.image
        w, h = img.size
        # how much the logo moves / pulses: position and size change since the last frame
        motion = 0.0
        if self.prev is not None:
            px, py, pw = self.prev
            dist = abs(state.cx - px) + abs(state.cy - py) + abs(w - pw) * 0.7
            motion = dist / (40.0 * self.s)
        self.prev = (state.cx, state.cy, float(w))
        hit = 0.35 * ctx.bass + hit_level(ctx, 1.0, 1.2) + min(1.5, motion)
        self.amp = max(hit, self.amp * (0.85 ** (ctx.dt * 30)))
        strength = min(1.6, self.amp) * self.intensity
        # remember a half-size silhouette (cheap to store and to blur-scale back up)
        small = img.getchannel("A").reduce(2) if min(w, h) >= 4 else img.getchannel("A")
        self.hist.append((small, state.cx, state.cy, w, h))
        if strength < 0.03 or len(self.hist) < 2:
            return frame
        n = len(self.hist)
        layer_gain = min(1.0, strength) * 0.9
        ghosts = []
        for age in range(2 * GHOSTS, 0, -2):  # oldest first
            if age >= n:
                continue
            alpha, cx, cy, gw, gh = self.hist[n - 1 - age]
            fade = (1 - age / (2 * GHOSTS + 1)) ** 1.5
            # ghosts grow a little with age: a zooming trail even when the logo stands still
            grow = 1 + 0.035 * age * min(1.5, strength)
            ghosts.append((alpha, cx, cy, gw * grow, gh * grow, fade, self.color(age // 2)))
        if not ghosts:
            return frame
        # all ghosts go on one half-size layer, upscaled and added once (cheap)
        x0 = min(g[1] - g[3] / 2 for g in ghosts)
        y0 = min(g[2] - g[4] / 2 for g in ghosts)
        x1 = max(g[1] + g[3] / 2 for g in ghosts)
        y1 = max(g[2] + g[4] / 2 for g in ghosts)
        lw, lh = max(1, int((x1 - x0) / 2) + 2), max(1, int((y1 - y0) / 2) + 2)
        layer = Image.new("RGB", (lw, lh), (0, 0, 0))
        for alpha, cx, cy, tw, th, fade, color in ghosts:
            sw, sh = max(1, int(tw / 2)), max(1, int(th / 2))
            ghost = colorize(alpha.resize((sw, sh), Image.BILINEAR), color, gain=layer_gain * fade * 1.4)
            gx, gy = int((cx - tw / 2 - x0) / 2), int((cy - th / 2 - y0) / 2)
            box = (gx, gy, gx + sw, gy + sh)
            layer.paste(ImageChops.add(layer.crop(box), ghost), box)
        layer = layer.resize((lw * 2, lh * 2), Image.BILINEAR)
        return add_rgb_at(frame, layer, int(x0), int(y0))
