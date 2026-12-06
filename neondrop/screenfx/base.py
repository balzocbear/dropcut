"""Base class for screen effects: whole-frame "wow" effects (zoom blur, impact frames...).

Screen effects run on the final frame at the output size, after the logo and before
the color grade. Several can be combined (``--fx zoom-blur,light-leak``).

Rules for authors:

* ``apply(ctx, frame)`` gets and returns an RGB image of ``self.size``.
* THREAD SAFETY: frames are finished in parallel on worker threads, so ``apply`` must
  NOT change ``self`` (no per-frame state). Pre-compute textures in ``setup()``;
  derive randomness from ``ctx.index`` and ``self.seed``
  (``np.random.default_rng(self.seed * 1000003 + ctx.index)``). Need the past? Read
  ``self.features`` (full per-frame arrays: kick, bass, drop, energy, onset...).
* Effects should mostly sleep and explode on kicks / drops: that contrast is the wow.
* Scale distances with ``self.s`` and strength with ``self.intensity``.
* Aim for < 30 ms per 1080x1920 frame.
"""

from __future__ import annotations

from PIL import Image

from neondrop.analysis import Features
from neondrop.palette import RGB
from neondrop.styles.base import FrameContext


class ScreenEffect:
    name: str = ""
    title: str = ""
    description: str = ""

    def __init__(self, size: tuple[int, int], palette: list[RGB], features: Features,
                 seed: int = 0, intensity: float = 1.0):
        self.size = size
        self.width, self.height = size
        self.palette = palette
        self.features = features
        self.seed = seed
        self.intensity = float(intensity)
        self.s = self.width / 1080.0
        self.setup()

    def setup(self) -> None:
        """Called once, before any frame. Pre-compute everything here."""

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        raise NotImplementedError

    def color(self, i: int) -> RGB:
        return self.palette[i % len(self.palette)]
