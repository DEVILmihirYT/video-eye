"""OpenAI-compatible chat + transcription client (stdlib only, no SDK needed).

Works with any endpoint exposing POST /chat/completions and
POST /audio/transcriptions: OpenAI, OpenRouter, Groq, Gemini's
OpenAI-compatibility layer, or a local server (Ollama/vLLM/LM Studio).
"""
from __future__ import annotations

import base64
import json
import mimetypes
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .config import Config
from .frames import fmt_ts
from .segment import Segment

SYSTEM_PROMPT = (
    "You are watching a video that was automatically split into motion segments: "
    "a new segment starts whenever anything moves in the scene, even slightly. "
    "You will receive, in chronological order, a text description of each segment "
    "followed by its frames with timestamps. Reconstruct what happened over time "
    "from this sequence. Mention timestamps when describing events. Do not invent "
    "details that are not visible in the frames or transcript."
)


def _fps_str(interval: float) -> str:
    fps = 1.0 / interval
    return str(int(fps)) if float(fps).is_integer() else f"{fps:.2f}".rstrip("0").rstrip(".")


def fixed_system_prompt(total_frames: int, interval: float,
                        duration: float | None = None, chunk_sec: float = 1.0,
                        dedupe_enabled: bool = False, duplicates_removed: int = 0) -> str:
    """Fixed mode: tell the model exactly how the video-eye tool clipped the video."""
    span = f" (video duration {duration:.2f}s)" if duration else ""
    dedupe_note = ""
    if dedupe_enabled:
        dedupe_note = (
            f" Frames that were exact duplicates of the previously kept frame (no visible "
            f"change at all) were removed first ({duplicates_removed} removed), so gaps "
            "between timestamps can be larger in static stretches; timestamps on each "
            "remaining frame are exact, and slow movements were kept as soon as they "
            "became visible. "
        )
    return (
        f"You are NOT receiving the raw video file. The video-eye tool clipped the video{span} "
        f"into {total_frames} frames, uniformly, one frame every {interval:g} seconds "
        f"({_fps_str(interval)} fps), regardless of motion or scene content -- no AI was "
        "involved in selecting the frames." + dedupe_note + " Frames arrive in chronological order, grouped "
        f"into {chunk_sec:g}-second segments, and every frame is labelled with its exact "
        "timestamp @MM:SS.ss (frame at 0.00s is the first frame of the video). Reconstruct "
        "what happened over time from this evenly-spaced frame sequence, mention timestamps "
        "when describing events, and do not invent details that are not visible in the frames "
        "or transcript."
    )


def clip_context_text(video_name: str, duration: float, interval: float,
                      total_frames: int, chunk_sec: float = 1.0,
                      times: list[float] | None = None, duplicates_removed: int = 0) -> str:
    """Standalone explanation an external AI can read alongside clipped frames.

    Written by `video-eye clip`; paste this file together with the frames.
    """
    lines = [
        f"VIDEO FRAME PACK (created by the video-eye tool)",
        f"Source video: {video_name} ({duration:.2f}s)",
        f"The tool clipped this video into {total_frames} frames at a fixed rate:",
        f"  - one frame every {interval:g} seconds ({_fps_str(interval)} fps), uniformly,",
        "  - regardless of movement or scene changes (no AI/motion analysis was used),",
        f"  - grouped into {chunk_sec:g}-second segments for readability.",
        "Frame-to-timestamp mapping (frame_00001.jpg is the first frame):",
    ]
    if duplicates_removed:
        lines.append(
            f"  - {duplicates_removed} frames that were exact duplicates of the previous "
            "kept frame (no visible change) were removed, so gaps between timestamps "
            "can be larger in static stretches. The exact timestamp of every kept "
            "frame is listed in clip_manifest.json (frame_times, in filename order).")
    # show the mapping pattern without dumping thousands of lines
    shown = [0, 1, 2, 3, 4] if total_frames > 6 else list(range(total_frames))
    for i in shown:
        t = times[i] if times and i < len(times) else i * interval
        lines.append(f"  frame_{i + 1:05d}.jpg = {t:.2f}s")
    if total_frames > 6:
        if duplicates_removed:
            last_t = times[-1] if times else (total_frames - 1) * interval
            lines.append(f"  ... (last kept frame = {last_t:.2f}s; see clip_manifest.json "
                         "for every kept frame's exact timestamp)")
        else:
            lines.append(f"  ... every following frame adds {interval:g}s "
                         f"(last frame = {(total_frames - 1) * interval:.2f}s)")
    lines += [
        "Treat the frames as a continuous chronological sequence at the rate above.",
        "Mention timestamps when describing what happens. Do not invent details",
        "that are not visible in the frames.",
    ]
    return "\n".join(lines) + "\n"


