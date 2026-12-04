from pathlib import Path

import pytest

from neondrop.analysis import analyze
from neondrop.render import RenderOptions, iter_frames
from neondrop.styles import Style, available_styles, get_style, register

BUILTIN = ["neon-pulse", "shockwave", "laser-storm", "particle-burst", "glitch", "smoke-club",
           "hyperdrive", "synthwave", "thunderstrike", "vortex", "kaleidoscope", "supernova"]


def test_all_builtin_styles_are_registered():
    assert set(BUILTIN) <= set(available_styles())


def test_style_names_are_forgiving():
    assert get_style("Neon Pulse") is get_style("neon_pulse") is get_style("neon-pulse")
    with pytest.raises(KeyError):
        get_style("does-not-exist")


@pytest.mark.parametrize("name", BUILTIN)
@pytest.mark.parametrize("aspect", ["9:16", "1:1"])
def test_style_renders_frames(name, aspect, drop_wav, logo_png):
    features = analyze(drop_wav, fps=10, start=6, duration=4)  # includes the drop
    opts = RenderOptions(audio=Path(drop_wav), logo=logo_png, style=name, width=180, aspect=aspect)
    frames = list(iter_frames(opts, features))
    assert len(frames) == features.n_frames
    w, h = opts.frame_size()
    for _, frame in frames:
        assert frame.size == (w, h) and frame.mode == "RGB"
    # something is actually drawn
    assert max(frame.getextrema()[0][1] for _, frame in frames) > 50


def test_custom_style_plugin(beat_wav):
    @register
    class Solid(Style):
        name = "test-solid"
        description = "test"

        def draw(self, ctx, layer):
            layer.paste((255, 0, 0), (27, 50, 37, 60))

    features = analyze(beat_wav, fps=5, duration=1)
    opts = RenderOptions(audio=Path(beat_wav), style="test-solid", width=64)
    _, frame = next(iter_frames(opts, features))
    assert frame.getpixel((32, 55))[0] > 200
