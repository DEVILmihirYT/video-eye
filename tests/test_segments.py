import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from video_eye.segment import PRESETS, segments_from_scores

FPS = 10.0


def scores(duration=10.0, bursts=((2.0, 4.0, 5.0, 0.05),)):
    """bursts: (start, end, mean_diff, fraction)"""
    n = int(duration * FPS)
    times = [i / FPS for i in range(n)]
    md = [0.1] * n
    fr = [0.0] * n
    for s, e, m, f in bursts:
        for i, t in enumerate(times):
            if s <= t < e:
                md[i], fr[i] = m, f
    return times, md, fr


def test_detects_two_movements():
    times, md, fr = scores(bursts=((2.0, 4.0, 5.0, 0.05), (6.0, 7.0, 8.0, 0.08)))
    segs = segments_from_scores(times, md, fr, PRESETS["ultra"], duration=10.0)
    motion = [s for s in segs if s.reason == "motion"]
    assert len(motion) == 2, segs
    assert abs(motion[0].start - 2.0) < 0.3
    assert abs(motion[1].start - 6.0) < 0.3


def test_tiny_movement_detected_at_ultra_not_low():
    # a 1-inch hand move: very small mean-diff and pixel fraction
    times, md, fr = scores(bursts=((3.0, 3.8, 0.9, 0.004),))
    ultra = [s for s in segments_from_scores(times, md, fr, PRESETS["ultra"], 10.0)
             if s.reason == "motion"]
    low = [s for s in segments_from_scores(times, md, fr, PRESETS["low"], 10.0)
           if s.reason == "motion"]
    assert len(ultra) == 1
    assert len(low) == 0


def test_static_video_is_one_segment():
    times, md, fr = scores(bursts=())
    segs = segments_from_scores(times, md, fr, PRESETS["ultra"], duration=10.0)
    assert len(segs) == 1 and segs[0].reason == "static"


def test_micro_blip_is_rejected():
    times, md, fr = scores(bursts=((2.0, 2.1, 9.0, 0.2),))  # one analysis frame
    segs = segments_from_scores(times, md, fr, PRESETS["ultra"], duration=10.0)
    assert [s for s in segs if s.reason == "motion"] == []
