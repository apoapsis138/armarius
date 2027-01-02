"""A hidden character known by name to whoever they share a lesson or a healing
with: who comes to know it, what they read, and how it is forgotten."""

from __future__ import annotations

import json
import secrets
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import (
    KeepAsIs,
    assert_refused_unchanged,
    diary_read,
    keep_line,
    new_saga,
    writer_on,
)
from lesson_kit import (
    ANA,
    BEN,
    CRYPT,
    HALL,
    HOME,
    LIBRARY,
    OTHER,
    SG,
    agreed,
    person,
    planning_for,
    request,
    scores,
    taught,
    teaching,
)
from season_kit import SPRING, STUDY, advance, every_name, planning, plans

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    LEFT_TO_HOST,
    Applied,
    Command,
    Delete,
    Desk,
    ForgetName,
    Put,
    RecordsRead,
    SetMedics,
    SingleWriter,
    UndoAdvance,
    revealed_by_lesson,
)
from armarius.diary_lines import DiarySource
from armarius.port import SectionView, character_sheet
from armarius.port.care_form import EditCareForm
from armarius.port.known_names import ForgetNameForm
from armarius.port.plan_season import EditSeasonForm
from armarius.records import (
    TROUPE,
    Character,
    Disclosure,
    MagicalAid,
    Medic,
    SagaDate,
    SeasonPlan,
)
from armarius.remote.protocol import (
    ForgetNameMsg,
    build_command,
    decode_client_message,
)
from armarius.seats import TABLE, Viewer, known_by_name, names_told, seat_view
from armarius.store import InvalidRecord, SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

PLAYER, OTHERS = Viewer("ana", "player"), Viewer("ben", "player")
STORYGUIDE, ANOTHER = Viewer("sg", "storyguide"), Viewer("other", "storyguide")
SUMMER = SeasonYear("Summer", 1220)
CATALOG = load_definitive_edition()

MARCUS = person("marcus", "Marcus", owner="ana")
JULIA = person("julia", "Julia", owner="ben", known=True)
OTTO = person("otto", "Otto", known=True, abilities=scores(awareness=6, teaching=1))
#: Whom no player reads, though there is plenty else to tell of.
ISOLDE = person(
    "isolde",
    "Isolde",
    storyguide_id="sg",
    abilities=scores(awareness=5, teaching=1, chirurgy=3),
    concept="A spy of Tremere",
)
#: One run by another storyguide, who can't read Isolde.
VARIUS = person("varius", "Varius", storyguide_id="other", concept="An informer")


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    people = (MARCUS, JULIA, OTTO, ISOLDE, VARIUS)
    return new_saga(tmp_path, CRYPT, HALL, LIBRARY, HOME, *people)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        for player in ("ana", "ben"):
            single.admit(player, "player")
        for storyguide in ("sg", "other"):
            single.admit(storyguide, "storyguide")
        yield single


def done(writer: SingleWriter, asked: Command | UndoAdvance) -> Applied:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result
    return result


def read(path: Path, who: str) -> RecordsRead:
    with SagaReader.open(path) as saga:
        return RecordsRead(saga.versions([who]))


def change(writer: SingleWriter, path: Path, who: str, **said: Any) -> None:
    with SagaReader.open(path) as saga:
        record = replace(saga.get(Character, who).record, **said)
    done(writer, Put(actor=SG, read=read(path, who), record=record, words="Changed."))


def give(writer: SingleWriter, path: Path, who: str = "isolde", **said: Any) -> None:
    done(writer, planning(path, SG, who=who, activity=teaching(), **said))


def join(
    writer: SingleWriter, path: Path, who: str = "marcus", actor: Any = SG, **said: Any
) -> None:
    asked: dict[str, Any] = {"activity": taught(), "teacher_id": "isolde"} | said
    done(writer, planning(path, actor, who=who, **asked))


def told(path: Path) -> set[tuple[str, str]]:
    with SagaReader.open(path) as saga:
        return {(each.record_id, each.player_id) for each in saga.disclosures()}


def name(path: Path, viewer: Viewer = PLAYER, who: str = "isolde") -> str:
    with SagaReader.open(path) as saga:
        return known_by_name(viewer, saga, who)


