"""Base class for visual styles.

A style is a small class with a few hooks. The renderer calls them for every
frame, in this order:

1. ``background(ctx)``   returns the backdrop image
2. ``draw(ctx, layer)``  paints lights on a black layer (it gets a bloom glow)
3. the logo is pasted on top, moved/scaled by ``logo_transform(ctx)``
4. ``post(ctx, frame)``  last chance to distort the whole frame (glitch, shake...)

Only ``draw`` is required. See CONTRIBUTING.md for a full example.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

from neondrop import fx
from neondrop.analysis import Features
from neondrop.palette import RGB, gradient, scale


@dataclass(frozen=True)
class FrameContext:
    """Everything a style knows about the current frame."""

    index: int
    t: float
    dt: float
    energy: float
    bass: float
    mid: float
    high: float
    spectrum: np.ndarray
    kick: float
    onset: bool
    drop: float
    is_drop: bool
    hype: float
    beat_phase: float
    tempo: float

    @classmethod
    def from_features(cls, f: Features, i: int) -> "FrameContext":
        drop_frame = any(int(round(t * f.fps)) == i for t in f.drop_times)
        return cls(
            index=i, t=i / f.fps, dt=1.0 / f.fps,
            energy=float(f.energy[i]), bass=float(f.bass[i]), mid=float(f.mid[i]),
            high=float(f.high[i]), spectrum=f.spectrum[i], kick=float(f.kick[i]),
            onset=bool(f.onset[i]), drop=float(f.drop[i]), is_drop=drop_frame,
            hype=float(f.hype[i]), beat_phase=float(f.beat_phase[i]), tempo=f.tempo,
        )


@dataclass
class LogoTransform:
    scale: float = 1.0
    dx: float = 0.0
    dy: float = 0.0
    angle: float = 0.0
    halo: float = 0.0  # 0..1 glow behind the logo


class Style:
    """Subclass this and decorate with ``@register`` to add a style."""

    #: registry key, lowercase-with-dashes (e.g. "neon-pulse")
    name: str = ""
    #: human friendly name shown in the UI
    title: str = ""
    #: one sentence shown in `neondrop styles` and in the web UI
    description: str = ""

    bloom_strength: float = 1.2
    bloom_radius: float = 28.0
    vignette: float = 0.55

    def __init__(self, size: tuple[int, int], palette: list[RGB], features: Features, seed: int = 0):
        self.size = size
        self.width, self.height = size
        self.palette = palette
        self.features = features
        self.rng = np.random.default_rng(seed)
        #: unit scale: 1.0 at 1080 px wide, so styles look the same at any resolution
        self.s = self.width / 1080.0
        self.cx, self.cy = self.width / 2, self.height / 2
        self.setup()

    # -- hooks ---------------------------------------------------------------

    def setup(self) -> None:
        """Called once before the first frame. Allocate state here."""

    def background(self, ctx: FrameContext) -> Image.Image:
        base = scale(self.palette[0], 0.10 + 0.12 * ctx.hype + 0.10 * ctx.drop)
        return fx.radial_gradient(self.size, base, (4, 4, 8), reach=0.55)

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        raise NotImplementedError

    def logo_transform(self, ctx: FrameContext) -> LogoTransform:
        return LogoTransform(scale=1.0 + 0.10 * ctx.kick + 0.04 * ctx.bass,
                             halo=0.25 + 0.6 * ctx.kick + 0.4 * ctx.drop)

    def post(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        return frame

    # -- helpers -------------------------------------------------------------

    def color(self, i: int) -> RGB:
        return self.palette[i % len(self.palette)]

    def gradient(self, t: float) -> RGB:
        return gradient(self.palette, t)

    @property
    def logo_radius(self) -> float:
        """Approximate radius of the logo area, for placing effects around it."""
        return self.width * 0.24
