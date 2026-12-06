import io
import shutil
import subprocess
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from neondrop.analysis import analyze
from neondrop.overlay import Overlay
from neondrop.render import RenderError, RenderOptions, iter_frames
from neondrop.stickers import MAX_STICKERS, StickerError, Stickers, find_sticker_files
from neondrop.styles.base import FrameContext
from neondrop.web import app as web_app
from neondrop.web.app import create_app

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def ctx(**kw) -> FrameContext:
    base = dict(index=0, t=0.0, dt=1 / 30, energy=0.5, bass=0.5, mid=0.3, high=0.2,
                spectrum=np.zeros(16), kick=0.0, onset=False, drop=0.0, is_drop=False,
                hype=0.5, beat_phase=0.0, tempo=128.0)
    base.update(kw)
    return FrameContext(**base)


def _star(path: Path, color=(255, 200, 0)) -> Path:
    img = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((20, 20, 60, 60), fill=color + (255,))
    img.save(path)
    return path


@pytest.fixture
def sticker_dir(tmp_path):
    d = tmp_path / "stickers"
    d.mkdir()
    _star(d / "a.png")
    _star(d / "b.png", (0, 255, 255))
    (d / "notes.txt").write_text("ignored")
    return d


@pytest.fixture
def sparks_png(tmp_path):
    """Overlay on black: white dots."""
    img = Image.new("RGB", (90, 160), (0, 0, 0))
    ImageDraw.Draw(img).rectangle((30, 60, 60, 100), fill=(255, 255, 255))
    path = tmp_path / "sparks.png"
    img.save(path)
    return path


@pytest.fixture
def frame_png(tmp_path):
    img = Image.new("RGBA", (90, 160), (0, 0, 0, 0))
    ImageDraw.Draw(img).rectangle((0, 0, 89, 20), fill=(255, 0, 0, 255))
    path = tmp_path / "frame.png"
    img.save(path)
    return path


# ---------------------------------------------------------------- stickers

def test_find_sticker_files(sticker_dir, tmp_path):
    files = find_sticker_files(sticker_dir)
    assert [f.name for f in files] == ["a.png", "b.png"]
    one = find_sticker_files(str(sticker_dir / "a.png"))
    assert [f.name for f in one] == ["a.png"]
    both = find_sticker_files(f"{sticker_dir / 'a.png'}, {sticker_dir / 'b.png'}")
    assert len(both) == 2
    with pytest.raises(StickerError, match="not found"):
        find_sticker_files(tmp_path / "nope")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(StickerError, match="No sticker"):
        find_sticker_files(empty)


def _stickers(sticker_dir, features=None, **kw):
    return Stickers(sticker_dir, (180, 320), features, seed=1, **kw)


def test_stickers_burst_on_drop_and_fade(sticker_dir):
    s = _stickers(sticker_dir)
    frame = Image.new("RGB", (180, 320), (0, 0, 0))
    s.draw(ctx(), frame)
    assert s.live == [] and np.asarray(frame).max() == 0  # quiet frame: nothing
    s.draw(ctx(is_drop=True, drop=1.0), frame)
    assert len(s.live) == 16
    for i in range(10):
        frame = s.draw(ctx(index=i + 2), Image.new("RGB", (180, 320), (0, 0, 0)))
    assert np.asarray(frame).max() > 100  # stickers are visible
    for i in range(80):  # ~2.7 s later every sticker has faded away
        s.draw(ctx(index=i + 20), Image.new("RGB", (180, 320), (0, 0, 0)))
    assert s.live == []


def test_stickers_spawn_on_kicks_and_cap(sticker_dir):
    s = _stickers(sticker_dir, amount=3.0)
    frame = Image.new("RGB", (180, 320))
    s.draw(ctx(onset=True, kick=1.0), frame)
    assert 1 <= len(s.live) <= 12
    for _ in range(10):
        s.draw(ctx(is_drop=True), frame)
    assert len(s.live) <= MAX_STICKERS


def test_stickers_amount_zero_draws_nothing(sticker_dir):
    s = _stickers(sticker_dir, amount=0)
    frame = Image.new("RGB", (180, 320))
    s.draw(ctx(is_drop=True), frame)
    assert s.live == [] and np.asarray(frame).max() == 0


