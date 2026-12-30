"""Messages written while the model works: steering, queueing, changing and taking back. usage: steering.py PATH_TO_APP [KEEP_DIR]"""
import os

from harness import SHOTS, T, asked, done, dump, play

WORK = ("--folder", T + "/work")


def tail(messages, n):
    return [(m["role"], m.get("content")) for m in messages[-n:]]


def bands(rows, *kinds):
    return [r for r in rows.split("\n") if r.split("|")[0] in kinds]


try:
    # Enter steers: the message goes in after the tool that runs, in the same turn. Cmd-Enter waits for the reply.
    d = play([
        "type run sleep 2; echo first", "key enter", "sleep 400", "type queued one", "key enter cmd", "type queued two", "key enter cmd", "type hello", "key enter",
        "sleep 100", dump("waiting"), f"shot {SHOTS}/w1-waiting.png", "wait", "sleep 100", "wait", dump("end"), f"shot {SHOTS}/w2-end.png",
    ], *WORK)
    assert d["waiting"][0]["next"] == "steer hello / queue queued one / queue queued two / " and d["waiting"][0]["box"] == "", d["waiting"][0]
    # The spinner also turns while a tool runs.
    assert "Tool|Running…" in d["waiting"][1] and d["waiting"][0]["waiting"] == "true" and d["end"][0]["waiting"] == "false", d["waiting"]
    assert d["end"][0]["next"] == "" and d["end"][0]["running"] == "false", d["end"][0]
    a = asked()
    assert len(a) == 4, len(a)
    assert [m["role"] for m in a[1]] == ["system", "user", "assistant", "tool", "user"] and a[1][-1]["content"] == "hello", a[1]
    assert a[2][-1]["content"] == "queued one" and a[2][-2]["role"] == "assistant" and a[3][-1]["content"] == "queued two", (tail(a[2], 2), tail(a[3], 2))
    live = bands(d["end"][1], "User", "Tool", "Failed")
    assert [r for r in live if r.startswith("User")] == ["User|run sleep 2; echo first", "User|hello", "User|queued one", "User|queued two"], live
    assert live.index("Tool|first") < live.index("User|hello"), live
    chat = [x for x in os.listdir(T + "/data/chats") if "sleep-2" in x][0]
    e = play([dump("again")], "--resume", chat)
    assert bands(e["again"][1], "User", "Tool", "Failed") == live, e["again"][1]

    # Steering that comes too late for a tool call is answered next. Up brings back the last one, a click drops one.
    d = play([
        "type say one", "key enter", "sleep 300", "type wrong", "key enter", "type also", "key enter cmd", "key up", "sleep 50", dump("up"), "key a cmd", "type better", "key enter cmd",
        "sleep 50", dump("changed"), "click 60 629", "sleep 50", dump("dropped"), "type hello", "key enter", "wait", "sleep 100", "wait", dump("end"),
    ], *WORK)
    assert d["up"][0]["box"] == "also" and d["up"][0]["next"] == "steer wrong / ", d["up"][0]
    assert d["changed"][0]["next"] == "steer wrong / queue better / " and d["dropped"][0]["next"] == "queue better / ", (d["changed"][0]["next"], d["dropped"][0])
    assert [r for r in bands(d["end"][1], "User")] == ["User|say one", "User|hello", "User|better"], d["end"][1]
    assert not any("wrong" in str(m) for m in asked()[-1])

    # Stopping sends nothing more: what waits comes back, before what is being typed.
    n = len(asked())
    d = play([
        "type run sleep 9", "key enter", "sleep 300", "type steer", "key enter", "type queue", "key enter cmd", "type half", "key escape", "wait", "sleep 200", dump("stopped"),
    ], *WORK)
    assert "\nbox=steer\n\nqueue\n\nhalf\n" in open(T + "/stopped").read() and d["stopped"][0]["next"] == "" and d["stopped"][0]["running"] == "false", d["stopped"][0]
    assert len(asked()) == n + 1

    # A chat goes through its queue while another is on screen.
    d = play([
        "type run sleep 1", "key enter", "sleep 300", "type out of sight", "key enter cmd", "key n cmd", "sleep 100", dump("new"), "waitall", "sleep 200", "waitall", "sleep 700", dump("after"), "side About run sleep 1", "sleep 100", dump("back"),
    ], *WORK)
    assert d["new"][0]["next"] == "" and "•About run sleep 1 /" in d["after"][0]["list"], d["after"][0]
    assert "User|out of sight" in d["back"][1] and "reply to out of sight" in d["back"][1], d["back"][1]
    print("ok: steering")
finally:
    done()
