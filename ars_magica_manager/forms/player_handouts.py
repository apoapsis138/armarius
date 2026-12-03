"""A Player's Handouts, to read (handout_list.py): a player's own, opened
from the page of any character they play; any Player's for the
storyguide, from that Player's row in Saga Management's Players. Choose a
Handout, then, when it was shown more than once, which copy; its copy
opens as a Show's does. A player's own list starts with Write a Handout,
then holds the Handouts they own and those Shared with them
(handout_list.given_to), each read on its Stationery as it is now, and
Edited, Shared or deleted as handout_access lets them.

A player's own list is as they arrange it (handout_arrangement.py):
pinned first, under their own titles, filtered by folder, Session, kind,
Story, the character it is about and its owner, searched by title and
words; choosing a Handout offers Open, what they may change, Rename, Pin
or Unpin and Move to folder. The storyguide reads another's list as
shown, never their arrangement.

Where the list comes from: a Remote seat asks its host (Remote Proxy), the
host's own copy works it out from its Chronicles; the Handouts themselves
are the copy's own saga, which a seat changes by saving it.

Pattern: Command steps (Choose, then a Form or the copy), with the
Choose's own filters (facets), the same on both front-ends; whose list
and arrangement a reader may read is one rule each (Protection Proxy:
handout_list.readable, handout_arrangement.readable)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, NamedTuple, Protocol

from .. import (
    at_table,
    chronicle,
    handout_access,
    handout_arrangement,
    handout_list,
    players,
    shows,
    viewing,
    virtual_tabletop,
)
from .. import handout_markup as hm
from ..commands import (
    Choice,
    Choose,
    Command,
    Form,
    PickerKind,
    Refuse,
    has_words,
    notes,
)
from ..form_spec import DialogField
from ..handouts import about_name as handouts_about
from ..handouts import find as find_handout
from ..markup import escape
from ..models import Character, Handout, Saga
from . import handouts as handout_forms
from . import show as show_forms

TITLE = "Handouts"
HELP_ID = "handouts"


class Reads(Protocol):
    """Where a Player's Handouts are read: the seat's Table, or the
    host's own Chronicles."""

    def handouts(self, player_id: str) -> list[handout_list.Kept] | str: ...

    def open_handout(self, copy: handout_list.Copy) -> shows.Shown | str: ...

    def arrangement(self, player_id: str) -> handout_arrangement.Arrangement | str: ...

    def search_handouts(self, player_id: str, words: str) -> set[str] | str: ...

    def arrange(
        self, player_id: str, call: handout_arrangement.Arrange
    ) -> str | None: ...


class HostReads:
    """The host's own copy: each list worked out from its Chronicles, as
    `who` may read it."""

    def __init__(self, saga: Saga, who: str) -> None:
        self.saga, self.who = saga, who

    def handouts(self, player_id: str) -> list[handout_list.Kept] | str:
        if not handout_list.readable(self.saga, player_id, self.who):
            return handout_list.NOT_YOURS
        return handout_list.of_player(self.saga, player_id)

    def open_handout(self, copy: handout_list.Copy) -> shows.Shown | str:
        return handout_list.open_copy(self.saga, copy, self.who)

    def arrangement(self, player_id: str) -> handout_arrangement.Arrangement | str:
        return handout_arrangement.arrangement_of(self.saga.id, player_id, self.who)

    def search_handouts(self, player_id: str, words: str) -> set[str] | str:
        if not handout_list.readable(self.saga, player_id, self.who):
            return handout_list.NOT_YOURS
        return handout_list.matching(self.saga, player_id, words)

    def arrange(self, player_id: str, call: handout_arrangement.Arrange) -> str | None:
        return handout_arrangement.arrange(self.saga, player_id, call, by=self.who)


def here(saga: Saga) -> Reads:
    """Where whoever uses this copy reads Handouts: through the Remote
    seat while a game is joined, else this computer's Chronicles."""
    seat = at_table.seat()
    return seat if seat is not None else HostReads(saga, chronicle.here())


def _date(time: str) -> str:
    return chronicle.shown_day(time)


def _open(reads: Reads, copy: handout_list.Copy) -> Command:
    found = reads.open_handout(copy)
    if isinstance(found, str):
        return Refuse(TITLE, escape(found))
    return show_forms.copy_form(found)


