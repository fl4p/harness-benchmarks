"""Shorten long Bash output to its head, tail and error-like middle lines.

Offline candidate filter for replay only. Output at or under the limit is
returned unchanged. Longer output keeps whole lines from the start and end,
then spends part of the limit on middle lines that match the error patterns
used by the preflight features, each with its original line number. Gaps are
replaced by one marker line each. Unused error budget goes back to the head and
tail. The plain variant (salient=0) keeps head and tail only, so the two can be
compared at the same limit. Lines are split on "\\n" only, so a progress bar's
bare "\\r" does not shift the numbers. Middle lines longer than MAX_LINE are
shown clipped and still count as kept.
"""

import re
import shlex

from preflight_features import _ERROR_PATTERNS

LIMIT = 6000
SALIENT = 1500
CONTEXT = 1
MAX_LINE = 300

# Leading words that only inspect files or the repository.
INSPECT = frozenset(
    "rg grep egrep fgrep sed awk cat head tail nl ls find fd wc less more tree cut"
    " cd echo printf pwd stat file diff sort uniq true".split()
)
GIT_INSPECT = frozenset("show diff log grep status blame ls-files rev-parse".split())
# Shell keywords and wrappers whose next word is the real command.
_TRANSPARENT = frozenset("do then else elif if while until ! time env timeout xargs".split())
_ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
_DURATION = re.compile(r"^\d+(?:\.\d+)?[smhd]?$")
_SEPARATORS = set(";&|\n()")
_LINES = re.compile(r"[^\n]*\n|[^\n]+$")


def split_lines(body):
    """Split on newline only, keeping line endings."""
    return _LINES.findall(body)


def is_error_line(line):
    return any(p.search(line) for p in _ERROR_PATTERNS)


def command_kind(command):
    """Return "inspect", "run" or "unknown". Never executes the command."""
    if not isinstance(command, str) or "<<" in command:
        return "unknown"
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|\n()<>")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    leaders = []
    start = True  # next word is a command name
    skip = False  # next word is a redirect target or option argument
    target = False  # that redirect target is a file being written
    git = loop = writes = False
    current = None
    try:
        for token in lexer:
            if token and set(token) <= _SEPARATORS | set("<>"):
                if "<" in token or ">" in token:
                    # "2>&1" lexes as "2", ">&", "1": the target is a descriptor.
                    skip = True
                    target = token in (">", ">>", "&>", "&>>", ">|")
                    continue
                start, git, loop, skip = True, False, False, False
                continue
            if skip:
                writes |= target and token != "/dev/null"
                skip = target = False
                continue
            if loop:
                continue  # for NAME in WORDS
            if git:
                if token in ("-C", "-c"):
                    skip = True
                elif not token.startswith("-"):
                    leaders.append(("git", token))
                    git = False
                continue
            if start:
                if token == "for":
                    loop = True
                    continue
                if (
                    _ASSIGN.match(token)
                    or token in _TRANSPARENT
                    or token in ("done", "fi")
                    or _DURATION.match(token)
                    or (token.startswith("-") and current in ("timeout", "xargs"))
                ):
                    if token in ("timeout", "xargs"):
                        current = token
                    continue
                current = None
                if token == "git":
                    git = True
                else:
                    leaders.append((token, None))
                start = False
                continue
            if leaders and leaders[-1][0] in ("sed", "find") and (
                token in ("-exec", "-execdir", "--in-place")
                or (leaders[-1][0] == "sed" and re.match(r"^-[a-zA-Z]*i", token))
            ):
                writes = True
    except ValueError:
        return "unknown"
    if not leaders:
        return "unknown"
    if writes:
        return "run"
    for word, sub in leaders:
        if word == "git":
            if sub not in GIT_INSPECT:
                return "run"
        elif word.rsplit("/", 1)[-1] not in INSPECT:
            return "run"
    return "inspect"


def _clip(line):
    text = line.rstrip("\n")
    return text if len(text) <= MAX_LINE else text[:MAX_LINE] + " …"


def _ends(lines, budget):
    """Return (head_count, tail_count) of whole lines within budget each."""
    head = used = 0
    while head < len(lines) and used + len(lines[head]) <= budget:
        used += len(lines[head])
        head += 1
    tail = used = 0
    while (
        tail < len(lines) - head
        and used + len(lines[len(lines) - 1 - tail]) <= budget
    ):
        used += len(lines[len(lines) - 1 - tail])
        tail += 1
    return head, tail


def _by_characters(body, lines, limit):
    """Fallback for output whose first or last line alone exceeds half the limit."""
    half = limit // 2
    omitted = len(body) - 2 * half
    kept, pos = set(), 0
    for i, line in enumerate(lines):
        end = pos + len(line)
        if end <= half or pos >= len(body) - half:
            kept.add(i)
        pos = end
    text = body[:half] + f"\n[… {omitted} characters omitted …]\n" + body[-half:]
    return text, kept


def compact(body, limit=LIMIT, salient=SALIENT, context=CONTEXT):
    """Return (text, kept_line_indices). salient=0 gives plain head and tail."""
    if len(body) <= limit:
        return body, None
    lines = split_lines(body)
    head, tail = _ends(lines, limit // 2)
    if head == 0 or tail == 0:
        return _by_characters(body, lines, limit)
    head, tail = _ends(lines, (limit - salient) // 2)
    middle = range(head, len(lines) - tail)
    chosen, used = [], 0
    if salient:
        for i in middle:
            if not is_error_line(lines[i]):
                continue
            group = [
                j
                for j in range(max(head, i - context), min(middle.stop, i + context + 1))
                if not chosen or j > chosen[-1]
            ]
            # Line text, number prefix and newline, plus one gap marker.
            cost = sum(len(_clip(lines[j])) + len(str(j + 1)) + 3 for j in group)
            cost += 0 if chosen and group and group[0] == chosen[-1] + 1 else 20
            if used + cost > salient:
                break
            chosen.extend(group)
            used += cost
    if used < salient:
        # Give the unused error budget back to the head and tail, so both
        # variants send about the same amount when the middle has few errors.
        head, tail = _ends(lines, (limit - used) // 2)
        if chosen:
            head = min(head, chosen[0])
            tail = min(tail, len(lines) - 1 - chosen[-1])
        middle = range(head, len(lines) - tail)
    out = lines[:head]
    errors = sum(is_error_line(lines[i]) for i in middle)
    shown = sum(is_error_line(lines[i]) for i in chosen)
    note = f"[… lines {head + 1}–{middle.stop} omitted"
    if salient:
        note += f"; {shown} of {errors} error-like lines kept below with line numbers"
    out.append(note + " …]\n")
    previous = None
    for i in chosen:
        if previous is not None and i != previous + 1:
            out.append(f"[… {i - previous - 1} lines …]\n")
        out.append(f"{i + 1}: {_clip(lines[i])}\n")
        previous = i
    if previous is not None and previous < middle.stop - 1:
        out.append(f"[… {middle.stop - previous - 1} lines …]\n")
    out.extend(lines[middle.stop :])
    kept = set(range(head)) | set(chosen) | set(range(middle.stop, len(lines)))
    return "".join(out), kept
