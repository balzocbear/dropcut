"""Film burn: an overexposed, burning band of hot orange-to-white light sweeps across the
frame on the drop (and licks in faintly from an edge on the biggest kicks)."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

from neondrop import fx
from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import add_light, drop_frames, kick_strengths, mix, ramp_lut, warmest
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext

DOWN = 6  # the burn is pure soft light: built at 1/6 resolution
SWEEP = 0.75  # seconds the drop burn takes to cross the frame
KICK_BURN = 0.4  # seconds of a kick burn


@SCREEN_FX.register
class FilmBurn(ScreenEffect):
    name = "film-burn"
    title = "Film burn"
    description = "Overexposed warm film burn sweeping across the frame on the drop."

    def setup(self) -> None:
        f = self.features
        self.sw, self.sh = max(4, self.width // DOWN), max(4, self.height // DOWN)
        sw, sh = self.sw, self.sh
        self.noise = [fx.value_noise((sw, sh), octaves=5, seed=self.seed * 3 + k).astype(np.float32)
                      for k in range(2)]
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
        self.u, self.v = xx / max(1, sw - 1), yy / max(1, sh - 1)
        warm = warmest(self.palette)
        self.lut = ramp_lut(((0.0, (0, 0, 0)), (0.12, (60, 5, 0)), (0.32, mix((230, 60, 6), warm, 0.25)),
                             (0.55, (255, 160, 45)), (0.75, (255, 228, 170)), (1.0, (255, 255, 252))))
        # events: (start frame, duration s, strength, direction angle, noise variant)
        rng = np.random.default_rng(self.seed * 991 + 7)
        self.events: list[tuple[float, float, float, float, int]] = []
        for d in drop_frames(f):
            self.events.append((d / f.fps, SWEEP, 1.0, rng.uniform(0, 2 * math.pi), 0))
        if len(f.kick_times) and self.intensity > 0:
            power = kick_strengths(f)
            thr = max(0.7, float(np.quantile(power, 0.85)))
            last = -1e9
            drops = [e[0] for e in self.events]
            for t, p in zip(f.kick_times, power):
                if p < thr or t - last < 1.6 or any(-0.2 < t - d < SWEEP + 0.6 for d in drops):
                    continue
                last = t
                self.events.append((t, KICK_BURN, 0.4 * p, rng.uniform(0, 2 * math.pi), 1))
        self.events.sort()

    def active(self, t: float) -> list[tuple[float, float, float, float, int]]:
        return [(t - t0, dur, k, ang, var) for t0, dur, k, ang, var in self.events if 0 <= t - t0 < dur]

    def burn_field(self, age: float, dur: float, strength: float, ang: float, var: int) -> np.ndarray:
        x = age / dur  # 0..1 life of the burn
        noise = self.noise[var]
        # coordinate along the sweep direction, 0 at the side it comes from, ~1 at the other
        ca, sa = math.cos(ang), math.sin(ang)
        p = (self.u - 0.5) * ca + (self.v - 0.5) * sa * (self.sh / self.sw)
        p = (p - p.min()) / max(1e-6, float(p.max() - p.min()))
        if var == 0:  # drop: the band crosses the whole frame
            front = -0.25 + 1.6 * (1 - (1 - x) ** 2)  # fast in, slowing down
            width = 0.18 + 0.12 * x
        else:  # kick: licks in from one edge and recedes
            front = 0.28 * math.sin(math.pi * x)
            width = 0.12
        d = p - front + (noise - 0.5) * 0.6  # ragged, organic edge
        band = np.exp(-(d / width) ** 2) ** 0.7
        trail = np.where(d < 0, 0.4 * np.exp(d / 0.25), 0.0)  # what it passed glows on
        fade = (1 - x) ** 1.4 if var == 0 else math.sin(math.pi * x)
        m = np.maximum(band, trail) * (0.65 + 0.7 * noise * noise)
        # overexposure flash: early in the drop burn the whole frame lifts a bit
        lift = 0.42 * math.exp(-x / 0.06) if var == 0 else 0.0
        return np.clip((m * fade + lift) * strength * min(1.6, self.intensity), 0, 1)

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0:
            return frame
        live = self.active(ctx.t)
        if not live:
            return frame
        m = None
        for ev in live:
            f = self.burn_field(*ev)
            m = f if m is None else np.maximum(m, f)
        if float(m.max()) < 0.02:
            return frame
        burn = Image.fromarray((m * 255).astype(np.uint8), "L").convert("RGB").point(self.lut)
        return add_light(frame, burn, "add")
