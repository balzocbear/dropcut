"""dropcut: turn any track + logo into a beat-synced vertical video."""

__version__ = "0.3.0"

from dropcut.analysis import Features, analyze, find_best_start
from dropcut.render import RenderOptions, render
from dropcut.styles import Style, available_styles, get_style, register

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
