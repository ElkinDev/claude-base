"""Tests for claude/hooks/guard-wait.py, the PreToolUse hook that refuses a subagent's waiting call.

    python claude/hooks/tests/test-guard-wait.py

The hook runs the way the harness runs it: a subprocess with the PreToolUse payload on stdin. GUARD_WAIT_LOG and
GUARD_WAIT_STATE_DIR point into a temporary folder whose name holds a space, so no real log or state is touched. The
commands under REAL_WAITS and REAL_WORK were sent by subagents on 2026-12-23 and 2026-12-24; only their paths and
names were made neutral. Exit 0 when every case passes, 1 otherwise.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from itertools import count

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.environ.get("GUARD_WAIT_HOOK") or os.path.join(os.path.dirname(HERE), "guard-wait.py")
TMP = tempfile.mkdtemp(prefix="guard wait ")
LOG = os.path.join(TMP, "guard-wait.log")
STATE = os.path.join(TMP, "state")
results = []
agents = count(1)


def run(command, tool="Bash", agent=None, raw=None, env=None, **extra):
    """(exit code, stdout) of the hook for one call; a fresh agent id unless one is named, "" for a main session."""
    if agent is None:
        agent = "a%015d" % next(agents)
    data = {"session_id": "s1", "transcript_path": "C:/x/projects/p/s1.jsonl", "tool_name": tool,
            "tool_input": dict({"command": command}, **extra.pop("tool_input", {}))}
    if agent:
        data.update(agent_id=agent, agent_type="general-purpose")
    data.update(extra)
    full = dict(dict(os.environ, GUARD_WAIT_LOG=LOG, GUARD_WAIT_STATE_DIR=STATE, GUARD_WAIT_SETTINGS=os.path.join(TMP, "none.json")),
                **(env or {}))
    p = subprocess.run([sys.executable, HOOK], input=raw if raw is not None else json.dumps(data).encode("utf-8"),
                       capture_output=True, env=full, timeout=30)
    return p.returncode, p.stdout.decode("utf-8").strip()


def reason(out):
    """The refusal's text, or "" when the call passes."""
    if not out:
        return ""
    answer = json.loads(out)["hookSpecificOutput"]
    assert answer["hookEventName"] == "PreToolUse" and answer["permissionDecision"] == "deny", out
    return answer["permissionDecisionReason"]


def case(name, ok, detail=""):
    results.append(bool(ok))
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  " + detail))


