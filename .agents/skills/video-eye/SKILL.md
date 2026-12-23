---
name: video-eye
description: Watch/analyse/summarise a video file by clipping it into frames (every 0.1s by default) with the video-eye tool and viewing the frames directly — no API key or external model needed. Use whenever the user asks about, wants a summary of, or gives you a path to, a video file (.mp4/.mov/.webm/.mkv) to inspect.
---

# video-eye: watch a video with your own vision (no API key)

The `video-eye` tool clips a video into frame images using pure ffmpeg —
no AI, no API key, no configuration. **You** then view those images with
your own vision/image-reading tool and answer from them.

## Workflow

1. Ensure installed (skip if `video-eye` is already on PATH):
   ```bash
   pip install "git+https://github.com/DEVILmihirYT/video-eye.git"
   # or: pip install -e .   (from the video-eye repo folder)
   # or: curl -fsSL https://raw.githubusercontent.com/DEVILmihirYT/video-eye/main/install.sh | sh
   ```
   Requires `ffmpeg`/`ffprobe` on PATH (`pkg install ffmpeg` on
   Termux/Android; `brew install ffmpeg` on macOS; `sudo apt install
   ffmpeg` on Debian/Ubuntu). `video-eye doctor` verifies the setup;
   "api_key not set" is fine and expected for this workflow.
2. Clip the video into a frame pack (default: one frame every 0.1s,
   regardless of movement):
   ```bash
   video-eye pack <video-file> --interval 0.1 --out ./frame_pack
   ```
3. Read `./frame_pack/AGENT_README.md` and `ai_context.txt` — they state
   the frame count, interval, and timestamp mapping
   (`frame_00001.jpg` = 0.00s, each next frame +interval seconds).
4. View `./frame_pack/frames/*.jpg` yourself, in filename order, in
   batches (~30 images at a time for long videos), noting actions and
   scene changes with timestamps between batches.
5. Answer the user's question citing timestamps. Never invent
   audio/dialogue that isn't visible in the frames, and never ask the
   user for an API key to do this task.

## Options

- `--interval 0.5` or `1` for long videos (0.1s on 60s = 600 frames).
- `video-eye clip <video>` — same clipping without AGENT_README.md.
- `video-eye segment <video> --mode motion --preview` — quick
  contact-sheet overview of motion segments.
- `video-eye ask ...` — optional external-model path (OpenAI, Claude,
  Gemini, local Ollama, …; provider auto-detected from env keys). Only
  use when the user explicitly requests an external model.
