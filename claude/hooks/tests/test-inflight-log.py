"""Tests for claude/hooks/inflight.py (the Stop hook that logs the live subagents of a turn and
refuses a turn end while one of them only waits) and for scripts/agents-in-flight.py, which reads
what it wrote.

    python claude/hooks/tests/test-inflight-log.py

The hook runs the way the harness runs it: a subprocess with the payload JSON on stdin, against a
transcript fixture this file writes into a temporary folder. CLAUDE_INFLIGHT_LOG and
CLAUDE_INFLIGHT_STATE_DIR point into that folder, so the log and the state files the live sessions
read are never touched. No network, no real transcript, no home directory.

The transcript records are written the way the harness writes them, with no space after the colon:
the hook looks for the literal '"type":"user"' before it parses a line, which is what keeps a hook
that runs at every turn end from parsing megabytes of tool output.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(HOOKS))
HOOK = os.path.join(HOOKS, "inflight.py")
READER = os.path.join(ROOT, "scripts", "agents-in-flight.py")
BURSTS = os.path.join(HERE, "fixtures", "inflight-poll-bursts.jsonl")

AGENT_ID = "a1b2c3d4e5f6"
DESCRIPTION = "Lane w99 implement"


def compact(record):
    return json.dumps(record, separators=(",", ":")) + "\n"


def launch_line():
    return compact({
        "type": "user",
        "timestamp": "2026-09-18T10:00:00.000Z",
        "toolUseResult": {"status": "async_launched", "agentId": AGENT_ID, "description": DESCRIPTION},
        "message": {"content": [{"type": "tool_result", "content": "launched"}]},
    })


def completion_line():
    text = "<task-notification><task-id>%s</task-id><status>completed</status></task-notification>" % AGENT_ID
    return compact({
        "type": "user",
        "timestamp": "2026-09-18T10:05:00.000Z",
        "origin": {"kind": "task-notification"},
        "message": {"content": [{"type": "text", "text": text}]},
    })


class InflightLogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="inflight-")
        self.transcript = os.path.join(self.tmp, "session.jsonl")
        self.log = os.path.join(self.tmp, "inflight.log")
        self.state = os.path.join(self.tmp, "state")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def append(self, line):
        with open(self.transcript, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)

    def run_hook(self, session="deadbeef1234"):
        env = os.environ.copy()
        env["CLAUDE_INFLIGHT_LOG"] = self.log
        env["CLAUDE_INFLIGHT_STATE_DIR"] = self.state
        payload = json.dumps({"session_id": session, "transcript_path": self.transcript}).encode("utf-8")
        done = subprocess.run(
            [sys.executable, HOOK], input=payload, capture_output=True, env=env, cwd=self.tmp, timeout=60,
        )
        self.assertEqual(done.returncode, 0, "a Stop hook never fails a turn: %r" % done.stderr[-300:])
        return done

    def log_lines(self):
        with open(self.log, encoding="utf-8") as handle:
            return [line.rstrip("\n") for line in handle if line.strip()]

    def counts(self):
        return [int(line.split(" ", 4)[3]) for line in self.log_lines()]

    def test_one_launch_then_its_completion_logs_one_then_zero(self):
        self.append(launch_line())
        self.run_hook()
        self.assertEqual(self.counts(), [1], self.log_lines())
        self.assertIn(DESCRIPTION, self.log_lines()[0])
        self.append(completion_line())
        self.run_hook()
        self.assertEqual(self.counts(), [1, 0], self.log_lines())

    def test_the_state_file_keeps_the_offset_so_a_turn_reads_only_new_bytes(self):
        self.append(launch_line())
        self.run_hook()
        state_file = os.path.join(self.state, "deadbeef1234.json")
        with open(state_file, encoding="utf-8") as handle:
            state = json.load(handle)
        self.assertEqual(state["offset"], os.path.getsize(self.transcript), state)
        self.assertEqual(list(state["live"]), [AGENT_ID], state)
        # A second turn with nothing new keeps the count: the live set lives in the state file.
        self.run_hook()
        self.assertEqual(self.counts(), [1, 1], self.log_lines())

    def test_a_transcript_rewritten_in_place_resets_the_state(self):
        self.append(launch_line())
        self.run_hook()
        with open(self.transcript, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(compact({"type": "user", "message": {"content": "a fresh file"}}))
        self.run_hook()
        self.assertEqual(self.counts(), [1, 0], self.log_lines())

    def test_a_blocked_turn_and_a_missing_transcript_log_nothing(self):
        self.append(launch_line())
        env = os.environ.copy()
        env["CLAUDE_INFLIGHT_LOG"] = self.log
        env["CLAUDE_INFLIGHT_STATE_DIR"] = self.state
        for payload in (
            {"session_id": "deadbeef1234", "transcript_path": self.transcript, "stop_hook_active": True},
            {"session_id": "deadbeef1234", "transcript_path": os.path.join(self.tmp, "gone.jsonl")},
            {},
        ):
            done = subprocess.run(
                [sys.executable, HOOK], input=json.dumps(payload).encode("utf-8"),
                capture_output=True, env=env, cwd=self.tmp, timeout=60,
            )
            self.assertEqual(done.returncode, 0, done.stderr[-300:])
        self.assertFalse(os.path.isfile(self.log), "nothing was logged")

    def test_the_reader_reports_the_same_counts_from_the_transcript(self):
        self.append(launch_line())
        out = self.read(["--transcript", self.transcript])
        self.assertIn("agents in flight: 1", out)
        self.assertIn(DESCRIPTION, out)
        self.append(completion_line())
        out = self.read(["--transcript", self.transcript])
        self.assertIn("agents in flight: 0", out)

    def test_the_reader_reads_the_hook_log(self):
        self.append(launch_line())
        self.run_hook()
        self.append(completion_line())
        self.run_hook()
        out = self.read(["--log", "--log-file", self.log, "--session", "deadbeef"])
        self.assertIn("2 entries", out)
        self.assertIn("live=0", out)

    def read(self, args):
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        done = subprocess.run(
            [sys.executable, READER] + args, capture_output=True, env=env, cwd=self.tmp, timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-400:])
        return done.stdout.decode("utf-8", "replace")


SESSION = "11111111-2222-3333-4444-555555555555"
WAITING_ID = "a0123456789abcdef"
POLL = "until [ -f /work/hold.exit ]; do sleep 30; done; cat /work/hold.exit"
OWN_WORK = "is waiting on its own background work"


def iso(minutes_ago):
    stamp = datetime.fromtimestamp(time.time() - minutes_ago * 60, timezone.utc)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def tool_result(minutes_ago, content="ok"):
    return {"type": "user", "timestamp": iso(minutes_ago),
            "message": {"content": [{"type": "tool_result", "content": content}]}}


def tool_call(command, minutes_ago, name="Bash"):
    data = {"command": command} if name in ("Bash", "PowerShell") else {"file_path": "x", "content": "y"}
    return {"type": "assistant", "timestamp": iso(minutes_ago),
            "message": {"content": [{"type": "tool_use", "name": name, "input": data}]}}


def notification(minutes_ago, says, origin=True):
    text = ("<task-notification>\n<task-id>%s</task-id>\n<status>completed</status>\n"
            "<summary>Agent \"poller\" %s</summary>\n</task-notification>" % (WAITING_ID, says))
    record = {"type": "user", "timestamp": iso(minutes_ago), "message": {"role": "user", "content": text}}
    if origin:
        record["origin"] = {"kind": "task-notification"}
    return record


class WaitingWatchCase(unittest.TestCase):
    """The parent transcript is <tmp>/<session>.jsonl and the agent's own is
    <tmp>/<session>/subagents/agent-<id>.jsonl, the layout the harness writes."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="inflight-wait-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.log = os.path.join(self.tmp, "inflight.log")
        self.state = os.path.join(self.tmp, "state")
        self.state_file = os.path.join(self.state, SESSION + ".json")
        self.parent = os.path.join(self.tmp, SESSION + ".jsonl")
        self.subagents = os.path.join(self.tmp, SESSION, "subagents")
        os.makedirs(self.subagents)

    def again(self):
        """A clean parent, agent and state for the next case of a loop."""
        shutil.rmtree(self.state, ignore_errors=True)
        for path in (self.parent, self.log, os.path.join(self.subagents, "agent-" + WAITING_ID + ".jsonl")):
            if os.path.exists(path):
                os.remove(path)

    def append(self, path, records):
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            for record in records:
                handle.write(compact(record))

    def spawn(self, minutes_ago=40, output=""):
        self.append(self.parent, [{"type": "user", "timestamp": iso(minutes_ago), "toolUseResult": {
            "status": "async_launched", "agentId": WAITING_ID, "description": "poller", "outputFile": output}}])

    def agent(self, records):
        self.append(os.path.join(self.subagents, "agent-" + WAITING_ID + ".jsonl"), records)

    def stop(self, active=False, **extra):
        env = dict(os.environ, CLAUDE_INFLIGHT_LOG=self.log, CLAUDE_INFLIGHT_STATE_DIR=self.state)
        env.pop("CLAUDE_INFLIGHT_WAIT_MIN", None)
        env.update(extra)
        payload = {"session_id": SESSION, "transcript_path": self.parent, "stop_hook_active": active}
        done = subprocess.run([sys.executable, HOOK], input=json.dumps(payload).encode("utf-8"),
                              capture_output=True, env=env, cwd=self.tmp, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-300:])
        out = done.stdout.decode("utf-8").strip()
        return json.loads(out) if out else None

    def blocked(self, **extra):
        out = self.stop(**extra)
        self.assertIsNotNone(out, "the turn end was not refused; log: " + self.log_text())
        self.assertEqual("block", out["decision"])
        return out["reason"]

    def log_text(self):
        if not os.path.isfile(self.log):
            return ""
        with open(self.log, encoding="utf-8") as handle:
            return handle.read()

    def read_state(self):
        with open(self.state_file, encoding="utf-8") as handle:
            return json.load(handle)

    def write_state(self, state):
        with open(self.state_file, "w", encoding="utf-8") as handle:
            json.dump(state, handle)


