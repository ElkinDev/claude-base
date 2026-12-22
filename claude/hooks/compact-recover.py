"""SessionStart hook (matcher: compact). Prints, as context, what a compaction summary
tends to drop: the newest checkpoint written by precompact-checkpoint.py (path plus its
disk-truth section), the last rows of the rulings register, the head of the worktree's
NOTES.md, the newest brief in CLAUDE_BRIEFS_DIR and the tail of CLAUDE_LANDINGS_FILE.
No model runs. Both modes open with the seat block: which chair the pane holds, the loud line
when nothing launched the session, and the newest resume brief of that seat. Both then print the
open owner asks of the newest dated decisions file, then the planned ledger at the seat that keeps
one, then the pulse, before the rulings: a full block at a session start, the count and the last
written ask after a compaction, and nothing to a subagent. After a compaction the same seat also gets
the owner verdicts, right after the seat block. With --rulings it prints the seat block,
the asks, the planned ledger, the pulse and the rulings block and nothing else, which is what
a SessionStart on startup, resume, clear or fork wires; stdin is read there too, because the
payload is what tells a subagent from the session that launched it: agent_id, never agent_type
alone, since a session started with `claude --agent <name>` carries agent_type too and is a
session, not a subagent (https://code.claude.com/docs/en/hooks, Common input fields, and the
SessionStart input, where agent_type is "present when you start Claude Code with
claude --agent <name>").

Both modes are gated on the board: a session whose folder and project folder are both outside
CLAUDE_BOARD_ROOT (and, when prefixes are configured, not under one of them) is handed nothing of
the board, neither seat nor register nor sheet nor brief, because none of it describes its work.

The block states facts and gives no orders. An instruction to re-read a file is paid for
on every compaction and is acted on whether or not the summary already carries the answer,
so the opening line names the checkpoint and the one condition that makes it worth opening.

stdin: the hook JSON (session_id, transcript_path, cwd, source). stdout becomes context,
capped here at 9,000 characters so the recovery itself never bloats the window. Claude
Code truncates hook stdout above about 10,000 characters (measured 2026-08-27 on 2.1.248
and not re-measured since), so the cap keeps a margin of 1,000 characters under it.
"""
import glob
import json
import os
import re
import subprocess
import sys
import threading
from datetime import datetime

# Both caps are ceilings on what is printed, so the marker that says the text was cut is
# counted inside them and not added after: a cap the marker overruns is not a cap.
# Measured with the seeded register: headroom without a checkpoint 620 characters, none
# with a checkpoint of 1,800, the tail is what gets cut. The tail is the landings, the
# brief line, the notes line and the end of the gates listing; the rulings block prints
# before all of them, so a ruling is never what a cap takes. Claude Code truncated hook
# stdout above about 10,000 characters (measured 2026-08-27 on 2.1.248, not re-measured
# since); 9,000 keeps a margin of 1,000 under it. The open-asks block prints before the rulings
# after a compaction too, at most ASKS_COMPACT_CAP, so on a full day what the cap takes first is
# still the tail: the notes line and the brief line, before any gate or ruling.
CAP = 9000
CAP_MARKER = "\n[recovery output capped]"
DISK_TRUTH_CAP = 900
DISK_TRUTH_MARKER = "\n[see the file for the rest]"


def is_subagent(data):
    """True for a subagent's payload: agent_id. agent_type alone is a session started with --agent."""
    return bool(data.get("agent_id"))


def head(path, lines):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return "".join([next(f) for _ in range(lines)])
    except StopIteration:
        return open(path, encoding="utf-8", errors="replace").read()
    except Exception:
        return ""


def tail(path, lines):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-lines:])
    except Exception:
        return ""


def checkpoint_dir(transcript_path, cwd):
    configured = os.environ.get("CLAUDE_CHECKPOINT_DIR")
    if configured:
        return configured
    if transcript_path:
        project = os.path.basename(os.path.dirname(transcript_path)) or "default"
    else:
        project = "".join(ch if ch.isalnum() else "-" for ch in cwd) or "default"
    return os.path.join(os.path.expanduser("~"), ".claude", "checkpoints", project)


def newest_checkpoint(folder, session_id):
    files = [
        path
        for path in sorted(glob.glob(os.path.join(folder, f"????????-??????-{session_id[:8]}-*.md")))
        if not path.endswith("-summary.md") and "-agent-" not in os.path.basename(path)
    ]
    return files[-1] if files else ""


