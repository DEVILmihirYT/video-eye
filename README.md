# video-eye

**Motion-segmented video understanding for any OpenAI-compatible AI model.**

Central idea: the tool clips the video itself — **one frame every 0.1
seconds (10 fps), uniformly, regardless of movement**, with pure ffmpeg and
no AI involved in choosing frames. The model you call afterwards receives
those clipped frames in chronological order, each labelled with its exact
timestamp, plus a prompt that states exactly how the video was cut (how
many frames, at what rate). Transcript lines (Whisper) spoken during each
second are aligned alongside.

Optional `--mode motion` instead starts a new segment the moment anything
moves in the scene (even a small hand movement) and sends each segment's
most informative frames.

Honest note: no public API model truly "watches" video continuously —
even native-video models sample frames server-side. This tool gets any
model as close to that behaviour as its API allows: if your provider/model
accepts a real `video_url`, use `--native-video`; otherwise you get
motion-triggered segments instead of dumb interval sampling.

## Install — download, run, done

Needs: Python 3.9+, `ffmpeg`/`ffprobe`, `numpy`, `Pillow`.

```bash
pkg install ffmpeg            # Termux; or your system package manager
pip install -e .              # from this folder
# one-shot installer instead: curl -fsSL https://raw.githubusercontent.com/DEVILmihirYT/video-eye/main/install.sh | sh
# or pip from anywhere:       pip install "git+https://github.com/DEVILmihirYT/video-eye.git"
video-eye doctor              # checks ffmpeg, deps, provider (key optional for agent mode)
```

Then just run it: `video-eye pack video.mp4` — **no configuration and no
API key needed** for the clip/agent workflow.

## Configure (optional — only for the external-model `ask` path)

Just having a provider's key in your environment is enough: the tool
auto-detects the provider and fills in endpoint + a default vision model.
Override anytime with `--provider`, `--base-url`, `--model`, or env vars.

| `--provider` | Key env var | Endpoint | Default model | Notes |
|---|---|---|---|---|
| `openai` | `OPENAI_API_KEY` | api.openai.com/v1 | gpt-4o-mini | |
| `anthropic` | `ANTHROPIC_API_KEY` | api.anthropic.com/v1 | claude-sonnet-4-5 | native Messages API (translated) |
| `gemini` | `GEMINI_API_KEY` / `GOOGLE_API_KEY` | generativelanguage.googleapis.com/v1beta/openai | gemini-2.5-flash | OpenAI-compat endpoint |
| `openrouter` | `OPENROUTER_API_KEY` | openrouter.ai/api/v1 | google/gemini-2.5-flash | any model on OpenRouter |
| `groq` | `GROQ_API_KEY` | api.groq.com/openai/v1 | llama-4-scout | |
| `xai` | `XAI_API_KEY` | api.x.ai/v1 | grok-2-vision-1212 | |
| `mistral` | `MISTRAL_API_KEY` | api.mistral.com/v1 | pixtral-12b-2409 | |
| `qwen` | `DASHSCOPE_API_KEY` | dashscope compatible-mode | qwen-vl-max | |
| `deepseek` | `DEEPSEEK_API_KEY` | api.deepseek.com/v1 | deepseek-chat | text-only default; pick a vision `--model` |
| `ollama` | — none — | localhost:11434/v1 | llava | local; `ollama pull llava` first |
| `lmstudio` | — none — | localhost:1234/v1 | local-model | local LM Studio |

Copy `.env.example` to `.env`, or export env vars:

| Var | Meaning |
|---|---|
| `VIDEO_EYE_BASE_URL` | e.g. `https://api.openai.com/v1`, `https://openrouter.ai/api/v1`, `https://api.groq.com/openai/v1`, `http://localhost:11434/v1` |
| `VIDEO_EYE_API_KEY` | your key (`OPENAI_API_KEY` also works) |
| `VIDEO_EYE_MODEL` | e.g. `gpt-4o-mini`, `google/gemini-2.0-flash-001` (OpenRouter) |
| `VIDEO_EYE_MAX_FRAMES` | global frame budget sent per video (default 48) |
| `VIDEO_EYE_MAX_SEGMENTS` | max motion segments kept (default 60) |
| `VIDEO_EYE_NATIVE_VIDEO` | `true` to send the video file itself (`video_url`) |
| `VIDEO_EYE_TRANSCRIBE_MODEL` | Whisper model on your endpoint (default `whisper-1`) |

## Usage

```bash
# 1) Just clip frames every 0.1s — pure ffmpeg, no AI, no API call.
#    Also writes ai_context.txt: paste it (with the frames) into any AI
#    (ChatGPT/Claude/Gemini/your own model) and it knows exactly how the
#    video was cut: how many frames, at what rate, frame_00001 = 0.00s ...
video-eye clip myvideo.mp4 --interval 0.1
#    -> myvideo_clipped/frames/frame_00001.jpg ..., ai_context.txt, clip_manifest.json

# 2) Clip + ask a model in one go (default: fixed 0.1s clipping)
video-eye ask myvideo.mp4 "What happens in this video?"
video-eye ask myvideo.mp4 "Describe every action with timestamps" --interval 0.5 --preview --json

# 3) Just the audio transcript
video-eye transcribe myvideo.mp4

# 4) Motion mode instead: segment whenever movement is detected
video-eye segment myvideo.mp4 --mode motion --sensitivity ultra --preview
```

