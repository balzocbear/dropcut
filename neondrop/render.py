"""Render a video: analyze the audio, draw every frame, pipe it into ffmpeg."""

from __future__ import annotations

import os
import subprocess
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageStat

from neondrop import fx
from neondrop.analysis import AnalysisError, Features, analyze, find_best_start, track_duration
from neondrop.ffmpeg import find_ffmpeg
from neondrop.backgrounds.media import MediaError
from neondrop.finish import Finisher
from neondrop.overlay import Overlay
from neondrop.stickers import StickerError, Stickers, find_sticker_files
from neondrop.palette import RGB, parse_palette
from neondrop.backgrounds import BACKGROUNDS, Background
from neondrop.logofx import LOGO_FX, LogoEffect, LogoState
from neondrop.screenfx import SCREEN_FX, ScreenEffect
from neondrop.styles import FrameContext, LogoTransform, Style, get_style

MEDIA_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}


def is_media_path(value: str) -> bool:
    """True when a background value looks like an image / video file rather than a theme name."""
    v = (value or "").strip()
    return Path(v).suffix.lower() in MEDIA_EXT or Path(v).is_file()

ASPECTS = {"9:16": (9, 16), "1:1": (1, 1), "4:5": (4, 5), "16:9": (16, 9)}
MIN_DURATION, MAX_DURATION = 1.0, 60.0
FINISH_WORKERS = max(1, min(4, (os.cpu_count() or 2) - 1))
LOGO_SHADOW_FROM = 150  # mean brightness (0-255) behind the logo above which its shadow fades in


@dataclass(frozen=True)
class Quality:
    """Rendering trade-off between speed and looks."""

    supersample: float  # frames are drawn this many times bigger, then shrunk: smooth edges
    finish: bool  # color grade, grain and chromatic aberration (see neondrop/finish.py)
    fps: int  # default frame rate (an explicit --fps wins)
    crf: int  # default x264 quality, lower is better
    preset: str  # default x264 speed preset, slower is smaller/cleaner


QUALITIES = {
    "draft": Quality(supersample=1.0, finish=False, fps=30, crf=20, preset="veryfast"),
    "high": Quality(supersample=1.5, finish=True, fps=30, crf=17, preset="slow"),
    "ultra": Quality(supersample=2.0, finish=True, fps=60, crf=16, preset="slow"),
}

ProgressFn = Callable[[int, int], None]


class RenderError(RuntimeError):
    pass


