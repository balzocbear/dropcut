"""Logo effects ("vibrations"). Every module in this folder is loaded automatically.

    from dropcut.logofx import LOGO_FX
    from dropcut.logofx.base import LogoEffect

    @LOGO_FX.register
    class MyEffect(LogoEffect):
        name = "my-effect"
        ...

Third-party packages can use the ``dropcut.logo_fx`` entry point group.
"""

from __future__ import annotations

from dropcut.logofx.base import LogoEffect, LogoState
from dropcut.registry import Registry

LOGO_FX: Registry[LogoEffect] = Registry("dropcut.logofx", "logo effect", "dropcut.logo_fx")

__all__ = ["LOGO_FX", "LogoEffect", "LogoState"]
