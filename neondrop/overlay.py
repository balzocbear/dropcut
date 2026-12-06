"""Overlay: an image or video layered on top of the whole frame, pumping with the bass.

``neondrop render song.mp3 -l logo.png --overlay dust.mp4``

Typical overlays are stock effects: dust, particles, sparks, light leaks, smoke,
lightning... Two kinds of files work:

* **on black** (most stock "overlay" videos, e.g. .mp4): blended in "screen" mode, so
  black disappears and only the light is added;
* **with transparency** (PNG, animated GIF/WebP, MOV ProRes 4444, WebM VP9 alpha):
  composited with their alpha channel.

``blend="auto"`` picks the mode from the first frame: any transparent pixel means alpha.
The overlay's opacity breathes with the bass and flares on kicks and the drop.
"""

from __future__ import annotations

import queue
from pathlib import Path

from PIL import Image, ImageChops

from neondrop.backgrounds.media import (FIRST_FRAME_TIMEOUT, FRAME_TIMEOUT, IMAGE_EXT, MediaError,
                                        _cover, _VideoReader)
from neondrop.styles.base import FrameContext

BLENDS = ("auto", "screen", "alpha")


class Overlay:
    """Decode the overlay in order (main thread) and blend it (worker threads, no state)."""

    def __init__(self, path: Path, size: tuple[int, int], fps: int, opacity: float = 0.8,
                 blend: str = "auto"):
        self.path = Path(path)
        self.size = size
        self.opacity = max(0.0, min(1.0, float(opacity)))
        if blend not in BLENDS:
            raise MediaError(f"Unknown overlay blend {blend!r}. Use one of: {', '.join(BLENDS)}")
        if not self.path.is_file():
            raise MediaError(f"Overlay file not found: {self.path}")
        self.reader: _VideoReader | None = None
        self.still: Image.Image | None = None
        self.last: Image.Image | None = None
        if self._is_still():
            try:
                self.still = _cover(Image.open(self.path).convert("RGBA"), size)
            except Exception as exc:
                raise MediaError(f"Could not open overlay image {self.path}: {exc}") from exc
            first = self.still
        else:
            self.reader = _VideoReader(self.path, size, fps, alpha=True)
            first = self._read(FIRST_FRAME_TIMEOUT)
            if first is None:
                errors = " | ".join(self.reader.errors) or "no frame decoded"
                self.close()
                raise MediaError(f"Could not decode overlay {self.path}: {errors}")
        self.last = first
        has_alpha = first.getchannel("A").getextrema()[0] < 250
        self.blend = blend if blend != "auto" else ("alpha" if has_alpha else "screen")

    def _is_still(self) -> bool:
        if self.path.suffix.lower() not in IMAGE_EXT | {".gif"}:
            return False
        try:
            with Image.open(self.path) as img:
                return not getattr(img, "is_animated", False)
        except Exception as exc:
            raise MediaError(f"Could not open overlay {self.path}: {exc}") from exc

    def _read(self, timeout: float) -> Image.Image | None:
        try:
            data = self.reader.frames.get(timeout=timeout)
        except queue.Empty:
            return None
        if data is None:  # stream gave up: hold the last frame from now on
            self.reader.frames.put(None)
            return None
        return Image.frombuffer("RGBA", self.size, data, "raw", "RGBA", 0, 1)

    def next_frame(self) -> Image.Image:
        """The overlay image (RGBA) for the next video frame. Call once per frame, in order."""
        if self.reader is not None:
            img = self._read(FRAME_TIMEOUT)
            if img is not None:
                self.last = img
        return self.last

    def strength(self, ctx: FrameContext) -> float:
        return max(0.0, min(1.0, self.opacity * (0.45 + 0.3 * ctx.bass + 0.45 * ctx.kick + 0.6 * ctx.drop)))

    def apply(self, ctx: FrameContext, frame: Image.Image, ov: Image.Image) -> Image.Image:
        """Blend `ov` onto `frame`. Thread-safe: touches no state."""
        a = self.strength(ctx)
        if a <= 0.01:
            return frame
        if ov.size != frame.size:
            ov = ov.resize(frame.size, Image.BILINEAR)
        if self.blend == "screen":
            light = ov.convert("RGB")
            if a < 0.99:
                light = light.point([int(v * a) for v in range(256)] * 3)
            return ImageChops.screen(frame, light)
        mask = ov.getchannel("A")
        if a < 0.99:
            mask = mask.point([int(v * a) for v in range(256)])
        out = frame.copy()
        out.paste(ov.convert("RGB"), (0, 0), mask)
        return out

    def close(self) -> None:
        if self.reader is not None:
            self.reader.close()
            self.reader = None