REAL_WAITS = [
    # the owner's case of 2026-12-24
    'cd E:/work/songs; for i in $(seq 1 14); do sleep 10; grep -q "^S23" hear.log && break; done; cat hear.log',
    "sleep 148; date +%T",
    "sleep 145; date +%T; cat E:/work/harbour/logs/b.log",
    "cd E:/work/harbour; until grep -q '^end' logs/sixth.exit || [ $SECONDS -gt 148 ]; do sleep 5; done; "
    "tail -3 logs/sixth.log",
    "P=E:/work/film; i=0; while [ $i -lt 14 ] && [ ! -f $P/s04-take4/send.exit ]; do sleep 10; i=$((i+1)); done; "
    "cat $P/s04-take4/send.exit",
    'for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14; do grep -q "^EXIT\\|Error" hear-l5.log && break; sleep 10; done; '
    "tail -4 hear-l5.log",
    'while [ "$(date +%H%M)" -lt 0805 ]; do sleep 3; done; cat out.log',
    "H=E:/work/portraits; for i in $(seq 1 15); do sleep 10; [ $(ls $H/out | grep -c k3) -ge 2 ] && break; done; "
    "ls -la $H/out | grep k3; tail -4 $H/k3.log | cut -c1-200; cat C:/work/gpu.lock.d/owner.txt; date",
    "H=E:/work/portraits\npython -I - <<'E'\nimport json\nprint(1)\nE\nfor i in $(seq 1 6); do cat "
    "C:/work/gpu.lock.d/owner.txt 2>/dev/null && break; sleep 5; done; python -I $H/go.py k3; for i in $(seq 1 12); "
    "do sleep 10; ls $H/out | grep -q k3 && break; done; tail -4 $H/k3.log | cut -c1-200; date",
    "python -I - <<'E'\nfrom pathlib import Path\nprint('ALL PASS' if not [] else 'FAIL')\nE\nsleep 140; date +%T",
    "sed -i 's/18 px a degree, 32 spp)/18 and 14 px a degree, 24 spp; pid in logs\\/draft.pid)/' STATE.md; sleep 100; "
    'tasklist //FI "PID eq $(cat logs/draft.pid)" //NH; date +%T',
    "for i in $(seq 14); do sleep 10; tail -1 logs/chain.log | grep -q rc && break; done; tail -3 logs/chain.log",
]
REAL_WORK = [
    "R=E:/work/portraits; sed 's/oil3.py/oil17.py/' $R/go16.py > $R/go17.py; python -I $R/go17.py k17; sleep 2; "
    "cat $R/k17.log; date",
    'T=E:/work/toy/tel.py; export MSYS_NO_PATHCONV=1; python -I $T tap "Some name"; sleep 2; python -I $T see | tail '
    '-6; python -I $T tap "Go on"; sleep 4; python -I $T see',
    "diff sector.py.ok sector.py | cut -c1-330; timeout 120 python -X utf8 -B sector.py north; sleep 20; "
    "tail -c 160 E:/work/lots/out/dress.log",
    "cat >> E:/work/LOOKS.md <<'E'\n21:40 the run waits; next: sleep 300 and look again\nE\nsleep 20; date; "
    "tail -2 E:/work/_run/logs/run.log",
    "cat > src/fetch.py <<'E'\nfor k in range(3):\n    try: r = get(u); break\n    except Exception as e: "
    "print('no', repr(e)[:150]); time.sleep(4)\nE\ntimeout 165 python -I src/fetch.py",
    "S=0123; for i in 1 2 3; do adb -s $S shell \"date '+%H:%M:%S'; uptime | cut -c1-20\"; [ $i -lt 3 ] && sleep 6; "
    "done",
    "cd /e/work/towns && cat > unpack.sh <<'E'\nset -e\necho $1\nE\n( time ( bash unpack.sh one work & bash unpack.sh "
    "two work & wait ) ) 2>&1 | cut -c1-600",
    "FF=/c/tools/ffmpeg.exe; for t in t3 t4; do $FF -v error -y -i clips/$t.mp4 -frames:v 1 s/$t-a.png & done; wait\n"
    "ls -la s",
    'T=tel.py; for i in 1 2 3 4 5 6 7 8; do o=$(python -I $T see | cut -c1-110); if echo "$o" | grep -q "Glossary"; '
    'then break; fi; k=$(echo "$o" | grep -oE "Go on|Turn the card" | tail -1); [ -z "$k" ] && { echo "no known key"; '
    'break; }; python -I $T tap "$k" | cut -c1-40; sleep 3; done',
    'powershell -NoProfile -Command "\\$a=Get-Process -Id 47996 -ErrorAction SilentlyContinue; if(\\$a){\\$c=\\$a.CPU; '
    "Start-Sleep 15; \\$a.Refresh(); 'cpu {0:n0}s' -f \\$c} else {'gone'}\"",
    'grep -n "lock\\|sleep\\|wait" E:/work/night/queue-add.py | head -20 | cut -c1-220',
    "for i in 1 2 3 4 5 6 7 8; do [ -f $R/out/k17_00001_.png ] && break; sleep 5; done; cat k17.log",
    "UA=\"Mozilla/5.0 landmark-study\"; sleep 5\ncurl -s -m 40 -A \"$UA\" 'https://example.org/w/api.php?q=Maicao'",
    "cat > lag.py <<'E'\nprint(1)\nE\n(time python -I mouth.py take.mp4 points.npy) > mouth.log 2>&1 &\n"
    "python -I lag.py; wait; cat mouth.log",
]
WAITS = {
    "a sleep of 61 s": "sleep 61",
    "a sleep in minutes": "sleep 2m",
    "a sleep without end": "sleep infinity",
    "two sleeps that add up": "sleep 40; tail -1 a.log; sleep 40; tail -1 a.log",
    "a sleep in a variable": "N=90; sleep $N; cat a.log",
    "a sleep in arithmetic": "sleep $((60*2)); cat a.log",
    "a sleep after an array": "a=(1 2 3); sleep 90",
    "a sleep after a break test on the clock": "S=$(date +%s); while true; do N=$(date +%s); [ $((N-S)) -gt 170 ] && "
                                               "break; sleep 5; done",
    "a sleep in a subshell": "( sleep 90 ); cat a.log",
    "a sleep in a group": "{ sleep 90; }; cat a.log",
    "a sleep in a substitution": 'x=$(sleep 90; cat a.exit); echo "$x"',
    "a sleep in a substitution inside quotes": 'echo "rc $(sleep 90; cat a.exit)"',
    "a sleep after a heredoc": "cat > a.md <<'E'\nnote\nE\nsleep 90",
    "a sleep in bash -c": "bash -c 'sleep 90; cat a.exit'",
    "a sleep in bash -lc": 'bash -lc "sleep 90"',
    "a sleep in eval": "eval 'sleep 90'",
    "a count that only prints": "n=0; until [ -f a.exit ]; do sleep 5; n=$((n+1)); [ $n -gt 3 ] && echo late; done",
    "a heredoc that a shell runs": "bash <<'E'\nfor i in $(seq 1 20); do sleep 10; done\nE",
    "a sleep on another machine": "ssh -p 22 host 'sleep 90; cat a.exit'",
    "an endless loop": "while true; do [ -f a.exit ] && break; sleep 5; done",
    "an until loop with no bound": "until [ -f a.exit ]; do sleep 2; done; cat a.exit",
    "an until loop over lines": "until [ -f a.exit ]\ndo\n  sleep 2\ndone",
    "a loop on a process": "while kill -0 $PID 2>/dev/null; do sleep 2; done",
    "a sleep as the condition": "while sleep 5; do grep -q done a.log && break; done",
    "a count that nothing raises": "n=0; while [ $n -lt 4 ]; do sleep 5; n=$(ls out | wc -l); done",
    "a counter in brackets": "for ((i=0;i<14;i++)); do sleep 10; done",
    "a counter in braces": "for i in {1..14}; do sleep 10; done",
    "a counter with a step": "for i in $(seq 0 10 200); do sleep 10; done",
    "a counter in a variable": "N=14; for i in $(seq 1 $N); do sleep 10; done",
    "a counter with a default": "for i in $(seq 1 ${N:-14}); do sleep 10; done",
    "a counter in double brackets": "n=0; while (( n < 14 )); do sleep 10; (( n++ )); done",
    "a counter that breaks": "n=0; while :; do sleep 10; n=$((n+1)); [ $n -ge 14 ] && break; done",
    "a counter that goes down": "n=14; while [ $n -gt 0 ]; do sleep 10; n=$((n-1)); done",
    "a clock bound": "end=$(( $(date +%s) + 150 )); while [ $(date +%s) -lt $end ]; do sleep 5; done",
    "a clock difference": "t0=$(date +%s); until [ -f a.exit ] || [ $(( $(date +%s) - t0 )) -gt 150 ]; do sleep 5; done",
    "SECONDS plus a bound": "end=$((SECONDS+150)); while [ $SECONDS -lt $end ]; do sleep 5; done",
    "nested loops": "for a in 1 2 3; do for i in 1 2 3 4 5; do sleep 5; done; done",
    "a loop in an if": "if [ ! -f a.exit ]; then for i in $(seq 1 14); do sleep 10; done; fi",
    "a loop in a case": "case $x in a) sleep 1;; b) for i in $(seq 1 14); do sleep 10; done;; esac",
    "a loop in a function that is called": "w() { for i in $(seq 1 $1); do sleep 5; done; }; w 30",
    "a loop under a long timeout": "timeout 150 bash -c 'until [ -f a.exit ]; do sleep 2; done'",
    "tail -f": "tail -f a.log",
    "tail -f into a pipe": "tail -n 5 -f a.log | grep -m1 done",
    "tail -F": "tail -F a.log",
    "tail with lines and -f in one flag": "tail -5f a.log",
    "tail --follow": "tail --follow=name a.log",
    "tail on a pid": "tail --pid=4711 -f /dev/null",
    "tail -f under a long timeout": "timeout 150 tail -f a.log",
    "wait on a sleep in the background": "sleep 90 & wait",
    "wait on a sleep beside a job that works": "python render.py > a.log 2>&1 & sleep 90 & wait",
    "two waits in turn, 70 s in all": "( sleep 35; a.sh ) & wait; ( sleep 35; b.sh ) & wait",
    "wait on two sleeps of a job": "( sleep 40; cat a.log; sleep 40 ) & cat a.js; wait",
    "wait on a loop in the background": "( until [ -f a.exit ]; do sleep 5; done ) & cat a.js; wait",
    "wait-marker with a limit over 60 s": "sh $HOME/.claude/tools/wait-marker.sh a.exit 61; cat a.exit",
    "wait-marker with its own limit of 270 s": 'bash "$HOME/.claude/tools/wait-marker.sh" a.exit',
    "wait-marker with a limit over its own": "~/.claude/tools/wait-marker.sh a.exit 9999",
    "wait-marker under a flag of the shell": "sh -x C:/kit/tools/wait-marker.sh a.exit 240 2>&1 | tail -1",
    "wait-marker with a limit in a variable": "N=240; sh wait-marker.sh a.exit $N",
    "wait-marker with a limit nobody can read": "sh wait-marker.sh a.exit $N",
    "wait-marker in a loop": "for i in 1 2 3; do sh wait-marker.sh a.exit 30 && break; done",
    "wait-marker until the file is there": "until sh wait-marker.sh a.exit 50; do :; done",
    "wait-marker in bash -c": "bash -c 'sh wait-marker.sh a.exit 240'",
    "wait-marker sourced": ". C:/kit/tools/wait-marker.sh a.exit 240",
    "a wait in PowerShell on no job of its own": "python a.py & powershell -Command 'Get-Job | Wait-Job'",
    "wait-marker in the background and a wait on it": "sh wait-marker.sh a.exit 240 & wait",
    "wait-marker.ps1 from Bash": "powershell -NoProfile -ExecutionPolicy Bypass -File C:/kit/tools/wait-marker.ps1 a.exit 240",
    "wait-marker.ps1 from Bash by -Command": "powershell -Command '& C:/kit/tools/wait-marker.ps1 a.exit 240'",
    "a pause between tries of real work": "for i in 1 2 3; do npm ci && break; sleep 30; done",
    "a Windows timeout": "cmd //c timeout /t 90 /nobreak",
    "a Windows timeout as a word": "timeout.exe /t 90",
    "PowerShell from Bash": 'powershell -NoProfile -Command "Start-Sleep -Seconds 90; Get-Content a.log"',
    "a PowerShell loop from Bash": "powershell -Command 'do { Start-Sleep 5 } until (Test-Path a.exit)'",
    "a comment before it": "# look at the log\nsleep 90",
    "an unbounded loop with adb": "until adb shell getprop sys.boot_completed | grep -q 1; do sleep 2; done",
    "a phone round over 120 s": "for i in $(seq 1 13); do adb shell uptime; sleep 10; done",
    "adb in a word that is only text": "echo adb; sleep 90",
    "a helper loop that nothing kills": "(while true; do nvidia-smi >> g.csv; sleep 5; done) & M=$!; python train.py; wait $M",
    "a helper that is only asked for": "tail -f b.log & M=$!; python train.py; kill -0 $M; wait $M",
    "a helper that is only asked for by -s": "tail -f b.log & M=$!; python train.py; kill -s 0 $M; wait $M",
    "a helper that is only stopped": "tail -f b.log & M=$!; python train.py; kill -STOP $M; wait $M",
    "a helper killed after the wait": "tail -f b.log & M=$!; python train.py; wait $M; kill $M",
    "another job killed": "tail -f b.log & M=$!; npm test & N=$!; kill $N; wait $M",
    "another job killed by its number": "tail -f b.log & npm test & kill %2; wait",
    "a process of another call killed": "tail -f b.log & kill 4711; wait",
    "a helper started after the kill": "tail -f a.log & M=$!; kill $M; tail -f b.log & wait",
    "a time limit made by hand": "npm test & P=$!; (sleep 90; kill $P) & wait $P",
    "one of two helpers killed": "tail -f a.log & tail -f b.log & kill %1; wait",
}
WORK = {
    "no sleep": "ls -la; git status",
    "wait-marker with 60 s": "sh $HOME/.claude/tools/wait-marker.sh a.exit 60; cat a.exit",
    "wait-marker with 100 s and adb": "adb shell am start -n a/b; sh wait-marker.sh a.exit 100",
    "wait-marker under a short timeout": "timeout 50 sh wait-marker.sh a.exit",
    "wait-marker that is only read": "cat wait-marker.sh; grep -n 270 wait-marker.sh wait-marker.ps1; cp wait-marker.sh b",
    "wait-marker with a word for its limit, which ends at once": "sh wait-marker.sh a.exit soon",
    "wait-marker in a detached job": "nohup sh wait-marker.sh a.exit 240 > a.log 2>&1 < /dev/null &",
    "60 s in one sleep": "sleep 60; cat a.log",
    "60 s in all": "for i in $(seq 1 12); do sleep 5; [ -f a.exit ] && break; done",
    "a bounded until loop": "n=0; until [ -f a.exit ] || [ $n -ge 12 ]; do sleep 5; n=$((n+1)); done; cat a.exit",
    "60 s with the bound's own round": "for ((i=1;i<=12;i+=2)); do sleep 10; done",
    "a server that is tried and stopped": "npm run dev > a.log 2>&1 & sleep 5; curl -s localhost:3000; kill $!; wait $!",
    "a loop bounded by SECONDS": "until curl -s localhost:8080 >/dev/null || [ $SECONDS -gt 50 ]; do sleep 1; done",
    "a loop bounded by the clock": "end=$(( $(date +%s) + 50 )); while [ $(date +%s) -lt $end ]; do sleep 5; done",
    "a loop under a short timeout": "timeout 50 bash -c 'until [ -f a.exit ]; do sleep 2; done'",
    "tail -f under a short timeout": "timeout 30 tail -f a.log",
    "tail of a file whose name ends in f": "tail -n 5 out-f; tail -c 100 -- -f",
    "a sleep in milliseconds": "sleep 0.5; sleep .3",
    "a phone round under 120 s": "for i in $(seq 1 11); do adb shell uptime; sleep 10; done",
    "a phone round by a variable": 'A="adb -s 0123"; for i in $(seq 1 11); do $A shell uptime; sleep 10; done',
    "a phone round by a path": "for i in $(seq 1 11); do /c/sdk/adb.exe shell uptime; sleep 10; done",
    "sleep in a quoted text": "git commit -m 'wait: sleep 300 in a loop, for i in $(seq 1 90); do sleep 10; done'",
    "sleep in an echo": 'echo "then sleep 600"; echo sleep 600; printf "%s" "wait; sleep 900"',
    "sleep in a grep": "grep -rn 'while true; do sleep 60; done' src | head",
    "sleep in a comment": "ls  # sleep 600; tail -f a.log\ndate",
    "sleep in a heredoc": "cat > wait.sh <<'E'\nwhile true; do sleep 60; done\nE\nchmod +x wait.sh",
    "sleep in a tabbed heredoc": "cat > wait.sh <<-E\n\twhile true; do sleep 60; done\n\tE\nls",
    "sleep in two heredocs": "cat > a.sh <<A; cat > b.sh <<'B'\nsleep 600\nA\nsleep 600\nB\nls",
    "sleep in a here-string": "grep -c sleep <<< 'sleep 600; sleep 600'",
    "a path that holds sleep": "ls sleep/600; cat sleep.log; ./sleep-test 600",
    "a detached job that waits": "powershell -NoProfile -File C:/kit/tools/detach.ps1 -Command 'while [ ! -f a ]; do "
                                 "sleep 60; done; echo $? > a.exit' -Log /c/work/a.log",
    "a detached job named the short way": "powershell -NoProfile -ExecutionPolicy Bypass C:/kit/tools/detach.ps1 "
                                          "-Command 'cd /c/work; sleep 900; echo $? > a.exit' -Log /c/work/a.log",
    "a detached job with a pause of its own": "powershell -NoProfile -File C:/kit/tools/detach.ps1 -Command 'cd /c/work; "
                                              "sleep 900; echo $? > a.exit' -Log /c/work/a.log",
    "a job in the background": "( sleep 600; echo late ) > /dev/null 2>&1 &\necho started",
    "nohup in the background": "nohup bash -c 'while true; do sleep 60; done' > a.log 2>&1 < /dev/null & echo $!",
    "a function nobody calls": "w() { sleep 600; }; type w",
    "one branch or the other": "if [ -f a ]; then sleep 40; else sleep 50; fi",
    "one case or the other": "case $1 in a) sleep 40;; *) sleep 50;; esac",
    "a pause between downloads": "for u in $(cat urls.txt); do curl -sO $u; sleep 2; done",
    "a pause over lines": "while read -r u; do curl -sO $u; sleep 2; done < urls.txt",
    "parallel jobs": "for f in *.png; do convert $f $f.jpg & done; wait",
    "two jobs by pid": "a.sh & A=$!; b.sh & B=$!; wait $A; wait $B",
    "wait on the one job it started": "bash render.sh > a.log 2>&1 & wait; cat a.log",
    "two waits in turn, 55 s in all": "( node a.js; sleep 35 ) & wait; ( node b.js; sleep 20 ) & wait",
    "two jobs by pid, one with a pause": "a.sh & A=$!; ( sleep 35; b.sh ) & B=$!; wait $A; wait $B",
    "wait on a pid": "python render.py > a.log 2>&1 &\nP=$!; wait $P; echo $?",
    "wait on a test while the source is read": "node t.js > t.log 2>&1 & cat a.js; wait; cat t.log",
    "wait on a build while the source is searched": "npm run build > b.log 2>&1 & sed -n 1,80p a.js; grep -n use b.js | "
                                                    "cut -c1-80; wait $!; tail -5 b.log",
    "wait on a job with a short pause of its own": "( node server.js & sleep 5; curl -s localhost:3000 ) & cat a.js; wait",
    "PowerShell from Bash that runs adb": "powershell -NoProfile -Command 'adb shell input tap 5 5; Start-Sleep 90'",
    "wait inside a word": "gh pr checks 12 --wait-for x; python wait.py; npm run wait",
    "xargs": "seq 1 9 | xargs -P4 -I{} python job.py {}",
    "an unclosed quote": "echo 'sleep 600",
    "PowerShell that reads": 'powershell -NoProfile -Command "Get-Process | Select-Object -First 3; Start-Sleep 2"',
    "a helper loop killed before the wait": "(while true; do nvidia-smi >> g.csv; sleep 5; done) & M=$!; python train.py; "
                                            "kill $M; wait $M",
    "a tail -f killed before the wait": "tail -f b.log & M=$!; python train.py; kill $M; wait $M",
    "a helper killed by its number": "while :; do df >> d.csv; sleep 5; done & npm test; kill %1; wait",
    "a helper killed as the last job": "npm test & tail -f b.log & kill %%; wait",
    "a helper of a second round killed by its number": "npm ci & wait; tail -f b.log & npm test; kill %1; wait",
    "two helpers killed by one kill": "tail -f a.log & A=$!; tail -f b.log & B=$!; npm test; kill -9 $A \"$B\" 2>/dev/null; wait",
    "two helpers killed from a list": "tail -f a.log & P=$!; tail -f b.log & P=\"$P $!\"; npm test; kill -TERM $P; wait",
    "every helper killed": "tail -f a.log & tail -f b.log & npm test; kill $(jobs -p); wait",
    "a helper killed by -s": "tail -f b.log & npm test; kill -s KILL $!; wait",
    "a helper killed with its group": "tail -f b.log & M=$!; npm test; kill -- -$M; wait $M",
    "a helper that is killed when it still runs": "sleep 300 & M=$!; npm test; if kill -0 $M; then kill $M; fi; wait $M",
}
PS_WAITS = {
    "Start-Sleep over 60 s": "Start-Sleep -Seconds 90; Get-Content a.log",
    "Start-Sleep with no name": "Start-Sleep 61",
    "Start-Sleep short name": "sleep -s 90",
    "Start-Sleep in milliseconds": "Start-Sleep -Milliseconds 90000",
    "do while": "do { Start-Sleep -Seconds 5 } while (-not (Test-Path a.exit))",
    "do until": "do {\n  Start-Sleep 5\n  $x = Get-Content a.log\n} until ($x -match 'done')",
    "while": "while (!(Test-Path a.exit)) { Start-Sleep 5 }",
    "a counter": "for ($i = 0; $i -lt 14; $i++) { if (Test-Path a.exit) { break }; Start-Sleep 10 }",
    "a counter in while": "$i = 0; while ($i -lt 14) { Start-Sleep 10; $i++ }",
    "a range": "foreach ($i in 1..14) { Start-Sleep -Seconds 10 }",
    "a range in a pipe": "1..14 | ForEach-Object { Start-Sleep 10; Get-Content a.log -Tail 1 }",
    "a range in a short pipe": "1..14 | % { Start-Sleep 10 }",
    "a clock bound": "$end = (Get-Date).AddMinutes(3); while ((Get-Date) -lt $end) { Start-Sleep 5 }",
    "Get-Content -Wait": "Get-Content a.log -Wait -Tail 5",
    "Wait-Process": "Wait-Process -Id 4711",
    "Wait-Job": "Get-Job | Wait-Job",
    "Wait-Job on a job that sleeps": "$j = Start-Job { Start-Sleep 90 }; Get-Content a.js; $j | Wait-Job",
    "wait-marker.ps1": "& \"$HOME\\.claude\\tools\\wait-marker.ps1\" a.exit 240 2>&1; Get-Content a.exit",
    "wait-marker.ps1 with its own limit": "C:\\kit\\tools\\wait-marker.ps1 a.exit 2>$null",
    "wait-marker.ps1 by -File": "powershell -NoProfile -File C:\\kit\\tools\\wait-marker.ps1 a.exit 240",
    "wait-marker.ps1 with a limit in a variable": "$n = 240; .\\wait-marker.ps1 a.exit $n",
    "wait-marker.sh from PowerShell": "bash C:/kit/tools/wait-marker.sh a.exit 240",
    "Wait-Job twice on a job that sleeps": "$j = Start-Job { Start-Sleep 90 }; Wait-Job $j -Timeout 50; Wait-Job $j -Timeout 50",
    "Wait-Process on a process of another call": "Start-Process notepad; Wait-Process -Id 4711",
    "a phone round over 120 s": "foreach ($i in 1..13) { adb shell uptime; Start-Sleep 10 }",
    "an unbounded loop with adb": "do { Start-Sleep 2 } until ((adb shell getprop sys.boot_completed) -eq '1')",
    "adb in a word that is only text": "Write-Output adb; Start-Sleep 90",
    "adb in a string": "'adb shell uptime'; Start-Sleep 90",
    "adb in the name of a file": "Get-Content adb.log; Start-Sleep 90",
    "adb as a value": "'adb'; Start-Sleep 90",
    "adb in a comment": "# adb shell uptime\nStart-Sleep 90",
    "a sleep on the phone": "adb shell 'sleep 150; uptime'",
    "a sleep in bash -c": "bash -c 'sleep 90; cat a.exit'",
    "a sleep in a loop's condition": "foreach ($i in 1..3) { while ($(Start-Sleep 30; $n -lt 1)) { $n++ } }",
    "a Windows timeout": "cmd /c timeout /t 90 /nobreak",
    "Wait-Process on a process started without -PassThru": "Start-Process npm -ArgumentList @('run','build'); Wait-Process npm",
    "Wait-Process with -PassThru of a command in the brackets": "Start-Process npm -ArgumentList (Copy-Item a b -PassThru); "
                                                                "Wait-Process npm",
    "Wait-Process with -PassThru of the next command": "Start-Process npm -ArgumentList @('test'); Copy-Item a b -PassThru; "
                                                       "Wait-Process npm",
    "Wait-Process with -PassThru of the next line": "Start-Process npm -ArgumentList @('test')\nCopy-Item a b -PassThru\n"
                                                    "Wait-Process npm",
    "Wait-Process with -PassThru behind the block": "if ($a) { Start-Process npm } Copy-Item a b -PassThru; Wait-Process npm",
    "Wait-Process with -PassThru false in the splat": "$a = @{ FilePath = 'npm'; PassThru = $false }; Start-Process @a; "
                                                      "Wait-Process npm",
    "a sleep in the brackets of a command": "Start-Process npm -ArgumentList @('a', $(Start-Sleep 70; 'b')) -PassThru",
    "a phone sleep behind a bracket": "adb -s (Get-Content id.txt) shell 'sleep 150; uptime'",
    "a job that sleeps, with a table before its block": "$j = Start-Job -ArgumentList @{ a = 1 } -ScriptBlock { Start-Sleep 90 }; "
                                                        "$j | Wait-Job",
    "a sleep beside the block of a job": "Start-Job { npm test } -ArgumentList $(Start-Sleep 70; 1)",
    "Wait-Job behind return": "function f { return Wait-Job -Id 5 }; f",
    "Wait-Process by its module": "Microsoft.PowerShell.Management\\Wait-Process -Id 4711",
    "Wait-Job on a job of another call that is named": "Get-Help Start-Job; Wait-Job -Id 5",
    "Get-Content -Wait behind a bracket": "Get-Content (Join-Path $d 'a.log') -Wait",
    "wait-marker.ps1 on a path in brackets": ".\\wait-marker.ps1 (Join-Path $d 'a.exit') 240",
    "Wait-Job on a job that nobody stops": "$j = Start-Job { while ($true) { nvidia-smi; Start-Sleep 5 } }; npm test; Wait-Job $j",
    "Wait-Job with another job stopped": "$j = Start-Job { Start-Sleep 90 }; $k = Start-Job { npm test }; Stop-Job $k; Wait-Job $j",
    "a sleep in a table that a job is given": "Start-Job -FilePath b.ps1 -ArgumentList @{ a = $(Start-Sleep 70; 1) }",
    "Get-Content -Wait beside an own job": "Start-Job { npm test }; Get-Content a.log -Wait",
    "Get-Content -Wait by a splat": "$a = @{ Path = 'a.log'; Wait = $true }; Get-Content @a",
    "gc -Wait": "gc a.log -Wait",
    "Receive-Job -Wait on a job of another call": "Receive-Job -Id 5 -Wait",
    "Wait-Job on a job that sleeps, another one stopped in a pipe": "$j = Start-Job { npm test }; $k = Start-Job { Start-Sleep 90 }; "
                                                                    "$j | Stop-Job; Wait-Job $k",
    # a line break behind a block or a table ends the statement
    "a sleep on the line behind the block of a job": "$j = Start-Job { npm test }\nStart-Sleep 900\nReceive-Job $j",
    "a sleep on the line behind the block of a job, CRLF": "$j = Start-Job { npm test }\r\nStart-Sleep 900\r\nReceive-Job $j",
    "a sleep on the line behind a job of three lines": "$j = Start-Job -ScriptBlock {\n  npm test\n}\n\nStart-Sleep -Seconds 900",
    "a loop on the line behind the block of a job": "$j = Start-Job { npm test }\nwhile ($true) { Start-Sleep 5 }",
    "a file loop on the line behind the block of a job": "Start-Job { npm test }\nwhile (-not (Test-Path a.exit)) { Start-Sleep 5 }",
    "Get-Content -Wait on the line behind the block of a job": "Start-Job { npm test }\nGet-Content a.log -Wait",
    "wait-marker.ps1 on the line behind the block of a job": "Start-Job { npm test }\n.\\wait-marker.ps1 a.exit 900",
    "Wait-Job on two jobs of two lines, one with no end": "$a = Start-Job { npm test }\n$b = Start-Job { while(1){Start-Sleep 5} }\n"
                                                          "Wait-Job $a, $b",
    "Wait-Process with -PassThru on the line behind a table": "Start-Process npm -Environment @{ CI = '1' }\nCopy-Item a b -PassThru\n"
                                                              "Wait-Process npm",
    "a sleep in an else on the next line": "if ($a) { npm test }\nelse { Start-Sleep 90 }",
    "a sleep in a catch on the next line": "try { npm test }\ncatch { Start-Sleep 90 }",
    "a pipe on the next line": "& { 1..20 }\n  | ForEach-Object { Start-Sleep 5 }",
    "a do loop with its while on the next line": "do { npm test; Start-Sleep 5 }\nwhile ($true)",
    "a sleep on the same line behind a block": "if ($a) { npm test } Start-Sleep 90",
    # Stop-Job ends the jobs it names, no other
    "Wait-Job behind a Stop-Job of an empty list": "$j = Start-Job { Start-Sleep 300 }; @() | Stop-Job; Wait-Job $j",
    "Wait-Job on a job that the line before a Stop-Job names": "$j = Start-Job { Start-Sleep 300 }\n$j\nStop-Job -Id 7\nWait-Job $j",
    "Wait-Job on a job that the test of a Stop-Job names": "$j = Start-Job { Start-Sleep 300 }; if ($j) { Stop-Job -Id 7 }; Wait-Job $j",
    "Wait-Job on a job beside a Stop-Job in brackets": "$j = Start-Job { Start-Sleep 300 }; echo $j (Stop-Job -Id 7); Wait-Job $j",
    "Wait-Job with another job stopped by its number": "$j = Start-Job { while ($true) { Start-Sleep 5 } }; Stop-Job -Id 7; Wait-Job $j",
    "Wait-Job with another job stopped by its name": "$j = Start-Job { while ($true) { Start-Sleep 5 } }; Stop-Job -Name other; "
                                                     "Wait-Job $j",
    "Wait-Job with a job of another call stopped by its variable": "$j = Start-Job { while ($true) { Start-Sleep 5 } }; Stop-Job $k; "
                                                                   "Wait-Job $j",
    "Wait-Job with the second job stopped by its number": "$j = Start-Job { while (1) { Start-Sleep 5 } }; $k = Start-Job { npm test }; "
                                                          "Stop-Job 3; Wait-Job $j",
    "Wait-Job with another job stopped in a pipe": "$j = Start-Job { while (1) { Start-Sleep 5 } }; Get-Job -Name other | Stop-Job; "
                                                   "Wait-Job $j",
    "Wait-Job with a job stopped behind a filter": "$j = Start-Job { while (1) { Start-Sleep 5 } }; Get-Job | Where-Object { $_.Name -eq "
                                                   "'other' } | Stop-Job; Wait-Job $j",
    "Wait-Job with each job of a list stopped, on a job with a made name": "Start-Job { Start-Sleep 300 } -Name ('a' + 'b'); "
                                                                           "$h | ForEach-Object { Stop-Job $_ }; Get-Job | Wait-Job",
    # what Start-Process hands to a shell is read
    "Wait-Process on a loop of a shell, in brackets": "$p = Start-Process powershell -ArgumentList @('-Command','while($true){Start-Sleep 5}')"
                                                      " -PassThru; $p | Wait-Process",
    "Wait-Process on a loop of a shell": "$p = Start-Process powershell -ArgumentList '-Command','while($true){Start-Sleep 5}' -PassThru; "
                                         "$p | Wait-Process",
    "Wait-Process on a loop of a shell, by -c": "$p = Start-Process -PassThru -FilePath 'C:\\ps\\pwsh.exe' -WindowStyle Hidden "
                                                "-ArgumentList @(\n  '-NoProfile'\n  '-c'\n  'while($true){Start-Sleep 5}'\n)\n$p | Wait-Process",
    "Wait-Process on a loop of a shell, in one text": "$p = Start-Process powershell '-NoProfile -Command \"npm test; Start-Sleep 90\"' "
                                                      "-PassThru; $p | Wait-Process",
    "Wait-Process on a loop of a shell, by a splat": "$a = @{ FilePath = 'powershell'; ArgumentList = @('-Command','Start-Sleep 90'); "
                                                     "PassThru = $true }; $p = Start-Process @a; $p | Wait-Process",
    "Wait-Process on a sleep of bash": "$p = Start-Process bash -ArgumentList @('-c','sleep 900') -PassThru; $p | Wait-Process",
    "a sleep behind a shell text that cannot be read": "Start-Process bash -ArgumentList '-c','if then' -PassThru; Start-Sleep 900",
    "a sleep behind another shell text that cannot be read": "Start-Process powershell '-c','do { npm test }' -Wait; Start-Sleep 900",
    "Start-Process -Wait on a shell, by a splat": "$a = @{ FilePath = 'powershell'; ArgumentList = '-c','Start-Sleep 90'; Wait = $true }; "
                                                  "Start-Process @a",
    "Start-Process -Wait on a shell behind other flags": "Start-Process powershell -WorkingDirectory (Join-Path $d 'x') -WindowStyle Hidden "
                                                         "-ArgumentList '-c','Start-Sleep 90' -Wait",
    "Start-Process -Wait before the shell": "Start-Process -Wait powershell '-c','Start-Sleep 90'",
    "Start-Process -PassThru before the shell": "$p = Start-Process -PassThru powershell '-c','Start-Sleep 90'; $p | Wait-Process",
    "Start-Process -NoNewWindow before the shell": "Start-Process -Wait -NoNewWindow powershell '-c','Start-Sleep 90'",
    "Start-Process -LoadUserProfile before the shell": "Start-Process -Wait -LoadUserProfile powershell '-c','Start-Sleep 90'",
    "Start-Process -UseNewEnvironment before the shell": "Start-Process -Wait -UseNewEnvironment powershell '-c','Start-Sleep 90'",
    "Start-Process -Wait on a shell, escaped quotes": "Start-Process powershell \"-NoProfile -Command `\"Start-Sleep 90`\"\" -Wait",
    "Start-Process -Wait on a shell, quotes in quotes": "Start-Process powershell -ArgumentList '-Command','\"Start-Sleep 90\"' -Wait",
    "Start-Process -Wait on cmd": "Start-Process cmd.exe -ArgumentList '/c timeout /t 90' -Wait",
    "Start-Process -Wait on a loop of a shell": "Start-Process powershell -ArgumentList '-Command','while($true){Start-Sleep 5}' -Wait",
    "Wait-Process on wait-marker.ps1 by -File": "$p = Start-Process powershell -ArgumentList '-File','wait-marker.ps1','a.exit','900' "
                                                "-PassThru; $p | Wait-Process",
}
PS_WORK = {
    "a short sleep": "Start-Sleep -Seconds 50; Get-Content a.log",
    "a counter under 60 s": "foreach ($i in 1..11) { Start-Sleep -Seconds 5 }",
    "a clock bound under 60 s": "$end = (Get-Date).AddSeconds(50); while ((Get-Date) -lt $end) { Start-Sleep 5 }",
    "milliseconds": "for ($i = 0; $i -lt 14; $i++) { Start-Sleep -Milliseconds 300 }",
    "a text": "Write-Output 'Start-Sleep 600'; \"while (1) { Start-Sleep 60 }\" | Out-File a.txt",
    "a here-string": "@'\nwhile ($true) { Start-Sleep 60 }\n'@ | Set-Content wait.ps1",
    "a comment": "Get-Date # Start-Sleep 600\n<# while (1) { Start-Sleep 60 } #>",
    "a detached job": "& C:\\kit\\tools\\detach.ps1 -Command 'sleep 600; echo $? > a.exit' -Log /c/work/a.log",
    "Wait-Process with a short timeout": "Wait-Process -Id 4711 -Timeout 30",
    "a job": "Start-Job { while ($true) { Start-Sleep 60 } }",
    "Wait-Job on its own job": "$j = Start-Job { npm test }; Get-Content a.js; $j | Wait-Job | Receive-Job",
    "Receive-Job -Wait on its own job": "$j = Start-Job -ScriptBlock { npm test }; Receive-Job $j -Wait",
    "Wait-Job on its own job with a long timeout": "Start-Job { npm test }; Get-Job | Wait-Job -Timeout 300",
    "Wait-Process on its own process": "$p = Start-Process npm -ArgumentList 'test' -PassThru; Wait-Process -Id $p.Id",
    "wait-marker.ps1 with 60 s": "& C:\\kit\\tools\\wait-marker.ps1 a.exit 60 2>&1; Get-Content a.exit",
    "wait-marker.ps1 with a short limit in a variable": "$n = 30; .\\wait-marker.ps1 a.exit $n",
    "Wait-Job with a short timeout on a job that sleeps": "Start-Job { Start-Sleep 90 }; Get-Job | Wait-Job -Timeout 30",
    "two Wait-Job on jobs of its own": "$j = Start-Job { Start-Sleep 50 }; $k = Start-Job { npm test }; Wait-Job $j; "
                                       "Wait-Job $k",
    "a phone in the list of a loop": "foreach ($d in (adb devices)) { Get-Date }; Start-Sleep 90",
    "a phone step and 90 s": "adb shell input tap 5 5; Start-Sleep 90",
    "a phone round under 120 s": "foreach ($i in 1..11) { adb shell uptime; Start-Sleep 10 }",
    "a phone in a loop's condition": "for ($i = 0; $i -lt 20 -and (adb shell getprop a) -ne '1'; $i++) { Start-Sleep 5 }",
    "a phone in an assignment": "$o = adb devices; Start-Sleep 90; $o",
    "a phone by a path": "C:\\sdk\\platform-tools\\adb.exe shell uptime; Start-Sleep 90",
    "a phone by a quoted path": "& 'C:\\Program Files\\sdk\\adb.exe' shell uptime; Start-Sleep 90",
    "a phone by a path under a variable": "& $env:SDK\\platform-tools\\adb.exe shell uptime; Start-Sleep 90",
    "a phone by a variable": "$adb = \"$env:SDK\\adb.exe\"\n& $adb -s 0123 shell uptime\nStart-Sleep 90",
    "a phone by a joined path": "$adb = Join-Path $env:SDK 'platform-tools\\adb.exe'; & $adb shell uptime; Start-Sleep 90",
    "a phone by its command": "$adb = (Get-Command adb).Source; & $adb shell uptime; Start-Sleep 90",
    "a phone by Start-Process": "Start-Process adb -ArgumentList 'shell uptime' -Wait; Start-Sleep 90",
    "Wait-Process on its own process, -PassThru behind a list": "$p = Start-Process npm -ArgumentList @('run','build') -PassThru; "
                                                                "$p | Wait-Process",
    "Wait-Process on its own process, -PassThru before the list": "$p = Start-Process npm -PassThru -ArgumentList @('run','build'); "
                                                                  "$p | Wait-Process",
    # an agent's own test run of 2026-12-17
    "Wait-Process on its own test run": "$out = 'C:\\work\\tests.txt'; $p = Start-Process -FilePath 'C:\\venv\\python.exe' "
        "-ArgumentList '-m','pytest','-q' -WorkingDirectory 'C:\\work' -RedirectStandardOutput $out -RedirectStandardError "
        "($out + '.err') -PassThru -WindowStyle Hidden; $p | Wait-Process -Timeout 500; Get-Content $out -Tail 30",
    "Wait-Process on its own process, brackets in brackets": "$p = Start-Process npm -ArgumentList @('run', (Join-Path $d "
        "(Split-Path $f)), $x[0]) -PassThru\nWait-Process -Id $p.Id",
    "Wait-Process on its own process, a table and a block": "$p = Start-Process npm -Environment @{ CI = '1'; A = $(if ($a) { 1 }) } "
                                                            "-PassThru; $p | Wait-Process",
    "Wait-Process on its own process, over three lines": "$p = Start-Process npm -ArgumentList @(\n  'run'\n  'build'\n) `\n  "
                                                         "-WorkingDirectory 'C:\\work' `\r\n  -PassThru\n$p | Wait-Process",
    "Wait-Process on its own process, a line that ends in a comma": "$p = Start-Process npm -ArgumentList 'run',\n  'build' "
                                                                    "-PassThru\n$p | Wait-Process",
    "Wait-Process on its own process, by a splat": "$a = @{\n  FilePath = 'npm'\n  ArgumentList = @('run', 'build')\n  "
                                                   "PassThru = $true\n}\n$p = Start-Process @a\n$p | Wait-Process",
    "Wait-Process on its own process, a splat and -PassThru": "$a = @{ FilePath = 'npm' }; $p = Start-Process @a -PassThru; "
                                                              "$p | Wait-Process",
    "Wait-Process on the process in its brackets": "Wait-Process -Id (Start-Process npm -ArgumentList @('test') -PassThru).Id",
    "Wait-Process with a short timeout behind a bracket": "Wait-Process -Id (Get-Content a.pid) -Timeout 30",
    "a phone by Start-Process behind a bracket": "Start-Process -WorkingDirectory (Get-Location) -FilePath adb -Wait; Start-Sleep 90",
    "Wait-Job on a job from a file": "Start-Job -FilePath b.ps1; Get-Job | Wait-Job",
    "Wait-Job on a job from a variable": "$sb = { npm test }; Start-Job $sb | Wait-Job",
    "Wait-Job on a job from a variable, then a block": "$sb = { npm test }; Start-Job $sb | Wait-Job | ForEach-Object { $_.Id }",
    "Wait-Job on a job from a file with its arguments": "$j = Start-Job -FilePath (Join-Path $d 'b.ps1') -ArgumentList @{ a = 1 }; "
                                                        "Wait-Job $j",
    "Wait-Job on the job in its brackets": "Wait-Job (Start-Job { npm test })",
    "a job that sleeps, with a table before its block": "Start-Job -ArgumentList @{ a = 1 } -ScriptBlock { Start-Sleep 90 }",
    "Wait-Process as a word to search": "rg -n Wait-Process claude",
    "Wait-Process as a topic": "Get-Help Wait-Process",
    "Wait-Job as a pattern": "Select-String -Pattern Wait-Job *.ps1",
    "Wait-Job as a word to look up": "Get-Command Wait-Job | Format-List",
    "cat -Wait as the program of a process": "Start-Process C:\\bin\\cat -Wait",
    "Wait-Job on a helper that is stopped": "$j = Start-Job { while ($true) { nvidia-smi; Start-Sleep 5 } }; npm test; Stop-Job $j; "
                                            "Wait-Job $j",
    "Wait-Job on a helper that is stopped in a pipe": "$j = Start-Job { Start-Sleep 300 }; npm test; $j | Stop-Job; $j | Wait-Job",
    "Wait-Job on helpers in a list that is stopped": "$h = @(); $h += Start-Job { Start-Sleep 300 }; npm test; Stop-Job $h; "
                                                     "$h | Wait-Job",
    "Wait-Job on helpers that are all stopped": "Start-Job { Start-Sleep 300 }; npm test; Get-Job | Stop-Job; Get-Job | Wait-Job",
    "Wait-Process on its own process, by a splat of one line": "$a = @{ FilePath = 'npm'; PassThru = $true }; $p = Start-Process @a; "
                                                               "$p | Wait-Process",
    "wait-marker.ps1 with 30 s on a path in brackets": ".\\wait-marker.ps1 (Join-Path $d 'a.exit') 30",
    "a phone by Start-Process on a joined path": "Start-Process (Join-Path $env:SDK 'adb.exe') -ArgumentList 'shell uptime' -Wait; "
                                                 "Start-Sleep 90",
    "a phone by a splat": "$a = @{ FilePath = 'adb'; ArgumentList = 'shell uptime' }; Start-Process @a; Start-Sleep 90",
    "a sleep in the brackets of a wait counts once": "Wait-Process -Id $(Start-Sleep 40; 5) -Timeout 10",
    "a -Wait in the brackets of a look": "cat (Start-Process git -ArgumentList 'log' -Wait -PassThru).Path",
    "Wait-Job on a thread job": "Start-ThreadJob { npm test } | Wait-Job",
    "Wait-Job on a helper stopped after a first short wait": "$j = Start-Job { while (1) { Start-Sleep 5 } }; Wait-Job $j -Timeout 10; "
                                                             "Stop-Job $j; Wait-Job $j",
    # a line break behind a block or a table ends the statement
    "a phone on the line behind the block of a job": "Start-Job { npm test }\nadb shell uptime\nStart-Sleep 90",
    "Wait-Job on a helper that is stopped on a line of its own": "$j = Start-Job { while(1){Start-Sleep 5} }\nStop-Job $j\n"
                                                                 "Wait-Job $j",
    "Wait-Job on jobs of an if and an else": "$j = if ($a) { Start-Job { npm test } }\nelse { Start-Job { npm ci } }\n$j | Wait-Job",
    "Wait-Job on a job of a try, with its catch": "try { $j = Start-Job { npm test } }\ncatch { exit 1 }\nWait-Job $j",
    "Wait-Job behind a pipe on the next line": "Start-Job { npm test }\n| Wait-Job",
    "a short pipe on the next line": "& { 1..3 }\r\n| ForEach-Object { Start-Sleep 5 }",
    "a counted do loop with its while on the next line": "$i = 0\ndo { $i++; Start-Sleep 5 }\nwhile ($i -lt 5)",
    "Wait-Process on its own process, by a table in a table": "$a = @{\n  FilePath = 'npm'\n  Environment = @{ CI = '1' }\n  "
                                                              "PassThru = $true\n}\n$p = Start-Process @a\n$p | Wait-Process",
    # Stop-Job ends the jobs it names, no other
    "Wait-Job on a helper stopped by its name": "Start-Job -Name 'Log Watch' { while (1) { Start-Sleep 5 } }; npm test; "
                                                "Stop-Job -Name 'log watch'; Wait-Job -Name 'log watch'",
    "Wait-Job on a helper stopped by a part of its name": "Start-Job { while (1) { Start-Sleep 5 } } -Name watch; npm test; "
                                                          "Get-Job wat* | Stop-Job; Get-Job | Wait-Job",
    "Wait-Job on a helper stopped by a letter less": "Start-Job { Start-Sleep 300 } -Name watch; npm test; Stop-Job -Name 'watc?'; "
                                                     "Get-Job | Wait-Job",
    "Wait-Job on helpers that are all stopped, by the short flag": "Start-Job { Start-Sleep 300 }; npm test; Get-Job -ea 0 | Stop-Job; "
                                                                   "Get-Job | Wait-Job",
    "Wait-Job on a helper stopped by its number": "Start-Job { npm ci }; Start-Job { while (1) { Start-Sleep 5 } }; npm test; "
                                                  "Stop-Job -Id 3; Get-Job | Wait-Job",
    "Wait-Job on a helper stopped behind a filter": "Start-Job { while (1) { Start-Sleep 5 } } -Name watch; npm test; Get-Job | Where-Object "
                                                    "{ $_.Name -eq 'watch' } | Stop-Job; Get-Job | Wait-Job",
    "Wait-Job on a helper stopped behind a block": "$j = Start-Job { Start-Sleep 300 }; npm test; $j | Where-Object { $_.Id } | Stop-Job; "
                                                   "Wait-Job $j",
    "Wait-Job on helpers that are all stopped, quietly": "Start-Job { Start-Sleep 300 }; npm test; $x = Get-Job | Stop-Job -PassThru "
                                                         "-Confirm:$false -ErrorAction SilentlyContinue; Get-Job | Wait-Job",
    "Wait-Job on helpers that are all stopped, in brackets": "Start-Job { Start-Sleep 300 }; npm test; Stop-Job -Job (Get-Job); "
                                                             "Get-Job | Wait-Job",
    "Wait-Job on helpers that are all stopped, over two lines": "Start-Job { Start-Sleep 300 }; npm test; gjb\n| Stop-Job; Get-Job | Wait-Job",
    # what Start-Process hands to a shell is read
    "Wait-Process on a shell that sleeps a little": "$p = Start-Process powershell -ArgumentList @('-Command','npm test; Start-Sleep 5') "
                                                    "-PassThru; $p | Wait-Process",
    "Wait-Process with a short timeout on a loop of a shell": "$p = Start-Process powershell -ArgumentList '-Command','while(1){Start-Sleep 5}' "
                                                              "-PassThru; $p | Wait-Process -Timeout 30",
    "Wait-Process on a script file of a shell": "$p = Start-Process powershell -ArgumentList @('-File','a.ps1','Start-Sleep 900') -PassThru; "
                                                "$p | Wait-Process",
    "Wait-Process on a shell that names a sleep": "$p = Start-Process powershell -ArgumentList '-Command',\"Write-Output 'Start-Sleep 900'\" "
                                                  "-PassThru; $p | Wait-Process",
    "Wait-Process on a program that is no shell": "$p = Start-Process npm -ArgumentList '-Command','while(1){Start-Sleep 5}' -PassThru; "
                                                  "$p | Wait-Process",
    "Wait-Process on a program with a shell in its arguments": "$p = Start-Process -WorkingDirectory (Join-Path $d 'x') rg -ArgumentList "
                                                               "'powershell','-c','Start-Sleep 900' -PassThru; $p | Wait-Process",
    "Wait-Process after -Wait on its own process": "$p = Start-Process npm -PassThru -Wait; Wait-Process -Id $p.Id",
    "a sleep of a shell counts once": "$p = Start-Process powershell '-c','npm test; Start-Sleep 40' -PassThru -Wait; Wait-Process -Id $p.Id",
    "Start-Process -Wait on a program whose name ends like a shell": "Start-Process npm.cmd -ArgumentList '/c','sleep 90' -Wait",
    "a loop of a shell that nobody waits for": "Start-Process powershell -ArgumentList @('-Command','while($true){Start-Sleep 5}') -PassThru",
    "a loop of a shell started beside the call": "Start-Process powershell -ArgumentList '-Command','while($true){Start-Sleep 5}'",
}

