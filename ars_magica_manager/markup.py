"""Markup helpers shared by the UI and the pure-logic modules.

User text goes into the app's [tag]...[/] markup in many places (list rows,
details panels, confirm messages), which the desktop draws; these keep it safe
and let descriptions use inline emphasis.
"""

from __future__ import annotations

import re
from collections.abc import Sequence


class EmptyNote(str):
    """A list row's label that stands in for rows while there are none
    ("No clauses yet."), as opposed to a heading or a line of data that
    can't be chosen. A section with an empty sentence (actions.EMPTY_WORDS)
    shows that in its place, and the note where it has none."""

    __slots__ = ()


def fit(text: str, width: int) -> str:
    """`text` on one line, cut to `width` with an ellipsis if it's longer and
    padded to `width` if it's shorter -- one fixed-width table column."""
    text = text.replace("\n", " ")
    if len(text) > width:
        text = text[: width - 1] + "…"
    return text.ljust(width)


def plural(count: float, noun: str) -> str:
    """ "1 pound", "3 pounds", "2.5 points": `count` and `noun`, an s added
    unless it is one. A float is written to at most two places, without
    trailing noughts or a ".0", and never in exponent form; one that
    rounds to nothing is "0", never "-0"."""
    number = (
        f"{count:.2f}".rstrip("0").rstrip(".")
        if isinstance(count, float)
        else str(count)
    )
    if number == "-0":
        number = "0"
    return f"{number} {noun}{'' if number == '1' else 's'}"


def and_list(names: list[str]) -> str:
    """ "A", "A and B", "A, B and C"."""
    if len(names) < 3:
        return " and ".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def minutes_text(minutes: float) -> str:
    """ "12 hours", "1 hour 12 minutes", "45 minutes", "under a minute"."""
    whole = round(minutes)
    if whole < 1:
        return "under a minute"
    hours, left = divmod(whole, 60)
    parts = [plural(hours, "hour")] if hours else []
    if left:
        parts.append(plural(left, "minute"))
    return " ".join(parts)


def ordinal(number: int) -> str:
    """ "1st", "12th", "23rd": `number` with its English suffix."""
    if number % 100 in (11, 12, 13):
        return f"{number}th"
    return f"{number}{ {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th') }"


#: First words whose sound, not their first letter, picks the article: a
#: vowel said as "you" or "won" takes "a", a silent h takes "an". A short
#: list of the words the app shows, not a rule of English sounds.
_SAYS_A = frozenset(
    {
        "one",
        "one-eyed",
        "once",
        "unicorn",
        "uniform",
        "union",
        "unique",
        "unit",
        "university",
        "usurer",
        "use",
        "usual",
        "european",
        "ewe",
    }
)
_SAYS_AN = frozenset({"hour", "honour", "honourable", "honor", "honest", "heir"})

#: Kinds with no plural, or named in the plural: added without an article
#: ("Add Raw Vis").
UNCOUNTED = frozenset({"Livestock", "Magus's Tokens", "Raw Vis", "Vis"})


def a_or_an(word: str) -> str:
    """ "a Magic", "an Infernal", "a Unicorn", "an Hour": `word` after the
    article its first letter asks for (a vowel takes "an"), save the few
    first words said otherwise (_SAYS_A, _SAYS_AN)."""
    first = word.split(" ", 1)[0].lower()
    vowel = first[:1] in "aeiou" if first else False
    an = first in _SAYS_AN or (vowel and first not in _SAYS_A)
    return f"{'an' if an else 'a'} {word}"


def _counted(kind: str) -> str:
    """`kind` after its article, or alone when it has no plural."""
    return kind if kind in UNCOUNTED else a_or_an(kind)


def add_title(kind: str) -> str:
    """ "Add a Clause", "Add an Armor", "Add Raw Vis": the title of the
    form that adds one `kind` to a list."""
    return f"Add {_counted(kind)}"


def cant_add_title(kind: str) -> str:
    """ "Can't add a Work": the title of a refused Add, naming what it
    couldn't add (the reason goes below it)."""
    return f"Can't add {_counted(kind)}"


#: Last words whose plural isn't an s added: a short list of the kinds the
#: app shows, not a rule of English.
_PLURALS = {
    "Magus": "Magi",
    "Stigma": "Stigmata",
    "Craftsperson": "Craftspeople",
    "Armor": "Armor",
}


