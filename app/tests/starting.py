"""The command that starts a model server which can't be reached. usage: starting.py PATH_TO_APP [KEEP_DIR]"""
import json, os, signal, socket, sys, time

from harness import ROOT, SHOTS, T, done, dump, play

FILE = T + "/data/Settings.json"
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    PORT = s.getsockname()[1]
WORK = ("--folder", T + "/work")


def start_with(command):
    with open(FILE, "w") as f:
        json.dump({"default_model": "late/m", "provider": [{"name": "late", "base_url": f"http://127.0.0.1:{PORT}/v1", "start_command": command, "model": [{"id": "m", "context": 131072}]}]}, f)


def runs():
    """How often the command has run."""
    return len(open(T + "/runs").readlines()) if os.path.exists(T + "/runs") else 0


def end_late():
    """Ends the server that a command left running, if there is one."""
    try:
        os.kill(int(open(T + "/late.pid").read()), signal.SIGTERM)
        os.remove(T + "/late.pid")
    except (FileNotFoundError, ProcessLookupError):
        pass


def bands(rows):
    return [r for r in rows.split("\n") if r.split("|")[0] in ("User", "Tool", "Failed") and "Took" not in r]


try:
    # Opening the app, and its settings, starts nothing. The command is one / away.
    start_with(f"echo x >> {T}/runs")
    d = play(["sleep 300", "type /start-command", "key enter", "sleep 300", dump("field"), f"shot {SHOTS}/b1-setting.png"], *WORK)
    assert f"typing: echo x >> {T}/runs" in d["field"][0]["prefs"] and runs() == 0, d["field"][0]

    # One that fails says why, once, and the chat looks the same when it is opened again.
    start_with(f"echo x >> {T}/runs; echo the card is busy; exit 3")
    d = play(["type hello", "key enter", "wait", dump("failed"), f"shot {SHOTS}/b2-failed.png"], *WORK)
    assert runs() == 1 and "the card is busy" in d["failed"][1] and "start command failed" in d["failed"][1] and d["failed"][0]["running"] == "false", d["failed"]
    chat = [x for x in os.listdir(T + "/data/chats") if "hello" in x][0]
    e = play([dump("again")], "--resume", chat)
    assert bands(e["again"][1]) == bands(d["failed"][1]), (e["again"][1], d["failed"][1])

    # Stop ends it, and what it started.
    start_with("sleep 78.8")
    t = time.time()
    d = play(["type stop me", "key enter", "sleep 500", dump("during"), f"shot {SHOTS}/b3-during.png", "key escape", "wait", dump("stopped")], *WORK)
    assert "Starting the server: $ sleep 78.8" in d["during"][1] and "Stopped" in d["stopped"][1] and time.time() - t < 10, d
    assert os.system("pgrep -f 'sleep 78[.]8' > /dev/null") != 0

    # Two chats at once run it once, both get their answers, and the server stays.
    os.remove(T + "/runs")
    start_with(f"echo x >> {T}/runs; {sys.executable} {ROOT}/console/tests/fake_model.py {T}/late {PORT} > /dev/null 2>&1 & echo $! > {T}/late.pid; sleep 1.5; echo up")
    d = play(["type say one", "key enter", "sleep 200", "key n cmd", "type say two", "key enter", "wait", "waitall", "sleep 700", dump("two"), f"shot {SHOTS}/b4-started.png", "side About say one", "sleep 100", dump("one")], *WORK)
    assert runs() == 1 and "said one" in d["one"][1] and "said two" in d["two"][1], (runs(), d)
    assert "Starting the server" in d["one"][1] and "Starting the server" not in d["two"][1], d
    sent = [json.loads(x)["body"] for x in open(T + "/late")]
    assert not any("Starting the server" in json.dumps(b) or "runs;" in json.dumps(b) for b in sent), sent
    play(["type say three", "key enter", "wait"], *WORK)
    assert runs() == 1

    # Compacting by hand starts it too.
    end_late()
    chat = [x for x in os.listdir(T + "/data/chats") if "say-one" in x][0]
    play(["type say four", "key enter", "wait"], "--resume", chat)
    assert runs() == 2, runs()
    end_late()
    d = play(["type /compact", "key enter", "sleep 200", "wait", dump("compacted")], "--resume", chat)
    assert runs() == 3 and d["compacted"][1].count("Starting the server") == 3 and "Compacted:" in d["compacted"][1].split("Starting the server")[-1], (runs(), d["compacted"][1])
    print("ok: starting")
finally:
    end_late()
    done()
