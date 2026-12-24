"""inflight.py: Stop hook. At every turn end it logs the live Agent-tool subagents of the session into
~/.claude/hooks/inflight.log, with no tokens, and it refuses the turn end when one of them only waits (the
waiting watch, below). Every error passes: exit 0 on every path, nothing printed.

The session that runs the agents writes no count and no status row: a hook logs what is in flight, and
whoever reads the fleet reads the log. A number typed from memory is the one number nobody can check.

State per session in hooks/inflight-state/<session_id>.json: the byte offset already read, a digest of the file's
head (a rewrite in place resets the state) and the live set, so a turn end reads only the new bytes of its transcript.
Same rules as scripts/agents-in-flight.py: a spawn is a tool result with status async_launched (agentId,
description); an end is a task-notification with a terminal status, or a TaskStop result naming the id; an end
already queued for delivery counts as an end at the turn end. One end more, which that script does not read: a
TaskStop that answers there is no task with the id. State files untouched for seven days are pruned.

Waiting watch: an agent that only waits holds a context open and pays for it, and nothing in the parent session
shows it. A live agent older than WAIT_MIN minutes is read from the tail of its own transcript and counts as
waiting when it ends in a run of three or more tool calls that only wait or poll and the first of that run is older
than WAIT_MIN, or when its newest entry is older than WAIT_MIN with no tool call still running. The run is measured
whole because an agent sends its polls in bursts, three in one message and the next three when those return, and
the last three are then always young. A read of an exit, log or pid file or of the process list between two waits
belongs to the waiting and does not break the run; any other call does. An agent whose task-notification says it
waits on its own background work or on a shell counts too, live or not, once that notification is WAIT_MIN old, and
until a later one with a terminal status, wherever in a record it stands, or a TaskStop says that it ended. An
agent whose transcript has been silent for more than a day died with no end record and is not named. A
waiting agent gets one WAITING row in the log, which agents-in-flight.py skips, and the turn end is refused with
{"decision": "block", "reason": ...}, at most once per REPORT_GAP_MIN minutes and MAX_BLOCKS times per agent. A
Stop that is a refusal's own continuation (stop_hook_active) passes, so it never loops. The other two Stop hooks,
idle-floor.py and idle-guard.py, refuse for the opposite case, no agent or no waker in flight, and each hook
keeps its own state. CLAUDE_INFLIGHT_WAIT_MIN sets WAIT_MIN (default 15); 0 turns the watch off, not the log.

CLAUDE_INFLIGHT_LOG and CLAUDE_INFLIGHT_STATE_DIR move both, which is what a test run sets so that it never
writes into the log the live sessions read (INFLIGHT_LOG and INFLIGHT_STATE_DIR, their older names, still work).
Read the log with:
    python scripts/agents-in-flight.py --log --session <prefix> --since "<local>"
"""
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime

HOOKS_DIR = os.path.join(os.path.expanduser("~"), ".claude", "hooks")
LOG = os.path.join(HOOKS_DIR, "inflight.log")
STATE_DIR = os.path.join(HOOKS_DIR, "inflight-state")
TASK_RE = re.compile(r"<task-id>([0-9a-f]+)</task-id>.*?<status>(\w+)</status>", re.S)
STOP_RE = re.compile(r"Successfully stopped task: ([0-9a-f]{12,})")
UNKNOWN_RE = re.compile(r"\s*(?:<tool_use_error>)?No task found with ID: ([0-9a-f]{12,})")
END_STATES = ("completed", "failed", "killed", "cancelled", "error", "stopped")
HEAD_BYTES = 4096
PRUNE_DAYS = 7
ROTATE_BYTES = 2 * 1024 * 1024  # the log is renamed to inflight.log.1 past this size (one generation kept)
WAIT_MIN = 15
REPORT_GAP_MIN = 30
MAX_BLOCKS = 3
TAIL_BYTES = 256 * 1024  # what is read of an agent's own transcript
MAX_POLL_CMD = 600  # a longer command does more than wait
NOTE_MAX_AGE = 86400  # older than a day, a notification was replayed and a silent agent is dead
BG_WAIT_RE = re.compile(
    r"waiting on (?:its own background work|\d+ shells?)|holds? (?:a|its own) (?:background )?shell", re.I)
