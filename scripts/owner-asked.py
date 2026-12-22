"""owner-asked.py: before any question to the owner, search what the owner already answered.

    python owner-asked.py <word> [<word> ...] [--since YYYY-MM-DD] [--max N] [--all-rows]

Finds the lines that carry the words, case and accent insensitive; a word also matches inside a longer one, so
"resume" finds "resumes" and "cafe" finds "café"; an inflected word is the exception, see Inflections. Stop words
("the", "of") are left out and named on the first line, unless the query has nothing else. With one or two different
words (a repeated word counts once) a line must carry every one. With three or more it must carry at least half of
them, rounded up, and each hit prints how many it carries ([3/6]), best first: a session searches a topic in two
languages in one call, and a register row is often in one language while the owner's words are in another, so a line
carrying every word is rare and an answered question looks new. Five sources, each optional (a source that is not on
disk is skipped):
  - rulings.md under the evidence root, the register: the rows of the kinds that carry owner answers, [owner],
    [decision], [product] and [design] by default (--all-rows: every row). Both row shapes count,
    "- YYYY-MM-DD HH:MM [kind]" written by hand and "YYYY-MM-DD HH:MM [kind]" as scripts/row.sh writes it; the
    minutes may be written as "x" ("10:0x");
  - every drafts/owner-decisions-*.md, one line per question with its state and the owner's answer. They are
    append logs, so a line is dated by the latest date written in it, and by the file name only when it has none;
  - ledger/owner-reports.md, the owner reports ledger (docs/ADOPTION.md, the reports_file of the state sheet): its
    table rows whose first cell is an id such as R-12, dated the same way;
  - the lines of landings.md that name the owner (ratifications, delegations), dated by their own date or the
    last date above them;
  - the memory folder of the project, where standing rules live, often verbatim: frontmatter skipped, a line dated
    by a date that opens it (within its first 22 characters after list and bold marks), else by the later of
    the file's modified field and its mtime.
A word found only inside a commit hash (a run of seven or more characters from 0-9 and a-f) is not a hit, so a
bare number of seven digits or more, such as an eight-digit date, cannot be searched: write the date with dashes.
A date later than today never dates a line (a line that names a future deadline would otherwise sort first in
every search). Output is UTF-8 whatever the console's codepage.

Inflections. An English ending (-ing, -ed, -es, -s) is cut from a word made of letters alone when four or more stay,
and the stem is matched from a word start to a word end, alone or with one of those endings or -e, -er, -ers, -ings:
"images" finds "image" and "imaging", never "imagination". The word as typed takes the same endings, so "alias" still finds
"aliases". A word with nothing to cut, a shorter one and an id or a path are searched as written, inside longer words
too.

Under the hits, at most five lines marked "rare" carry fewer words than a hit needs but half of the query's weight or
more, when three or more words were given. A word weighs log(lines found / lines carrying it), and in a line that has
it as typed, by the lines that have it as typed. So an answer that carries only the one rare word of the question is
seen, and the hits keep their order.

Search one question at a time: a search that carries five questions needs half of all their words on one line and
misses a one-question answer. On a miss, up to five near lines follow, the lines that carry a rare word (one carried by
at most 25 lines of the searched window, --since included), the lines carrying more rare words first, then the rarer,
then the newest, each printed as 'near <date> <source>:<line>: [<rare words>] <text>'; read them before asking.

When the owner writes in another language than the register, search the topic in both, and add that language's stop
words and endings with the variables below. Prints one line per hit, the most words carried first, then the most
carried as typed, then newest first: date, source:line, the count of words carried when three or more different words
were given, the line cut to 320 characters. Exit 0 on a hit, 1 on none, 2 on a usage error. A hit that answers the
question is applied and cited instead of asking; a question still asked cites this command and what it printed.

Serves quality (fewer questions the owner already answered) and token reduction (each repeat costs an owner turn
and a session turn).

Environment:
  OWNER_ASKED_ROOT    the evidence root; default EVIDENCE_ROOT, else the working directory
  OWNER_ASKED_MEMORY  the memory folder; default <config dir>/projects/<working directory with every character
                      that is not a letter or a digit replaced by a dash>/memory, the config dir being
                      CLAUDE_CONFIG_DIR or ~/.claude
  OWNER_ASKED_KINDS   the register kinds searched without --all-rows, comma separated;
                      default owner,decision,product,design
  OWNER_ASKED_STOP, OWNER_ASKED_SUFFIXES, OWNER_ASKED_ENDINGS   words and endings of another language, comma
                      separated, added to the English lists: stop words, suffixes cut from a query word (each is an
                      ending too), and endings a stem may take
  CLAUDE_RULINGS_FILE, CLAUDE_LANDINGS_FILE   the register and the landings file when they do not sit at the
                      evidence root, the same variables the state sheet and the board read
"""
import argparse
import datetime
import glob
import math
import os
import re
import sys
import unicodedata


