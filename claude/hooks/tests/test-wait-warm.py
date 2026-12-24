"""Tests for claude/hooks/wait-warm.py. The hook runs as the harness runs it, a subprocess with a payload on stdin;
WAIT_WARM_LOG puts its log and WAIT_WARM_HOME its settings (wait-warm.json, wait-warm.off) in a temporary folder
whose name holds a space, so no real file is read or written.

    python -I -B claude/hooks/tests/test-wait-warm.py
    WAIT_WARM_PY=<path> python -I -B claude/hooks/tests/test-wait-warm.py   # a staged copy (mutants)

The overlap cases also run guard-background.py from the folder beside the hook (GUARD_BACKGROUND_PY moves it), so
the two hooks are held to one owner per rule: a payload is denied by exactly one of them, or by neither.
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.environ.get("WAIT_WARM_PY") or os.path.join(os.path.dirname(HERE), "wait-warm.py")
GUARD = os.environ.get("GUARD_BACKGROUND_PY") or os.path.join(os.path.dirname(HERE), "guard-background.py")
SESSION = "11111111-2222-3333-4444-555555555555"
MAIN_TRANSCRIPT = "D:/work/agent-home/projects/C--work-x/%s.jsonl" % SESSION
SUB_TRANSCRIPT = "D:/work/agent-home/projects/C--work-x/%s/subagents/agent-a1.jsonl" % SESSION
LOOP = "for i in $(seq 1 50); do [ -f x.done ] && break; sleep 10; done"
LOCK_WAIT = "for i in $(seq 1 18); do device_lock && break; sleep 30; done"
# The detached form the reasons name on the system running the tests, and the one they must not name.
WINDOWS_FORM, POSIX_FORM = "scripts/gate-detach.ps1 -Command", "nohup sh -c '<command>; echo $? > <exit file>' > <log>"
# An order to wait in a loop, as the kit's texts once gave it; "never poll it in a loop" is not one.
POLL_ORDER = re.compile(r"poll (?:the exit|each|again)|poll it in foreground|until-loop|loop of at most|a wait loop stays"
                        r"|under 170 s until", re.IGNORECASE)
HERE_FORM, OTHER_FORM = (WINDOWS_FORM, POSIX_FORM) if sys.platform.startswith("win") else (POSIX_FORM, WINDOWS_FORM)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wait warm ")
        self.home = os.path.join(self.tmp, "kit home")
        os.makedirs(self.home)
        self.log = os.path.join(self.tmp, "wait-warm.log")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, command=LOOP, timeout=600000, tool="Bash", agent=True, background=False, **extra):
        tool_input = {"command": command}
        if timeout is not None:
            tool_input["timeout"] = timeout
        if background:
            tool_input["run_in_background"] = True
        data = {"session_id": SESSION, "transcript_path": MAIN_TRANSCRIPT, "hook_event_name": "PreToolUse",
                "tool_name": tool, "tool_input": tool_input}
        if agent:
            data.update(agent_id="a1", agent_type="implementer")
        data.update(extra)
        return data

    def monitor(self, agent=True, **extra):
        tool_input = extra.pop("tool_input", None) or {
            "command": "cd /c/work/out; until [ -f run.exit ]; do sleep 10; done; echo run done",
            "description": "the run is done", "timeout_ms": 900000}
        data = {"session_id": SESSION, "transcript_path": MAIN_TRANSCRIPT, "hook_event_name": "PreToolUse",
                "tool_name": "Monitor", "tool_input": tool_input}
        if agent:
            data.update(agent_id="a1", agent_type="general-purpose")
        data.update(extra)
        return data

    def env(self, **extra):
        env = dict(os.environ, WAIT_WARM_LOG=self.log, WAIT_WARM_HOME=self.home)
        env.pop("WAIT_WARM_OFF", None)
        env.update(extra)
        return env

    def run_hook(self, payload=None, raw=None, hook=HOOK, **env_extra):
        data = raw if raw is not None else json.dumps(payload).encode("utf-8")
        proc = subprocess.run([sys.executable, "-I", hook], input=data, capture_output=True,
                              env=self.env(**env_extra), timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        return proc.stdout.decode("utf-8")

    def log_lines(self):
        try:
            with open(self.log, encoding="utf-8") as handle:
                return handle.read().splitlines()
        except OSError:
            return []

    def config(self, text):
        with open(os.path.join(self.home, "wait-warm.json"), "w", encoding="utf-8") as handle:
            handle.write(text)

    def reason(self, out):
        self.assertTrue(out, "expected a deny, the call passed")
        hso = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(sorted(hso), ["hookEventName", "permissionDecision", "permissionDecisionReason"])
        self.assertEqual(hso["hookEventName"], "PreToolUse")
        self.assertEqual(hso["permissionDecision"], "deny")
        return hso["permissionDecisionReason"]

    def assertWaitDenied(self, out):
        reason = self.reason(out)
        self.assertTrue(reason.startswith("A subagent's prompt cache lives 5 minutes"), reason[:80])
        self.assertIn("send it again with timeout at most 170000", reason)
        self.assertEndsTheTurn(reason)
        return reason

    def assertEndsTheTurn(self, reason):
        for part in ("never waits in a loop", "60 s of sleep", "120 s with adb", HERE_FORM, "exit file", "state file",
                     "end your turn", "resumes you"):
            self.assertIn(part, reason)
        self.assertIsNone(POLL_ORDER.search(reason), reason)
        self.assertNotIn(OTHER_FORM, reason)

    def assertMonitorDenied(self, out):
        reason = self.reason(out)
        self.assertTrue(reason.startswith("A subagent may not use Monitor"), reason[:80])
        self.assertEndsTheTurn(reason)
        return reason


class Waits(Base):
    def test_subagent_wait_denied_and_logged(self):
        self.assertWaitDenied(self.run_hook(self.call()))
        lines = self.log_lines()
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d session=%s agent_type=implementer tool=Bash "
                                   r"timeout=600000$" % SESSION)

    def test_main_session_wait_passes(self):
        # a main session may wait as long as its own tool allows: its cache lives longer and nothing backgrounds it
        self.assertEqual(self.run_hook(self.call(agent=False)), "")
        self.assertEqual(self.run_hook(self.call(agent=False, tool="PowerShell",
                                                 command="while (-not (Test-Path x)) { Start-Sleep 20 }")), "")
        self.assertEqual(self.log_lines(), [])

    def test_each_subagent_marker_alone_is_enough(self):
        for marker in ({"agent_id": "a1"}, {"agent_id": "a1", "agent_type": "reviewer"},
                       {"transcript_path": SUB_TRANSCRIPT.replace("/", "\\")}, {"transcript_path": SUB_TRANSCRIPT}):
            with self.subTest(marker=marker):
                self.assertWaitDenied(self.run_hook(self.call(agent=False, **marker)))

    def test_a_main_session_started_with_agent_keeps_its_long_wait(self):
        # `claude --agent reviewer` sends agent_type and no agent_id (hooks reference, Common input fields)
        self.assertEqual(self.run_hook(self.call(agent=False, agent_type="reviewer")), "")
        self.assertEqual(self.run_hook(self.call(agent=False, agent_type="reviewer", tool="PowerShell",
                                                 command="while (-not (Test-Path x)) { Start-Sleep 20 }")), "")
        self.assertEqual(self.log_lines(), [])

    def test_empty_agent_fields_are_a_main_session(self):
        self.assertEqual(self.run_hook(self.call(agent=False, agent_id="", agent_type=None)), "")

    def test_the_170_s_bound(self):
        self.assertWaitDenied(self.run_hook(self.call(timeout=171000)))
        self.assertWaitDenied(self.run_hook(self.call(timeout=240000)))
        self.assertWaitDenied(self.run_hook(self.call(timeout="600000")))
        self.assertEqual(self.run_hook(self.call(timeout=170000)), "")
        self.assertEqual(self.run_hook(self.call(timeout=160000)), "")
        self.assertEqual(self.run_hook(self.call(timeout=None)), "")   # the tool default, 120 s
        self.assertEqual(len(self.log_lines()), 3)

    def test_a_short_loop_passes_once_its_timeout_is_low(self):
        poll = "n=0; until [ -f app.up ] || [ $n -ge 6 ]; do sleep 10; n=$((n+1)); done; cat app.up"
        self.assertEqual(self.run_hook(self.call(command=poll, timeout=170000)), "")
        self.assertWaitDenied(self.run_hook(self.call(command=poll, timeout=600000)))

    def test_shell_until_and_while_loops_denied(self):
        shapes = (
            'O=/c/x/tasks/b.output; end=$(( $(date +%s) + 540 )); while [ "$(date +%s)" -lt $end ] && '
            '! grep -q "rc=" $O; do sleep 5; done; cat $O',
            "timeout 570 bash -c 'until grep -qE \"RUN_EXIT|NO_LOCK\" run.log 2>/dev/null; do sleep 5; done'; date",
            "f=/c/work/build/run-1.done; for i in $(seq 1 57); do [ -f $f ] && break; sleep 10; done; date",
            'f="/c/x/tasks/a1.output"; n=0; until tail -c 6000 "$f" | grep -q end_turn || [ $n -ge 55 ]; '
            'do sleep 10; n=$((n+1)); done',
            "\n".join(["while [ ! -f x.done ]", "do", "  sleep 10", "done"]),
            "for /L %i in (1,1,60) do timeout /t 10",
        )
        for command in shapes:
            with self.subTest(command=command[:40]):
                self.assertWaitDenied(self.run_hook(self.call(command=command)))

    def test_powershell_loops_denied(self):
        for command in ("While (-not (Test-Path x)) { Start-Sleep 20 }",
                        "foreach ($i in 1..60) { if (Test-Path x) { break }; Start-Sleep -Seconds 10 }",
                        "1..60 | ForEach-Object { Start-Sleep 10 }",
                        "do { Start-Sleep 10 } until (Test-Path x)"):
            with self.subTest(command=command):
                self.assertWaitDenied(self.run_hook(self.call(command=command, tool="PowerShell")))

    def test_python_loops_around_a_sleep_denied(self):
        for command in ('python -c "import time,os\nt=time.time()\nwhile time.time()-t<560:\n'
                        '    if os.path.exists(\'summary.json\'): break\n    time.sleep(10)\nprint(1)"',
                        "python -c \"import time\nwhile not open('s.txt').read(): time.sleep(5)\"",
                        'python -c "import time\nfor i in range(60):\n    time.sleep(5)"',
                        'python -c "import asyncio\nasync def m():\n    while True:\n        await asyncio.sleep(5)"'):
            with self.subTest(command=command[:40]):
                self.assertWaitDenied(self.run_hook(self.call(command=command, timeout=590000)))

    def test_no_loop_passes(self):
        for command in ("./gradlew test", "sleep 5; bash run.sh > out.log",
                        "git commit -m 'wait for it' && timeout 590 bash gate.sh; sleep 1",
                        "sleep 400; echo waiting for the gate",
                        'python -c "while x < 3:\n    x = step(x)"; sleep 400'):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(self.call(command=command)), "")
        self.assertEqual(self.log_lines(), [])

    def test_inline_node_work_loop_with_its_own_sleep_passes(self):
        command = ("$js = @'\nconst sleep = ms => new Promise(r => setTimeout(r, ms));\n"
                   "for (const p of pages) { const w = p.wide ? 390 : 1280; await measure(p, w); await sleep(300); }\n"
                   "'@\nnode -e $js")
        self.assertEqual(self.run_hook(self.call(command=command, tool="PowerShell")), "")

    def test_prose_colon_then_a_sleep_call_is_an_accepted_over_deny(self):
        command = 'echo "the while loop: x"; python -c "import time; time.sleep(1)"'
        self.assertWaitDenied(self.run_hook(self.call(command=command)))
        self.assertEqual(self.run_hook(self.call(command=command, timeout=170000)), "")

    def test_heredoc_bodies_are_not_a_wait(self):
        note = "\n".join(["cat >> notes.md <<'EOF'", "Waiting for the gate; next: sleep 10 and read it.", "EOF"])
        script = "\n".join(["cat > watch.sh <<'EOF'", "until grep -q DONE run.log; do sleep 5; done", "EOF",
                            "chmod +x watch.sh"])
        python = "\n".join(["python - <<'EOF'", "import time", "for i in range(60):", "    time.sleep(5)", "EOF"])
        for command in (note, script, python):
            with self.subTest(command=command[:30]):
                self.assertEqual(self.run_hook(self.call(command=command)), "")

    def test_a_wait_after_a_heredoc_denied(self):
        command = "\n".join(["cat > x.txt <<EOF", "hello", "EOF", LOOP])
        self.assertWaitDenied(self.run_hook(self.call(command=command)))

    def test_other_tools_pass(self):
        for tool in ("Read", "Agent", "TaskOutput", "Write"):
            with self.subTest(tool=tool):
                self.assertEqual(self.run_hook(self.call(tool=tool)), "")

    def test_bad_input_passes(self):
        for raw in (b"", b"not json{", b"\xff\xfe", b"[1,2]", b"null", b'"Bash"',
                    b'{"tool_name": "Bash", "agent_id": "a1", "tool_input": "for x; do sleep 1; done"}',
                    b'{"tool_name": "Bash", "agent_id": "a1", "tool_input": {"command": "' + LOOP.encode()
                    + b'", "timeout": "soon"}}'):
            with self.subTest(raw=raw[:40]):
                self.assertEqual(self.run_hook(raw=raw), "")
        self.assertEqual(self.log_lines(), [])

    def test_a_log_that_cannot_be_written_still_denies(self):
        out = self.run_hook(self.call(), WAIT_WARM_LOG=os.path.join(self.tmp, "no such folder", "x.log"))
        self.assertWaitDenied(out)


class PassWords(Base):
    """Work that sleeps between its own steps is not a wait: the default words, and the words wait-warm.json adds."""

    def test_each_default_word_passes_a_loop(self):
        for command in ("for c in 1 2 3; do adb shell input tap 10 10; sleep 30; done",
                        "for m in a b; do ./gradlew :$m:test; sleep 5; done",
                        "for m in a b; do gradle :$m:check; sleep 5; done",
                        "for f in *.mov; do ffmpeg -i $f $f.mp4; sleep 2; done",
                        "while true; do scrcpy --record x.mp4; sleep 5; done",
                        'until [ "$(date +%H%M%S)" -ge 142100 ]; do sleep 5; done; '
                        'cat /c/work/locks/phone.lock.d/owner.txt',
                        'python -c "import time,subprocess\nwhile True:\n    subprocess.run([\'adb\',\'devices\'])\n'
                        '    time.sleep(10)"'):
            with self.subTest(command=command[:40]):
                self.assertEqual(self.run_hook(self.call(command=command)), "")
        self.assertEqual(self.log_lines(), [])

    def test_the_documented_default_words_are_the_words_the_regex_matches(self):
        documented = ("adb", "gradlew", "gradle", "ffmpeg", "scrcpy", "lock.d")
        module = load(HOOK, "wait_warm_words")
        pattern = re.compile(module.DEFAULT_PASS_RE, re.IGNORECASE)
        # the regex holds exactly these six alternatives, and each documented word matches on its own
        self.assertEqual(len(module.DEFAULT_PASS_RE.split("|")), len(documented))
        for word in documented:
            with self.subTest(word=word):
                self.assertTrue(pattern.search("x %s y" % word), word)
        # the words the docstring and the docs row name are the same six, so a doc edit that drifts fails here
        docstring = module.__doc__.replace("\n", " ")
        listed = re.search(r"The default words are (.*?) \(a lock folder", docstring).group(1)
        self.assertEqual(re.split(r", | and ", listed), list(documented))
        docs = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "docs", "CONTEXT-ECONOMICS.md")
        with open(docs, encoding="utf-8") as handle:
            row = next(line for line in handle if "claude/hooks/wait-warm.py" in line)
        names = re.search(r"pass word is work that sleeps between its steps and passes: (.*?) by default", row).group(1)
        self.assertEqual(re.findall(r"`([^`]+)`", names), list(documented))

    def test_a_whole_word_default_inside_a_longer_word_does_not_pass(self):
        # adb and gradle are whole words in DEFAULT_PASS_RE, and lock.d may not run on into a letter
        for command in ("until curl -s http://loadbalancer/health; do sleep 5; done",
                        "while ! test -f gradle2.done; do sleep 5; done",
                        "until [ -f unlock.done ]; do sleep 5; done",
                        "until [ -d x.lock.dir ]; do sleep 5; done"):
            with self.subTest(command=command):
                self.assertWaitDenied(self.run_hook(self.call(command=command)))

    def test_the_substring_defaults_pass_inside_a_longer_word(self):
        # DEFAULT_PASS_RE matches gradlew, ffmpeg and scrcpy anywhere and lock.d at the end of any word
        for command in ("while ! test -f gradlewrapper.done; do sleep 5; done",
                        "until [ -f xgradlew.ok ]; do sleep 5; done",
                        "while ! test -f ffmpeg_cmd.done; do sleep 5; done",
                        "until pgrep xscrcpy; do sleep 5; done",
                        "until [ -f scrcpy_record.done ]; do sleep 5; done",
                        "until mkdir /tmp/foolock.d; do sleep 5; done",
                        "until [ ! -d devicelock.d/owner ]; do sleep 5; done"):
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(self.call(command=command)), "")
        self.assertEqual(self.log_lines(), [])

    def test_a_config_word_is_matched_whole(self):
        self.config('{"pass": ["make"]}')
        self.assertEqual(self.run_hook(self.call(command="while true; do make -C x; sleep 5; done")), "")
        self.assertWaitDenied(self.run_hook(self.call(command="while true; do automake; sleep 5; done")))
        self.assertWaitDenied(self.run_hook(self.call(command="until [ -f make_done ]; do sleep 5; done")))

    def test_the_config_adds_words(self):
        self.assertWaitDenied(self.run_hook(self.call(command=LOCK_WAIT, timeout=540000)))
        self.config('{"pass": ["device_lock", "Make"]}')
        self.assertEqual(self.run_hook(self.call(command=LOCK_WAIT, timeout=540000)), "")
        self.assertEqual(self.run_hook(self.call(command="while true; do make -C x; sleep 5; done")), "")
        # the defaults stay: the config adds, it never replaces
        self.assertEqual(self.run_hook(self.call(command="for c in 1 2; do adb shell ls; sleep 3; done")), "")
        self.assertWaitDenied(self.run_hook(self.call()))

    def test_a_config_that_does_not_read_keeps_the_defaults_and_says_so(self):
        for text, why in (('{"pass": ["device_lock",', "Expecting"),
                          ('["device_lock"]', "not a JSON object"),
                          ('{"pass": "device_lock"}', '"pass" is not a list of non-empty strings'),
                          ('{"pass": ["device_lock", ""]}', '"pass" is not a list of non-empty strings'),
                          ('{"passes": ["device_lock"]}', 'unknown key "passes"')):
            with self.subTest(text=text):
                self.config(text)
                reason = self.assertWaitDenied(self.run_hook(self.call(command=LOCK_WAIT)))
                self.assertIn("wait-warm.json did not read", reason)
                self.assertIn(why, reason)
                self.assertIn("only the default pass words applied", reason)
                # the defaults still apply
                self.assertEqual(self.run_hook(self.call(command="for c in 1 2; do adb shell ls; sleep 3; done")), "")
        lines = self.log_lines()
        self.assertEqual(len(lines), 5, lines)
        self.assertTrue(all(line.endswith(" config=error") for line in lines), lines)

    def test_a_config_with_a_bom_reads(self):
        with open(os.path.join(self.home, "wait-warm.json"), "w", encoding="utf-8-sig") as handle:
            handle.write('{"pass": ["device_lock"]}')
        self.assertEqual(self.run_hook(self.call(command=LOCK_WAIT)), "")


class Monitor(Base):
    def test_a_subagent_monitor_is_denied_and_logged(self):
        self.assertMonitorDenied(self.run_hook(self.monitor()))
        lines = self.log_lines()
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d session=%s agent_type=general-purpose "
                                   r"tool=Monitor timeout=-$" % SESSION)

    def test_each_subagent_marker_alone_is_enough(self):
        for marker in ({"agent_id": "a1"}, {"agent_id": "a1", "agent_type": "bench"},
                       {"transcript_path": SUB_TRANSCRIPT}):
            with self.subTest(marker=marker):
                self.assertMonitorDenied(self.run_hook(self.monitor(agent=False, **marker)))

    def test_a_main_session_started_with_agent_keeps_its_monitor(self):
        self.assertEqual(self.run_hook(self.monitor(agent=False, agent_type="reviewer")), "")
        self.assertEqual(self.log_lines(), [])

    def test_a_subagent_monitor_with_no_usable_input_is_denied(self):
        for shape in ("missing", None, "text", []):
            with self.subTest(shape=shape):
                data = self.monitor()
                if shape == "missing":
                    del data["tool_input"]
                else:
                    data["tool_input"] = shape
                self.assertMonitorDenied(self.run_hook(data))
        self.assertEqual(len(self.log_lines()), 4)

    def test_whatever_its_command(self):
        for tool_input in ({"command": "sleep 1; echo ping", "description": "noop", "timeout_ms": 2000},
                           {"command": "python -m http.server 8123", "description": "server", "persistent": True},
                           {"ws": {"url": "ws://127.0.0.1:9/x"}}):
            with self.subTest(tool_input=tool_input):
                self.assertMonitorDenied(self.run_hook(self.monitor(tool_input=tool_input)))

    def test_a_main_session_keeps_its_monitor(self):
        self.assertEqual(self.run_hook(self.monitor(agent=False)), "")
        self.assertEqual(self.log_lines(), [])


class Detach(Base):
    def test_the_detached_form_follows_the_system(self):
        hook = load(HOOK, "wait_warm_detach_under_test")
        windows = hook.detach("win32")
        self.assertIn(WINDOWS_FORM, windows)
        self.assertNotIn("nohup", windows)
        for platform in ("darwin", "linux"):
            with self.subTest(platform=platform):
                posix = hook.detach(platform)
                self.assertIn("nohup sh -c '<command>; echo $? > <exit file>' > <log> 2>&1 < /dev/null &", posix)
                self.assertNotIn("gate-detach", posix)
                self.assertIn("FOREGROUND call that returns at once", posix)
                self.assertIn("exit file", posix)


class Texts(unittest.TestCase):
    """What the kit tells its agents says the same as the two hooks: start it detached, write the state, end the turn."""

    def read(self, *parts):
        root = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
        with open(os.path.join(root, *parts), encoding="utf-8") as handle:
            return handle.read()

    def test_no_agent_definition_orders_a_wait_loop(self):
        folder = os.path.join(os.path.dirname(os.path.dirname(HERE)), "agents")
        names = sorted(name for name in os.listdir(folder) if name.endswith(".md"))
        self.assertIn("implementer.md", names)
        for name in names:
            with self.subTest(name=name):
                self.assertIsNone(POLL_ORDER.search(self.read("claude", "agents", name)))

    def test_the_definitions_that_speak_of_long_work_end_the_turn(self):
        for name in ("bench.md", "implementer.md", "implementer-light.md", "reviewer.md"):
            with self.subTest(name=name):
                text = self.read("claude", "agents", name)
                self.assertIn("start anything longer detached, with a log, an exit file and a state file that holds the "
                              "next command, and end your turn with the exit file's path and the time it should finish: "
                              "a shell of the main session waits and resumes you.", text)
                self.assertIn("at most 60 s of sleep in one call, 120 s with adb.", text)
                # the final message waits for every command, so the turn that ends earlier is named a checkpoint
                self.assertIn("end your turn with a checkpoint, not the final message,", text)

    def test_the_270_s_wait_is_for_main_sessions_and_pane_lanes(self):
        skill = self.read("plugins", "orchestration", "skills", "wave-orchestration", "SKILL.md")
        for start in ("- Waiting for a mutex", "- No single wait"):
            line = next(line for line in skill.splitlines() if line.startswith(start))
            self.assertIn("main session or a pane lane", line)
        self.assertIn("- A subagent never waits in a loop", skill)
        for name in ("wait-marker.sh", "wait-marker.ps1"):
            with self.subTest(name=name):
                self.assertIn("For a main session or a pane lane, never a subagent", self.read("claude", "tools", name))


class Switches(Base):
    def test_the_environment_switch(self):
        self.assertEqual(self.run_hook(self.call(), WAIT_WARM_OFF="1"), "")
        self.assertEqual(self.run_hook(self.monitor(), WAIT_WARM_OFF="1"), "")
        self.assertWaitDenied(self.run_hook(self.call(), WAIT_WARM_OFF="0"))

    def test_the_off_file_in_the_kit_home(self):
        with open(os.path.join(self.home, "wait-warm.off"), "w", encoding="utf-8") as handle:
            handle.write("")
        self.assertEqual(self.run_hook(self.call()), "")
        self.assertEqual(self.run_hook(self.monitor()), "")
        self.assertEqual(self.log_lines(), [])

    def test_the_kit_home_defaults_to_the_folder_above_the_hook(self):
        # an installed copy: <home>/hooks/wait-warm.py reads <home>/wait-warm.off and <home>/wait-warm.json
        hooks = os.path.join(self.home, "hooks")
        os.makedirs(hooks)
        shutil.copy(HOOK, os.path.join(hooks, "wait-warm.py"))
        env = self.env()
        env.pop("WAIT_WARM_HOME")
        env.pop("WAIT_WARM_LOG")

        def run(payload):
            proc = subprocess.run([sys.executable, "-I", os.path.join(hooks, "wait-warm.py")],
                                  input=json.dumps(payload).encode("utf-8"), capture_output=True, env=env, timeout=30)
            self.assertEqual((proc.returncode, proc.stderr), (0, b""))
            return proc.stdout.decode("utf-8")

        self.assertWaitDenied(run(self.call(command=LOCK_WAIT)))
        with open(os.path.join(hooks, "wait-warm.log"), encoding="utf-8") as handle:
            self.assertEqual(len(handle.read().splitlines()), 1)      # the log sits beside the installed hook
        self.config('{"pass": ["device_lock"]}')
        self.assertEqual(run(self.call(command=LOCK_WAIT)), "")
        with open(os.path.join(self.home, "wait-warm.off"), "w", encoding="utf-8") as handle:
            handle.write("")
        self.assertEqual(run(self.call()), "")


class OneOwnerPerRule(Base):
    """guard-background.py owns run_in_background; wait-warm.py owns the long foreground wait and Monitor."""

    def both(self, payload):
        denies = []
        for name, hook in (("wait-warm", HOOK), ("guard-background", GUARD)):
            out = self.run_hook(payload, hook=hook, GUARD_BACKGROUND_LOG=os.path.join(self.tmp, "gb.log"))
            if out:
                self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")
                denies.append(name)
        return denies

    def test_a_background_call_is_guard_backgrounds_alone(self):
        for command in (LOOP, "./gradlew test", "npm run dev & while ! curl -s localhost:5173; do sleep 5; done"):
            with self.subTest(command=command):
                self.assertEqual(self.both(self.call(command=command, background=True)), ["guard-background"])
        self.assertEqual(self.both(self.call(command="npm run dev", background=True)), [])
        self.assertEqual(self.log_lines(), [])

    def test_a_foreground_wait_and_a_monitor_are_wait_warms_alone(self):
        self.assertEqual(self.both(self.call()), ["wait-warm"])
        self.assertEqual(self.both(self.call(tool="PowerShell", command="while ($true) { Start-Sleep 5 }")),
                         ["wait-warm"])
        self.assertEqual(self.both(self.monitor()), ["wait-warm"])

    def test_the_loop_patterns_are_the_same_in_both_hooks(self):
        # one definition of a wait loop: a change to one hook's patterns must reach the other
        mine, theirs = load(HOOK, "wait_warm_under_test"), load(GUARD, "guard_background_under_test")
        for name in ("BASH_LOOP_RE", "PS_LOOP_RE", "PY_LOOP_RE", "HEREDOC_RE"):
            with self.subTest(name=name):
                self.assertEqual((getattr(mine, name).pattern, getattr(mine, name).flags),
                                 (getattr(theirs, name).pattern, getattr(theirs, name).flags))


if __name__ == "__main__":
    unittest.main(verbosity=1)
