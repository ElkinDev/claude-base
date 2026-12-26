"""PreToolUse hook (Bash, PowerShell): refuse a subagent's call that only waits, and say what to do instead.

A subagent that sits in a waiting loop holds its context open and pays for it on every poll, while a shell of the main
session waits for the same exit file at no cost. inflight.py names such an agent after the fact; this hook refuses the
call itself. On the day before it was written 115 subagents of one session sent 2586 shell calls, and it refuses 376 of
them, one in seven.

What is refused, in a call of a subagent that is not sent with run_in_background:
- a call whose sleeps can add up to more than LIMIT seconds (60), or PHONE_LIMIT (120) when it runs adb: one sleep,
  several, or a loop, counted at its largest number of rounds;
- a loop with a sleep and no bound this hook can read: `until [ -f x ]; do sleep 2; done`. A bound is a count (a
  list, seq, a brace range, a counter that the loop raises) or a clock (SECONDS, `date +%s`, Get-Date);
- a tail -f, Get-Content -Wait, Wait-Process or Wait-Job with no short timeout. A `wait` on jobs that the same call
  started gathers its own work and passes, one job or many, and so do Wait-Job after Start-Job and Wait-Process after
  Start-Process -PassThru; what those jobs sleep counts, the text that Start-Process hands to a shell too, so
  `sleep 90 & wait` is refused, unless the call ends the job first (`kill $M; wait $M`, Stop-Job);
- the kit's wait-marker.sh or wait-marker.ps1 counts like a loop: its seconds, 270 when the call names none;
- the third short poll of one agent within POLL_WINDOW seconds (600). A poll is a call that sleeps and otherwise only
  looks (cat, tail, grep, ls, date, a process list), or one that sleeps LONG_PAUSE seconds (30) or more. A shorter
  pause beside a command that does something, and any call that runs adb, is no poll: a tap, a pause and a look are
  steps of work.
- a wait program that guard-wait.json names (below), when it is asked to wait more than WAIT_LIMIT seconds (240), and the
  third wait of one agent, however short: WAITS (2) is all it has in its life. An agent whose last turn carried more than
  BIG_CONTEXT tokens (100k), read from the end of its transcript, has one wait of BIG_WAIT_LIMIT seconds (60).
The pauses between the tries of real work count in full, as if every try failed: `for i in 1 2 3; do npm ci && break;
sleep 30; done` holds 90 s and is refused. Retry with pauses that stay under the limit, or detach the loop.

A main session, a seat and a session in a terminal pane are never touched: their waits are the design. A subagent is a
payload with a non-empty agent_id, or a transcript_path inside a `subagents` folder, as in wait-warm.py; agent_type
alone is a main session started with --agent.

The command is parsed, not searched. Quoted text, comments, a heredoc that is written to a file and the arguments of
echo or grep are data, so a text that names a sleep passes. What the call hands to another shell is read as a command:
bash -c, a heredoc fed to bash, eval, ssh, adb shell, powershell -Command. A job in the background counts for nothing
until a `wait` gathers it, and a script file never does, since the call does not hold its text: a detached start
(detach.ps1, nohup ... &) passes. In PowerShell every program (adb, npm, gradle, ffmpeg, cmd, bash) is read as Bash
reads it, and a cmdlet that does not only look is work.
A count that cannot be read (a glob, `$(cat list)`, `while read`) is taken as one round, so a pause between two
downloads passes.
Python and node code that the call itself holds (python -c, node -e, a heredoc, a text piped in) is read for its sleeps:
time.sleep and asyncio.sleep, and an awaited promise around setTimeout, each with a number that can be read. Such code is
refused only on a proof that it waits: sleeps one after another whose seconds and rounds can be read (a range, a list
written out, a counter that the loop moves, a clock) and pass the limit, or a while, or a for (;;), with no count and no
clock that does nothing but sleep, print and look for a file. Whatever cannot be told counts for less: jobs side by side
(gather, tasks, threads, a pool, Promise.all, an async callback) are the longest one, never their sum, and any other loop is
one round of its longest sleep. Code that runs adb has the PHONE_LIMIT. A script file is not read.

A program that waits for a file or a clock is a script like any other until guard-wait.json, beside this file, names it
(GUARD_WAIT_SETTINGS moves the file). With no such file nothing changes. One entry for each program:
    {"programs": [{"name": "wait-file.py", "until": "--until", "clock": "%Y%m%d%H%M"},
                  {"name": "*-hold.sh", "seconds": "--seconds"}]}
`name` is the script's file name, * and ? allowed. `until` is the option that holds the clock at which the wait ends, and
`clock` its strptime form (%H:%M when it is left out); `seconds` is the option that holds seconds. The wait is the time to
that clock, and `$(date -d '+4 min' +%Y%m%d%H%M)` is read too. With neither option in the call, a clock among the arguments
is the end, in the form of the entry or as HH:MM: `wait-file.py a.exit 14:30`; of several, the last one. An end that cannot
be read counts as one of the two waits.
A refusal names a settings file that cannot be read.

Settings and log. GUARD_WAIT_OFF=1 turns the hook off for a session started with it. One line per refusal goes to
guard-wait.log beside this file (GUARD_WAIT_LOG moves it): time, agent, agent type, tool, kind, seconds and the start of
the command. The polls of each agent are kept in guard-wait-state/ (GUARD_WAIT_STATE_DIR moves it) for a day, and its waits
on a wait program for a week. Any error
exits 0 with no output, so the hook never blocks by accident.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.environ.get("GUARD_WAIT_SETTINGS") or os.path.join(HERE, "guard-wait.json")


def nothing(payload):
    """True when a payload holds no word of a wait and no name of a wait program. Most calls do, and end here, before the
    imports below are paid. Whatever this cannot tell is left to main()."""
    payload = payload.lower()
    if any(word in payload for word in (b"sleep", b"wait", b"tail", b"timeout", b"\\u00")) or b"read" in payload and b"-t" in payload:
        return False
    try:
        with open(SETTINGS, "rb") as handle:
            text = handle.read().lower()
    except OSError:
        return True
    names = [part.split(b'"')[1:2] for part in text.split(b'"name"')[1:]]
    return text.isascii() and b"\\" not in text and b"[" not in b"".join(sum(names, [])) and all(
        name and max(name[0].replace(b"?", b"*").split(b"*"), key=len) not in payload for name in names)


PAYLOAD = sys.stdin.buffer.read() if __name__ == "__main__" else b""
if __name__ == "__main__" and nothing(PAYLOAD):
    sys.exit(0)

import fnmatch  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402

LIMIT, PHONE_LIMIT = 60, 120
POLL_WINDOW, POLLS = 600, 2  # the polls an agent may send within the window
WAIT_LIMIT, WAITS = 240, 2  # a wait program: the seconds of one wait, and the waits an agent has in its life
BIG_CONTEXT, BIG_WAIT_LIMIT, BIG_WAITS = 100000, 60, 1  # the same two for an agent whose last turn carried more tokens
TAIL_BYTES = 256 * 1024  # how much of a transcript's end is read for that
KEEP = {".txt": 86400, ".waits": 7 * 86400}  # how long the polls and the waits of an agent are kept
LONG_PAUSE = 30  # a call that sleeps this long is a poll whatever else it does
ENDLESS = float("inf")
MARKER, MARKER_CEILING = re.compile(r"(?:^|[\\/])wait-marker\.(?:sh|ps1)$", re.I), 270  # the script's own limit
MAX_STEPS = 20000  # nodes read before the hook gives up and lets the call pass

PYTHON, NODE = re.compile(r"(?:python|pypy)[\d.]*w?|py"), re.compile(r"node(?:js)?|bun|deno")
OUTSIDE = (("node", "node"), ("adb", "adb"), ("python|(?<![a-z])py(?![a-z])", "python"))  # "$PY", when the call does not set it
RUNNERS = {"uv", "poetry", "pipenv", "pdm", "hatch", "rye"}  # uv run wait.py
RUNNER_VALUES = re.compile(r"--(?:with[\w-]*|python|extra|group|package|project|directory|env-file|index[\w-]*)|-[pCP]")
XARGS_VALUES = re.compile(r"-[InPLdsaE]")  # the flags whose value is the next word
ADB = re.compile(r"(?<![\w.-])adb(?:\.exe)?(?![\w.-])", re.I)
KEYWORDS = {"do", "done", "then", "elif", "else", "fi", "esac", "}", ";;"}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
PREFIXES = {"nice", "nohup", "env", "command", "exec", "builtin", "sudo", "setsid", "stdbuf", "winpty", "ionice"}
DECLARES = {"export", "local", "declare", "typeset", "readonly"}
LOOKS = {"cat", "tail", "head", "grep", "egrep", "fgrep", "rg", "ls", "stat", "wc", "date", "echo", "printf", "test", "[",
         "ps", "pgrep", "tasklist", "nvidia-smi", "cut", "sort", "uniq", "tr", "awk", "column", "jq", "nl", "tac",
         "basename", "dirname", "realpath", "du", "df", "uptime", "sed", "find", "true", "false", ":", "break",
         "continue", "exit", "return", "cd", "pwd", "set", "shift", "unset", "sleep", "wait", "read", "type", "which",
         "kill", "netstat", "md5sum", "cmp", "diff"} | DECLARES
WRITES = {"sed": "-i", "sort": "-o", "find": "-delete", "date": "-s"}  # the flag that makes a look a change
OPERATORS = re.compile(r";;&|;;|;&|&&|\|\||\|&|&>>|&>|[;&|()\n]")
REDIRECT = re.compile(r"(?:\d*|\{\w+\})(<<<|<<-|<<|<>|<&|>>|>&|>\||<|>)")
ASSIGN = re.compile(r"([A-Za-z_]\w*)(\+?)=")
VARIABLE = re.compile(r"\$\{(\w+)(?::?-([^{}]*))?\}|\$(\w+)")
KILLS = re.compile(r"-(?:(?:SIG)?(?:HUP|INT|QUIT|ABRT|KILL|PIPE|ALRM|TERM)|1|2|3|6|9|13|14|15)", re.I)  # signals that end
UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "": 1}


class Unreadable(Exception):
    """The command is broken or too deep to read; the call passes."""


def turns(start, limit, step, last):
    """The rounds of a counter that goes from start to limit by step; `last` when it also runs at the limit."""
    way = abs(limit - start) / abs(step)
    return math.floor(way) + 1 if last else math.ceil(way)


# Reading a POSIX command line: words, operators, heredocs, then the shell's own grammar.

def pairs(text):
    """Where the bracket that opens at each place of a PowerShell text closes. Its strings are out of it already."""
    opened, ends = [], {}
    for mark in re.finditer(r"[(){}\[\]]", text):
        if mark.group() in "([{":
            opened.append(mark.start())
        elif opened:
            ends[opened.pop()] = mark.start()
    return ends


def closing(text, start, opened, closed):
    """The index of the bracket that closes the one before `start`, quotes and nested brackets skipped."""
    depth, i = 1, start
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 1
        elif char == "'" and opened == "(":
            i = text.find("'", i + 1)
            if i < 0:
                break
        elif char == '"':
            i = double_quote(text, i + 1)
        elif char == opened:
            depth += 1
        elif char == closed:
            depth -= 1
            if not depth:
                return i
        i += 1
    raise Unreadable


def double_quote(text, i):
    """The index of the double quote that ends the string starting at `i`."""
    while i < len(text):
        if text[i] == "\\":
            i += 1
        elif text[i] == '"':
            return i
        elif text.startswith("$(", i):
            i = closing(text, i + 2, "(", ")")
        i += 1
    raise Unreadable


class Word:
    """One word of a command: its text without quotes, whether any of it was quoted, and what it runs in $( )."""
    __slots__ = ("text", "quoted", "runs", "start", "end")

    def __init__(self, start):
        self.text, self.quoted, self.runs, self.start, self.end = "", False, [], start, start


class Mark:
    """An operator, a redirection (with the heredoc's body once it is read) or an arithmetic or [[ ]] test."""
    __slots__ = ("kind", "text", "body", "start", "end")

    def __init__(self, kind, text, start, end):
        self.kind, self.text, self.body, self.start, self.end = kind, text, None, start, end


def expansion(text, i, word):
    """Take the $( ), ${ } or backtick expansion at `i` into the word; the index after it."""
    if text.startswith("$((", i):
        end = closing(text, i + 2, "(", ")")
    elif text.startswith("$(", i):
        end = closing(text, i + 2, "(", ")")
        word.runs.append(text[i + 2:end])
    elif text.startswith("${", i):
        end = closing(text, i + 2, "{", "}")
    elif text[i] == "`":
        end = i + 1
        while end < len(text) and text[end] != "`":
            end += 2 if text[end] == "\\" else 1
        if end >= len(text):
            raise Unreadable
        word.runs.append(text[i + 1:end])
        word.text += "$(" + text[i + 1:end] + ")"
        return end + 1
    else:
        word.text += text[i]
        return i + 1
    word.text += text[i:end + 1]
    return end + 1


def read_word(text, i):
    """The word at `i`, which ends at a blank or an operator."""
    word = Word(i)
    size = len(text)
    while i < size:
        char = text[i]
        if char in " \t\r\n;&|()<>":
            if char in "<>" and text.startswith("(", i + 1) and i == word.start:  # <( ... ): it runs a command
                end = closing(text, i + 2, "(", ")")
                word.runs.append(text[i + 2:end])
                word.text, i = word.text + "/dev/fd/63", end + 1
                continue
            break
        if char == "\\":
            word.quoted = True
            if not text.startswith("\n", i + 1):
                word.text += text[i + 1:i + 2]
            i += 2
        elif char == "'":
            end = text.find("'", i + 1)
            if end < 0:
                raise Unreadable
            word.quoted, word.text, i = True, word.text + text[i + 1:end], end + 1
        elif char == '"':
            end = double_quote(text, i + 1)
            word.quoted, i = True, i + 1
            while i < end:
                if text[i] == "\\" and text[i + 1] in '$`"\\\n':
                    word.text += text[i + 1].replace("\n", "")
                    i += 2
                elif text[i] in "$`":
                    i = expansion(text, i, word)
                else:
                    word.text += text[i]
                    i += 1
            i = end + 1
        elif char in "$`":
            i = expansion(text, i, word)
        else:
            word.text += char
            i += 1
    word.end = i
    return word


def tokens(text):
    """The words and marks of a command line. A heredoc's body goes to its mark and is no part of the line."""
    out, open_docs, i, size = [], [], 0, len(text)
    fresh = True  # at the place where a command starts
    while i < size:
        char = text[i]
        if char in " \t\r":
            i += 1
            continue
        if text.startswith("\\\n", i):
            i += 2
            continue
        if char == "#":
            i = text.find("\n", i)
            if i < 0:
                break
            continue
        if fresh and text.startswith("((", i):
            end = closing(text, i + 1, "(", ")")
            if text[end - 1] == ")":
                out.append(Mark("test", text[i:end + 1], i, end + 1))
                fresh, i = False, end + 1
                continue
        redirect = REDIRECT.match(text, i)
        if redirect and not text.startswith("(", redirect.end()):
            mark = Mark("redirect", redirect.group(1), i, redirect.end())
            i = redirect.end()
            while i < size and text[i] in " \t":
                i += 1
            target = read_word(text, i)
            i = mark.end = target.end
            mark.body = target
            if mark.text in ("<<", "<<-"):
                open_docs.append((mark, target.text))
            out.append(mark)
            continue
        operator = OPERATORS.match(text, i)
        if operator:
            name = operator.group()
            if name.startswith("&>"):
                mark = Mark("redirect", ">", i, operator.end())
                i = operator.end()
                while i < size and text[i] in " \t":
                    i += 1
                mark.body = read_word(text, i)
                i = mark.body.end
                out.append(mark)
                continue
            out.append(Mark("operator", name, i, operator.end()))
            i, fresh = operator.end(), True
            if name == "\n":
                for mark, tag in open_docs:
                    body = []
                    while i < size:
                        end = text.find("\n", i)
                        end = size if end < 0 else end
                        line, i = text[i:end], end + 1
                        if (line.strip("\t\r") if mark.text == "<<-" else line.rstrip("\r")) == tag:
                            break
                        body.append(line)
                    mark.body = "\n".join(body)
                open_docs = []
            continue
        word = read_word(text, i)
        if word.end == i:
            raise Unreadable
        if text.startswith("(", word.end) and re.fullmatch(r"[A-Za-z_]\w*\+?=", word.text):  # an array: a=(1 2 3)
            word.end = closing(text, word.end + 1, "(", ")") + 1
        if fresh and word.text == "[[":
            end = re.compile(r"\s\]\](?=[\s;&|)]|$)").search(text, i)
            if not end:
                raise Unreadable
            out.append(Mark("test", text[i:end.end()], i, end.end()))
            i = end.end()
        else:
            out.append(word)
            i = word.end
        fresh = fresh and not word.quoted and (word.text in KEYWORDS or word.text in (
            "if", "while", "until", "!", "time", "{", "for") or bool(ASSIGN.match(word.text)))
    for mark, _ in open_docs:
        mark.body = ""
    return out


class Parser:
    """The shell grammar as nested tuples, so that a loop, a branch or a function is read as the shell reads it."""

    def __init__(self, text):
        self.text, self.items, self.at = text, tokens(text), 0

    def operator(self, *names):
        item = self.items[self.at] if self.at < len(self.items) else None
        return isinstance(item, Mark) and item.kind == "operator" and item.text in names

    def keyword(self, *names):
        item = self.items[self.at] if self.at < len(self.items) else None
        return isinstance(item, Word) and not item.quoted and item.text in names

    def expect(self, name):
        if not (self.keyword(name) or self.operator(name)):
            raise Unreadable
        self.at += 1

    def lines(self):
        while self.operator("\n", ";"):
            self.at += 1

    def program(self):
        node = self.sequence()
        if self.at < len(self.items):
            raise Unreadable
        return node

    def sequence(self):
        """Commands up to a word or an operator that closes the construct around them."""
        parts = []
        self.lines()
        while self.at < len(self.items) and not self.keyword(*KEYWORDS) and not self.operator(")", ";;", ";&", ";;&"):
            node = self.pipeline()
            behind = self.operator("&")
            parts.append((node, behind))
            if self.operator("&", ";", "\n", "&&", "||"):
                self.at += 1
                self.lines()
            elif self.at < len(self.items) and not self.keyword(*KEYWORDS) and not self.operator(")", ";;", ";&", ";;&"):
                raise Unreadable
        return ("sequence", parts)

    def pipeline(self):
        parts = [self.command()]
        while self.operator("|", "|&"):
            self.at += 1
            self.lines()
            parts.append(self.command())
        return parts[0] if len(parts) == 1 else ("pipe", parts)

    def slice(self, first, last):
        """The source of the items from `first` up to `last`, heredoc bodies left out by the item bounds."""
        return " ".join(self.text[item.start:item.end] for item in self.items[first:last])

    def body(self, opened, closed):
        self.lines()
        self.expect(opened)
        first = self.at
        node = self.sequence()
        text = self.slice(first, self.at)
        self.expect(closed)
        return node, text

    def command(self):
        while self.keyword("time", "!"):
            self.at += 1
            if self.keyword("-p"):
                self.at += 1
        node = self.compound()
        if node is None:
            return self.simple()
        while self.at < len(self.items) and isinstance(self.items[self.at], Mark) and self.items[self.at].kind == "redirect":
            self.at += 1
        return node

    def compound(self):
        if self.at >= len(self.items):
            raise Unreadable
        item = self.items[self.at]
        if isinstance(item, Mark):
            if item.kind == "test":
                self.at += 1
                return ("test",)
            if self.operator("("):
                self.at += 1
                node = self.sequence()
                self.expect(")")
                return ("subshell", node)
            return None
        if item.quoted:
            return None
        if item.text == "{":
            self.at += 1
            node = self.sequence()
            self.expect("}")
            return node
        if item.text in ("while", "until"):
            self.at += 1
            first = self.at
            condition = self.sequence()
            test = self.slice(first, self.at)
            body, text = self.body("do", "done")
            return ("loop", item.text, condition, body, test, text)
        if item.text in ("for", "select"):
            return self.for_loop()
        if item.text == "if":
            self.at += 1
            parts, branches = [self.sequence()], []
            self.expect("then")
            branches.append(self.sequence())
            while self.keyword("elif"):
                self.at += 1
                parts.append(self.sequence())
                self.expect("then")
                branches.append(self.sequence())
            if self.keyword("else"):
                self.at += 1
                branches.append(self.sequence())
            self.expect("fi")
            return ("branch", parts, branches)
        if item.text == "case":
            return self.case()
        following = self.items[self.at + 1:self.at + 3]
        if item.text == "function" or (len(following) == 2 and [getattr(mark, "kind", "") for mark in following]
                                       == ["operator"] * 2 and [mark.text for mark in following] == ["(", ")"]):
            self.at += item.text == "function"
            name = self.items[self.at].text
            self.at += 1
            if self.operator("("):
                self.at += 1
                self.expect(")")
            self.lines()
            return ("function", name, self.command())
        return None

    def for_loop(self):
        self.at += 1
        item = self.items[self.at] if self.at < len(self.items) else None
        self.at += 1
        if isinstance(item, Mark):  # for ((i=0; i<14; i++))
            if item.kind != "test":
                raise Unreadable
            body, _ = self.body("do", "done")
            return ("count", item.text, body)
        words = None
        self.lines()
        if self.keyword("in"):
            self.at += 1
            words = []
            while self.at < len(self.items) and isinstance(self.items[self.at], Word):
                words.append(self.items[self.at])
                self.at += 1
        body, _ = self.body("do", "done")
        return ("for", item.text, words, body)

    def case(self):
        self.at += 2
        self.lines()
        self.expect("in")
        branches = []
        self.lines()
        while not self.keyword("esac"):
            while not self.operator(")"):
                self.at += 1
                if self.at >= len(self.items):
                    raise Unreadable
            self.at += 1
            branches.append(self.sequence())
            if self.operator(";;", ";&", ";;&"):
                self.at += 1
            self.lines()
        self.expect("esac")
        return ("branch", [], branches)

    def simple(self):
        words, redirects = [], []
        while self.at < len(self.items):
            item = self.items[self.at]
            if isinstance(item, Mark):
                if item.kind != "redirect":
                    break
                redirects.append(item)
            else:
                words.append(item)
            self.at += 1
        if not words and not redirects:
            raise Unreadable
        return ("simple", words, redirects)


# What a command waits, at most.

class Reader:
    """The seconds a command can wait, with what it learns on the way: variables, functions, jobs, adb and work."""

    def __init__(self, waits=()):
        self.waits, self.reached = waits, 0  # the wait programs, and the seconds to the last end that one of them waits for
        self.values, self.functions = {}, {}
        self.jobs = []  # (the seconds, what has no end, its names) of each background job that no `wait` gathered yet
        self.last, self.started = "", 0  # the name of the last job, which is what $! holds, and how many there were
        self.strings, self.programs = [], {}  # PowerShell: the quoted texts, and the program a variable names
        self.tables = {}  # PowerShell: the arguments that a hash table holds, for a splat
        self.job_id = -1  # PowerShell: the number of the last job; each one takes two, 1, 3, 5
        self.phone = self.works = False
        self.endless = ""  # what has no end, for the refusal's text
        self.steps = 0

    def forever(self, what):
        self.endless = self.endless or what
        return ENDLESS

    def posix(self, text):
        return self.wait(Parser(text).program())

    def spend(self):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise Unreadable

    def wait(self, node):
        self.spend()
        return getattr(self, "do_" + node[0])(*node[1:])

    def do_sequence(self, parts):
        total = 0
        for node, behind in parts:
            if behind:
                self.start(self.wait, node)
            else:
                total += self.wait(node)
        return total

    def start(self, read, *what, name=""):
        """A job in the background: what it waits counts once it is gathered."""
        kept, self.endless = self.endless, ""
        seconds = read(*what)
        self.started += 1
        self.last = name or "job#%d" % self.started
        self.jobs.append((seconds, self.endless, self.last))
        self.endless = kept

    def kill(self, arguments):
        """`kill`: a job it names is gone, so a `wait` behind it does not last. Signal 0 only asks, and STOP or CONT
        ends nothing."""
        text = " ".join(arguments)
        parts = re.sub(r"^-[sn]\s+", "-", text).split()
        if parts and re.match(r"-\w", parts[0]) and not KILLS.fullmatch(parts.pop(0)):
            return
        names = [name for _, _, name in self.jobs if name]
        gone = set(names if "$(jobs -p" in text else [part.lstrip("-") for part in parts])
        for part in parts:  # %2 is the second job, %% the last
            place = re.fullmatch(r"%(?:(\d+)|[%+]?)", part)
            if place:
                gone.update(names[int(place.group(1)) - 1:][:1] if place.group(1) else names[-1:])
        self.stop(gone)

    def stop(self, names):
        names = set(names)
        self.jobs = [job if names.isdisjoint(job[2].split()) else (0, "", job[2]) for job in self.jobs]

    def gather(self, limit=ENDLESS):
        """The most that a `wait` on the jobs of this call can take beside their work. What it took is not counted
        again by the next `wait`; what a timeout cut off is."""
        seconds, what, name = max(self.jobs, default=(0, "", ""))
        if seconds > limit:
            self.jobs = [(seconds - limit, what, name)]
            return limit
        self.endless = self.endless or what
        self.jobs = [(0, "", "")] if self.jobs else []
        return seconds

    def do_pipe(self, parts):
        total, text = 0, None
        for part in parts:
            if text and part[0] == "simple":
                given = Mark("redirect", "<<", 0, 0)
                given.body = text
                part = part[:2] + (part[2] + [given],)  # a redirection of its own stands first
            total, text = max(total, self.wait(part)), self.printed(part)
        return total

    def printed(self, part):
        """The text that a cat of a heredoc, an echo or a printf hands on, or None."""
        words = [word.text for word in part[1]] if part[0] == "simple" else []
        if words == ["cat"]:
            return next((mark.body for mark in part[2] if isinstance(mark.body, str)), None)
        if words[:1] in (["echo"], ["printf"]):
            return self.fill(" ".join(words[1 + (words[1:2] in (["-e"], ["-n"])):])).replace("\\n", "\n")
        return None

    def do_subshell(self, node):
        kept, self.jobs = self.jobs, []
        try:
            return self.wait(node)
        finally:
            self.jobs = kept

    def do_test(self):
        return 0

    def do_function(self, name, body):
        self.functions[name] = body
        return 0

    def do_branch(self, conditions, branches):
        return sum([self.wait(part) for part in conditions]) + max([self.wait(part) for part in branches] or [0])

    def do_for(self, name, words, body):
        items = 0
        literal = []
        for word in words or []:
            size = self.items(word)
            items += size
            literal.append(word.text if size == 1 and not VARIABLE.search(word.text) else None)
        if literal and None not in literal and len(literal) <= 64:  # for s in 10 20 40; do sleep $s
            total = 0
            for text in literal:
                self.values[name] = text
                total += self.wait(body)
            self.values.pop(name, None)
            return total
        self.values.pop(name, None)
        each = self.wait(body)
        return each * max(items, 1) if each else 0

    def items(self, word):
        """How many items a word of a for list makes; 1 when it cannot be read."""
        text = word.text.strip()
        counted = re.fullmatch(r"\$\(\s*seq\s+([^()|;&]*(?:\(\([^()]*\)\))?[^()|;&]*)\)", text)
        if counted:
            numbers = [self.number(part) for part in self.fill(counted.group(1)).replace('"', "").split()
                       if not re.match(r"-[a-zA-Z]", part)]
            if not numbers or None in numbers or len(numbers) > 3:
                return 1
            first, step = (1 if len(numbers) == 1 else numbers[0]), (numbers[1] if len(numbers) == 3 else 1)
            return max(0, int((numbers[-1] - first) // step) + 1) if step else 1
        if word.quoted:
            return 1
        spread = re.fullmatch(r"\{(-?\d+)\.\.(-?\d+)(?:\.\.-?(\d+))?\}", self.fill(text))
        if spread:
            return abs(int(spread.group(2)) - int(spread.group(1))) // (int(spread.group(3) or 1) or 1) + 1
        if re.fullmatch(r"\$\{?\w+\}?", text):
            return len(self.fill(text).split()) or 1
        return 1

    def do_count(self, test, body):
        """for ((i=0; i<14; i++))"""
        each = self.wait(body)
        if not each:
            return 0
        start = re.search(r"([A-Za-z_]\w*)\s*=\s*(-?\d+)", test)
        if start:
            self.values[start.group(1)] = start.group(2)
        rounds, _ = self.bounds("while", test, "")
        return each * rounds if rounds < ENDLESS else self.forever("a loop with a sleep and no bound")

    def do_loop(self, kind, condition, body, test, text):
        before = dict(self.values)
        each = self.wait(condition) + self.wait(body)
        after, self.values = self.values, before
        rounds, seconds = self.bounds(kind, test, text)
        self.values = after
        if not each:
            return 0
        if re.match(r"\s*(?:\w+=\S*\s+)*read\b(?!.*\s-t)", test):  # as many rounds as the input has lines
            return each
        if rounds == seconds == ENDLESS:
            return self.forever("a loop with a sleep and no bound")
        return min(each * rounds, max(seconds, 0))

    def bounds(self, kind, test, text):
        """(the most rounds, the most seconds) of a loop, each ENDLESS when nothing sets it. A bound is a comparison in
        the condition, or one in the body that leads to break, exit or return."""
        rounds = seconds = ENDLESS
        whole = test + "\n" + text
        operand = r"(\$\(\(.*?\)\)(?!\))|\$\([^()]*\)|\$?\{?[A-Za-z_]\w*(?::?-\w+)?\}?(?:\+\+|--)?|(?:\+\+|--)\w+|-?\d+)"
        dashed = re.compile(operand + r"\"?\s+-(lt|le|gt|ge|eq|ne)\s+\"?" + operand)
        signed = re.compile(operand + r"\s*(<=|>=|==|!=|<|>)\s*" + operand)
        found = []
        for source, counts in ((test, True), (text, False)):
            matches = list(dashed.finditer(source))
            for brackets in re.finditer(r"(?<!\$)\(\((.*?)\)\)", source, re.S):
                matches += signed.finditer(source, brackets.start(1), brackets.end(1))
            found += [m.groups() + (counts and kind == "while",) for m in matches
                      if counts or re.search(r"\b(?:break|exit|return)\b", source[m.end():m.end() + 160])]
        for left, sign, right, stays in found:
            if re.fullmatch(r"-?\d+", left):
                left, right = right, left
            limit = self.number(right)
            name = re.search(r"[A-Za-z_]\w*", left)
            if limit is None or not name:
                continue
            clock = r"\bSECONDS\b|\bdate\s+\+%s(?!\w|%)"
            if re.search(clock, left) or re.search(r"\b%s=[^;\n]*(?:%s)" % (name.group(), clock), whole):
                seconds = min(seconds, limit - (self.number(left) or 0))
                continue
            step = self.step(name.group(), whole)
            if step:
                start = self.number(self.values.get(name.group(), "0"))
                last = sign in (("le", "ge", "<=", ">=") if stays else ("gt", "lt", ">", "<"))  # one more, at the bound
                rounds = min(rounds, turns(start or 0, limit, step, last))
        return rounds, seconds

    @staticmethod
    def step(name, text):
        """How much a round of the loop adds to a counter or takes from it, or 0 when it does not."""
        plain = text.replace('"', "")
        if re.search(r"(?:\+\+|--)%s\b|\b%s(?:\+\+|--)" % (name, name), plain):
            return 1
        moved = re.search(r"\b%s\s*[+-]=\s*(\d+)|\b%s=\$(?:\(\(|\(expr)\s*\$?\{?%s\}?\s*[+-]\s*(\d+)" % ((name,) * 3), plain)
        return int(moved.group(1) or moved.group(2)) if moved else 0

    def fill(self, text):
        """The text with the variables this command set put in; an unknown one stays as it is written."""
        def value(match):
            name = match.group(1) or match.group(3)
            known = self.values.get(name, match.group(2))
            return match.group() if known is None else known
        return VARIABLE.sub(value, text.replace("$!", self.last or "$!")) if "$" in text else text

    def number(self, text):
        """The value of a number or of shell arithmetic; the clock and SECONDS are 0, so a deadline is its distance."""
        text = re.sub(r"\$\(\s*date\s+\+%s\s*\)", "0", str(text).replace('"', ""))
        text = self.fill(text.replace("$((", "((").replace("$SECONDS", "0"))
        text = re.sub(r"\b(?:SECONDS)\b", "0", text)
        text = re.sub(r"\b[A-Za-z_]\w*\b", lambda m: self.values.get(m.group(), m.group()), text).strip()
        if re.fullmatch(r"-?\d+(?:\.\d*)?|-?\.\d+", text):
            return float(text) if "." in text else int(text)
        if len(text) > 120 or "**" in text or not re.fullmatch(r"[\d\s+\-*/%()]+", text):
            return None
        try:
            return eval(text.replace("/", "//"), {"__builtins__": {}})  # digits, operators and brackets only
        except (SyntaxError, ArithmeticError, TypeError):
            return None

    def assign(self, word):
        match = ASSIGN.match(word.text)
        if not match:
            return False
        value = word.text[match.end():]
        number = self.number(value) if re.search(r"\$\(\(|\$\(\s*date|SECONDS", value) else None
        self.values[match.group(1)] = self.fill(value) if number is None else str(number)
        return True

    def nested(self, text, phone_shell=False):
        """The wait of a text that another shell runs: its variables and jobs are its own."""
        kept = self.values, self.functions, self.jobs
        self.values, self.functions, self.jobs = dict(self.values), dict(self.functions), []
        try:
            return self.posix(text)
        except Unreadable:
            if phone_shell:
                return 0
            raise
        finally:
            self.values, self.functions, self.jobs = kept

    def do_simple(self, words, redirects):
        total = 0
        for word in words + [mark.body for mark in redirects if isinstance(mark.body, Word)]:
            for run in word.runs:
                total += self.nested(run)
        while words and self.assign(words[0]):
            words = words[1:]
        if not words:
            return total
        first = self.fill(words[0].text)
        arguments = [self.fill(word.text) for word in words[1:]]
        if not words[0].quoted and words[0].text.startswith("$") and " " in first.strip():  # A="adb -s 1"; $A shell
            parts = first.split()
            first, arguments = parts[0], parts[1:] + arguments
        stdin = next((mark.body.text if isinstance(mark.body, Word) else mark.body for mark in redirects
                      if mark.text in ("<<", "<<-", "<<<")), None)
        writes = any(mark.text in (">", ">>", ">|") and mark.body.text.lower() not in ("/dev/null", "nul", "$null")
                     and not mark.body.text.startswith("&") for mark in redirects)
        return total + self.run(first, arguments, stdin, writes, words[1:])

    def run(self, name, arguments, stdin, writes, words=()):
        """The wait of one command from its name and its arguments."""
        name = re.split(r"[\\/]", name)[-1].lower()
        name = name[:-4] if name.endswith(".exe") else name
        if name.startswith("$"):
            name = next((program for part, program in OUTSIDE if re.search(part, name)), name)
        script = next((i for i, part in enumerate(arguments) if not part.startswith("-")), None)
        checks = r"-(?!login)[a-z]*n[a-z]*" if name in SHELLS else "-c|--check" if NODE.fullmatch(name) else r"(?!)"
        if any(re.fullmatch(checks, part) for part in arguments[:script]):  # bash -n: the script is read, not run
            self.works = True
            return 0
        if name in SHELLS | {".", "source"} and script is not None and MARKER.search(arguments[script]):
            return self.marker(arguments[script + 1:])
        if MARKER.search(name):
            return self.marker(arguments)
        script, given, code = launched(name, arguments, stdin)
        asked = self.program(script, given)
        if asked is not None:
            self.works = True
            return asked
        if name == "timeout":
            if any(re.fullmatch(r"//?t", part, re.I) for part in arguments):  # Windows' own: a sleep
                return next((float(part) for part in arguments if re.fullmatch(r"\d+", part)), 0)
            while arguments and arguments[0].startswith("-"):
                arguments = arguments[2 if arguments[0] in ("-k", "-s") else 1:]
            if len(arguments) < 2:
                return 0
            kept, self.endless, reached = self.endless, "", self.reached
            wait, limit = self.run(arguments[1], arguments[2:], stdin, writes), self.duration(arguments[0])
            if limit and wait > limit:
                self.endless, wait, self.reached = kept, limit, min(self.reached, reached + limit)
            self.endless = self.endless or kept
            return wait
        if name in PREFIXES:
            while arguments and (arguments[0].startswith("-") or ASSIGN.match(arguments[0])):
                arguments = arguments[2 if arguments[0] in ("-n", "-u") else 1:]
            return self.run(arguments[0], arguments[1:], stdin, writes) if arguments else 0
        if name == "xargs" or name in RUNNERS and "run" in arguments:
            self.works = True
            values = XARGS_VALUES if name == "xargs" else RUNNER_VALUES
            arguments = arguments if name == "xargs" else arguments[arguments.index("run") + 1:]
            while arguments and re.match(r"-.", arguments[0]):
                arguments = arguments[2 if values.fullmatch(arguments[0]) else 1:]
            if arguments and name != "xargs" and re.search(r"\.pyw?$|^-$", arguments[0]):
                arguments = ["python"] + arguments
            return self.run(arguments[0], arguments[1:], None if name == "xargs" else stdin, writes) if arguments else 0
        if name in self.functions:
            kept = {key: self.values.get(key) for key in "123456789"}
            self.values.update(zip("123456789", arguments))
            body = self.functions.pop(name)  # a function that calls itself is read once
            wait = self.wait(body)
            self.functions[name] = body
            for key, value in kept.items():
                self.values.pop(key, None) if value is None else self.values.update({key: value})
            return wait
        if name in DECLARES:
            for word in words:
                self.assign(word)
        if PYTHON.fullmatch(name) or NODE.fullmatch(name):
            sleeps = python_sleeps if PYTHON.fullmatch(name) else node_sleeps
            seconds, bare, phone = sleeps(code, self.spend) if re.search(r"sleep|setTimeout|adb", code, re.I) else (0, False, False)
            self.works, self.phone = self.works or not bare, self.phone or phone
            return self.forever("a loop with a sleep and no bound") if seconds == ENDLESS else seconds
        looks = name in LOOKS and not writes and not any(
            part.startswith(WRITES.get(name, "\0")) for part in arguments)
        if name in ("powershell", "pwsh"):
            return self.powershell(arguments, stdin)
        if not looks:
            self.works = True
        if name == "sleep":
            return sum(self.duration(part) or self.number(part) or 0 for part in arguments)
        if name == "tail":
            flags = arguments[:arguments.index("--")] if "--" in arguments else arguments
            if any(re.fullmatch(r"-[0-9a-eg-zA-EG-Z]*[fF]|--follow(?:=\w+)?", part) for part in flags):
                return self.forever("a tail -f, which never ends")
            return 0
        if name == "wait":
            return self.gather()
        if name == "kill":
            self.kill(arguments)
        if name == "read":
            limits = [self.duration(after) for part, after in zip(arguments, arguments[1:]) if part == "-t"]
            return limits[0] or 0 if limits and stdin is None else 0
        if name in SHELLS:
            while arguments and arguments[0].startswith("-"):
                if re.fullmatch(r"-[a-z]*c", arguments[0]):
                    return self.nested(arguments[1]) if len(arguments) > 1 else 0
                if arguments[0] == "-s":
                    arguments = []
                    break
                arguments = arguments[2 if arguments[0] == "-o" else 1:]
            return self.nested(stdin) if stdin and not arguments else 0
        if name == "eval":
            return self.posix(" ".join(arguments))
        if name == "cmd" and len(arguments) > 1 and re.fullmatch(r"//?c", arguments[0], re.I):
            return self.nested(" ".join(arguments[1:]), True)
        if name == "ssh":
            while arguments and arguments[0].startswith("-"):
                arguments = arguments[2 if re.fullmatch(r"-[ioplFJbcEmLRDW]", arguments[0]) else 1:]
            return self.nested(" ".join(arguments[1:]), True)
        if name == "adb":
            self.phone = True
            if "shell" in arguments:
                return self.nested(" ".join(arguments[arguments.index("shell") + 1:]), True)
        return 0

    def marker(self, arguments):
        """wait-marker.sh <file> [seconds]: a limit that cannot be read is taken as the script's own."""
        if len(arguments) != 2:
            return MARKER_CEILING if len(arguments) == 1 else 0  # 0: it prints its usage and ends
        seconds = self.number(arguments[1])
        if seconds is None:
            return MARKER_CEILING if "$" in arguments[1] else 0
        return max(0, min(seconds, MARKER_CEILING))

    def program(self, script, arguments):
        """The seconds that a wait program of the settings is asked for, None when the script is none of them. An end
        that cannot be read counts as one second, so that the call is still a wait."""
        known = next((entry for entry in self.waits if script and fnmatch.fnmatch(script, entry["name"].lower())), None)
        if known is None:
            return None
        if {"-h", "--help", "--version"}.intersection(arguments):
            return 0
        ends, form = [], known.get("clock") or "%H:%M"
        for part, after in zip(arguments, arguments[1:] + [""]):
            flag, sign, value = part.partition("=")
            value = value if sign else after
            if flag == known.get("until"):
                ends.append(self.clock(value, form))
            elif flag == known.get("seconds"):
                asked = self.duration(value) or self.number(value)
                ends.append(None if asked is None else self.reached + asked)
        if ends:
            end = min([end for end in ends if end is not None], default=None)
        else:  # none of its options: the last clock among the arguments
            end = max([self.clock(part, way, True) or 0 for part in arguments for way in (form, "%H:%M")], default=0) or None
        if end is None:
            return 1
        further, self.reached = max(0, end - self.reached), max(end, self.reached)
        return further

    def clock(self, text, form, exact=False):
        """The seconds from the start of the call to a clock, 202701311530 or $(date -d '+4 min' +%Y%m%d%H%M), which counts from
        the end of the waits before it, or None when it cannot be read. `exact`: a number that only happens to fit the form, a
        day or a job, is no clock."""
        now, moved = time.time(), 0
        date = re.fullmatch(r"\$\(\s*date\b([^()]*)\)", text.strip())
        if date:
            shown = re.search(r"['\"]\+(%[^'\"]+)['\"]|\+(%\S+)", date.group(1))
            moved = re.search(r"(?:-d|--date)[\s=]*['\"]?\s*(?:now\s*)?\+?\s*(\d+)\s*(s|mi|h|d)|-v\s*\+(\d+)([SMHd])", date.group(1))
            if not shown or not moved and re.search(r"(?:^|\s)-", date.group(1)):
                return None
            moved = int(moved.group(1) or moved.group(3)) * UNITS[(moved.group(2) or moved.group(4))[0].lower()] if moved else 0
            text = time.strftime(shown.group(1) or shown.group(2), time.localtime(now + moved))
        try:
            said = time.strptime(text.strip(), form)
            if exact and time.strftime(form, said) not in (text.strip(), "0" + text.strip()):
                return None
            moment = time.mktime(said if said.tm_year != 1900 else time.localtime(now)[:3] + said[3:6] + (0, 0, -1))
        except (ValueError, OverflowError):
            return None
        if said.tm_year == 1900 and moment < now - 43200:  # an hour with no date: the next time the clock shows it
            moment += 86400
        return max(0, moment - now) + (self.reached if date else 0)

    @staticmethod
    def duration(text):
        if text in ("infinity", "inf"):
            return ENDLESS
        match = re.fullmatch(r"(\d+(?:\.\d*)?|\.\d+)([smhd]?)", text)
        return float(match.group(1)) * UNITS[match.group(2)] if match else None

    # PowerShell: strings, comments and here-strings are taken out first, then blocks are read by their brackets.

    def powershell(self, arguments, stdin):
        """The wait of a powershell.exe call: what -Command holds. A script file is not read."""
        i = 0
        while i < len(arguments):
            part = arguments[i].lower()
            if part in ("-", "-command", "-c") and arguments[i + 1:] in ([], ["-"]):
                return self.script(stdin or "")
            if re.fullmatch(r"-c(?:o\w*)?", part):
                return self.script(" ".join(arguments[i + 1:]))
            if part.startswith("-f") or part.endswith(".ps1"):  # a script file, of which only wait-marker is known
                script = arguments[i + part.startswith("-f"):]
                return self.run(script[0], script[1:], None, False) if script else 0
            if re.match(r"-e(?!x|p)", part):  # -EncodedCommand
                break
            if not part.startswith("-"):
                return self.script(" ".join(arguments[i:]))
            i += 2 if re.match(r"-(?:ex|ep|w|v|in|out|cu)", part) else 1
        self.works = True
        return 0

    def script(self, text):
        """The wait of a PowerShell text. A quoted text becomes "<its place in self.strings>", so no rule reads it."""
        def taken(match):
            if match.group()[0] in "#<":
                return " "
            self.strings.append(re.sub(r"^@?['\"]|['\"]@?$", "", match.group()))
            return '"%d"' % (len(self.strings) - 1)
        text = re.sub(r"`\r?\n", " ", PS_DATA.sub(taken, text))
        # A command starts right behind its mark. A line break behind a } ends the statement, unless a pipe follows.
        text = re.sub(r"(?<=[;|{(\n=&])\s+|(?<=})(?:\s+(?=\|)|[^\S\n]+)", "", text.strip())
        for name, value in re.findall(r"\$(\w+)\s*=([^;\n]*)", text):  # $adb = "...\\adb.exe"; & $adb shell
            found = re.findall(r'"(\d+)"|\bGet-Command\s+([\w.:\\/-]+)', value, re.I)
            if found:
                self.programs[name.lower()] = self.strings[int(found[-1][0])] if found[-1][0] else found[-1][1]
        for name, value in re.findall(r"\$(\w+)\s*=\s*(-?\d+)\b", text):
            self.values.setdefault("ps " + name.lower(), value)
        for name, unit, value in re.findall(r"\$(\w+)\s*=[^;\n]*\.Add(Seconds|Minutes|Hours)\(\s*(\d+)\s*\)", text, re.I):
            self.values["ps " + name.lower()] = str(int(value) * {"s": 1, "m": 60, "h": 3600}[unit[0].lower()])
        ends = pairs(text)
        for found in re.finditer(r"\$(\w+)\s*=\s*(?:\[\w+\]\s*)?@\{", text):  # $a = @{ Id = 5 }; Wait-Process @a
            table = text[found.end():ends.get(found.end() - 1, found.end())]
            table = re.sub(r"\w+\s*=\s*\$false\b", "", table, flags=re.I)
            self.tables[found.group(1).lower()] = re.sub(r"(?:^|[;\n])(\w+)\s*=", r" -\1 ", table)
        kept, self.jobs = self.jobs, []
        try:
            return self.block(text)
        finally:
            self.jobs = kept

    def statement(self, text, start, ends):
        """What stands behind a command, up to the end of its statement: as it is; with each pair of brackets as one word
        that nobody can read and each splat as the arguments it holds; and the script blocks among the brackets."""
        flat, blocks, last, i = "", [], start, start
        while True:
            mark = PS_MARK.search(text, i)
            stop = mark.start() if mark else len(text)
            self.spend()
            if stop in ends:
                i = ends[stop] + 1
                flat, last = flat + text[last:stop].rstrip("@$") + "$_", i
                if text[stop] == "{":
                    flat += " "  # script() took out the blank behind it
                    if text[stop - 1] != "@":
                        blocks.append(text[stop:i])
            elif mark and mark.group()[0] in "([{,":
                i = mark.end()
            else:
                break
        return text[start:stop], self.splat(flat + text[last:stop]), blocks

    def splat(self, text):
        return re.sub(r"(?<=\s)@(\w+)", lambda m: self.tables.get(m.group(1).lower(), m.group()), text)

    def called(self, by, name):
        """The command that a name runs, in small letters, or "" for a value, a number or a keyword."""
        if name[0] in '"$':
            if not by:
                return ""
            name = self.strings[int(name[1:-1])] if name[0] == '"' else self.programs.get(name[1:].lower(), name)
        name = re.split(r"[\\/]", name)[-1].lower()
        return "" if name in PS_KEYWORDS or re.match(r"\d+(?:\.|$)", name) else name

    def words(self, text):
        """The arguments of a PowerShell command, with the strings and the numbers it names put in."""
        return [self.strings[int(part[1:-1])] if part[0] == '"' else
                self.values.get("ps " + part[1:].lower(), part) if part[0] == "$" else part
                for part in re.findall(r'"\d+"|[^\s"]+', re.sub(r"[\d*]?>>?\s*[^\s>]+", " ", text))]

    def handed(self, rest):
        """What a Start-Process hands to a shell, as the arguments of run(), or None when it starts another program."""
        text = re.sub(r"@?\(([\s,\"\w$.]*)\)",  # a list loses its brackets, so that its texts can be read
                      lambda m: " %s " % " ".join(m.group(1).split()), self.splat(rest))
        file, given, flag = "", [], "file"
        for part in re.findall(r'"\d+"|[^\s",]+', self.statement(text, 0, pairs(text))[1]):
            if part[0] == "-":
                flag = "list" if re.match(r"-a", part, re.I) else "value"
                if re.match(r"-(?:f|pas|wait|n|l|u)", part, re.I):  # the program follows, or the flag takes no value
                    flag = "list" if file else "file"
                continue
            part = self.strings[int(part[1:-1])] if part[0] == '"' else part
            if flag == "list":
                part = part.replace('`"', '"')
                quoted = re.findall(r'"([^"]*)"|([^ "]+)', part) if part[:1] in ("-", "/", '"') else [(part, "")]
                given += [one or other for one, other in quoted]
            elif flag == "file":
                file = part
            flag = "list" if file else "file"
        known = re.search(r"(?:^|[\\/])(powershell|pwsh|cmd|%s)(?:\.exe)?$" % "|".join(SHELLS), file, re.I)
        return (known.group(1), given, None, False) if known else None

    def shell(self, *call):
        """The wait of a shell that Start-Process starts. A text that cannot be read does not hide the rest of the call."""
        try:
            return self.run(*call)
        except Unreadable:
            return 0

    def ended(self, text):
        """The names of the jobs that a Stop-Job ends: what its pipeline names, by variable, name or number, or every
        job when all it holds is a Get-Job."""
        self.steps += len(text) // 50 + len(self.jobs) // 10  # thousands of them in one call are given up
        text = re.sub(r"-(?:erroraction|ea)[\s:]+\w+|:\$\w+", " ", text, flags=re.I)
        words = [self.strings[int(word[1:-1])] if word[0] == '"' else word
                 for word in re.findall(r'"\d+"|\$\w+|(?<![\w.$-])[\w*?][\w*?.-]*', text)]
        words = {"job" + word if word.isdigit() else "_".join(word.lower().split()) for word in words}
        names = {name for job in self.jobs for name in job[2].split()}
        if words in ({"get-job"}, {"gjb"}):
            return names
        return words.union(*[fnmatch.filter(names, word) for word in words if re.search(r"[*?]", word)])

    @staticmethod
    def before(text, start, opens):
        """What stands before a command in its pipeline."""
        i = start
        while i and (text[i - 1] not in ";\n{([=" or text[i - 1:i + 1] == "\n|"):
            i = opens.get(i - 1, i - 1)
        return text[i:start]

    def piped(self, text):
        """The quoted text, itself or in a variable, that the end of this PowerShell text pipes on, or None."""
        found = re.search(r'(?:"(\d+)"|\$(\w+))\s*\|$', text)
        return found and (self.strings[int(found.group(1))] if found.group(1) else self.programs.get(found.group(2).lower()))

    def command(self, name, rest, flat, stdin):
        """The wait of one command of a PowerShell text: a program is read by run(), a cmdlet is work or a look."""
        writes = bool(re.search(r">\s*(?![>&\s]|\$null)", rest, re.I))
        if PS_LOOKS.fullmatch(name) and not writes:
            return 0
        if re.fullmatch(r"[a-z]+-\w+", name) and name not in LOOKS:
            self.works = True
            if name == "start-process":
                if any(re.search(r"(?:^|[\\/])adb(?:\.exe)?$", part, re.I) for part in self.words(rest + " " + flat)):
                    self.phone = True
                shell, waits = self.handed(rest), re.search(r"\s-wait\b", flat, re.I)
                if re.search(r"\s-passthru\b", flat, re.I):
                    self.start(self.shell, *shell) if shell and not waits else self.jobs.append((0, "", ""))
                if shell and waits:
                    return self.shell(*shell)
            return 0
        return self.run(name, self.words(flat), stdin, writes)

    def held(self, name, flat):
        """A Wait-Process, Wait-Job or -Wait: on what the call started, or on something that may never end."""
        limit = re.search(r"-Timeout\S*\s+(\d+)", flat, re.I)
        if self.jobs and re.match(r"wait-|receive-", name):
            return self.gather(int(limit.group(1)) if limit else ENDLESS)
        return int(limit.group(1)) if limit else self.forever("a wait on a job or a file that may never end")

    def block(self, text):
        self.spend()
        total, i, ends = 0, 0, pairs(text)
        opens = {end: start for start, end in ends.items()}
        while True:
            match = PS_NEXT.search(text, i)
            if not match:
                return total
            found, i = match.lastgroup, match.end()
            if found == "sleep":
                total += self.pause(match.group())
            elif found == "run":
                if re.search(r"\s-[\w-]+=$", text[max(0, match.start() - 60):match.start()]):
                    continue  # --query-gpu=memory.used: the value of a flag, no command
                name = self.called(match.group("by"), match.group("name"))
                if not name:
                    continue
                rest, flat, blocks = self.statement(text, i, ends)
                if name in PS_JOBS:  # its script block is the job; what else it is given is read here
                    for part in blocks:
                        rest = rest.replace(part, " " * len(part), 1)
                    total += self.block(rest)
                    owner = re.search(r"(\$\w+)\s*\+?=$", text[max(0, match.start() - 60):match.start()])
                    called = re.search(r"\s-name[\s:]+(\"\d+\"|(?!\$_)[^\s\"]+)", flat, re.I)
                    called = self.words(called.group(1))[0].split() if called else []
                    self.job_id += 2
                    names = [owner.group(1) if owner else "", "_".join(called), "job%d" % self.job_id]
                    self.start(self.block, "\n".join([part[1:-1] for part in blocks]), name=" ".join(names).lower())
                    self.works = self.works or not blocks
                    i += len(rest)
                elif name in PS_WAITS or name in PS_FOLLOWS and re.search(r"\s-wait\b", flat, re.I):
                    total += self.block(rest)  # Wait-Job (Start-Job { npm test }): the job starts first
                    total += self.held(name, flat)
                    i += len(rest)
                else:
                    if name == "stop-job":
                        self.stop(self.ended(self.before(text, match.start(), opens) + " " + rest))
                    total += self.command(name, rest, flat, self.piped(text[max(0, match.start() - 60):match.start()]))
            elif found == "do":
                end = closing(text, i, "{", "}")
                after = re.compile(r"\s*(?:while|until)\s*\(", re.I).match(text, end + 1)
                if not after:
                    raise Unreadable
                last = closing(text, after.end(), "(", ")")
                total += self.repeat(text[i:end], text[after.end():last])
                i = last + 1
            elif found == "each":
                end = closing(text, i, "{", "}")
                start = max(text.rfind(mark, 0, match.start()) for mark in ";\n{")
                total += self.block(text[i:end]) * self.span(text[start + 1:match.start()])
                i = end + 1
            else:
                last = closing(text, i, "(", ")")
                opened = re.compile(r"\s*\{").match(text, last + 1)
                if not opened:
                    continue
                end = closing(text, opened.end(), "{", "}")
                body, head = text[opened.end():end], text[i:last]
                if match.group().lower().startswith("foreach"):
                    total += self.block(head) + self.block(body) * self.span(head)
                else:
                    total += self.repeat(body, head)
                i = end + 1

    @staticmethod
    def pause(text):
        number = re.search(r"\s(\d+(?:\.\d+)?)\b", text)
        if not number:
            return 0
        return float(number.group(1)) / (1000 if re.search(r"\s-m", text, re.I) else 1)

    @staticmethod
    def span(text):
        spread = re.search(r"(-?\d+)\s*\.\.\s*(-?\d+)", text)
        return abs(int(spread.group(2)) - int(spread.group(1))) + 1 if spread else 1

    def repeat(self, body, test):
        each = self.block(test) + self.block(body)
        if not each:
            return 0
        rounds = seconds = ENDLESS
        whole = test + "\n" + body
        for source, counts in ((test, True), (body, False)):
            for m in re.finditer(r"(\$\w+|[\w.$()\[\]:-]*?(?:Get-Date\)?|Now|Seconds|Milliseconds))\s*-([lg][te]|eq|ne)\s*"
                                 r"(\$\w+|\d+)", source, re.I):
                if not counts and not re.search(r"\b(?:break|exit|return)\b", source[m.end():m.end() + 160], re.I):
                    continue
                left, sign, right = m.group(1), m.group(2).lower(), m.group(3)
                limit = right if right.isdigit() else self.values.get("ps " + right[1:].lower())
                if limit is None:
                    continue
                if not left.startswith("$") or "." in left:
                    seconds = min(seconds, int(limit) / (1000 if "milli" in left.lower() else 1))
                    continue
                name = re.escape(left[1:])
                moved = re.search(r"\$%s\s*(?:(\+\+|--)|[+-]=\s*(\d+)|=\s*\$%s\s*[+-]\s*(\d+))|(?:\+\+|--)\$%s"
                                  % (name, name, name), whole, re.I)
                if moved:
                    step = int(moved.group(2) or moved.group(3) or 1) or 1
                    start = int(self.values.get("ps " + left[1:].lower(), 0))
                    rounds = min(rounds, math.ceil(abs(int(limit) - start) / step) + (sign in ("le", "ge")))
        if rounds == seconds == ENDLESS:
            return self.forever("a loop with a Start-Sleep and no bound")
        return min(each * rounds, seconds)


PS_DATA = re.compile(r"@'[ \t]*\r?\n[\s\S]*?\n'@|@\"[ \t]*\r?\n[\s\S]*?\n\"@|<#[\s\S]*?#>|(?<![\w`$])#[^\n]*"
                     r"|'(?:[^']|'')*'|\"(?:[^\"`]|`[\s\S]|\"\")*\"")
PS_START = r"(?:(?<=[;|{(}\n=&])|(?<=\breturn\s)|^)"
PS_MARK = re.compile(r",\s*\n|[;|\n(){}\[\]]")  # a line that ends in a comma goes on
PS_JOBS, PS_WAITS = {"start-job", "start-threadjob"}, {"wait-process", "wait-job"}
PS_FOLLOWS = {"get-content", "gc", "cat", "type", "receive-job"}  # they wait with -Wait
PS_NEXT = re.compile(
    PS_START + r"(?P<sleep>(?:Start-Sleep|sleep)\s[^;|})\n]*)"
    r"|(?P<do>\bdo\s*\{)"
    r"|(?P<each>(?:\bForEach-Object|\bforeach|%)\s*(?:-Process\s*)?\{)"
    r"|(?P<loop>\b(?:while|for|foreach)\s*\()"
    r"|" + PS_START + r"(?P<run>(?P<by>&\s*|\.\s+)?"
    r"(?P<name>\"\d+\"|\$?(?:\.{0,2}[\\/])?[\w~][\w~:.\\/-]*)(?![\w~:.\\/-]|\s*=))", re.I)
PS_KEYWORDS = set("if else elseif while for foreach do until switch try catch finally trap throw return function "
                  "filter param begin process end in break continue exit using class".split())
PS_LOOKS = re.compile(  # the cmdlets and aliases that change nothing; the rest is work
    r"(?:get|select|where|foreach|sort|measure|format|test|write|group|compare|convertfrom|convertto|resolve|split|join"
    r"|wait|receive)-\w+|out-(?:string|null|host|default)|(?:set|push|pop)-location|start-sleep|clear-host|gc|gci|gi|gp"
    r"|gps|gsv|gjb|dir|select|where|measure|ft|fl|fw|group|sls|compare|write|chdir|sl|cls|clear|rvpa|h|history")


# The code that a call hands to python or node.

def launched(name, arguments, stdin):
    """(the script, its arguments, the code) that a command starts. The script is "" when python, node or a shell gets a
    module, or its code in the call itself: python -c, node -e, a heredoc."""
    if not (PYTHON.fullmatch(name) or NODE.fullmatch(name) or name in SHELLS):
        return name, arguments, ""
    inline = r"-[pe]{1,2}|--eval|--print" if NODE.fullmatch(name) else r"-[A-Za-z]*c"
    i = 0
    while i < len(arguments) and re.match(r"-.", arguments[i]):
        if re.fullmatch(inline, arguments[i]):
            return "", [], "".join(arguments[i + 1:i + 2])
        if re.fullmatch(r"-[A-Za-z]*m", arguments[i]):
            return "", [], ""
        i += 2 if arguments[i] in ("-X", "-W") else 1
    if i >= len(arguments) or arguments[i] == "-":
        return "", [], stdin or ""
    return re.split(r"[\\/]", arguments[i])[-1].lower(), arguments[i + 1:], ""


FILE_LOOKS = {"exists", "lexists", "isfile", "is_file", "isdir", "is_dir", "getsize", "getmtime", "stat", "glob", "iglob", "rglob",
              "listdir", "scandir", "iterdir", "open", "read_text", "read_bytes"}
QUIET = FILE_LOOKS | {"sleep", "print", "len", "str", "int", "float", "bool", "list", "set", "sorted", "any", "all", "sum", "max", "min",
                      "Path", "join", "read", "readline", "readlines", "splitlines", "split", "strip", "lower", "startswith", "endswith",
                      "strftime", "format", "flush", "exit", "_exit", "quit"}


LIMITER = re.compile(  # code that ends a loop from outside: there a loop with no bound of its own is no proof
    r"\bwait_for\(|\btimeout(?:_at)?\(|\b(?:move_on|fail)_a(?:fter|t)\(|\bTimer\(|\balarm\(|\bPromise\.(?:race|any)\b"
    r"|\bsetTimeout\s*\(\s*(?:\w+|\([^()]*\))\s*=>[^,;]{0,80}\bexit\b")


def looped(parts, rounds, clock=None, endless=False):
    """The seconds of a loop from the sleeps of one round: by its rounds or its clock, the smaller one when it has both. With
    neither it is endless on a proof, and one round of its longest sleep when nobody can tell."""
    each = sum(parts)
    known = [end for end in (clock, None if rounds is None else rounds and each * rounds) if end is not None]
    return min(known, default=ENDLESS if endless else max(parts)) if each else 0


def python_sleeps(code, spend):
    """(the seconds that a Python text proves to sleep, whether it does nothing else, whether it runs adb). A function counts
    where it is called. Code that is broken sleeps 0 s."""
    import ast  # only for a call that holds such code
    import warnings
    values, functions, jobs = {}, {}, []  # jobs: the seconds of each one that runs beside the rest and that no await has taken
    limited, daemon = LIMITER.search(code), "daemon" in code

    def called(node):
        return getattr(node.func, "attr", getattr(node.func, "id", "")) if isinstance(node, ast.Call) else ""

    def clock(node):
        return called(node) in ("time", "monotonic", "perf_counter") and not node.args

    def number(node):
        """The value of a number, a name for one, or their sum or product; the clock is 0, so a deadline is its distance."""
        if isinstance(node, ast.Constant):
            return node.value if type(node.value) in (int, float) else None
        if isinstance(node, ast.Name):
            return values.get(node.id)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult)):
            left, right = number(node.left), number(node.right)
            if left is None or right is None:
                return None
            return left * right if isinstance(node.op, ast.Mult) else left + right * (1 if isinstance(node.op, ast.Add) else -1)
        return 0 if clock(node) else None

    def rounds(items):
        if called(items) == "range" and items.args:
            numbers = [number(part) for part in items.args]
            return len(range(*numbers)) if all(type(part) is int for part in numbers) else None
        if called(items) in ("enumerate", "reversed", "list", "tqdm") and items.args:
            return rounds(items.args[0])
        return len(items.elts) if isinstance(items, (ast.Tuple, ast.List, ast.Set)) else None

    def leaves(node):
        """Whether a statement ends the loop around it."""
        return isinstance(node, (ast.Break, ast.Return, ast.Raise)) or called(getattr(node, "value", None)) in ("exit", "_exit", "quit")

    def exits(loop):
        """The tests that can end a while loop, each with whether it is the loop's own, which keeps it going."""
        return [(loop.test, True)] + [(node.test, False) for node in ast.walk(loop) if isinstance(node, ast.If)
                                      and any(map(leaves, ast.walk(node)))]

    def bound(loop):
        """The seconds after which a comparison with the clock ends a while loop, or None."""
        found = [(number(node.left), number(node.comparators[0])) for test, _ in exits(loop) for node in ast.walk(test)
                 if isinstance(node, ast.Compare) and any(clock(part) for part in ast.walk(node))]
        return min([abs(right - left) for left, right in found if None not in (left, right)], default=None)

    def counter(loop):
        """The most rounds of a while loop by a counter that it moves, or None."""
        steps, found = {}, []
        for node in ast.walk(loop):
            target = node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None)
            by, sign = getattr(node, "value", None), getattr(node, "op", None)
            if not isinstance(node, ast.AugAssign) and isinstance(by, ast.BinOp):  # i = i + 1, (i := i + 1)
                by, sign = by.right if getattr(by.left, "id", 0) == getattr(target, "id", 1) else None, by.op
            if isinstance(target, ast.Name) and isinstance(sign, (ast.Add, ast.Sub)) and number(by):
                steps[target.id] = number(by) * (1 if isinstance(sign, ast.Add) else -1)
        for test, stays in exits(loop):
            for node in ast.walk(test):
                pairs = []
                if isinstance(node, ast.Compare):
                    sides = [node.left] + node.comparators
                    pairs = [pair for one, op, other in zip(sides, node.ops, sides[1:]) for pair in ((one, op, other), (other, op, one))]
                elif stays and (node is test or isinstance(node, ast.BoolOp)):  # while n: ... n -= 1
                    pairs = [(part, ast.NotEq(), ast.Constant(0)) for part in getattr(node, "values", [node])]
                for one, op, other in pairs:
                    name = getattr(getattr(one, "target", one), "id", None)
                    start, limit = values.get(name), number(other)
                    if name in steps and None not in (start, limit) and isinstance(
                            op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.NotEq if stays else ast.Eq)):
                        found.append(turns(start, limit, steps[name], isinstance(op, (ast.LtE, ast.GtE) if stays else (ast.Lt, ast.Gt))))
        return min(found, default=None)

    def calls(node):
        """The names of the calls that each round of a loop can make. A branch that leaves the loop runs once: no part of it."""
        spend()
        found, parts = set(), ast.iter_child_nodes(node)
        if isinstance(node, ast.Call):
            name = called(node)
            if name in functions:
                held = functions.pop(name)
                found.update(*[calls(part) for part in held.body])
                functions[name] = held
            else:
                found.add(name)
        elif isinstance(node, ast.If):
            parts = [node.test] + [part for branch in (node.body, node.orelse) if branch and not leaves(branch[-1]) for part in branch]
        return found.union(*[calls(part) for part in parts])

    def endless(loop):
        """Whether a while loop with no count and no clock only waits: it sleeps, prints and looks for a file, or does not
        even look. A comparison of sizes that is not one of a file may be a bound nobody can read."""
        sizes = [node for test, _ in exits(loop) for node in ast.walk(test) if isinstance(node, ast.Compare)
                 and isinstance(node.ops[0], (ast.Lt, ast.LtE, ast.Gt, ast.GtE))]
        held, forever = calls(loop), isinstance(loop.test, ast.Constant) and loop.test.value and not any(map(leaves, ast.walk(loop)))
        return held <= QUIET and all([calls(node) & FILE_LOOKS for node in sizes]) and bool(held & FILE_LOOKS or forever)

    def body(name):
        """The seconds of a function in turn. A job with no end that it leaves behind may be stopped: no proof."""
        mark, held = len(jobs), functions.pop(name)  # a function that calls itself is read once
        seconds, functions[name] = wait(held.body), held
        jobs[mark:] = [job for job in jobs[mark:] if job < ENDLESS]
        return seconds

    def wait(node):
        spend()
        if isinstance(node, list):
            return sum([wait(part) for part in node])
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions[node.name] = node
            return 0
        if isinstance(node, ast.Lambda) or isinstance(node, ast.Name) and node.id in functions:  # handed to a thread or a pool
            jobs.append(0 if daemon else wait(node.body) if isinstance(node, ast.Lambda) else body(node.id))
            return 0
        if isinstance(node, ast.Await):  # all that one await starts takes as long as its longest job
            mark, seconds = len(jobs), wait(node.value)
            seconds, jobs[mark:] = seconds + max(jobs[mark:], default=0), []
            return seconds
        if isinstance(node, (ast.If, ast.IfExp)):
            return wait(node.test) + max(wait(node.body), wait(node.orelse))
        if isinstance(node, ast.Try):
            return wait(node.body) + max([wait(part) for part in node.handlers] or [0]) + wait(node.orelse) + wait(node.finalbody)
        if isinstance(node, (ast.For, ast.AsyncFor)) and called(node.iter) == "count" and isinstance(node.target, ast.Name):
            values[node.target.id] = number(node.iter.args[0]) if node.iter.args else 0
            return wait(ast.While(ast.Constant(True), node.body + [ast.AugAssign(node.target, ast.Add(), ast.Constant(1))], []))
        if isinstance(node, (ast.For, ast.AsyncFor)):
            return wait(node.iter) + looped([wait(part) for part in node.body], rounds(node.iter)) + wait(node.orelse)
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            each = wait(node.elt) + sum([wait(part.ifs) for part in node.generators])
            return looped([each], math.prod([rounds(part.iter) or 1 for part in node.generators]))
        if isinstance(node, ast.While):
            ends = counter(node), bound(node), not limited and endless(node)
            return looped([wait(part) for part in [node.test] + node.body], *ends) + wait(node.orelse)
        name = getattr(getattr(node, "func", None), "id", None)
        total = sum([wait(part) for part in (node.args + node.keywords if name in functions else ast.iter_child_nodes(node))])
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            values[node.targets[0].id] = number(node.value)
        elif isinstance(node, (ast.AugAssign, ast.NamedExpr)) and isinstance(node.target, ast.Name):
            values.pop(node.target.id, None)
        elif isinstance(node, ast.Call):
            if called(node) == "sleep" and node.args:
                job, seconds = "asyncio" in code and ast.unparse(node.func) != "time.sleep", max(0, number(node.args[0]) or 0)
            else:
                job, seconds = isinstance(functions.get(name), ast.AsyncFunctionDef), body(name) if name in functions else 0
            total += 0 if job else seconds
            jobs.append(seconds if job else 0)
        return total

    def phone(node):
        """Whether a text or a name of the code is adb."""
        said = node.value if isinstance(node, ast.Constant) else getattr(node, "id", getattr(node, "attr", ""))
        return isinstance(said, str) and bool(ADB.search(said))

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(code)
        return max([wait(tree.body)] + jobs), all(isinstance(node, (ast.Import, ast.ImportFrom)) or called(getattr(node, "value", node)) in (
            "sleep", "print") for node in tree.body), bool(ADB.search(code)) and any(map(phone, ast.walk(tree)))
    except (SyntaxError, ValueError, OverflowError, RecursionError, MemoryError):
        return 0, False, False


