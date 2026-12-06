"""Stickers: your PNGs (flames, stars, emojis, lightning...) burst out of the logo on the beat.

``neondrop render song.mp3 -l logo.png --stickers my-stickers/``  (a folder, one file, or a
comma separated list of files). A few stickers pop out on every kick and a big burst
explodes on the drop: each one pops in with a bounce, flies outward spinning, falls a bit
and fades away. They are drawn behind the logo, over the background.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from neondrop.analysis import Features
from neondrop.styles.base import FrameContext

STICKER_EXT = {".png", ".webp", ".gif"}
MAX_STICKERS = 70


class StickerError(ValueError):
    pass


def find_sticker_files(source: str | Path | list) -> list[Path]:
    """A folder, a file, or a comma separated list -> sticker image paths (sorted)."""
    items = source if isinstance(source, (list, tuple)) else str(source).split(",")
    files: list[Path] = []
    for item in items:
        p = Path(str(item).strip())
        if not str(item).strip():
            continue
        if p.is_dir():
            files += sorted(f for f in p.iterdir() if f.suffix.lower() in STICKER_EXT)
        elif p.is_file():
            files.append(p)
        else:
            raise StickerError(f"Sticker file or folder not found: {p}")
    if not files:
        raise StickerError(f"No sticker images (.png, .webp, .gif) found in {source}")
    return files


@dataclass
class _Sticker:
    img: int
    x: float
    y: float
    vx: float
    vy: float
    angle: float
    spin: float
    scale: float
    age: float
    life: float


def _pop(t: float) -> float:
    """Pop-in with a little overshoot: 0 -> 1.18 -> 1 over the first ~0.25 s."""
    if t >= 0.25:
        return 1.0
    x = t / 0.25
    return math.sin(x * math.pi * 0.75) / math.sin(math.pi * 0.75) * (1.0 + 0.18 * (1 - x))


class Stickers:
    def __init__(self, source: str | Path | list, frame_size: tuple[int, int], features: Features,
                 seed: int = 0, size: float = 0.14, amount: float = 1.0, logo_size: float = 0.42):
        self.width, self.height = frame_size
        self.features = features
        self.amount = max(0.0, float(amount))
        self.rng = np.random.default_rng(seed + 7)
        self.base = max(8.0, self.width * size)  # sticker size in pixels at scale 1
        self.logo_radius = self.width * logo_size * 0.5
        self.images: list[Image.Image] = []
        for f in find_sticker_files(source):
            try:
                img = Image.open(f).convert("RGBA")
            except Exception as exc:
                raise StickerError(f"Could not open sticker {f}: {exc}") from exc
            bbox = img.getchannel("A").getbbox()
            if bbox:
                img = img.crop(bbox)
            k = self.base * 1.3 / max(img.size)  # headroom for the pop overshoot
            self.images.append(img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))),
                                          Image.LANCZOS))
        self.live: list[_Sticker] = []

    def _spawn(self, n: int, power: float) -> None:
        r = self.rng
        for _ in range(n):
            if len(self.live) >= MAX_STICKERS:
                self.live.pop(0)
            a = r.uniform(0, math.tau)
            speed = self.width * r.uniform(0.35, 0.85) * power
            start = self.logo_radius * r.uniform(0.6, 1.0)
            self.live.append(_Sticker(
                img=int(r.integers(0, len(self.images))),
                x=self.width / 2 + math.cos(a) * start, y=self.height / 2 + math.sin(a) * start,
                vx=math.cos(a) * speed, vy=math.sin(a) * speed - self.height * 0.08,
                angle=r.uniform(-30, 30), spin=r.uniform(-320, 320),
                scale=r.uniform(0.6, 1.1), age=0.0, life=r.uniform(0.9, 1.6),
            ))

    def draw(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.amount <= 0:
            return frame
        if ctx.is_drop:
            self._spawn(max(1, round(16 * self.amount)), 1.25)
        elif ctx.onset:
            self._spawn(max(1, round((1.5 + 2.0 * ctx.kick) * self.amount)), 0.8 + 0.4 * ctx.kick)
        dt, g, drag = ctx.dt, self.height * 0.55, 0.9
        alive = []
        for p in self.live:
            p.age += dt
            if p.age >= p.life:
                continue
            p.vx *= drag ** (dt * 4)
            p.vy = p.vy * drag ** (dt * 4) + g * dt
            p.x += p.vx * dt
            p.y += p.vy * dt
            p.angle += p.spin * dt
            alive.append(p)
            fade = min(1.0, (p.life - p.age) / (p.life * 0.35))
            k = p.scale * _pop(p.age) / 1.3
            src = self.images[p.img]
            w, h = int(src.width * k), int(src.height * k)
            if w < 2 or h < 2:
                continue
            img = src.resize((w, h), Image.BILINEAR).rotate(p.angle, resample=Image.BILINEAR, expand=True)
            if fade < 0.99:
                img.putalpha(img.getchannel("A").point([int(v * fade) for v in range(256)]))
            frame.paste(img, (int(p.x - img.width / 2), int(p.y - img.height / 2)), img)
        self.live = alive
        return frame
