"""Who trained a magus, and whom they trained: what each viewer is told of it,
who may change it, and what is left when a parens is deleted
(docs/threat-model-remote-seats.md, sections 4 and 6).

Book cited: Ars Magica Fifth Edition: Definitive Edition, p. 6
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import TypedDict, Unpack

import pytest
from conftest import assert_refused_unchanged, diary_read, new_saga, writer_on
from seat_permissions_kit import outcome

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    Create,
    Delete,
    Desk,
    EditHermeticBackground,
    Parens,
    Put,
    RecordsRead,
    Seat,
    SingleWriter,
)
from armarius.port import (
    DeleteCharacterForm,
    Fact,
    FormRequest,
    StepView,
    character_sheet,
    character_worksheet,
)
from armarius.port.forms import Answer
from armarius.port.houses import HermeticBackgroundForm
from armarius.port.parens import ChooseParensForm
from armarius.port.subject import character_read
from armarius.records import MAX_CHOICE_LENGTH, Character
from armarius.remote.protocol import (
    EditHermeticBackgroundMsg,
    WireProtocolError,
    build_command,
    decode_client_message,
)
from armarius.seats import Viewer, seat_view
from armarius.store import SagaReader, SagaStore

ANA, BEN, SG, OTHER = Seat("ana"), Seat("ben"), Seat("sg"), Seat("other")
VIEWERS = {
    "ana": Viewer("ana", "player"),
    "ben": Viewer("ben", "player"),
    "sg": Viewer("sg", "storyguide"),
    "other": Viewer("other", "storyguide"),
}
CATALOG = load_definitive_edition()
#: Known to nobody but their storyguide.
SEVERINUS = Character(
    id="severinus",
    name="Severinus",
    type="magus",
    house="house_bonisagus",
    storyguide_id="sg",
)
RUFUS = Character(
    id="rufus",
    name="Rufus",
    type="magus",
    owner="ana",
    storyguide_id="sg",
    parens_id="severinus",
)
PETRA = Character(id="petra", name="Petra", type="magus", known=True)
GROG = Character(id="grog", name="Hugo", type="grog", known=True)
NAMED = ("parens_id", "parens_name", "parens_house")
TOLD = (None, "Severinus", "house_bonisagus")
NOTHING = (None, "", None)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return new_saga(tmp_path, SEVERINUS, RUFUS, PETRA, GROG)


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        for seat, viewer in VIEWERS.items():
            single.admit(seat, viewer.role)
        yield single


class Edited(TypedDict, total=False):
    parens: Parens
    wizard_sigil: str
    sigil_holder_id: str


def edit(
    path: Path,
    actor: Actor,
    who: str = "rufus",
    also: tuple[str, ...] = (),
    **change: Unpack[Edited],
) -> EditHermeticBackground:
    """An edit of `who`, by one who read them and `also`."""
    with SagaReader.open(path) as saga:
        read = RecordsRead({i: saga.get(Character, i).version for i in (who, *also)})
    return EditHermeticBackground(actor=actor, read=read, character_id=who, **change)


def parens_of(path: Path, who: str = "rufus") -> tuple[object, ...]:
    with SagaReader.open(path) as saga:
        kept = saga.get(Character, who).record
    return tuple(getattr(kept, name) for name in NAMED)


def told(path: Path, seat: str, who: str = "rufus") -> tuple[object, ...]:
    """The parens as the seat's view has it, which the port must agree with."""
    viewer = VIEWERS[seat]
    with SagaReader.open(path) as saga:
        fields = next(
            each.fields
            for each in seat_view(saga, viewer).records
            if each.fields["id"] == who
        )
        found = character_read(saga, viewer, who, CATALOG)
    assert found is not None
    read = found[0].character
    sent = tuple(fields.get(name, default) for name, default in zip(NAMED, NOTHING))
    assert sent == tuple(getattr(read, name) for name in NAMED)
    return sent


