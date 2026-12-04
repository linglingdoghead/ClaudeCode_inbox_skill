"""CC inbox waiter (cc-inbox skill). Standard library only; no network.

A Claude chat writes <project>/inbox/to_cc.md (first "Round: N" line). Claude Code (CC) runs this waiter as a
background command; it exits with "NEW ROUND: N" when to_cc.md's Round is higher than cc_report.md's, which
re-invokes CC. CC does the round, replaces cc_report.md, and starts the waiter again.

Subcommands (run from the project folder):
  python -I <skill folder>/inbox_waiter.py init [--dir PROJECT]   create PROJECT/inbox/ + files, copy this script in
  python -I inbox/wait_for_round.py claim   [--owner NAME] [--force]
  python -I inbox/wait_for_round.py wait    [--owner NAME] [--poll 30]   (the waiter)
  python -I inbox/wait_for_round.py status
  python -I inbox/wait_for_round.py release [--owner NAME] [--force]
  python -I inbox/wait_for_round.py now     time line for reports, in PROFILE.md's time zone (+ UTC)
  python -I inbox/wait_for_round.py tz      this computer's time zone
  python -I inbox/wait_for_round.py chat    the line to paste into a Claude chat to make it the reviewer chat
--owner defaults to PROFILE.md's "Name:", else the project folder name.

owner.lock: one CC session per inbox. It records the owner name, the CC session id and PID, start time and the
waiter PID. A lock is stale only when BOTH its waiter PID and its CC session PID are gone (between rounds the
waiter is not running, so the session PID is what keeps a mid-round lock alive). A stale lock can be claimed.
waiter.lock: OS-level lock so exactly one waiter runs per inbox.

Exit codes: 0 new round | 2 another waiter already running | 3 inbox owned by another live session |
            4 this session lost owner.lock while waiting | 5 this session's CC process is gone | 1 usage/other.
"""
import argparse
import datetime
import os
import re
import shutil
import sys
import time
import zipfile

VERSION = "1.4"
HERE = os.path.dirname(os.path.abspath(__file__))
SETTLE_S = 3  # after spotting a new round, wait so the chat finishes writing the file
LOCK_OFFSET = 1 << 30  # lock a byte far past the PID text so any tool can still read waiter.lock
ROUND_RE = re.compile(r"^\s*round:\s*(\d+)", re.IGNORECASE)
UTC = datetime.timezone.utc


def paths(inbox):
    return {k: os.path.join(inbox, f) for k, f in (
        ("to_cc", "to_cc.md"), ("report", "cc_report.md"), ("log", "waiter.log"),
        ("owner", "owner.lock"), ("wlock", "waiter.lock"), ("handoff", "HANDOFF.md"),
        ("readme", "README.md"), ("profile", "PROFILE.md"), ("script", "wait_for_round.py"),
        ("reviewer", "REVIEWER.md"), ("zip", "cc-inbox-reviewer.zip"))}


REVIEWER_SKILL_NAME = "cc-inbox-reviewer"


def reviewer_source(skill_dir):
    """The chat-side skill's SKILL.md: the sibling skill folder skills/cc-inbox-reviewer/ in the same plugin (or
    personal skills folder); else a REVIEWER_SKILL.md next to this script. None if neither exists."""
    for cand in (os.path.join(os.path.dirname(skill_dir), REVIEWER_SKILL_NAME, "SKILL.md"),
                 os.path.join(skill_dir, "REVIEWER_SKILL.md")):
        if os.path.isfile(cand):
            return cand
    return None


def chat_line(p):
    """The one line the user pastes into a Claude chat so it acts as the reviewer chat for this inbox."""
    inbox = os.path.dirname(p["to_cc"])
    return ("Read the file %s and follow it: you are the reviewer chat for the CC inbox in %s. "
            "Then read the inbox files and tell me where things stand."
            % (p["reviewer"], os.path.dirname(inbox)))


