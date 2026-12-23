"""Motion-triggered video segmentation.

Instead of sampling at a fixed interval (1 frame/sec), this module watches
every analysis frame and starts a new segment the moment motion is detected
inside a scene -- even a hand moving a single inch. A segment ends when
motion stops. ``segment.py`` is deliberately pure (scores in -> segments out)
so the state machine can be unit tested without ffmpeg.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from statistics import median


@dataclass
class Segment:
    index: int
    start: float
    end: float
    peak_time: float = 0.0
    peak_score: float = 0.0        # peak mean abs-diff inside the segment
    peak_fraction: float = 0.0     # peak fraction of moved pixels
    reason: str = "motion"

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass
class SegParams:
    # thresholds (fractions are of all pixels in the downscaled frame)
    abs_mean_min: float            # never trigger below this mean-diff
    mean_k: float                  # noise-adaptive multiplier
    frac_min: float                # fraction-of-pixels trigger
    start_frames: int = 2          # consecutive motion frames to open a segment
    end_gap_sec: float = 0.5       # quiet time that closes a segment
    min_dur: float = 0.3           # drop/merge shorter segments
    merge_gap: float = 0.4         # merge segments closer than this
    max_seg_sec: float = 20.0      # split very long segments
    analysis_fps: float = 10.0
    analysis_w: int = 160
    analysis_h: int = 90


PRESETS: dict[str, SegParams] = {
    # "1 inch of hand movement" sensitivity. Noise-adaptive floor below.
    "ultra": SegParams(abs_mean_min=0.5, mean_k=1.8, frac_min=0.002),
    "balanced": SegParams(abs_mean_min=1.5, mean_k=2.5, frac_min=0.01),
    "low": SegParams(abs_mean_min=3.0, mean_k=4.0, frac_min=0.03),
}


def _thresholds(mean_diffs: list[float], p: SegParams) -> tuple[float, float]:
    if not mean_diffs:
        return p.abs_mean_min, p.frac_min
    med = median(mean_diffs)
    mad = median([abs(x - med) for x in mean_diffs]) or 0.0
    thr_mean = max(p.abs_mean_min, med + p.mean_k * max(mad, med * 0.5, 0.05))
    return thr_mean, p.frac_min


def segments_from_scores(
    times: list[float],
    mean_diffs: list[float],
    fractions: list[float],
    params: SegParams | None = None,
    duration: float | None = None,
) -> list[Segment]:
    """State machine: scores (one per analysis frame) -> motion segments."""
    p = params or PRESETS["ultra"]
    if duration is None:
        duration = (times[-1] + 1.0 / p.analysis_fps) if times else 0.0
    if not times:
        return []
    thr_mean, thr_frac = _thresholds(mean_diffs, p)
    is_motion = [
        (md > thr_mean and md > p.abs_mean_min) or fr > thr_frac
        for md, fr in zip(mean_diffs, fractions)
    ]
    dt = 1.0 / p.analysis_fps

    raw: list[Segment] = []
    # Leading static segment (context before first movement)
    first_motion = next((i for i, m in enumerate(is_motion) if m), None)
    if first_motion is None:
        return [Segment(0, 0.0, round(duration, 3), reason="static")]
    if times[first_motion] > 1.0:
        raw.append(Segment(0, 0.0, times[first_motion], reason="static"))

    i, n = 0, len(times)
    end_gap_frames = max(1, round(p.end_gap_sec * p.analysis_fps))
    while i < n:
        if not is_motion[i]:
            i += 1
            continue
        # require start_frames consecutive motion frames (debounce flicker)
        j = i
        run = 0
        while j < n and run < p.start_frames:
            run = run + 1 if is_motion[j] else 0
            if run == 0:
                i = j + 1
                break
            j += 1
        else:
            start_idx = j - p.start_frames
            # extend until end_gap_frames quiet frames in a row
            quiet = 0
            k = j
            while k < n and quiet < end_gap_frames:
                quiet = quiet + 1 if not is_motion[k] else 0
                k += 1
            end_idx = k - quiet - 1
            seg_times = times[start_idx:end_idx + 1]
            seg_scores = mean_diffs[start_idx:end_idx + 1]
            peak_i = seg_scores.index(max(seg_scores)) if seg_scores else 0
            raw.append(Segment(
                index=len(raw),
                start=round(times[start_idx], 3),
                end=round(times[end_idx] + dt, 3),
                peak_time=round(seg_times[peak_i], 3) if seg_times else times[start_idx],
                peak_score=round(max(seg_scores), 4) if seg_scores else 0.0,
                peak_fraction=round(max(fractions[start_idx:end_idx + 1] or [0.0]), 4),
                reason="motion",
            ))
            i = k
            continue
        continue

    # Merge segments separated by tiny gaps (one movement, split by micro-pause)
    merged: list[Segment] = []
    for s in raw:
        if merged and s.start - merged[-1].end < p.merge_gap and merged[-1].reason == s.reason == "motion":
            prev = merged[-1]
            if s.peak_score > prev.peak_score:
                prev.peak_time, prev.peak_score = s.peak_time, s.peak_score
            prev.peak_fraction = max(prev.peak_fraction, s.peak_fraction)
            prev.end = s.end
        else:
            merged.append(s)

    # Drop too-short motion blips, split over-long segments
    out: list[Segment] = []
    for s in merged:
        if s.reason == "motion" and s.duration < p.min_dur:
            continue
        if s.duration > p.max_seg_sec:
            t = s.start
            while t < s.end:
                piece_end = min(s.end, t + p.max_seg_sec)
                out.append(Segment(len(out), round(t, 3), round(piece_end, 3),
                                   peak_time=s.peak_time, peak_score=s.peak_score,
                                   peak_fraction=s.peak_fraction, reason=s.reason + ":split"))
                t = piece_end
        else:
            s.index = len(out)
            out.append(s)
    if not out:
        out = [Segment(0, 0.0, round(duration, 3), reason="static")]
    for idx, s in enumerate(out):
        s.index = idx
    return out


def analyze_motion_scores(video_path: str, params: SegParams,
                          probe_duration: float | None = None) -> tuple[list[float], list[float], list[float], float]:
    """Run ffmpeg, stream downscaled grayscale frames, return per-frame scores."""
    import subprocess
    import numpy as np

    fps, w, h = params.analysis_fps, params.analysis_w, params.analysis_h
    cmd = [
        "ffmpeg", "-v", "error", "-i", video_path,
        "-vf", f"fps={fps},scale={w}:{h},format=gray",
        "-f", "rawvideo", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    frame_size = w * h
    times: list[float] = []
    mean_diffs: list[float] = []
    fractions: list[float] = []
    from collections import deque
    history: deque = deque(maxlen=4)  # ~0.3s of frames at 10fps: catches slow small moves
    idx = 0
    assert proc.stdout is not None
    while True:
        buf = proc.stdout.read(frame_size)
        if len(buf) < frame_size:
            break
        frame = np.frombuffer(buf, dtype=np.uint8).copy()
        if history:
            diff = np.abs(frame.astype(np.int16) - history[-1].astype(np.int16))
            md, fr = float(diff.mean()), float((diff > 18).mean())
            if len(history) >= 4:
                lag = np.abs(frame.astype(np.int16) - history[0].astype(np.int16))
                md = max(md, float(lag.mean()) / 3.0)
                fr = max(fr, float((lag > 18).mean()) / 3.0)
            mean_diffs.append(md)
            fractions.append(fr)
            times.append(idx / fps)
        history.append(frame)
        idx += 1
    err = proc.stderr.read().decode("utf-8", "ignore") if proc.stderr else ""
    proc.wait()
    if proc.returncode != 0 and not times:
        raise RuntimeError(f"ffmpeg analysis failed: {err.strip()[:500]}")
    duration = probe_duration or (idx / fps)
    return times, mean_diffs, fractions, duration


def segment_video(video_path: str, sensitivity: str = "ultra",
                  params_override: dict | None = None,
                  duration: float | None = None) -> tuple[list[Segment], SegParams]:
    from dataclasses import replace
    base = PRESETS.get(sensitivity)
    if base is None:
        raise ValueError(f"unknown sensitivity {sensitivity!r}; choose from {sorted(PRESETS)}")
    p = replace(base, **params_override) if params_override else base
    times, mds, frs, dur = analyze_motion_scores(video_path, p, duration)
    return segments_from_scores(times, mds, frs, p, dur), p