def default_memory():
    config = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(config, "projects", re.sub(r"[^A-Za-z0-9]", "-", os.getcwd()), "memory")


ROOT = os.environ.get("OWNER_ASKED_ROOT") or os.environ.get("EVIDENCE_ROOT") or os.getcwd()
MEMORY = os.environ.get("OWNER_ASKED_MEMORY") or default_memory()
OWNER_KINDS = tuple(k.strip() for k in (os.environ.get("OWNER_ASKED_KINDS") or "owner,decision,product,design")
                    .split(",") if k.strip())
DATE = re.compile(r"(20\d\d-\d\d-\d\d)")
ROW = re.compile(r"^(?:- )?(20\d\d-\d\d-\d\d) [0-9x]{2}:[0-9x]{2} \[([A-Za-z0-9_-]+)\]")
REPORT_ROW = re.compile(r"^\|\s*[A-Za-z]+-\d+\s*\|")
CUT = 320
RARE_MAX = 5  # lines printed under the hits that carry fewer words but half of the query's weight
STEM_MIN = 4  # a suffix is cut only while this many letters stay, so "uses" and "red" are searched whole
NEAR, RARE = 5, 25  # on a miss: near lines printed, and a word carried by at most RARE lines is rare
HEAD = 22  # a memory line takes its own date only when the date opens it ("Superseded 2026-01-05 ...")
HEX = re.compile(r"\b[0-9a-f]{7,40}\b")  # commit hashes: a word found only inside one is not a hit


