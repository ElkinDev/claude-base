# Context economics: what a turn costs, what compaction costs, and when to compact

This document answers a question that comes up as soon as someone runs Claude Code all day
with a large context window: *why compact at all, and why at a fixed level?* It gives the cost
model, the numbers measured on real transcripts, the compaction mechanics of Claude Code as
verified in version 2.1.248, and the design of the small toolkit in this repo that compacts at
a sensible moment and loses nothing when it does. Everything here costs zero model tokens to
run: the hooks and the watcher are plain Python reading local files and the Herdr CLI. The numbers below
were measured on one working day (2026-08-27) with Claude Code 2.1.248. Versions change; re-run
`scripts/compaction-report.py` on your own transcripts before trusting a number.

## 1. What you pay for: the context is re-sent on every turn

A conversation is not billed once. Every turn sends the whole context again: the system prompt,
the tool schemas, every earlier message, every tool result. The API meters four token classes,
and their relative prices are what matter here (Opus-class list prices, rounded):

| class | what it is | relative price |
|---|---|---|
| cache read | context already in the prompt cache | 0.1 |
| uncached input | new input not served from cache | 1 |
| cache write | new context written into the cache | 1.25 |
| output | what the model writes | 5 |

So the weighted cost of one turn is about `0.1 x context_re_read + 1.25 x new_context +
1 x uncached + 5 x output`. Two consequences drive everything else:

- **Context size is a per-turn tax.** A session sitting at 500k tokens pays 50k weighted just
  to be re-read on every turn, before it does anything. At 100k it pays 10k.
- **A cache break is a rewrite of the whole context at 1.25.** The prompt cache has a time to
  live (one hour on this setup, five minutes on others). Let it expire, or change something
  early in the prompt, and the next turn rewrites everything: one break at 511k cost 639k
  weighted, about thirty ordinary turns.

`scripts/compaction-report.py` reads the usage rows of a transcript and prints exactly these
quantities per session, per cycle and per turn. Its weights are a parameter; the conclusions do
not depend on the exact values.

## 2. Why a 1M window is not free

Claude Code compacts when the context reaches a fraction of the model window. With a 1M model
and no explicit window setting, that fraction of 1M is the ceiling, so a session simply rides up
to 700k or 800k tokens. It looks like more memory. It is mostly more tax:

| session | turns | average context | tokens re-sent | weighted per turn |
|---|---|---|---|---|
| analysis session, 1M window | 97 | 514k (peak 769k) | 49.9M | 86k |
| same session, 200k cycles | rest of the day | 90k to 120k | | 24k to 36k |
| orchestration session, 200k window | 365 | 118k (peak 167k) | 43.1M | 22.6k |

The 1M stretch was 42 percent of that session's turns and 69 percent of its cost. The model did
not answer better with 700k of history than with 120k plus a good summary; it answered slower
and every cache break was catastrophic. Rounds of long, uncompacted context are the single
largest waste a heavy user can have, ahead of everything a memory tool could save. The
cumulative content of a session is not what you pay for; the content re-sent per turn is. Six
compactions in a day do not add up to 1M of paid context, they keep each turn near 100k.

## 3. What compaction costs and what it saves

Measured on the orchestration session (seven compactions in one day):