def sent(path: Path, viewer: Viewer) -> str:
    with SagaReader.open(path) as saga:
        return repr(seat_view(saga, viewer))


def tend(writer: SingleWriter, path: Path, **by: Any) -> None:
    asked = SetMedics(
        actor=SG,
        read=read(path, "marcus"),
        character_id="marcus",
        agreed=every_name(path),
        **by,
    )
    done(writer, asked)


def forget(path: Path, actor: Any = SG, player_id: str = "ana") -> ForgetName:
    return ForgetName(
        actor=actor,
        read=read(path, "isolde"),
        character_id="isolde",
        player_id=player_id,
    )


def test_a_hidden_teacher_is_known_by_name_to_their_students_player_alone(
    path: Path, writer: SingleWriter
):
    give(writer, path, place_id="crypt")
    assert (told(path), name(path)) == (set(), "")
    join(writer, path)
    assert told(path) == {("isolde", "ana")}
    assert name(path) == "Isolde"
    # Nobody outside the lesson, no view of a shared screen, and nobody who
    # reads the whole of them already.
    for viewer in (OTHERS, TABLE, ANOTHER, STORYGUIDE, Viewer("ana", "storyguide")):
        assert name(path, viewer) == ""
    # What a seat is sent holds no part of them, the link's id included.
    for viewer in (PLAYER, OTHERS):
        for secret in ("Isolde", "isolde", "Tremere", "crypt"):
            assert secret not in sent(path, viewer)


def test_everyone_in_a_lesson_knows_whoever_is_hidden_in_it(
    path: Path, writer: SingleWriter
):
    """Hidden students, to one there before them and to one who joins after."""
    give(writer, path, "otto")
    join(writer, path, teacher_id="otto")
    join(writer, path, "isolde", teacher_id="otto")
    join(writer, path, "varius", OTHER, teacher_id="otto")
    assert told(path) == {("isolde", "ana"), ("varius", "ana")}
    join(writer, path, "julia", teacher_id="otto")
    both = {("isolde", "ben"), ("varius", "ben")}
    assert told(path) == {("isolde", "ana"), ("varius", "ana")} | both
    assert name(path, OTHERS, "varius") == "Varius"
    # And to whoever plays the teacher.
    change(writer, path, "otto", owner=TROUPE)
    give(writer, path, "otto", season=SUMMER)
    join(writer, path, "isolde", teacher_id="otto", season=SUMMER)
    assert told(path) == {("isolde", TROUPE), ("varius", "ana"), ("varius", "ben")}


def test_the_lesson_rule_answers_before_anything_is_saved(
    path: Path, writer: SingleWriter
):
    """What a form warns of is what planning it then saves, a lesson its teacher
    is only now to give included."""
    when: dict[str, Any] = {"id": "new", "year": 1220, "season": "Spring"}
    gives = SeasonPlan(character_id="isolde", activity=teaching(), **when)
    joins = SeasonPlan(
        character_id="marcus", activity=taught(), teacher_id="isolde", **when
    )
    with SagaReader.open(path) as saga:
        assert revealed_by_lesson(saga, joins) == ()
        (one,) = revealed_by_lesson(saga, joins, gives)
        assert revealed_by_lesson(saga, replace(joins, activity=STUDY)) == ()
    assert (one.hidden.name, one.shared_with.name) == ("Isolde", "Marcus")
    give(writer, path)
    with SagaReader.open(path) as saga:
        assert revealed_by_lesson(saga, joins) == (
            replace(one, hidden=saga.get(Character, "isolde").record),
        )
    join(writer, path)
    with SagaReader.open(path) as saga:
        assert revealed_by_lesson(saga, joins) == ()


def test_a_hidden_medic_is_known_by_name_to_their_patients_player(
    path: Path, writer: SingleWriter
):
    tend(writer, path, physician=Medic(name="Someone", score=2))
    assert told(path) == set()
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    assert told(path) == {("isolde", "ana")}
    assert "isolde" not in sent(path, PLAYER) and "Isolde" not in sent(path, PLAYER)

    def asks(medic: Any) -> None:
        about = read(path, "marcus")
        done(
            writer,
            SetMedics(actor=ANA, read=about, character_id="marcus", chirurgeon=medic),
        )

    asks("keep")
    assert _chirurgeon(path) is not None
    asks(None)
    assert _chirurgeon(path) is None
    # Having been named once, they are known still.
    assert name(path) == "Isolde"


