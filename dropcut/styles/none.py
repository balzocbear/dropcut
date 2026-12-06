"""None: no light effects, only the background and the logo (default with a background theme)."""

from __future__ import annotations

from PIL import Image

from dropcut.styles import register
from dropcut.styles.base import FrameContext, Style


@register
class NoStyle(Style):
    name = "none"
    title = "None"
    description = "No light effects: just the background and the logo."

    bloom_strength = 0.0
    vignette = 0.0

    def draw(self, ctx: FrameContext, layer: Image.Image) -> None:
        pass
