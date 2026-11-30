"""PostToolUse hook for the Monitor tool: when a main session arms a Monitor, tell it in the same turn that each line
the Monitor prints is a wake, and that a status stream is cheaper filtered to the lines that need an action.

Why. Each stdout line of a Monitor is a task notification, and each notification is a wake: a turn that re-reads
the session's whole context. A Monitor that prints every new line of a status log wakes its session once per line,
and most of those turns are answered with text alone, while the one line that needed work (a red step, a refusal)
is among them. Filtered to the lines to act on and the last line, the same Monitor wakes the session only when
there is something to do.

The command is not read. A static parse of a shell command cannot tell a status stream from a red filter, and a
false notice would tell a session to stop a Monitor it needs. So every Monitor a main session arms gets the same
conditional notice, and the session, which knows what its command prints, decides. The notice says to arm the new
Monitor first and then stop this one, so a red written between a stop and a re-arm is never lost.

- Subagents get nothing: the advice would cost them a turn, and wait-warm.py denies a subagent's Monitor before it
  runs. A subagent's payload carries agent_id, or a transcript_path inside a `subagents` folder; the test is the one
  of wait-warm.py and guard-background.py. A main session started with `--agent` carries agent_type alone and gets
  the notice like any main session.
- It never denies and never blocks: the only output is hookSpecificOutput with hookEventName and additionalContext.
- Any internal failure exits 0 without output. Each notice is one line in monitor-guard.log beside this file
  (MONITOR_GUARD_LOG moves it); a log write that fails is ignored and the notice still goes out.
  MONITOR_GUARD_OFF=1 turns the hook off.
"""
import datetime as dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.environ.get("MONITOR_GUARD_LOG") or os.path.join(HERE, "monitor-guard.log")

NOTICE = ("Each line this Monitor prints wakes this session for a turn that re-reads its whole context (about 200k "
          "tokens in a long session). "
          "If its lines are mostly status, re-arm it to print only the lines to act on (a red, fail, stop or refusal) "
          "and the last line, then stop this one once the new one is armed.")


def is_subagent(data):
    """agent_id in the payload, or a transcript under /subagents/ (as wait-warm.py reads it). Never agent_type alone:
    the hooks reference (https://code.claude.com/docs/en/hooks, Common input fields) sends agent_type also to a main
    session started with `claude --agent <name>`, while agent_id is the "Unique identifier for the subagent or
    in-process teammate the hook fires in"."""
    transcript = str(data.get("transcript_path") or "").replace("\\", "/")
    return bool(data.get("agent_id")) or "/subagents/" in transcript


def log(data):
    try:
        tool_input = data.get("tool_input") or {}
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write("%s session=%s tool_use=%s desc=%s\n" % (
                dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), str(data.get("session_id") or "?")[:8],
                str(data.get("tool_use_id") or "?")[:40],
                re.sub(r"\s+", " ", str(tool_input.get("description") or ""))[:80]))
    except Exception:
        pass


def main():
    try:
        if os.environ.get("MONITOR_GUARD_OFF") == "1":
            return 0
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        if not isinstance(payload, dict) or payload.get("tool_name") != "Monitor":
            return 0
        if payload.get("hook_event_name") not in (None, "PostToolUse"):
            return 0
        if not isinstance(payload.get("tool_input"), dict) or is_subagent(payload):
            return 0
        text = json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": NOTICE}})
    except Exception:
        return 0
    sys.stdout.write(text)
    sys.stdout.flush()
    log(payload)
    return 0


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        pass
    sys.exit(0)