# Node code is read by patterns, compiled only for a call that holds some.
JS_DATA = r"//[^\n]*|/\*[\s\S]*?\*/|'(?:[^'\\\n]|\\[\s\S])*'|\"(?:[^\"\\\n]|\\[\s\S])*\"|`(?:[^`\\]|\\[\s\S])*`"
JS_NUMBER = r"\d[\d_]*(?:\.\d+)?(?:e\d+)?(?:\s*\*\s*\d[\d_]*)*"  # 5 * 60 * 1000 too
JS_TIMER = (r"new\s+Promise\s*\((?:[^()]|\([^()]*\)){0,200}?\bsetTimeout\s*\((?:[^(),]|\([^()]*\)){0,200},\s*"
            r"(?P<%%s>%s|\w+)\s*\)" % JS_NUMBER)
JS_NAP = (r"(?:\b(?:const|let|var)\s+(?P<name>\w+)\s*=\s*(?:async\s*)?\(?\s*(?P<given>\w+)\s*\)?\s*=>"  # sleep = ms =>
          r"|\bfunction\s+(?P<name2>\w+)\s*\(\s*(?P<given2>\w+)\s*\))[\s{]*(?:return\s+)?" + JS_TIMER % "time")
JS_NEXT = (r"\b(?P<loop>for|while)\s*\(|\b(?P<do>do)\s*\{|\b(?P<job>async)\b|\bawait\s+(?:(?P<all>(?:Promise\.all\w*\s*)?\()|%s)"
           r"|\b(?P<awaited>await\s+)?\b(?P<name>\w+)\s*\(\s*(?P<nap>%s)\s*[,)]" % (JS_TIMER % "timer", JS_NUMBER))
