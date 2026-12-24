"""inflight.py: Stop hook. At every turn end it logs the live Agent-tool subagents of the session into
~/.claude/hooks/inflight.log, with no tokens, and it refuses the turn end when one of them only waits (the
waiting watch, below). Every error passes: exit 0 on every path, nothing printed.

The session that runs the agents writes no count and no status row: a hook logs what is in flight, and
whoever reads the fleet reads the log. A number typed from memory is the one number nobody can check.

State per session in hooks/inflight-state/<session_id>.json: the byte offset already read, a digest of the file's
head (a rewrite in place resets the state) and the live set, so a turn end reads only the new bytes of its transcript.
Same rules as scripts/agents-in-flight.py: a spawn is a tool result with status async_launched (agentId,
description); an end is a task-notification with a terminal status, or a TaskStop result naming the id; an end
already queued for delivery counts as an end at the turn end. Three things more, which that script does not read: a
TaskStop that answers there is no task with the id is an end; an agent that SendMessage resumes is live again from
that moment, and an end from before it no longer counts; and a notification counts only where the harness itself
wrote it, never where a command printed it or a report quotes it. State files untouched for seven days are pruned.

Waiting watch: an agent that only waits holds a context open and pays for it, and nothing in the parent session
shows it. A live agent older than WAIT_MIN minutes is read from the tail of its own transcript and counts as
waiting when it ends in a run of three or more tool calls that only wait or poll and the first of that run is older
than WAIT_MIN, or when its newest entry is older than WAIT_MIN with no tool call still running. The run is measured
whole because an agent sends its polls in bursts, three in one message and the next three when those return, and
the last three are then always young. A read of an exit, log or pid file or of the process list between two waits
belongs to the waiting and does not break the run; any other call does. A wait command that also writes, builds or
launches is work: the run starts at it, unless it repeats the wait before it, numbers aside, which is how a script
polls. A resumed agent waits from its resume on. An agent whose task-notification says it waits on its own
background work or on a shell counts too, live or not, once that notification is WAIT_MIN old, and until a later one
with a terminal status, a TaskStop or a resume ends that wait. An agent whose transcript has been silent for more
than a day died with no end record and is not named. A waiting agent gets one WAITING row in the log, which
agents-in-flight.py skips, and the turn end is refused with {"decision": "block", "reason": ...}, at most once per
REPORT_GAP_MIN minutes and MAX_BLOCKS times per agent. A Stop that is a refusal's own continuation
(stop_hook_active) passes, so it never loops. The other two Stop hooks, idle-floor.py and idle-guard.py, refuse for
the opposite case, no agent or no waker in flight, and each hook keeps its own state. CLAUDE_INFLIGHT_WAIT_MIN sets
WAIT_MIN (default 15); 0 turns the watch off, not the log.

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
NOTICE = "<task-notification>"
TASK_RE = re.compile(r"<task-id>([0-9a-f]+)</task-id>")
STATUS_RE = re.compile(r"<status>(\w+)</status>")
REMINDER_RE = re.compile(  # the notice in a reminder that closes a tool result
    r"(?:^|\n)<system-reminder>(?:(?!</?system-reminder>).)*?"
    r"(<task-notification>(?:(?!</?system-reminder>).)*)</system-reminder>\s*$", re.S)
STOP_RE = re.compile(r'\s*(?:\{"message":\s*")?Successfully stopped task: ([0-9a-f]{12,})')
UNKNOWN_RE = re.compile(r"\s*(?:<tool_use_error>)?No task found with ID: ([0-9a-f]{12,})")
MARKS = ('"async_launched"', '"resumedAgentId"', NOTICE, "Successfully stopped task", "No task found with ID")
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
SORT_OUT = r"sort\s(?:[^;|&\n]*\s)?[\"']?-(?:[a-zA-Z]*o|-o)"  # sort -o writes a file
FILTER_WORD_RE = re.compile(
    r"(?!" + SORT_OUT + r")(?:tail|head|wc|grep|cut|tr|sort|Select-Object|Select-String)(?=\s|$)", re.I)
STATUS_FILE_RE = re.compile(r"\.(?:exit|log|pid)\d*(?!\w)", re.I)
SUBSHELL_RE = re.compile(r"\$\(([^()]*)\)")
QUIET_RE = re.compile(r"\d?>\s*(?:/dev/null|\$null|&\d)")
# What a wait command does beside waiting: it writes, builds, runs a tool, or runs a script. A script asked for its
# --status only reads, one with wait, poll or watch in its name is the wait itself, and curl -o /dev/null only looks.
WORK_RE = re.compile(
    r">|\bdetach\.ps1|" + CMD_POS + r"(?:(?:timeout\s+\S+|nohup|setsid|&|\w+=\S*)\s+)*(?:"
    r"(?:rm|mv|cp|tee|Set-Content|Add-Content|Out-File|Tee-Object|Remove-Item|Move-Item|Copy-Item|Start-Process"
    r"|mkdir|make|cargo|dotnet|npm|npx|\S*gradlew?)(?=\s|$)"
    r"|(?:[\"'][^\"'\n]*[\\/]|\S*[\\/])?(?:mvnw?|blender|ffmpeg)(?:\.exe)?(?=[\"']?(?:\s|$))"
    r"|(?:(?:python|py)[\d.]*(?:\.exe)?\s+(?:-\S+\s+)+)?(?:pytest(?=\s|$)|pip3?\s+install\b)"
    r"|go\s+(?:build|install|run|test)(?=\s|$)"
    r"|curl\s(?:[^;|&\n]*\s)?-(?:[a-zA-Z]*o|-output(?=[\s=]))(?!\s*/dev/null)"
    r"|" + SORT_OUT + r"|(?:sed|perl)\s(?:[^;|&\n]*\s)?-(?:[a-zA-Z]*i|-in-place)"
    r"|git\s(?:[^;|&\n]*\s)?(?:add|commit|push|pull|fetch|merge|rebase|reset|checkout|switch|restore|stash|tag"
    r"|cherry-pick|worktree)(?=\s|$)"
    r"|(?:(?:python|py|node|bash|sh|powershell|pwsh)[\d.]*(?:\.exe)?\s(?:[^;|&\n]*?[\s\"'])?)?"
    r"(?:[^\s;|&]*[\\/])?(?![\w.-]*(?:wait|poll|watch))[^\s;|&\\/]+\.(?:py|sh|ps1|js|mjs|bat|cmd)(?![\w.])"
    r"(?![^;|&\n]*\s--status\b))", re.I)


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
            if name.endswith((".json", ".tmp")) and os.path.getmtime(full) < limit:
                os.remove(full)
    except Exception:
        pass


def parse_ts(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def flat_quotes(text):
    """The text with the separators and the shell's own words inside its quotes taken out: they are data there."""
    return QUOTED_RE.sub(
        lambda quoted: re.sub(r"[;&|<>(){}\n]|\b(?:do|then|else)\b", "_", quoted.group()), text)


