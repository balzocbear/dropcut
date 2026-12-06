"""How the v2 engine resolves backgrounds, styles, logo effects and screen effects."""

from pathlib import Path

import pytest

from neondrop.analysis import analyze
from neondrop.backgrounds import BACKGROUNDS
from neondrop.backgrounds.base import Background
from neondrop.logofx import LOGO_FX
from neondrop.registry import Registry
from neondrop.render import RenderError, RenderOptions, is_media_path, iter_frames, resolve_scene_names


def opts(**kw):
    return RenderOptions(audio=Path("x.mp3"), **kw)


def test_defaults_without_background():
    assert resolve_scene_names(opts()) == ("neon-pulse", "auto", ["pulse"], [])


def test_explicit_lists_and_none():
    style, bg, logo_fx, fx = resolve_scene_names(opts(style="glitch", logo_fx="pulse, pulse", fx="none"))
    assert style == "glitch" and logo_fx == ["pulse", "pulse"] and fx == []
    assert resolve_scene_names(opts(logo_fx=[]))[2] == []


def test_unknown_names_raise_render_error():
    with pytest.raises(RenderError, match="logo effect"):
        resolve_scene_names(opts(logo_fx="does-not-exist"))
    with pytest.raises(RenderError, match="screen effect"):
        resolve_scene_names(opts(fx="does-not-exist"))
    with pytest.raises(RenderError, match="background"):
        resolve_scene_names(opts(background="does-not-exist"))


def test_media_paths_are_recognized():
    assert is_media_path("clip.MP4") and is_media_path("photo.jpg")
    assert not is_media_path("manga")


def test_registry_parse_list_and_names():
    assert LOGO_FX.parse_list("Pulse") == ["pulse"]
    assert LOGO_FX.parse_list(None) == [] and LOGO_FX.parse_list("off") == []
    reg: Registry = Registry("neondrop.logofx", "thing", "neondrop.none")
    with pytest.raises(ValueError):
        reg.register(type("NoName", (), {}))


def test_background_theme_defaults_and_rendering(drop_wav, logo_png):
    @BACKGROUNDS.register
    class Flat(Background):
        name = "test-flat"
        description = "test"
        default_logo_fx = ("pulse",)

        def render(self, ctx):
            from PIL import Image

            return Image.new("RGB", self.size, (0, int(80 + 100 * ctx.kick), 0))

    style, bg, logo_fx, fx = resolve_scene_names(opts(background="test-flat"))
    assert (style, bg, logo_fx, fx) == ("none", "test-flat", ["pulse"], [])

    features = analyze(drop_wav, fps=10, start=6, duration=2)
    o = RenderOptions(audio=Path(drop_wav), logo=logo_png, background="test-flat", width=120, quality="high")
    frames = [f for _, f in iter_frames(o, features)]
    assert len(frames) == features.n_frames
    assert all(f.size == o.frame_size() for f in frames)
    # the green background shows in a corner
    r, g, b = frames[0].getpixel((3, 3))
    assert g > r and g > b