- Trigger at 156k to 167k tokens (78 to 83 percent of the 200k window).
- Floor right after: 56k to 77k (28 to 38 percent), climbing 10k to 15k in the first turns and
  83k to 130k by turn twelve, because the harness re-attaches the five files most recently touched
  with the Read, Write or Edit tools when each is under about 12 KB ("Called the Read tool with the
  following input", not configurable) and the recovery hook asks for re-reads.
- Dropped per compaction: 80k to 110k tokens. Summary: 14k to 23k characters.
- Overhead of one compaction, weighted: about 130k (the old context read once at 0.1, the
  summary written at 5, the floor re-cached at 1.25). That is six ordinary turns.

A cycle of 40 to 60 turns at an average of 118k costs about 20k to 25k weighted per turn.
Without compaction the same turns would ride at 300k to 500k and cost three to four times more.
The seven compactions together were roughly 7 percent of the day's spend and avoided about
70 percent of it. Compaction is not the waste; the level it happens at is a second-order detail
(section 6), and the *moment* it happens at is what the toolkit fixes.

Why the working band looks small: a trigger at 83 percent and a floor at 38 percent leave about
45 percent of the window to work in. "More than half the window is lost to compaction" is true
as a share and irrelevant as a cost: what every turn pays for is the floor (section 5).

## 4. The knobs in Claude Code 2.1.248

Verified by reading the bundled code of 2.1.248; behaviour may change in later versions.

| knob | effect |
|---|---|
| threshold | `min(window - round(window x bufferFraction), window - 13000)`; the fraction comes from a remote table keyed by window size, not from your settings. On 200k it lands at about 160k (80 percent). |
| `CLAUDE_CODE_DISABLE_1M_CONTEXT=1` | holds every native-1M model, subagents included, to a 200k window. The simplest cap. A model name with `[1m]` is then unknown to 2.1.293 (a warning in a session, `unrecognized_model` in `claude -p`), so the kit's settings name `opus`; see `INSTALL.md`. |
| `CLAUDE_CODE_AUTO_COMPACT_WINDOW=<tokens>`, setting `autoCompactWindow`, command `/autocompact <tokens>` | the window the threshold is computed from, clamped to the model window. The only lever that *raises* the trigger above 200k. |
| `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` | applied with `Math.min`, so it can only lower the trigger, never raise it. |
| `DISABLE_AUTO_COMPACT=1` | no automatic compaction. Never do this on a session that runs unattended: it will hit the hard limit mid-task. |
| `DISABLE_COMPACT=1` | also disables manual `/compact`. |
| blocking limit | 20000 tokens below the threshold; above it, turns are refused until compaction. |
| precomputed compaction | recent versions compute the summary ahead of the threshold so the switch is fast; it does not change the level. |
| PreCompact hook | receives `session_id`, `transcript_path`, `cwd`, `trigger` (`manual` or `auto`) and `custom_instructions`. Its **stdout is joined into the custom instructions of the summarizer**, for manual and automatic compactions alike, so a debug line printed there steers every summary. Exit code 2 cancels the compaction. A subagent's compaction runs the hook too, with `agent_id` and `agent_type` added and the parent's `session_id` and `transcript_path`, but its summarizer ignores the instructions. |
| PostCompact hook | receives the same fields plus `compact_summary`. Its stdout is only a display message, never context. |
| SessionStart hook, matcher `compact` | runs right after compaction; its stdout becomes context. This is where recovery pointers belong. |

Both window variables are still there in 2.1.258, verified by reading the installed binary:

```
if(process.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW){let B=kte("CLAUDE_CODE_AUTO_COMPACT_WINDOW",process.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW,yCe,KUe);
CLAUDE_CODE_AUTO_COMPACT_WINDOW is set and takes precedence. Unset it to change this setting.
function zN(){return a.CLAUDE_CODE_DISABLE_1M_CONTEXT}
```

So the variable wins over the `autoCompactWindow` setting, and the setting is the same knob
under another name. The account launcher wires both (`docs/ACCOUNTS.md`): every role but
`research` gets `CLAUDE_CODE_AUTO_COMPACT_WINDOW=300000` and loses an inherited
`CLAUDE_CODE_DISABLE_1M_CONTEXT`, on the pane command and on the in-window path alike, so a pane
opened from another pane starts at the default and not at whatever that pane carried; `research`
is left alone, inherited window included. `cc <account> -Window 500000` replaces the default for
one launch. Setting `$DefaultWindow = 0` in the launcher brings back the 200k cap
(`CLAUDE_CODE_DISABLE_1M_CONTEXT=1`, an inherited window cleared), and `-Window` then drops the
cap for one launch. The name
is `-Window` and not `-CompactWindow` because PowerShell binds by unambiguous prefix and an
unbound flag is forwarded to claude, so a name starting with `c` swallows claude's own `-c`.
`cc -ShowEnv` prints what a launch would set and forward without opening a session, which is how
`scripts/tests/test-launcher-env.ps1` asserts all of it.

Raising the window buys fewer compactions, not cheaper turns: at 260k a cycle drops roughly a
third of the compactions of a 200k session, so a day of nine cycles at about 21600 tokens of
overhead each, 194400 in total, loses three of those cycles and saves around 65000 tokens not
spent on summaries and re-orientation. It is paid for with a larger floor on every turn of the
cycle and with more expensive cache breaks (section 2). The launcher's default has been 300k
since 2026-10-08 for the cost a compaction carries beyond its tokens: an orchestrating session at
200k was measured compacting every 17 minutes, and what was decided early in it fell out of the
summaries. It stops at 300k, and section 9 keeps "ride the 1M window" refuted: this is a step,
not the ceiling. Whether it stays is read per session with `scripts/compaction-report.py`, the
compactions against the weighted cost per turn of the cycles between them.

## 5. Where the floor comes from

The context right after compaction, on this setup, was about 65k to 77k tokens:

| part | size | yours to change? |
|---|---|---|
| harness system prompt and tool schemas | about 30k, cached | no |
| the summary | 4k to 6k | length, through the PreCompact instructions |
| the preserved tail: recent messages the harness keeps verbatim, plus re-injected recently read files | 8k to 13k (`postTokens` in the boundary row, minus the summary) | only by reading fewer large files before compaction |
| user CLAUDE.md, memory index, skill descriptions, MCP tool names | 5k to 8k | yes, and it is the smallest part |
| recovery hook output | 2000 characters at most, which is roughly 500 tokens | yes |

The floor is paid on every turn of every cycle, so it is a first-order lever, but the part you
own is a few thousand tokens: trimming a memory index from 3k to 2k is worth doing once, and it
is not where the day goes.

Skills are the other habit in that table. Every skill a pane has loaded is restored in full at
each compaction and stays restored for the life of the session: six artifact skills measured at
8704 tokens per compaction (commit-message 1980, pr-description 1965, adversarial-review 1438,
evidence-report 1169, story 956, devops-work-item 900), on a pane that had delegated the writing
to lanes. So an orchestrator does not invoke artifact skills at all; the lane that writes the
artifact invokes the one it needs, pays for it inside its own window, and ends.

The re-attached files are the one line of that table a habit can move. After every compaction the
harness re-attaches the five files most recently touched with the Read, Write or Edit tools, whole,
when each is under about 12 KB (the largest seen attached was 11,755 characters; a 13,278-byte file
came back as a path reference). Over one day of the orchestration session that was 8.2k tokens per
cycle, and all of it was the throwaway scripts the pane had just written to record a round, 4 to
9 KB each; the briefs and reports are larger and come back as references. The same bytes read with
`sed -n` or `cat` arrive as tool output, which the summary replaces instead of carrying. So an
orchestrator, which reads a lot and edits almost nothing, reads with the shell, records with
`tools/record.py` (payload on stdin, nothing written through the Write tool), and uses the Read
tool only on a file over 12 KB or as the one-line read that lets Edit work on it; a lane, which
opens a file to change it, keeps the Read tool. `claude/hooks/guard-read.py` is
wired to both routes for that reason: with the `Read` matcher alone, moving the reads to the
shell would move them past the image and large-file guard too. Which files a command prints, and
whether a pipe, a redirect or a substitution keeps those bytes out of the window, is parsed in
`claude/hooks/shell_read.py`.

### A cheap reader for a whole file

The other move on that same line is to send the read away. Both percentages below come from one
measured day of the reference project, 297 transcripts, and they are that day's shape, not a
constant. Whole reads of files over 350 lines are made almost entirely by subagents, and on that
day they were about 1 percent of the bill, so there is no money in them. There is context. A
`bulk-reader` subagent, Haiku, tools limited to Read, Grep and Glob, ten turns and four files per
call, was given an 841-line file and one orientation question: it answered exactly in 37 seconds
for about 34 K Haiku tokens, and left about 400 tokens in the caller's window instead of the file.
That is roughly 0.1 percent of the day's bill spent to keep a reviewer's window clean, which is the
honest way to state the prize: hygiene, not savings. The exception to running work agents on the
strong model holds only inside two limits. Never for a file the caller will edit, because an edit
needs the line numbers a summary does not carry. And never a verdict on a summary alone: any claim
that reaches a finding, a verdict or an edit is verified with a direct ranged read. Reviewer and
analyst carry that sentence in their definitions, and `claude/skills/bulk-read/SKILL.md` is where
the calling discipline lives. The 48 KB guard below exempts this one agent from its size rule, by
the `agent_type` the harness puts in the payload, and nothing else: the image rule and the shell
matcher treat it like any other caller. Reaching the reader costs the reviewer the Agent tool on
its allowlist, which is a general licence to fan out, so `claude/hooks/guard-delegate.py` denies
any target but the reader to a read-only agent, an unnamed target included: the guard, not the
sentence in the definition, is what holds that line. Neither definition is meant to change a file;
this hook closes the one path this branch opens, delegation. Bash and PowerShell in the reviewer's
allowlist and the analyst's inherited tools are a separate open item.

### A compact frame instead of a screenshot

The same arithmetic decides how an agent looks at a screen it is driving. A screenshot is an
image, exempt from the byte rule above because a slice of pixels means nothing, and it costs a
couple of thousand tokens no later turn can search. The raw `uiautomator dump` behind it is text,
and worse: five to sixteen thousand tokens of nested attributes, almost all of them layout.

`claude/tools/xmlframe.py` is the filter in between. It reads one dump already on disk and writes
one line per element an agent can act on, carrying the label, the resource id, the enabled,
checked and selected state and a tap centre, plus a last line with the screen text that belongs
to no row. The frame is not a redaction: its labels and its read line are the screen's own text
copied verbatim, so a frame carries the same sensitivity as the dump and the screenshot it
replaces and belongs exactly where those two belong. Measured over one pilot of five screens,
the frames came in between five hundred and nine hundred tokens: a twentieth of the same
screens' raw dumps at the median, a ninth on the sparsest of them, and in the region of a
quarter of what a screenshot of the same screen cost. The ratio widens as the screen gets
busier, which is the opposite of a screenshot. Those are one pilot's numbers on one application,
quoted as the band they came in at; measure your own before you plan around them.

The hook shape is the part worth copying, not the tool. A collector that pulls dumps writes the
frame beside each one in the same pass, so the bytes are on disk before any model is asked to
look, and no model token is spent producing them:

```sh
# set these two: the python that runs the kit, and the directory the kit was installed in
PY=${PY:-python3}
KIT=${KIT:-$HOME/.claude}

frame() {                                    # <base>.frame.txt and <base>.frame.json
  xml=$1; base=${xml%.xml}
  F=$KIT/tools/xmlframe.py; E=$base.frame.err
  if "$PY" "$F" --format text "$xml" >"$base.frame.txt" 2>"$E" &&
     "$PY" "$F" --format json "$xml" >"$base.frame.json" 2>>"$E"; then
    rm -f "$E" "$base.frame.ERROR.txt"; return 0   # a good run clears the older run's mark
  fi
  mv "$E" "$base.frame.ERROR.txt"; rm -f "$base.frame.txt" "$base.frame.json"
  echo "FRAME_FAILED: $xml"; return 0
}
```

The two settings at the top are the whole configuration, and the block runs as it stands under
`set -euo pipefail`, which is where a collector that leans on names defined somewhere off the
page fails first. The `return 0` is deliberate and so is the error file. A frame that fails must not take the
collector down with it, and must not pass in silence either: the tool exits 2 with one line on
stderr when a dump is missing or will not parse, the line lands in a named file, and the run says
`FRAME_FAILED` where a reader will see it. A later run that succeeds over the same base removes
that file, so a directory never shows two valid frames beside the mark of a failure that is no
longer true.

One limit is worth stating, because no XML filter can fix it. A drawing surface reaches the frame
as a node with an id, a tap centre and a `~draw` mark, and that is everything any filter can say
about it: the interior of a canvas is not in the hierarchy at all, so what has been drawn on it is
invisible to the frame and to the raw dump alike. A screen whose content is a canvas is the case
where the screenshot is still the only answer, and the frame is what tells you the screen is that
case.

## 6. The right moment: an optimum band, and why the level is second order

Let `F` be the floor, `g` the average context growth per turn, `O` the weighted overhead of one
compaction and `cr` the cache-read price (0.1). A cycle that runs from `F` to `F + B` lasts
`B / g` turns. Averaged over the cycle, each turn pays the carry of the band, about
`cr x B / 2`, plus its share of the next compaction, `O x g / B`. Minimizing the sum gives
`B* = sqrt(2 x O x g / cr)`, which is `sqrt(20 x O x g)` with `cr = 0.1`.

With the measured day (402 turns, eight compactions): `O = 126k`, `g = 1.6k` per turn and
`F = 68k`, so `B* = 63k` and the optimum trigger is about 131k tokens, 65 percent of a 200k
window. The report prints this figure from your own numbers.

The curve is flat around the optimum: the variable part is 6.4k weighted per turn at `B*`,
and 8k at half or twice `B*`, a 7 percent difference on a 22.3k turn, under 3 percent between
`0.85 B*` and `1.6 B*`. The trigger level is second order; the first-order levers, in the
measured order of size, are:

1. **The number of turns.** Every turn re-sends the context. Wake-ups that only narrate,
   notification turns that could be batched, and polling loops are pure tax.
2. **The floor**, paid on every turn (section 5).
3. **Output tokens at 5x.** A model that writes 3k tokens of narration per turn costs more in
   output than in context re-reads at 100k. Reports and briefs written by the model are the
   most expensive thing a session does.
4. **Intake.** Large tool results, images and file dumps become context that is re-read every
   turn until the next compaction. Filter at the source (PreToolUse hooks that deny or trim).
5. **Cache warmth.** A break rewrites everything at 1.25. Do not let a large context idle past
   the cache time to live; compact before a long pause, or accept a small context during it.

Compacting at 65 percent instead of 83 percent saves a few percent per turn. Compacting *at a
boundary* instead of mid-task saves the rework of a summary that cut a task in half, which is
not measurable in tokens because it shows up as wrong work. The compaction is dead time too:
the measured day spent 1,025 seconds inside its eight compactions, about two minutes each.

## 7. The toolkit

Eight pieces, all zero-token, all in this repo:

| piece | event | what it does |
|---|---|---|
| `claude/hooks/precompact-checkpoint.py` | PreCompact | writes a checkpoint file with git truth (branch, tip, uncommitted files, worktrees) for the current repository or every repository directly under `cwd`, the subagents of the session with their last words, and the last text of the dialogue; then prints the summarization instructions (keep hashes, ids, paths and the next step verbatim; point at the checkpoint for git state). Never blocks. Compactions of a subagent (payload with `agent_id`) are skipped unless `CLAUDE_CHECKPOINT_SUBAGENTS=1`. |
| `claude/hooks/postcompact-persist.py` | PostCompact | saves the summary the harness produced next to the checkpoint. Prints nothing. |
| `claude/hooks/compact-recover.py` | SessionStart (compact), and on startup, resume, clear and fork with `--rulings` | both modes open with the seat block: `Seat: orchestrator`, `Seat: analyst` or `Seat: none (lane)` from `CLAUDE_ROLE`, the loud line when no launcher variable is in the environment at all, and the newest `<seat>-resume-*.md` in `CLAUDE_BRIEFS_DIR`. After compaction, injects the checkpoint path with its disk-truth section (capped at 900), then the open owner asks, then the rulings block, then the state sheet paragraph with its gates section, then the pointers to notes, brief and landings. The rulings block is the last 30 rows of the register, sorted by their stamp and capped at 7,200 characters inside a 9,000 character total, and it prints before everything the cap can cut, so a cut never takes a ruling; a register that is missing or empty says so in one line. The open owner asks are the rows of the newest decisions file by the date in its name (`~/.claude/decisions/owner-decisions-YYYY-MM-DD.md`, moved by `CLAUDE_DECISIONS_GLOB`) that no shut word closes, last written first, each clipped to 200 characters, at most 1,200 characters at a start and 450 after a compaction, where the file's name stands in for a path too long to leave room for the newest row; a subagent gets none, and with no such file nothing prints (docs/ADOPTION.md, Open owner asks). With `--rulings` the hook prints the seat block, the open asks and the rulings block and nothing else, and it does read stdin there, because the payload is what tells a subagent from the session that launched it and a subagent gets no seat block; a tty is never read, and every other stdin is read with a bounded wait of two seconds, so a hook run by hand prints at once and a caller that opens the pipe and stays silent costs the bound and not the session. That mode is what a SessionStart on startup, resume, clear and fork wires, and the settings template wires that entry now, so an adopter sees a rulings block at every session start and not only after a compaction. The three paths are home-relative defaults moved by `CLAUDE_RULINGS_FILE`, `CLAUDE_LANE_STATE_SCRIPT` and `CLAUDE_LANE_STATE_SHEET`. Facts only, no instruction to re-read anything, since that instruction is paid for on every compaction and is obeyed even when the summary already has the answer. |
| `claude/tools/lane-state.py` | a tool, not a hook | renders the state sheet the recovery hook points at, from files already on disk: the fixed lines, the worktrees of the configured repository, the last 30 rulings by stamp, the gate exit files of the last 24 hours, the tail of the landings file, and the lane reports and briefs touched today, cut to 170 lines from the bottom of the longest cuttable section so the fixed lines, the rulings and the gates always survive. A source that is missing prints one line saying why instead of failing the render, and the write is atomic, so a session that reads the sheet mid-render never sees half of one. Configured by `~/.claude/lane-state.json`; every key it does not set falls back to a path beside that file, and with no config file at all the fallbacks sit under `~/.claude` and nothing is scanned. `CLAUDE_LANE_STATE_CONFIG`, `CLAUDE_LANE_STATE_SHEET` and `CLAUDE_RULINGS_FILE` move the config, the sheet and the register. |
| `claude/hooks/prompt-log.py` | UserPromptSubmit, and SessionStart with `--recover` (compact, and startup, resume, clear and fork) | appends the prompt just submitted to `<checkpoints>/<session8>-prompts.md` as one stamped line, whitespace collapsed, cut at 1,500 characters, and trims the file to its last 200 KB. Prints nothing on submit, because a UserPromptSubmit hook's stdout becomes context, with one exception: a seated session inside the closing round of `CLAUDE_CLOSING_HOUR` gets one line saying the day ends and what it owes first. `--recover` prints the last ten entries back under a 6,000 character ceiling, verbatim, so an order given early in a session outlives the summary that paraphrases it. What a script or another session sent into the pane is cut first and leaves a short label: a tagged message by its tags, and from `[automated ...]` or a marker of `CLAUDE_PROMPT_LOG_MARKERS` (a semicolon list) to the end of the entry when the marker opens the entry or follows a tag; inside typed words a marker cuts nothing. An entry with nothing typed left is not printed, and the last line counts those; a message from a seat stays whole. It runs after a compaction and at every other start, where a session with no log yet prints nothing (after a compaction it says there is none). Slash commands, harness tags and a subagent's prompt are not what a person typed and are skipped. |
| `scripts/compact-at-boundary.py` | a process, not a hook | watches the Claude sessions Herdr knows; when one is above a threshold of its window *and* has been waiting for input for a while (Herdr `idle`, or `done`, which is what Herdr reports right after a compaction), submits `/compact` to that pane, once, then holds that session until its transcript grows a new turn, so a submission that produced nothing is not repeated at the same number. Auto-compaction stays armed as the ceiling. |
| `scripts/compaction-report.py` | on demand | the measurement behind this document, for your transcripts. |
| `claude/tools/shell-output-by-family.py` | on demand | shell output by command family over a date window, split into main sessions, lanes and other; the measurement behind adopting or refusing an output filter. |

Data flow of one compaction with the toolkit on:

```
watcher sees idle + 65%  ->  /compact  ->  PreCompact: autosave (dialogue tail),
checkpoint (git truth + subagents + last words) and its instructions  ->  the summarizer runs
with those instructions  ->  PostCompact: summary saved next to the checkpoint  ->  SessionStart
(compact): recovery text points at the checkpoint  ->  the session continues at the floor
```

Where the files land: checkpoints and summaries go to `~/.claude/checkpoints/<project>/`
(`CLAUDE_CHECKPOINT_DIR` overrides), outside every repository, so they need no ignore rule. The
autosave is the exception. It goes to `NOTES.autosave.md` in the session's `cwd`, usually a
repository, and it is a dump of the last messages, not something to commit, so the hook makes
git ignore it before writing it: when `git check-ignore` does not already cover the name, it is
appended to `.git/info/exclude`, the repository's local list shared by every worktree, never to
the team's `.gitignore`. Nothing to remember before the first compaction, and `git add -A` does
not pick the file up. The old habit of a hand-kept `NOTES.md` is gone: no hook reads or writes
one.

Nothing in the flow asks the model to write anything before compaction: the checkpoint is
computed from disk, which is cheaper and more reliable, for the reasons in section 9.

### Turns that re-read the context for nothing

Eight more hooks cut the turns that pay a whole context read for little work. Each one says its rule at the
moment it is crossed instead of in a later review, prints at most a short notice (a deny with its reason at a wall
or a guard), never blocks on an error, and
keeps its state and log next to the hook (an environment variable moves them, for tests).

| piece | event | what it does |
|---|---|---|
| `claude/hooks/wake-turns.py` | PostToolUse, every tool | a main session only: a wake, the turn a finished subagent or background command starts, takes at most 3 API turns. At the 3rd and again at the 6th turn of one wake it adds one notice to batch what is left into one call and end the turn. It reads the last 512 KB of the transcript and keeps one small state file per session. `WAKE_TURNS_DIR` moves state and log. |
| `claude/hooks/long-run.py` | PostToolUse, every tool; with `--wall`, PreToolUse, every tool | a subagent only: when its last turn carried 200k and then 300k context tokens, one notice each to write its report as a checkpoint at the next clean point and end, after giving any verdict in full, releasing any lock and leaving no staged change, rebase or merge half made; the parent goes on with a fresh agent from that report. A main session's payload is dropped on a byte test before any parse. With `--wall` it is also a PreToolUse hook for every tool: a subagent that already got the 300k notice and whose last turn carried 330k or more is denied every tool except Write and Edit, with a reason that asks for the checkpoint report and the end of the turn, since a notice alone did not stop agents that ran on. `LONG_RUN_DIR` moves state and log. |
| `claude/hooks/two-round.py` | PostToolUse, Write, Edit and Bash | when a second BLOCK review of one piece is saved in a `reviews` folder with no diagnosis since, one notice naming the two-round rule: write `diagnosis-<piece>-<date>.md` naming the wrong premise, rewrite under it, and bound the next round to the rewrite. It sees only files named as below the table. A Bash command is read for `.md` paths in a `reviews` folder (MSYS `/c/` forms, and paths relative to the cwd or to a folder the command cds into), so a review written with a shell heredoc gets the notice too; a command that names such a file only to read it is checked the same way, and the notice still comes once. This adds about 50 ms to each Bash call. `TWO_ROUND_DIR` moves state and log. |
| `claude/hooks/idle-floor.py` | Stop | wired by default, and it acts only when `CLAUDE_ROLE` is `orchestrator`; unset that role, or set `IDLE_FLOOR_FLOOR` to 0, to turn it off. It refuses a turn end when fewer than `IDLE_FLOOR` (default 1, so only a turn end with none in flight; set 3 for the earlier floor of three) Agent-tool subagents are in flight, from 08:00 to 21:15 local (`IDLE_FLOOR`, `IDLE_FLOOR_OPEN` and `IDLE_FLOOR_CLOSE` set the floor and the hours), at most once per 10 minutes per session. It counts with the parser of `idle-guard.py`, loaded from the folder beside it, so the two hooks share one rule set. Monitors and shells never count. Fails open on every error; the log is `idle-floor.log` beside the hook. |
| `claude/hooks/inflight.py` | Stop | logs the live Agent-tool subagents of the session at every turn end, which `scripts/agents-in-flight.py --log` reads, and refuses the turn end when one of them only waits: it ends in an unbroken run of three or more tool calls that only wait or poll, its transcript stopped growing with no tool call still running, or its notification says it waits on its own background work or on a shell, each for more than 15 minutes. The run is aged by its first wait, however many polls went out in one message, and a read of an exit, log or pid file or of the process list does not break it. A wait command that also writes, builds or launches is work, and the run starts at it unless it repeats the wait before it. A later notification with a terminal status and a TaskStop that knows no such task both count as the end of the agent; a notification counts only where the harness itself wrote it, never where a command printed it or a report quotes it. An agent that SendMessage resumes is watched again, and its waiting starts at the resume. An agent whose transcript has been silent for more than a day died with no end record and is not named. The reason names the agent, its minutes and the choice: stop it, or say in one line why it must keep waiting. It ends with the house rule: the agent writes its state and ends, and a shell of the seat waits for the exit file. Each agent is named at most once per 30 minutes and three times in all, and each time leaves one `WAITING` row in the log, which the reader skips. `CLAUDE_INFLIGHT_WAIT_MIN` sets the minutes; 0 turns the refusal off and keeps the log. `CLAUDE_INFLIGHT_LOG` and `CLAUDE_INFLIGHT_STATE_DIR` move log and state. Fails open on every error. |
| `claude/hooks/guard-background.py` | PreToolUse, Bash and PowerShell | denies `run_in_background` to a subagent, except a local dev server on its list or `emulator -avd`, with no wait loop in the same command. The list: npm, pnpm, yarn or bun with `dev`, `start`, `serve` or `preview` (with or without `run`); `npx` or `bunx next dev`; `npx serve`; `vite` and `vite preview`, never `vite build`; `python -m http.server`; `manage.py runserver`; `uvicorn`; `flask run`; `php -S`; `rails s` or `rails server`; `dotnet run` or `dotnet watch`; `ng serve`. Builds and tests (`npm run build`, `npm test`, `vite build`, `pytest`) stay denied, and any server not on the list is denied too. Why: every child exit re-invokes the agent and every stop with a child alive wakes its parent for a full turn. The reason gives the detached form (a foreground call that starts the work with a log and an exit file, then the turn ends: `scripts/gate-detach.ps1` on Windows, a `nohup` line on macOS and Linux). A main session started with `--agent` (`agent_type` and no `agent_id`) is not a subagent and passes. `GUARD_BACKGROUND_LOG` moves its log and `GUARD_BACKGROUND_OFF=1` turns it off. The kit's agent definitions carry one line saying so. |
| `claude/hooks/wait-warm.py` | PreToolUse, Bash, PowerShell and Monitor | a subagent only: denies a wait loop (a shell, PowerShell or Python loop around a sleep, heredoc bodies left out) sent with a timeout over 170000 ms, and any Monitor. The harness moves a subagent call past 180 s to the background whatever its timeout, a subagent that then stops, or that waits on a Monitor, wakes its parent, and one that sits in a long call re-writes its context once its 5-minute cache is gone. The reasons give the limits of `guard-wait.py` (at most 60 s of sleep in one call, 120 s with adb), the resend with a timeout of at most 170000 for a call that stays under them, and for longer work the detached start (`scripts/gate-detach.ps1` on Windows, a `nohup sh -c '...' > log 2>&1 < /dev/null &` line on macOS and Linux) with a state file, and the end of the turn: a shell of the main session waits and resumes the agent, as `guard-wait.py` says too. A subagent is a payload with `agent_id` (or a transcript in a `subagents` folder); a main session started with `--agent` carries `agent_type` alone and is never touched. A loop that names a pass word is work that sleeps between its steps and passes: `adb`, `gradlew`, `gradle`, `ffmpeg`, `scrcpy` and `lock.d` by default, matched as the hook it generalizes matched them, so a loop that passed there passes here (`adb` and `gradle` whole, `gradlew`, `ffmpeg` and `scrcpy` anywhere, `lock.d` at the end of any word), plus the words of `"pass"` in `wait-warm.json` in the kit home (for example `{"pass": ["make"]}`), each of those matched as a whole word; the file adds to the defaults and never replaces them, and one that does not read leaves the defaults in force and the deny says so. A background call is `guard-background.py`'s alone, so no background call is denied twice, and a test holds the two hooks to the same loop patterns. `wait-warm.off` in the kit home, or `WAIT_WARM_OFF=1`, turns it off; the log is `wait-warm.log` beside the hook (`WAIT_WARM_LOG` moves it), one line per deny, which is the count that says whether it earns its place. |
| `claude/hooks/guard-wait.py` | PreToolUse, Bash and PowerShell | a subagent only: refuses a call that only waits, before it runs. That is a call whose sleeps can add up to more than 60 s (120 s when it runs adb), a loop with a sleep and no bound it can read, a `tail -f`, `Get-Content -Wait`, `Wait-Process` or `Wait-Job` with no short timeout, a `wait-marker.sh` or `wait-marker.ps1` whose seconds pass the limit (270 when the call names none), and the third short poll of one agent within ten minutes. It also refuses a wait program that `guard-wait.json` names when it is asked to wait over 240 s, and the third wait of one agent in its life; an agent whose last turn carried over 100k tokens has one wait of 60 s. The pauses between the tries of real work count in full, so three tries of `npm ci` with 30 s between them are refused. The command is parsed, so a heredoc, a quoted text or a comment that names a sleep passes, and so do a detached start, a background job and a `wait` on the jobs the same call started, one or many; what those jobs sleep counts, unless the call ends the job before the `wait` (`kill $M; wait $M`, `Stop-Job`). PowerShell follows the same rules and knows the same programs, `adb` with its 120 s included. Python code that the call itself holds (`python -c`, a heredoc, a text piped in) is read in its plain form only, statements of the module itself with the numbers written out: `time.sleep(20)`, added up; that sleep straight in the body of a `for ... in range(9)`, rounds times seconds, whether a break may end it sooner or not, and 0 when the body holds a `continue`; and one straight in the body of a `while` that only sleeps, prints and looks for a file, with no clock and no counter, which has no end. The same `while` with the test `time.time() - t < 150` (or `<=`, or `time.monotonic()`), alone or joined to looks by `and`, counts that number once. Any other sleep in it counts 0, a `while` with a counter, two clocks, an `or` beside its clock or any other clock too, and so does every sleep of code that sets an alarm or a timer, calls `os._exit` or puts another sleep or clock in place; code that names `adb` has the 120 s; node code is not read, and no script file but `wait-marker` is read. `guard-wait.json` beside the hook is optional and nothing changes without it (`GUARD_WAIT_SETTINGS` moves it): `{"programs": [{"name": "wait-file.py", "until": "--until", "clock": "%Y%m%d%H%M"}, {"name": "*-hold.sh", "seconds": "--seconds"}]}`, where `name` is the script's file name or a pattern, `until` the option with the clock at which the wait ends, `clock` its strptime form and `seconds` an option with seconds. A call with neither option is read by the clock among its arguments, in the form of `clock` or as HH:MM: `wait-file.py a.exit 14:30`, or `$(date -d '+9 min' +%H:%M)`; one with no clock that can be read counts as one of the two waits. The refusal says to start the job detached with an exit file, write the state and end the turn; a shell of the main session waits for the file. `inflight.py` names an agent that waits after the fact; this one stops the call. `wait-warm.py`'s reasons and the kit's agent definitions name the same limits, and a home that wires this hook beside texts of its own words them to match. Where both hooks refuse the same loop, both say the same. `GUARD_WAIT_OFF=1` turns it off; the log is `guard-wait.log` beside the hook (`GUARD_WAIT_LOG` moves it), one line per refusal, and the polls are kept in `guard-wait-state/` (`GUARD_WAIT_STATE_DIR`). |
| `claude/hooks/monitor-guard.py` | PostToolUse, Monitor | a main session only: each line a Monitor prints is a wake, so every Monitor the session arms gets one notice to re-arm it to print only the lines to act on and the last line, then stop the old one once the new one is armed. The command is not read, so the notice is conditional and the session decides. It never denies. `MONITOR_GUARD_LOG` moves its log, `MONITOR_GUARD_OFF=1` turns it off. |

The names `two-round.py` reads, in a folder named `reviews` (any case), are the whole contract; a review saved under any other name or folder gets no notice:

- a review is `[review-]<piece>[-r<N>]-<YYYY-MM-DD>.md`, for example `review-login-form-r2-2026-10-23.md`; its verdict is the first of BLOCK, CLEAR, PASS or FAIL in its first 40 lines, and BLOCK or FAIL counts as a block;
- a diagnosis is `diagnosis-<piece>-<YYYY-MM-DD>.md` in the same folder (the notice names the exact file to write); one named after the problem instead also counts when its first line names the piece;
- only files changed in the last 7 days count, and only reviews after every diagnosis of the piece: by the day and the round in the names when both carry `-r<N>`, else by file time.

A project that keeps a periodic waste check can read each hook's log beside its own counts: a hook whose count
does not move in two windows is not earning its notice: take it out of `settings.json`, and a line in
`hook-merge-skip.txt` keeps a later kit update from offering it again.

## 8. Install and use

The hooks install with the rest of the toolkit (`install.ps1`); `claude/settings.json` wires
them, per config directory: with account profiles (`docs/ACCOUNTS.md`) the default directory is
the only one that has them until each profile is synced with `cc <profile> -p -s`, and a session
on an unsynced profile compacts with no checkpoint and no warning. To wire them by hand, copy
the blocks from `claude/settings.json` rather than retyping them: PreCompact runs
`precompact-autosave.py` and then `precompact-checkpoint.py` in that order, PostCompact runs
`postcompact-persist.py`, and SessionStart with the matcher `compact` runs `compact-recover.py`,
each as `python "%USERPROFILE%/.claude/hooks/<name>.py"` with a timeout of 15 to 20 seconds.

A change reaches sessions that are already running: on 2.1.248, two processes started at 18:45
and 18:56 ran hooks wired into `settings.json` at 20:29, at their compactions of 20:34 and
20:40, without a restart. If a session does not pick them up, restart it.

A subagent's compaction fires the same hooks with `agent_id` and `agent_type` in the payload
while `transcript_path` still names the parent's transcript, and its summarizer ignores the
hook's instructions, so both hooks skip subagents by default; with
`CLAUDE_CHECKPOINT_SUBAGENTS=1` they write files tagged `-agent-<id>` that the session's own
recovery never mistakes for its own.

Environment knobs (all optional):

| variable | default | meaning |
|---|---|---|
| `CLAUDE_CHECKPOINT_DIR` | `~/.claude/checkpoints/<project>` | where checkpoints and summaries go |
| `CLAUDE_CHECKPOINT_ROOTS` | none | extra repositories to inspect, separated by `;` |
| `CLAUDE_CHECKPOINT_KEEP` | 40 | files kept per folder |
| `CLAUDE_CHECKPOINT_QUIET=1` | off | write the checkpoint, print no instructions |
| `CLAUDE_CHECKPOINT_SUBAGENTS=1` | off | also checkpoint subagent compactions, in files tagged `-agent-<id>` |
| `CLAUDE_CHECKPOINT_INSTRUCTIONS` | built-in text | a file with your own instructions; `{path}` is replaced |

The watcher needs Herdr (it asks `herdr agent list` for the session id and the idle state of
each pane) and reads the session transcripts under `~/.claude/projects`. Its switches are in
`--help` and in the module docstring; the ones in daily use: `--status` for one pass and the
decision table, `--dry-run` to loop and log without submitting, `--titles` to choose the panes,
`--threshold`, `--idle`, `--cooldown` and `--interval` for the numbers (defaults: window 300000,
threshold 0.65, idle 90 seconds, cooldown 900, interval 30), `--idle-states idle` to count only
Herdr's idle and not `done`, and `--stop` to ask a running watcher to exit. Set `--window 1000000`
only if the session really runs with the 1M window; the threshold is a fraction of that number.

**Select by name, not by pane.** Herdr renumbers workspaces when it restarts (`w3:p1` became
`w4:p1` overnight and the watcher sat waiting on a pane that no longer existed), and a pane id
means nothing on another machine. A session's stable identity is its name: `claude --name
orchestrator` at launch, or `/rename orchestrator` inside the session, writes a `custom-title`
row to the transcript and shows the name in the prompt box, the resume picker and the terminal
title; the launcher passes `--name <role>` by itself (`cc work -o orchestrator`, and
`-- --name x` overrides). `--titles` is a regex matched, in this order, against that transcript
name, Herdr's agent name (`herdr agent rename`), the tab label of a `-Tab` launch
(`cc-<account>-<role>`) and the terminal title; `herdr pane rename` sets a label `agent list`
does not return, so it is not matched. Convention: the launcher's roles, plus `-- --name
lane-<feature>` when several lanes run at once. A name that matches nothing is reported once and
then polled for until it appears.

One trap when submitting by hand: Git Bash rewrites a leading slash, so `herdr agent prompt
w1:p5 /compact` arrives as `C:/Program Files/Git/compact` and the session answers it as a
question. The watcher submits through Python; from a shell, PowerShell or `MSYS_NO_PATHCONV=1`.

Its `--window` defaults to 300000, the launcher's default window, so an orchestrator is sent
`/compact` at 65 percent of the window it really runs with; on a machine whose launcher has
`$DefaultWindow = 0`, add `--window 200000` to the command and to the logon task below.

Run it in a spare pane where its log is visible, or hidden with `Start-Process -WindowStyle
Hidden python -ArgumentList '"C:\path\to\claude-base\scripts\compact-at-boundary.py"','--titles','"orques|orchestr"'`.

It keeps one instance through a lock file (a pid checked against a live process, so a stale
lock from a reboot does not block the next start), logs to `~/.claude/compact-at-boundary.log`,
and survives the death of any Claude session because it is not one, and Herdr going away: each
pass logs `herdr agent list failed` and polls until Herdr is back. It does not survive a logoff
or a reboot; register it as a logon task once:

```powershell
$action  = New-ScheduledTaskAction -Execute 'pythonw.exe' -Argument '"C:\path\to\claude-base\scripts\compact-at-boundary.py" --titles "orques|orchestr"'
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
Register-ScheduledTask -TaskName 'compact-at-boundary' -Action $action -Trigger $trigger -Force
```

`pythonw.exe` runs without a console window; give its full path if it is not on PATH, and
starting before Herdr is up is fine for the reason above. `Unregister-ScheduledTask -TaskName
'compact-at-boundary' -Confirm:$false` removes it.

**One submission per position.** After a submission the watcher holds that session until its
transcript grows a new usage row, so a session that answers `Not enough messages to compact.` is
not asked again at the same number, and a prompt lost on the way or a pane that was busy looks
the same from outside and is held the same way: a failed submission is not retried, that session
is picked up after its next turn, and auto-compaction stays armed underneath. The cooldown is
the wait between two submissions to a session that did move on, and it does not grow. That is
what ends the 2026-09-02 pattern of five submissions at one number, four of them refused.

**Replacing a session.** `claude -c` or `-r` reopens a session with the context it had, so it
costs what that session cost and continues the same trajectory, while a new session handed the
newest checkpoint and summary starts a few thousand tokens in. When a session has to go (a
version upgrade, a window that died, a context that drifted), cut over at a committed
checkpoint: commit or list the uncommitted work, close, open new, and give it the newest files
under `~/.claude/checkpoints/<project>/` as its first prompt. `compact-recover.py` only runs
after a compaction, so a fresh session gets that pointer from you.

## 9. What was refuted, and why

- **"Let the model write a brief before compaction."** It would be written mid-task, at 5x per
  token, and the model cannot know what the summary will lose. A checkpoint computed from disk
  costs nothing and cannot be wrong about git state, and the model's own last words are taken
  from the transcript for free.
- **"Let the orchestrating session watch its own context."** A session polling itself pays a turn
  per poll and dies with the process it is trying to protect. The watcher is a process; a session
  may *launch* it into a pane once, and then it lives on its own.
- **"A shell script would be simpler."** The inputs are JSON (Herdr, transcripts, hook payloads)
  and the environment is Windows, where PowerShell 5.1 JSON handling and shell quoting have
  already cost real damage. The hooks were Python already.
- **"Disable auto-compaction and compact by hand."** A session that never goes idle would hit
  the hard limit mid-task. The watcher picks a better moment; auto-compaction stays the ceiling.
- **"Ride the 1M window and compact less."** Section 2. The tax is per turn, and cache breaks
  at 500k are thirty turns each.
- **"Raise the trigger so more of the window is usable."** `CLAUDE_CODE_AUTO_COMPACT_WINDOW`
  can do it, and the report will show it costs a few percent more per turn, because the last
  third of a cycle is its most expensive part. The usable share of the window is not the cost.

## 10. Validation status and limits

- Offline: `claude/hooks/tests/test-compaction-hooks.py` (18 tests, the hooks as subprocesses
  over a throwaway repository), `scripts/tests/test-compaction-decide.py` (9, the watcher's
  decision) with `test-compaction-tools.py` beside it (13, synthetic transcripts and a fake
  Herdr), `scripts/tests/test-guard-read.py` (45, the guard as a subprocess over both the Read
  and the shell route) and `scripts/tests/test-launcher-env.ps1` (the launcher's dry run: the
  default window, the switch, and the cap a zero default brings back).
- Offline: `claude/tools/tests/run-tests.py` (the record CLI as a subprocess over temporary files:
  line endings, BOM, idempotence, anchors, all-or-nothing rounds, config resolution).
- Live, end to end, on 2026-08-27 with Claude Code 2.1.250 in a throwaway session under Herdr:
  the watcher submitted `/compact` through `herdr agent prompt` at 27 percent of the window
  (53,091 tokens, idle), the pane went `working`, the PreCompact hook wrote a 1,483-byte
  checkpoint, the summarizer followed the seven-item structure of the instructions (2,310
  characters, checkpoint path cited), the PostCompact hook saved the summary 11 seconds later,
  and Herdr reported the session as `done`, which is why `done` counts as a boundary state.
- Live, the hooks alone: two 2.1.248 sessions already running when the hooks were wired ran them
  at their next compactions (a subagent's at 20:34, a session's own at 20:40), and the recovery
  text after compaction carried the checkpoint path and its disk-truth section.
- The report's exact figures come from the `compactMetadata` rows that 2.1.248 writes at each
  boundary. For the orchestrating session of that day: eight compactions of 108 to 163 seconds
  each, 1,025 seconds in total (median 127), each keeping 11,520 to 16,871 tokens (the summary
  plus a preserved tail of recent messages) out of 163,000 to 175,000.
- The checkpoint hook finishes in about two seconds on a folder with fourteen repositories; it
  stops inspecting after twelve seconds so the harness timeout never hits it.
- Not yet observed: a watcher-driven compaction of a busy session at the 65 percent threshold,
  and the payload shapes on versions after 2.1.250.
- The cost weights are relative list prices; on a subscription the currency is quota, and the
  same weights are what the quota meters are believed to track. Measure your own day.

## 11. The other meter: quota, and the pane that stops for two hours

Everything above is about the context window. A subscription account has a second meter that
stops work just as hard: a five hour usage window and a seven day one, each with a utilization
and the time it resets. When the five hour window fills, the session stops mid queue and stays
stopped until a person notices, even though the endpoint that reports the meter also announces,
to the minute, when it comes back. An overnight queue that hits the ceiling at 23:10 and reopens
at 01:00 loses the night to nobody being awake to press enter.

`scripts/quota-wake.py` is the answer, and it has the shape of the compaction watcher: a
resident process, zero model cost, that reads the meters through `scripts/usage-probe.py`, waits
for the announced reset plus a grace, confirms the meter recovered, and submits one resume prompt
to the stopped pane through `herdr agent prompt`. It wakes each pane at most once per reset,
keyed by the reset time itself, so a restart inside the same window never wakes a pane twice.

The rule that matters is the one that refuses. With the seven day meter at or above the cap the
operator set (`--cap`, default 80 percent), the account is left alone however dry the five hour
window is: a wake there does not buy work, it converts the rest of the week into unfinished work,
and crossing that line is the operator's decision, never the script's. A pane Herdr reports as
`working` is skipped for the same reason: it is still producing output, whatever the meter said a
moment ago.

Costs and limits: one HTTPS request per account per pass (default every 300 seconds, and the
wait to a known reset is exact rather than aligned to that grid), no model tokens, no request
while an account waits for a reset that has not arrived. The meters are read, never
extrapolated: the toolkit does not guess how many tokens are left before the window fills.
`scripts/usage-probe.py --csv` is the same row the nightly ledger has always appended, byte for
byte. The design, the states and the decisions behind the knobs are in
`docs/03-features/F14-quota-wake.md`.

## 12. Waiting without a session: the gate courier

A long build or test run started from a session tempts the session to wait for it: a background
wait command, or a subagent that arms a watcher. Both are paid in context. The wait's end wakes
the session, and a wake is a full turn, the whole context re-sent to read one exit code. On one
measured morning (2026-09-16, not the day of the numbers above) an orchestrator took one
full-context turn per gate ending (a mean of 275k tokens, 13 endings of 13), a low-memory guard
killed two of those background waits (426k per wake), and subagents that waited by re-arming
watchers re-sent 5.48M tokens in 48 turns.

The fix has the watcher's shape again: a resident process that belongs to no session, so no
session pays for it and no guard that kills a session's children kills it. In the private tree it
is a bash script, one per orchestrator session, launched detached. Each pass (every 20 seconds)
it lists the mtime of every gate exit file and every build `.done` marker in one stat, reads only
the files that changed, and queues each ending once, keyed by path, mtime and exit code, so a file
reused after a relaunch is a new ending when it ends again. It reports what ends after it starts,
and a restart delivers what ended while no courier ran.

Delivery is where the design was wrong twice. The first rule typed a line into the orchestrator's
pane only when the pane was idle with an empty input box. It held every ending of a working
morning (35 of 35, 2026-09-23), because a terminal multiplexer reads a session as working whenever
any of its subagents runs, which for an orchestrator is nearly always. Typing into a working pane
was worse: the screen read could not rule out a survey or a menu that the typed text would answer.
The rule that works splits the two cases:

- Pane idle, box empty, no chooser in the last screen rows: the line is typed and submitted.
- Pane working: the line goes to an outbox file, and a PostToolUse hook in the session hands it
  to the model as additional context after the session's next tool call. Nothing is typed, and
  the session reads the ending in a turn it was taking anyway.

Endings that finish together share one line: a delivery is held until 600 seconds after the
previous one (13 endings of a morning were 12 lines at 300 seconds, 9 at 600), while the first
ending after a quiet spell goes out at once. The line says it is machine text, not the owner, and
names the files to read; the session reads the exit file itself rather than trusting the line.

What it serves and what proves it: the number of gate-ending notifications and guard kills that
reached the main session per day, to zero, with the courier's own log of deliveries and hand-overs
beside it. The hand-over path is new (first hand-over recorded in a session transcript on its day
of adoption) and is kept only if hand-overs occur on each of the next two measured windows.

The code is not in this kit. It watches the exit files of a lane-gate runner and the markers of a
build mutex that are specific to one project and are not carried here either; without them it has
nothing to watch. The pattern carries: a resident watcher with no model cost, a queue keyed so a
restart neither loses nor repeats an ending, batching by a hold after the previous delivery, and
two delivery paths chosen by what the pane is doing, with the busy path going through a hook
instead of the keyboard.

### The watches a session arms for itself

The courier does not remove the waits a session arms on its own. On two measured working days,
the turns an orchestrator opened on a Monitor event or expiry were 19 and 27 percent of its
tokens. 27 of those 44 turns acted on what they read, and the other 17 changed nothing. Most
of the 17 were expiry wakes of a gate watch the session re-armed every 30 minutes. The Monitor
tool caps a timeout at 1800000 ms, so asking for a longer one buys nothing. Two rules follow.

- A watch on a pane or an agent is armed once and ends on the transition it waits for. It is not
  re-armed on expiry.
- A gate the session must act on gets one bounded background shell wait. That wait exits on the
  gate's own end line in its log, not on a Monitor that is re-armed each time it expires. A wall
  with no clock inside the day, such as a weekly quota, gets no watch at all.

What proves it: Monitor-opened turns that changed nothing, per working day, fall from 8 and 9 to
1 or less over two windows with gates running. If they do not, both rules are reverted.