def test_bad_sticker_file(tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a png")
    with pytest.raises(StickerError, match="Could not open"):
        Stickers(bad, (180, 320), None)


# ---------------------------------------------------------------- overlay

def test_overlay_screen_brightens_with_the_bass(sparks_png):
    ov = Overlay(sparks_png, (90, 160), fps=30)
    assert ov.blend == "screen"
    img = ov.next_frame()
    base = Image.new("RGB", (90, 160), (40, 40, 40))
    quiet = np.asarray(ov.apply(ctx(bass=0.0, kick=0.0), base.copy(), img), dtype=int)
    loud = np.asarray(ov.apply(ctx(bass=1.0, kick=1.0, drop=1.0), base.copy(), img), dtype=int)
    assert quiet[80, 45].mean() > 40 and loud[80, 45].mean() > quiet[80, 45].mean()
    assert quiet[5, 5].mean() == pytest.approx(40, abs=2)  # black part is transparent
    assert ov.strength(ctx(bass=1, kick=1, drop=1)) <= 1.0
    ov.close()


def test_overlay_alpha_uses_transparency(frame_png):
    ov = Overlay(frame_png, (90, 160), fps=30, opacity=1.0)
    assert ov.blend == "alpha"
    out = np.asarray(ov.apply(ctx(kick=1.0, drop=1.0), Image.new("RGB", (90, 160), (0, 0, 255)),
                              ov.next_frame()))
    assert out[5, 45, 0] > 200  # red bar on top
    assert out[120, 45, 2] > 200 and out[120, 45, 0] < 20  # transparent part shows the frame


def test_overlay_missing_file(tmp_path):
    with pytest.raises(Exception):
        Overlay(tmp_path / "nope.png", (90, 160), fps=30)


@needs_ffmpeg
def test_overlay_video_and_stickers_in_render(drop_wav, logo_png, sticker_dir, tmp_path):
    clip = tmp_path / "sparks.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "testsrc=size=90x160:rate=10", "-t", "1", "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    features = analyze(drop_wav, fps=10, start=6, duration=3)
    opts = RenderOptions(audio=Path(drop_wav), logo=logo_png, width=180, quality="draft",
                         overlay=clip, stickers=str(sticker_dir))
    plain = RenderOptions(audio=Path(drop_wav), logo=logo_png, width=180, quality="draft")
    frames = [f for _, f in iter_frames(opts, features)]
    ref = [f for _, f in iter_frames(plain, features)]
    assert len(frames) == features.n_frames
    diff = np.mean([np.abs(np.asarray(a, int) - np.asarray(b, int)).mean() for a, b in zip(frames, ref)])
    assert diff > 2
    alive = [t for t in threading.enumerate() if t.name.startswith("neondrop-media") and t.is_alive()]
    assert alive == []


def test_render_rejects_bad_stickers(drop_wav, logo_png, tmp_path):
    features = analyze(drop_wav, fps=10, start=6, duration=1)
    opts = RenderOptions(audio=Path(drop_wav), logo=logo_png, width=180, quality="draft",
                         stickers=str(tmp_path / "missing"))
    with pytest.raises(RenderError):
        list(iter_frames(opts, features))


# ---------------------------------------------------------------- web

@pytest.fixture
def captured(monkeypatch):
    calls = []
    done = threading.Event()

    def fake_render(opts, progress=None, log=None):
        calls.append(opts)
        done.set()
        return opts.output

    monkeypatch.setattr(web_app, "render", fake_render)
    return calls, done


def test_web_overlay_and_sticker_uploads(tmp_path, beat_wav, captured, sticker_dir):
    calls, done = captured
    client = create_app(tmp_path).test_client()
    data = {"audio": (open(beat_wav, "rb"), "beat.wav"), "start": "0",
            "overlay_file": (io.BytesIO(b"fake mov"), "Dust.MOV"), "overlay_opacity": "0.5",
            "stickers": [(open(sticker_dir / "a.png", "rb"), "a.png"),
                         (open(sticker_dir / "b.png", "rb"), "b.png")],
            "sticker_amount": "2"}
    res = client.post("/api/render", data=data, content_type="multipart/form-data")
    assert res.status_code == 200, res.get_json()
    assert done.wait(5)
    opts = calls[0]
    assert Path(opts.overlay).is_file() and Path(opts.overlay).suffix == ".mov"
    assert opts.overlay_opacity == 0.5 and opts.sticker_amount == 2
    assert len(list(Path(opts.stickers).glob("*.png"))) == 2


@pytest.mark.parametrize("extra,needle", [
    ({"overlay_file": (io.BytesIO(b"x"), "x.exe")}, "verlay"),
    ({"stickers": (io.BytesIO(b"x"), "x.exe")}, "ticker"),
    ({"overlay_opacity": "3"}, "between"),
    ({"sticker_amount": "9"}, "between"),
])
def test_web_rejects_bad_overlay_and_stickers(tmp_path, beat_wav, captured, extra, needle):
    client = create_app(tmp_path).test_client()
    data = {"audio": (open(beat_wav, "rb"), "beat.wav"), "start": "0", **extra}
    res = client.post("/api/render", data=data, content_type="multipart/form-data")
    assert res.status_code == 400
    assert needle in res.get_json()["error"]
    assert captured[0] == []