def test_a_hidden_parens_is_told_by_name_and_to_whoever_plays_the_magus_alone(
    path: Path,
):
    """What is sent is the same as for a parens typed in, or the seat could
    tell that its magus was trained by someone in the saga."""
    linked = ("severinus", "", None)
    assert told(path, "ana") == TOLD
    assert told(path, "sg") == linked
    # Ben knows of a magus that the storyguide shows everyone.
    known = replace(RUFUS, id="marcus", owner="", known=True)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(known)
    assert told(path, "ben", "marcus") == NOTHING

    typed = {"parens_name": "Severinus", "parens_house": "house_bonisagus"}
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(RUFUS, parens_id=None, **typed))
    assert told(path, "ana") == TOLD == parens_of(path)

    # Revealed, the same magus is a link to all who can read them.
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(RUFUS)
        tx.put(replace(SEVERINUS, known=True))
    assert told(path, "ana") == linked
    assert told(path, "ben", "marcus") == linked


def test_a_hidden_parens_is_refused_as_one_who_isnt_there(
    path: Path, writer: SingleWriter
):
    """Petra is run by every storyguide, one of whom can't read Severinus."""
    words = {
        assert_refused_unchanged(
            writer,
            path,
            edit(path, OTHER, "petra", parens=Parens(character_id=named)),
            reason="invalid",
        ).words
        for named in ("severinus", "nobody", "grog", "petra")
    }
    assert words == {"A parens in the saga is another magus."}


@pytest.mark.parametrize(
    ("actor", "change"),
    [
        (ANA, {"parens": Parens(character_id="petra")}),
        (ANA, {"sigil_holder_id": "petra"}),
        (ANA, {"sigil_holder_id": ""}),
        (BEN, {"parens": Parens(name="Fortunata")}),
        (OTHER, {"parens": Parens(name="Fortunata")}),
        (OTHER, {"parens": Parens()}),
    ],
)
def test_a_player_only_names_a_parens_and_nobody_else_changes_one(
    path: Path, writer: SingleWriter, actor: Actor, change: Edited
):
    asked = edit(path, actor, **change)
    assert_refused_unchanged(writer, path, asked, reason="not permitted")


def test_no_edit_of_the_record_sets_or_changes_a_parens(
    path: Path, writer: SingleWriter
):
    odd = {"parens_name": "Fortunata", "parens_house": "house_criamon"}
    for actor in (SG, ANA, Desk()):
        for parens in ({"parens_id": "petra"}, {"parens_id": None, **odd}):
            with SagaReader.open(path) as saga:
                read = RecordsRead({"rufus": saga.get(Character, "rufus").version})
            record = replace(RUFUS, **parens)
            put = Put(actor=actor, read=read, record=record, words="Changed.")
            writer.submit(put).result(10)
            assert parens_of(path) == ("severinus", "", None)
            new = Character(id="", name="New", type="magus", **parens)
            made = writer.submit(Create(actor=actor, record=new, words="Made."))
            result = made.result(10)
            if isinstance(result, Applied):
                assert result.created_id
                assert parens_of(path, result.created_id) == NOTHING


def test_a_voting_sigil_goes_to_a_member_its_storyguide_can_read(
    path: Path, writer: SingleWriter
):
    """Severinus is hidden from the other storyguide, who runs Petra too."""
    words = {
        named: assert_refused_unchanged(
            writer,
            path,
            EditHermeticBackground(
                actor=OTHER,
                read=RecordsRead({"petra": 1, named: 1}),
                character_id="petra",
                sigil_holder_id=named,
            ),
        ).words.replace(named, "them")
        for named in ("severinus", "nobody")
    }
    assert words["severinus"] == words["nobody"]
    grog = edit(path, SG, also=("grog",), sigil_holder_id="grog")
    assert_refused_unchanged(writer, path, grog, reason="invalid", match="the Order")
    with SagaReader.open(path) as saga:
        held = replace(saga.get(Character, "petra").record, sigil_holder_id="severinus")
        read = RecordsRead({"petra": 1, "severinus": 1})
    lent = EditHermeticBackground(
        actor=SG, read=read, character_id="petra", sigil_holder_id="severinus"
    )
    assert outcome(writer.submit(lent).result(10)) == "applied"
    shown_nobody = edit(path, OTHER, "petra", sigil_holder_id="")
    assert outcome(writer.submit(shown_nobody).result(10)) == "applied"
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "petra").record == held


