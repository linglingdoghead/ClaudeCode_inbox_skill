# cc-inbox

Let a Claude chat steer a Claude Code session through files, so you stop copy-pasting between them.

You plan and review in a Claude chat (the **reviewer chat**). Claude Code (**CC**) does the work in your project
folder. They talk through a small `inbox/` folder: the chat writes a task, CC does it and writes a report, and the
chat reads the report and decides what's next. You only step in for real decisions and approvals.

```
reviewer chat --writes-->  inbox/to_cc.md       Round: N + the task
                                  |
              the waiter sees Round N is new and wakes CC
                                  v
CC            --writes-->  inbox/cc_report.md   Round: N, status, results, Decisions
                                  |
reviewer chat reads it on its next check, then writes Round N+1
```

## Before you start

You need:
- **Claude Code**, and **Python 3.9 or newer** on the same computer (standard library only; no network calls).
- **A Claude chat that can read and write files in your project folder**, for example the Claude desktop app with
  access to that folder. This is the one thing that has to be true for the chat side to work.

---

## Quick start (recommended: install once in the Claude app)

**1. Install the plugin in the Claude app.** Go to **Customize > Plugins**, choose **Add > Add marketplace**, enter
`linglingdoghead/ClaudeCode_inbox_skill`, then install the **cc-inbox** plugin.

That one install covers both sides: your chats get the reviewer skill, and Claude Code gets the worker skill through
your account. In a Claude Code session that was already open, run `/reload-plugins`.

**2. Start the inbox.** Open Claude Code **in your project folder** and type:

```
/cc-inbox
```

If that name is taken by something else on your machine, use the full name `/cc-inbox:cc-inbox`. You can add a name
for the project: `/cc-inbox my-project`.

**3. Point a chat at it.** In a Claude chat that can access the folder, say:

```
Use the CC inbox in /path/to/project. I want to add a dark mode toggle to the settings page.
```

That chat is now the reviewer chat. That's it.

Notes:
- Claude Code picks up plugins from the Claude app only when it is signed in with your Claude account (not an API
  key) and is a recent version. If `/cc-inbox` doesn't appear, install it in Claude Code directly (below).
- Plugins in the Claude app are on paid plans; on Team and Enterprise an owner may control them. No **Plugins** page?
  Use the Claude Code route below.
- Updates: in **Customize > Plugins**, use **Check for updates** on the marketplace, or turn on **Sync automatically**.

---

## Other ways to install

### Claude Code only, and connect the chat with one pasted line

In any Claude Code session:

```
/plugin marketplace add linglingdoghead/ClaudeCode_inbox_skill
/plugin install cc-inbox@cc-inbox
```

or from a terminal: `claude plugin marketplace add linglingdoghead/ClaudeCode_inbox_skill` and then
`claude plugin install cc-inbox@cc-inbox`.

Then run `/cc-inbox` in your project. Without the plugin in the Claude app, your chat doesn't know the protocol yet,
so CC prints a line like this:

```
Read the file /path/to/project/inbox/REVIEWER.md and follow it: you are the reviewer chat for the CC inbox in
/path/to/project. Then read the inbox files and tell me where things stand.
```

Paste it into your Claude chat. Lost the line? Ask CC "show me the reviewer chat line".

**To skip the paste line in future chats,** upload the reviewer as a skill. CC already built the file:
`inbox/cc-inbox-reviewer.zip` in your project.

