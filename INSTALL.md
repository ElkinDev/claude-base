# Install

## One command (Windows)
Press Windows + R, paste this whole line and press Enter. It also works in a PowerShell window. Nothing needs
administrator rights except installing Git for Windows, whose installer asks for them when git is missing:
```
powershell -NoExit -NoProfile -ExecutionPolicy Bypass -Command "ri ~\claude-base-get.ps1 -ea 0; irm https://raw.githubusercontent.com/ElkinDev/claude-base/main/install/get.ps1 -OutFile ~\claude-base-get.ps1; ~\claude-base-get.ps1"
```
The Run box finds PowerShell through Windows' own App Paths entry, so it works on a machine whose PATH lost the
PowerShell folder, where the Command Prompt answers that `powershell` is not recognized. `irm` alone is not
recognized in the Command Prompt either, since it exists only in PowerShell. `-NoExit` keeps the window open at the
end, so the result can be read.

The line removes a copy left by an earlier run, saves `get.ps1` as `claude-base-get.ps1` in your user folder and
runs it from there; you can delete that file when it ends. It never pipes the download into `iex`: Microsoft
Defender stops `irm ... | iex` on a command line (it reports Trojan:Win32/Commando.A!ml), and nothing is installed.
For the same reason the Claude Code installer (in `get.ps1`) and the Herdr installer (in `install/herdr.ps1`) are
saved to the temp folder, run as a file and removed. If the antivirus stops the line, update its definitions and try
again, or download `install/get.ps1` from the repository page and, in a PowerShell window opened in that folder, run
`powershell -ExecutionPolicy Bypass -File .\get.ps1`, which keeps the result on screen. Right-click and Run with
PowerShell works too, but that window closes the moment the run ends. With options, a long line is safer in a
PowerShell window than in the Run box, which cuts a line past its length limit.

A local execution policy does not stop it: the line runs PowerShell with `-ExecutionPolicy Bypass`, and so does every
script it starts. A policy set by Group Policy on a managed PC still applies, and one set to AllSigned or Restricted
refuses the saved file.
`install/get.ps1` does sections 0, 1 and 3 below in one run:
1. It checks git (Git for Windows, which also brings the Git Bash the hooks run in), Python 3.8+
   and Claude Code, and offers to install a missing one: git and Python through winget, Claude
   Code through npm when npm is on PATH (`npm install -g @anthropic-ai/claude-code`, which works
   on machines that allow npm but no installers), else through its official installer. A Claude
   Code already installed, from npm or the installer, is left as it is. A tool you decline stops
   the run before anything of the kit is written.
2. It clones the kit into `%USERPROFILE%\claude-base`, or updates a clone of this repository that
   is already there. A folder there that is not a clone of this repository is refused, never touched.
3. It runs `install.ps1` at user scope (section 1), which overwrites nothing of yours.
4. It asks whether to add Herdr, on its preview channel. Enter is yes: section 3 runs for you.
5. It runs the doctor and lists what is left by hand: signing in to Claude Code, and a project.

Options go after the file name at the end of the line, inside its quotes, for example
`~\claude-base-get.ps1 -NoHerdr` or `~\claude-base-get.ps1 -Dir 'C:\Repo\claude-base'`:
```
powershell -NoExit -NoProfile -ExecutionPolicy Bypass -Command "ri ~\claude-base-get.ps1 -ea 0; irm https://raw.githubusercontent.com/ElkinDev/claude-base/main/install/get.ps1 -OutFile ~\claude-base-get.ps1; ~\claude-base-get.ps1 -NoHerdr"
```
`-Herdr` or `-NoHerdr` answers the Herdr question, `-Yes` answers yes to every question, `-Dir`
picks another folder, `-Permissions ask` keeps Claude Code's prompts, and `-DryRun` installs nothing
and shows the installer's plan when a clone is already there.

Where the clone lives does not change where the kit works: the installer copies the kit into your user profile
(`%USERPROFILE%\.claude`), and Claude Code reads it there in whatever folder you open it. To keep the clone in
another folder, such as `C:\Repo\claude-base`, run the command with `-Dir C:\Repo\claude-base`, and set the user
variable `CLAUDE_BASE_DIR` to the same folder so a later run updates that clone and does not make a new one in the
default folder. A run with Herdr (`-Herdr`, or yes to its question) says when the Ctrl+Alt+N shortcut still
points at the old clone and prints the line that repoints it; run that line before you delete the old clone. Keep
the new clone: updates, `-Project` and the Herdr hotkey run from it.

The hooks and the status line start Windows PowerShell by its full path, so they work on a machine whose PATH lost
the PowerShell folder. An install that finds a `settings.json` you edited keeps yours and writes the kit version
beside it as `settings.json.new`; on such a machine, take the hook commands from the `.new` into yours, or its
hooks keep starting PowerShell by name and fail. The automatic merge under Updating adds hooks the file lacks, it
does not rewrite the ones already there.

## One command (macOS and Linux)
Paste this line into a terminal (Terminal.app, iTerm2, or any shell):
```
curl -fsSL https://raw.githubusercontent.com/ElkinDev/claude-base/main/install/get.sh | bash
```
Options go after `bash -s --`, for example
`curl -fsSL https://raw.githubusercontent.com/ElkinDev/claude-base/main/install/get.sh | bash -s -- --no-herdr`. The
same switches as the Windows line exist, in either spelling: `--herdr`/`--no-herdr`, `--yes`, `--dir <folder>`,
`--permissions ask`, `--no-hook-merge`, `--auto-update`/`--no-auto-update` and `--dry-run` (or `-NoHerdr`, `-Dir`,
...). The questions are read from the terminal, so they work through the pipe; to read the script first, save it
(`curl -fsSL <url> -o ~/claude-base-get.sh`) and run it with `bash ~/claude-base-get.sh`. The whole script runs only
once it has downloaded in full, so a download cut short runs nothing.

