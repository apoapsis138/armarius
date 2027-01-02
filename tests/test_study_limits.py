"""What single Virtues and Flaws give to a season's study, and where they stop it
(DE pp. 75-146)."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pytest
from conftest import MAY_CAST, assert_refused_unchanged, new_saga, writer_on
from lesson_kit import AWARENESS, HALL, HOME, LATIN, person, scores
from season_kit import SPRING, THEORY, advance, planning, plans

from armarius.calendarium import SeasonYear
from armarius.commands import Applied, Command, Desk, SingleWriter, UndoAdvance
from armarius.records import (
    AbilityXp,
    Activity,
    ActivityName,
    Art,
    Book,
    Character,
    Chosen,
    PlanSubject,
    TakenEntry,
)
from armarius.store import SagaReader

SUMMER, AUTUMN, WINTER = (
    SeasonYear("Summer", 1220),
    SeasonYear("Autumn", 1220),
    SeasonYear("Winter", 1220),
)
NEXT_SPRING = SeasonYear("Spring", 1221)
FOUR_FORMS: tuple[Art, ...] = ("animal", "corpus", "herbam", "vim")


def taken(vf_id: str, **choices: str) -> TakenEntry:
    return TakenEntry(
        id=vf_id,
        copy_id=vf_id,
        choices=tuple(
            Chosen(blank=blank.replace("_", " "), value=value)
            for blank, value in choices.items()
        ),
    )


ELEMENTAL = taken("vf_elemental_magic")
INSIGHT = taken("vf_secondary_insight")
ONCE = taken("vf_master_of_none")


def magus(*held: TakenEntry, **said: Any) -> Character:
    """One who can read a Latin book and learn an Art."""
    usual: dict[str, Any] = {
        "type": "magus",
        "abilities": scores(dead_language=4, artes_liberales=1, magic_theory=3),
        "covenant_id": "home",
    }
    return person(
        "marcus", "Marcus", virtues_and_flaws=(*MAY_CAST, *held), **(usual | said)
    )


def about(subject: PlanSubject, quality: int = 13) -> Book:
    return Book(
        id="summa",
        title="On One Thing",
        kind="summa",
        subject=subject,
        quality=quality,
        level=20,
        language="Latin",
        covenant_id="home",
    )


def art(name: Art) -> PlanSubject:
    return PlanSubject(art=name)


def reads(subject: PlanSubject, **said: Any) -> dict[str, Any]:
    """What to ask of a season with the one book there is."""
    activity = Activity(name="reading", subjects=(subject,), **said)
    return {"activity": activity, "book_id": "summa"}


def watches(*subjects: PlanSubject) -> dict[str, Any]:
    return {"activity": Activity(name="exposure", subjects=subjects)}


def done(writer: SingleWriter, asked: Command | UndoAdvance) -> None:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result


def gained(path: Path, season: SeasonYear = SPRING) -> dict[str, int]:
    """What that season gave, by the Art or the Ability's id."""
    (plan,) = (
        each for each in plans(path) if SeasonYear(each.season, each.year) == season
    )
    return {g.subject.art or g.subject.ability_id or "": g.xp for g in plan.gains}


def spent(
    tmp_path: Path, who: Character, asked: dict[str, Any], *books: Book
) -> dict[str, int]:
    """What Spring gave them, spent so."""
    path = new_saga(tmp_path, HALL, HOME, who, *books)
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **asked))
        assert isinstance(advance(writer, path), Applied)
    return gained(path)


def the_same(arts: Iterable[Art], xp: int) -> dict[str, int]:
    return dict.fromkeys(arts, xp)


def test_elemental_magic_shares_half_the_source_quality_and_undo_takes_it_back(
    tmp_path: Path,
):
    """The book's own example: 13 gives 7 (DE p. 77). "If a source directly grants
    experience points, nothing modifies the number" (DE p. 376), so an Affinity
    raises only what is studied."""
    who = magus(ELEMENTAL, taken("vf_affinity_with_art", art="auram"))
    path = new_saga(tmp_path, HALL, HOME, who, about(art("ignem")))
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), **reads(art("ignem"))))
        assert isinstance(advance(writer, path), Applied)
        assert gained(path) == {"ignem": 13} | the_same(("aquam", "auram", "terram"), 7)
        with SagaReader.open(path) as saga:
            arts = saga.get(Character, "marcus").record.arts
        assert {each.art: each.xp for each in arts}["terram"] == 7
        done(writer, UndoAdvance(actor=Desk()))
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "marcus").record == who


@pytest.mark.parametrize(
    ("asked", "gave"),
    [
        (watches(art("ignem")), {"ignem": 2, "aquam": 1, "auram": 1, "terram": 1}),
        # Split between two, it is dedicated to neither.
        (watches(art("ignem"), THEORY), {"ignem": 1, "ab_magic_theory": 1}),
        (watches(art("corpus")), {"corpus": 2}),
    ],
)
def test_what_exposure_gives_one_with_elemental_magic(
    tmp_path: Path, asked: dict[str, Any], gave: dict[str, int]
):
    assert spent(tmp_path, magus(ELEMENTAL), asked) == gave


