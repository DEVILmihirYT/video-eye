# video-eye

Most AI tools still can't take a video file directly. They want images, so
somebody has to sit there pulling frames out of the video first — and
usually that somebody is you, doing it one by one.

video-eye does that part for you. Point it at a video and it cuts out one
frame every 0.1 seconds, evenly spaced, whether anything is moving or not.
It picked those frames with plain ffmpeg; no AI is involved in choosing
them. Next to the frames it writes a short text file telling whichever AI
looks at them exactly what it is looking at: how many frames there are,
that the first one is 0.00 seconds in, that each one after that is 0.1
seconds later, and so on. Given that, a model can reconstruct what
happened in the video well enough to talk about it, timestamps and all.

Worth being straight: no model really "watches" a video the way a person
does. Even the ones that accept video files sample frames behind the
scenes. This tool just does that sampling up front, in the open, so any
model or agent can use it.

## Installation

You need Python 3.9+ and ffmpeg on your PATH. Pick whichever way suits you:

```bash
# One command, handles the rest (clone, install, ffmpeg check, agent setup)
curl -fsSL https://raw.githubusercontent.com/DEVILmihirYT/video-eye/main/install.sh | sh

# Or install straight from GitHub with pip
pip install "git+https://github.com/DEVILmihirYT/video-eye.git"

# Or from a clone of this repo
pkg install ffmpeg        # Termux/Android
pip install -e .
```

That's it. There's no config file to fill in and, for the way most people
will use this, no API key either. `video-eye doctor` checks that ffmpeg and
the Python bits are in place.

## The easiest way to use it: hand the video to your coding agent

If you work with a coding agent — AntiGem, OpenCode, Claude Code, Codex,
Antigravity, or a DeepSeek-based setup — you don't need to run anything
yourself. Just share the video file in the chat. The agent has standing
instructions (the repo ships them for each of these tools) to install
video-eye if needed, cut the frames, look at them itself, and answer you.
You never have to say "use the tool", and nobody will ask you for a key.

| Agent | Files it reads in this repo |
|---|---|
| AntiGem / OpenCode | `AGENTS.md`, `.opencode/skills/video-eye/SKILL.md`, `.agents/skills/video-eye/SKILL.md` |
| Claude Code | `CLAUDE.md`, `.claude/skills/video-eye/SKILL.md` |
| Codex | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md` |
| Antigravity | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md`, `.agents/rules/video-eye.md` |
| Other AGENTS.md / Agent Skills harnesses | `AGENTS.md`, `.agents/skills/video-eye/SKILL.md` |

Under the hood it's one command:

```bash
video-eye pack video.mp4 --interval 0.1 --out ./frame_pack
# frame_pack/frames/frame_00001.jpg ... plus AGENT_README.md, ai_context.txt,
# clip_manifest.json. The agent then reads those images in order.
```

## Cutting frames yourself

If you'd rather feed the frames to a chat model yourself (ChatGPT,
Claude, Gemini, whatever you use), `clip` is the command:

```bash
video-eye clip video.mp4 --interval 0.1
# video_clipped/frames/frame_00001.jpg ... ai_context.txt, clip_manifest.json
```

Send the frames together with `ai_context.txt` and the model will know how
the video was cut up. Change `--interval` if 0.1 seconds is too dense for
your video.

There are two smaller commands worth knowing about. `video-eye transcribe
video.mp4` prints just the speech track as text with timestamps. And if
you'd rather split the video at the moments something actually moves —
a hand entering frame, say — `--mode motion` does that instead of cutting
at a fixed rate. `--preview` renders a labelled contact sheet so you can
see the cuts before spending anything.

## Asking a model directly (optional)

`ask` skips the middle step and sends the frames to a model for you:

```bash
video-eye ask video.mp4 "what happens in this video?"
```

This is the one path that needs a key, and even then you only need the key
of whichever provider you pick sitting in your environment — the tool
figures out the endpoint and a sensible default model from it. You can
override any of it with `--provider`, `--base-url` and `--model`.
`ollama` and `lmstudio` are local and need no key at all.

