import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from video_eye.frames import chunk_fixed_times, fixed_times


def test_fixed_times_every_point_one_second():
    # standard fps semantics: t strictly inside the video (no frame exists at t=duration)
    times = fixed_times(1.0, 0.1)
    assert times == [round(i * 0.1, 3) for i in range(10)]


def test_fixed_times_partial_tail():
    assert fixed_times(1.05, 0.1)[-1] == 1.0
    assert len(fixed_times(1.05, 0.1)) == 11
    assert fixed_times(0.0, 0.1) == [0.0]
    with pytest.raises(ValueError):
        fixed_times(1.0, 0)


def test_fixed_prompt_tells_model_how_video_was_clipped():
    from video_eye.model import build_messages, clip_context_text
    from video_eye.segment import Segment

    segs = [Segment(0, 0.0, 1.0, reason="fixed"), Segment(1, 1.0, 2.0, reason="fixed")]
    times = [fixed_times(2.0, 0.1)[:10], fixed_times(2.0, 0.1)[10:]]
    msgs = build_messages("what happens?", segs, [[], []], times, ["", ""],
                          mode="fixed", interval=0.1, duration=2.0)
    system = msgs[0]["content"]
    assert "20 frames" in system and "every 0.1 seconds" in system and "10 fps" in system
    assert "regardless of motion" in system
    first_user_text = msgs[1]["content"][0]["text"]
    assert "20 frames" in first_user_text

    ctx = clip_context_text("demo.mp4", 2.0, 0.1, 20)
    assert "20 frames" in ctx and "frame_00002.jpg = 0.10s" in ctx


def test_chunking_groups_by_second():
    segs, per = chunk_fixed_times(fixed_times(2.0, 0.1), 2.0, chunk_sec=1.0)
    assert [len(x) for x in per] == [10, 10]
    assert all(s.reason == "fixed" for s in segs)
    assert segs[0].start == 0.0 and segs[-1].end == 2.0


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_fixed_mode_end_to_end(tmp_path):
    import numpy as np
    from video_eye import analyze_video

    video = tmp_path / "two_sec.mp4"
    w, h, fps = 320, 180, 15
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
        stdin=subprocess.PIPE)
    for i in range(2 * fps):
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        frame[:, :] = (0, 0, 255)
        x = int(20 + 100 * (i / (2 * fps)))
        frame[60:100, x:x + 40] = (255, 0, 0)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    assert proc.wait(timeout=300) == 0

    out = tmp_path / "out"
    res = analyze_video(str(video), question=None, mode="fixed", interval=0.1,
                        call_model=False, with_audio=False, out_dir=str(out))
    all_times = [t for seg in res.segment_times for t in seg]
    assert all_times == fixed_times(res.info["duration"], 0.1)
    assert len(all_times) == 20  # 0.0, 0.1, ..., 1.9
    saved = [f for seg in res.segment_frames for f in seg]
    assert len(saved) == 20 and all(Path(f).is_file() for f in saved)
    assert res.mode == "fixed" and res.interval == 0.1