def fold(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def listed(variable):
    """The folded entries of a comma separated environment variable."""
    return tuple(e for e in (fold(v.strip()) for v in (os.environ.get(variable) or "").split(",")) if e)


# Query words that carry no topic. A word is matched inside longer words, so "he" is found in "the" and "when" and
# would count toward the half on almost every line.
STOP = frozenset(("a", "the", "of", "to", "and", "or", "in", "on", "is", "it", "an", "for", "his", "he", "my")
                 + listed("OWNER_ASKED_STOP"))
# The longest first, so "-es" is tried before "-s". The "e" ending is there because "-es", "-ed" and "-ing" cut
# "images", "imaged" and "imaging" to "imag".
SUFFIXES = tuple(sorted(("ing", "ed", "es", "s") + listed("OWNER_ASKED_SUFFIXES"), key=len, reverse=True))
ENDINGS = SUFFIXES + ("e", "er", "ers", "ings") + listed("OWNER_ASKED_ENDINGS")


def stem(word):
    """The folded word less the longest suffix that leaves STEM_MIN letters; a name, a path or an id is kept whole."""
    if word.isalpha():
        for suffix in SUFFIXES:
            if word.endswith(suffix) and len(word) - len(suffix) >= STEM_MIN:
                return word[: -len(suffix)]
    return word


def query_words(raw):
    """({stem: the folded forms typed}, [stop words left out]) of a query, in its order. A query made only of stop
    words keeps them, so a deliberate search for one still runs."""
    folded = [fold(w) for w in raw if w.strip()]
    kept = [w for w in folded if w not in STOP]
    dropped = list(dict.fromkeys(w for w in folded if w in STOP)) if kept else []
    typed = {}
    for w in kept or folded:
        typed.setdefault(stem(w), set()).add(w)
    return typed, dropped


def whole(forms, endings=()):
    """A compiled pattern for any of the forms as a whole word, each with at most one of the endings."""
    return re.compile(r"(?<![a-z0-9])(?:%s)(?:%s)?(?![a-z0-9])" % tuple(
        "|".join(re.escape(e) for e in some) for some in (sorted(forms), endings)))


def lines_of(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return []


def latest_date(text):
    """The latest date written in the line that is not in the future."""
    today = datetime.date.today().isoformat()
    found = [d for d in DATE.findall(text) if d <= today]
    return max(found) if found else ""


def file_date(path, text_lines):
    """The later of the frontmatter's modified field and the file's mtime: a modified field is often older than
    the last edit, which would date a fresh rule into the past."""
    mtime = datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()
    for ln in text_lines[:12]:
        m = re.match(r"\s*modified:\s*(20\d\d-\d\d-\d\d)", ln)
        if m:
            return max(m.group(1), mtime)
    return mtime


def body_start(text_lines):
    """Index of the first line after a leading '---' frontmatter block, 0 when there is none."""
    if text_lines and text_lines[0].strip() == "---":
        for i in range(1, len(text_lines)):
            if text_lines[i].strip() == "---":
                return i + 1
    return 0


def candidates(all_rows):
    """Yield (date, source, line number, text) for every searchable line."""
    rulings = os.environ.get("CLAUDE_RULINGS_FILE") or os.path.join(ROOT, "rulings.md")
    for i, ln in enumerate(lines_of(rulings), 1):
        m = ROW.match(ln)
        if m and (all_rows or m.group(2) in OWNER_KINDS):
            yield m.group(1), os.path.basename(rulings), i, ln
    for path in sorted(glob.glob(os.path.join(ROOT, "drafts", "owner-decisions-*.md"))):
        m = DATE.search(os.path.basename(path))
        named = m.group(1) if m else ""
        for i, ln in enumerate(lines_of(path), 1):
            if ln.strip():
                yield latest_date(ln) or named, "drafts/" + os.path.basename(path), i, ln
    for i, ln in enumerate(lines_of(os.path.join(ROOT, "ledger", "owner-reports.md")), 1):
        if REPORT_ROW.match(ln):
            yield latest_date(ln), "ledger/owner-reports.md", i, ln
    carry = ""
    landings = os.environ.get("CLAUDE_LANDINGS_FILE") or os.path.join(ROOT, "landings.md")
    for i, ln in enumerate(lines_of(landings), 1):
        own = latest_date(ln)
        carry = own or carry
        if re.search(r"\bowner\b", ln, re.I):
            yield own or carry, os.path.basename(landings), i, ln
    for path in sorted(glob.glob(os.path.join(MEMORY, "*.md"))):
        text = lines_of(path)
        fdate = file_date(path, text)
        for i in range(body_start(text), len(text)):
            ln = text[i]
            if ln.strip():
                m = DATE.search(ln.lstrip(" *#-")[:HEAD])
                yield (m.group(1) if m else fdate), "memory/" + os.path.basename(path), i + 1, ln


def near_lines(partial):
    """On a miss, the lines that carry a rare word (in at most RARE partial lines): the most rare words first, then
    the higher sum of 1/df, then the newest (a search that carries several questions matches few words of any one
    line, and a miss there would call an answered question new)."""
    df = {}
    for carried, *_ in partial:
        for w in carried:
            df[w] = df.get(w, 0) + 1
    scored = []
    for carried, day, src, n, text in partial:
        rare = [w for w in carried if df[w] <= RARE]
        if rare:
            scored.append((len(rare), sum(1.0 / df[w] for w in rare), day, src, n, rare, text))
    scored.sort(key=lambda t: (t[0], t[1], t[2]), reverse=True)  # more rare words, then rarer, then newer
    return [(rare, day, src, n, text) for _, _, day, src, n, rare, text in scored[:NEAR]]


def main(argv):
    # A console in a legacy codepage cannot encode arrows or accents: an encode error there would print no hit
    # and exit 1, the "question is new" code.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", nargs="+", help="one or two different words: every one in the line; three or more: "
                                             "at least half (a repeated word counts once)")
    ap.add_argument("--since", help="only lines dated on or after YYYY-MM-DD")
    ap.add_argument("--max", type=int, default=25, help="hits printed, most words first, then newest (default 25)")
    ap.add_argument("--all-rows", action="store_true", help="every register row, not only the owner-answer kinds")
    a = ap.parse_args(argv)
    if a.since and not re.fullmatch(r"20\d\d-\d\d-\d\d", a.since):
        ap.error("--since takes YYYY-MM-DD")
    if a.max < 1:
        ap.error("--max takes a whole number of 1 or more")
    typed, dropped = query_words(a.words)
    words = list(typed)  # a repeated word counts once
    if not words:
        ap.error("give at least one word that is not blank")
    need = len(words) if len(words) <= 2 else (len(words) + 1) // 2
    # A stem nobody typed is matched by its endings, and the line that has a typed form as a whole word is told apart:
    # the form weighs by its own count and breaks ties. A word typed as its own stem is matched as a substring.
    stems = {w: whole({w} | typed[w], ENDINGS) for w in words if w not in typed[w]}
    forms = {w: {f: whole({f}) for f in typed[w]} for w in stems}
    found, df = [], {}  # df: the lines that carry each word, and each typed form of a stem, as (word, form)
    for day, src, n, text in candidates(a.all_rows):
        if a.since and day and day < a.since:
            continue
        folded = HEX.sub(" ", fold(text))
        carried = [w for w in words if (stems[w].search(folded) if w in stems else w in folded)]
        if carried:
            as_typed = [(w, f) for w in carried if w in stems for f in typed[w] if forms[w][f].search(folded)]
            found.append((carried, as_typed, day or "", src, n, text))
            for key in carried + as_typed:
                df[key] = df.get(key, 0) + 1
    weight = {key: math.log((len(found) + 1) / count) for key, count in df.items()}
    half = sum(weight[w] for w in words if w in weight) / 2
    hits, partial, rare = [], [], []
    for carried, as_typed, day, src, n, text in found:
        k = len(carried)
        flat = re.sub(r"\s+", " ", text).strip()
        if k >= need:
            exact = sum(1 for w in carried if w not in stems or any(w == of for of, _ in as_typed))
            hits.append((k, exact, day, src, n, flat))
            continue
        partial.append((carried, day, src, n, text))
        carries = sum(max([weight[w]] + [weight[key] for key in as_typed if key[0] == w]) for w in carried)
        if len(words) > 2 and carries >= half:
            rare.append((round(carries, 6), day, src, n, carried, flat))
    hits.sort(reverse=True)
    rare.sort(key=lambda r: r[:4], reverse=True)
    try:
        if dropped:
            print("(left out of the search, no topic: %s; searched: %s)" % (" ".join(dropped), " ".join(words)))
        for k, _, day, src, n, text in hits[: a.max]:
            cut = text if len(text) <= CUT else text[: CUT - 6] + " [cut]"
            count = " [%d/%d]" % (k, len(words)) if len(words) > 2 else ""
            print("%s %s:%d:%s %s" % (day or "----------", src, n, count, cut))
        if len(hits) > a.max:
            print("... %d more; narrow with another word or --since" % (len(hits) - a.max))
        if hits and rare:
            print("fewer words, rarest first (each carries half of the query's weight or more):")
            for _, day, src, n, carried, text in rare[:RARE_MAX]:
                cut = text if len(text) <= CUT else text[: CUT - 6] + " [cut]"
                print("rare %s %s:%d: [%s] %s" % (day or "----------", src, n, ",".join(carried), cut))
    except OSError:  # a reader that stops early (| head): BrokenPipeError, or EINVAL on Windows; not a failed search
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # so the exit flush cannot raise again
        except OSError:
            pass
        return 0 if hits else 1
    if not hits:
        near = near_lines(partial)
        print("no hit for %s in the register, the decisions files, the owner reports, the landings or the memory;"
              " the question is new%s" % (" ".join(a.words), "; read the near lines below before asking" if near else ""))
        for rare, day, src, n, text in near:
            text = " ".join(text.split())
            cut = text if len(text) <= CUT else text[: CUT - 6] + " [cut]"
            print("near %s %s:%d: [%s] %s" % (day or "----------", src, n, ",".join(rare), cut))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
