import numpy as np
import pytest
import soundfile as sf

SR = 22050


def click_track(seconds: float, bpm: float, quiet_until: float = 0.0) -> np.ndarray:
    """Kick-like thumps on every beat, with an optional quiet intro (=> a drop)."""
    n = int(seconds * SR)
    y = np.zeros(n)
    t = np.arange(int(0.4 * SR)) / SR
    thump = np.sin(2 * np.pi * (50 + 100 * np.exp(-t / 0.03)) * t) * np.exp(-t / 0.08)
    thump *= np.linspace(1, 0, len(t)) ** 2  # no click at the end
    beat = 60 / bpm
    k = 0
    while (start := int(k * beat * SR)) < n:
        level = 0.08 if k * beat < quiet_until else 0.9
        end = min(n, start + len(thump))
        y[start:end] += thump[: end - start] * level
        k += 1
    rng = np.random.default_rng(0)
    y += rng.standard_normal(n) * 0.002
    return y.astype(np.float32)


@pytest.fixture
def beat_wav(tmp_path):
    path = tmp_path / "beat.wav"
    sf.write(path, click_track(12.0, 120.0), SR)
    return path


@pytest.fixture
def drop_wav(tmp_path):
    path = tmp_path / "drop.wav"
    sf.write(path, click_track(20.0, 128.0, quiet_until=8.0), SR)
    return path


@pytest.fixture
def logo_png(tmp_path):
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((20, 20, 180, 180), fill=(255, 255, 255, 255))
    path = tmp_path / "logo.png"
    img.save(path)
    return path
