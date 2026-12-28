"""Many chats: the list, projects, titles, deleting, models, several working at once. usage: chats.py PATH_TO_APP [KEEP_DIR]"""
import json, os, time

from harness import SHOTS, T, asked, done, dump, play

with open(T + "/data/settings.toml", "a") as f:
    f.write('[[provider.model]]\nid = "eyes"\nimages = true\n')


def rows(d, name):
    return [x for x in d[name][0]["list"].split(" / ") if x]


def cards():
    out = {}
    for id in os.listdir(T + "/data/chats"):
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
    assert d["models"][0]["picker"] == "Model:  / m / eyes / " and d["set"][0]["model"] == "fake/eyes" and d["set"][0]["picker"] == ""
    assert d["new"][0]["model"] == "fake/eyes" and d["new"][0]["effort"] == "high" and d["path"][0]["box"] == "/Users/x", d["path"][0]

    # Projects: chats work in the folder, can move in and out, and outlive the project.
    code = T + "/work"
    d = play([
        f"pick {code}", "side Add project", "sleep 100", dump("made"), "type run pwd", "key enter", "wait", "waitname", dump("in"), f"shot {SHOTS}/e-project.png",
        "side About say hi 4", "type /move", "key enter", "sleep 50", dump("where"), "key enter", "sleep 100", "type run pwd", "key enter", "wait", dump("moved"),
        "type /move", "key enter", "sleep 50", "type no pro", "key enter", "sleep 100", "type run pwd", "key enter", "wait", dump("out"),
        "sidemore About say hi 4", "sleep 50", "type rena", "key enter", "sleep 50", "key backspace cmd", "type Renamed", "key enter", "sleep 50", dump("named"),
        "side work", "sleep 50", dump("shut"), "side work", "sidemore work", "sleep 50", dump("plus"),
    ])
    assert d["made"][0]["folder"] == code and rows(d, "made")[1] == "work" and d["made"][0]["model"] == "fake/eyes"
    assert f"Tool|{code}" in d["in"][1] and rows(d, "in")[1:3] == ["work", ">About run pwd"], rows(d, "in")
    assert "work" in d["where"][0]["picker"] and f"Tool|{code}" in d["moved"][1] and rows(d, "moved")[2] == ">About say hi 4", rows(d, "moved")
    assert "Hemo/20" in d["out"][0]["folder"] and "say-hi-4" in d["out"][1].split("run pwd")[-2], d["out"][1]
    assert ">Renamed" in rows(d, "named") and d["named"][0]["title"] == "Renamed"
    assert ">About run pwd" not in rows(d, "shut") and "About run pwd" not in rows(d, "shut") and d["plus"][0]["folder"] == code

    # Deleting: the chat's own folder goes too, a project's stays. One still working is stopped first.
    ids, homes = cards(), lambda: os.listdir(T + "/home/Hemo")
    before = len(homes())
    open(code + "/keep.txt", "w").write("x")
    d = play([
        "side Renamed", "type /delete", "key enter", "sleep 100", dump("one"), "side About run pwd", "key backspace cmd shift", "sleep 100", dump("project"),
        "side About say hi 5", "type slow", "key enter", "sleep 500", "key backspace cmd shift", "sleep 800", dump("running"),
    ])
    assert "Renamed" not in rows(d, "one") and d["one"][0]["title"] == "New chat" and "Trash" in d["one"][0]["notice"], d["one"][0]
    assert "About run pwd" not in rows(d, "project") and os.path.exists(code + "/keep.txt")
    assert not any("hi 5" in r for r in rows(d, "running")), rows(d, "running")
    assert len(homes()) == before - 2 and len(os.listdir(T + "/data/trash")) == 5, (homes(), os.listdir(T + "/data/trash"))
    for name in ("Renamed", "About run pwd", "About say hi 5"):
        assert not os.path.exists(f"{T}/data/chats/{ids[name]}") and os.path.exists(f"{T}/data/trash/{ids[name]}/log.jsonl")

    # Quitting with a chat at work asks once.
    d = play(["type slow", "key enter", "sleep 300", "key q cmd", "sleep 50", dump("asked"), "key b cmd", "sleep 50", f"shot {SHOTS}/f-noside.png", "key q cmd"])
    assert "still working" in d["asked"][0]["notice"], d["asked"][0]
    logs = [open(f"{T}/data/chats/{x}/log.jsonl").read() for x in os.listdir(T + "/data/chats")]
    assert sum('"finish":"stopped"' in x for x in logs) == 1, "quitting must stop the reply and keep what came"
    print("ok: chats")
finally:
    done()
