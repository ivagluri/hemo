# Writing a plugin

A plugin adds something to Hemo's window. What the *model* can do is extended with tool servers, commands and skills instead.

`hook/hook.blood` is the whole interface, in one short file. Read it first. `examples/square` is a small plugin that uses every part.

## Steps

1. Copy `examples/square` to `plugins/NAME`. `NAME` has only small letters, digits and `_`.
2. In `package.blood` set `name` to `NAME`. In the `.blood` file, start with `namespace NAME`. Keep a `pub struct Plugin`, a `pub fn start() -> Plugin`, and `impl hook.Plugin for Plugin`.
3. `blood test` while you work, then `blood check && blood lint` once. `blood guide` explains the language.
4. `./make-app.sh`. It finds the plugins in `plugins/`, and says which it builds in. A package there without a `Plugin`, such as one that several plugins share, is left out.
5. Quit Hemo and start the new one. The plugin is on, and `/NAME` switches it off and on.

A mistake shows up in step 3 or 4, and the Hemo that is running is not touched. `./make-app.sh Test plugins/NAME` builds `build/Test.app` with only that plugin, and leaves `build/Hemo.app` alone.

## How it works

Hemo calls `hear` with each thing that happens, and then `look` for what to show.

- **State** is in the fields of `Plugin`. They last until Hemo quits. To keep something longer, answer `.Keep(text)`; the text comes back in `.Start`.
- **Time:** to move or count, set `Look.wake` to the milliseconds until the next `.Tick`. Set it to 0 when nothing moves, or Hemo uses power for nothing. Ticks wait while the window can't be seen, so take the time from `Now.ns`, not from the number of ticks.
- **Panes** lie over the chat. Hemo handles the shadow, the border and which one a click is on. The plugin places them, so it moves them when `.Size` says that the chat has another size.
- **`.Active`** comes with each key and click, but not what was typed.
- Be quick. Hemo draws nothing while a plugin works.

## What it can't do

- Open files, use the network or run programs. The interface has no way to, and Blood refuses the build, whatever `caps` says. Leave it `[]`.
- Read the chat's text, or change what the model gets.
- Send a message. `.Type` puts text in the message box, and the person sends it.
- Survive its own crash: a plugin is part of the app, so one that fails, such as with an index out of range, takes Hemo down. If that happens at the start, move its folder out of `plugins/` and build again.
