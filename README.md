<h1 align="center">neondrop</h1>

<p align="center">
  <b>Turn any track + logo into a beat-synced vertical video for TikTok, Reels and Shorts. Locally, for free.</b>
</p>

<p align="center">
  <a href="https://github.com/thainange/neondrop/actions/workflows/ci.yml"><img src="https://github.com/thainange/neondrop/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-blue" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT">
</p>

<table align="center">
  <tr>
    <td align="center"><img src="docs/demo/neon-pulse.gif" width="220"><br><b>Neon Pulse</b></td>
    <td align="center"><img src="docs/demo/shockwave.gif" width="220"><br><b>Shockwave</b></td>
    <td align="center"><img src="docs/demo/laser-storm.gif" width="220"><br><b>Laser Storm</b></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/particle-burst.gif" width="220"><br><b>Particle Burst</b></td>
    <td align="center"><img src="docs/demo/glitch.gif" width="220"><br><b>Glitch</b></td>
    <td align="center"><img src="docs/demo/smoke-club.gif" width="220"><br><b>Smoke Club</b></td>
  </tr>
</table>

<h3 align="center">🔥 Cheat Code Pack</h3>

<table align="center">
  <tr>
    <td align="center"><img src="docs/demo/hyperdrive.gif" width="220"><br><b>Hyperdrive</b></td>
    <td align="center"><img src="docs/demo/synthwave.gif" width="220"><br><b>Synthwave</b></td>
    <td align="center"><img src="docs/demo/thunderstrike.gif" width="220"><br><b>Thunderstrike</b></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/vortex.gif" width="220"><br><b>Vortex</b></td>
    <td align="center"><img src="docs/demo/kaleidoscope.gif" width="220"><br><b>Kaleidoscope</b></td>
    <td align="center"><img src="docs/demo/supernova.gif" width="220"><br><b>Supernova</b></td>
  </tr>
</table>

<p align="center"><sub>Every GIF above was rendered from the files in <code>examples/assets/</code>. GIFs have no sound; the real output is an MP4 with the track.</sub></p>

---

DJs, clubs, bars and indie artists post short music clips every day, but motion design is expensive and online
generators add watermarks or take a subscription. **neondrop** runs on your own computer: give it an MP3 and a
transparent PNG logo, and it renders a 1080×1920 MP4 where everything moves *with* the music. Rings pump on the bass,
shockwaves fire on every kick, lasers strobe on the drop.

## Features

