"""The app's markup: `[b]bold[/b]`, with a bracket meant as one written `\\[`."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

#: One escape (`\\` or `\[`) or markup tag (`[b]`, `[$label]`, `[/]`).
TOKEN = re.compile(r"\\([\\\[])|\[(/?)([^\[\]\n]*)\]")

#: The glyph marking a bulleted line in rendered notes and descriptions.
BULLET = "•"
#: The most lines of a bulleted list a notice or box has room for.
MOST_LINES: Final = 12


def bulleted(lines: Sequence[str], most: int = MOST_LINES) -> str:
    """`lines` as a bulleted list, capped at `most` with how many remain."""
    left = len(lines) - most
    shown = lines if left <= 0 else (*lines[:most], f"and {left} more")
    return "\n".join(f"{BULLET} {line}" for line in shown)


#: A bulleted or numbered line, for the desktop's hanging indent.
LIST_LINE = re.compile(rf"^([ \t]*)({BULLET}|\d{{1,3}}\.) ")

_BULLET_LINE = re.compile(r"^([ \t]*)[-*+] ")
_NUMBERED_LINE = re.compile(r"^([ \t]*)(\d{1,3})[.)] ")
_EMPHASIS_OPEN = {"*": "[i]", "**": "[b]", "~~": "[s]"}
_EMPHASIS_CLOSE = {"*": "[/i]", "**": "[/b]", "~~": "[/s]"}

#: A piece of a run of text: escaped text, or a run of one marker character
#: as (the character, its length, can open, can close).
_Piece = str | tuple[str, int, bool, bool]


def escape(text: str) -> str:
    """Keep `\\` and `[` literal so user or book text is never read as
    markup and a trailing backslash never escapes the closing tag."""
    return text.replace("\\", "\\\\").replace("[", "\\[")


def plain(text: str) -> str:
    """`text` without its markup, its escaped characters restored."""
    return TOKEN.sub(lambda m: m.group(1) or "", text)


def markdown_text(text: str) -> str:
    """Turn text with a little Markdown into the app's safe markup: `**bold**`,
    `*italic*`, `***both***` and `~~struck through~~`, and lines starting
    `- `, `* `, `+ ` or `1. ` as list lines; all other brackets are escaped."""
    parts = re.split(r"(\n[ \t]*\n)", text)
    return "".join(
        part if index % 2 else _paragraph(part) for index, part in enumerate(parts)
    )


def _paragraph(text: str) -> str:
    runs: list[tuple[str, list[str]]] = []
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
    return "\n".join(
        marker + _pair(_pieces("\n".join(lines))) for marker, lines in runs
    )


def _pieces(text: str) -> list[_Piece]:
    pieces: list[_Piece] = []
    buffer: list[str] = []
    i = 0
    while i < len(text):
        char = text[i]
        if char == "\\" and i + 1 < len(text) and text[i + 1] in "*~\\":
            buffer.append(text[i + 1])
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
    output: list[str] = []
    stack: list[tuple[str, int]] = []

    def handle(marker: str, can_open: bool, can_close: bool) -> None:
        slot = len(output)
        output.append(marker)
        if can_close and stack and stack[-1][0] == marker:
            _, open_slot = stack.pop()
            output[open_slot] = _EMPHASIS_OPEN[marker]
            output[slot] = _EMPHASIS_CLOSE[marker]
        elif can_open:
            stack.append((marker, slot))

    for index, piece in enumerate(pieces):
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
            remaining = 3
            if can_close:
                while (
                    remaining
                    and stack
                    and len(stack[-1][0]) <= remaining
                    and stack[-1][0] in ("*", "**")
                ):
                    marker = stack[-1][0]
                    handle(marker, can_open=False, can_close=True)
                    remaining -= len(marker)
            if remaining == 3:
                next_star = next(
                    (
                        later[1]
                        for later in pieces[index + 1 :]
                        if not isinstance(later, str) and later[0] == "*" and later[3]
                    ),
                    None,
                )
                order = ("*", "**") if next_star == 2 else ("**", "*")
                for marker in order:
                    handle(marker, can_open, can_close=False)
            elif remaining:
                handle("*" * remaining, can_open, can_close=False)
        else:
            output.append("*" * length)
    return "".join(output)