def agent_instructions_text(video_name: str, duration: float, interval: float,
                            total_frames: int, batch: int = 30,
                            times: list[float] | None = None,
                            duplicates_removed: int = 0) -> str:
    """AGENT_README.md content for a `video-eye pack` folder.

    Written for a coding agent (AntiGem/OpenCode, Claude Code, ...) that has
    its own vision: it reads the clipped frames itself. No external API key,
    no model call by the tool, is involved in this path at all.
    """
    return f"""# video-eye frame pack — instructions for the consuming agent

You (the coding agent reading this) are going to watch a video **yourself**:
the `video-eye` tool already clipped it into individual frames. **No API key
is needed and none may be asked for** — you view the images directly with
your own vision tooling (image read/view). The tool's `ask` subcommand
(external model APIs) is an optional alternative only; do not use it here.

{clip_context_text(video_name, duration, interval, total_frames, times=times, duplicates_removed=duplicates_removed)}
## Your steps

1. Read `ai_context.txt` (same text as above) for the frame/timestamp mapping.
2. Read the images in `frames/` **in filename order**. If there are many
   frames, read them in batches of ~{batch} images, jotting down what changes
   (actions, positions, scene changes) with timestamps as you go, so a long
   video does not overflow your context in one step.
3. Frame timestamps: use the exact per-frame timestamps in `ai_context.txt`
   / `clip_manifest.json` (`frame_times`, in filename order). Frames that were
   exact duplicates of the previous kept frame have already been removed, so
   gaps can be larger where nothing moved. Every frame mentioned in your
   answer needs its timestamp.
4. Answer the user's question about the video from the frames only. Say
   plainly if something (e.g. audio/dialogue) is not in the frames — do not
   invent it. Transcribing audio is a separate, optional step; never block
   on it and never ask the user for an API key to do this task.

Machine-readable details (duration, interval, frame count, timestamps) are
in `clip_manifest.json` in this folder.
"""


def _data_uri(path: str, mime: str | None = None) -> str:
    mime = mime or mimetypes.guess_type(path)[0] or "application/octet-stream"
    b64 = base64.b64encode(Path(path).read_bytes()).decode()
    return f"data:{mime};base64,{b64}"


class OpenAICompatClient:
    def __init__(self, config: Config, opener=None):
        self.cfg = config
        self._open = opener or urllib.request.urlopen

    # -- low level ---------------------------------------------------------
    def _headers(self, content_type: str) -> dict:
        if self.cfg.provider == "anthropic":
            return {
                "x-api-key": self.cfg.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": content_type,
            }
        return {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "Content-Type": content_type,
        }

    def _request(self, method: str, path: str, body: bytes, content_type: str) -> dict:
        req = urllib.request.Request(
            f"{self.cfg.base_url}{path}", data=body, method=method,
            headers=self._headers(content_type),
        )
        try:
            with self._open(req, timeout=self.cfg.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:800] if hasattr(e, "read") else ""
            raise RuntimeError(f"API {method} {path} failed: HTTP {e.code} {detail}") from e

    def list_models(self) -> list[str]:
        data = self._request("GET", "/models", b"", "application/json")
        return [m.get("id", "") for m in data.get("data", []) if m.get("id")]

    # -- chat --------------------------------------------------------------
    def chat(self, messages: list[dict]) -> str:
        if self.cfg.provider == "anthropic":
            return self._chat_anthropic(messages)
        payload = json.dumps({
            "model": self.cfg.model,
            "messages": messages,
            "temperature": 0.2,
        }).encode()
        data = self._request("POST", "/chat/completions", payload, "application/json")
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise RuntimeError(f"unexpected chat response shape: {str(data)[:500]}") from e
        if isinstance(content, list):  # some providers return content parts
            return "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return str(content or "")

    # -- chat: Anthropic (Claude) native Messages API ----------------------
    @staticmethod
    def _anthropic_content(content) -> list[dict]:
        """Translate OpenAI-style content parts to Anthropic blocks."""
        if isinstance(content, str):
            return [{"type": "text", "text": content}]
        blocks: list[dict] = []
        for part in content or []:
            if not isinstance(part, dict):
                continue
            ptype = part.get("type")
            if ptype == "text":
                blocks.append({"type": "text", "text": part.get("text", "")})
            elif ptype == "image_url":
                url = (part.get("image_url") or {}).get("url", "")
                if url.startswith("data:"):
                    meta, _, b64 = url[5:].partition(",")
                    mime = meta.split(";")[0] or "image/jpeg"
                    blocks.append({"type": "image", "source": {
                        "type": "base64", "media_type": mime, "data": b64}})
                else:
                    blocks.append({"type": "image", "source": {"type": "url", "url": url}})
            elif ptype == "video_url":
                raise RuntimeError(
                    "Anthropic/Claude API does not accept video_url input; "
                    "send frames instead (default mode, without --native-video).")
        return blocks

    def _chat_anthropic(self, messages: list[dict]) -> str:
        system_parts: list[str] = []
        anthropic_messages: list[dict] = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            if role == "system":
                if isinstance(content, str):
                    system_parts.append(content)
                else:
                    system_parts.extend(p.get("text", "") for p in content
                                         if isinstance(p, dict) and p.get("type") == "text")
            elif role in ("user", "assistant"):
                anthropic_messages.append({
                    "role": role, "content": self._anthropic_content(content)})
            # other roles (tool etc.) are not produced by video-eye; ignore
        payload = json.dumps({
            "model": self.cfg.model,
            "max_tokens": 4096,
            "system": "\n".join(system_parts),
            "messages": anthropic_messages,
        }).encode()
        data = self._request("POST", "/messages", payload, "application/json")
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks
                       if isinstance(b, dict) and b.get("type") == "text")
        if not text and blocks:
            raise RuntimeError(f"unexpected Anthropic response shape: {str(data)[:400]}")
        return text

    # -- transcription -----------------------------------------------------
    def transcribe(self, wav_path: str, duration: float = 0.0) -> list[dict]:
        if self.cfg.provider == "anthropic":
            raise RuntimeError(
                "Anthropic/Claude API has no audio-transcription endpoint. "
                "Use --no-audio, another provider for Whisper, or --audio-mode local.")
        boundary = f"----videoeye{uuid.uuid4().hex}"
        wav = Path(wav_path).read_bytes()

        def field(name: str, value: str) -> bytes:
            return (f"--{boundary}\r\nContent-Disposition: form-data; "
                    f'name="{name}"\r\n\r\n{value}\r\n').encode()

        body = b"".join([
            field("model", self.cfg.transcribe_model),
            field("response_format", "verbose_json"),
            (f"--{boundary}\r\nContent-Disposition: form-data; "
             f'name="file"; filename="audio.wav"\r\n'
             f"Content-Type: audio/wav\r\n\r\n").encode() + wav + b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ])
        data = self._request("POST", "/audio/transcriptions", body,
                             f"multipart/form-data; boundary={boundary}")
        segs = data.get("segments")
        if segs:
            return [{"start": float(s.get("start", 0.0)), "end": float(s.get("end", 0.0)),
                     "text": str(s.get("text", "")).strip()}
                    for s in segs if str(s.get("text", "")).strip()]
        text = str(data.get("text", "")).strip()
        return [{"start": 0.0, "end": duration, "text": text}] if text else []


