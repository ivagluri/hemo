"""Plugins, with the one in examples/square: panes, clicks, drags, commands, the menu, the switch. usage: plugins.py PATH_TO_APP_WITH_SQUARE [KEEP_DIR]"""
import json

from harness import SHOTS, T, done, dump, play

WORK = ("--folder", T + "/work")
TOP = 30


def square(d, name):
    """Its status, and where it is and what it shows. None when it is off."""
    said = d[name][0]["plugins"]
    if not said:
        return None
    _, status, pane = said.removesuffix(" / ").split("|")
    x, y, w, h, about = pane.split(" ", 4)
    return status, (int(x), int(y), int(w), int(h)), about


def saved():
    return {p["name"]: p for p in json.load(open(T + "/data/Choices.json"))["plugins"]}


try:
    # On from the start. A click on it counts, and is not one on the chat. It hears what the chat does.
    d = play([
        "sleep 500", dump("first"), f"click 50 {TOP + 50} 2", "sleep 100", dump("two"), f"shot {SHOTS}/p1-square.png",
        "type run sleep 2; echo first", "key enter", "sleep 1200", dump("tool"), "wait", "sleep 200", dump("end"),
    ], *WORK)
    assert square(d, "first") == ("square 0 Nothing", (20, 20, 72, 72), "count 0"), d["first"][0]["plugins"]
    assert square(d, "two")[2] == "count 2" and d["two"][0]["selected"] == "", d["two"][0]["plugins"]
    assert square(d, "tool")[0] == "square 2 Tool" and square(d, "end")[0] == "square 2 Nothing done", [d[x][0]["plugins"] for x in ("tool", "end")]
    assert saved()["square"] == {"name": "square", "on": True, "kept": "2"}, saved()

    # It hears of a tool call that failed, and nothing of one that was stopped.
    d = play(["type run false", "key enter", "wait", "sleep 200", dump("failed"), "type run sleep 9", "key enter", "sleep 1500", "key escape", "wait", "sleep 200", dump("stopped")], *WORK)
    assert square(d, "failed")[0] == "square 2 Nothing done, 1 failed", d["failed"][0]["plugins"]
    assert square(d, "stopped")[0].endswith(", 1 failed"), d["stopped"][0]["plugins"]

    # It remembers the count, follows a drag that ends outside it, and is out of the way while settings show.
    d = play([
        dump("again"), f"drag 50 {TOP + 50} 350 {TOP + 250}", "sleep 100", dump("moved"), "key , cmd", "sleep 100", f"click 350 {TOP + 250}", "sleep 100", "key escape", "sleep 100", dump("back"),
        "type /", "sleep 100", dump("list"), "key escape",
    ], *WORK)
    assert square(d, "again")[2] == "count 2" and square(d, "moved") == ("square 2 Nothing", (320, 220, 72, 72), "count 2"), d["moved"][0]["plugins"]
    assert square(d, "back")[2] == "count 2", d["back"][0]["plugins"]
    assert "/square / /square-type / /square-new / " in d["list"][0]["picker"], d["list"][0]["picker"]

    # Its commands, its menu, and Hide, which is the same as /square.
    d = play([
        "type /square-type", "key enter", "sleep 100", dump("typed"), "key a cmd", "key backspace",
        f"menuat 50 {TOP + 50}", dump("menu"), "choose Count From 0", "sleep 100", dump("zero"),
        f"menuat 50 {TOP + 50}", "choose Hide", "sleep 100", dump("off"), f"click 50 {TOP + 50}", "type /", "sleep 100", dump("offlist"), "type square", "key enter", "sleep 100", dump("on"),
    ], *WORK)
    assert d["typed"][0]["box"] == "2 clicks", d["typed"][0]["box"]
    assert "Count From 0" in d["menu"][0]["popup"] and "Hide" in d["menu"][0]["popup"], d["menu"][0]["popup"]
    assert square(d, "zero")[2] == "count 0" and "from 0 again" in d["zero"][0]["notice"], d["zero"][0]
    assert square(d, "off") is None and "/square-type" not in d["offlist"][0]["picker"] and "/square" in d["offlist"][0]["picker"], d["offlist"][0]["picker"]
    assert square(d, "on")[2] == "count 0", d["on"][0]["plugins"]

    # Off stays off.
    d = play(["type /square", "key enter", "sleep 100"], *WORK)
    d = play(["sleep 300", dump("still")], *WORK)
    assert square(d, "still") is None and saved()["square"]["on"] is False, saved()
    print("ok: plugins")
finally:
    done()