- 🎧 **Real music analysis** with [librosa](https://librosa.org): kicks, bass / mid / high energy, a 32-band spectrum, tempo, beats and **drop detection**
- 🎯 **`--start auto`** finds the drop and starts the clip just before it
- 🎨 **12 built-in styles**, including the over-the-top **Cheat Code Pack**, and a tiny plugin API to add your own
- 💥 **Zoom punch**, flashes and camera shake that hit on every kick and drop
- 🌈 **Palettes** of 2 to 4 colors, or presets (`neon`, `sunset`, `acid`, `ice`, `fire`, `vapor`, `gold`, `mono`)
- 📱 **Ready to post**: 9:16 (1080×1920), 1:1, 4:5 or 16:9, 30 fps, H.264 + AAC, 1 to 60 s
- 🖱️ **Web UI** with drag and drop, a 3-second preview, a progress bar and a download button
- ⌨️ **CLI** with TOML config files, for batch jobs and scripts
- 🔒 **100% local**: no account, no upload, no watermark

## Installation

You need **Python 3.12+** and **ffmpeg**.

### 1. Install ffmpeg

| OS | Command |
|---|---|
| Windows | `winget install --id Gyan.FFmpeg -e` (or `choco install ffmpeg`) |
| macOS | `brew install ffmpeg` |
| Debian / Ubuntu | `sudo apt install ffmpeg` |
| Fedora | `sudo dnf install ffmpeg` |

Open a **new** terminal afterwards so `ffmpeg` is on your PATH.

### 2. Install neondrop

```bash
git clone https://github.com/thainange/neondrop.git
cd neondrop
python -m venv .venv
```

Activate the virtual environment:

```bash
# macOS / Linux
source .venv/bin/activate
```

```powershell
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

Then install and check:

```bash
pip install -r requirements.txt -e .
neondrop doctor
```

`neondrop doctor` confirms that ffmpeg is found. If it isn't, it tells you exactly how to install it.
ffmpeg installed somewhere unusual? Set `NEONDROP_FFMPEG=/path/to/ffmpeg`.

## Usage

### Web UI

```bash
neondrop web
```

Open <http://127.0.0.1:5000>, drop your track and logo, pick a style and colors, hit **Preview 3 s**, then **Render video**.

<p align="center"><img src="docs/web-ui.png" width="820" alt="neondrop web UI"></p>

### Command line

```bash
# simplest: neon-pulse, 15 s, 9:16
neondrop render song.mp3 --logo logo.png

# jump to the drop, 20 s of lasers in custom colors
neondrop render song.mp3 -l logo.png -s laser-storm -p "#ff0055,#00e5ff" -d 20 --start auto

# square post, sunset palette
neondrop render song.mp3 -l logo.png -s smoke-club -p sunset -a 1:1

# quick 3 s low-res preview
neondrop render song.mp3 -l logo.png -s glitch --preview

# everything from a config file (CLI flags still win)
neondrop render -c examples/config.toml
```

Other commands:

```bash
neondrop styles      # list styles
neondrop palettes    # list palette presets
neondrop analyze song.mp3        # tempo, kicks, drops (add --json for details)
neondrop doctor      # check ffmpeg
```

Try it right away with the bundled example:

```bash
neondrop render examples/assets/demo-track.mp3 -l examples/assets/logo.png --start auto
```

### Options

| Option | Config key | Default | Description |
|---|---|---|---|
| `AUDIO` | `audio` | | MP3, WAV, FLAC, OGG or M4A file |
| `-l, --logo` | `logo` | none | Transparent PNG, auto-cropped and centered |
| `-s, --style` | `style` | `neon-pulse` | One of the styles below |
| `-p, --palette` | `palette` | `neon` | Preset name or 2-4 hex colors (`"#ff2bd6,#00e5ff"`) |
| `-d, --duration` | `duration` | `15` | Clip length in seconds (1-60) |
| `--start` | `start` | `0` | Start time in seconds, or `auto` to jump to the drop |
| `-a, --aspect` | `aspect` | `9:16` | `9:16`, `1:1`, `4:5` or `16:9` |
| `-W, --width` | `width` | `1080` | Video width in pixels (height follows the aspect) |
| `--fps` | `fps` | `30` | Frames per second |
| `--logo-size` | `logo_size` | `0.42` | Logo width as a fraction of the video width |
| `--seed` | `seed` | `0` | Random seed (particles, glitches) |
| `--crf` | `crf` | `18` | x264 quality, lower means better and bigger |
| `-o, --output` | `output` | `outputs/<track>-<style>.mp4` | Output file |
| `-c, --config` | | | TOML config file, see [`examples/config.toml`](examples/config.toml) |
| `--preview` | | | 3 s at 540 px wide, fast encode |
| `-q, --quiet` | | | Only print the output path |

## Styles

| Style | What it does | Reacts to |
|---|---|---|
| **Neon Pulse** (`neon-pulse`) | Concentric neon rings and a mirrored circular spectrum around the logo, with dots orbiting at the song's tempo. | bass → ring size, spectrum → bars, kicks → flashes |
| **Shockwave** (`shockwave`) | Every kick fires a ring that races to the edges and fades. Drops fire a triple wave, flash the screen and shake the camera. | kicks, drops |
| **Laser Storm** (`laser-storm`) | Fans of club lasers from the corners and the floor, sweeping to the tempo. More emitters as the track builds; white strobe on drops. | tempo, mids → fan width, highs → flicker, drops → strobe |
| **Particle Burst** (`particle-burst`) | Sparks explode out of the logo on each kick with drag and light gravity. Drops release a storm of 900 particles; highs add a sparkle stream. | kicks, bass, highs, drops |
| **Glitch** (`glitch`) | RGB split, horizontally torn slices, digital blocks, scanlines and inverted bands on drops. The logo glitches too. | kicks, highs, drops |
| **Smoke Club** (`smoke-club`) | Drifting colored haze lit by soft spotlights that swing to the beat. Moody, great for slower or deeper tracks. | energy, kicks, tempo, drops |

#### 🔥 Cheat Code Pack

Maximum energy. All of these punch-zoom the whole frame on every kick.

| Style | What it does | Reacts to |
|---|---|---|
| **Hyperdrive** (`hyperdrive`) | A 3D starfield flying at you. Speed follows the energy, kicks stretch the streaks, and the drop jumps to lightspeed with a white flash. | energy, kicks, drops |
| **Synthwave** (`synthwave`) | Striped retro sun behind the logo, mountain silhouette and a perspective neon grid racing toward the camera at the song's tempo. | tempo, kicks, bass, highs |
| **Thunderstrike** (`thunderstrike`) | Branching lightning bolts strike the logo on every kick, with a crackling electric ring and screen flashes. The drop unleashes 7 bolts at once. | kicks, bass, highs, drops |
| **Vortex** (`vortex`) | 1,400 particles on spiral arms get sucked into the logo like a black hole, spinning faster with the energy, then blown outward on the drop. | energy, kicks, drops |
| **Kaleidoscope** (`kaleidoscope`) | A neon mandala of petals and star polygons built from the spectrum, layers spinning in opposite directions. Symmetry jumps from 8 to 12 on drops. | spectrum, energy, kicks, drops |
| **Supernova** (`supernova`) | Volumetric god rays blaze from behind the logo, lengths driven by the spectrum. On the drop, a star explodes in blinding shockwave shells. | spectrum, kicks, bass, drops |

### Make your own style

A style is a single class. Drop it in `neondrop/styles/`, or ship it as a plugin package (see [CONTRIBUTING.md](CONTRIBUTING.md)):

```python
from PIL import ImageDraw
from neondrop.styles import Style, register
from neondrop.palette import scale

@register
class Heartbeat(Style):
    name = "heartbeat"
    title = "Heartbeat"
    description = "One big ring that beats with the kick."

    def draw(self, ctx, layer):
        r = self.logo_radius * (1.2 + 0.4 * ctx.kick)
        ImageDraw.Draw(layer).ellipse(
            (self.cx - r, self.cy - r, self.cx + r, self.cy + r),
            outline=scale(self.color(0), 0.5 + ctx.energy), width=int(12 * self.s))
```

`ctx` gives you `energy`, `bass`, `mid`, `high`, `spectrum`, `kick`, `onset`, `drop`, `hype`, `beat_phase`, `tempo` and `t`.
The renderer adds bloom, the logo and encoding for you.

## How it works

1. **Analyze**: librosa loads the clip and computes per-frame features: band energies from the STFT, kick onsets from
   the low end only, beats and tempo, and drops (a calm section followed by a loud one).
2. **Draw**: for each video frame the style paints lights on a black layer. neondrop adds a fast bloom glow, the
   background, a vignette and the logo with its halo.
3. **Encode**: raw frames are piped straight into ffmpeg, so no temporary images are written, and muxed with the
   audio as H.264 + AAC with `+faststart`, ready for social apps.

A 15 s 1080×1920 clip renders in about 1 to 2 minutes on a laptop CPU, depending on the style.

## Roadmap

- [ ] More styles: VHS, spectrum bars, liquid chrome, fire
- [ ] Text overlays (event name, date, DJ lineup) with animated entrances
- [ ] Background image or video under the effects
- [ ] Batch mode: one track, all styles, or a folder of tracks
- [ ] Beat-synced cuts for a folder of clips (`neondrop montage`)
- [ ] GPU rendering (moderngl) for 4K and real-time preview
- [ ] Publish on PyPI (`pip install neondrop`) and a standalone Windows build

## Contributing

Contributions are very welcome, especially **new styles**! Read [CONTRIBUTING.md](CONTRIBUTING.md) to get set up
in 5 minutes, and look for issues labeled
[`good first issue`](https://github.com/thainange/neondrop/issues?q=is%3Aopen+label%3A%22good+first+issue%22).

## Credits

- Built with the help of [Claude](https://claude.ai) by Anthropic.
- Audio analysis by [librosa](https://librosa.org), imaging by [Pillow](https://python-pillow.org) and
  [NumPy](https://numpy.org), encoding by [FFmpeg](https://ffmpeg.org), web UI with [Flask](https://flask.palletsprojects.com).
- The example logo and demo track are generated by code in this repo (`scripts/make_example_assets.py`) and are CC0.

## License

[MIT](LICENSE) © 2026 Alex
