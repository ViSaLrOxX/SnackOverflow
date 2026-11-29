import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def side_reply(prompt):
    if "formative feedback" in prompt:
        return json.dumps({"clarity": 4, "relevance": 5, "reasoning": 3, "accuracy": 4, "notes": "Model note.", "follow_up": "Model follow-up?"})
    if "Translate this" in prompt:
        return json.dumps({"translation": "a heat pump moves heat from cold to warm", "uncertain": True, "reason": "one word unclear"})
    if "coach a learner" in prompt:
        return "Model coaching."
    if "in a learning game" in prompt:
        return "Model boss follow-up?"
    return None


class FakeCloud:
    def __init__(self, gemini_mode="ok"):
        self.calls = []
        self.gemini_mode = gemini_mode
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply_json(self, obj):
                out = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n)
                outer.calls.append((self.path, body))
                if "/v1/convai/tools" in self.path:
                    n = len([1 for c, _ in outer.calls if "/v1/convai/tools" in c])
                    return self.reply_json({"id": "tool_%d" % n})
                if "/v1/convai/agents/create" in self.path:
                    return self.reply_json({"agent_id": "agent_new"})
                if ":generateContent" in self.path:
                    if "missing-model" in self.path:
                        self.send_response(404)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    if outer.gemini_mode == "fail":
                        self.send_response(500)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    req = json.loads(body)
                    parts = req["contents"][0]["parts"]
                    if len(parts) > 1 and "inline_data" in parts[1]:
                        text = "a heat pump moves heat"
                    elif side_reply(parts[0]["text"]) is not None:
                        text = side_reply(parts[0]["text"])
                    elif req.get("generationConfig", {}).get("responseMimeType") == "application/json":
                        prompt = parts[0]["text"]
                        ids = [row.split(":")[0] for row in prompt.split("Key points:")[1].split("Transcripts:")[0].strip().splitlines()]
                        pts = []
                        for k in ids:
                            pts.append({"id": k, "statuses": ["survived", "survived", "weakened", "distorted", "lost"],
                                        "first_change_step": 2, "from_phrase": "moves heat", "to_phrase": "makes heat",
                                        "explanation": "Student 2 softened the claim.",
                                        "test_question": "Does a heat pump make heat or move it?", "expected_answer": "It moves it."})
                        text = json.dumps({"points": pts, "summary": "Fake summary."})
                        if outer.gemini_mode == "garbage":
                            text = "not json"
                    else:
                        text = "The challenge has some merit. Listen for the verb."
                    out = json.dumps({"candidates": [{"content": {"parts": [{"text": text}]}}]}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(out)))
                    self.end_headers()
                    self.wfile.write(out)
                    return
                if "/v1/chat/completions" in self.path:
                    req = json.loads(body)
                    prompt = req["messages"][0]["content"]
                    if outer.gemini_mode == "fail":
                        self.send_response(500)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    if "response_format" in req and "Key points:" in prompt:
                        ids = [row.split(":")[0] for row in prompt.split("Key points:")[1].split("Transcripts:")[0].strip().splitlines()]
                        pts = [{"id": k, "statuses": ["survived", "survived", "weakened", "distorted", "lost"],
                                "first_change_step": 2, "from_phrase": "moves heat", "to_phrase": "makes heat",
                                "explanation": "Student 2 softened the claim.", "test_question": "q", "expected_answer": "a"} for k in ids]
                        content = json.dumps({"points": pts, "summary": "Fake summary."})
                    elif "formative feedback" in prompt:
                        content = json.dumps({"clarity": 4, "relevance": 5, "reasoning": 3, "accuracy": 4, "notes": "Model note.", "follow_up": "Model follow-up?"})
                    elif "Translate this" in prompt:
                        content = json.dumps({"translation": "a heat pump moves heat from cold to warm", "uncertain": True, "reason": "one word unclear"})
                    elif "coach a learner" in prompt:
                        content = "Model coaching."
                    elif "in a learning game" in prompt:
                        content = "Model boss follow-up?"
                    else:
                        content = "Routed answer."
                    return self.reply_json({"choices": [{"message": {"role": "assistant", "content": content}}]})
                if self.path == "/v2/embed":
                    texts = json.loads(body)["texts"]
                    vecs = [[1.0, 0.0] if ("moves heat" in t or "shifts warmth" in t) else [0.0, 1.0] for t in texts]
                    return self.reply_json({"embeddings": {"float": vecs}})
                if self.path == "/v1/speech-to-text":
                    return self.reply_json({"text": "scribe says a heat pump moves heat"})
                if "/v1/text-to-speech/" in self.path:
                    out = b"ID3fakeaudio"
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/mpeg")
                    self.send_header("Content-Length", str(len(out)))
                    self.end_headers()
                    self.wfile.write(out)
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):
                outer.calls.append((self.path, b""))
                if "get-signed-url" in self.path:
                    out = json.dumps({"signed_url": "wss://fake.example/convai?token=abc"}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(out)))
                    self.end_headers()
                    self.wfile.write(out)
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        self.url = "http://127.0.0.1:%d" % self.port
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()
