"""End-to-end against a stub OpenAI-compatible server (no real API key needed)."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from video_eye.config import Config
from video_eye.model import OpenAICompatClient, build_messages
from video_eye.segment import Segment

seen = {}


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"data": [{"id": "stub-vision-1"}]})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(n)
        seen[self.path] = body
        if self.path.endswith("/chat/completions"):
            req = json.loads(body)
            seen["chat_req"] = req
            self._send({"choices": [{"message": {"content": "stub answer"}}]})
        elif self.path.endswith("/audio/transcriptions"):
            self._send({"segments": [{"start": 1.0, "end": 2.5, "text": "hello world"}],
                        "text": "hello world"})
        else:
            self._send({})


def run_server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def test_chat_and_transcribe_against_stub(tmp_path):
    srv, port = run_server()
    try:
        cfg = Config(base_url=f"http://127.0.0.1:{port}/v1", api_key="test-key", model="stub-vision-1")
        client = OpenAICompatClient(cfg)

        assert client.list_models() == ["stub-vision-1"]

        wav = tmp_path / "a.wav"
        wav.write_bytes(b"RIFFfake")

        segs = Segment(0, 0.0, 2.0, peak_time=1.0, peak_score=5.0)
        msgs = build_messages("what happened?", [segs], [[]], [[1.0]], ["hello world"])
        assert client.chat(msgs) == "stub answer"

        req = seen["chat_req"]
        assert req["model"] == "stub-vision-1"
        roles = [m["role"] for m in req["messages"]]
        assert roles == ["system", "user"]

        out = client.transcribe(str(wav), duration=3.0)
        assert out == [{"start": 1.0, "end": 2.5, "text": "hello world"}]
    finally:
        srv.shutdown()
