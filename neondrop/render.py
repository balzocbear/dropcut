"""Render a video: analyze the audio, draw every frame, pipe it into ffmpeg."""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from neondrop import fx
from neondrop.analysis import AnalysisError, Features, analyze, find_best_start, track_duration
from neondrop.ffmpeg import find_ffmpeg
from neondrop.palette import RGB, parse_palette
from neondrop.styles import FrameContext, Style, get_style

ASPECTS = {"9:16": (9, 16), "1:1": (1, 1), "4:5": (4, 5), "16:9": (16, 9)}
MIN_DURATION, MAX_DURATION = 1.0, 60.0

ProgressFn = Callable[[int, int], None]


class RenderError(RuntimeError):
    pass


@dataclass
class RenderOptions:
    audio: Path
    output: Path = Path("neondrop.mp4")
    logo: Path | None = None
    style: str = "neon-pulse"
    palette: str | list[str] = "neon"
    duration: float = 15.0
    start: float | str = 0.0  # seconds, or "auto" to jump to the drop
    aspect: str = "9:16"
    width: int = 1080
    fps: int = 30
    logo_size: float = 0.42  # logo width relative to the video width
    seed: int = 0
    crf: int = 18
    preset: str = "medium"
    fade: float = 0.5  # audio/video fade in/out in seconds
    extra_ffmpeg_args: list[str] = field(default_factory=list)

    def frame_size(self) -> tuple[int, int]:
        if self.aspect not in ASPECTS:
            raise RenderError(f"Unknown aspect {self.aspect!r}. Use one of: {', '.join(ASPECTS)}")
        aw, ah = ASPECTS[self.aspect]
        w = int(self.width) // 2 * 2
        h = int(round(w * ah / aw)) // 2 * 2
        return w, h


# --------------------------------------------------------------------------- #
# logo
# --------------------------------------------------------------------------- #


class Logo:
    """Pre-scaled logo plus a colored halo, pasted on every frame."""

    def __init__(self, path: Path | None, frame_width: int, rel_size: float, color: RGB):
        self.image: Image.Image | None = None
        if path is None:
            return
        try:
            img = Image.open(path).convert("RGBA")
        except Exception as exc:
            raise RenderError(f"Could not open logo {path}: {exc}") from exc
        bbox = img.getchannel("A").getbbox()
        if bbox:
            img = img.crop(bbox)  # ignore transparent margins
        target = frame_width * rel_size * 1.3  # headroom for the pulse
        k = target / max(img.size)
        self.image = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.LANCZOS)
        alpha = self.image.getchannel("A")
        pad = int(target * 0.25)
        glow = Image.new("L", (self.image.width + 2 * pad, self.image.height + 2 * pad), 0)
        glow.paste(alpha, (pad, pad))
        glow = glow.filter(ImageFilter.GaussianBlur(target * 0.06))
        g = np.asarray(glow, dtype=np.float32)[..., None] / 255.0
        self.halo = (g * np.array(color, dtype=np.float32)).astype(np.uint8)
        self.halo_img = Image.fromarray(self.halo, "RGB")
        self.base_scale = 1 / 1.3

    def paste(self, frame: Image.Image, scale: float, dx: float, dy: float, angle: float, halo: float) -> None:
        if self.image is None:
            return
        k = self.base_scale * scale
        cx, cy = frame.width / 2 + dx, frame.height / 2 + dy
        if halo > 0.01:
            hw, hh = int(self.halo_img.width * k), int(self.halo_img.height * k)
            h_img = self.halo_img.resize((max(1, hw), max(1, hh)), Image.BILINEAR)
            if halo < 1:
                h_img = Image.eval(h_img, lambda v, a=min(1.5, halo): int(v * a))
            box = (int(cx - hw / 2), int(cy - hh / 2))
            region = frame.crop((box[0], box[1], box[0] + hw, box[1] + hh))
            frame.paste(fx.add(region, h_img), box)
        w, h = int(self.image.width * k), int(self.image.height * k)
        img = self.image.resize((max(1, w), max(1, h)), Image.BILINEAR)
        if angle:
            img = img.rotate(angle, resample=Image.BILINEAR, expand=True)
        frame.paste(img, (int(cx - img.width / 2), int(cy - img.height / 2)), img)