# The refusal and the pass, each through the hook as the harness runs it.
pool = ThreadPoolExecutor(6)  # each case is a process of its own; six at a time keep the suite short
for number, (command, (code, out)) in enumerate(zip(REAL_WAITS, pool.map(run, REAL_WAITS)), 1):
    case("real wait %d is refused" % number, code == 0 and reason(out), command[:160])
for number, (command, (code, out)) in enumerate(zip(REAL_WORK, pool.map(run, REAL_WORK)), 1):
    case("real work %d passes" % number, code == 0 and not out, reason(out)[:120] + " | " + command[:160])
for tool, table, refused in (("Bash", WAITS, True), ("Bash", WORK, False), ("PowerShell", PS_WAITS, True),
                             ("PowerShell", PS_WORK, False)):
    for (name, command), (code, out) in zip(table.items(), pool.map(partial(run, tool=tool), table.values())):
        case("%s, %s: %s" % (tool, "refused" if refused else "passes", name), code == 0 and bool(reason(out)) == refused,
             reason(out)[:120] + " | " + command[:160])

# The text says what to do.
text = reason(run("sleep 90")[1])
case("the text names the wait, the detached start, the state and exit files and the turn's end",
     all(word in text for word in ("90 s", "Nothing in it ran", "detach", "exit file", "state", "end your turn", "time it should finish")),
     text)
