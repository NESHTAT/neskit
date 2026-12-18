"""Loopback Chat Completions fixture. Does not connect to any model."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FixtureServer(ThreadingHTTPServer):
    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.payloads = []
        self.third_request = threading.Event()
        self.disconnected = threading.Event()
        self.finish_turn = threading.Event()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_POST(self):
        if (
            self.path != "/v1/chat/completions"
            or self.headers.get("Authorization") != "Bearer synthetic-test-key"
        ):
            self.send_error(403)
            return
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.payloads.append(data)
        if len(self.server.payloads) == 3:
            self.server.third_request.set()
        if "response_format" in data:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            fields = json.dumps({"category": "technical", "summary": "Demo issue"})
            if data["response_format"]["json_schema"]["name"] == "PagePlan":
                prompt = data["messages"][-1]["content"]
                fields = json.dumps(
                    {
                        "columns": 2,
                        "blocks": [
                            {
                                "kind": "title",
                                "label": "Dispatch desk",
                                "value": "",
                                "source": 0,
                                "group": "",
                                "measure": "",
                            },
                            {
                                "kind": "counter",
                                "label": "Parcels",
                                "value": "3",
                                "source": 0,
                                "group": "",
                                "measure": "",
                            },
                            {
                                "kind": "action",
                                "label": "Pack five",
                                "value": "add:5",
                                "source": 99 if prompt.endswith("bad target") else 2,
                                "group": "",
                                "measure": "",
                            },
                        ],
                    }
                )
            self.wfile.write(
                json.dumps({"choices": [{"message": {"content": fields}}]}).encode()
            )
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def packet(body):
            self.wfile.write(f"data: {json.dumps(body)}\n\n".encode())
            self.wfile.flush()

        try:
            prompt = data["messages"][-1]["content"]
            if prompt == "retry" and len(self.server.payloads) == 2:
                packet({"error": {"message": "synthetic failure"}})
                return
            if prompt == "pause for sibling":
                packet({"choices": [{"delta": {"content": "progress "}}]})
                if not self.server.finish_turn.wait(timeout=15):
                    return
            tokens = (
                ["**Test** ", f"turn {len(data['messages']) // 2 + 1}"]
                if prompt != "slow"
                else ["progress "] * 80
            )
            for token in tokens:
                packet({"choices": [{"delta": {"content": token}}]})
                time.sleep(0.06)
            packet(
                {"choices": [], "usage": {"prompt_tokens": 8, "completion_tokens": 4}}
            )
            self.wfile.write(b"data: [DONE]\n\n")
        except (BrokenPipeError, ConnectionResetError):
            self.server.disconnected.set()
