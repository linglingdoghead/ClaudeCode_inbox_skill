# cc-inbox

Let a Claude chat steer a Claude Code session through files, so you stop copy-pasting between them.

- **Claude Code side** (`skills/cc-inbox`): run `/cc-inbox` in a project folder. Claude Code sets up an `inbox/`
  folder, takes a one-session-per-folder lock, and keeps a small background waiter running. When the chat writes a
  new round, the waiter wakes Claude Code, which does the work and writes a report.
- **Chat side** (`reviewer/cc-inbox-reviewer`): a skill for the Claude chat (claude.ai or the desktop app) that plans
  rounds, writes them to `inbox/to_cc.md`, checks `inbox/cc_report.md` on a schedule, and brings you only the real
  decisions.

```
chat  --writes-->  inbox/to_cc.md      (Round: N + the task)
                         |
                  waiter sees Round N > last report, wakes Claude Code
                         v
Claude Code --writes-->  inbox/cc_report.md  (Round: N, Status, results, Decisions)
                         |
chat reads it on its next scheduled check, writes Round N+1
```

## Install

**Claude Code skill.** Copy `skills/cc-inbox/` to `~/.claude/skills/cc-inbox/` (or to `.claude/skills/cc-inbox/`
inside one project). Then, in a Claude Code session started in your project folder:

```
/cc-inbox
```

Optionally give a name: `/cc-inbox my-project`. It defaults to the folder name.

**Chat skill.** Zip the `reviewer/cc-inbox-reviewer/` folder and upload it under Settings > Capabilities > Skills in
Claude. The chat needs access to the project folder on your computer (for example the Claude desktop app with file
access to that folder).

## Requirements

- Python 3.9+ (standard library only; the waiter makes no network calls).
- Windows, macOS or Linux. The "is this Claude Code session still alive" check is most complete on Windows and Linux.

## What's in `inbox/`

| File | Written by | What it holds |
|---|---|---|
| `PROFILE.md` | Claude Code | Name, time zone, what Claude Code may do alone, what always needs your OK, report style |
| `to_cc.md` | the chat | One round: line 1 `Round: N`, then the task |
| `cc_report.md` | Claude Code | Line 1 `Round: N`, line 2 status + time, line 3 owner, then results, files changed, errors, Decisions |
| `waiter.log` | the waiter | One line per wake-up, warning and lock event |
| `owner.lock` | Claude Code | Which session owns this folder |
| `HANDOFF.md` | Claude Code | State for a fresh session to pick up from |
| `README.md`, `wait_for_round.py` | setup | The protocol for the chat, and the project's copy of the waiter |

Add `inbox/` to your project's `.gitignore` if you don't want rounds and reports in your history.

## Default settings

Written to `PROFILE.md` on first run, with no setup questions. Change any of them by telling Claude Code.

1. Name: the `/cc-inbox` argument, else the folder name
2. Time zone: `local` (or `UTC`, `UTC+8`, `Europe/Berlin`, ...)
3. Claude Code may do without asking: edit and test locally (no commits or pushes)
4. Always needs your direct OK: deploys, deleting anything, posting or sending messages, server changes, spending
   money, anything touching secrets
5. Report style: short, tables for numbers
6. The chat may answer Claude Code's routine questions: yes

## Safety model

- Approvals for anything in item 4 must come from you **in the Claude Code session itself**. A round in `to_cc.md`
  cannot approve them; Claude Code prepares the action and tells you the exact line to type.
- Your project's own `CLAUDE.md` and `PROFILE.md` always win over a round's text.
- Only one Claude Code session can own an inbox at a time; a second one refuses to run rounds.
- Treat anything that can write to `inbox/to_cc.md` as able to give Claude Code instructions within the limits
  above. Keep the inbox folder on your own machine.

## License

MIT, see [LICENSE](LICENSE).
