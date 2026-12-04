"""Command line interface: `neondrop render`, `neondrop styles`, `neondrop web`..."""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import fields
from pathlib import Path

from neondrop import __version__

PREVIEW_SECONDS = 3.0
PREVIEW_WIDTH = 540


def _progress_bar():
    t0 = time.time()
    last = {"pct": -1}

    def show(done: int, total: int) -> None:
        pct = int(100 * done / total)
        if pct == last["pct"]:
            return
        last["pct"] = pct
        width = 30
        filled = int(width * done / total)
        elapsed = time.time() - t0
        eta = elapsed / done * (total - done) if done else 0
        sys.stderr.write(f"\r  [{'#' * filled}{'.' * (width - filled)}] {done}/{total} frames, ETA {eta:4.0f}s ")
        if done == total:
            sys.stderr.write("\n")
        sys.stderr.flush()

    return show


def cmd_render(args: argparse.Namespace) -> int:
    from neondrop.config import load_config
    from neondrop.render import RenderOptions, render

    opts: dict = {}
    if args.config:
        opts.update(load_config(args.config))
    cli = {f.name: getattr(args, f.name) for f in fields(RenderOptions) if getattr(args, f.name, None) is not None}
    opts.update(cli)
    if "audio" not in opts:
        print("error: give an audio file (or set `audio` in the config)", file=sys.stderr)
        return 2
    if args.preview:
        opts["duration"] = PREVIEW_SECONDS
        opts["width"] = min(int(opts.get("width", 1080)), PREVIEW_WIDTH)
        opts["preset"] = "veryfast"
    if "output" not in opts:
        audio = Path(opts["audio"])
        suffix = "-preview" if args.preview else ""
        style = opts.get("style", "neon-pulse")
        opts["output"] = Path("outputs") / f"{audio.stem}-{style}{suffix}.mp4"
    for key in ("audio", "logo", "output"):
        if opts.get(key) is not None:
            opts[key] = Path(opts[key])
    render(RenderOptions(**opts), progress=None if args.quiet else _progress_bar(),
           log=(lambda m: None) if args.quiet else (lambda m: print(m, file=sys.stderr)))
    print(opts["output"])
    return 0


def cmd_styles(_: argparse.Namespace) -> int:
    from neondrop.styles import available_styles

    for key, cls in available_styles().items():
        print(f"  {key:<16} {cls.description}")
    return 0


def cmd_palettes(_: argparse.Namespace) -> int:
    from neondrop.palette import PRESETS

    for key, colors in PRESETS.items():
        print(f"  {key:<8} {' '.join(colors)}")
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    from neondrop.analysis import analyze

    f = analyze(args.audio, fps=args.fps, start=args.start, duration=args.duration)
    print(f.to_json() if args.json else "\n".join(f"  {k:<12} {v}" for k, v in f.summary().items()))
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    from neondrop.web.app import create_app

    app = create_app(output_dir=Path(args.output_dir))
    print(f"neondrop web UI running on http://{args.host}:{args.port}  (Ctrl+C to stop)")
    app.run(host=args.host, port=args.port, debug=False, threaded=True)
    return 0


def cmd_doctor(_: argparse.Namespace) -> int:
    from neondrop.ffmpeg import FFmpegNotFoundError, ffmpeg_version, find_ffmpeg

    print(f"neondrop {__version__}, Python {sys.version.split()[0]}")
    try:
        path = find_ffmpeg()
        print(f"ffmpeg  OK  {path}  ({ffmpeg_version(path)})")
    except FFmpegNotFoundError as exc:
        print(f"ffmpeg  MISSING\n\n{exc}")
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="neondrop", description="Turn any track + logo into a beat-synced video.")
    p.add_argument("--version", action="version", version=f"neondrop {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("render", help="render a video")
    r.add_argument("audio", nargs="?", type=Path, help="MP3, WAV, FLAC or OGG file")
    r.add_argument("-l", "--logo", type=Path, help="transparent PNG logo")
    r.add_argument("-s", "--style", help="visual style (see `neondrop styles`), default neon-pulse")
    r.add_argument("-p", "--palette", help="preset name or 2-4 hex colors: '#ff2bd6,#00e5ff'")
    r.add_argument("-d", "--duration", type=float, help="clip length in seconds, 1-60 (default 15)")
    r.add_argument("--start", help="start time in seconds, or 'auto' to jump to the drop")
    r.add_argument("-a", "--aspect", choices=["9:16", "1:1", "4:5", "16:9"], help="default 9:16")
    r.add_argument("-W", "--width", type=int, help="video width in pixels (default 1080)")
    r.add_argument("--fps", type=int, help="frames per second (default 30)")
    r.add_argument("--logo-size", dest="logo_size", type=float, help="logo width / video width (default 0.42)")
    r.add_argument("--seed", type=int, help="random seed for particles and glitches")
    r.add_argument("--crf", type=int, help="x264 quality, lower is better (default 18)")
    r.add_argument("-o", "--output", type=Path, help="output MP4 (default outputs/<track>-<style>.mp4)")
    r.add_argument("-c", "--config", type=Path, help="TOML config file (CLI flags win)")
    r.add_argument("--preview", action="store_true", help="quick 3 s low-res preview")
    r.add_argument("-q", "--quiet", action="store_true", help="only print the output path")
    r.set_defaults(func=cmd_render)

    sub.add_parser("styles", help="list available styles").set_defaults(func=cmd_styles)
    sub.add_parser("palettes", help="list palette presets").set_defaults(func=cmd_palettes)
    sub.add_parser("doctor", help="check that ffmpeg is installed").set_defaults(func=cmd_doctor)

    a = sub.add_parser("analyze", help="print tempo, kicks and drops of a track")
    a.add_argument("audio", type=Path)
    a.add_argument("--start", type=float, default=0.0)
    a.add_argument("--duration", type=float)
    a.add_argument("--fps", type=int, default=30)
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_analyze)

    w = sub.add_parser("web", help="start the drag-and-drop web UI")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=5000)
    w.add_argument("--output-dir", default="outputs/web")
    w.set_defaults(func=cmd_web)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        msg = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
        print(f"error: {msg}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
