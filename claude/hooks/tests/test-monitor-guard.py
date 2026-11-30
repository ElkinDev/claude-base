"""Tests for claude/hooks/monitor-guard.py: one notice on every Monitor a main session arms, nothing for a subagent.

The hook runs as the harness runs it, a subprocess with a PostToolUse payload on stdin; MONITOR_GUARD_LOG points its
log into a temporary folder whose name holds a space, so no real log is touched.

    python -I -B claude/hooks/tests/test-monitor-guard.py
    MONITOR_GUARD_PY=<path> python -I -B claude/hooks/tests/test-monitor-guard.py   # a staged copy (mutants)
"""
import copy
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.environ.get("MONITOR_GUARD_PY") or os.path.join(os.path.dirname(HERE), "monitor-guard.py")
SESSION = "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"
MAIN = {"session_id": SESSION, "transcript_path": "D:/work/agent-home/projects/C--work-x/%s.jsonl" % SESSION,
        "cwd": "D:/work/x", "hook_event_name": "PostToolUse", "tool_name": "Monitor",
        "tool_use_id": "toolu_01ResumeSummaryLines",
        "tool_input": {"command": "tail -n +1 -F /c/work/x/summary.log | grep --line-buffered .",
                       "description": "resume summary lines until RUN END", "timeout_ms": 3600000},
        "tool_response": {"taskId": "b1", "timeoutMs": 3600000}}
COMMANDS = {                                    # no shape test: every one of these gets the same notice
    "every new line": MAIN["tool_input"]["command"],
    "one-shot wait": "until [ -f /c/x/a.exit ]; do sleep 30; done; echo done",
    "red filter": 'tail -F /c/x/t.log | grep --line-buffered -E "not ok|FAIL"',
    "status stream": "while true; do date +%S; sleep 5; done",
}


def load():
    spec = importlib.util.spec_from_file_location("monitor_guard_under_test", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main_with(**changes):
    payload = copy.deepcopy(MAIN)
    payload.update(changes)
    return payload


def command(text):
    payload = copy.deepcopy(MAIN)
    payload["tool_input"]["command"] = text
    return payload


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="monitor guard ")
        self.log = os.path.join(self.tmp, "monitor-guard.log")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_raw(self, data, log=None, **env_extra):
        env = dict(os.environ, MONITOR_GUARD_LOG=log or self.log)
        env.pop("MONITOR_GUARD_OFF", None)
        env.update(env_extra)
        done = subprocess.run([sys.executable, "-I", HOOK], input=data, capture_output=True, timeout=60, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, b"")
        return done.stdout

    def run_hook(self, payload, log=None, **env_extra):
        stdout = self.run_raw(json.dumps(payload).encode("utf-8"), log, **env_extra)
        if not stdout:
            return None
        out = json.loads(stdout.decode("utf-8"))
        self.assertEqual(list(out), ["hookSpecificOutput"])           # never a decision, never a block
        spec = out["hookSpecificOutput"]
        self.assertEqual(sorted(spec), ["additionalContext", "hookEventName"])
        self.assertEqual(spec["hookEventName"], "PostToolUse")
        return spec["additionalContext"]

    def log_lines(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as fh:
            return fh.read().splitlines()


class MainSession(Base):
    def test_a_main_session_monitor_gets_the_notice(self):
        text = self.run_hook(MAIN)
        self.assertEqual(text, load().NOTICE)
        self.assertTrue(text.startswith("Each line this Monitor prints wakes this session"), text)

    def test_every_main_session_monitor_gets_the_same_notice_whatever_its_command(self):
        texts = {name: self.run_hook(command(c)) for name, c in COMMANDS.items()}
        self.assertEqual(set(texts.values()), {load().NOTICE}, texts)
        ws = main_with(tool_input={"ws": {"url": "ws://127.0.0.1:9/x"}, "description": "ws"})
        self.assertEqual(self.run_hook(ws), load().NOTICE)

    def test_the_notice_is_short_conditional_and_orders_re_arm_before_stop(self):
        delivered = self.run_hook(MAIN)
        self.assertLess(len(delivered.split()), 60)
        self.assertIn("If its lines are mostly status, re-arm it to print only the lines to act on (a red, fail, stop "
                      "or refusal) and the last line", delivered)
        self.assertIn("then stop this one once the new one is armed", delivered)
        self.assertLess(delivered.index("re-arm it"), delivered.index("and the last line"))
        self.assertLess(delivered.index("and the last line"), delivered.index("stop this one"))
        for never in ("stop it", "background", "must stop"):
            self.assertNotIn(never, delivered.lower())

    def test_an_unwritable_log_still_gives_the_notice(self):
        self.assertEqual(self.run_hook(MAIN, log=os.path.join(self.tmp, "no such folder", "x.log")), load().NOTICE)

    def test_the_off_switch(self):
        self.assertIsNone(self.run_hook(MAIN, MONITOR_GUARD_OFF="1"))
        self.assertEqual(self.log_lines(), [])
        self.assertIsNotNone(self.run_hook(MAIN, MONITOR_GUARD_OFF="0"))


class Subagent(Base):
    def test_each_subagent_marker_alone_is_enough(self):
        for marker in ({"agent_id": "a0b1c2d3e4f5a6b7c"}, {"agent_id": "a1", "agent_type": "general-purpose"},
                       {"transcript_path": "D:\\work\\agent-home\\projects\\C--work-x\\%s\\subagents\\"
                                           "agent-a0b1c2d3e4f5a6b7c.jsonl" % SESSION},
                       {"transcript_path": "D:/work/agent-home/projects/C--work-x/s/subagents/agent-a1.jsonl"}):
            with self.subTest(marker=marker):
                self.assertIsNone(self.run_hook(main_with(**marker)))
        self.assertEqual(self.log_lines(), [])

    def test_empty_agent_fields_are_a_main_session(self):
        self.assertIsNotNone(self.run_hook(main_with(agent_id="", agent_type=None)))

    def test_a_main_session_started_with_agent_gets_the_notice(self):
        # `claude --agent reviewer` sends agent_type and no agent_id (hooks reference, Common input fields)
        self.assertEqual(self.run_hook(main_with(agent_type="reviewer")), load().NOTICE)
        self.assertEqual(len(self.log_lines()), 1)


class Silent(Base):
    def test_a_non_monitor_tool_gets_nothing(self):
        for tool in ("Bash", "PowerShell", "Read", "monitor", "", None, 5):
            with self.subTest(tool=tool):
                self.assertIsNone(self.run_hook(main_with(tool_name=tool)))
        payload = main_with()
        del payload["tool_name"]
        self.assertIsNone(self.run_hook(payload))
        self.assertEqual(self.log_lines(), [])

    def test_another_hook_event_gets_nothing(self):
        self.assertIsNone(self.run_hook(main_with(hook_event_name="PreToolUse")))
        payload = main_with()
        del payload["hook_event_name"]
        self.assertIsNotNone(self.run_hook(payload))     # an event name left out is read as PostToolUse

    def test_bad_payloads_exit_0_with_no_output(self):
        for data in (b"not json", b"", b"[]", b"null", b"5", b'"Monitor"', b"\xff\xfe\x00", b'{"tool_name": "Monit',
                     json.dumps({"tool_name": "Monitor"}).encode(),
                     json.dumps({"tool_name": "Monitor", "tool_input": ["x"]}).encode(),
                     json.dumps({"tool_name": "Monitor", "tool_input": "until x"}).encode(),
                     json.dumps({"tool_name": "Monitor", "tool_input": None}).encode()):
            with self.subTest(data=data[:30]):
                self.assertEqual(self.run_raw(data), b"")
        self.assertEqual(self.log_lines(), [])

    def test_an_internal_base_exception_exits_0_with_no_output(self):
        # KeyboardInterrupt passes main()'s own except Exception; only the __main__ guard turns it into exit 0.
        code = ("import json, runpy, sys\n"
                "def boom(*a, **k):\n    raise KeyboardInterrupt()\n"
                "json.loads = boom\n"
                "runpy.run_path(sys.argv[1], run_name='__main__')\n")
        env = dict(os.environ, MONITOR_GUARD_LOG=self.log)
        done = subprocess.run([sys.executable, "-I", "-c", code, HOOK], input=json.dumps(MAIN).encode("utf-8"),
                              capture_output=True, timeout=60, env=env)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))


