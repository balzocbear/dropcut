from pathlib import Path

import numpy as np
import pytest

from neondrop.analysis import analyze
from neondrop.logofx import LOGO_FX
from neondrop.render import RenderOptions, iter_frames

EFFECTS = ["shake", "rgb-split", "glitch", "wobble", "tilt-3d", "echo", "shine", "hologram",
           "shatter", "neon-outline", "squash", "heartbeat"]


@pytest.fixture
def features(drop_wav):
    return analyze(drop_wav, fps=10, start=6, duration=4)  # includes the drop at 8 s


def frames_for(drop_wav, logo_png, features, logo_fx, intensity=1.0, palette="neon"):
    opts = RenderOptions(audio=Path(drop_wav), logo=logo_png, logo_fx=logo_fx, logo_fx_intensity=intensity,
                         palette=palette, width=180, quality="draft")
    frames = [f for _, f in iter_frames(opts, features)]
    w, h = opts.frame_size()
    assert len(frames) == features.n_frames
    for f in frames:
        assert f.size == (w, h) and f.mode == "RGB"
    return frames


def test_all_effects_are_registered():
    assert set(EFFECTS) <= set(LOGO_FX.available())


@pytest.mark.parametrize("name", EFFECTS)
def test_effect_renders_and_changes_the_logo(name, drop_wav, logo_png, features):
    plain = frames_for(drop_wav, logo_png, features, "none")
    wild = frames_for(drop_wav, logo_png, features, name, intensity=2.0, palette="fire")
    diff = max(np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16)).max()
               for a, b in zip(plain, wild))
    assert diff > 30, f"{name} did nothing visible"


@pytest.mark.parametrize("name", EFFECTS)
def test_intensity_zero_is_no_effect(name, drop_wav, logo_png, features):
    plain = frames_for(drop_wav, logo_png, features, "none")
    off = frames_for(drop_wav, logo_png, features, name, intensity=0.0)
    for a, b in zip(plain, off):
        assert np.array_equal(np.asarray(a), np.asarray(b))


def test_all_effects_combined(drop_wav, logo_png, features):
    frames_for(drop_wav, logo_png, features, ",".join(EFFECTS), intensity=1.5)


def test_effects_without_logo(drop_wav, features):
    opts = RenderOptions(audio=Path(drop_wav), logo=None, logo_fx=",".join(EFFECTS), width=180, quality="draft")
    assert len(list(iter_frames(opts, features))) == features.n_frames
