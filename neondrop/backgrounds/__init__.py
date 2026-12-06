"""Background themes. Every module in this folder is loaded automatically.

Add one with::

    from neondrop.backgrounds import BACKGROUNDS
    from neondrop.backgrounds.base import Background

    @BACKGROUNDS.register
    class MyBackground(Background):
        name = "my-background"
        ...

Third-party packages can use the ``neondrop.backgrounds`` entry point group.
A path to an image or a video file is also accepted as a background (see media.py).
"""

from __future__ import annotations

from neondrop.backgrounds.base import Background
from neondrop.registry import Registry

BACKGROUNDS: Registry[Background] = Registry("neondrop.backgrounds", "background", "neondrop.backgrounds")

__all__ = ["BACKGROUNDS", "Background"]