def test_a_players_diary_says_nothing_of_a_medic_they_dont_know_of(
    path: Path, writer: SingleWriter
):
    def read_by(viewer: Viewer) -> list[str]:
        with SagaReader.open(path) as saga:
            return [each.words for each in diary_read(saga, viewer)]

    changed = "Who tends Marcus's wounds was changed."
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    assert read_by(PLAYER) == [changed]
    done(writer, forget(path))
    tend(writer, path, chirurgeon=None)
    assert read_by(PLAYER) == [changed]
    assert read_by(STORYGUIDE).count(changed) == 2
    # Nor does their own line go missing for one they put another in place of.
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    done(writer, forget(path))
    of_mine = SetMedics(
        actor=ANA,
        read=read(path, "marcus"),
        character_id="marcus",
        chirurgeon=Medic(character_id="otto"),
    )
    before = read_by(PLAYER)
    done(writer, of_mine)
    assert read_by(PLAYER) == [*before, changed]
    # Nor does a storyguide's, which they see the outcome of.
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    done(writer, forget(path))
    before = read_by(PLAYER)
    tend(writer, path, chirurgeon=Medic(character_id="otto"))
    assert read_by(PLAYER) == [*before, changed]
    # What else a change did is told without the medic.
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    done(writer, forget(path))
    before, all_before = read_by(PLAYER), read_by(STORYGUIDE)
    day = SagaDate(year=1220, month=7, day=1)
    aid = MagicalAid(name="A charm", bonus=2, first_day=day, last_day=day)
    tend(writer, path, chirurgeon=None, aid=aid)
    aided = "Marcus has magical aid to recover: A charm, +2."
    assert read_by(PLAYER) == [*before, aided]
    assert sorted(read_by(STORYGUIDE)) == sorted([*all_before, aided, changed])


def _chirurgeon(path: Path) -> Medic | None:
    with SagaReader.open(path) as saga:
        return saga.get(Character, "marcus").record.chirurgeon


def test_what_the_whole_troupe_plays_tells_every_player(
    path: Path, writer: SingleWriter
):
    """It stands for what each was told, so forgetting it leaves nobody who knows."""
    give(writer, path)
    join(writer, path, "julia")
    assert told(path) == {("isolde", "ben")}
    change(writer, path, "marcus", owner=TROUPE)
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    assert name(path) == name(path, OTHERS) == "Isolde"
    assert name(path, TABLE) == ""
    assert told(path) == {("isolde", TROUPE)}
    done(writer, forget(path, player_id=TROUPE))
    assert name(path) == name(path, OTHERS) == ""


def test_a_name_is_read_as_it_stands_and_only_while_the_rest_is_hidden(
    path: Path, writer: SingleWriter
):
    give(writer, path)
    join(writer, path)
    change(writer, path, "isolde", name="Ilse")
    assert name(path) == "Ilse"
    change(writer, path, "isolde", known=True)
    assert name(path) == ""
    assert_refused_unchanged(writer, path, forget(path), match="more of them")
    change(writer, path, "isolde", known=False)
    assert name(path) == "Ilse"
    gone = Delete(actor=SG, read=read(path, "isolde"), character_id="isolde")
    done(writer, gone)
    assert (name(path), told(path)) == ("", set())


def test_undoing_an_advance_takes_no_name_back(path: Path, writer: SingleWriter):
    give(writer, path, season=SUMMER)
    for who, actor in (("marcus", SG), ("julia", SG), ("varius", OTHER), ("otto", SG)):
        done(writer, planning(path, actor, who=who, activity=STUDY))
    done(writer, planning(path, SG, who="isolde", activity=STUDY))
    advance(writer, path)
    join(writer, path, season=SUMMER)
    with SagaReader.open(path) as saga:
        now = saga.change_counter
    done(writer, UndoAdvance(actor=Desk(), confirm_at=now))
    assert [each.season for each in plans(path)] == [SPRING.season]
    assert name(path) == "Isolde"


