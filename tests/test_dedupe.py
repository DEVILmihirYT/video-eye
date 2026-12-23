import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
REPO = Path(__file__).resolve().parent.parent

from video_eye.frames import filter_near_duplicate_frames


def _img(path: Path, box_x: int):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (320, 180), (0, 0, 255))
    ImageDraw.Draw(im).rectangle([box_x, 60, box_x + 40, 100], fill=(255, 0, 0))
    im.save(path, quality=95)


def test_identical_frames_dropped_moved_frame_kept(tmp_path):
    a = tmp_path / "a.jpg"; _img(a, 50)
    b = tmp_path / "b.jpg"; _img(b, 50)          # identical to a
    c = tmp_path / "c.jpg"; _img(c, 56)          # small visible shift
    d = tmp_path / "d.jpg"; _img(d, 56)          # identical to c
    kept, dropped = filter_near_duplicate_frames(
        [(str(a), 0.0), (str(b), 0.1), (str(c), 0.2), (str(d), 0.3)])
    assert [t for _, t in kept] == [0.0, 0.2]
    assert dropped == 2


def test_slow_movement_accumulates_until_visible(tmp_path):
    # box creeps 1px per frame: each step alone is tiny, but against the last
    # KEPT frame the drift accumulates and a frame is kept once visible.
    items = []
    for i in range(12):
        p = tmp_path / f"f{i:02d}.jpg"
        _img(p, 50 + i)
        items.append((str(p), round(i * 0.1, 2)))
    kept, dropped = filter_near_duplicate_frames(items)
    kept_times = [t for _, t in kept]
    assert kept_times[0] == 0.0
    assert dropped > 0                 # some near-identical frames dropped
    assert kept_times[-1] >= 1.0       # ...but the end position is represented
    # (the final 1px step from the last kept frame is below threshold, correctly)
    assert len(kept) >= 2


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_clip_command_removes_static_duplicates(tmp_path):
    video = tmp_path / "static.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "color=c=blue:s=320x180:d=1:r=30", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", str(video)],
        check=True, timeout=120)
    out = tmp_path / "clipped"
    r = subprocess.run(
        [sys.executable, "-m", "video_eye.cli", "clip", str(video),
         "--interval", "0.1", "--out", str(out)],
        capture_output=True, text=True, cwd=str(REPO), timeout=300)
    assert r.returncode == 0, r.stderr
    manifest = json.loads((out / "clip_manifest.json").read_text(encoding="utf-8"))
    assert manifest["extracted_frames"] == 10
    assert manifest["duplicates_removed"] == 9
    assert manifest["total_frames"] == 1
    assert len(list((out / "frames").glob("*.jpg"))) == 1
    assert "exact duplicates" in (out / "ai_context.txt").read_text(encoding="utf-8")
    assert "duplicates removed" in r.stdout


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_analyze_fixed_dedupes_but_keeps_moving_part(tmp_path):
    import numpy as np
    from video_eye import analyze_video

    video = tmp_path / "half_static.mp4"
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", "320x180", "-r", "15", "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
        stdin=subprocess.PIPE)
    # 0-1s static box; 1-2s box moves right every frame
    for i in range(30):
        frame = np.zeros((180, 320, 3), dtype=np.uint8)
        frame[:, :] = (0, 0, 255)
        x = 40 if i < 15 else int(40 + (i - 15) * 8)
        frame[60:100, x:x + 40] = (255, 0, 0)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    assert proc.wait(timeout=300) == 0

    out = tmp_path / "out"
    res = analyze_video(str(video), question=None, mode="fixed", interval=0.1,
                        call_model=False, with_audio=False, out_dir=str(out))
    all_times = [t for seg in res.segment_times for t in seg]
    assert res.duplicates_removed > 0
    assert len(all_times) < 20                      # static duplicates gone
    assert all_times[0] == 0.0
    assert any(t >= 1.0 for t in all_times)         # moving half represented
    man = json.loads((out / "segments.json").read_text(encoding="utf-8"))
    assert man["duplicates_removed"] == res.duplicates_removed
    assert man["total_frames"] == len(all_times)
    # kept frame files actually exist; dropped ones were deleted
    for seg in res.segment_frames:
        for f in seg:
            assert Path(f).is_file()
