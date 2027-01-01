"""How many seasons of work a year asks of whom, by the page that says so, and
what may be planned beside them (DE p. 376)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on
from season_kit import SPRING, advance, planning, plans

from armarius.calendarium import SeasonYear
from armarius.catalog import Catalog, load_definitive_edition
from armarius.commands import (
    Applied,
    Command,
    Desk,
    PlanSeason,
    RecordsRead,
    SetDefaultPlan,
)
from armarius.commands.season_work import when
from armarius.records import (
    AbilityXp,
    Activity,
    Character,
    CharacterType,
    PlanSubject,
    SagaDate,
    SagaInfo,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    seasons,
    seasons_of_work,
    teaching_use,
    too_little_work,
)
from armarius.rules.taking import also_holding
from armarius.store import SagaReader

STUDY = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_awareness"),))
#: A year someone with Fluctuating Fortune is Wealthy in, and the next.
RICH, POOR = 1220, 1221


def holding(*held: str, type: CharacterType = "companion") -> RuleContext:
    entries = tuple(TakenEntry(id=f"vf_{each}", copy_id=each) for each in held)
    who = Character(id="ann", name="Ann", type=type, virtues_and_flaws=entries)
    return RuleContext(
        saga=SagaInfo(name="Durenmar", date=SagaDate(year=1220, month=3, day=1)),
        character=who,
        aura=NO_AURA,
        catalog=load_definitive_edition(),
    )


@pytest.mark.parametrize(
    ("held", "work", "free"),
    [
        ((), 2, 2),  # p. 376
        (("wealthy",), 1, 3),  # p. 115
        (("poor",), 3, 1),  # p. 141
        (("license_of_absence",), 1, 3),  # p. 91
        (("license_of_absence", "wealthy"), 0, 4),  # p. 91
        (("license_of_absence", "poor"), 2, 2),  # p. 91
        (("regular",), 2, 1),  # p. 143
        (("regular", "wealthy"), 1, 2),  # p. 143
        (("regular", "poor"), 3, 0),  # p. 143
        (("servant_of_the_land",), 3, 1),  # p. 144
        (("landed_noble",), 2, 2),  # p. 89
        (("landed_noble", "wealthy"), 0, 4),  # p. 89
        (("landed_noble", "poor"), 4, 0),  # p. 89
        (("muqta",), 2, 2),  # p. 99
        (("muqta", "wealthy"), 0, 4),  # p. 99
        (("muqta", "poor"), 4, 0),  # p. 99
        (("landed_noble", "wealthy", "license_of_absence"), 0, 4),  # p. 91
        (("landed_noble", "poor", "servant_of_the_land"), 4, 0),  # p. 376
        (("redcap",), 2, 2),  # p. 105
        (("lone_redcap",), 2, 2),  # p. 91
        (("lone_redcap", "wealthy"), 1, 3),  # p. 91
        (("lone_redcap", "poor"), 3, 1),  # p. 91
        (("magister_in_artibus",), 2, 2),  # p. 93
        (("magister_in_artibus", "wealthy"), 1, 3),  # p. 93
        (
            ("magister_in_artibus", "poor"),
            3,
            1,
        ),  # p. 93, "genuinely free in the summer"
        (("magister_in_medicina",), 2, 2),  # p. 94
        (("doctor_in_faculty",), 2, 2),  # p. 76
        (("master_bard",), 2, 2),  # p. 96
        (("town_magistrate",), 2, 2),  # p. 113
        (("university_grammar_teacher",), 2, 2),  # p. 114
    ],
)
def test_what_a_year_asks_of_someone_who_isnt_a_magus(
    held: tuple[str, ...], work: int, free: int
):
    owed = seasons_of_work(holding(*held), 1220)
    assert (owed.work.total, owed.free) == (work, free)


@pytest.mark.parametrize(
    ("held", "work", "free"),
    [
        (("hermetic_magus",), 0, 4),  # p. 376
        (("hermetic_magus", "regular"), 0, 3),  # p. 143
        (("hermetic_magus", "servant_of_the_land"), 1, 3),  # p. 144
        (("hermetic_magus", "magister_in_artibus"), 2, 2),  # p. 93
        (("hermetic_magus", "magister_in_medicina"), 2, 2),  # p. 94
        (("hermetic_magus", "doctor_in_faculty"), 2, 2),  # p. 76
    ],
)
def test_what_a_year_asks_of_a_magus(held: tuple[str, ...], work: int, free: int):
    owed = seasons_of_work(holding(*held, type="magus"), 1220)
    assert (owed.work.total, owed.free) == (work, free)


def test_no_work_is_asked_of_a_type_the_catalog_says_nothing_of():
    magus = replace(holding(type="magus"), catalog=Catalog({}))
    assert seasons_of_work(magus, 1220).work.total == 0


def test_a_fluctuating_fortune_is_wealthy_one_year_and_poor_the_next():
    """DE p. 130. What else turns on either turns with it."""
    ann = holding("fluctuating_fortune")
    assert [seasons_of_work(ann, year).work.total for year in (RICH, POOR)] == [1, 3]
    assert seasons_of_work(ann, RICH + 2).work.total == 1
    noble = holding("fluctuating_fortune", "landed_noble")
    assert [seasons_of_work(noble, year).work.total for year in (RICH, POOR)] == [0, 4]
    wealthy = seasons_of_work(ann, RICH).work.lines[-1]
    assert (wealthy.label, wealthy.amount, wealthy.citation.page) == (
        "Wealthy",
        -1,
        115,
    )


def spending_as(monkeypatch: pytest.MonkeyPatch, *uses: seasons.SeasonUse) -> None:
    """Have each plan in turn be of a season used so."""
    each = iter(uses)
    doing = replace(seasons.ACTIVITIES["exposure"], use=lambda _: next(each))
    monkeypatch.setattr(seasons, "ACTIVITIES", {"exposure": doing})


@pytest.mark.parametrize(
    ("held", "uses", "said"),
    [
        ((), ("free", "free", "work", "work"), ""),
        (
            (),
            ("free", "free", "free"),
            "Ann owes 2 seasons of work in 1220, and this would leave 1.",
        ),
        # Worship is one of their free seasons, and no season of work.
        (("regular",), ("free", "worship"), ""),
        (
            ("regular",),
            ("free", "free"),
            "Ann owes 2 seasons of work and 1 season of worship in 1220, and this "
            "would leave 2.",
        ),
        (("regular", "poor"), ("worship", "work"), ""),
        # Nor is there a season for it beside four of work.
        (
            ("landed_noble", "poor", "regular"),
            ("worship",),
            "Ann owes 4 seasons of work and 1 season of worship in 1220, and this "
            "would leave 3.",
        ),
        (
            ("landed_noble", "poor"),
            ("free",),
            "Ann owes 4 seasons of work in 1220, and this would leave 3.",
        ),
        (
            (),
            ("free", "worship", "free", "free"),
            "Ann owes 2 seasons of work in 1220, and this would leave none.",
        ),
    ],
)
def test_a_year_planned_with_too_little_work_says_what_is_owed(
    monkeypatch: pytest.MonkeyPatch,
    held: tuple[str, ...],
    uses: tuple[seasons.SeasonUse, ...],
    said: str,
):
    spending_as(monkeypatch, *uses)
    others = [STUDY] * (len(uses) - 1)
    short = too_little_work(holding(*held), 1220, STUDY, others=others)
    assert (short.words if short else "") == said


def test_what_turns_by_the_year_may_be_held_twice_or_come_from_a_pack():
    """Two entries may name the same one for a year, and a pack's id has a colon."""
    ann = holding("fluctuating_fortune")
    assert seasons_of_work(also_holding(ann, ["vf_wealthy"] * 2), RICH).work.total == 1
    assert seasons_of_work(also_holding(ann, ["pack:vf_feast"]), RICH).work.total == 1


