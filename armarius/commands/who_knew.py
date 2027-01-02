"""What the Diary keeps of who knew a record as it goes, so that a line naming it is
never read later by somebody it was hidden from."""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import replace
from functools import cache

from ..records import Character
from ..seats import DESKTOP, Viewer, names_known
from ..store import DiaryEntry, SagaReader, SagaReads, Transaction

#: Reads only what any storyguide at all would.
_ANY_STORYGUIDE = Viewer("", "storyguide")


def keep_who_knew(saga: SagaReads, tx: Transaction, removed: Collection[str]) -> None:
    """Keep who knew each of `removed` that `tx` leaves the saga without, judged by
    the saga as it stood before `tx`, on every Diary entry that names one. `saga` is
    as `tx` sees it. For the end of any write that can remove a record."""
    gone = {*removed} - saga.versions(removed).keys()
    naming = saga.diary_naming(gone) if gone else {}
    if not naming:
        return
    with SagaReader.open(saga.path) as before, before.snapshot():
        knew = _Knew(before, saga, frozenset(gone))
        tx.keep_who_knew({key: knew.marked(entry) for key, entry in naming.items()})


class _Knew:
    def __init__(
        self, before: SagaReads, after: SagaReads, gone: frozenset[str]
    ) -> None:
        self._before, self._after, self._gone = before, after, gone
        self._names: dict[Viewer, Callable[[str], bool]] = {}
        self._storyguides = [
            DESKTOP,
            *(
                Viewer(each.id, each.role)
                for each in before.players()
                if each.role == "storyguide"
            ),
        ]

    def marked(self, entry: DiaryEntry) -> DiaryEntry:
        source = entry.source
        if source and source.record_ids & self._gone:
            source = replace(
                source,
                player_knew=self._player_knew(
                    entry, source.record_ids, source.player_knew
                ),
                known_to=self._known_to(source.record_ids, source.known_to),
            )
        known_to = entry.named_known_to
        if entry.named & self._gone:
            known_to = self._known_to(entry.named, known_to)
        return replace(entry, named_known_to=known_to, source=source)

    def _knew_all(self, viewer: Viewer, ids: frozenset[str]) -> bool:
        """Whether `viewer` knew each of `ids` that is going."""
        if viewer not in self._names:
            self._names[viewer] = cache(names_known(viewer, self._before))
        return all(map(self._names[viewer], ids & self._gone))

    def _went_earlier(self, ids: frozenset[str]) -> bool:
        """Whether one of them was gone already, so that what is kept of it holds."""
        others = ids - self._gone
        return len(self._after.versions(others)) < len(others)

    def _known_to(
        self, ids: frozenset[str], earlier: frozenset[str] | None
    ) -> frozenset[str] | None:
        """The storyguides who knew every one that is gone; None if any would."""
        kept = earlier if self._went_earlier(ids) else None
        if self._knew_all(_ANY_STORYGUIDE, ids):
            return kept
        knew = {each.id for each in self._storyguides if self._knew_all(each, ids)}
        return frozenset(knew if kept is None else knew & kept)

    def _player_knew(
        self, entry: DiaryEntry, ids: frozenset[str], earlier: bool
    ) -> bool:
        """Whether the player of each character it is about did. One without a
        player counts only if any player at all did, as whoever plays them later
        reads it too."""
        found = [self._before.look_up(each) for each in entry.about or ()]
        owners = {
            each.record.owner
            for each in found
            if each and isinstance(each.record, Character)
        }
        return (
            bool(owners)
            and (earlier or not self._went_earlier(ids))
            and all(self._knew_all(Viewer(each, "player"), ids) for each in owners)
        )