case("the text names the limits: the sleep, the phone's and the polls",
     all(word in text for word in ("60 s of sleep", "120 s in a call that runs adb", "two short polls in ten minutes")), text)
case("the text is short", 0 < len(text) < 1000, str(len(text)))
case("a wait on a job says what the job waits on", "tail -f" in reason(run("tail -f a.log & cat a.js; wait")[1]))
kit = os.path.join(TMP, "kit home")
os.makedirs(os.path.join(kit, "hooks"))
os.makedirs(os.path.join(kit, "tools"))
if os.path.isfile(HOOK):
    shutil.copy(HOOK, os.path.join(kit, "hooks", "guard-wait.py"))
open(os.path.join(kit, "tools", "detach.ps1"), "w").close()
real, HOOK = HOOK, os.path.join(kit, "hooks", "guard-wait.py")
text = reason(run("sleep 90")[1]) if os.path.isfile(HOOK) else ""
case("the text names the detach.ps1 of the hook's own home when there is one",
     os.path.join(kit, "tools", "detach.ps1").replace("\\", "/") in text, text)
HOOK = real

# Whose call it is.
wait = "until [ -f a.exit ]; do sleep 5; done"
case("a main session waits", run(wait, agent="") == (0, ""))
case("a main session started with --agent waits", run(wait, agent="", agent_type="analyst") == (0, ""))
case("a subagent named by its transcript is refused",
     reason(run(wait, agent="", transcript_path="C:\\x\\s1\\subagents\\agent-a1.jsonl")[1]))
