"""Compaction: by itself, by hand, when it fails, its slider and its setting. usage: compact.py PATH_TO_APP [KEEP_DIR]"""
import json, os, re

from harness import SHOTS, T, asked, done, dump, play, settings, texts

WORK = ("--folder", T + "/work")
MARK = "This chat is about to be shortened"


def saved():
    return json.load(open(T + "/data/Settings.json"))


try:
    # The fake server always counts 10,516 tokens. That is 87% of this model, so it compacts in the middle of the turn.
    settings({"id": "m", "context": 12000})
    d = play(["type run seq 1 5000", "key enter", "wait", dump("end"), f"shot {SHOTS}/k1-auto.png", "find Compacted: ", "sleep 50", dump("open"), f"shot {SHOTS}/k2-open.png"], *WORK)
    a = asked()
    assert len(a) == 3 and MARK in a[1][-1]["content"] and [m["role"] for m in a[2]] == ["system", "user"], [len(a), a[-1]]
    assert "SUMMARY of 1 messages" in a[2][1]["content"] and "word for word:\n\nrun seq 1 5000" in a[2][1]["content"], a[2][1]
    rows = d["end"][1]
    assert "None|── Compacted: 2 earlier messages summarized, " in rows and "User|run seq 1 5000" in rows and "Tool|5000" in rows and "SUMMARY of" not in rows.split("reply to")[0], rows
    assert "Thinking|SUMMARY of 1 messages" in d["open"][1] and "What mattered" not in d["open"][1], d["open"][1]
    chat = [x for x in os.listdir(T + "/data/chats") if "seq-1-5000" in x][0]
    e = play([dump("again")], "--resume", chat)
    assert e["again"][1].strip() == rows.strip(), e["again"][1]

    # By hand, with a model whose size nobody knows, which never compacts by itself.
    settings({"id": "m"})
    d = play([
        "type /compact", "key enter", "sleep 50", dump("none"), "type hello", "key enter", "wait", "type again", "key enter", "wait", "type /compact", "key enter", "sleep 200", dump("busy"), f"shot {SHOTS}/k3-busy.png", "wait", dump("done"),
        "type third", "key enter", "wait", dump("after"), "type /compact", "key enter", "sleep 100", "key escape", "wait", dump("stopped"),
    ], *WORK)
    assert "nothing to compact" in d["none"][0]["notice"] and "Compacting the chat…" in d["busy"][1] and d["busy"][0]["waiting"] == "true", d["busy"]
    assert "── Compacted: 2 earlier messages summarized, " in d["done"][1] and "User|hello" in d["done"][1] and d["done"][0]["running"] == "false", d["done"][1]
    last = [m for m in asked() if MARK not in str(m[-1]["content"])][-1]
    assert [m["role"] for m in last] == ["system", "user", "assistant", "user"] and last[1]["content"].endswith("The chat goes on:\n\nagain") and last[-1]["content"] == "third", last
    assert "Could not compact the chat: Stopped." in d["stopped"][1] and "None|Stopped." in d["stopped"][1], d["stopped"][1]

    # Thinking that the next message takes out says so, and a small amount does not.
    d = play(["type ponder", "key enter", "wait", "type hello", "key enter", "wait", dump("left"), f"shot {SHOTS}/k6-left-out.png", "type more", "key enter", "wait", dump("more"), "find thinking left out", "sleep 50", dump("why")], *WORK)
    assert "of earlier thinking left out ──" in d["left"][1] and d["left"][1].index("left out") < d["left"][1].index("User|hello") and d["more"][1].count("left out") == 1, d["more"][1]
    assert "no longer gets its own thinking" in d["why"][1] and "Hmm." not in str(asked()[-1]), d["why"][1]
    chat = max((x for x in os.listdir(T + "/data/chats") if os.path.exists(f"{T}/data/chats/{x}/chat.jsonl")), key=lambda x: os.path.getmtime(f"{T}/data/chats/{x}/chat.jsonl"))
    e = play([dump("again")], "--resume", chat)
    assert e["again"][1].strip() == d["more"][1].strip(), e["again"][1]

    # When it fails, it says so and the chat goes on as it was.
    open(T + "/requests.nosummary", "w").close()
    settings({"id": "m", "context": 12000})
    d = play(["type run seq 1 5000", "key enter", "wait", dump("failed")], *WORK)
    assert "Could not compact the chat: " in d["failed"][1] and "reply to run seq 1 5000" in d["failed"][1], d["failed"][1]
    assert "SUMMARY" not in str(asked()[-1]) and asked()[-1][-1]["role"] == "tool"
    os.remove(T + "/requests.nosummary")

    # The slider and the setting are the same number. Off means off.
    d = play([
        "type /autocompact", "key enter", "sleep 50", dump("slide"), f"shot {SHOTS}/k4-slider.png", "key left", "key left", "key escape", "sleep 50", dump("left"),
        "type /autocompact", "key enter", "sleep 50", "key right", "type x", dump("moved"), "key enter", "sleep 50", dump("set"),
        "key , cmd", "sleep 100", "key down", "key down", "key down", "key down", dump("field"), "key a cmd", "type 7", "key tab", "sleep 50", dump("bad"), "key tab shift", "key a cmd", "type 72%", "key escape", "sleep 100", f"shot {SHOTS}/k5-settings.png",
    ], *WORK)
    assert d["slide"][0]["picker"].startswith("Auto-compact: ") and "off / 50% / " in d["slide"][0]["picker"], d["slide"][0]
    assert d["left"][0]["picker"] == "" and "85" not in d["left"][0]["notice"] and "at 90%" in d["set"][0]["notice"], d["set"][0]
    assert d["field"][0]["prefs"].endswith("typing: 90") and "20 to 95" in d["bad"][0]["prefs"] and saved()["compact_at"] == 72, (d["field"][0], d["bad"][0], saved()["compact_at"])
    n = len(asked())
    d = play(["type /autocompact", "key enter", "sleep 50", dump("own"), "key home", "key enter", "sleep 50", "type run seq 1 5000", "key enter", "wait", dump("off"), "type /server", "key enter", "sleep 100", dump("server")], *WORK)
    assert "/ 72% /" in d["own"][0]["picker"] and saved()["compact_at"] == 0 and len(asked()) == n + 2 and "summary" not in d["off"][1], d["off"][1]
    assert "All settings" in d["server"][0]["prefs"] and d["server"][0]["prefs"].endswith("typing: "), d["server"][0]
    # Prompts.toml has everything that Hemo itself tells a model, as it was really sent.
    doc = "\n".join(re.sub(r"\{(read|write|bash)\}", r"\1", str(x)) for x in texts().values())
    sent = [json.loads(x)["body"] for x in open(T + "/requests").read().strip().split("\n")]
    system = [m["content"] for b in sent for m in b["messages"] if m["role"] == "system"][-1]
    facts = system[system.rindex("Working folder: "):].split("\n")
    title = [str(b["messages"][-1]["content"]) for b in sent if str(b["messages"][-1]["content"]).startswith("Write a title")][0]
    summary = [b["messages"][-1]["content"] for b in sent if MARK in str(b["messages"][-1]["content"]) and "The chat:" not in b["messages"][-1]["content"]][0]
    assert len(facts) == 4 and all(x in doc for x in facts[1:-1]) and title.split("\n")[0] in doc and summary in doc, (facts, title, summary)
    assert all(t["function"]["description"] in doc for b in sent for t in b.get("tools", []))
    print("ok: compact")
finally:
    done()
