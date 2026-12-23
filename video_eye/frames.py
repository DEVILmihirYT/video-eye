"""Representative frame extraction + timestamp contact sheet."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .segment import Segment


def fmt_ts(sec: float) -> str:
    m, s = divmod(max(0.0, sec), 60)
    return f"{int(m):02d}:{s:05.2f}"


def desired_times(seg: Segment) -> list[float]:
    """Which timestamps inside one segment are worth showing the model."""
    d = seg.duration
    if d <= 0.2:
        return [seg.peak_time]
    if d < 1.0:
        pts = [seg.start + 0.05, seg.peak_time, max(seg.start, seg.end - 0.05)]
    elif d < 3.0:
        pts = [seg.start + 0.05, seg.peak_time, max(seg.start, seg.end - 0.05)]
    elif d < 8.0:
        pts = [seg.start + 0.05, seg.start + d * 0.33, seg.peak_time, seg.end - 0.05]
    else:
        pts = [seg.start + 0.05, seg.start + d * 0.25, seg.peak_time,
               seg.start + d * 0.75, seg.end - 0.05]
    # de-dupe near-identical timestamps, keep order
    out: list[float] = []
    for t in pts:
        t = round(min(max(t, seg.start), max(seg.start, seg.end - 0.01)), 3)
        if not out or abs(t - out[-1]) > 0.15:
            out.append(t)
    return out


def allocate_frame_budget(segments: list[Segment], max_frames: int) -> list[list[float]]:
    """Per-segment timestamps, trimmed to a global frame budget.

    The peak-motion frame of every segment is protected; extra context
    frames are dropped first. If there are more segments than frames, only
    the highest-motion segments survive (kept in chronological order).
    """
    per = [desired_times(s) for s in segments]
    total = sum(len(x) for x in per)
    if total <= max_frames:
        return per
    if len(segments) > max_frames:
        keep = set(sorted(range(len(segments)),
                          key=lambda i: segments[i].peak_score, reverse=True)[:max_frames])
        # aligned with `segments`: dropped segments get an empty list
        return [[s.peak_time] if i in keep else [] for i, s in enumerate(segments)]
    # repeatedly drop the non-peak frame from the segment with most frames
    while sum(len(x) for x in per) > max_frames:
        idx = max(range(len(per)), key=lambda i: len(per[i]))
        if len(per[idx]) <= 1:
            break
        peak = segments[idx].peak_time
        # drop the element farthest from the peak
        drop = max(range(len(per[idx])), key=lambda j: abs(per[idx][j] - peak))
        per[idx].pop(drop)
    return per


def fixed_times(duration: float, interval: float = 0.1) -> list[float]:
    """Timestamps for fixed-interval clipping: 0, interval, 2*interval, ...

    Standard fps-sampling semantics: every t strictly inside the video
    (a frame exactly at t=duration does not exist). E.g. a 2.0s video at
    0.1s interval gives 20 frames: 0.0, 0.1, ..., 1.9.
    """
    import math
    if interval <= 0:
        raise ValueError("interval must be > 0")
    if duration <= 0:
        return [0.0]
    count = int(math.ceil(duration / interval - 1e-9))
    return [round(i * interval, 3) for i in range(count)]


def chunk_fixed_times(times: list[float], duration: float,
                      chunk_sec: float = 1.0) -> tuple[list[Segment], list[list[float]]]:
    """Group fixed-interval timestamps into prompt segments (default 1s chunks).

    Pure grouping helper: Segment i covers [i*chunk_sec, (i+1)*chunk_sec)
    (last chunk clamped to duration) and holds the fixed times inside it.
    """
    if chunk_sec <= 0:
        raise ValueError("chunk_sec must be > 0")
    segments: list[Segment] = []
    per_seg: list[list[float]] = []
    if not times:
        return segments, per_seg
    start = 0.0
    idx = 0
    while start < duration:
        end = min(duration, start + chunk_sec)
        group = [t for t in times[idx:] if t < end or (end >= duration and t <= duration)]
        if group:
            idx += len(group)
            mid = group[len(group) // 2]
            segments.append(Segment(
                index=len(segments), start=round(group[0], 3), end=round(end, 3),
                peak_time=mid, peak_score=0.0, peak_fraction=0.0, reason="fixed"))
            per_seg.append(group)
        start = round(start + chunk_sec, 6)
    return segments, per_seg


def extract_fixed_frames(video_path: str, interval: float = 0.1,
                         out_dir: str | Path = "clipped_frames",
                         width: int = 768) -> list[str]:
    """Fast single-pass extraction: one ffmpeg run, a frame every `interval` sec.

    Files: frame_00001.jpg ... (first frame ~= t=0). Filenames carry only the
    sequence number; use fixed_times(duration, interval) for the timestamps.
    """
    out = Path(out_dir)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    fps = 1.0 / interval
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", video_path,
        "-vf", f"fps={fps:.6g},scale='min({width},iw)':-2", "-q:v", "3",
        str(out / "frames" / "frame_%05d.jpg"),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        raise RuntimeError(f"fixed frame extraction failed: {r.stderr.strip()[:400]}")
    return sorted(str(p) for p in (out / "frames").glob("frame_*.jpg"))


# --- near-duplicate removal -------------------------------------------------
# A frame is dropped only if it is (almost) identical to the last KEPT frame:
# mean abs pixel diff below `mean_min` AND changed-pixel fraction below
# `frac_min`. Comparing against the last kept frame (not the previous
# extracted frame) means a slow movement — say a hand drifting one inch over
# a second — accumulates until it becomes visible, then that frame is kept.
# Truly static stretches collapse to a single frame.
DEDUPE_MEAN_MIN = 0.15     # mean abs diff (0-255 scale) vs last kept frame
DEDUPE_FRAC_MIN = 0.0005   # fraction of pixels changed by more than 18


def _gray_small(path: str, size: tuple[int, int] = (160, 90)):
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("L")
    im.thumbnail(size)
    if im.size != size:  # pad to a fixed comparative size
        canvas = Image.new("L", size, 0)
        canvas.paste(im, (0, 0))
        im = canvas
    return np.asarray(im, dtype=np.uint8)


def filter_near_duplicate_frames(items: list[tuple[str, float]],
                                 mean_min: float = DEDUPE_MEAN_MIN,
                                 frac_min: float = DEDUPE_FRAC_MIN):
    """items: [(path, timestamp)] in chronological order.

    Returns (kept_items, dropped_count). The first frame is always kept.
    Does not delete files — callers decide what to do with dropped paths.
    """
    import numpy as np
    kept: list[tuple[str, float]] = []
    last = None
    dropped = 0
    for path, t in items:
        arr = _gray_small(path)
        if last is None:
            kept.append((path, t))
            last = arr
            continue
        diff = np.abs(arr.astype(np.int16) - last.astype(np.int16))
        if float(diff.mean()) >= mean_min or float((diff > 18).mean()) >= frac_min:
            kept.append((path, t))
            last = arr
        else:
            dropped += 1
    return kept, dropped


def extract_frame(video_path: str, t: float, out_path: str | Path, width: int = 768) -> str:
    out = str(out_path)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", video_path,
        "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2", "-q:v", "3", out,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not Path(out).is_file():
        raise RuntimeError(f"frame extract @{t:.2f}s failed: {r.stderr.strip()[:300]}")
    return out


def make_contact_sheet(items: list[tuple[str, str]], out_path: str | Path,
                       thumb_w: int = 320, cols: int = 4) -> str:
    """items: [(image_path, label)] -> labelled grid image for human preview."""
    from PIL import Image, ImageDraw

    if not items:
        raise ValueError("no frames for contact sheet")
    label_h = 22
    rows = (len(items) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * thumb_w, rows * (thumb_w * 9 // 16 + label_h)), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    for i, (img_path, label) in enumerate(items):
        x, y = (i % cols) * thumb_w, (i // cols) * (thumb_w * 9 // 16 + label_h)
        try:
            im = Image.open(img_path).convert("RGB")
            im.thumbnail((thumb_w, thumb_w * 9 // 16))
            sheet.paste(im, (x, y))
        except Exception:
            pass
        draw.text((x + 6, y + thumb_w * 9 // 16 + 5), label, fill=(255, 255, 0))
    out = str(out_path)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out