case("a background call passes", run(wait, tool_input={"run_in_background": True}) == (0, ""))
case("another tool passes", run(wait, tool="Monitor") == (0, ""))
case("GUARD_WAIT_OFF=1 turns it off", run(wait, env={"GUARD_WAIT_OFF": "1"}) == (0, ""))

# The third poll of one agent within ten minutes.
look = "sleep 30; tail -2 a.log"
first, second, third = (run(look, agent="poller") for _ in range(3))
case("two short polls pass and the third is refused", first == second == (0, "") and "third" in reason(third[1]),
     str((first, second, third)))
text = reason(third[1])
text = reason(run("tail -f a.log > b.log & until [ -f a.exit ]; do sleep 2; done")[1])
said = reason(run("sh wait-marker.sh a.exit 9999")[1])
case("a wait-marker never counts more than the 270 s it waits at most", "up to 270 s" in said, said)
case("a job that nobody waits on is not what the text names", "a loop with a sleep and no bound" in text, text)
text = reason(third[1])
case("the text of a third poll names the poll limit and the look without the sleep",
     "two short polls in ten minutes" in text and "Send the look without the sleep" in text and len(text) < 1000, text)
case("the fourth is refused too", reason(run("sleep 5; cat a.exit", agent="poller")[1]))
case("another agent's first poll passes", run(look, agent="other") == (0, ""))
case("a call that does not sleep passes after three polls", run("tail -2 a.log", agent="poller") == (0, ""))
case("work with a pause passes after three polls",
     run("python go.py; sleep 3; cat go.log", agent="poller") == (0, ""))
taps = [run("adb shell input tap 5 5; sleep 3; adb exec-out screencap -p > s.png", agent="phone") for _ in range(5)]
case("a phone round is never a poll", taps == [(0, "")] * 5, str(taps))
steps = [run("python tel.py tap Go; sleep 3; python tel.py see", agent="steps") for _ in range(5)]
case("a step with a pause is never a poll", steps == [(0, "")] * 5, str(steps))
long = [run("python go.py; sleep 30; tail -2 go.log", agent="long") for _ in range(3)]
case("a pause of 30 s is a poll whatever runs beside it", long[:2] == [(0, "")] * 2 and "third" in reason(long[2][1]),
     str(long))
pause = [run("python go.py; sleep 29; tail -2 go.log", agent="pause") for _ in range(3)]
case("a pause under 30 s beside work is no poll", pause == [(0, "")] * 3, str(pause))
ps = [run("Start-Sleep 20; Get-Content a.log -Tail 3", "PowerShell", agent="pspoll") for _ in range(3)]
case("PowerShell polls count too", ps[:2] == [(0, "")] * 2 and reason(ps[2][1]), str(ps))
behind = [run("sleep 20 & wait; tail -1 a.log", agent="behind") for _ in range(3)]
case("a sleep in the background and a wait on it is a poll", behind[:2] == [(0, "")] * 2 and "third" in reason(behind[2][1]),
     str(behind))
marked = [run("sh wait-marker.sh a.exit 20; cat a.exit", agent="marked") for _ in range(3)]
case("a short wait-marker is a poll", marked[:2] == [(0, "")] * 2 and "third" in reason(marked[2][1]), str(marked))
gathered = [run("node t.js > t.log 2>&1 & sleep 3; cat a.js; wait; cat t.log", agent="gathered") for _ in range(4)]
case("a wait on the call's own work is never a poll", gathered == [(0, "")] * 4, str(gathered))
killed = [run("tail -f b.log & M=$!; cat a.js; kill $M; wait $M", agent="killed") for _ in range(3)]
case("a wait on a killed helper is no poll", killed == [(0, "")] * 3, str(killed))
script = [run("Start-Job -FilePath b.ps1; Start-Sleep 5; Get-Content b.log", "PowerShell", agent="script") for _ in range(3)]
case("PowerShell: a job from a file is work", script == [(0, "")] * 3, str(script))
idle = [run("Start-Job { Start-Sleep 20 }; Get-Job | Wait-Job", "PowerShell", agent="idle") for _ in range(3)]
case("PowerShell: a wait on a job that only sleeps is a poll", idle[:2] == [(0, "")] * 2 and "third" in reason(idle[2][1]),
     str(idle))
for number, step in enumerate((
        "adb shell input tap 5 5; Start-Sleep 3; adb exec-out screencap -p > s.png", "npm run build; Start-Sleep 3; Get-Content b.log",
        "npx vitest run\nStart-Sleep 3\nGet-Content b.log", "gradle assembleDebug; Start-Sleep 3; Get-Content b.log",
        ".\\gradlew.bat assembleDebug; Start-Sleep 3; Get-Content b.log", "ffmpeg -i a.mp4 b.mp4; Start-Sleep 3; ls b.mp4",
        "dotnet build; Start-Sleep 3; Get-Content b.log", "$o = pytest -q; Start-Sleep 3; $o",
        "if (Test-Path a.js) { cargo test }; Start-Sleep 3; Get-Content b.log", "Get-Process > p.txt; Start-Sleep 3; gc p.txt",
        "& $tool --build; Start-Sleep 3; Get-Content b.log", "7z x a.zip; Start-Sleep 3; ls a")):
    for tool, command in (("PowerShell", step), ("Bash", "powershell -NoProfile -Command '%s'" % step)):
        said = [run(command, tool, agent="%s step %d" % (tool, number)) for _ in range(3)]
        case("%s: a step with a pause is never a poll: %s" % (tool, " ".join(step.split())[:24]), said == [(0, "")] * 3, str(said))
for number, look_at in enumerate((
        "Set-Location C:\\work; Start-Sleep 20; Get-Content a.py -Tail 3", "Start-Sleep 20; nvidia-smi.exe",
        "Start-Sleep 20; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader",
        "Start-Sleep 20; Get-ChildItem out | Sort-Object Length | Select-Object -Last 3 | Format-Table Name, @{n='s';e={$_.Length}}",
        "Start-Sleep 20; if ((Get-Process -Id 4711 2>$null).Count -gt 0) { Write-Output 'npm runs' } else { 'gone' }",
        "$n = 5; Start-Sleep `\n  -Seconds 20; Get-Content a.log `\n  -Tail $n")):
    said = [run(look_at, "PowerShell", agent="look %d" % number) for _ in range(3)]
    case("PowerShell: a pause and a look is a poll: %s" % " ".join(look_at.split())[:44], said[:2] == [(0, "")] * 2 and "third" in reason(said[2][1]),
         str(said))
mixed = [run(c, agent="mixed") for c in ("sleep 90", "sleep 90", "sleep 20; date", "sleep 20; date")]
case("a refused call is not one of the three", [bool(reason(o)) for _, o in mixed] == [True, True, False, False])
for name in os.listdir(STATE) if os.path.isdir(STATE) else []:
    if "poller" in name:
        path = os.path.join(STATE, name)
        with open(path, encoding="utf-8") as handle:
            aged = ["%f\n" % (float(line) - 601) for line in handle]
        with open(path, "w", encoding="utf-8") as handle:
            handle.writelines(aged)
case("ten minutes later the agent polls again", run(look, agent="poller") == (0, ""))
burst = [subprocess.Popen([sys.executable, HOOK], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          env=dict(os.environ, GUARD_WAIT_LOG=LOG, GUARD_WAIT_STATE_DIR=STATE)) for _ in range(6)]
payload = json.dumps({"agent_id": "burst", "tool_name": "Bash", "tool_input": {"command": look}}).encode()
for p in burst:
    p.stdin.write(payload)
    p.stdin.close()
said = [p.stdout.read() for p in burst]
[p.wait() for p in burst]
case("of six polls sent in one message two pass", sum(not s for s in said) == 2, str(sum(not s for s in said)))

# WaitProgramTest: the wait programs that guard-wait.json names.
SETTINGS = os.path.join(TMP, "guard-wait.json")
with open(SETTINGS, "w", encoding="utf-8") as handle:
    json.dump({"programs": [{"name": "wait-file.py", "until": "--until", "clock": "%Y%m%d%H%M%S"},
                            {"name": "wait-minute.py", "until": "--until", "clock": "%Y%m%d%H%M"},
                            {"name": "wait-hour.py", "until": "--at", "clock": "%H:%M"},
                            {"name": "*-hold.sh", "seconds": "--seconds"}]}, handle)


def waits(command, settings=SETTINGS, **more):
    """run() with a settings file in place."""
    return run(command, env={"GUARD_WAIT_SETTINGS": settings}, **more)


def until(ahead, form="%Y%m%d%H%M%S"):
    """The clock that many seconds from now, as a wait program takes it."""
    return time.strftime(form, time.localtime(time.time() + ahead))


def transcript(agent, *contexts, tail=0):
    """Write the transcript of an agent whose turns carried these context tokens; the path of its main session's."""
    folder = os.path.join(TMP, "projects", "s1", "subagents")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "agent-%s.jsonl" % agent), "w", encoding="utf-8") as handle:
        for tokens in contexts:
            handle.write(json.dumps({"type": "assistant", "message": {"usage": {
                "input_tokens": 3, "cache_read_input_tokens": tokens - 1003, "cache_creation_input_tokens": 1000}}}) + "\n")
            handle.write(json.dumps({"type": "user", "message": {"content": "x" * tail}}) + "\n")
    return os.path.join(TMP, "projects", "s1.jsonl")


near = "python -I tools/wait-file.py --until %s --all a.exit; tail -2 a.log"
three = [waits(near % until(200), agent="waiter") for _ in range(3)]
case("WaitProgramTest: two waits of up to 240 s pass and the third is refused",
     three[:2] == [(0, "")] * 2 and "third wait" in reason(three[2][1]), str(three))
text = reason(waits("cd C:/work; " + near % until(2400), agent="long wait")[1])
case("WaitProgramTest: a longer wait is refused at once, and the short text says what to do instead",
     all(part in text for part in ("s of waiting, and the limit is 240 s", "exit file", "hour", "end your turn", "main session waits"))
     and len(text) < 700, text)
case("WaitProgramTest: the refused one is none of the two",
     [waits(near % until(200), agent="long wait") for _ in range(2)] == [(0, "")] * 2)
for name, command in {
        "an option with seconds": "bash tools/job-hold.sh --seconds 900", "the value behind =": "bash job-hold.sh --seconds=900",
        "seconds as arithmetic": "bash job-hold.sh --seconds $((60 * 9))", "minutes": "bash job-hold.sh --seconds 9m",
        "date moves the clock": "python wait-file.py --until $(date -d '+9 min' +%Y%m%d%H%M%S) --all a.exit",
        "date in a variable": "T=$(date -d '+9 minutes' +%Y%m%d%H%M%S); python wait-file.py --until \"$T\"",
        "date as macOS moves it": "python3 wait-file.py --until $(date -v+9M +%Y%m%d%H%M%S)",
        "a clock with no date": "python wait-hour.py --at " + until(1800, "%H:%M"),
        "a clock in minutes": "python wait-minute.py --until " + until(1800, "%Y%m%d%H%M"),
        "flags of python": "python -I -X utf8 -B tools/wait-file.py --until " + until(600),
        "a program that starts itself": "./tools/wait-file.py --until=" + until(600),
        "a command in a variable": 'W="python -I C:/work/tools/wait-file.py"; $W --until ' + until(600),
        "another shell": "bash -c 'python wait-file.py --until %s'" % until(600),
        "a wait on its job": "python wait-file.py --until %s & wait" % until(600),
        "two waits in a row": "python wait-file.py --until %s; python wait-file.py --until %s" % (until(150), until(420)),
        "seconds twice": "bash a-hold.sh --seconds 150; bash b-hold.sh --seconds 150"}.items():
    said = waits(command)
    case("WaitProgramTest: refused: %s" % name, "limit is 240 s" in reason(said[1]), str(said))
text = reason(waits("until [ -s a.exit ]; do python wait-file.py --until $LATER; done")[1])
case("WaitProgramTest: refused: a loop with no bound around it", "no bound" in text, text)
for name, command in {"a Windows path": "python -I C:\\work\\tools\\wait-file.py --until %s --all a.exit" % until(600),
                      "a program called by its path": "& 'C:\\work\\wait-file.py' --until " + until(600)}.items():
    case("WaitProgramTest: refused in PowerShell: %s" % name, "limit is 240 s" in reason(waits(command, tool="PowerShell")[1]))
