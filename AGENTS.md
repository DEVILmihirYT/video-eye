# video-eye — instructions for coding agents

This repo is a tool that clips a video into frame images so an AI/agent can
"watch" it. It has **two paths**:

1. **Agent mode (default, zero API keys — use this unless told otherwise).**
   You, the coding agent (AntiGem/OpenCode, Claude Code, …), have your own
   vision. The tool clips frames with pure ffmpeg; **you then view those
   frame images yourself**. No external model API, no API key, nothing to
   configure, nothing to ask the user for.
2. **External-model mode (`video-eye ask`)** — optional. Sends frames to a
   model API (OpenAI-compatible, or Claude's native API). Any provider key
   already in the env (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
   `GEMINI_API_KEY`, …) is auto-detected — or use `--provider`/`--model`.
   Only use when the user explicitly asks for a specific external model.

## Compatibility: which harness reads what in this repo

The core workflow below is harness-agnostic (shell commands + viewing image
files). This repo ships each harness's native instruction location:

| Harness | Instruction file(s) in this repo |
|---|---|
| AntiGem / OpenCode | `AGENTS.md` (this file) + `.opencode/skills/video-eye/SKILL.md` + `.agents/skills/video-eye/SKILL.md` |
| Claude Code | `CLAUDE.md` (imports this file) + `.claude/skills/video-eye/SKILL.md` |
| Codex (OpenAI) | `AGENTS.md` + `.agents/skills/video-eye/SKILL.md` |
| Antigravity (Google) | `AGENTS.md` + `.agents/skills/video-eye/SKILL.md` + `.agents/rules/video-eye.md` |
| DeepSeek-based / other AGENTS.md or Agent-Skills harness | `AGENTS.md` + `.agents/skills/video-eye/SKILL.md` |

Whichever harness you are, follow the workflow below — do not ask the user
for an API key for it.

## When the user asks you to watch/analyse/summarise a video file

Do this, without asking for any API key:

1. Make sure the tool is installed:
   ```bash
   command -v video-eye || pip install "git+https://github.com/DEVILmihirYT/video-eye.git"
   # or from this repo's folder: pip install -e .   |   one-shot: curl -fsSL https://raw.githubusercontent.com/DEVILmihirYT/video-eye/main/install.sh | sh
   video-eye doctor   # ffmpeg/deps check; "api_key not set" is OK for agent mode
   ```
   Needs `ffmpeg`/`ffprobe` on PATH (`pkg install ffmpeg` on Termux/Android,
   normal package manager elsewhere) plus Python deps `numpy`, `Pillow`
   (pulled in by the install).
2. Clip the video (default: one frame every 0.1s, regardless of movement):
   ```bash
   video-eye pack <video-file> --interval 0.1 --out ./frame_pack
   ```
   This creates `frame_pack/frames/frame_00001.jpg …`, `ai_context.txt`,
   `clip_manifest.json`, and `AGENT_README.md`. No AI is involved in
   clipping; no key is read.
3. Read `frame_pack/AGENT_README.md` and `ai_context.txt` — they state the
   frame count, interval, and timestamp mapping (`frame_00001.jpg` = 0.00s,
   each next frame +interval seconds).
4. **View the frames yourself**, in filename order, in batches (~30 images
   at a time for long videos), noting actions/changes with timestamps.
5. Answer the user's question from the frames, citing timestamps. If audio
   or dialogue matters and isn't visible, say so plainly — never invent it,
   and never block the task or ask the user for an API key.

## Notes

- Interval: 0.1s = 10 fps is dense (a 60s video → 600 frames). For long
  videos use a larger `--interval` (e.g. 0.5 or 1) or `--mode motion` with
  `segment` and read only the extracted segment frames.
- `video-eye clip <video>` is the same clipping without `AGENT_README.md`.
- `video-eye segment <video> --preview` builds a labelled contact sheet —
  good for a quick overview before reading individual frames.
- Do not run `video-eye ask` (external API, needs key) unless the user
  explicitly requests an external model.
