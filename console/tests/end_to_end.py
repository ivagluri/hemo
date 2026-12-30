"""Drives the built program against the fake server. usage: end_to_end.py PATH_TO_HEMO"""
import json, os, signal, socket, subprocess, sys, tempfile, time

HEMO = os.path.abspath(sys.argv[1])
HERE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.TemporaryDirectory(prefix="hemo-e2e-")
T = os.path.realpath(tmp.name)
os.makedirs(T + "/work"), os.makedirs(T + "/home")
server = subprocess.Popen([sys.executable, HERE + "/fake_model.py", T + "/requests"], stdout=subprocess.PIPE, text=True)
port = server.stdout.readline().strip()
with open(T + "/home/Settings.json", "w") as f:
    json.dump({"default_model": "fake/m", "other_agents": False, "provider": [{"name": "fake", "base_url": f"http://127.0.0.1:{port}/v1", "key_env": "FAKE_KEY", "model": [{"id": "m"}]}]}, f)
env = dict(os.environ, HEMO_HOME=T + "/home", FAKE_KEY="sesame")


def start(*args, **kw):
    return subprocess.Popen([HEMO, *args], cwd=T + "/work", env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)


def run(*args, text=""):
    p = start(*args)
    out = p.communicate(text.encode(), timeout=20)[0].decode()
    return p.returncode, out


def last_log():
    d = T + "/home/chats/"
    logs = [d + x + "/chat.jsonl" for x in os.listdir(d) if os.path.exists(d + x + "/chat.jsonl")]
    with open(max(logs, key=os.path.getmtime)) as f:
        return [json.loads(x) for x in f]


def requests():
    with open(T + "/requests") as f:
        return [json.loads(x) for x in f]


try:
    code, out = run("hello")
    assert code == 0 and "Thinking.\n\n日本 reply to hello" in out and "\x1b" not in out, out
    assert requests()[-1]["auth"] == "Bearer sesame"

    code, out = run("run echo made > f; cat f; echo key=$FAKE_KEY")
    assert code == 0 and "made" in out and "key=\n" in out, out
    assert open(T + "/work/f").read() == "made\n"
    assert requests()[-1]["body"]["messages"][-1]["role"] == "tool"

    # The home folder is not a writable root. (The temporary folder is, so it can't be used here.)
    probe = os.path.expanduser(f"~/.hemo-e2e-{os.getpid()}")
    code, out = run(f"run echo x > {probe}")
    leaked = os.path.exists(probe)
    if leaked:
        os.remove(probe)
    assert not leaked and ("Operation not permitted" in out or "Read-only file system" in out), out

    code, out = run("--resume", "last", text="again\n/permission\n/quit\n")
    assert code == 0 and "reply to again" in out and "full access" in out, out
    assert [e["kind"] for e in last_log()][-1] == "mode"

    # A tool server, whose process lasts from one message to the next and ends with the program.
    base = json.load(open(T + "/home/Settings.json"))
    server_row = {"name": "art", "command": f"{sys.executable} {HERE}/fake_mcp.py {T}/work/mcp.log", "tool": [{"name": "count", "about": "Counts.", "schema": '{"type":"object","properties":{}}'}]}
    json.dump({**base, "tool_server": [server_row]}, open(T + "/home/Settings.json", "w"))
    ask = 'mcp [["load_tools", {"names": ["count"]}], ["mcp__art__count", {}]]'
    code, out = run(text=f'{ask}\nmcp [["mcp__art__count", {{}}]]\n/quit\n')
    assert code == 0 and "count is 1" in out and "count is 2" in out and open(T + "/work/mcp.log").read().strip().endswith("end"), out
    json.dump(base, open(T + "/home/Settings.json", "w"))

    # A server that is off is started by its command, which gets no key and leaves it running.
    with socket.socket() as x:
        x.bind(("127.0.0.1", 0))
        off = x.getsockname()[1]
    row = {**base["provider"][0], "base_url": f"http://127.0.0.1:{off}/v1"}
    begin = f"echo key=$FAKE_KEY; {sys.executable} {HERE}/fake_model.py {T}/late {off} > {T}/late.log 2>&1 & echo $! > {T}/late.pid; sleep 1; echo up"
    json.dump({**base, "provider": [{**row, "start_command": "echo busy; exit 3"}]}, open(T + "/home/Settings.json", "w"))
    code, out = run("hello")
    assert code == 1 and "busy\n[Exit status 3]" in out and "start command failed" in out and "Trying again" not in out, out
    json.dump({**base, "provider": [{**row, "start_command": begin}]}, open(T + "/home/Settings.json", "w"))
    try:
        code, out = run("hello")
        assert code == 0 and "key=\nup\n" in out and "reply to hello" in out, out
        assert [e["kind"] for e in last_log()] == ["chat", "tools", "user", "start", "assistant"]
        code, out = run("--resume", "last", "again")
        assert code == 0 and "Starting the server" not in out and "reply to again" in out, out
    finally:
        if os.path.exists(T + "/late.pid"):
            os.kill(int(open(T + "/late.pid").read()), signal.SIGTERM)
    json.dump(base, open(T + "/home/Settings.json", "w"))

    # /permission really opens and closes the sandbox, and the choice survives a restart.
    try:
        code, out = run(text=f"run echo 1 >> {probe}\n/permission\nrun echo 2 >> {probe}\n/permission\nrun echo 3 >> {probe}\n/quit\n")
        wrote = open(probe).read() if os.path.exists(probe) else ""
        assert wrote == "2\n", (wrote, out)
        run("--resume", "last", text="/permission\n/quit\n")
        code, out = run("--resume", "last", f"run echo 4 >> {probe}")
        assert "full access" in out and open(probe).read() == "2\n4\n", out
    finally:
        if os.path.exists(probe):
            os.remove(probe)

    # Ctrl-C: before any reply, in the middle of one, and during a command.
    for ask, kinds in [("wait", ["chat", "tools", "user"]), ("slow", ["chat", "tools", "user", "assistant"]), ("run sleep 77.7", ["chat", "tools", "user", "assistant", "result"])]:
        p = start(ask)
        time.sleep(1.2)
        p.send_signal(signal.SIGINT)
        t = time.time()
        out = p.communicate(timeout=10)[0].decode()
        took = time.time() - t
        assert p.returncode == 130 and took < 2, (ask, p.returncode, took, out)
        assert [e["kind"] for e in last_log()] == kinds, (ask, last_log())
    assert subprocess.run(["pgrep", "-f", "sleep 77.7"], capture_output=True).returncode == 1

    # A hard kill during a command leaves a chat that can go on.
    p = start("run sleep 5")
    time.sleep(1.2)
    p.kill()
    p.wait()
    code, out = run("--resume", "last", "hello again")
    assert code == 0, out
    assert [e["kind"] for e in last_log()] == ["chat", "tools", "user", "assistant", "result", "user", "assistant"]

    assert run("--resume", "../x", "hi")[0] == 1
    assert "sesame" not in subprocess.run(["grep", "-r", "sesame", T + "/home"], capture_output=True, text=True).stdout
    print("ok: end to end")
finally:
    server.kill()
    tmp.cleanup()
