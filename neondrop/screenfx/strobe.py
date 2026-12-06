"""Club strobe: white / palette flashes locked to the kicks, only in the loudest parts and
on the drop. A short black gap follows each flash, like a real strobe.

The flash rate is capped (MIN_GAP), and quiet sections never strobe, so it stays a
punctuation, not a seizure test.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from neondrop.screenfx import SCREEN_FX
from neondrop.screenfx._util import drop_frames, smoothstep
from neondrop.screenfx.base import ScreenEffect
from neondrop.styles.base import FrameContext

MIN_GAP = 0.17  # seconds between two flashes: at most ~6 flashes per second


@SCREEN_FX.register
class Strobe(ScreenEffect):
    name = "strobe"
    title = "Strobe"
    description = "Beat-locked white and color strobe flashes on the drop and the loudest parts."

    def setup(self) -> None:
        f = self.features
        n, fps = f.n_frames, f.fps
        self.plan: dict[int, tuple[float, int]] = {}  # frame -> (amount, color slot); <0 = gap
        if self.intensity <= 0 or n == 0:
            return
        hype_thr = max(0.5, float(np.quantile(f.hype, 0.8))) - 0.08 * (self.intensity - 1)
        gate = np.array([max(smoothstep(0.3, 0.7, float(f.drop[i])),
                             smoothstep(hype_thr, hype_thr + 0.12, float(f.hype[i]))) for i in range(n)])
        hits: list[tuple[int, float]] = []
        for t in f.kick_times:
            i = min(n - 1, int(round(t * fps)))
            if gate[i] > 0.05:
                hits.append((i, float(gate[i])))
        # right after the drop: a burst on every half beat for two beats (wild: four)
        beat = 60.0 / f.tempo if f.tempo > 0 else 0.5
        for d in drop_frames(f):
            steps = 4 if self.intensity < 1.5 else 8
            for k in range(steps):
                i = int(round(d + k * beat / 2 * fps))
                if 0 <= i < n:
                    hits.append((i, 1.0 - 0.06 * k))
        hits.sort()
        last = -1e9
        slot = 0
        for i, g in hits:
            if (i - last) / fps < MIN_GAP:
                continue
            last = i
            amount = min(1.0, g) * min(1.0, 0.55 + 0.45 * self.intensity)
            self.plan[i] = (amount, slot)
            slot += 1
            if i + 1 < n and (i + 1) not in self.plan:
                self.plan[i + 1] = (-amount, slot)  # the black gap right after the flash

    def apply(self, ctx: FrameContext, frame: Image.Image) -> Image.Image:
        if self.intensity <= 0 or ctx.index not in self.plan:
            return frame
        amount, slot = self.plan[ctx.index]
        if amount < 0:  # gap: drop the exposure, the next flash hits harder
            k = 1.0 + amount * 0.55
            return frame.point([int(v * k) for v in range(256)] * 3)
        # every other flash is white, the others take the palette colors in turn
        color = (255, 255, 255) if slot % 2 == 0 else self.color(slot // 2)
        # screen the color over the frame: blacks jump to the flash color, highlights burn
        # to white, so it reads as an overexposed hit and not as a grey wash
        a = (0.92 if slot % 2 == 0 else 0.8) * amount
        lut = []
        for c in color:
            k = a * c / 255.0
            lut += [min(255, int(v + (255 - v) * k + 0.5)) for v in range(256)]
        return frame.point(lut)
