"""Render the README demos in docs/demo/ (animated WebP) from the example assets.

    python scripts/make_demos.py              # everything
    python scripts/make_demos.py bg-manga glitch   # only these (demo names)

Animated WebP keeps full color and a smooth frame rate at a fraction of a GIF's size, and GitHub
shows it like an image. The stickers and the ember overlay used by the showcase demos are drawn
here in code, so the repo ships no third-party assets.
"""

from __future__ import annotations

import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from neondrop.analysis import analyze
from neondrop.backgrounds import BACKGROUNDS
from neondrop.ffmpeg import find_ffmpeg
from neondrop.render import RenderOptions, render
from neondrop.styles import available_styles

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / "examples" / "assets" / "demo-track.mp3"
LOGO = ROOT / "examples" / "assets" / "logo.png"
OUT = ROOT / "docs" / "demo"
SECONDS = 4.0
BEFORE_DROP = 1.6  # every demo shows a few kicks, then the drop explosion
WIDTH = 480
WEBP_WIDTH = 360  # grid thumbnails (shown at 220 px)
SHOWCASE_WIDTH = 420  # the three big showcase demos
WEBP_FPS = 20
WEBP_QUALITY = 68

# showcase combos: name -> render options (stickers / overlay filled in at runtime)
SHOWCASE = {
    "showcase-cyber": dict(background="cyber", logo_fx=["glitch", "rgb-split"], stickers=True),
    "showcase-fire": dict(background="fire", logo_fx=["heartbeat", "shine"], overlay=True),
    "showcase-club": dict(background="club", logo_fx=["squash", "neon-outline"], fx=["lens-flare", "strobe"],
                          stickers=True),
}


def _sticker_pngs(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, color, points in (("star", (255, 200, 0), 5), ("spark", (0, 230, 255), 4),
                                ("flare", (255, 40, 200), 6)):
        pts = [(128 + (110 if i % 2 == 0 else 45) * math.cos(math.pi * i / points - math.pi / 2),
                128 + (110 if i % 2 == 0 else 45) * math.sin(math.pi * i / points - math.pi / 2))
               for i in range(points * 2)]
        glow = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        ImageDraw.Draw(glow).polygon(pts, fill=color + (200,))
        img = glow.filter(ImageFilter.GaussianBlur(10))
        ImageDraw.Draw(img).polygon(pts, fill=color + (255,), outline=(255, 255, 255, 255), width=5)
        img.save(folder / f"{name}.png")
    bolt = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    ImageDraw.Draw(bolt).polygon([(150, 10), (70, 140), (125, 140), (95, 246), (190, 100), (135, 100)],
                                 fill=(255, 240, 60, 255), outline=(255, 255, 255, 255), width=5)
    bolt.save(folder / "bolt.png")
    return folder


def _ember_overlay(path: Path, w: int = 540, h: int = 960, frames: int = 90) -> Path:
    """Glowing embers rising on black (blended in screen mode: the black disappears)."""
    rng = np.random.default_rng(3)
    n = 70
    x, y0 = rng.uniform(0, w, n), rng.uniform(0, h, n)
    speed, radius, phase = rng.uniform(0.6, 1.6, n), rng.uniform(1.5, 4, n), rng.uniform(0, math.tau, n)
    colors = [(255, 170, 60), (255, 120, 40), (255, 220, 140)]
    proc = subprocess.Popen([find_ffmpeg(), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{w}x{h}", "-r", "30", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                             "-crf", "18", str(path)], stdin=subprocess.PIPE)
    for f in range(frames):
        t = f / frames
        img = Image.new("RGB", (w, h))
        draw = ImageDraw.Draw(img)
        for i in range(n):
            yy = (y0[i] - t * h * speed[i]) % h
            xx = x[i] + 12 * math.sin(phase[i] + t * math.tau * 2)
            twinkle = 0.6 + 0.4 * math.sin(phase[i] * 3 + t * math.tau * 4)
            r = radius[i]
            draw.ellipse((xx - r, yy - r, xx + r, yy + r), fill=tuple(int(v * twinkle) for v in colors[i % 3]))
        glow = img.filter(ImageFilter.GaussianBlur(6))
        out = np.clip(np.asarray(img, int) + np.asarray(glow, int) * 2, 0, 255).astype(np.uint8)
        proc.stdin.write(out.tobytes())
    proc.stdin.close()
    proc.wait()
    return path


def demo_options() -> dict[str, dict]:
    demos = dict(SHOWCASE)
    for bg in BACKGROUNDS.available():
        demos[f"bg-{bg}"] = dict(background=bg)
    for style in available_styles():
        if style != "none":
            demos[style] = dict(style=style)
    return demos


def make_demo(name: str, kw: dict, start: float, tmp: Path, extras: dict) -> Path:
    kw = dict(kw)
    if kw.pop("stickers", False):
        kw["stickers"] = str(extras["stickers"])
    if kw.pop("overlay", False):
        kw["overlay"] = extras["overlay"]
    mp4 = tmp / f"{name}.mp4"
    render(RenderOptions(audio=AUDIO, logo=LOGO, start=start, duration=SECONDS, width=WIDTH, output=mp4,
                         fade=0, quality="high", crf=14, **kw), log=lambda m: None)
    webp = OUT / f"{name}.webp"
    width = SHOWCASE_WIDTH if name in SHOWCASE else WEBP_WIDTH
    subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error", "-i", str(mp4),
                    "-vf", f"fps={WEBP_FPS},scale={width}:-2:flags=lanczos",
                    "-c:v", "libwebp_anim", "-quality", str(WEBP_QUALITY), "-compression_level", "6",
                    "-loop", "0", "-an", str(webp)], check=True)
    return webp


def main(argv: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    demos = demo_options()
    names = argv or list(demos)
    unknown = [n for n in names if n not in demos]
    if unknown:
        print(f"unknown demo(s): {', '.join(unknown)}. Choose from: {', '.join(demos)}")
        return 2
    drops = analyze(AUDIO, fps=30).drop_times
    start = max(0.0, (drops[0] if drops else 20.0) - BEFORE_DROP)
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        extras = {"stickers": _sticker_pngs(tmp / "stickers"), "overlay": _ember_overlay(tmp / "embers.mp4")}
        for name in names:
            webp = make_demo(name, demos[name], start, tmp, extras)
            print(f"{webp.relative_to(ROOT)}  {webp.stat().st_size / 1e6:.1f} MB", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