JS_LIST = re.compile(r"[^;]*?\b(?:of|in)\b\s*(?:\[([^()\[\]{}.]*)\]\s*|[^;]*)")  # the head of a loop over a list, written out or not
JS_CLOCK = r"\b(?:Date|performance)\.now\(\)"
JS_COMPARE = r"(?:\+\+|--)?\b(?P<one>\w+)(?:\+\+|--)?\s*(?P<sign><=|>=|[!=]==?|<|(?<!=)>)\s*(?:\+\+|--)?(?P<other>\w+)"
JS_LEAVES = r"\b(?:break|return|throw|exit)\b"
JS_LOOKS = {"existsSync", "statSync", "readFileSync", "readdirSync", "accessSync"}
JS_QUIET = JS_LOOKS | {"log", "error", "write", "includes", "startsWith", "endsWith", "trim", "toString", "String", "Number", "exit",
                       "if", "for", "while", "catch"}


def node_sleeps(code, spend):
    """(the seconds that a node text proves to wait on setTimeout as a promise, False, whether it runs adb): await new
    Promise(r => setTimeout(r, 5000)), or an await of a function that wraps it."""
    import bisect
    text = re.sub(JS_DATA, '""', code)
    ends, naps, following = pairs(text), {"setTimeout"}, re.compile(JS_NEXT)
    for found in re.finditer(JS_NAP, text):
        if found.group("time") == (found.group("given") or found.group("given2")):
            naps.add(found.group("name") or found.group("name2"))

    def value(number):
        return math.prod([float(part) for part in number.replace("_", "").split("*")]) if re.fullmatch(JS_NUMBER, number) else 0

    jobs, limited = [], LIMITER.search(text)  # as in python_sleeps
    given = {}  # (the name, whether it is a deadline): the places where it gets a number, and the number
    for found in re.finditer(r"(?<![\w.])(\w+)\s*=\s*(%s\s*\+\s*)?(%s)\s*(?=[;,\n)]|$)" % (JS_CLOCK, JS_NUMBER), text):
        given.setdefault((found.group(1), bool(found.group(2))), []).append((found.start(), value(found.group(3))))

    def known(word, place, deadline=False):
        """The number that a word is, or that it last got before this place, or None."""
        if word[0].isdigit():
            return value(word)
        held = given.get((word, deadline), [])
        last = bisect.bisect_left(held, (place,))
        return held[last - 1][1] if last else None

    def limits(head, body, place):
        """(the rounds by a counter, the seconds by a clock, whether it only waits for a file), None for what is not read."""
        listed, parts = JS_LIST.fullmatch(head), head.split(";")
        if listed:
            return None if listed.group(1) is None else len(re.findall(r"[^,\s][^,]*", listed.group(1))), None, False
        test, moved = (parts[1], parts[2] + ";" + body) if len(parts) == 3 else (head, head + ";" + body)
        moved = re.sub(r"\b(\w+)\s*=\s*\1\s*([+-])\s*(?=\d)", r"\1 \2= ", moved)
        rounds, seconds = [], []
        for source, stays in ((test, True), (body, False)):
            for found in re.finditer(JS_COMPARE, source):
                if not stays and not re.search(JS_LEAVES, source[found.end():found.end() + 160]):
                    continue
                sign = found.group("sign")
                for one, other in ((found.group("one"), found.group("other")), (found.group("other"), found.group("one"))):
                    step = 0 if one[0].isdigit() else Reader.step(one, moved)
                    start, limit = (known(one, place), known(other, place)) if step else (None, None)
                    if None not in (start, limit) and (sign[0] in "<>" or (sign[0] == "!") == stays):
                        rounds.append(turns(start, limit, step, sign in (("<=", ">=") if stays else ("<", ">"))))
            for found in re.finditer(JS_CLOCK + r"\s*(?:-\s*\w+\s*)?[<>]=?\s*(%s|\w+)|\b(\w+)\s*[<>]=?\s*%s" % (JS_NUMBER, JS_CLOCK), source):
                if stays or re.search(JS_LEAVES, source[found.end():found.end() + 160]):
                    word = found.group(1) or found.group(2)
                    end = known(word, place, True)
                    seconds.append(known(word, place) if end is None else end)
        held = re.sub(JS_TIMER % "timer", "", test + ";" + body)
        called = set(re.findall(r"([\w$]+)\s*\(", held)) - naps
        sizes = re.search(r"(?<!=)[<>]", re.sub(r"\.(?:length|size)\s*[<>]=?\s*\d+", "", held))
        idle = not limited and not sizes and called <= JS_QUIET and (bool(called & JS_LOOKS) or bool(
            re.fullmatch(r"\s*(?:true|1)?\s*", test)) and not re.search(JS_LEAVES, body))
        return min(rounds, default=None), min([part / 1000 for part in seconds if part is not None], default=None), idle

    def close(i, stop):
        """Where the statement or the function that starts at i ends: behind its block, or at the next mark."""
        while i < stop and text[i] not in ",;)]}":
            i, block = ends.get(i, i) + 1, text[i] == "{"
            if block:
                break
        return min(i, stop)

    def wait(i, stop, gathered=False):
        """The sleeps of a part in turn. An async function is a job beside it, and so is a nap that Promise.all awaits."""
        parts = []
        while True:
            spend()
            found = following.search(text, i, stop)
            if not found:
                return parts
            i = last = found.end()
            if found.group("job"):
                last = close(i, stop)
                jobs.append(sum(wait(i, last)))
            elif found.group("all"):  # all that one await starts takes as long as its longest job
                mark, last = len(jobs), ends.get(i - 1, stop)
                parts.append(sum(wait(i, last, True)) + max(jobs[mark:], default=0))
                del jobs[mark:]
            elif found.group("loop") or found.group("do"):
                last = ends.get(i - 1, stop)
                start, head = re.compile(r"\s*").match(text, last + 1).end(), text[i:last]
                end = close(start, stop)
                if found.group("do"):  # its head stands behind it
                    start, end = i, last
                    test = re.compile(r"\s*while\s*\(").match(text, end + 1)
                    last = ends.get(test.end() - 1, stop) if test else end
                    head = text[test.end():last] if test else ""
                each, last = wait(start, end), max(last, end)
                if any(each):
                    parts.append(looped(each, *limits(head, text[start:end], start)))
            elif found.group("timer") or found.group("name") in naps:
                seconds = value(found.group("timer") or found.group("nap")) / 1000
                if found.group("timer") or found.group("awaited"):
                    parts.append(seconds)
                elif gathered:
                    jobs.append(seconds)
            i = max(i, last)

    phone = bool(ADB.search(code)) and (bool(ADB.search(text)) or any(
        ADB.search(found.group()) for found in re.finditer(JS_DATA, code) if found.group()[0] != "/"))
    return max([sum(wait(0, len(text)))] + jobs), False, phone  # node ends when its last job does


