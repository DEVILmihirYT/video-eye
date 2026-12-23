"""CLI: video-eye ask|segment|clip|transcribe|doctor"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .config import Config, load_dotenv
from .frames import fmt_ts


def _cfg(args) -> Config:
    if getattr(args, "env", None):
        load_dotenv(args.env)
    return Config.from_env({
        "provider": getattr(args, "provider", None),
        "base_url": getattr(args, "base_url", None),
        "model": getattr(args, "model", None),
        "max_frames": getattr(args, "max_frames", None),
        "max_segments": getattr(args, "max_segments", None),
        "native_video": True if getattr(args, "native_video", False) else None,
    })


def _add_common(p):
    from .config import PROVIDERS
    p.add_argument("--provider", choices=["auto", *sorted(PROVIDERS)], default=None,
                   help="AI provider preset (default: auto-detect from env keys; "
                        "ollama/lmstudio need no key)")
    p.add_argument("--base-url", help="base URL override, e.g. https://openrouter.ai/api/v1")
    p.add_argument("--model", help="model id")
    p.add_argument("--api-key", dest="api_key", help="API key (or env VIDEO_EYE_API_KEY)")
    p.add_argument("--env", help="path to .env file")
    p.add_argument("--max-frames", type=int, help="global frame budget sent to the model")
    p.add_argument("--max-segments", type=int, help="max motion segments kept")


def _add_mode(p):
    p.add_argument("--mode", choices=["motion", "fixed"], default="fixed",
                   help="fixed: clip a frame every --interval seconds regardless of "
                        "movement (default); motion: new segment when movement detected")
    p.add_argument("--interval", type=float, default=0.1,
                   help="fixed mode: seconds between frames (default 0.1 = every 0.1s)")
    p.add_argument("--chunk-sec", type=float, default=1.0,
                   help="fixed mode: prompt segment length in seconds (default 1.0)")
    p.add_argument("--dedupe", action=argparse.BooleanOptionalAction, default=True,
                   help="remove frames identical to the previous kept frame "
                        "(default on; --no-dedupe keeps every frame)")


def _apply_key(cfg, args):
    if getattr(args, "api_key", None):
        cfg.api_key = args.api_key
    return cfg


def cmd_segment(args) -> int:
    from .analyze import analyze_video
    cfg = _apply_key(_cfg(args), args)
    out = args.out or f"{Path(args.video).stem}_segments"
    res = analyze_video(args.video, question=None, sensitivity=args.sensitivity,
                        mode=args.mode, interval=args.interval, chunk_sec=args.chunk_sec,
                        dedupe=args.dedupe,
                        config=cfg, call_model=False, with_audio=False,
                        out_dir=out, preview=args.preview)
    label = f"fixed every {args.interval}s" if args.mode == "fixed" else f"sensitivity={args.sensitivity}"
    print(f"{args.video}: {res.info.get('duration', 0):.1f}s, {label}")
    for s in res.segments:
        print(f"  segment {s.index:>3}  [{fmt_ts(s.start)}-{fmt_ts(s.end)}]  "
              f"{s.reason:<12} peak@{fmt_ts(s.peak_time)} score={s.peak_score:.2f}")
    print(f"saved -> {out}/segments.json" + (f" + {res.contact_sheet}" if res.contact_sheet else ""))
    return 0


def cmd_ask(args) -> int:
    from .analyze import analyze_video
    cfg = _apply_key(_cfg(args), args)
    out = args.out or f"{Path(args.video).stem}_analysis"
    res = analyze_video(
        args.video, question=" ".join(args.question), sensitivity=args.sensitivity,
        mode=args.mode, interval=args.interval, chunk_sec=args.chunk_sec,
        dedupe=args.dedupe,
        config=cfg, call_model=True, with_audio=not args.no_audio,
        audio_mode=args.audio_mode, out_dir=out, preview=args.preview,
    )
    if args.json:
        print(json.dumps(res.to_manifest(), indent=2, ensure_ascii=False))
    else:
        print(res.answer)
        print(f"\n[{len(res.segments)} segments, {sum(len(f) for f in res.segment_frames)} frames, "
              f"{len(res.transcript)} transcript lines -> {out}/]", file=sys.stderr)
    return 0


def cmd_clip(args) -> int:
    """Extract a frame every --interval seconds (default 0.1s), no API call.

    Pure ffmpeg clipping -- no AI, no motion analysis, every video treated the
    same. Also writes ai_context.txt explaining to any AI that consumes the
    frames exactly how the video was cut (how many frames, at what rate).
    """
    from .frames import extract_fixed_frames, filter_near_duplicate_frames, fixed_times
    from .model import clip_context_text
    from .probe import probe_video
    info = probe_video(args.video)
    out = args.out or f"{Path(args.video).stem}_clipped"
    files = extract_fixed_frames(args.video, interval=args.interval, out_dir=out)
    n_extracted = len(files)
    all_times = [round(i * args.interval, 3) for i in range(n_extracted)]
    dropped = 0
    if getattr(args, "dedupe", True) and files:
        kept, dropped = filter_near_duplicate_frames(list(zip(files, all_times)))
        kept_paths = {p for p, _ in kept}
        for p in files:
            if p not in kept_paths:
                Path(p).unlink(missing_ok=True)
        # renumber kept frames sequentially so filenames stay in order
        staged = []
        for idx, (p, t) in enumerate(kept):
            tmp = p + ".keep"
            Path(p).rename(tmp)
            staged.append((tmp, t))
        files = []
        for idx, (tmp, _t) in enumerate(staged):
            final = str(Path(out) / "frames" / f"frame_{idx + 1:05d}.jpg")
            Path(tmp).rename(final)
            files.append(final)
        all_times = [t for _, t in kept]
    times = fixed_times(info.duration, args.interval)
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "ai_context.txt").write_text(
        clip_context_text(Path(args.video).name, info.duration, args.interval, len(files),
                          times=all_times, duplicates_removed=dropped),
        encoding="utf-8")
    manifest = {
        "video": args.video, "duration": info.duration, "interval": args.interval,
        "fps": 1.0 / args.interval if args.interval else None,
        "expected_frames": len(times), "extracted_frames": n_extracted,
        "duplicates_removed": dropped,
        "total_frames": len(files),
        "frame_files": [Path(f).name for f in files],
        "frame_times": all_times, "frames_dir": str(Path(out) / "frames"),
        "ai_context_file": str(Path(out) / "ai_context.txt"),
    }
    (Path(out) / "clip_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8")
    dedupe_note = f" ({dropped} exact duplicates removed)" if dropped else ""
    print(f"{args.video}: {info.duration:.2f}s, every {args.interval}s -> "
          f"{len(files)} frames in {out}/frames/{dedupe_note} "
          f"(+ ai_context.txt + clip_manifest.json in {out}/)")
    if len(files) > 200:
        print("warning: 200+ frames -- many AI models cap images per request; "
              "use a larger --interval for `ask`, or chunk the video.", file=sys.stderr)
    return 0


def cmd_pack(args) -> int:
    """Agent mode: clip frames + AGENT_README.md for a coding agent to read itself.

    Zero API keys: the consuming agent (AntiGem/OpenCode, Claude Code, ...)
    views the frames with its own vision. Same clipping as `clip`, plus
    step-by-step instructions written for that agent inside the pack folder.
    """
    from .model import agent_instructions_text
    from .probe import probe_video
    rc = cmd_clip(args)
    if rc != 0:
        return rc
    info = probe_video(args.video)
    out = Path(args.out or f"{Path(args.video).stem}_clipped")
    manifest = json.loads((out / "clip_manifest.json").read_text(encoding="utf-8"))
    n = manifest["total_frames"]
    (out / "AGENT_README.md").write_text(
        agent_instructions_text(Path(args.video).name, info.duration,
                                args.interval, n, batch=getattr(args, "batch", 30),
                                times=manifest.get("frame_times"),
                                duplicates_removed=manifest.get("duplicates_removed", 0)),
        encoding="utf-8")
    print(f"agent pack ready in {out}/ -- consuming agent: read AGENT_README.md, "
          f"then read frames/frame_00001.jpg ... in order (no API key needed).")
    return 0


def cmd_transcribe(args) -> int:
    from .audio import extract_wav, transcribe_local
    from .model import OpenAICompatClient
    from .probe import probe_video
    info = probe_video(args.video)
    wav = extract_wav(args.video, f"{Path(args.video).stem}.wav")
    if not wav:
        print("error: no audio track", file=sys.stderr)
        return 1
    if args.audio_mode == "local":
        segs = transcribe_local(wav)
    else:
        cfg = _apply_key(_cfg(args), args)
        cfg.require()
        segs = OpenAICompatClient(cfg).transcribe(wav, info.duration)
    for s in segs:
        print(f"[{fmt_ts(s['start'])}-{fmt_ts(s['end'])}] {s['text']}")
    return 0


def cmd_doctor(args) -> int:
    cfg = _apply_key(_cfg(args), args)
    ok = True
    for tool in ("ffmpeg", "ffprobe"):
        found = shutil.which(tool)
        print(f"{tool}: {found or 'MISSING -- pkg install ffmpeg'}")
        ok &= bool(found)
    try:
        import numpy, PIL  # noqa: F401
        print("python deps (numpy, Pillow): ok")
    except ImportError as e:
        print(f"python deps MISSING: {e} -- pip install numpy Pillow")
        ok = False
    print(f"provider: {cfg.provider}\nbase_url: {cfg.base_url}\nmodel: {cfg.model}\nnative_video: {cfg.native_video}")
    if not cfg.api_key:
        # No key is fine: clip/pack (agent) mode and segment previews need none.
        # A key is only required for `ask`/`transcribe` against an external model API.
        print("api_key: not set -- OK for clip/pack agent mode (no key needed); "
              "only external-model `ask` needs VIDEO_EYE_API_KEY")
    else:
        print("api_key: set")
        try:
            from .model import OpenAICompatClient
            models = OpenAICompatClient(cfg).list_models()
            print(f"endpoint reachable, {len(models)} models; "
                  f"current model {'FOUND' if cfg.model in models else 'NOT in list'}")
        except Exception as e:
            print(f"endpoint check failed: {e}")
            ok = False
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="video-eye",
                                description="Clip videos into 0.1s frames for any AI/agent (no API key needed for clip/pack).")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("segment", help="only split the video into motion segments (no API call)")
    ps.add_argument("video")
    ps.add_argument("--sensitivity", choices=["ultra", "balanced", "low"], default="ultra")
    ps.add_argument("--out", help="output directory")
    ps.add_argument("--preview", action="store_true", help="also build a labelled contact sheet")
    _add_mode(ps)
    _add_common(ps)
    ps.set_defaults(fn=cmd_segment)

    pc = sub.add_parser("clip", help="clip one frame every --interval seconds (default 0.1s), no API call")
    pc.add_argument("video")
    pc.add_argument("--interval", type=float, default=0.1, help="seconds between frames (default 0.1)")
    pc.add_argument("--out", help="output directory")
    pc.add_argument("--dedupe", action=argparse.BooleanOptionalAction, default=True,
                    help="remove frames identical to the previous kept frame (default on); --no-dedupe keeps every frame")
    pc.set_defaults(fn=cmd_clip)

    for pack_name in ("pack", "agent"):
        pp = sub.add_parser(pack_name,
                            help="agent mode: clip frames + AGENT_README.md for a coding "
                                 "agent to view itself (no API key needed)")
        pp.add_argument("video")
        pp.add_argument("--interval", type=float, default=0.1, help="seconds between frames (default 0.1)")
        pp.add_argument("--out", help="output directory")
        pp.add_argument("--dedupe", action=argparse.BooleanOptionalAction, default=True,
                        help="remove frames identical to the previous kept frame (default on); --no-dedupe keeps every frame")
        pp.add_argument("--batch", type=int, default=30,
                        help="frames per reading batch suggested to the consuming agent")
        pp.set_defaults(fn=cmd_pack)

    pa = sub.add_parser("ask", help="clip frames and ask an external model about the video (needs API key)")
    pa.add_argument("video")
    pa.add_argument("question", nargs="+")
    pa.add_argument("--sensitivity", choices=["ultra", "balanced", "low"], default="ultra")
    pa.add_argument("--out", help="output directory")
    pa.add_argument("--preview", action="store_true", help="also build a labelled contact sheet")
    pa.add_argument("--no-audio", action="store_true", help="skip audio/Whisper")
    pa.add_argument("--audio-mode", choices=["api", "local"], default="api")
    pa.add_argument("--native-video", action="store_true",
                    help="send the video file itself (providers that accept video_url)")
    pa.add_argument("--json", action="store_true", help="print full JSON manifest instead of just the answer")
    _add_mode(pa)
    _add_common(pa)
    pa.set_defaults(fn=cmd_ask)

    pt = sub.add_parser("transcribe", help="extract + Whisper-transcribe the audio track")
    pt.add_argument("video")
    pt.add_argument("--audio-mode", choices=["api", "local"], default="api")
    _add_common(pt)
    pt.set_defaults(fn=cmd_transcribe)

    pd = sub.add_parser("doctor", help="check ffmpeg, deps, config and endpoint")
    _add_common(pd)
    pd.set_defaults(fn=cmd_doctor)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
