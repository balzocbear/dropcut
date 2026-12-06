"""Background themes. Every module in this folder is loaded automatically.

Add one with::

    from dropcut.backgrounds import BACKGROUNDS
    from dropcut.backgrounds.base import Background

    @BACKGROUNDS.register
    class MyBackground(Background):
        name = "my-background"
        ...

Third-party packages can use the ``dropcut.backgrounds`` entry point group.
A path to an image or a video file is also accepted as a background (see media.py).
"""

from __future__ import annotations

from dropcut.backgrounds.base import Background
from dropcut.registry import Registry

BACKGROUNDS: Registry[Background] = Registry("dropcut.backgrounds", "background", "dropcut.backgrounds")

__all__ = ["BACKGROUNDS", "Background"]
