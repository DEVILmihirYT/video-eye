"""Every supported agent harness must find its instruction/skill files in-repo."""
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

EXPECTED = {
    # harness-native instruction locations
    "AGENTS.md": ["video-eye pack", "Compatibility"],
    "CLAUDE.md": ["AGENTS.md"],
    ".claude/skills/video-eye/SKILL.md": ["video-eye pack"],
    ".opencode/skills/video-eye/SKILL.md": ["video-eye pack"],
    ".agents/skills/video-eye/SKILL.md": ["video-eye pack"],
    ".agents/rules/video-eye.md": ["trigger:", "video-eye pack"],
}


def test_all_harness_files_exist_with_workflow():
    for rel, needles in EXPECTED.items():
        path = REPO / rel
        assert path.is_file(), f"missing harness file: {rel}"
        text = path.read_text(encoding="utf-8")
        for needle in needles:
            assert needle in text, f"{rel} missing {needle!r}"
        assert "API key" in text, f"{rel} should mention the no-API-key rule"


def test_agents_md_lists_all_harnesses():
    text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    for harness in ("OpenCode", "Claude Code", "Codex", "Antigravity", "DeepSeek"):
        assert harness in text
