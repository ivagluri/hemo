# What Hemo tells the model

Everything built into Hemo that a model gets and you did not write, word for word. `<…>` stands for what differs. None of it can be changed in the app; the system prompt can, with `/prompt`. The suites `compact.py`, `servers.py`, `recipes.py` and `window.py` in `app/tests` check this file against what is really sent, so change both together.

## With every message

After your system prompt, and after any `AGENTS.md` or `CLAUDE.md`:

```text
Working folder: <folder>
Commands already run in the working folder, so use relative paths there.
In it, chat.jsonl, card.json, images and command-output are Hemo's record of this chat, not the user's files.
To give the user a file you made, link it on a line of its own, by its full path: [what it is](</absolute/path>). They can open it from there.
Date: <date>
```

The third line is only there when the chat works in its own folder. The Context line in the chat opens to all of this as it was sent.

Before the text of `AGENTS.md` and `CLAUDE.md` files:

```text
The project's instructions for agents follow. Where they disagree, the last one wins, and what the user says wins over all of them. A folder deeper in the project may have an AGENTS.md or CLAUDE.md of its own: read it before you change files there.
```

Before the list of skills, each with its file and its own description:

```text
Skills are files with instructions for particular kinds of work. When a task fits one of these, read its file first, then follow it. Paths in a skill start from the folder it is in.
```

If you have not written a system prompt, the one that `/prompt` shows is used.

## The tools

Their descriptions go along with every request. Their arguments have short ones too, in `tool_list` in `engine/tools.blood`, and the Context line shows it all.

- **`bash`**: Run a bash command in the working folder and return its output and exit status. Commands can read anything but write only in the working folder and temporary folders. Each call starts a new shell, and anything left running is stopped when the command ends.
- **`read`**: Read a UTF-8 text file. Lines come back numbered.
- **`read_image`**: Look at a PNG, JPEG, GIF or WebP picture.
- **`edit`**: Replace exact text in a file. Leave out the line numbers that read adds.
- **`write`**: Create a file, or replace all of its content. Missing folders are created.

`read_image` is only for models that see pictures. With a tool server on, there is one more:

- **`load_tools`**: Adds tools from the user's tool servers to this chat. A tool listed here can be called only after it is loaded. Load every tool the task needs in one call, then call the tools themselves. `<then a line for each tool, from its server, and what the servers of loaded tools say about them>`

## Requests of their own

These do not appear in the chat.

For the title of a new chat, after the first answer:

```text
Write a title of 2 to 6 words for this chat, in the language of the message. Answer with the title only.

Message:
<the start of your message>

Reply:
<the start of the answer>
```

To compact a chat, at the end of it:

```text
This message comes from Hemo, the app you run in, not from the user, so leave it out of what you write. This chat is about to be shortened: what you write now replaces the older messages, and only the latest ones are kept as they are. Write a summary to go on from. Do not call any tools.

Cover what the user wants, in their own words where it matters, and any rules they gave. What has been done and decided, with exact paths, commands, names and values. What was found out, including what failed and why. What is unfinished, and the next step. Leave out what no longer matters. Write only the summary.
```

If that fails, the same is asked once more with the chat as plain text below it, after `The chat:`.

## When you start a command or a skill

A message such as `/review the parser` reaches the model as the text of that file, with your words where it asks for them, or else at its end. Around a skill's text:

```text
The user wants you to use the skill <name>. Paths in it start from <folder>.

<skill>
<its text>
</skill>
```

The Context line above your message opens to the whole of it.

## What Hemo leaves out

With each new message from you, the model no longer gets its own thinking from before it. That is what models are trained for, and it can be most of a long chat. From about 10,000 tokens a line across the chat says so.

## Small notes

In place of the older messages after compacting, which the line across the chat opens to:

```text
This chat was shortened. This is your summary of the earlier part:

<summary>
<the summary>
</summary>

All of it is still in <chat>/chat.jsonl, one JSON object to a line, if you need a detail.
```

If your last message is in the summarized part, it follows, after `The user's last message, word for word:`. Otherwise your next message comes after `The chat goes on:`.

- Before pictures that tools returned: `Pictures from the tool results above:`
- In place of a picture: `[A picture, which this model can't see.]` or `[A saved picture is missing.]`

What Hemo itself says in a tool's result, such as why a command was stopped or that a call keeps repeating, shows in the chat as part of that result.
