import pytest

from neondrop.palette import PRESETS, PaletteError, gradient, hex_to_rgb, parse_palette


def test_hex_parsing():
    assert hex_to_rgb("#ff0080") == (255, 0, 128)
    assert hex_to_rgb("0f0") == (0, 255, 0)
    with pytest.raises(PaletteError):
        hex_to_rgb("not-a-color")


@pytest.mark.parametrize("name", list(PRESETS))
def test_presets_are_valid(name):
    assert 2 <= len(parse_palette(name)) <= 4


def test_custom_palette_string_and_list():
    assert parse_palette("#ff0000, #00ff00") == [(255, 0, 0), (0, 255, 0)]
    assert parse_palette(["#000", "#fff", "#f00"])[2] == (255, 0, 0)


@pytest.mark.parametrize("value", ["#fff", "#1,#2,#3,#4,#5".replace("#", "#00000")])
def test_palette_size_limits(value):
    with pytest.raises(PaletteError):
        parse_palette(value)


def test_gradient_endpoints():
    colors = [(0, 0, 0), (255, 255, 255)]
    assert gradient(colors, 0) == (0, 0, 0)
    assert gradient(colors, 1) == (255, 255, 255)
