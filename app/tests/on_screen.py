"""Checks what only works on screen: video, and macOS's own shortcuts such as Fn-E. Briefly shows a
panel that can't take the keyboard or mouse. On Linux, where video draws off screen too, nothing is shown. usage: on_screen.py PATH_TO_APP"""
import json, os, shutil, subprocess, sys, tempfile

APP, ROOT = os.path.abspath(sys.argv[1]), os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
T = os.path.realpath(tempfile.mkdtemp(prefix="hemo-vid-"))
os.makedirs(T + "/data/chats/one"), os.makedirs(T + "/work")
shutil.copy(ROOT + "/spike/assets/clip.mp4", T + "/work/clip.mp4")
base = {"at": "", "failed": False, "prompt_tokens": 0, "completion_tokens": 0, "took_ms": 0}
events = [{"kind": "chat", "text": "s", "folder": T + "/work", "model": "m"}, {"kind": "user", "text": "play"}, {"kind": "assistant", "text": "![A clip](clip.mp4)", "finish": "stop"}]
with open(T + "/data/chats/one/chat.jsonl", "w") as f:
    f.writelines(json.dumps({**base, **e}) + "\n" for e in events)
with open(T + "/data/Settings.json", "w") as f:
    json.dump({"default_model": "f/m", "provider": [{"name": "f", "base_url": "http://127.0.0.1:1/v1", "model": [{"id": "m"}]}]}, f)
shots = ["first", "still", "play1", "play2", "pause1", "pause2"]
steps = ["sleep 700", "shot first", "sleep 300", "shot still", "click 300 250", "sleep 600", "shot play1", "sleep 300", "shot play2", "click 300 250", "sleep 300", "shot pause1", "sleep 300", "shot pause2"]
# Fn-E, Fn-D, Control-Command-Space, then a plain E.
keys = [(101, 0x800000), (100, 0x800000), (32, 0x140000), (101, 0)]
MAC = sys.platform == "darwin"
for i, (key, flags) in enumerate(keys if MAC else []):
    steps += [f"syskey {key} {flags}", "sleep 150", f"dump {T}/key{i}"]
steps += [f"sysdrop {T}/work/clip.mp4", "sleep 200", f"dump {T}/drop1", f"sysdrop data:{ROOT}/spike/assets/picture.png", "sleep 300", f"dump {T}/drop2"]
steps.append("quit")
with open(T + "/s", "w") as f:
    f.write("\n".join(s.replace("shot ", f"shot {T}/") for s in steps) + "\n")


def pixels(name):
    # The left part of the video, away from the play button.
    cmd = ["ffmpeg", "-v", "error", "-i", f"{T}/{name}", "-vf", "crop=500:500:100:200", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


try:
    env = dict(os.environ, HEMO_HOME=T + "/data")
    p = subprocess.run([APP, "--script", T + "/s", *(["--panel", "yes"] if MAC else []), "--resume", "one"], env=env, capture_output=True, text=True, timeout=25)
    assert p.returncode == 0, p.stderr
    ran = [dict(x.split("=", 1) for x in open(f"{T}/key{i}").read().split("\n---")[0].split("\n"))["menu"] for i in range(4 if MAC else 0)]
    assert not MAC or ran == ["orderFrontCharacterPalette:", "startDictation:", "orderFrontCharacterPalette:", ""], ran
    assert "attached=1\n" in open(T + "/drop1").read() and "attached=2\n" in open(T + "/drop2").read(), "drops"
    px = {n: pixels(n) for n in shots}
    assert max(px["first"]) > 200, "no first frame"
    assert px["first"] == px["still"], "it moves before it is clicked"
    assert px["play1"] != px["first"] and px["play1"] != px["play2"], "it does not play"
    assert px["pause1"] == px["pause2"], "it does not pause"
    print("ok: on screen")
finally:
    shutil.rmtree(T)