def test_a_name_forgotten_leaves_another_storyguides_undo_to_the_host(
    path: Path, writer: SingleWriter
):
    """As any change they can't read does, so nothing tells them which it was."""
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    for who in ("marcus", "julia", "otto", "isolde"):
        done(writer, planning(path, SG, who=who, activity=STUDY))
    done(writer, planning(path, OTHER, who="varius", activity=STUDY))
    assert isinstance(advance(writer, path), Applied)
    done(writer, forget(path))
    assert_refused_unchanged(
        writer, path, UndoAdvance(actor=OTHER), reason=LEFT_TO_HOST
    )


def test_a_run_that_goes_on_into_a_lesson_tells_who_is_in_it(
    path: Path, writer: SingleWriter
):
    give(writer, path, "otto")
    join(writer, path, teacher_id="otto", until=5)
    give(writer, path, "otto", season=SUMMER)
    join(writer, path, "isolde", teacher_id="otto", season=SUMMER)
    assert told(path) == set()
    for who in ("julia", "isolde"):
        done(writer, planning(path, SG, who=who, activity=STUDY))
    done(writer, planning(path, OTHER, who="varius", activity=STUDY))
    assert isinstance(advance(writer, path), Applied)
    assert [each.season for each in plans(path)] == ["Spring", "Summer"]
    assert told(path) == {("isolde", "ana")}


def test_nobody_is_told_of_the_dead_or_for_them(path: Path, writer: SingleWriter):
    """Their plan is kept, though the lesson goes on without them."""
    give(writer, path, "otto")
    join(writer, path, "isolde", teacher_id="otto")
    with SagaReader.open(path) as saga:
        dead = replace(
            saga.get(Character, "isolde").record,
            dead_on=saga.info().date,
            death_cause="injury",
        )
    assert isinstance(writer.submit(KeepAsIs(record=dead)).result(10), Applied)
    join(writer, path, teacher_id="otto")
    assert told(path) == set()


def test_a_name_forgotten_is_told_again_only_by_a_lesson_newly_shared(
    path: Path, writer: SingleWriter
):
    give(writer, path)
    give(writer, path, season=SUMMER)
    join(writer, path)
    for actor in (ANA, OTHER):
        words = set[str]()
        asked = forget(path, actor)
        # Hidden, absent or no character at all: the words don't say which.
        for who in ("isolde", "nobody", "crypt"):
            about = replace(asked, character_id=who, read=RecordsRead({who: 1}))
            said = assert_refused_unchanged(writer, path, about)
            assert said.reason == "not permitted"
            words.add(said.words)
        assert len(words) == 1
    assert done(writer, forget(path)).event is not None
    with SagaReader.open(path) as saga:
        entry = saga.diary()[-1]
    assert entry.words.endswith(" no longer knows Isolde by name.")
    assert entry.about == {"isolde"}
    assert name(path) == ""
    assert_refused_unchanged(writer, path, forget(path), match="doesn't know them")
    # The same plan saved again is no new lesson, and warns of nothing.
    with SagaReader.open(path) as saga:
        (held,) = (each.record for each in saga.season_plans(character_id="marcus"))
        assert revealed_by_lesson(saga, replace(held, days_away=5)) == ()
        assert revealed_by_lesson(saga, replace(held, id=""))
    join(writer, path)
    give(writer, path, parma_covers_students=False)
    assert name(path) == ""
    # Nor is it one for her when somebody else joins.
    join(writer, path, "julia")
    assert (name(path), name(path, OTHERS)) == ("", "Isolde")
    join(writer, path, season=SUMMER)
    assert name(path) == "Isolde"


def test_forgetting_over_the_wire():
    sent_by = {
        "type": "forget_name",
        "request_id": "r-1",
        "character_id": "isolde",
        "read": {"isolde": 1},
        "as_role": "storyguide",
        "player_id": "ana",
    }
    message = decode_client_message(json.dumps(sent_by).encode())
    assert isinstance(message, ForgetNameMsg)
    assert build_command(message, "sg") == ForgetName(
        actor=SG,
        read=RecordsRead({"isolde": 1}),
        character_id="isolde",
        player_id="ana",
    )


