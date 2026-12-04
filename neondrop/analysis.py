"""Audio analysis: turn a track into per-video-frame features.

Everything a style needs is computed once, up front, and stored as arrays
with one value per video frame:

* ``energy``   overall loudness (RMS), 0..1
* ``bass``     20-150 Hz band, 0..1
* ``mid``      150-2000 Hz band, 0..1
* ``high``     2-11 kHz band, 0..1
* ``spectrum`` 32 mel bands per frame, 0..1
* ``kick``     envelope that jumps to 1 on each kick and decays quickly
* ``onset``    True on the frame where a kick starts
* ``drop``     envelope that jumps to 1 on each detected drop and decays slowly
* ``hype``     slowly smoothed energy, good for "how intense is this section"
* ``beat_phase`` position between two beats, 0..1
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import librosa
import numpy as np

ANALYSIS_SR = 22050
HOP = 512
N_FFT = 2048
SPECTRUM_BANDS = 32


class AnalysisError(RuntimeError):
    pass


@dataclass
class Features:
    fps: int
    duration: float
    tempo: float
    energy: np.ndarray
    bass: np.ndarray
    mid: np.ndarray
    high: np.ndarray
    spectrum: np.ndarray
    kick: np.ndarray
    onset: np.ndarray
    drop: np.ndarray
    hype: np.ndarray
    beat_phase: np.ndarray
    kick_times: list[float] = field(default_factory=list)
    drop_times: list[float] = field(default_factory=list)
    beat_times: list[float] = field(default_factory=list)

    @property
    def n_frames(self) -> int:
        return len(self.energy)

    def summary(self) -> dict:
        return {
            "duration": round(self.duration, 2),
            "fps": self.fps,
            "frames": self.n_frames,
            "tempo_bpm": round(self.tempo, 1),
            "kicks": len(self.kick_times),
            "beats": len(self.beat_times),
            "drops": [round(t, 2) for t in self.drop_times],
            "mean_energy": round(float(self.energy.mean()), 3),
        }

    def to_json(self) -> str:
        data = self.summary()
        data["kick_times"] = [round(t, 3) for t in self.kick_times]
        data["beat_times"] = [round(t, 3) for t in self.beat_times]
        return json.dumps(data, indent=2)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _normalize(x: np.ndarray, lo_pct: float = 5, hi_pct: float = 98) -> np.ndarray:
    """Map an array to 0..1 using robust percentiles."""
    lo, hi = np.percentile(x, [lo_pct, hi_pct])
    if hi - lo < 1e-9:
        return np.zeros_like(x, dtype=np.float32)
    return np.clip((x - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)


def _band_db(power: np.ndarray, freqs: np.ndarray, lo: float, hi: float) -> np.ndarray:
    idx = (freqs >= lo) & (freqs < hi)
    band = power[idx].sum(axis=0) if idx.any() else np.zeros(power.shape[1])
    return librosa.power_to_db(band + 1e-10, ref=1.0)


def _follow(x: np.ndarray, release: float) -> np.ndarray:
    """Envelope follower: instant attack, exponential release (per frame)."""
    out = np.empty_like(x)
    prev = 0.0
    for i, v in enumerate(x):
        prev = max(float(v), prev * release)
        out[i] = prev
    return out


def _smooth(x: np.ndarray, frames: int) -> np.ndarray:
    frames = max(1, int(frames))
    kernel = np.ones(frames) / frames
    return np.convolve(np.pad(x, (frames // 2, frames - frames // 2 - 1), mode="edge"), kernel, mode="valid")


def _impulse_envelope(times: list[float], n: int, fps: int, tau: float) -> np.ndarray:
    """1.0 at each event, exponential decay with time constant tau (seconds)."""
    env = np.zeros(n, dtype=np.float32)
    t = np.arange(n) / fps
    for event in times:
        mask = t >= event
        env[mask] = np.maximum(env[mask], np.exp(-(t[mask] - event) / tau))
    return env


def detect_drops(intensity: np.ndarray, fps: int, window: float = 2.0,
                 min_gap: float = 8.0, threshold: float = 0.22) -> list[int]:
    """Find frames where intensity jumps from a calm section to a loud one."""
    w = max(1, int(window * fps))
    n = len(intensity)
    if n < 2 * w:
        return []
    csum = np.concatenate([[0.0], np.cumsum(intensity)])
    scores = np.zeros(n)
    for i in range(w // 2, n - w // 2):
        a, b = max(0, i - w), min(n, i + w)
        before = (csum[i] - csum[a]) / (i - a)
        after = (csum[b] - csum[i]) / (b - i)
        if after > 0.55:
            scores[i] = after - before
    drops: list[int] = []
    gap = int(min_gap * fps)
    for i in np.argsort(scores)[::-1]:
        if scores[i] < threshold:
            break
        if all(abs(i - d) >= gap for d in drops):
            drops.append(int(i))
    return sorted(drops)


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #


def load_audio(path: str | Path, start: float = 0.0, duration: float | None = None,
               sr: int = ANALYSIS_SR) -> tuple[np.ndarray, int]:
    path = Path(path)
    if not path.is_file():
        raise AnalysisError(f"Audio file not found: {path}")
    try:
        total = librosa.get_duration(path=str(path))
    except Exception as exc:
        raise AnalysisError(f"Could not read audio file {path.name}: {exc}") from exc
    if start >= total:
        raise AnalysisError(f"start={start:g}s is past the end of {path.name} ({total:.1f}s long)")
    try:
        y, sr = librosa.load(str(path), sr=sr, mono=True, offset=float(start), duration=duration)
    except Exception as exc:  # librosa raises many different types here
        raise AnalysisError(f"Could not read audio file {path.name}: {exc}") from exc
    if y.size < sr // 10:
        raise AnalysisError(
            f"Not enough audio in {path.name} after start={start:.1f}s "
            "(is the start time past the end of the track?)"
        )
    return y, sr


def track_duration(path: str | Path) -> float:
    return float(librosa.get_duration(path=str(path)))


def find_best_start(path: str | Path, duration: float) -> float:
    """Pick a start time so the clip catches the most exciting moment (the drop)."""
    total = track_duration(path)
    if total <= duration:
        return 0.0
    y, sr = librosa.load(str(path), sr=11025, mono=True)
    fps = 10
    hop = sr // fps
    rms = librosa.feature.rms(y=y, frame_length=hop * 2, hop_length=hop)[0]
    intensity = _normalize(librosa.amplitude_to_db(rms + 1e-9))
    drops = detect_drops(intensity, fps, window=4.0, min_gap=10.0, threshold=0.15)
    if drops:
        anchor = drops[0] / fps
    else:  # no clear drop: center the clip on the loudest region
        anchor = float(np.argmax(_smooth(intensity, int(duration * fps)))) / fps
    lead_in = min(duration * 0.35, 6.0)
    return round(float(np.clip(anchor - lead_in, 0.0, total - duration)), 2)


def analyze(path: str | Path, fps: int = 30, start: float = 0.0,
            duration: float | None = None) -> Features:
    """Analyze an audio file and return per-frame features for `fps` video."""
    y, sr = load_audio(path, start=start, duration=duration)
    length = len(y) / sr
    n = max(1, int(round(length * fps)))
    frame_times = np.arange(n) / fps

    stft = np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP))
    power = stft**2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)
    stft_times = librosa.frames_to_time(np.arange(stft.shape[1]), sr=sr, hop_length=HOP)

    def to_frames(x: np.ndarray) -> np.ndarray:
        return np.interp(frame_times, stft_times, x).astype(np.float32)

    # loudness and frequency bands
    rms = librosa.feature.rms(S=stft, frame_length=N_FFT)[0]
    energy = _normalize(to_frames(librosa.amplitude_to_db(rms + 1e-9)))
    bass = _normalize(to_frames(_band_db(power, freqs, 20, 150)))
    mid = _normalize(to_frames(_band_db(power, freqs, 150, 2000)))
    high = _normalize(to_frames(_band_db(power, freqs, 2000, 11000)))

    # sections and drops are found on the unsmoothed loudness
    intensity = _smooth(0.5 * bass + 0.5 * energy, int(1.0 * fps))
    intensity = _normalize(intensity, 10, 95)

    # visual smoothing: snappy attack, smooth release
    energy = _follow(energy, 0.90)
    bass = _follow(bass, 0.80)
    mid = _follow(mid, 0.85)
    high = _follow(high, 0.75)

    # 32-band mel spectrum, normalized globally so quiet bands stay quiet
    mel = librosa.feature.melspectrogram(S=power, sr=sr, n_mels=SPECTRUM_BANDS, fmax=11000)
    mel_db = librosa.power_to_db(mel + 1e-10, ref=np.max)
    spectrum = np.stack([to_frames(band) for band in mel_db], axis=1)
    spectrum = _normalize(spectrum, 30, 99.5)

    # kicks: onsets in the low end only
    low = librosa.power_to_db(power[freqs < 160] + 1e-10)
    onset_env = librosa.onset.onset_strength(S=low, sr=sr, hop_length=HOP)
    kick_times = librosa.onset.onset_detect(
        onset_envelope=onset_env, sr=sr, hop_length=HOP, units="time",
        delta=0.15, wait=int(0.12 * sr / HOP),
    ).tolist()
    kick = _impulse_envelope(kick_times, n, fps, tau=0.16)
    onset = np.zeros(n, dtype=bool)
    for t in kick_times:
        onset[min(n - 1, int(round(t * fps)))] = True

    # tempo and beats
    tempo, beat_times = librosa.beat.beat_track(y=y, sr=sr, hop_length=HOP, units="time")
    tempo = float(np.atleast_1d(tempo)[0]) if np.size(tempo) else 0.0
    beat_times = np.asarray(beat_times, dtype=float)
    beat_phase = np.zeros(n, dtype=np.float32)
    if len(beat_times) >= 2:
        idx = np.clip(np.searchsorted(beat_times, frame_times, side="right") - 1, 0, len(beat_times) - 2)
        prev, nxt = beat_times[idx], beat_times[idx + 1]
        beat_phase = np.clip((frame_times - prev) / np.maximum(nxt - prev, 1e-6), 0, 1).astype(np.float32)
    elif tempo > 0:
        beat_phase = ((frame_times * tempo / 60.0) % 1.0).astype(np.float32)

    # sections and drops
    hype = _smooth(energy, int(1.5 * fps)).astype(np.float32)
    drop_frames = detect_drops(intensity, fps)
    drop_times = [f / fps for f in drop_frames]
    drop = _impulse_envelope(drop_times, n, fps, tau=1.2)

    return Features(
        fps=fps, duration=length, tempo=tempo,
        energy=energy, bass=bass, mid=mid, high=high, spectrum=spectrum,
        kick=kick, onset=onset, drop=drop, hype=hype, beat_phase=beat_phase,
        kick_times=[float(t) for t in kick_times], drop_times=drop_times,
        beat_times=beat_times.tolist(),
    )
