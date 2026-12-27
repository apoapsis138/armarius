"""A printed sheet (`print_layout.Document`) as Markdown: the same record,
copy and sheet the PDF prints, as a text file any editor or wiki reads.

Markdown can't draw paper, so the Art and Ability symbols and the ruled
lines to pencil in are left off, and scores, facts, Fatigue and Wounds are
GitHub tables. Words a person typed are escaped, so they read as typed;
only a Virtue, Flaw or spell's text from the book is Markdown already.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from . import print_layout as pl

#: What Markdown may read as a mark wherever it stands.
_MARKS = re.compile(r"[\\`*_\[\]<>~|&]")
#: What it reads as a heading, a list or a rule only where a line starts.
#: So does a # that ends a heading.
_LINE_START = re.compile(r"^(#|\+|-|=|\d+(?=[.)]))|(?<= )#(?=#*$)", re.MULTILINE)


def _words(text: str) -> str:
    """Plain words that read in Markdown as they were typed."""
    lines = "\n".join(line.strip() for line in text.splitlines())
    escaped = _MARKS.sub(r"\\\g<0>", lines)
    return _LINE_START.sub(
        lambda m: f"{m[0]}\\" if m[0].isdigit() else f"\\{m[0]}", escaped
    )


def _line(text: str) -> str:
    """Plain words on one line, for a heading or a table's cell."""
    return _words(" ".join(text.split()))


def _styled(words: str, style: str) -> str:
    marks = {"bold": "**", "italic": "*"}.get(style, "")
    return f"{marks}{words}{marks}" if words else ""


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """A GitHub table of cells already written; a header of blanks keeps a
    table that has none."""
    head = [h or " " for h in header]
    lines = [
        "| " + " | ".join(head) + " |",
        "| " + " | ".join("---" for _ in head) + " |",
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def _title(b: pl.Title) -> str:
    under = f"\n\n*{_line(b.subtitle)}*" if b.subtitle else ""
    return f"# {_line(b.name)}{under}"


def _heading(b: pl.Heading) -> str:
    return f"{'#' * (b.level + 1)} {_line(b.text)}"


def _boxes(b: pl.ScoreBoxes) -> str:
    return _table(
        [_line(label) for label, _ in b.items], [[_line(v) for _, v in b.items]]
    )


def _facts(b: pl.Facts) -> str:
    return _table(
        ["", ""],
        [[_styled(_line(label), "bold"), _line(value)] for label, value in b.facts],
    )


def _paragraph(b: pl.Paragraph) -> str:
    return _styled(_words(b.text), "italic" if b.note else "")


def _table_block(b: pl.Table) -> str:
    groups = dict(b.groups)
    rows: list[list[str]] = []
    for i, row in enumerate(b.rows):
        if i in groups:
            rows.append([_styled(_line(groups[i]), "bold"), *("" for _ in row[1:])])
        rows.append([_styled(_line(c.text), c.style) for c in row])
    return _table([c.title for c in b.columns], rows)


def _entry(b: pl.Entry) -> str:
    note = f" ({_line(b.note)})" if b.note else ""
    # Indented, so that each paragraph, list and table stays in the list's item.
    summary = ": " + re.sub(r"\n(?=[^\n])", "\n  ", b.summary) if b.summary else ""
    return f"- **{_line(b.name)}**{note}{summary}"


def _columns(b: pl.Columns) -> str:
    return _join([*b.left, *b.right])


def _flow(b: pl.Flow) -> str:
    return _join(b.blocks)


def _condition(b: pl.Condition) -> str:
    fatigue = _table(
        ["Fatigue", "Penalty", "Recovery"],
        [[r.name, r.penalty, r.recovery] for r in b.fatigue],
    )
    wounds = _table(
        ["Wounds", "Range", "Penalty", "Taken"],
        [[r.name, r.range, r.penalty, ""] for r in b.wounds],
    )
    return f"{fatigue}\n\n{wounds}"


def _combat(b: pl.CombatSummary) -> str:
    return _table(
        ["Armor Worn", "Soak", "Load", "Encumbrance"],
        [["", b.soak, "", b.encumbrance]],
    )


def _grimoire(b: pl.GrimoireTitle) -> str:
    return f"## Grimoire\n\n*The formulaic spells of {_line(b.owner)}*"


def _spell(b: pl.Spell) -> str:
    casting = _styled(_line(b.casting), "italic")
    parts = (_line(b.parameters), casting, b.description)
    title = f"#### {_line(b.name)} ({_line(b.arts)})"
    return "\n\n".join(filter(None, (title, *parts)))


def _nothing(_block: pl.Block) -> str:
    return ""


#: How each kind of block is written; those only paper has write "".
_WRITERS: dict[type, Callable[..., str]] = {
    pl.Title: _title,
    pl.Heading: _heading,
    pl.ScoreBoxes: _boxes,
    pl.Facts: _facts,
    pl.Paragraph: _paragraph,
    pl.Table: _table_block,
    pl.Entry: _entry,
    pl.Columns: _columns,
    pl.Flow: _flow,
    pl.Condition: _condition,
    pl.CombatSummary: _combat,
    pl.Weapons: _nothing,
    pl.Equipment: _nothing,
    pl.GrimoireTitle: _grimoire,
    pl.Spell: _spell,
    pl.Blanks: _nothing,
    pl.NewPage: _nothing,
}


def _level(block: pl.Block) -> int:
    """How high a block stands as a heading: a chapter's 1, a section's 2,
    the Grimoire's title 1; anything else heads nothing (99)."""
    if isinstance(block, pl.Heading):
        return block.level
    return 1 if isinstance(block, pl.GrimoireTitle | pl.Title) else 99


def _join(blocks: Sequence[pl.Block]) -> str:
    """The blocks written one after another, a blank line between; a run
    of list entries kept as one list."""
    written = [
        (block, text) for block in blocks if (text := _WRITERS[type(block)](block))
    ]
    # A heading with nothing written under it (Raw Vis's pencil lines
    # alone) is left off too.
    kept: list[tuple[pl.Block, str]] = []
    for block, text in reversed(written):
        under = _level(kept[-1][0]) if kept else 0
        if not isinstance(block, pl.Heading) or under > block.level:
            kept.append((block, text))
    out: list[str] = []
    for block, text in reversed(kept):
        if out and isinstance(block, pl.Entry) and out[-1].startswith("- "):
            out[-1] += "\n" + text
        else:
            out.append(text)
    return "\n\n".join(out)


def render(doc: pl.Document) -> str:
    """`doc` as Markdown, ending in a newline."""
    return _join(doc.blocks) + "\n"