class Log(Base):
    def test_one_log_line_per_notice(self):
        for c in COMMANDS.values():
            self.assertIsNotNone(self.run_hook(command(c)))
        self.assertIsNone(self.run_hook(main_with(agent_id="a1")))
        self.assertIsNone(self.run_hook(main_with(tool_name="Bash")))
        self.assertEqual(self.run_raw(b"not json"), b"")
        lines = self.log_lines()
        self.assertEqual(len(lines), len(COMMANDS), lines)
        for line in lines:
            self.assertRegex(line, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d session=0f1e2d3c "
                                   r"tool_use=toolu_01ResumeSummaryLines desc=resume summary lines until RUN END$")

    def test_a_payload_with_no_ids_logs_question_marks(self):
        payload = main_with()
        for key in ("session_id", "tool_use_id"):
            del payload[key]
        payload["tool_input"] = {"command": "x"}
        self.assertIsNotNone(self.run_hook(payload))
        self.assertRegex(self.log_lines()[0], r" session=\? tool_use=\? desc=$")

    def test_the_log_defaults_to_the_folder_of_the_hook(self):
        hooks = os.path.join(self.tmp, "home", "hooks")
        os.makedirs(hooks)
        shutil.copy(HOOK, os.path.join(hooks, "monitor-guard.py"))
        env = dict(os.environ)
        for name in ("MONITOR_GUARD_LOG", "MONITOR_GUARD_OFF"):
            env.pop(name, None)
        done = subprocess.run([sys.executable, "-I", os.path.join(hooks, "monitor-guard.py")],
                              input=json.dumps(MAIN).encode("utf-8"), capture_output=True, timeout=60, env=env)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        self.assertTrue(done.stdout)
        with open(os.path.join(hooks, "monitor-guard.log"), encoding="utf-8") as fh:
            self.assertEqual(len(fh.read().splitlines()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