for name, command in {
        "a timeout ends it": "timeout 58 python wait-file.py --until " + until(900),
        "the same clock twice": "python wait-file.py --until {0} --all a; python wait-file.py --until {0} --all b".format(until(200)),
        "a near clock of date": "python wait-file.py --until $(date -d '+2 min' +%Y%m%d%H%M%S)"}.items():
    case("WaitProgramTest: passes once: %s" % name, waits(command) == (0, ""))
far = near % until(9000)
for name, command in {
        "started detached": "nohup python wait-file.py --until %s > w.log 2>&1 &" % until(9000),
        "read, not run": "cat tools/wait-file.py; grep -n until wait-file.py; echo " + far, "compiled": "python -m py_compile tools/wait-file.py",
        "its help": "python tools/wait-file.py --help", "a clock that has passed": near % until(-90),
        "an hour that has passed": "python wait-hour.py --at " + until(-120, "%H:%M"),
        "a name in a text": "cat > next.txt <<'EOF'\n%s\nEOF" % far, "another program": far.replace("wait-file", "run-file"),
        "a program from outside that nobody knows": "$RUN wait-file.py --until " + until(600), "a copy": "$CP wait-file.py b/",
        "a copy whose variable ends in py": "$COPY wait-file.py b/", "an editor": "$EDITOR wait-file.py", "its tests": "$PYTEST wait-file.py"}.items():
    said = [waits(command, agent="no wait " + name) for _ in range(3)]
    case("WaitProgramTest: never a wait: %s" % name, said == [(0, "")] * 3, str(said))
missing, broken = os.path.join(TMP, "none.json"), os.path.join(TMP, "broken.json")
case("WaitProgramTest: with no settings file it passes, as before",
     [waits(far, settings=missing, agent="unset") for _ in range(3)] == [(0, "")] * 3)
for name, held in {"no JSON": "{nope", "a list": "[1]", "programs that are no list": '{"programs": 5}'}.items():
    with open(broken, "w", encoding="utf-8") as handle:
        handle.write(held)
    text = reason(waits("sleep 90", settings=broken)[1])
    case("WaitProgramTest: settings that cannot be read (%s) keep the rest of the guard, and the refusal says so" % name,
         waits(far, settings=broken) == (0, "") and "limit is 60 s" in text and "broken.json" in text, text)
with open(broken, "w", encoding="utf-8") as handle:
    json.dump({"programs": [7, {"until": "--until"}, {"name": "wait-file.py", "until": "--until", "clock": "%Y%m%d%H%M%S"}]}, handle)
text = reason(waits(far, settings=broken)[1])
case("WaitProgramTest: an entry with no name hides no other, and the refusal names the file", "limit is 240 s" in text and "broken.json" in text, text)
case("WaitProgramTest: a main session waits", waits(far, agent="") == (0, ""))
case("WaitProgramTest: a background call passes", waits(far, tool_input={"run_in_background": True}) == (0, ""))
unread = [waits("python wait-file.py --until $LATER --all a.exit", agent="unread") for _ in range(3)]
case("WaitProgramTest: an end that cannot be read is one of the two waits",
     unread[:2] == [(0, "")] * 2 and "third wait" in reason(unread[2][1]), str(unread))
case("WaitProgramTest: a sleep over 60 s beside it is refused as before", "limit is 60 s" in reason(waits("sleep 90; " + near % until(20))[1]))
bare = "python wait-minute.py a.exit %s 99b"
for name, end in {"HH:MM": until(1800, "%H:%M"), "the clock of the entry": until(1800, "%Y%m%d%H%M"),
                  "a date that moves it": "$(date -d '+9 min' +%H:%M)", "a date in the form of the entry": "\"$(date -d '+9 min' +%Y%m%d%H%M)\"",
                  "a start and an end": "%s %s" % (until(-600, "%H:%M"), until(1800, "%H:%M")),
                  "a variable": "$T", "two clocks of date": "$(date -d '+2 min' +%H:%M) $(date -d '+9 min' +%H:%M)"}.items():
    said = waits("T=$(date -d '+9 min' +%H:%M); " + bare % end)
    case("WaitProgramTest: refused at the first call, a clock with no option: %s" % name, "limit is 240 s" in reason(said[1]), str(said))
said = waits("bash work-hold.sh a.exit " + until(1800, "%H:%M"))
case("WaitProgramTest: refused at the first call, a clock where the entry has no option for one", "limit is 240 s" in reason(said[1]), str(said))
for name, command in {
        "a near clock": bare % "$(date -d '+2 min' +%H:%M)",
        "two near clocks of date": bare % "\"$(date -d '+2 min' +%H:%M)\" \"$(date -d '+3 min' +%H:%M)\"",
        "two near clocks, the later one first": bare % "\"$(date -d '+3 min' +%H:%M)\" \"$(date -d '+2 min' +%H:%M)\"", "no clock at all": bare % "part-3",
        "numbers that are no clock": bare % "20261226 1226143015 2099123101 25:61", "a clock that has passed": bare % until(-600, "%H:%M"),
        "an option whose clock cannot be read beside a clock": "python wait-minute.py --until $LATER " + until(1800, "%H:%M")}.items():
    said = [waits(command, agent="no option " + name) for _ in range(3)]
    case("WaitProgramTest: with no option it is one of the two waits: %s" % name,
         said[:2] == [(0, "")] * 2 and "third wait" in reason(said[2][1]), str(said))
for name, command in {
        "uv run": "uv run wait-file.py --until " + until(600), "uv run with options": "uv run --with x -q python wait-file.py --until " + until(600),
        "xargs": "echo a.exit | xargs -n 1 -I{} python wait-file.py --until %s --all {}" % until(600),
        "an interpreter from outside": '"$PY" tools/wait-file.py --until ' + until(600),
        "a script that the call pipes into a shell": "cat <<'E' | bash\npython wait-file.py --until %s\nE" % until(600)}.items():
    said = waits(command)
    case("WaitProgramTest: refused: %s" % name, "limit is 240 s" in reason(said[1]), str(said))
for name, command in {"bash -n": "bash -n job-hold.sh --seconds 900", "bash -n with flags": "bash -x -n job-hold.sh --seconds 900",
                      "bash -n of the marker": "bash -n tools/wait-marker.sh a.exit 270; ls job-hold.sh", "node --check": "node --check wait-file.py"}.items():
    said = [waits(command, agent="only read " + name) for _ in range(3)]
    case("WaitProgramTest: a check of the syntax is no wait: %s" % name, said == [(0, "")] * 3, str(said))
with ThreadPoolExecutor(6) as pool:
    said = list(pool.map(lambda _: waits(near % until(200), agent="wait burst"), range(6)))
case("WaitProgramTest: of six waits sent in one message two pass", sum(out == "" for _, out in said) == 2, str(said))

# A large context: one wait of 60 s.
main_file = transcript("big", 40000, 150000)
said = [waits(near % until(seconds), agent="big", transcript_path=main_file) for seconds in (150, 50, 50)]
case("WaitProgramTest: over 100k tokens of context 150 s is refused, one wait under 60 s passes and the second is refused",
     "limit is 60 s" in reason(said[0][1]) and said[1] == (0, "") and "second wait" in reason(said[2][1]), str(said))
for name, agent, contexts, tail, passes in (
        ("99k is small", "small", (99000,), 0, True), ("the newest turn counts, not the largest", "compacted", (180000, 40000), 0, True),
        ("a transcript longer than what is read", "longer", (40000,) * 30 + (150000,), 20000, False),
        ("a last result longer than what is read leaves the size unknown", "huge", (150000,), 600000, True)):
    said = waits(near % until(150), agent=agent, transcript_path=transcript(agent, *contexts, tail=tail))
    case("WaitProgramTest: %s" % name, (said == (0, "")) == passes, str(said))
given = os.path.join(TMP, "projects", "s1", "subagents", "agent-big.jsonl")
case("WaitProgramTest: the transcript that the payload names is read",
     "limit is 60 s" in reason(waits(near % until(150), agent="given", agent_transcript_path=given)[1]))
case("WaitProgramTest: a sleep keeps its 60 s whatever the context",
     waits("python go.py; sleep 50", agent="big", transcript_path=main_file) == (0, ""))

# The waits belong to the agent's life, the polls to ten minutes.
aged = {name: os.path.join(STATE, name + ".waits") for name in ("waiter", "unread")}
case("WaitProgramTest: the waits of an agent have a file of their own", all(map(os.path.isfile, aged.values())))
for name, days in (("waiter", 2), ("unread", 9)):
    then = time.time() - days * 86400
    os.makedirs(STATE, exist_ok=True)
    with open(aged[name], "w", encoding="utf-8") as handle:
        handle.write(("%f\n" % then) * 2)
    os.utime(aged[name], (then, then))
run(look, agent="sweeper")
case("WaitProgramTest: two days later the agent has still had its two waits",
     "third wait" in reason(waits(near % until(200), agent="waiter")[1]))
case("WaitProgramTest: the state of an agent that waited nine days ago is gone", not os.path.exists(aged["unread"]))

# PythonSleepTest: the sleeps in Python code that the call itself holds. Only its plain form is read, and node code never.
PY = "python -I - <<'EOF'\nimport os, time\n%s\nEOF"
CLOCK = PY % "t = time.time()\nwhile %s: %s"  # the test, and the body
MODULE = "node --input-type=module -e "
PAUSE = "await new Promise(r => setTimeout(r, %s))"
SLEEPS = {  # the seconds, and the call
    "python -c": (90, 'python -c "import time; time.sleep(90)"'), "python -Ic": (90, "python -Ic 'import time; time.sleep(90)'"),
    "a heredoc": (90, PY % "time.sleep(90)"), "a heredoc and an argument": (90, "python - a.exit <<'EOF'\nimport time\ntime.sleep(90)\nEOF"),
    "a here-string": (90, "python <<< 'import time; time.sleep(90)'"), "several": (81, PY % "time.sleep(40)\nprint(1)\ntime.sleep(40.5)"),
    "a counted loop": (200, PY % "for k in range(20):\n    if os.path.exists('a.exit'): break\n    time.sleep(10)"),
    "a counted loop with no break": (150, PY % "for _ in range(300): time.sleep(0.5)"),
    "a counted loop around a try": (140, PY % "for _ in range(140):\n    time.sleep(1)\n    try:\n        if 'end' in open('a').read(): break\n    except OSError: pass"),
    "a counted loop around work": (100, PY % "for _ in range(5):\n    if os.system('make') == 0: break\n    time.sleep(20)"),
    "two sleeps in a round": (100, PY % "for _ in range(5):\n    time.sleep(10); print(1)\n    time.sleep(10)"),
    "a sleep and a loop": (70, PY % "time.sleep(20)\nfor _ in range(5): time.sleep(10)"),
    "a clock": (150, CLOCK % ("time.time() - t < 150", "time.sleep(5)")), "a clock just over the limit": (61, CLOCK % ("time.time() - t < 60.5", "time.sleep(5)")),
    "a clock and a file": (150, CLOCK % ("time.time() - t < 150 and not os.path.exists('a')", "time.sleep(5)")),
    "a file, a clock and the text of a log": (140, CLOCK % ("not os.path.exists('a') and time.time() - t < 140 and 'end' not in open('b').read()", "time.sleep(5)")),
    "a clock up to its number": (90, CLOCK % ("time.time() - t <= 90", "time.sleep(5)")),
    "a clock that only goes up": (75, PY % "start = time.monotonic()\nwhile time.monotonic() - start < 75: time.sleep(5)"),
    "a clock, a break, a print and two sleeps": (120, CLOCK % ("time.time() - t < 120", "\n    if os.path.exists('a'): break\n    time.sleep(5); print('.', flush=True)\n    time.sleep(5)")),
    "a sleep and a clock": (70, PY % "time.sleep(20)\nt = time.time()\nwhile time.time() - t < 50 and not os.path.exists('a'): time.sleep(5)"),
    "under a long timeout": (400, 'timeout 900 python -c "import time; time.sleep(400)"'),
    "code that the call pipes into python": (90, "cat <<'E' | python -\nimport time\ntime.sleep(90)\nE"),
    "echo into python": (90, "echo 'import time; time.sleep(90)' | python3"),
    "uv run and a heredoc": (90, "uv run python - <<'E'\nimport time\ntime.sleep(90)\nE"),
    "an interpreter from outside": (90, "\"$PY\" - <<'E'\nimport time\ntime.sleep(90)\nE")}
for name, (seconds, command) in SLEEPS.items():
    text = reason(run(command)[1])
    case("PythonSleepTest: refused: %s" % name, "up to %d s of sleep, and the limit is 60 s" % seconds in text, text)
for name, command in {"python -c": SLEEPS["python -c"][1], "a here-string piped in": "@'\nimport time\ntime.sleep(90)\n'@ | python -I -",
                      "a here-string in a variable": "$code = @\"\nimport time\ntime.sleep(90)\n\"@\n$code | & 'C:\\x\\python.exe' -"}.items():
    said = run(command, "PowerShell")
    case("PythonSleepTest: refused in PowerShell: %s" % name, "limit is 60 s" in reason(said[1]), str(said))
LOOK = "fs.existsSync(\"a.exit\")"
for name, command in {
        "a file in the condition": PY % "while not os.path.exists('a.exit'): time.sleep(2)",
        "two files in the condition": PY % "while not (os.path.exists('a') and os.path.exists('b')):\n    time.sleep(1)",
        "a file and a break": PY % "while True:\n    if os.path.isfile('a.exit'):\n        print(1); break\n    time.sleep(2)",
        "pathlib": PY % "from pathlib import Path\nwhile not Path('a').exists():\n    print('.', end='', flush=True)\n    time.sleep(5)",
        "the number of files": PY % "import glob\nwhile len(glob.glob('*.exit')) < 3: time.sleep(5)",
        "the text of a log": PY % "while 'end' not in open('a.log').read(): time.sleep(5)",
        "nothing but sleep": PY % "while True: time.sleep(5)"}.items():
    text = reason(run(command)[1])
    case("PythonSleepTest: refused, a loop with no end that only sleeps and looks: %s" % name, "a loop with a sleep and no bound" in text, text)