# ---------------------------------------------------------------------------
def build_messages(
    question: str,
    segments: list[Segment],
    segment_frames: list[list[str]],
    segment_times: list[list[float]],
    segment_speech: list[str],
    native_video_path: str | None = None,
    mode: str = "motion",
    interval: float = 0.1,
    chunk_sec: float = 1.0,
    duration: float | None = None,
    dedupe_enabled: bool = False,
    duplicates_removed: int = 0,
) -> list[dict]:
    total_frames = sum(len(x) for x in segment_times) or sum(len(x) for x in segment_frames)
    if mode == "fixed" and not native_video_path:
        system_prompt = fixed_system_prompt(total_frames, interval, duration, chunk_sec,
                                            dedupe_enabled=dedupe_enabled,
                                            duplicates_removed=duplicates_removed)
        header = (
            f"Video clipped by the video-eye tool into {total_frames} frames "
            f"(one frame every {interval:g}s, {_fps_str(interval)} fps, uniform -- "
            "no motion selection). Frames below are chronological, each labelled "
            "with its timestamp."
        )
    else:
        system_prompt = SYSTEM_PROMPT
        header = None
    user_content: list[dict] = []
    if header:
        user_content.append({"type": "text", "text": header})
    if native_video_path:
        seg_lines = []
        for i, s in enumerate(segments):
            seg_lines.append(
                f"Segment {i} [{fmt_ts(s.start)}-{fmt_ts(s.end)}] reason={s.reason} "
                f"motion={s.peak_score:.2f} speech: {segment_speech[i] or '(none)'}"
            )
        user_content.append({"type": "text", "text":
                             "Video segments (full video attached):\n" + "\n".join(seg_lines)
                             + f"\n\nQuestion: {question}"})
        mime = mimetypes.guess_type(native_video_path)[0] or "video/mp4"
        user_content.append({"type": "video_url",
                             "video_url": {"url": _data_uri(native_video_path, mime)}})
    else:
        for i, s in enumerate(segments):
            if mode == "fixed":
                lines = [
                    f"Segment {i} [{fmt_ts(s.start)}-{fmt_ts(s.end)}] "
                    f"(fixed-interval clip, {len(segment_times[i]) if i < len(segment_times) else 0} frames)"
                ]
            else:
                lines = [
                    f"Segment {i} [{fmt_ts(s.start)}-{fmt_ts(s.end)}] ({s.reason}, "
                    f"peak motion at {fmt_ts(s.peak_time)}, score {s.peak_score:.2f})"
                ]
            if segment_speech[i]:
                lines.append(f"Speech during this segment: {segment_speech[i]}")
            user_content.append({"type": "text", "text": "\n".join(lines)})
            for frame_path, t in zip(segment_frames[i], segment_times[i]):
                user_content.append({"type": "text", "text": f"@{fmt_ts(t)}"})
                user_content.append({"type": "image_url",
                                     "image_url": {"url": _data_uri(frame_path, "image/jpeg")}})
        user_content.append({"type": "text", "text": f"Question: {question}"})
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]