def test_a_parens_is_set_changed_and_cleared_with_a_line_that_names_nobody(
    path: Path, writer: SingleWriter
):
    petra, fortunata = Parens(character_id="petra"), Parens(name=" Fortunata  of Rome ")
    steps: tuple[
        tuple[Actor, str, tuple[str, ...], Parens, tuple[object, ...]], ...
    ] = (
        (Desk(), "petra", (), Parens(name="Notatus"), (None, "Notatus", None)),
        (ANA, "rufus", (), fortunata, (None, "Fortunata of Rome", None)),
        (SG, "rufus", ("petra",), petra, ("petra", "", None)),
        (ANA, "rufus", ("petra",), Parens(), NOTHING),
    )
    for actor, who, also, parens, kept in steps:
        asked = edit(path, actor, who, also, parens=parens)
        assert outcome(writer.submit(asked).result(10)) == "applied"
        assert parens_of(path, who) == kept
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()] == [
            "Petra's Parens changed.",
            *["Rufus's Parens changed."] * 3,
        ]


def test_sending_back_a_hidden_parens_as_shown_changes_nothing(
    path: Path, writer: SingleWriter
):
    """As it would for one typed in, so the answer doesn't tell them apart."""
    with SagaReader.open(path) as saga:
        counter = saga.change_counter
    shown = Parens(name="Severinus", house="house_bonisagus")
    assert outcome(writer.submit(edit(path, ANA, parens=shown)).result(10)) == "applied"
    with SagaReader.open(path) as saga:
        assert saga.change_counter == counter
    both = edit(path, ANA, parens=shown, wizard_sigil="A smell of rain.")
    assert outcome(writer.submit(both).result(10)) == "applied"
    assert parens_of(path) == ("severinus", "", None)
    with SagaReader.open(path) as saga:
        assert [e.words for e in saga.diary()] == ["Rufus's Wizard's Sigil changed."]


def test_a_parens_hidden_or_revealed_meanwhile_must_be_read_again(
    path: Path, writer: SingleWriter
):
    link = edit(path, SG, also=("petra",), parens=Parens(character_id="petra"))
    unread = replace(link, read=RecordsRead({"rufus": 1}))
    typed = edit(path, ANA, parens=Parens(name="Fortunata"))
    for who, actor, known in (("petra", Desk(), False), ("severinus", SG, True)):
        with SagaReader.open(path) as saga:
            stored = saga.get(Character, who)
        put = Put(
            actor=actor,
            read=RecordsRead({who: stored.version}),
            record=replace(stored.record, known=known),
            words="Changed.",
        )
        assert outcome(writer.submit(put).result(10)) == "applied"
    assert_refused_unchanged(writer, path, link, reason="stale")
    assert_refused_unchanged(writer, path, unread, reason="stale", match="Parens")
    assert_refused_unchanged(writer, path, typed, reason="stale", match="Parens")


