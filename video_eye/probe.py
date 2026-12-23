"""ffprobe wrapper: duration / streams / resolution."""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass


@dataclass
class VideoInfo:
    path: str
    duration: float
    width: int = 0
    height: int = 0
    fps: float = 0.0
    has_audio: bool = False
    has_video: bool = False

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def probe_video(path: str) -> VideoInfo:
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path!r}: {r.stderr.strip()[:400]}")
    data = json.loads(r.stdout or "{}")
    fmt = data.get("format", {})
    info = VideoInfo(path=path, duration=float(fmt.get("duration") or 0.0))
    for s in data.get("streams", []):
        if s.get("codec_type") == "video":
            info.has_video = True
            info.width = int(s.get("width") or 0)
            info.height = int(s.get("height") or 0)
            rate = s.get("avg_frame_rate") or "0/1"
            try:
                num, den = rate.split("/")
                info.fps = float(num) / float(den) if float(den) else 0.0
            except Exception:
                pass
        elif s.get("codec_type") == "audio":
            info.has_audio = True
    return info
