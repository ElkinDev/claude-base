# Multiple Claude Code accounts

Claude Code has no native profile or multi-account support. `/login` overwrites the session, so switching between a personal account, a work account and a client account means logging out and back in every time.

This document explains the mechanism, the design decisions behind `claude/claude-account.ps1`, and the traps that cost real damage on the way. You can use the script or build your own from this.

## The mechanism

Claude Code reads `CLAUDE_CONFIG_DIR`. When set, it uses that directory instead of `~/.claude` for everything, including authentication.

On Windows the OAuth token lives in `<config dir>/.credentials.json`, not in Credential Manager, and the account identity is cached in `<config dir>/.claude.json` under `oauthAccount`. Both move with the variable, so pointing it at a different folder swaps the entire account.

```powershell
$env:CLAUDE_CONFIG_DIR = "$env:USERPROFILE\.claude-accounts\work"
claude
```

That is the whole trick. Everything else is ergonomics and damage control.

Two properties matter. The variable is set with `$env:`, so it lives only in that shell, which means several accounts can be signed in at the same time in different windows. And `~/.claude` stays the fallback for plain `claude`, so it cannot be moved or deleted, only relabelled.

**Never use `setx` or the Windows environment variable UI for this.** That makes it global and every session switches at once, including ones already running.

## What to isolate and what to share

Isolate only what must be isolated:

| Path | Isolated | Why |
|---|---|---|
| `.credentials.json` | yes | the OAuth token, this is the account |
| `.claude.json` | yes | account identity, per-project trust, MCP config, caches |
| `skills/`, `plugins/`, `hooks/`, `agents/`, `tools/`, `commands/` | shared | you want the same tooling on every account |
| `projects/` | shared | session transcripts and agent memory |

Sharing `projects/` is the one worth thinking about. It means every account sees the same session history, so `claude -r` from any account lists sessions started under another one. For one human with several accounts that is what you want. If you are sharing a machine, it is not.

The script shares by creating **directory junctions** with `mklink /J`, which needs no administrator rights, unlike symbolic links.

`CLAUDE.md` and `settings.json` are copied rather than linked, because a profile may legitimately want a different model or effort level.

## Creating an account

```powershell
cc work -p          create the profile without opening a session
cc work             open it, which triggers the sign-in the first time
cc                  list the accounts and confirm which e-mail landed where
```

### The trap that ruins this

The sign-in opens a browser. If you are already signed in to claude.ai there, the OAuth flow accepts that session without asking and you end up with the same account in two profiles.

Sign out of claude.ai first, or use a private window, or a separate browser profile per account. Then check with `cc` that the e-mail is the one you expected before creating the next account.

## Shortcuts and icons

Typing full account names all day is friction, so each account can carry a one letter shortcut and an icon.

```powershell
cc work -a w        shortcut: cc w
cc work -i 1F4BC    icon: briefcase
cc personal -a p -i 1F3E0
```

One shortcut per account, on purpose. Setting a second one removes the first, because two names for the same thing is exactly the confusion shortcuts are meant to remove.

Pick shortcuts that do **not** share a prefix. If your accounts are `nick`, `nick23` and `nicka`, then `nick` is a prefix of the other two, the discriminator is the last character, and a typo silently opens the wrong account: same skills, same memory, same folder, only a different word in the status line. In a work repo that means committing under the wrong identity. One distinct letter each is safer than a shared stem.

Icons are stored as hex code points rather than the emoji itself, because PowerShell 5.1 and JSON files disagree about surrogate pairs and the emoji corrupts on a rewrite.

Both show up in the list and in the status line, so the window always tells you which account it is on. See `STATUSLINE.md`.

## Working with them

The account opens in the window you called it from, and that window stays on that account until you close it, including after you exit `claude`. The window becomes that account's window.

```powershell
cd C:\code\my-app
cc work                 open here
cc work -w              open in a separate tab or window instead
cc work -Dir C:\other   open somewhere else
```

To pass flags to `claude` itself, put them after `--`:

```powershell
cc work -- -c           continue that account's last session
cc work -- -r           pick which session to resume
```

