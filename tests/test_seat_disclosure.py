"""Field redaction, Create field stripping, hidden-record non-disclosure,
unlisted command refusal and reserved seat ids
(docs/threat-model-remote-seats.md)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from conftest import MAY_CAST, assert_refused_unchanged, writer_on
from seat_permissions_kit import (
    ANA,
    ANAS,
    AWARE,
    BENS,
    BRAVE,
    GIVEN_XP,
    HIDDEN,
    KNOWN,
    KNOWN_FOR,
    NEW,
    OPEN,
    OTHER_SG,
    OWN_ENTRY,
    PILUM,
    SECRET,
    SEEDED,
    SEEN,
    SG,
    SPENT,
    outcome,
    path_fixture,  # noqa: F401
    put,
    writer_fixture,  # noqa: F401
)

from armarius import commands
from armarius.commands import (
    PERMISSIONS,
    Actor,
    Applied,
    Change,
    Command,
    Create,
    Desk,
    Put,
    RecordsRead,
    Seat,
    SingleWriter,
)
from armarius.records import Character, Covenant, Record
from armarius.remote.registry import InviteError, SeatRegistry
from armarius.seats import HOST, TROUPE, Field
from armarius.store import InvalidRecord, SagaReader, SagaStore, SavedPlayer


def test_an_edit_keeps_what_its_player_couldnt_see_or_change(
    path: Path, writer: SingleWriter
):
    sent = Character(
        id="anas",
        name="Tytalus the Elder",
        owner="ana",
        covenant_id=None,
        known=True,
        storyguide_id="ana",
        secrets=(),
        private_notes="Trusts Tremere.",
        abilities=(AWARE,),
        spells=(PILUM,),
        virtues_and_flaws=MAY_CAST,
        personality_traits=(BRAVE,),
        reputations=(KNOWN_FOR,),
        confidence_gained=9,
        creation_ledger=(SPENT,),
        sigil_holder_id="open",
    )

    assert outcome(put(writer, ANA, sent)) == "applied"
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "anas").record == replace(
            ANAS, name="Tytalus the Elder", private_notes="Trusts Tremere."
        )

    assert outcome(put(writer, ANA, replace(sent, covenant_id="known"), 2)) == "applied"
    cleared = replace(sent, covenant_id=None)
    assert outcome(put(writer, ANA, cleared, 3, known=SEEDED)) == "applied"
    with SagaReader.open(path) as saga:
        kept = saga.get(Character, "anas").record
        assert (kept.covenant_id, kept.secrets) == (None, (SECRET,))


def test_a_new_character_takes_no_storyguides_fields_from_its_player(
    path: Path, writer: SingleWriter
):
    said: Any = {"name": "Trianoma", "play_state": "In Creation", "concept": "Bold"}
    sent = Character(
        id="",
        owner="ana",
        storyguide_id="sg",
        known=True,
        secrets=(SECRET,),
        confidence_raises=5,
        creation_ledger=(SPENT,),
        **said,
    )

    first = writer.submit(Create(actor=ANA, record=sent, words="Created.")).result(10)
    second = writer.submit(Create(actor=ANA, record=sent, words="Created.")).result(10)
    assert isinstance(first, Applied) and first.created_id
    assert isinstance(second, Applied) and second.created_id
    assert first.created_id != second.created_id
    assert first.event is not None and first.event.records == frozenset(
        {first.created_id}
    )
    with SagaReader.open(path) as saga:
        assert saga.get(Character, first.created_id).record == Character(
            id=first.created_id, owner="ana", **said
        )

    pooled = replace(sent, owner=TROUPE)
    asked = Create(actor=ANA, record=pooled, words="Created.")
    third = writer.submit(asked).result(10)
    assert isinstance(third, Applied) and third.created_id
    with SagaReader.open(path) as saga:
        assert saga.get(Character, third.created_id).record == Character(
            id=third.created_id, owner=TROUPE, **said
        )

    # In Play is every character's default, and not a player's to start at.
    for name, value in (
        ("play_state", "In Play"),
        ("stamina", 1),
        ("house", "house_a"),
        ("mythic_kind", "kind_a"),
        ("virtues_and_flaws", (OWN_ENTRY,)),
        ("abilities", (GIVEN_XP,)),
        ("reputations", (KNOWN_FOR,)),
    ):
        closed = replace(sent, **{name: value})
        asked = Create(actor=ANA, record=closed, words="Created.")
        # The words name the field and give back nothing of its value.
        refused = assert_refused_unchanged(writer, path, asked, reason="invalid")
        assert refused.words == f"{name!r} can't be changed by editing the record."
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (SEEDED + 3, 3)
        assert len(saga.find(Character)) == 7 + 3

    # A Create carrying an id is refused, and unauthorised Creates are refused.
    carried = Create(
        actor=Desk(), record=Covenant(id="chosen", name="Bad"), words="No."
    )
    refused = assert_refused_unchanged(writer, path, carried, reason="invalid")
    assert refused.words == "A new record must not carry an id."
    for actor, record in (
        (ANA, Character(id="", name="Not hers", owner="ben")),
        (ANA, Covenant(id="", name="Not a player's")),
        (SG, Covenant(id="", name="For another", storyguide_id="other")),
    ):
        asked = Create(actor=actor, record=record, words="No.")
        assert outcome(writer.submit(asked).result(10)) == "not permitted"


def test_only_a_field_its_player_sets_says_how_it_starts():
    with pytest.raises(ValueError, match="its player sets"):
        Field(read="anyone", change="storyguide", starts=("In Creation",))


@pytest.mark.parametrize(
    "hides", [{"read": "player"}, {"link": True}, {"picture": True}]
)
@pytest.mark.parametrize("closing", ["closed", "fixed"])
def test_a_field_that_can_hide_something_cant_be_closed(
    hides: dict[str, Any], closing: str
):
    """Refusing an edit of one would tell its sender that there is something."""
    with pytest.raises(ValueError, match="every reader reads"):
        Field(**{"read": "anyone", closing: lambda *_: True, **hides})


def test_a_storyguides_edit_keeps_a_link_only_another_storyguide_may_see(
    path: Path, writer: SingleWriter
):
    # Confidence and the creation ledger change by their own Commands alone,
    # for a storyguide too.
    sent = replace(
        SEEN,
        name="Changed",
        type="magus",
        secrets=(),
        confidence_spent=2,
        creation_ledger=(SPENT,),
        sigil_holder_id="theirs",
    )

    assert outcome(put(writer, OTHER_SG, sent)) == "applied"
    with SagaReader.open(path) as saga:
        kept = saga.get(Character, "anas").record
        assert (kept.covenant_id, kept.name, kept.secrets) == ("hidden", "Changed", ())
        assert (kept.confidence_spent, kept.sigil_holder_id) == (0, "theirs")
        assert kept.creation_ledger == ()


def test_a_sigil_holder_who_is_hidden_is_refused_as_one_who_isnt_there(
    path: Path, writer: SingleWriter
):
    def kept() -> object:
        with SagaReader.open(path) as saga:
            return saga.change_counter, saga.find(Character), saga.diary()

    spy = Character(id="", name="A spy", storyguide_id="sg")
    made = writer.submit(Create(actor=SG, record=spy, words="Made.")).result(10)
    assert isinstance(made, Applied) and made.created_id
    # A new character has no id yet, so a link to nothing isn't one to itself.
    # Magi, so that only the holder can be what is refused.
    filius = Character(id="", name="A filius", type="magus")
    magus = replace(OPEN, type="magus")
    before = kept()
    answers = [
        result
        for holder in (made.created_id, "nothing")
        for result in (
            put(writer, OTHER_SG, replace(magus, sigil_holder_id=holder)),
            writer.submit(
                Create(
                    actor=OTHER_SG,
                    record=replace(filius, sigil_holder_id=holder),
                    words="Made.",
                )
            ).result(10),
        )
    ]

    assert answers[:2] == answers[2:]
    assert [outcome(answer) for answer in answers[:2]] == ["invalid"] * 2
    assert not any("the Order" in str(answer) for answer in answers)
    assert kept() == before


@pytest.mark.parametrize("name", ["Tytalus", 7])
def test_a_link_to_a_hidden_record_is_refused_as_one_to_nothing(
    writer: SingleWriter, name: str
):
    hidden, missing = (
        put(writer, ANA, replace(ANAS, name=name, covenant_id=covenant))
        for covenant in ("hidden", "nothing")
    )

    assert hidden == missing
    assert outcome(hidden) == "invalid"


def test_a_hidden_portrait_is_refused_as_one_the_saga_hasnt(path: Path):
    with SagaStore.open(path) as saga, saga.write() as tx:
        shown = tx.keep_picture("portraits", b"\x89PNG\r\n\x1a\nshown")
        hidden = tx.keep_picture("portraits", b"\x89PNG\r\n\x1a\nhidden")
        tx.put(replace(OPEN, portrait=shown))
        tx.put(Character(id="secret", name="A spy", portrait=hidden))
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        asked = [
            put(writer, ANA, replace(SEEN, portrait=p)) for p in (hidden, "0" * 64)
        ]
        taken = put(writer, ANA, replace(SEEN, portrait=shown))

    assert asked[0] == asked[1]
    assert (outcome(asked[0]), outcome(taken)) == ("invalid", "applied")


@pytest.mark.parametrize("was_read", [False, True])
@pytest.mark.parametrize(
    ("actor", "record"),
    [
        (ANA, replace(NEW, owner="ana")),
        (ANA, replace(KNOWN, name="Probe")),
        (OTHER_SG, Covenant(id="", name="Probe")),
    ],
)
def test_a_put_at_a_hidden_id_is_refused_as_one_at_no_record(
    path: Path, writer: SingleWriter, actor: Actor, record: Record, was_read: bool
):
    def ask(record_id: str) -> tuple[str, str]:
        asked = Put(
            actor=actor,
            read=RecordsRead({record_id: SEEDED} if was_read else {}),
            record=replace(record, id=record_id),
            words="Probed.",
        )
        result = assert_refused_unchanged(writer, path, asked)
        return result.reason, result.words.replace(record_id, "...")

    assert ask("hidden") == ask("nothing")


def test_a_link_shown_since_isnt_cleared_by_an_edit_that_never_saw_it(
    path: Path, writer: SingleWriter
):
    assert outcome(put(writer, SG, replace(HIDDEN, known=True))) == "applied"

    refused = assert_refused_unchanged(
        writer,
        path,
        lambda: put(writer, ANA, replace(SEEN, name="Changed")),
        reason="invalid",
    )
    assert refused.words == "What this links to has changed since it was read."
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "anas").record == ANAS


def test_a_hidden_record_reads_as_absent_to_the_stale_check(
    path: Path, writer: SingleWriter
):
    edit = replace(ANAS, covenant_id="known")

    refused_hidden = assert_refused_unchanged(
        writer, path, lambda: put(writer, ANA, edit, hidden=SEEDED), reason="stale"
    )
    assert refused_hidden.words == "Changed since it was read: hidden."
    refused_nothing = assert_refused_unchanged(
        writer, path, lambda: put(writer, ANA, edit, nothing=SEEDED), reason="stale"
    )
    assert refused_nothing.words == "Changed since it was read: nothing."
    assert outcome(put(writer, ANA, edit, hidden=0, nothing=0)) == "applied"


@dataclass(frozen=True, slots=True, kw_only=True)
class Unlisted(Command):
    def apply(self, change: Change) -> str:
        change.write.put(OPEN)
        return "Changed."


def test_a_command_with_no_rule_is_refused_to_everyone(writer: SingleWriter):
    """Give each new Command a row in PERMISSIONS (commands/permissions.py)."""
    for actor in (Desk(), SG, ANA):
        asked = Unlisted(actor=actor, read=RecordsRead({}))
        assert outcome(writer.submit(asked).result(10)) == "not permitted"
    exported = {
        c
        for c in vars(commands).values()
        if isinstance(c, type) and issubclass(c, commands.SagaCommand)
    } - {commands.SagaCommand, Command}
    assert exported - set(PERMISSIONS) == set()


@pytest.mark.parametrize("name", [HOST, TROUPE, ""])
def test_a_seat_cant_take_the_hosts_name_or_the_troupes(
    writer: SingleWriter, name: str
):
    with pytest.raises(ValueError, match="seat"):
        writer.admit(name, "storyguide")
    with pytest.raises(ValueError, match="seat"):
        writer.seats.sync_admissions([(name, "storyguide")])
    with pytest.raises(InviteError, match="seat"):
        SeatRegistry("0" * 64, "saga").add_player(name, "storyguide", None)
    with pytest.raises(InvalidRecord, match="Player id"):
        SavedPlayer(id=name, name="Ana", role="player")
    assert outcome(put(writer, Seat(name), replace(OPEN, name="Changed"))) == "revoked"


def test_a_diary_entry_keeps_what_it_is_about_and_the_role_it_was_asked_in(
    path: Path, writer: SingleWriter
):
    put(writer, SG, replace(BENS, covenant_id="known"), known=SEEDED, nothing=0)
    put(writer, ANA, replace(SEEN, name="Changed"))
    with SagaReader.open(path) as saga:
        assert [(e.about, e.as_player) for e in saga.diary()] == [
            ({"bens", "known"}, False),
            ({"anas"}, True),
        ]
