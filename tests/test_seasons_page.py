"""The Seasons page at the port: which seasons were played, what each gave, and
what one viewer may know of it."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import MAY_CAST, new_saga, writer_on
from hypothesis import example, given
from hypothesis import strategies as st
from rules_kit import wound
from season_kit import STUDY, THEORY, advance, plans

from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Desk, UndoAdvance
from armarius.port.pages import PageAsk, read_page
from armarius.port.seasons_page import (
    PlayedPart,
    SeasonsView,
    chapters_of,
    seasons_view,
)
from armarius.records import (
    AbilityXp,
    Activity,
    ArtXp,
    Book,
    Character,
    Covenant,
    Disclosure,
    Grant,
    Place,
    PlanGain,
    PlanSubject,
    SagaDate,
    SeasonPlan,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore

CATALOG = load_definitive_edition()
ANA, BEN = Viewer("ana", "player"), Viewer("ben", "player")
SG, OTHER = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
CREO = PlanSubject(art="creo")
READS = Activity(name="reading", subjects=(CREO,))
OCCITAN = PlanSubject(ability_id="ab_living_language", detail="Occitan")
TAUGHT = Activity(name="taught", subjects=(THEORY,))

MARCUS = Character(
    id="marcus",
    name="Marcus",
    type="magus",
    owner="ana",
    known=True,
    virtues_and_flaws=MAY_CAST,
    arts=(ArtXp(art="creo", xp=21),),
)
JOCOSA = Character(
    id="jocosa", name="Jocosa", type="companion", owner="ben", known=True
)
GUNTER = Character(
    id="gunter",
    name="Gunter",
    type="grog",
    known=True,
    abilities=(AbilityXp(id="ab_athletics", xp=5),),
)
#: Nobody but the storyguide `other` knows of these.
HIDDEN = Character(id="hidden", name="SECRET-GROG", type="grog", storyguide_id="other")
MASTER = Character(id="master", name="SECRET-MASTER", storyguide_id="other")
TOWER = Place(id="tower", name="SECRET-TOWER", storyguide_id="other")
TAKEN = SagaDate(year=1219, month=12, day=2)
#: Its first Recovery roll fell due a week later, and nobody has made it.
HURT = replace(wound("Light"), day_taken=TAKEN, interval_from=TAKEN)


def book(title: str, holder: Character, **said: Any) -> Book:
    asked: dict[str, Any] = {
        "id": title.lower(),
        "title": title,
        "kind": "summa",
        "subject": CREO,
        "quality": 11,
        "level": 15,
        "language": "Latin",
        "character_id": holder.id,
    }
    return Book(**asked | said)


def gain(xp: int, subject: PlanSubject = THEORY) -> tuple[PlanGain, ...]:
    return (PlanGain(subject=subject, xp=xp),)


def played(who: Character, year: int = 1219, **said: Any) -> SeasonPlan:
    asked: dict[str, Any] = {"season": "Winter", "activity": STUDY, "applied": True}
    asked |= said
    at = f"{who.id}-{year}-{asked['season']}".lower()
    return SeasonPlan(id=at, character_id=who.id, year=year, **asked)


def by_default(who: Character, year: int = 1219, **said: Any) -> SeasonPlan:
    return played(who, year, work_excused=True, **said)


def page(path: Path, viewer: Viewer = DESKTOP, year: int | None = None) -> SeasonsView:
    with SagaReader.open(path) as saga:
        return seasons_view(saga, viewer, CATALOG, year=year)


def parts(view: SeasonsView, at: int = 0) -> dict[str, PlayedPart]:
    """What the year's season at that place says, the last one played first."""
    return {each.key: each for each in view.seasons[at].parts}


def cells(part: PlayedPart) -> list[tuple[str, ...]]:
    assert part.listed is not None
    return [each.cells for each in part.listed.entries]


# --- What a viewer may not know ---


