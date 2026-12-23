import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
REPO = Path(__file__).resolve().parent.parent

from video_eye.model import agent_instructions_text


def test_agent_instructions_need_no_api_key():
    txt = agent_instructions_text("demo.mp4", 9.0, 0.1, 90)
    assert "No API key" in txt
    assert "frame_00001.jpg" in txt and "90 frames" in txt
    assert "your own vision" in txt


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_pack_command_creates_agent_readable_pack(tmp_path):
    import numpy as np

    video = tmp_path / "one_sec.mp4"
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", "320x180", "-r", "15", "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
        stdin=subprocess.PIPE)
    for i in range(15):
        frame = np.zeros((180, 320, 3), dtype=np.uint8)
        frame[:, :] = (0, 0, 255)
        frame[60:100, 20 + i * 8:60 + i * 8] = (255, 0, 0)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    assert proc.wait(timeout=300) == 0

    out = tmp_path / "pack"
    env = {k: v for k, v in os.environ.items()
           if k not in ("VIDEO_EYE_API_KEY", "OPENAI_API_KEY")}
    r = subprocess.run(
        [sys.executable, "-m", "video_eye.cli", "pack", str(video),
         "--interval", "0.1", "--no-dedupe", "--out", str(out)],
        capture_output=True, text=True, cwd=str(REPO), env=env, timeout=300)
    assert r.returncode == 0, r.stderr
    assert (out / "AGENT_README.md").is_file()
    assert (out / "ai_context.txt").is_file()
    assert "No API key" in (out / "AGENT_README.md").read_text(encoding="utf-8")
    frames = sorted((out / "frames").glob("*.jpg"))
    assert len(frames) == 10  # 1s at 0.1s intervals


def test_doctor_passes_without_api_key():
    env = {k: v for k, v in os.environ.items()
           if k not in ("VIDEO_EYE_API_KEY", "OPENAI_API_KEY")}
    r = subprocess.run([sys.executable, "-m", "video_eye.cli", "doctor"],
                       capture_output=True, text=True, cwd=str(REPO), env=env, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "no key needed" in r.stdout
