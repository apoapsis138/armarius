"""Practice, Adventure, Worship and Other work: who says what of them, what each
gives by the page that says so, and what holds a season that can't end yet (DE pp.
376-378)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, diary_read, writer_on
from lesson_kit import ANA, BEN, CATALOG, SG, a_saga, admit, done, person, scores
from season_kit import SPRING, advance, planning, plans

from armarius.calendarium import SeasonYear
from armarius.commands import (
    Applied,
    Desk,
    EditPlace,
    PlanSeason,
    RecordsRead,
    SeasonRuling,
    SetDefaultPlan,
    SingleWriter,
    UndoAdvance,
)
from armarius.commands.place_auras import church_quality
from armarius.records import (
    Activity,
    Aura,
    BadField,
    Character,
    DaysHurt,
    Place,
    PlanGain,
    PlanSubject,
    SagaDate,
    SagaInfo,
    SeasonPlan,
    TakenEntry,
)
from armarius.remote.protocol import (
    PlanSeasonMsg,
    PlanSeasonRuledMsg,
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    TimeLost,
    default_activity,
    season_gains,
    season_hindrance,
    season_use,
    time_lost,
    words_of_lost,
)
from armarius.seats import Viewer
from armarius.store import SagaReader


def ability(name: str, detail: str = "") -> PlanSubject:
    return PlanSubject(ability_id=f"ab_{name}", detail=detail)


AWARENESS, BRAWL, STEALTH = ability("awareness"), ability("brawl"), ability("stealth")
OCCITAN = ability("living_language", "Occitan")
PROVENCE = ability("area_lore", "Provence")
CARPENTRY = ability("craft", "Carpentry")
MUSIC, CONCENTRATION = ability("music"), ability("concentration")
HOLINESS = ability("sense_holiness_and_unholiness")

SUMMER = SeasonYear("Summer", 1220)
WAITING = Activity(name="adventure")
MENDING = Activity(name="other", subjects=(CARPENTRY,), what="mending the chapel roof")


def practice(*subjects: PlanSubject, shares: tuple[int, ...] = ()) -> Activity:
    return Activity(name="practice", subjects=subjects, shares=shares)


def adventure(*said: tuple[PlanSubject, int]) -> Activity:
    return Activity(
        name="adventure",
        subjects=tuple(each for each, _ in said),
        shares=tuple(points for _, points in said),
    )


def worship(*subjects: PlanSubject, shares: tuple[int, ...] = ()) -> Activity:
    return Activity(name="worship", subjects=subjects, shares=shares)


SHARED = adventure((AWARENESS, 5), (BRAWL, 3))

CHAPEL = Place(
    id="chapel", name="The Chapel", known=True, auras=(Aura(realm="divine", rating=3),)
)
#: A Divine aura that only its storyguide knows is weaker than another there.
CAVE = Place(
    id="cave",
    name="The Cave",
    known=True,
    auras=(
        Aura(realm="divine", rating=3),
        Aura(realm="infernal", rating=5, known=False),
    ),
)
#: One whose Divine aura no player knows of.
GROVE = Place(
    id="grove",
    name="The Grove",
    known=True,
    auras=(Aura(realm="divine", rating=4, known=False),),
)
SHRINE = replace(CHAPEL, id="shrine", name="The Shrine", known=False)
#: A magus, who owes no seasons of work.
MARCUS = person(
    "marcus",
    "Marcus",
    type="magus",
    owner="ana",
    covenant_id="home",
    abilities=scores(awareness=1),
)
HUGO = person("hugo", "Hugo", type="grog", known=True, abilities=scores(brawl=1))
JULIA = person("julia", "Julia", owner="ben", known=True)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return a_saga(tmp_path / "saga", MARCUS, JULIA, HUGO, CHAPEL, CAVE, GROVE, SHRINE)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        admit(single)
        yield single


def give_the_chapel(
    writer: SingleWriter, path: Path, *auras: Aura, place: Place = CHAPEL
) -> None:
    with SagaReader.open(path) as saga:
        read = RecordsRead(saga.versions([place.id]))
    asked = EditPlace(
        actor=SG, read=read, place_id=place.id, name=place.name, auras=auras
    )
    assert isinstance(writer.submit(asked).result(10), Applied)


def told(path: Path) -> list[str]:
    with SagaReader.open(path) as saga:
        return [e.words for e in diary_read(saga, Viewer("sg", "storyguide"))]


def kept_under(path: Path, words: str) -> str | None:
    with SagaReader.open(path) as saga:
        entries = diary_read(saga, Viewer("sg", "storyguide"))
    return next(each.activity for each in entries if each.words == words)


def ruled(quality: int | None = None, **said: Any) -> SeasonRuling:
    return SeasonRuling(source_quality=quality, **said)


def plan(writer: SingleWriter, path: Path, actor: Any = ANA, **said: Any) -> SeasonPlan:
    done(writer, planning(path, actor, **said))
    season = said.get("season", SPRING)
    return next(
        each
        for each in plans(path)
        if (each.season, each.year) == (season.season, 1220)
    )


def context_of(*held: str, quality: int | None = None, **said: Any) -> RuleContext:
    entries = tuple(TakenEntry(id=f"vf_{each}", copy_id=each) for each in held)
    who = replace(person("ann", "Ann", **said), virtues_and_flaws=entries)
    return RuleContext(
        saga=SagaInfo(name="Durenmar", date=SagaDate(year=1220, month=3, day=1)),
        character=who,
        aura=NO_AURA,
        catalog=CATALOG,
        season_quality=quality,
    )


def xp(context: RuleContext, activity: Activity, **lost: Any) -> list[int]:
    assert season_hindrance(context, activity) is None
    gains = season_gains(context, activity, TimeLost(**lost))
    return [each.xp for each in gains]


# --- Who may say what of them ----------------------------------------------------


@pytest.mark.parametrize(
    ("activity", "quality"), [(WAITING, 8), (practice(OCCITAN), 8)]
)
def test_only_their_storyguide_gives_a_season_its_source_quality(
    path: Path, writer: SingleWriter, activity: Activity, quality: int
):
    for actor in (ANA, BEN):
        assert_refused_unchanged(
            writer,
            path,
            planning(path, actor, activity=activity, ruling=ruled(quality)),
            reason="not permitted",
        )
    given = plan(writer, path, SG, activity=activity, ruling=ruled(quality))
    assert given.source_quality == quality
    # Their player plans on around it, and another activity ends it.
    assert plan(writer, path, activity=activity).source_quality == quality
    assert plan(writer, path, activity=practice(AWARENESS)).source_quality is None


def test_a_players_message_has_no_room_for_one_and_a_storyguides_has_a_limit():
    asked: dict[str, Any] = {
        "type": "plan_season",
        "request_id": "r1",
        "character_id": "marcus",
        "read": {"marcus": 1},
        "as_role": "player",
        "year": 1220,
        "season": "Spring",
        "activity": {"name": "adventure"},
    }
    ruling = {"type": "plan_season_ruled", "days_away": 0, "work_excused": False}
    ruled_teacher = {"days_away": 0, "work_excused": False}
    subject = {"ability_id": "ab_awareness"}

    def sent(**said: Any) -> PlanSeason:
        message = decode_client_message(json.dumps(asked | said).encode())
        assert isinstance(message, PlanSeasonMsg | PlanSeasonRuledMsg)
        command = build_command(message, "ana")
        assert isinstance(command, PlanSeason)
        return command

    work: dict[str, Any] = {"name": "other", "subjects": [subject]}
    malformed: tuple[dict[str, Any], ...] = (
        {"source_quality": 8},
        {"activity": {"name": "adventure", "source_quality": 8}},
        ruling | {"source_quality": 11},
        ruling | {"source_quality": True},
        {"teacher_ruling": ruled_teacher | {"source_quality": 8}},
        {"activity": work},
        {"activity": work | {"what": "x" * 201}},
        {"activity": work | {"what": " "}},
        {"activity": work | {"what": "a roof\nand a wall"}},
        {"activity": {"name": "practice", "subjects": [subject], "what": "a roof"}},
        {"activity": {"name": "adventure", "subjects": [subject]}},
        {"activity": {"name": "adventure", "subjects": [subject], "shares": [0]}},
        {"activity": {"name": "adventure", "subjects": [subject], "shares": [True]}},
        {"activity": {"name": "exposure", "subjects": [subject], "shares": [2]}},
    )
    for bad in malformed:
        with pytest.raises(WireProtocolError) as caught:
            sent(**bad)
        assert caught.value.code == "malformed", bad
    assert sent().ruling is None
    told = sent(**ruling, source_quality=8).ruling
    assert told == SeasonRuling(source_quality=8)
    said = sent(activity=work | {"what": "x" * 200}).activity
    assert said is not None
    assert said.what == "x" * 200


@pytest.mark.parametrize(
    ("activity", "quality", "match"),
    [
        (WAITING, 4, "from 5 to 10"),
        (WAITING, 11, "from 5 to 10"),
        (WAITING, True, "from 5 to 10"),
        (practice(OCCITAN), 9, "from 4 to 8"),
        (practice(AWARENESS), 5, "isn't worth"),
        (practice(PROVENCE), 8, "isn't worth"),
        (MENDING, 8, "Only an Adventure or Practice"),
    ],
)
def test_a_source_quality_the_book_doesnt_allow_is_refused(
    path: Path, writer: SingleWriter, activity: Activity, quality: int, match: str
):
    asked = planning(path, SG, activity=activity, ruling=ruled(quality))
    assert_refused_unchanged(writer, path, asked, match=match)


def test_a_place_to_worship_tells_nothing_of_an_aura_its_asker_cant_read(
    path: Path, writer: SingleWriter
):
    """A stronger aura that is hidden, a Divine one that is, and none at all."""
    words: set[str] = set()
    for place in ("cave", "grove", "hall", None):
        asked = planning(path, ANA, activity=worship(MUSIC), place_id=place)
        words.add(assert_refused_unchanged(writer, path, asked).words)
    assert words == {"Worship needs a Place where the Divine holds sway."}
    unread = [
        assert_refused_unchanged(
            writer,
            path,
            planning(path, ANA, activity=worship(MUSIC), place_id=place),
        ).words
        for place in ("shrine", "nowhere")
    ]
    assert unread[0] == unread[1]
    # Their storyguide knows of it, and puts them there. They stay at it, and no
    # other way of sharing it out tells how many points there are.
    both = worship(MUSIC, CONCENTRATION, shares=(3, 1))
    there = plan(writer, path, SG, activity=both, place_id="grove")
    assert there.place_id == "grove"
    assert plan(writer, path, activity=both).activity == both
    words = {
        assert_refused_unchanged(
            writer,
            path,
            planning(path, ANA, activity=worship(MUSIC, CONCENTRATION, shares=shares)),
        ).words
        for shares in ((2, 2), (1, 1), (4, 1))
    }
    assert words == {"Worship needs a Place where the Divine holds sway."}
    # Nor does keeping to it, once the aura there isn't what it was.
    now = Aura(realm="divine", rating=6, known=False)
    give_the_chapel(writer, path, now, place=GROVE)
    asked = planning(path, ANA, activity=both)
    assert_refused_unchanged(
        writer, path, asked, match="They can't worship as planned."
    )


# --- What each gives -------------------------------------------------------------


@pytest.mark.parametrize(
    ("activity", "quality", "score", "expected"),
    [
        # "In almost all cases, the Source Quality for practice is four" (p. 377).
        (practice(AWARENESS), None, 0, [4]),
        (practice(AWARENESS, BRAWL, shares=(3, 1)), None, 0, [3, 1]),
        # A language among its own people, "until your score reaches 5" (p. 377).
        (practice(OCCITAN), 8, 3, [8]),
        (practice(OCCITAN), 8, 5, [4]),
        (practice(OCCITAN), None, 3, [4]),
        # Area Lore, by how thoroughly they explore it (p. 377).
        (practice(PROVENCE), 7, 0, [7]),
        # "Forced to practice a trade or craft" (p. 377).
        (practice(CARPENTRY), 5, 0, [5]),
        # "Based on the lowest of the Source Qualities" (p. 377).
        (practice(PROVENCE, AWARENESS, shares=(2, 2)), 7, 0, [2, 2]),
        (practice(PROVENCE, CARPENTRY, shares=(4, 1)), 7, 0, [4, 1]),
        # An Adventure is worth what its storyguide says (pp. 376-377).
        (SHARED, 8, 0, [5, 3]),
        # Worship is worth the Divine aura of the church (p. 378).
        (worship(MUSIC), 3, 0, [3]),
        (
            worship(MUSIC, ability("organization_lore", "the Church"), shares=(1, 2)),
            3,
            0,
            [1, 2],
        ),
        # Other work gives Exposure, split as it is (p. 376).
        (MENDING, None, 0, [2]),
        (replace(MENDING, subjects=(CARPENTRY, AWARENESS)), None, 0, [1, 1]),
    ],
)
def test_what_a_season_gives_is_the_books(
    activity: Activity, quality: int | None, score: int, expected: list[int]
):
    context = context_of(quality=quality, abilities=scores(living_language=score))
    assert xp(context, activity) == expected


def test_a_language_is_practiced_no_further_than_its_own_people_take_it():
    """A score of 5 takes 75, and 8 more would pass it."""
    near = replace(scores(living_language=4)[0], xp=70)
    context = context_of(quality=8, abilities=(near,))
    assert xp(context, practice(OCCITAN)) == [5]
    assert xp(replace(context, season_quality=None), practice(OCCITAN)) == [4]


@pytest.mark.parametrize(
    ("activity", "quality", "match"),
    [
        (practice(PlanSubject(art="ignem")), None, "can't increase an Art"),
        (practice(AWARENESS, BRAWL, shares=(2, 1)), None, "1 point to share"),
        (practice(AWARENESS, BRAWL, shares=(4, 2)), None, "2 points too many"),
        (adventure((AWARENESS, 6), (BRAWL, 2)), 8, "at most 5"),
        (SHARED, None, "hasn't given"),
        (worship(AWARENESS), 3, "doesn't teach them Awareness"),
        (worship(ability("organization_lore", "the Guild")), 3, "doesn't teach"),
        (worship(ability("dominion_lore")), 3, "doesn't teach"),
        (worship(HOLINESS), 3, "doesn't teach"),
        (worship(PlanSubject(art="ignem")), 3, "doesn't teach"),
        (worship(MUSIC), None, "where the Divine holds sway"),
        (worship(MUSIC, CONCENTRATION, shares=(1, 1)), 3, "1 point to share"),
    ],
)
def test_what_the_book_doesnt_allow_is_refused(
    activity: Activity, quality: int | None, match: str
):
    stops = season_hindrance(context_of(quality=quality), activity)
    assert stops is not None
    assert match in stops.words


def test_a_divine_power_already_learned_is_worshipped_with():
    context = context_of(quality=3, abilities=scores(sense_holiness_and_unholiness=1))
    assert xp(context, worship(HOLINESS)) == [3]


def test_virtues_and_time_lost_change_what_is_shared_out():
    """Independent Study adds 2 to Practice and 3 to Adventure (DE p. 86)."""
    able = context_of("independent_study", quality=5)
    assert xp(replace(able, season_quality=None), practice(AWARENESS)) == [6]
    assert xp(able, adventure((AWARENESS, 5), (BRAWL, 3))) == [5, 3]
    plain = context_of(quality=7)
    # A month away is a third less of study, and nothing off the Adventure they
    # were away on (DE p. 379). Wounds take from both (DE p. 405).
    assert xp(plain, practice(PROVENCE, AWARENESS, shares=(3, 1)), months=1) == [2, 1]
    assert xp(replace(plain, season_quality=8), SHARED, months=3) == [5, 3]
    assert xp(replace(plain, season_quality=8), SHARED, months=3, months_hurt=1) == [
        4,
        2,
    ]
    # Days badly hurt halve it, though they were away for the same ones.
    hurt = DaysHurt(until=SagaDate(year=1220, month=4, day=30), moderate=40)
    lost = time_lost(person("ann", "Ann", days_hurt=hurt), SPRING, 70)
    gains = season_gains(replace(plain, season_quality=8), SHARED, lost)
    assert [each.xp for each in gains] == [2, 1]
    assert words_of_lost(SHARED, lost) == "Their wounds halved what they could learn."


def test_worship_is_the_worship_they_owe_and_other_work_is_work():
    context = context_of()
    uses = [season_use(context, each) for each in (practice(MUSIC), WAITING, MENDING)]
    assert [*uses, season_use(context, worship(MUSIC))] == [
        "free",
        "free",
        "work",
        "worship",
    ]


def test_an_apprentice_practices_their_craft_when_nobody_plans_for_them():
    able = scores(craft=1, awareness=3)
    crafts = tuple(
        replace(e, detail="Carpentry") if e.id == "ab_craft" else e for e in able
    )
    apprentice = context_of("guild_apprentice", abilities=crafts)
    assert default_activity(apprentice) == practice(CARPENTRY)
    without = replace(
        apprentice,
        character=replace(apprentice.character, abilities=scores(awareness=3)),
    )
    exposed = Activity(name="exposure", subjects=(AWARENESS,))
    assert default_activity(without) == exposed
    assert default_activity(context_of(abilities=crafts)) == exposed
    # A month too badly hurt to work bars a craft (DE p. 405).
    assert default_activity(apprentice, TimeLost(no_labor=True)) == exposed


@pytest.mark.parametrize(
    ("said", "field"),
    [
        ({"practice_qualities": (3,)}, "practice_qualities"),
        ({"practice_qualities": (9,)}, "practice_qualities"),
        ({"practice_qualities": (5, 5)}, "practice_qualities"),
        ({"is_worship": True, "worship_detail": " Church"}, "worship_detail"),
        ({"is_worship": True, "worship_detail": "x" * 1000}, "worship_detail"),
    ],
)
def test_an_ability_no_season_could_be_spent_at_as_it_says_is_refused(
    said: dict[str, Any], field: str
):
    music = CATALOG.get("ab_music")
    assert music is not None
    with pytest.raises(BadField) as caught:
        replace(music, **said)
    assert caught.value.path[0] == field


@pytest.mark.parametrize("activity", [WAITING, worship(MUSIC)])
def test_neither_adventure_nor_worship_is_what_somebody_does_by_default(
    activity: Activity,
):
    with pytest.raises(ValueError, match="not by default"):
        Character(id="ann", name="Ann", type="companion", default_plan=activity)


# --- What holds a season, and what its end makes of it -----------------------------


def held(writer: SingleWriter, path: Path) -> str:
    return assert_refused_unchanged(writer, path, lambda: advance(writer, path)).words


def julia_is_busy(writer: SingleWriter, path: Path) -> None:
    done(writer, planning(path, BEN, who="julia", activity=practice(OCCITAN)))


def test_an_adventure_waits_for_its_number_and_then_for_all_of_it_to_be_shared(
    path: Path, writer: SingleWriter
):
    julia_is_busy(writer, path)
    plan(writer, path, activity=WAITING)
    assert "hasn't given this Adventure" in held(writer, path)
    assert_refused_unchanged(
        writer, path, planning(path, ANA, activity=SHARED), match="hasn't given"
    )
    plan(writer, path, SG, activity=WAITING, ruling=ruled(8, days_away=60))
    assert "8 points to share" in held(writer, path)
    # A player settles what comes of the days away by going on the Adventure.
    assert plan(writer, path, activity=SHARED).days_away_settled == 60
    plan(writer, path, SG, activity=SHARED, ruling=ruled(7, days_away=60))
    assert "1 point too many" in held(writer, path)
    plan(writer, path, SG, activity=SHARED, ruling=ruled(8, days_away=60))
    before, marcus = plans(path), _marcus(path)
    ended = advance(writer, path)
    assert isinstance(ended, Applied), ended
    assert _marcus(path) != marcus
    (spent,) = (each for each in plans(path) if each.applied)
    assert spent.gains == (
        PlanGain(subject=AWARENESS, xp=5),
        PlanGain(subject=BRAWL, xp=3),
    )
    line = next(each for each in told(path) if "Marcus spent" in each)
    assert "in Adventure, learning Awareness and Brawl. They gained 8 xp: 5 in" in line
    assert kept_under(path, line) == "Adventure"
    assert "lost" not in line
    undone = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(undone, Applied), undone
    assert (plans(path), _marcus(path)) == (before, marcus)


def _marcus(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "marcus").record


def test_worship_is_held_once_the_divine_no_longer_holds_sway_there(
    path: Path, writer: SingleWriter
):
    julia_is_busy(writer, path)
    plan(writer, path, activity=worship(MUSIC), place_id="chapel")
    give_the_chapel(writer, path, *CHAPEL.auras, Aura(realm="magic", rating=5))
    assert "They can't worship as planned." in held(writer, path)
    give_the_chapel(writer, path, *CHAPEL.auras)
    assert isinstance(advance(writer, path), Applied)
    assert [each.gains for each in plans(path)] == [(PlanGain(subject=MUSIC, xp=3),)]
    (line,) = (each for each in told(path) if "Marcus spent" in each)
    assert kept_under(path, line) == "Other"


def test_other_work_says_what_it_was_and_a_lost_adventure_gives_what_is_usual(
    path: Path, writer: SingleWriter
):
    done(writer, planning(path, BEN, who="julia", activity=MENDING))
    # Whom no season waits for does as they do by default, at its own worth.
    set_default = SetDefaultPlan(
        actor=SG,
        read=RecordsRead({"hugo": 1}),
        character_id="hugo",
        activity=practice(PROVENCE),
    )
    assert isinstance(writer.submit(set_default).result(10), Applied)
    done(writer, planning(path, SG, who="hugo", activity=WAITING, ruling=ruled(7)))
    plan(writer, path, activity=practice(AWARENESS))
    assert isinstance(advance(writer, path), Applied)
    assert [each.gains for each in plans(path, "hugo")] == [
        (PlanGain(subject=PROVENCE, xp=4),)
    ]
    work = "Other work, with Exposure to Craft: Carpentry (mending the chapel roof)"
    for did, kept in ((work, "Work"), ("in Practice in Awareness", "Study")):
        (line,) = (each for each in told(path) if did in each and "spent" in each)
        assert kept_under(path, line) == kept


def test_practice_until_a_score_goes_on_at_the_number_it_was_given(
    path: Path, writer: SingleWriter
):
    julia_is_busy(writer, path)
    asked = planning(path, SG, activity=practice(PROVENCE), ruling=ruled(7), times=2)
    done(writer, asked)
    assert [each.source_quality for each in plans(path)] == [7, 7]
    until = planning(path, SG, activity=WAITING, until=3, season=SUMMER)
    assert_refused_unchanged(writer, path, until, match="number of seasons")


def test_a_number_given_for_one_season_isnt_carried_on_to_others(
    path: Path, writer: SingleWriter
):
    """By a player who goes on with it until a score, and drops all but the first."""
    julia_is_busy(writer, path)
    plan(writer, path, SG, activity=practice(PROVENCE), ruling=ruled(7))
    plan(writer, path, activity=practice(PROVENCE), until=3)
    done(writer, planning(path, ANA, activity=None, season=SUMMER, later=True))
    assert isinstance(advance(writer, path), Applied)
    spring, *more = plans(path)
    assert spring.gains == (PlanGain(subject=PROVENCE, xp=7),)
    assert [each.source_quality for each in more] == [None]


@pytest.mark.parametrize("place", ["shrine", "grove", "chapel"])
def test_worship_goes_on_only_where_every_player_reads_that_it_may(
    path: Path, writer: SingleWriter, place: str
):
    julia_is_busy(writer, path)
    plan(writer, path, SG, activity=worship(MUSIC), place_id=place)
    plan(writer, path, activity=worship(MUSIC), until=5)
    if len(plans(path)) > 1:
        done(writer, planning(path, ANA, activity=None, season=SUMMER, later=True))
    assert isinstance(advance(writer, path), Applied)
    _, *more = plans(path)
    assert [each.place_id for each in more] == (["chapel"] * (place == "chapel"))
    assert ("No more worship" in told(path)[-2]) == (place != "chapel")


def test_what_holds_up_worship_tells_nobody_how_strong_the_aura_is(
    path: Path, writer: SingleWriter
):
    """Every seat may read whom a season waits for."""
    julia_is_busy(writer, path)
    both = worship(MUSIC, CONCENTRATION, shares=(2, 1))
    plan(writer, path, activity=both, place_id="chapel")
    was = Aura(realm="divine", rating=3)
    changes: tuple[tuple[Aura, ...], ...] = (
        (replace(was, rating=5),),
        (replace(was, rating=2),),
        (was, Aura(realm="infernal", rating=5, known=False)),
        (),
    )
    words: set[str] = set()
    for auras in changes:
        give_the_chapel(writer, path, *auras)
        words.add(held(writer, path))
    (told,) = words
    assert "They can't worship as planned." in told


@pytest.mark.parametrize(
    "auras",
    [
        (),
        (Aura(realm="divine", rating=3, known=False),),
        (Aura(realm="magic", rating=1, known=False),),
    ],
)
def test_a_player_isnt_told_that_a_place_has_the_aura_of_the_one_it_is_in(
    tmp_path: Path, auras: tuple[Aura, ...]
):
    """That it does would say that it has none of its own which they don't know of."""
    nave = Place(
        id="nave", name="The Nave", known=True, parent_id="chapel", auras=auras
    )
    ana, sg = Viewer("ana", "player"), Viewer("sg", "storyguide")
    with SagaReader.open(a_saga(tmp_path / "other", CHAPEL, nave)) as saga:
        assert church_quality("nave", saga, ana) is None
        holds = None if auras and auras[0].realm == "magic" else 3
        assert church_quality("nave", saga, sg) == holds
        assert church_quality("chapel", saga, ana) == 3