def test_reading_someone_else_hides_the_line_from_no_storyguide(path: Path):
    """Petra is another storyguide's, and Rufus's own still reads the line."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(PETRA, storyguide_id="other"))
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        asked = edit(path, ANA, also=("petra",), parens=Parens(name="Fortunata"))
        assert outcome(writer.submit(asked).result(10)) == "applied"
    with SagaReader.open(path) as saga:
        read = [entry.words for entry in diary_read(saga, VIEWERS["sg"])]
    assert read == ["Rufus's Parens changed."]


@pytest.mark.parametrize(
    ("who", "parens", "words"),
    [
        ("petra", Parens(house="house_bonisagus"), "goes with their name"),
        ("petra", Parens(name="X", house="vf_tough"), "no such House"),
        ("petra", Parens(name="X" * (MAX_CHOICE_LENGTH + 1)), "too long"),
        ("petra", Parens(name="X", character_id="rufus"), "not both"),
        ("grog", Parens(name="Fortunata"), "Only a magus"),
    ],
)
def test_a_parens_that_makes_no_sense_is_refused(
    path: Path, writer: SingleWriter, who: str, parens: Parens, words: str
):
    asked = edit(path, SG, who, parens=parens)
    assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)


def test_all_of_the_background_is_one_change_and_a_stale_one_is_refused(
    path: Path, writer: SingleWriter
):
    whole = edit(
        path,
        SG,
        also=("severinus",),
        parens=Parens(character_id="petra"),
        wizard_sigil="A smell of rain.",
        sigil_holder_id="petra",
    )
    assert_refused_unchanged(writer, path, whole, reason="invalid", match="read")
    own = edit(path, SG, sigil_holder_id="rufus")
    assert_refused_unchanged(writer, path, own, reason="invalid", match="someone else")
    read = RecordsRead({"rufus": 1, "severinus": 1, "petra": 1})
    whole = replace(whole, read=read)
    assert outcome(writer.submit(whole).result(10)) == "applied"
    with SagaReader.open(path) as saga:
        kept = saga.get(Character, "rufus").record
        assert [e.words for e in saga.diary()] == [
            "Rufus's Hermetic Background changed."
        ]
    assert kept == replace(
        RUFUS,
        parens_id="petra",
        wizard_sigil="A smell of rain.",
        sigil_holder_id="petra",
    )
    assert_refused_unchanged(writer, path, whole, reason="stale")


def test_deleting_a_parens_leaves_their_name_and_house_to_those_they_trained(
    path: Path,
):
    """Their player is sent the same as before, so they can't tell that someone
    they never knew of has gone. A name longer than one may be typed is cut."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(SEVERINUS, name="S" * (MAX_CHOICE_LENGTH + 1)))
    before = told(path, "ana")
    assert before == (None, "S" * MAX_CHOICE_LENGTH, "house_bonisagus")
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        read = RecordsRead({"severinus": 2})
        gone = Delete(actor=SG, read=read, character_id="severinus")
        assert outcome(writer.submit(gone).result(10)) == "applied"
    assert parens_of(path) == before == told(path, "ana")
    with SagaReader.open(path) as saga:
        assert not any(diary_read(saga, VIEWERS[each]) for each in VIEWERS)


def sheet_lines(path: Path, seat: str, who: str) -> list[tuple[str, ...]]:
    """What the sheet says of a parens and of filii, with whose sheet it opens."""
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, VIEWERS[seat], who, CATALOG)
    assert sheet is not None
    listed = next(s for s in sheet.sections if s.key == "hermetic_background")
    assert bool(listed.groups) == any(entry.group for entry in listed.entries)
    return [
        (*entry.cells, entry.opens)
        for entry in listed.entries
        if entry.key == "Parens" or entry.group == "Filii"
    ]


def test_the_sheet_names_a_parens_and_filii_only_as_far_as_each_viewer_may_know(
    path: Path,
):
    marcus = replace(
        RUFUS, id="marcus", name="Marcus", owner="", known=True, house="house_criamon"
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(marcus)
        tx.put(replace(RUFUS, id="quintus", name="Quintus", owner=""))
    assert sheet_lines(path, "sg", "rufus") == [("Parens", "Severinus", "severinus")]
    assert sheet_lines(path, "ana", "rufus") == [
        ("Parens", "Severinus ex Bonisagus", "")
    ]
    # Nothing tells a magus with a parens Ben may not know of from one with none.
    assert sheet_lines(path, "ben", "marcus") == sheet_lines(path, "ben", "petra") == []
    marcus_line = ("House Criamon", "Marcus", "marcus")
    rufus_line = ("No House", "Rufus", "rufus")
    assert sheet_lines(path, "sg", "severinus") == [
        ("Parens", "", ""),
        marcus_line,
        ("No House", "Quintus", "quintus"),
        rufus_line,
    ]

    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(SEVERINUS, known=True))
    for seat in ("ana", "ben"):
        assert sheet_lines(path, seat, "severinus") == [marcus_line, rufus_line]
    assert sheet_lines(path, "ben", "marcus") == [("Parens", "Severinus", "severinus")]

    # Each list is who it is now, and only of magi.
    saves(path, edit(path, SG, also=("severinus",), parens=Parens(name="Fortunata")))
    assert sheet_lines(path, "ben", "severinus") == [marcus_line]
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(marcus, type="companion"))
    assert sheet_lines(path, "ben", "severinus") == []