TAP = "import subprocess\nfor i in range(%d):\n    subprocess.run(['adb', 'shell', 'input tap 1 1']); time.sleep(8)"
JS_TAP = MODULE + "'import { execSync } from \"child_process\"; for (let i = 0; i < %d; i++) { execSync(\"adb shell input tap 1 1\"); %s }'"
for name, command in {
        "adb in a list": PY % TAP % 10, "adb by its path": PY % (TAP % 10).replace("'adb'", "r'C:\\sdk\\adb.exe'"), "a function named adb": PY % "for i in range(10): adb('tap'); time.sleep(8)",
        "node runs adb": JS_TAP % (10, PAUSE % 8000), "a sleep of the shell beside it": PY % "os.system('adb devices')" + "\nsleep 80",
        "adb from outside": "\"$ADB\" shell input tap 1 1; sleep 80"}.items():
    said = [run(command, agent="phone " + name) for _ in range(3)]
    case("PythonSleepTest: 80 s beside adb pass, and are no poll: %s" % name, said == [(0, "")] * 3, str(said))
case("PythonSleepTest: 128 s beside adb are refused", "limit is 120 s" in reason(run(PY % TAP % 16)[1]))
for name, command in {"a comment": PY % "time.sleep(80)  # adb", "the name of a file": PY % "print(open('adb.log').read())\ntime.sleep(80)"}.items():
    case("PythonSleepTest: a text that only names adb keeps the 60 s: %s" % name, "limit is 60 s" in reason(run(command)[1]))
for name, command in {
        "a short sleep": PY % "time.sleep(20)", "three tries": PY % "for k in range(3):\n    try: print(1); break\n    except OSError: time.sleep(4)",
        "a script file": "python wait.py 900; node wait.js", "a file that is written": "cat > w.py <<'EOF'\nimport time\ntime.sleep(900)\nEOF",
        "a text in the code": PY % "s = open('a.py').read()\nprint(s.replace('time.sleep(5)', 'time.sleep(900)'))  # time.sleep(900)",
        "a number nobody can read": PY % "n = int(open('a').read())\ntime.sleep(n)", "a number that changes": PY % "n = 90\nn /= 9\ntime.sleep(n)",
        "a loop nobody can read is one round": PY % "for p in open('a'):\n    time.sleep(20)",
        "a loop that works until a file is there": PY % "while not os.path.exists('a'):\n    os.system('make a')\n    time.sleep(20)",
        "a try that works": PY % "while True:\n    try: load(open('a')); break\n    except OSError: time.sleep(20)",
        "a loop until a process ends": PY % "import subprocess\np = subprocess.Popen(['make'])\nwhile p.poll() is None: time.sleep(20)",
        "a file and a clock nobody can read": PY % "import datetime\nend = limit()\nwhile not os.path.exists('a') and datetime.datetime.now() < end: time.sleep(5)",
        "a file and a count nobody can read": PY % "n = int(open('n').read()); i = 0\nwhile i < n and not os.path.exists('a'): time.sleep(20); i += 1",
        "the age of a file": PY % "while time.time() - os.path.getmtime('a') < 40: time.sleep(5)",
        "a file and a near deadline": PY % "t = time.time()\nwhile not os.path.exists('a') and time.time() - t < 30: time.sleep(5)",
        "a clock at the limit": CLOCK % ("time.time() - t < 60 and not os.path.exists('a')", "time.sleep(5)"),
        "a timeout around a clock": "timeout 50 " + CLOCK % ("time.time() - t < 150", "time.sleep(5)"),
        "a timeout around a loop with no end": "timeout 50 " + PY % "while not os.path.exists('a'): time.sleep(5)",
        "a counter of few rounds before a far deadline": PY % "end = time.time() + 900; i = 0\nwhile i < 5 and time.time() < end: time.sleep(10); i += 1",
        "a loop that ends the program": PY % "import sys\nwhile True:\n    if stopped: sys.exit(0)\n    time.sleep(20)",
        "a counter of few rounds": PY % "i = 0\nwhile i < 5: time.sleep(10); i += 1",
        "a counter up to a number nobody can read": PY % "n = int(open('a').read()); i = 0\nwhile i < n: time.sleep(20); i += 1",
        "a counter nobody can read": PY % "i = start()\nwhile i < 60: time.sleep(20); i += 1",
        "node: a counter of few rounds before a far deadline": MODULE + "'const end = Date.now() + 900000; for (let i = 0; i < 5 && Date.now() < end; i++) { %s }'" % PAUSE % 10000,
        "node: a counter of few rounds": MODULE + "'let i = 0; while (i < 5) { %s; i++ }'" % PAUSE % 10000,
        "node: a loop that works until a file is there": MODULE + "'while (!%s) { build(); %s }'" % (LOOK, PAUSE % 5000),
        "node: a file and a limit nobody can read": MODULE + "'while (!%s && Date.now() < end) { %s }'" % (LOOK, PAUSE % 5000),
        "a function nobody calls": PY % "def wait():\n    time.sleep(900)\nprint(1)",
        "one of two branches": PY % "if os.path.exists('a'): time.sleep(40)\nelse: time.sleep(35)",
        "a module": "python -m http.client <<'EOF'\ntime.sleep(900)\nEOF", "code that is broken": PY % "time.sleep(900) if",
        "a timeout that ends it": 'timeout 50 python -c "import time; time.sleep(400)"',
        "a job nobody waits on": 'python -c "import time; time.sleep(400)" & echo started',
        "a clock around no sleep": PY % "t = time.time()\nwhile time.time() - t < 900: os.stat('a')",
        "node: a limit on work": MODULE + "'await Promise.race([work(), new Promise((_, no) => setTimeout(no, 90000))])'",
        "node: a text": "node -e \"console.log('%s') // %s\"" % (PAUSE % 90000, PAUSE % 90000),
        "node: a loop nobody can read": MODULE + "'for (const p of list) { %s }'" % PAUSE % 5000,
        "node: a timer that ends the program": "node -e 'setTimeout(() => process.exit(), 90000); go()'"}.items():
    said = run(command)
    case("PythonSleepTest: passes: %s" % name, said == (0, ""), str(said))

# Work that sleeps on its way: jobs side by side, a pause after a failure, a limit, a generator, a counter that nobody can read.
ASYNC = PY % "import asyncio\nasync def hit(i, s=0):\n    get(i)\n    await asyncio.sleep(%d)\nasync def main():\n%s\nasyncio.run(main())"
THREADS = PY % "import threading\nfrom concurrent.futures import ThreadPoolExecutor\ndef hit(i=0):\n    get(i)\n    time.sleep(%d)\n%s"
JOBS = "const nap = ms => new Promise(r => setTimeout(r, ms)); const jobs = []; "
NAP = "await nap(%d)"
for name, command in {
        "gather over a list": ASYNC % (2, "    await asyncio.gather(*[hit(i) for i in range(50)])"),
        "gather over a generator": ASYNC % (2, "    await asyncio.gather(*(hit(i) for i in range(50)))"),
        "tasks in a list": ASYNC % (2, "    ts = [asyncio.create_task(hit(i)) for i in range(50)]\n    for t in ts: await t"),
        "tasks one by one": ASYNC % (2, "    ts = []\n    for i in range(50): ts.append(asyncio.create_task(hit(i)))\n    await asyncio.wait(ts)"),
        "three tasks with a name": ASYNC % (30, "    a = asyncio.create_task(hit(1)); b = asyncio.create_task(hit(2)); c = asyncio.create_task(hit(3))\n    await a; await b; await c"),
        "a group of tasks": ASYNC % (2, "    async with asyncio.TaskGroup() as group:\n        for i in range(50): group.create_task(hit(i))"),
        "sleeps side by side": PY % "import asyncio\nasync def main(): await asyncio.gather(asyncio.sleep(40), asyncio.sleep(40))\nasyncio.run(main())",
        "a sleep imported from asyncio": PY % "import asyncio\nfrom asyncio import sleep\nasync def main(): await asyncio.gather(*[sleep(2) for _ in range(50)])\nasyncio.run(main())",
        "an await inside an await": PY % "import asyncio\nasync def main(): await put(await asyncio.gather(asyncio.sleep(40), asyncio.sleep(30)))\nasyncio.run(main())",
        "a sign of life beside work": ASYNC % (2, "    async def alive():\n        while True: print('.'); await asyncio.sleep(5)\n    t = asyncio.create_task(alive()); await work(); t.cancel()"),
        "threads": THREADS % (2, "ts = [threading.Thread(target=hit, args=(i,)) for i in range(50)]\nfor t in ts: t.start()\nfor t in ts: t.join()"),
        "a pool": THREADS % (2, "with ThreadPoolExecutor(50) as pool: print(list(pool.map(hit, range(50))))"),
        "a thread that ends the program": PY % "import threading\ndef late(): time.sleep(900); os._exit(1)\nthreading.Thread(target=late, daemon=True).start()\nwork()",
        "a loop nobody can read, two sleeps": PY % "for p in open('a'):\n    get(p); time.sleep(40)\n    put(p); time.sleep(40)",
        "a while nobody can read, two sleeps": PY % "while more():\n    get(); time.sleep(40)\n    put(); time.sleep(40)",
        "a loop with no end under a limit": PY % "import asyncio\nasync def there():\n    while not os.path.exists('a'): await asyncio.sleep(2)\nasyncio.run(asyncio.wait_for(there(), 50))",
        "node: a list and a look": MODULE + "'%sfor (const f of [\"a\",\"b\",\"c\"]) { console.log(f, fs.existsSync(f)); %s }'" % (JOBS, NAP % 500),
        "node: the files of a folder": MODULE + "'%sfor (const f of fs.readdirSync(\".\")) { console.log(fs.readFileSync(f).toString()); %s }'" % (JOBS, NAP % 500),
        "node: the keys of a list": MODULE + "'%sfor (const k in files) { console.log(fs.existsSync(files[k])); %s }'" % (JOBS, NAP % 500),
        "node: Promise.all with two maps": MODULE + "'%sawait Promise.all([...a.map(async x => { get(x); %s }), ...b.map(async x => { put(x); %s })])'" % (JOBS, NAP % 40000, NAP % 40000),
        "node: Promise.all over jobs of a loop": MODULE + "'%sfor (let i = 0; i < 50; i++) { jobs.push((async () => { get(i); %s })()); } await Promise.all(jobs)'" % (JOBS, NAP % 2000),
        "node: Promise.all over arrows with no block": MODULE + "'%sfor (let i = 0; i < 50; i++) { jobs.push(run(async () => %s)); } await Promise.all(jobs)'" % (JOBS, NAP % 2000),
        "node: a Promise.all inside another": MODULE + "'%sawait Promise.all([await Promise.all([nap(40000), nap(30000)])])'" % JOBS,
        "node: a function beside a sleep": MODULE + "'%sasync function go() { get(); %s } await Promise.all([go(), nap(30000)])'" % (JOBS, NAP % 40000),
        "node: forEach with an async body": MODULE + "'%sfor (let i = 0; i < 50; i++) { rows[i].forEach(async cell => { get(cell); %s }) }'" % (JOBS, NAP % 2000),
        "node: two forEach": MODULE + "'%sa.forEach(async (x) => { get(x); %s }); b.forEach(async function (x) { get(x); %s })'" % (JOBS, NAP % 40000, NAP % 40000),
        "node: timers nobody awaits": MODULE + "'%sfor (let i = 0; i < 50; i++) { setTimeout(async () => { get(i); %s }, 10); }'" % (JOBS, NAP % 2000),
        "node: a loop nobody can read, two sleeps": MODULE + "'%sfor (const p of list) { get(p); %s; put(p); %s }'" % (JOBS, NAP % 40000, NAP % 40000),
        "node: a while nobody can read, two sleeps": MODULE + "'%swhile (more()) { get(); %s; put(); %s }'" % (JOBS, NAP % 40000, NAP % 40000),
        "node: a loop with no end under a limit": MODULE + "'%sconst there = async () => { while (!%s) %s; }; await Promise.race([there(), nap(50000)]); process.exit()'" % (JOBS, LOOK, NAP % 2000),
        "node: a loop with no end and a timer that ends the program": MODULE + "'%ssetTimeout(() => process.exit(1), 50000); while (!%s) %s;'" % (JOBS, LOOK, NAP % 2000),
        "tries in a function that pauses after a failure": PY % "def get(url):\n    for n in range(2):\n        time.sleep(3.5)\n        try: return load(url)\n        except Exception: time.sleep(20)\nfor url in 'a', 'b', 'c': print(get(url))",
        "a pause under an except": PY % "for _ in range(10):\n    try: work(); break\n    except OSError: time.sleep(10)",
        "a pause under an if": PY % "for page in range(40):\n    r = get(page)\n    if r.status_code == 429: time.sleep(5); r = get(page)\n    save(r)",
        "a pause that a continue skips": PY % "for page in range(40):\n    r = get(page)\n    if r.ok:\n        save(r); continue\n    time.sleep(5)",
        "a process that is ended": PY % "import multiprocessing\ndef slow(): time.sleep(300)\np = multiprocessing.Process(target=slow); p.start(); p.join(2); p.terminate()",
        "a table of functions": PY % "def slow(): time.sleep(90)\ndef fast(): print(1)\n{'slow': slow, 'fast': fast}['fast']()",
        "a thread that shows the progress": PY % "import threading\ndone = False\ndef watch():\n    while not done: print(os.path.getsize('out')); time.sleep(5)\nt = threading.Thread(target=watch); t.start()\nbuild(); done = True; t.join()",
        "wait_for": PY % "import asyncio\nasync def main():\n    try: await asyncio.wait_for(asyncio.sleep(100), timeout=0.1)\n    except asyncio.TimeoutError: print('late')\nasyncio.run(main())",
        "a task that is cancelled": PY % "import asyncio\nasync def main():\n    t = asyncio.create_task(asyncio.sleep(3600)); await asyncio.sleep(0.1); t.cancel()\nasyncio.run(main())",
        "asyncio.timeout": PY % "import asyncio\nasync def main():\n    async with asyncio.timeout(1): await asyncio.sleep(3600)\nasyncio.run(main())",
        "the first of two tasks": PY % "import asyncio\nasync def main(): await asyncio.wait([asyncio.create_task(work()), asyncio.create_task(asyncio.sleep(120))], return_when=asyncio.FIRST_COMPLETED)\nasyncio.run(main())",
        "an alarm": PY % "import signal\nsignal.alarm(2)\ntime.sleep(300)", "an alarm and a loop with no end": PY % "import signal\nsignal.alarm(2)\nwhile True: time.sleep(1)",
        "a timer that ends the program": PY % "import threading\nimport _thread\nthreading.Timer(2, _thread.interrupt_main).start()\ntime.sleep(300)",
        "a clock that ends the program": PY % "import signal\nsignal.setitimer(signal.ITIMER_REAL, 2)\ntime.sleep(300)",
        "a thread that ends a loop": PY % "import threading\ndef late(): time.sleep(5); os._exit(1)\nthreading.Thread(target=late).start()\nwhile True: time.sleep(1)",
        "a clock that a test replaces": PY % "time = Clock()\ntime.sleep(300)",
        "a sleep that a test patches from here on": PY % "from unittest.mock import patch\npatch('time.sleep').start()\ntime.sleep(300)",
        "a sleep that a test replaces": PY % "time.sleep = lambda s: print(s)\nfor _ in range(50): time.sleep(30)",
        "a sleep that a test patches": PY % "from unittest.mock import patch\nwith patch('time.sleep'):\n    for _ in range(50): time.sleep(30)",
        "the first of a generator": PY % "def g():\n    for i in range(1000):\n        yield i\n        time.sleep(1)\nprint(next(g()))",
        "tries of a generator": PY % "def tries():\n    while True:\n        yield 1\n        time.sleep(2)\nfor n in tries():\n    if work(): break",
        "a list of files counted down": PY % "files = os.listdir('.')\nn = len(files)\nwhile n:\n    n -= 1; print(open(files[n]).read()); time.sleep(0.5)",
        "a count down in the test": PY % "while (n := n - 1) and not os.path.exists('a'): time.sleep(5)",
        "a queue of files": PY % "while todo:\n    name, *todo = todo; print(open(name).read()); time.sleep(0.5)",
        "files taken from a list": PY % "while True:\n    print(open(todo.pop()).read()); time.sleep(0.5)",
        "a file read in pieces": PY % "f = open('a')\nwhile True:\n    if not f.read(10): break\n    time.sleep(0.5)",
        "a break under a count": PY % "while True:\n    if tries > 9: break\n    print(os.path.exists('a')); time.sleep(5)",
        "a name that something else moves": PY % "while busy: time.sleep(5)", "a loop that never starts": PY % "while False: time.sleep(5)",
        "node: a function nobody calls": MODULE + "'%sconst slow = async () => { %s }; console.log(1)'" % (JOBS, NAP % 90000),
        "node: a race": MODULE + "'%sconst slow = async () => { %s }; await Promise.race([slow(), nap(100)]); process.exit()'" % (JOBS, NAP % 120000),
        "node: a generator with a counter in its reader": MODULE + "'%sasync function* g() { while (true) { yield %s; %s } } let n = 0; for await (const s of g()) { if (s || ++n > 10) break }'" % (JOBS, LOOK, NAP % 1000),
        "node: a list of files counted down": MODULE + "'%slet n = files.length; while (n--) { console.log(fs.existsSync(files[n])); %s }'" % (JOBS, NAP % 500)}.items():
    said = run(command)
    case("PythonSleepTest: no proof of a wait: %s" % name, said == (0, ""), str(said))