def disk_truth_section(path):
    """The '## Disk truth' section of a checkpoint, capped."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except Exception:
        return ""
    start = text.find("## Disk truth")
    if start < 0:
        return ""
    end = text.find("\n## ", start + 1)
    section = text[start:end if end > 0 else len(text)].strip()
    if len(section) > DISK_TRUTH_CAP:
        section = section[:DISK_TRUTH_CAP - len(DISK_TRUTH_MARKER)] + DISK_TRUTH_MARKER
    return section


# The board: the folders whose sessions hold a chair, read the register and get the state sheet.
# The seats, the register, the briefs and the sheet all describe one board, the one under this
# root, so a session anywhere else is handed none of them: a seat opened in a personal folder for
# personal work was handed the board's rulings and its resume brief and asked whether to carry the
# board on. The root itself is on the board (the seats run there); under it, only the folders whose
# name starts with one of the prefixes (a repository and its worktrees, the evidence, the kit),
# never a sibling project; no prefixes configured means the root and everything under it.
# CLAUDE_BOARD_ROOT and CLAUDE_BOARD_PREFIXES (a semicolon list) are the seam, and a launcher that
# gates the same way reads the same two. No root at all means no board was ever declared, so the
# gate is open and every folder is on the board, which is what a project without a board wants.
BOARD_ROOT = ""
BOARD_PREFIXES = ()


def on_board(cwd):
    """Whether the session folder belongs to the board, by its path alone.

    Case-insensitive and slash-agnostic, because the payload carries the folder as the shell
    typed it. A prefix is matched on the path under the root, so a worktree two levels down
    (<root>/<prefix>-abc/app) is on the board and a sibling of the prefix is not; a prefix may
    name a path below the root (worktrees/<repo>), with either separator. An empty cwd is off
    the board: nothing is known about it, so nothing is printed for it.

    The payload cwd is the shell's current folder, so one `cd` out of the board would cost the
    session every block of its next compaction. A cwd off the board falls back to CLAUDE_PROJECT_DIR,
    the session's own project folder, which Claude Code sets for hook commands; a cwd on the board
    is answered for itself.
    """
    root = (os.environ.get("CLAUDE_BOARD_ROOT") or BOARD_ROOT).replace("\\", "/").rstrip("/").lower()
    raw = os.environ.get("CLAUDE_BOARD_PREFIXES")
    # a prefix may name a path below the root, typed with either separator; edge separators are kept, so an entry
    # of "/" or "\\" alone matches nothing instead of every child (review kit-boardslash r1 MAJOR 1)
    prefixes = [p.strip().replace("\\", "/").lower() for p in (raw.split(";") if raw else BOARD_PREFIXES) if p.strip()]

    def under(folder):
        path = str(folder or "").replace("\\", "/").rstrip("/").lower()
        if not path:
            return False
        if not root or path == root:
            return True
        if not path.startswith(root + "/"):
            return False
        rest = path[len(root) + 1:]
        return not prefixes or any(rest.startswith(p) for p in prefixes)

    return under(cwd) or under(os.environ.get("CLAUDE_PROJECT_DIR"))


RULINGS_FILE = os.path.join(os.path.expanduser("~"), ".claude", "rulings.md")
RULINGS_ROWS = 30
# The block prints before the state sheet, so what CAP trims from the tail of a long run is
# the sheet and the notes line, never a ruling. After a compaction the open-asks block (up to
# ASKS_COMPACT_CAP, 450) prints before this one, and rows written by a helper run longer than
# hand rows, so 7,200 plus the 450 of the asks comes to 7,650, fifty characters over the room
# the rulings alone had at 7,600; a bigger block pushed the whole output past CAP and cut the
# state sheet.
RULINGS_CAP = 7200
RULINGS_MARKER = "\n[rulings cut, open the file]"
# A register row: the time is xx:xx when it is not on record, so both halves take x. Two row
# shapes are both rows: "- YYYY-MM-DD HH:MM [scope]" as a list item, the shape written by hand,
# and the same row with no leading "- ", the shape a row-writing helper appends. A reader that
# knows only one of them silently drops every row of the other, newest included.
RULING_ROW_RE = re.compile(r"^(?:- )?\d{4}-\d{2}-\d{2} [0-9x]{2}:[0-9x]{2} \[")


def ruling_key(row):
    """The sort key of a register row: its date, then its hour as written.

    The hour is compared as text, which is what the x of an unrecorded minute needs:
    x sorts after every real digit of its position, so 12:1x lands after 12:19 and
    before 12:20, and xx:xx sits at the end of its day, which is all that is known
    about it. The row shape is fixed width once the optional leading "- " is set aside,
    so the two slices are exact for both shapes.
    """
    bare = row[2:] if row.startswith("- ") else row
    return (bare[0:10], bare[11:16])


def rulings_block(cap=RULINGS_CAP):
    """The last rows of the owner's rulings register, whole, capped as one block.

    The rows are what a compaction summary paraphrases away, so they are printed
    before anything else on disk. A register that is missing says so in one line
    rather than dropping the paragraph, because its absence is itself news. A
    register that is there and still empty says that instead: a session told its
    register is missing writes a second one beside it, and the rulings split.

    A block over the cap gives up whole rows from its oldest end, never its newest:
    the newest rulings are the ones a compaction loses, which is why the register
    exists. The marker sits where the rows were dropped and is counted in the cap.
    `cap` is RULINGS_CAP unless the caller has less room: a session start gives it what the seat
    block, the asks, the planned ledger and the pulse minimum leave under CAP.

    The register is append-only by rule, so a ruling made at 11:47 and written at
    12:30 sits below a 12:2x row while carrying the older stamp: file order is not
    time order. The rows are sorted by their stamp before either cut, so the oldest
    end the cuts give up is the oldest by time and never the newest ruling. The sort
    is stable, so rows that carry the same stamp keep the order the file wrote them in.
    """
    path = os.environ.get("CLAUDE_RULINGS_FILE") or RULINGS_FILE
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            rows = [line.rstrip() for line in handle if RULING_ROW_RE.match(line)]
    except OSError:
        return f"No rulings register at {path}."
    if not rows:
        return f"No rulings yet in {path}."
    heading = (f"Rulings (last {RULINGS_ROWS}, register {path}; "
               "a delivery that contradicts one is blocked):")
    kept = sorted(rows, key=ruling_key)[-RULINGS_ROWS:]
    dropped = False
    while kept:
        block = heading + (RULINGS_MARKER if dropped else "") + "\n" + "\n".join(kept)
        if len(block) <= cap:
            return block
        kept = kept[1:]
        dropped = True
    return heading + RULINGS_MARKER


# Open owner asks, printed before the rulings at both entry points. The prompt log carries what
# the owner typed, not the questions the session put to the owner, so an unanswered ask is in
# neither the prompts nor, after a compaction, reliably in the summary. Source: the newest dated
# file the glob matches (<prefix>-YYYY-MM-DD.md; an undated sibling such as a template is never
# read), where every ask to the owner is written as a row; an ask that stays open across days is
# restated in the new day's file. An ask row opens "- HH:MM" (x for an unrecorded minute) and
# stays open until one of the shut words is written on it in capitals, so a row nobody marked
# keeps printing until its writer marks it: a reader keyed on an open marker misses the row that
# carries none. Rows print last written first, so a cap drops the earliest written; write order,
# not the stamp, because a restated ask is appended at the end. Each row is clipped: the block
# names the asks and the file holds them whole. A session start has room for ASKS_CAP; after a
# compaction the output already runs close to CAP, so there the block is the count and the last
# written ask, ASKS_COMPACT_CAP. A subagent gets no asks: its brief is all it reads.
# CLAUDE_DECISIONS_GLOB moves the source.
DECISIONS_GLOB = os.path.join(os.path.expanduser("~"), ".claude", "decisions", "owner-decisions-*.md")
DATED_NAME_RE = re.compile(r"-\d{4}-\d{2}-\d{2}\.md$")
ASK_ROW_RE = re.compile(r"^- \d\d:[0-9x]{2}\b")
SHUT_ASK_RE = re.compile(r"\b(DECIDED|DONE|RULED|APPLIED|LAPSED|CLOSED)\b")
ASKS_CAP = 1200
ASKS_COMPACT_CAP = 450
ASK_CLIP = 200
ASKS_MORE = "\n[older open asks in the file]"


def open_asks(data, cap=ASKS_CAP):
    """The open ask rows of the newest dated decisions file, counted in the heading, last
    written first, each clipped to ASK_CLIP, the block at most cap characters with its marker;
    "" for a subagent's payload, with no file or with no open ask. Never raises: it prints at
    every start.

    The count and the last written ask always survive the smaller cap: when the file's path
    leaves no room for that row the heading names the file alone, and a row that still does
    not fit prints clipped to the room left.
    """
    if is_subagent(data):
        return ""
    try:
        pattern = os.environ.get("CLAUDE_DECISIONS_GLOB") or DECISIONS_GLOB
        # the newest by the date in the name, then by path: a glob over several prefixes
        # (asks-*.md beside notes-*.md) must not pick by prefix
        files = sorted((f for f in glob.glob(pattern) if DATED_NAME_RE.search(f)),
                       key=lambda f: (DATED_NAME_RE.search(f).group(0), f))
        if not files:
            return ""
        path = files[-1].replace("\\", "/")
        with open(path, encoding="utf-8", errors="replace") as handle:
            rows = [line.strip() for line in handle if ASK_ROW_RE.match(line) and not SHUT_ASK_RE.search(line)]
    except OSError:
        return ""
    if not rows:
        return ""
    clipped = [row if len(row) <= ASK_CLIP else row[:ASK_CLIP - 6] + " [cut]" for row in reversed(rows)]

    def heading(where):
        return ("Open owner asks (%d) in %s, last written first; rows clipped: read the row in the file"
                " and restate an ask whole, never by number:" % (len(rows), where))
    def marker_room(i):  # the marker prints only when rows older than row i exist
        return len(ASKS_MORE) if i < len(clipped) - 1 else 0
    text = heading(path)
    if len(text) + 1 + len(clipped[0]) + marker_room(0) > cap:
        text = heading(os.path.basename(path))  # a long path would leave no room for the newest ask
    for i, row in enumerate(clipped):
        room = cap - len(text) - 1 - marker_room(i)
        if len(row) > room:
            if i == 0:  # the last written ask always prints, clipped to the room left
                text += "\n" + row[:max(room - 6, 0)] + " [cut]"
            if len(clipped) > 1:
                text += ASKS_MORE
            break
        text += "\n" + row
    return text


# The pulse: the mechanisms of pulse.md that are silent, dark or match nothing, and the ledger warnings that stand
# or recur, each with the key a decision row cites, read by tools/pulse.py from files on disk with no agent. It
# prints after the open asks. A session start has room for PULSE_MAX lines; a compaction output already runs close
# to CAP, so there it is PULSE_COMPACT_MAX: the summary, the first item and the count of the rest. Either block is
# also trimmed to the room its caller gives it, whole lines from the end, so it never pushes the output past CAP.
# A subagent gets no pulse, as it gets no asks. A missing script prints nothing, and the script is run with
# --if-set, so a machine that installed the kit and never wrote a pulse register sees no block either (review
# kit-twins-0924a r1 finding 1); a copy older than the flag refuses it with exit 2 and is run again without it,
# as it was before (r2 note 1). CLAUDE_PULSE_PY moves the script.
PULSE_PY = os.path.join(os.path.expanduser("~"), ".claude", "tools", "pulse.py")
PULSE_MAX = 10
PULSE_COMPACT_MAX = 3
PULSE_TIMEOUT = 3
PULSE_HEAD = "Pulse (python %s; a flagged item gets a decision row citing its key):"
PULSE_MORE = "[pulse cut to fit, run pulse.py]"
PULSE_DROPPED = "[pulse dropped for room, run python %s]"


def pulse_block(data, max_lines=PULSE_MAX, room=CAP):
    """The pulse's lines under a heading, at most max_lines of them and room characters in all; when even the
    heading and one line do not fit, the pulse's summary line with PULSE_MORE, then PULSE_DROPPED; "" for a
    subagent's payload, a missing script, a run that fails or times out, or a room under PULSE_DROPPED. Never raises."""
    if is_subagent(data):
        return ""
    script = os.environ.get("CLAUDE_PULSE_PY") or PULSE_PY
    try:
        if not os.path.isfile(script):
            return ""
        cmd = [sys.executable, script, "--max", str(max_lines), "--if-set"]
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        run = subprocess.run(cmd, capture_output=True, timeout=PULSE_TIMEOUT, env=env)
        if run.returncode == 2 and b"--if-set" in run.stderr:
            run = subprocess.run(cmd[:-1], capture_output=True, timeout=PULSE_TIMEOUT, env=env)
        if run.returncode not in (0, 1):  # 1 names a missing input or a malformed register line in the block
            return ""
        lines = run.stdout.decode("utf-8", "replace").strip().splitlines()[:max_lines]
    except Exception:
        return ""
    if not lines:
        return ""
    heading = PULSE_HEAD % script  # not head: the module has a head() (review nthd note 1)
    text = "\n".join([heading] + lines)
    while len(text) > room and len(lines) > 1:
        lines = lines[:-1]
        text = "\n".join([heading] + lines + [PULSE_MORE])
    if len(text) <= room:
        return text
    # A full day (asks and rulings at their caps) leaves too little room for the block: its summary line, which
    # carries the counts, with the cut marker, then a one-line notice, so a pulse is never dropped without a trace.
    for alt in (lines[0] + "\n" + PULSE_MORE, PULSE_DROPPED % script):
        if len(alt) <= room:
            return alt
    return ""