The separator is not optional. Without it PowerShell tries to bind those flags to the script: `-c` collides with `-Dir`, and `-r` binds to `-Rename` and waits for a value.

## Roles

A session can be opened with a role: `cc work -Role orchestrator`, `-Role analyst`, `-Role lane` (the default) or `-Role research`. `-o` is the alias, and it is worth writing `-Role` in full for the seated roles, because a wrapper that forwards flags it does not know straight to `claude` can swallow the short form and leave you with no role and no error to read. The role does four things and nothing else, and the fourth, the seat, is what turns a role into a chair. The launcher does all four.

It sets the context window. Every role but `research` runs with `CLAUDE_CODE_AUTO_COMPACT_WINDOW=300000` and without the 200k cap (`CLAUDE_CODE_DISABLE_1M_CONTEXT`), so a working session compacts against a 300k window instead of a 200k one (the trigger sits below the window, about 160k on 200k) and what was asked early in it lasts through more of the day; the kit's hooks bring back a checkpoint and the last typed prompts after every compaction either way. `research` sets neither and runs at the model's own window, for a session that reads far more than it writes. The variables are set with `$env:` in the window the script opens, never globally. The window is clamped to the model's, so on a plan without the 1M window the session still compacts near 200k.

It labels the process. `CLAUDE_ROLE` travels to the session so hooks can tell which pane they are in; the kit's read guard, for example, denies image reads only to the orchestrator. The Herdr tab label carries the role too (`cc-work-orchestrator`), and `lane` is left off the label because it is the default.

It names the session. When `-o` is given explicitly, the script passes `claude --name <role>` so the prompt box, the resume picker and the transcript all say `orchestrator` or `research` whatever pane number the multiplexer hands out. It is applied only when the role was typed on purpose: a plain `cc work -- -c` must not rename the orchestrator it resumes into `lane`. A seated role is named on a fresh launch only, and with the minute, `<role>-MMdd-HHmm`, so the picker separates today's chair from yesterday's; a resumed chair keeps the name it already carries, and `-c` is refused rather than renamed. Pass `-- --name x` to choose another name.

It appends the seat. When `<kit home>\seats\<role>.md` exists, the launcher passes `--append-system-prompt-file` with that file, so a session opened with a seat knows which board it drives, what it reads first in the morning and what it owes before the day closes, without a human typing any of it. Appended, never substituted: `--agent` replaces the default system prompt and takes the environment block, the model identity and the memory instructions with it. `orchestrator` and `analyst` are the seated roles; a role with no seat file launches as it always did, and a missing file costs one printed line, never the session. On a machine without the launcher the seat is typed by hand, `CLAUDE_ROLE=orchestrator claude --append-system-prompt-file ~/.claude/seats/orchestrator.md` in a POSIX shell and `$env:CLAUDE_ROLE='orchestrator'; claude --append-system-prompt-file "$env:USERPROFILE\.claude\seats\orchestrator.md"` in PowerShell. `docs/SEATS.md` holds the mechanism, the seats directory and `CLAUDE_SEATS_DIR`, the missing-file line, the start line and both twins.

A seated session is never continued with `-c`. Profiles share the projects junction, so `-c` and `--continue` load the most recent conversation of the folder, which may belong to the other seat, and appending the right seat text to it does not stop a conversation that already holds a chair. The launcher refuses `-c`, `--continue` and `--continue=<id>` outright: it prints one line and exits without opening a session. Resume a seat with `-- -r` and the picker, `-- -r <session id>`, `-- -r<session id>` attached or `-- --resume=<session id>`.

