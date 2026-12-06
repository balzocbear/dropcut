"""Glitch: the logo's horizontal slices jump sideways, with color-channel blocks, on hits."""

from __future__ import annotations

import numpy as np
from PIL import Image

from neondrop.logofx import LOGO_FX
from neondrop.logofx._util import hit as hit_level
from neondrop.logofx.base import LogoEffect
from neondrop.styles.base import FrameContext


@LOGO_FX.register
class Glitch(LogoEffect):
    name = "glitch"
    title = "Glitch"
    description = "Digital glitch bursts on kicks and the drop: sliced, shifted, channel-torn logo."

    def setup(self) -> None:
        self.amp = 0.0
        self.burst_seed = 0

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return img
        hit = hit_level(ctx, 1.8, 1.4)
        self.amp = max(hit, self.amp * (0.6 ** (ctx.dt * 30)))
        g = min(2.5, self.amp * self.intensity)
        if g < 0.12:
            return img
        # the pattern changes every ~2 frames at 30 fps (digital "stutter"), new on every hit
        if ctx.onset or ctx.is_drop or ctx.index % 2 == 0:
            self.burst_seed = int(self.rng.integers(1 << 30))
        rng = np.random.default_rng(self.burst_seed)
        a = np.asarray(img)
        h, w = a.shape[:2]
        maxshift = int(w * 0.16 * min(1.6, g)) + 1
        pad = maxshift
        out = np.zeros((h, w + 2 * pad, 4), dtype=np.uint8)
        out[:, pad:pad + w] = a
        # slices: random heights, only a fraction of them displaced
        y = 0
        p_move = min(0.85, 0.30 + 0.35 * g)
        while y < h:
            sh = int(rng.integers(max(2, h // 40), max(3, h // 7)))
            y1 = min(h, y + sh)
            if rng.random() < p_move:
                dx = int(rng.normal(0, 0.45) * maxshift)
                dx = max(-maxshift, min(maxshift, dx))
                out[y:y1] = np.roll(out[y:y1], dx, axis=1)
            y = y1
        # color-channel blocks: a rectangle where one channel is offset and others dimmed
        n_blocks = int(rng.integers(1, 3 + int(3 * g)))
        W = w + 2 * pad
        for _ in range(n_blocks):
            bh = int(rng.integers(max(2, h // 30), max(3, h // 8)))
            bw = int(rng.integers(W // 5, max(W // 5 + 1, int(W * 0.8))))
            by = int(rng.integers(0, max(1, h - bh)))
            bx = int(rng.integers(0, max(1, W - bw)))
            blk = out[by:by + bh, bx:bx + bw]
            ch = int(rng.integers(0, 3))
            off = int(rng.integers(maxshift // 4 + 1, maxshift + 2)) * (1 if rng.random() < 0.5 else -1)
            moved = np.roll(blk, off, axis=1)
            new = blk.copy()
            keep = (ch + 1 + int(rng.integers(0, 2))) % 3
            for c in range(3):
                if c == ch:
                    new[..., c] = moved[..., c]
                elif c != keep:
                    new[..., c] = blk[..., c] // 3
            new[..., 3] = np.maximum(blk[..., 3], moved[..., 3])
            out[by:by + bh, bx:bx + bw] = new
        # a few thin bright "dead" scanlines across the logo
        for _ in range(int(rng.integers(0, 2 + int(2 * g)))):
            ly = int(rng.integers(0, h))
            lh = max(1, int(self.s * rng.integers(1, 4)))
            seg = out[ly:ly + lh]
            on = seg[..., 3] > 0
            seg[..., :3][on] = np.maximum(seg[..., :3][on], 200)
        return Image.fromarray(out, "RGBA")
