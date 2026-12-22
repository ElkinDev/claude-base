"""Pins for owner-asked.py: a seeded evidence root and memory folder in a temp dir, the script run as a session
runs it (a subprocess with OWNER_ASKED_ROOT and OWNER_ASKED_MEMORY), one case per rule the docstring states.

    python scripts/tests/test-owner-asked.py                        # against scripts/owner-asked.py
    OWNER_ASKED_PY=<path> python scripts/tests/test-owner-asked.py  # against a staged copy or a mutant
"""
import datetime as _dt
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.environ.get("OWNER_ASKED_PY") or os.path.join(HERE, "..", "owner-asked.py")
SCRUBBED = ("OWNER_ASKED_ROOT", "OWNER_ASKED_MEMORY", "OWNER_ASKED_KINDS", "EVIDENCE_ROOT", "CLAUDE_CONFIG_DIR",
            "CLAUDE_RULINGS_FILE", "CLAUDE_LANDINGS_FILE", "OWNER_ASKED_STOP", "OWNER_ASKED_SUFFIXES",
            "OWNER_ASKED_ENDINGS")

RULINGS = (
    "# register\n"
    "- 2026-01-10 10:0x [owner] Owner 10:0x: the app ships English only for now.\n"
    "2026-01-22 17:5x [owner] Owner 17:5x: the app has two résumé templates and the café menu is per country. (analyst pane 17:5x)\n"
    "- 2026-01-08 14:2x [decision] Owner '1' on the analyst agent model: model-large-5.\n"
    "2026-01-22 18:0x [analyst] The effort of the lanes read medium; the owner asked to fix the effort.\n"
    "2026-01-21 10:0x [decision] train landed 20d3215c9 cleanly.\n"
    "2026-01-21 11:0x [decision] palette cafe12 kept for the widget.\n"
    "2026-01-12 09:0x [owner] Owner 09:0x on repo-guard: the security ruleset and code scanning on both repositories.\n"
    "2026-01-20 09:0x [decision] Dependency security alerts read weekly.\n"
)
DECISIONS = (
    "# Owner decisions and asks, 2026-01-02\n\n"
    "- 62 RULED (2026-01-10 17:22). Owner, verbatim: that only works in one region, the app serves many more regions.\n"
    "- 11:0x Store upload: owner chose the service account, DECIDED.\n"
    "- 12:0x long answer: " + "word " * 60 + "FINAL.\n"
)
REPORTS = (
    "# Owner reports ledger\n\n| id | reported | words | lane | landed | validation | status |\n|---|---|---|---|---|---|---|\n"
    "| R-35 | 2026-01-17 14:3x | the image check failed on the test phone | none | none | none | OPEN |\n"
    "| R-59 | 2026-01-17 14:3x | trial premium, window 2026-01-18 to 2099-01-18 | none | none | none | OPEN |\n"
)
LANDINGS = (
    "# Landings\n\n## 2026-01-16\n\n"
    "- 13:3x Owner ratified voice D1 A, D2 A (typeInstead → TypingPane). Owner: 'go on'.\n"
    "- 14:00 landed lane voice D3 on main.\n"
)
MEMORY = ("---\nname: autonomy-frontmatter\nmodified: 2026-01-18T10:00:00Z\n---\n\n"
          "Owner rule: never write money alone, the autonomy doctrine.\n"
          "**How to apply (until 2026-01-30):** keep the calendar rule per country.\n"
          "2026-01-05 owner said keep the widget tiny.\n"
          "**Update 2026-01-06 11:0x:** owner chose the blue theme.\n")
MEMORY_STALE_FIELD = ("---\nname: build-daemons\nmodified: 2026-01-10T10:00:00Z\n---\n\n"
                      "The owner saw RAM at 70 percent and asked for a daemon cap.\n")


MEMORY_FACT = ("---\nname: single-owner\nmodified: 2026-01-25T10:00:00Z\n---\n\n"
               "Owner verbatim: this is not a company or a business, it is only me.\n")


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in SCRUBBED}
    env.update(extra)
    return env


def run(root, mem, *args, **kw):
    env = clean_env(OWNER_ASKED_ROOT=root, OWNER_ASKED_MEMORY=mem, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", **kw)
    r = subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True, text=True, encoding="utf-8",
                       env=env, timeout=60)
    return r.returncode, r.stdout