def does_work(command):
    """True for a wait command that also writes, builds or launches."""
    return bool(WORK_RE.search(QUIET_RE.sub("", flat_quotes(command))))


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
        text = QUIET_RE.sub("", flat_quotes(text))  # an output thrown away writes nothing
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
    the run nor count in it. A wait that also works is the first of the run, unless it repeats the wait before it,
    numbers aside."""
    waits = []  # newest first
    for name, data, stamp in reversed(calls):
        if name in ("Bash", "PowerShell") and is_wait_command(data.get("command")):
            waits.append((re.sub(r"\d+", "", data["command"]), does_work(data["command"]), stamp))
        elif not is_status_read(name, data):
            break
    first, count = None, 0
    for at, (text, works, stamp) in enumerate(waits):
        first, count = stamp or first, count + 1
        if works and waits[at + 1:at + 2] and waits[at + 1][0] != text:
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
    """(reason, minutes) when the agent's own transcript says it only waits, else None. What stands before its start,
    or before its resume, is over and is not read. Never raises."""
    try:
        start = entry.get("t0") or 0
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
                        if not stamp or stamp >= start:
                            running = True  # no tool_result is written after it yet
                            calls.append((block.get("name"), block.get("input") or {}, stamp))
            newest = max(newest or os.path.getmtime(path), start)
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


def plain_text(content):
    """The text of a message or of a tool result, whether it is one string or a list of blocks."""
    if isinstance(content, list):
        return "\n".join(str(block.get("text") or "") for block in content if isinstance(block, dict))
    return content if isinstance(content, str) else ""


def harness_notice(record):
    """(agent id, status, says it waits, agent name, delivered as a message) of the task-notification that the harness
    wrote in this record, or None. It writes one as an entry of its queue, as a message of its own, as an attachment
    after a tool result, or in a reminder that closes a tool result and is not in the tool's own output. The same
    words anywhere else are a copy: printed by a command, pasted, or repeated by the request log or a snapshot."""
    kind, message, result = record.get("type"), record.get("message"), record.get("toolUseResult")
    content = message.get("content") if isinstance(message, dict) else None
    origin, note = record.get("origin"), record.get("attachment")
    delivered = kind == "user" and isinstance(origin, dict) and origin.get("kind") == "task-notification"
    text = ""
    if delivered:
        text = plain_text(content)
    elif kind == "queue-operation" and record.get("operation") == "enqueue":
        text = plain_text(record.get("content"))
    elif kind == "attachment" and isinstance(note, dict) and note.get("commandMode") == "task-notification":
        text = plain_text(note.get("prompt"))
    elif kind == "user" and isinstance(content, list) and NOTICE not in json.dumps(result):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                closing = REMINDER_RE.search(plain_text(block.get("content")))
                text = closing.group(1) if closing else text
    if not text.lstrip().startswith(NOTICE):
        return None
    head = re.split(r"</summary>|<result>|<event>", text)[0]  # what follows is the agent's own report
    task, status, name = TASK_RE.search(head), STATUS_RE.search(head), re.search(r'Agent "(.*?)" ', head)
    if not task:
        return None
    return (task.group(1), status.group(1) if status else "", bool(BG_WAIT_RE.search(head)),
            " ".join(name.group(1).split()) if name else "?", delivered)


def gone_tasks(record):
    """Ids that a TaskStop says it stopped, or of which it says that there is no such task. Only the tool's own answer
    counts, never the same words printed by a command."""
    message, result = record.get("message"), record.get("toolUseResult")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list) or (isinstance(result, dict) and "task_id" not in result):
        return set()
    found = [(UNKNOWN_RE if block.get("is_error") else STOP_RE).match(plain_text(block.get("content")))
             for block in content if isinstance(block, dict) and block.get("type") == "tool_result"]
    return {match.group(1) for match in found if match}


def agent_name(sub):
    """The description the harness keeps beside an agent's transcript."""
    try:
        with open(sub[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as handle:
            return " ".join(str(json.load(handle).get("description") or "?").split())
    except Exception:
        return "?"


def read_record(record, sub_dir, now, live, meta, waits, caps):
    """Moves what one record of the session tells into the live agents, their meta and the waiting notices. caps are
    the two maps that hold how often an agent was named."""
    result = record.get("toolUseResult")
    result = result if isinstance(result, dict) else {}
    launched = result.get("agentId") if result.get("status") == "async_launched" else None
    aid = launched or result.get("resumedAgentId")
    stamp = parse_ts(record.get("timestamp"))
    if aid:
        sub = os.path.join(sub_dir, "agent-" + aid + ".jsonl")
        name = " ".join(str(result.get("description") or "?").split()) if launched else live.get(aid) or agent_name(sub)
        live[aid] = name
        meta[aid] = {"sub": sub, "out": str(result.get("outputFile") or ""), "t0": stamp or now}
        for held in (waits,) + caps:
            held.pop(aid, None)
        return
    for tid in gone_tasks(record):
        for held in (live, waits) + caps:
            held.pop(tid, None)
    notice = harness_notice(record)
    if not notice:
        return
    aid, status, waiting, name, delivered = notice
    if aid in live and stamp and stamp < ((meta.get(aid) or {}).get("t0") or 0):
        return  # it tells of the time before the resume
    if status in END_STATES:
        live.pop(aid, None)
        if not waiting:
            waits.pop(aid, None)
    if waiting and delivered:
        waits.setdefault(aid, {"t": stamp or now, "d": name})


def save_state(path, state):
    """Writes the state beside its place and renames it in one step: a run that is cut leaves the last whole state."""
    draft = "%s.%d.tmp" % (path, os.getpid())
    try:
        with open(draft, "w", encoding="utf-8") as handle:
            json.dump(state, handle)
        for tries in range(5):
            try:
                os.replace(draft, path)
                break
            except PermissionError:  # another program holds the old file open for a moment
                if tries == 4:
                    raise
                time.sleep(0.05)
    finally:
        if os.path.isfile(draft):
            os.remove(draft)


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
        offset = int(state.get("offset") or 0)
        meta = dict(state.get("meta") or {})  # per live agent: its transcript, its output file and its start
        waits = dict(state.get("bg") or {})  # agents whose notification says they wait on their own work
        reported = dict(state.get("reported") or {})
        blocks = dict(state.get("blocks") or {})
        now = time.time()
        wait = wait_minutes()
        sub_dir = os.path.join(os.path.dirname(path), sid, "subagents")
        head = head_digest(path)
        again = os.path.getsize(path) < offset or state.get("head") != head  # truncated or rewritten in place
        if again:
            live, offset, meta, waits = {}, 0, {}, {}
        named = dict(reported), dict(blocks)
        offset, text = read_new(path, offset)
        for line in text.split("\n"):
            if line.startswith('{"type":"api-request') or not any(mark in line for mark in MARKS):
                continue  # the request log repeats old records and tells nothing new
            try:
                read_record(json.loads(line), sub_dir, now, live, meta, waits, (reported, blocks))
            except Exception:
                continue  # one record that cannot be read never hides the others
        # Read once more, an old start or stop cleared the caps: an agent named since its last start keeps them.
        for aid in set(live) | set(waits) if again else ():
            if named[0].get(aid, 0) > (meta.get(aid) or {}).get("t0", 0):
                reported[aid], blocks[aid] = named[0][aid], named[1].get(aid, 0)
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
        save_state(state_path, {"offset": offset, "head": head, "live": live, "pending": [], "meta": meta,
                                "reported": reported, "bg": waits, "blocks": blocks})
        prune_state()
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