`install/get.sh` does on macOS what `get.ps1` does on Windows:
1. It checks git and Python 3.8+, which on macOS both come with Apple's Command Line Tools, and Claude Code. When
   the tools are missing it opens Apple's installer (`xcode-select --install`, a window of its own; run the line
   again when it has finished). Claude Code is installed through npm when npm is on PATH, else with its official
   installer (`https://claude.ai/install.sh`), saved to a temp file and run as a file. On Linux a missing git or
   Python is named with the package manager line to install it.
2. It clones the kit into `~/claude-base` (or `--dir`, or `$CLAUDE_BASE_DIR`), or updates a clone already there.
3. It runs `install.py` at user scope (section 1), which overwrites nothing of yours, after asking whether to add
   Herdr (Enter is yes).
4. It runs the doctor and lists what is left by hand: signing in to Claude Code, and a project.

The rest of this file names the Windows commands; the macOS and Linux form of each is in "macOS and Linux" below.

## 0. Check the machine first
```
python scripts/doctor.py
```
One line per check, `ok | warn | FAIL`. It exits 1 only when a required tool is missing (git,
Python 3.8+, Claude Code, and on Windows the Git Bash the hooks run through), so fix every FAIL
before installing. Herdr is optional: when it is absent you get a warning and nothing else, and
when it is present the doctor also probes the subcommands this kit drives. `--json` prints the same
checks for a script.

## 1. User-level engine
Installs the skills, hooks, and status line into `%USERPROFILE%\.claude` (or `$KIT_HOME` when you
set it), and sets up `settings.json`. See the plan first, then run it:
```
powershell -ExecutionPolicy Bypass -File .\install.ps1 -DryRun
powershell -ExecutionPolicy Bypass -File .\install.ps1
```
Nothing you already have is overwritten or deleted. Any file the installer did not write itself is
backed up, kept exactly as it is, and the kit version lands beside it as `<name>.new` for you to
merge by hand. If you already had a `settings.json`, that means `settings.json.new`: keep your own
keys and add the `statusLine` block and the compaction hooks (PreCompact checkpoint with summary steering, PostCompact summary
persistence, SessionStart recovery; see `docs/CONTEXT-ECONOMICS.md`). Copy the `modelSettings` entry
too: a top-level `effortLevel` does not reach Opus 5.6, which runs at medium without it. That hand merge is needed once:
see Updating below for what later runs do on their own.

### Updating

The worklog hooks left the kit on 2026-10-28. The merge below only adds hooks, so an install made before
that date still runs them: delete from your settings.json the four blocks whose command names
`worklog-context.ps1` or `worklog-snapshot.ps1` (SessionStart, PreCompact, SessionEnd, Stop).
Run the same one line you installed with (the line at the top of this file, with the options you used, if any). It runs `git pull --ff-only` in the clone and then `install.ps1`; from a clone by hand it is `git pull` and
then `install.ps1`. The run refreshes every file nobody edited and keeps the ones you did, as on the first install.

Your `settings.json` gets one more step. When the installer keeps it (you or Claude Code changed it, so it differs
from what the kit wrote) and it already runs at least one of the kit's hooks, `claude\merge-hooks.py` adds the
hooks a newer kit brings, under their event and matcher. A hook is known by its event, its matcher, the script its
command runs and the arguments after that script, not by the interpreter: `py -3` for `python`, or a full PowerShell
path for a bare one, is the same hook, and the same script with other arguments is another one. What the kit has
already offered is kept in `.kit-hooks-merged.json` in the kit home, and only hooks outside it are added, so a hook
you take out after it was merged stays out. That record moves only when a merge writes your file or finds every new
hook already there: a run with `-NoHookMerge`, or one that leaves your file alone, offers the same hooks next time.
On the first run it is seeded from the kit hooks your file already runs, never from the `settings.json.new`, so a
kit hook you took out before that run is offered once, on a line of its own; name its script in
`hook-merge-skip.txt` to keep it out for good.

It only adds: your keys, your hooks and their order stay as they are. The file is written only when its layout is
the one the tool writes back byte for byte (an indent of spaces, the layout Claude Code itself writes) and no key
appears twice; any other layout, a file with none of the kit's hooks, a file that is a link, and a file that does
not parse or whose hooks are not the shape Claude Code reads are all left alone, with one line naming the `.new`.
Before the write the file is copied into the run's backup folder and recorded as `merged`, with the hash it has
after the merge, so `python scripts\kit-restore.py --stamp <stamp>` (the run prints it) puts it back, with the merge
record, while you have not changed it since. The plan shows each added hook on a `hooks+` line, and `-DryRun` shows
them without writing.

- `-NoHookMerge` (on `install.ps1` or at the end of the `get.ps1` line) skips the step and leaves the new hooks in
  `settings.json.new` for you.
- A script name on a line of `hook-merge-skip.txt` beside `settings.json` (for example `turn-budget.py`) is never
  added, whatever the merge record says.
