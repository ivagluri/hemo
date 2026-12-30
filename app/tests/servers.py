"""Tool servers: adding one, loading its tools, calling them, and what happens when one fails. usage: servers.py PATH_TO_APP [KEEP_DIR]"""
import json, os, subprocess, sys, time

from harness import ROOT, MAC, SHOTS, T, URL, asked, done, dump, play, settings, texts

WORK = ("--folder", T + "/work")
LOG = T + "/work/mcp.log"
FAKE = f"{sys.executable} {ROOT}/console/tests/fake_mcp.py {LOG}"
os.environ["SOME_API_KEY"] = "sesame"


def saved():
    return json.load(open(T + "/data/Settings.json"))["tool_server"]


def log():
    return [x.split(" ", 1) for x in open(LOG).read().strip().split("\n")] if os.path.exists(LOG) else []


def calls(*steps):
    return "type mcp " + json.dumps(steps)


def tools():
    """The names of the tools in the last request that was not for a title."""
    all = [json.loads(x)["body"] for x in open(T + "/requests").read().strip().split("\n")]
    return [t["function"]["name"] for t in [b for b in all if "tools" in b][-1]["tools"]]


def alive():
    if not MAC:
        # In the sandbox a server knows itself by another number.
        return subprocess.run(["pgrep", "-f", LOG], capture_output=True, text=True).stdout.split()
    out = []
    for pid in {p for p, _ in log()}:
        try:
            os.kill(int(pid), 0)
            out.append(pid)
        except ProcessLookupError:
            pass
    return out


