"""Base class for background themes (manga, sport, cyber...).

A background paints the whole backdrop of every frame and reacts to the music.
The renderer then adds, in this order: the style's light layer (if any style is
picked; with a background the default style is "none"), the logo with its logo
effects, the screen effects and the color grade.

Rules for authors:

* ``render(ctx)`` returns an RGB image of exactly ``self.size``.
* Use ``self.s`` (1.0 at 1080 px wide) for sizes and ``self.width`` / ``self.height``
  for positions: the frame may be drawn 1.5x or 2x bigger for anti-aliasing.
* You may keep state between frames (frames are rendered in order, on one thread).
* Keep it fast: aim for < 60 ms per 1080x1920 frame. Soft things (gradients, smoke,
  glow) can be computed at 1/4 or 1/8 resolution then upscaled.
* Leave the center readable: the logo sits there (``self.logo_radius``).
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from neondrop.analysis import Features
from neondrop.palette import RGB, gradient
from neondrop.styles.base import FrameContext


class Background:
    #: registry key, lowercase-with-dashes (e.g. "manga")
    name: str = ""
    #: human friendly name shown in the UI
    title: str = ""
    #: one sentence shown in `neondrop backgrounds` and in the web UI
    description: str = ""
    #: logo effects used when the user leaves --logo-fx on "auto"
    default_logo_fx: tuple[str, ...] = ("pulse",)
    #: screen effects used when the user leaves --fx on "auto"
    default_fx: tuple[str, ...] = ()
    #: vignette applied by the renderer on top of the background (0 = none)
    vignette: float = 0.35

    def __init__(self, size: tuple[int, int], palette: list[RGB], features: Features, seed: int = 0):
        self.size = size
        self.width, self.height = size
        self.palette = palette
        self.features = features
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.s = self.width / 1080.0
        self.cx, self.cy = self.width / 2, self.height / 2
        self.setup()

    # -- hooks ---------------------------------------------------------------

    def setup(self) -> None:
        """Called once before the first frame. Allocate state, pre-render textures here."""

    def render(self, ctx: FrameContext) -> Image.Image:
        raise NotImplementedError

    def close(self) -> None:
        """Called once after the last frame (close files, processes...)."""

    # -- helpers -------------------------------------------------------------

    def color(self, i: int) -> RGB:
        return self.palette[i % len(self.palette)]

    def gradient(self, t: float) -> RGB:
        return gradient(self.palette, t)

    @property
    def logo_radius(self) -> float:
        return self.width * 0.24
