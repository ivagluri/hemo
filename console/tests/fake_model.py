"""A fake chat completions server. Replies depend on the last user message."""
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


SHOWCASE = """## Folder overview

The folder (`/Users/me/sprites`) holds **game sprites**, in *three* groups:

- **`chrono_trigger/` (2.3 MB)** holds character animations, organized into folders by character, long enough to wrap onto a second line
- `ff6/` (3.4 MB)
  1. nested and numbered 日本語 🔑👩‍💻
  2. see [the docs](https://example.com/docs)

```python
def total(sizes):
    return sum(sizes)  # in bytes
```

![A picture](<DIR/picture.png>)

![A video](<DIR/clip.mp4>)

That is everything.
"""


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def chunk(self, text):
        b = text.encode()
        self.wfile.write(b"%x\r\n%s\r\n" % (len(b), b))
        self.wfile.flush()

    def event(self, delta, finish=None):
        self.chunk("data: " + json.dumps({"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}, ensure_ascii=False) + "\n\n")

    def do_GET(self):
        with open(sys.argv[1] + ".get", "a") as f:
            f.write(json.dumps({"path": self.path, "auth": self.headers.get("Authorization")}) + "\n")
        ok = self.path == "/v1/models"
        models = [{"id": "m"}, {"id": "org/eyes", "meta": {"n_ctx": 65536}, "architecture": {"input_modalities": ["text", "image"]}}]
        # A test can change what the server has.
        if os.path.exists(sys.argv[1] + ".models"):
            models = json.load(open(sys.argv[1] + ".models"))
        body = json.dumps({"object": "list", "data": models} if ok else {"error": {"message": "No such page."}}).encode()
        self.send_response(200 if ok else 404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with open(sys.argv[1], "a") as f:
            f.write(json.dumps({"auth": self.headers.get("Authorization"), "body": body}) + "\n")
        msgs = body["messages"]
        # A test can make summaries fail.
        if os.path.exists(sys.argv[1] + ".nosummary") and "This chat is about to be shortened" in str(msgs[-1]["content"]):
            self.send_response(400)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        ask = [m for m in msgs if m["role"] == "user"][-1]["content"]
        if isinstance(ask, list):
            ask = " ".join(p["text"] for p in ask if p["type"] == "text") or "a picture"
        answered = msgs[-1]["role"] == "tool"
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        try:
            if "This chat is about to be shortened" in ask:
                # Long enough to be stopped, also while all suites run at once.
                time.sleep(1.5)
                self.event({"reasoning_content": "What mattered?"})
                self.event({"content": f"SUMMARY of {len(msgs)} messages"}, "stop")
            elif ask.startswith("Write a title"):
                first = ask.split("Message:\n")[1].split("\n")[0]
                self.event({"content": f'"**About {first[:20]}.**"'}, "stop")
            elif ask.startswith("say "):
                time.sleep(3)
                self.event({"content": f"said {ask[4:]}"}, "stop")
            elif ask == "wait":
                time.sleep(20)
            elif ask == "slow":
                for i in range(200):
                    self.event({"content": f"w{i} "})
                    time.sleep(0.1)
            elif ask.startswith("show "):
                self.event({"reasoning_content": "The user wants to see\n\nhow everything looks."})
                for part in SHOWCASE.replace("DIR", ask[5:]).splitlines(True):
                    self.event({"content": part})
                self.event({}, "stop")
            elif ask == "ponder":
                self.event({"reasoning_content": "Hmm. " * 4000})
                self.event({"content": "42"}, "stop")
            elif ask.startswith("answer "):
                self.event({"content": ask[7:]}, "stop")
            elif ask.startswith("free ") and not answered:
                args = {"command": ask[5:], "unsandboxed": True, "reason": "The test needs it."}
                self.event({"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "bash", "arguments": json.dumps(args)}}]}, "tool_calls")
            elif ask.startswith("edit ") and not answered:
                path = ask[5:]
                calls = [
                    ("write", {"path": path, "content": "one\ntwo\nthree\n"}),
                    ("edit", {"path": path, "old_text": "two", "new_text": "2\ntwo and a half"}),
                ]
                for i, (name, args) in enumerate(calls):
                    self.event({"tool_calls": [{"index": i, "id": f"c{i}", "function": {"name": name, "arguments": json.dumps(args)}}]})
                self.event({}, "tool_calls")
            elif ask.startswith("mcp ") and msgs[-1]["role"] != "assistant" and (steps := json.loads(ask[4:])) and (n := sum(m["role"] == "assistant" for m in msgs[max(i for i, m in enumerate(msgs) if m["role"] == "user" and m["content"] == ask):])) < len(steps):
                # `mcp [[NAME, ARGS], ...]` makes these calls, one after the other.
                call = {"index": 0, "id": f"m{len(msgs)}", "function": {"name": steps[n][0], "arguments": json.dumps(steps[n][1])}}
                self.event({"tool_calls": [call]}, "tool_calls")
            elif ask == "runaway":
                # A call that never ends.
                self.event({"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "bash", "arguments": '{"command":"'}}]})
                for i in range(200):
                    self.event({"tool_calls": [{"index": 0, "function": {"arguments": f"sleep {i} && "}}]})
                    time.sleep(0.05)
            elif ask == "toolong":
                self.event({"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "bash", "arguments": '{"command":"touch cutoff && ' + "é " * 1000}}]})
                self.event({}, "length")
            elif ask.startswith("run ") and not answered:
                call = {"index": 0, "id": "c1", "function": {"name": "bash", "arguments": json.dumps({"command": ask[4:]})}}
                self.event({"reasoning_content": "Let me run that."})
                self.event({"tool_calls": [call]}, "tool_calls")
            else:
                self.event({"reasoning_content": "Thinking."})
                self.event({"content": "日本 "})
                self.event({"content": f"reply to {ask} \x1b[31m"}, "stop")
            self.chunk("data: " + json.dumps({"choices": [], "usage": {"prompt_tokens": 9600, "completion_tokens": 20000 if ask == "ponder" else 916}}) + "\n\n")
            self.chunk("data: [DONE]\n\n")
            self.wfile.write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass


s = ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2]) if len(sys.argv) > 2 else 0), H)
s.daemon_threads = True
s.handle_error = lambda *a: None  # clients that hang up are part of the tests
print(s.server_port, flush=True)
s.serve_forever()