def _copies(reads: Reads, kept: handout_list.Kept) -> Command:
    """One Handout: its copy, or, shown more than once, which copy."""
    if len(kept.copies) == 1:
        return _open(reads, kept.copies[0])
    return Choose(
        escape(kept.title),
        lambda: [
            Choice(escape(f"{_date(c.time)}: {c.title}"), index)
            for index, c in enumerate(kept.copies)
        ],
        lambda index: _open(reads, kept.copies[index]),
        help_id=HELP_ID,
        kind=PickerKind.RECORD,
        picker="handout_copies",
    )


#: More's Handouts on a character the reader plays: the action's key, and
#: the anchor of each button that opens the reader's own list (it and the
#: sheet's Open Handouts), which a Handout's menu drops from.
MINE = "my_handouts"
#: What a player's own list filters by (Choice.facets), and heads it.
FOLDER, SESSION, KIND, STORY = "Folder", "Session", "Kind", "Story"
ABOUT, OWNER = "About", "Owner"
FILTERS = (FOLDER, SESSION, KIND, STORY, ABOUT, OWNER)
#: What to do with one of the player's own Handouts.
OPEN, RENAME, PIN, MOVE = "open", "rename", "pin", "move"
#: What its owner, or a Player given Edits, does with a Handout itself.
EDIT, SHARE, DELETE = "edit", "share", "delete"
#: The list's first entry: write a Handout of their own.
WRITE = "@write"
#: Then: search the words of the copies, on the host.
SEARCH = "@search"
#: A live Handout's value in the list: this, then its id.
LIVE = "@handout:"
#: Beside a Handout the player owns: who else reads it.
STORYGUIDE_READS = "Yours. Your storyguide reads every Handout."
#: The About and Owner filters' words: about no character; the reader's
#: own; the storyguide's (a Show's copy is the storyguide's too).
NO_ONE, YOU, YOUR_STORYGUIDE = "(no one)", "You", "Your storyguide"
_KINDS = {
    handout_list.RECORD: "Record",
    handout_list.PICTURE: "Picture",
    handout_list.WRITTEN: "Written",
}


@dataclass(frozen=True)
class Live:
    """A Handout itself in a player's list (not a Show's copy), as their
    arrangement names it (handout_arrangement.Listed)."""

    handout: Handout

    @property
    def key(self) -> str:
        return handout_list.written_key(self.handout.id)

    @property
    def title(self) -> str:
        return self.handout.title or "(untitled)"


class Step(NamedTuple):
    """A step on a Handout's menu: its words, and what it opens."""

    label: str
    opens: Callable[[], Any]


def _label(title: str, kept: handout_list.Kept) -> str:
    shown = len(kept.copies)
    last = _date(kept.copies[0].time)
    return (
        f"{title} (shown {shown} times, last {last})"
        if shown > 1
        else (f"{title} ({last})")
    )


def _facets(
    saga: Saga, player_id: str, kept: handout_list.Kept, folder: str
) -> tuple[tuple[str, str], ...]:
    """A Show's copies' filter values. In no folder, its Folder is "": it
    is listed first, under no heading. The Session is the host's name for
    it (a seat holds only tonight's). A copy of a written Handout is about
    whom that Handout is about, and whoever's it is; any other copy, or
    one whose Handout has gone, is about no one, and the storyguide's."""
    newest = kept.copies[0]
    written = (
        find_handout(saga, kept.key.removeprefix(handout_list.written_key("")))
        if kept.kind == handout_list.WRITTEN
        else None
    )
    return (
        (FOLDER, folder),
        (SESSION, newest.session),
        (KIND, _KINDS.get(kept.kind, "")),
        (STORY, newest.story or "(no story)"),
        *(
            _whose(saga, player_id, written)
            if written is not None
            else ((ABOUT, NO_ONE), (OWNER, YOUR_STORYGUIDE))
        ),
    )


def _whose(saga: Saga, player_id: str, handout: Handout) -> tuple[tuple[str, str], ...]:
    """A written Handout's About and Owner, as Player `player_id`'s list
    names them."""
    return (
        (ABOUT, handouts_about(saga, handout) or NO_ONE),
        (OWNER, _owner_name(saga, player_id, handout)),
    )


def _owner_name(saga: Saga, player_id: str, handout: Handout) -> str:
    """Whose `handout` is, as Player `player_id`'s list names it."""
    if handout.owner == player_id:
        return YOU
    if not handout.owner:
        return YOUR_STORYGUIDE
    owner = players.player_by_id(saga, handout.owner)
    return owner.name if owner is not None else "(a Player)"