@dataclass
class RenderOptions:
    audio: Path
    output: Path = Path("neondrop.mp4")
    logo: Path | None = None
    style: str = "auto"  # "auto" = neon-pulse, or "none" when a background theme is picked
    background: str = "auto"  # "auto" = the style's own backdrop, a theme name, or an image/video path
    logo_fx: str | list[str] = "auto"  # comma list of logo effects; "auto" = the background's pick
    logo_fx_intensity: float = 1.0  # 0 = off, 1 = default, 2 = wild
    fx: str | list[str] = "auto"  # comma list of screen effects; "auto" = the background's pick
    fx_intensity: float = 1.0
    overlay: str | None = None  # image / video layered on top (dust, sparks, light leaks...)
    overlay_opacity: float = 0.8
    overlay_blend: str = "auto"  # auto, screen (black = transparent) or alpha
    stickers: str | list[str] | None = None  # folder, file or comma list of PNGs bursting on the beat
    sticker_size: float = 0.14  # sticker width relative to the video width
    sticker_amount: float = 1.0  # 0 = none, 1 = default, 2 = twice as many
    palette: str | list[str] = "neon"
    duration: float = 15.0
    start: float | str = 0.0  # seconds, or "auto" to jump to the drop
    aspect: str = "9:16"
    width: int = 1080
    quality: str = "high"  # draft, high or ultra (see QUALITIES)
    fps: int | None = None  # None = the quality's default
    logo_size: float = 0.42  # logo width relative to the video width
    seed: int = 0
    crf: int | None = None  # None = the quality's default
    preset: str | None = None  # None = the quality's default
    fade: float = 0.5  # audio/video fade in/out in seconds
    extra_ffmpeg_args: list[str] = field(default_factory=list)

    @property
    def q(self) -> Quality:
        if self.quality not in QUALITIES:
            raise RenderError(f"Unknown quality {self.quality!r}. Use one of: {', '.join(QUALITIES)}")
        return QUALITIES[self.quality]

    @property
    def frame_rate(self) -> int:
        return int(self.fps or self.q.fps)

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
        # soft dark shadow, faded in only when the background behind the logo gets very bright
        # (white flashes on drops would otherwise swallow a white logo)
        self.shadow = glow.point(lambda v: min(255, int(v * 1.6)))
        self.base_scale = 1 / 1.3

    def paste_shadow(self, frame: Image.Image, scale: float, cx: float, cy: float) -> None:
        k = self.base_scale * scale
        sw, sh = max(1, int(self.shadow.width * k)), max(1, int(self.shadow.height * k))
        box = (int(cx - sw / 2), int(cy - sh / 2))
        region = frame.crop((box[0], box[1], box[0] + sw, box[1] + sh))
        small = region.reduce(8) if min(sw, sh) >= 16 else region
        brightness = ImageStat.Stat(small.convert("L")).mean[0]
        amount = min(1.0, max(0.0, (brightness - LOGO_SHADOW_FROM) / 70.0))
        if amount <= 0.02:
            return
        mask = self.shadow.resize((sw, sh), Image.BILINEAR).point(lambda v, a=amount * 0.85: int(v * a))
        frame.paste((0, 0, 0), box, mask)

    def image_at(self, scale: float, angle: float) -> Image.Image:
        """The logo (RGBA) scaled and rotated for this frame."""
        k = self.base_scale * scale
        w, h = int(self.image.width * k), int(self.image.height * k)
        img = self.image.resize((max(1, w), max(1, h)), Image.BILINEAR)
        if angle:
            img = img.rotate(angle, resample=Image.BILINEAR, expand=True)
        return img

    def paste_halo(self, frame: Image.Image, scale: float, cx: float, cy: float, halo: float) -> None:
        if halo <= 0.01:
            return
        k = self.base_scale * scale
        hw, hh = int(self.halo_img.width * k), int(self.halo_img.height * k)
        h_img = self.halo_img.resize((max(1, hw), max(1, hh)), Image.BILINEAR)
        if halo < 1:
            h_img = Image.eval(h_img, lambda v, a=min(1.5, halo): int(v * a))
        box = (int(cx - hw / 2), int(cy - hh / 2))
        region = frame.crop((box[0], box[1], box[0] + hw, box[1] + hh))
        frame.paste(fx.add(region, h_img), box)

    def draw(self, frame: Image.Image, tr: LogoTransform, ctx: FrameContext,
             effects: list[LogoEffect]) -> Image.Image:
        """Paste the logo with its effects; returns the frame (effects may replace it)."""
        if self.image is None:
            return frame
        for e in effects:
            tr = e.transform(ctx, tr)
        img = self.image_at(tr.scale, tr.angle)
        for e in effects:
            img = e.process(ctx, img)
        state = LogoState(img, frame.width / 2 + tr.dx, frame.height / 2 + tr.dy, tr)
        self.paste_shadow(frame, tr.scale, state.cx, state.cy)
        self.paste_halo(frame, tr.scale, state.cx, state.cy, tr.halo)
        for e in effects:
            frame = e.behind(ctx, frame, state)
        img = state.image
        frame.paste(img, (int(state.cx - img.width / 2), int(state.cy - img.height / 2)), img)
        for e in effects:
            frame = e.front(ctx, frame, state)
        return frame


# --------------------------------------------------------------------------- #
# frames
# --------------------------------------------------------------------------- #


@dataclass
class Scene:
    """Everything that draws a frame, built once per render."""

    style: Style
    background: Background | None
    logo: Logo
    logo_fx: list[LogoEffect]
    screen_fx: list[ScreenEffect]
    finisher: Finisher | None
    overlay: Overlay | None = None
    stickers: Stickers | None = None

    def close(self) -> None:
        if self.background is not None:
            self.background.close()
        if self.overlay is not None:
            self.overlay.close()