def _plural_word(word: str) -> str:
    if word in _PLURALS:
        return _PLURALS[word]
    if word.endswith("y") and word[-2:-1] not in tuple("aeiou"):
        return word[:-1] + "ies"
    if word.endswith(("s", "x", "ch", "sh")):
        return word + "es"
    return word + "s"


def plural_kind(kind: str) -> str:
    """ "Clauses", "Debts of Gratitude", "Virtues or Flaws", "Raw Vis":
    a `kind` counted in the plural, as an empty section names its rows.
    The head noun takes the plural ("Debt" of "Debt of Gratitude"), both
    sides of an "or", and a kind with no plural (UNCOUNTED) stays."""
    if kind in UNCOUNTED:
        return kind
    if " or " in kind:
        return " or ".join(plural_kind(side) for side in kind.split(" or "))
    head, of, rest = kind.partition(" of ")
    words = head.split(" ")
    words[-1] = _plural_word(words[-1])
    return " ".join(words) + (of + rest if of else "")


def aligned(rows: Sequence[tuple[str, object]]) -> str:
    """`label: value` lines with the values lined up in one column. The
    labels are in the theme's $label colour, so the values stand out."""
    width = max(len(label) for label, _ in rows)
    return "\n".join(
        f"[$label]{label + ':':<{width + 1}}[/] {value}" for label, value in rows
    )


def inherited(text: str) -> str:
    """Markup for a value that's derived or inherited (from the saga, a Boon...) and
    isn't edited where it's shown: italic, in the $label colour, so it reads apart from
    both labels and edited values. `text` must already be escaped."""
    return f"[i $label]{text}[/]"


#: Marks a problem: something is wrong.
PROBLEM_GLYPH = "✘"
#: Marks a to-do: something still to do or worth noticing -- the manicule,
#: the pointing hand scribes drew in a margin.
TODO_GLYPH = "☞"


def problem(text: str) -> str:
    """Markup for a message saying something is wrong: led by ✘, in the theme's error
    colour, so it stands out by shape as well as colour. `text` must already be escaped.
    A number coloured by whether it's in range (a deficit, "5 of 4") stays a plain
    coloured value instead."""
    return f"[$text-error]{PROBLEM_GLYPH} {text}[/]"


def todo(text: str) -> str:
    """Markup for a message about something still to do or worth noticing
    (a point to allocate, nothing planned, a file to be replaced): led by
    ☞, in the theme's warning colour. `text` must already be
    escaped."""
    return f"[$text-warning]{TODO_GLYPH} {text}[/]"


def escape(text: str) -> str:
    """Make user text safe to embed in the app's markup: every opening
    bracket is escaped, so a capitalised word in brackets like "[Tower]"
    isn't swallowed as a tag."""
    return text.replace("[", "\\[")


#: One markup tag, opening or closing ([b], [/], [i $label]), not an
#: escaped bracket: whether it closes, and what it sets.
TAG = re.compile(r"(?<!\\)\[(/?)([^\[\]\n]*)\]")


def plain(text: str) -> str:
    """`text` without its markup, its escaped brackets restored: for a list
    row, paper, or what the admin command prints."""
    return TAG.sub("", text).replace("\\[", "[")


_EMPHASIS_OPEN = {"*": "[i]", "**": "[b]", "~~": "[s]"}
_EMPHASIS_CLOSE = {"*": "[/i]", "**": "[/b]", "~~": "[/s]"}

#: The glyph a bulleted line is drawn with; the desktop hangs a wrapped
#: line's continuation under the words after it.
BULLET = "•"

#: A bulleted line as written ("- ", "* " or "+ ", perhaps indented).
_BULLET_LINE = re.compile(r"^([ \t]*)[-*+][ \t]+(?=\S)")
#: A numbered line as written ("1. " or "1) ", perhaps indented).
_NUMBERED_LINE = re.compile(r"^([ \t]*)(\d{1,3})[.)][ \t]+(?=\S)")
#: A list line as markdown_text draws it, for the desktop's hanging indent.
LIST_LINE = re.compile(rf"^([ \t]*)({BULLET}|\d{{1,3}}\.) ")


