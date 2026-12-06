from pathlib import Path

import numpy as np
import pytest

from neondrop.analysis import analyze
from neondrop.backgrounds import BACKGROUNDS
from neondrop.render import RenderOptions, iter_frames

THEMES = ["manga", "sport", "cyber", "club"]


def test_themes_are_registered_with_defaults():
    for name in THEMES:
        cls = BACKGROUNDS.get(name)
        assert cls.name == name and cls.title and cls.description
        assert isinstance(cls.default_logo_fx, tuple) and isinstance(cls.default_fx, tuple)


@pytest.mark.parametrize("name", THEMES)
@pytest.mark.parametrize("aspect", ["9:16", "1:1"])
def test_theme_renders_frames(name, aspect, drop_wav, logo_png):
    features = analyze(drop_wav, fps=10, start=6, duration=4)  # includes the drop
    assert features.drop_times
    opts = RenderOptions(audio=Path(drop_wav), logo=logo_png, background=name, width=180, aspect=aspect,
                         quality="draft", logo_fx="pulse", fx="none", palette="fire")
    frames = [f for _, f in iter_frames(opts, features)]
    assert len(frames) == features.n_frames
    w, h = opts.frame_size()
    for frame in frames:
        assert frame.size == (w, h) and frame.mode == "RGB"
    arrays = [np.asarray(f, dtype=np.int16) for f in frames]
    # something visible is drawn (not a black frame)...
    assert max(a.max() for a in arrays) > 120
    assert np.mean([a.std() for a in arrays]) > 8
    # ...and it moves
    diffs = [np.abs(a - b).mean() for a, b in zip(arrays, arrays[1:])]
    assert max(diffs) > 2.0
    assert sum(d > 0.2 for d in diffs) >= len(diffs) // 2


@pytest.mark.parametrize("name", THEMES)
def test_theme_direct_render_sizes(name, beat_wav):
    from neondrop.palette import parse_palette
    from neondrop.styles.base import FrameContext

    features = analyze(beat_wav, fps=10, duration=1.5)
    for size in ((180, 320), (64, 64)):
        bg = BACKGROUNDS.get(name)(size, parse_palette("gold"), features, seed=3)
        for i in range(features.n_frames):
            img = bg.render(FrameContext.from_features(features, i))
            assert img.size == size and img.mode == "RGB"
        bg.close()
