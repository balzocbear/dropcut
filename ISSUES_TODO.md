# Issues to open after publishing

Ready-to-paste "good first issue" tickets. Create each with the labels `good first issue` and `help wanted`.

---

## 1. New style: "Spectrum Bars"

**Labels:** `good first issue`, `style`

Classic equalizer bars along the bottom of the frame (and mirrored at the top), reacting to the 32-band spectrum.

**What to do**
- Create `neondrop/styles/spectrum_bars.py` with a `SpectrumBars` style (`name = "spectrum-bars"`).
- Use `ctx.spectrum` (32 values in 0..1) for bar heights and `self.gradient(i / 31)` for colors.
- Add small "peak caps" that fall slowly after each hit (keep them in `setup()` state).
- Register it in `_BUILTINS`, add it to `tests/test_styles.py` and to the README table.

**Hints:** `CONTRIBUTING.md` → "Adding a style". `neon_pulse.py` already reads the spectrum.

---

## 2. Add a `--text` option to overlay an event name

**Labels:** `good first issue`, `enhancement`

Venues want the event name or date under the logo, like `FRIDAY 12.12`.

**What to do**
- Add `text: str | None` and `text_color` to `RenderOptions` and the CLI (`--text`, `--text-color`).
- In `render_frame()`, draw the text centered below the logo with `ImageFont.load_default(size=...)`.
  Allow a custom `.ttf` with `--font`.
- Make it pulse slightly with `ctx.kick` (scale or brightness).
- Add a text field in the web UI form.
- Test: render a frame with text and assert pixels changed under the logo.

---

## 3. Batch mode: render every style in one command

**Labels:** `good first issue`, `cli`

**What to do**
- Accept `--style all` (or a comma-separated list) in `neondrop render`.
- Analyze the audio **once** and reuse the `Features` for each style (`iter_frames` already takes them).
- Name outputs `<track>-<style>.mp4` and print a summary table at the end.
- Add a test with two styles at tiny resolution.

**Bonus:** a `--jobs N` flag that renders styles in parallel with `concurrent.futures.ProcessPoolExecutor`.
