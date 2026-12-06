"""Screen effects. Every module in this folder is loaded automatically.

    from dropcut.screenfx import SCREEN_FX
    from dropcut.screenfx.base import ScreenEffect

    @SCREEN_FX.register
    class MyEffect(ScreenEffect):
        name = "my-effect"
        ...

Third-party packages can use the ``dropcut.screen_fx`` entry point group.
"""

from __future__ import annotations

from dropcut.registry import Registry
from dropcut.screenfx.base import ScreenEffect

SCREEN_FX: Registry[ScreenEffect] = Registry("dropcut.screenfx", "screen effect", "dropcut.screen_fx")

__all__ = ["SCREEN_FX", "ScreenEffect"]
