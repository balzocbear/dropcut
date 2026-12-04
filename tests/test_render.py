import json
import shutil
import subprocess

import pytest

from neondrop.cli import main
from neondrop.ffmpeg import FFmpegNotFoundError, find_ffmpeg
from neondrop.render import RenderError, RenderOptions, render

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


@needs_ffmpeg
def test_render_writes_a_playable_mp4(beat_wav, logo_png, tmp_path):
    out = tmp_path / "out.mp4"
    render(RenderOptions(audio=beat_wav, logo=logo_png, output=out, duration=2, width=180, fps=15))
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "json", str(out)],
        capture_output=True, text=True, check=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (180, 320)
    assert any(s["codec_type"] == "audio" for s in streams)


def test_duration_limits(beat_wav):
    with pytest.raises(RenderError, match="Duration"):
        render(RenderOptions(audio=beat_wav, duration=120))


def test_missing_ffmpeg_message(monkeypatch):
    monkeypatch.setenv("NEONDROP_FFMPEG", "")
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(FFmpegNotFoundError, match="winget install"):
        find_ffmpeg()


@needs_ffmpeg
def test_cli_render_and_config(beat_wav, logo_png, tmp_path):
    cfg = tmp_path / "cfg.toml"
    cfg.write_text(f'[render]\naudio = "{beat_wav.name}"\nlogo = "{logo_png.name}"\nstyle = "glitch"\n'
                   'duration = 1.5\nwidth = 160\npalette = "acid"\n', encoding="utf-8")
    out = tmp_path / "cli.mp4"
    assert main(["render", "-c", str(cfg), "-o", str(out), "-q"]) == 0
    assert out.stat().st_size > 1000


def test_cli_reports_errors(tmp_path, capsys):
    assert main(["render", str(tmp_path / "missing.mp3"), "-q"]) == 1
    assert "not found" in capsys.readouterr().err
