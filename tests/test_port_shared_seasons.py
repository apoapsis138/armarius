"""Practice, Adventure, Worship and Other work as Plan Season asks for them, and
what its answers plan (DE pp. 376-378)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import writer_on
from lesson_kit import CATALOG, a_saga, admit, person, scores
from season_kit import SPRING, plans

from armarius.commands import Applied, SingleWriter
from armarius.port import Asked
from armarius.port.forms import ActForm, Answer
from armarius.port.plan_season import DefaultPlanForm, PlanSeasonForm
from armarius.records import (
    Activity,
    Aura,
    Character,
    Place,
    PlanSubject,
    SeasonPlan,
)
from armarius.seats import Viewer
from armarius.store import SagaReader

PLAYER, STORYGUIDE = Viewer("ana", "player"), Viewer("sg", "storyguide")
AWARENESS = PlanSubject(ability_id="ab_awareness")
BRAWL = PlanSubject(ability_id="ab_brawl")
OCCITAN = PlanSubject(ability_id="ab_living_language", detail="Occitan")
MUSIC = PlanSubject(ability_id="ab_music")
DIVINE = Aura(realm="divine", rating=3)
CHAPEL = Place(id="chapel", name="The Chapel", known=True, auras=(DIVINE,))
#: One whose Divine aura no player knows of.
GROVE = replace(
    CHAPEL, id="grove", name="The Grove", auras=(replace(DIVINE, known=False),)
)
MARCUS = person(
    "marcus",
    "Marcus",
    type="magus",
    owner="ana",
    covenant_id="home",
    abilities=scores(awareness=1, brawl=1),
)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return a_saga(tmp_path / "saga", MARCUS, CHAPEL, GROVE)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


PLAN = PlanSeasonForm(character_id="marcus", season=SPRING)


def _request(path: Path, viewer: Viewer, form: ActForm = PLAN) -> Any:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _asked(path: Path, viewer: Viewer, given: Mapping[str, Answer]) -> Asked:
    return _request(path, viewer).asked(given)


def _says(asked: Asked) -> list[tuple[str, str]]:
    """Each question, and what its field starts at."""
    said: list[tuple[str, str]] = []
    for each in asked.questions:
        named = {choice.value: choice.label for choice in each.choices}
        if each.listing:
            named = {e.key: e.alone or e.cells[0] for e in each.listing.entries}
        said.append((each.label, named.get(str(each.now), str(each.now))))
    return said


def _notes(asked: Asked) -> list[str]:
    return [each.note for each in asked.questions if each.note]


def _offered(asked: Asked, key: str) -> list[str]:
    (one,) = [each for each in asked.questions if each.key == key]
    assert one.listing
    return [each.alone or each.cells[0] for each in one.listing.entries]


def _save(
    writer: SingleWriter,
    path: Path,
    viewer: Viewer,
    given: Mapping[str, Answer],
    form: ActForm = PLAN,
) -> None:
    """Save with an answer to just what is asked, as the window does."""
    request = _request(path, viewer, form)
    asked = request.asked(given)
    assert not asked.problem, asked.problem
    answers = {each.key: each.now for each in asked.questions}
    assert isinstance(writer.submit(request.command(answers)).result(10), Applied)


def _made(path: Path) -> SeasonPlan:
    (made,) = plans(path)
    return made


def test_practice_is_shared_among_the_subjects_added(writer: SingleWriter, path: Path):
    """What is added takes the points that are left."""
    begun = {"activity": "practice"}
    asked = _asked(path, STORYGUIDE, begun)
    assert asked.problem == "Add a subject."
    assert _notes(asked) == [
        "Source Quality 4.",
        "Above 4 only where the book's cases apply.",
    ]
    assert not {"Creo", "Latin"} & set(_offered(asked, "practice:add:0"))
    assert "quality:practice" not in {
        each.key for each in _asked(path, PLAYER, begun).questions
    }

    one = begun | {"practice:add:0": "ab_brawl", "practice:for:0": 1}
    asked = _asked(path, STORYGUIDE, one)
    assert "Brawl (score 1)" not in _offered(asked, "practice:add:1")
    assert asked.problem

    both = one | {"practice:add:1": "ab_awareness"}
    asked = _asked(path, STORYGUIDE, both)
    assert _says(asked)[2:8] == [
        ("Add a subject", "Brawl (score 1)"),
        ("Points for it", "1"),
        ("Add a subject", "Awareness (score 1)"),
        ("Points for it", "3"),
        ("Add a subject", "(choose an Ability)"),
        ("Points for it", "0"),
    ]
    assert _notes(asked)[0] == "Source Quality 4, split between them."
    _save(writer, path, STORYGUIDE, both)
    made = _made(path)
    assert made.activity == Activity(
        name="practice", subjects=(BRAWL, AWARENESS), shares=(1, 3)
    )

    # Each it has is a number by its name, and 0 takes one out.
    asked = _asked(path, STORYGUIDE, {})
    assert _says(asked)[2:4] == [("Brawl", "1"), ("Awareness", "3")]
    # What was picked to practice isn't carried over to what may not teach it.
    other = _asked(path, STORYGUIDE, both | {"activity": "worship"})
    assert ("Add a subject", "(choose an Ability)") in _says(other)
    _save(writer, path, STORYGUIDE, {"practice:points:0": 0, "practice:points:1": 4})
    assert _made(path).activity == Activity(name="practice", subjects=(AWARENESS,))


def test_an_ability_with_a_blank_is_added_once_it_is_named(
    writer: SingleWriter, path: Path
):
    begun = {"activity": "practice", "practice:add:0": "ab_craft"}
    asked = _asked(path, STORYGUIDE, begun)
    assert asked.problem == "Say which type."
    (which,) = [each.key for each in asked.questions if each.label == "Which type"]
    _save(writer, path, STORYGUIDE, begun | {which: "Carpentry"})
    carpentry = PlanSubject(ability_id="ab_craft", detail="Carpentry")
    assert _made(path).activity == Activity(name="practice", subjects=(carpentry,))


def test_a_storyguide_gives_practice_more_where_the_book_does(
    writer: SingleWriter, path: Path
):
    """In a language, among those who speak it, say (DE p. 377)."""
    given = {"activity": "practice", "quality:practice": 8}
    stops = _asked(path, STORYGUIDE, given | {"practice:add:0": "ab_brawl"}).problem
    assert stops == "Practice in that isn't worth a Source Quality of 8."
    nothing = {"quality:practice": 0, "practice:add:0": "ab_brawl"}
    refused = _asked(path, STORYGUIDE, given | nothing).problem
    assert "from 4 to 8" in refused

    language = given | {"practice:add:0": "ab_living_language"}
    (which,) = [
        each.key
        for each in _asked(path, STORYGUIDE, language).questions
        if each.label.startswith("Which")
    ]
    french = language | {which: "French"}
    assert "Source Quality 8." in _notes(_asked(path, STORYGUIDE, french))
    _save(writer, path, STORYGUIDE, french)
    assert _made(path).source_quality == 8
    # A player who changes it has what was given to share out.
    assert _notes(_asked(path, PLAYER, {})) == ["Source Quality 8."]


def test_practice_is_worth_what_the_named_subjects_make_it(
    writer: SingleWriter, path: Path
):
    """Among its speakers a language is worth 8 only "until your score reaches 5",
    and a shared season is worth the lowest (DE p. 377)."""
    given = {
        "activity": "practice",
        "quality:practice": 8,
        "practice:add:0": "ab_living_language",
    }
    french = {"practice:add:0:ab_living_language": "French"}
    occitan = {"practice:add:0:ab_living_language": "Occitan"}
    assert "Source Quality 8." in _notes(_asked(path, STORYGUIDE, given | french))
    spaced = {"practice:add:0:ab_living_language": " Occitan "}
    for named in (occitan, spaced):
        assert "Source Quality 4." in _notes(_asked(path, STORYGUIDE, given | named))

    # What was given for one subject isn't for another that a player picks.
    _save(writer, path, STORYGUIDE, given | french)
    # One added with no points said has what is left, which is nothing.
    more = _asked(path, PLAYER, {"practice:add:0": "ab_brawl"})
    assert not more.problem
    assert _notes(more) == ["Source Quality 8, split between them."]
    brawl = {"practice:points:0": 0, "practice:add:0": "ab_brawl"}
    asked = _asked(path, PLAYER, brawl)
    assert not asked.problem
    assert _notes(asked) == ["Source Quality 4, split between them."]
    _save(writer, path, PLAYER, brawl)
    assert _made(path).activity == Activity(name="practice", subjects=(BRAWL,))
    assert _made(path).source_quality is None


def test_an_adventure_waits_for_its_storyguide_and_is_then_shared_out(
    writer: SingleWriter, path: Path
):
    begun = {"activity": "adventure"}
    asked = _asked(path, PLAYER, begun)
    assert [label for label, _ in _says(asked)] == [
        "Season",
        "Activity",
        "Place",
        "For",
    ]
    assert [e.cells for each in asked.tables for e in each.entries] == [
        ("The storyguide", "Not yet given"),
        ("Nothing yet", "", "", ""),
    ]
    _save(writer, path, PLAYER, begun)
    assert _made(path).activity == Activity(name="adventure")

    _save(writer, path, STORYGUIDE, {"quality:adventure": 8})
    asked = _asked(path, PLAYER, {})
    assert _notes(asked) == [
        "Source Quality 8, given by the storyguide. No more than 5 on one."
    ]
    assert "Storyguide's Ruling" not in {each.heading for each in asked.questions}
    _save(
        writer,
        path,
        PLAYER,
        {"adventure:add:0": "ab_brawl", "adventure:add:1": "ab_awareness"},
    )
    made = _made(path)
    assert made.activity == Activity(
        name="adventure", subjects=(BRAWL, AWARENESS), shares=(5, 3)
    )
    assert made.source_quality == 8
    # No more than 5 on one, and less than there is may be spent for now.
    assert _asked(path, PLAYER, {"adventure:points:0": 6}).problem
    assert not _asked(path, PLAYER, {"adventure:points:0": 0}).problem


def test_worship_is_at_a_place_whose_divine_aura_they_know(
    writer: SingleWriter, path: Path, tmp_path: Path
):
    begun = {"activity": "worship"}

    def places(viewer: Viewer) -> set[str]:
        asked = _asked(path, viewer, begun).questions
        (place,) = [each for each in asked if each.label == "Place"]
        return {each.label for each in place.choices}

    assert places(PLAYER) == {"The Chapel (Divine 3)"}
    assert places(STORYGUIDE) == {"The Chapel (Divine 3)", "The Grove (Divine 3)"}
    asked = _asked(path, PLAYER, begun)
    assert _notes(asked) == ["The Divine aura there, 3."]
    assert len(_offered(asked, "worship:add:0")) == 4
    assert "Concentration (score 0)" in _offered(asked, "worship:add:0")
    _save(writer, path, PLAYER, begun | {"worship:add:0": "ab_music"})
    made = _made(path)
    assert made.activity == Activity(name="worship", subjects=(MUSIC,))
    assert made.place_id == "chapel"

    bare = a_saga(tmp_path / "bare", MARCUS, GROVE)
    asked = _asked(bare, PLAYER, begun)
    assert asked.problem and "The Grove" not in asked.problem


def test_other_work_is_in_their_own_words(writer: SingleWriter, path: Path):
    begun = {"activity": "other"}
    assert _asked(path, PLAYER, begun).problem == "Say what they do."
    given = begun | {"what": " keeping  watch ", "first": "ab_awareness"}
    assert not _asked(path, PLAYER, given).problem
    assert _asked(path, PLAYER, given | {"what": "a" * 1000}).problem
    _save(writer, path, PLAYER, given)
    assert _made(path).activity == Activity(
        name="other", subjects=(AWARENESS,), what="keeping watch"
    )


@pytest.mark.parametrize(
    ("given", "usual"),
    [
        (
            {"activity": "practice", "practice:add:0": "ab_brawl"},
            Activity(name="practice", subjects=(BRAWL,)),
        ),
        (
            {"activity": "other", "what": "farming", "first": "ab_awareness"},
            Activity(name="other", subjects=(AWARENESS,), what="farming"),
        ),
    ],
)
def test_practice_and_other_work_can_be_what_they_do_by_default(
    writer: SingleWriter, path: Path, given: Mapping[str, Answer], usual: Activity
):
    form = DefaultPlanForm(character_id="marcus")
    _save(writer, path, STORYGUIDE, given, form)
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "marcus").record.default_plan == usual
    again = _request(path, STORYGUIDE, form).asked({})
    assert not again.problem