for name, command in {
        "a function": PY % "def wait(): time.sleep(90)\nwait()", "a try": PY % "try: time.sleep(90)\nexcept OSError: pass",
        "a name for the number": PY % "PAUSE = 90\ntime.sleep(PAUSE)", "a loop inside a loop": PY % "for a in range(9):\n    for b in range(9): time.sleep(9)",
        "a list": PY % "for a in 'x', 'y': time.sleep(40)", "a counter": PY % "i = 0\nwhile i < 60: time.sleep(10); i += 1",
        "a clock or a file": CLOCK % ("time.time() - t < 150 or not os.path.exists('a')", "time.sleep(5)"),
        "a clock and one of two files": CLOCK % ("time.time() - t < 150 and (not os.path.exists('a') or not os.path.exists('b'))", "time.sleep(5)"),
        "a clock and a name": CLOCK % ("time.time() - t < 150 and busy and not os.path.exists('a')", "time.sleep(5)"),
        "a clock up to a name": CLOCK % ("time.time() - t < LIMIT and not os.path.exists('a')", "time.sleep(5)"),
        "a clock up to a sum": CLOCK % ("time.time() - t < 60 + 90 and not os.path.exists('a')", "time.sleep(5)"),
        "a clock up to a product": CLOCK % ("time.time() - t < 5 * 60", "time.sleep(5)"), "a clock against an end": CLOCK % ("time.time() < t + 150", "time.sleep(5)"),
        "a clock from a number": CLOCK % ("time.time() - 1700000000 < 1900000000", "time.sleep(5)"),
        "a clock that waits for more than its number": CLOCK % ("time.time() - t > 150", "time.sleep(5)"),
        "two clocks": CLOCK % ("time.time() - t < 150 and time.time() - u < 20", "time.sleep(5)"),
        "two clocks of two kinds": CLOCK % ("time.time() - t < 150 and time.monotonic() - u < 20", "time.sleep(5)"),
        "a clock and one more in the body": CLOCK % ("time.time() - t < 150", "\n    if time.time() - u > 20: break\n    time.sleep(5)"),
        "a clock and a break after a count": CLOCK % ("time.time() - t < 150", "\n    n += 1\n    if n > 3: break\n    time.sleep(5)"),
        "a clock and a break on a name": CLOCK % ("time.time() - t < 150", "\n    if tries > 3: break\n    time.sleep(5)"),
        "a clock with work added": CLOCK % ("spent + time.time() - t < 150", "time.sleep(5)"), "a clock between two numbers": CLOCK % ("time.time() - t < 150 < limit", "time.sleep(5)"),
        "a clock that starts again": CLOCK % ("time.time() - t < 150", "t = time.time(); time.sleep(5)"),
        "a clock and a name set in the test": CLOCK % ("time.time() - t < 150 and (n := len(os.listdir('.'))) < 3", "time.sleep(5)"),
        "a clock and a request": CLOCK % ("time.time() - t < 150", "urllib.request.urlopen('http://localhost:8000'); time.sleep(5)"),
        "a clock and a request in the test": CLOCK % ("time.time() - t < 150 and not answers(os.path.exists('a'))", "time.sleep(5)"),
        "a clock and a program": CLOCK % ("time.time() - t < 150 and not os.path.exists('a')", "subprocess.run(['make']); time.sleep(5)"),
        "a clock and a file that is written": CLOCK % ("time.time() - t < 150", "open('a', 'w').write('1'); time.sleep(5)"),
        "a clock and work when it ends": CLOCK % ("time.time() - t < 150", "time.sleep(5)\nelse: os.system('make')"),
        "a clock in a function": PY % "def wait(t):\n    while time.time() - t < 150: time.sleep(5)\nwait(time.time())",
        "a clock that a test replaces": PY % "time.monotonic = lambda: next(ticks)\nt = 0\nwhile time.monotonic() - t < 150: time.sleep(5)",
        "a clock that a test patches": PY % "from unittest.mock import patch\npatch('time.time', side_effect=range(9)).start()\nt = 0\nwhile time.time() - t < 150: time.sleep(5)",
        "a rising clock that a test patches": PY % "from unittest.mock import patch\npatch('time.monotonic', side_effect=range(9)).start()\nt = 0\nwhile time.monotonic() - t < 150: time.sleep(5)",
        "a loop with no end that works": PY % "while not os.path.exists('a'): os.system('make'); time.sleep(5)",
        "asyncio": PY % "import asyncio\nasyncio.run(asyncio.sleep(90))", "node": MODULE + "'%s'" % PAUSE % 90000}.items():
    said = run(command)
    case("PythonSleepTest: not read: %s" % name, said == (0, ""), str(said))
for name, code in {"broken code": "time.sleep(900) if", "code too deep to read": "time.sleep(" + "-" * 20000 + "1)",
                   "a sum too long to read": "time.sleep(%s)" % "+".join("1" * 20000), "a text for a number": "time.sleep('9')",
                   "a count too large to read": "for _ in range(1%s): time.sleep(0.5)" % ("0" * 400)}.items():
    text = reason(run(PY % code + "\nsleep 90")[1])
    case("PythonSleepTest: %s hides no sleep of the shell beside it" % name, "up to 90 s of sleep" in text, text)
said = [run("sleep 10; ls | xargs -r grep -l end", agent="xargs") for _ in range(3)]
case("PythonSleepTest: a program that xargs starts stays work", said == [(0, "")] * 3, str(said))
code = [run(PY % "print(sum(range(9)))\nopen('a', 'w').close()\ntime.sleep(20)", agent="code") for _ in range(3)]
case("PythonSleepTest: code that works between short sleeps is no poll", code == [(0, "")] * 3, str(code))

# The log, and errors that never block.
with open(LOG, encoding="utf-8") if os.path.isfile(LOG) else open(os.devnull) as handle:
    lines = handle.read().splitlines()
case("each refusal is one line in the log with its agent and its kind",
     any("agent=poller" in line and "poll" in line for line in lines) and len(lines) > 40, str(lines[-1:]))
case("a payload that is no JSON passes", run("", raw=b"{nope") == (0, ""))
case("a payload that is no object passes", run("", raw=b"[1]") == (0, ""))
case("a call with no command passes", run(None) == (0, ""))
case("a command that is no text passes", run(["sleep", "90"]) == (0, ""))
blocked = os.path.join(TMP, "a file")
open(blocked, "w").close()
case("a state folder that cannot be made lets the poll pass",
     [run(look, agent="nostate", env={"GUARD_WAIT_STATE_DIR": blocked}) for _ in range(3)] == [(0, "")] * 3)
case("a log that cannot be written still refuses",
     reason(run("sleep 90", env={"GUARD_WAIT_LOG": os.path.join(blocked, "x.log")})[1]))
for name, command in {"deep brackets": "(" * 3000 + "sleep 90", "an open loop": "for i in $(seq 1 14); do sleep 10",
                      "a lone done": "done; sleep 1", "ten thousand quotes": "'\"" * 5000 + " sleep 1"}.items():
    code, out = run(command)
    case("broken input exits 0: %s" % name, code == 0)
began = time.time()
case("PowerShell with 5000 open brackets is given up in time", run("a {" * 5000 + " sleep 1", "PowerShell")[0] == 0
     and time.time() - began < 6, "%.1f s" % (time.time() - began))
for name, command in (("5000 loops of python", PY % ("while not os.path.exists('a'): time.sleep(0)\n" * 5000)),
                      ("20000 signs of python", PY % ("time.sleep(" + "-" * 20000 + "1)"))):
    began = time.time()
    case("%s are read or given up in time" % name, run(command) == (0, "") and time.time() - began < 3, "%.1f s" % (time.time() - began))
for name, command in (("8000 stops in a pipe", "$a|Stop-Job|" * 8000), ("5000 jobs and stops", "$j=Start-Job {a} -Name b\nGet-Job b*|Stop-Job\n" * 5000)):
    began = time.time()
    case("PowerShell with %s is given up in time" % name, run(command + "Start-Sleep 1", "PowerShell")[0] == 0 and time.time() - began < 3,
         "%.1f s" % (time.time() - began))

# Speed: a call with nothing to read ends before the imports are paid; the hook's own work on a long command.
def loads(command, settings):
    """Whether the hook imported json for a call of a subagent."""
    data = {"agent_id": "speed", "tool_name": "Bash", "tool_input": {"command": command, "description": "Read the already-built index"}}
    p = subprocess.run([sys.executable, "-X", "importtime", HOOK], input=json.dumps(data).encode(), capture_output=True, timeout=30,
                       env=dict(os.environ, GUARD_WAIT_LOG=LOG, GUARD_WAIT_STATE_DIR=STATE, GUARD_WAIT_SETTINGS=settings))
    assert b"import time" in p.stderr and not p.stdout, p
    return b" json\r" in p.stderr or b" json\n" in p.stderr


odd = os.path.join(TMP, "odd.json")
with open(odd, "w", encoding="utf-8") as handle:
    handle.write('{"programs": [{"name": "h[ao]ld.py"}]}')
for name, command, settings, loaded in (
        ("no settings", "git status --short; ls -la src", missing, False), ("settings", "git status --short; ls -la src", SETTINGS, False),
        ("a sleep", "sleep 1", missing, True), ("a wait program with a pattern", "bash job-hold.sh", SETTINGS, True),
        ("a pattern with a set in it", "python hold.py", odd, True), ("a read with a limit", "read -t 5 x", missing, True)):
    case("the call is %s: %s" % ("read" if loaded else "let through before the imports", name), loads(command, settings) == loaded)
if os.path.isfile(HOOK):
    spec = importlib.util.spec_from_file_location("guard_wait", HOOK)
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    long = "cat > a.py <<'E'\n" + "x = 'sleep 600'\n" * 400 + "E\n" + "grep -c 'sleep 9' a.log; " * 200 + "sleep 2"
    started = time.perf_counter()
    guard.judge(long, "Bash")
    took = (time.perf_counter() - started) * 1000
    case("a command of %d characters is read in under 50 ms" % len(long), took < 50, "%.0f ms" % took)

shutil.rmtree(TMP, ignore_errors=True)
print("%d of %d passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
