# Contributing to neondrop

Thanks for helping! Whether it's a new style, a bug fix or a typo, every contribution counts.

## Setup (5 minutes)

```bash
git clone https://github.com/thainange/neondrop.git
cd neondrop
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -e .
neondrop doctor                   # checks ffmpeg
pytest -q                        # should be all green
```

## Adding a style

1. Create `neondrop/styles/my_style.py`:

   ```python
   from PIL import ImageDraw
   from neondrop.styles import Style, register
   from neondrop.styles.base import FrameContext

   @register
   class MyStyle(Style):
       name = "my-style"                       # CLI name, lowercase-with-dashes
       title = "My Style"                      # shown in the web UI
       description = "One sentence that sells it."

       def setup(self):
           ...                                 # optional: state that lives across frames

       def draw(self, ctx: FrameContext, layer):
           d = ImageDraw.Draw(layer)           # black RGB layer, gets a bloom glow
           ...
   ```

2. Add the module name to `_BUILTINS` in `neondrop/styles/__init__.py`.
3. Preview it: `neondrop render examples/assets/demo-track.mp3 -l examples/assets/logo.png -s my-style --start auto --preview`
4. Add it to the parametrized list in `tests/test_styles.py` and to the styles table in the README.
5. Generate its demo (animated WebP in `docs/demo/`): `python scripts/make_demos.py my-style`.

Tips:

- Multiply sizes by `self.s` and place things relative to `self.width` / `self.height`, never at fixed
  pixel positions: with `--quality high` or `ultra` the layer is drawn 1.5× or 2× bigger, then shrunk
  for smooth edges.
- The layer is **additive**: darker color = dimmer light. Use `scale(color, brightness)`.
- `background()`, `logo_transform()` and `post()` are optional hooks; see `neondrop/styles/base.py`.

### Backgrounds, logo effects and screen effects (v2)

Same idea, three more plugin folders. Drop one file in the folder, decorate the class, done: modules are
discovered automatically (files starting with `_` are private helpers and are skipped).

| Kind | Folder | Base class and rules | Decorator |
|---|---|---|---|
| Background theme | `neondrop/backgrounds/` | `backgrounds/base.py` | `@BACKGROUNDS.register` |
| Logo effect | `neondrop/logofx/` | `logofx/base.py` | `@LOGO_FX.register` |
| Screen effect | `neondrop/screenfx/` | `screenfx/base.py` (must be thread-safe: no state in `apply`) | `@SCREEN_FX.register` |

Each base file explains the hooks, the frame budget and what to react to. Add a test next to the existing
`tests/test_backgrounds_*.py`, `tests/test_logofx.py` or `tests/test_screenfx.py`.
- Keep it fast: aim for under 100 ms per 1080×1920 frame on a laptop.

### Shipping a style as a separate package

Expose it through an entry point and neondrop picks it up automatically:

```toml
[project.entry-points."neondrop.styles"]
my-style = "my_package.styles:MyStyle"
```

## Pull requests

- One topic per PR, with a short description (and a GIF for visual changes 🙏).
- Run `pytest -q` before pushing.
- Code, comments and messages in English. Follow the existing style (type hints, small functions).
- Don't commit generated videos or personal media. `.gitignore` already covers `outputs/`.

## Reporting bugs

Open an issue with your OS, Python version, the output of `neondrop doctor`, the exact command and the full error.

By contributing you agree that your work is released under the [MIT license](LICENSE).