def _live_choice(
    saga: Saga, player_id: str, handout: Handout, title: str, folder: str
) -> Choice:
    """A Handout itself, under the player's `title` for it, valued LIVE
    and its id; searched by its words too, which the copy at hand holds."""
    yours = handout.owner == player_id
    whose = "yours" if yours else "Shared with you"
    return Choice(
        escape(f"{title} ({whose})"),
        f"{LIVE}{handout.id}",
        detail=STORYGUIDE_READS if yours else "",
        search=f"{title} {hm.plain(handout.text, len(handout.pictures))}",
        facets=(
            (FOLDER, folder),
            (SESSION, ""),
            (KIND, _KINDS[handout_list.WRITTEN]),
            (STORY, _story_name(saga, handout.story_id)),
            *_whose(saga, player_id, handout),
        ),
    )


def _search(kept: handout_list.Kept) -> str:
    """What the list's own search reads: every copy's title (the copies'
    words are searched by the host: Search their words)."""
    return " ".join(c.title for c in kept.copies)


def _current[T: handout_arrangement.Listed](
    reads: Reads, player_id: str, kept: T
) -> handout_arrangement.Arranged[T]:
    """`kept` as its player keeps it now, read afresh."""
    found = reads.arrangement(player_id)
    if isinstance(found, str):
        found = handout_arrangement.Arrangement()
    [shown] = handout_arrangement.arranged([kept], found)
    return shown


def arranging(reads: Reads, player_id: str, kept: handout_list.Kept) -> Command:
    """One of the player's Shows' copies: open it, or rename, pin or file
    it."""
    return _arranging(
        reads,
        player_id,
        kept,
        {OPEN: Step("Open", lambda: _copies(reads, kept))},
        "the title it was shown under",
    )


def _live_menu(reads: Reads, saga: Saga, player_id: str, handout_id: str) -> Command:
    """A Handout itself: open it; Edit it (its owner, or a Player given
    Edits); Share or delete it (its owner); rename, pin or file it. Each
    step finds it afresh, the saga having perhaps been read again since."""
    handout = find_handout(saga, handout_id)
    if handout is None:
        return Refuse(TITLE, GONE)

    def on_it(step: Callable[[Saga, Handout], Command]) -> Callable[[], Command]:
        def opens() -> Command:
            now = find_handout(saga, handout_id)
            return Refuse(TITLE, GONE) if now is None else step(saga, now)

        return opens

    viewer = viewing.current()
    first = {OPEN: Step("Open", on_it(_reading))}
    if handout_access.may_edit(viewer, handout):
        first[EDIT] = Step("Edit", on_it(handout_forms.edit_handout))
    if handout_access.may_share(viewer, handout):
        first[SHARE] = Step("Share", on_it(handout_forms.share_form))
        first[DELETE] = Step("Delete", on_it(handout_forms.remove_handout))
    return _arranging(reads, player_id, Live(handout), first, "its own title")