- A running Claude Code session's file watcher normally picks the change up. If a new hook does not show in an open
  session, close it and open it again.

#### Updating every day on its own
`-AutoUpdate` (at the end of the `get.ps1` line, or on `install.ps1` run from a clone) registers a scheduled task of
your own user, with no elevation and no stored password, named `kit-auto-update-` and a short hash of the kit home's
full path (case and slash direction do not matter), so each kit home has exactly one. Every day at 05:00, or as soon
as you sign in after a day the machine was off (the task's "run as soon as possible after a missed start"), it runs
`<kit home>\kit-auto-update.ps1`, a copy of `install\auto-update.ps1` that every install refreshes. The task itself
carries no option: it names the clone and the kit home, nothing else.

Every install that finishes, by hand or by the task, writes `<kit home>\.kit-install.json`: the commit it installed
and the options it ran with. The daily run pulls the clone with `git pull --ff-only` and runs `install.ps1` only
when the clone's commit differs from that record's. It follows your last choices, never the ones of the day you
enabled it:

- `-NoHookMerge` is taken from the record, so the last install you ran by hand decides it.
- The permission mode is read from the `settings.json` in use at that moment (`bypassPermissions` is bypass,
  anything else is ask).
- It installs with `-Unattended`: the kit home and nothing outside it. These steps of a hand install are skipped,
  each with a line in the log: the user PATH entry for `cc` (a folder you took off your PATH stays off), Herdr (its
  installer, its `config.toml`, its integration and the Ctrl+Alt+N shortcut), and the scheduled task. Nothing is
  asked.
- A hand update writes the record too, so the next daily run finds nothing to install and reports nothing.
- An install from another clone than the task's (a second checkout) is your latest choice: the daily run installs
  nothing and waits, said once in the notice, until an install comes from the task's clone again, and then resumes
  by itself.
- With the record missing or unreadable, the run passes `-NoHookMerge`, since a choice nobody can read never
  touches your `settings.json`, and its install writes the record again.

It never waits on a question: git runs with prompts off and, unless you have an ssh of your own (`GIT_SSH_COMMAND`,
`GIT_SSH` such as plink with pageant, or `core.sshCommand`, which are left as they are), ssh in batch mode, so a key
with a passphrase fails the pull instead of waiting. One run at a time per clone: a run holds a lock inside the clone's `.git` folder, and a run
that cannot take it within ten minutes logs a skip line and leaves no notice.

It shows no window. The task starts `conhost.exe --headless`, which runs PowerShell on a console with no window;
a task that starts `powershell.exe -WindowStyle Hidden` still opens a Windows Terminal window on Windows 11.

- The log of each run is `<kit home>\logs\auto-update-<yyyy-MM-dd>.log`; the last 30 are kept. Each run starts with
  a `start` line and ends with a `done`, `failed` or `skipped` line. The task's last run result in Task Scheduler
  always reads 0; the log is where the outcome is.
- A failed pull changes nothing: a clone with changes of its own, no network, a branch that went its own way, or a
  clone that was moved or deleted (the copy in the kit home still runs, logs it and reports it).
- A pull that worked followed by an install that failed leaves the clone at the new commit and the kit home as that
  install left it (its output is in the log). The record moves only after an install that succeeds, so the next run
  tries the install again.
- A run the task stopped at its 30-minute limit has a `start` line and no end line; once that is older than the
  limit, the next session reports it as a failure and writes the end line, so it is reported once.
- The next Claude Code session (start or resume) prints one line when a run moved the kit or failed since the
  last notice, through the `kit-update-notice.py` session-start hook: the new commit and the one installed before,
  how many files changed, the hooks the update added, or the failure line, and the log path. A run that found
  nothing new, or skipped, prints nothing, and two sessions that start together print it once.
- `-NoAutoUpdate` removes this kit home's task and does nothing else: no clone is needed, nothing is pulled or
  installed, so it changes no setting, whatever other options the line carries. The logs stay.

It also makes `cc`, the account switcher, a command: `cc.cmd` lands in `<kit home>\bin` and that folder is
added to your user PATH once, keeping the other entries as they were. A terminal opened after the run finds `cc`
with no PowerShell profile line and under any local execution policy; one set by Group Policy still applies
(`docs/ACCOUNTS.md`).

Requirements: Windows PowerShell 5.1+, `git` on PATH, and a terminal font with emoji for the status
line glyphs.

#### Ending stuck shells (optional, Windows only)
Claude Code's Bash tool sometimes leaves a shell running after its call is over, and the agent that started it keeps waiting on it. `shell-reaper.py` finds those shells and ends them. It is not part of `install.ps1`; register it by hand, once per kit home, after an install (it needs `shell-reaper.py` and `msys_tree.py` in `<kit home>\tools`, which every install copies). It is Windows only: it reads Git for Windows' process list, ends trees with `taskkill` and is registered in Task Scheduler, and it has no macOS or Linux form:

**Before registering the task:** name your own long jobs in `shell-reaper.json` under `exempt` (or run the tool with `--dry` and read what it would kill). The task ends the whole process tree of any agent tool shell past three age limits: 45 minutes with no wait token in its command, 150 minutes with a wait token, 390 minutes with a gate token. A dev server, a long test suite or a training script started from a tool call is such a shell, so it dies at 45 minutes unless it is exempt. The script refuses (exit 2, nothing registered) while no `shell-reaper.json` exists in the kit home; `-Force` registers anyway.

    powershell -ExecutionPolicy Bypass -File .\install\shell-reaper.ps1 -DryRun     what it would register
    powershell -ExecutionPolicy Bypass -File .\install\shell-reaper.ps1             register it (-Force: without a config)
    powershell -ExecutionPolicy Bypass -File .\install\shell-reaper.ps1 -Remove     remove it

The task is named `kit-shell-reaper-` and a short hash of the kit home's path, so each kit home has its own and `-Remove` takes only that one. It runs as your user, with no elevation, no stored password and no window (`pythonw.exe`, the one beside the `python.exe` on PATH, or the file `-Python` names), every 10 minutes, ends at most 5 trees per run and is stopped at 15 minutes. With either tool file missing, the script refuses and registers nothing.

- Config: `<kit home>\shell-reaper.json`, needed before registering (or `-Force`). Copy `claude/tools/shell-reaper.example.json` there. `exempt` adds tokens to the built-in ones (gradle, gradlew, java, lockrun, gate-detach, espera.py, espera.exe): a shell whose command names one as a whole word is never killed, only noted in the log once it is past 390 minutes. `repo_roots` lists the folders under which orphan process trees are reported (report only, never killed); with none, nothing is reported. Keys starting with an underscore are notes. Any other key, or a value that is not a list of non-empty strings, makes a run log one `CONFIG-ERROR` line, read and kill nothing, and exit 1.
- Stop file: create `<kit home>\shell-reaper.stop` and every run writes one line and touches nothing until you delete it.
- Log: `<kit home>\logs\shell-reaper.log`, one line per action. It is only appended to, never rotated; trim it by hand if it grows.
- `--dry`: `python <kit home>\tools\shell-reaper.py --dry` prints what a run would do, kills nothing and logs nothing. `--home <dir>` points a run at another kit home (the task passes its own; otherwise `KIT_HOME`, else `~/.claude`).
- `MSYS_PS_EXE`: the tool reads Git's process list from `C:\Program Files\Git\usr\bin\ps.exe`; set this environment variable to the full path of `ps.exe` when Git is installed somewhere else.

## 2. A project
Scaffold a project so it gets the working rules, a profile to fill, the branch hooks, and the logged
runner its `CLAUDE.md` names (`scripts/hooks/run-logged.py`):
```
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Project C:\Repo\my-app
```
No stack-specific hook is wired by default. In a gradle project add `-GradleHook`: it copies
`scripts/hooks/filter-gradle-output.py` beside the runner and wires it as a PreToolUse hook on Bash,
so build output goes to a log instead of the context:
```
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Project C:\Repo\my-app -GradleHook
```
The switch needs `-Project`, and it is refused in one line, with nothing written, when either hook
script in the project would not be the kit's after the run or the kit tree lacks one
(`docs/ADOPTION.md`). Pass it on every run of that project: a run without it renders the settings
without the hook. A run that takes the hook out of `.claude/settings.json` says so in one line after
its plan and names `-GradleHook` as the way to wire it again, and a run with the switch that keeps a
`.claude/settings.json` of your own without the hook says it is not wired yet and points at
`settings.json.new`; under `-DryRun` both lines say what a real run would do.
Adopting the kit in a repository that already has rules of its own (a company `CLAUDE.md`, git
hooks, pre-commit or husky wiring) is a case of its own, and `docs/ADOPTION.md` covers it end to
end: what the run touches, what it never touches, how to keep every kit file out of the team's
history with `-LocalOnly`, and how to roll the whole thing back. Read it before you install into a
repository you share.
Then pick a profile: copy the closest `project-template\profiles\*.md` over `my-app\CLAUDE.project.md`
and fill in the blanks (tracker, gate commands, integration branch, evidence root, git discipline).

The evidence root is a portable spec, not a path: it defaults to `{repo_parent}/evidence`, so
evidence sits beside the repository and is never committed. A machine that already keeps evidence
somewhere else writes one `Evidence root:` line in `CLAUDE.local.md`. See `docs/EVIDENCE.md`, and
check what a project resolves to with `python scripts\evidence-path.py --print-spec`.

The project's `CLAUDE.md` imports `FACTS.local.md`, the owner's standing facts (see its section "Standing
facts"). Create it beside `CLAUDE.local.md` when the first such fact arrives, and keep both out of git:
add `FACTS.local.md` to `.git\info\exclude` next to the `CLAUDE.local.md` line. Until it exists the
import is skipped.

For a spec-driven project (a new build governed by a `docs/` spec structure), add `-Sdd` to also
copy the kit's agent definitions into `.claude/agents/` and scaffold the `docs/` spec structure,
then drive it with `/sdd` (`/delivery:sdd` from the marketplace):
```
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Project C:\Repo\my-app -Sdd
```

The installer copies `claude/agents` whole, so the project gets all seven definitions. The user-scope
install already puts the same seven in the kit home, where every project on the machine sees them;
the project copy exists for collaborators without the kit, and it shadows the kit copy, so re-run
the project command after a kit update that changes them:

- `analyst` decision-shaping analysis with file:line citations, read-only toward the repo
- `bench` a device or emulator bench round from its brief: the lock first, the build identity
  first, one script per cell, a per-cell report; never edits app code
- `bulk-reader` reads large files whole on a small model and answers one orientation question
- `designer` UI and design deliverables from the design brief and the feature specs
- `implementer` implements a feature or sprint slice strictly from the written specs
- `implementer-light` the same on the sonnet alias, at lower effort, for mechanical slices (tests, strings, docs, renames)
- `reviewer` adversarial review of a branch diff before merge; a disposition, never a fix

The kit's `settings.json` names the session model `opus`, not `opus[1m]`. Under the 200k cap
(`CLAUDE_CODE_DISABLE_1M_CONTEXT=1`, which the launcher sets only on a machine whose `$DefaultWindow` is 0,
and which a script or a shell can still set on its own) Claude Code 2.1.293 does not recognize a name with `[1m]`: an interactive session warns that the model "isn't
described by this version's model catalog" and a headless `claude -p` run fails with
`unrecognized_model`. The plain alias runs at 200k under the cap and at 1M without it (measured
2026-10-08 on a Max plan). On a machine set up before this change, the installer refreshes a
`settings.json` nobody edited; one that was edited is kept as it is, with the kit version beside it as
`settings.json.new`, and every `cc` profile keeps its own model through the profile sync (it prints
`settings: model stays ...`). In those files change `"model": "opus[1m]"` to `"model": "opus"` by hand.

Every definition names its model by alias (`opus`, `sonnet`, `haiku`), never by a versioned id. An alias
resolves inside the running Claude Code binary to a model that binary supports, so the kit keeps
working on a machine that has not updated yet, and it follows a new model without a kit commit. A
versioned id is a local choice, for instance to keep the reviewer on a different model than the
implementers, so that a review is a second opinion and not the same model reading its own work.
Pin it in your copy in the kit home: the installer keeps a file that differs from its record and
lands the kit version beside it as `<name>.new` (see `docs/ADOPTION.md`). A project copy made with
`-Sdd` carries the aliases and shadows the kit home, so pin it there as well. An id is checked
against the binary of the session that launches the agent: a session started before the binary
update fails the launch with a 400, `does not support this model; version <x> or newer is
required`, while a session started after it runs. Announce a pin to every live session with the
minimum binary it needs, and until a session relaunches, have it pass an alias in the `model`
parameter of the Agent tool on each launch, rather than editing the definitions back.

If you keep the project rules local (not committed), re-run the project command with `-LocalOnly`:
it appends exactly the paths that run manages to the exclude file git actually reads, which is not
always `.git/info/exclude` (in a worktree or a submodule it lives in the common directory, and the
installer asks git for it). To do it by hand, append to the file `git rev-parse --git-path
info/exclude` prints:
```
CLAUDE.project.md
.claude/
```

## 3. Herdr and the global hotkey (optional)
`install.ps1` asks at the end of a user-scope run whether to add Herdr, and Enter is yes; `-Herdr`
or `-NoHerdr` answers it without asking, and a run with no console asks nothing and adds nothing.
On yes (`install\herdr.ps1`):
1. It installs Herdr with its official installer, `https://herdr.dev/install.ps1`, on the preview
   channel the kit is verified on, unless a `herdr` is already on PATH. An installed Herdr keeps its
   channel; the run says when it is not preview.
2. It copies `herdr/config.toml` to `%APPDATA%\herdr\config.toml`. A config of yours that
   differs is kept, and the kit version lands beside it as `config.toml.new`.
3. It runs `herdr integration install claude` so Herdr tracks Claude Code sessions.
4. It creates the Ctrl+Alt+N hotkey with `herdr\hotkey\setup-hotkey.ps1`. A shortcut of that name
   that points at another launcher is kept, and the run names its target.

Herdr stays optional: a step that fails prints a FAIL line and never fails the install. By hand,
the same steps are in `herdr/README.md`.

## 4. Another device (clone and go)
The one command at the top of this file does it. By hand:
1. Clone this repo and run `python scripts\doctor.py`.
2. Run `install.ps1` (user scope) and answer the Herdr question.
3. Review the defaults in `settings.json` (permission mode, model, effort) and adjust.

## macOS and Linux
`install.py` is the installer on these systems, the Python twin of `install.ps1`. It keeps the same manifest, the
same backup folders and the same ownership rule (nothing of yours overwritten or deleted, `<name>.new` beside a file
you edited, `--force` after a backup), so `python3 scripts/kit-restore.py --stamp <stamp>` rolls back a run of
either. Every switch has a GNU spelling and accepts the PowerShell one too, so a line copied from this file works as
it stands:

| Windows | macOS and Linux |
|---|---|
| `python scripts\doctor.py` | `python3 scripts/doctor.py` |
| `install.ps1 -DryRun` | `python3 install.py --dry-run` |
| `install.ps1` | `python3 install.py` |
| `install.ps1 -Permissions ask` | `python3 install.py --permissions ask` |
| `install.ps1 -Project C:\Repo\my-app -LocalOnly` | `python3 install.py --project ~/code/my-app --local-only` |
| `install.ps1 -Project ... -GradleHook` / `-Sdd` | `--gradle-hook` / `--sdd` |
| `-Herdr`, `-NoHerdr`, `-NoHookMerge`, `-AutoUpdate`, `-NoAutoUpdate` | `--herdr`, `--no-herdr`, `--no-hook-merge`, `--auto-update`, `--no-auto-update` |

What differs is what each system runs:
- macOS has no `python`, only `python3` (Apple's Command Line Tools bring it, 3.9 today), so the rendered
  `settings.json` runs every hook as `python3 "<kit home>/hooks/<hook>.py"`, and the doctor checks that `python3` on
  PATH is 3.8 or newer. The kit's own docs and skills write `python <script>`, the Windows form; the global
  `CLAUDE.md` tells the agent to read it as `python3` there.
- The status line is `statusline.py`, the same segments as `statusline.ps1` (`docs/STATUSLINE.md`).
- A project gets the Python twins of the branch hooks, `.claude/hooks/branch-check.py` and
  `branch-upstream-fix.py`, wired by a `.claude/settings.local.json` rendered for python3. The gradle hook, with
  `--gradle-hook`, runs its filter with python3 as well.
- The account switcher on PATH is `cca`, not `cc`: on macOS and Linux `cc` is the C compiler, and a `cc` ahead of it on
  PATH would break every build that calls it. The run makes it a command in any new terminal with a symlink in
  `~/.local/bin` when that folder is already on PATH (the Claude Code installer puts it there), else with one
  `export PATH="$PATH:<kit home>/bin"` line appended to your shell's rc file (`~/.zshrc` for zsh). Appended, never
  prepended, so no system command is shadowed. The run then appends a `cc` shell function to the same rc file, so
  `cc work` opens an account as on Windows while `cc -o app main.c` still compiles, and builds, which never see a
  function of the terminal, are unchanged. A rollback leaves all of these, as it leaves the PATH entry on Windows.
  `docs/ACCOUNTS.md`, "macOS and Linux", covers the switcher: symlinks instead of junctions, and on macOS the token
  of each profile in the login Keychain, so each profile signs in once.
- The shell reaper (section 1, "Ending stuck shells") is Windows only. `install.py` copies `shell-reaper.py` and
  `msys_tree.py` with the rest of the tools folder, but nothing schedules or runs them here.

### Updating every day on its own (macOS)
`--auto-update` on `install.py` (or on the `get.sh` line) loads a LaunchAgent of your own user, with no elevation:
`~/Library/LaunchAgents/local.kit-auto-update-<hash>.plist`, named with the same short hash of the kit home's full
path as the Windows task, so each kit home has exactly one. It runs `/usr/bin/python3 <kit home>/kit-auto-update.py
--dir <clone> --kit-home <kit home>`, a copy of `install/auto-update.py` that every install refreshes, and carries no
option. launchd starts it every day at 05:00, and a Mac that was asleep then starts it when it wakes. launchd drops a
start the Mac was powered off for, so the job also starts at each sign-in, and the run does its work once per day: a
start that finds the day's 05:00 already covered ends at once and logs nothing. Enabling the job counts as that
day's update, so the first run is the next 05:00.

Everything else works as on Windows: the install record, the replayed choices (`--no-hook-merge` from the record,
the permission mode from the live `settings.json`), `--unattended`, waiting on another clone, prompts off and ssh in
batch mode, the lock in the clone's `.git`, the logs and the session-start line. The 30-minute limit is the run's
own, since launchd has none: at 30 minutes it stops git or `install.py`, and every process it started, and ends its
log on a `failed` line, which the next session reports.

- macOS may announce the job as a new background item, and lists it under System Settings > General > Login Items;
  switching it off there stops the daily run.
- A clone or kit home under Desktop, Documents, Downloads or iCloud Drive may be refused to a background job; the
  registration prints a `note` line when that applies.
- A run at wake or sign-in can start before the network is up; its pull then fails, is reported once, and the next
  day tries again.
- `--no-auto-update` unloads the job and deletes its plist, and nothing else; the logs stay.
- Linux has no daily job yet: `--auto-update` says so in one line and the install goes on.

### Herdr on macOS and Linux
`install.py` asks the same question as `install.ps1`; `--herdr` or `--no-herdr` answers it (`install/kit_herdr.py`).
On yes:
1. It installs Herdr with its official installer, `https://herdr.dev/install.sh`, saved to a temporary file and run
   with `/bin/sh`, unless a `herdr` is already on PATH or in `~/.local/bin`. That installer always installs the
   stable build into `~/.local/bin`; the run says so when that folder is not on your PATH.
2. It copies `herdr/config.toml` to `~/.config/herdr/config.toml`, the path `herdr --help` prints
   (`XDG_CONFIG_HOME` and `HERDR_CONFIG_PATH` move it). A config of yours that differs is kept, and the kit version
   lands beside it as `config.toml.new`.
3. A fresh install then runs `herdr channel set preview`. On these systems the channel is a line of `config.toml`,
   which the kit file already sets, so this installs the preview build and leaves the file as it is. An installed
   Herdr keeps its channel and the run says which.
4. It runs `herdr integration install claude` into the kit home.
5. It sets up Ctrl+Option+Cmd+N, the macOS twin of Ctrl+Alt+N, with `herdr/hotkey/setup-hotkey.sh`: a small
   background app built here from `herdr/hotkey/HerdrHotkey.swift` (it needs the Command Line Tools' `swiftc`) and
   started by a LaunchAgent at every sign-in. The key opens Herdr in a new Terminal window, or in iTerm2 when it is
   running, from any app; the first press may ask whether Herdr Hotkey can control Terminal. Not Ctrl+Cmd+N, which
   Finder uses for New Folder with Selection. Without `swiftc` the run prints the manual Shortcuts step instead
   (`herdr/README.md`, section macOS), and `sh herdr/hotkey/setup-hotkey.sh --remove` takes the key away.

## Plugin marketplace
The five skills that only make sense as a set are also published as two plugins, for a machine that
would rather take them from Claude Code's own plugin channel than run the installer. A third plugin,
`groundwork`, carries two more that reach a machine this way and no other, so the block below
installs three:
```
claude plugin marketplace add <owner>/<repo>
claude plugin install delivery@claude-base
claude plugin install orchestration@claude-base
claude plugin install groundwork@claude-base
```
`delivery` carries story, sdd and work-item; `orchestration` carries wave-orchestration and
herdr-driving. Installed this way they are namespaced, so you invoke `/delivery:story`,
`/delivery:sdd`, `/delivery:work-item`, `/orchestration:wave-orchestration` and
`/orchestration:herdr-driving`. Installer users keep the bare names, `/story` and the rest, which is
what the rest of this file and `project-template\CLAUDE.md` write.

One channel per machine. The installer copies those same five skills into the kit home under their
bare names, so a machine that did both would carry two copies of each and they would drift. Pick the
installer or the marketplace, and note that everything else the kit ships, the agents, the hooks, the
status line and the settings, comes through the installer only.

`groundwork` is the exception, and it is the third line above on every machine, installer or not.
The installer skips it on purpose, which is why its skills exist in one form only, invoked as
`/groundwork:codebase-design` and `/groundwork:slice-plan`. That makes the rule above true per skill
and not only per machine. A project scaffolded with `install.ps1 -Project` enables the plugin for
itself and pins it to the commit of the clone it was scaffolded from, so a fresh project has those
skills the first time it is opened, with no install step of its own.

## Guard before you push
This repo carries a guard that blocks a push carrying a personal home path, a real email address, a
tracker org URL, a credential shape, or a private name from your local denylist. Install it once per
clone:
```
python scripts\sanitize-check.py --install-hook
```
The same command installs the `commit-msg` hook that strips every AI attribution line from a commit message, since the rule is no attribution anywhere and a harness may still add one. Add `--pre-commit` to check what a commit is about to record as well. Everything runs locally; nothing is sent anywhere.

On a push the hook scans every commit the push would publish: each commit message, every path those
commits add or modify, the contents behind those paths, and the names of the refs being pushed. A
file that was added and deleted again inside the range is still scanned, because it stays in the
history the push publishes, and every path is name-scanned even when several of them carry the same
content, so renaming a file to something clean does not hide the name it had.

Pushing a tag scans the tag itself, all of it: the message, and the header block with the tagger
name and address, which travel with the tag. Then whatever the tag points at is scanned in turn, a
tag at a time down to what it finally names. A tag can point straight at a file or at a whole tree
without any commit behind it, and those are scanned too, contents and names both. Every entry under
a tree is name-scanned even when there is nothing to read behind it, an empty subdirectory or a
submodule, because the name is the whole of what such an entry publishes.

`--all` scans every tracked file, `--staged` scans the index, and a path argument scans just that
file or folder. Names are scanned as well as contents, so a private term in a file or directory name
is caught. Findings print as `<rule-id>: <file>:<line>` with the matched fragment; the exit code is 0
when clean, 1 with findings, and 2 on a usage error or a hard failure, which includes a path that
does not exist and git refusing to answer. A reader that closes the pipe partway through the report,
which a pager or a `head` does routinely, ends the run at 1 with no traceback.

The output is meant to be publishable, so nothing private is echoed anywhere in it. A finding from
the denylist prints its rule id and location and no fragment. A generic finding on a line that also
carries a private name prints `redacted` instead of its fragment. A file or folder whose name
carries one is reported as `private-path: <redacted path>`. Waiver reasons are never printed. The
`.sanitize` folder is never scanned in any mode, and a path argument pointing into it is a hard
failure rather than a scan.

A push is the one place where a path under `.sanitize` is not skipped but rejected. A commit that
carried the denylist keeps carrying it after `git rm --cached`, so the working tree looks clean while
the push would publish every term. Finding one among the objects a push or a tag would publish is a
hard failure that names the commit and the path, never the contents, and the remedy is to rewrite
the history before pushing.

The generic rules are committed in `scripts\sanitize-rules.txt` and name nothing. The real private
names go in `.sanitize\private-denylist.txt`, one term or `regex:` line each. That file is
gitignored, never leaves the machine, and a finding from it prints only the rule id and the location,
so the guard's own output stays publishable. Keep a private backup of it, because it is deliberately
not in the repo, and note that anything tracked under `.sanitize\` makes the checker fail hard.

A literal term on the denylist matches across the shapes a name is written in: a CamelCase hump, a
digit and an underscore all count as boundaries, so one term covers `AcmeViewModel`, `ACME_API_ID`,
`acme-app`, `XAcmeClient`, `v2AcmeClient`, `ACMEapp` and `ACMEApp` without also matching `acmeish`.

One shape it deliberately does not catch is an all-caps term glued to more capitals, `ACMEAPP` or
`MYACME`. There is no boundary that separates those from an ordinary word, since `CACHED` carries
`ACHE`, and a rule that matched them would fire on unrelated text. An all-caps term glued to a
capitalised word is caught, `ACMEApp` and `ACHEPoint`, because the capital that starts the next word
is a boundary an ordinary word does not have. If your project uses a glued constant, add an explicit
`regex:` line for it to the denylist.

A `regex:` line is refused if it quantifies a group that already carries a quantifier, `(a+)+` and
its relatives. Python's regular expressions have no timeout, and that shape backtracks long enough
on an ordinary line to hang the hook and the push with it. The refusal names the rule number and
never the pattern; rewrite it as an alternation or as a plain literal term. The second shape to
avoid is an alternation whose branches overlap, `(a|a)+` and its relatives, which backtracks the same
way for the same reason and which nothing can refuse for you, since no static check can tell two
overlapping branches from two useful ones.

Sanctioned placeholders live in `scripts\sanitize-allow.txt`. An entry there clears a finding only
when it full-matches the name the rule captured, which is the user in a home path, the domain in an
address, or the org in a tracker or forge URL. A rule that captures no name, which is every
credential shape, can never be cleared that way.

The hook fails closed. A missing checker, or no Python 3.8 or newer (it tries `py -3`, `python`,
`python3` in that order), blocks the push instead of waving it through.

A false positive gets a waiver comment on its line, `sanitize-ok: <rule-id> <reason>`. Waivers are
counted and listed in the summary, so they stay visible instead of quietly accumulating; the reason
is for whoever reads the file, not for the output, which never prints it. The waiver id `all` is the
whole-file one: on the first non-empty line of a file under a `fixtures` directory it skips the
generic rules for that file and the summary says how many files were skipped that way. Anywhere else, or
below the first line, it is reported as `waiver-abuse` and the file is scanned anyway, which is what
keeps it from becoming a way to silence the guard.

No waiver of either kind suppresses your denylist, which reads every line of every file, fixtures
included. Writing `sanitize-ok: private-2` on a line is itself reported as `waiver-abuse` and the
finding still stands: a waiver says a generic rule matched something harmless, and that is not a
claim anyone gets to make about one of your own names.

If the repo already manages its hooks, through `core.hooksPath` or a hook manager, the installer
writes nothing and prints the line to add by hand. That line is:
```
sh "$(git rev-parse --show-toplevel)/scripts/git-hooks/pre-push" "$@"
```

## When Herdr updates
Herdr is a preview build and its CLI moves. The kit drives a small surface of it from
`claude\claude-account.ps1`, `scripts\compact-at-boundary.py`, `claude\hooks\landing.py` and
`claude\hooks\alarm-big-result.py`, so a renamed subcommand breaks those silently.

After every Herdr update run `python scripts\doctor.py`. A `warn herdr` line means the installed
version differs from the one the kit was verified against; a `FAIL herdr <subcommand>` means that
subcommand is gone or renamed. For each FAIL, read the new `herdr <subcommand> --help`, fix the code
that drives it, then update `herdr\cli-surface.txt` and `herdr\verified-version.txt` in the same
commit as the fix. The `herdr-driving` skill (`/orchestration:herdr-driving` from the marketplace)
holds the verified behaviour of each call.

## What the installer does not touch

It deletes nothing, ever, in either scope, with or without `-Force`. It knows which files are its
own because it records a sha256 per file in `<kit home>/.kit-manifest.json`, and it treats
everything else as yours.

- A file that matches its manifest record is a kit file nobody changed, so a re-run refreshes it,
  after copying it into `<kit home>/backups/<stamp>/`.
- A file that differs from the record, or that the manifest never heard of, is yours. It is backed
  up, left exactly as it is, and the kit version is written beside it as `<name>.new` for you to
  merge. `-Force` overwrites it instead, still after a backup.
- A file whose content already matches is skipped in silence, so a re-run of an up-to-date install
  writes nothing at all, not even the manifest. The one thing such a run does change is a record
  that was lost: a file that is byte for byte the kit's goes back into the manifest, because
  without the record a rollback would no longer be allowed to remove it.
- `-DryRun` prints the full plan, one line per file with its action, and writes nothing.
- In a project it writes only `AGENTS.md`, `CLAUDE.md`, `CLAUDE.project.md`, `.claude/` and
  `scripts/hooks/` (the logged runner `CLAUDE.md` names, and the gradle filter on the runs you pass
  `-GradleHook` to), plus `docs/` on the
  runs you pass `-Sdd` to, and it names those paths in the preflight before it plans anything. It
  never writes a git hook, never sets `core.hooksPath`, and never adds a CI file. Existing husky,
  pre-commit, lefthook, CODEOWNERS and editorconfig wiring is listed in the preflight and then
  left alone.
- `-LocalOnly` (project scope) appends the paths that run manages inside the repository, the `.new`
  proposals included and a file of your own never, to the exclude file git reads for that working
  tree, without ever duplicating a line. Everything under `.claude/` goes in as the single folder
  line `.claude/`, so whatever the team later puts in that folder is hidden with it.
- It does not write the Herdr hook (`herdr-agent-state.ps1`); Herdr's own integration owns that file.
- Outside the kit home and the Herdr step (section 3), it changes one thing, the user PATH, where it
  appends `<kit home>\bin` once. A rollback does not take that entry out; remove it in the environment
  variables settings if you remove the kit.

Every run that wrote anything ends by naming its backup folder and the command that reverses it:
```
python scripts\kit-restore.py --list
python scripts\kit-restore.py --stamp <stamp>
```
A run killed from outside, by Ctrl+C at the console or by `Stop-Process`, never gets to print that,
but the backup folder holds every line it had written by then, `--list` shows it with the files it
holds, and rolling that stamp back puts them back. The copies carry your bytes, not your Windows
file attributes: a read-only file comes back writable.
`docs/ADOPTION.md` has the full story, including the manual rollback list.
