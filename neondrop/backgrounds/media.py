"""The user's own image or video as an animated, beat-synced background.

``neondrop render song.mp3 -l logo.png --bg my-loop.mp4`` (or .png / .jpg / .webp / .gif).

* Videos (and animated GIFs) are decoded by an ffmpeg subprocess, already scaled and
  center-cropped to "cover" the frame, at the render frame rate, looping forever.
  A reader thread keeps a few frames ahead; ``render()`` takes exactly one per call.
* Still images get a slow, continuous Ken Burns drift / zoom.
* On top of the footage: a zoom punch on every kick (bigger on the drop), a brightness /
  contrast pump with the bass, a palette-colored flash + tint on the drop, a short blur
  pulse on the drop, and a vignette with a soft dip behind the logo so it stays readable.

All color work is one per-channel lookup table plus one mask multiply, done at the
"work" size (at most 1080 px wide), then upscaled once to the drawing size.
"""

from __future__ import annotations

import collections
import math
import queue
import subprocess
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops

from neondrop.analysis import Features
from neondrop.backgrounds.base import Background
from neondrop.palette import RGB
from neondrop.styles.base import FrameContext

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
#: footage is processed at most this wide, then upscaled to the drawing size (supersampling
#: adds nothing to a photo or a video, it only costs time)
MAX_WORK_WIDTH = 1080
FIRST_FRAME_TIMEOUT = 20.0  # seconds to wait for ffmpeg's first frame before giving up
FRAME_TIMEOUT = 2.0  # later frames: hold the previous one rather than stall the render
MAX_RESTARTS = 50


class MediaError(ValueError):
    """The background image / video could not be read."""