def _arranging(
    reads: Reads,
    player_id: str,
    kept: handout_arrangement.Listed,
    first: dict[str, Step],
    restored: str,
) -> Command:
    """One of the player's Handouts: the `first` steps, then rename (a
    blank title puts back the `restored` one), pin or file it, each step
    reading its arrangement afresh."""
    key = kept.key

    def change(call: handout_arrangement.Arrange) -> list[str]:
        refused = reads.arrange(player_id, call)
        return notes(refused) if refused else []

    def renamed(values: dict[str, Any]) -> handout_arrangement.Arrange:
        return handout_arrangement.Arrange(key, title=str(values.get("title") or ""))

    def moved(values: dict[str, Any]) -> handout_arrangement.Arrange:
        folder = str(values.get("new_folder") or "").strip()
        return handout_arrangement.Arrange(
            key, folder=folder or str(values.get("folder") or "")
        )

    def rename() -> Form:
        return Form(
            "Rename the Handout",
            lambda: [
                DialogField(
                    "title",
                    "Title",
                    "text",
                    _current(reads, player_id, kept).title,
                    hint=f"Yours alone; blank puts back {restored}.",
                )
            ],
            lambda values: change(renamed(values)),
            validate=lambda values: handout_arrangement.why_not_words(renamed(values)),
            help_id=HELP_ID,
        )

    def move() -> Form:
        found = reads.arrangement(player_id)
        folders = (
            found.folders if isinstance(found, handout_arrangement.Arrangement) else []
        )
        return Form(
            "Move to a folder",
            lambda: [
                DialogField(
                    "folder",
                    "Folder",
                    "select",
                    _current(reads, player_id, kept).folder,
                    options=[
                        (handout_arrangement.NO_FOLDER, ""),
                        *((f, f) for f in folders),
                    ],
                ),
                DialogField(
                    "new_folder",
                    "Or a new folder",
                    "text",
                    "",
                    hint="Folders are one level deep; one empties away.",
                ),
            ],
            lambda values: change(moved(values)),
            validate=lambda values: handout_arrangement.why_not_words(moved(values)),
            help_id=HELP_ID,
        )

    def pin() -> list[str]:
        pinned = _current(reads, player_id, kept).pinned
        return change(handout_arrangement.Arrange(key, pinned=not pinned))

    steps: dict[str, Callable[[], Any]] = {
        **{step: s.opens for step, s in first.items()},
        RENAME: rename,
        PIN: pin,
        MOVE: move,
    }

    def words() -> list[Choice]:
        pinned = _current(reads, player_id, kept).pinned
        said = {
            **{step: s.label for step, s in first.items()},
            RENAME: "Rename",
            PIN: "Unpin" if pinned else "Pin",
            MOVE: "Move to folder",
        }
        return [Choice(said[step], step) for step in steps]

    return Choose(
        escape(_current(reads, player_id, kept).title),
        words,
        lambda step: steps[step](),
        help_id=HELP_ID,
        kind=PickerKind.MENU,
        # Asked after the list of the reader's own, which More's Handouts
        # and the character sheet's Open Handouts both open.
        anchor=MINE,
    )


def _arranged_choices(
    reads: Reads,
    saga: Saga,
    player_id: str,
    found: list[handout_list.Kept],
    live: list[Handout] | None = None,
) -> list[Choice]:
    """The player's Handouts as they keep them now, read afresh each time
    the list is drawn: the `live` Handouts themselves (theirs first, as
    handout_list.given_to has them), then the Shows' copies `found`,
    each place in the order the arrangement keeps."""
    kept = reads.arrangement(player_id)
    if isinstance(kept, str):
        kept = handout_arrangement.Arrangement()
    listed: list[Live | handout_list.Kept] = [*map(Live, live or []), *found]
    return [
        _live_choice(saga, player_id, s.kept.handout, s.title, s.folder)
        if isinstance(s.kept, Live)
        else _copy_choice(saga, player_id, s.kept, s.title, s.folder)
        for s in handout_arrangement.arranged(listed, kept)
    ]


def _copy_choice(
    saga: Saga, player_id: str, kept: handout_list.Kept, title: str, folder: str
) -> Choice:
    """A Show's copies, under the player's `title`, valued by their key."""
    return Choice(
        escape(_label(title, kept)),
        kept.key,
        search=_search(kept),
        facets=_facets(saga, player_id, kept, folder),
    )


def _story_name(saga: Saga, story_id: str) -> str:
    story = saga.neighbour(story_id) if story_id else None
    return story.name if story is not None else "(no story)"


#: Why a Handout chosen from the list can't be opened.
GONE = "That Handout is no longer there."


def _reading(saga: Saga, handout: Handout) -> Command:
    """A live Handout, read on its Stationery (handouts.preview_reading)."""
    title = escape(handout.title or "(untitled)")
    return handout_forms.reading(saga, handout, title, HELP_ID)


def _searching(
    reads: Reads, saga: Saga, player_id: str, found: list[handout_list.Kept]
) -> Form:
    """Search the words of the player's Handouts' copies, on the host, and
    of the Handouts themselves, in the copy at hand; then the Handouts that
    hold them, as the list shows them."""

    def results(values: dict[str, Any]) -> Command:
        words = str(values.get("words") or "").strip()
        keys = reads.search_handouts(player_id, words) if found else set()
        if isinstance(keys, str):
            return Refuse(TITLE, escape(keys))
        titled = {k.key for k in found if has_words(_search(k), words)}
        hits = [k for k in found if k.key in keys | titled]
        live = [
            h
            for h in handout_list.given_to(saga, player_id)
            if has_words(f"{h.title} {hm.plain(h.text, len(h.pictures))}", words)
        ]
        return Choose(
            f"{TITLE} holding {escape(words)}",
            lambda: _arranged_choices(reads, saga, player_id, hits, live),
            _chosen(reads, saga, player_id, found),
            empty="None of your Handouts holds those words.",
            help_id=HELP_ID,
            filters=FILTERS,
            headings=FOLDER,
            kind=PickerKind.RECORD,
            picker="handout_search",
        )

    return Form(
        "Search their words",
        lambda: [
            DialogField(
                "words",
                "Words",
                "text",
                "",
                hint="Each word must be in a Handout's title or its text.",
            )
        ],
        results,
        save_label="Search",
        help_id=HELP_ID,
    )