class WaitingWatchTest(WaitingWatchCase):
    def test_a_polling_agent_is_refused_once_and_logged(self):
        self.spawn()
        self.agent([tool_call(POLL, 20), tool_call("sleep 120; ls hold.exit", 18),
                    tool_call("Start-Sleep 60; Test-Path a.exit", 1, "PowerShell")])
        reason = self.blocked()
        self.assertIn("Subagent poller (%s) has waited 20 min (last 3 calls only wait or poll)" % WAITING_ID, reason)
        self.assertIn("TaskStop it, or say in one line why it must keep waiting", reason)
        self.assertIn("11111111 WAITING %s poller last 3 calls only wait or poll 20\n" % WAITING_ID, self.log_text())
        self.assertIsNone(self.stop(), "reported already: not again inside 30 minutes")
        self.assertEqual(1, self.log_text().count("WAITING"))

    def test_a_working_agent_passes(self):
        self.spawn()
        self.agent([tool_call(POLL, 25), tool_call("x", 20, "Write"), tool_call("sleep 30", 1)])
        self.assertIsNone(self.stop())
        self.assertNotIn("WAITING", self.log_text())

    def test_a_young_agent_is_not_read(self):
        self.spawn(minutes_ago=5)
        self.agent([tool_call("sleep 30", 20)] * 3)
        self.assertIsNone(self.stop())

    def test_an_idle_transcript_is_refused(self):
        self.spawn()
        self.agent([tool_call("python build.py", 25), tool_call("ls", 24), tool_result(23)])
        self.assertIn("has waited 23 min (idle transcript)", self.blocked())

    def test_an_agent_silent_for_more_than_a_day_is_not_named(self):
        # It died with no end record: idle, or with its last calls still the polls, there is nothing to stop.
        self.spawn(minutes_ago=4000)
        self.agent([tool_call("python build.py", 3991), tool_result(3990)])
        self.assertIsNone(self.stop())
        self.agent([tool_call(POLL, 3989), tool_call(POLL, 3988), tool_call(POLL, 3987)])
        self.assertIsNone(self.stop())
        self.assertNotIn("WAITING", self.log_text())

    def test_an_agent_idle_for_less_than_a_day_is_still_named(self):
        self.spawn(minutes_ago=1400)
        self.agent([tool_call("python build.py", 1381), tool_result(1380)])
        self.assertIn("has waited 1380 min (idle transcript)", self.blocked())

    def test_a_transcript_line_that_is_no_object_does_not_stop_the_log(self):
        self.append(self.parent, [["async_launched"], [{"type": "user"}]])
        self.spawn(minutes_ago=1)
        self.assertIsNone(self.stop())
        self.assertIn(" 11111111 1 poller\n", self.log_text())

    def test_a_foreground_tool_still_running_is_not_idle(self):
        self.spawn()
        self.agent([tool_call("python render.py", 25)])  # no tool_result yet
        self.assertIsNone(self.stop())

    def test_a_long_work_command_under_a_timeout_is_not_polling(self):
        self.spawn()
        work = "timeout 165 python -I -B suite.py " + "x" * 50
        self.agent([tool_call(work, 40), tool_call(work, 30), tool_call(work, 1)])
        self.assertIsNone(self.stop())

    def test_a_quoted_sleep_is_not_a_wait_command(self):
        self.spawn()
        self.agent([tool_call('grep "sleep" run.log', 20),
                    tool_call('python -c "import time; time.sleep(1)"', 19),
                    tool_call('while read f; do [ -f "$f" ] && echo $f; done < list.txt', 18), tool_result(1)])
        self.assertIsNone(self.stop())

    def test_the_polls_are_aged_by_the_first_of_the_three(self):
        self.spawn(minutes_ago=17)
        self.agent([tool_call("x", 16, "Write")] + [tool_call("sleep 60; tail log", ago) for ago in (3, 2, 1)])
        self.assertIsNone(self.stop())

    def test_a_notification_that_waits_on_its_own_work_is_refused(self):
        self.spawn(minutes_ago=60)
        self.agent([tool_call("x", 1, "Write")])
        # The notification's own time (20 minutes ago) is what ages it, not the time it is read.
        self.append(self.parent, [notification(20, OWN_WORK)])
        self.assertIn("has waited 20 min (notification: waiting on its own background work)", self.blocked())
        self.assertIsNone(self.stop())

    def test_the_phrase_in_a_tool_output_registers_nothing(self):
        self.spawn(minutes_ago=60)
        self.agent([tool_call("x", 1, "Write")])
        pasted = notification(20, OWN_WORK, origin=False)
        text = pasted["message"]["content"]
        self.append(self.parent, [pasted, tool_result(20, text),
                                  {"type": "queue-operation", "timestamp": iso(20), "content": text}])
        self.assertIsNone(self.stop())
        self.assertEqual({}, self.read_state()["bg"])

    def test_a_replayed_day_old_notification_is_stale(self):
        self.spawn(minutes_ago=60 * 30)
        self.append(self.parent, [notification(60 * 26, OWN_WORK)])
        self.assertIsNone(self.stop())

    def test_a_stopped_agent_is_never_refused_again(self):
        self.spawn(minutes_ago=60)
        self.append(self.parent, [notification(20, OWN_WORK)])
        self.blocked()
        self.append(self.parent, [tool_result(0, "Successfully stopped task: %s (poller)" % WAITING_ID)])
        self.assertIsNone(self.stop())
        state = self.read_state()
        self.assertEqual(({}, {}, {}), (state["bg"], state["reported"], state["blocks"]))
        self.assertIsNone(self.stop(), "31 minutes later or not, it is gone")

    def test_an_agent_gone_after_a_resume_is_never_refused(self):
        self.spawn()
        self.agent([tool_call("python build.py", 25), tool_result(24)])
        self.blocked()
        os.remove(self.parent)  # a resumed session: a new transcript without the spawn
        self.append(self.parent, [{"type": "user", "timestamp": iso(1), "message": {"content": "hello"}}])
        state = self.read_state()
        state["reported"] = {}
        self.write_state(state)
        self.assertIsNone(self.stop())

    def test_one_agent_is_refused_three_times_at_most(self):
        self.spawn()
        self.agent([tool_call("python build.py", 25), tool_result(24)])
        refused = 0
        for _ in range(5):
            refused += bool(self.stop())
            state = self.read_state()
            state["reported"] = {key: value - 31 * 60 for key, value in state["reported"].items()}
            self.write_state(state)
        self.assertEqual(3, refused)

    def test_the_continuation_of_a_refusal_passes(self):
        self.spawn()
        self.agent([tool_call(POLL, 20), tool_call(POLL, 19), tool_call(POLL, 1)])
        self.assertIsNone(self.stop(active=True))
        self.assertEqual("", self.log_text())

    def test_an_agent_with_no_transcript_or_a_broken_one_passes(self):
        self.spawn(output=os.path.join(self.tmp, "nope.output"))
        self.assertIsNone(self.stop())
        self.assertIn(" 1 poller", self.log_text())
        with open(os.path.join(self.subagents, "agent-" + WAITING_ID + ".jsonl"), "wb") as handle:
            handle.write(b"\xff\xfe not json\n{broken\n[1,2]\n")
        self.assertIsNone(self.stop())
        self.assertEqual(2, self.log_text().count(" 1 poller"))

    def test_a_state_file_from_before_the_watch_still_loads(self):
        self.spawn()
        self.agent([tool_call(POLL, 40), tool_call(POLL, 39), tool_call(POLL, 38)])
        self.stop()
        state = self.read_state()
        self.write_state({key: state[key] for key in ("offset", "head", "live", "pending")})
        # No spawn time in the state: the first entry of the agent's own transcript stands in for it.
        self.assertIn("has waited 40 min", self.blocked())

    def test_nothing_counts_as_reported_when_the_log_cannot_be_written(self):
        self.spawn()
        self.agent([tool_call("python build.py", 25), tool_result(24)])
        os.makedirs(self.log)  # the log path is a folder: the write fails
        self.assertIsNone(self.stop())
        os.rmdir(self.log)
        self.blocked()

    def test_the_wait_is_set_by_the_environment_and_zero_turns_it_off(self):
        self.spawn()
        self.agent([tool_call("python build.py", 25), tool_result(24)])
        self.assertIsNone(self.stop(CLAUDE_INFLIGHT_WAIT_MIN="0"))
        self.assertIsNone(self.stop(CLAUDE_INFLIGHT_WAIT_MIN="30"))
        self.assertIn(" 1 poller", self.log_text())
        self.blocked(CLAUDE_INFLIGHT_WAIT_MIN="20")

    def test_the_reader_skips_a_waiting_row(self):
        self.spawn()
        self.agent([tool_call("python build.py", 25), tool_result(24)])
        self.blocked()
        self.assertEqual(2, len(self.log_text().splitlines()))
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        done = subprocess.run([sys.executable, READER, "--log", "--log-file", self.log, "--session", SESSION[:8]],
                              capture_output=True, env=env, cwd=self.tmp, timeout=60)
        out = done.stdout.decode("utf-8", "replace")
        self.assertEqual(0, done.returncode, done.stderr[-400:])
        self.assertIn(": 1 entries", out)
        self.assertIn("live=1 (poller)", out)


