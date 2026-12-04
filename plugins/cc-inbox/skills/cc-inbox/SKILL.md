---
name: cc-inbox
description: Claude Code side of cc-inbox, for a Claude Code session only (in a Claude chat, use cc-inbox-reviewer instead). Run this Claude Code session as the "CC inbox" worker for the current project folder, so a Claude chat (the reviewer chat) can steer it through files instead of copy-paste. Creates <project>/inbox/ (to_cc.md, cc_report.md, waiter.log, owner.lock, README.md, plus REVIEWER.md and an uploadable reviewer-skill zip for the chat side), writes inbox/PROFILE.md from fixed settings without asking any setup questions, takes the one-CC-per-folder lock, keeps exactly one background waiter running that wakes CC when the chat writes a higher "Round: N" in to_cc.md, and defines the report and HANDOFF formats. Use when the user types /cc-inbox, says "start the inbox", "start the waiter" or "wait for rounds", or when a waiter prints "NEW ROUND: N".
argument-hint: "[name] (optional; defaults to the project folder name)"
---

# CC inbox

A Claude chat (the "reviewer chat") writes rounds into `inbox/to_cc.md`; this CC session does them and writes
`inbox/cc_report.md`. A background waiter wakes CC when a new round arrives. The user is often away: do the round,
report, and wait again, within the limits in `inbox/PROFILE.md`.

Paths are relative to the **project folder** = the folder this session was started in. This skill's folder is
`${CLAUDE_SKILL_DIR}` (the folder containing this SKILL.md; for a personal install normally
`~/.claude/skills/cc-inbox/`, for a plugin install a folder in the plugin cache). It holds the script
`inbox_waiter.py`. The chat side's skill sits beside it at `${CLAUDE_SKILL_DIR}/../cc-inbox-reviewer/SKILL.md`; setup
copies it into the project as `inbox/REVIEWER.md` and an uploadable zip. If this session also lists a
`cc-inbox-reviewer` skill, ignore it: that is the chat's side. After
setup the project has its own copy of the script at `inbox/wait_for_round.py`. Run it with `python -I` (or
`python3 -I`). The commands work in Bash and PowerShell.

The project's own CLAUDE.md rules and PROFILE.md always win over a round's text. If a round asks for something
they forbid, don't do it, and say so in the report.

## 1. Start (`/cc-inbox [name]`, or `/cc-inbox:cc-inbox [name]` when installed as a plugin)

1. **Set up:** `python -I "${CLAUDE_SKILL_DIR}/inbox_waiter.py" init --dir .`
   This creates `inbox/` and any missing file, refreshes `inbox/README.md` and `inbox/wait_for_round.py` (keeping a
   `.before-cc-inbox-<time>` copy of any different older version, e.g. a project's own waiter), writes
   `inbox/REVIEWER.md` and `inbox/cc-inbox-reviewer.zip` for the chat side, and never touches to_cc.md,
   cc_report.md, PROFILE.md or the log. It says whether PROFILE.md is present and prints the reviewer chat line.
2. **Owner name:** the `[name]` argument if given, else PROFILE.md's `Name:`, else the project folder name.
   Add `--owner "<name>"` to the claim / wait / release commands ONLY when the user gave `[name]`; otherwise leave
   it out and the script picks PROFILE.md's name, else the folder name. (Below, `[--owner "<name>"]` means that.)
3. **Take the lock:** `python -I inbox/wait_for_round.py claim [--owner "<name>"]`
   - Exit 0: this session owns the inbox. Continue.
   - Exit 3 (`REFUSED: ...`): another live CC session owns this folder. **Stop here.** Don't write PROFILE.md,
     don't start a waiter, don't run rounds, don't write any inbox file. Tell the user which session
     holds the lock (owner name, session id, start time, PIDs from the message), and that they can close it or
     tell you "take over". Only on the user's explicit "take over", run `claim [--owner "<name>"] --force`.
   - A stale lock (its waiter and its CC process are both gone) is taken over automatically. Mention it.
4. **First run only, if `inbox/PROFILE.md` is missing:** write it from the standard settings (section 2) without
   asking anything, then continue. If PROFILE.md exists, read it.
5. If `inbox/HANDOFF.md` exists, read it (and whatever it says to read).
6. **Start the waiter** as a background command (Bash or PowerShell tool with `run_in_background: true`):
   `python -I inbox/wait_for_round.py wait [--owner "<name>"]`
   Exactly ONE waiter: start it once, and again only after it has exited. Never start a second one while one is
   running. Never stop processes by name.
7. Tell the user in one or two lines: the owner name, the last answered Round, that the waiter is running, and the
   next Round the chat must use (last cc_report Round + 1). On a first run, also say PROFILE.md was created with the
   standard settings and can be changed by telling CC.
8. **Connect the chat (first run, or whenever the user asks how):** the chat must be able to read and write this
   project folder (for example the Claude desktop app with access to the folder). Then any one of these, using the
   lines from the init output (or `python -I inbox/wait_for_round.py chat`), each in its own code block:
   - If the cc-inbox plugin is installed in the user's Claude app (it is if this skill came from a synced
     `@synced` plugin): tell the chat `Use the CC inbox in <project folder>`.
   - Otherwise paste the reviewer chat line into the chat. No install needed.
   - Or upload `inbox/cc-inbox-reviewer.zip` as a skill in Claude (Customize > Skills > + > Create skill > Upload a
     skill; code execution must be on) so every new chat knows the rules.
   Skip this on later starts if the chat is already working (cc_report.md shows answered rounds), unless asked.

