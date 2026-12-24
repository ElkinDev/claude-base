# claude-base

A portable base for working with Claude Code: a set of skills, hooks, a status line, settings, and a
per-project template with swappable profiles. Install it once at the user level and it works in every
project; drop the template into a project to give it a delivery pipeline and a profile for its stack
and tracker.

The design is two layers:
- A **user-level engine** (`claude/`) that applies everywhere: the skills, the hooks (worklog,
  branch helpers, document-to-markdown), the status line, and the base settings.
- A **per-project profile** (`project-template/`) that carries everything stack- or tracker-specific
  (gate commands, integration branch, evidence root, git discipline). The skills read the profile,
  so the same skills serve Azure DevOps, Jira, or plain git without edits.

Evidence stays out of the repository: it lands beside it, under a root written as a portable spec
and resolved per machine by `scripts/evidence-path.py`. See `docs/EVIDENCE.md`.

## What is inside
```
claude/                     -> installs into ~/.claude
  CLAUDE.md                 global always-on rules (language, voice, persona, principles)
  settings.json             base settings (status line and hooks); paths filled at install
  statusline.ps1            role / model / effort / account / folder / git / context / quota status line
  statusline.py             the same status line for macOS and Linux (and anywhere Python runs)
  claude-account.ps1        optional: switch between several Claude Code accounts (see docs/ACCOUNTS.md)
  claude-account.py         the same switcher for macOS and Linux, run by bin/cca (see docs/ACCOUNTS.md)
  merge-settings.py         helper the switcher uses to merge settings.json without dropping keys
  skills/                   28 skills (TDD, quality gates, evidence, adversarial review, commit
                            and PR text, investigation, delegation, handover, ...); the other
                            five ship as plugins, see plugins/ below. Ten of the 28 are the
                            design skills the designer agent reads (impeccable, taste-skill,
                            soft-skill, redesign-skill, brandkit, emil-design-eng,
                            animation-vocabulary, review-animations, apple-design, ui-ux-pro-max), carried
                            whole from upstream; THIRD-PARTY-NOTICES.md names each source
  hooks/                    worklog, branch helpers, markitdown, read guard, big-result alarm,
                            subagent turn budget notes, landings,
                            the orchestrator's idle floor (idle-floor.py, a Stop hook that
                            refuses a turn end with no subagent in flight, a floor of one
                            that IDLE_FLOOR raises; wired by default, acts only when
                            CLAUDE_ROLE is orchestrator, off by unsetting that role or
                            setting IDLE_FLOOR_FLOOR to 0),
                            the log of the subagents in flight (inflight.py, a Stop hook that
                            also refuses a turn end while one of them only waits),
                            session audit, compaction checkpoint + summary persistence + recovery,
                            the wake-turn, long-run and two-round notices, the subagent
                            background and wait guards, and the Monitor notice
                            (docs/CONTEXT-ECONOMICS.md, section 7)
  agents/                   seven agent definitions with their skills preloaded: analyst, bench,
                            designer, implementer and reviewer on the opus alias,
                            implementer-light on sonnet, bulk-reader on haiku (INSTALL.md
                            says why aliases and not versioned ids); -Sdd copies them into a
                            project as well
  seats/                    two seat files, orchestrator and analyst: the chair a long-lived session
                            holds, appended to its system prompt by the launcher (docs/SEATS.md)
  tools/                    record.py: append, amend or swap a record in any file from a payload on
                            stdin, line ending and BOM kept, one call per round instead of a script;
                            wait-marker.sh and its .ps1 twin: block until a marker file appears, at
                            most 270 seconds, so no wait outlives the prompt cache; ask-planner.sh
                            and its .ps1 twin, with planner-law.md as their system prompt: one
                            stateless planning call, a packet in and a plan or a verdict out, for
                            the hours the planning model is rationed; shell-output-by-family.py: the
                            transcripts' shell output by command family, main sessions against
                            lanes, so a filter or wrapper is judged against the families that
                            dominate here and not against its own benchmark;
                            xmlframe.py: one compact frame from one raw uiautomator XML dump,
                            the actionable elements with their state and a tap centre in the
                            region of a twentieth of the dump, for an agent driving a device
                            without paying for a screenshot; tests and three synthetic dumps
                            under tools/tests/, run with
                            python claude/tools/tests/test-xmlframe.py;
                            shell-reaper.py and msys_tree.py: an optional scheduled task, Windows
                            only (every 10 minutes, install/shell-reaper.ps1), that ends Claude Code
                            Bash tool shells that outlived their call and keep their agent waiting;
                            its rules, config and stop file are in INSTALL.md, tests under tools/tests/
project-template/           -> copy into each project
  AGENTS.md                 portable working rules for every agent (voice, persona, git, TDD,
                            evidence, pipeline, learnings), in sections scripts/agents-md.py keeps
  CLAUDE.md                 @AGENTS.md plus what is Claude Code's own: skills, context economy,
                            memory, the compaction summary
  CLAUDE.project.md         the active profile to fill per project
  profiles/                 examples: azure-devops-dotnet, jira-git, plain-git, personal-notes
  .claude/settings.local.json   project hook wiring (branch hooks)
  .claude/settings.json     plugin source and the plugins a scaffolded project enables, rendered
                            by the installer from the clone it runs out of; it wires no hook
  .claude/settings.gradle.json  the same file plus the gradle output hook, rendered in its place
                            when a project is scaffolded with -GradleHook
  scripts/hooks/            run-logged.py (named in CLAUDE.md), copied into every project, and
                            filter-gradle-output.py (the PreToolUse hook), copied with -GradleHook
  docs/                     spec structure for spec-driven projects (for /sdd, /delivery:sdd from the marketplace)
.claude-plugin/             marketplace manifest: the plugins this repository publishes
plugins/                    the skills that only make sense as a set, packaged for `claude plugin`.
                            For five of them these are the same files on a second channel: a
                            machine takes those through the installer or the plugin channel,
                            never both. The third plugin has one channel of its own
  delivery/                 story, sdd, work-item: one task from the tracker to the evidence pack
  orchestration/            wave-orchestration, herdr-driving: several agents at once, and the
                            panes that host them
  groundwork/               design vocabulary and spec slicing, skipped by the installer so its
                            two skills exist only as `/groundwork:...`; carries its own NOTICE.md
THIRD-PARTY-NOTICES.md      the upstream licence of the skills derived from a third-party set, and
                            the source repository and author of each design skill carried whole
herdr/                      Herdr multiplexer config, the Ctrl+Alt+N global hotkey, the verified
                            version and the CLI surface the kit drives
scripts/                    zero-token tooling: usage ledger and board, compaction watcher and report,
                            quota wake, evidence-path resolver, preflight doctor
  usage-probe.py            one shot read of the five hour and seven day usage meters: human lines,
                            --csv for the nightly ledger, --json for the quota wake
  quota-wake.py             resident watcher: waits for the announced reset of a dry five hour
                            window, confirms the meter came back, and prompts the stopped pane
                            once, never while the seven day meter is at or above the cap
  quota_states.py           the quota decision with no process around it: two meters in, one verdict
  usage_meters.py           credentials, endpoint and meter parsing, shared by the two above
  herdr_panes.py            pane plumbing shared by the compaction watcher and the quota wake:
                            what Herdr knows, which panes a selector means, one instance at a time
  kit-restore.py            roll one install back: restores what it replaced, removes what it created
  sanitize-check.py         guard that blocks a push carrying a personal path, a real address, a
                            credential shape or a private name, and a commit once the optional
                            pre-commit hook is installed
  video-digest.py           a recording to one Markdown file an agent reads: a timestamped
                            transcript per audio track, keyframes kept against the last kept
                            frame with a floor of one a minute, each frame indexed to its
                            transcript line; ffmpeg plus a local Whisper engine, standard
                            library only, and the video-digest skill says when to run it
docs/                       status line, accounts, permissions, adoption, evidence, memory notes,
                            context economics
install.ps1                 installer (user scope, and -Project to scaffold a project). It never
                            overwrites or deletes a file it did not write; -DryRun shows the plan
install.py                  the same installer for macOS and Linux, with the same manifest, backups and
                            switches (--dry-run, --project, ...; the PowerShell spellings work too)
install/                    what the installers run on: lib.ps1 the ownership rule, backup.ps1 the
                            backup record, adopt.ps1 the preflight and the exclude file, and their
                            Python twins kit_lib.py and kit_adopt.py; get.ps1 and get.sh, the one-line
                            installers; the daily update for each system
```