def test_an_export_keeps_who_was_told(path: Path, writer: SingleWriter, tmp_path: Path):
    ana = writer.seats.create_player("Ana", "player").id
    change(writer, path, "marcus", owner=ana)
    give(writer, path)
    join(writer, path)
    copy = tmp_path / "copy.armarius"
    with SagaReader.open(path) as saga:
        said = export_saga(saga)
    import_saga(said, copy).close()
    assert told(copy) == {("isolde", ana)}

    document = json.loads(said)
    (row,) = document["disclosures"]
    for damaged in (
        [row, row],
        [row | {"record_id": "nobody"}],
        [row | {"record_id": "crypt"}],
        [row | {"degree": "fully"}],
        [row | {"player_id": ""}],
        [row | {"player_id": "host"}],
        [row | {"player_id": "nobody"}],
        [row, row | {"player_id": TROUPE}],
    ):
        with pytest.raises(InvalidRecord):
            import_saga(
                json.dumps(document | {"disclosures": damaged}),
                tmp_path / "damaged.armarius",
            )
    del document["disclosures"]
    import_saga(json.dumps(document), tmp_path / "older.armarius").close()
    assert told(tmp_path / "older.armarius") == set()


def test_a_player_taken_off_the_saga_leaves_nothing_they_were_told(
    path: Path, writer: SingleWriter
):
    cei = writer.seats.create_player("Cei", "player")
    change(writer, path, "marcus", owner=cei.id)
    give(writer, path)
    join(writer, path)
    join(writer, path, "julia")
    assert told(path) == {("isolde", "ben"), ("isolde", cei.id)}
    change(writer, path, "marcus", owner="")
    writer.seats.remove_player(cei.id)
    assert told(path) == {("isolde", "ben")}


def test_telling_a_name_raises_no_version_of_who_it_is(
    path: Path, writer: SingleWriter
):
    """A seat that reads them would otherwise see a change it can't explain."""
    before = read(path, "isolde")
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    assert told(path) == {("isolde", "ana")}
    assert read(path, "isolde") == before
    with pytest.raises(ValueError, match="degree"):
        Disclosure(record_id="isolde", player_id="ana", degree=cast(Any, "fully"))


def sections(
    path: Path, who: str, viewer: Viewer, *, for_players: bool = False
) -> dict[str, SectionView]:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, who, CATALOG, for_players=for_players)
    assert sheet is not None
    return {each.key: each for each in sheet.sections}


def care(path: Path, viewer: Viewer) -> Any:
    with SagaReader.open(path) as saga:
        return EditCareForm(character_id="marcus").request(saga, viewer, CATALOG)


def test_a_hidden_medic_is_read_as_a_bare_name_and_left_be_by_the_form(
    path: Path, writer: SingleWriter
):
    change(writer, path, "marcus", play_state="In Play")
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))

    def chirurgeon(viewer: Viewer) -> str:
        return sections(path, "marcus", viewer)["care"].entries[0].cells[1]

    assert chirurgeon(PLAYER) == "Isolde"
    assert chirurgeon(STORYGUIDE) == "Isolde (Chirurgy 3)"
    for viewer in (OTHERS, ANOTHER):
        assert chirurgeon(viewer) == "—"

    request = care(path, PLAYER)
    asked = request.asked()
    assert "isolde" not in repr(asked) and "Chirurgy 3" not in repr(asked)
    assert repr(asked).count("Isolde") == 1
    left = {each.key: each.now for each in asked.questions}
    assert request.command(left).chirurgeon == "keep"
    assert request.command(left | {"chirurgeon": "nobody"}).chirurgeon is None


def test_a_lesson_given_anew_is_newly_shared_by_all_who_waited_for_it(
    path: Path, writer: SingleWriter
):
    give(writer, path, "otto")
    join(writer, path, teacher_id="otto")
    join(writer, path, "isolde", teacher_id="otto")
    done(writer, forget(path))
    give(writer, path, "otto", parma_covers_students=False)
    assert told(path) == set()
    with SagaReader.open(path) as saga:
        (held,) = (each.record for each in saga.season_plans(character_id="otto"))
        anew = revealed_by_lesson(saga, replace(held, id=""))
    assert [(each.hidden.id, each.shared_with.id) for each in anew] == [
        ("isolde", "marcus")
    ]
    done(writer, planning(path, SG, who="otto", activity=STUDY))
    assert told(path) == set()
    give(writer, path, "otto")
    assert told(path) == {("isolde", "ana")}


