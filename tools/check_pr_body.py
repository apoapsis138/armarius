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
  a paragraph of detail after it that says something (not None, n/a, TBD
  or a `<placeholder>`) (both sections may open with None or n/a instead;
  code blocks are left out);
- a Summary that opens with anything but prose, or whose diagram is a code
  block other than mermaid or a text tree (a before/after table is fine);
- a Rules line, one per rule, without a printed page ("p. 19", "pp.
  18-19", "page 372"), unless the line is only about the errata having
  nothing;
- an issue reference (`Fixes #N`, `Closes #N`, `Resolves #N`, `Part of
  #N`) sharing its line in Story with anything else;
- one of the template's own placeholders left in, such as "<one word>";
- first-person narration (I, I'm, I've, I'd, I'll, me, my; not "I/O", nor
  "Me", Mentem's abbreviation);
- an attribution line (one starting Co-Authored-By: or "Generated with"),
  even inside code;
- a gendered pronoun, as tests/test_neutral_pronouns.py finds them in
  screen text, but for Herbam written as an Art ("(He)", "He 15");
- a term listed in the BLOCKED_TERMS environment variable (separated by
  commas or new lines), outside code;
- a name listed in the BLOCKED_NAMES environment variable (likewise),
  anywhere.

A blocked term or name is matched as a whole word or phrase, ignoring
case (a name also as one part of a snake_case word), and the problem gives its place in its list, never the word itself:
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
from collections.abc import Iterable, Iterator, Sequence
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
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\s`]*)")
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
#: "None." or "n/a (docs only)", but not a sentence such as "None of the saves
#: change".
_NOT_APPLICABLE = re.compile(r"(?:none|n/a)(?![\w/])(?!\s+(?-i:[a-z]))", re.IGNORECASE)
_HTML_TAG = r"/?(?:details|summary|p|div|br|img|a|b|i|em|strong|sub|sup|table)\b"
_NO_DETAIL = re.compile(
    rf"^(?:none|n/?a|tbd|todo|nothing|-+|\.+|…|<(?!{_HTML_TAG})[^<>]*>)[.!]?$",
    re.IGNORECASE,
)
_NOT_PROSE = re.compile(r"^\s*(?:`{3,}|~{3,}|\||[-*+]\s|\d+\.\s|!\[|<img)")
_BULLET = re.compile(r"^\s*[-*+]\s+")
_TEXT_TREE = re.compile(r"[├└│]")
_PAGE = re.compile(r"\b(?:pp?\.|pages?)\s*\d", re.IGNORECASE)
_ERRATA_SILENT = re.compile(
    r"^(?:[-*+]\s+)?(?:the\s+)?errata\b.*\b(?:nothing|none|no)\b", re.IGNORECASE
)
_CLOSES = r"\b(?:fix(?:es|ed)?|close[sd]?|resolve[sd]?|part of)\s+#\d+"
_ISSUE = re.compile(_CLOSES, re.IGNORECASE)
#: A reference alone, or followed by a colon and what it covers.
_ISSUE_LINE = re.compile(rf"{_CLOSES}(?:\.|:\s.*)?", re.IGNORECASE)


def _blank(match: re.Match[str]) -> str:
    """The match with every character but newlines turned into spaces."""
    return re.sub(r"[^\n]", " ", match.group(0))


def _fenced(lines: Iterable[str]) -> Iterator[tuple[str, bool, str | None]]:
    """(line, inside a code block, the block's info string if the line opens
    one) for each line."""
    fence = ""
    for line in lines:
        opening = _FENCE.match(line)
        if fence:
            closing = _CLOSING_FENCE.match(line)
            if (
                closing
                and closing.group(1)[0] == fence[0]
                and len(closing.group(1)) >= len(fence)
            ):
                fence = ""
            yield line, True, None
        elif opening:
            fence = opening.group(1)
            yield line, True, opening.group(2).lower()
        else:
            yield line, False, None


def _lines(body: str) -> Iterator[tuple[int, str, bool]]:
    """(line number, line, inside a code block) for each line, with HTML
    comments blanked."""
    lines = _COMMENT.sub(_blank, body).splitlines()
    for number, (line, in_code, _) in enumerate(_fenced(lines), 1):
        yield number, line, in_code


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


def _door_or_radius_paragraph_problems(
    lines: list[str], i: int, label: str
) -> Iterator[str]:
    """Line i (the Door or Blast Radius line) stands alone, with a
    paragraph of detail after it that says something."""
    if any(0 <= j < len(lines) and lines[j].strip() for j in (i - 1, i + 1)):
        yield f"Merge Danger: {label} must stand in its own paragraph"
    following = next((s for s in lines[i + 1 :] if s.strip()), "")
    if not following or _DOOR.match(following) or _RADIUS.match(following):
        yield f"Merge Danger: a paragraph of detail after {label}"
    elif _NO_DETAIL.match(following.strip()):
        yield (
            f"Merge Danger: the detail after {label} says nothing"
            f" ({following.strip()!r}); say what it touches or puts back"
        )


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
            yield from _door_or_radius_paragraph_problems(lines, at[0], label)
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


def _content_lines(lines: list[str]) -> list[str]:
    return [s for s in lines if s.strip() and not _HEADING.match(s)]


def _summary_problems(lines: list[str]) -> Iterator[str]:
    text = _content_lines(lines)
    if text and _NOT_PROSE.match(text[0]):
        yield (
            "Summary: open with two to four sentences on what changes, then the diagram"
        )
    for line, in_code, kind in _fenced(lines):
        if kind is not None and kind != "mermaid":
            yield (
                "Summary: the diagram is a before/after table or a mermaid"
                f" block, not a {kind or 'plain'} code block"
            )
        elif not in_code and _TEXT_TREE.search(line):
            yield (
                "Summary: the diagram is a before/after table or a mermaid"
                " block, not a text tree"
            )
            break


def _rules_problems(lines: list[str]) -> Iterator[str]:
    items: list[str] = []
    for line in _content_lines(lines):
        wraps = line[:1].isspace() or bool(items and _BULLET.match(items[-1]))
        if items and wraps and not _BULLET.match(line):
            items[-1] += " " + line.strip()
        else:
            items.append(line.strip())
    for item in items:
        if not _PAGE.search(item) and not _ERRATA_SILENT.search(item):
            yield (
                "Rules: each rule on its own line with its book and printed"
                f" page (p. N): {item[:50]!r}"
            )


def _story_problems(lines: list[str]) -> Iterator[str]:
    for line in _content_lines(lines):
        bare = _BULLET.sub("", line).strip()
        if _ISSUE.search(bare) and not _ISSUE_LINE.fullmatch(bare):
            yield (
                f"Story: each Fixes #N or Part of #N goes on its own line: {bare[:50]!r}"
            )


def _layout_problems(body: str) -> Iterator[str]:
    blanked = _sections(body, blank_code=True)
    raw = _sections(body)
    for heading, sections, check in (
        ("Summary", raw, _summary_problems),
        ("Evidence", blanked, _evidence_problems),
        ("Merge Danger", blanked, _merge_danger_problems),
        ("Rules", blanked, _rules_problems),
    ):
        lines = sections.get(heading)
        if lines is not None and not _says_none(lines):
            yield from check(lines)
    yield from _story_problems(blanked.get("Story", []))


def _listed(
    words: Sequence[str], in_word: str = r"\w"
) -> list[tuple[int, re.Pattern[str]]]:
    """Each listed word or phrase with its place in the list, as a
    case-blind pattern that no `in_word` character may touch."""
    return [
        (
            place,
            re.compile(
                rf"(?<!{in_word}){re.escape(word.strip())}(?!{in_word})",
                re.IGNORECASE,
            ),
        )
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
    names = _listed(blocked_names, r"[^\W_]")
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
        re.split(r"[,\n]", os.environ.get("BLOCKED_NAMES", "")),
        re.split(r"[,\n]", os.environ.get("BLOCKED_TERMS", "")),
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