# ---------- PROFILE.md ----------
def profile_value(p, key):
    """Value of a 'Key: value' line in PROFILE.md (list markers and ** allowed), or None."""
    rx = re.compile(r"^\s*(?:[-*]|\d+\.)?\s*\**\s*%s\s*\**\s*:\s*\**\s*(.+?)\s*$" % re.escape(key), re.IGNORECASE)
    try:
        with open(p["profile"], "r", encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                m = rx.match(line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return None


def default_owner(p):
    name = profile_value(p, "Name")
    if name:
        return name.split(" (")[0].strip()
    return os.path.basename(os.path.dirname(os.path.dirname(p["script"]))) or "cc"


# ---------- time ----------
def _fmt_offset(td):
    mins = int(td.total_seconds() // 60)
    sign = "+" if mins >= 0 else "-"
    h, m = divmod(abs(mins), 60)
    return "UTC%s%02d:%02d" % (sign, h, m)


def resolve_tz(value):
    """(tzinfo or None for local, note). Accepts 'local', 'UTC', 'UTC+8', 'UTC-05:30', or an IANA name."""
    v = (value or "local").split(" (")[0].strip()
    if not v or v.lower().startswith("local"):
        return None, ""
    m = re.match(r"^(?:UTC|GMT)\s*(?:([+-])\s*(\d{1,2})(?::?(\d{2}))?)?$", v, re.IGNORECASE)
    if m:
        if not m.group(1):
            return UTC, ""
        off = datetime.timedelta(hours=int(m.group(2)), minutes=int(m.group(3) or 0))
        return datetime.timezone(off if m.group(1) == "+" else -off), ""
    try:
        import zoneinfo
        return zoneinfo.ZoneInfo(v), ""
    except Exception:
        return None, " [zone '%s' unavailable here; computer's local time shown]" % v


def stamp(tz_value=None, utc=None):
    """'2026-01-31 09:05 CET (08:05 UTC)', or '... UTC+05:30 (03:35 UTC)' when no short zone name exists."""
    utc = utc or datetime.datetime.now(UTC)
    tz, note = resolve_tz(tz_value)
    lt = utc.astimezone(tz) if tz is not None else utc.astimezone()
    name = lt.tzname() or ""
    if tz is UTC or lt.utcoffset() == datetime.timedelta(0) and name.upper() in ("UTC", "GMT", ""):
        return utc.strftime("%Y-%m-%d %H:%M UTC") + note
    label = name if (name and " " not in name and len(name) <= 5 and not name[0] in "+-") else _fmt_offset(lt.utcoffset())
    return "%s %s (%s UTC)%s" % (lt.strftime("%Y-%m-%d %H:%M"), label, utc.strftime("%H:%M"), note)


def computer_tz():
    lt = datetime.datetime.now().astimezone()
    names = [n for n in time.tzname if n]
    dst = " (observes daylight saving)" if time.daylight else ""
    return "%s, %s now%s" % (lt.tzname() or "local", _fmt_offset(lt.utcoffset()), dst if len(set(names)) > 1 else "")


def utc_iso():
    return datetime.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- processes ----------
def process_table():
    """{pid: (ppid, exe_name_lower)} on Windows via Toolhelp; None elsewhere."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_char * 260)]
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    table = {}
    if not snap or snap == wintypes.HANDLE(-1).value:
        return table
    try:
        e = PE()
        e.dwSize = ctypes.sizeof(PE)
        ok = k32.Process32First(snap, ctypes.byref(e))
        while ok:
            table[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile.decode("mbcs", "replace").lower())
            ok = k32.Process32Next(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return table


def proc_name(pid, table=None):
    """Lower-case exe name of a live PID, '' if alive but unknown, None if gone."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if os.name == "nt":
        table = table if table is not None else process_table()
        return table[pid][1] if pid in table else None
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        pass
    try:
        with open("/proc/%d/comm" % pid) as f:
            return f.read().strip().lower()
    except OSError:
        return ""


def alive(pid, name, table=None):
    """True if PID is running and (when a name was recorded) still has that exe name (guards PID reuse)."""
    got = proc_name(pid, table)
    if got is None:
        return False
    return not name or not got or got == name.lower()


def _is_python(pid, table):
    name = proc_name(pid, table)
    return name is not None and (name == "" or "python" in name or name.startswith("py"))


def session_identity():
    """(session_id, session_pid, session_exe) of the Claude Code process running us."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    table = process_table()
    pid = os.environ.get("CLAUDE_PID", "")
    if pid.isdigit() and proc_name(pid, table) is not None:
        return sid, int(pid), proc_name(pid, table) or ""
    if table:  # fallback: nearest ancestor that looks like Claude Code
        p, seen = os.getpid(), set()
        while p in table and p not in seen:
            seen.add(p)
            p = table[p][0]
            if p in table and table[p][1].startswith("claude"):
                return sid, p, table[p][1]
    return sid, 0, ""


# ---------- files ----------
def round_of(path):
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                m = ROUND_RE.match(line)
                if m:
                    return int(m.group(1))
    except OSError:
        pass
    return None


def mtime(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return None


def log(p, text):
    with open(p["log"], "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (utc_iso(), text))


def read_lock(p):
    try:
        with open(p["owner"], "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    d = {}
    for line in lines:
        if ":" in line and not line.startswith("#"):
            k, v = line.split(":", 1)
            d[k.strip()] = v.strip()
    return d


def write_lock(p, d):
    order = ["owner", "session_id", "session_pid", "session_exe", "started", "waiter_pid", "state", "updated"]
    tmp = p["owner"] + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("# cc-inbox owner lock: one Claude Code session per inbox. Do not edit by hand.\n")
        for k in order:
            f.write("%s: %s\n" % (k, d.get(k, "")))
    os.replace(tmp, p["owner"])


def describe(d):
    return "'%s' (session %s, CC PID %s, started %s, waiter PID %s, state: %s)" % (
        d.get("owner", "?"), (d.get("session_id") or "?")[:8], d.get("session_pid") or "?",
        d.get("started", "?"), d.get("waiter_pid") or "none", d.get("state", "?"))


def is_mine(d, sid, spid, owner):
    if sid and d.get("session_id"):
        return d.get("session_id") == sid
    return d.get("owner") == owner and str(d.get("session_pid")) == str(spid)


def holder_alive(d, table=None):
    """A lock holder is live while its waiter (a python process) OR its CC session process still runs."""
    table = table if table is not None else process_table()
    return _is_python(d.get("waiter_pid"), table) or alive(d.get("session_pid"), d.get("session_exe"), table)


# ---------- commands ----------
README = """# Inbox (cc-inbox skill)

How a Claude chat (the reviewer chat) steers the Claude Code (CC) session working in this project folder.
**Read `PROFILE.md` first**: it holds this project's name, time zone, what CC may do without asking, what always
needs the user's direct OK, and report style. Both sides follow it.

| File | Writer | Content |
|---|---|---|
| `PROFILE.md` | CC only (from the standard settings) | How this user and project want things run. To change it, send a round that says "update PROFILE.md". |
| `to_cc.md` | the chat only | One round. Line 1 `Round: N`, then the task. N must be HIGHER than the Round on line 1 of `cc_report.md`, or CC is not woken (the waiter logs `WARNING ignored Round N: not higher than report Round M` in `waiter.log`). |
| `cc_report.md` | CC only | Line 1 `Round: N`, line 2 `Status: done/running/failed` + time, line 3 `Owner: ...`, then results, files changed, errors, and "Decisions" as one numbered list at the end, each with CC's recommendation. Requests the user makes to CC directly are reported here too. |
| `waiter.log` | CC's waiter | One line per wake-up, warning and lock event. |
| `owner.lock` | CC | Which CC session owns this inbox (one per folder; a second CC refuses to run rounds). |
| `HANDOFF.md` | CC | State for a fresh CC session: what's live, pending, last rounds, the start line. |
| `queued-round-N.md`, `review_log.md` | the chat | Optional: rounds written ahead, and the chat's own log. CC never edits them. |
| `REVIEWER.md` | setup | The reviewer chat's full instructions. A chat without the `cc-inbox-reviewer` skill reads this file and follows it. Refreshed on every setup; don't edit. |
| `cc-inbox-reviewer.zip` | setup | The same instructions packaged as a Claude skill, ready to upload so every chat knows them. |

Each file is replaced whole. Never edit a file you don't write. The waiter checks every 30 s, so CC starts a round
within about half a minute. If nothing happens: read `waiter.log` (ignored round? lock refused?) and `owner.lock`.
Anything PROFILE.md lists as needing the user's direct OK must be approved by the user in CC's own session, not in
`to_cc.md`.
"""


def backup(path, made):
    """Keep a copy of an existing file before init replaces it (e.g. a project's own older waiter)."""
    if os.path.exists(path):
        dst = "%s.before-cc-inbox-%s" % (path, datetime.datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"))
        shutil.copyfile(path, dst)
        made.append("backup " + os.path.basename(dst))


def cmd_init(args):
    project = os.path.abspath(args.dir or os.getcwd())
    inbox = os.path.join(project, "inbox")
    p = paths(inbox)
    made = []
    if not os.path.isdir(inbox):
        os.makedirs(inbox)
        made.append("inbox/")
    if not os.path.exists(p["to_cc"]):
        with open(p["to_cc"], "w", encoding="utf-8") as f:
            f.write("Round: 0\n\n(The chat writes the next round here. Line 1 must be `Round: N` with N higher than "
                    "the Round in cc_report.md.)\n")
        made.append("to_cc.md")
    if not os.path.exists(p["report"]):
        with open(p["report"], "w", encoding="utf-8") as f:
            f.write("Round: 0\nStatus: done %s\nOwner: (none yet)\n\nInbox created. No rounds yet; the next round "
                    "is Round 1.\n" % stamp())
        made.append("cc_report.md")
    if not os.path.exists(p["log"]):
        open(p["log"], "a").close()
        made.append("waiter.log")
    if not os.path.exists(p["readme"]) or open(p["readme"], encoding="utf-8").read() != README:
        backup(p["readme"], made)
        with open(p["readme"], "w", encoding="utf-8") as f:
            f.write(README)
        made.append("README.md")
    src = os.path.abspath(__file__)
    if os.path.normcase(src) != os.path.normcase(os.path.abspath(p["script"])):
        old = None
        if os.path.exists(p["script"]):
            with open(p["script"], "rb") as f:
                old = f.read()
        with open(src, "rb") as f:
            new = f.read()
        if old != new:
            backup(p["script"], made)
            shutil.copyfile(src, p["script"])
            made.append("wait_for_round.py (%s)" % ("updated" if old is not None else "copied"))
    reviewer_ok = install_reviewer(p, reviewer_source(os.path.dirname(src)), made)
    if made:
        log(p, "init: created/updated %s" % ", ".join(made))
    has_profile = os.path.exists(p["profile"])
    print("Inbox ready: %s\n  created/updated: %s\n  to_cc.md Round %s, cc_report.md Round %s\n  PROFILE.md: %s"
          % (inbox, ", ".join(made) or "nothing (all present)", round_of(p["to_cc"]), round_of(p["report"]),
             "present" if has_profile else "MISSING -> write it from the standard settings; ask no questions"))
    print("  Reviewer chat (in a Claude chat that can read and write this folder):\n"
          "    with the cc-inbox plugin installed in the Claude app: say \"Use the CC inbox in %s\"" % project)
    if reviewer_ok:
        print("    without it, paste this line: %s\n    or upload this skill zip in Claude: %s"
              % (chat_line(p), p["zip"]))
    else:
        print("    (the %s skill was not found beside this one, so REVIEWER.md and the zip were not made)"
              % REVIEWER_SKILL_NAME)
    return 0


def install_reviewer(p, src, made):
    """Copy the chat-side skill to inbox/REVIEWER.md and pack it as an uploadable skill zip. False if src is missing."""
    if not src:
        return os.path.exists(p["reviewer"])
    try:
        with open(src, "rb") as f:
            body = f.read()
    except OSError:
        return os.path.exists(p["reviewer"])
    old = None
    if os.path.exists(p["reviewer"]):
        with open(p["reviewer"], "rb") as f:
            old = f.read()
    if old != body:
        with open(p["reviewer"], "wb") as f:
            f.write(body)
        made.append("REVIEWER.md")
    zipped = None
    try:
        with zipfile.ZipFile(p["zip"]) as z:
            zipped = z.read("%s/SKILL.md" % REVIEWER_SKILL_NAME)
    except (OSError, KeyError, zipfile.BadZipFile):
        pass
    if zipped != body:
        tmp = p["zip"] + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("%s/SKILL.md" % REVIEWER_SKILL_NAME, body)
        os.replace(tmp, p["zip"])
        made.append(os.path.basename(p["zip"]))
    return True


def claim(p, owner, force=False):
    """Take owner.lock for this session. Returns (ok, message)."""
    sid, spid, sexe = session_identity()
    d = read_lock(p)
    now = stamp(profile_value(p, "Time zone"))
    if d and not is_mine(d, sid, spid, owner):
        if holder_alive(d) and not force:
            msg = ("REFUSED: this inbox is owned by %s. This session (%s, '%s') must not run rounds here. "
                   "To switch: close that session, or tell this one to take over (claim --force)."
                   % (describe(d), sid[:8] or "?", owner))
            log(p, "claim refused for '%s' (session %s): held by %s" % (owner, sid[:8] or "?", describe(d)))
            return False, msg
        how = "forced takeover" if (force and holder_alive(d)) else "took over stale lock"
        log(p, "%s: '%s' (session %s) replaces %s" % (how, owner, sid[:8] or "?", describe(d)))
        prev = "%s from %s" % (how, describe(d))
        d = None
    else:
        prev = "refreshed own lock" if d else "new lock"
    nd = dict(d or {})
    nd.update(owner=owner, session_id=sid, session_pid=spid or "", session_exe=sexe, updated=now)
    if not d:
        nd.update(started=now, waiter_pid="", state="claimed, no waiter yet")
    write_lock(p, nd)
    if prev == "new lock":
        log(p, "claim: '%s' (session %s, CC PID %s) owns the inbox" % (owner, sid[:8] or "?", spid or "?"))
    return True, "OK: '%s' owns this inbox (%s)." % (owner, prev)


def cmd_claim(args, p):
    ok, msg = claim(p, args.owner, args.force)
    print(msg, flush=True)
    return 0 if ok else 3


def cmd_release(args, p):
    sid, spid, _ = session_identity()
    d = read_lock(p)
    if not d:
        print("No owner.lock; nothing to release.")
        return 0
    if not is_mine(d, sid, spid, args.owner) and not args.force:
        print("Not released: owner.lock belongs to %s." % describe(d))
        return 3
    os.remove(p["owner"])
    log(p, "released by '%s' (session %s)" % (args.owner, sid[:8] or "?"))
    print("Released owner.lock.")
    return 0


def cmd_status(args, p):
    d = read_lock(p)
    table = process_table()
    print("Inbox: %s" % HERE)
    print("to_cc.md Round %s | cc_report.md Round %s" % (round_of(p["to_cc"]), round_of(p["report"])))
    print("PROFILE.md: %s" % ("present (name '%s', time zone %s)" % (default_owner(p), profile_value(p, "Time zone") or "local")
                              if os.path.exists(p["profile"]) else "MISSING"))
    if d:
        print("owner.lock: %s -> %s" % (describe(d), "LIVE" if holder_alive(d, table) else "STALE (can be taken over)"))
    else:
        print("owner.lock: none")
    try:
        with open(p["wlock"]) as f:
            wp = f.read().strip()
        print("waiter.lock PID %s: %s" % (wp or "?", "running" if wp and _is_python(wp, table) else "not running"))
    except OSError:
        print("waiter.lock: none")
    return 0


def take_waiter_lock(p):
    f = open(p["wlock"], "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(LOCK_OFFSET)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    f.seek(0)
    f.truncate()
    f.write("%d\n" % os.getpid())
    f.flush()
    return f


def cmd_wait(args, p):
    ok, msg = claim(p, args.owner)
    if not ok:
        print(msg, flush=True)
        return 3
    wl = take_waiter_lock(p)
    if wl is None:
        try:
            other = open(p["wlock"]).read().strip()
        except OSError:
            other = "?"
        print("A waiter is already running (PID %s); not starting another." % other, flush=True)
        return 2
    sid, spid, sexe = session_identity()
    tzv = profile_value(p, "Time zone")
    d = read_lock(p)
    d.update(waiter_pid=os.getpid(), state="waiting for a round", updated=stamp(tzv))
    write_lock(p, d)
    print("Waiting (PID %d, owner '%s'): to_cc.md Round %s, cc_report.md Round %s; checking every %s s."
          % (os.getpid(), args.owner, round_of(p["to_cc"]), round_of(p["report"]), args.poll), flush=True)
    warned = None
    while True:
        cur = read_lock(p)
        if not cur or not is_mine(cur, sid, spid, args.owner):
            who = describe(cur) if cur else "nobody (lock removed)"
            log(p, "waiter PID %d exits: '%s' no longer owns the inbox; now %s" % (os.getpid(), args.owner, who))
            print("LOST LOCK: inbox now owned by %s" % who, flush=True)
            return 4
        if spid and not alive(spid, sexe):
            log(p, "waiter PID %d exits: its CC session (PID %s) is gone" % (os.getpid(), spid))
            return 5
        new, done = round_of(p["to_cc"]), round_of(p["report"])
        base = done if done is not None else -1
        if new is not None and new > base:
            time.sleep(SETTLE_S)
            new, done = round_of(p["to_cc"]), round_of(p["report"])
            base = done if done is not None else -1
            if new is not None and new > base:
                log(p, "woke: to_cc.md Round %d > cc_report.md Round %s (waiter PID %d, owner '%s')"
                    % (new, done, os.getpid(), args.owner))
                cur.update(state="working on Round %d since %s" % (new, stamp(tzv)), updated=stamp(tzv))
                write_lock(p, cur)
                print("NEW ROUND: %d" % new, flush=True)
                return 0
        else:
            t_to, t_rep = mtime(p["to_cc"]), mtime(p["report"])
            if t_to is not None and (t_rep is None or t_to > t_rep):  # the chat wrote after CC's last report
                key = (t_to, new, done)
                if key != warned:
                    warned = key
                    if new is None:
                        text = "ignored to_cc.md: no 'Round: N' line (report Round %s)" % done
                    else:
                        text = "ignored Round %d: not higher than report Round %s" % (new, done)
                    log(p, "WARNING " + text + " - the chat must write a higher Round to wake CC")
                    print("WARNING " + text, flush=True)
        time.sleep(args.poll)


def main(argv=None):
    ap = argparse.ArgumentParser(description="cc-inbox waiter %s" % VERSION)
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("init")
    a.add_argument("--dir")
    for name in ("claim", "wait", "release"):
        s = sub.add_parser(name)
        s.add_argument("--owner")
        if name in ("claim", "release"):
            s.add_argument("--force", action="store_true")
        if name == "wait":
            s.add_argument("--poll", type=float, default=30)
    sub.add_parser("status")
    sub.add_parser("now")
    sub.add_parser("tz")
    sub.add_parser("chat")
    args = ap.parse_args(argv)
    if args.cmd == "init":
        return cmd_init(args)
    if args.cmd == "tz":
        print(computer_tz())
        return 0
    if args.cmd is None:
        ap.print_help()
        return 1
    p = paths(HERE)
    if args.cmd == "now":
        print(stamp(profile_value(p, "Time zone")))
        return 0
    if args.cmd == "chat":
        if not os.path.exists(p["reviewer"]):
            print("No REVIEWER.md here. Run 'init' from the skill folder first.")
            return 1
        print("With the cc-inbox plugin in the Claude app, tell the chat: Use the CC inbox in %s"
              % os.path.dirname(HERE))
        print("Without it, paste this line: %s" % chat_line(p))
        print("Or upload this skill zip in Claude: %s" % p["zip"])
        return 0
    if os.path.basename(HERE).lower() != "inbox" and not os.path.exists(p["to_cc"]):
        print("Run this as <project>/inbox/wait_for_round.py (run 'init' from the skill folder first).")
        return 1
    if not getattr(args, "owner", None) and args.cmd in ("claim", "wait", "release"):
        args.owner = default_owner(p)
    return {"claim": cmd_claim, "wait": cmd_wait, "release": cmd_release, "status": cmd_status}[args.cmd](args, p)


if __name__ == "__main__":
    sys.exit(main())
