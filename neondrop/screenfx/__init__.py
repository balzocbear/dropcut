"""Screen effects. Every module in this folder is loaded automatically.

    from neondrop.screenfx import SCREEN_FX
    from neondrop.screenfx.base import ScreenEffect

    @SCREEN_FX.register
    class MyEffect(ScreenEffect):
        name = "my-effect"
        ...

Third-party packages can use the ``neondrop.screen_fx`` entry point group.
"""

from __future__ import annotations

from neondrop.registry import Registry
from neondrop.screenfx.base import ScreenEffect

SCREEN_FX: Registry[ScreenEffect] = Registry("neondrop.screenfx", "screen effect", "neondrop.screen_fx")

__all__ = ["SCREEN_FX", "ScreenEffect"]
