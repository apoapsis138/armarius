"""A story's Tied lines: every Secret in the saga that is Part of the
story (its `part_of` names the story's id), gathered by record when the
story's page is drawn.

Each tie is kept once, on the Secret; the way back from the story is
worked out here every time, so revealing, editing or deleting either side
never leaves the other stale. Each record is read as the viewer may read
it (viewing.as_read_by): its storyguide reads every line, a player only
the revealed lines of a record they know of, and another storyguide reads
it as a player does, the lines it keeps from them counted by whose they
are ("2 more lines, run by Bruno", ADR 0015). Reveal from the story's
page is forms/reveal.py's reveal_tied_line.

Pattern: a derived reverse index, as Connections' Linked from is."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from . import viewing
from .markup import escape
from .models import Neighbour, Saga, Secret
from .revealing import state_text, title_of
from .tables import Table

#: The Tied lines chapter's title.
TITLE = "Tied lines"
#: What an empty Tied lines section says.
NONE_YET = (
    "No Secret is Part of this story yet: tie one from the Secrets section "
    "of the record that keeps it."
)


@dataclass(frozen=True)
class TiedLine:
    """One Secret Part of the story, on the record that keeps it (the
    record and Secret themselves, so Reveal changes them)."""

    record: Any
    secret: Secret

    @property
    def row(self) -> int:
        """The Secret's place in its record's list, as Reveal takes it."""
        return next(
            (i for i, s in enumerate(self.record.secrets) if s is self.secret), -1
        )


@dataclass(frozen=True)
class TiedGroup:
    """A record's lines tied to the story, under its In the Saga text."""

    record: Any
    in_the_saga: str
    lines: list[TiedLine]


@dataclass(frozen=True)
class TiedLines:
    """What a reader reads of a story's Tied lines: the groups, then how
    many lines each other storyguide keeps from them, by name."""

    groups: list[TiedGroup]
    hidden: list[tuple[str, int]]


def keepers(saga: Saga) -> list[Any]:
    """Every record of the saga that keeps Secrets."""
    return [
        *saga.characters,
        *saga.covenants,
        *saga.creatures,
        *saga.tribunals,
        *saga.neighbours,
    ]


def _in_the_saga(record: Any) -> str:
    # A creature keeps its In the Saga words as its notes.
    words = getattr(record, "summary", None)
    if not isinstance(words, str):
        words = getattr(record, "notes", "")
    return words.strip() if isinstance(words, str) else ""


def of(saga: Saga, story: Neighbour, viewer: viewing.Viewer) -> TiedLines:
    """The Tied lines of `story` as `viewer` may read them."""
    groups: list[TiedGroup] = []
    hidden: Counter[str] = Counter()
    for record in keepers(saga):
        secrets = getattr(record, "secrets", None)
        if not secrets:
            continue
        tied = [s for s in secrets if story.id in s.part_of]
        if not tied:
            continue
        shown = (
            {id(s) for s in viewing.as_read_by(record, viewer, saga).secrets}
            if viewing.readable(viewer, record, saga)
            else set()
        )
        lines = [TiedLine(record, s) for s in tied if id(s) in shown]
        if lines:
            groups.append(TiedGroup(record, _in_the_saga(record), lines))
        owner = viewing.storyguide_of(record, saga)
        if viewer.is_storyguide and owner not in ("", viewer.storyguide_id):
            kept = len(tied) - len(lines)
            if kept:
                hidden[viewing.storyguide_name(saga, owner)] += kept
    return TiedLines(groups, sorted(hidden.items()))


def hidden_text(found: TiedLines) -> list[str]:
    """A line for each other storyguide's lines kept from the reader."""
    return [
        f"{count} more line{'s' if count != 1 else ''}, run by {name}"
        for name, count in found.hidden
    ]


def shown(found: TiedLines, story: Neighbour) -> bool:
    """Whether the story's page has a Tied lines chapter: a line or a
    count to show the reader, or the story's own storyguide (to say none
    is tied yet)."""
    return bool(found.groups or found.hidden) or viewing.storyguide_reads(story)


def table(group: TiedGroup) -> Table:
    """A record's lines as the chapter lists them: each line's title and
    when it was revealed."""
    return Table(
        ["Line", "Revealed"],
        [[escape(title_of(ln.secret)), state_text(ln.secret)] for ln in group.lines],
        markup=True,
    )


def closing_lines(found: TiedLines) -> list[str]:
    """What the chapter says under its groups: each other storyguide's
    count, or that no line is tied yet when there is nothing at all."""
    if not found.groups and not found.hidden:
        return [NONE_YET]
    return hidden_text(found)


def reveals(line: TiedLine, viewer: viewing.Viewer, saga: Saga) -> bool:
    """Whether `viewer` may Reveal `line` from the story: the storyguide of
    its own record, while it isn't revealed yet."""
    return viewing.holds(viewer, line.record, saga) and not line.secret.revealed
