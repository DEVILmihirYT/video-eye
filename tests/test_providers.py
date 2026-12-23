import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from video_eye.config import PROVIDERS, Config
from video_eye.model import OpenAICompatClient
from video_eye.segment import Segment
from video_eye.model import build_messages

KEY_ENVS = ["VIDEO_EYE_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY",
            "GOOGLE_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY", "XAI_API_KEY",
            "MISTRAL_API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY",
            "VIDEO_EYE_PROVIDER", "VIDEO_EYE_BASE_URL", "VIDEO_EYE_MODEL"]


def clean_env(monkeypatch):
    for k in KEY_ENVS:
        monkeypatch.delenv(k, raising=False)


def test_autodetect_anthropic_key(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    cfg = Config.from_env()
    assert cfg.provider == "anthropic"
    assert cfg.base_url == "https://api.anthropic.com/v1"
    assert cfg.api_key == "sk-ant-test"
    assert cfg.model == PROVIDERS["anthropic"].model


def test_autodetect_gemini_key(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("GOOGLE_API_KEY", "g-test")
    cfg = Config.from_env()
    assert cfg.provider == "gemini"
    assert "generativelanguage.googleapis.com" in cfg.base_url
    assert cfg.model == PROVIDERS["gemini"].model


def test_explicit_provider_preset_and_override(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
    cfg = Config.from_env({"provider": "groq"})
    assert cfg.provider == "groq" and cfg.api_key == "gsk-test"
    cfg2 = Config.from_env({"provider": "ollama"})
    assert cfg2.base_url == "http://localhost:11434/v1" and cfg2.api_key == ""
    cfg2.require()  # local providers need no key -- must not raise


def test_generic_key_defaults_openai(monkeypatch):
    clean_env(monkeypatch)
    monkeypatch.setenv("VIDEO_EYE_API_KEY", "sk-generic")
    cfg = Config.from_env()
    assert cfg.provider == "openai" and cfg.api_key == "sk-generic"


seen = {}


class AnthropicStub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        seen["path"] = self.path
        seen["x-api-key"] = self.headers.get("x-api-key")
        seen["auth"] = self.headers.get("Authorization")
        seen["body"] = json.loads(body)
        payload = json.dumps(
            {"content": [{"type": "text", "text": "anthropic stub answer"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def test_anthropic_native_translation(tmp_path):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), AnthropicStub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        cfg = Config(provider="anthropic", base_url=f"http://127.0.0.1:{srv.server_address[1]}/v1",
                     api_key="sk-ant-test", model="claude-sonnet-4-5")
        client = OpenAICompatClient(cfg)
        seg = Segment(0, 0.0, 1.0, reason="fixed")
        img = tmp_path / "f.jpg"
        img.write_bytes(b"\xff\xd8\xff fake-jpeg")
        msgs = build_messages("what happened?", [seg], [[str(img)]], [[0.0]], [""],
                              mode="fixed", interval=0.1, duration=1.0)
        assert client.chat(msgs) == "anthropic stub answer"
        assert seen["path"] == "/v1/messages"
        assert seen["x-api-key"] == "sk-ant-test" and not seen["auth"]
        body = seen["body"]
        assert body["model"] == "claude-sonnet-4-5" and body["max_tokens"] == 4096
        assert "90" not in body["system"]  # sanity: system is the fixed prompt
        assert "frames" in body["system"]
        blocks = body["messages"][0]["content"]
        img_blocks = [b for b in blocks if b["type"] == "image"]
        assert len(img_blocks) == 1
        assert img_blocks[0]["source"]["type"] == "base64"
        # anthropic has no transcription endpoint -> clear error, not a bogus call
        try:
            client.transcribe(str(img))
            raise AssertionError("expected RuntimeError")
        except RuntimeError as e:
            assert "no audio-transcription" in str(e)
    finally:
        srv.shutdown()
