"""The settings screen: adding a server, its key and models, and removing it. usage: settings.py PATH_TO_APP [KEEP_DIR]"""
import json, os

from harness import SHOTS, T, URL, asked, done, dump, play

FILE = T + "/data/Settings.json"


def saved():
    return json.load(open(FILE))["provider"]


try:
    # From nothing: the app says what to do, and everything is set inside it.
    os.remove(FILE)
    d = play([
        dump("empty"), "type hi", "key enter", "sleep 100", dump("unset"),
        "key , cmd", "sleep 50", dump("first"), "key enter", "sleep 50", dump("blank"),
        "type http://example.com/v1", "key tab", "sleep 50", dump("refused"), "key tab shift", dump("again"),
        "key a cmd", f"type {URL[:-3]}", "key tab", "sleep 400", dump("lost"), "key tab shift", f"type {URL[7:]}/", "key tab", "sleep 400", dump("models"), f"shot {SHOTS}/s1-server.png",
        "type two words", "key tab", "sleep 50", dump("badkey"), "key tab shift", "key a cmd", "type sk-sesame", dump("typing"), f"shot {SHOTS}/s2-key.png", "key c cmd", "sleep 50", dump("copy"), "key tab", "sleep 500", dump("kept"), "type start-it --now", "key tab", "sleep 50", "key tab",
        "type 128k", "key tab", "sleep 50", "key space", "sleep 50", dump("set"), "key down", "sleep 50", "key space", "sleep 50", dump("sees"),
        "key escape", "sleep 50", dump("list"), f"shot {SHOTS}/s3-list.png", "key escape", "sleep 50", dump("closed"),
        "type say hello", "key enter", "sleep 600", dump("sent"), f"shot {SHOTS}/s4-waiting.png", "wait", dump("answered"),
    ], "--folder", T + "/work")
    P = {k: v[0]["prefs"] for k, v in d.items()}
    assert "No model is set up yet" in d["empty"][1] and "No model is set up yet" in d["unset"][1].split("User|hi")[1], d["unset"]
    assert ">+ Add a server" in P["first"] and P["blank"].endswith("typing: "), (P["first"], P["blank"])
    assert "must use https" in P["refused"] and P["again"].endswith("typing: http://example.com/v1"), (P["refused"], P["again"])
    assert "answered 404" in P["lost"] and "/v1" in P["lost"].split("answered 404")[1], P["lost"]  # the port can have a 404 in it
    # What the server says about a model is there without typing: org/eyes has a size and sees pictures.
    assert "m  not set  [ ]" in P["models"] and "org/eyes  65536  [x]" in P["models"] and "answered 404" not in P["models"], P["models"]
    assert "don't have" in P["badkey"] and "sesame" not in P["typing"] and d["copy"][0]["clip"] == "", (P["badkey"], P["typing"])
    assert "Kept safe" in P["kept"] and "131072" in P["set"], (P["kept"], P["set"])
    assert P["list"].count("2 models") == 1 and P["closed"] == "", P["list"]
    assert d["sent"][0]["waiting"] == "true" and d["answered"][0]["waiting"] == "false" and "said hello" in d["answered"][1], d["answered"]
    s = saved()
    assert len(s) == 1 and s[0]["base_url"] == URL and s[0]["name"] == URL[7:-3] and "sesame" not in open(FILE).read(), s
    assert s[0]["start_command"] == "start-it --now" and "start-it --now" in P["set"], (s, P["set"])
    assert [(m["id"], m["context"], m["images"]) for m in s[0]["model"]] == [("m", 131072, True), ("org/eyes", 0, False)] and s[0]["model"][1]["images_set"], s  # both ticks were changed by hand
    gets = [json.loads(x) for x in open(T + "/requests.get")]
    assert gets[-1] == {"path": "/v1/models", "auth": "Bearer sk-sesame"}, gets
    posts = [json.loads(x) for x in open(T + "/requests")]
    assert posts[-1]["auth"] == "Bearer sk-sesame"
    keys = os.listdir(T + "/script.keys")
    assert len(keys) == 1, keys

    # The mouse, typing that is not finished when the app quits, and showing a chat instead.
    row = lambda n: 30 + 26 * n + 13
    d = play(["key , cmd", "sleep 50", f"click 60 {row(1)}", "sleep 400", dump("open"), f"click 200 {row(3)}", "sleep 50", dump("key"), "key escape", "key n cmd", "sleep 100", dump("chat"),
              "key , cmd", "sleep 50", "key enter", "sleep 400", "key tab", "key tab", "key tab", "key tab", "key a cmd", "type 4096", "key q cmd"])
    assert URL in d["open"][0]["prefs"] and "typing: " in d["key"][0]["prefs"] and d["chat"][0]["prefs"] == "", d["key"][0]
    assert saved()[0]["model"][0]["context"] == 4096, saved()

    # A server gets another name, and the chats, what new ones start with and the key all stay with it.
    cards = lambda: [json.load(open(f"{T}/data/chats/{c}/card.json"))["model"] for c in os.listdir(T + "/data/chats")]
    was = URL[7:-3]
    assert cards() == [was + "/m"], cards()
    fields = ["key , cmd", "sleep 50", "key enter", "sleep 400", "key tab", "key tab", "key tab"]
    d = play([*fields, dump("name"), "key a cmd", "type a/b", "key tab", "sleep 50", dump("slash"), "key tab shift", "key a cmd", "type my box", "key tab", "sleep 400", dump("named"), f"shot {SHOTS}/s9-name.png", "key escape", "sleep 50", dump("back"),
              "key escape", "sleep 50", dump("page")])
    assert d["name"][0]["prefs"].endswith("typing: " + was) and "can't have a slash" in d["slash"][0]["prefs"], (d["name"][0], d["slash"][0])
    assert "Asking" not in d["named"][0]["prefs"] and "my box" in d["back"][0]["prefs"] and d["page"][0]["model"] == "my box/m", (d["named"][0], d["page"][0])
    assert saved()[0]["name"] == "my box" and cards() == ["my box/m"] and json.load(open(T + "/data/Choices.json"))["model"] == "my box/m", (saved(), cards())
    title = next(json.load(open(f"{T}/data/chats/{c}/card.json"))["title"] for c in os.listdir(T + "/data/chats"))
    d = play(["sleep 200", f"side {title}", "sleep 100", dump("old"), "type say again", "key enter", "sleep 200", "wait", dump("sent")])
    assert d["old"][0]["model"] == "my box/m" and "said again" in d["sent"][1], d["sent"]
    assert json.loads(open(T + "/requests").read().strip().split("\n")[-1])["auth"] == "Bearer sk-sesame"

    # The gear opens and closes the settings. Text gets larger and smaller with keys, a typed size and the slider, and stays so.
    size = lambda: json.load(open(FILE))["text_size"]
    d = play(["click 916 15", "sleep 100", dump("gear"), f"shot {SHOTS}/s6-gear.png", "click 916 15", "sleep 100", dump("shut"), "key = cmd", "sleep 50", "key + cmd", "sleep 100", "type larger", dump("larger"), f"shot {SHOTS}/s7-larger.png"])
    assert "Text size" in d["gear"][0]["prefs"] and d["shut"][0]["prefs"] == "" and d["larger"][0]["box"] == "larger" and size() == 125, (d["gear"][0]["prefs"], size())
    d = play(["type /text-size", "key enter", "sleep 50", dump("slider"), f"shot {SHOTS}/s8-slider.png", "key right", "key enter", "sleep 100"])
    assert "125% / 140% / " in d["slider"][0]["picker"] and size() == 140, (d["slider"][0], size())
    d = play(["key - cmd", "sleep 50", "key 0 cmd", "sleep 50", "key , cmd", "sleep 50", "key tab shift", "sleep 50", dump("at"), "type 300", "key tab", "sleep 100", dump("bad"), "key tab shift", "key a cmd", "type 90", "key tab", "sleep 100"])
    assert ">100" in d["at"][0]["prefs"].split("Text size")[1] and "from 75 to 160" in d["bad"][0]["prefs"].split("Text size")[1] and size() == 90, (d["at"][0], d["bad"][0], size())

    # The lists follow the server without opening its page: at start, and each time the settings open.
    with open(FILE) as f:
        old = json.load(f)
    old["provider"][0]["model"] = [{"id": "gone"}, {"id": "m", "context": 4096}]
    json.dump(old, open(FILE, "w"))
    json.dump([{"id": "m", "max_model_len": 9000}, {"id": "fresh", "max_model_len": 128000, "model_type": "vlm"}], open(T + "/requests.models", "w"))
    play(["sleep 500"])
    m = saved()[0]["model"]
    assert [x["id"] for x in m] == ["m", "fresh"] and m[0]["context"] == 4096 and m[1]["server_context"] == 128000 and m[1]["server_images"], m
    n = len(open(T + "/requests.get").readlines())
    d = play(["sleep 500", "key , cmd", "sleep 500", dump("fresh"), "key escape", "type /model", "key enter", "sleep 50", f"shot {SHOTS}/s5-picker.png"])
    assert "2 models" in d["fresh"][0]["prefs"] and len(open(T + "/requests.get").readlines()) == n + 2, d["fresh"][0]

    # Removing takes two presses, and the key goes too. A server never filled in leaves nothing.
    d = play(["key , cmd", "sleep 50", "key enter", "sleep 400", "key tab shift", "key tab shift", dump("at"), "key enter", "sleep 50", dump("sure"), "key enter", "sleep 50", dump("gone"),
              "key enter", "sleep 50", "key escape", "sleep 50", dump("none")])
    assert ">Remove this server" in d["at"][0]["prefs"] and "Press again" in d["sure"][0]["prefs"] and "models" not in d["gone"][0]["prefs"], d["sure"][0]
    assert saved() == [] and os.listdir(T + "/script.keys") == [], saved()
    print("ok: settings")
finally:
    done()
