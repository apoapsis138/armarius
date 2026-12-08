"""Check a pull request's description: the template's headings, each filled
in, and wording that describes the change rather than who made it.

    uv run python tools/check_pr_body.py [BODY.md]   (stdin when no file)

Exits 1 and prints one line per problem:

- a missing heading of `.github/pull_request_template.md`, or a section left
  empty (write "None" or "n/a" where it doesn't apply); a section's text
  may sit under a subheading of its own;
- Evidence without a bullet starting `**Before:**` whose `**After:**` is
  on the same line or the next one;
- Merge Danger without a `**Door:**` line saying one-way or two-way, then
  a `**Blast Radius:**` line of one word, each a paragraph of its own with
  a paragraph of detail after it (both sections may open with None or
  n/a instead; code blocks are left out);
- one of the template's own placeholders left in, such as "<one word>";
- first-person narration (I, I'm, I've, I'd, I'll, me, my; not "I/O", nor
  "Me", Mentem's abbreviation);
- an attribution line (one starting Co-Authored-By: or "Generated with"),
  even inside code;
- a gendered pronoun, as tests/test_neutral_pronouns.py finds them in
  screen text, but for Herbam written as an Art ("(He)", "He 15");
- a term listed in the BLOCKED_TERMS environment variable (comma
  separated), outside code;
- a name listed in the BLOCKED_NAMES environment variable (comma
  separated), anywhere.

A blocked term or name is matched as a whole word or phrase, ignoring
case, and the problem gives its place in its list, never the word itself:
the lists are kept as repository secrets.

Code spans and blocks are left out of the wording checks; quoted text (a
`>` line or a "double-quoted" span, such as a book's words) is left out of
the first-person and pronoun checks. HTML comments are left out of every
check but the attribution and name ones.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path

#: The template's headings, in order. A container heading holds only
#: subheadings, so it may have no text of its own.
REQUIRED_HEADINGS: tuple[str, ...] = (
    "Summary",
    "Evidence",
    "Merge Danger",
    "Armarius",
    "Story",
    "Pattern",
    "Rules",
    "Help",
    "Changelog",
    "Checks",
)
CONTAINERS = frozenset({"Armarius"})

#: The same words tests/test_neutral_pronouns.py looks for in screen text.
PRONOUN = re.compile(r"\b(he|him|his|she|her|hers|himself|herself)\b", re.IGNORECASE)

# "I" but not "I/O"; "me" and "my" but not "Me", Mentem's abbreviation.
_FIRST_PERSON = re.compile(
    r"(?<![\w'’])I(?:['’](?:m|ve|d|ll))?(?![\w'’/])|\b(?:me|my|My)\b"
)
_ATTRIBUTION = re.compile(r"^\W*(?:co-authored-by:|generated with\b)", re.IGNORECASE)
#: Herbam's abbreviation, written as an Art is: "(He)" or "He 15".
_HERBAM = re.compile(r"\(He\)|\bHe(?=\s*\d)")
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_CLOSING_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
_CODE_SPAN = re.compile(r"(`+).+?\1")
_QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”')
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_TEMPLATE = (
    Path(__file__).resolve().parent.parent / ".github" / "pull_request_template.md"
)
#: The template's placeholders, such as "<one word>", read from the template
#: itself (outside its comments) so that real markup like "<details open>"
#: is never mistaken for one.
PLACEHOLDERS: tuple[str, ...] = tuple(
    dict.fromkeys(
        re.findall(
            r"<[^<>!\n]+>", _COMMENT.sub("", _TEMPLATE.read_text(encoding="utf-8"))
        )
        if _TEMPLATE.is_file()
        else ()
    )
)
_BEFORE = "**Before:**"
_AFTER = "**After:**"
_BULLET_BEFORE = re.compile(r"^\s*[-*+]\s+\*\*Before:\*\*")
_DOOR_LABEL = "**Door:**"
_RADIUS_LABEL = "**Blast Radius:**"
_DOOR = re.compile(r"^\s*\*\*Door:\*\*(.*)$")
_RADIUS = re.compile(r"^\s*\*\*Blast Radius:\*\*(.*)$")
_DOORS = frozenset({"one-way", "two-way"})
#: How a section that doesn't apply opens.
_NOT_APPLICABLE = re.compile(r"(?:none|n/a)(?![\w/])", re.IGNORECASE)


def _blank(match: re.Match[str]) -> str:
    """The match with every character but newlines turned into spaces."""
    return re.sub(r"[^\n]", " ", match.group(0))


def _lines(body: str) -> Iterator[tuple[int, str, bool]]:
    """(line number, line, inside a code block) for each line, with HTML
    comments blanked."""
    fence = ""
    for number, line in enumerate(_COMMENT.sub(_blank, body).splitlines(), 1):
        opening = _FENCE.match(line)
        if fence:
            closing = _CLOSING_FENCE.match(line)
            if (
                closing
                and closing.group(1)[0] == fence[0]
                and len(closing.group(1)) >= len(fence)
            ):
                fence = ""
            yield number, line, True
        elif opening:
            fence = opening.group(1)
            yield number, line, True
        else:
            yield number, line, False


def _sections(body: str, *, blank_code: bool = False) -> dict[str, list[str]]:
    """Each heading's lines, up to the next heading of its own level or
    higher, subheadings and their text included. With blank_code, a line
    inside a code block is kept blank, so the layout checks never read it."""
    sections: dict[str, list[str]] = {}
    open_sections: list[tuple[int, list[str]]] = []
    for _, raw, in_code in _lines(body):
        line = re.sub(r"\S", " ", raw) if in_code and blank_code else raw
        heading = None if in_code else _HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            open_sections = [(lv, ls) for lv, ls in open_sections if lv < level]
            for _, lines in open_sections:
                lines.append(line)
            open_sections.append(
                (level, sections.setdefault(heading.group(2).strip(), []))
            )
        else:
            for _, lines in open_sections:
                lines.append(line)
    return sections


def _heading_problems(body: str) -> Iterator[str]:
    sections = _sections(body)
    for heading in REQUIRED_HEADINGS:
        if heading not in sections:
            yield f"missing heading: {heading}"
        elif heading not in CONTAINERS and not any(
            s.strip() and not _HEADING.match(s) for s in sections[heading]
        ):
            yield f"empty section: {heading} (write None or n/a if it doesn't apply)"


def _says_none(lines: list[str]) -> bool:
    """True for a section with no text (the heading check names it) or one
    that opens with None or n/a, as in "n/a (docs only)"."""
    text = " ".join(s.strip() for s in lines if s.strip() and not _HEADING.match(s))
    return not text or bool(_NOT_APPLICABLE.match(text))


def _evidence_problems(lines: list[str]) -> Iterator[str]:
    """Every **Before:** starts a bullet, with its **After:** on the same
    line or the next."""
    befores = [i for i, s in enumerate(lines) if _BEFORE in s]
    if not befores:
        yield (
            f"Evidence: no {_BEFORE} line (a bullet with {_BEFORE},"
            f" then {_AFTER} on the next line)"
        )
    for i in befores:
        if not _BULLET_BEFORE.match(lines[i]):
            yield f"Evidence: {_BEFORE} starts a bullet, not a table or a plain line"
        after_next = i + 1 < len(lines) and lines[i + 1].strip().startswith(_AFTER)
        if _AFTER not in lines[i] and not after_next:
            yield (
                f"Evidence: {_AFTER} must follow {_BEFORE} on the next line,"
                " indented in the same bullet"
            )


def _paragraph_problems(lines: list[str], i: int, label: str) -> Iterator[str]:
    """Line i stands alone, with a paragraph of detail after it."""
    if any(0 <= j < len(lines) and lines[j].strip() for j in (i - 1, i + 1)):
        yield f"Merge Danger: {label} must stand in its own paragraph"
    following = next((s for s in lines[i + 1 :] if s.strip()), "")
    if not following or _DOOR.match(following) or _RADIUS.match(following):
        yield f"Merge Danger: a paragraph of detail after {label}"


def _merge_danger_problems(lines: list[str]) -> Iterator[str]:
    """**Door:** one-way or two-way, then **Blast Radius:** in one word, each
    a paragraph of its own with a paragraph of detail after it."""
    found: dict[str, int] = {}
    for pattern, label in ((_DOOR, _DOOR_LABEL), (_RADIUS, _RADIUS_LABEL)):
        at = [i for i, s in enumerate(lines) if pattern.match(s)]
        if not at:
            yield f"Merge Danger: no {label} line"
        elif len(at) > 1:
            yield f"Merge Danger: one {label} line, not {len(at)}"
        else:
            found[label] = at[0]
            yield from _paragraph_problems(lines, at[0], label)
    if _DOOR_LABEL in found:
        door = _value(_DOOR, lines[found[_DOOR_LABEL]])
        if door.lower() not in _DOORS:
            yield f"Merge Danger: {_DOOR_LABEL} is one-way or two-way, and nothing more"
    radius = (
        _value(_RADIUS, lines[found[_RADIUS_LABEL]]) if _RADIUS_LABEL in found else ""
    )
    if _RADIUS_LABEL in found and len(radius.split()) != 1:
        yield (
            f"Merge Danger: {_RADIUS_LABEL} is one word; the detail goes"
            " in the paragraph after it"
        )
    if found.get(_DOOR_LABEL, -1) > found.get(_RADIUS_LABEL, len(lines)):
        yield f"Merge Danger: {_DOOR_LABEL} comes before {_RADIUS_LABEL}"


def _value(pattern: re.Pattern[str], line: str) -> str:
    match = pattern.match(line)
    return match.group(1).strip().rstrip(".") if match else ""


def _layout_problems(body: str) -> Iterator[str]:
    """The Evidence and Merge Danger layouts, unless the section says None."""
    sections = _sections(body, blank_code=True)
    for heading, check in (
        ("Evidence", _evidence_problems),
        ("Merge Danger", _merge_danger_problems),
    ):
        lines = sections.get(heading)
        if lines is not None and not _says_none(lines):
            yield from check(lines)


def _listed(words: Sequence[str]) -> list[tuple[int, re.Pattern[str]]]:
    """Each listed word or phrase with its place in the list, as a
    case-blind whole-word pattern."""
    return [
        (place, re.compile(rf"(?<!\w){re.escape(word.strip())}(?!\w)", re.IGNORECASE))
        for place, word in enumerate(words, 1)
        if word.strip()
    ]


def _wording_problems(body: str, blocked_terms: Sequence[str]) -> Iterator[str]:
    terms = _listed(blocked_terms)
    for number, raw, in_code in _lines(body):
        if in_code:
            continue
        line = _CODE_SPAN.sub(" ", raw)
        for placeholder in PLACEHOLDERS:
            if placeholder in _QUOTED.sub(" ", line):
                yield f"line {number}: placeholder left in: {placeholder!r}"
        for place, term in terms:
            if term.search(line):
                yield f"line {number}: blocked term #{place} from BLOCKED_TERMS"
        if line.lstrip().startswith(">"):
            continue
        unquoted = _HERBAM.sub(" ", _QUOTED.sub(" ", line))
        for match in _FIRST_PERSON.finditer(unquoted):
            yield (
                f"line {number}: first person: {match.group(0)!r}"
                " (describe the change, not who made it)"
            )
        for match in PRONOUN.finditer(unquoted):
            yield f"line {number}: gendered pronoun: {match.group(0)!r} (write they/their)"


def _anywhere_problems(body: str, blocked_names: Sequence[str]) -> Iterator[str]:
    """Attribution lines and blocked names, looked for in code and comments too."""
    names = _listed(blocked_names)
    for number, line in enumerate(body.splitlines(), 1):
        if _ATTRIBUTION.search(line):
            yield f"line {number}: attribution line"
        for place, name in names:
            if name.search(line):
                yield f"line {number}: blocked name #{place} from BLOCKED_NAMES"


def problems(
    body: str, blocked_names: Sequence[str] = (), blocked_terms: Sequence[str] = ()
) -> list[str]:
    """Every problem with a pull request description, in a stable order."""
    return [
        *_heading_problems(body),
        *_layout_problems(body),
        *_wording_problems(body, blocked_terms),
        *_anywhere_problems(body, blocked_names),
    ]


def main(argv: Sequence[str]) -> int:
    if len(argv) > 1:
        body = Path(argv[1]).read_text(encoding="utf-8")
    else:
        body = sys.stdin.buffer.read().decode("utf-8")
    found = problems(
        body,
        os.environ.get("BLOCKED_NAMES", "").split(","),
        os.environ.get("BLOCKED_TERMS", "").split(","),
    )
    for problem in found:
        print(problem)
    if found:
        print(
            f"{len(found)} problem(s); see CONTRIBUTING.md, 'Writing a pull request'."
        )
        return 1
    print("The pull request description passes.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