CMD_POS = r"(?:^|[;&|({]|\b(?:do|then|else)\b)\s*"
WAIT_CMD_RE = re.compile(
    CMD_POS + r"(?:sleep|Start-Sleep|Wait-Process|tail\s+-[a-zA-Z]*f|read\s+-t|Get-Content\b[^|;]*-Wait)\b", re.I)
QUOTED_RE = re.compile(r"\"[^\"]*\"|'[^']*'")
HOUSE_RULE = (" The house rule for a wait: the agent writes its state and ends, and a shell of the seat waits for the"
              " exit file.")
MIN_WAITS = 3  # fewer waits than this are a pause, not a run
STATUS_WORD_RE = re.compile(r"(?:cd|date|echo|tasklist|ps|test|\[|Get-Date|Get-Process|Test-Path)(?=\s|$)", re.I)
FILE_WORD_RE = re.compile(r"(?:cat|tail|head|ls|stat|wc|grep|Get-Content|Get-Item)\s", re.I)
FILTER_WORD_RE = re.compile(r"(?:tail|head|wc|grep|cut|tr|sort|Select-Object|Select-String)(?=\s|$)", re.I)
STATUS_FILE_RE = re.compile(r"\.(?:exit|log|pid)\d*(?!\w)", re.I)
SUBSHELL_RE = re.compile(r"\$\(([^()]*)\)")
QUIET_RE = re.compile(r"\d?>\s*(?:/dev/null|\$null|&\d)")


def log_path():
    return os.environ.get("CLAUDE_INFLIGHT_LOG") or os.environ.get("INFLIGHT_LOG") or LOG


def state_dir():
    return os.environ.get("CLAUDE_INFLIGHT_STATE_DIR") or os.environ.get("INFLIGHT_STATE_DIR") or STATE_DIR


def wait_minutes():
    """Minutes an agent may wait before it is reported; 0 turns the watch off, and an unreadable value is the default."""
    try:
        return max(0, int(os.environ.get("CLAUDE_INFLIGHT_WAIT_MIN") or WAIT_MIN))
    except ValueError:
        return WAIT_MIN


def rotate_log():
    try:
        path = log_path()
        if os.path.isfile(path) and os.path.getsize(path) > ROTATE_BYTES:
            old = path + ".1"
            if os.path.isfile(old):
                os.remove(old)
            os.replace(path, old)
    except Exception:
        pass


def head_digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha1(handle.read(HEAD_BYTES)).hexdigest()


def read_new(path, offset):
    """New complete lines since offset; a partial last line waits for the next run."""
    with open(path, "rb") as handle:
        handle.seek(offset)
        blob = handle.read()
    last_nl = blob.rfind(b"\n")
    if last_nl < 0:
        return offset, ""
    return offset + last_nl + 1, blob[:last_nl].decode("utf-8", "replace")


def prune_state():
    try:
        folder = state_dir()
        limit = time.time() - PRUNE_DAYS * 86400
        for name in os.listdir(folder):
            full = os.path.join(folder, name)
            if name.endswith(".json") and os.path.getmtime(full) < limit:
                os.remove(full)
    except Exception:
        pass


