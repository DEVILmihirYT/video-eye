#!/bin/sh
# video-eye one-shot installer: download -> install -> run.
#
#   curl -fsSL https://raw.githubusercontent.com/DEVILmihirYT/video-eye/main/install.sh | sh
#
# Clones (or updates) the repo into ${VIDEO_EYE_HOME:-$HOME/.local/share/video-eye},
# installs it with pip, and checks for ffmpeg. No API key is needed for the
# main agent/clip workflow. Override the source dir with VIDEO_EYE_SRC=/path
# (skips cloning; useful offline / for development).
set -eu

REPO_URL="https://github.com/DEVILmihirYT/video-eye.git"
DEST="${VIDEO_EYE_HOME:-$HOME/.local/share/video-eye}"
SRC="${VIDEO_EYE_SRC:-$DEST}"

if [ -n "${VIDEO_EYE_SRC:-}" ] && [ -d "$VIDEO_EYE_SRC" ]; then
    echo "video-eye: using existing source at $SRC"
elif [ -d "$SRC/.git" ]; then
    echo "video-eye: updating $SRC"
    git -C "$SRC" pull --ff-only
else
    echo "video-eye: cloning $REPO_URL -> $SRC"
    mkdir -p "$(dirname "$SRC")"
    git clone --depth 1 "$REPO_URL" "$SRC"
fi

PY="$(command -v python3 || command -v python || true)"
if [ -z "$PY" ]; then
    echo "error: Python 3.9+ not found on PATH" >&2
    exit 1
fi

echo "video-eye: installing with $PY"
"$PY" -m pip install -q -e "$SRC" 2>/dev/null || "$PY" -m pip install -e "$SRC"

if ! command -v ffmpeg >/dev/null 2>&1; then
    echo "" >&2
    echo "WARNING: ffmpeg/ffprobe not found -- video-eye needs them:" >&2
    echo "  Termux/Android : pkg install ffmpeg" >&2
    echo "  macOS          : brew install ffmpeg" >&2
    echo "  Debian/Ubuntu  : sudo apt install ffmpeg" >&2
    echo "  Fedora         : sudo dnf install ffmpeg" >&2
    echo "  Arch           : sudo pacman -S ffmpeg" >&2
else
    echo "video-eye: ffmpeg OK"
fi

# --- global agent auto-config ---------------------------------------------
# So that in ANY chat (AntiGem/OpenCode, Claude Code, Codex, Antigravity,
# DeepSeek-based harnesses) the agent automatically uses video-eye whenever
# the user shares a video -- the user never has to say "use the tool".
# Idempotent: a marked block is appended once to each harness's GLOBAL
# instruction file; existing user content is never overwritten.
echo "video-eye: installing global agent auto-config"
SNIPPET="$(mktemp)"
cat > "$SNIPPET" <<'EOF'

<!-- video-eye:auto-rule -->
## video-eye auto-rule (automatic — user does not need to ask)

Whenever the user shares a video file (any path/attachment, e.g. .mp4/.mov/
.webm/.mkv) or asks about one, automatically — without being told to "use
the tool" and without asking for any API key:
1. Ensure installed: `command -v video-eye || pip install "git+https://github.com/DEVILmihirYT/video-eye.git"`
2. Run `video-eye pack <video-file> --interval 0.1 --out ./frame_pack`
   (clips a frame every 0.1s with pure ffmpeg; no AI, no key).
3. Read `./frame_pack/AGENT_README.md`, then view `./frame_pack/frames/*.jpg`
   yourself in order (~30 frames per batch) and answer with timestamps.
Full workflow: the `video-eye` skill (present in ~/.agents/skills) or
https://github.com/DEVILmihirYT/video-eye (AGENTS.md).
<!-- /video-eye:auto-rule -->
EOF
for f in \
    "$HOME/.config/opencode/AGENTS.md" \
    "$HOME/.gemini/AGENTS.md" \
    "$HOME/.claude/CLAUDE.md" \
    "$HOME/.codex/AGENTS.md"
do
    mkdir -p "$(dirname "$f")"
    if [ -f "$f" ] && grep -q "video-eye:auto-rule" "$f"; then
        echo "  already present: $f"
    else
        cat "$SNIPPET" >> "$f"
        echo "  auto-rule added: $f"
    fi
done
rm -f "$SNIPPET"
if [ -f "$SRC/.agents/skills/video-eye/SKILL.md" ]; then
    mkdir -p "$HOME/.agents/skills/video-eye"
    cp "$SRC/.agents/skills/video-eye/SKILL.md" "$HOME/.agents/skills/video-eye/SKILL.md"
    echo "  global skill installed: ~/.agents/skills/video-eye/SKILL.md"
fi
echo "video-eye: from now on, sharing a video in any chat above is enough --"
echo "           the agent clips it at 0.1s and scans the frames itself."

if command -v video-eye >/dev/null 2>&1; then
    echo ""
    echo "video-eye installed. Try:"
    echo "  video-eye pack video.mp4            # clip frames every 0.1s (no API key)"
    echo "  video-eye ask video.mp4 \"what happens?\"   # optional: needs a provider key in env"
else
    echo ""
    echo "video-eye installed, but its launcher is not on PATH yet."
    echo "Add your pip bin dir to PATH, or run:  $PY -m video_eye.cli --help"
fi
