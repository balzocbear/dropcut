"""neondrop: turn any track + logo into a beat-synced vertical video."""

__version__ = "0.2.0"

from neondrop.analysis import Features, analyze, find_best_start
from neondrop.render import RenderOptions, render
from neondrop.styles import Style, available_styles, get_style, register

__all__ = [
    "Features",
    "RenderOptions",
    "Style",
    "analyze",
    "available_styles",
    "find_best_start",
    "get_style",
    "register",
    "render",
]
