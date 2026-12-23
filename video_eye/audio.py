"""Audio extraction + Whisper transcription (API first, optional local)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def extract_wav(video_path: str, out_path: str | Path) -> str | None:
    """16 kHz mono wav for Whisper. Returns None if the video has no audio."""
    out = str(out_path)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", video_path, "-vn",
           "-ac", "1", "-ar", "16000", out]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not Path(out).is_file() or Path(out).stat().st_size < 1000:
        return None
    return out


def transcribe_local(wav_path: str, model_size: str = "base") -> list[dict]:
    """Optional offline path; needs `pip install faster-whisper` (heavy on phone)."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise RuntimeError(
            "local Whisper needs faster-whisper: pip install faster-whisper "
            "(or use --audio-mode api)"
        ) from e
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(wav_path, vad_filter=True)
    return [{"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
            for s in segments if s.text.strip()]


def attach_transcript(segments, transcript: list[dict]) -> list[str]:
    """For each video segment, the speech that overlaps it."""
    out: list[str] = []
    for seg in segments:
        parts = [t["text"] for t in transcript
                 if t.get("end", 0) > seg.start and t.get("start", 0) < seg.end]
        out.append(" ".join(parts).strip())
    return out


def warn(msg: str) -> None:
    print(f"warning: {msg}", file=sys.stderr)
