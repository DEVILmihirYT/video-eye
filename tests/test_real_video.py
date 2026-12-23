"""Integration: generate a synthetic video with two small movements, segment it with ffmpeg."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from video_eye import segment_video

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def make_video(path: Path) -> None:
    # static blue scene; a small red box moves at 2-4s, holds, moves again 6-7s.
    # Frames are generated with numpy and piped to ffmpeg (no filter-expression luck needed).
    import numpy as np

    def box_x(t: float) -> int:
        if t < 2.0:
            return 100
        if t < 4.0:
            return int(100 + 90 * (t - 2.0) / 2.0)
        if t < 6.0:
            return 190
        if t < 7.0:
            return int(190 + 150 * (t - 6.0))
        return 340

    w, h, fps, dur = 640, 360, 30, 9
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)],
        stdin=subprocess.PIPE)
    for i in range(fps * dur):
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        frame[:, :] = (0, 0, 255)  # blue
        x = box_x(i / fps)
        frame[150:198, x:x + 48] = (255, 0, 0)  # red box
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    assert proc.wait(timeout=300) == 0


def test_motion_segments_found_in_real_video(tmp_path):
    video = tmp_path / "synthetic.mp4"
    make_video(video)
    segs, _ = segment_video(str(video), "ultra")
    motion = [s for s in segs if s.reason.startswith("motion")]
    assert motion, f"no motion segments found: {segs}"
    starts = [s.start for s in motion]
    assert any(1.5 <= s <= 2.6 for s in starts), starts   # first (small) movement
    assert any(5.5 <= s <= 6.6 for s in starts), starts   # second movement
