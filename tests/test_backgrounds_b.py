"""Procedural background themes: space, fire, ocean, luxury, anime."""

from pathlib import Path

import numpy as np
import pytest

from neondrop.analysis import analyze
from neondrop.backgrounds import BACKGROUNDS
from neondrop.render import RenderOptions, iter_frames

THEMES = ["space", "fire", "ocean", "luxury", "anime"]


def test_themes_are_registered():
    available = BACKGROUNDS.available()
    for name in THEMES:
        assert name in available
        cls = available[name]
        assert cls.title and cls.description
        assert cls.default_logo_fx  # every theme picks its own logo effects


@pytest.mark.parametrize("name", THEMES)
@pytest.mark.parametrize("aspect,palette", [("9:16", "neon"), ("1:1", "gold")])
def test_background_renders_frames(name, aspect, palette, drop_wav, logo_png):
    features = analyze(drop_wav, fps=10, start=6, duration=4)  # includes the drop
    path = drop_wav
    assert features.drop_times, "the test track must contain a drop"
    opts = RenderOptions(audio=Path(path), logo=logo_png, background=name, palette=palette, width=180,
                         aspect=aspect, quality="draft", logo_fx="pulse", fx="none")
    frames = [f for _, f in iter_frames(opts, features)]
    assert len(frames) == features.n_frames
    w, h = opts.frame_size()
    for frame in frames:
        assert frame.size == (w, h) and frame.mode == "RGB"
    arrays = [np.asarray(f, dtype=np.int16) for f in frames]
    # it moves: consecutive frames differ
    assert any(np.abs(a - b).mean() > 0.5 for a, b in zip(arrays, arrays[1:]))
    # something visible is drawn: bright pixels, and not a flat color
    assert max(int(a.max()) for a in arrays) > 120
    assert all(a.std() > 4 for a in arrays)


@pytest.mark.parametrize("name", THEMES)
def test_background_direct_render_sizes(name, drop_wav):
    """The background alone returns exactly its size, also at an odd supersampled size."""
    from neondrop.palette import parse_palette
    from neondrop.styles.base import FrameContext

    features = analyze(drop_wav, fps=10, start=6, duration=2)
    for size in ((180, 320), (270, 480)):
        bg = BACKGROUNDS.get(name)(size, parse_palette("fire"), features, seed=3)
        for i in (0, features.n_frames // 2, features.n_frames - 1):
            img = bg.render(FrameContext.from_features(features, i))
            assert img.size == size and img.mode == "RGB"
        bg.close()
