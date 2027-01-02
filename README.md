<p align="center"><img src="app/icon/hemo.png" width="160" alt="Hemo's icon: a red h with a prompt arrow"></p>

# Hemo

A native chat and coding agent for local models, on macOS and Linux, written in [Blood](https://github.com/anomalyco/blood).

**This is an experiment with Blood and a personal tool, not a production app.** It is entirely AI-built. Blood itself is pre-alpha, so expect rough edges, and no support.

It streams chats with any OpenAI-compatible server, shows tool calls while the model still writes them, runs them in a sandbox, shows pictures and videos in place, and takes MCP tool servers, Markdown commands and skills.

Nothing it tells a model is hidden: `~/Hemo/Prompts.toml` lists every text of Hemo's own, the names of its tools and their arguments, and the limits on what a model gets, each with what it is for, and you can change them. The defaults are in [engine/prompts.blood](engine/prompts.blood).

| Folder | What it is |
|---|---|
| `engine/` | The agent: chat log, model requests, sandboxed tools and the loop. No interface. |
| `app/` | The window: chat list, chat view, message box, and the threads that run the engine. |
| `hook/` | What a [plugin](#plugins) and the window say to each other. `examples/square` is a plugin to copy from. |
| `console/` | The engine on a command line, for testing it without the window. |
| `spike/` | The stage 0 test window. Throwaway. |

Needs Blood 0.0.30, and an Apple silicon Mac or a Linux PC. Linux needs [a few more things](#linux). HTTPS goes through AWS-LC, which Blood downloads at the first build; Blood's own part of that is not audited.

```sh
./make-app.sh                       # builds build/Hemo.app, or build/Hemo on Linux
open build/Hemo.app                 # on Linux: build/Hemo
```

Everything is in `~/Hemo` (`$HEMO_HOME` overrides it): `Settings.json`, `System prompt.md`, and in `chats` a folder for each chat with its record, `chat.jsonl`, and whatever it made. Cmd-comma, or Ctrl-comma on Linux, opens the settings: add a server by its address, and its models are read from it. Its name can be changed there too, and chats keep their model. An API key typed there goes to the Keychain, or to the desktop's keyring on Linux. `Commands` and `Skills` there hold Markdown files that `/name` starts. `/mcp` adds tool servers (MCP over stdio), by the command that starts them.

`Prompts.toml` is there too, written by Hemo with everything commented out; `/engineprompts` shows it. Take the `#` off a text or a number to change it, and it counts from your next message on. If Hemo can't use what you wrote, it says why and sends nothing. What you leave alone follows Hemo's defaults, also after an update. The system prompt has a file of its own, `System prompt.md`, which `/systemprompt` edits.

`/private` is for a chat that is not saved. The conversation stays in memory, and what has to be a file, such as pictures and long output, goes in a temporary folder that is deleted with the chat or when Hemo quits; after a crash, at the next start. What the model writes in a project or elsewhere stays, and the model server and tool servers see the chat as always and may keep records of their own.

`⌘+`, `⌘-` and `⌘0` (Ctrl on Linux), `/text-size` or the settings make everything in the window larger or smaller, from 75% to 160%.

A model server can have a start command, on its page in the settings or with `/start-command`, such as `ssh -o BatchMode=yes my-server ./start-llm.sh`. It runs when a message, or `/compact`, can't connect to the server: once for each message, one at a time, and never just because Hemo was opened. The chat shows the command and what it printed, and then your message is sent. The model gets none of that. It runs as you, outside the sandbox and without a time limit; Esc stops it. It should end once the server is ready, because Hemo tries for only about 17 seconds after that. If it leaves a server running on this computer, send that server's output to a file or `/dev/null`.

## Plugins

A plugin is a small Blood package that is built into Hemo. It can show panels over the chat and a few words at the bottom, react to what the chat does, and add `/` commands. It gets no files, network or programs, and nothing it does reaches the model. Put its folder in `plugins/`, which git ignores, run `./make-app.sh` and start Hemo again; to remove it, take the folder away and do the same. `/name` switches one on and off. [plugins.md](plugins.md) says how to write one, for people and for models.

## Tests

These are the Mac's paths. On Linux the app is `build/Hemo`.

```sh
app/tests/make-assets.sh            # once: the picture and video that the tests use; needs ffmpeg
blood test && blood check && blood lint
blood build console.main -o build/hemo
python3 console/tests/end_to_end.py build/hemo   # the built program against a fake model server
python3 app/tests/window.py build/Hemo.app/Contents/MacOS/Hemo DIR   # the window, off screen; screenshots go in DIR
python3 app/tests/chats.py build/Hemo.app/Contents/MacOS/Hemo DIR    # many chats, projects, deleting; the same way
python3 app/tests/steering.py build/Hemo.app/Contents/MacOS/Hemo DIR # messages while the model works; the same way
python3 app/tests/compact.py build/Hemo.app/Contents/MacOS/Hemo DIR  # compaction; the same way
python3 app/tests/servers.py build/Hemo.app/Contents/MacOS/Hemo DIR  # tool servers (MCP); the same way
python3 app/tests/present.py build/Hemo.app/Contents/MacOS/Hemo DIR  # files given by linking them; the same way
python3 app/tests/recipes.py build/Hemo.app/Contents/MacOS/Hemo DIR  # commands and skills; the same way
python3 app/tests/settings.py build/Hemo.app/Contents/MacOS/Hemo DIR # the settings screen; the same way
python3 app/tests/starting.py build/Hemo.app/Contents/MacOS/Hemo DIR # the command that starts a model server; the same way
python3 app/tests/writing.py build/Hemo.app/Contents/MacOS/Hemo DIR  # tool calls while the model writes them; the same way
python3 app/tests/prompts.py build/Hemo.app/Contents/MacOS/Hemo DIR  # changing Hemo's own texts; the same way
python3 app/tests/private.py build/Hemo.app/Contents/MacOS/Hemo DIR  # chats that are not saved; the same way
./make-app.sh Square examples/square && python3 app/tests/plugins.py build/Square.app/Contents/MacOS/Hemo DIR   # plugins, with the example built in
python3 app/tests/on_screen.py build/Hemo.app/Contents/MacOS/Hemo   # shows a panel for a few seconds, on a Mac only; needs ffmpeg
```

## What the sandbox does and doesn't do

This is the Mac's, `sandbox-exec`. Linux has [its own](#linux), with nearly the same rules.

Commands can write only in the working folder and the system's temporary folders. They can't start programs through LaunchServices, Apple events or launchd, or signal processes they didn't start, change Hemo's own records, or read the Keychain with `security`. They **can** read any file you can read, and use the network. Tool servers run under the same rules, plus the one folder the settings may name for each, and don't get variables that look like keys, tokens or passwords. It limits accidents; it is not a wall against a determined attacker.

## Linux

Does what the Mac version does, but for the gaps below. Tried only on Debian 13 under X11. Besides Blood it needs Clang 19, a Vulkan driver, `wgpu-native` v29 in `/usr/local`, `bubblewrap`, the DejaVu fonts, and `libsecret-tools`, which keeps API keys in the desktop's keyring. Videos play through GStreamer, with its `good`, `bad` and `libav` plugins; without a decoder, a click opens the video in your player. `fonts-noto-cjk` and `fonts-noto-color-emoji` are for Chinese, Japanese, Korean and emoji.

Shortcuts with Cmd are on Ctrl; Ctrl with the arrows or Backspace goes by word, Home and End stay in the message, and Ctrl-Page Up and Ctrl-Page Down go through the chats.

Still missing: input methods, so Japanese, for example, can be pasted but not typed, and scripts that DejaVu lacks, such as Thai and Hindi. Under Wayland, files can't be dropped on the window and pictures can't be copied or pasted. Menus, the folder chooser and the save dialog come from GTK 3; without it, or under Wayland, a right-click shows a list in the window instead.

The sandbox is [bubblewrap](https://github.com/containers/bubblewrap) at `/usr/bin/bwrap`; without it, sandboxed commands don't run. The rules are the same, except that commands see only their own processes and no graphics card, and `/run/user` is hidden, which keeps them from the desktop session, systemd and the keyring. The X11 display is out of reach too, because any program on it can type into other windows: a sandboxed command can't open windows or use the clipboard. That takes Linux 6.12 and Perl.
