---
trigger: model_decision
description: When the user asks you to watch, analyse, or summarise a video file, use the video-eye tool (video-eye pack) to clip frames every 0.1s and view them yourself with your vision. No API key is needed or may be asked for. Full steps are in this repo's AGENTS.md and the video-eye skill (.agents/skills/video-eye/SKILL.md).
---

# video-eye rule (Antigravity)

If the user gives you a video file to inspect, watch, describe, or answer
questions about:

1. Ensure the tool exists: `command -v video-eye || pip install "git+https://github.com/DEVILmihirYT/video-eye.git"`
   (needs ffmpeg/ffprobe on PATH).
2. Run `video-eye pack <video-file> --interval 0.1 --out ./frame_pack`.
3. Read `./frame_pack/AGENT_README.md`, then view `./frame_pack/frames/*.jpg`
   yourself in order (batches of ~30 for long videos), noting timestamps.
4. Answer from the frames with timestamps. Never ask for an API key and
   never invent audio/dialogue that is not visible.

The always-loaded version of these instructions lives in the repo-root
`AGENTS.md`, which Antigravity reads automatically; this rule exists so the
skill also triggers by model decision.