# --------------------------------------------------------------------------- #
# frames
# --------------------------------------------------------------------------- #


def render_frame(style: Style, logo: Logo, ctx: FrameContext) -> Image.Image:
    frame = style.background(ctx)
    layer = fx.black(style.size)
    style.draw(ctx, layer)
    frame = fx.add(frame, fx.bloom(layer, style.bloom_strength, style.bloom_radius * style.s))
    if style.vignette:
        frame = fx.vignette(frame, style.vignette)
    tr = style.logo_transform(ctx)
    logo.paste(frame, tr.scale, tr.dx, tr.dy, tr.angle, tr.halo)
    return style.post(ctx, frame)


def iter_frames(opts: RenderOptions, features: Features):
    """Yield (index, PIL frame) for every frame of the video."""
    size = opts.frame_size()
    palette = parse_palette(opts.palette)
    style = get_style(opts.style)(size, palette, features, seed=opts.seed)
    logo = Logo(opts.logo, size[0], opts.logo_size, palette[0])
    for i in range(features.n_frames):
        yield i, render_frame(style, logo, FrameContext.from_features(features, i))


def resolve_timing(opts: RenderOptions) -> tuple[float, float]:
    """Return (start, duration) after applying 'auto' and clamping to the track length."""
    if not Path(opts.audio).is_file():
        raise RenderError(f"Audio file not found: {opts.audio}")
    duration = float(opts.duration)
    if not MIN_DURATION <= duration <= MAX_DURATION:
        raise RenderError(f"Duration must be between {MIN_DURATION:g} and {MAX_DURATION:g} seconds")
    total = track_duration(opts.audio)
    if isinstance(opts.start, str):
        if opts.start.strip().lower() != "auto":
            try:
                start = float(opts.start)
            except ValueError as exc:
                raise RenderError(f"start must be a number of seconds or 'auto', got {opts.start!r}") from exc
        else:
            start = find_best_start(opts.audio, duration)
    else:
        start = float(opts.start)
    if start < 0 or start >= total:
        raise RenderError(f"start={start:g}s is outside the track (length {total:.1f}s)")
    duration = min(duration, total - start)
    return start, duration


def render(opts: RenderOptions, progress: ProgressFn | None = None,
           log: Callable[[str], None] | None = None) -> Path:
    """Render the video described by `opts` and return the output path."""
    log = log or (lambda msg: None)
    ffmpeg = find_ffmpeg()
    get_style(opts.style)  # fail fast on a typo
    parse_palette(opts.palette)
    start, duration = resolve_timing(opts)
    w, h = opts.frame_size()

    log(f"Analyzing audio ({start:.1f}s -> {start + duration:.1f}s)...")
    try:
        features = analyze(opts.audio, fps=opts.fps, start=start, duration=duration)
    except AnalysisError as exc:
        raise RenderError(str(exc)) from exc
    s = features.summary()
    log(f"Tempo {s['tempo_bpm']} BPM, {s['kicks']} kicks, drops at {s['drops'] or 'none'}")

    out = Path(opts.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    fade = min(opts.fade, duration / 4)
    vf = f"fade=t=in:st=0:d={fade:.2f},fade=t=out:st={max(0, duration - fade):.2f}:d={fade:.2f}" if fade > 0 else "null"
    af = f"afade=t=in:st=0:d={fade:.2f},afade=t=out:st={max(0, duration - fade):.2f}:d={fade:.2f}" if fade > 0 else "anull"
    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(opts.fps), "-i", "-",
        "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(opts.audio),
        "-map", "0:v:0", "-map", "1:a:0", "-vf", vf, "-af", af,
        "-c:v", "libx264", "-preset", opts.preset, "-crf", str(opts.crf), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        *opts.extra_ffmpeg_args, str(out),
    ]
    log(f"Rendering {features.n_frames} frames at {w}x{h} with style '{opts.style}'...")
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i, frame in iter_frames(opts, features):
            proc.stdin.write(frame.tobytes())
            if progress:
                progress(i + 1, features.n_frames)
        proc.stdin.close()
    except BrokenPipeError:
        pass
    except BaseException:
        proc.kill()
        raise
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait() != 0:
        raise RenderError(f"ffmpeg failed:\n{err.strip()}")
    log(f"Done in {time.time() - t0:.1f}s -> {out}")
    return out