def test_magian_lineage_shares_with_its_other_abilities_but_none_they_cant_use(
    tmp_path: Path,
):
    """DE p. 92: experience for a Supernatural Ability they have no access to is
    lost."""
    lineage = taken(
        "vf_major_magian_lineage",
        first_ability="ab_magic_theory",
        second_ability="ab_magic_lore",
        third_ability="ab_second_sight",
    )
    gave = spent(tmp_path, magus(lineage), reads(THEORY), about(THEORY))
    assert gave == {"ab_magic_theory": 13, "ab_magic_lore": 7}


@pytest.mark.parametrize(
    ("studied", "picks", "gave"),
    [
        ("creo", FOUR_FORMS, {"creo": 13} | the_same(FOUR_FORMS, 1)),
        ("creo", FOUR_FORMS[:3], None),
        ("creo", (*FOUR_FORMS, "mentem"), None),
        ("vim", ("creo", "rego"), {"vim": 13, "creo": 1, "rego": 1}),
        ("vim", ("creo",), None),
        ("vim", (), None),
    ],
)
def test_secondary_insight_gives_one_in_each_art_picked_and_wants_them_all(
    tmp_path: Path, studied: Art, picks: tuple[Art, ...], gave: dict[str, int] | None
):
    """DE pp. 106-107. An Affinity doesn't raise the one."""
    who = magus(INSIGHT, taken("vf_affinity_with_art", art="corpus"))
    asked = reads(art(studied), secondary_insight_arts=picks)
    if gave is not None:
        assert spent(tmp_path, who, asked, about(art(studied))) == gave
        return
    path = new_saga(tmp_path, HALL, HOME, who, about(art(studied)))
    with writer_on(path) as writer:
        refused = planning(path, Desk(), **asked)
        assert_refused_unchanged(writer, path, refused, match="Secondary Insight")


def test_secondary_insight_is_only_for_who_has_it_and_an_art_they_are_taught(
    tmp_path: Path,
):
    odd: tuple[tuple[ActivityName, PlanSubject, tuple[Art, ...]], ...] = (
        ("exposure", art("creo"), FOUR_FORMS),
        ("reading", AWARENESS, FOUR_FORMS),
        ("reading", art("creo"), ("vim", "vim", "corpus", "animal")),
        ("reading", art("creo"), ("rego", "vim", "corpus", "animal")),
    )
    for name, subject, picks in odd:
        with pytest.raises(ValueError):
            Activity(name=name, subjects=(subject,), secondary_insight_arts=picks)
    path = new_saga(tmp_path, HALL, HOME, magus(), about(art("creo")))
    with writer_on(path) as writer:
        asked = reads(art("creo"), secondary_insight_arts=FOUR_FORMS)
        refused = planning(path, Desk(), **asked)
        assert_refused_unchanged(writer, path, refused, match="Secondary Insight")


def test_master_of_none_improves_each_thing_by_study_once_a_year(tmp_path: Path):
    """DE pp. 136-137."""
    path = new_saga(tmp_path, HALL, HOME, magus(ONCE), about(THEORY))
    says = "Master of None"
    with writer_on(path) as writer:
        run = planning(path, Desk(), times=2, **watches(THEORY))
        assert_refused_unchanged(writer, path, run, match=says)
        done(writer, planning(path, Desk(), SUMMER, **watches(THEORY, AWARENESS)))
        early = planning(path, Desk(), **reads(THEORY))
        assert_refused_unchanged(writer, path, early, match=says)
        done(writer, planning(path, Desk(), **watches(LATIN)))
        for _ in range(3):
            assert isinstance(advance(writer, path), Applied)
        assert gained(path, SUMMER) == {"ab_magic_theory": 1, "ab_awareness": 1}
        # A magus with no plan goes on with what is still to be improved.
        assert gained(path, AUTUMN) == {"ab_artes_liberales": 2}
        late = planning(path, Desk(), WINTER, **watches(AWARENESS))
        assert_refused_unchanged(writer, path, late, match=says)
        done(writer, planning(path, Desk(), NEXT_SPRING, **watches(THEORY)))


def test_master_of_none_goes_on_until_done_a_year_later(tmp_path: Path):
    nearly = AbilityXp(id="ab_awareness", xp=2)
    who = magus(ONCE, abilities=(*magus().abilities, nearly))
    path = new_saga(tmp_path, HALL, HOME, who)
    with writer_on(path) as writer:
        done(writer, planning(path, Desk(), until=1, **watches(AWARENESS)))
        assert len(plans(path)) == 1
        assert isinstance(advance(writer, path), Applied)
    more = [SeasonYear(p.season, p.year) for p in plans(path) if not p.applied]
    assert more == [NEXT_SPRING]
