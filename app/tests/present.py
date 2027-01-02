"""Files the model gives by linking them: as lines that open them, videos in place. usage: present.py PATH_TO_APP [KEEP_DIR]"""
import json, os, shutil

from harness import FINDER, MAC, SHOTS, T, asked, done, dump, play

WORK = T + "/work"


def answer(*lines):
    return "type answer " + "\\n".join(lines)


try:
    for name, text in {"Report 2026.pdf": "x" * 2_400_000, "run me.command": "touch ran", "tool.txt": "#!/bin/sh"}.items():
        with open(f"{WORK}/{name}", "w") as f:
            f.write(text)
    os.chmod(f"{WORK}/tool.txt", 0o755)
    os.symlink(f"{WORK}/run me.command", f"{WORK}/safe.pdf")
    shutil.copy(f"{T}/assets/clip.mp4", WORK)
    open(f"{WORK}/broken.mp4", "w").write("not a video")
    d = play([
        answer("Here you go:", "", f"[Sales by month, with a chart](<{WORK}/Report 2026.pdf>)", "", "- [run me.command](<run me.command>)", "- [tool.txt](tool.txt)", "- [safe.pdf](safe.pdf)", "", "Enjoy."), "key enter", "wait", dump("files"), f"shot {SHOTS}/p1-files.png",
        "find Report 2026.pdf  ", "sleep 50", dump("pdf"), "find tool.txt  ", "sleep 50", dump("tool"), "find run me.command  ", "sleep 50", dump("command"), "find safe.pdf  ", "sleep 50", dump("safe"),
        "menuon Report 2026.pdf  ", "sleep 50", dump("menu"), "choose Copy Path", "sleep 50", dump("path"),
        answer(f"[A clip](<{WORK}/clip.mp4>)"), "key enter", "wait", dump("video"), f"shot {SHOTS}/p2-video.png",
        # Save As… puts a copy where the person says, by way of the save dialog, and leaves the original.
        "menuat 120 500", "sleep 50", dump("vmenu"), f"pick {T}/home/saved clip.mp4", "choose Save As…", "sleep 200", dump("saved"),
        "menuat 120 500", f"pick {T}/nowhere/clip.mp4", "choose Save As…", "sleep 100", dump("nowhere"),
        "menuat 120 500", f"pick {WORK}/clip.mp4", "choose Save As…", "sleep 100", dump("itself"),
        "menuat 120 500", "pick ", "choose Save As…", "sleep 100", dump("cancelled"),
    ], "--folder", WORK)
    rows = d["files"][1].split("None|Here you go:")[1]
    assert "None|Report 2026.pdf  2.4 MB\nNone|Sales by month, with a chart\n" in rows and "None|run me.command  9 bytes\nNone|tool.txt  9 bytes" in rows, rows
    N = {k: v[0]["notice"] for k, v in d.items()}
    assert N["pdf"] == "Would open Report 2026.pdf", N
    # Programs, whatever they are called, are never started by a click.
    assert N["tool"] == "Would show tool.txt" and N["command"] == "Would show run me.command" and N["safe"] == "Would show safe.pdf", N
    menu = d["menu"][0]["popup"]
    assert "Open" in menu and f"Show in {FINDER}" in menu and d["path"][0]["clip"] == WORK + "/Report 2026.pdf", (menu, d["path"][0])
    assert d["video"][1].split("User|answer")[-1].endswith("None|A clip\n") and "Can't show" not in d["video"][1], d["video"][1]
    clip = open(f"{T}/assets/clip.mp4", "rb").read()
    assert "Save As…" in menu and f"Show in {FINDER}" in d["vmenu"][0]["popup"] and "Save As…" in d["vmenu"][0]["popup"], d["vmenu"][0]
    assert open(f"{T}/home/saved clip.mp4", "rb").read() == clip and N["saved"] == "Saved ~/saved clip.mp4", N
    assert N["nowhere"].startswith("Could not save") and N["itself"] == "It is already saved there", N
    assert open(f"{WORK}/clip.mp4", "rb").read() == clip
    # The dialog opens there next time, also after a restart. What failed does not count.
    assert json.load(open(f"{T}/data/Choices.json"))["saved_in"] == f"{T}/home"
    # A private chat can save too, but where is not remembered.
    p = play(["type /private", "key enter", "sleep 50", answer(f"[A clip](<{T}/assets/clip.mp4>)"), "key enter", "wait", "sleep 100", "menuat 120 300", f"pick {T}/bin/private.mp4", "choose Save As…", "sleep 200", dump("private"), f"shot {SHOTS}/p3-private.png"])
    assert p["private"][0]["notice"].startswith("Saved") and os.path.exists(f"{T}/bin/private.mp4"), p["private"][0]
    assert json.load(open(f"{T}/data/Choices.json"))["saved_in"] == f"{T}/home"
    # One that can't be played is a file to open on Linux, where a decoder may only be missing.
    b = play([answer(f"[Broken](<{WORK}/broken.mp4>)"), "key enter", "wait", "sleep 500", dump("broken")], "--folder", T)
    broken = b["broken"][1].split("User|answer")[-1]
    assert ("Can't show" if MAC else "broken.mp4  11 bytes") in broken, broken
    assert "link it on a line of its own" in asked()[-1][0]["content"]

    # Reopened after the file has gone, it is a plain link again.
    chat = [x for x in os.listdir(T + "/data/chats") if os.path.exists(f"{T}/data/chats/{x}/chat.jsonl") and "Report 2026" in open(f"{T}/data/chats/{x}/chat.jsonl").read()][0]
    os.remove(WORK + "/Report 2026.pdf")
    e = play([dump("gone")], "--resume", chat)
    assert "Sales by month, with a chart (" in e["gone"][1] and "None|run me.command  9 bytes" in e["gone"][1], e["gone"][1]
    print("ok: present")
finally:
    done()
