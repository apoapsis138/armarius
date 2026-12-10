"""A character's and a laboratory's Diary as page lists: searched by name
and details, filtered by Activity (a blank one is No activity), by year
from and to and by Season, each Diary keeping its own filters."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from ars_magica_manager import catalog_filters as cf
from ars_magica_manager import page_lists as pls
from ars_magica_manager.catalog_filters import HIGHEST_LEVEL, LOWEST_LEVEL, LevelRange
from ars_magica_manager.commands import Choice
from ars_magica_manager.filter_state import blank
from ars_magica_manager.models import DiaryEntry


def _diary() -> list[DiaryEntry]:
    return [
        DiaryEntry(1220, "Spring", "Gathered vis", "From the oak grove", "Vis"),
        DiaryEntry(1220, "Summer", "Read Summa", "Creo, level 12", "Study"),
        DiaryEntry(1221, "Autumn", "Feast", "Guests from the abbey", ""),
        DiaryEntry(1223, "Winter", "Read Tractatus", "Of the oak", "Study"),
    ]


def _names(entries: Sequence[Choice]) -> list[str]:
    return [entry.label for entry in entries]


def _wanted(page: pls.PageList, **chosen: Any) -> dict[str, Any]:
    return blank(page.filters) | chosen


def test_a_diary_is_filtered_by_activity_and_years():
    entries = pls.diary_entries(_diary())
    page = pls.CHARACTER_DIARY
    wanted = _wanted(page, **{pls.ACTIVITY: "Study", pls.YEAR: (1221, None)})
    assert _names(pls.matching(page, entries, "", wanted)) == ["Read Tractatus"]


def test_an_entry_with_no_activity_is_no_activity():
    entries = pls.diary_entries(_diary())
    page = pls.LAB_DIARY
    wanted = _wanted(page, **{pls.ACTIVITY: pls.NO_ACTIVITY})
    assert _names(pls.matching(page, entries, "", wanted)) == ["Feast"]


def test_a_diary_is_filtered_by_season():
    entries = pls.diary_entries(_diary())
    page = pls.LAB_DIARY
    wanted = _wanted(page, **{pls.SEASON: "Summer"})
    assert _names(pls.matching(page, entries, "", wanted)) == ["Read Summa"]


def test_a_diary_is_searched_by_name_and_details():
    entries = pls.diary_entries(_diary())
    page = pls.CHARACTER_DIARY
    found = pls.matching(page, entries, "oak", blank(page.filters))
    assert _names(found) == ["Gathered vis", "Read Tractatus"]


def test_each_entry_keeps_its_place_in_the_diary():
    entries = pls.diary_entries(_diary())
    assert [entry.value for entry in entries] == [0, 1, 2, 3]


def test_a_year_range_from_after_its_end_says_so_and_passes_nothing():
    entries = pls.diary_entries(_diary())
    page = pls.CHARACTER_DIARY
    wanted = _wanted(page, **{pls.YEAR: (1223, 1220)})
    assert pls.matching(page, entries, "", wanted) == []
    assert cf.problem(page.filters, wanted) == pls.REVERSED_YEARS


def test_a_saved_year_is_read_back_whole():
    year = next(f for f in pls.CHARACTER_DIARY.filters if f.name == pls.YEAR)
    assert isinstance(year, cf.LevelRange)
    assert year.restore([1220, 1223]) == (1220, 1223)


def test_the_two_diaries_keep_their_own_filters():
    assert pls.CHARACTER_DIARY.key != pls.LAB_DIARY.key
    assert pls.PAGE_LISTS[pls.CHARACTER_DIARY.key] is pls.CHARACTER_DIARY
    assert pls.PAGE_LISTS[pls.LAB_DIARY.key] is pls.LAB_DIARY


def test_a_level_range_still_keeps_to_spell_levels():
    level = cf.LevelRange(cf.LEVEL)
    assert level.restore([-20, 400]) == (cf.LOWEST_LEVEL, cf.HIGHEST_LEVEL)
    assert level.problem((20, 10)) == cf.REVERSED_RANGE


def test_a_saved_tick_is_read_back_and_anything_else_is_clear():
    ritual = cf.Tick(cf.RITUAL)
    assert ritual.restore(True) is True
    assert ritual.restore("yes") is False


def test_fitted_years_span_the_entries_own() -> None:
    years = pls.CHARACTER_DIARY.own[1]
    assert isinstance(years, LevelRange)
    assert years.span(["1223", "1220", "1221"]) == (1220, 1223)
    # None to fit: the whole range.
    assert years.span([]) == (1, 9999)
    # Spell levels are not fitted.
    assert LevelRange("Level").span(["10"]) == (LOWEST_LEVEL, HIGHEST_LEVEL)
