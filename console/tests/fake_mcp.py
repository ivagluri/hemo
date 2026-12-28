"""A fake tool server. usage: fake_mcp.py LOG_FILE [MODE]. MODE is `dies`, `mute`, or `falls`, which dies when asked for its tools. It logs each start, call and end."""
import base64, json, os, sys, time

log, mode = sys.argv[1], (sys.argv[2:] or [""])[0]


def note(text):
    with open(log, "a") as f:
        f.write(f"{os.getpid()} {text}\n")


def send(m):
    print(json.dumps(m), flush=True)


note(f"start {os.getcwd()} secret={os.environ.get('SOME_API_KEY', '')}")
if mode == "dies":
    sys.exit("no such model file")
if mode == "mute":
    time.sleep(60)
print("this line is not JSON", flush=True)
count = 0
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m or "method" not in m:
        note(m.get("method", "answer " + json.dumps(m.get("error", m.get("result")))))
        continue
    r, p = {}, m.get("params", {})
    if m["method"] == "initialize":
        send({"jsonrpc": "2.0", "id": "s1", "method": "roots/list"})
        r = {"protocolVersion": p["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "fake", "version": "1"}, "instructions": "Show each picture in the answer."}
    elif m["method"] == "tools/list" and mode == "falls":
        sys.exit("tripped over the list")
    elif m["method"] == "tools/list" and "cursor" not in p:
        r = {"tools": [{"name": "count", "description": "Counts its calls.\nThe long part.", "inputSchema": {"type": "object"}},
                       {"name": "paint", "description": "Paints a picture.", "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}}}], "nextCursor": "2"}
    elif m["method"] == "tools/list":
        r = {"tools": [{"name": "sleep", "description": "Takes long.", "inputSchema": {"type": "object"}}, {"name": "crash", "description": "Crashes.", "inputSchema": {"type": "object"}},
                       {"name": "write", "description": "Writes a file.", "inputSchema": {"type": "object"}}]}
    else:
        name, a = p["name"], p.get("arguments", {})
        note(f"call {name}")
        if name == "count":
            count += 1
            r = {"content": [{"type": "text", "text": f"count is {count}"}]}
        elif name == "paint":
            data = base64.b64encode(open(a["path"], "rb").read()).decode()
            r = {"content": [{"type": "text", "text": "painted in 3 steps"}, {"type": "image", "data": data, "mimeType": "image/png"}]}
        elif name == "sleep":
            time.sleep(1.5)
            r = {"content": [{"type": "text", "text": "slept"}]}
        elif name == "crash":
            sys.exit("the wheels came off")
        elif name == "write":
            try:
                open(a["path"], "w").write("x")
                r = {"content": [{"type": "text", "text": "wrote it"}]}
            except OSError as e:
                r = {"content": [{"type": "text", "text": str(e)}], "isError": True}
    send({"jsonrpc": "2.0", "id": m["id"], "result": r})
note("end")
