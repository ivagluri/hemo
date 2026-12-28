"""Commands and skills: found, listed, started and told to the model. usage: recipes.py PATH_TO_APP [KEEP_DIR]"""
import json, os

from harness import ROOT, SHOTS, T, asked, done, dump, play

WORK = T + "/work"


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


try:
    play(["sleep 50"], "--folder", WORK)
    assert os.path.isdir(T + "/data/Commands") and os.path.isdir(T + "/data/Skills")
    put(T + "/data/Commands/Review.md", "---\ndescription: Reviews the changes\nargument-hint: \"[focus]\"\n---\nReview it. Focus on ${1:-everything}.")
    put(T + "/data/Commands/tidy.md", "Tidy up here.")
    put(T + "/data/Commands/title.md", "Never seen: Hemo has one.")
    put(WORK + "/Skills/sprites/SKILL.md", "---\nname: sprites\ndescription: Makes sprite sheets. Use for game art.\n---\nRead sizes.md first.")
    put(T + "/home/.claude/skills/far/SKILL.md", "---\ndescription: From another agent\n---\nFar text.")
    d = play([
        "type /", "sleep 100", dump("list"), f"shot {SHOTS}/r1-list.png", "type rev", "key enter", "sleep 50", dump("name"), "type parsers", "key enter", "wait", dump("command"), f"shot {SHOTS}/r2-command.png",
        "find Context: command", "sleep 50", dump("open"), "find Context: command", "sleep 50",
        "type /", "sleep 50", "type tidy", "key enter", "wait", "type /sprites a corgi", "key enter", "wait", dump("skill"),
        "type /tmp/x is a path", "key enter", "wait", dump("path"),
    ], "--folder", WORK)
    picks = d["list"][0]["picker"]
    assert all(x in picks for x in ("/Review", "/tidy", "/sprites", "/far")) and picks.count("/title") == 1, picks
    assert d["name"][0]["box"] == "/Review " and d["name"][0]["running"] == "false", d["name"][0]
    rows = d["command"][1]
    assert "Context: system prompt, skills sprites, far, what Hemo adds, 5 tools (about" in rows or "Context: system prompt, skills sprites, far, what Hemo adds, 4 tools (about" in rows, rows
    assert "None|Context: command Review (about 7 tokens)\nUser|/Review parsers" in rows and "Focus on" not in rows.split("reply to")[0], rows
    assert "Thinking|Review it. Focus on parsers." in d["open"][1], d["open"][1]
    said = [m["content"] for m in asked()[-1] if m["role"] == "user"]
    assert said[0] == "Review it. Focus on parsers." and said[1] == "Tidy up here." and said[3] == "/tmp/x is a path", said
    assert said[2].startswith("The user wants you to use the skill sprites. Paths in it start from " + WORK + "/Skills/sprites.") and "Read sizes.md first." in said[2] and said[2].endswith("a corgi"), said[2]
    assert "Context: skill sprites" in d["skill"][1] and d["path"][1].count("Context: skill") == 1, d["path"][1]
    system = asked()[-1][0]["content"]
    assert f"- sprites ({WORK}/Skills/sprites/SKILL.md): Makes sprite sheets. Use for game art." in system and "- far (" in system and "tidy" not in system, system
    doc = open(ROOT + "/PROMPTS.md").read()
    assert [x for x in system.split("\n") if x.startswith("Skills are files")][0] in doc and "The user wants you to use the skill <name>. Paths in it start from <folder>." in doc

    # Reopened, it looks the same.
    chat = [x for x in os.listdir(T + "/data") if os.path.exists(f"{T}/data/{x}/chat.jsonl")][0]
    e = play([dump("again")], "--resume", chat)
    assert e["again"][1].strip() == d["path"][1].strip(), e["again"][1]

    # Without those for other agents, by command and in the settings.
    d = play(["type /other-agents", "key enter", "sleep 100", dump("off"), "type /", "sleep 100", dump("list"), "key escape", "type hello", "key enter", "wait", dump("told"), "key , cmd", "sleep 50", dump("prefs"), f"shot {SHOTS}/r3-settings.png", "key tab shift", "key space", "sleep 100", dump("on")], "--folder", WORK)
    assert "Only your own" in d["off"][0]["notice"] and "/far" not in d["list"][0]["picker"] and "/sprites" in d["list"][0]["picker"], d["list"][0]
    assert "- far (" not in asked()[-1][0]["content"] and "[ ]" in d["prefs"][0]["prefs"] and "[x]" in d["on"][0]["prefs"], d["on"][0]["prefs"]
    assert json.load(open(T + "/data/Settings.json"))["other_agents"] is True
    print("ok: recipes")
finally:
    done()
