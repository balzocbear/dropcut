"""Render the demo GIFs in docs/demo/ (one per style) from the example assets.

    python scripts/make_demos.py            # all styles
    python scripts/make_demos.py glitch     # just one
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from neondrop.analysis import find_best_start
from neondrop.ffmpeg import find_ffmpeg
from neondrop.render import RenderOptions, render
from neondrop.styles import available_styles

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / "examples" / "assets" / "demo-track.mp3"
LOGO = ROOT / "examples" / "assets" / "logo.png"
OUT = ROOT / "docs" / "demo"
SECONDS = 3.0
WIDTH = 480
GIF_FPS = 12
# smooth gradients (smoke) need dithering, sharp neon lines compress better without
DITHER = {"smoke-club": "bayer:bayer_scale=3"}


def make_gif(style: str, start: float, tmp: Path) -> Path:
    mp4 = tmp / f"{style}.mp4"
    render(RenderOptions(audio=AUDIO, logo=LOGO, style=style, start=start, duration=SECONDS,
                         width=WIDTH, output=mp4, fade=0, preset="veryfast", crf=16))
    gif = OUT / f"{style}.gif"
    filters = (f"fps={GIF_FPS},split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];"
               f"[b][p]paletteuse=dither={DITHER.get(style, 'none')}:diff_mode=rectangle")
    subprocess.run([find_ffmpeg(), "-y", "-loglevel", "error", "-i", str(mp4), "-filter_complex", filters,
                    "-loop", "0", str(gif)], check=True)
    return gif


def main(argv: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    styles = argv or list(available_styles())
    # start one second before the drop so every GIF shows calm -> explosion
    start = max(0.0, find_best_start(AUDIO, 15.0) + 4.5)
    with tempfile.TemporaryDirectory() as tmp:
        for style in styles:
            gif = make_gif(style, start, Path(tmp))
            print(f"{gif.relative_to(ROOT)}  {gif.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