def _chosen(
    reads: Reads, saga: Saga, player_id: str, found: list[handout_list.Kept]
) -> Callable[[str], Command]:
    """What choosing from the player's own list (or its search) opens."""
    by_key = {k.key: k for k in found}

    def chosen(value: str) -> Command:
        if value == WRITE:
            return handout_forms.write_handout(saga)
        if value == SEARCH:
            return _searching(reads, saga, player_id, found)
        if value.startswith(LIVE):
            return _live_menu(reads, saga, player_id, value.removeprefix(LIVE))
        return arranging(reads, player_id, by_key[value])

    return chosen


def handouts(reads: Reads, saga: Saga, player_id: str, whose: str = "") -> Command:
    """Player `player_id`'s Handouts, read through `reads`; `whose` names
    them in the title (none: the reader's own, which they arrange: pinned
    first, under their titles, filtered by folder, Session, kind and Story,
    searched by title and text). Another's read newest first, as shown."""
    found = reads.handouts(player_id)
    if isinstance(found, str):
        return Refuse(TITLE, escape(found))
    if whose:
        return Choose(
            f"{escape(whose)}'s {TITLE}",
            lambda: [
                Choice(escape(_label(k.title, k)), index)
                for index, k in enumerate(found)
            ],
            lambda index: _copies(reads, found[index]),
            empty="Nothing has been shown to them yet.",
            help_id=HELP_ID,
            kind=PickerKind.RECORD,
            picker="players_handouts",
        )
    kept = reads.arrangement(player_id)
    if isinstance(kept, str):
        return Refuse(TITLE, escape(kept))
    # A Storyguide-role Player writes the storyguide's, which this list
    # doesn't hold: they write from Saga Content's Handouts.
    writes = handout_access.new_owner(viewing.current()) == player_id

    def choices() -> list[Choice]:
        live = handout_list.given_to(saga, player_id)
        return [
            *(
                [Choice(f"{handout_forms.WRITE_TITLE}...", WRITE, action=True)]
                if writes
                else []
            ),
            *(
                [Choice("Search their words...", SEARCH, action=True)]
                if found or live
                else []
            ),
            *_arranged_choices(reads, saga, player_id, found, live),
        ]

    return Choose(
        TITLE,
        choices,
        _chosen(reads, saga, player_id, found),
        empty="Nothing has been shown or Shared with you yet.",
        help_id=HELP_ID,
        filters=FILTERS,
        headings=FOLDER,
        kind=PickerKind.RECORD,
        picker="own_handouts",
    )


def plays(character: Character, who: str) -> bool:
    """Whether `who` plays `character` (a shared one: any Player)."""
    b = character.background
    return bool(who) and (who in b.player_ids or b.everyone_plays)


def offered_on(saga: Saga, record: Any) -> bool:
    """Handouts, on the page of a character whoever uses this copy plays,
    while the Virtual Tabletop (Preview) is on."""
    del saga
    return (
        virtual_tabletop.on()
        and isinstance(record, Character)
        and plays(record, chronicle.here())
    )


def mine(saga: Saga, record: Any) -> Command:
    """The Handouts of whoever uses this copy, opened from the page of a
    character they play."""
    if not offered_on(saga, record):
        return Refuse(TITLE, "Handouts are opened from a character you play.")
    return handouts(here(saga), saga, chronicle.here())


def of_player(saga: Saga, row: int | None) -> Command:
    """The Handouts of the Player chosen in Players, for the storyguide."""
    if row is None or not 0 <= row < len(saga.players):
        return Refuse(TITLE, "Choose a Player first.")
    player = saga.players[row]
    return handouts(here(saga), saga, player.id, player.name)
