import io
import time

from neondrop.web.app import create_app


def test_index_lists_styles(tmp_path):
    client = create_app(tmp_path).test_client()
    html = client.get("/").get_data(as_text=True)
    assert "Neon Pulse" in html and "Smoke Club" in html


def test_rejects_bad_uploads(tmp_path):
    client = create_app(tmp_path).test_client()
    assert client.post("/api/render", data={}).status_code == 400
    bad = {"audio": (io.BytesIO(b"x"), "song.txt")}
    assert client.post("/api/render", data=bad, content_type="multipart/form-data").status_code == 400


def test_preview_job_completes(tmp_path, beat_wav):
    client = create_app(tmp_path).test_client()
    data = {"audio": (open(beat_wav, "rb"), "beat.wav"), "style": "shockwave",
            "colors": ["#ff0000", "#00ffff"], "preview": "1", "start": "0"}
    res = client.post("/api/render", data=data, content_type="multipart/form-data")
    job = res.get_json()["job"]
    for _ in range(120):
        status = client.get(f"/api/jobs/{job}").get_json()
        if status["status"] in ("done", "error"):
            break
        time.sleep(0.5)
    assert status["status"] == "done", status["message"]
    assert client.get(status["video"]).status_code == 200


# --------------------------------------------------------------------------- #
# v2: backgrounds, logo effects, screen effects, quality
# --------------------------------------------------------------------------- #

import threading

import pytest

from neondrop.backgrounds import BACKGROUNDS
from neondrop.logofx import LOGO_FX
from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx.base import ScreenEffect
from neondrop.web import app as web_app


class _TestFx(ScreenEffect):
    name = "test-flash"
    title = "Test flash"
    description = "Only exists in the tests."


@pytest.fixture
def test_fx(monkeypatch):
    SCREEN_FX.available()  # load the real plugins first
    monkeypatch.setitem(SCREEN_FX._items, "test-flash", _TestFx)
    return "test-flash"


@pytest.fixture
def captured(monkeypatch):
    """Replace the renderer: record the RenderOptions instead of drawing a video."""
    calls = []
    done = threading.Event()

    def fake_render(opts, progress=None, log=None):
        calls.append(opts)
        done.set()
        return opts.output

    monkeypatch.setattr(web_app, "render", fake_render)
    return calls, done


def _form(beat_wav, **extra):
    data = {"audio": (open(beat_wav, "rb"), "beat.wav"), "start": "0"}
    data.update(extra)
    return data


def test_options_lists_registries(tmp_path, test_fx):
    client = create_app(tmp_path).test_client()
    res = client.get("/api/options")
    assert res.status_code == 200
    opts = res.get_json()
    for key in ("backgrounds", "styles", "logo_fx", "fx", "palettes", "qualities", "defaults", "limits"):
        assert key in opts
    logo_keys = [x["key"] for x in opts["logo_fx"]]
    assert "pulse" in logo_keys
    assert set(logo_keys) == set(LOGO_FX.available())
    assert {x["key"] for x in opts["backgrounds"]} == set(BACKGROUNDS.available())
    assert test_fx in [x["key"] for x in opts["fx"]]
    for item in opts["logo_fx"] + opts["fx"] + opts["styles"] + opts["backgrounds"]:
        assert item["title"] and "description" in item
    for bg in opts["backgrounds"]:
        assert isinstance(bg["default_logo_fx"], list) and isinstance(bg["default_fx"], list)
    assert "neon-pulse" in [s["key"] for s in opts["styles"]]
    quality_keys = [q["key"] for q in opts["qualities"]]
    assert {"draft", "high", "ultra"} <= set(quality_keys)
    assert [q["key"] for q in opts["qualities"] if q["default"]] == ["high"]
    assert "neon" in opts["palettes"]
    assert ".mp4" in opts["limits"]["background_ext"]


def test_index_embeds_v2_options(tmp_path):
    html = create_app(tmp_path).test_client().get("/").get_data(as_text=True)
    assert "Background" in html and "Logo vibration" in html and "Wow effects" in html
    assert "Pulse" in html