## Quickstart
On a new Windows machine, one line does all of it: it checks git, Python and Claude Code and offers to install a
missing one, clones the kit into `%USERPROFILE%\claude-base`, runs the installer, asks whether to add Herdr (Enter
is yes) and ends with the doctor. `INSTALL.md` has the options.

Press Windows + R, paste this whole line and press Enter. It also works in a PowerShell window. The Run box finds
PowerShell even on a machine whose PATH lost its folder, where the Command Prompt answers that `powershell` is not
recognized:
```
powershell -NoExit -NoProfile -ExecutionPolicy Bypass -Command "ri ~\claude-base-get.ps1 -ea 0; irm https://raw.githubusercontent.com/ElkinDev/claude-base/main/install/get.ps1 -OutFile ~\claude-base-get.ps1; ~\claude-base-get.ps1"
```
The line saves the installer as `claude-base-get.ps1` in your user folder and runs it from there; you can delete
that file when it ends. The window stays open so you can read the result. The shorter form that pipes `irm` into
`iex` is stopped by Microsoft Defender (it reports Trojan:Win32/Commando.A!ml), and nothing is installed. If the
antivirus stops this line too, update its definitions and try again, or download `install/get.ps1` from the
repository page and run it as `INSTALL.md` shows.
The kit lands in your user profile (`%USERPROFILE%\.claude`), so Claude Code picks it up in whatever folder you
open it. Keep the clone all the same: updates, `-Project` and the Herdr hotkey run from it. To keep it in another
folder, pass `-Dir` (`INSTALL.md`).

