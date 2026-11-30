"""PreToolUse hook (Bash, PowerShell, Monitor): deny a subagent a wait loop sent with a timeout over 170 s, and deny
a subagent any Monitor.

Why. A subagent's prompt cache lives 5 minutes, and the harness moves any subagent call that runs past 180 s to the
background, whatever timeout the call asked for. A subagent that waits in one long call therefore either re-writes
its whole context on the next turn or, once the call is backgrounded and it stops, sits listed as "waiting on its
own background work" and wakes the session that launched it, sometimes for hours on work that never ends. A
Monitor does the same: a subagent that waits on one ends its turn, and each such stop wakes its parent. The cure is
a bounded foreground poll (a loop of at most 150 s in a call with a timeout of at most 170000 ms), repeated until
the condition holds, and a detached start (a log and an exit file) for work that must run longer. The deny reasons
say both, so the agent's next call is the right one.

What is a wait. Only a sleep inside a loop body: a shell for, while or until loop whose body sleeps (or runs
Windows `timeout /t`), a PowerShell while, for, foreach, until, ForEach-Object or do loop around Start-Sleep, or a
Python while or for loop around time.sleep or asyncio.sleep. A bare sleep( is left out, since inline node scripts
call their own sleep( inside work loops. The Python test is textual, so prose holding "while" or "for" and a colon
on one line, followed later by a time.sleep( call, is denied too; that over-deny is safe and its retry is cheap.
Heredoc bodies are dropped before matching, so a note or a script written to a file is not a wait. The 170 s test
is on the tool timeout (none sent means the tool default, 120 s, which passes), so a short loop sent with a long
timeout is also denied; that over-deny is safe too. The loop patterns are the ones of guard-background.py, and a
test holds the two hooks to the same text.

Work that sleeps between its own steps is not a wait: a loop that names a pass word passes. The default words are
adb, gradlew, gradle, ffmpeg, scrcpy and lock.d (a lock folder such as build.lock.d that a loop takes in turns), in
any case, each matched as the hook this one generalizes matched it, so a loop that passed there passes here
(DEFAULT_PASS_RE): adb and gradle as whole words, gradlew, ffmpeg and scrcpy anywhere, even inside a longer word
(`gradlewrapper`, `ffmpeg_cmd`, `xscrcpy`), and lock.d at the end of any word (`foolock.d`, `x.lock.d/owner`) but
not before a letter (`lock.dir`).
A project adds its own words in wait-warm.json in the kit home: {"pass": ["device_lock", "make"]}. Those are matched
as whole words only (no letter, digit or underscore on either side), so `make` passes `make -C x` and not
`automake`. The file adds to the defaults and never replaces them. A file that does not read (not JSON, not an
object, "pass" not a list of non-empty strings, or any other key) leaves the defaults alone in force, and the deny
reason and the log line say so; it never turns the hook off.

What is not this hook's. A run_in_background call belongs to guard-background.py, which denies it to a subagent
unless it starts a local server; this hook lets every background call through untouched, so no call is denied
twice. A main session is never touched: its cache lives longer and nothing backgrounds its calls (monitor-guard.py
advises it after a Monitor instead).

A subagent is a payload with a non-empty agent_id, or a transcript_path inside a `subagents` folder. agent_type alone
is not one: the hooks reference (https://code.claude.com/docs/en/hooks, Common input fields) gives agent_id as the
"Unique identifier for the subagent or in-process teammate the hook fires in" and says agent_type is "Present when
the session uses `--agent` or the hook fires inside a subagent", so a main session started with `claude --agent
<name>` carries agent_type and no agent_id, and it keeps its long waits and its Monitor.

Settings and log. The kit home is WAIT_WARM_HOME, else the folder above the one holding this file (~/.claude for a
default install). A file named wait-warm.off there, whatever it holds, turns the hook off at once; WAIT_WARM_OFF=1 in
the environment does the same for a session started with it. One line per deny in wait-warm.log beside this file
(WAIT_WARM_LOG moves it): time, session, agent type, tool and the timeout in ms (- for a Monitor), with " config=error"
added when wait-warm.json did not read. A log that cannot be written never stops the deny. Any other error exits 0
with no output, so the hook never blocks by accident.
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_MS = 170000
# The match of the hook this one generalizes, word for word, less one machine's own lock tool: adb and gradle
# whole, gradlew, ffmpeg and scrcpy anywhere, lock.d open on the left. The docstring and
# docs/CONTEXT-ECONOMICS.md name these six words, and a test holds them equal to what this pattern matches.
DEFAULT_PASS_RE = r"\badb\b|gradlew|\bgradle\b|ffmpeg|scrcpy|lock\.d\b"
CONFIG_NAME, OFF_NAME = "wait-warm.json", "wait-warm.off"
BASH_LOOP_RE = re.compile(
    r"\b(?:for|while|until)\b[\s\S]{0,400}?\bdo\b[\s\S]{0,2000}?(?:\bsleep\b|\btimeout\s+/t\b)", re.IGNORECASE)
PS_LOOP_RE = re.compile(
    r"\b(?:while|for|foreach|until)\s*\([\s\S]{0,400}?\)\s*\{[\s\S]{0,2000}?\bStart-Sleep\b"
    r"|\bForEach-Object\s*\{[\s\S]{0,2000}?\bStart-Sleep\b"
    r"|\bdo\s*\{[\s\S]{0,2000}?\bStart-Sleep\b", re.IGNORECASE)
PY_LOOP_RE = re.compile(r"\b(?:while|for)\b[^\n]{0,400}?:[\s\S]{0,2000}?\b(?:time|asyncio)\.sleep\s*\(")
HEREDOC_RE = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n[\s\S]*?^\s*\2\s*$", re.MULTILINE)
# The detached start each reason names, by the system the hook runs on. scripts/gate-detach.ps1 is Windows only (it
# starts Git for Windows' bash.exe); macOS and Linux get the plain POSIX form, which the kit ships no script for.
DETACH_EXAMPLE_WINDOWS = ("the kit clone's scripts/gate-detach.ps1 -Command '<bash command>; echo $? > <exit file>' "
                          "-Log <log>")
DETACH_EXAMPLE_POSIX = "nohup sh -c '<command>; echo $? > <exit file>' > <log> 2>&1 < /dev/null &"
DETACH = (
    "Work that must run longer than 170 s is started detached by a FOREGROUND call that returns at once, with its "
    "output to a log and its exit code to an exit file (for example %s); then poll the exit file the same bounded "
    "way, and only when the job will outlast a few polls, end your turn naming the log and the exit file, so the "
    "session that launched you resumes you once the exit file exists."
)
REASON = (
    "A subagent's prompt cache lives 5 minutes, and the harness moves any subagent call past 180 s to the background "
    "whatever its timeout, which wakes the session that launched you when you stop. Re-issue this wait with timeout "
    "at most 170000 and a loop of at most 150 s (for example 15 iterations of sleep 10), then poll again with the "
    "same bound until the condition holds. Use the full 150 s in each call, since each poll is one turn. "
)
MONITOR_REASON = (
    "A subagent may not use Monitor: a subagent that waits on a Monitor ends its turn, and each such stop wakes the "
    "session that launched you for a full turn. Wait in the foreground instead: poll the exit or log file with a "
    "bounded until-loop in a Bash call with timeout at most 170000 and a loop of at most 150 s, for example: n=0; "
    "until [ -f <exit file> ] || [ $n -ge 15 ]; do sleep 10; n=$((n+1)); done; cat <exit file>. Then poll again "
    "with the same bound until the condition holds. "
)


def detach(platform=sys.platform):
    """The detached-start sentence for this system: gate-detach.ps1 on Windows, nohup on macOS and Linux."""
    return DETACH % (DETACH_EXAMPLE_WINDOWS if platform.startswith("win") else DETACH_EXAMPLE_POSIX)


def kit_home():
    return os.environ.get("WAIT_WARM_HOME") or os.path.dirname(HERE)


def pass_words(home):
    """(the words wait-warm.json adds, the config error or ""); the defaults are DEFAULT_PASS_RE's, always."""
    path = os.path.join(home, CONFIG_NAME)
    if not os.path.isfile(path):
        return (), ""
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
        unknown = sorted(key for key in data if key != "pass")
        if unknown:
            raise ValueError('unknown key "%s"' % unknown[0])
        extra = data.get("pass", [])
        if not isinstance(extra, list) or not all(isinstance(word, str) and word.strip() for word in extra):
            raise ValueError('"pass" is not a list of non-empty strings')
        return tuple(word.strip() for word in extra), ""
    except Exception as exc:
        return (), "%s did not read (%s); only the default pass words applied." % (CONFIG_NAME, exc)


