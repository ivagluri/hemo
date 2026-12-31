"""Tool calls while the model writes them, and ones it never finishes. usage: writing.py PATH_TO_APP [KEEP_DIR]"""
import json, os

from harness import SHOTS, T, asked, done, dump, play

WORK = ("--folder", T + "/work")


def log():
    d = T + "/data/chats/"
    return [json.loads(x) for x in open(d + os.listdir(d)[0] + "/chat.jsonl")]


try:
    # A call that never ends shows that it grows, opens to what is in it, and stays after it is stopped.
    d = play([
        "type runaway", "key enter", "sleep 700", dump("early"), f"shot {SHOTS}/w1-writing.png", "find Writing a call", "sleep 700", dump("open"), f"shot {SHOTS}/w2-open.png",
        "key escape", "wait", "sleep 100", dump("stopped"), f"shot {SHOTS}/w3-stopped.png", "find Unfinished", "sleep 100", dump("closed"),
    ], *WORK)
    line = lambda n, what: next((r for r in d[n][1].split("\n") if what in r), "")
    size = lambda n: int(line(n, "Writing a call to bash").split("… ")[1].split(" ")[0])
    assert 20 < size("early") < size("open") and "sleep 1 &&" not in d["early"][1] and "sleep 1 &&" in d["open"][1], (d["early"][1], d["open"][1])
    assert d["early"][0]["waiting"] == "true", d["early"][0]
    assert "It was stopped, so it did not run." in line("stopped", "Unfinished call to bash") and "sleep 1 &&" in d["stopped"][1] and "Writing" not in d["stopped"][1], d["stopped"][1]
    assert "Unfinished call" in d["closed"][1] and "sleep 1 &&" not in d["closed"][1], d["closed"][1]
    e = log()[-1]
    assert e["kind"] == "cut" and e["name"] == "bash" and e["finish"] == "stopped" and "sleep 1 &&" in e["text"], e

    chat = os.listdir(T + "/data/chats")[0]

    # Reopened it looks the same, and the model gets none of it.
    d = play(["sleep 200", dump("again"), "type hello", "key enter", "sleep 200", "wait", dump("next")], "--resume", chat)
    assert "Unfinished call to bash" in d["again"][1] and "It was stopped" in d["again"][1] and "reply to hello" in d["next"][1], d["next"][1]
    assert "sleep 1 &&" not in json.dumps(asked()[-1]), asked()[-1]

    # One cut off at the length limit does not run either. A whole one becomes the usual block.
    d = play(["sleep 200", "type toolong", "key enter", "sleep 200", "wait", dump("long"), f"shot {SHOTS}/w4-long.png", "type run echo fine", "key enter", "sleep 200", "wait", dump("ran")], "--resume", chat)
    assert "cut off at the model's length limit, so it did not run" in d["long"][1].replace("\n", " ") and not os.path.exists(T + "/work/cutoff"), d["long"][1]
    assert "$ echo fine" in d["ran"][1] and "Writing" not in d["ran"][1] and "cutoff" not in json.dumps(asked()[-1]), d["ran"][1]
    print("ok: writing")
finally:
    done()