`cc work -Window 500000` replaces the default for that launch, and `-Window 0` is the same as no switch. Both variables are read by claude.exe, verified against 2.1.258, and the variable takes precedence over the `autoCompactWindow` setting. The window is a tradeoff, not a free win: a bigger one means fewer compactions and a bigger floor on every turn, with more expensive cache breaks (`docs/CONTEXT-ECONOMICS.md`, sections 2 and 4), which is why the default stops at 300k. Every role but `research` sets its window at launch, so a pane opened from a pane with another window does not quietly keep it. To go back to the 200k cap on a machine, set `$DefaultWindow = 0` in the launcher: every role but `research` is then capped again, an inherited window is cleared, and `-Window` drops the cap for one launch. `cc work -ShowEnv` prints the variables a launch would set, the inherited window if there is one, and the arguments it would hand to claude, then exits without opening a session, which is the way to check the wiring, and the way the tests do it. It also prints the seat plan: `COMMAND=`, the whole command line; `SEAT=`, `FRESH=` and `START=`; and `CLAUDE_BRIEFS_DIR=` and `CLAUDE_CLOSING_HOUR=`, which read `(unset)` on a role with no chair. The switch is named `-Window` and not `-CompactWindow` for a reason worth knowing before adding another parameter: PowerShell binds a parameter by unambiguous prefix, and this script forwards an unbound flag to claude, so a name starting with `c` would swallow claude's own `-c` and turn the cap off while the resume flag disappeared.

**A default model per role.** `/model` inside a session switches that session and also saves the model as the default for new sessions in the account's `settings.json` ("saved as your default for new sessions"), so every role opened on one account shares one default: set the orchestrator to one model and the next lane opens on it too. The launcher gives a role its own with an environment variable, `CLAUDE_MODEL_ORCHESTRATOR`, `CLAUDE_MODEL_ANALYST`, `CLAUDE_MODEL_LANE` or `CLAUDE_MODEL_RESEARCH`. When the variable of the role is set and not blank, and the command line carries no `--model`, the launcher puts `--model <value>` at the front of the arguments, on a fresh launch and on a resume alike. Precedence: a `--model` on the line (`cc work -Role lane -- --model opus`, or `--model=opus`, the form to use on an orchestrator or analyst, where a trailing `--model opus` reads as a typed prompt and the start line stands aside) wins, then the variable, then the default saved in the profile. A role with no variable gets nothing added and opens on the profile default, as before. To set one for good on Windows, `setx CLAUDE_MODEL_ORCHESTRATOR "claude-fable-5-1[1m]"` and open a new terminal (`setx` does not change the one it runs in). `/model` inside a session still rewrites the profile default for the roles that have no variable. `cc work -Role orchestrator -ShowEnv` prints a `MODEL=` line that says which of the three applies.

**An effort per role.** `CLAUDE_EFFORT_ORCHESTRATOR`, `CLAUDE_EFFORT_ANALYST`, `CLAUDE_EFFORT_LANE` and `CLAUDE_EFFORT_RESEARCH` work the same way for the reasoning effort: when the variable of the role is set to `low`, `medium`, `high`, `xhigh` or `max` and the line carries no `--effort`, the launcher puts `--effort <value>` at the front of the arguments, fresh launch and resume alike, and `-ShowEnv` prints `EFFORT=<value> (<variable>)`. A long-lived orchestrator pays its effort on every turn of a long day while a lane lives for one task, so the two are worth setting apart. A blank or unset variable adds nothing, and any other value adds nothing and prints one line saying so. The variable is read from the launcher's own environment: a terminal or a Herdr pane started before you set it does not see it, so open a new one, or pass `-- --effort=<value>` for one launch: the equals form, because on a seated launch a bare value after `--effort` is the last token and reads as your first prompt, so the start line is not added.

**The saved effort belongs to one model.** Claude Code keeps the effort you pick per model id, under `modelSettings` in the account's `settings.json`, so a move to a new model does not bring the old level along: Opus 5.6 and Sonnet 5.6 start at medium until they have an entry of their own (Claude Code 2.1.354 changelog). At every model change copy the entry to the new id in each account profile. A level saved with `/effort` in any session rewrites the entry for the whole account, so a lane that needs another level gets `--effort=<value>` on its launch line, never `/effort`. The kit's `settings.json` carries `claude-opus-5-6` at `xhigh`; a merge from the default account overwrites a different level in the destination, as it does with `effortLevel`.

Two side notes. Every role except `research` adds `--no-chrome`, so a session that needs the browser either takes `research` or passes a `chrome` flag itself; it joins the argument array before the seat block, so the start line stays the last token and the in-window path receives it too. And `-Workspace <n>` (`-x`), with `-Tab`, picks the Herdr workspace for the new tab by number or id; it is ignored without Herdr.

