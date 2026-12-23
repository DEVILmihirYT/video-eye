"""End-to-end pipeline: probe -> motion segmentation -> frames -> Whisper -> model."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .audio import attach_transcript, extract_wav, transcribe_local, warn
from .config import Config
from .frames import (allocate_frame_budget, chunk_fixed_times, extract_frame,
                     filter_near_duplicate_frames, fixed_times, fmt_ts,
                     make_contact_sheet)
from .model import OpenAICompatClient, build_messages
from .probe import probe_video
from .segment import Segment, segment_video


@dataclass
class AnalysisResult:
    video: str
    question: str | None
    info: dict
    segments: list[Segment]
    segment_times: list[list[float]] = field(default_factory=list)
    segment_frames: list[list[str]] = field(default_factory=list)
    transcript: list[dict] = field(default_factory=list)
    answer: str | None = None
    out_dir: str | None = None
    contact_sheet: str | None = None
    mode: str = "motion"
    interval: float = 0.1
    duplicates_removed: int = 0

    def to_manifest(self) -> dict:
        speech = attach_transcript(self.segments, self.transcript)
        return {
            "video": self.video,
            "question": self.question,
            "mode": self.mode,
            "interval": self.interval if self.mode == "fixed" else None,
            "total_frames": sum(len(x) for x in self.segment_times),
            "duplicates_removed": self.duplicates_removed,
            "info": self.info,
            "segments": [
                {**s.to_dict(), "speech": speech[i],
                 "frame_times": self.segment_times[i] if i < len(self.segment_times) else [],
                 "frames": self.segment_frames[i] if i < len(self.segment_frames) else []}
                for i, s in enumerate(self.segments)
            ],
            "transcript": self.transcript,
            "answer": self.answer,
            "contact_sheet": self.contact_sheet,
        }


def _cap_segments(segments: list[Segment], max_segments: int) -> list[Segment]:
    if len(segments) <= max_segments:
        return segments
    motion = [s for s in segments if s.reason.startswith("motion")]
    keep = set(sorted(motion, key=lambda s: s.peak_score, reverse=True)[:max_segments])
    kept = [s for s in segments if s in keep or s.reason == "static"]
    # guarantee coverage of the head/tail gaps left by dropped segments:
    # extend neighbours to fill holes so no time range is silently skipped
    for a, b in zip(kept, kept[1:]):
        if b.start > a.end:
            a.end = b.start
    for i, s in enumerate(kept):
        s.index = i
    return kept[:max_segments] if len(kept) > max_segments else kept


def analyze_video(
    video_path: str,
    question: str | None = None,
    *,
    sensitivity: str = "ultra",
    mode: str = "fixed",
    interval: float = 0.1,
    chunk_sec: float = 1.0,
    dedupe: bool = True,
    config: Config | None = None,
    call_model: bool = True,
    with_audio: bool = True,
    audio_mode: str = "api",
    out_dir: str | Path | None = None,
    preview: bool = False,
) -> AnalysisResult:
    """mode="fixed" (default): clip a frame every `interval` seconds (0.1s =
    10 fps) regardless of motion -- pure ffmpeg clipping, no AI involved in
    choosing frames. The model prompt states exactly how many frames were
    clipped and at what rate. By default (`dedupe=True`) frames identical to
    the last kept frame are removed: static stretches collapse to one frame,
    and a slow movement is kept as soon as it becomes visible. Fixed mode
    deliberately does NOT apply the max_frames/max_segments caps -- every
    requested (kept) frame is sent; watch your
    model's image limits on long videos.
    mode="motion": segments start when movement is detected.
    """
    if mode not in ("motion", "fixed"):
        raise ValueError(f"unknown mode {mode!r}; choose 'motion' or 'fixed'")
    cfg = config or Config.from_env()
    info = probe_video(video_path)
    if not info.has_video:
        raise RuntimeError(f"no video stream found in {video_path!r}")

    fixed_per_seg: list[list[float]] | None = None
    if mode == "fixed":
        all_times = fixed_times(info.duration, interval)
        segments, fixed_per_seg = chunk_fixed_times(all_times, info.duration, chunk_sec)
        n_frames = len(all_times)
        if n_frames > 200:
            warn(f"fixed mode will send {n_frames} frames (every {interval}s) -- "
                 "many models cap images per request; consider a larger interval")
    else:
        segments, _params = segment_video(video_path, sensitivity, duration=info.duration or None)
        segments = _cap_segments(segments, cfg.max_segments)

    result = AnalysisResult(video=str(video_path), question=question,
                            info=info.to_dict(), segments=segments,
                            mode=mode, interval=interval)

    out = Path(out_dir) if out_dir else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
        result.out_dir = str(out)

    client = OpenAICompatClient(cfg) if (call_model or (with_audio and audio_mode == "api")) else None

    # ---- frames -----------------------------------------------------------
    # frames live in out_dir if given; if the model will be called without an
    # out_dir, extract into a temp dir so frames actually reach the prompt
    frame_root = out
    if frame_root is None and call_model and question and not cfg.native_video:
        import tempfile
        frame_root = Path(tempfile.mkdtemp(prefix="video_eye_frames_"))
    if frame_root is not None and not cfg.native_video:
        if fixed_per_seg is not None:
            per_seg_times = fixed_per_seg
        else:
            per_seg_times = allocate_frame_budget(segments, cfg.max_frames)
        assert len(per_seg_times) == len(segments)
        result.segment_times = per_seg_times
        for i, (seg, times) in enumerate(zip(segments, per_seg_times)):
            paths = []
            for j, t in enumerate(times):
                p = frame_root / "frames" / f"seg{i:03d}_{j:02d}_{t:.2f}s.jpg"
                tt = t if t < info.duration else max(0.0, info.duration - 0.05)
                paths.append(extract_frame(video_path, tt, p))
            result.segment_frames.append(paths)
        # ---- near-duplicate removal (fixed mode) --------------------------
        # Drop frames identical to the last kept frame; keep everything where
        # any visible change happened (slow drift accumulates against the
        # last kept frame, so a 1-inch movement still gets kept).
        if mode == "fixed" and dedupe and result.segment_frames:
            flat = [(seg_i, p, t)
                    for seg_i, (paths, times) in enumerate(zip(result.segment_frames, result.segment_times))
                    for p, t in zip(paths, times)]
            kept_items, dropped = filter_near_duplicate_frames([(p, t) for _, p, t in flat])
            result.duplicates_removed = dropped
            if dropped:
                kept_paths = {p for p, _ in kept_items}
                for _, p, _t in flat:
                    if p not in kept_paths:
                        Path(p).unlink(missing_ok=True)
                new_frames: list[list[str]] = []
                new_times: list[list[float]] = []
                for paths, times in zip(result.segment_frames, per_seg_times):
                    pairs = [(p, t) for p, t in zip(paths, times) if p in kept_paths]
                    new_frames.append([p for p, _ in pairs])
                    new_times.append([t for _, t in pairs])
                result.segment_frames = new_frames
                result.segment_times = new_times
                # dropped frame files were deleted above; manifest lists kept ones.
        if preview and out and result.segment_frames:
            items = [(f, f"seg{i} @{fmt_ts(t)}")
                     for i, (frames, times) in enumerate(zip(result.segment_frames, result.segment_times))
                     for f, t in zip(frames, times)]
            result.contact_sheet = make_contact_sheet(items, out / "contact_sheet.jpg")

    # ---- audio / Whisper ---------------------------------------------------
    if with_audio and info.has_audio:
        if out:
            wav = extract_wav(video_path, out / "audio.wav")
        else:
            import tempfile
            wav = extract_wav(video_path, Path(tempfile.mkdtemp()) / "audio.wav")
        if not wav:
            warn("no usable audio track extracted; continuing without transcript")
        else:
            try:
                if audio_mode == "local":
                    result.transcript = transcribe_local(wav)
                else:
                    if client is None:
                        client = OpenAICompatClient(cfg)
                    result.transcript = client.transcribe(wav, info.duration)
            except Exception as e:  # audio is best-effort unless user insists
                warn(f"transcription failed ({e}); continuing without transcript")

    # ---- model -------------------------------------------------------------
    if call_model and question:
        cfg.require()
        client = client or OpenAICompatClient(cfg)
        speech = attach_transcript(segments, result.transcript)
        frames = result.segment_frames or [[] for _ in segments]
        times = result.segment_times or [[s.peak_time] for s in segments]
        messages = build_messages(
            question, segments, frames, times, speech,
            native_video_path=str(video_path) if cfg.native_video else None,
            mode=mode, interval=interval, chunk_sec=chunk_sec,
            duration=info.duration or None,
            dedupe_enabled=bool(dedupe and mode == "fixed"),
            duplicates_removed=result.duplicates_removed,
        )
        result.answer = client.chat(messages)

    # ---- persist -------------------------------------------------------------
    if out:
        (out / "segments.json").write_text(
            json.dumps(result.to_manifest(), indent=2, ensure_ascii=False), encoding="utf-8")
        if result.answer is not None:
            (out / "answer.txt").write_text(result.answer, encoding="utf-8")
    return result