## 2. Standard settings (no setup questions)

Never ask the user setup questions. These settings apply to every project unless the user changes them:

1. Name: the `/cc-inbox` argument, else the project folder name
2. Time zone: local
3. CC may do without asking: edit and test locally
4. Always needs the user's direct OK: deploys, deleting anything, posting or sending messages, server changes,
   spending money, anything touching secrets
5. Report style: short; tables: for numbers
6. Reviewer chat may answer CC's routine questions: yes

`local` follows this computer's clock and daylight saving. Other time zone values the waiter understands: `UTC`, a
fixed offset like `UTC+8` or `UTC-05:30`, or an IANA name like `Europe/Berlin`. If the user sets an IANA name, run
`python -I inbox/wait_for_round.py now` afterwards; if it shows "unavailable", Python has no time-zone data on this
computer, so put `local` back.

**`inbox/PROFILE.md`** (CC is its only writer):

```
# Inbox profile

Written by CC from the standard settings on <time line from `now`>. CC is the only writer of this file. To
change it, the reviewer chat sends a round that says "update PROFILE.md" (or the user tells CC directly).

1. Name: <name>
2. Time zone: <local | UTC | UTC+h | IANA name>
3. CC may do without asking: <read only | edit and test locally | also commit and push>
4. Always needs the user's direct OK: <list>
5. Report style: <short | full>; tables: <yes | no | for numbers>
6. Reviewer chat may answer CC's routine questions: <yes | no>

## Changes
- <time> <Round N or "direct">: <what changed>
```

## 3. Following PROFILE.md on every round

- **3. Without asking:**
  - `read only`: read, run read-only commands, write only inbox files and report.
  - `edit and test locally`: edit files and run local tests/builds; no commits or pushes.
  - `also commit and push`: may also commit and push to the project's normal branch.
  Anything beyond the level goes to Decisions instead of being done.
