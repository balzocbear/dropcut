"""Tiny local web UI: drag and drop a track + logo, preview, render, download."""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename

from neondrop.palette import PRESETS, PaletteError, parse_palette, rgb_to_hex
from neondrop.render import RenderError, RenderOptions, render
from neondrop.styles import available_styles

AUDIO_EXT = {".mp3", ".wav", ".flac", ".ogg", ".m4a"}
LOGO_EXT = {".png"}
MAX_UPLOAD_MB = 80


@dataclass
class Job:
    id: str
    status: str = "queued"  # queued | running | done | error
    progress: float = 0.0
    message: str = "Waiting for a free slot..."
    video: str | None = None
    log: list[str] = field(default_factory=list)


def create_app(output_dir: Path | str = "outputs/web") -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024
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
                job.video = opts.output.name
            except Exception as exc:  # report every failure to the UI
                job.status, job.message = "error", str(exc)

    @app.get("/")
    def index():
        styles = [{"key": k, "title": c.title, "description": c.description} for k, c in available_styles().items()]
        palettes = {k: [rgb_to_hex(c) for c in parse_palette(k)] for k in PRESETS}
        return render_template("index.html", styles=styles, palettes=palettes)

    @app.post("/api/render")
    def start_render():
        audio = request.files.get("audio")
        if not audio or not audio.filename:
            return jsonify(error="Please add an audio file."), 400
        if Path(audio.filename).suffix.lower() not in AUDIO_EXT:
            return jsonify(error=f"Audio must be one of: {', '.join(sorted(AUDIO_EXT))}"), 400
        logo = request.files.get("logo")
        if logo and logo.filename and Path(logo.filename).suffix.lower() not in LOGO_EXT:
            return jsonify(error="The logo must be a PNG (ideally with a transparent background)."), 400

        form = request.form
        colors = [c for c in form.getlist("colors") if c]
        try:
            parse_palette(colors)
            duration = float(form.get("duration", 15))
        except (PaletteError, ValueError) as exc:
            return jsonify(error=str(exc)), 400
        style = form.get("style", "neon-pulse")
        if style not in available_styles():
            return jsonify(error=f"Unknown style {style!r}"), 400

        job_id = uuid.uuid4().hex[:12]
        job_dir = out_dir / "uploads" / job_id
        job_dir.mkdir(parents=True)
        audio_path = job_dir / ("audio" + Path(secure_filename(audio.filename) or "a.mp3").suffix.lower())
        audio.save(audio_path)
        logo_path = None
        if logo and logo.filename:
            logo_path = job_dir / "logo.png"
            logo.save(logo_path)

        preview = form.get("preview") == "1"
        opts = RenderOptions(
            audio=audio_path,
            logo=logo_path,
            output=out_dir / f"{job_id}-{style}{'-preview' if preview else ''}.mp4",
            style=style,
            palette=colors,
            duration=3.0 if preview else duration,
            start=form.get("start", "auto") or "auto",
            aspect=form.get("aspect", "9:16"),
            width=540 if preview else 1080,
            preset="veryfast" if preview else "medium",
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
        return jsonify(error=f"File too large (max {MAX_UPLOAD_MB} MB)."), 413

    return app
