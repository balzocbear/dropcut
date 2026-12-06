"""Tiny local web UI: drag and drop a track + logo, pick a background and effects, render, download."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from flask import Flask, abort, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from neondrop.palette import PRESETS, PaletteError, parse_palette, rgb_to_hex
from neondrop.registry import normalize
from neondrop.render import ASPECTS, MAX_DURATION, MIN_DURATION, QUALITIES, RenderOptions, render
from neondrop.styles import available_styles

AUDIO_EXT = {".mp3", ".wav", ".flac", ".ogg", ".m4a"}
LOGO_EXT = {".png"}
BACKGROUND_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mov", ".webm"}
STICKER_EXT = {".png", ".webp", ".gif"}
MAX_STICKER_FILES = 30
MAX_UPLOAD_MB = 80  # per file
MAX_REQUEST_MB = MAX_UPLOAD_MB * 3  # track + logo + background video in one request
INTENSITY_RANGE = (0.0, 2.0)
PREVIEW_SECONDS = 3.0
PREVIEW_WIDTH = 540

# Friendly names for the render qualities; unknown future qualities get a generic label.
QUALITY_INFO = {
    "draft": ("Draft (fast)", "Quick render to test ideas. No anti-aliasing or color grade."),
    "high": ("High", "Smooth edges + cinematic color grade, 30 fps. Best for TikTok."),
    "ultra": ("Ultra 60 fps", "Sharpest edges, 60 fps. Slower: expect 3 to 4x the High render time."),
}
DEFAULT_QUALITY = "high"


@dataclass
class Job:
    id: str
    status: str = "queued"  # queued | running | done | error
    progress: float = 0.0
    message: str = "Waiting for a free slot..."
    video: str | None = None
    log: list[str] = field(default_factory=list)


class BadRequest(ValueError):
    """A user mistake: returned to the UI as a 400 with this message."""


# --------------------------------------------------------------------------- #
# registries (read at request time: plugins can be added while the app runs)
# --------------------------------------------------------------------------- #


def _registry(kind: str) -> dict[str, Any]:
    try:
        if kind == "backgrounds":
            from neondrop.backgrounds import BACKGROUNDS as reg
        elif kind == "logo_fx":
            from neondrop.logofx import LOGO_FX as reg
        else:
            from neondrop.screenfx import SCREEN_FX as reg
        return reg.available()
    except Exception:  # a broken plugin folder must not take the whole UI down
        return {}


def _describe(key: str, cls: Any) -> dict[str, Any]:
    return {"key": key, "title": getattr(cls, "title", "") or key.replace("-", " ").title(),
            "description": getattr(cls, "description", "") or ""}


def list_options() -> dict[str, Any]:
    backgrounds = []
    for key, cls in _registry("backgrounds").items():
        item = _describe(key, cls)
        item["default_logo_fx"] = list(getattr(cls, "default_logo_fx", ()) or ())
        item["default_fx"] = list(getattr(cls, "default_fx", ()) or ())
        backgrounds.append(item)
    qualities = []
    for key, q in QUALITIES.items():
        title, desc = QUALITY_INFO.get(key, (key.title(), ""))
        qualities.append({"key": key, "title": title, "description": desc, "fps": q.fps,
                          "default": key == DEFAULT_QUALITY})
    return {
        "backgrounds": backgrounds,
        "styles": [_describe(k, c) for k, c in available_styles().items()],
        "logo_fx": [_describe(k, c) for k, c in _registry("logo_fx").items()],
        "fx": [_describe(k, c) for k, c in _registry("fx").items()],
        "palettes": {k: [rgb_to_hex(c) for c in parse_palette(k)] for k in PRESETS},
        "qualities": qualities,
        "aspects": list(ASPECTS),
        "defaults": {
            "background": "auto", "style": "auto", "logo_fx": "auto", "fx": "auto",
            "logo_fx_intensity": 1.0, "fx_intensity": 1.0, "quality": DEFAULT_QUALITY,
            "palette": "neon", "duration": 15, "start": "auto", "aspect": "9:16",
            "classic_style": "neon-pulse", "classic_logo_fx": ["pulse"], "classic_fx": [],
        },
        "limits": {
            "duration": [MIN_DURATION, MAX_DURATION], "intensity": list(INTENSITY_RANGE),
            "max_upload_mb": MAX_UPLOAD_MB, "background_ext": sorted(BACKGROUND_EXT),
            "audio_ext": sorted(AUDIO_EXT), "logo_ext": sorted(LOGO_EXT),
            "sticker_ext": sorted(STICKER_EXT), "max_sticker_files": MAX_STICKER_FILES,
        },
    }


# --------------------------------------------------------------------------- #
# form parsing
# --------------------------------------------------------------------------- #


def _names(form, key: str, kind: str, label: str) -> str | list[str]:
    """'auto', or a validated list of effect names ([] = none). Accepts repeated fields or 'a,b'."""
    raw = [v for v in form.getlist(key) if v is not None]
    parts = [normalize(p) for v in raw for p in str(v).split(",") if p.strip()]
    if not raw or parts == ["auto"]:
        return "auto"
    if parts in ([], ["none"], ["off"]):
        return []
    known = _registry(kind)
    unknown = [p for p in parts if p not in known]
    if unknown:
        avail = ", ".join(known) or "none installed"
        raise BadRequest(f"Unknown {label} {unknown[0]!r}. Available: {avail}")
    return list(dict.fromkeys(parts))  # drop duplicates, keep order


def _float(form, key: str, default: float, lo: float, hi: float, label: str) -> float:
    raw = form.get(key, "")
    if raw in ("", None):
        return default
    try:
        value = float(raw)
    except ValueError:
        raise BadRequest(f"{label} must be a number, got {raw!r}") from None
    if not lo <= value <= hi:
        raise BadRequest(f"{label} must be between {lo:g} and {hi:g}")
    return value


def _file_size_mb(storage) -> float:
    stream = storage.stream
    try:
        pos = stream.tell()
        stream.seek(0, 2)
        size = stream.tell()
        stream.seek(pos)
    except (AttributeError, OSError):
        return 0.0
    return size / (1024 * 1024)


def parse_form(form, files) -> dict[str, Any]:
    """Validate everything before touching the disk. Returns the uploads plus the RenderOptions
    keyword arguments (minus paths); raises BadRequest with a message for the user."""
    audio = files.get("audio")
    if not audio or not audio.filename:
        raise BadRequest("Please add an audio file.")
    if Path(audio.filename).suffix.lower() not in AUDIO_EXT:
        raise BadRequest(f"Audio must be one of: {', '.join(sorted(AUDIO_EXT))}")
    logo = files.get("logo")
    if logo and logo.filename and Path(logo.filename).suffix.lower() not in LOGO_EXT:
        raise BadRequest("The logo must be a PNG (ideally with a transparent background).")
    for f, label in ((audio, "audio"), (logo, "logo")):
        if f and f.filename and _file_size_mb(f) > MAX_UPLOAD_MB:
            raise BadRequest(f"The {label} file is too large (max {MAX_UPLOAD_MB} MB).")

    # background: uploaded file > theme name > classic ("auto" / "none" = the style's own backdrop)
    bg_file = files.get("background_file")
    if bg_file is not None and not bg_file.filename:
        bg_file = None
    background = normalize(form.get("background", "auto") or "auto")
    if bg_file is not None:
        if Path(bg_file.filename).suffix.lower() not in BACKGROUND_EXT:
            raise BadRequest(f"Background must be an image or video: {', '.join(sorted(BACKGROUND_EXT))}")
        if _file_size_mb(bg_file) > MAX_UPLOAD_MB:
            raise BadRequest(f"The background file is too large (max {MAX_UPLOAD_MB} MB).")
        background = "upload"
    elif background == "upload":
        raise BadRequest("Please add your background image or video (or pick a theme).")
    elif background in ("", "classic"):
        background = "auto"
    elif background not in ("auto", "none"):
        themes = _registry("backgrounds")
        if background not in themes:
            raise BadRequest(f"Unknown background {background!r}. Available: {', '.join(themes) or 'none installed'}"
                             " (or upload your own image / video)")

    # overlay (one image / video on top) and stickers (several PNGs bursting on the beat)
    overlay_file = files.get("overlay_file")
    if overlay_file is not None and not overlay_file.filename:
        overlay_file = None
    if overlay_file is not None:
        if Path(overlay_file.filename).suffix.lower() not in BACKGROUND_EXT:
            raise BadRequest(f"The overlay must be an image or video: {', '.join(sorted(BACKGROUND_EXT))}")
        if _file_size_mb(overlay_file) > MAX_UPLOAD_MB:
            raise BadRequest(f"The overlay file is too large (max {MAX_UPLOAD_MB} MB).")
    sticker_files = [f for f in files.getlist("stickers") if f and f.filename]
    if len(sticker_files) > MAX_STICKER_FILES:
        raise BadRequest(f"Too many stickers (max {MAX_STICKER_FILES}).")
    for f in sticker_files:
        if Path(f.filename).suffix.lower() not in STICKER_EXT:
            raise BadRequest(f"Stickers must be images: {', '.join(sorted(STICKER_EXT))}")
        if _file_size_mb(f) > 10:
            raise BadRequest(f"Sticker {f.filename!r} is too large (max 10 MB).")

    style = normalize(form.get("style", "auto") or "auto")
    styles = available_styles()
    if style != "auto" and style not in styles:
        raise BadRequest(f"Unknown style {style!r}. Available: {', '.join(styles)}")

    colors: str | list[str] = [c for c in form.getlist("colors") if c] or (form.get("palette") or "neon")
    try:
        parse_palette(colors)
    except PaletteError as exc:
        raise BadRequest(str(exc)) from None

    lo_i, hi_i = INTENSITY_RANGE
    preview = form.get("preview") == "1"
    quality = (form.get("quality") or DEFAULT_QUALITY).strip().lower()
    if quality not in QUALITIES:
        raise BadRequest(f"Unknown quality {quality!r}. Use one of: {', '.join(QUALITIES)}")
    aspect = form.get("aspect", "9:16") or "9:16"
    if aspect not in ASPECTS:
        raise BadRequest(f"Unknown format {aspect!r}. Use one of: {', '.join(ASPECTS)}")
    start: float | str = (form.get("start", "auto") or "auto").strip().lower()
    if start != "auto":
        try:
            start = float(start)
        except ValueError:
            raise BadRequest(f"Start must be a number of seconds or 'auto', got {start!r}") from None
        if start < 0:
            raise BadRequest("Start can't be negative.")

    return {
        "audio": audio, "logo": logo if logo and logo.filename else None, "background_file": bg_file,
        "overlay_file": overlay_file, "sticker_files": sticker_files,
        "preview": preview,
        "options": {
            "overlay_opacity": _float(form, "overlay_opacity", 0.8, 0.0, 1.0, "Overlay opacity"),
            "sticker_amount": _float(form, "sticker_amount", 1.0, 0.0, 3.0, "Sticker amount"),
            "style": style,
            "background": background,
            "logo_fx": _names(form, "logo_fx", "logo_fx", "logo effect"),
            "logo_fx_intensity": _float(form, "logo_fx_intensity", 1.0, lo_i, hi_i, "Logo effect intensity"),
            "fx": _names(form, "fx", "fx", "screen effect"),
            "fx_intensity": _float(form, "fx_intensity", 1.0, lo_i, hi_i, "Screen effect intensity"),
            "palette": colors,
            "duration": PREVIEW_SECONDS if preview else _float(form, "duration", 15.0, MIN_DURATION, MAX_DURATION,
                                                               "Duration"),
            "start": start,
            "aspect": aspect,
            "width": PREVIEW_WIDTH if preview else 1080,
            "quality": "draft" if preview else quality,
        },
    }


# --------------------------------------------------------------------------- #
# app
# --------------------------------------------------------------------------- #


def create_app(output_dir: Path | str = "outputs/web") -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_MB * 1024 * 1024
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs: dict[str, Job] = {}
    render_slot = threading.Semaphore(1)  # one render at a time keeps the machine responsive

    def run_job(job: Job, opts: RenderOptions) -> None:
        with render_slot:
            job.status, job.message = "running", "Analyzing audio..."

            def on_progress(done: int, total: int) -> None:
                job.progress = done / total
                job.message = f"Rendering frame {done}/{total}"

            def on_log(msg: str) -> None:
                job.log.append(msg)
                if job.progress == 0:
                    job.message = msg

            try:
                render(opts, progress=on_progress, log=on_log)
                job.status, job.progress, job.message = "done", 1.0, "Done!"
                job.video = Path(opts.output).name
            except Exception as exc:  # report every failure to the UI
                job.status, job.message = "error", str(exc)

    @app.get("/")
    def index():
        return render_template("index.html", options=list_options())

    @app.get("/api/options")
    def options():
        return jsonify(list_options())

    @app.post("/api/render")
    def start_render():
        try:
            parsed = parse_form(request.form, request.files)
        except BadRequest as exc:
            return jsonify(error=str(exc)), 400
        kw = parsed["options"]

        job_id = uuid.uuid4().hex[:12]
        job_dir = out_dir / "uploads" / job_id
        job_dir.mkdir(parents=True)
        audio = parsed["audio"]
        audio_path = job_dir / ("audio" + Path(secure_filename(audio.filename) or "a.mp3").suffix.lower())
        audio.save(audio_path)
        logo_path = None
        if parsed["logo"] is not None:
            logo_path = job_dir / "logo.png"
            parsed["logo"].save(logo_path)
        label = kw["background"] if kw["background"] not in ("auto", "none") else kw["style"]
        if parsed["background_file"] is not None:
            bg_path = job_dir / ("background" + Path(parsed["background_file"].filename).suffix.lower())
            parsed["background_file"].save(bg_path)
            kw["background"] = str(bg_path)
            label = "custom"
        label = secure_filename(label if label != "auto" else "neon-pulse") or "video"
        if parsed["overlay_file"] is not None:
            ov_path = job_dir / ("overlay" + Path(parsed["overlay_file"].filename).suffix.lower())
            parsed["overlay_file"].save(ov_path)
            kw["overlay"] = str(ov_path)
        if parsed["sticker_files"]:
            st_dir = job_dir / "stickers"
            st_dir.mkdir()
            for k, f in enumerate(parsed["sticker_files"]):
                f.save(st_dir / f"sticker{k:02d}{Path(f.filename).suffix.lower()}")
            kw["stickers"] = str(st_dir)

        opts = RenderOptions(
            audio=audio_path,
            logo=logo_path,
            output=out_dir / f"{job_id}-{label}{'-preview' if parsed['preview'] else ''}.mp4",
            **kw,
        )
        job = Job(job_id)
        jobs[job_id] = job
        threading.Thread(target=run_job, args=(job, opts), daemon=True).start()
        return jsonify(job=job_id)

    @app.get("/api/jobs/<job_id>")
    def job_status(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            abort(404)
        return jsonify(status=job.status, progress=round(job.progress, 3), message=job.message,
                       video=f"/outputs/{job.video}" if job.video else None)

    @app.get("/outputs/<path:name>")
    def outputs(name: str):
        return send_from_directory(out_dir, name)

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error=f"Files too large (max {MAX_UPLOAD_MB} MB each)."), 413

    return app
