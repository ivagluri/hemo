"""Drives the real app against the fake model server, off screen. usage: SCRIPT PATH_TO_APP [KEEP_DIR]"""
import difflib, json, os, re, shutil, subprocess, sys, tempfile, tomllib

MAC = sys.platform == "darwin"
# What the app calls the program that shows files.
FINDER = "Finder" if MAC else "File Manager"
APP = os.path.abspath(sys.argv[1])
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
T = os.path.realpath(tempfile.mkdtemp(prefix="hemo-win-"))
SHOTS = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else T
for d in ("data", "home", "work", "assets"):
    os.makedirs(f"{T}/{d}")
os.makedirs(SHOTS, exist_ok=True)
for f in ("picture.png", "clip.mp4"):
    shutil.copy(f"{ROOT}/spike/assets/{f}", f"{T}/assets/{f}")
server = subprocess.Popen([sys.executable, ROOT + "/console/tests/fake_model.py", T + "/requests"], stdout=subprocess.PIPE, text=True)
port = server.stdout.readline().strip()
URL = f"http://127.0.0.1:{port}/v1"


def settings(*models, **more):
    """Writes settings with these models on the fake server."""
    with open(T + "/data/Settings.json", "w") as f:
        json.dump({"default_model": "fake/m", "effort": "low", "provider": [{"name": "fake", "base_url": URL, "model": list(models)}], **more}, f)


settings({"id": "m", "context": 131072})
# A login shell of its own, so a test does not depend on the person's.
os.makedirs(T + "/bin")
for name, text in {"shell": f'echo Welcome\nPATH={T}/bin:/usr/bin:/bin; export PATH\neval "$4"', "only-in-profile": "echo found it"}.items():
    with open(f"{T}/bin/{name}", "w") as f:
        f.write(f"#!/bin/sh\n{text}\n")
    os.chmod(f"{T}/bin/{name}", 0o755)


def play(steps, *args, shell="shell"):
    """Runs a script and returns its dumps, by name."""
    with open(T + "/script", "w") as f:
        f.write("\n".join(steps + ["quit"]) + "\n")
    env = dict(os.environ, HEMO_HOME=T + "/data", HOME=T + "/home", SHELL=f"{T}/bin/{shell}", PATH="/usr/bin:/bin", TMPDIR=T)
    with open(T + "/trace", "w+") as trace:
        p = subprocess.Popen([APP, "--script", T + "/script", *args], env=env, stdout=trace, stderr=trace)
        try:
            code = p.wait(timeout=20)
        except subprocess.TimeoutExpired:
            stacks = subprocess.run(["sample", str(p.pid), "1", "-mayDie"], capture_output=True, text=True).stdout if MAC else ""
            p.kill()
            p.wait()
            code = "stuck\n" + "\n".join(stacks.split("\n")[:90])
        trace.seek(0)
        assert code == 0, f"{code}\n--- last steps\n" + "".join(trace.readlines()[-24:])
    out = {}
    for s in steps:
        if s.startswith("dump "):
            head, _, rows = open(s[5:]).read().partition("\n---\n")
            fields = dict(x.split("=", 1) for x in head.split("\n") if "=" in x)
            out[os.path.basename(s[5:])] = (fields, rows.replace("Band.", ""))
    return out


def texts():
    """The defaults in the Prompts.toml that the app wrote, by key."""
    lines, on = [], False
    for l in open(T + "/data/Prompts.toml").read().split("\n"):
        starts = re.match(r"#[a-z_]+ = ", l)
        if starts or on:
            lines.append(l[1:])
            on = l.count("'''") == 1 if starts else not l.endswith("'''")
    return tomllib.loads("\n".join(lines))


def dump(name):
    return f"dump {T}/{name}"



def asked():
    """The requests the model got, without those for titles."""
    all = [json.loads(x)["body"]["messages"] for x in open(T + "/requests").read().strip().split("\n")]
    return [m for m in all if not str(m[-1]["content"]).startswith("Write a title")]


def done():
    server.kill()
    shutil.rmtree(T)
