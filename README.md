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
    <td align="center"><img src="docs/demo/showcase-cyber.webp" width="260"><br><b>Cyber HUD</b><br><sub><code>--bg cyber --logo-fx glitch,rgb-split --stickers stars/</code></sub></td>
    <td align="center"><img src="docs/demo/showcase-fire.webp" width="260"><br><b>Inferno</b><br><sub><code>--bg fire --logo-fx heartbeat,shine --overlay embers.mp4</code></sub></td>
    <td align="center"><img src="docs/demo/showcase-club.webp" width="260"><br><b>Club Night</b><br><sub><code>--bg club --logo-fx squash,neon-outline --fx lens-flare,strobe</code></sub></td>
  </tr>
</table>

<h3 align="center">🎨 Background themes</h3>
<p align="center"><sub>Every theme comes with its own logo vibration and screen effects. Mix and match with <code>--logo-fx</code> and <code>--fx</code>.</sub></p>

<table align="center">
  <tr>
    <td align="center"><img src="docs/demo/bg-anime.webp" width="220"><br><b>Anime Sky</b><br><sub><code>--bg anime</code></sub></td>
    <td align="center"><img src="docs/demo/bg-club.webp" width="220"><br><b>Club Night</b><br><sub><code>--bg club</code></sub></td>
    <td align="center"><img src="docs/demo/bg-cyber.webp" width="220"><br><b>Cyber HUD</b><br><sub><code>--bg cyber</code></sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/bg-fire.webp" width="220"><br><b>Inferno</b><br><sub><code>--bg fire</code></sub></td>
    <td align="center"><img src="docs/demo/bg-luxury.webp" width="220"><br><b>Black & Gold</b><br><sub><code>--bg luxury</code></sub></td>
    <td align="center"><img src="docs/demo/bg-manga.webp" width="220"><br><b>Manga</b><br><sub><code>--bg manga</code></sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/bg-ocean.webp" width="220"><br><b>Deep Ocean</b><br><sub><code>--bg ocean</code></sub></td>
    <td align="center"><img src="docs/demo/bg-space.webp" width="220"><br><b>Deep Space</b><br><sub><code>--bg space</code></sub></td>
    <td align="center"><img src="docs/demo/bg-sport.webp" width="220"><br><b>Sport Arena</b><br><sub><code>--bg sport</code></sub></td>
  </tr>
</table>

<h3 align="center">💡 Light styles</h3>

<table align="center">
  <tr>
    <td align="center"><img src="docs/demo/neon-pulse.webp" width="220"><br><b>Neon Pulse</b><br><sub><code>-s neon-pulse</code></sub></td>
    <td align="center"><img src="docs/demo/shockwave.webp" width="220"><br><b>Shockwave</b><br><sub><code>-s shockwave</code></sub></td>
    <td align="center"><img src="docs/demo/laser-storm.webp" width="220"><br><b>Laser Storm</b><br><sub><code>-s laser-storm</code></sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/particle-burst.webp" width="220"><br><b>Particle Burst</b><br><sub><code>-s particle-burst</code></sub></td>
    <td align="center"><img src="docs/demo/glitch.webp" width="220"><br><b>Glitch</b><br><sub><code>-s glitch</code></sub></td>
    <td align="center"><img src="docs/demo/smoke-club.webp" width="220"><br><b>Smoke Club</b><br><sub><code>-s smoke-club</code></sub></td>
  </tr>
</table>

<h3 align="center">🔥 Cheat Code Pack</h3>

<table align="center">
  <tr>
    <td align="center"><img src="docs/demo/hyperdrive.webp" width="220"><br><b>Hyperdrive</b><br><sub><code>-s hyperdrive</code></sub></td>
    <td align="center"><img src="docs/demo/synthwave.webp" width="220"><br><b>Synthwave</b><br><sub><code>-s synthwave</code></sub></td>
    <td align="center"><img src="docs/demo/thunderstrike.webp" width="220"><br><b>Thunderstrike</b><br><sub><code>-s thunderstrike</code></sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/demo/vortex.webp" width="220"><br><b>Vortex</b><br><sub><code>-s vortex</code></sub></td>
    <td align="center"><img src="docs/demo/kaleidoscope.webp" width="220"><br><b>Kaleidoscope</b><br><sub><code>-s kaleidoscope</code></sub></td>
    <td align="center"><img src="docs/demo/supernova.webp" width="220"><br><b>Supernova</b><br><sub><code>-s supernova</code></sub></td>
  </tr>
</table>

<p align="center"><sub>Every demo above was rendered by <code>scripts/make_demos.py</code> from the files in <code>examples/assets/</code> (stickers and embers are drawn in code). The previews have no sound; the real output is a 1080×1920 MP4 with the track.</sub></p>

---