LANE_STATE_SCRIPT = os.path.join(os.path.expanduser("~"), ".claude", "tools", "lane-state.py")
LANE_STATE_SHEET = os.path.join(os.path.expanduser("~"), ".claude", "law.md")
SHEET_TIMEOUT = 5
GATES_CAP = 700
GATES_MARKER = "\n[gates cut]"


def state_sheet():
    """The path of the state sheet, freshly rendered, plus its Gates section.

    lane-state.py reads only files already on disk, so the render costs no tokens. A
    render that fails leaves the previous sheet in place; a sheet that cannot be read
    at all drops this paragraph instead of the whole recovery block.

    CLAUDE_LANE_STATE_SCRIPT and CLAUDE_LANE_STATE_SHEET move the renderer and the file
    it writes. They travel together: redirecting one and not the other reads a sheet
    nobody wrote. A test run of this hook sets both, so that running it never rewrites
    the sheet the live sessions read.
    """
    script = os.environ.get("CLAUDE_LANE_STATE_SCRIPT") or LANE_STATE_SCRIPT
    sheet_path = os.environ.get("CLAUDE_LANE_STATE_SHEET") or LANE_STATE_SHEET
    if not os.path.isfile(script):
        return ""
    try:
        subprocess.run(
            [sys.executable, script, "law"],
            capture_output=True, timeout=SHEET_TIMEOUT,
        )
    except Exception:
        pass
    try:
        with open(sheet_path, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    except Exception:
        return ""
    rendered = datetime.fromtimestamp(os.path.getmtime(sheet_path)).strftime("%H:%M")
    gates = ""
    for index, line in enumerate(lines):
        if line.startswith("## Gates"):
            end = index + 1
            while end < len(lines) and not lines[end].startswith("## "):
                end += 1
            gates = "\n".join(lines[index:end]).rstrip()
            break
    if len(gates) > GATES_CAP:
        gates = gates[:GATES_CAP - len(GATES_MARKER)] + GATES_MARKER
    paragraph = (
        f"State sheet: {sheet_path} (rendered {rendered}, {len(lines)} lines); "
        "read it before any document over 20 KB."
    )
    return paragraph + ("\n" + gates if gates else "")


SEATS = ("orchestrator", "analyst")
BRIEFS_DIR = os.path.join(os.path.expanduser("~"), ".claude", "briefs")
# The live-subagents reader (scripts/agents-in-flight.py of the kit, installed wherever the adopter keeps
# its tools); CLAUDE_INFLIGHT_SCRIPT moves it. Absent, the line is simply not printed.
INFLIGHT_SCRIPT = os.environ.get("CLAUDE_INFLIGHT_SCRIPT") or os.path.join(os.path.expanduser("~"), ".claude", "tools", "agents-in-flight.py")
INFLIGHT_TIMEOUT = 8


def inflight_line(transcript_path):
    """The live subagents of the session being recovered, read from its own transcript.

    A compaction summary paraphrases which agents are running, and a board's count of live agents
    is of these. The reader is the same script the day is read with; a full read of a large
    transcript takes well under a second. Nothing here is typed by the session, so it costs no
    tokens beyond its own line.
    """
    if not transcript_path or not os.path.isfile(transcript_path) or not os.path.isfile(INFLIGHT_SCRIPT):
        return ""
    try:
        done = subprocess.run(
            [sys.executable, INFLIGHT_SCRIPT, "--transcript", transcript_path],
            capture_output=True, timeout=INFLIGHT_TIMEOUT,
        )
    except Exception:
        return ""
    if done.returncode != 0:
        return ""
    line = done.stdout.decode("utf-8", "replace").strip().splitlines()
    if not line or not line[0].startswith("agents in flight:") or line[0].startswith("agents in flight: 0"):
        return ""
    return "Live subagents of this session at the compaction, from its transcript (never from the summary): " + line[0]
# The three variables the account launcher sets on every launch. None of them in the environment
# means nothing launched this session: a bare restore after a logon, or a session started by hand.
LAUNCHER_VARS = ("CLAUDE_ROLE", "CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDE_CODE_DISABLE_1M_CONTEXT")
UNLAUNCHED = ("Not launched through the account launcher: no seat, no window, no --no-chrome. "
              "Relaunch through it before working.")


def seat():
    """The seat of this session, or "" when the pane holds none.

    A seat is a markdown file appended to the system prompt, but the file is not readable from
    here and a resumed session carries its seat in the conversation rather than in the launch
    line. CLAUDE_ROLE is what both launches set, so the variable is the seam, and any value that
    is not a seat, the default lane included, is no seat at all.
    """
    role = (os.environ.get("CLAUDE_ROLE") or "").strip().lower()
    return role if role in SEATS else ""


def resume_brief(name):
    """The line naming the newest resume brief of this seat, or "" when there is no directory.

    Newest by name, not by modification time: the name carries the day the brief is for, and a
    brief corrected after it was written is still the brief of its own day. A directory that is
    not there is not a fault, it is a project without a board, so nothing is said about it.

    The stem is sorted, never the whole filename. A second brief of the same day is
    `<seat>-resume-<YYYY-MM-DD>-<HHMM>.md`, and over whole filenames the dash of its hour sorts
    before the dot of `.md`, which hands a seat that wrote a brief at midday the morning one.
    Over stems the hour is a longer string with the same prefix, so it sorts last, where it
    belongs.
    """
    folder = os.environ.get("CLAUDE_BRIEFS_DIR") or BRIEFS_DIR
    if not os.path.isdir(folder):
        return ""
    files = sorted(glob.glob(os.path.join(folder, f"{name}-resume-*.md")),
                   key=lambda f: os.path.splitext(os.path.basename(f))[0])
    if not files:
        return f"Resume brief: none found in {folder}"
    return f"Resume brief: {files[-1]} (read it first)"


def seat_block(data):
    """Which chair this pane holds, printed before anything else.

    A subagent inherits the whole environment of the session that launched it, so the variable
    alone cannot tell them apart; the payload can, and an agent holds no chair, so a payload
    that names one prints nothing.
    """
    if is_subagent(data):
        return ""
    name = seat()
    lines = [f"Seat: {name}" if name else "Seat: none (lane)"]
    if not any(var in os.environ for var in LAUNCHER_VARS):
        lines.append(UNLAUNCHED)
    if name:
        line = resume_brief(name)
        if line:
            lines.append(line)
    return "\n".join(lines)


# The planned ledger: one seat's list of planned work, every open row as one short line (dated rows first), printed
# at a session start and, shorter, after a compaction, so a planned item never falls out between sessions. The module
# at PLANNED_PY owns the parsing and the key snapshot and exposes session_block(room, compact=False), which prints a
# DROPPED ROW line for a key that left the ledger. A missing module at the default path prints nothing, the way a
# machine that never wrote a ledger sees no pulse either; a module CLAUDE_PLANNED_PY names that is missing or fails
# prints one line saying so, because a silent ledger is how planned items fell out. Never for a subagent or another seat.
PLANNED_PY = os.path.join(os.path.expanduser("~"), ".claude", "tools", "planned-check.py")
PLANNED_SEAT = "analyst"
PLANNED_ROOM = 2800  # session start: the whole block; the rulings take what is left of CAP
PLANNED_COMPACT_ROOM = 1200  # compaction: the dated, finished and in-work rows, the stopped ones counted
PLANNED_MORE = "\n[planned ledger cut, open the ledger]"
PLANNED_FAILED = "Planned ledger: the block failed (%s), run python %s"


# The owner verdicts: the owner's latest word on each deliverable or standing question, for the seat that also keeps the
# planned ledger, after a compaction only, because a summary keeps the work and drops what was said about it. Printed
# right after the seat block, so the cut at CAP never reaches it, and its length comes off the rulings block: the two
# share RULINGS_CAP and the output does not grow. The module at VERDICTS_PY owns the register it reads and exposes
# session_block(room); CLAUDE_VERDICTS_PY names another one, and a missing or failing one is treated as the ledger's.
VERDICTS_PY = os.path.join(os.path.expanduser("~"), ".claude", "tools", "owner-verdicts.py")
VERDICTS_ROOM = RULINGS_CAP // 2
VERDICTS_MORE = "\n[owner verdicts cut, open the register]"
VERDICTS_FAILED = "Owner verdicts: the block failed (%s), run python %s"


def module_block(data, variable, default, room, more, failed, **options):
    """What the session_block(room, **options) of a seat's own module returns, for PLANNED_SEAT, at most `room`
    characters (a module that overruns its room is cut with `more`, so it never takes the rulings' room); "" for a
    subagent, another seat or no module at the default path; one `failed` line for a module `variable` names that is
    missing, and for any module that raises. Never raises."""
    if is_subagent(data) or seat() != PLANNED_SEAT:
        return ""
    configured = os.environ.get(variable)
    script = configured or default
    if not configured and not os.path.isfile(script):
        return ""
    try:
        import importlib.util
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("seat_module", script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        text = str(mod.session_block(room, **options) or "")
    except BaseException as e:  # a module that calls sys.exit still leaves the hook its output
        return failed % (type(e).__name__, script)
    if len(text) > room:
        text = text[:max(room - len(more), 0)] + more
    return text


def planned_block(data, room=PLANNED_ROOM, compact=False):
    return module_block(data, "CLAUDE_PLANNED_PY", PLANNED_PY, room, PLANNED_MORE, PLANNED_FAILED, compact=compact)


def verdicts_block(data, room=VERDICTS_ROOM):
    return module_block(data, "CLAUDE_VERDICTS_PY", VERDICTS_PY, room, VERDICTS_MORE, VERDICTS_FAILED)


STARTUP_PULSE_MIN = 100  # room kept for the pulse at a session start (its dropped-for-room line is about 80)
STDIN_WAIT = 2.0


def read_stdin(seconds=STDIN_WAIT):
    """What is on stdin within `seconds`, or "" when nothing arrives in that time.

    A read to end of file waits for a close, and a caller that opens the pipe and then sends
    nothing never closes it, so the session start hangs until the harness kills it. The read
    runs in a daemon thread that the process does not wait for: past the bound the payload is
    simply absent, which is what an empty payload already means everywhere below.

    Each chunk is published as it arrives, never held until end of file: a caller that writes
    the payload and keeps the pipe open has said everything it had to say, and discarding that
    at the bound would give a subagent a seat block and cost compact mode its cwd, session id
    and transcript path. What the bound decides is how long to wait, not what to keep.

    The harness closes stdin after the payload, so the bound is defence in depth for a hand run
    rather than the normal path, and the other hooks keep their plain read as a separate item.

    The raw descriptor, never `sys.stdin.buffer`: a daemon thread parked inside the buffered
    reader still owns its lock when the interpreter shuts down, and closing it there kills the
    process instead of printing the block.
    """
    if sys.stdin is None:
        return ""
    try:
        fd = sys.stdin.fileno()
    except Exception:
        return ""
    chunks = []

    def pull():
        try:
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                chunks.append(chunk)
        except Exception:
            pass

    worker = threading.Thread(target=pull)
    worker.daemon = True
    worker.start()
    worker.join(seconds)
    # list.append is atomic under the GIL, so a slice of what has arrived is a consistent
    # prefix even while the thread is still reading past the bound.
    return b"".join(chunks[:]).decode("utf-8-sig", "replace")


def payload():
    """The hook JSON on stdin, as a dict, whatever arrives.

    Read in both modes, because the subagent exclusion of the seat block lives in the payload.
    A terminal on stdin is nobody piping anything, so it is never read: a hook run by hand must
    not hang on a read that will not return. Every other stdin is read with a bounded wait, so
    an open pipe that stays silent costs the bound and never the session. utf-8-sig, not utf-8,
    because PowerShell puts a BOM in front of what it pipes to a native command.
    """
    try:
        if sys.stdin.isatty():
            return {}
        data = json.loads(read_stdin() or "{}")
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def main():
    data = payload()
    cwd = data.get("cwd") or os.getcwd()
    # Off the board nothing of the board is printed: no seat, no rulings, no sheet, no brief.
    # The checkpoint line is the session's own and stays.
    board = on_board(cwd)
    block = seat_block(data) if board else ""
    if "--rulings" in sys.argv[1:]:
        if not board:
            return 0
        # The asks and the planned ledger are built first and the rulings take the room they and the seat block leave
        # under CAP, less STARTUP_PULSE_MIN kept for the pulse and the joins: the planned block is whole, the rulings
        # give up their oldest rows, and the pulse keeps its minimum. The cut at CAP is a fallback (seat block, asks
        # and planned ledger at their caps would otherwise overrun it).
        asks = open_asks(data)
        planned = planned_block(data)
        fixed = sum(len(p) + 2 for p in (block, asks, planned) if p)
        text = rulings_block(max(min(RULINGS_CAP, CAP - fixed - STARTUP_PULSE_MIN - 2), 0))
        # never named head: an assignment anywhere in main() makes the name local to all of it, and the
        # compaction branch below calls the module's head() on NOTES.md
        top = "\n\n".join(part for part in (block, asks, planned) if part)
        pulse = pulse_block(data, PULSE_MAX, CAP - len(text) - len(top) - 4)
        text = "\n\n".join(part for part in (top, pulse, text) if part)
        if len(text) > CAP:
            text = text[:CAP - len(CAP_MARKER)] + CAP_MARKER
        sys.stdout.buffer.write(text.encode("utf-8"))
        return 0
    session_id = str(data.get("session_id") or "")
    transcript_path = str(data.get("transcript_path") or "")
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    checkpoint = newest_checkpoint(checkpoint_dir(transcript_path, cwd), session_id) if session_id else ""
    if checkpoint:
        out = [f"[compaction recovery {stamp}] The checkpoint at {checkpoint} is the git truth for this session, written just before the compaction; open it only if the summary lacks a path, a tip or a decision."]
        section = disk_truth_section(checkpoint)
        if section:
            out.append(section)
    else:
        tail_note = "so the summary plus the facts below are what there is." if board else "and this folder is off the board, so no board facts follow."
        out = [f"[compaction recovery {stamp}] No checkpoint for this session, {tail_note}"]
    if block:
        out.insert(0, block)
    live = inflight_line(transcript_path)
    if live:
        out.insert(1 if block else 0, live)
    pulse_at = None
    if board:
        asks = open_asks(data, ASKS_COMPACT_CAP)
        if asks:
            out.append(asks)
        planned = planned_block(data, PLANNED_COMPACT_ROOM, compact=True)
        if planned:
            out.append(planned)
        verdicts = verdicts_block(data)
        if verdicts:
            out.insert(1 if block else 0, verdicts)
        pulse_at = len(out)
        out.append(rulings_block(RULINGS_CAP - len(verdicts) - 2 if verdicts else RULINGS_CAP))
        sheet = state_sheet()
        if sheet:
            out.append(sheet)
    notes = os.path.join(cwd, "NOTES.md")
    if os.path.isfile(notes):
        out.append(f"NOTES.md ({notes}), first 40 lines:\n{head(notes, 40).rstrip()}")
    elif board:
        out.append(f"No NOTES.md in {cwd}, which is correct: an agent keeps no notes file; its checkpoint is its report (law of 2026-08-27).")
    # The two variables are the launcher's, and a window that inherited them from a seated
    # launch carries them into any folder, so both are gated on the board as well.
    briefs = os.environ.get("CLAUDE_BRIEFS_DIR") if board else ""
    if briefs and os.path.isdir(briefs):
        files = sorted(glob.glob(os.path.join(briefs, "*.md")), key=os.path.getmtime)
        if files:
            out.append(f"Train brief: {files[-1]}")
    landings = os.environ.get("CLAUDE_LANDINGS_FILE") if board else ""
    if landings and os.path.isfile(landings):
        out.append(f"Last landings ({landings}):\n{tail(landings, 5).rstrip()}")
    # the pulse goes in last, before the rulings, into the room the rest left under CAP
    if pulse_at is not None:
        pulse = pulse_block(data, PULSE_COMPACT_MAX, CAP - len("\n\n".join(out)) - 2)
        if pulse:
            out.insert(pulse_at, pulse)
    text = "\n\n".join(out)
    if len(text) > CAP:
        text = text[:CAP - len(CAP_MARKER)] + CAP_MARKER
    sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