Outputs per run: `segments.json` (full manifest), `frames/*.jpg`,
`answer.txt`, `audio.wav`, optional `contact_sheet.jpg`.

## No API key needed: use it from a coding agent (AntiGem / OpenCode / Claude Code)

The intended zero-config path: **give the video to your coding agent and
say "install video-eye and watch this"**. The agent installs the tool,
clips the frames (pure ffmpeg, no AI, no key), then views the frame images
with its own vision and answers you. No external model API is called and
no key is ever asked for.

```bash
video-eye pack myvideo.mp4 --interval 0.1 --out ./frame_pack
# -> frame_pack/frames/frame_00001.jpg ... + AGENT_README.md + ai_context.txt
#    (then the agent reads those images itself, in order, with timestamps)
```

Repo ships agent instructions so this works out of the box in every major
harness (each reads its native location):

| Harness | Instruction files shipped |
|---|---|
| AntiGem / OpenCode | `AGENTS.md`, `.opencode/skills/video-eye/SKILL.md`, `.agents/skills/video-eye/SKILL.md` |
| Claude Code | `CLAUDE.md`, `.claude/skills/video-eye/SKILL.md` |
| Codex (OpenAI) | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md` |
| Antigravity (Google) | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md`, `.agents/rules/video-eye.md` |
| DeepSeek-based / other AGENTS.md + Agent-Skills harnesses | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md` |

`video-eye doctor` passes without a key (a key is only for the optional
external-model `ask` path).

### Fixed-interval mode (frame every 0.1s) — the default

Every video is clipped uniformly: one frame every `--interval` seconds
(default **0.1s = 10 fps**), whether anything moves or not. This is pure
ffmpeg — no AI, no analysis, every video treated identically. The prompt
sent to your model explicitly states the frame count and rate, so the
model knows the video was cut into evenly-spaced frames (normal models
usually sample at 1 fps; 0.1s gives 10× denser coverage for fast action).

```bash
video-eye clip myvideo.mp4 --interval 0.1        # frames only + ai_context.txt
video-eye clip myvideo.mp4 --interval 0.5        # every 0.5s
video-eye ask myvideo.mp4 "what happens?"        # fixed 0.1s by default
video-eye ask myvideo.mp4 "what happens?" --interval 1   # normal-AI style: 1 fps
```

Fixed mode groups frames into 1-second prompt segments (`--chunk-sec` to
change) and does **not** apply the frame/segment caps — every requested
frame is sent. A 60s video at 0.1s = 600 frames, which exceeds many models'
image limits (and costs — each frame consumes image tokens), so use it
for short clips or raise `--interval`.

**Practicality note:** at the default 0.1s interval a 2-minute video yields
1,200 frames — that density is practical mainly for **heavy / large-context
models** (or coding agents that scan the frames themselves in batches).
Smaller models should use a larger `--interval` (0.5s → 240 frames, 1s →
120 frames for 2 minutes) or `--mode motion`.

### Sensitivity

- `ultra` (default): triggers on tiny movement (~0.2% of pixels changing).
  Use for hand gestures, small object movement. Watch out: shaky cameras and
  noisy low-light video can over-segment — check with `--preview`.
- `balanced`: general-purpose.
- `low`: only clear action.

The threshold is noise-adaptive (estimated from the video itself), segments
debounce flicker, merge micro-gaps, and are capped by
`--max-segments` / `--max-frames` so a shaky video can't explode your API bill.

### Library

```python
from video_eye import analyze_video

res = analyze_video("myvideo.mp4", "What happens?", mode="fixed", interval=0.1,
                    out_dir="out", preview=True)
# motion-based segmentation instead: mode="motion", sensitivity="ultra"
print(res.answer)
for s in res.segments:
    print(s.start, s.end, s.reason)
```

Segmentation-only (no model call): `analyze_video(path, call_model=False)`,
or `from video_eye import segment_video`.

### Audio

Whisper runs **via your endpoint** (`POST /audio/transcriptions`,
`verbose_json`) by default — no heavy local install. Offline alternative:
`pip install faster-whisper` then `--audio-mode local`. Transcript lines are
aligned to segments by timestamp overlap and included in the prompt.
Use `--no-audio` to skip.

## Limitations

- A **moving camera** (pan/shake) counts as motion everywhere — segments will
  follow the pan rather than subject movement. `low` sensitivity helps.
- "1 inch" depends on framing: in a wide shot a 1-inch move may be a few
  pixels. `ultra` + preview is the way to tune per video.
- Frame-mode quality depends entirely on your chosen vision model.
- Native-video mode (`video_url` as base64 data URI) only works with
  providers that accept it that way (e.g. Gemini-style endpoints); most
  OpenAI-compatible vision APIs expect image frames — which is the default.

## Tests

```bash
python3 -m pytest tests -q
```

Includes unit tests for the segmentation state machine, a stub
OpenAI-compatible server test (chat + transcription), and an integration
test that generates a synthetic video with two movements and verifies
`ultra` finds both.
