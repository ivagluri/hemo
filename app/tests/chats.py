"""Many chats: the list, projects, titles, deleting, models, several working at once. usage: chats.py PATH_TO_APP [KEEP_DIR]"""
import json, os, time

from harness import FINDER, MAC, SHOTS, T, asked, done, dump, play, settings

settings({"id": "m", "context": 131072}, {"id": "eyes", "images": True})


def rows(d, name):
    return [x for x in d[name][0]["list"].split(" / ") if x]


def cards():
    out = {}
    for id in os.listdir(T + "/data/chats"):
        if os.path.exists(f"{T}/data/chats/{id}/chat.jsonl"):
            with open(f"{T}/data/chats/{id}/card.json") as f:
                out[json.load(f)["title"]] = id
    return out


try:
    # Six chats answered at the same time. Each takes three seconds, so in turn they would take eighteen.
    steps = []
    for i in range(6):
        steps += ["key n cmd", f"type say hi {i}", "key enter"]
    start = time.time()
    d = play(steps + ["key n cmd", "sleep 100", dump("busy"), f"shot {SHOTS}/a-busy.png", "waitall", "sleep 600", dump("all"), f"shot {SHOTS}/b-list.png",
                      "side About say hi 2", "sleep 100", dump("two"), "type more", "key enter", "wait", dump("more")])
    assert time.time() - start < 12, "not at once"
    assert sum(r.startswith("●say hi") for r in rows(d, "busy")) == 6, rows(d, "busy")
    assert sorted(rows(d, "all")) == sorted(["New chat", "Chats", "Add project"] + [f"•About say hi {i}" for i in range(6)]), rows(d, "all")
    assert "None|said hi 2" in d["two"][1] and "hi 3" not in d["two"][1] and ">About say hi 2" in rows(d, "two"), d["two"]
    assert [m["content"] for m in asked()[-1] if m["role"] != "system"] == ["say hi 2", "said hi 2", "more"], asked()[-1]
    # The chat just used is first.
    assert rows(d, "more")[2] == ">About say hi 2" and "reply to more" in d["more"][1], rows(d, "more")

    # Drafts stay with their chat, and answers go to the chat that asked.
    out = f"{T}/home/asked"
    d = play([
        "side About say hi 1", "type a draft", "side About say hi 3", dump("other"), f"type free echo 1 >> {out}", "key a cmd", "key x cmd", "key v cmd", "key enter", "waitask",
        "side About say hi 1", "sleep 100", dump("back"), "key y cmd", "sleep 300", dump("still"),
        "side About say hi 3", "key y cmd", "wait", dump("allowed"), "key up cmd opt", "sleep 50", dump("up"),
    ])
    assert d["other"][0]["box"] == "" and d["back"][0]["box"] == "a draft", (d["other"][0], d["back"][0])
    assert "?About say hi 3" in rows(d, "back") and "?About say hi 3" in rows(d, "still"), rows(d, "still")
    assert "Allowed once" in d["allowed"][1] and open(out).read() == "1\n"
    assert not d["up"][0]["title"].endswith("hi 3")

    # Commands and the model picker, remembered for new chats and after a restart.
    d = play([
        "type /", "sleep 50", dump("slash"), f"shot {SHOTS}/c-commands.png", "type mo", dump("mo"), "key enter", "sleep 50", dump("models"), f"shot {SHOTS}/d-models.png",
        "type eye", "key enter", "sleep 50", dump("set"), "type /", "type think", "key enter", "sleep 50", "type high", "key enter", "sleep 50", "key n cmd", dump("new"),
        "type /", "type Users/x", dump("path"),
    ])
    assert "/model" in d["slash"][0]["picker"] and "/delete" in d["slash"][0]["picker"]
    assert d["mo"][0]["picker"] == "Commands: mo / /model / /move / ", d["mo"][0]["picker"]
    assert d["models"][0]["picker"] == "Model:  / m / eyes / org/eyes / " and d["set"][0]["model"] == "fake/eyes" and d["set"][0]["picker"] == ""
    assert d["new"][0]["model"] == "fake/eyes" and d["new"][0]["effort"] == "high" and d["path"][0]["box"] == "/Users/x", d["path"][0]

    # The mouse gets menus: the status line, the chat, and the message box.
    d = play([
        "side About say hi 2", "sleep 50", "click 815 741", "sleep 50", dump("model"), "choose m", "sleep 50", dump("chosen"),
        "menuon said hi 2", dump("answer"), "choose Copy Answer", "sleep 50", dump("copied"),
        "type some words", "menuat 60 690", dump("box"), "choose Select All", "sleep 50", "menuat 60 690", "choose Cut", "sleep 50", dump("cut"),
        "menuat 60 690", "choose Paste", "sleep 50", dump("pasted"),
    ])
    assert not MAC or d["model"][0]["mac"] in ("m|eyes*|org/eyes|", "m*|eyes|org/eyes|"), d["model"][0]
    assert d["chosen"][0]["model"] == "fake/m" and d["copied"][0]["clip"] == "said hi 2", d["copied"][0]
    assert not MAC or d["answer"][0]["mac"] == "Copy~|Copy Answer|" and d["box"][0]["mac"] == "Cut~|Copy~|Paste|-|Select All|", d["box"][0]["mac"]
    assert d["cut"][0]["box"] == "" and d["pasted"][0]["box"] == "some words"

    # Projects: chats work in the folder, can move in and out, and outlive the project.
    code = T + "/work"
    d = play([
        f"pick {code}", "side Add project", "sleep 100", dump("made"), "type run pwd", "key enter", "wait", "waitname", dump("in"), f"shot {SHOTS}/e-project.png",
        "side About say hi 4", "type /move", "key enter", "sleep 50", dump("where"), "key enter", "sleep 100", "type run pwd", "key enter", "wait", dump("moved"),
        "type /move", "key enter", "sleep 50", "type no pro", "key enter", "sleep 100", "type run pwd; touch made", "key enter", "wait", dump("out"),
        "sidemenu About say hi 4", "sleep 50", dump("menu"), "choose Rename", "sleep 50", dump("typing"), "type Renamed", f"shot {SHOTS}/g-rename.png", "key enter", "sleep 50", dump("named"),
        "sidetwice Renamed", "sleep 50", "type zzz", "key escape", "sleep 50", dump("kept"),
        "sidemenu work", "sleep 50", dump("pmenu"), "side work", "sleep 50", dump("shut"), "side work", "sidemore work", "sleep 50", dump("plus"),
    ])
    assert d["made"][0]["folder"] == code and rows(d, "made")[1] == "work" and d["made"][0]["model"] == "fake/m"
    assert f"Tool|{code}" in d["in"][1] and rows(d, "in")[1:3] == ["work", ">About run pwd"], rows(d, "in")
    assert "work" in d["where"][0]["picker"] and f"Tool|{code}" in d["moved"][1] and rows(d, "moved")[2] == ">About say hi 4", rows(d, "moved")
    assert "/data/chats/20" in d["out"][0]["folder"] and "say-hi-4" in d["out"][1].split("run pwd")[-2], d["out"][1]
    # The menu macOS would show: submenus in brackets, the current choice starred.
    assert not MAC or d["menu"][0]["mac"] == "Open|Rename|Move to[work][-][No Project*]|Show in Finder|-|Move to Trash|", d["menu"][0]["mac"]
    assert not MAC or d["pmenu"][0]["mac"] == "New Chat|Rename|Move Up~|Move Down~|Show in Finder|-|Remove from Hemo|", d["pmenu"][0]["mac"]
    assert d["typing"][0]["renaming"] == "About say hi 4" and d["typing"][0]["box"] == "" and d["kept"][0]["title"] == "Renamed", d["typing"][0]
    assert ">Renamed" in rows(d, "named") and d["named"][0]["title"] == "Renamed"
    assert ">About run pwd" not in rows(d, "shut") and "About run pwd" not in rows(d, "shut") and d["plus"][0]["folder"] == code

    # The list shown where there can be no menu, as under Wayland: no gray items, and submenus written out.
    e = play(["sidemenu Renamed", "listmenu", "sleep 50", dump("list"), f"shot {SHOTS}/g-menu.png", "type to: work", "key enter", "sleep 100", dump("in"), "sidemenu Renamed", "listmenu", "type no pro", "key enter", "sleep 100", dump("out")])
    assert e["list"][0]["picker"] == f"Choose:  / Open / Rename / Move to: work / Move to: No Project / Show in {FINDER} / Move to Trash / ", e["list"][0]["picker"]
    a, b = rows(e, "in"), rows(e, "out")
    assert a.index("Renamed") < a.index("Chats") and b.index("Renamed") > b.index("Chats"), (a, b)

    # What a chat makes is beside its record. One in a project has only the record.
    ids = cards()
    assert sorted(os.listdir(f"{T}/data/chats/{ids['Renamed']}")) == ["card.json", "chat.jsonl", "made"]
    assert sorted(os.listdir(f"{T}/data/chats/{ids['About run pwd']}")) == ["card.json", "chat.jsonl"] and not os.path.exists(T + "/home/Hemo")
    d = play(["sidemenu About run pwd", "sleep 50", dump("m"), f"pick {T}/data/chats/{ids['Renamed']}", "side Add project", "sleep 100", "side Renamed", "sleep 50", "key backspace cmd shift", "sleep 100", dump("held"),
              f"sidemenu {ids['Renamed']}", "sleep 50", "choose Remove from Hemo", "sleep 50"])
    assert f".Show in {FINDER} / 0.Show Project in {FINDER} / " in d["m"][0]["popup"] and "Remove the project first" in d["held"][0]["notice"] and "Renamed" in "".join(rows(d, "held")), d["held"][0]

    # Deleting: the chat's own folder goes too, a project's stays. One still working is stopped first.
    open(code + "/keep.txt", "w").write("x")
    d = play([
        "side Renamed", "type /delete", "key enter", "sleep 100", dump("one"), "side About run pwd", "key backspace cmd shift", "sleep 100", dump("project"),
        "side About say hi 5", "type slow", "key enter", "sleep 500", "key backspace cmd shift", "sleep 800", dump("running"),
    ])
    assert "Renamed" not in rows(d, "one") and d["one"][0]["title"] == "New chat" and "Trash" in d["one"][0]["notice"], d["one"][0]
    assert "About run pwd" not in rows(d, "project") and os.path.exists(code + "/keep.txt")
    assert not any("hi 5" in r for r in rows(d, "running")), rows(d, "running")
    assert len(os.listdir(T + "/data/trash")) == 3, os.listdir(T + "/data/trash")
    for name in ("Renamed", "About run pwd", "About say hi 5"):
        assert not os.path.exists(f"{T}/data/chats/{ids[name]}") and os.path.exists(f"{T}/data/trash/{ids[name]}/chat.jsonl")

    # The button in the title strip hides the chat list and brings it back, and typing goes on. Clicks count from the chat's left edge.
    button = 90 if MAC else 24
    side = lambda: json.load(open(f"{T}/data/Choices.json"))["side"]
    play([f"click {button - 240} 15", "sleep 100", "type still here", dump("hid"), f"shot {SHOTS}/h-hidden.png"])
    assert not side() and "box=still here" in open(f"{T}/hid").read()
    play([f"click {button} 15", "sleep 100", "type and here", dump("back"), f"shot {SHOTS}/h-shown.png"])
    assert side() and "box=and here" in open(f"{T}/back").read()

    # Quitting with a chat at work asks once.
    d = play(["type slow", "key enter", "sleep 300", "key q cmd", "sleep 50", dump("asked"), "key b cmd", "sleep 50", f"shot {SHOTS}/f-noside.png", "key q cmd"])
    assert "still working" in d["asked"][0]["notice"], d["asked"][0]
    logs = [open(f"{T}/data/chats/{x}/chat.jsonl").read() for x in cards().values()]
    assert sum('"finish":"stopped"' in x for x in logs) == 1, "quitting must stop the reply and keep what came"
    print("ok: chats")
finally:
    done()