| Provider | Key comes from | Default model |
|---|---|---|
| `openai` | `OPENAI_API_KEY` | gpt-4o-mini |
| `anthropic` | `ANTHROPIC_API_KEY` | claude-sonnet-4-5 |
| `gemini` | `GEMINI_API_KEY` / `GOOGLE_API_KEY` | gemini-2.5-flash |
| `openrouter` | `OPENROUTER_API_KEY` | google/gemini-2.5-flash |
| `groq` | `GROQ_API_KEY` | llama-4-scout |
| `xai` | `XAI_API_KEY` | grok-2-vision-1212 |
| `mistral` | `MISTRAL_API_KEY` | pixtral-12b-2409 |
| `qwen` | `DASHSCOPE_API_KEY` | qwen-vl-max |
| `deepseek` | `DEEPSEEK_API_KEY` | deepseek-chat (text only by default; pass a vision `--model`) |
| `ollama` | — | llava (run `ollama pull llava` first) |
| `lmstudio` | — | local-model |

Settings can also live in a `.env` file (see `.env.example`):
`VIDEO_EYE_BASE_URL`, `VIDEO_EYE_API_KEY`, `VIDEO_EYE_MODEL`,
`VIDEO_EYE_MAX_FRAMES`, `VIDEO_EYE_MAX_SEGMENTS`, `VIDEO_EYE_NATIVE_VIDEO`
and `VIDEO_EYE_TRANSCRIBE_MODEL`. If your provider accepts an actual video
file rather than frames, `--native-video` sends that instead.

## How many frames you're in for

At the default interval the maths is unforgiving: a two-minute video is
1,200 frames. That's fine if you're pointing it at a heavy, large-context
model, or at an agent that reads frames in batches of thirty and keeps its
own notes as it goes. It's a lot to ask of a smaller model, and every frame
costs image tokens. For a two-minute clip, `--interval 1` gets you 120
frames — roughly what a front-end video model samples anyway — and
`--interval 0.5` lands in between at 240. Short clips are where 0.1 really
earns its keep, when a gesture lasts half a second and you'd miss it at
1 fps.

Frames that are exact duplicates of the previous one get dropped, by the
way — if nothing in the picture changed, there's no point sending it twice.
A static stretch collapses to a single frame, and a slow drift is kept as
soon as it becomes visible, so a small movement still turns up. Pass
`--no-dedupe` if you'd rather keep every single frame.

Frames are grouped into one-second segments with a timestamp on each frame,
which keeps the prompt readable whatever the interval.

## Sound

When `ask` runs, the audio is transcribed with Whisper through your own
endpoint and the lines are matched up with the seconds they were spoken
in, so dialogue lands next to the right frames. `--no-audio` turns that
off. If you'd rather keep transcription local, `pip install
faster-whisper` and pass `--audio-mode local`. The frame-cutting side never
touches audio, and the agent workflow doesn't transcribe at all unless
the agent decides it needs to.

## From Python

```python
from video_eye import analyze_video

res = analyze_video("video.mp4", "what happens?", mode="fixed", interval=0.1,
                    out_dir="out", preview=True)
print(res.answer)
```

Swap `mode="fixed"` for `mode="motion"` (and `sensitivity="ultra"` if you
want it twitchy) for the movement-based cuts. `analyze_video(path,
call_model=False)` gives you the segmentation and frames without calling
any model.

## Limits, honestly stated

Motion mode can't tell a moving camera from a moving subject, so a shaky
pan will register as action — `low` sensitivity helps there.
"One inch of movement" also depends entirely on framing: in a wide shot
that might be three pixels. The `--preview` sheet is the intended way to
check a cut before trusting it.

Frame-based answers are only as good as the model reading the frames,
obviously. And `--native-video` only works with providers whose API takes
a video part that way; everywhere else you get frames.

## Tests

```bash
python3 -m pytest tests -q
```

The suite covers the segmentation logic on synthetic score sequences, runs
the client against a stub OpenAI-compatible server (and a stub Anthropic
one), and generates a small video with two movements in it to check that
`ultra` sensitivity actually finds both.
