"""Configuration for any OpenAI-compatible API, via env vars or a .env file."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: str | Path | None = None) -> None:
    """Minimal .env loader (KEY=value). Real env vars always win."""
    candidates = [Path(path)] if path else [Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"]
    for cand in candidates:
        if cand and cand.is_file():
            for line in cand.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key, val = key.strip(), val.strip().strip('"').strip("'")
                os.environ.setdefault(key, val)
            return


@dataclass
class Config:
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    model: str = "gpt-4o-mini"
    max_frames: int = 48
    max_segments: int = 60
    native_video: bool = False          # send the file itself instead of frames
    transcribe_model: str = "whisper-1"
    timeout: float = 300.0

    @classmethod
    def from_env(cls, overrides: dict | None = None) -> "Config":
        load_dotenv()
        cfg = cls(
            base_url=os.environ.get("VIDEO_EYE_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
            api_key=os.environ.get("VIDEO_EYE_API_KEY") or os.environ.get("OPENAI_API_KEY", ""),
            model=os.environ.get("VIDEO_EYE_MODEL", "gpt-4o-mini"),
            max_frames=int(os.environ.get("VIDEO_EYE_MAX_FRAMES", "48")),
            max_segments=int(os.environ.get("VIDEO_EYE_MAX_SEGMENTS", "60")),
            native_video=os.environ.get("VIDEO_EYE_NATIVE_VIDEO", "").lower() in ("1", "true", "yes"),
            transcribe_model=os.environ.get("VIDEO_EYE_TRANSCRIBE_MODEL", "whisper-1"),
            timeout=float(os.environ.get("VIDEO_EYE_TIMEOUT", "300")),
        )
        for k, v in (overrides or {}).items():
            if v is not None and hasattr(cfg, k):
                setattr(cfg, k, v)
        cfg.base_url = str(cfg.base_url).rstrip("/")
        return cfg

    def require(self) -> None:
        if not self.api_key:
            raise RuntimeError(
                "No API key set. Export VIDEO_EYE_API_KEY (or OPENAI_API_KEY), "
                "or put it in a .env file / --env. See README."
            )
