---
name: video-eye
description: Watch/analyse/summarise a video file by clipping it into frames (every 0.1s by default) with the video-eye tool and viewing the frames directly — no API key or external model needed. Use whenever the user asks about, wants a summary of, or gives you a path to, a video file (.mp4/.mov/.webm/.mkv) to inspect.
---

# video-eye: watch a video with your own vision (no API key)

The `video-eye` tool clips a video into frame images using pure ffmpeg —
no AI, no API key, no configuration. **You** then view those images with
your own vision (Read tool) and answer from them.

## Workflow

1. Ensure installed (skip if `video-eye` is already on PATH):
   ```bash
   pip install -e .   # from the video-eye repo folder, or:
   pip install "git+https://github.com/DEVILmihirYT/video-eye.git"
   ```
   Requires `ffmpeg`/`ffprobe` on PATH.
2. Clip the video into a frame pack:
   ```bash
   video-eye pack <video-file> --interval 0.1 --out ./frame_pack
   ```
3. Read `./frame_pack/AGENT_README.md` (frame count, interval, timestamp
   mapping: `frame_00001.jpg` = 0.00s, each next frame +0.1s) and
   `ai_context.txt`.
4. View `./frame_pack/frames/*.jpg` in order with the Read tool, ~30 images
   per batch for long videos, keeping timestamped notes between batches.
5. Answer the user's question citing timestamps. Never invent audio/dialogue
   that isn't in the frames; never ask the user for an API key for this.

## Options

- `--interval 0.5` / `1` for long videos (0.1s on a 60s video = 600 frames).
- `video-eye clip <video>` — same clipping, no AGENT_README.
- `video-eye segment <video> --mode motion --preview` — quick contact-sheet
  overview of motion segments.
- `video-eye ask ...` — optional external-model path; needs an API key and
  should only be used if the user explicitly asks for an external model.