def end_notice(says="finished", status="completed"):
    return ("<task-notification>\n<task-id>%s</task-id>\n<status>%s</status>\n<summary>Agent \"poller\" %s"
            "</summary>\n</task-notification>" % (WAITING_ID, status, says))


def reminder(text):
    return "<system-reminder>\n[SYSTEM NOTIFICATION - NOT USER INPUT]\n\n%s\n</system-reminder>" % text


def queued(minutes_ago, text):
    """A notice that lands while the parent works: the harness puts it after a tool result, as an attachment."""
    return {"type": "attachment", "timestamp": iso(minutes_ago), "renderedRole": "system",
            "attachment": {"type": "queued_command", "prompt": text, "commandMode": "task-notification"},
            "rendered": [{"content": reminder(text)}]}


def unknown_task(minutes_ago, is_error=True):
    said = "No task found with ID: %s. Background agents running or waiting: a99999999999999ff (other)" % WAITING_ID
    return {"type": "user", "timestamp": iso(minutes_ago), "toolUseResult": "Error: " + said, "message": {"content": [
        {"type": "tool_result", "is_error": is_error, "content": "<tool_use_error>%s</tool_use_error>" % said}]}}


class InflightWaitBurstTest(WaitingWatchCase):
    """An agent that polls in bursts is aged by its whole run of waits, and an agent that ended is not named."""

    def test_burst_of_polls_is_flagged(self):
        # The real transcript of 2026-12-23, trimmed: three or four poll loops in one message, then eleven minutes of
        # silence, then the next three. The last record of the fixture lands one minute ago.
        with open(BURSTS, encoding="utf-8") as handle:
            records = [json.loads(line) for line in handle]
        stamps = [datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).timestamp()
                  for r in records if "timestamp" in r]
        shift = time.time() - 60 - max(stamps)
        for record in records:
            if "timestamp" in record:
                old = datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).timestamp()
                record["timestamp"] = datetime.fromtimestamp(old + shift, timezone.utc).isoformat()
        self.spawn(minutes_ago=100)
        self.agent(records)
        reason = self.blocked()
        # From the launch and wait at 04:40:25 to the last poll at 05:13:11, and the minute since.
        self.assertIn("Subagent poller (%s) has waited 33 min (last 15 calls only wait or poll)" % WAITING_ID, reason)
        self.assertIn(" WAITING %s poller last 15 calls only wait or poll 33\n" % WAITING_ID, self.log_text())

    def test_the_reason_says_who_waits_instead(self):
        self.spawn()
        self.agent([tool_call(POLL, 20), tool_call(POLL, 19), tool_call(POLL, 1)])
        self.assertIn("the agent writes its state and ends, and a shell of the seat waits for the exit file",
                      self.blocked())

    def test_status_read_does_not_break_the_run(self):
        for read in ('tasklist //FI "PID eq $(cat out/job.pid)" //NH | tail -1', "tail -4 logs/job.log | cut -c1-150",
                     "cd /work/lane; date +%T; cat logs/job.exit2", 'ls -la "logs/job.log" 2>/dev/null; cat a.exit',
                     'grep -cE "PASS|FAIL" logs/job.log && tail -1 logs/job.log'):
            with self.subTest(read=read):
                self.again()
                self.spawn()
                self.agent([tool_call(POLL, 30), tool_call(read, 22), tool_call(POLL, 21), tool_call(read, 12),
                            tool_call(read, 11), tool_call(POLL, 3), tool_call(read, 1)])
                self.assertIn("has waited 30 min (last 3 calls only wait or poll)", self.blocked())
        for name, data in (("PowerShell", {"command": "Get-Content C:/work/job.log -Tail 3"}),
                           ("Read", {"file_path": "C:/work/logs/job.exit"})):
            with self.subTest(tool=name):
                self.again()
                self.spawn()
                read = tool_call("x", 11, name)
                read["message"]["content"][0]["input"] = data
                self.agent([tool_call(POLL, 30), tool_call(POLL, 21), read, tool_call(POLL, 3)])
                self.assertIn("has waited 30 min (last 3 calls only wait or poll)", self.blocked())

    def test_real_work_between_waits_is_not_flagged(self):
        for work in ("python build.py", "cat src/app.py", "cat logs/job.log; python fix.py",
                     "tail -1 job.log > note.txt", "cat job.log | xargs rm", "cp a.log b.log", "echo $(python fix.py job.log)", "ls src",
                     "echo `python fix.py`", "echo $(rm $(cat a.log))",
                     "cat a.log\nrm b.log", "tail -1 job.log" + " " * 600):
            with self.subTest(work=work):
                self.again()
                self.spawn()
                self.agent([tool_call(POLL, 38), tool_call(POLL, 30), tool_call(POLL, 25), tool_call(work, 10),
                            tool_call(POLL, 9), tool_call(POLL, 8), tool_call(POLL, 1)])
                self.assertIsNone(self.stop())
        for name in ("Write", "Edit", "Read"):
            with self.subTest(tool=name):
                self.again()
                self.spawn()
                self.agent([tool_call(POLL, 38), tool_call(POLL, 30), tool_call(POLL, 25), tool_call("x", 10, name),
                            tool_call(POLL, 9), tool_call(POLL, 8), tool_call(POLL, 1)])
                self.assertIsNone(self.stop())

    def test_the_older_names_of_the_log_and_the_state_still_move_them(self):
        self.spawn(minutes_ago=1)
        env = dict(os.environ, INFLIGHT_LOG=self.log, INFLIGHT_STATE_DIR=self.state)
        for name in ("CLAUDE_INFLIGHT_LOG", "CLAUDE_INFLIGHT_STATE_DIR"):
            env.pop(name, None)
        env["USERPROFILE"] = env["HOME"] = self.tmp  # a miss writes here and not into the real log
        payload = json.dumps({"session_id": SESSION, "transcript_path": self.parent}).encode("utf-8")
        subprocess.run([sys.executable, HOOK], input=payload, env=env, cwd=self.tmp, timeout=60, check=True)
        self.assertIn(" 11111111 1 poller\n", self.log_text())
        self.assertEqual([WAITING_ID], list(self.read_state()["live"]))

    def test_two_waits_are_no_run(self):
        # The status reads around them do not count as the third.
        self.spawn()
        self.agent([tool_call("x", 35, "Write"), tool_call("tail -1 job.log", 34), tool_call(POLL, 30),
                    tool_call("tail -1 job.log", 20), tool_call(POLL, 10), tool_call("tail -1 job.log", 1)])
        self.assertIsNone(self.stop())

    def test_end_inside_a_tool_result_record_counts(self):
        ended = {
            "a tool result": tool_result(18, "done\n" + reminder(end_notice())),
            "a tool result in blocks": tool_result(18, [{"type": "text", "text": "done"},
                                                        {"type": "text", "text": reminder(end_notice())}]),
            "an attachment after a tool result": queued(18, end_notice()),
            "a stopped agent": queued(18, end_notice("was stopped by Claude", "killed")),
        }
        for name, record in ended.items():
            with self.subTest(shape=name):
                self.again()
                self.spawn(minutes_ago=60)
                self.append(self.parent, [notification(20, OWN_WORK), tool_result(19), record])
                self.assertIsNone(self.stop())
                state = self.read_state()
                self.assertEqual(({}, {}), (state["live"], state["bg"]))
                self.assertIn(" 11111111 0 \n", self.log_text())

    def test_a_notice_that_ends_nothing_leaves_the_wait(self):
        # A second notice that still says it waits, an older end repeated by the request log, and an end without a
        # terminal status: the agent is named as before.
        blob = {"type": "api-request-blob", "message": {"content": reminder(end_notice())}}
        for name, record in {"waits again": queued(18, end_notice(OWN_WORK)), "a request copy": blob,
                             "still running": queued(18, end_notice("is running", "running"))}.items():
            with self.subTest(notice=name):
                self.again()
                self.spawn(minutes_ago=60)
                self.append(self.parent, [notification(20, OWN_WORK), record])
                self.assertIn("has waited 20 min (notification: waiting on its own background work)", self.blocked())

    def test_taskstop_unknown_id_counts_as_end(self):
        self.spawn(minutes_ago=60)
        self.append(self.parent, [notification(20, OWN_WORK)])
        self.blocked()
        self.append(self.parent, [unknown_task(0)])
        self.assertIsNone(self.stop())
        state = self.read_state()
        self.assertEqual(({}, {}, {}, {}), (state["live"], state["bg"], state["reported"], state["blocks"]))
        # An agent that is live and polls, with no notice at all: the answer alone takes it out.
        self.again()
        self.spawn()
        self.agent([tool_call(POLL, 20), tool_call(POLL, 19), tool_call(POLL, 1)])
        self.append(self.parent, [unknown_task(0)])
        self.assertIsNone(self.stop())
        self.assertEqual({}, self.read_state()["live"])

    def test_the_unknown_id_printed_by_a_command_ends_nothing(self):
        self.spawn()
        self.agent([tool_call(POLL, 20), tool_call(POLL, 19), tool_call(POLL, 1)])
        printed = tool_result(0, "grep: No task found with ID: %s. Background agents" % WAITING_ID)
        self.append(self.parent, [printed, unknown_task(0, is_error=False)])
        self.blocked()