def read(command, tool, waits=()):
    """(what a command holds, the seconds it can wait); the wait programs count only when they are given."""
    reader = Reader(waits)
    return reader, reader.script(command) if tool == "PowerShell" else reader.posix(command)


def judge(command, tool):
    """(what is refused, the seconds, whether it is a poll) of one command; what is refused is "" when nothing is."""
    reader, seconds = read(command, tool)
    limit = PHONE_LIMIT if reader.phone else LIMIT
    if seconds == ENDLESS:
        return reader.endless or "a sleep with no end", seconds, False
    if seconds > limit:
        return "up to %d s of sleep, and the limit is %d s" % (math.ceil(seconds), limit), seconds, False
    return "", seconds, seconds > 0 and not reader.phone and (not reader.works or seconds >= LONG_PAUSE)


# The wait programs of the settings, and how large the agent is.

def settings():
    """The wait programs that guard-wait.json names, and its path when it, or an entry of it, cannot be read."""
    try:
        with open(SETTINGS, encoding="utf-8-sig") as handle:
            listed = json.load(handle)["programs"]
        known = [entry for entry in listed if isinstance(entry, dict) and entry.get("name")
                 and all(isinstance(entry.get(key, ""), str) for key in ("name", "until", "clock", "seconds"))]
        return known, "" if len(known) == len(listed) else SETTINGS
    except FileNotFoundError:
        return [], ""
    except (OSError, ValueError, KeyError, TypeError):
        return [], SETTINGS


