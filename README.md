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

There are two skills, one for each side:

| Folder | Runs in | What it does |
|---|---|---|
| `skills/cc-inbox/` | Claude Code | Sets up `inbox/`, locks the folder to one CC session, runs the background waiter, does rounds, writes reports |
| `reviewer/cc-inbox-reviewer/` | the Claude chat | Writes rounds, checks reports on a schedule, answers CC's routine questions, brings you the real decisions |

---

## 1. Install

### Requirements
- Claude Code, and a Claude chat that can read and write files in your project folder (for example the Claude
  desktop app with access to that folder).
- Python 3.9 or newer on the computer running Claude Code. Standard library only; the waiter makes no network calls.
- Windows, macOS or Linux.

### Claude Code skill
Copy the `skills/cc-inbox/` folder to one of:
- `~/.claude/skills/cc-inbox/` to use it in every project, or
- `<your project>/.claude/skills/cc-inbox/` to use it in one project.

```bash
git clone https://github.com/linglingdoghead/ClaudeCode_inbox_skill.git
mkdir -p ~/.claude/skills
cp -r ClaudeCode_inbox_skill/skills/cc-inbox ~/.claude/skills/
```

On Windows (PowerShell):

```powershell
git clone https://github.com/linglingdoghead/ClaudeCode_inbox_skill.git
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
Copy-Item -Recurse ClaudeCode_inbox_skill\skills\cc-inbox "$HOME\.claude\skills\"
```

### Chat skill
Zip the `reviewer/cc-inbox-reviewer/` folder (the zip should contain the `cc-inbox-reviewer` folder with its
`SKILL.md`), then upload it in Claude under **Settings > Capabilities > Skills**. If your chat app doesn't support
skills, paste the contents of `reviewer/cc-inbox-reviewer/SKILL.md` into the chat or the project instructions instead.

---

## 2. Use it

### Step 1: start Claude Code in your project
Open a Claude Code session **in the project folder** and type:

```
/cc-inbox
```

or give it a name: `/cc-inbox my-project` (the name defaults to the folder name).

CC will:
1. create `inbox/` with its files,
2. take the lock so no second CC session can run rounds in this folder,
3. write `inbox/PROFILE.md` with the default settings (it asks you nothing),
4. start the background waiter,
5. tell you the next Round number the chat must use (normally `1`).

Leave this session open. CC sits idle until a round arrives.

### Step 2: point the chat at the inbox
In a Claude chat with the `cc-inbox-reviewer` skill and access to your project folder, say something like:

> Use the CC inbox in `<path to your project>`. I want to add a dark mode toggle to the settings page.

The chat reads `PROFILE.md` and `cc_report.md`, then writes the first round to `inbox/to_cc.md`.

### Step 3: let them work
- Within about 30 seconds the waiter wakes CC, which does the round and writes `inbox/cc_report.md`.
- The chat checks the report at the time it estimated the round would take, reads it, and writes the next round.
- Long jobs: CC reports `Status: running` with an expected finish time, and the chat checks back then.
- If your chat can't schedule its own checks, just tell it "check the report" when you come back.

You only need to step in when the chat brings you a decision, or when something needs your approval (next section).

### Step 4: approve risky actions in CC itself
Anything in `PROFILE.md` item 4 (deploys, deleting things, sending messages, server changes, spending money,
secrets) is **never** done on a round's say-so. CC prepares it, lists it under `## Decisions` in its report with the
exact line to type, and waits. Approve by typing that line **in the Claude Code session**. The chat cannot approve on
your behalf.

### Step 5: talking to CC directly
You can still type to CC as normal. CC answers you and also records it in `cc_report.md`, so the chat sees what
happened. The waiter keeps running.

### Step 6: ending or restarting
Before you close the CC session, tell it:

> Write the handoff and release the inbox.

CC writes `inbox/HANDOFF.md` (what's running, what's pending, the last rounds) and releases the lock. To pick up
later, start a new CC session in the same folder and type `/cc-inbox` (or the start line in `HANDOFF.md`). It reads
the handoff and carries on.

---

## 3. Example round and report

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

## 4. Settings (`inbox/PROFILE.md`)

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

## 5. The inbox files

| File | Written by | What it holds |
|---|---|---|
| `PROFILE.md` | CC | The settings above |
| `to_cc.md` | the chat | One round: line 1 `Round: N`, then the task |
| `cc_report.md` | CC | Line 1 `Round: N`, line 2 status + time, line 3 owner, then results, files changed, errors, Decisions |
| `waiter.log` | the waiter | One line per wake-up, warning and lock event |
| `owner.lock` | CC | Which session owns this folder |
| `HANDOFF.md` | CC | State for a fresh session to pick up from |
| `queued-round-N.md`, `review_log.md` | the chat | Rounds written ahead, and the chat's own log |
| `README.md`, `wait_for_round.py` | setup | The protocol for the chat, and the project's copy of the waiter |

Each file has one writer and is replaced whole. Add `inbox/` to your project's `.gitignore` if you don't want rounds
and reports in your git history.

---

## 6. Commands

Run from the project folder. CC runs these itself; you rarely need them.

| Command | What it does |
|---|---|
| `python -I inbox/wait_for_round.py status` | Shows the lock, the rounds and PROFILE.md |
| `python -I inbox/wait_for_round.py now` | Prints the current time in PROFILE.md's time zone |
| `python -I inbox/wait_for_round.py tz` | Prints this computer's time zone |
| `python -I inbox/wait_for_round.py claim [--owner NAME] [--force]` | Takes the lock (`--force` takes it from a live session) |
| `python -I inbox/wait_for_round.py wait [--owner NAME] [--poll 30]` | The waiter; exits with `NEW ROUND: N` |
| `python -I inbox/wait_for_round.py release [--owner NAME] [--force]` | Releases the lock |

Waiter exit codes: `0` new round | `2` a waiter is already running | `3` another session owns the inbox |
`4` this session lost the lock | `5` this session's CC process is gone.

---

## 7. Troubleshooting

| Problem | Check |
|---|---|
| The chat wrote a round but CC didn't start | `inbox/waiter.log`: a `WARNING ignored Round N` line means the Round wasn't higher than the report's. No new lines at all means the waiter isn't running: tell CC "start the waiter". |
| CC says `REFUSED` | Another CC session owns the folder. Close it, or tell this one "take over". |
| The report's Owner line is unexpected | Two CC sessions may be open in this folder. Close the extra one. |
| Times show as "unavailable" | Python has no time-zone data on this computer. Set the time zone back to `local`. |
| You asked CC something directly and the chat doesn't know | It's in `cc_report.md` under "Direct request from the user"; ask the chat to reread the report. |

---

## 8. Safety

- Approvals for risky actions come only from you, in the CC session. A round can't approve them.
- Your project's own `CLAUDE.md` and `PROFILE.md` always win over a round's text.
- Only one CC session can own an inbox at a time.
- Anything that can write to `inbox/to_cc.md` can give CC instructions within the limits above. Keep the inbox on
  your own machine, and don't sync it to shared folders other people can write to.

## License

MIT, see [LICENSE](LICENSE).

This is a community project and is not affiliated with or endorsed by Anthropic.