def run_env(env, *args, cwd=None):
    r = subprocess.run([sys.executable, os.path.abspath(SCRIPT)] + list(args), capture_output=True, text=True,
                       encoding="utf-8", env=dict(env, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"), cwd=cwd, timeout=60)
    return r.returncode, r.stdout, r.stderr


def run_console(root, mem, *args):
    """As a console runs it: no PYTHONIOENCODING, no PYTHONUTF8, stdout a pipe in the console's codepage."""
    env = clean_env(OWNER_ASKED_ROOT=root, OWNER_ASKED_MEMORY=mem)
    env.pop("PYTHONIOENCODING", None)
    env.pop("PYTHONUTF8", None)
    r = subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True, env=env, timeout=60)
    return r.returncode, r.stdout


def stamp(day):
    return _dt.datetime.strptime(day + " 12:00", "%Y-%m-%d %H:%M").timestamp()


def main():
    tmp = tempfile.mkdtemp(prefix="owner-asked-pin-")
    results = []
    try:
        root, mem = os.path.join(tmp, "ev"), os.path.join(tmp, "mem")
        os.makedirs(os.path.join(root, "drafts"))
        os.makedirs(os.path.join(root, "ledger"))
        os.makedirs(mem)
        seeds = {os.path.join(root, "rulings.md"): RULINGS,
                 os.path.join(root, "drafts", "owner-decisions-2026-01-02.md"): DECISIONS,
                 os.path.join(root, "ledger", "owner-reports.md"): REPORTS,
                 os.path.join(root, "landings.md"): LANDINGS,
                 os.path.join(mem, "autonomy.md"): MEMORY,
                 os.path.join(mem, "build-daemons.md"): MEMORY_STALE_FIELD,
                 os.path.join(mem, "single-owner.md"): MEMORY_FACT}
        for path, text in seeds.items():
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        # A memory file is dated by the later of its modified field and its mtime, so the fixtures carry set
        # mtimes: autonomy older than its field (the field wins), build-daemons newer (the mtime wins).
        os.utime(os.path.join(mem, "autonomy.md"), (stamp("2026-01-10"), stamp("2026-01-10")))
        os.utime(os.path.join(mem, "build-daemons.md"), (stamp("2026-01-19"), stamp("2026-01-19")))
        os.utime(os.path.join(mem, "single-owner.md"), (stamp("2026-01-25"), stamp("2026-01-25")))

        def check(name, fn):
            try:
                ok = bool(fn())
            except Exception as e:
                ok = False
                name += " (%s: %s)" % (type(e).__name__, str(e)[:80])
            results.append(ok)
            print(("OK   " if ok else "FAIL ") + name)

        def row_sh_shape():
            rc, out = run(root, mem, "cafe", "menu")
            return rc == 0 and "rulings.md:3:" in out and out.startswith("2026-01-22")
        check("a row.sh row (no leading dash) is found; cafe finds the accented word", row_sh_shape)

        def accent_other_way():
            rc, out = run(root, mem, "résumé")
            return rc == 0 and "rulings.md:3:" in out
        check("an accented query finds the row", accent_other_way)

        def miss():
            rc, out = run(root, mem, "templates", "portuguese")
            return rc == 1 and "question is new" in out
        check("every word must match; a miss exits 1", miss)

        def since():
            rc_all, out_all = run(root, mem, "ships", "English")
            rc_new, _ = run(root, mem, "ships", "English", "--since", "2026-01-15")
            return rc_all == 0 and "rulings.md:2:" in out_all and rc_new == 1
        check("--since drops older lines", since)

        def kinds():
            rc_dec, out_dec = run(root, mem, "model-large-5")
            rc_def, _ = run(root, mem, "effort", "medium")
            rc_all, out_all = run(root, mem, "effort", "medium", "--all-rows")
            return (rc_dec == 0 and "rulings.md:4:" in out_dec and rc_def == 1
                    and rc_all == 0 and "rulings.md:5:" in out_all)
        check("[decision] rows by default, [analyst] only with --all-rows", kinds)

        def kinds_env():
            rc_an, out_an = run(root, mem, "effort", "medium", OWNER_ASKED_KINDS="analyst")
            rc_dec, _ = run(root, mem, "model-large-5", OWNER_ASKED_KINDS="analyst")
            return rc_an == 0 and "rulings.md:5:" in out_an and rc_dec == 1
        check("OWNER_ASKED_KINDS replaces the default kinds", kinds_env)

        def decisions_inline_date():
            rc, out = run(root, mem, "regions", "--since", "2026-01-05")
            return rc == 0 and out.startswith("2026-01-10 drafts/owner-decisions-2026-01-02.md:3:")
        check("a decisions line is dated by its latest inline date, not the file name", decisions_inline_date)

        def decisions_name_fallback():
            rc, out = run(root, mem, "service", "account")
            return rc == 0 and out.startswith("2026-01-02 drafts/owner-decisions-2026-01-02.md:4:")
        check("a decisions line with no date takes the file name's", decisions_name_fallback)

        def owner_reports():
            rc, out = run(root, mem, "image", "check")
            return rc == 0 and out.startswith("2026-01-17 ledger/owner-reports.md:")
        check("owner reports are a source", owner_reports)

        def report_header_skipped():
            rc, _ = run(root, mem, "reported", "validation")
            return rc == 1
        check("the reports table header and separator are not rows", report_header_skipped)

        def landings():
            rc, out = run(root, mem, "voice", "D1")
            rc_non, _ = run(root, mem, "landed", "lane", "D3")
            return rc == 0 and out.startswith("2026-01-16 landings.md:5:") and rc_non == 1
        check("landings: owner lines only, dated by the date above them", landings)

        def memory():
            rc, out = run(root, mem, "money", "alone")
            rc_fm, _ = run(root, mem, "frontmatter")
            return rc == 0 and out.startswith("2026-01-18 memory/autonomy.md:6:") and rc_fm == 1
        check("memory: body dated by modified, frontmatter not searched", memory)

        def newest_first():
            rc, out = run(root, mem, "app", "--all-rows")
            days = [ln[:10] for ln in out.splitlines() if ln[:2] == "20"]
            return rc == 0 and len(days) >= 3 and days == sorted(days, reverse=True)
        check("hits print newest first", newest_first)

        def console_codepage():
            rc, out = run_console(root, mem, "typeInstead")
            return rc == 0 and b"landings.md:5:" in out and "→".encode("utf-8") in out
        check("a non-ASCII line prints whatever the console codepage, exit 0", console_codepage)

        def memory_head_date():
            rc, out = run(root, mem, "calendar", "rule")
            return rc == 0 and out.startswith("2026-01-18 memory/autonomy.md:")
        check("a memory date past the head of the line does not date it", memory_head_date)

        def cut():
            rc, out = run(root, mem, "long", "answer")
            line = out.splitlines()[0]
            text = line.split(": ", 1)[1]
            return rc == 0 and text.endswith(" [cut]") and len(text) == 320
        check("a long line is cut at 320 characters with the marker", cut)

        def hash_not_a_hit():
            rc, _ = run(root, mem, "d3", "cleanly")
            rc2, out2 = run(root, mem, "landed", "cleanly")
            return rc == 1 and rc2 == 0 and "rulings.md:6:" in out2
        check("a word found only inside a commit hash is not a hit", hash_not_a_hit)

        def mtime_beats_stale_field():
            rc, out = run(root, mem, "daemon", "cap", "--since", "2026-01-15")
            return rc == 0 and out.startswith("2026-01-19 memory/build-daemons.md:")
        check("a memory file edited after its modified field is dated by its mtime", mtime_beats_stale_field)

        def head_date_wins():
            rc, out = run(root, mem, "widget", "tiny")
            return rc == 0 and out.startswith("2026-01-05 memory/autonomy.md:")
        check("a memory line that opens with a date takes that date", head_date_wins)

        def short_hex_searchable():
            rc, out = run(root, mem, "cafe12")
            return rc == 0 and "rulings.md:7:" in out
        check("a run of six hex characters is still searchable", short_hex_searchable)

        def blank_word():
            rc, _ = run(root, mem, " ")
            return rc == 2
        check("a blank word is a usage error, never every line", blank_word)

        def future_date_ignored():
            rc, out = run(root, mem, "trial", "window")
            return rc == 0 and out.startswith("2026-01-18 ledger/owner-reports.md:")
        check("a date later than today does not date a line", future_date_ignored)

        def head_date_after_bold():
            rc, out = run(root, mem, "blue", "theme")
            return rc == 0 and out.startswith("2026-01-06 memory/autonomy.md:")
        check("a date that opens a line after bold marks and a word dates it", head_date_after_bold)

        def evidence_root_fallback():
            rc, out, _ = run_env(clean_env(EVIDENCE_ROOT=root, OWNER_ASKED_MEMORY=mem), "cafe", "menu")
            return rc == 0 and "rulings.md:3:" in out
        check("with no OWNER_ASKED_ROOT the evidence root is EVIDENCE_ROOT", evidence_root_fallback)

        def default_memory_folder():
            cfg, work = os.path.join(tmp, "cfg"), os.path.join(tmp, "work dir")
            os.makedirs(work)
            folder = os.path.join(cfg, "projects", re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(work)), "memory")
            os.makedirs(folder)
            shutil.copy(os.path.join(mem, "autonomy.md"), folder)
            rc, out, _ = run_env(clean_env(OWNER_ASKED_ROOT=root, CLAUDE_CONFIG_DIR=cfg), "money", "alone", cwd=work)
            return rc == 0 and "memory/autonomy.md:6:" in out
        check("the default memory folder is <config dir>/projects/<working directory, dashed>/memory",
              default_memory_folder)

        def register_and_landings_vars():
            moved = os.path.join(tmp, "moved")
            os.makedirs(moved)
            shutil.copy(os.path.join(root, "rulings.md"), os.path.join(moved, "register.md"))
            shutil.copy(os.path.join(root, "landings.md"), os.path.join(moved, "moves.md"))
            env = clean_env(OWNER_ASKED_ROOT=os.path.join(tmp, "none"), OWNER_ASKED_MEMORY=mem,
                            CLAUDE_RULINGS_FILE=os.path.join(moved, "register.md"),
                            CLAUDE_LANDINGS_FILE=os.path.join(moved, "moves.md"))
            rc, out, _ = run_env(env, "cafe", "menu")
            rc2, out2, _ = run_env(env, "voice", "D1")
            return rc == 0 and "register.md:3:" in out and rc2 == 0 and "moves.md:5:" in out2
        check("CLAUDE_RULINGS_FILE and CLAUDE_LANDINGS_FILE move the register and the landings", register_and_landings_vars)

        def missing_sources():
            empty = os.path.join(tmp, "empty")
            os.makedirs(empty)
            rc, out, err = run_env(clean_env(OWNER_ASKED_ROOT=empty, OWNER_ASKED_MEMORY=os.path.join(tmp, "none")),
                                   "anything")
            return rc == 1 and "question is new" in out and "Traceback" not in err
        check("a root and a memory folder with no sources are a clean miss, never a crash", missing_sources)

        def reader_closes_early():
            big = os.path.join(tmp, "big")
            os.makedirs(os.path.join(big, "drafts"))
            with open(os.path.join(big, "drafts", "owner-decisions-2026-01-20.md"), "w", encoding="utf-8") as f:
                for i in range(3000):
                    f.write("- %04d bulkword owner line padded to make the output larger than a pipe buffer.\n" % i)
            env = clean_env(OWNER_ASKED_ROOT=big, OWNER_ASKED_MEMORY=mem)
            proc = subprocess.Popen([sys.executable, SCRIPT, "bulkword", "--max", "3000"], stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=env)
            proc.stdout.readline()
            proc.stdout.readline()
            proc.stdout.close()
            err = proc.stderr.read()
            rc = proc.wait(timeout=60)
            return rc == 0 and err.strip() == b""
        check("a reader that closes early (| head) is exit 0 with no traceback", reader_closes_early)

        def many_words_half():
            rc, out = run(root, mem, "repo-guard", "seguridad", "github", "security", "ruleset")
            return rc == 0 and out.startswith("2026-01-12 rulings.md:8: [3/5]") and "rulings.md:9" not in out
        check("three or more words: a line carrying half of them, rounded up, is a hit with its count",
              many_words_half)

        def more_words_first():
            rc, out = run(root, mem, "repo-guard", "security", "ruleset", "dependency")
            lines = out.splitlines()
            return (rc == 0 and len(lines) == 2 and lines[0].startswith("2026-01-12 rulings.md:8: [3/4]")
                    and lines[1].startswith("2026-01-20 rulings.md:9: [2/4]"))
        check("a line carrying more words prints before a newer one carrying fewer", more_words_first)

        def three_words_two_hit():
            rc, out = run(root, mem, "repo-guard", "security", "zebra")
            return rc == 0 and out.startswith("2026-01-12 rulings.md:8: [2/3]") and "rulings.md:9" not in out
        check("exactly three words: a line carrying two of them is a hit with its count", three_words_two_hit)

        def under_half_misses():
            rc, out = run(root, mem, "security", "quantum", "zebra")
            return rc == 1 and "question is new" in out
        check("three or more words: a line under half of them is no hit", under_half_misses)

        def repeated_word_counts_once():
            rc, out = run(root, mem, "ruleset", "ruleset", "zebra")
            return rc == 1 and "question is new" in out
        check("a repeated word counts once: two distinct words keep the all-words rule", repeated_word_counts_once)

        def bad_since():
            rc, _ = run(root, mem, "x", "--since", "22-01-2026")
            return rc == 2
        check("a malformed --since is a usage error", bad_since)

        def bad_max():
            return run(root, mem, "x", "--max", "0")[0] == 2 and run(root, mem, "x", "--max", "-1")[0] == 2
        check("--max under 1 is a usage error, never an empty or clipped list", bad_max)

        def near_on_a_miss():
            # a search that carries several questions misses a one-line answer (1 of 6 words) and used to call the
            # question new; a miss now prints the lines that carry a rare word, so the answer is seen
            rc, out = run(root, mem, "tiktok", "payments", "company", "mascot", "invoice", "profit")
            lines = out.splitlines()
            return (rc == 1 and "question is new" in lines[0] and len(lines) >= 2
                    and lines[1].startswith("near 2026-01-25 memory/single-owner.md:") and "[company]" in lines[1])
        check("a miss prints near lines carrying a rare word", near_on_a_miss)

        def near_world(name, rows):
            r, m = os.path.join(tmp, name + "-ev"), os.path.join(tmp, name + "-mem")
            os.makedirs(os.path.join(r, "drafts"))
            os.makedirs(m)
            with open(os.path.join(r, "drafts", "owner-decisions-2026-01-20.md"), "w", encoding="utf-8") as f:
                f.write(chr(10).join(rows) + chr(10))
            return r, m

        def near_order(r, m, *words):
            rc, out = run(r, m, *words)
            return rc, [ln.split(".md:")[1].split(":")[0] for ln in out.splitlines() if ln.startswith("near ")]

        # each rule of the order gets a case where it alone decides it against the rule it replaced
        def near_count_beats_rarity():
            # line 1 holds one df-1 word (sum 1.0) and is the newest; lines 2 to 4 hold two df-3 words (sum 0.67):
            # by the sum or by the date line 1 would lead, by the count of rare words it comes last
            r, m = near_world("ncount", ["- 2026-01-20 solotok said once", "- 2026-01-01 twoatok twobtok first",
                                         "- 2026-01-02 twoatok twobtok second", "- 2026-01-03 twoatok twobtok third"])
            rc, order = near_order(r, m, "solotok", "twoatok", "twobtok", "qqa", "qqb", "qqc")
            return rc == 1 and order == ["4", "3", "2", "1"]
        check("near lines: the most rare words first, ahead of a rarer single word", near_count_beats_rarity)

        def near_count_is_of_rare_words():
            # lines 2 and 3 carry a df-2 word and a word in 32 partial lines, which is not rare and is not counted:
            # line 1 (one df-1 word, the oldest) leads; counting every carried word would put 2 and 3 first
            r, m = near_world("ncommon", ["- 2026-01-01 solotok said once", "- 2026-01-20 pairtok bigtok first",
                                          "- 2026-01-19 pairtok bigtok second"] +
                              ["- 2026-01-10 bigtok filler %s" % chr(97 + i % 26) * (1 + i // 26) for i in range(30)])
            rc, order = near_order(r, m, "solotok", "pairtok", "bigtok", "qqa", "qqb", "qqc")
            return rc == 1 and order == ["1", "2", "3"]
        check("near lines: the count is of rare words only, a common word adds nothing", near_count_is_of_rare_words)

        def near_rarity_then_date_then_cap():
            # one rare word each: the df-1 line is the oldest and leads; the df-2 pair, then the df-4 lines, newest
            # first; seven candidates, five print
            r, m = near_world("nrare", ["- 2026-01-01 raretok once", "- 2026-01-10 midtok first",
                                        "- 2026-01-11 midtok second"] +
                              ["- 2026-01-1%d plaintok row" % d for d in (2, 3, 4, 5)])
            rc, order = near_order(r, m, "raretok", "midtok", "plaintok", "qqa", "qqb", "qqc")
            return rc == 1 and order == ["1", "3", "2", "7", "6"]
        check("near lines: then the rarer, then the newest; five at most", near_rarity_then_date_then_cap)

        def near_threshold_is_25():
            # a word in 25 partial lines is rare and prints, a word in 26 is not and prints nothing
            r, m = near_world("nedge", ["- 2026-01-01 edgetok row %s" % chr(97 + i) for i in range(25)] +
                              ["- 2026-01-02 overtok row %s" % chr(97 + i) for i in range(26)])
            rc1, o1 = near_order(r, m, "edgetok", "qqa", "qqb")
            rc2, o2 = near_order(r, m, "overtok", "qqa", "qqb")
            return rc1 == 1 and len(o1) == 5 and rc2 == 1 and o2 == []
        check("near lines: a word in 25 lines is rare, in 26 it is not", near_threshold_is_25)

        def no_near_on_a_hit():
            rc, out = run(root, mem, "repo-guard", "security", "zebra")
            return rc == 0 and "near " not in out
        check("a search with a hit prints no near lines", no_near_on_a_hit)

        def stop_words_left_out():
            # row 8 carries "on", "the" and "ruleset": counted, that is 3 of 4 and a hit; left out, two words remain
            # and a line must carry both
            rc, out = run(root, mem, "on", "the", "ruleset", "zebra")
            rc2, out2 = run(root, mem, "The", "ruleset")
            said = "(left out of the search, no topic: %s; searched: %s)\n"
            return (rc == 1 and out.startswith(said % ("on the", "ruleset zebra")) and rc2 == 0
                    and out2.startswith(said % ("the", "ruleset") + "2026-01-12 rulings.md:8: "))
        check("stop words are left out of the count and named on the first line", stop_words_left_out)

        def only_stop_words():
            rc, out = run(root, mem, "the")
            return rc == 0 and "left out" not in out and "rulings.md:8:" in out
        check("a query of stop words alone keeps them", only_stop_words)

        def hit_lines(r, m, *words, **kw):
            rc, out = run(r, m, *words, **kw)
            return rc, [ln.split(".md:")[1].split(":")[0] for ln in out.splitlines() if ln[:2] == "20"]

        words_world = near_world("stems", [
            "- 2026-01-01 the gallery image stays", "- 2026-01-02 imagination and reimaged rows",
            "- 2026-01-03 two aliases kept", "- 2026-01-04 a user can use it", "- 2026-01-05 the sm-app build",
            "- 2026-01-06 landscape only", "- 2026-01-07 imaging row", "- 2026-01-08 imaged row",
            "- 2026-01-09 imager row", "- 2026-01-10 imagers row", "- 2026-01-11 imagings row"])

        def inflections_meet():
            return hit_lines(*words_world, "images") == (0, ["11", "10", "9", "8", "7", "1"])
        check("an inflected word finds the other forms of its stem, never inside a longer word", inflections_meet)

        def typed_as_is_is_a_substring():
            return (hit_lines(*words_world, "imag") == (0, ["11", "10", "9", "8", "7", "2", "1"])
                    and hit_lines(*words_world, "land", "landing") == (0, ["6"]))
        check("a word typed as its own stem still matches inside a longer word", typed_as_is_is_a_substring)

        def an_s_that_is_no_plural():
            return hit_lines(*words_world, "alias") == (0, ["3"])
        check("a word that ends in s and is no plural still finds its own plural", an_s_that_is_no_plural)

        def short_words_and_ids_whole():
            return hit_lines(*words_world, "uses") == (1, []) and hit_lines(*words_world, "sm-apps") == (1, [])
        check("a stem under four letters and an id with a dash are searched as written", short_words_and_ids_whole)

        def typed_form_breaks_ties():
            r, m = near_world("typed", ["- 2026-01-01 the gates closed", "- 2026-01-05 one gate closed",
                                        "- 2026-01-03 all gates closed"])
            return hit_lines(r, m, "gates") == (0, ["3", "1", "2"]) and hit_lines(r, m, "gate") == (0, ["2", "3", "1"])
        check("among lines with the same count the typed form leads, then the newest", typed_form_breaks_ties)

        def rare_lines(out):
            lines = out.splitlines()
            head = "fewer words, rarest first (each carries half of the query's weight or more):"
            return lines[lines.index(head) + 1:] if head in lines else []

        def rare_under_the_hits():
            # ten lines carry the two common words and are the hits; line 1 carries only the rare one, line 2 only a
            # common one, which is under half of the query's weight
            r, m = near_world("under", ["- 2026-01-01 quokka said once", "- 2026-01-02 story alone"] +
                              ["- 2026-01-1%d story post row" % (i % 10) for i in range(10)])
            rc, out = run(r, m, "story", "post", "quokka")
            hits = out.split("fewer words")[0].splitlines()
            return (rc == 0 and len(hits) == 10 and all(" [2/3] " in ln for ln in hits) and rare_lines(out) ==
                    ["rare 2026-01-01 drafts/owner-decisions-2026-01-20.md:1: [quokka] - 2026-01-01 quokka said once"])
        check("under the hits, a line with fewer words but half of the query's weight is printed as rare",
              rare_under_the_hits)

        def rare_five_at_most():
            r, m = near_world("fiverare", ["- 2026-01-0%d quokka row" % d for d in range(1, 8)] +
                              ["- 2026-01-10 story post row %d" % i for i in range(40)])
            rc, out = run(r, m, "story", "post", "quokka", "--max", "2")
            return (rc == 0 and "... 38 more" in out
                    and [ln.split(".md:")[1].split(":")[0] for ln in rare_lines(out)] == ["7", "6", "5", "4", "3"])
        check("rare lines: five at most, newest first at the same weight, whatever --max says", rare_five_at_most)

        def typed_rare_form_weighs_by_itself():
            # the stem is on 30 lines and would weigh under half; the typed form is on line 1 alone
            r, m = near_world("formw", ["- 2026-01-01 it was glowing"] +
                              ["- 2026-01-02 glow row %d" % i for i in range(29)] +
                              ["- 2026-01-10 story post row %d" % i for i in range(30)])
            rc, out = run(r, m, "story", "post", "glowing")
            return rc == 0 and [ln.split(".md:")[1].split(":")[0] for ln in rare_lines(out)] == ["1"]
        check("rare lines: a typed form weighs by its own count, not its stem's", typed_rare_form_weighs_by_itself)

        def no_rare_for_two_words():
            r, m = near_world("tworare", ["- 2026-01-01 quokka said once", "- 2026-01-02 story quokka"] +
                              ["- 2026-01-03 story row %d" % i for i in range(10)])
            rc, out = run(r, m, "story", "quokka")
            return rc == 0 and len(out.splitlines()) == 1
        check("with one or two words no rare lines follow", no_rare_for_two_words)

        def another_language():
            r, m = near_world("lang", ["- 2026-01-01 vous parlez du menu", "- 2026-01-02 ils parlaient du menu",
                                       "- 2026-01-03 la langue parl\u00e9e ici", "- 2026-01-04 one image"])
            lang = {"OWNER_ASKED_STOP": "les, nous", "OWNER_ASKED_SUFFIXES": "ons,aient,",
                    "OWNER_ASKED_ENDINGS": "ez,\u00e9e"}
            rc, out = run(r, m, "les", "parlons", **lang)
            return (hit_lines(r, m, "parlons") == (1, []) and hit_lines(r, m, "parlons", **lang) == (0, ["3", "2", "1"])
                    and rc == 0 and out.startswith("(left out of the search, no topic: les; searched: parl)")
                    and hit_lines(r, m, "the", "images", **lang) == (0, ["4"]))
        check("OWNER_ASKED_STOP, _SUFFIXES and _ENDINGS add another language to the English lists", another_language)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d of %d OK (%s)" % (sum(results), len(results), SCRIPT))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
