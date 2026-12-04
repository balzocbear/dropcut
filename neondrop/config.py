"""Load render settings from a TOML file (see examples/config.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import fields
from pathlib import Path

from neondrop.render import RenderOptions

PATH_KEYS = {"audio", "logo", "output"}


class ConfigError(ValueError):
    pass


def load_config(path: str | Path) -> dict:
    """Read a TOML config and return a dict of RenderOptions fields.

    Relative paths inside the file are resolved against the file's folder,
    so a config and its assets can be moved around together.
    """
    path = Path(path)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Config file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {path}: {exc}") from exc
    data = data.get("render", data)
    valid = {f.name for f in fields(RenderOptions)}
    unknown = set(data) - valid
    if unknown:
        raise ConfigError(f"Unknown option(s) in {path.name}: {', '.join(sorted(unknown))}")
    for key in PATH_KEYS & set(data):
        p = Path(data[key]).expanduser()
        data[key] = p if p.is_absolute() else (path.parent / p)
    return data