def asked(
    path: Path, seat: str, form: HermeticBackgroundForm | ChooseParensForm
) -> FormRequest[EditHermeticBackground]:
    with SagaReader.open(path) as saga:
        request = form.request(saga, VIEWERS[seat], CATALOG)
    assert request is not None
    return request


def saves(path: Path, command: EditHermeticBackground) -> None:
    with writer_on(path) as writer:
        for seat, viewer in VIEWERS.items():
            writer.admit(seat, viewer.role)
        assert outcome(writer.submit(command).result(10)) == "applied"


def starts(
    request: FormRequest[EditHermeticBackground], **given: str
) -> dict[str, Answer]:
    """Every question with what it starts from, or the answer `given`."""
    answers: dict[str, Answer] = dict(given)
    for _ in range(3):
        questions = request.asks(answers).questions
        answers = {q.key: answers.get(q.key, q.now) for q in questions}
    return answers


def test_a_player_is_asked_for_a_name_and_keeps_a_hidden_parens_unless_it_changes(
    path: Path,
):
    request = asked(path, "ana", HermeticBackgroundForm(character_id="rufus"))
    shown = starts(request)
    assert shown == {
        "parens_name": "Severinus",
        "parens_house": "house_bonisagus",
        "wizard_sigil": "",
    }
    kept = request.command({**shown, "wizard_sigil": "A smell of rain."})
    assert kept.parens is None
    saves(path, kept)
    assert parens_of(path) == ("severinus", "", None)

    request = asked(path, "ana", HermeticBackgroundForm(character_id="rufus"))
    for name, problem in (
        ("", "Type the parens's name, or choose no House."),
        ("x" * (MAX_CHOICE_LENGTH + 1), "The parens's name is too long."),
    ):
        assert request.asks({**shown, "parens_name": name}).problem == problem
    named = {**shown, "parens_name": "Fortunata", "parens_house": "(none)"}
    saves(path, request.command(named))
    assert parens_of(path) == (None, "Fortunata", None)


def test_a_player_starts_from_the_name_of_a_parens_they_know_of(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(SEVERINUS, known=True))
    request = asked(path, "ana", HermeticBackgroundForm(character_id="rufus"))
    shown = starts(request)
    assert shown["parens_name"] == "Severinus" and "parens" not in shown
    assert request.command(shown).parens is None
    cleared = request.command({**shown, "parens_name": "", "parens_house": "(none)"})
    assert cleared.parens == Parens()
    saves(path, cleared)
    assert parens_of(path) == NOTHING


def test_what_a_known_parens_has_that_cant_be_typed_is_no_bar_to_a_change(path: Path):
    """A name longer than one may be typed, and a House no pack has any more."""
    odd = replace(
        SEVERINUS, known=True, name="S" * (MAX_CHOICE_LENGTH + 1), house="house_gone"
    )
    for change, kept in (
        ({"parens_house": "house_criamon"}, ("S" * MAX_CHOICE_LENGTH, "house_criamon")),
        ({"parens_name": "Fortunata"}, ("Fortunata", "house_gone")),
    ):
        with SagaStore.open(path) as saga, saga.write() as tx:
            tx.put(odd)
            tx.put(RUFUS)
        request = asked(path, "ana", HermeticBackgroundForm(character_id="rufus"))
        answers = {**starts(request), **change}
        assert not request.asks(answers).problem
        saves(path, request.command(answers))
        assert parens_of(path) == (None, *kept)