DJs, clubs, bars and indie artists post short music clips every day, but motion design is expensive and online
generators add watermarks or take a subscription. **neondrop** runs on your own computer: give it an MP3 and a
transparent PNG logo, and it renders a 1080×1920 MP4 where everything moves *with* the music. Rings pump on the bass,
shockwaves fire on every kick, lasers strobe on the drop.

## Features

- 🎧 **Real music analysis** with [librosa](https://librosa.org): kicks, bass / mid / high energy, a 32-band spectrum, tempo, beats and **drop detection**
- 🎯 **`--start auto`** finds the drop and starts the clip just before it
- 🌆 **9 animated background themes** (manga, sport, cyber, club, space, fire, ocean, luxury, anime) or **your own image / video**, all driven by the bass
- 💫 **13 logo effects** to combine (shake, RGB split, glitch, 3D tilt, shatter, neon outline...) and **10 screen effects** (zoom blur, impact frames, light leaks, lens flares...)
- 🌟 **Bring your own assets**: an **overlay** (sparks, smoke, dust, light leaks...) that pumps with the bass, and **sticker** PNGs that burst out of the logo on every kick and explode on the drop
- 🎨 **12 built-in light styles**, including the over-the-top **Cheat Code Pack**, and a tiny plugin API to add your own styles, backgrounds and effects
- 💥 **Zoom punch**, flashes and camera shake that hit on every kick and drop
- 🌈 **Palettes** of 2 to 4 colors, or presets (`neon`, `sunset`, `acid`, `ice`, `fire`, `vapor`, `gold`, `mono`)
- ✨ **Pro finish**: anti-aliased edges, multi-layer neon glow, color grade, film grain and a red/blue lens split that hits on the bass
- ⚡ **3 quality levels**: `draft` (fast previews), `high` (smooth supersampled edges, default) and `ultra` (sharpest, 60 fps)
- 📱 **Ready to post**: 9:16 (1080×1920), 1:1, 4:5 or 16:9, 30 or 60 fps, H.264 + AAC with TikTok-friendly BT.709 colors, 1 to 60 s
- 🖱️ **Web UI** with drag and drop, every v2 option (backgrounds, effects, overlay, stickers), a 3-second preview, a progress bar and a download button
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

# v2: a full background theme, with its own logo + screen effects picked for you
neondrop render song.mp3 -l logo.png --bg manga --start auto

# v2: mix and match: luxury background, gold colors, your logo shines and glows, lens flares
neondrop render song.mp3 -l logo.png --bg luxury -p gold --logo-fx shine,neon-outline --fx lens-flare

# v2: your own image or video loop (stock footage, a club photo...) animated with the bass
neondrop render song.mp3 -l logo.png --bg my-loop.mp4 --logo-fx rgb-split --fx zoom-blur,light-leak

# overlay (dust, sparks, smoke on black...) pumping with the bass + stickers bursting out of the logo
neondrop render song.mp3 -l logo.png --bg cyber --overlay sparks.mp4 --stickers my-stickers/
```

Other commands:

```bash
neondrop backgrounds # list background themes
neondrop logo-fx     # list logo effects ("vibrations")
neondrop fx          # list screen effects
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
| `-b, --bg` | `background` | `auto` | A background theme (see below), or an image / video file. `auto` = the style's own backdrop |
| `-s, --style` | `style` | `neon-pulse` (`none` with a background) | Light effects drawn over the background, see the styles below |
| `--logo-fx` | `logo_fx` | picked by the background, else `pulse` | Logo effects, comma separated (`none` to disable) |
| `--logo-fx-intensity` | `logo_fx_intensity` | `1` | 0 = off, 1 = default, 2 = wild |
| `--fx` | `fx` | picked by the background, else none | Screen effects, comma separated (`none` to disable) |
| `--fx-intensity` | `fx_intensity` | `1` | 0 = off, 1 = default, 2 = wild |
| `--overlay` | `overlay` | none | Image / video layered on top of everything, pumping with the bass |
| `--overlay-opacity` | `overlay_opacity` | `0.8` | 0 to 1 |
| `--overlay-blend` | `overlay_blend` | `auto` | `screen` (black = transparent), `alpha` (file transparency), `auto` picks |
| `--stickers` | `stickers` | none | Folder, PNG, or comma list of PNGs that burst out of the logo on the beat |
| `--sticker-size` | `sticker_size` | `0.14` | Sticker width / video width |
| `--sticker-amount` | `sticker_amount` | `1` | 0 = off, 1 = normal, 3 = insane |
| `-p, --palette` | `palette` | `neon` | Preset name or 2-4 hex colors (`"#ff2bd6,#00e5ff"`) |
| `-d, --duration` | `duration` | `15` | Clip length in seconds (1-60) |
| `--start` | `start` | `0` | Start time in seconds, or `auto` to jump to the drop |
| `-a, --aspect` | `aspect` | `9:16` | `9:16`, `1:1`, `4:5` or `16:9` |
| `-W, --width` | `width` | `1080` | Video width in pixels (height follows the aspect) |
| `-Q, --quality` | `quality` | `high` | `draft` (fast), `high` (smooth edges + color grade) or `ultra` (sharpest, 60 fps, ~4× slower than high) |
| `--fps` | `fps` | `30` (`60` in ultra) | Frames per second |
| `--logo-size` | `logo_size` | `0.42` | Logo width as a fraction of the video width |
| `--seed` | `seed` | `0` | Random seed (particles, glitches) |
| `--crf` | `crf` | `17` (`20` draft, `16` ultra) | x264 quality, lower means better and bigger |
| `-o, --output` | `output` | `outputs/<track>-<style>.mp4` | Output file |
| `-c, --config` | | | TOML config file, see [`examples/config.toml`](examples/config.toml) |
| `--preview` | | | 3 s at 540 px wide, `draft` quality |
| `-q, --quiet` | | | Only print the output path |

## Backgrounds (v2)

A background is a full animated scene behind your logo. It hits on every kick and explodes on the drop.

| Background | What you get |
|---|---|
| `manga` | Shonen manga page: focus lines rushing to the logo, screentones, ink splats, negative impact frames on the drop |
| `sport` | Night arena: sweeping floodlights, a crowd of camera flashes, glossy court, confetti on the drop |
| `cyber` | Sci-fi HUD: rotating rings driven by the spectrum, data rain, holographic panels, glitch storm on the drop |
| `club` | Packed club: LED wall, moving-head beams through haze, a crowd jumping on the kicks, strobes on the drop |
| `space` | Drifting nebula, a ringed planet, 3D stars that jump to warp speed on the drop |
| `fire` | Rising flames framing the logo, embers bursting on kicks, a flame eruption on the drop |
| `ocean` | Underwater god rays, caustics, bubbles, a light shockwave on the drop |
| `luxury` | Black marble with gold veins, gold bokeh, light sweeps, a burst of gold dust on the drop |
| `anime` | Pastel anime sky, clouds, sun rays and sakura petals swirling on the beat |
| *your file* | Any image or video (`.png .jpg .webp .gif .mp4 .mov .webm`): zoom punch on kicks, light pumping with the bass, color flash on the drop |

## Logo effects (v2)

Combine as many as you like: `--logo-fx shake,rgb-split`.

| Effect | What it does |
|---|---|
| `pulse` | The classic beat: the logo punches bigger on every kick |
| `shake` | Nervous camera-style shake on kicks, wild on the drop |
| `rgb-split` | Red / green / blue copies fly apart on each kick and snap back |
| `glitch` | Torn horizontal slices and color blocks on hits |
| `wobble` | Liquid jelly waves following the bass |
| `tilt-3d` | Real perspective tilt rocking with the beat |
| `echo` | Fading colored ghost trails |
| `shine` | A glossy light sweep across the logo on kicks |
| `hologram` | Tint, scanlines, flicker and glitch lines |
| `shatter` | Explodes into shards on the drop, then reassembles |
| `neon-outline` | Glowing neon contour pumping with the bass |
| `squash` | Cartoon squash-and-stretch bounce on each kick |
| `heartbeat` | Double "lub-dub" pulse locked to the beat |

## Screen effects (v2)

The "wow" layer on top of everything, quiet between hits: `--fx zoom-blur,light-leak`.

| Effect | What it does |
|---|---|
| `zoom-blur` | Radial speed blur on kicks and the drop |
| `impact-frame` | Anime-style negative / ink impact frames on the drop |
| `light-leak` | Warm film light leaks drifting at the edges, flaring on kicks |
| `strobe` | Beat-locked strobes, only in the hottest parts |
| `camera-shake` | Whole-frame shake and tilt on hits |
| `ripple` | A refracting shockwave ring from the center |
| `chroma-burst` | Strong radial RGB split with a zoom punch |
| `vhs` | Retro tape: tracking lines, color bleed, jolts on kicks |
| `lens-flare` | Anamorphic streaks and ghosts flaring on kicks |
| `film-burn` | A hot film burn sweeping across on the drop |

## Overlays and stickers

Bring your own assets (Freepik, Envato, your own designs...):

- **`--overlay file`**: a layer on top of the whole video. Use footage **on a black background**
  (dust, sparks, smoke, light leaks, bokeh: it is blended in "screen" mode, black disappears) or a
  file **with transparency** (PNG frame, WebM / MOV with alpha). It gets brighter on every kick
  and explodes on the drop. Videos loop.
- **`--stickers folder/`**: transparent PNGs (flames, stars, lightning, emojis, money...). A few
  pop out of the logo on every kick and a big burst explodes on the drop; they spin, fall and fade.

> License note: stock files are fine in **your own videos** under their license, but never commit
> them to this repo: keep them in a local folder (e.g. `assets/`, git-ignored) and pass the path.

## Styles

Styles are light effects drawn over the background (or with their own backdrop when no background is picked).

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
