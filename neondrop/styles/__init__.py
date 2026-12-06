"""Style registry.

Built-in styles live in this package. Third-party packages can add styles
through the ``neondrop.styles`` entry point group, for example in their
pyproject.toml::

    [project.entry-points."neondrop.styles"]
    my-style = "my_package.my_module:MyStyle"
"""

from __future__ import annotations

import importlib
import warnings
from importlib.metadata import entry_points

from neondrop.styles.base import FrameContext, LogoTransform, Style

_REGISTRY: dict[str, type[Style]] = {}
_BUILTINS = ["neon_pulse", "shockwave", "laser_storm", "particle_burst", "glitch", "smoke_club",
             "hyperdrive", "synthwave", "thunderstrike", "vortex", "kaleidoscope", "supernova", "none"]
_loaded = False


def _key(name: str) -> str:
    return name.strip().lower().replace("_", "-").replace(" ", "-")


def register(cls: type[Style]) -> type[Style]:
    """Class decorator that makes a style available by its ``name``."""
    if not cls.name:
        raise ValueError(f"{cls.__name__} needs a `name` attribute")
    _REGISTRY[_key(cls.name)] = cls
    return cls


def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    for module in _BUILTINS:
        importlib.import_module(f"neondrop.styles.{module}")
    for ep in entry_points(group="neondrop.styles"):
        try:
            cls = ep.load()
            if _key(cls.name) not in _REGISTRY:
                register(cls)
        except Exception as exc:  # a broken plugin must not break neondrop
            warnings.warn(f"Could not load style plugin {ep.name!r}: {exc}", stacklevel=2)


def available_styles() -> dict[str, type[Style]]:
    _load()
    return dict(_REGISTRY)


def get_style(name: str) -> type[Style]:
    styles = available_styles()
    key = _key(name)
    if key not in styles:
        raise KeyError(f"Unknown style {name!r}. Available: {', '.join(styles)}")
    return styles[key]


__all__ = ["FrameContext", "LogoTransform", "Style", "available_styles", "get_style", "register"]