def pass_re(extra=()):
    """The defaults as DEFAULT_PASS_RE matches them, then each added word as a whole word."""
    pattern = DEFAULT_PASS_RE
    if extra:
        pattern += r"|(?<![A-Za-z0-9_])(?:%s)(?![A-Za-z0-9_])" % "|".join(re.escape(word) for word in extra)
    return re.compile(pattern, re.IGNORECASE)


def is_wait(command, extra=()):
    """True when the command holds a shell, PowerShell or Python sleep loop, outside a heredoc, naming no pass word."""
    command = HEREDOC_RE.sub("<<HEREDOC", str(command or ""))
    if pass_re(extra).search(command):
        return False
    return bool(BASH_LOOP_RE.search(command) or PS_LOOP_RE.search(command) or PY_LOOP_RE.search(command))


def is_subagent(data):
    """agent_id, or a transcript under /subagents/; never agent_type alone, which a `--agent` main session carries
    (https://code.claude.com/docs/en/hooks, Common input fields)."""
    transcript = str(data.get("transcript_path") or "").replace("\\", "/")
    return bool(data.get("agent_id")) or "/subagents/" in transcript


def log_deny(data, timeout, config_error):
    path = os.environ.get("WAIT_WARM_LOG") or os.path.join(HERE, "wait-warm.log")
    line = "%s session=%s agent_type=%s tool=%s timeout=%s%s\n" % (
        time.strftime("%Y-%m-%d %H:%M:%S"), data.get("session_id") or "?", data.get("agent_type") or "?",
        data.get("tool_name"), timeout, " config=error" if config_error else "")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line)


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def decide(data):
    """(the deny output, the log timeout field, the config error), or None to let the call pass."""
    if not isinstance(data, dict) or data.get("tool_name") not in ("Bash", "PowerShell", "Monitor"):
        return None
    if not is_subagent(data):
        return None
    home = kit_home()
    if os.path.exists(os.path.join(home, OFF_NAME)):
        return None
    if data.get("tool_name") == "Monitor":
        return deny(MONITOR_REASON + detach()), "-", ""   # whatever its input, a missing or null one included
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    if tool_input.get("run_in_background"):
        return None                     # guard-background.py's rule, never denied twice
    timeout = tool_input.get("timeout")
    if timeout is None or float(timeout) <= MAX_MS:
        return None
    extra, config_error = pass_words(home)
    if not is_wait(tool_input.get("command"), extra):
        return None
    reason = REASON + detach() + (" Note: " + config_error if config_error else "")
    return deny(reason), int(float(timeout)), config_error


def main():
    try:
        if os.environ.get("WAIT_WARM_OFF") == "1":
            return 0
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace") or "{}")
        decided = decide(data)
        if decided is None:
            return 0
        out, timeout, config_error = decided
        try:
            log_deny(data, timeout, config_error)
        except Exception:
            pass
        sys.stdout.write(json.dumps(out))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
