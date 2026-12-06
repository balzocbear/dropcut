"""Logo effects ("vibrations"). Every module in this folder is loaded automatically.

    from neondrop.logofx import LOGO_FX
    from neondrop.logofx.base import LogoEffect

    @LOGO_FX.register
    class MyEffect(LogoEffect):
        name = "my-effect"
        ...

Third-party packages can use the ``neondrop.logo_fx`` entry point group.
"""

from __future__ import annotations

from neondrop.logofx.base import LogoEffect, LogoState
from neondrop.registry import Registry

LOGO_FX: Registry[LogoEffect] = Registry("neondrop.logofx", "logo effect", "neondrop.logo_fx")

__all__ = ["LOGO_FX", "LogoEffect", "LogoState"]
