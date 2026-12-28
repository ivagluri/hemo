"""Private chats, which are not saved. usage: private.py PATH_TO_APP [KEEP_DIR]"""
import glob, os, shutil, subprocess

from harness import MAC, SHOTS, T, asked, done, dump, play, settings

settings({"id": "m", "context": 131072, "images": True, "images_set": True})
TEMP = os.path.realpath(os.environ.get("TMPDIR", "/tmp"))
WORK = ("--folder", T + "/work")


def traces(*words):
    """The files under Hemo's folder and the person's home with any of these in them, or in their name."""
    out = []
    for top in ("data", "home", "work"):
        for d, _, files in os.walk(f"{T}/{top}"):
            for f in files:
                text = open(f"{d}/{f}", "rb").read()
                if any(w.encode() in text or w in f"{d}/{f}" for w in words):
                    out.append(f"{d}/{f}")
    return out


def rows(d, name):
    return [x for x in d[name][0]["list"].split(" / ") if x]


try:
    # What a crashed Hemo left goes at the next start. What another one is using stays.
    dead = subprocess.Popen(["true"])
    dead.wait()
    left, used = f"{TEMP}/hemo-private-{dead.pid}", f"{TEMP}/hemo-private-{os.getpid()}"
    for d in (left, used):
        os.makedirs(d + "/1/images")
    play(["sleep 50"], *WORK)
    assert not os.path.exists(left) and os.path.exists(used)
    shutil.rmtree(used)
    before = set(glob.glob(TEMP + "/hemo-private-*") + glob.glob(TEMP + "/pasted-*"))

    # A private chat goes on like any other, also while another is on screen, and nothing of it is in Hemo's folder.
    d = play([
        "type /private", "key enter", "sleep 50", dump("fresh"), f"shot {SHOTS}/p1-fresh.png", "type hello zebra", "key enter", "wait", "sleep 700", "type run pwd; seq 1 20000; echo quagga", "key enter", "wait", dump("two"), f"shot {SHOTS}/p2-chat.png",
        "type /permission", "key enter", "sleep 50", "key n cmd", "type hello saved", "key enter", "wait", "sleep 700", dump("other"), "side About hello zebra", "sleep 50", dump("back"),
        "type /compact", "key enter", "sleep 200", "wait", "type run pwd > here; ls", "key enter", "wait", dump("three"), "key q cmd", "sleep 50", dump("asked"),
    ])
    assert "not saved" in d["fresh"][0]["notice"] and rows(d, "fresh") == ["New chat", "Chats", "Add project"], d["fresh"][0]
    folder = d["two"][0]["folder"]
    assert folder.startswith(f"{TEMP}/hemo-private-") and "quagga" in d["two"][1] and d["two"][0]["title"] == "About hello zebra", d["two"][0]
    assert ">About hello saved" in rows(d, "other") and "◦About hello zebra" in rows(d, "other"), rows(d, "other")
    assert d["back"][1].strip() == d["two"][1].strip() and d["back"][0]["full"] == "true", d["back"][1]
    assert "Compacted:" in d["three"][1] and "here" in d["three"][1] and "will be gone" in d["asked"][0]["notice"], d["three"][1]
    last = [m["content"] for m in asked()[-1]]
    assert "This chat was shortened" in last[1] and "chat.jsonl, one JSON" not in last[1], last[1]
    assert not os.path.exists(folder) and not glob.glob(os.path.dirname(folder)), folder
    assert traces("zebra", "quagga") == [] and len(traces("saved")) > 0, traces("zebra", "quagga")
    d = play([dump("later")])
    assert rows(d, "later")[2:-1] == ["About hello saved"], rows(d, "later")

    # Deleting one removes it at once. /private again takes it back while nothing was sent, and New chat is never private.
    d = play([
        "type /private", "key enter", "sleep 50", "type /private", "key enter", "sleep 50", dump("not"), "type /private", "key enter", "type half zebra", "key n cmd", "sleep 50", dump("plain"),
        "type /private", "key enter", "sleep 50", dump("found"), "key enter", "wait", "sleep 700", f"type run echo x > {T}/work/kept", "key enter", "wait", dump("ran"), "type /delete", "key enter", "sleep 100", dump("gone"),
        "type /private", "key enter", "sleep 50", "type run sleep 5", "key enter", "sleep 400", "type /delete", "key enter", "sleep 700", dump("stopped"),
    ], *WORK)
    # What was typed in the private one is found again by /private, and is not in the new chat.
    assert "will be saved" in d["not"][0]["notice"] and d["plain"][0]["box"] == "" and d["found"][0]["box"] == "half zebra", (d["not"][0], d["plain"][0], d["found"][0])
    assert "kept" in os.listdir(T + "/work") and "Deleted" in d["gone"][0]["notice"] and not any("zebra" in r for r in rows(d, "gone")), d["gone"][0]
    assert not any("sleep" in r for r in rows(d, "stopped")) and not os.path.exists(T + "/data/trash") and traces("zebra", "sleep 5") == [], rows(d, "stopped")

    # A picture that was pasted goes with it. Nothing private is left anywhere.
    if MAC:
        d = play([f"board p {T}/assets/picture.png", "type /private", "key enter", "sleep 50", "key v cmd", "sleep 300", dump("pasted"), "type look zebra", "key enter", "wait", dump("sent")], *WORK)
        assert d["pasted"][0]["attached"] == "1" and "look zebra" in d["sent"][1], d["pasted"][0]
    new = set(glob.glob(TEMP + "/hemo-private-*") + glob.glob(TEMP + "/pasted-*")) - before
    assert traces("zebra") == [] and not new, new
    print("ok: private")
finally:
    done()
