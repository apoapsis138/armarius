"""Who may ask for each change (docs/threat-model-remote-seats.md, sections 4
and 6), at the Command seam: a Command goes in, and its answer and the saga
are read back."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from armarius import commands
from armarius.commands import (
    PERMISSIONS,
    Actor,
    AdvanceSeason,
    Applied,
    Change,
    Command,
    Desk,
    Put,
    RecordsRead,
    Refused,
    Result,
    Seat,
    SingleWriter,
    WholeSaga,
)
from armarius.records import Character, Covenant, Record, SagaInfo, Secret
from armarius.rules.dice import SeededDice
from armarius.seats import HOST
from armarius.store import SagaReader, SagaStore

ANA, BEN = Seat("ana"), Seat("ben")
SG, OTHER_SG = Seat("sg"), Seat("other")

KNOWN = Covenant(id="known", name="Durenmar", known=True, storyguide_id="sg")
HIDDEN = Covenant(id="hidden", name="Unknown", storyguide_id="sg")
SECRET = Secret(id="s-1", title="Lineage", text="Merinita's.")
#: Ana's magus, run by no storyguide in particular.
ANAS = Character(
    id="anas",
    name="Tytalus",
    owner="ana",
    covenant_id="hidden",
    secrets=(SECRET,),
    private_notes="Hates Tremere.",
)
#: The same as anyone but `sg` reads it, its link to a hidden record as none.
SEEN = replace(ANAS, covenant_id=None)
#: Ben's magus, run by the storyguide `sg`.
BENS = Character(id="bens", name="Bonisagus", owner="ben", storyguide_id="sg")
OPEN = Character(id="open", name="A grog", known=True)
#: The version every record in the fixture is at.
SEEDED = 1


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = tmp_path / "Durenmar.armarius"
    info = SagaInfo(name="Durenmar", year=1220, season="Spring")
    with SagaStore.create(path, info) as saga, saga.write() as tx:
        for record in (KNOWN, HIDDEN, ANAS, BENS, OPEN):
            tx.put(record)
    return path


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    single = SingleWriter(path, dice=SeededDice(1220))
    single.admit("ana", "player")
    single.admit("ben", "player")
    single.admit("sg", "storyguide")
    single.admit("other", "storyguide")
    yield single
    single.close()


def put(
    writer: SingleWriter,
    actor: Actor,
    record: Record,
    version: int = SEEDED,
    **also_read: int,
) -> Result:
    read = RecordsRead({record.id: version, **also_read})
    asked = Put(actor=actor, read=read, record=record, words="Changed.")
    return writer.submit(asked).result(10)


def outcome(result: Result) -> str:
    return "applied" if isinstance(result, Applied) else result.reason


NEW = Character(id="new", name="Trianoma")


@pytest.mark.parametrize(
    ("actor", "record", "version", "expected"),
    [
        (ANA, replace(SEEN, name="Changed"), 1, "applied"),
        (ANA, replace(SEEN, owner="ben"), 1, "not permitted"),
        (ANA, replace(BENS, name="Changed"), 1, "not permitted"),
        (ANA, replace(BENS, owner="ana"), 1, "not permitted"),
        (ANA, replace(OPEN, owner="ana"), 1, "not permitted"),
        (ANA, replace(KNOWN, name="Changed"), 1, "not permitted"),
        (ANA, replace(NEW, owner="ana"), 0, "applied"),
        (ANA, replace(NEW, owner="ben"), 0, "not permitted"),
        (ANA, NEW, 0, "not permitted"),
        (SG, replace(HIDDEN, name="Changed"), 1, "applied"),
        (SG, replace(OPEN, name="Changed"), 1, "applied"),
        (OTHER_SG, replace(BENS, name="Changed"), 1, "not permitted"),
        (OTHER_SG, replace(BENS, storyguide_id="other"), 1, "not permitted"),
        (Desk(), replace(BENS, name="Changed"), 1, "not permitted"),
        (Desk(), replace(SEEN, name="Changed"), 1, "applied"),
        # Taking a record nobody runs, handing one's own on, releasing it.
        (SG, replace(OPEN, storyguide_id="sg"), 1, "applied"),
        (SG, replace(OPEN, storyguide_id="other"), 1, "not permitted"),
        (SG, replace(BENS, storyguide_id="other"), 1, "applied"),
        (SG, replace(BENS, storyguide_id=""), 1, "applied"),
        (SG, replace(NEW, storyguide_id="other"), 0, "not permitted"),
        # Changed since it was read, and never permitted: permission first.
        (ANA, replace(SEEN, name="Changed"), 0, "stale"),
        (ANA, replace(BENS, name="Changed"), 0, "not permitted"),
        (Seat("stranger"), replace(OPEN, name="Changed"), 1, "revoked"),
    ],
)
def test_who_may_put_which_record(
    path: Path,
    writer: SingleWriter,
    actor: Actor,
    record: Record,
    version: int,
    expected: str,
):
    assert outcome(put(writer, actor, record, version)) == expected
    with SagaReader.open(path) as saga:
        assert saga.change_counter == SEEDED + (expected == "applied")


@pytest.mark.parametrize(
    ("actor", "expected"),
    [
        (ANA, "not permitted"),
        (SG, "applied"),
        (OTHER_SG, "applied"),
        (Desk(), "applied"),
        (Seat("stranger"), "revoked"),
    ],
)
def test_who_may_advance_the_season(writer: SingleWriter, actor: Actor, expected: str):
    asked = AdvanceSeason(actor=actor, read=WholeSaga(SEEDED))
    assert outcome(writer.submit(asked).result(10)) == expected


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
    )

    assert outcome(put(writer, ANA, sent)) == "applied"
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "anas").record == replace(
            ANAS, name="Tytalus the Elder", private_notes="Trusts Tremere."
        )

    assert outcome(put(writer, ANA, replace(sent, covenant_id="known"), 2)) == "applied"
    assert outcome(put(writer, ANA, replace(sent, covenant_id=None), 3)) == "applied"
    with SagaReader.open(path) as saga:
        kept = saga.get(Character, "anas").record
        assert (kept.covenant_id, kept.secrets) == (None, (SECRET,))


def test_a_new_character_takes_no_storyguides_fields_from_its_player(
    path: Path, writer: SingleWriter
):
    sent = replace(
        NEW,
        owner="ana",
        storyguide_id="sg",
        known=True,
        secrets=(SECRET,),
        concept="Bold",
    )

    assert outcome(put(writer, ANA, sent, 0)) == "applied"
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "new").record == Character(
            id="new", name="Trianoma", owner="ana", concept="Bold"
        )


def test_a_storyguides_edit_keeps_a_link_only_another_storyguide_may_see(
    path: Path, writer: SingleWriter
):
    sent = replace(SEEN, name="Changed", secrets=())

    assert outcome(put(writer, OTHER_SG, sent)) == "applied"
    with SagaReader.open(path) as saga:
        kept = saga.get(Character, "anas").record
        assert (kept.covenant_id, kept.name, kept.secrets) == ("hidden", "Changed", ())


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


def test_a_hidden_record_reads_as_absent_to_the_stale_check(writer: SingleWriter):
    edit = replace(ANAS, covenant_id="known")

    assert put(writer, ANA, edit, hidden=SEEDED) == Refused(
        "stale", "Changed since it was read: hidden."
    )
    assert put(writer, ANA, edit, nothing=SEEDED) == Refused(
        "stale", "Changed since it was read: nothing."
    )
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
        cls
        for cls in vars(commands).values()
        if isinstance(cls, type) and issubclass(cls, Command) and cls is not Command
    }
    assert exported - set(PERMISSIONS) == set()


@pytest.mark.parametrize("name", [HOST, ""])
def test_a_seat_cant_take_the_hosts_name(writer: SingleWriter, name: str):
    with pytest.raises(ValueError, match="seat"):
        writer.admit(name, "storyguide")
    assert outcome(put(writer, Seat(name), replace(OPEN, name="Changed"))) == "revoked"


def test_a_diary_entry_keeps_the_records_it_read_and_changed(
    path: Path, writer: SingleWriter
):
    put(writer, SG, replace(BENS, covenant_id="known"), known=SEEDED, nothing=0)
    with SagaReader.open(path) as saga:
        assert saga.diary()[-1].about == {"bens", "known"}