def test_edit_care_warns_of_each_name_it_would_give_away(
    path: Path, writer: SingleWriter
):
    change(writer, path, "marcus", play_state="In Play")
    line = (
        "☞ Marcus's player will know Isolde by name. Nothing else of theirs is shown."
    )

    def said(viewer: Viewer = STORYGUIDE, **given: Any) -> tuple[str, str]:
        asked = care(path, viewer).asked(given)
        return asked.advice, asked.confirm

    assert said() == ("", "")
    assert said(chirurgeon="who isolde") == (line, "Save and Reveal")
    assert said(chirurgeon="other") == ("", "")
    change(writer, path, "marcus", owner=TROUPE)
    every = line.replace("Marcus's player", "Every player")
    assert said(chirurgeon="who isolde") == (every, "Save and Reveal")
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    # Known already, so neither keeping them nor naming them anew is news.
    assert said() == said(chirurgeon="who isolde") == ("", "")
    # Saving it tells nobody again of one who tends them still.
    done(writer, forget(path, player_id=TROUPE))
    assert said() == ("", "")
    tend(writer, path, physician=Medic(name="Someone", score=2))
    assert name(path) == ""
    # To have them tend disease as well is to name them anew.
    change(writer, path, "isolde", abilities=scores(chirurgy=3, medicine=2))
    assert said(physician="who isolde") == (every, "Save and Reveal")
    tend(writer, path, physician=Medic(character_id="isolde"))
    assert name(path) == "Isolde"


def test_plan_season_is_refused_if_it_would_tell_more_than_its_form_warned_of(
    path: Path, writer: SingleWriter
):
    """Somebody hidden joins the last lesson of a run while its form is open."""
    change(writer, path, "marcus", play_state="In Play")
    for season in (SPRING, SUMMER):
        give(writer, path, "otto", season=season)

    def opened(viewer: Viewer = STORYGUIDE, **said: Any) -> tuple[str, Any]:
        form = request(path, planning_for("marcus"), viewer)
        lesson = "join taught otto ab_awareness"
        picked = {"activity": "taught", "lesson": lesson, "for": "several"} | said
        return form.asked(picked).advice, agreed(form, **picked)

    advice, run = opened()
    assert not advice
    until = opened(**{"for": "until", "until": 5})[1]
    join(writer, path, "isolde", teacher_id="otto", season=SUMMER)
    for before in (run, until):
        assert_refused_unchanged(writer, path, before, match="weren't warned of")
    # Their player can't be warned of one they don't know of, nor be told so.
    theirs = opened(PLAYER)
    assert "isolde" not in repr(theirs).casefold()
    advice, run = opened()
    assert "will know Isolde by name" in advice
    done(writer, run)
    assert told(path) == {("isolde", "ana")}
    # What is left of a run is held to the same, but for a player it says nothing to.
    done(writer, planning(path, SG, who="julia", times=2))
    whole: dict[str, Any] = {"who": "julia", "activity": taught(), "later": True}
    whole |= {"teacher_id": "otto", "agreed": frozenset()}
    assert_refused_unchanged(
        writer, path, planning(path, SG, **whole), match="weren't warned of"
    )
    done(writer, planning(path, BEN, **whole))
    assert told(path) == {("isolde", "ana"), ("isolde", "ben")}


def test_a_lesson_planned_for_both_warns_of_who_waits_where_it_will_be(
    path: Path, writer: SingleWriter
):
    """Not where the student was to be, which whoever plans it may not know."""
    change(writer, path, "marcus", play_state="In Play")
    change(writer, path, "otto", covenant_id="home")
    done(writer, planning(path, SG, place_id="crypt"))
    give(writer, path, "otto", place_id="hall")
    join(writer, path, "varius", OTHER, teacher_id="otto")
    done(writer, planning(path, SG, who="otto", activity=None))
    form = request(path, EditSeasonForm(character_id="marcus", season=SPRING), ANOTHER)
    picked = {"activity": "taught", "lesson": "plan taught otto ab_awareness"}
    assert "will know Varius by name" in form.asked(picked).advice
    both = agreed(form, **picked)
    done(writer, both)
    assert told(path) == {("varius", "ana")}
    with SagaReader.open(path) as saga:
        assert {each.record.place_id for each in saga.season_plans()} == {"hall"}


