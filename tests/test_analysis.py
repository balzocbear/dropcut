import numpy as np
import pytest

from neondrop.analysis import AnalysisError, analyze, find_best_start


def test_features_have_one_value_per_frame(beat_wav):
    f = analyze(beat_wav, fps=30)
    assert f.n_frames == pytest.approx(12 * 30, abs=1)
    for arr in (f.energy, f.bass, f.mid, f.high, f.kick, f.drop, f.hype, f.beat_phase):
        assert len(arr) == f.n_frames
        assert np.all(arr >= 0) and np.all(arr <= 1.0001)
    assert f.spectrum.shape == (f.n_frames, 32)


def test_tempo_and_kicks(beat_wav):
    f = analyze(beat_wav, fps=30)
    assert f.tempo == pytest.approx(120, rel=0.05) or f.tempo == pytest.approx(60, rel=0.05)
    # 24 beats in 12 s at 120 BPM
    assert 18 <= len(f.kick_times) <= 26
    gaps = np.diff(f.kick_times)
    assert np.median(gaps) == pytest.approx(0.5, abs=0.05)


def test_drop_is_detected(drop_wav):
    f = analyze(drop_wav, fps=30)
    assert len(f.drop_times) >= 1
    assert f.drop_times[0] == pytest.approx(8.0, abs=1.0)


def test_best_start_lands_before_the_drop(drop_wav):
    start = find_best_start(drop_wav, duration=8.0)
    assert 2.0 <= start <= 8.0


def test_start_past_end_is_a_clear_error(beat_wav):
    with pytest.raises(AnalysisError, match="start"):
        analyze(beat_wav, start=60)


def test_missing_file(tmp_path):
    with pytest.raises(AnalysisError, match="not found"):
        analyze(tmp_path / "nope.mp3")
