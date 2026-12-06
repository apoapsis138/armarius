"""A list as columns of plain words: the desktop draws it as a table
(tables.Table), and `lines` gives it as padded plain-text rows from the
same cells, so the two can't disagree."""

from __future__ import annotations

from dataclasses import dataclass, field

from .markup import EmptyNote, escape, fit
from .tables import Table


@dataclass(frozen=True)
class Grid:
    """A list as columns of plain words, each row chosen by its key (an
    index into what the list shows). `styles` colours a cell, by (row,
    column), with a theme colour or style ("$text-warning", "b"); `caps`
    is the widest each column may be on a padded line. A row in `spans`
    is a divider: its first cell runs across the line instead of
    setting the first column's width. A `filtered` grid's rows are what a
    filter let through: with none, `empty` says so, and doesn't stand in
    for rows the list has yet to have (markup.EmptyNote)."""

    columns: list[str]
    rows: list[list[str]]
    keys: list[int | None]
    empty: str
    styles: dict[tuple[int, int], str] = field(default_factory=dict)
    caps: list[int] = field(default_factory=list)
    stretch: int = 0
    spans: frozenset[int] = frozenset()
    filtered: bool = False

    def _styled(self, row: int, column: int, words: str) -> str:
        style = self.styles.get((row, column))
        return f"[{style}]{words}[/]" if style else words

    def table(self) -> Table:
        """The grid as a table, as the desktop draws it."""
        return Table(
            self.columns,
            [
                [self._styled(r, c, escape(cell)) for c, cell in enumerate(row)]
                for r, row in enumerate(self.rows)
            ],
            list(self.keys),
            markup=True,
            stretch=self.stretch,
        )

    def row_text(self, key: int) -> str:
        """The row chosen by `key` as markup for a details panel: each
        column's title and its words in full; "" for no such row."""
        if key not in self.keys:
            return ""
        row = self.rows[self.keys.index(key)]
        return "\n".join(
            f"[$label]{escape(title)}:[/] {escape(cell)}"
            for title, cell in zip(self.columns, row)
            if cell.strip()
        )

    def names_by_key(self) -> list[str]:
        """Each key's row named by its first cell, in key order ("" for a
        key no row has), for the verbs of a list chosen by key."""
        named = {
            key: row[0] for key, row in zip(self.keys, self.rows) if key is not None
        }
        return [named.get(key, "") for key in range(max(named, default=-1) + 1)]

    def lines(self) -> list[tuple[int | None, str]]:
        """The grid as a list's rows (key, markup): a heading of the
        column titles, then each row padded into columns."""
        if not self.rows:
            note = f"[$label]{escape(self.empty)}[/]"
            return [(None, note if self.filtered else EmptyNote(note))]
        widths = []
        for column, title in enumerate(self.columns):
            width = max(
                [
                    len(title),
                    *(
                        len(row[column])
                        for index, row in enumerate(self.rows)
                        if index not in self.spans
                    ),
                ]
            )
            cap = self.caps[column] if column < len(self.caps) else 0
            widths.append(min(width, cap) if cap else width)
        last = len(self.columns) - 1

        def padded(cells: list[str], row: int | None) -> str:
            out = []
            for column, cell in enumerate(cells):
                words = fit(cell, widths[column])
                if column == last:
                    words = words.rstrip()
                shown = escape(words)
                if row is not None and (row, column) in self.styles:
                    plain = shown.rstrip()
                    shown = self._styled(row, column, plain) + " " * (
                        len(shown) - len(plain)
                    )
                out.append(shown)
            return "  ".join(out).rstrip()

        lines: list[tuple[int | None, str]] = [
            (None, f"[$label]  {padded(self.columns, None)}[/]")
        ]
        lines += [
            (
                key,
                self._styled(index, 0, escape(row[0]))
                if index in self.spans
                else padded(row, index),
            )
            for index, (key, row) in enumerate(zip(self.keys, self.rows, strict=True))
        ]
        return lines
