"""Base class for logo effects ("vibrations"): shake, RGB split, glitch, wobble...

Several logo effects can be combined (``--logo-fx shake,rgb-split``). For every
frame the renderer does:

1. ``tr = style.logo_transform(ctx)``        the style's base pulse (scale, dx, dy, angle, halo)
2. ``tr = fx.transform(ctx, tr)``            for each effect, in order: move / scale / rotate
3. the logo is scaled and rotated -> RGBA image
4. ``img = fx.process(ctx, img)``            for each effect: change the logo pixels
5. halo, then ``frame = fx.behind(ctx, frame, state)`` for each effect (trails, glows...)
6. the logo is pasted centered on (state.cx, state.cy)
7. ``frame = fx.front(ctx, frame, state)``   for each effect (sparks, shards over the logo...)

Rules for authors:

* ``process`` gets and returns an RGBA image. It may grow the canvas, but must keep
  the logo centered (grow the same amount on both sides).
* Frames are rendered in order on one thread: keeping state (e.g. past positions) is fine.
* React to the bass: ``ctx.kick`` (0..1 spike on each kick), ``ctx.bass``, ``ctx.drop``
  (0..1, high right after the drop), ``ctx.energy``, ``ctx.beat_phase`` (0..1 between beats).
* Scale every distance with ``self.s`` (1.0 at 1080 px wide) and multiply the effect
  strength by ``self.intensity`` (0 = off, 1 = default, 2 = wild).
* The logo is small: per-pixel numpy work on it is cheap, but stay under ~25 ms per frame.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

from neondrop.analysis import Features
from neondrop.palette import RGB
from neondrop.styles.base import FrameContext, LogoTransform


@dataclass
class LogoState:
    """The logo as it is about to be pasted on the frame."""

    image: Image.Image  # RGBA, already scaled / rotated / processed
    cx: float  # center of the logo on the frame, in pixels
    cy: float
    transform: LogoTransform


class LogoEffect:
    #: registry key, lowercase-with-dashes (e.g. "rgb-split")
    name: str = ""
    title: str = ""
    description: str = ""

    def __init__(self, frame_size: tuple[int, int], palette: list[RGB], features: Features,
                 seed: int = 0, intensity: float = 1.0):
        self.size = frame_size
        self.width, self.height = frame_size
        self.palette = palette
        self.features = features
        self.seed = seed
        self.intensity = float(intensity)
        self.rng = np.random.default_rng(seed)
        self.s = self.width / 1080.0
        self.setup()

    # -- hooks (all optional) --------------------------------------------------

    def setup(self) -> None:
        """Called once before the first frame."""

    def transform(self, ctx: FrameContext, tr: LogoTransform) -> LogoTransform:
        return tr

    def process(self, ctx: FrameContext, img: Image.Image) -> Image.Image:
        return img

    def behind(self, ctx: FrameContext, frame: Image.Image, state: LogoState) -> Image.Image:
        return frame

    def front(self, ctx: FrameContext, frame: Image.Image, state: LogoState) -> Image.Image:
        return frame

    # -- helpers -----------------------------------------------------------------

    def color(self, i: int) -> RGB:
        return self.palette[i % len(self.palette)]
