import shutil
import subprocess
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from neondrop.analysis import analyze
from neondrop.backgrounds.media import MediaBackground, MediaError
from neondrop.palette import parse_palette
from neondrop.render import RenderOptions, iter_frames
from neondrop.styles.base import FrameContext

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def _media_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name.startswith("neondrop-media") and t.is_alive()]


@pytest.fixture
def clip_mp4(tmp_path):
    """1 s, 10 fps, 160x120 test pattern (shorter than the 4 s render: it must loop)."""
    path = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "testsrc=size=160x120:rate=10", "-t", "1", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


@pytest.fixture
def photo_png(tmp_path):
    rng = np.random.default_rng(1)
    arr = (rng.random((90, 140, 3)) * 255).astype(np.uint8)
    arr[:, :70] //= 3  # some structure so the drift shows
    path = tmp_path / "photo.png"
    Image.fromarray(arr, "RGB").save(path)
    return path


def _render(drop_wav, logo_png, bg: Path):
    features = analyze(drop_wav, fps=10, start=6, duration=4)
    opts = RenderOptions(audio=Path(drop_wav), background=str(bg), width=180, logo=logo_png, quality="draft")
    return features, opts, list(iter_frames(opts, features))


@needs_ffmpeg
def test_video_background_loops_and_cleans_up(drop_wav, logo_png, clip_mp4):
    features, opts, frames = _render(drop_wav, logo_png, clip_mp4)
    assert len(frames) == features.n_frames == 40  # 4 s at 10 fps from a 1 s clip: it looped
    size = opts.frame_size()
    assert all(f.size == size and f.mode == "RGB" for _, f in frames)
    arrs = [np.asarray(f, dtype=np.int16) for _, f in frames]
    # the footage moves (testsrc has a moving gradient / counter)
    assert np.abs(arrs[1] - arrs[0]).mean() > 1.0
    # still alive well past the clip length
    assert np.abs(arrs[35] - arrs[34]).mean() > 0.5
    assert max(a.max() for a in arrs) > 100
    assert not _media_threads()  # ffmpeg reader and draw threads are gone


@needs_ffmpeg
def test_video_process_is_killed_on_close(drop_wav, clip_mp4):
    features = analyze(drop_wav, fps=10, start=6, duration=4)
    bg = MediaBackground((90, 160), parse_palette("neon"), features, path=clip_mp4)
    for i in range(3):
        assert bg.render(FrameContext.from_features(features, i)).size == (90, 160)
    proc = bg.reader.proc
    assert proc.poll() is None
    bg.close()
    assert proc.poll() is not None
    assert not _media_threads()


def test_image_background_drifts(drop_wav, logo_png, photo_png):
    features, opts, frames = _render(drop_wav, logo_png, photo_png)
    assert len(frames) == features.n_frames
    assert all(f.size == opts.frame_size() for _, f in frames)
    a, b = np.asarray(frames[0][1], dtype=np.int16), np.asarray(frames[-1][1], dtype=np.int16)
    assert np.abs(a - b).mean() > 1.0  # Ken Burns + beat reactions


def test_drop_reacts(drop_wav, photo_png):
    features = analyze(drop_wav, fps=10, start=6, duration=4)
    assert features.drop_times
    bg = MediaBackground((90, 160), parse_palette("neon"), features, path=photo_png)
    d = int(round(features.drop_times[0] * features.fps))
    lum = {}
    for i in range(features.n_frames):
        lum[i] = np.asarray(bg.render(FrameContext.from_features(features, i)), dtype=np.float32).mean()
    bg.close()
    assert lum[d] > lum[max(0, d - 3)] + 5  # flash on the drop


def test_missing_file(drop_wav, tmp_path):
    features = analyze(drop_wav, fps=10, start=6, duration=1)
    with pytest.raises(MediaError, match="not found"):
        MediaBackground((90, 160), parse_palette("neon"), features, path=tmp_path / "nope.mp4")


def test_corrupt_image(drop_wav, tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"this is not a png")
    features = analyze(drop_wav, fps=10, start=6, duration=1)
    with pytest.raises(ValueError, match="Could not open"):
        MediaBackground((90, 160), parse_palette("neon"), features, path=bad)


@needs_ffmpeg
def test_corrupt_video(drop_wav, tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"\x00garbage" * 200)
    features = analyze(drop_wav, fps=10, start=6, duration=1)
    with pytest.raises(ValueError, match="Could not decode"):
        MediaBackground((90, 160), parse_palette("neon"), features, path=bad)
    assert not _media_threads()


@needs_ffmpeg
def test_animated_gif_goes_through_ffmpeg(drop_wav, tmp_path):
    gif = tmp_path / "anim.gif"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "testsrc=size=64x48:rate=5", "-t", "1", str(gif)], check=True)
    features = analyze(drop_wav, fps=10, start=6, duration=2)
    bg = MediaBackground((90, 160), parse_palette("neon"), features, path=gif)
    try:
        assert bg.reader is not None and bg.still is None
        frames = [bg.render(FrameContext.from_features(features, i)) for i in range(features.n_frames)]
    finally:
        bg.close()
    assert all(f.size == (90, 160) for f in frames)
    assert not _media_threads()