def _cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Scale + center-crop `img` so it fully covers `size`."""
    w, h = size
    k = max(w / img.width, h / img.height)
    sw, sh = img.width * k, img.height * k
    box = ((sw - w) / 2 / k, (sh - h) / 2 / k, (sw + w) / 2 / k, (sh + h) / 2 / k)
    return img.resize((w, h), Image.LANCZOS, box=box)


def _ease_out(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1.0 - (1.0 - x) ** 3


class _VideoReader:
    """ffmpeg -> rawvideo rgb24 (or rgba) pipe, read on a thread into a small queue. Loops forever."""

    def __init__(self, path: Path, size: tuple[int, int], fps: int, alpha: bool = False):
        from neondrop.ffmpeg import find_ffmpeg

        self.path, self.size, self.fps = path, size, fps
        self.pix_fmt = "rgba" if alpha else "rgb24"
        self.frame_bytes = size[0] * size[1] * (4 if alpha else 3)
        self.ffmpeg = find_ffmpeg()
        self.frames: queue.Queue[bytes | None] = queue.Queue(maxsize=4)
        self.stop = threading.Event()
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()
        self.errors: collections.deque[str] = collections.deque(maxlen=20)
        self.thread = threading.Thread(target=self._run, name="neondrop-media", daemon=True)
        self.thread.start()

    def _cmd(self) -> list[str]:
        w, h = self.size
        vf = (f"fps={self.fps},scale={w}:{h}:force_original_aspect_ratio=increase:flags=bicubic,"
              f"crop={w}:{h},setsar=1,format={self.pix_fmt}")
        decoder = []
        if self.pix_fmt == "rgba" and self.path.suffix.lower() == ".webm":
            # ffmpeg's built-in VP8/VP9 decoders drop the alpha channel; libvpx keeps it
            decoder = ["-c:v", "libvpx-vp9" if _probe_codec(self.ffmpeg, self.path) == "vp9" else "libvpx"]
        return [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
                "-stream_loop", "-1", *decoder, "-i", str(self.path),
                "-an", "-sn", "-dn", "-vf", vf, "-f", "rawvideo", "-pix_fmt", self.pix_fmt, "pipe:1"]

    def _drain_stderr(self, proc: subprocess.Popen) -> None:
        for line in iter(proc.stderr.readline, b""):
            text = line.decode(errors="replace").strip()
            if text:
                self.errors.append(text)

    def _put(self, item: bytes | None) -> bool:
        while not self.stop.is_set():
            try:
                self.frames.put(item, timeout=0.2)
                return True
            except queue.Full:
                continue
        return False

    def _run(self) -> None:
        restarts = 0
        while not self.stop.is_set():
            flags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
            try:
                proc = subprocess.Popen(self._cmd(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, bufsize=self.frame_bytes,
                                        creationflags=flags)
            except OSError as exc:
                self.errors.append(str(exc))
                break
            with self.lock:
                if self.stop.is_set():
                    proc.kill()
                    break
                self.proc = proc
            threading.Thread(target=self._drain_stderr, args=(proc,), daemon=True).start()
            got = 0
            while not self.stop.is_set():
                data = proc.stdout.read(self.frame_bytes)
                if len(data) < self.frame_bytes:
                    break  # stream ended or ffmpeg died
                got += 1
                if not self._put(data):
                    break
            _kill(proc)
            # -stream_loop normally never ends; if it does, restart from the top (a seamless
            # enough loop). Give up when a run produced nothing: the file can't be decoded.
            if self.stop.is_set() or got == 0 or restarts >= MAX_RESTARTS:
                break
            restarts += 1
        self._put(None)  # end marker: the caller holds the last frame from here on

    def close(self) -> None:
        self.stop.set()
        with self.lock:
            proc = self.proc
        if proc is not None:
            _kill(proc)
        self.thread.join(timeout=5)


def _probe_codec(ffmpeg: str, path: Path) -> str:
    """Video codec name of `path` (e.g. "vp9"), or "" if ffprobe is unavailable."""
    import shutil

    ffprobe = shutil.which("ffprobe") or str(Path(ffmpeg).with_name("ffprobe" + Path(ffmpeg).suffix))
    try:
        out = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=codec_name", "-of", "csv=p=0", str(path)],
                             capture_output=True, text=True, timeout=20)
        return out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _kill(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    for stream in (proc.stdout, proc.stderr):
        try:
            if stream:
                stream.close()
        except OSError:
            pass


class MediaBackground(Background):
    """The user's own picture or footage, pumping to the beat. Not a registered theme."""

    name = "media"
    title = "Your image / video"
    description = "Your own photo or video loop, zoom-punched, pumped and flashed to the beat."
    default_logo_fx = ("pulse",)
    default_fx = ()
    vignette = 0.0  # we draw our own (edges + a soft dip behind the logo)

    #: zoom punch on a kick, extra on the drop (fractions of the frame)
    punch = 0.04
    drop_punch = 0.035
    #: overall darkening so the logo pops (footage stays clearly visible)
    base_dim = 0.78

    def __init__(self, size: tuple[int, int], palette: list[RGB], features: Features, seed: int = 0,
                 path: Path | None = None):
        if path is None:
            raise MediaError("MediaBackground needs the path of an image or a video file")
        self.path = Path(path)
        self.reader: _VideoReader | None = None
        self._pool: ThreadPoolExecutor | None = None
        self._ahead: Future | None = None
        self._ahead_index = -1
        super().__init__(size, palette, features, seed=seed)

    # -- setup ---------------------------------------------------------------

    def setup(self) -> None:
        if not self.path.is_file():
            raise MediaError(f"Background file not found: {self.path}")
        w, h = self.size
        if w > MAX_WORK_WIDTH:
            k = MAX_WORK_WIDTH / w
            self.work = (int(round(w * k)) // 2 * 2, int(round(h * k)) // 2 * 2)
        else:
            self.work = (w, h)
        self.fps = int(round(self.features.fps))
        self.punch_env = 0.0
        self.flash_env = 0.0
        self.blur_env = 0.0
        self.last: Image.Image | None = None
        self.still: Image.Image | None = None
        self.mask = self._make_mask()
        self.flash_color = self._pick_flash_color()

        suffix = self.path.suffix.lower()
        if suffix in IMAGE_EXT or suffix == ".gif":
            img = self._open_image()
            if img is not None:
                self._setup_still(img)
                return
        self._setup_video()

    def _open_image(self) -> Image.Image | None:
        """Open a still; returns None for an animated GIF / WebP (decoded as a video)."""
        try:
            img = Image.open(self.path)
            if getattr(img, "n_frames", 1) > 1 and getattr(img, "is_animated", False):
                img.close()
                return None
            img.load()
        except Exception as exc:
            raise MediaError(f"Could not open background image {self.path}: {exc}") from exc
        if img.mode in ("RGBA", "LA", "P", "PA"):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (0, 0, 0))
            bg.paste(rgba, mask=rgba.getchannel("A"))
            return bg
        return img.convert("RGB")

    def _setup_still(self, img: Image.Image) -> None:
        # a margin around the frame for the Ken Burns drift and the zoom punch
        self.margin = 1.12
        mw, mh = self.work
        self.still = _cover(img, (int(mw * self.margin), int(mh * self.margin)))
        self.phase = float(np.random.default_rng(self.seed).uniform(0, 2 * math.pi))

    def _setup_video(self) -> None:
        self.reader = _VideoReader(self.path, self.work, self.fps)
        try:
            first = self.reader.frames.get(timeout=FIRST_FRAME_TIMEOUT)
        except queue.Empty:
            first = None
        if first is None:
            errors = " / ".join(self.reader.errors) or "no video frames"
            self.close()
            raise MediaError(f"Could not decode background video {self.path}: {errors}")
        self.last = Image.frombuffer("RGB", self.work, first, "raw", "RGB", 0, 1)
        self.pending_first = True

    def _make_mask(self) -> Image.Image:
        """Vignette (dark corners) times a soft dip behind the logo, as an RGB multiply mask."""
        w, h = self.work
        sw, sh = max(8, w // 8), max(8, h // 8)
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        nx = (xx + 0.5) / sw - 0.5
        ny = (yy + 0.5) / sh - 0.5
        aspect = h / w
        edge = np.hypot(nx * 1.15, ny) / 0.72
        vig = np.clip(1.0 - 0.65 * edge**2.2, 0.2, 1.0)
        # logo dip: logo is ~42% of the width, centered
        d = np.hypot(nx, ny * aspect) / 0.34
        dip = 1.0 - 0.38 * np.exp(-(d**2) * 1.4)
        mask = np.clip(vig * dip, 0, 1)
        img = Image.fromarray((mask * 255).astype(np.uint8), "L").resize((w, h), Image.BICUBIC)
        return img.convert("RGB")

    def _pick_flash_color(self) -> RGB:
        # the most saturated palette color makes the best flash / tint
        def sat(c: RGB) -> float:
            return (max(c) - min(c)) / 255.0 + max(c) / 1020.0

        return max(self.palette, key=sat) if self.palette else (255, 255, 255)

    # -- per frame -----------------------------------------------------------

    def _next_video_frame(self) -> Image.Image:
        if getattr(self, "pending_first", False):
            self.pending_first = False
            return self.last
        try:
            data = self.reader.frames.get(timeout=FRAME_TIMEOUT)
        except queue.Empty:
            data = None
        if data is not None:
            self.last = Image.frombuffer("RGB", self.work, data, "raw", "RGB", 0, 1)
        else:
            # stream gone: hold the last frame; put the marker back so we don't wait again
            try:
                self.reader.frames.put_nowait(None)
            except queue.Full:
                pass
        return self.last

    def _source_and_box(self, ctx: FrameContext, zoom: float) -> tuple[Image.Image, tuple[float, ...]]:
        if self.still is not None:
            src = self.still
            sw, sh = src.size
            t = ctx.t
            # slow continuous Ken Burns: zoom breathes 0..6%, the view drifts in a lazy ellipse
            kb = 1.0 + 0.03 * (1 - math.cos(2 * math.pi * t / 17.0 + self.phase))
            z = kb * zoom
            vw, vh = sw / self.margin / z, sh / self.margin / z
            free_x, free_y = (sw - vw) / 2, (sh - vh) / 2
            cx = sw / 2 + free_x * 0.85 * math.sin(2 * math.pi * t / 23.0 + self.phase)
            cy = sh / 2 + free_y * 0.85 * math.sin(2 * math.pi * t / 29.0 + 1.7 * self.phase)
            return src, (cx - vw / 2, cy - vh / 2, cx + vw / 2, cy + vh / 2)
        src = self._next_video_frame()
        w, h = src.size
        vw, vh = w / zoom, h / zoom
        return src, ((w - vw) / 2, (h - vh) / 2, (w + vw) / 2, (h + vh) / 2)

    def _lut(self, ctx: FrameContext) -> list[int]:
        """Per-channel tone curve: dim + bass pump (brightness, contrast) + drop tint / flash."""
        bass = min(1.0, max(0.0, ctx.bass))
        kick = self.punch_env
        drop = min(1.0, max(0.0, ctx.drop))
        hype = min(1.0, max(0.0, ctx.hype))
        gain = self.base_dim * (0.90 + 0.12 * bass + 0.16 * kick + 0.10 * drop + 0.05 * hype)
        contrast = 1.0 + 0.08 * bass + 0.14 * kick + 0.15 * drop
        tint = 0.45 * drop  # palette color grade, fading with the drop envelope; blacks stay black
        flash = 0.65 * self.flash_env  # brief hit right on the drop
        x = np.arange(256, dtype=np.float32) / 255.0
        base = np.clip((x - 0.5) * contrast + 0.5, 0, None) * gain
        lum_w = 0.6 + 0.4 * (1 - base)  # tint the shadows / mids more than the highlights
        out = []
        for c in self.flash_color:
            cc = c / 255.0
            ch = base * (1 - tint * lum_w) + base * (0.25 + 1.5 * cc) * tint * lum_w
            ch = ch + (0.35 + 0.65 * cc) * flash * (0.5 + 0.5 * x)
            out.append(np.clip(ch * 255.0 + 0.5, 0, 255).astype(np.uint8))
        return np.concatenate(out).tolist()

    def _draw(self, ctx: FrameContext) -> Image.Image:
        # eased punch: rise over ~2 frames (no hard jump), then follow the kick's decay
        k = min(1.0, max(0.0, ctx.kick))
        if k > self.punch_env:
            self.punch_env += (k - self.punch_env) * 0.7
        else:
            self.punch_env = k
        # flash: 1 on the drop frame, gone in ~0.25 s; blur pulse: gone in ~0.5 s
        self.flash_env = 1.0 if ctx.is_drop else self.flash_env * math.exp(-ctx.dt / 0.09)
        self.blur_env = 1.0 if ctx.is_drop else self.blur_env * math.exp(-ctx.dt / 0.16)
        drop = min(1.0, max(0.0, ctx.drop))
        zoom = 1.0 + self.punch * (0.6 + 0.4 * drop) * _ease_out(self.punch_env)             + self.drop_punch * drop**2 + 0.01 * min(1.0, ctx.bass)

        src, box = self._source_and_box(ctx, zoom)
        frame = src.resize(self.work, Image.BILINEAR, box=box)
        frame = frame.point(self._lut(ctx))
        frame = ImageChops.multiply(frame, self.mask)
        if self.blur_env > 0.06:
            soft = frame.reduce(6).resize(self.work, Image.BILINEAR)
            frame = Image.blend(frame, soft, 0.65 * self.blur_env)
        if frame.size != self.size:
            # the renderer only drew bigger to anti-alias vector shapes and shrinks the frame back
            # right away: a nearest-neighbour upscale is ~5x cheaper and the shrink smooths it out
            frame = frame.resize(self.size, Image.NEAREST)
        return frame

    def render(self, ctx: FrameContext) -> Image.Image:
        # Frames come in order, so frame i+1 is drawn on a helper thread while the renderer
        # pastes the logo etc. on frame i (Pillow releases the GIL): same work, less waiting.
        fut, idx = self._ahead, self._ahead_index
        self._ahead = None
        if fut is not None and idx == ctx.index:
            frame = fut.result()
        else:
            if fut is not None:
                fut.result()  # out of order (not the renderer): drop it, draw this one now
            frame = self._draw(ctx)
        nxt = ctx.index + 1
        if nxt < self.features.n_frames:
            if self._pool is None:
                self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="neondrop-media-draw")
            self._ahead_index = nxt
            self._ahead = self._pool.submit(self._draw, FrameContext.from_features(self.features, nxt))
        return frame

    def close(self) -> None:
        if self._ahead is not None:
            try:
                self._ahead.result(timeout=FRAME_TIMEOUT + 5)
            except Exception:
                pass
            self._ahead = None
        if self._pool is not None:
            self._pool.shutdown(wait=True)
            self._pool = None
        if self.reader is not None:
            self.reader.close()
            self.reader = None
