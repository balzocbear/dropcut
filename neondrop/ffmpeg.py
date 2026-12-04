"""Locate ffmpeg and explain clearly how to install it when it is missing."""

from __future__ import annotations

import os
import shutil
import subprocess

INSTALL_HELP = """\
ffmpeg was not found on your PATH. neondrop needs it to encode videos.

Install it, then open a new terminal:
  Windows : winget install --id Gyan.FFmpeg -e   (or: choco install ffmpeg)
  macOS   : brew install ffmpeg
  Linux   : sudo apt install ffmpeg   (Debian/Ubuntu)
            sudo dnf install ffmpeg   (Fedora)

Already installed somewhere else? Point neondrop to it:
  NEONDROP_FFMPEG=/path/to/ffmpeg
"""


class FFmpegNotFoundError(RuntimeError):
    """Raised when no usable ffmpeg binary can be found."""

    def __init__(self) -> None:
        super().__init__(INSTALL_HELP)


def find_ffmpeg() -> str:
    """Return the path of the ffmpeg binary, or raise FFmpegNotFoundError."""
    candidate = os.environ.get("NEONDROP_FFMPEG") or shutil.which("ffmpeg")
    if candidate and (shutil.which(candidate) or os.path.isfile(candidate)):
        return candidate
    raise FFmpegNotFoundError()


def ffmpeg_version(binary: str | None = None) -> str:
    """Return the first line of `ffmpeg -version`."""
    binary = binary or find_ffmpeg()
    out = subprocess.run([binary, "-version"], capture_output=True, text=True, check=True)
    return out.stdout.splitlines()[0] if out.stdout else "unknown"