def test_a_message_no_form_made_is_refused_if_it_would_tell_a_name(
    path: Path, writer: SingleWriter
):
    give(writer, path, "otto")
    join(writer, path, "varius", OTHER, teacher_id="otto")
    every: dict[str, Any] = {
        "request_id": "r-1",
        "character_id": "marcus",
        "read": dict(read(path, "marcus").versions),
        "as_role": "storyguide",
    }
    plan: dict[str, Any] = {"type": "plan_season", "year": 1220, "season": "Spring"}
    plan |= {
        "activity": {"name": "taught", "subjects": [{"ability_id": "ab_awareness"}]}
    }
    plan |= {"teacher_id": "otto"}
    tends = {"type": "set_medics", "chirurgeon": {"character_id": "varius"}}

    def sent(said: dict[str, Any], sender: str) -> Any:
        message = decode_client_message(json.dumps(every | said).encode())
        return build_command(cast(Any, message), sender)

    for said in (plan, tends):
        assert_refused_unchanged(
            writer, path, sent(said, "other"), match="weren't warned of"
        )
    # A storyguide who isn't shown him learns nothing of him by a refusal.
    done(writer, sent(plan, "sg"))
    assert told(path) == {("varius", "ana")}


def test_edit_care_is_refused_if_its_medic_was_hidden_since(
    path: Path, writer: SingleWriter
):
    change(writer, path, "marcus", play_state="In Play")
    change(writer, path, "isolde", known=True)
    form, picked = care(path, STORYGUIDE), {"chirurgeon": "who isolde"}
    assert not form.asked(picked).advice
    change(writer, path, "isolde", known=False)
    assert_refused_unchanged(
        writer, path, agreed(form, **picked), match="weren't warned of"
    )
    done(writer, agreed(care(path, STORYGUIDE), **picked))
    assert told(path) == {("isolde", "ana")}
    # One refused for its second medic tells of neither.
    done(writer, forget(path))
    medic = Medic(character_id="isolde")
    both = agreed(care(path, STORYGUIDE), **picked)
    change(writer, path, "otto", known=False)
    both = replace(both, chirurgeon=medic, physician=Medic(character_id="otto"))
    assert_refused_unchanged(writer, path, both, match="weren't warned of")


def test_an_id_only_a_disclosure_still_names_is_never_used_again(
    path: Path, monkeypatch: pytest.MonkeyPatch
):
    with SagaStore.open(path) as saga:
        with saga.write() as tx:
            tx.disclose(Disclosure(record_id="character-aaaa", player_id="player-aaaa"))

        def created() -> str:
            with saga.write() as tx:
                return tx.create(Character(id="", name="Isolde"))

        for made in (created, lambda: saga.seats().create_player("Ana", "player").id):
            tokens = iter(["aaaa", "bbbb"])
            monkeypatch.setattr(secrets, "token_hex", lambda _, it=tokens: next(it))
            assert made().endswith("-bbbb")

        # Nor one the Diary lists among those who knew somebody since deleted.
        source = DiarySource(
            record_ids=frozenset({"gone"}),
            unnamed="A book.",
            known_to=frozenset({"player-dddd"}),
        )
        with saga.write() as tx:
            keep_line(
                tx,
                saga.info().date,
                "",
                "Sparks.",
                named_known_to=["player-cccc"],
                source=source,
            )
        tokens = iter(["cccc", "dddd", "eeee"])
        monkeypatch.setattr(secrets, "token_hex", lambda _: next(tokens))
        assert saga.seats().create_player("Sue", "player").id == "player-eeee"