def test_a_hidden_character_changes_nothing_a_player_is_shown(tmp_path: Path):
    here = (MARCUS, JOCOSA, GUNTER, played(MARCUS), by_default(GUNTER))
    hidden = (
        replace(HIDDEN, wounds=(HURT,)),
        by_default(HIDDEN),
        by_default(HIDDEN, 1219, season="Autumn"),
        by_default(HIDDEN, 1201),
    )
    shown: list[SeasonsView] = []
    for name, records in (("without", here), ("with", (*here, *hidden))):
        folder = tmp_path / name
        folder.mkdir()
        path = new_saga(folder, *records)
        shown += [page(path, each, 1201) for each in (ANA, BEN, SG)]
    assert shown[:3] == shown[3:]
    # The one storyguide who runs them is shown it all.
    theirs = page(path, OTHER, 1201)
    assert [each.title for each in theirs.seasons] == ["Winter 1201"]
    assert cells(parts(theirs)["others"])[0][0] == "SECRET-GROG"


@pytest.mark.parametrize("viewer", [ANA, BEN, SG, OTHER])
def test_what_they_did_names_no_book_teacher_or_place_its_reader_cant_know(
    tmp_path: Path, viewer: Viewer
):
    """A book still being written or copied is for the player of the character
    at work on it, whoever wrote it, and whichever storyguide runs its holder."""
    written = book("UNFINISHED-SUMMA", JOCOSA, points=3, maker_id="jocosa")
    copied = book("UNFINISHED-COPY", JOCOSA, points=3, author_id="jocosa")
    hidden = book("SECRET-BOOK", HIDDEN)
    path = new_saga(
        tmp_path,
        *(MARCUS, JOCOSA, GUNTER, HIDDEN, MASTER, TOWER, written, copied, hidden),
        played(MARCUS, book_id=hidden.id, activity=READS, place_id="tower"),
        played(JOCOSA, book_id=written.id, activity=READS),
        played(JOCOSA, season="Autumn", book_id=copied.id, activity=READS),
        played(GUNTER, teacher_id="master", activity=TAUGHT, place_id="tower"),
    )
    said = repr(page(path, viewer))
    assert ("UNFINISHED-COPY" in said) == (viewer not in (ANA, BEN))
    assert ("UNFINISHED-SUMMA" in said) == (viewer != ANA)
    assert ("SECRET-BOOK" in said) == (viewer == OTHER)
    assert ("SECRET-MASTER" in said) == (viewer == OTHER)
    # A Place isn't named to anyone.
    assert "SECRET-TOWER" not in said
    did = {row[0]: row[1] for row in cells(parts(page(path, viewer))["table"])}
    if viewer == ANA:
        assert did == {"Gunter": "Taught", "Jocosa": "Reading", "Marcus": "Reading"}


def test_a_player_told_a_hidden_teachers_name_has_it_here_too(tmp_path: Path):
    lesson = played(MARCUS, teacher_id="master", activity=TAUGHT)
    path = new_saga(tmp_path, MARCUS, MASTER, lesson)
    with SagaStore.open(path) as store, store.write() as tx:
        tx.disclose(Disclosure(record_id="master", player_id=ANA.id))
    for viewer, did in ((ANA, "Taught by SECRET-MASTER"), (BEN, "Taught")):
        assert cells(parts(page(path, viewer))["table"])[0][1] == did


def test_a_player_reads_what_a_season_gave_of_their_own_characters_alone(
    tmp_path: Path,
):
    path = new_saga(
        tmp_path,
        *(MARCUS, JOCOSA, GUNTER),
        played(MARCUS, activity=READS, gains=gain(11, CREO)),
        played(JOCOSA, gains=gain(5)),
        by_default(GUNTER, gains=gain(2)),
    )
    shown = {each: parts(page(path, each)) for each in (ANA, SG)}
    assert cells(shown[ANA]["table"]) == [
        ("Jocosa", "Exposure", "", ""),
        ("Marcus", "Reading", "Creo +11 xp", "Creo 4 \u2192 6"),
    ]
    assert cells(shown[ANA]["others"]) == [("Gunter", "Grog", "Exposure", "")]
    assert cells(shown[SG]["others"])[0][-1] == "Magic Theory +2 xp"
    assert cells(shown[SG]["table"])[0][2] == "Magic Theory +5 xp"


