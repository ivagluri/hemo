# Hemo

A native chat and coding agent written in Blood. [PLAN.md](PLAN.md) has the decisions and stages.

| Folder | What it is |
|---|---|
| `engine/` | The agent: chat log, model requests, sandboxed tools and the loop. No interface. |
| `console/` | `hemo`, the engine on the command line. |
| `spike/` | The stage 0 test window. Throwaway. |

```sh
blood build console.main -o build/hemo
./build/hemo --help
```

Settings and chats are in `~/Library/Application Support/Hemo` (`$HEMO_HOME` overrides it). The first run writes a starter `settings.toml` there, which reads the oMLX key from the Keychain. To store the key:

```sh
security add-generic-password -a "$USER" -s omlx-api-key -w
```

## Tests

```sh
blood test && blood check && blood lint
python3 console/tests/end_to_end.py build/hemo   # the built program against a fake model server
```

## What the sandbox does and doesn't do

Commands can write only in the working folder and the system's temporary folders. They can't start programs through LaunchServices, Apple events or launchd, or signal processes they didn't start. They **can** read any file you can read, and use the network. It limits accidents; it is not a wall against a determined attacker.
