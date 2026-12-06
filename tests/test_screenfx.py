from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from PIL import Image

from conftest import SR, click_track
from neondrop.analysis import analyze
from neondrop.palette import parse_palette
from neondrop.render import RenderOptions, iter_frames
from neondrop.screenfx import SCREEN_FX
from neondrop.styles.base import FrameContext

BUILTIN = ["zoom-blur", "impact-frame", "light-leak", "strobe", "camera-shake", "ripple",
           "chroma-burst", "vhs", "lens-flare", "film-burn"]


@pytest.fixture(scope="module")
def drop_track(tmp_path_factory):
    path = tmp_path_factory.mktemp("screenfx") / "drop.wav"
    sf.write(path, click_track(20.0, 128.0, quiet_until=8.0), SR)
    features = analyze(path, fps=10, start=6, duration=4)  # the drop lands mid-clip
    assert features.drop_times, "the test track must contain a drop"
    return path, features


def frames_for(track, fx, intensity=1.0):
    path, features = track
    opts = RenderOptions(audio=Path(path), style="neon-pulse", width=180, quality="draft",
                         fx=fx, fx_intensity=intensity)
    return [f for _, f in iter_frames(opts, features)]


@pytest.fixture(scope="module")
def base_frames(drop_track):
    return frames_for(drop_track, "none")


def test_builtin_effects_are_registered():
    assert set(BUILTIN) <= set(SCREEN_FX.available())


@pytest.mark.parametrize("name", BUILTIN)
def test_effect_renders_and_reacts(name, drop_track, base_frames):
    frames = frames_for(drop_track, name)
    assert len(frames) == len(base_frames)
    for f in frames:
        assert f.size == (180, 320) and f.mode == "RGB"
    # every effect must do something around the drop
    assert any(a.tobytes() != b.tobytes() for a, b in zip(frames, base_frames)), name


@pytest.mark.parametrize("name", BUILTIN)
def test_intensity_zero_is_a_no_op(name, drop_track, base_frames):
    frames = frames_for(drop_track, name, intensity=0.0)
    assert all(a.tobytes() == b.tobytes() for a, b in zip(frames, base_frames)), name


def test_all_effects_combined(drop_track, base_frames):
    frames = frames_for(drop_track, ",".join(BUILTIN), intensity=2.0)
    assert len(frames) == len(base_frames)
    assert all(f.size == (180, 320) and f.mode == "RGB" for f in frames)


def _snapshot(obj):
    out = {}
    for k, v in vars(obj).items():
        if isinstance(v, np.ndarray):
            out[k] = (id(v), v.tobytes())
        elif isinstance(v, Image.Image):
            out[k] = (id(v), v.tobytes())
        elif isinstance(v, (int, float, str, bool, tuple, type(None))):
            out[k] = v
        else:
            out[k] = (id(v), repr(v)[:2000])
    return out


@pytest.mark.parametrize("name", BUILTIN)
@pytest.mark.parametrize("width", [180, 64])
def test_apply_is_pure(name, width, drop_track):
    """Thread safety: apply() never changes the effect nor the frame it is given, and the
    same frame + context always gives the same result."""
    _, features = drop_track
    size = (width, width * 16 // 9 // 2 * 2)
    effect = SCREEN_FX.get(name)(size, parse_palette("neon"), features, seed=3, intensity=1.5)
    before = _snapshot(effect)
    rng = np.random.default_rng(0)
    frame = Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8), "RGB")
    raw = frame.tobytes()
    drop = int(round(features.drop_times[0] * features.fps))
    for i in sorted({0, drop, drop + 1, drop + 2, features.n_frames - 1}):
        ctx = FrameContext.from_features(features, i)
        a = effect.apply(ctx, frame)
        b = effect.apply(ctx, frame)
        assert a.size == size and a.mode == "RGB"
        assert a.tobytes() == b.tobytes()
        assert frame.tobytes() == raw
    assert _snapshot(effect) == before