def render_frame(scene: Scene, ctx: FrameContext) -> Image.Image:
    """Draw one frame at the drawing size (before shrinking and screen effects)."""
    style = scene.style
    if scene.background is not None:
        frame = scene.background.render(ctx)
        if frame.size != style.size or frame.mode != "RGB":
            frame = frame.convert("RGB").resize(style.size, Image.BILINEAR)
        if scene.background.vignette:
            frame = fx.vignette(frame, scene.background.vignette)
    else:
        frame = style.background(ctx)
    layer = fx.black(style.size)
    style.draw(ctx, layer)
    if layer.getbbox():  # skip the bloom entirely when the style drew nothing ("none")
        frame = fx.add(frame, fx.bloom(layer, style.bloom_strength, style.bloom_radius * style.s))
    if style.vignette:
        frame = fx.vignette(frame, style.vignette)
    if scene.stickers is not None:
        frame = scene.stickers.draw(ctx, frame)
    frame = scene.logo.draw(frame, style.logo_transform(ctx), ctx, scene.logo_fx)
    return style.post(ctx, frame)


def resolve_scene_names(opts: RenderOptions) -> tuple[str, str, list[str], list[str]]:
    """Resolve the "auto" values: (style, background, logo_fx, screen_fx)."""
    bg = (opts.background or "auto").strip()
    bg_cls = None
    if bg.lower() not in ("auto", "none", ""):
        if not is_media_path(bg):
            try:
                bg_cls = BACKGROUNDS.get(bg)
            except KeyError as exc:
                raise RenderError(f"{exc.args[0]} (or give the path of an image / video file)") from exc
    has_bg = bg.lower() not in ("auto", "none", "")
    style = opts.style if opts.style and opts.style != "auto" else ("none" if has_bg else "neon-pulse")
    try:
        if isinstance(opts.logo_fx, str) and opts.logo_fx.strip().lower() == "auto":
            logo_fx = list(bg_cls.default_logo_fx) if bg_cls else ["pulse"]
        else:
            logo_fx = LOGO_FX.parse_list(opts.logo_fx)
        if isinstance(opts.fx, str) and opts.fx.strip().lower() == "auto":
            screen_fx = list(bg_cls.default_fx) if bg_cls else []
        else:
            screen_fx = SCREEN_FX.parse_list(opts.fx)
    except KeyError as exc:
        raise RenderError(exc.args[0]) from exc
    return style, bg, logo_fx, screen_fx


def build_scene(opts: RenderOptions, features: Features, draw_size: tuple[int, int],
                out_size: tuple[int, int]) -> Scene:
    style_name, bg, logo_fx_names, fx_names = resolve_scene_names(opts)
    if int(opts.seed) < 0:
        raise RenderError("seed must be 0 or a positive number")
    palette = parse_palette(opts.palette)
    style = get_style(style_name)(draw_size, palette, features, seed=opts.seed)
    background = None
    if is_media_path(bg):
        from neondrop.backgrounds.media import MediaBackground

        try:
            background = MediaBackground(draw_size, palette, features, seed=opts.seed, path=Path(bg))
        except ValueError as exc:  # unreadable / corrupt file
            raise RenderError(f"Could not use background {bg}: {exc}") from exc
    elif bg.lower() not in ("auto", "none", ""):
        background = BACKGROUNDS.get(bg)(draw_size, palette, features, seed=opts.seed)
    logo = Logo(opts.logo, draw_size[0], opts.logo_size, palette[0])
    logo_fx = [LOGO_FX.get(n)(draw_size, palette, features, seed=opts.seed, intensity=opts.logo_fx_intensity)
               for n in logo_fx_names]
    screen_fx = [SCREEN_FX.get(n)(out_size, palette, features, seed=opts.seed, intensity=opts.fx_intensity)
                 for n in fx_names]
    finisher = Finisher(out_size, seed=opts.seed) if opts.q.finish else None
    scene = Scene(style, background, logo, logo_fx, screen_fx, finisher)
    try:
        if opts.stickers:
            scene.stickers = Stickers(opts.stickers, draw_size, features, seed=opts.seed,
                                      size=opts.sticker_size, amount=opts.sticker_amount,
                                      logo_size=opts.logo_size)
        if opts.overlay:
            scene.overlay = Overlay(Path(opts.overlay), out_size, features.fps,
                                    opacity=opts.overlay_opacity, blend=opts.overlay_blend)
    except (StickerError, MediaError) as exc:
        scene.close()
        raise RenderError(str(exc)) from exc
    return scene