def test_a_storyguide_picks_a_magus_of_the_saga_or_types_a_name(path: Path):
    form = HermeticBackgroundForm(character_id="rufus")
    request = asked(path, "sg", form)
    questions = {q.key: q for q in request.asks({}).questions}
    assert list(questions) == ["parens", "wizard_sigil", "holder"]
    offered = [(c.value, c.label) for c in questions["parens"].choices]
    assert offered == [
        ("(typed)", "Not in this saga: type below"),
        ("petra", "Petra"),
        ("severinus", "Severinus"),
    ]
    assert request.command(starts(request)).parens is None
    linked = request.command(starts(request, parens="petra"))
    assert linked.parens == Parens(character_id="petra")
    saves(path, linked)
    assert parens_of(path) == ("petra", "", None)

    request = asked(path, "sg", form)
    typed = starts(request, parens="(typed)", parens_name="Fortunata")
    assert list(typed)[:3] == ["parens", "parens_name", "parens_house"]
    saves(path, request.command(typed))
    assert parens_of(path) == (None, "Fortunata", None)


def test_the_worksheet_chooses_the_parens_of_a_magus_alone(path: Path):
    def step(seat: str, who: str) -> StepView | None:
        with SagaReader.open(path) as saga:
            made = character_worksheet(saga, VIEWERS[seat], who, CATALOG)
        assert made is not None
        found = [each for each in made.steps if each.title == "Apprenticeship"]
        return found[0] if found else None

    making = replace(
        RUFUS, play_state="In Creation", year_of_birth=1190, apprenticed_at=10
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(making)
        tx.put(replace(making, id="comes", type="companion", parens_id=None))
    for seat in ("ana", "sg"):
        shown = step(seat, "rufus")
        assert shown is not None
        assert shown.settled == (Fact(label="Parens", value="Severinus ex Bonisagus"),)
        assert "Choose Parens" in [act.label for act in shown.acts]
    other = step("ana", "comes")
    assert other is None or not other.settled

    request = asked(path, "ana", ChooseParensForm(character_id="rufus"))
    assert list(starts(request)) == ["parens_name", "parens_house"]
    named = request.command({"parens_name": "Fortunata", "parens_house": "(none)"})
    saves(path, named)
    assert parens_of(path) == (None, "Fortunata", None)
    with SagaReader.open(path) as saga:
        for who in ("comes", "petra"):
            form = ChooseParensForm(character_id=who)
            assert form.request(saga, VIEWERS["sg"], CATALOG) is None


def test_the_delete_box_names_only_the_filii_its_reader_knows_of(path: Path):
    form = DeleteCharacterForm(character_id="severinus")
    hidden = replace(RUFUS, id="marcus", name="Marcus", owner="", storyguide_id="other")
    for filius, names in (
        (hidden, "Rufus keeps"),
        (replace(hidden, storyguide_id="sg"), "Marcus and Rufus keep"),
    ):
        with SagaStore.open(path) as saga, saga.write() as tx:
            tx.put(filius)
        with SagaReader.open(path) as saga:
            request = form.request(saga, VIEWERS["sg"], CATALOG)
        assert request is not None
        line = f"\n{names} Severinus's name and House as their Parens.\n"
        assert line in request.asks({}).says


def test_a_background_sent_by_a_seat_is_read_whole_and_says_no_more_than_it_may():
    message = {
        "type": "edit_hermetic_background",
        "request_id": "r",
        "as_role": "player",
        "character_id": "rufus",
        "read": {"rufus": 1},
        "parens": {"name": "Severinus", "house": "house_bonisagus"},
        "sigil_holder_id": "",
    }
    sent = decode_client_message(json.dumps(message).encode())
    assert isinstance(sent, EditHermeticBackgroundMsg)
    assert build_command(sent, "ana") == EditHermeticBackground(
        actor=ANA,
        read=RecordsRead({"rufus": 1}),
        character_id="rufus",
        parens=Parens(name="Severinus", house="house_bonisagus"),
        sigil_holder_id="",
    )
    for wrong in (
        {"parens": {"name": "x" * (MAX_CHOICE_LENGTH + 1)}},
        {"parens": {"character_id": "../c"}},
        {"parens": {"filii": ["petra"]}},
        {"sigil_holder_id": "../c"},
    ):
        with pytest.raises(WireProtocolError) as caught:
            decode_client_message(json.dumps({**message, **wrong}).encode())
        assert caught.value.code == "malformed"
