"""One chat: replies, tools, asking, stopping, the message box, files. usage: window.py PATH_TO_APP [KEEP_DIR]"""
import difflib, json, os

from harness import MAC, ROOT, SHOTS, T, asked, done, dump, play, settings


try:
    # A chat with no folder chosen: everything a reply can hold.
    d = play([
        f"type show {T}/assets", "key enter", "wait", "sleep 300", dump("a"), f"shot {SHOTS}/1-end.png",
        "key t ctrl", "key up cmd", "sleep 200", dump("b"), f"shot {SHOTS}/2-thinking.png",
    ])
    f, rows = d["a"]
    assert "User|show " in rows and "None|Thinking…" in rows and "how everything looks" not in rows, rows
    assert "None|Folder overview" in rows and "Code|def total(sizes):" in rows and "```" not in rows, rows
    assert f["stick"] == "true" and f["folder"].startswith(T + "/data/20") and sorted(os.listdir(f["folder"])) == ["card.json", "chat.jsonl"], f
    f, rows = d["b"]
    assert "Thinking|how everything looks." in rows and f["stick"] == "false", (f, rows)

    # Tools, asking, the sandbox switch, and stopping.
    out = f"{T}/home/outside"
    d = play([
        "type run seq 1 30; sleep 0.3", "key enter", "wait", dump("tool"), "find earlier lines", dump("open"), "find $ seq",
        "type run ls /nope", "key enter", "wait", "type edit notes.txt", "key enter", "wait", f"shot {SHOTS}/3-tools.png", dump("edit"),
        f"type free echo 1 >> {out}", "key enter", "waitask", "sleep 100", f"shot {SHOTS}/4-ask.png", "key escape", "wait", dump("no"),
        f"type free echo 2 >> {out}", "key enter", "waitask", "key y cmd", "wait", dump("yes"),
        "type slow", "key enter", "sleep 700", "type typing while it works", dump("busy"), "key escape", "wait", dump("stopped"),
    ], "--folder", T + "/work")
    rows = d["tool"][1]
    assert "Tool|$ seq 1 30; sleep 0.3" in rows and "Tool|… (25 earlier lines" in rows and "Tool|30" in rows and "Tool|1\n" not in rows, rows
    assert "Tool|Took 0." in rows, rows
    assert "Tool|1\nTool|2\n" in d["open"][1], d["open"]
    rows = d["edit"][1]
    assert "Failed|$ ls /nope" in rows and "Tool|- two" in rows and "Tool|+ two and a half" in rows, rows
    assert open(T + "/work/notes.txt").read() == "one\n2\ntwo and a half\nthree\n"
    assert "Ask|Rejected" in d["no"][1] and "Ask|Allowed once" in d["yes"][1]
    assert open(out).read() == "2\n"
    assert d["busy"][0]["running"] == "true" and d["busy"][0]["box"] == "typing while it works"
    assert d["stopped"][0]["running"] == "false" and "None|Stopped." in d["stopped"][1]

    # Commands find what the login shell would, though the app itself was started with a bare PATH.
    e = play(["sleep 300", "type run only-in-profile", "key enter", "wait", dump("path")], "--folder", T + "/work")
    assert "Tool|found it" in e["path"][1] and e["path"][0]["notice"] == "", e["path"]
    e = play(["sleep 300", dump("none"), "type run echo still works", "key enter", "wait", dump("path")], "--folder", T + "/work", shell="missing")
    assert "gave no PATH" in e["none"][0]["notice"] and "Tool|still works" in e["path"][1], e["none"][0]

    # The same chat, opened again, looks the same.
    chat = [x for x in os.listdir(T + "/data") if "run-seq" in x][0]
    d2 = play([dump("again")], "--resume", chat)
    want = [r for r in d["stopped"][1].split("\n") if r.startswith(("User", "Tool", "Failed"))]
    got = [r for r in d2["again"][1].split("\n") if r.startswith(("User", "Tool", "Failed"))]
    assert len(want) > 20 and got == want, "\n".join(difflib.unified_diff(want, got, "live", "reopened", lineterm="", n=1))
    assert d2["again"][0]["folder"] == T + "/work"

    # Clicking a button, or outside everything, must not take the keyboard from the message box.
    d = play([
        "type run seq 1 9", "key enter", "wait", "key o ctrl", "type run seq 1 40", "key enter", "wait", "key up cmd", "sleep 100", dump("up"),
        "click 470 656", "sleep 100", "type after the button", dump("button"), "click -5 -5", "type  and outside", dump("outside"),
    ], "--folder", T + "/work")
    assert d["up"][0]["stick"] == "false" and d["button"][0]["stick"] == "true", (d["up"][0], d["button"][0])
    assert d["button"][0]["box"] == "after the button" and d["outside"][0]["box"] == "after the button and outside", d["outside"][0]

    # The message box, with the mouse and the keyboard. Lines are 19 points, text starts at x=16.
    d = play([
        "type hello brave new world\\nsecond line", "sleep 100", "click 80 675 2", dump("word"), "drag 16 675 400 700", dump("drag"),
        "key c cmd", "key right", "key v cmd", dump("paste"), "key z cmd", dump("undo"), f"shot {SHOTS}/5-box.png",
        "key a cmd", "key backspace", "compose にほ", dump("ime"), f"shot {SHOTS}/6-ime.png", "type 日本", dump("ime2"),
        "key a cmd", "type /permission", "key enter", "sleep 200", dump("full"), "key enter shift", "type x", dump("newline"),
    ])
    assert d["word"][0]["selected"] == "brave", d["word"][0]
    assert d["drag"][0]["clip"] == "", "selecting in the message box must not copy"
    assert d["paste"][0]["clip"] == "hello brave new world", d["paste"][0]
    assert d["undo"][0]["box"] == "hello brave new world" and d["ime"][0]["box"] == "" and d["ime2"][0]["box"] == "日本", d
    assert d["full"][0]["full"] == "true" and d["full"][0]["box"] == ""

    # Editing the system prompt.
    saved = T + "/data/System prompt.md"
    assert not os.path.exists(saved)
    d = play([
        "type half a message", "key , cmd", "sleep 50", "key down", "key down", "key down", "key enter", "sleep 200", dump("edit"), f"shot {SHOTS}/7-prompt.png", "type EXTRA", "key escape", "sleep 50", dump("warn"),
        "type  MORE", "key escape", "sleep 50", dump("warn2"), "key escape", "sleep 50", dump("left"),
        "key a cmd", "type /prompt", "key enter", "sleep 200", "key a cmd", "type Be a pirate.\\nAlways.", "key s cmd", "sleep 200", dump("saved"),
        "type hello", "key enter", "wait",
    ], "--folder", T + "/work")
    assert d["edit"][0]["editing"] == "true" and d["edit"][0]["box"].startswith("You are Hemo"), d["edit"]
    assert all(d[k][0]["editing"] == "true" and "Not saved" in d[k][0]["notice"] for k in ("warn", "warn2")), (d["warn"], d["warn2"])
    assert d["left"][0]["editing"] == "false" and d["left"][0]["box"] == "half a message", d["left"]
    assert d["saved"][0]["editing"] == "false" and open(saved).read() == "Be a pirate.\nAlways."
    system = asked()[-1][0]
    assert system["role"] == "system" and system["content"].startswith("Be a pirate.\nAlways.\n\nWorking folder: "), system

    # Dropped files: a picture goes to the model as a picture, anything else by its path.
    settings({"id": "m", "context": 131072, "images": True})
    pic, clip = T + "/assets/picture.png", T + "/assets/clip.mp4"
    d = play([
        f"drop {pic}", f"drop {clip}", f"drop {pic}", "sleep 100", dump("two"), "type look at these", f"shot {SHOTS}/8-files.png", "key enter", "wait", "sleep 200",
        dump("sent"), f"shot {SHOTS}/9-sent.png", f"drop {pic}", "sleep 100", "click 60 659", "sleep 100", dump("off"), f"drop {pic}", "sleep 50", "key enter", "wait", dump("alone"),
    ], "--folder", T + "/work")
    assert d["two"][0]["attached"] == "2" and d["sent"][0]["attached"] == "0" and d["off"][0]["attached"] == "0", (d["two"][0], d["off"][0])
    assert f"User|- {clip}" in d["sent"][1].replace("\nUser|", "\nUser|"), d["sent"][1]
    assert "reply to look at these" in d["sent"][1] and "reach the model" not in d["alone"][1], d["alone"][1]
    first, alone = [[m for m in x if m["role"] == "user"][-1]["content"] for x in asked()[-2:]]
    assert [p["type"] for p in first] == ["text", "image_url"] and clip in first[0]["text"], str(first)[:400]
    assert first[1]["image_url"]["url"].startswith("data:image/") and [p["type"] for p in alone] == ["image_url"]

    # Pasting: a screenshot, a picture an app gives as TIFF, and a file copied in the Finder are attached. Not on Linux yet.
    if MAC:
        d = play([
            f"board p {pic}", "key v cmd", "sleep 100", f"board t {pic}", "key v cmd", "sleep 100", f"board fs {clip}", "key v cmd", "sleep 100", dump("three"), f"shot {SHOTS}/10-pasted.png",
            "type what are these", "key enter", "wait", dump("sent"),
            # Text wins over a picture of it, and only a message takes files.
            "type words", "key a cmd", "key x cmd", "sleep 50", f"board ps {pic}", "key v cmd", "sleep 100", dump("text"), "key a cmd", "key backspace",
            f"board p {pic}", "key , cmd", "sleep 50", "key enter", "sleep 100", "key a cmd", "key v cmd", "sleep 100", dump("field"), "key z cmd", "key escape", "sleep 50", "key escape", "sleep 50", dump("settings"),
            "menuat 60 690", "choose Paste", "sleep 100", dump("menu"),
        ], "--folder", T + "/work")
        assert d["three"][0]["attached"] == "3" and d["three"][0]["box"] == "", d["three"][0]
        parts = [m for m in asked()[-1] if m["role"] == "user"][-1]["content"]
        assert [p["type"] for p in parts] == ["text", "image_url", "image_url"] and clip in parts[0]["text"], str(parts)[:300]
        assert all(p["image_url"]["url"].startswith("data:image/png") for p in parts[1:])
        assert d["text"][0]["box"] == "words" and d["text"][0]["attached"] == "0", d["text"][0]
        assert d["field"][0]["prefs"].endswith("typing: words"), d["field"][0]
        assert d["settings"][0]["attached"] == "0" and d["menu"][0]["attached"] == "1", (d["settings"][0], d["menu"][0])

    # Selecting in the chat copies.
    d = play(["type hello", "key enter", "wait", "sleep 100", "drag 16 80 300 90", dump("copy")], "--folder", T + "/work")
    assert d["copy"][0]["clip"] == "hello", d["copy"]
    # AGENTS.md: from the project's root down, said once, again when it changes, and the same when opened again.
    repo = T + "/work/repo"
    os.makedirs(repo + "/.git"), os.makedirs(repo + "/pkg")
    open(repo + "/AGENTS.md", "w").write("Root rules.")
    open(repo + "/pkg/CLAUDE.md", "w").write("Package rules.")
    d = play(["type hello", "key enter", "wait", "type again", "key enter", "wait", dump("read"), f"shot {SHOTS}/11-context.png", "find Context: ", "sleep 50", dump("open"), f"shot {SHOTS}/12-context-open.png", "key t cmd", "key t cmd", "key o ctrl", "sleep 50", dump("still")], "--folder", repo + "/pkg")
    system = asked()[-1][0]["content"]
    assert system.index("Root rules.") < system.index("Package rules.") < system.index("Working folder: "), system
    rows = d["read"][1]
    line = "None|Context: system prompt, ../AGENTS.md, CLAUDE.md, what Hemo adds, 5 tools (about "
    intro = [x for x in asked()[-1][0]["content"].split("\n") if x.startswith("The project's instructions")][0]
    assert intro in open(ROOT + "/PROMPTS.md").read(), intro
    assert rows.count("Context: ") == 1 and rows.index(line) < rows.index("User|hello") and "Root rules." not in rows, rows
    # Opened, it holds exactly what was sent, and the switches for thinking and output leave it alone.
    for x in (d["open"][1], d["still"][1]):
        assert "Thinking|Root rules." in x and "Thinking|Package rules." in x and "Thinking|Date: " in x, x
    chat = [x for x in os.listdir(T + "/data") if os.path.exists(f"{T}/data/{x}/chat.jsonl") and "Root rules." in open(f"{T}/data/{x}/chat.jsonl").read()][0]
    open(repo + "/pkg/CLAUDE.md", "w").write("New package rules.")
    e = play([dump("opened"), "type more", "key enter", "wait", dump("changed")], "--resume", chat)
    assert e["opened"][1].strip() == rows.strip(), e["opened"][1]
    new = e["changed"][1]
    assert new.count("Context: ") == 2 and "None|Context: ../AGENTS.md, CLAUDE.md (about " in new and "New package rules." in asked()[-1][0]["content"], new
    print("ok: window")
finally:
    done()