def iter_frames(opts: RenderOptions, features: Features):
    """Yield (index, PIL frame) for every frame of the video, at the output size."""
    size = opts.frame_size()
    q = opts.q
    # draw bigger, then shrink: every line and particle gets smooth (anti-aliased) edges
    ss = max(1.0, q.supersample)
    draw_size = (int(round(size[0] * ss)) // 2 * 2, int(round(size[1] * ss)) // 2 * 2) if ss > 1 else size
    scene = build_scene(opts, features, draw_size, size)

    def finish(frame: Image.Image, ctx: FrameContext, ov: Image.Image | None) -> Image.Image:
        if frame.size != size:
            # bilinear with Pillow's area-aware downscaling: smooth edges, ~3x cheaper than Lanczos
            frame = frame.resize(size, Image.BILINEAR)
        if ov is not None:
            frame = scene.overlay.apply(ctx, frame, ov)
        for e in scene.screen_fx:
            frame = e.apply(ctx, frame)
        return scene.finisher.apply(frame, ctx) if scene.finisher else frame

    # Styles, backgrounds and logo effects keep state from frame to frame, so drawing stays
    # in order on this thread, but shrinking + screen effects + finishing a frame is
    # independent: it runs on worker threads meanwhile (Pillow and numpy release the GIL).
    pending: deque[Future[Image.Image]] = deque()
    try:
        with ThreadPoolExecutor(max_workers=FINISH_WORKERS) as pool:
            for i in range(features.n_frames):
                ctx = FrameContext.from_features(features, i)
                # the overlay video is decoded in order here; blending happens on the workers
                ov = scene.overlay.next_frame() if scene.overlay is not None else None
                pending.append(pool.submit(finish, render_frame(scene, ctx), ctx, ov))
                if len(pending) > FINISH_WORKERS:
                    yield i - len(pending) + 1, pending.popleft().result()
            first = features.n_frames - len(pending)
            for k, fut in enumerate(pending):
                yield first + k, fut.result()
    finally:
        scene.close()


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
    style_name, bg, logo_fx, screen_fx = resolve_scene_names(opts)  # fail fast on a typo
    try:
        get_style(style_name)
    except KeyError as exc:
        raise RenderError(exc.args[0]) from exc
    if is_media_path(bg) and not Path(bg).is_file():
        raise RenderError(f"Background file not found: {bg}")
    if opts.overlay and not Path(opts.overlay).is_file():
        raise RenderError(f"Overlay file not found: {opts.overlay}")
    if opts.stickers:
        try:
            find_sticker_files(opts.stickers)
        except StickerError as exc:
            raise RenderError(str(exc)) from exc
    parse_palette(opts.palette)
    q = opts.q  # fail fast on an unknown quality
    start, duration = resolve_timing(opts)
    w, h = opts.frame_size()
    fps = opts.frame_rate

    log(f"Analyzing audio ({start:.1f}s -> {start + duration:.1f}s)...")
    try:
        features = analyze(opts.audio, fps=fps, start=start, duration=duration)
    except AnalysisError as exc:
        raise RenderError(str(exc)) from exc
    s = features.summary()
    log(f"Tempo {s['tempo_bpm']} BPM, {s['kicks']} kicks, drops at {s['drops'] or 'none'}")

    out = Path(opts.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    fade = min(opts.fade, duration / 4)
    vf = f"fade=t=in:st=0:d={fade:.2f},fade=t=out:st={max(0, duration - fade):.2f}:d={fade:.2f}," if fade > 0 else ""
    # Convert RGB -> YUV with the HD color matrix (BT.709) and tag the file accordingly.
    # ffmpeg's default (BT.601) makes phones and TikTok show slightly washed-out, shifted neons.
    vf += "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
    af = f"afade=t=in:st=0:d={fade:.2f},afade=t=out:st={max(0, duration - fade):.2f}:d={fade:.2f}" if fade > 0 else "anull"
    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
        "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(opts.audio),
        "-map", "0:v:0", "-map", "1:a:0", "-vf", vf, "-af", af,
        "-c:v", "libx264", "-preset", opts.preset or q.preset, "-crf", str(opts.crf or q.crf),
        "-profile:v", "high", "-pix_fmt", "yuv420p",
        # aq-mode 3 spends more bits in dark gradients: less banding on black backgrounds
        "-x264-params", "aq-mode=3",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
        "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart",
        *opts.extra_ffmpeg_args, str(out),
    ]
    log(f"Rendering {features.n_frames} frames at {w}x{h}, {fps} fps, quality '{opts.quality}'")
    log(f"  background: {bg}  |  style: {style_name}  |  logo fx: {', '.join(logo_fx) or 'none'}"
        f"  |  screen fx: {', '.join(screen_fx) or 'none'}")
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