On macOS (and Linux), paste this into a terminal instead. It checks the Command Line Tools (git and Python) and
Claude Code, clones the kit into `~/claude-base`, runs `install.py`, asks about Herdr and ends with the doctor:
```
curl -fsSL https://raw.githubusercontent.com/ElkinDev/claude-base/main/install/get.sh | bash
```
The kit lands in `~/.claude` exactly as on Windows: the same skills, hooks and agents, the hooks run with `python3`,
the status line is `statusline.py`, and the account switcher is `cc` as on Windows, a shell function that runs `cca`.
From a clone the installer is `python3 install.py`, with the same switches (`--dry-run`, `--project <path>`,
`--permissions ask`, ...); `INSTALL.md`, "macOS and Linux", has the details.

### Updating
Paste the same line again. It pulls the clone and re-runs the installer, and that is the whole update: files
nobody edited are refreshed, a file you edited is kept with the kit version beside it as `<name>.new`, and when
your own `settings.json` already runs the kit's hooks, the hooks a newer kit adds are written into it for you
(after a backup, nothing of yours removed or changed, a hook you moved or deleted left as you left it, and a file
whose layout it cannot write back byte for byte left alone; `-NoHookMerge` at the end of the line skips the step).
A running session's file watcher normally picks the change up; if a new hook does not show in one, reopen it.
From a clone the same update is `git pull` and then `install.ps1`. `INSTALL.md` has the details.

