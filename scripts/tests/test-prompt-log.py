#!/usr/bin/env python3
"""Tests for claude/hooks/prompt-log.py: the line every typed prompt appends on submit, the
prompts it refuses to log, the caps on an entry and on the file, and the block it prints back
at every session start: a compaction, a resume, a clear and a fork.

Run:
    python test-prompt-log.py

The hook runs the way the harness runs it, as a subprocess with the payload JSON on stdin and
CLAUDE_CHECKPOINT_DIR pointed at a temp folder, so no real checkpoint folder is touched.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
HOOK = os.path.join(ROOT, "claude", "hooks", "prompt-log.py")
SESSION = "abcdef12-3456-7890-abcd-ef1234567890"
STAMP = re.compile(r"^- \d{4}-\d{2}-\d{2} \d{2}:\d{2} ")
HEADER = "Last typed prompts of this session (owner or the analyst relay), verbatim, file "
ENTRY_CAP = 1500
FILE_CAP = 200_000
BLOCK_CAP = 6000
BOM = b"\xef\xbb\xbf"


def run_hook(payload, checkpoint_dir, args=(), **extra_env):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["CLAUDE_CHECKPOINT_DIR"] = checkpoint_dir
    # The hook prints one line in the closing round of a seated session, so a suite run from a
    # seated pane late in the day would read that line as output the cases below forbid. The
    # closing round has its own suite, claude/hooks/tests/test-seats.py.
    for name in ("CLAUDE_ROLE", "CLAUDE_CLOSING_HOUR", "CLAUDE_TEST_NOW", "CLAUDE_PROMPT_LOG_MARKERS"):
        env.pop(name, None)
    env.update(extra_env)
    process = subprocess.run(
        [sys.executable, HOOK] + list(args),
        input=payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    return (process.returncode,
            process.stdout.decode("utf-8", "replace"),
            process.stderr.decode("utf-8", "replace"))


class PromptLogCase(unittest.TestCase):
    """A log in a temporary folder, and the hook run against it; no test of its own."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="prompt-log-")
        self.checkpoints = os.path.join(self.tmp, "cp")
        self.transcript = os.path.join(self.tmp, "proj", "x.jsonl")
        self.log = os.path.join(self.checkpoints, "abcdef12-prompts.md")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def payload(self, prompt, **extra):
        data = {
            "session_id": SESSION,
            "transcript_path": self.transcript,
            "cwd": self.tmp,
            "prompt": prompt,
        }
        data.update(extra)
        return data

    def append(self, prompt, **extra):
        code, out, err = run_hook(self.payload(prompt, **extra), self.checkpoints)
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "", "a UserPromptSubmit hook that prints turns its output into context")
        return out

    def lines(self):
        with open(self.log, encoding="utf-8") as handle:
            return [line for line in handle.read().split("\n") if line]

    def text_of(self, line):
        return line.split(" ", 3)[3]