try:
    # Added in the settings. The first command is wrong, and says why.
    d = play([
        "type /mcp", "key enter", "sleep 100", dump("blank"), f"type {FAKE} dies", "key tab", "sleep 1200", dump("dies"), f"shot {SHOTS}/m1-dies.png",
        "key tab shift", "key a cmd", f"type {FAKE}", "key tab", "sleep 1500", dump("works"), "key a cmd", "type no good", "key tab", "sleep 50", dump("name"), "key tab shift", "key a cmd", "type art", "key tab", "sleep 100", f"shot {SHOTS}/m2-works.png",
        "key escape", "sleep 50", dump("list"), f"shot {SHOTS}/m3-list.png",
    ], *WORK)
    P = {k: v[0]["prefs"] for k, v in d.items()}
    assert "Remove this tool server" in P["blank"] and P["blank"].endswith("typing: "), P["blank"]
    assert "no such model file" in P["dies"], P["dies"]
    assert "paint" in P["works"] and "crash" in P["works"] and "Counts its calls." in P["works"] and "The long part" not in P["works"], P["works"]
    assert "letters, digits" in P["name"] and "art  5 tools" in P["list"], (P["name"], P["list"])
    s = saved()
    assert len(s) == 1 and s[0]["name"] == "art" and [t["name"] for t in s[0]["tool"]] == ["count", "paint", "sleep", "crash", "write"], s
    assert s[0]["tool"][0]["schema"] and json.loads(s[0]["tool"][0]["schema"]) == {"type": "object", "properties": {}} and not alive(), s

    # Loaded, then called twice by the same process, which lives on between messages and ends with the app.
    os.remove(LOG)
    pic = T + "/assets/picture.png"
    d = play([
        calls(["load_tools", {"names": ["count", "paint"]}], ["mcp__art__count", {}], ["mcp__art__paint", {"path": pic}]), "key enter", "wait", dump("one"), f"shot {SHOTS}/m4-called.png",
        "key o ctrl", "sleep 100", dump("open"), f"shot {SHOTS}/m5-open.png", "key o ctrl", calls(["mcp__art__count", {}]), "key enter", "wait", dump("two"),
    ], *WORK)
    rows = d["one"][1]
    assert "5 tools (about" in rows and "Context: tools load_tools, art count, art paint (about" in rows, rows
    assert "Tool|load_tools count, paint\n" in rows and "Tool|art count\n" in rows and "count is 1" in rows and "Tool|1 picture, click" in rows and "painted in 3 steps" in rows and "count is 2" in d["two"][1], rows
    assert "1 picture" not in d["open"][1], d["open"][1]
    assert tools()[-3:] == ["load_tools", "mcp__art__count", "mcp__art__paint"], tools()
    # What Hemo says itself is in Prompts.toml, word for word.
    bodies = [json.loads(x)["body"] for x in open(T + "/requests").read().strip().split("\n")]
    loader = [t["function"]["description"] for b in bodies for t in b.get("tools", []) if t["function"]["name"] == "load_tools"][-1].split("\n")[0]
    notes = [p["text"] for m in asked()[-1] if m["role"] == "user" and isinstance(m["content"], list) for p in m["content"]]
    doc = texts()
    assert loader == doc["tool_load_tools"] and len(notes) == 2 and all(x in doc.values() for x in notes), (loader, notes)
    l = log()
    assert len({p for p, _ in l}) == 1 and [x for _, x in l if x.startswith("start")] == [f"start {T}/work secret="] and l[-1][1] == "end" and not alive(), l
    assert any("answer" in x and "-32601" in x for _, x in l), l
    chat = max((x for x in os.listdir(T + "/data/chats") if os.path.exists(f"{T}/data/chats/{x}/chat.jsonl")), key=lambda x: os.path.getmtime(f"{T}/data/chats/{x}/chat.jsonl"))
    e = play([dump("again")], "--resume", chat)
    assert e["again"][1].strip() == d["two"][1].strip(), e["again"][1]
    assert not os.path.exists(f"{T}/data/chats/{chat}/command-output"), os.listdir(f"{T}/data/chats/{chat}")

    # A crash is reported once and the next call starts the server again. A new permission also does.
    os.remove(LOG)
    d = play([
        calls(["mcp__art__crash", {}], ["mcp__art__crash", {}], ["mcp__art__count", {}], ["mcp__art__count", {}]), "key enter", "wait", dump("crash"), f"shot {SHOTS}/m6-crash.png",
        "type /permission", "key enter", "sleep 700", calls(["mcp__art__count", {}]), "key enter", "wait", dump("full"),
    ], *WORK)
    rows = d["crash"][1]
    assert "was not loaded" in rows and "the wheels came off" in rows and "count is 1" in rows, rows
    l = [x for _, x in log()]
    assert l.count("call crash") == 1 and len([x for x in l if x.startswith("start")]) == 3 and not alive(), l
    assert "count is 1" in d["full"][1].split("User|mcp")[-1], d["full"][1]

    # Stop ends the wait and tells the server. Its late answer does not reach the next call.
    os.remove(LOG)
    d = play([calls(["load_tools", {"names": ["sleep", "count"]}], ["mcp__art__sleep", {}]), "key enter", "sleep 900", "key escape", "wait", dump("stopped"), calls(["mcp__art__count", {}]), "key enter", "wait", dump("next")], *WORK)
    assert "Stopped by the user." in d["stopped"][1] and "slept" not in d["next"][1] and "count is 1" in d["next"][1], d["next"][1]
    l = [x for _, x in log()]
    assert "notifications/cancelled" in l and len([x for x in l if x.startswith("start")]) == 1, l

    # The sandbox holds servers too, but for the folder in the settings. The home folder is not a writable root.
    home = os.path.expanduser(f"~/.hemo-mcp-{os.getpid()}")
    os.mkdir(home)
    try:
        ask = calls(["load_tools", {"names": ["write"]}], ["mcp__art__write", {"path": home + "/f"}])
        d = play([ask, "key enter", "wait", dump("no")], *WORK)
        assert ("Operation not permitted" in d["no"][1] or "Read-only file system" in d["no"][1]) and not os.path.exists(home + "/f"), d["no"][1]
        play(["type /mcp", "key enter", "sleep 100", "key enter", "sleep 50", "key tab", "key tab", f"type {home}", "key tab", "sleep 1200", dump("set")])
        assert saved()[0]["folder"] == home, saved()
        d = play([ask, "key enter", "wait", dump("yes")], *WORK)
        assert "wrote it" in d["yes"][1] and os.path.exists(home + "/f"), d["yes"][1]
    finally:
        if os.path.exists(home + "/f"):
            os.remove(home + "/f")
        os.rmdir(home)

    # Off, it is gone for the model. Removing takes two presses.
    d = play(["type /mcp", "key enter", "sleep 100", "key enter", "sleep 50", "key tab", "key tab", "key tab", "key space", "sleep 100", "key escape", "sleep 50", dump("off"), "key escape", "type hello", "key enter", "wait"], *WORK)
    assert "art  off" in d["off"][0]["prefs"] and not saved()[0]["on"] and tools() == ["bash", "read", "edit", "write"], (d["off"][0]["prefs"], tools())
    d = play(["type /mcp", "key enter", "sleep 100", "key enter", "sleep 50", "key tab shift", "key tab shift", "key enter", "sleep 50", dump("sure"), "key enter", "sleep 50"])
    assert "Press again" in d["sure"][0]["prefs"] and saved() == [], d["sure"][0]

    # One that fails while it lists its tools says so, and is not taken for one without tools.
    settings({"id": "m"}, tool_server=[{"name": "falls", "command": FAKE + " falls"}])
    d = play(["type /mcp", "key enter", "sleep 100", "key enter", "sleep 1200", dump("falls")])
    assert "tripped over the list" in d["falls"][0]["prefs"] and "offers no tools" not in d["falls"][0]["prefs"], d["falls"][0]["prefs"]

    # Closing the app does not wait for a server that never gets ready.
    settings({"id": "m"}, tool_server=[{"name": "mute", "command": FAKE + " mute"}])
    t = time.time()
    play(["type /mcp", "key enter", "sleep 100", "key enter", "sleep 700"])
    assert time.time() - t < 6 and not alive(), (time.time() - t, alive())
    print("ok: servers")
finally:
    done()