@pytest.mark.parametrize("field,value,needle", [
    ("logo_fx", "pulse,does-not-exist", "does-not-exist"),
    ("fx", "nope-fx", "nope-fx"),
    ("background", "no-such-theme", "no-such-theme"),
    ("style", "no-such-style", "no-such-style"),
    ("quality", "insane", "insane"),
    ("logo_fx_intensity", "5", "between"),
    ("fx_intensity", "abc", "number"),
    ("background", "upload", "background"),
])
def test_rejects_bad_options(tmp_path, beat_wav, captured, field, value, needle):
    client = create_app(tmp_path).test_client()
    res = client.post("/api/render", data=_form(beat_wav, **{field: value}), content_type="multipart/form-data")
    assert res.status_code == 400
    assert needle in res.get_json()["error"]
    assert captured[0] == []


def test_rejects_bad_background_file(tmp_path, beat_wav, captured):
    client = create_app(tmp_path).test_client()
    data = _form(beat_wav, background_file=(io.BytesIO(b"x"), "bg.exe"))
    res = client.post("/api/render", data=data, content_type="multipart/form-data")
    assert res.status_code == 400 and "Background" in res.get_json()["error"]


def test_render_with_uploaded_background_and_effects(tmp_path, beat_wav, logo_png, captured, test_fx):
    calls, done = captured
    client = create_app(tmp_path).test_client()
    data = _form(beat_wav, logo=(open(logo_png, "rb"), "logo.png"),
                 background="upload", background_file=(io.BytesIO(b"fake mp4 bytes"), "My Clip.MP4"),
                 style="none", logo_fx="pulse", logo_fx_intensity="1.5",
                 fx=test_fx, fx_intensity="0.5", quality="ultra", duration="20",
                 colors=["#ff0000", "#00ffff"])
    res = client.post("/api/render", data=data, content_type="multipart/form-data")
    assert res.status_code == 200, res.get_json()
    job = res.get_json()["job"]
    assert done.wait(5)
    opts = calls[0]
    bg = web_app.Path(opts.background)
    assert bg.is_file() and bg.suffix == ".mp4" and bg.read_bytes() == b"fake mp4 bytes"
    assert bg.parent == tmp_path.resolve() / "uploads" / job
    assert opts.style == "none"
    assert opts.logo_fx == ["pulse"] and opts.logo_fx_intensity == 1.5
    assert opts.fx == [test_fx] and opts.fx_intensity == 0.5
    assert opts.quality == "ultra" and opts.width == 1080 and opts.duration == 20
    assert opts.palette == ["#ff0000", "#00ffff"] and opts.start == 0
    assert opts.logo is not None and opts.logo.is_file()
    for _ in range(50):
        status = client.get(f"/api/jobs/{job}").get_json()
        if status["status"] == "done":
            break
        time.sleep(0.05)
    assert status["status"] == "done"


def test_preview_forces_draft_and_defaults(tmp_path, beat_wav, captured):
    calls, done = captured
    client = create_app(tmp_path).test_client()
    res = client.post("/api/render", data=_form(beat_wav, preview="1", quality="ultra"),
                      content_type="multipart/form-data")
    assert res.status_code == 200
    assert done.wait(5)
    opts = calls[0]
    assert opts.quality == "draft" and opts.width == 540 and opts.duration == 3.0
    assert opts.background == "auto" and opts.style == "auto"
    assert opts.logo_fx == "auto" and opts.fx == "auto"


def test_effect_none_means_empty_list(tmp_path, beat_wav, captured):
    calls, done = captured
    client = create_app(tmp_path).test_client()
    res = client.post("/api/render", data=_form(beat_wav, logo_fx="none", fx="none", background="classic"),
                      content_type="multipart/form-data")
    assert res.status_code == 200
    assert done.wait(5)
    assert calls[0].logo_fx == [] and calls[0].fx == [] and calls[0].background == "auto"
    assert calls[0].quality == "high"