class PromptLogTest(PromptLogCase):
    # --------------------------------------------------------------- one prompt, one line
    def test_a_prompt_appends_one_stamped_line_and_creates_the_folder(self):
        self.append("  hola\n  dos lineas  ")
        self.assertTrue(os.path.isdir(self.checkpoints), "the checkpoint folder is created")
        lines = self.lines()
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0], STAMP)
        self.assertEqual(self.text_of(lines[0]), "hola dos lineas")

    def test_the_file_is_named_after_the_first_eight_characters_of_the_session(self):
        self.append("uno")
        self.assertEqual(os.listdir(self.checkpoints), ["abcdef12-prompts.md"])

    def test_prompts_accumulate_in_order(self):
        self.append("uno")
        self.append("dos")
        self.assertEqual([self.text_of(line) for line in self.lines()], ["uno", "dos"])

    # --------------------------------------------------------------- what is never logged
    def test_nothing_is_written_for_the_skipped_prompts(self):
        for prompt in ["", "   ", "\n\t ",
                       "/compact",
                       "/context and the rest",
                       "<task-notification>agent x finished</task-notification>",
                       "<system-reminder>do not forget</system-reminder>",
                       "<local-command-stdout>output</local-command-stdout>"]:
            self.append(prompt)
            self.assertFalse(os.path.exists(self.log), "logged a prompt it must skip: %r" % prompt)

    def test_a_subagent_prompt_is_never_logged(self):
        self.append("work on the lane", agent_id="9f3c21", agent_type="implementer-light")
        self.assertFalse(os.path.exists(self.log))

    # --------------------------------------------------------------- the caps
    def test_a_long_prompt_is_cut_at_the_cap_with_the_marker_inside_it(self):
        self.append("x" * 4000)
        text = self.text_of(self.lines()[0])
        self.assertEqual(len(text), ENTRY_CAP)
        self.assertTrue(text.endswith(" [cut]"), text[-20:])
        self.assertEqual(text, "x" * (ENTRY_CAP - len(" [cut]")) + " [cut]")

    def test_a_prompt_at_the_cap_is_left_whole(self):
        self.append("y" * ENTRY_CAP)
        self.assertEqual(self.text_of(self.lines()[0]), "y" * ENTRY_CAP)

    def test_the_file_is_trimmed_to_the_last_bytes_keeping_whole_lines(self):
        os.makedirs(self.checkpoints, exist_ok=True)
        old = "".join("- 2026-09-01 10:00 %s\n" % ("z" * 900) for _ in range(300))
        with open(self.log, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(old)
        self.assertGreater(os.path.getsize(self.log), FILE_CAP)
        self.append("la ultima")
        self.assertLessEqual(os.path.getsize(self.log), FILE_CAP)
        lines = self.lines()
        for line in lines:
            self.assertRegex(line, STAMP, "a partial line survived the trim")
        self.assertEqual(self.text_of(lines[-1]), "la ultima")

    def test_a_tail_without_a_line_boundary_keeps_the_prompt_just_written(self):
        """A log whose last FILE_CAP bytes hold no earlier newline: the only boundary is the
        terminator of the line just appended, so cutting at it would empty the file."""
        os.makedirs(self.checkpoints, exist_ok=True)
        with open(self.log, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("z" * 300_000)
        self.append("la ultima")
        size = os.path.getsize(self.log)
        self.assertGreater(size, 0, "the trim emptied the log")
        self.assertLessEqual(size, FILE_CAP)
        lines = self.lines()
        for line in lines:
            self.assertRegex(line, STAMP, "the trim kept a ragged line")
        self.assertEqual(self.text_of(lines[-1]), "la ultima")
        code, out, err = run_hook(self.payload(""), self.checkpoints, args=["--recover"])
        self.assertEqual(code, 0, err)
        self.assertNotIn("No prompt log", out, "the trim lost the whole log")
        self.assertIn("la ultima", out, "the block came back without the entry that was kept")

    def test_a_file_that_does_not_end_with_a_newline_gets_a_line_of_its_own(self):
        os.makedirs(self.checkpoints, exist_ok=True)
        with open(self.log, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("- 2026-09-01 10:00 sin salto de linea")
        self.append("la siguiente")
        self.assertEqual([self.text_of(line) for line in self.lines()],
                         ["sin salto de linea", "la siguiente"])

    # --------------------------------------------------------------- the BOM PowerShell pipes
    def test_a_payload_behind_a_utf8_bom_is_still_logged(self):
        raw = BOM + json.dumps(self.payload("con bom")).encode("utf-8")
        code, out, err = run_hook(raw, self.checkpoints)
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "")
        self.assertEqual(self.text_of(self.lines()[0]), "con bom")

    def test_recover_reads_a_payload_behind_a_utf8_bom(self):
        self.append("primera")
        raw = BOM + json.dumps(self.payload("")).encode("utf-8")
        code, out, err = run_hook(raw, self.checkpoints, args=["--recover"])
        self.assertEqual(code, 0, err)
        lines = [line for line in out.split("\n") if line]
        self.assertEqual(lines[0], HEADER + self.log + ":")
        self.assertEqual(self.text_of(lines[1]), "primera")

    # --------------------------------------------------------------- reading it back
    def test_recover_prints_the_last_entries_under_the_header(self):
        for index in range(14):
            self.append("prompt numero %d" % index)
        code, out, err = run_hook(self.payload(""), self.checkpoints, args=["--recover"])
        self.assertEqual(code, 0, err)
        lines = [line for line in out.split("\n") if line]
        self.assertEqual(lines[0], HEADER + self.log + ":")
        self.assertEqual(len(lines) - 1, 10, "at most the last ten entries")
        self.assertEqual(self.text_of(lines[1]), "prompt numero 4")
        self.assertEqual(self.text_of(lines[-1]), "prompt numero 13")

    def test_recover_drops_the_oldest_entries_until_the_block_fits(self):
        for index in range(10):
            self.append("%d %s" % (index, "w" * 1200))
        code, out, err = run_hook(self.payload(""), self.checkpoints, args=["--recover"])
        self.assertEqual(code, 0, err)
        self.assertLessEqual(len(out), BLOCK_CAP)
        lines = [line for line in out.split("\n") if line]
        self.assertEqual(lines[0], HEADER + self.log + ":")
        for line in lines[1:]:
            self.assertRegex(line, STAMP)
            self.assertEqual(len(self.text_of(line)), 1 + 1 + 1200, "entries are printed whole")
        self.assertEqual(self.text_of(lines[-1]).split(" ")[0], "9", "the newest entry is kept")
        self.assertGreater(len(lines), 1, "at least one entry still fits")

    def test_recover_without_a_file_says_so_in_one_line(self):
        code, out, err = run_hook(self.payload(""), self.checkpoints, args=["--recover"])
        self.assertEqual(code, 0, err)
        self.assertEqual(out.strip(), "No prompt log for this session at %s." % self.log)
        self.assertEqual(len([line for line in out.split("\n") if line]), 1)
        self.assertFalse(os.path.exists(self.log), "--recover writes nothing")

    def test_recover_on_a_fresh_start_without_a_file_prints_nothing(self):
        """--recover runs at every session start; a new session has no log yet, and only a
        compaction is worth a line saying so."""
        for source in ("startup", "resume", "clear", "fork"):
            code, out, err = run_hook(self.payload("", source=source), self.checkpoints, args=["--recover"])
            self.assertEqual(code, 0, err)
            self.assertEqual(out, "", "a %s with no log printed a line" % source)
        code, out, err = run_hook(self.payload("", source="compact"), self.checkpoints, args=["--recover"])
        self.assertEqual(code, 0, err)
        self.assertIn("No prompt log", out, "a compaction with no log no longer says so")

    def test_recover_on_a_resume_prints_the_last_prompts(self):
        self.append("orden del principio")
        code, out, err = run_hook(self.payload("", source="resume"), self.checkpoints, args=["--recover"])
        self.assertEqual(code, 0, err)
        lines = [line for line in out.split("\n") if line]
        self.assertEqual(lines[0], HEADER + self.log + ":")
        self.assertEqual(self.text_of(lines[1]), "orden del principio")

    def test_recover_prints_nothing_for_an_agent_even_with_a_log(self):
        """An agent's brief is all it reads; the session's typed prompts are not its input."""
        self.append("orden del asiento")
        for extra in ({"agent_id": "a1", "agent_type": "reviewer"}, {"agent_id": "a0000000000000000"}):
            for source in ("compact", "startup"):
                code, out, err = run_hook(self.payload("", source=source, **extra), self.checkpoints,
                                          args=["--recover"])
                self.assertEqual(code, 0, err)
                self.assertEqual(out, "", "an agent payload %r got the prompts at %s" % (extra, source))

    def test_recover_gives_the_prompts_back_to_a_session_started_with_agent(self):
        # `claude --agent reviewer` sends agent_type and no agent_id (hooks reference, Common input fields)
        self.append("orden del asiento")
        code, out, err = run_hook(self.payload("", source="compact", agent_type="reviewer"), self.checkpoints,
                                  args=["--recover"])
        self.assertEqual(code, 0, err)
        lines = [line for line in out.split("\n") if line]
        self.assertEqual(lines[0], HEADER + self.log + ":")
        self.assertEqual(self.text_of(lines[1]), "orden del asiento")

    # --------------------------------------------------------------- never blocks a prompt
    def test_malformed_stdin_exits_zero_and_prints_nothing(self):
        for raw in [b"", b"not json at all", b"{", b'{"prompt": "hola"}', b'{"session_id": null}']:
            code, out, err = run_hook(raw, self.checkpoints)
            self.assertEqual(code, 0, err)
            self.assertEqual(out, "", "printed on a malformed payload: %r" % raw)

    def test_malformed_stdin_in_recover_mode_exits_zero(self):
        code, out, err = run_hook(b"not json", self.checkpoints, args=["--recover"])
        self.assertEqual(code, 0, err)


class RecoverCutTest(PromptLogCase):
    """What --recover prints of an entry that a script or another session sent into the pane."""

    PEER = '<cross-session-message from="s1" from-name="lane-login-0921">%s</cross-session-message>'
    CUT = ("[entries left out, only script or session messages: %d; words typed after an untagged one are in the"
           " file]")

    def shown(self, *prompts, **env):
        for prompt in prompts:
            self.append(prompt)
        code, out, err = run_hook(self.payload(""), self.checkpoints, args=["--recover"], **env)
        self.assertEqual(code, 0, err)
        lines = out.split("\n")
        self.assertEqual(lines[0], HEADER + self.log + ":")
        return [self.text_of(line) if STAMP.match(line) else line for line in lines[1:]]

    def test_the_last_ten_typed_prompts_are_kept_not_the_last_ten_entries(self):
        os.makedirs(self.checkpoints)
        with open(self.log, "w", encoding="utf-8", newline="\n") as handle:
            for index in range(12):
                for text in ("typed %d" % index, self.PEER % "lane landed", "[automated nightly 08:00] 3 rows due"):
                    handle.write("- 2026-09-01 10:%02d %s\n" % (index, text))
        # 20, not 24: the count covers the entries read back to the oldest one shown
        self.assertEqual(["typed %d" % index for index in range(2, 12)] + [self.CUT % 20], self.shown())

    def test_the_file_itself_keeps_every_message(self):
        self.shown("typed", "[automated nightly] 3 rows due")
        self.assertEqual(["typed", "[automated nightly] 3 rows due"], [self.text_of(line) for line in self.lines()])

    def test_a_tagged_message_is_cut_by_its_tags_and_the_words_around_it_stay(self):
        self.assertEqual(["before [message cut: lane landed] after"],
                         self.shown("before " + self.PEER % "lane landed" + " after"))

    def test_a_message_from_a_seat_is_a_relay_and_stays_whole(self):
        for name in ("analyst-1221-0800", "orchestrator"):
            text = '<cross-session-message from="s1" from-name="%s">do the login first</cross-session-message>' % name
            self.assertEqual(text, self.shown(text)[-1])

    def test_a_task_notification_after_typed_words_is_cut(self):
        self.assertEqual(["go on [message cut: agent x done] now"],
                         self.shown("go on <task-notification>agent x done</task-notification> now"))

    def test_an_automated_message_is_cut_to_the_end_of_the_entry(self):
        text = "[automated nightly 08:00] the ledger has rows that are due today and need a decision"
        self.assertEqual(["go [message cut: agent x done] [message cut: the ledger has rows that are due today and need a"
                          " decision]"], self.shown("go <task-notification>agent x done</task-notification> " + text))

    def test_a_marker_inside_typed_words_cuts_nothing(self):
        typed = ("please fix the [automated tests] job, then deploy it to staging, never to production",
                 "<pasted_content>the log I found</pasted_content> rerun the [automated tests] job")
        self.assertEqual(list(typed), self.shown(*typed))
        shutil.rmtree(self.checkpoints)
        named = "ask the deploy-bot: build why it is late"
        self.assertEqual([named], self.shown(named, CLAUDE_PROMPT_LOG_MARKERS="deploy-bot: build"))

    def test_a_long_cut_piece_keeps_sixty_characters(self):
        shown = self.shown("go " + self.PEER % ("w" * 80))
        self.assertEqual(["go [message cut: " + "w" * 60 + "...]"], shown)

    def test_words_typed_after_an_untagged_message_go_with_it_and_the_block_says_so(self):
        """Nothing marks where an untagged message ends, so the block counts the entry it left out."""
        self.assertEqual(["first", self.CUT % 1], self.shown("first", "[automated nightly] 3 rows due yes, do them"))

    def test_an_automated_message_pasted_inside_tags_ends_with_the_tag(self):
        text = "<pasted_content>[automated nightly] 3 rows due</pasted_content> do them"
        self.assertEqual(["[message cut: 3 rows due] do them"], self.shown(text))
        plain = "<pasted_content>the log I found</pasted_content>"
        self.assertEqual(plain, self.shown(plain)[-1])

    def test_a_tag_the_entry_cap_left_open_is_cut_to_the_end(self):
        shown = self.shown("go " + self.PEER % ("w" * 3000))
        self.assertEqual(["go [message cut: " + "w" * 60 + "...]"], shown)

    def test_the_environment_names_more_untagged_markers(self):
        prompts = ("typed about the deploy-bot: it is late", "deploy-bot: build 12 is up", "look (deploy) deploy: no")
        self.assertEqual(list(prompts), self.shown(*prompts))
        shutil.rmtree(self.checkpoints)
        shown = self.shown(*prompts, CLAUDE_PROMPT_LOG_MARKERS=" build-bot: ; deploy-bot: build ;; ")
        self.assertEqual([prompts[0], prompts[2], self.CUT % 1], shown)

    def test_a_session_with_nothing_typed_prints_the_count_alone(self):
        self.assertEqual([self.CUT % 1], self.shown(self.PEER % "lane landed"))


class SettingsWiringTest(unittest.TestCase):
    """The user settings the installer copies wire the hook where its two modes need it."""

    def setUp(self):
        with open(os.path.join(ROOT, "claude", "settings.json"), encoding="utf-8") as handle:
            self.hooks = json.load(handle).get("hooks", {})

    def commands(self, event, source=None):
        found = []
        for entry in self.hooks.get(event, []):
            matcher = entry.get("matcher", "")
            if source is not None and matcher and source not in matcher.split("|"):
                continue
            found += [hook.get("command", "") for hook in entry.get("hooks", [])]
        return found

    def test_every_typed_prompt_is_logged(self):
        wired = [c for c in self.commands("UserPromptSubmit") if "prompt-log.py" in c and "--recover" not in c]
        self.assertEqual(len(wired), 1, "prompt-log.py is not wired once on UserPromptSubmit")

    def test_the_prompts_come_back_at_every_session_start(self):
        """A compaction paraphrases the prompts, and a resume, a clear or a fork opens a window
        without them, so --recover runs on all five sources."""
        for source in ("compact", "startup", "resume", "clear", "fork"):
            wired = [c for c in self.commands("SessionStart", source) if "prompt-log.py" in c and "--recover" in c]
            self.assertEqual(len(wired), 1, "--recover is not wired once for " + source)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    unittest.main(verbosity=2)