To have it done for you every day, paste this once: it is the same line with the daily update switched on, and it
installs the kit too on a machine that does not have it. On Windows:
```
powershell -NoExit -NoProfile -ExecutionPolicy Bypass -Command "ri ~\claude-base-get.ps1 -ea 0; irm https://raw.githubusercontent.com/ElkinDev/claude-base/main/install/get.ps1 -OutFile ~\claude-base-get.ps1; ~\claude-base-get.ps1 -AutoUpdate"
```
On macOS:
```
curl -fsSL https://raw.githubusercontent.com/ElkinDev/claude-base/main/install/get.sh | bash -s -- --auto-update
```
If you installed with other options, keep them on the line. On Windows it registers a scheduled task of
your own user, with no elevation, that pulls the clone at 05:00 (or as soon as you sign in after a day the machine
was off), hidden and with no question, and installs only when the clone moved past the last install. It follows
your last choices, never the ones of the day you enabled it: every install, by hand or by the task, records the
commit and the options it ran with, the task replays that record, the permission mode is the one your
`settings.json` has at that moment, and it changes nothing outside the kit home (your PATH, Herdr and the task
itself are left as they are). Each run writes `<kit home>\logs\auto-update-<date>.log` (the last 30 are kept), and
the next Claude Code session prints one line when a run updated the kit (the new commit, how many files changed,
the hooks it added) or failed, with the log path. A failed pull (a clone with changes of its own, no network, a
moved clone) changes nothing; a run that hung on something is stopped after 30 minutes and reported the same way. A
pull that worked followed by an install that failed leaves the clone at the new commit and the kit home as that
install left it, and the next day's run tries the install again. `-NoAutoUpdate` on the same line removes the task
and does nothing else, even with the clone gone. On macOS the job is a LaunchAgent of your own user, at the same hour, and
`--no-auto-update` removes it.

By hand, from a clone:
```
# check the machine has what the kit needs (git, python, claude, Git Bash, optionally Herdr)
python scripts\doctor.py

# install the guard that blocks a push carrying a personal path, an address or a secret,
# and the commit-msg hook that strips AI attribution from a message
# (add --pre-commit to check what a commit is about to record as well)
python scripts\sanitize-check.py --install-hook

# see the whole plan first, one line per file, writing nothing
powershell -ExecutionPolicy Bypass -File .\install.ps1 -DryRun

# user-level engine
powershell -ExecutionPolicy Bypass -File .\install.ps1

# same, but keep Claude Code's permission prompts instead of bypassing them
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Permissions ask

# scaffold a project
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Project C:\Repo\my-app
# then copy the closest project-template\profiles\*.md over my-app\CLAUDE.project.md and fill it
```
On a machine that does not run the installer, the two skill sets come from the marketplace instead:
```
claude plugin marketplace add <owner>/<repo>
claude plugin install delivery@claude-base
claude plugin install orchestration@claude-base
claude plugin install groundwork@claude-base
```
One channel per machine, never both. From the marketplace the five skills arrive namespaced
(`/delivery:story`, `/delivery:sdd`, `/orchestration:wave-orchestration`); from the installer they
land under their bare names (`/story`, `/sdd`, ...) exactly as before. A machine that took both
would carry two copies of each, free to drift apart. Everything else, the agents, the hooks and the
status line, has one channel only: the installer.

`groundwork` is the third line above and it belongs on every machine, because the installer skips
it deliberately. Its skills therefore have a single form, `/groundwork:codebase-design` and
`/groundwork:slice-plan`, and the rule holds per skill rather than only per machine. A project
scaffolded with `-Project` enables the plugin for itself, pinned to the commit of the clone that
scaffolded it, so it has them on first open.

See `INSTALL.md` for a full setup, including another machine, Herdr, and the hotkey. Installing into
a repository that already has company rules, git hooks or lint wiring is covered on its own in
`docs/ADOPTION.md`: the kit never overwrites or deletes what it did not write, it backs up before
every write, and one command rolls a whole run back.

## Several accounts
Claude Code has no native multi-account support, so switching between a personal, work and client
account means logging out and back in. The optional `claude-account.ps1` gives each account its own
config directory and swaps them with an environment variable, so they can all be signed in at once,
one per window. Shared skills, plugins and agent memory stay in one place.