def enqueued(minutes_ago, text, operation="enqueue"):
    """The queue's own record of a notice, written when the agent ends and again when the notice leaves the queue."""
    return {"type": "queue-operation", "operation": operation, "timestamp": iso(minutes_ago), "content": text}


def resume(minutes_ago):
    """What SendMessage answers for an agent that had ended."""
    said = {"success": True, "message": "Resuming agent a012345", "resumedAgentId": WAITING_ID}
    return dict(tool_result(minutes_ago, [{"type": "text", "text": json.dumps(said)}]), toolUseResult=said)


def printed(minutes_ago, text):
    """The output of a command, with the fields the harness writes for one."""
    return dict(tool_result(minutes_ago, text), toolUseResult={"stdout": text, "stderr": "", "interrupted": False})


def report(minutes_ago, words, task="b0000000000000bee", says="finished"):
    """The end notice of another agent, whose report holds these words."""
    text = end_notice(says).replace(WAITING_ID, task).replace(
        "</summary>", "</summary>\n<result>Read this:\n%s\nThat is all.</result>" % words)
    return {"type": "user", "timestamp": iso(minutes_ago), "origin": {"kind": "task-notification"},
            "message": {"role": "user", "content": text}}


class InflightWaitReviewTest(WaitingWatchCase):
    """The findings of the review of 2026-12-24: work that also sleeps, resumed agents, and notices that are only
    quoted or printed."""

    def polls(self, *minutes_ago):
        self.agent([tool_call(POLL, ago) for ago in minutes_ago])

    def test_work_with_a_sleep_is_not_a_wait_run(self):
        # Nine calls in 17 minutes, each another piece of work with a pause at its end.
        for work in ("sed -i s/x/%s/ app.py; sleep 5", "sed --in-place s/x/%s/ app.py; sleep 5",
                     "./gradlew :%s:assembleDebug; sleep 5", "git add %s; sleep 5",
                     "git -C /w commit -m %s && sleep 5", "rm %s.txt; sleep 5", "mv %s.txt b; sleep 5",
                     "cp %s.txt b; sleep 5", "ls | tee %s.txt; sleep 5", "echo %s > note.txt; sleep 5",
                     "sort -o %s.txt b.txt; sleep 5", "python tools/fix.py %s; sleep 5",
                     "timeout 60 python -I tools/fix.py %s; sleep 5", "bash 'run it.sh' %s; sleep 5",
                     "for f in %s; do rm $f; sleep 5; done", "X=1 ./run.sh %s; sleep 5",
                     "cmd //c powershell -File C:/t/detach.ps1 -Log %s.log; sleep 5",
                     "Start-Process render.exe %s; Start-Sleep 5", "Set-Content a.txt %s; Start-Sleep 5"):
            with self.subTest(work=work):
                self.again()
                self.spawn()
                self.agent([tool_call(work % (name * 3), 18 - 2 * at) for at, name in enumerate("abcdefghi")])
                self.assertIsNone(self.stop())
        launch = "python render.py > job.log 2>&1 & sleep 5"
        with self.subTest("a launch starts the run anew, whatever waits stood before it"):
            self.again()
            self.spawn(minutes_ago=70)
            self.polls(60, 50, 40)
            self.agent([tool_call(launch, 14)])
            self.polls(12, 1)
            self.assertIsNone(self.stop())
        with self.subTest("a launch and then the waits for it is a run"):
            self.again()
            self.spawn(minutes_ago=70)
            self.polls(60, 50, 40)
            self.agent([tool_call(launch, 20)])
            self.polls(12, 1)
            self.assertIn("has waited 20 min (last 3 calls only wait or poll)", self.blocked())
        # The same command again polls, also with another pause. A status flag, a quoted word and an output thrown
        # away write and launch nothing.
        for name, commands in {
                "the same again": ["python state.py > now.txt; sleep %d" % pause for pause in (60, 90, 120)],
                "a status script": ["sleep 60; python lock.py --status | tail -%s" % way for way in ("1", "2 a", "3 b")],
                "a quoted word": ["sleep 60; grep '(rm %s; git commit) > x' job.log" % word for word in "abc"],
                "a script read": ["sleep 60; grep %s run.sh" % word for word in "abc"],
                "thrown away": ["sleep 60; ls %s.exit 2>/dev/null" % word for word in "abc"]}.items():
            with self.subTest(name):
                self.again()
                self.spawn()
                self.agent([tool_call(command, ago) for command, ago in zip(commands, (30, 16, 1))])
                self.assertIn("has waited 30 min (last 3 calls only wait or poll)", self.blocked())

    def test_builds_and_tools_with_a_sleep_are_work(self):
        def nine(command):
            self.again()
            self.spawn()
            self.agent([tool_call(command % (name * 3), 18 - 2 * at) for at, name in enumerate("abcdefghi")])

        for work in ("pytest tests/%s; sleep 5", "python -m pytest tests/%s; sleep 5", "go build ./%s; sleep 5",
                     "mvn -pl %s install; sleep 5", "./mvnw -pl %s install; sleep 5", "npm run %s; sleep 5",
                     "cargo build -p %s; sleep 5", "pip install %s; sleep 5", "python -m pip install %s; sleep 5",
                     "curl -o %s.zip http://x/a; sleep 5", "curl -sLo %s.zip http://x/a; sleep 5",
                     "curl --output %s.zip http://x/a; sleep 5", "mkdir -p out/%s; sleep 5",
                     "blender -b %s.blend -a; sleep 5", "'C:/Program Files/Blender/blender.exe' -b %s.blend; sleep 5",
                     "ffmpeg -i %s.mp4 out.gif; sleep 5", "/c/tools/ffmpeg.exe -i %s.mp4 out.gif; sleep 5",
                     "python tools/render.py %s; sleep 5", "python await/render.py %s; sleep 5"):
            with self.subTest(work=work):
                nine(work)
                self.assertIsNone(self.stop())
        # A look at a server, a script that is itself the wait, and the names of the tools as words do no work.
        for wait in ("curl -s -o /dev/null http://x/%s; sleep 5", "curl -s http://x/%s; sleep 5",
                     "python tools/wait_for.py %s; sleep 5", "grep ffmpeg %s.log; sleep 5", "pip list %s; sleep 5"):
            with self.subTest(wait=wait):
                nine(wait)
                self.assertIn("has waited 18 min (last 9 calls only wait or poll)", self.blocked())

    def test_a_second_read_from_the_start_keeps_the_notice_caps(self):
        def new_head():
            """The transcript written again with another first line: the hook reads all of it once more."""
            with open(self.parent, encoding="utf-8") as handle:
                old = handle.read()
            with open(self.parent, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(compact({"type": "summary", "summary": str(len(old)) + "x" * 5000}) + old)

        stopped = tool_result(200, "Successfully stopped task: %s (poller)" % WAITING_ID)
        for name, records in {"launched": [], "stopped and resumed": [stopped, resume(150)]}.items():
            with self.subTest(name):
                self.again()
                self.spawn(minutes_ago=300)
                self.append(self.parent, records)
                self.polls(40, 30, 1)
                self.blocked()
                new_head()
                self.assertIsNone(self.stop(), "named again at once")
                self.assertEqual({WAITING_ID: 1}, self.read_state()["blocks"])
                refused = 1
                for _ in range(4):
                    state = self.read_state()
                    state["reported"] = {key: value - 31 * 60 for key, value in state["reported"].items()}
                    self.write_state(state)
                    new_head()
                    refused += bool(self.stop())
                self.assertEqual(3, refused)

    def test_resumed_agent_is_watched_from_its_resume(self):
        with open(os.path.join(self.subagents, "agent-%s.meta.json" % WAITING_ID), "w", encoding="utf-8") as handle:
            json.dump({"agentType": "bench", "description": "poller"}, handle)

        def ended_then(*records):
            self.again()
            self.spawn(minutes_ago=100)
            self.polls(95, 80, 62)
            self.append(self.parent, [enqueued(60, end_notice()), notification(60, "finished")] + list(records))

        with self.subTest("its polls since the resume are watched"):
            ended_then()
            self.assertIsNone(self.stop())
            self.assertIn(" 11111111 0 \n", self.log_text())
            self.append(self.parent, [resume(30)])
            self.polls(29, 20, 1)
            self.assertIn("Subagent poller (%s) has waited 29 min (last 3 calls" % WAITING_ID, self.blocked())
            self.assertIn(" 11111111 1 poller\n", self.log_text())
        with self.subTest("its polls before the resume count no more"):
            ended_then(resume(20))
            self.polls(3, 2, 1)
            self.assertIsNone(self.stop())
            self.assertEqual({WAITING_ID: "poller"}, self.read_state()["live"])
        with self.subTest("its silence starts at the resume"):
            ended_then(resume(20))
            self.assertIn("has waited 20 min (idle transcript)", self.blocked())
        with self.subTest("the old end is delivered after the resume"):
            self.again()
            self.spawn(minutes_ago=100)
            self.append(self.parent, [enqueued(31, end_notice()), resume(30), enqueued(29, end_notice(), "remove"),
                                      queued(31, end_notice())])
            self.polls(29, 20, 1)
            self.assertIn("has waited 29 min (last 3 calls", self.blocked())
        with self.subTest("its new end counts"):
            ended_then(resume(30), enqueued(5, end_notice()))
            self.polls(29, 20, 6)
            self.assertIsNone(self.stop())
            self.assertEqual({}, self.read_state()["live"])
        with self.subTest("an old waiting notice and the notices given before the resume are over"):
            self.again()
            self.spawn(minutes_ago=100)
            self.polls(95, 41)
            self.append(self.parent, [notification(40, OWN_WORK)])
            self.blocked()
            state = self.read_state()
            state["reported"] = {WAITING_ID: time.time() - 20 * 60}  # named 20 minutes ago, resumed 16 minutes ago
            self.write_state(state)
            self.append(self.parent, [resume(16)])
            self.assertIn("has waited 16 min (idle transcript)", self.blocked())
            self.assertEqual({}, self.read_state()["bg"])
        with self.subTest("a message to an agent that still runs resumes nothing"):
            said = {"success": True, "message": "Message queued for delivery to %s at its next tool round." % WAITING_ID}
            ended_then(dict(tool_result(30, json.dumps(said)), toolUseResult=said))
            self.assertIsNone(self.stop())
            self.assertEqual({}, self.read_state()["live"])

    def test_printed_old_end_does_not_clear_a_live_agent(self):
        end = end_notice()
        line = compact(queued(50, end))
        copies = {
            "a log on the screen": printed(1, "job.log:\n" + end),
            "a transcript line on the screen": printed(1, line),
            "a reminder in the middle of an output": printed(1, "a\n%s\nb" % reminder(end)),
            "an output with nothing but the notice": printed(1, end),
            "a reminder at the end of an output": printed(1, "a\n" + reminder(end)),
            "a reminder in the middle of another tool's answer": tool_result(1, "a\n%s\nb" % reminder(end)),
            "a message typed while the session works": enqueued(1, "look: " + end),
            "the same message when it is delivered": {"type": "attachment", "timestamp": iso(1), "attachment": {
                "type": "queued_command", "commandMode": "prompt", "prompt": end}},
            "a command that holds it": tool_call("cat <<E\n%s\nE" % end, 1),
            "a message a person pasted": dict(notification(1, "finished", origin=False)),
            "a message with text blocks": {"type": "user", "timestamp": iso(1), "message": {
                "content": [{"type": "text", "text": "look: " + end}]}},
            "the report of another agent": report(1, end),
            "the prompt kept as a snapshot": {"type": "attachment", "timestamp": iso(1), "attachment": {
                "type": "prompt_snapshot", "systemPrompt": [end]}},
            "a copy in the request log": {"type": "api-request-blob", "message": {"content": reminder(end)}},
            "an old stop on the screen": printed(1, "Successfully stopped task: %s (poller)" % WAITING_ID),
            "an old stop in a file": tool_result(1, "12\tSuccessfully stopped task: %s (poller)" % WAITING_ID),
        }
        for name, record in copies.items():
            with self.subTest(copy=name, agent="polls"):
                self.again()
                self.spawn()
                self.polls(30, 20, 1)
                self.append(self.parent, [record])
                self.assertIn("has waited 30 min (last 3 calls", self.blocked())
            with self.subTest(copy=name, agent="waits on its own work"):
                self.again()
                self.spawn(minutes_ago=60)
                self.append(self.parent, [notification(20, OWN_WORK), record])
                self.assertIn("has waited 20 min (notification", self.blocked())

    def test_quoted_waiting_notice_does_not_name_an_ended_agent(self):
        waits = end_notice(OWN_WORK)
        for name, records in {
                "the report of another agent": [notification(40, "finished"), report(30, waits)],
                "its own last report": [report(30, waits, task=WAITING_ID)]}.items():
            with self.subTest(quoted_in=name):
                self.again()
                self.spawn(minutes_ago=60)
                self.append(self.parent, records)
                self.assertIsNone(self.stop())
                state = self.read_state()
                self.assertEqual(({}, {}), (state["live"], state["bg"]))
        with self.subTest("a waiting agent whose report quotes an end still waits"):
            self.again()
            self.spawn(minutes_ago=60)
            self.append(self.parent, [report(30, end_notice(), task=WAITING_ID, says=OWN_WORK)])
            self.assertIn("has waited 30 min (notification", self.blocked())

    def test_sort_o_is_a_write(self):
        for tail, named in (("sort -o src/app.py", False), ("sort -uo src/app.py", False),
                            ("sort --output=src/app.py", False), ("sort -k 2 '-o' src/app.py", False),
                            ("sort -u", True), ("sort -k 2 | head -3", True)):
            with self.subTest(tail=tail):
                self.again()
                self.spawn()
                self.polls(38, 30, 25)
                self.agent([tool_call("cat job.log | " + tail, 10)])
                self.polls(9, 8, 1)
                if named:
                    self.assertIn("has waited 38 min (last 6 calls", self.blocked())
                else:
                    self.assertIsNone(self.stop())

    def test_state_is_replaced_in_one_step(self):
        self.spawn(minutes_ago=5)
        self.assertIsNone(self.stop())
        written = os.stat(self.state_file).st_ino  # a write in place keeps the file's number, a rename brings another
        left = os.path.join(self.state, "gone.json.77.tmp")  # a run that was cut eight days ago
        with open(left, "w", encoding="utf-8") as handle:
            handle.write("{")
        os.utime(left, (time.time() - 8 * 86400,) * 2)
        self.append(self.parent, [enqueued(1, end_notice())])
        self.assertIsNone(self.stop())
        self.assertNotEqual(written, os.stat(self.state_file).st_ino)
        self.assertEqual({}, self.read_state()["live"])
        self.assertEqual([SESSION + ".json"], os.listdir(self.state))


if __name__ == "__main__":
    unittest.main(verbosity=2)
