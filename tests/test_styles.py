from pathlib import Path

import pytest

from neondrop.analysis import analyze
from neondrop.render import RenderError, RenderOptions, iter_frames, render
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
            # positions relative to the layer size, so it works with supersampling too
            w, h = self.size
            layer.paste((255, 0, 0), (int(w * 0.42), int(h * 0.44), int(w * 0.58), int(h * 0.53)))

    features = analyze(beat_wav, fps=5, duration=1)
    for quality in ("draft", "high", "ultra"):
        opts = RenderOptions(audio=Path(beat_wav), style="test-solid", width=64, quality=quality)
        _, frame = next(iter_frames(opts, features))
        assert frame.size == opts.frame_size()
        assert frame.getpixel((32, 55))[0] > 200, quality


def test_unknown_quality_is_rejected(beat_wav):
    with pytest.raises(RenderError, match="quality"):
        render(RenderOptions(audio=Path(beat_wav), quality="insane"))