It works with any number of accounts. With one account there is nothing to set up: `claude` keeps
using `~/.claude` and the script sits unused. With two or more, the account already in `~/.claude`
is `default` and every other one is a profile you create once. The installer makes `cc` a command
in any terminal opened after it runs (`cc.cmd` in `~/.claude/bin`, on the user PATH), with no
PowerShell profile line and no execution policy change. Each machine signs in to each account once.
```
cc work -p        create the profile
cc work           open it here (signs in the first time)
cc                list the accounts and which one this window is on
```
Hooks live per config directory: one added to `~/.claude/settings.json` reaches a profile only after
`cc work -p -s`, so run that for each profile whenever the default's hooks change.

On Windows the switcher is PowerShell, with directory junctions and the token in `.credentials.json`.
On macOS and Linux it is `claude-account.py`, with the same flags, symbolic links instead of
junctions, and the command on PATH is `cca`, because `cc` is the C compiler there and a `cc` on
PATH would break every build that calls it. The installer adds a `cc` shell function to your zsh or
bash rc file that runs `cca` for an account and the compiler for anything else (`cc -o app main.c`),
so `cc work -p`, `cc work` and `cc` read as on Windows. On macOS each
profile's token lives in the login Keychain, so every profile signs in once, and a rename means
signing in again. See `docs/ACCOUNTS.md`, "macOS and Linux".

`docs/ACCOUNTS.md` covers the wiring, the shortcuts, the session roles, and the traps that cost real
damage: deleting a profile through a junction, and the PowerShell 5.1 JSON parse that silently signs
an account out.

## Documentation
| Document | What it covers |
|---|---|
| `INSTALL.md` | full setup, another machine, Herdr, the global hotkey |
| `docs/ADOPTION.md` | adopting the kit in a repository that already has rules: what it writes, what it never touches, how to keep it local, how to roll it back |
| `docs/AGENTS-SUPPORT.md` | what the kit gives each coding agent (Claude Code, pi): the only place that claims support |
| `docs/EVIDENCE.md` | where evidence lives (beside the repo, not in it), the spec grammar, and the resolver |
| `docs/ACCOUNTS.md` | several Claude Code accounts, shortcuts, and the traps |
| `docs/SEATS.md` | seats: the chair a long-lived session holds, how it is launched and resumed, and what the hooks print |
| `docs/PERMISSIONS.md` | what bypass mode trades, and how to change it |
| `docs/STATUSLINE.md` | status line segments, wiring, and customization |
| `docs/MEMORY.md` | conventions for the agent's persistent memory |
| `docs/CONTEXT-ECONOMICS.md` | what a turn costs, what compaction costs and saves, the threshold knobs, and the boundary watcher |
| `docs/tsql-rules.md` | optional stack addendum with portable SQL Server rules |

## The pipeline
One entry point drives a task end to end, keeping a STOP gate at each step:
`/story <id>` (`/delivery:story` from the marketplace) -> work-item (branch + evidence, `/delivery:work-item`) ->
explore-and-plan -> tdd-workflow -> quality-gates -> e2e + automation -> definition-of-done ->
evidence-report. Trigger any sub-skill directly for a partial run.

## Notes on the defaults
The base ships opinionated personal defaults you should review before adopting:
- `settings.json` sets `permissions.defaultMode: bypassPermissions` and
  `skipDangerousModePermissionPrompt: true`. That trades safety prompts for speed, and it is what
  the delivery skills assume. Install with `-Permissions ask` to keep the prompts instead, or change
  it later per project. `docs/PERMISSIONS.md` explains what you are trading and how to switch.
- `model`, `effortLevel`, `modelSettings`, `theme`, and `tui` are personal preferences; adjust to taste.
  `modelSettings` holds the effort of one model id: a new model starts at its own default (medium on
  Opus 5.6 and Sonnet 5.6) until it has an entry (docs/ACCOUNTS.md, "An effort per role").
- The house style is English, Conventional Commits, no em-dashes, and no AI attribution. It is a
  default, not a law; relax it in your project profile if you disagree.

## License
MIT. See `LICENSE`.