def test_a_seat_is_told_to_draw_again_only_for_a_name_its_pages_show(
    path: Path, writer: SingleWriter
):
    """Anything more would tell it when someone hidden is changed."""

    def shown(viewer: Viewer) -> frozenset[tuple[str, str]]:
        with SagaReader.open(path) as saga:
            return names_told(viewer, saga)

    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    assert shown(PLAYER) == {("isolde", "Isolde")}
    assert shown(STORYGUIDE) == {("isolde", "ana")}
    assert shown(OTHERS) == shown(ANOTHER) == shown(TABLE) == frozenset()
    with SagaReader.open(path) as saga:
        marcus = saga.get(Character, "marcus").record
        dead = replace(marcus, dead_on=saga.info().date, death_cause="injury")
    # Care is no part of the sheet of the dead.
    assert isinstance(writer.submit(KeepAsIs(record=dead)).result(10), Applied)
    assert shown(PLAYER) == frozenset()
    assert isinstance(writer.submit(KeepAsIs(record=marcus)).result(10), Applied)
    assert shown(PLAYER) == {("isolde", "Isolde")}
    tend(writer, path, chirurgeon=None)
    assert (name(path), shown(PLAYER)) == ("Isolde", frozenset())
    give(writer, path)
    join(writer, path)
    assert shown(PLAYER) == {("isolde", "Isolde")}
    # Nor do the plans of somebody put back In Creation show on theirs.
    back = replace(marcus, chirurgeon=None, play_state="In Creation")
    assert isinstance(writer.submit(KeepAsIs(record=back)).result(10), Applied)
    assert shown(PLAYER) == frozenset()
    again = replace(back, play_state="In Play")
    assert isinstance(writer.submit(KeepAsIs(record=again)).result(10), Applied)
    assert shown(PLAYER) == {("isolde", "Isolde")}
    # The other way about, a teacher's player sees who their student is, until
    # there is no such lesson.
    for each in ("marcus", "isolde"):
        done(writer, planning(path, SG, who=each, activity=None))
    assert shown(PLAYER) == frozenset()
    change(writer, path, "marcus", abilities=scores(awareness=5, teaching=1))
    change(writer, path, "isolde", abilities=scores())
    gives = planning(path, SG, who="marcus", activity=teaching(), place_id="crypt")
    done(writer, gives)
    joins = planning(path, SG, who="isolde", activity=taught(), teacher_id="marcus")
    done(writer, joins)
    assert shown(PLAYER) == {("isolde", "Isolde")}
    done(writer, planning(path, SG, who="marcus", activity=None))
    assert shown(PLAYER) == frozenset()
    change(writer, path, "isolde", known=True)
    for viewer in (PLAYER, STORYGUIDE, ANOTHER):
        assert shown(viewer) == frozenset()


def test_their_storyguide_alone_reads_who_knows_a_name_and_has_them_forget_it(
    path: Path, writer: SingleWriter
):
    sam = writer.seats.create_player("Sam", "player").id
    change(writer, path, "marcus", owner=sam)
    assert "known_by_name" not in sections(path, "isolde", STORYGUIDE)
    give(writer, path)
    join(writer, path)
    listed = sections(path, "isolde", STORYGUIDE)["known_by_name"]
    assert [each.cells for each in listed.entries] == [("Sam", "Marcus")]
    told = Viewer(sam, "player")
    for viewer, who in ((told, "marcus"), (ANOTHER, "marcus"), (STORYGUIDE, "marcus")):
        assert "known_by_name" not in sections(path, who, viewer)
    shown = sections(path, "isolde", STORYGUIDE, for_players=True)
    assert "known_by_name" not in shown

    (act,) = listed.entries[0].acts
    assert act.form == ForgetNameForm(character_id="isolde", player_id=sam)
    with SagaReader.open(path) as saga:
        for viewer in (told, ANOTHER):
            assert act.form.request(saga, viewer, CATALOG) is None
        request: Any = act.form.request(saga, STORYGUIDE, CATALOG)
    assert request.asked().says == (
        "Sam will no longer know Isolde by name. This is for memory magic."
    )
    done(writer, request.command({}))
    assert name(path, told) == ""
    assert "known_by_name" not in sections(path, "isolde", STORYGUIDE)
    tend(writer, path, chirurgeon=Medic(character_id="isolde"))
    assert "known_by_name" in sections(path, "isolde", STORYGUIDE)
    change(writer, path, "isolde", known=True)
    assert "known_by_name" not in sections(path, "isolde", STORYGUIDE)