def markdown_text(text: str) -> str:
    """Turn user-written text with a little Markdown into the app's safe
    markup: `**bold**`, `*italic*`, `***both***` and `~~struck through~~`
    (nesting works), and lines starting `- ` (or `* `, `+ `) as bullets
    and `1. ` (or `1) `) as numbered items; all other text is escaped, so
    brackets can't be read as markup.

    An emphasis marker only opens when the character after it isn't
    whitespace and only closes when the character before it isn't, so
    "5 * 3" stays literal; unmatched markers and runs of four or more
    asterisks stay literal too; `\\*` and `\\~` are literal. Emphasis never
    spans a blank line or runs from one list item into the next, so a
    stray `*` can't italicise half the page. Deliberately small: no
    headings, tables or links."""
    parts = re.split(r"(\n[ \t]*\n)", text)  # paragraphs, keeping the separators
    return "".join(
        part if index % 2 else _paragraph(part) for index, part in enumerate(parts)
    )


def _paragraph(text: str) -> str:
    """One paragraph. Each list item (with any lines run on from it) is its
    own run of emphasis, as are the plain lines before the first."""
    runs: list[tuple[str, list[str]]] = []  # (list marker drawn, lines)
    for line in text.split("\n"):
        bullet = _BULLET_LINE.match(line)
        numbered = None if bullet else _NUMBERED_LINE.match(line)
        if bullet:
            runs.append((f"{bullet.group(1)}{BULLET} ", [line[bullet.end() :]]))
        elif numbered:
            marker = f"{numbered.group(1)}{numbered.group(2)}. "
            runs.append((marker, [line[numbered.end() :]]))
        elif runs:
            runs[-1][1].append(line)
        else:
            runs.append(("", [line]))
    return "\n".join(marker + _emphasis("\n".join(lines)) for marker, lines in runs)


#: A piece of a run of text: escaped text, or a run of one marker
#: character as (the character, its length, can open, can close).
_Piece = str | tuple[str, int, bool, bool]


def _emphasis(text: str) -> str:
    return _pair(_pieces(text))


def _pieces(text: str) -> list[_Piece]:
    """Pass 1: `text` split into escaped text pieces and marker runs."""
    pieces: list[_Piece] = []
    buffer: list[str] = []
    i = 0
    while i < len(text):
        char = text[i]
        if char == "\\" and i + 1 < len(text) and text[i + 1] in "*~\\":
            buffer.append(text[i + 1])  # an escaped marker (or backslash)
            i += 2
        elif char in "*~":
            j = i
            while j < len(text) and text[j] == char:
                j += 1
            if buffer:
                pieces.append(escape("".join(buffer)))
                buffer = []
            before = text[i - 1] if i else ""
            after = text[j] if j < len(text) else ""
            pieces.append(
                (
                    char,
                    j - i,
                    bool(after) and not after.isspace(),
                    bool(before) and not before.isspace(),
                )
            )
            i = j
        else:
            buffer.append(char)
            i += 1
    if buffer:
        pieces.append(escape("".join(buffer)))
    return pieces


def _pair(pieces: list[_Piece]) -> str:
    """Pass 2: pair up openers and closers. Every marker starts out literal
    and is only rewritten into a tag once it finds its partner."""
    output: list[str] = []
    stack: list[tuple[str, int]] = []  # (marker, slot in `output`)

    def handle(marker: str, can_open: bool, can_close: bool) -> None:
        slot = len(output)
        output.append(marker)  # literal unless paired below
        if can_close and stack and stack[-1][0] == marker:
            _, open_slot = stack.pop()
            output[open_slot] = _EMPHASIS_OPEN[marker]
            output[slot] = _EMPHASIS_CLOSE[marker]
        elif can_open:
            stack.append((marker, slot))

    for piece in pieces:
        if isinstance(piece, str):
            output.append(piece)
            continue
        char, length, can_open, can_close = piece
        if char == "~":
            if length == 2:
                handle("~~", can_open, can_close)
            else:
                output.append("~" * length)
        elif length == 1:
            handle("*", can_open, can_close)
        elif length == 2:
            handle("**", can_open, can_close)
        elif length == 3:
            # ***x***: bold outside italic when opening, italic closes first.
            closing = can_close and bool(stack)
            for marker in ("*", "**") if closing else ("**", "*"):
                handle(marker, can_open, can_close)
        else:
            output.append("*" * length)
    return "".join(output)