# --- What a season says ---


def test_what_still_waits_from_a_season_links_to_what_settles_it(tmp_path: Path):
    hurt = replace(JOCOSA, wounds=(HURT,))
    path = new_saga(
        tmp_path, MARCUS, hurt, played(MARCUS), played(MARCUS, season="Autumn")
    )
    for viewer in (BEN, SG):
        winter, autumn = page(path, viewer).seasons
        (link,) = winter.parts[0].links
        assert (winter.parts[0].title, link.label) == (
            "To settle",
            "\u261e Jocosa: Light Wound, a Recovery roll waiting",
        )
        with SagaReader.open(path) as saga:
            assert link.form.request(saga, viewer, CATALOG) is not None
        assert "to_settle" not in {each.key for each in autumn.parts}
    assert "to_settle" not in parts(page(path, ANA))


def test_only_what_nobody_planned_is_told_in_one_line(tmp_path: Path):
    planned = replace(GUNTER, id="planned", name="Ada")
    lesson = replace(GUNTER, id="lesson", name="Berta")
    path = new_saga(
        tmp_path,
        *(MARCUS, GUNTER, planned, lesson),
        by_default(MARCUS),
        by_default(GUNTER),
        played(planned),
        played(lesson, activity=TAUGHT, work_excused=True, missed=True),
        by_default(GUNTER, season="Autumn"),
        by_default(planned, season="Autumn"),
        # Only a plan is given a Source Quality.
        by_default(
            lesson,
            season="Autumn",
            activity=Activity(name="practice", subjects=(OCCITAN,)),
            source_quality=8,
        ),
    )
    winter, autumn = page(path).seasons
    assert [each.key for each in winter.parts] == ["table", "others"]
    assert [row[:2] for row in cells(winter.parts[0])] == [
        ("Ada", "Exposure"),
        ("Berta", "Taught: couldn't be done"),
        ("Marcus", "Exposure"),
    ]
    assert winter.parts[1].title == "1 other followed their default plan"
    table, others = autumn.parts
    assert [row[:2] for row in cells(table)] == [("Berta", "Practice")]
    assert others.title == "2 others followed their default plan"
    assert others.is_folded


def test_scores_that_rose_are_told_as_they_stood_at_that_season(tmp_path: Path):
    latin = AbilityXp(id="ab_magic_theory", xp=22)
    learned = replace(MARCUS, abilities=(latin,), arts=(ArtXp(art="creo", xp=6),))
    path = new_saga(
        tmp_path,
        learned,
        played(MARCUS, 1218, season="Autumn", gains=gain(5)),
        played(MARCUS, 1218, gains=gain(3)),
        played(MARCUS, 1219, gains=gain(7)),
        played(MARCUS, 1219, season="Autumn", gains=gain(90, CREO)),
    )
    winter, autumn = (parts(page(path, year=1218), at) for at in (0, 1))
    assert cells(winter["table"])[0][-1] == "Magic Theory 1 \u2192 2"
    assert cells(autumn["table"])[0][-1] == "None"
    # Someone took experience away by hand since, and it is only told as none.
    assert cells(parts(page(path), 1)["table"])[0][-1] == "Creo 0 \u2192 3"


def test_what_was_given_free_is_never_taken_off_a_score(tmp_path: Path):
    given = Grant(reason="Given", book="House Rules", page=9)
    theory = AbilityXp(id="ab_magic_theory", xp=6, granted_xp=5, grants=(given,))
    learned = replace(MARCUS, abilities=(theory,))
    path = new_saga(tmp_path, learned, played(MARCUS, gains=gain(2)))
    assert cells(parts(page(path))["table"])[0][-1] == "None"