def parse_ts(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def is_wait_command(command):
    """True for a short command whose own words wait. Quoted text (grep "sleep", python -c "time.sleep(1)") is
    data, not a command word."""
    command = command or ""
    if not command or len(command) > MAX_POLL_CMD:
        return False
    return bool(WAIT_CMD_RE.search(QUOTED_RE.sub('""', command)))


def is_status_read(name, data):
    """True for a call that only looks at how a job stands: a short command whose every statement lists processes,
    reads an exit, log or pid file, or prints the time, or the Read tool on such a file. A command that writes, runs
    a program or reads any other file is work."""
    if name == "Read":
        return bool(STATUS_FILE_RE.search(str(data.get("file_path") or "")))
    command = data.get("command") or ""
    if name not in ("Bash", "PowerShell") or not command or len(command) > MAX_POLL_CMD:
        return False
    outer = SUBSHELL_RE.sub("x", command)
    if "$(" in outer or "`" in outer:
        return False
    for text in SUBSHELL_RE.findall(command) + [outer]:
        # A separator inside quotes is data, and an output thrown away writes nothing.
        text = QUIET_RE.sub("", QUOTED_RE.sub(lambda quoted: re.sub(r"[;&|<>\n]", "_", quoted.group()), text))
        if ">" in text:
            return False
        for statement in re.split(r"[;\n]|&&|\|\||&", text):
            first, *filters = [part.strip() for part in statement.split("|")]
            if first and not (STATUS_WORD_RE.match(first)
                              or (FILE_WORD_RE.match(first) and STATUS_FILE_RE.search(first))):
                return False
            if not all(FILTER_WORD_RE.match(part) for part in filters):
                return False
    return True


def waiting_run(calls):
    """(time of its first wait, number of waits) of the run of waits that calls ends in. Status reads neither break
    the run nor count in it."""
    first, count = None, 0
    for name, data, stamp in reversed(calls):
        if name in ("Bash", "PowerShell") and is_wait_command(data.get("command")):
            first, count = stamp or first, count + 1
        elif not is_status_read(name, data):
            break
    return first, count


def first_stamp(path):
    """Time of the first dated entry of a transcript, or None."""
    try:
        with open(path, "rb") as handle:
            for _ in range(60):
                line = handle.readline()
                if not line:
                    break
                try:
                    record = json.loads(line.decode("utf-8", "replace"))
                except ValueError:
                    continue
                stamp = parse_ts(record.get("timestamp")) if isinstance(record, dict) else None
                if stamp:
                    return stamp
    except OSError:
        pass
    return None


def tail_records(path):
    """The whole records in the last TAIL_BYTES of a transcript."""
    size = os.path.getsize(path)
    with open(path, "rb") as handle:
        if size > TAIL_BYTES:
            handle.seek(size - TAIL_BYTES)
        lines = handle.read().decode("utf-8", "replace").split("\n")
    if size > TAIL_BYTES:
        lines = lines[1:]  # the first line is cut in the middle
    records = []
    for line in lines:
        if not line.strip().startswith("{"):
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


def classify_waiting(entry, now, wait):
    """(reason, minutes) when the agent's own transcript says it only waits, else None. Never raises."""
    try:
        for path in (entry.get("sub"), entry.get("out")):
            if not path or not os.path.isfile(path) or not os.path.getsize(path):
                continue
            calls, newest, running = [], None, False
            for record in tail_records(path):
                stamp = parse_ts(record.get("timestamp"))
                if stamp and (newest is None or stamp > newest):
                    newest = stamp
                if record.get("type") not in ("assistant", "user"):
                    continue
                running = False
                content = (record.get("message") or {}).get("content")
                if record["type"] != "assistant" or not isinstance(content, list):
                    continue
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        running = True  # no tool_result is written after it yet
                        calls.append((block.get("name"), block.get("input") or {}, stamp))
            if newest is None:
                newest = os.path.getmtime(path)
            if now - newest > NOTE_MAX_AGE:
                return None  # it died with no end record: there is nothing left to stop
            idle = (now - newest) / 60.0
            if idle > wait and not running:
                return "idle transcript", int(idle)
            first, count = waiting_run(calls)
            if count >= MIN_WAITS and first and (now - first) / 60.0 > wait:
                return "last %d calls only wait or poll" % count, int((now - first) / 60.0)
            return None
    except Exception:
        return None
    return None


def note_background_waits(record, waits, now):
    """Reads one delivered task-notification into waits: an agent that says it waits on its own background work
    enters with the time of the notification, and any other notification of that agent takes it out. Only a record
    the harness marks as a notification counts, never the same text pasted or printed by a tool."""
    origin = record.get("origin")
    content = (record.get("message") or {}).get("content")
    if not (isinstance(origin, dict) and origin.get("kind") == "task-notification" and isinstance(content, str)
            and content.lstrip().startswith("<task-notification>")):
        return
    for block in content.split("<task-notification>")[1:]:
        task = re.search(r"<task-id>([0-9a-f]+)</task-id>", block)
        if not task:
            continue
        if BG_WAIT_RE.search(block.split("</summary>")[0]):
            name = re.search(r'Agent "(.*?)" ', block)
            waits.setdefault(task.group(1), {"t": parse_ts(record.get("timestamp")) or now,
                                             "d": " ".join(name.group(1).split()) if name else "?"})
        else:
            waits.pop(task.group(1), None)


def ended_for_good(line):
    """Ids whose last task-notification in this line has a terminal status and does not say that the agent waits on
    its own work. The harness delivers one as a message of its own, or, while the session works, inside a block
    after a tool result, so the whole line is read. The request log repeats old notices and tells nothing new."""
    if "<task-notification>" not in line or line.startswith('{"type":"api-request'):
        return set()
    over = {}
    for block in line.split("<task-notification>")[1:]:
        found = TASK_RE.search(block)
        if found:
            over[found.group(1)] = found.group(2) in END_STATES and not BG_WAIT_RE.search(block.split("</summary>")[0])
    return {aid for aid, ended in over.items() if ended}


def unknown_tasks(record):
    """Ids of which a tool answered that there is no such task. Only the tool's own error counts, never the same
    words printed by a command."""
    content = (record.get("message") or {}).get("content")
    found = [UNKNOWN_RE.match(str(block.get("content"))) for block in (content if isinstance(content, list) else [])
             if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error")]
    return {match.group(1) for match in found if match}


def find_waiting(live, meta, waits, sub_dir, now, wait):
    """[(agent id, description, reason, minutes)] of the agents that only wait. Fills in meta for an agent that has
    none, one live since before this watch: its start is the first entry of its own transcript."""
    waiting = []
    for aid, desc in live.items():
        entry = meta.get(aid) or {}
        if not entry.get("t0"):
            sub = entry.get("sub") or os.path.join(sub_dir, "agent-" + aid + ".jsonl")
            started = first_stamp(sub)
            if not started:
                continue
            entry = meta[aid] = dict(entry, sub=sub, t0=started)
        if now - entry["t0"] < wait * 60:
            continue
        found = classify_waiting(entry, now, wait)
        if found:
            waiting.append((aid, desc) + found)
    for aid, info in waits.items():
        if aid not in live and now - info["t"] >= wait * 60:
            waiting.append((aid, info["d"], "notification: waiting on its own background work",
                            int((now - info["t"]) / 60)))
    return waiting


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
        if not isinstance(data, dict) or data.get("stop_hook_active"):
            return 0
        sid = data.get("session_id") or ""
        path = data.get("transcript_path") or ""
        if not sid or not os.path.isfile(path):
            return 0
        folder = state_dir()
        os.makedirs(folder, exist_ok=True)
        state_path = os.path.join(folder, sid + ".json")
        state = {}
        if os.path.isfile(state_path):
            try:
                with open(state_path, encoding="utf-8") as handle:
                    state = json.load(handle)
            except Exception:
                state = {}
        live = dict(state.get("live") or {})
        pending = set(state.get("pending") or [])
        offset = int(state.get("offset") or 0)
        meta = dict(state.get("meta") or {})  # per live agent: its transcript, its output file and its start
        waits = dict(state.get("bg") or {})  # agents whose notification says they wait on their own work
        reported = dict(state.get("reported") or {})
        blocks = dict(state.get("blocks") or {})
        now = time.time()
        wait = wait_minutes()
        sub_dir = os.path.join(os.path.dirname(path), sid, "subagents")
        head = head_digest(path)
        if os.path.getsize(path) < offset or state.get("head") != head:
            live, pending, offset, meta, waits = {}, set(), 0, {}, {}  # truncated or rewritten in place
        offset, text = read_new(path, offset)
        for line in text.split("\n"):
            if '"async_launched"' in line:
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict):
                    continue
                result = record.get("toolUseResult") or {}
                if isinstance(result, dict) and result.get("status") == "async_launched" and result.get("agentId"):
                    aid = result["agentId"]
                    live[aid] = " ".join(str(result.get("description") or "?").split())
                    meta[aid] = {"sub": os.path.join(sub_dir, "agent-" + aid + ".jsonl"),
                                 "out": str(result.get("outputFile") or ""),
                                 "t0": parse_ts(record.get("timestamp")) or now}
                    waits.pop(aid, None)
                continue
            ends = {tid for tid, st in TASK_RE.findall(line) if st in END_STATES} if "<task-notification>" in line else set()
            gone = set(STOP_RE.findall(line)) if "Successfully stopped task" in line else set()
            for tid in ended_for_good(line):
                waits.pop(tid, None)
            if '"type":"user"' in line:
                try:
                    record = json.loads(line)
                except ValueError:
                    record = None
                if isinstance(record, dict) and record.get("type") == "user":
                    gone |= unknown_tasks(record)
                    note_background_waits(record, waits, now)
                    content = (record.get("message") or {}).get("content")
                    is_text = isinstance(content, str) or (
                        isinstance(content, list) and bool(content)
                        and not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content))
                    if is_text:
                        for tid in pending | ends:
                            live.pop(tid, None)
                        pending = set()
                        continue
            if ends:
                pending |= ends
            for tid in gone:
                for held in (live, waits, reported, blocks):
                    held.pop(tid, None)
        # An end already queued for delivery is an end: the session wakes for it right after this Stop, so the
        # count at the turn end excludes it (agents-in-flight.py applies the same flush at the end of a transcript).
        for tid in pending:
            live.pop(tid, None)
        waits = {aid: info for aid, info in waits.items() if now - info["t"] < NOTE_MAX_AGE}
        waiting = find_waiting(live, meta, waits, sub_dir, now, wait) if wait else []
        meta = {aid: entry for aid, entry in meta.items() if aid in live}
        reported = {aid: when for aid, when in reported.items() if now - when < NOTE_MAX_AGE}
        blocks = {aid: count for aid, count in blocks.items() if aid in live or aid in waits}
        fresh = [row for row in waiting if now - reported.get(row[0], 0) >= REPORT_GAP_MIN * 60
                 and blocks.get(row[0], 0) < MAX_BLOCKS]
        rotate_log()
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(log_path(), "a", encoding="utf-8", newline="\n") as handle:
            handle.write("%s %s %d %s\n" % (stamp, sid[:8], len(live), "; ".join(live.values())[:300]))
            for aid, desc, reason, minutes in fresh:
                handle.write("%s %s WAITING %s %s %s %d\n" % (stamp, sid[:8], aid, desc[:120], reason, minutes))
        if fresh:
            sys.stdout.write(json.dumps({"decision": "block", "reason": " | ".join(
                "Subagent %s (%s) has waited %d min (%s): TaskStop it, or say in one line why it must keep waiting."
                % (desc[:120], aid, minutes, reason) for aid, desc, reason, minutes in fresh) + HOUSE_RULE}))
            sys.stdout.flush()
        # The state is saved last: an agent counts as reported only once its row is written and the refusal printed.
        for row in fresh:
            reported[row[0]] = now
            blocks[row[0]] = blocks.get(row[0], 0) + 1
        with open(state_path, "w", encoding="utf-8") as handle:
            json.dump({"offset": offset, "head": head, "live": live, "pending": [], "meta": meta,
                       "reported": reported, "bg": waits, "blocks": blocks}, handle)
        prune_state()
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