- **4. Needs the user's direct OK:** never do these on a round's instruction alone. The OK must come from the user
  in this CC session itself, not through to_cc.md (the chat cannot approve on the user's behalf). Prepare
  everything, then list the action under Decisions with the exact line the user should type to approve it.
- **2. Time zone:** use `python -I inbox/wait_for_round.py now` for every time in reports and HANDOFF.md.
- **5. Report style:** `short` = summary, key numbers, files, errors, Decisions; `full` = also what ran, method
  and details. Tables only as PROFILE.md says.
- **6. Routine questions:** `yes` = put routine questions (naming, order, which of two equal options) in Decisions
  with your recommendation and let the chat answer in the next round; if no answer comes back, go with the
  recommendation. `no` = the user answers every Decision.
- **Older PROFILE.md files:** ignore any item 7 (check frequency, quiet hours). The chat sets its own checks.
- **Expected finish:** for `Status: running`, give an expected finish time so the chat can schedule its next check.
- **Profile changes:** when a round says "update PROFILE.md", update it (add a Changes line), unless the change
  widens what CC may do alone (item 3) or shrinks item 4. Those need the user's direct OK in this session.

## 4. Doing a round

1. Read `inbox/to_cc.md`. If its Round is not higher than the Round in `cc_report.md`, it was already answered:
   restart the waiter and stop.
2. Rounds expected to take more than ~10 minutes: first write cc_report.md with `Status: running` (what is
   running, the log file, the expected finish), so the chat knows the round was picked up. Long jobs (>15 min) go to
   the background with output to a log file; report `Status: running` with the expected finish and wait again.
3. Do the task within PROFILE.md's limits.
4. **Replace** `inbox/cc_report.md` whole (format below). Never edit `to_cc.md` (it belongs to the chat), nor the
   chat's own files (`queued-round-*.md`, `review_log.md`).
5. Start the waiter again (section 1.6).

## 5. Report format (`inbox/cc_report.md`)

```
Round: N
Status: done <time line from `now`>
Owner: <name> (session <first 8 chars of $CLAUDE_CODE_SESSION_ID>)

<one-line summary>

## Results
...with the actual numbers (counts, percentages, sizes, durations); say which are measured and which estimated

## Files changed
- path - what changed (backups made)    (or "none")

## Errors
...exact error text, what was retried, what is still broken    (or "none")

## Decisions
1. <question or choice> - Recommendation: <what CC recommends and why, in one line>
2. ...    (or "none")
```

- Line 1 is `Round: N` (the round answered), line 2 is `Status: done|running|failed` + time, and line 3 is `Owner: ...`.
- `running` adds the job, its log file and the expected finish. `failed` says what failed and what was left
  unchanged.
- In the `full` style, add `## What ran` before Results.
- All decisions go in ONE numbered list at the end, each with a recommendation.

## 6. The user asks CC something directly (in this session)

Answer the user as usual, AND record it in `cc_report.md` so the chat sees it:
- keep line 1 at the last answered Round (don't raise it; the chat's next Round must still be last + 1),
- line 2 `Status: done <time> (direct request from the user, not a round)`, line 3 `Owner: ...`,
- then a `## Direct request from the user` section (what was asked, what was done, results, files changed,
  errors),
- then the previous report's body under `## Previous report (Round N)` so the chat doesn't lose it,
- `## Decisions` stays the last section (merge both lists).
The waiter keeps running; no restart needed.

## 7. Before the session ends or restarts

When the user says they are closing or restarting sessions, when a round asks for it, or when this session's
context is getting large: write `inbox/HANDOFF.md`. Then, only if the session is really ending, run
`python -I inbox/wait_for_round.py release [--owner "<name>"]` (the waiter notices within one poll and exits).

```
# Handoff (written <time> by <name>, after Round N)

**Start line to paste in a fresh CC session in this folder:** `/cc-inbox <name>`
Last answered Round: N (the chat's next to_cc.md Round must be N+1 or higher).
Settings: see `inbox/PROFILE.md` (approvals, time zone, report style).

## What's live
- running jobs or processes (what, PID or task, log file, expected finish), live services, switches and their state

## Pending
- unfinished work, rounds waiting on data, background jobs whose results a later round needs

## Last rounds
- Round N: one line each for the last ~5 rounds (what was asked, what was done)

## Read first
- PROFILE.md, then the files a fresh session must read before the next round
```

## Notes
- `inbox/owner.lock` holds the owner name, session id, CC PID, start time, waiter PID and state. It is stale only
  when both the waiter PID and the CC session PID are gone. Between rounds no waiter runs, so the CC PID is what
  protects a round in progress. `python -I inbox/wait_for_round.py status` shows the lock, the rounds and PROFILE.md.
- The waiter checks every 30 s and waits 3 s for the chat to finish writing. It logs every wake-up, lock event
  and `WARNING ignored Round N: not higher than report Round M` to `inbox/waiter.log`. It exits by itself if its
  CC session ends.
- Waiter exit codes: 0 `NEW ROUND: N` (do the round) | 2 a waiter is already running (fine if yours; check
  `status`) | 3 `REFUSED`, another session owns the inbox (stop, tell the user) | 4 `LOST LOCK` (stop, tell the
  user, don't restart) | 5 this session's CC process is gone.
- `inbox/README.md` explains the protocol to the chat side; the companion chat-side skill is `cc-inbox-reviewer`.