def test_one_who_has_died_keeps_their_row(tmp_path: Path):
    died = SagaDate(year=1220, month=1, day=5)
    dead = replace(JOCOSA, dead_on=died, death_cause="injury")
    path = new_saga(tmp_path, dead, played(JOCOSA))
    assert cells(parts(page(path, ANA))["table"])[0][0] == "Jocosa"


def test_an_odd_year_turns_to_the_last_one_played(tmp_path: Path):
    path = new_saga(
        tmp_path,
        *(MARCUS, GUNTER, Covenant(id="cov", name="Durenmar", known=True)),
        *(played(MARCUS, year, season="Autumn") for year in (1217, 1219)),
        # Worked out for a season the date has since been put back before.
        played(MARCUS, 1221),
    )
    shown = {year: page(path, ANA, year) for year in (None, 1217, 1218, 1221, -5)}
    assert [each.shown for each in shown.values()] == [1219, 1217, 1219, 1219, 1219]
    view = shown[None]
    assert view.subtitle == "Durenmar  \u00b7  Spring 1220"
    assert [each.title for each in view.chapters] == ["1219", "1217"]
    assert [each.title for each in view.seasons] == ["Autumn 1219"]
    assert [(each.label, each.value) for each in view.summary.facts] == [
        ("Covenants", "1"),
        ("Characters", "2"),
    ]
    with SagaReader.open(path) as saga:
        asked = read_page(saga, ANA, CATALOG, PageAsk(kind="seasons", year=1217))
        assert asked.view == shown[1217]


def test_a_saga_with_nothing_played_has_no_chapters(tmp_path: Path):
    view = page(new_saga(tmp_path, MARCUS))
    assert (view.chapters, view.shown, view.seasons) == ((), None, ())


# --- Decades ---


@pytest.mark.parametrize(
    ("many", "chapters"), [(1, 1), (10, 10), (11, 2), (99, 18), (100, 19), (101, 11)]
)
def test_every_ten_finished_years_fold_into_a_decade(many: int, chapters: int):
    found = chapters_of(range(1208, 1208 + many))
    assert len(found) == chapters
    if many == 11:
        assert [each.title for each in found] == ["1218", "1208\u20131217"]


@given(st.sets(st.integers(1, 9999), max_size=300))
@example(set(range(1208, 1308)))
@example({1208, 1219, 1260})
def test_every_year_played_is_in_one_chapter_and_ten_at_most_have_their_own(
    years: set[int],
):
    found = chapters_of(years)
    held = [year for each in found for year in each.years]
    assert sorted(held) == sorted(years)
    assert sum(not each.is_decade for each in found) <= 10
    firsts = [each.years[0] for each in found]
    assert firsts == sorted(firsts, reverse=True)
    for each in found:
        if each.is_decade:
            assert (each.years[0] - min(years)) // 10 == (
                each.years[-1] - min(years)
            ) // 10


@pytest.mark.parametrize("first", [1120, 1210])
def test_undo_advance_unfolds_the_decade_its_season_began(tmp_path: Path, first: int):
    """A saga begun in Autumn: its short first year is one of the ten."""
    path = new_saga(
        tmp_path,
        GUNTER,
        *(by_default(GUNTER, year, season="Autumn") for year in range(first, 1220)),
    )
    with writer_on(path) as writer:
        before = page(path).chapters
        assert isinstance(advance(writer, path), Applied)
        after = page(path)
        assert (after.shown, after.chapters[0].title) == (1220, "1220")
        assert len(after.chapters) == 1 + (1220 - first) // 10
        with SagaReader.open(path) as saga:
            now = saga.change_counter
        undo = UndoAdvance(actor=Desk(), confirm_at=now)
        assert isinstance(writer.submit(undo).result(10), Applied)
        assert page(path).chapters == before
    assert len(before) == 9 + (1220 - first) // 10
    assert not any(each.applied and each.year == 1220 for each in plans(path, "gunter"))
