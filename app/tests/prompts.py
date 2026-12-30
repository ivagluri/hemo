"""Prompts.toml: what Hemo itself tells a model, changed by the person. usage: prompts.py PATH_TO_APP [KEEP_DIR]"""
import glob, json, os, re

from harness import ROOT, SHOTS, T, asked, done, dump, play, settings, texts

FILE = T + "/data/Prompts.toml"
# Names that any text can have.
NAMES = {"bash", "read", "write", "unsandboxed", "old_text", "new_text", "replace_all", "names"}
WORK = ("--folder", T + "/work")


def used():
    """Each text the engine asks for by name, with the blanks it fills in."""
    for f in glob.glob(ROOT + "/engine/*.blood"):
        if f.endswith("_tests.blood"):
            continue
        s = open(f).read()
        for m in re.finditer(r'\.text\((if [^{]*\{ )?"([a-z_]+)"(?: \} else \{ "([a-z_]+)" \})?', s):
            depth, at = 1, m.end()
            while depth:
                depth += {"(": 1, ")": -1}.get(s[at], 0)
                at += 1
            # `server` is a blank that one function makes for all its texts.
            blanks = set(re.findall(r'\("([a-z_]+)", ', s[m.end():at])) | ({"server"} if "[server" in s[m.end():at] else set())
            yield from ((k, blanks) for k in m.groups()[1:] if k)


def body():
    """The last request of a chat, not one for a title."""
    return [b for b in (json.loads(x)["body"] for x in open(T + "/requests").read().strip().split("\n")) if "tools" in b][-1]


try:
    # The app writes the file, and the engine asks for nothing that is not in it, with the same blanks.
    play(["sleep 100"], *WORK)
    was, all = open(FILE).read(), texts()
    seen = dict()
    for key, blanks in used():
        assert key in all, key
        have = set(re.findall(r"\{([a-z_]+)\}", str(all[key])))
        # What one text gets inside another's is counted with it.
        assert have <= blanks | NAMES, (key, have, blanks)
        seen[key] = True
    code = "".join(open(f).read() for f in glob.glob(ROOT + "/engine/*.blood") if not f.endswith(("_tests.blood", "/prompts.blood")))
    idle = [k for k, v in all.items() if f'"{k}"' not in code and not re.match("(tool|name)_(bash|read|read_image|edit|write|load_tools)", k)]
    assert len(seen) > 80 and idle == [], (len(seen), idle)

    # Changes count from the next message, also in a chat that is already there.
    settings({"id": "m", "context": 131072})
    mine = "facts = '''\nFolder {folder}, on {date}.\n{record}'''\ntool_bash = 'Runs it.'\nbash_exit = '<ended with {code}>'\nmax_output = 1000\n"
    play(["type hello", "key enter", "wait", "sleep 700"], *WORK)
    chat = [x for x in os.listdir(T + "/data/chats") if "hello" in x][0]
    open(FILE, "w").write(was + mine)
    d = play(["type run seq 1 3000", "key enter", "wait", dump("changed"), f"shot {SHOTS}/x1-changed.png"], "--resume", chat)
    b = body()
    system, tool, result = b["messages"][0]["content"], b["tools"][0]["function"], b["messages"][-1]["content"]
    assert system.split("\n")[-1].startswith(f"Folder {T}/work, on 20") and "Working folder" not in system and tool["description"] == "Runs it.", (system, tool)
    assert len(result) < 1200 and result.endswith("<ended with 0>") and "bytes left out" in result, result
    assert "Context: what Hemo adds, tool bash (about" in d["changed"][1], d["changed"][1]
    # Other names for a tool and its argument: the model gets them, its calls run, and the chat shows them as before.
    open(FILE, "w").write(was + "name_bash = 'Shell'\nname_bash_command = 'cmd'\nname_write = 'Create'\n")
    calls = json.dumps([["Shell", {"cmd": "echo renamed"}], ["Shell", {}], ["Create", {"path": "made", "content": "new"}], ["bash", {"command": "echo old name"}]])
    c = play([f"type mcp {calls}", "key enter", "wait", dump("renamed"), f"shot {SHOTS}/x3-renamed.png"], *WORK)
    b = body()
    told = [m["content"] for m in b["messages"] if m["role"] == "tool"]
    assert [t["function"]["name"] for t in b["tools"]] == ["Shell", "read", "edit", "Create"] and b["messages"][2]["tool_calls"][0]["function"] == {"name": "Shell", "arguments": '{"cmd": "echo renamed"}'}, b["messages"][2]
    assert told[0] == "renamed\n[Exit status 0]" and "for Shell are not valid: field `cmd`" in told[1] and open(T + "/work/made").read() == "new" and "old name" in told[3], told
    assert "Tool|$ echo renamed\n" in c["renamed"][1] and "Tool|write made\n" in c["renamed"][1] and "Tool|+ new\n" in c["renamed"][1], c["renamed"][1]
    other = [x for x in os.listdir(T + "/data/chats") if "mcp" in x][0]
    assert play([dump("again")], "--resume", other)["again"][1].strip() == c["renamed"][1].strip()
    open(FILE, "w").write(was + mine)
    # The file is the person's now, and the chat looks the same when it is opened again.
    assert open(FILE).read() == was + mine
    e = play([dump("again")], "--resume", chat)
    assert e["again"][1].strip() == d["changed"][1].strip(), e["again"][1]

    # A mistake is named, at the start and for a message, and nothing is sent.
    open(FILE, "w").write("title = 'Name it'\n")
    n = len(asked())
    d = play([dump("start"), "type hello", "key enter", "wait", dump("wrong"), f"shot {SHOTS}/x2-wrong.png"], *WORK)
    assert "title must have {message}" in d["start"][1] and d["wrong"][1].count("title must have {message}") == 2 and len(asked()) == n, d["wrong"][1]
    assert "hello" in d["wrong"][1] and open(FILE).read() == "title = 'Name it'\n"

    # Without the file there is a new one, also by the command.
    os.remove(FILE)
    play(["sleep 50"], *WORK)
    assert open(FILE).read() == was
    d = play(["type /engineprompts", "key enter", "sleep 50", dump("shown")], *WORK)
    assert d["shown"][0]["box"] == "" and d["shown"][0]["running"] == "false" and "hello" not in d["shown"][1], d["shown"][0]
    print("ok: prompts")
finally:
    done()
