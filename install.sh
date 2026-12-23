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