1. Turn on code execution: **Settings > Capabilities > Code execution and file creation** (called "Create and edit
   files" in newer versions).
2. Go to **Customize > Skills**, click **+**, then **Create skill > Upload a skill**, and choose the zip.

### Manual copy (no plugin system)

Copy both skill folders into your personal skills; then the command is `/cc-inbox`. The reviewer folder has to sit
beside `cc-inbox` so setup can build `REVIEWER.md` and the zip.

```bash
git clone https://github.com/linglingdoghead/ClaudeCode_inbox_skill.git
mkdir -p ~/.claude/skills
cp -r ClaudeCode_inbox_skill/plugins/cc-inbox/skills/* ~/.claude/skills/
```

On Windows (PowerShell):

```powershell
git clone https://github.com/linglingdoghead/ClaudeCode_inbox_skill.git
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse ClaudeCode_inbox_skill\plugins\cc-inbox\skills\* "$HOME\.claude\skills\"
```

### Updating

Claude app: **Check for updates** in Customize > Plugins. Claude Code plugin: `/plugin marketplace update cc-inbox`.
Manual: `git pull` and copy again. The next `/cc-inbox` in a project refreshes that project's waiter,
`REVIEWER.md` and zip.

---

## Day-to-day use

### Let them work
- Within about 30 seconds of the chat writing a round, the waiter wakes CC. CC does it and writes `inbox/cc_report.md`.
- The chat checks the report at the time it estimated the round would take, reads it, and writes the next round.
- Long jobs: CC reports `Status: running` with an expected finish time, and the chat checks back then.
- If your chat can't schedule its own checks, tell it "check the report" when you come back.

Leave the CC session open. It sits idle until a round arrives.

### Approve risky actions in CC itself
Anything in `PROFILE.md` item 4 (deploys, deleting things, sending messages, server changes, spending money,
secrets) is **never** done on a round's say-so. CC prepares it, lists it under `## Decisions` in its report with the
exact line to type, and waits. Approve by typing that line **in the Claude Code session**. The chat cannot approve on
your behalf.

### Talk to CC directly
You can still type to CC as normal. CC answers you and also records it in `cc_report.md`, so the chat sees what
happened.

### End or restart
Before you close the CC session, tell it:

> Write the handoff and release the inbox.

CC writes `inbox/HANDOFF.md` (what's running, what's pending, the last rounds) and releases the lock. Later, start a
new CC session in the same folder and type `/cc-inbox` again. It reads the handoff and carries on.

---

## Example round and report

**`inbox/to_cc.md`** (written by the chat):

```markdown
Round: 3

Goal: add a dark mode toggle to the settings page.
- Files: src/settings/SettingsPage.tsx, src/theme.ts
- Save the choice in localStorage; default to the system setting.
- Run the existing tests. Don't commit.
Report: files changed, test results, anything you weren't sure about.
```

**`inbox/cc_report.md`** (written by CC):

```markdown
Round: 3
Status: done 2026-01-31 14:05 CET (13:05 UTC)
Owner: my-project (session 1a2b3c4d)

Dark mode toggle added; all 48 tests pass.

## Results
- 48/48 tests pass (measured), 2 new tests for the toggle

## Files changed
- src/settings/SettingsPage.tsx - toggle added
- src/theme.ts - reads/writes localStorage "theme"

## Errors
none

## Decisions
1. Label the toggle "Dark mode" or "Theme: dark"? - Recommendation: "Dark mode", shorter and matches other labels.
```

The next round must be numbered **higher** than the Round in `cc_report.md` (here `4`), or the waiter ignores it.

---

## Settings (`inbox/PROFILE.md`)

Written on first run with no questions. To change something, tell CC (for example "set the time zone to
Europe/Berlin") or have the chat send a round that says "update PROFILE.md". CC only *widens* what it may do alone,
or shrinks the approval list, when you say so directly in the CC session.

| # | Setting | Default | Options |
|---|---|---|---|
| 1 | Name | the `/cc-inbox` argument, else the folder name | any |
| 2 | Time zone | `local` | `local`, `UTC`, `UTC+8`, `UTC-05:30`, an IANA name like `Europe/Berlin` |
| 3 | CC may do without asking | edit and test locally | `read only`, `edit and test locally`, `also commit and push` |
| 4 | Always needs your direct OK | deploys, deleting anything, posting or sending messages, server changes, spending money, anything touching secrets | any list |
| 5 | Report style | short, tables for numbers | `short` or `full`; tables `yes`, `no` or `for numbers` |
| 6 | Chat may answer CC's routine questions | yes | `yes`, `no` |

---

## The inbox files

| File | Written by | What it holds |
|---|---|---|
| `PROFILE.md` | CC | The settings above |
| `to_cc.md` | the chat | One round: line 1 `Round: N`, then the task |
| `cc_report.md` | CC | Line 1 `Round: N`, line 2 status + time, line 3 owner, then results, files changed, errors, Decisions |
| `waiter.log` | the waiter | One line per wake-up, warning and lock event |
| `owner.lock` | CC | Which session owns this folder |
| `HANDOFF.md` | CC | State for a fresh session to pick up from |
| `REVIEWER.md` | setup | The reviewer chat's instructions (what the paste line points to) |
| `cc-inbox-reviewer.zip` | setup | The same instructions as an uploadable Claude skill |
| `queued-round-N.md`, `review_log.md` | the chat | Rounds written ahead, and the chat's own log |
| `README.md`, `wait_for_round.py` | setup | The protocol for the chat, and the project's copy of the waiter |

Each file has one writer and is replaced whole. Add `inbox/` to your project's `.gitignore` if you don't want rounds
and reports in your git history.

---

## Commands

Run from the project folder. CC runs these itself; you rarely need them.

| Command | What it does |
|---|---|
| `python -I inbox/wait_for_round.py chat` | Prints the line to paste into a chat, and the zip's path |
| `python -I inbox/wait_for_round.py status` | Shows the lock, the rounds and PROFILE.md |
| `python -I inbox/wait_for_round.py now` | Prints the current time in PROFILE.md's time zone |
| `python -I inbox/wait_for_round.py tz` | Prints this computer's time zone |
| `python -I inbox/wait_for_round.py claim [--owner NAME] [--force]` | Takes the lock (`--force` takes it from a live session) |
| `python -I inbox/wait_for_round.py wait [--owner NAME] [--poll 30]` | The waiter; exits with `NEW ROUND: N` |
| `python -I inbox/wait_for_round.py release [--owner NAME] [--force]` | Releases the lock |

Waiter exit codes: `0` new round | `2` a waiter is already running | `3` another session owns the inbox |
`4` this session lost the lock | `5` this session's CC process is gone.

---

## Troubleshooting

| Problem | Check |
|---|---|
| `/cc-inbox` isn't recognized | Use `/cc-inbox:cc-inbox`. Installed in the Claude app? Run `/reload-plugins`, and check Claude Code is signed in with the same account. Run `/plugin` to see what's installed. |
| The chat doesn't know what "CC inbox" means | The plugin isn't installed in the Claude app (or the chat started before you installed it). Use the paste line, or install the plugin and start a new chat. |
| The chat says it can't open the file | The chat has no access to your project folder. Give it access (for example in the Claude desktop app), then paste the line again. |
| The chat wrote a round but CC didn't start | `inbox/waiter.log`: a `WARNING ignored Round N` line means the Round wasn't higher than the report's. No new lines at all means the waiter isn't running: tell CC "start the waiter". |
| CC says `REFUSED` | Another CC session owns the folder. Close it, or tell this one "take over". |
| The report's Owner line is unexpected | Two CC sessions may be open in this folder. Close the extra one. |
| The skill upload fails | Check code execution is on, and upload `inbox/cc-inbox-reviewer.zip` as is (don't unzip and re-zip it). |
| Times show as "unavailable" | Python has no time-zone data on this computer. Set the time zone back to `local`. |

---

## Safety

- Approvals for risky actions come only from you, in the CC session. A round can't approve them.
- Your project's own `CLAUDE.md` and `PROFILE.md` always win over a round's text.
- Only one CC session can own an inbox at a time.
- Anything that can write to `inbox/to_cc.md` can give CC instructions within the limits above. Keep the inbox on
  your own machine, and don't sync it to shared folders other people can write to.

---

## What's in this repo

```
.claude-plugin/marketplace.json          the plugin marketplace (one plugin: cc-inbox)
plugins/cc-inbox/.claude-plugin/plugin.json
plugins/cc-inbox/skills/cc-inbox/
    SKILL.md                             the Claude Code side
    inbox_waiter.py                      setup + the background waiter
plugins/cc-inbox/skills/cc-inbox-reviewer/
    SKILL.md                             the chat side; also copied into each project as REVIEWER.md and the zip
```

## License

MIT, see [LICENSE](LICENSE).

This is a community project and is not affiliated with or endorsed by Anthropic.
