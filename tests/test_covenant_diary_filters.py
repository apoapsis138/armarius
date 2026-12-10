"""The covenant's Diary as a page list: newest first, searched by name and
details, filtered by Category (a blank one is No category), by year from
and to and by Season, keeping its own filters."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from support import everything_saga

from ars_magica_manager import page_lists as pls
from ars_magica_manager import viewing
from ars_magica_manager.commands import Choice
from ars_magica_manager.filter_state import blank
from ars_magica_manager.models import CovenantDiaryEntry


def _diary() -> list[CovenantDiaryEntry]:
    return [
        CovenantDiaryEntry(1220, "Spring", "Vis harvested", "From the tarn", "Vis"),
        CovenantDiaryEntry(
            1220, "Summer", "The warden", "At the gate", "Story Event", status="Open"
        ),
        CovenantDiaryEntry(1221, "Autumn", "A feast", "Guests from the abbey"),
        CovenantDiaryEntry(1223, "Winter", "Vis spent", "On the Aegis", "Vis"),
    ]


def _names(entries: Sequence[Choice]) -> list[str]:
    return [entry.label for entry in entries]


def _wanted(**chosen: Any) -> dict[str, Any]:
    return blank(pls.COVENANT_DIARY.filters) | chosen


def test_the_covenant_diary_is_filtered_by_category_and_years() -> None:
    entries = pls.covenant_diary_entries(_diary())
    wanted = _wanted(**{pls.CATEGORY: "Vis", pls.YEAR: (1221, None)})
    found = pls.matching(pls.COVENANT_DIARY, entries, "", wanted)
    assert _names(found) == ["Vis spent"]


def test_a_line_with_no_category_is_no_category() -> None:
    entries = pls.covenant_diary_entries(_diary())
    wanted = _wanted(**{pls.CATEGORY: pls.NO_CATEGORY})
    assert _names(pls.matching(pls.COVENANT_DIARY, entries, "", wanted)) == ["A feast"]


def test_the_entries_are_newest_first_each_keeping_its_place_in_the_diary() -> None:
    entries = pls.covenant_diary_entries(_diary())
    assert [entry.value for entry in entries] == [3, 2, 1, 0]


def test_a_line_kept_from_the_players_is_not_listed_for_them() -> None:
    saga = everything_saga()
    secret = next(n for n in saga.neighbours if viewing.can_be_unknown(n))
    secret.known = False
    diary = [
        *_diary(),
        CovenantDiaryEntry(1224, "Spring", "Hidden", story_id=secret.id),
    ]
    viewing.use(viewing.TABLE_VIEWER, saga)
    try:
        listed = pls.covenant_diary_entries(diary)
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert "Hidden" not in _names(listed)
    assert "Hidden" in _names(pls.covenant_diary_entries(diary))


def test_the_covenant_diary_keeps_its_own_filters() -> None:
    assert pls.PAGE_LISTS["covenant_diary"] is pls.COVENANT_DIARY
    assert [f.name for f in pls.COVENANT_DIARY.filters] == [
        pls.CATEGORY,
        pls.YEAR,
        pls.SEASON,
    ]
