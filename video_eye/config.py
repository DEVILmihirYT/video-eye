"""Configuration for many AI providers, via env vars or a .env file.

Design goal: download -> run. If the user has *any* provider's key in their
environment (OPENAI_API_KEY, ANTHROPIC_API_KEY, GEMINI_API_KEY, ...), the
tool auto-detects the provider and fills in endpoint + a sane default
vision model. Explicit VIDEO_EYE_* settings always win over presets.
`anthropic` is special: Claude's native Messages API is not
OpenAI-compatible, so the client translates requests for it (see model.py).
Everything else listed here speaks the OpenAI-compatible chat format.
"""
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
class ProviderPreset:
    base_url: str
    model: str
    key_envs: tuple[str, ...] = ()
    key_required: bool = True
    note: str = ""


PROVIDERS: dict[str, ProviderPreset] = {
    "openai": ProviderPreset(
        "https://api.openai.com/v1", "gpt-4o-mini",
        ("OPENAI_API_KEY",)),
    "anthropic": ProviderPreset(
        "https://api.anthropic.com/v1", "claude-sonnet-4-5",
        ("ANTHROPIC_API_KEY",), note="native Messages API (translated by client)"),
    "gemini": ProviderPreset(
        "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash",
        ("GEMINI_API_KEY", "GOOGLE_API_KEY"), note="OpenAI-compatible endpoint; frames mode"),
    "openrouter": ProviderPreset(
        "https://openrouter.ai/api/v1", "google/gemini-2.5-flash",
        ("OPENROUTER_API_KEY",)),
    "groq": ProviderPreset(
        "https://api.groq.com/openai/v1", "meta-llama/llama-4-scout-17b-16e-instruct",
        ("GROQ_API_KEY",)),
    "xai": ProviderPreset(
        "https://api.x.ai/v1", "grok-2-vision-1212",
        ("XAI_API_KEY",)),
    "mistral": ProviderPreset(
        "https://api.mistral.com/v1", "pixtral-12b-2409",
        ("MISTRAL_API_KEY",)),
    "qwen": ProviderPreset(
        "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "qwen-vl-max",
        ("DASHSCOPE_API_KEY",)),
    "deepseek": ProviderPreset(
        "https://api.deepseek.com/v1", "deepseek-chat",
        ("DEEPSEEK_API_KEY",), note="note: deepseek-chat is text-only; pick a vision model via --model"),
    # Local servers: no key at all.
    "ollama": ProviderPreset(
        "http://localhost:11434/v1", "llava",
        (), key_required=False, note="local Ollama; pull a vision model first (e.g. ollama pull llava)"),
    "lmstudio": ProviderPreset(
        "http://localhost:1234/v1", "local-model",
        (), key_required=False, note="local LM Studio server"),
}

# Auto-detect order when provider=auto and no generic VIDEO_EYE_API_KEY given.
_AUTODETECT_ORDER = ("anthropic", "gemini", "openrouter", "groq", "openai",
                     "xai", "mistral", "qwen", "deepseek")


def _first_env(names: tuple[str, ...]) -> str:
    for n in names:
        v = os.environ.get(n)
        if v:
            return v
    return ""


@dataclass
class Config:
    provider: str = "openai"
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
        overrides = {k: v for k, v in (overrides or {}).items() if v is not None}
        provider = str(overrides.pop("provider", None)
                       or os.environ.get("VIDEO_EYE_PROVIDER", "auto")).lower()
        generic_key = os.environ.get("VIDEO_EYE_API_KEY", "")
        explicit_base = os.environ.get("VIDEO_EYE_BASE_URL", "")
        explicit_model = os.environ.get("VIDEO_EYE_MODEL", "")

        if provider == "auto":
            detected = ""
            if not generic_key:
                for name in _AUTODETECT_ORDER:
                    if _first_env(PROVIDERS[name].key_envs):
                        detected = name
                        break
            provider = detected or "openai"

        if provider not in PROVIDERS:
            raise ValueError(
                f"unknown provider {provider!r}; choose 'auto' or one of {sorted(PROVIDERS)}")

        preset = PROVIDERS[provider]
        key = generic_key or _first_env(preset.key_envs) \
            or (os.environ.get("OPENAI_API_KEY", "") if provider == "openai" else "")

        cfg = cls(
            provider=provider,
            base_url=(explicit_base or preset.base_url).rstrip("/"),
            api_key=key,
            model=explicit_model or preset.model,
            max_frames=int(os.environ.get("VIDEO_EYE_MAX_FRAMES", "48")),
            max_segments=int(os.environ.get("VIDEO_EYE_MAX_SEGMENTS", "60")),
            native_video=os.environ.get("VIDEO_EYE_NATIVE_VIDEO", "").lower() in ("1", "true", "yes"),
            transcribe_model=os.environ.get("VIDEO_EYE_TRANSCRIBE_MODEL", "whisper-1"),
            timeout=float(os.environ.get("VIDEO_EYE_TIMEOUT", "300")),
        )
        for k, v in overrides.items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
        cfg.base_url = str(cfg.base_url).rstrip("/")
        cfg.provider = str(cfg.provider).lower()
        if cfg.provider not in PROVIDERS:
            raise ValueError(
                f"unknown provider {cfg.provider!r}; choose 'auto' or one of {sorted(PROVIDERS)}")
        return cfg

    def require(self) -> None:
        preset = PROVIDERS[self.provider]
        if not self.api_key and preset.key_required:
            keys = ", ".join(preset.key_envs) or "VIDEO_EYE_API_KEY"
            raise RuntimeError(
                f"No API key set for provider {self.provider!r}. Export {keys} "
                "(or VIDEO_EYE_API_KEY), or put it in a .env file / --env. "
                "Tip: agent mode (`video-eye pack`) needs no key at all. See README."
            )