@pytest.mark.parametrize(
    "status",
    [
        "magister_in_artibus",
        "magister_in_medicina",
        "doctor_in_faculty",
        "university_grammar_teacher",
        "master_bard",
    ],
)
def test_teaching_is_work_for_whoever_has_it_for_a_living(status: str):
    assert teaching_use(holding(status)) == "work"
    assert teaching_use(holding("town_magistrate")) == "free"


def test_planning_keeps_the_seasons_of_work_a_year_asks_for(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    """A season planned for what they please is refused if it would take one they
    owe, alone, in a run or with the rest of a run, and a run that goes on "until
    done" passes over the seasons they owe. What they do by default is work."""
    ann = Character(
        id="ann",
        name="Ann",
        type="companion",
        owner="ana",
        known=True,
        abilities=(AbilityXp(id="ab_awareness", xp=1),),
    )
    smith = Character(id="smith", name="Otto", type="companion", default_plan=STUDY)
    path = new_saga(tmp_path, ann, smith)
    owes = "Ann owes 2 seasons of work in {}, and this would leave {}."
    with writer_on(path) as writer:

        def asked(season: SeasonYear = SPRING, **said: Any) -> PlanSeason:
            doing = {"activity": STUDY} | said
            return planning(path, Desk(), season, who="ann", **doing)

        def plan(season: SeasonYear = SPRING, **said: Any) -> None:
            done = writer.submit(asked(season, **said)).result(10)
            assert isinstance(done, Applied), done

        def refused(words: str, command: Command) -> None:
            assert_refused_unchanged(
                writer, path, command, reason="invalid", match=words
            )

        # Exposure is work, however many seasons go to it.
        plan(times=4)
        free = replace(seasons.ACTIVITIES["exposure"], use=lambda _: "free")
        monkeypatch.setattr(seasons, "ACTIVITIES", {"exposure": free})
        refused(owes.format(1220, "none"), asked())
        refused(owes.format(1220, "none"), asked(later=True))
        plan(activity=None, later=True)

        late = SeasonYear("Winter", 1221)
        refused(owes.format(1222, 1), asked(late, times=4))
        plan(late, times=3)
        plan(late, activity=None, later=True)
        with SagaReader.open(path) as saga:
            read = RecordsRead(saga.versions(["ann"]))
        default = SetDefaultPlan(
            actor=Desk(), read=read, character_id="ann", activity=STUDY
        )
        assert isinstance(writer.submit(default).result(10), Applied)

        # A score of 1 is two seasons off, and one of 2 is further.
        plan(until=1)
        assert isinstance(advance(writer, path), Applied)
        assert [each.work_excused for each in plans(path, "smith")] == [True]
        plan(SeasonYear("Summer", 1220), until=2, later=True)
        assert isinstance(advance(writer, path), Applied)
        to_come = [when(each) for each in plans(path, "ann") if not each.applied]
        assert to_come == [SeasonYear("Spring", 1221)]