## Keeping settings in sync

`CLAUDE.md` and `settings.json` come from the default directory, which acts as the master. Two rules keep that from destroying anything.

**JSON is merged, not replaced.** Replacing `settings.json` drops keys Claude Code writes on its own, such as `skipDangerousModePermissionPrompt`, and then it asks you to confirm bypass mode on every start. `claude/merge-settings.py` merges deeply, keeps keys the profile owns, and refuses to write when the destination does not parse. Without Python the script falls back to a copy and says so.

**A profile that changed is never overwritten silently.** The script stores the hash of both sides of the last copy in `.sync-source.json`. If the profile file no longer matches, it is left alone and you are told. `-Sync` forces it and saves a `.bak` first. It only refreshes a profile that exists: on a name with no profile it stops and says how to create one (`cc <name> -p`), `-p -s` included, since a profile built from a typo is a folder of junctions that is unsafe to delete by hand.

Dates do not work for this. A modification date only says which file is newer, not whether the profile drifted from what it was given, and Claude Code rewrites `settings.json` on its own whenever you touch `/config`.

**The model stays with the profile.** The merge takes everything from the default except `model`, which the profile keeps when it already has one. The model is the one setting that differs between accounts on purpose (an agents-only account runs a cheaper model than the orchestrator's account), and a sync that promoted it to the default's model went unnoticed until the agents came up on the expensive one.

**Hooks live per config directory, so a sync is part of installing them.** A hook added to `~\.claude\settings.json` exists only for the default account. Every session opened through a profile keeps running without it until that profile is synced, and nothing warns you: the first sign was a session that compacted with no checkpoint. After changing hooks in the default, run `cc <profile> -p -s` for every profile (`-p` prepares without opening a session). The shortcut of the default account itself is not a profile: `cc <default> -p -s` reports that there is nothing to prepare, because that directory is the source. Running sessions pick the new hooks up without a restart; the hook that logs tool results started writing rows for three open sessions within the same minute as the sync.

## The traps

These are the ones that caused real damage, not hypotheticals.

**Deleting a profile can delete your shared data.** `Remove-Item -Recurse` on Windows can descend into a junction and delete what is on the other side, which here is your skills and your agent memory. Always remove the junctions first with `cmd /c rmdir <link>`, which removes the link only, and then delete the folder. That is what `cc <account> -d` does, and it checks afterwards that the default directory's `skills` still exists.

**PowerShell 5.1 cannot parse `.claude.json`.** The file accumulates keys that differ only in case, such as `c:/code` and `C:/code`, which JSON allows and PowerShell's dictionary does not:

```
ConvertFrom-Json : Cannot convert the JSON string because a dictionary that was
converted from the string contains the duplicated keys 'c:/code' and 'C:/code'.
```

The dangerous pattern is `try { $c = ... | ConvertFrom-Json } catch { $c = @{} }` followed by writing the file back. When parsing fails you write a fresh JSON with no `oauthAccount`, and that signs the account out. **If the file exists and does not parse, do not touch it.** To read one value out of it, use a regex on the text instead.

`ConvertFrom-Json -AsHashtable` does not exist in PowerShell 5.1 at all, so a `try` that uses it always lands in the `catch` and the destructive fallback runs on every start rather than in some rare case.

**Do not write JSON with `Set-Content -Encoding utf8`.** PowerShell 5.1 adds a BOM and Node's `JSON.parse` rejects a leading BOM. Use `[System.IO.File]::WriteAllText($path, $json, (New-Object System.Text.UTF8Encoding($false)))`, or do the writing in Python.

**Watch out for `$Profile`.** It is an automatic PowerShell variable holding the path to the shell profile. Using it as a local name for something else breaks things in confusing ways.

**A restored pane runs without the role or the cap.** Herdr restores a pane after a restart with the bare command it last saw, `claude -r`, and a session opened that way has none of the variables the switcher sets: no role for the hooks, no cap, no window, and no config directory, so it also runs on the default account. Nothing warns you. The status line is the only symptom, and only once the context has grown past the cap. `scripts/read-proc-env.ps1 -ProcessId <pid>` prints the five variables of a running session process, read from its environment block, and `(unset)` on all of them means the pane was not opened through `cc`. The fix is to close that session once no agent is in flight and reopen it through the switcher with the same resume flag.

## Changing which account is the default

`~/.claude` cannot move, so changing which account lives there means a logout, and that leaves **every** session running without `CLAUDE_CONFIG_DIR` unauthenticated. The order that works:

1. Move those sessions to a profile first. Transcripts are shared, so opening the target account and resuming is enough: `cc other -- -r`.
2. Sign out of claude.ai in the browser, or use a private window.
3. `cc default`, then `/logout` and `/login` with the new account. Verify with `cc` **before** going further.
4. Only then delete whichever profile became redundant, and adjust the name, shortcut and icon with `-r`, `-a` and `-i`.

Step 4 goes last on purpose: until the sign-in in step 3 is confirmed, that profile may be the only place the account is signed in.

## Wiring up the `cc` command

The installer does it. The user-scope install writes `cc.cmd` into `<kit home>\bin` and adds that folder to your user PATH once, so `cc` works in any Command Prompt or PowerShell window opened after the run, on any machine. `cc.cmd` starts Windows PowerShell by its full path with `-ExecutionPolicy Bypass` on `cc-launch.ps1`, beside `claude-account.ps1`, so it needs no line in your PowerShell profile and no change to the local execution policy, whose Windows default refuses to load a profile at all. A policy set by Group Policy still applies: on a managed PC where it is AllSigned, `cc` is refused like any other unsigned script.

The launcher exists because `powershell -File` reads the `--` separator as a parameter with an empty name, and `cc work -- -r` would stop on "the parameter name '' is ambiguous". `cc-launch.ps1` declares no parameters, takes every argument as text and rebuilds the command for the PowerShell parser: the separator and every flag bare, every other word single-quoted, with straight and typographic single quotes doubled, so a path with a space, a `$` or an apostrophe reaches the switcher as text and never runs.

`cc.cmd` is still a `.cmd` command, like `npm.cmd`, and cmd reads the whole line before `cc.cmd` or the launcher sees any of it; nothing inside a batch file can undo what cmd did at that point. In the Command Prompt cmd's own rules apply, so a word holding `&`, `|`, `<`, `>`, `^` or `%` goes inside double quotes. From PowerShell the same word reaches cmd unquoted whenever it has no space in it, and cmd acts on it: `&` and `|` start another command, which runs, `>` and `<` redirect `cc` itself, so `>` can overwrite a file in the current folder, `%NAME%` is expanded and `^` disappears. PowerShell also drops an empty argument, and Windows PowerShell 5.1 does not escape double quotes inside a word, so in such a word an `&` can land outside cmd's quotes and run. A word with a space and no `"` or `%` in it is quoted by PowerShell and passes whole; cmd expands `%NAME%` even inside quotes. None of that touches what `cc` is for: account names, its flags, claude's flags and session ids hold none of those characters. Two things do: a prompt typed after `--`, so type the prompt in `claude` once it opens, and a folder whose name holds one of them, so `cd` into it first, since `cc` takes the current folder by default, rather than passing it with `-Dir`.

One thing differs from a profile function: `cc.cmd` runs the account in a child PowerShell, so when `claude` exits the window is back on the default account. A `cc` function in your PowerShell profile wins over `cc.cmd` in PowerShell, so a machine that already has one keeps it.

The script takes the current folder by default, so the natural flow is `cd` then `cc <account>`. To keep the window on the account after `claude` exits, add this to your PowerShell profile (`$PROFILE`) instead; it needs an execution policy that loads the profile, such as `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`:

```powershell
$script:CcScript = "$env:USERPROFILE\.claude\claude-account.ps1"

function cc {
    param([string]$Target)
    $all = @()
    if ($Target) { $all += $Target }
    if ($args)   { $all += $args }
    & $script:CcScript @all
}
```

Three details there are load-bearing.

The function must be **simple, not advanced**. A single `[Parameter()]` attribute turns it into an advanced function, and then PowerShell rejects any flag it does not declare: `cc work -s` would die with `A parameter cannot be found that matches parameter name 's'`. Left simple, undeclared flags land in `$args` and are forwarded.

The parameter is named `$Target`, not `$Account`. With `$Account`, typing `cc -a w` prefix-matches `-Account` and the flag never reaches the script. Make sure the wrapper's parameter name shares no prefix with any flag you want to pass through.

Arguments are collected into **one flat array** and splatted once. Passing the positional separately and `@args` after it breaks the binding: `cc work -a w` fails with `A positional parameter cannot be found that accepts argument 'work'`.

### Tab completion

Optional, and it removes the need to remember shortcuts at all:

```powershell
Register-ArgumentCompleter -CommandName cc -ParameterName Target -ScriptBlock {
    param($cmd, $param, $word)
    $base = "$env:USERPROFILE\.claude-accounts"
    $names = @('default')
    if (Test-Path $base) { $names += (Get-ChildItem $base -Directory).Name }
    $cfg = Join-Path $base '.names.json'
    if (Test-Path $cfg) {
        try {
            $n = Get-Content $cfg -Raw | ConvertFrom-Json
            if ($n.shortcuts) { $names = @($n.shortcuts.PSObject.Properties.Name) + $names }
        } catch {}
    }
    $names | Where-Object { $_ -like "$word*" } | ForEach-Object {
        [System.Management.Automation.CompletionResult]::new($_, $_, 'ParameterValue', $_)
    }
}
```

A profile is only read when a shell starts, so an already open window will not have `cc` until you run `. $PROFILE` in it.

## macOS and Linux

The switcher has a POSIX twin, `claude/claude-account.py` (Python 3.8 or later, standard library only), with the same commands, flags, files and dry run as the PowerShell one. Everything above holds unless this section says otherwise.

### Installing it, and the commands `cca` and `cc`

The POSIX installer copies `claude-account.py` and `merge-settings.py` into the kit home (`$KIT_HOME`, or `~/.claude`) and `bin/cca` into `<kit home>/bin`, then makes `cca` reachable from a new terminal. `cca` is a small `#!/bin/sh` launcher: it follows a symbolic link to its real location, finds `claude-account.py` one folder above it and runs it with `python3`, passing every argument through, `--` included. Without the launcher, `python3 ~/.claude/claude-account.py work` does the same.

The command on PATH is `cca`, not `cc`. On macOS and Linux `cc` is the system C compiler (`/usr/bin/cc`), and a kit folder placed early on PATH would shadow it for every `make`, `pip` and `node-gyp` build on the machine.

The `cc` you type is a shell function instead, so the lines read as on Windows. The installer appends it once to the rc file of zsh or bash (`~/.zshrc`, or `~/.bash_profile` on macOS and `~/.bashrc` on Linux), between two marker lines that start with `# >>> claude-base: cc` and `# <<< claude-base: cc`. `cc` alone and `cc <account> ...` run `cca` with every argument. A first word that starts with a dash or holds a dot or a slash runs the compiler, so `cc -o app main.c`, `cc main.c` and `cc --version` work as before. Only the terminal sees the function: a build calls `cc` from a child process, which finds the compiler on PATH. An rc file that already defines a `cc` of your own keeps it, an unattended run leaves the rc file alone, and a rollback does not remove the block; delete the block by hand to go back to `cca` alone. A terminal opened before the install has no `cc` until you run `source ~/.zshrc` in it, or the rc file of your shell.

```sh
cc                      list the accounts
cc work -p              create the profile without opening a session
cc work                 open it here, in this terminal
cc work -w              open it in a separate tab or window
cc work -- -r           pick which session to resume
cc work -Role orchestrator
```

Each line works with `cca` in place of `cc`, which is the form for a script or a shell without the function.

Both spellings work: the PowerShell ones (`-p`, `-Prepare`, `-Role`, `-ShowEnv`, `-Sh` as a prefix of it) and GNU long options (`--prepare`, `--role orchestrator`, `--rename=new`, `--show-env`, `--window 500000`). As on Windows, a flag the switcher does not know (`-c`, `--model opus`) is forwarded to `claude`, and `--` is still the safe way to pass claude's flags, because `-r` is the switcher's rename and `-n` its no-share. On the help, `cc help`, `cca -h` or `cca help` is safer than `cca ?`, since zsh refuses an unmatched `?` before the command runs, and `cc -h` is the compiler's help.

### What differs

**Symbolic links instead of junctions.** The shared folders are ordinary symbolic links with absolute targets, so a renamed profile keeps pointing at the right place. The delete path never descends a link: it unlinks every link it meets, at any depth, then removes the folder, and afterwards checks that every shared folder of `~/.claude` that existed before still exists. It also refuses the names `.` and `..`, which the name pattern alone would let through to the home folder.

**Where the sign-in lives.** On Linux the OAuth token is `<config dir>/.credentials.json`, as on Windows, so it moves with the folder. On macOS Claude Code keeps it in the login Keychain instead, in a generic password item named after the config directory: `Claude Code-credentials` for `~/.claude` (no `CLAUDE_CONFIG_DIR`), and `Claude Code-credentials-<first 8 hex digits of the SHA-256 of the CLAUDE_CONFIG_DIR string>` for any other folder, read from the claude 2.1.329 binary. A `.credentials.json` appears on macOS only when the Keychain refuses a write. Three things follow:

- Each profile signs in once and keeps its own token. There is nothing to copy and the switcher never reads, writes or deletes a Keychain item. The e-mail `cca` lists comes from `oauthAccount` in the profile's `.claude.json`, as on Windows.
- The item name is a hash of the path as given, so the switcher always passes the same string, `~/.claude-accounts/<name>` built from `$HOME`, with no trailing slash. A profile opened by hand with another spelling of its path (a trailing slash, a path through a symbolic link) can look signed out.
- A rename on macOS signs the profile out, because the path changed: it asks for the sign-in once more, and the old item stays in the Keychain. A delete leaves its item behind too. Both print the item name; to take the token out with the profile, open it, run `/logout`, then delete it.

**Opening here.** `cca work` replaces itself with `claude` in the current folder, with the variables set for that process only. Your shell keeps its own environment, so when `claude` exits the terminal is back on whatever it was, like `cc.cmd` on Windows.

**Opening a tab (`-w`).** Inside Herdr (`HERDR_ENV=1` and `herdr` on PATH) it opens a Herdr tab exactly as on Windows, `-x` workspace included; the label keeps the `cc-<account>[-<role>]` form on every system because `scripts/herdr_panes.py` reads the account of a pane from it. Otherwise, on macOS, it opens a new iTerm2 tab when iTerm2 is the terminal in use and a new Terminal.app window elsewhere, through `osascript`; Terminal.app cannot open a tab without UI scripting, which needs an accessibility grant. The command typed into the new shell exports the variables, so that tab stays on the account after `claude` exits; it is POSIX shell syntax, read by zsh, bash and dash, not by fish. When no window can be opened (Linux, or `osascript` failing), it prints the exact command to run in a terminal of your choice.

**The seat and the dry run.** The seat file is `<seats dir>/<role>.md`, where the seats directory is `CLAUDE_SEATS_DIR`, else `<kit home>/seats`; briefs default to `~/.claude/briefs`. `cca work -Role orchestrator -ShowEnv` prints the same lines as on Windows, and `PANE_COMMAND=` and `COMMAND=` are in POSIX syntax (`export`, `unset`, single quotes).

`scripts/tests/test-claude-account-posix.py` covers all of the above in a temporary home, with a fake `claude`, `osascript` and `herdr` on PATH: `python3 scripts/tests/test-claude-account-posix.py`.

## Undoing all of this

Nothing here modifies Claude Code itself. To back it out, delete `~/.claude-accounts` (junctions first, see the trap above), remove the `cc` function from your profile, and carry on with `~/.claude` as you did before. Any account signed in inside a profile stays signed in on claude.ai; you are only discarding the local token.