def named(waits, command):
    """The wait programs whose name, or the longest plain part of its pattern, stands in the command."""
    command = command.lower()
    return [entry for entry in waits if max(re.split(r"[*?]|\[[^\]]*\]", entry["name"].lower()), key=len) in command]


def context(data):
    """The tokens that the agent's last turn carried, from the end of its transcript; 0 when that is not known."""
    main = str(data.get("transcript_path") or "")
    path = data.get("agent_transcript_path") or (main if "/subagents/" in main.replace("\\", "/") else os.path.join(
        os.path.dirname(main), str(data.get("session_id")), "subagents", "agent-%s.jsonl" % data.get("agent_id")))
    try:
        with open(path, "rb") as handle:
            size = handle.seek(0, 2)
            handle.seek(max(0, size - TAIL_BYTES))
            lines = handle.read().split(b"\n")
    except OSError:
        return 0
    for line in reversed(lines[size > TAIL_BYTES:]):  # the first line of a part is cut
        if b'"usage"' in line and b'"assistant"' in line:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            message = row.get("message") if isinstance(row, dict) and row.get("type") == "assistant" else None
            usage = message.get("usage") if isinstance(message, dict) else None
            if isinstance(usage, dict):
                return sum(usage.get(key) or 0 for key in (
                    "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    return 0


def program_wait(data, agent, seconds, waits):
    """(why a call that runs a wait program is refused, "" when it may wait; the seconds, 0 when it waits for none)."""
    reader, asked = read(data["tool_input"]["command"], data["tool_name"], waits)
    if asked <= seconds:
        return "", 0
    limit, most = (BIG_WAIT_LIMIT, BIG_WAITS) if context(data) > BIG_CONTEXT else (WAIT_LIMIT, WAITS)
    if asked == ENDLESS:
        return reader.endless, asked
    if asked > limit:
        return "up to %d s of waiting, and the limit is %d s" % (math.ceil(asked), limit), asked
    if spent(agent, ".waits", most, ENDLESS):
        return "the %s wait of this agent" % ("second" if most == 1 else "third"), asked
    return "", asked


# The polls and the waits of one agent, the refusal and the log.

def spent(agent, kind, most, window):
    """True when this agent has sent its calls of this kind for the window; otherwise this one is written down. The file
    is read and written under a lock, since an agent sends several calls in one message."""
    folder = os.environ.get("GUARD_WAIT_STATE_DIR") or os.path.join(HERE, "guard-wait-state")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, re.sub(r"[^\w-]", "_", agent)[-80:] + kind)
    lock, now = path + ".lock", time.time()
    for _ in range(100):
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except OSError:
            if os.path.exists(lock) and now - os.path.getmtime(lock) > 5:  # left by a hook that was killed
                os.remove(lock)
            time.sleep(0.005)
    else:
        return False
    try:
        times = []
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as handle:
                times = [float(line) for line in handle if now - float(line) < window]
        if len(times) >= most:
            return True
        with open(path, "w", encoding="utf-8") as handle:
            handle.writelines("%f\n" % moment for moment in times + [now])
        with os.scandir(folder) as old:  # on Windows the listing holds the times, so no file is asked for its own
            for entry in old:
                if now - entry.stat().st_mtime > KEEP.get(os.path.splitext(entry.name)[1], 86400):
                    os.remove(entry.path)
        return False
    finally:
        os.remove(lock)


def detached():
    """The detached start this machine has: the detach.ps1 of the hook's own home, the kit's script, or nohup."""
    script = os.path.join(os.path.dirname(HERE), "tools", "detach.ps1").replace("\\", "/")
    if os.path.isfile(script):
        return "powershell -NoProfile -File %s -Command '<bash command>; echo $? > <exit file>' -Log <log>" % script
    if sys.platform.startswith("win"):
        return "the kit clone's scripts/gate-detach.ps1 -Command '<bash command>; echo $? > <exit file>' -Log <log>"
    return "nohup sh -c '<command>; echo $? > <exit file>' > <log> 2>&1 < /dev/null &"


def refusal(what, kind, unread=""):
    note = "(%s cannot be read in full, so a wait program can pass unseen.) " % unread if unread else ""
    if kind == "program":
        return note + (
            "Refused: a subagent does not wait for work that ends more than a few minutes later, and this call holds %s. "
            "Nothing in it ran: send its other commands without the wait. Write your state (what is done, what comes next) "
            "with the exit file's full path and the hour it should be there, then end your turn now: the main session waits "
            "for that file and you are resumed. Do not send the wait again in another form." % what)
    return note + (
        "Refused: a subagent does not wait, and this call holds %s. Nothing in it ran: send its other commands without "
        "the wait. %sStart the job detached if it does not run yet: %s. Then write your state (what is done, what comes "
        "next, the exit file) to your state file and end your turn now: give the exit file's full path and the time it "
        "should finish. A shell of the main session waits for that file and you are resumed. Do not send the wait again "
        "in another form. Allowed: %d s of sleep in all for an app or a page that loads, %d s in a call that runs adb, "
        "and two short polls in ten minutes." % (
            what, "Send the look without the sleep. " if kind == "poll" else "", detached(), LIMIT, PHONE_LIMIT))


def log(data, agent, kind, seconds, command):
    path = os.environ.get("GUARD_WAIT_LOG") or os.path.join(HERE, "guard-wait.log")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("%s agent=%s type=%s tool=%s kind=%s seconds=%s | %s\n" % (
            time.strftime("%Y-%m-%d %H:%M:%S"), agent, data.get("agent_type") or "?", data.get("tool_name"), kind,
            "endless" if seconds == ENDLESS else math.ceil(seconds), " ".join(command.split())[:200]))


def main():
    if os.environ.get("GUARD_WAIT_OFF") == "1":
        return
    data = json.loads(PAYLOAD.decode("utf-8", "replace") or "{}")
    if not isinstance(data, dict) or data.get("tool_name") not in ("Bash", "PowerShell"):
        return
    transcript = str(data.get("transcript_path") or "").replace("\\", "/")
    if not data.get("agent_id") and "/subagents/" not in transcript:
        return
    call = data.get("tool_input")
    if not isinstance(call, dict) or call.get("run_in_background") or not isinstance(call.get("command"), str):
        return
    command = call["command"]
    waits, unread = settings()
    waits = named(waits, command)
    if not waits and not re.search(r"sleep|wait|tail|timeout|\bread\b", command, re.I):
        return
    what, seconds, poll = judge(command, data["tool_name"])
    kind = "wait"
    agent = str(data.get("agent_id") or os.path.basename(transcript))
    asked = 0
    if not what and waits:
        what, asked = program_wait(data, agent, seconds, waits)
        kind, seconds = ("program", asked) if asked else (kind, seconds)
    if not what and poll and not asked and spent(agent, ".txt", POLLS, POLL_WINDOW):
        what, kind = "the third poll of this agent within ten minutes", "poll"
    if not what:
        return
    try:
        log(data, agent, kind, seconds, command)
    except OSError:
        pass
    sys.stdout.write(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": refusal(
            what, kind, unread)}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # a hook that fails lets the call pass
        pass
    sys.exit(0)
