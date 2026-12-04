"""Generate the example logo and the example track shipped in examples/assets/.

Both are generated from scratch with code, so they are free to use (CC0).

    python scripts/make_example_assets.py
"""

from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "examples" / "assets"
SR = 44100
BPM = 128


# --------------------------------------------------------------------------- #
# logo
# --------------------------------------------------------------------------- #


def make_logo(path: Path, size: int = 800) -> None:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = size / 2
    # outer ring
    d.ellipse((40, 40, size - 40, size - 40), outline=(255, 255, 255, 255), width=26)
    # waveform bars
    heights = [0.18, 0.34, 0.56, 0.82, 1.0, 0.82, 0.56, 0.34, 0.18]
    bar_w, gap = 34, 18
    total = len(heights) * bar_w + (len(heights) - 1) * gap
    x = c - total / 2
    for h in heights:
        bh = h * size * 0.36
        d.rounded_rectangle((x, c - bh / 2 - 60, x + bar_w, c + bh / 2 - 60), radius=bar_w // 2,
                            fill=(255, 255, 255, 255))
        x += bar_w + gap
    font = ImageFont.load_default(size=int(size * 0.11))
    text = "YOUR LOGO"
    tw = d.textlength(text, font=font)
    d.text((c - tw / 2, c + size * 0.17), text, font=font, fill=(255, 255, 255, 255))
    # tiny soft edge so it looks clean when scaled
    alpha = img.getchannel("A").filter(ImageFilter.GaussianBlur(0.6))
    img.putalpha(alpha)
    img.save(path, optimize=True)


# --------------------------------------------------------------------------- #
# track: 8 bars intro, 4 bars build-up, 8 bars drop, 2 bars outro
# --------------------------------------------------------------------------- #


def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / decay)


def kick(n: int) -> np.ndarray:
    t = np.arange(n) / SR
    freq = 45 + 110 * np.exp(-t / 0.04)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    return np.sin(phase) * _env(n, 0.002, 0.22) * 1.0


def hat(n: int, rng: np.random.Generator) -> np.ndarray:
    noise = rng.standard_normal(n)
    noise = np.diff(noise, prepend=0)  # crude high-pass
    return noise * _env(n, 0.001, 0.03) * 0.12


def clap(n: int, rng: np.random.Generator) -> np.ndarray:
    noise = rng.standard_normal(n)
    return noise * _env(n, 0.002, 0.09) * 0.25


def saw(freq: float, n: int, detune: float = 0.0) -> np.ndarray:
    t = np.arange(n) / SR
    out = np.zeros(n)
    for d in (-detune, 0, detune):
        f = freq * (1 + d)
        out += 2 * ((t * f) % 1.0) - 1
    return out / 3


def lowpass(x: np.ndarray, alpha: float) -> np.ndarray:
    from scipy.signal import lfilter

    return lfilter([alpha], [1, alpha - 1], x)


def make_track(path_wav: Path) -> None:
    rng = np.random.default_rng(7)
    beat = 60 / BPM
    bar = 4 * beat
    sections = {"intro": 8, "build": 4, "drop": 8, "outro": 2}
    total_bars = sum(sections.values())
    n = int(total_bars * bar * SR) + SR
    mix = np.zeros(n)
    beat_n = int(beat * SR)

    chords = [(55.0, [220.0, 261.6, 329.6]), (43.65, [174.6, 220.0, 261.6]),
              (49.0, [196.0, 246.9, 293.7]), (41.2, [164.8, 207.7, 246.9])]

    def at(b: float) -> int:
        return int(b * beat * SR)

    bar_idx = 0
    for name, count in sections.items():
        for k in range(count):
            b0 = bar_idx * 4
            root, notes = chords[(bar_idx // 2) % 4]
            seg = int(bar * SR)
            s0 = at(b0)
            if name in ("intro", "build", "drop"):
                # pad chord
                pad = sum(saw(f, seg, 0.004) for f in notes) / 3
                pad = lowpass(pad, 0.05 if name == "intro" else 0.08 + 0.1 * k / count)
                level = 0.10 if name != "drop" else 0.14
                mix[s0 : s0 + seg] += pad * level
            for q in range(4):
                bq = at(b0 + q)
                if name == "intro":
                    if k >= 4:
                        mix[bq + beat_n // 2 : bq + beat_n // 2 + 3000] += hat(3000, rng)
                    if q == 0:
                        mix[bq : bq + beat_n * 2] += kick(beat_n * 2) * 0.25
                elif name == "build":
                    # snare roll that speeds up
                    hits = 2 if k < 2 else 4
                    for h in range(hits):
                        o = bq + int(h * beat_n / hits)
                        mix[o : o + 4000] += clap(4000, rng) * (0.4 + 0.6 * k / count)
                elif name == "drop":
                    mix[bq : bq + beat_n] += kick(beat_n) * 0.95
                    mix[bq + beat_n // 2 : bq + beat_n // 2 + 3000] += hat(3000, rng) * 1.4
                    if q in (1, 3):
                        mix[bq : bq + 5000] += clap(5000, rng)
                    # offbeat bass
                    o = bq + beat_n // 2
                    ln = beat_n // 2
                    mix[o : o + ln] += lowpass(saw(root * 2, ln, 0.01), 0.15) * _env(ln, 0.005, 0.12) * 0.7
                    # stab chord on 1
                    if q == 0:
                        stab = sum(saw(f * 2, beat_n, 0.006) for f in notes) / 3
                        mix[bq : bq + beat_n] += lowpass(stab, 0.3) * _env(beat_n, 0.003, 0.15) * 0.3
                elif name == "outro" and q == 0 and k == 0:
                    mix[bq : bq + beat_n * 3] += kick(beat_n * 3) * 0.6
            if name == "build":  # rising noise sweep
                t = np.linspace(0, 1, seg)
                noise = rng.standard_normal(seg)
                m = ((k + t) / count) ** 2  # filter opens up over the build
                sweep = lowpass(noise, 0.03) * (1 - m) + lowpass(noise, 0.35) * m
                mix[s0 : s0 + seg] += sweep * 0.25 * ((k + t) / count)
            bar_idx += 1

    mix = mix[: int(total_bars * bar * SR)]
    mix = np.tanh(mix * 1.2) * 0.85
    stereo = np.stack([mix, mix], axis=1)
    sf.write(path_wav, stereo, SR)


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    make_logo(ASSETS / "logo.png")
    wav = ASSETS / "demo-track.wav"
    make_track(wav)
    mp3 = ASSETS / "demo-track.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "160k", str(mp3)], check=True)
    wav.unlink()
    print(f"wrote {ASSETS / 'logo.png'} and {mp3}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
