"""Rolls made at a Place of the saga: the host works its aura out, and whoever
asked is told of it only what they may know.

All *Ars Magica Fifth Edition: Definitive Edition*, printed pages: Realm
Interaction p. 411, a power used in a regio p. 422, Faerie Magic p. 236."""

from __future__ import annotations

import json
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
    holding,
    made_up_pack,
    new_saga,
    taken_as,
    writer_on,
)
from rules_kit import CAST, FLAMMA, switch_rule
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    AddPlace,
    Applied,
    AtPlace,
    BotchDice,
    CastSpell,
    Desk,
    RecordsRead,
    RevealPlace,
    RollEvent,
    Seat,
    SingleWriter,
    SwitchRule,
)
from armarius.records import (
    Aura,
    CalendarEntry,
    Character,
    DayKind,
    DayRating,
    Place,
    Record,
    Recurrence,
    SagaDate,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.protocol import (
    BaseBotchDiceMsg,
    WireProtocolError,
    build_roll,
    decode_client_message,
)
from armarius.rules import NO_AURA, ActingAura, Line
from armarius.store import SagaReader

SG_SEAT, OTHER_SEAT, ANA_SEAT = Seat("sg"), Seat("other"), Seat("ana")

FAERIE = Aura(realm="faerie", rating=5)
HIDDEN_FAERIE = replace(FAERIE, known=False)
MAGIC = Aura(realm="magic", rating=3)
#: Known to everyone, and run by every storyguide.
MOUND = Place(id="mound", name="Old Mound", auras=(FAERIE,), known=True)
WEEKDAY = SagaDate(year=1220, month=3, day=2)


def _at_night(aura: Aura, rating: int) -> Aura:
    return replace(aura, day_ratings=(DayRating(rating=rating, day_kind="night"),))


@contextmanager
def _saga(
    folder: Path,
    *records: Record,
    flamma: Character = FLAMMA,
    date: SagaDate = WEEKDAY,
    **options: Any,
) -> Generator[tuple[SingleWriter, SagaReader]]:
    flamma = replace(flamma, owner="ana")
    path = new_saga(folder, flamma, *records, info=replace(INFO, date=date))
    with writer_on(path, **{"dice": Falls(*[5] * 50), **options}) as writer:
        writer.admit("ana", "player")
        writer.admit("sg", "storyguide")
        writer.admit("other", "storyguide")
        with SagaReader.open(path) as saga:
            yield writer, saga


def _cast(actor: Seat, place_id: str = "mound") -> CastSpell:
    return replace(CAST, actor=actor, place=AtPlace(place_id), mode="stress")


type Told = tuple[tuple[str, int, int | None], ...]


def _of_the_aura(*lines: Line) -> Told:
    return tuple(
        (each.label, each.amount, each.citation.page)
        for each in lines
        if each.source_id == "aura"
    )


def _told(writer: SingleWriter, saga: SagaReader, asked: CastSpell) -> tuple[Told, ...]:
    """What the aura adds to the total and to the botch dice, as whoever asked
    is answered, which is what they were told before the roll."""
    base = writer.base_botch_dice(asked, saga)
    made = writer.submit(asked).result(10)
    assert isinstance(base, BotchDice) and isinstance(made, Applied)
    (shown,) = made.rolls
    dice = _of_the_aura(*shown.breakdown.botch_dice)
    assert dice == _of_the_aura(*base.lines)
    return _of_the_aura(*shown.lines), dice


HILL = Place(id="hill", name="HIDDEN-HILL", auras=(FAERIE,))
IN_REGIO = "Faerie aura 5, in a regio"


@pytest.mark.parametrize(
    ("places", "night", "players", "storyguides"),
    [
        pytest.param(
            (MOUND,),
            False,
            ((("Faerie aura 5", 2, 411),), (("Faerie aura 5", 5, 411),)),
            None,
            id="known",
        ),
        pytest.param(
            (replace(MOUND, auras=(_at_night(FAERIE, 7),)),),
            True,
            ((("Faerie aura 7", 3, 411),), (("Faerie aura 7", 7, 411),)),
            (
                (("Faerie aura 7 (night)", 3, 411),),
                (("Faerie aura 7 (night)", 7, 411),),
            ),
            id="changed by the day",
        ),
        pytest.param(
            (replace(MOUND, auras=(MAGIC, HIDDEN_FAERIE)),),
            False,
            ((("Aura", 2, 411),), (("Aura", 5, 411),)),
            ((("Faerie aura 5", 2, 411),), (("Faerie aura 5", 5, 411),)),
            id="hidden and stronger",
        ),
        pytest.param(
            (
                replace(
                    MOUND,
                    auras=(MAGIC, replace(_at_night(FAERIE, 5), rating=0)),
                ),
            ),
            True,
            ((("Aura", 2, 411),), (("Aura", 5, 411),)),
            (
                (("Faerie aura 5 (night)", 2, 411),),
                (("Faerie aura 5 (night)", 5, 411),),
            ),
            id="there only at night",
        ),
        pytest.param(
            (replace(MOUND, auras=(), parent_id="hill"), HILL),
            False,
            ((("Aura", 2, 411),), (("Aura", 5, 411),)),
            ((("Faerie aura 5", 2, 411),), (("Faerie aura 5", 5, 411),)),
            id="of the hidden Place it is inside",
        ),
        pytest.param(
            (replace(MOUND, relation="regio"),),
            False,
            ((("Faerie aura 5", 2, 411),), ((IN_REGIO, 10, 422),)),
            None,
            id="known regio",
        ),
        pytest.param(
            (replace(MOUND, parent_id="hill"), replace(HILL, relation="regio")),
            False,
            ((("Faerie aura 5", 2, 411),), (("Faerie aura 5", 10, 411),)),
            ((("Faerie aura 5", 2, 411),), ((IN_REGIO, 10, 422),)),
            id="inside a hidden regio",
        ),
        pytest.param(
            (replace(MOUND, auras=(HIDDEN_FAERIE,), relation="regio"),),
            False,
            ((("Aura", 2, 411),), (("Aura", 10, 411),)),
            ((("Faerie aura 5", 2, 411),), ((IN_REGIO, 10, 422),)),
            id="hidden aura of a regio",
        ),
        pytest.param(
            (replace(MOUND, auras=(replace(MAGIC, known=False),), relation="regio"),),
            False,
            ((("Aura", 3, 411),), ()),
            ((("Magic aura 3", 3, 411),), ()),
            id="hidden Magic",
        ),
    ],
)
def test_who_asks_is_told_only_what_they_may_know_of_a_places_aura(
    tmp_path: Path,
    places: tuple[Place, ...],
    night: bool,
    players: tuple[Told, ...],
    storyguides: tuple[Told, ...] | None,
):
    """The roll itself, which the host keeps, has all of it either way, and
    both add up to the same."""
    date = replace(WEEKDAY, night=night)
    with _saga(tmp_path, *reversed(places), date=date) as (writer, saga):
        heard: list[RollEvent] = []
        writer.on_roll(heard.append)
        assert _told(writer, saga, _cast(ANA_SEAT)) == players
        assert _told(writer, saga, _cast(SG_SEAT)) == (storyguides or players)
        asked, own = heard
    assert asked.roll.lines == own.roll.lines == own.shown.lines
    assert (
        asked.roll.breakdown.botch_dice
        == own.roll.breakdown.botch_dice
        == own.shown.breakdown.botch_dice
    )
    assert asked.shown.total == asked.roll.total == own.roll.total
    for hidden in ("HIDDEN", "night") + (
        ("Faerie",) if players[0][0][0] == "Aura" else ()
    ):
        assert hidden not in repr((asked.shown.lines, asked.shown.breakdown.botch_dice))


def test_an_attuned_caster_isnt_told_which_hidden_aura_it_is(tmp_path: Path):
    """Faerie Magic adds a Faerie aura whole and brings no botch dice, in a
    regio too. Its page would name the realm."""
    attuned = replace(
        FLAMMA,
        virtues_and_flaws=(*FLAMMA.virtues_and_flaws, taken_as("vf_faerie_magic")),
    )
    cave = replace(MOUND, auras=(HIDDEN_FAERIE,), relation="regio")
    with _saga(tmp_path, cave, flamma=attuned) as (writer, saga):
        assert _told(writer, saga, _cast(ANA_SEAT)) == ((("Aura", 5, 411),), ())
        assert _told(writer, saga, _cast(SG_SEAT)) == (
            (("Faerie aura 5", 5, 236),),
            (),
        )


@pytest.mark.parametrize("place_id", ["hill", "absent", "feast", "ch-flamma"])
def test_a_place_its_asker_cant_read_is_refused_as_one_that_isnt_there(
    tmp_path: Path, place_id: str
):
    feast = CalendarEntry(
        id="feast",
        name="Feast",
        recurrence=Recurrence(recurs="yearly", month=6, day=24),
        day_kind="holy_day",
    )
    path = tmp_path / f"{INFO.name}.armarius"
    dice = Falls(*[5] * 50)
    with _saga(tmp_path, HILL, feast, dice=dice) as (writer, saga):
        asked = _cast(ANA_SEAT, place_id)
        words = "There is no such Place to make the roll at."
        refused = assert_refused_unchanged(
            writer, path, asked, reason="invalid", match=words, dice=dice
        )
        assert refused.words == words
        assert writer.base_botch_dice(asked, saga) == refused
        if place_id == "hill":
            assert _told(writer, saga, _cast(SG_SEAT, "hill"))[1]


@pytest.mark.parametrize(
    ("date", "marks", "sgs", "others"),
    [
        # One storyguide's own entry makes it a holy day. The other, who may
        # know of the Sunday alone, isn't told it as the whole reason.
        (
            SagaDate(year=1220, month=3, day=1),
            {"month": 3, "day": 1},
            "Faerie aura 7 (Sunday and a holy day)",
            "Faerie aura 7",
        ),
        (
            WEEKDAY,
            {"month": 3, "day": 2},
            "Faerie aura 7 (a holy day)",
            "Faerie aura 7",
        ),
        # 29 February is the 28th in a year without one.
        (
            SagaDate(year=1222, month=2, day=28, night=True),
            {"month": 2, "day": 29},
            "Faerie aura 7 (a holy day)",
            "Faerie aura 7",
        ),
        (WEEKDAY, {"month": 3, "day": 3}, "Faerie aura 5", "Faerie aura 5"),
    ],
)
def test_a_reason_rests_only_on_days_its_reader_may_know_of(
    tmp_path: Path, date: SagaDate, marks: dict[str, Any], sgs: str, others: str
):
    kinds: tuple[DayKind, ...] = ("sunday", "holy_day")
    ratings = tuple(DayRating(rating=7, day_kind=kind) for kind in kinds)
    mound = replace(MOUND, auras=(replace(FAERIE, day_ratings=ratings),))
    own = CalendarEntry(
        id="own",
        name="OWN-DAY",
        recurrence=Recurrence(recurs="yearly", **marks),
        day_kind="holy_day",
        storyguide_id="sg",
    )
    with _saga(tmp_path, mound, own, date=date) as (writer, saga):
        for seat, label in ((SG_SEAT, sgs), (OTHER_SEAT, others)):
            assert _told(writer, saga, _cast(seat))[0][0][0] == label


def test_an_event_comes_first_and_is_named_only_to_who_may_know_of_it(
    tmp_path: Path,
):
    own = CalendarEntry(
        id="own",
        name="OWN-DAY",
        recurrence=Recurrence(recurs="yearly", month=3, day=1),
        day_kind="neither",
        storyguide_id="sg",
    )
    fair = {
        "id": "fair",
        "name": "Fair",
        "kind": "event",
        "recurs": "yearly",
        "day_kind": "neither",
        "month": 3,
        "day": 1,
    }
    pack = made_up_pack(tmp_path / "pack", fair, base=load_definitive_edition())
    on_sunday = DayRating(rating=7, day_kind="sunday")
    on_own = DayRating(rating=7, entry_id="own")
    on_fair = DayRating(rating=8, event="fair")
    for number, (days, options, sgs, others) in enumerate(
        (
            # The Sunday would give the same rating, and isn't what gave it.
            ((on_sunday, on_own), {}, "Faerie aura 7 (OWN-DAY)", "Faerie aura 7"),
            # Nor is it when the entry that did has its name.
            (
                (on_sunday, on_own),
                {"named": "Sunday"},
                "Faerie aura 7 (Sunday)",
                "Faerie aura 7",
            ),
            (
                (on_sunday, on_fair),
                {"catalog": pack},
                "Faerie aura 8 (Fair)",
                "Faerie aura 8 (Fair)",
            ),
            # With its pack off.
            (
                (on_sunday, on_fair),
                {},
                "Faerie aura 7 (Sunday)",
                "Faerie aura 7 (Sunday)",
            ),
        )
    ):
        folder = tmp_path / str(number)
        folder.mkdir()
        mound = replace(MOUND, auras=(replace(FAERIE, day_ratings=days),))
        sunday = replace(WEEKDAY, day=1)
        entry = replace(own, name=options.pop("named", own.name))
        with _saga(folder, mound, entry, date=sunday, **options) as (writer, saga):
            for seat, label in ((SG_SEAT, sgs), (OTHER_SEAT, others)):
                assert _told(writer, saga, _cast(seat))[0][0][0] == label


def test_the_aura_is_the_one_there_when_the_roll_is_made(tmp_path: Path):
    """No aura counts once Realm Interaction is switched off, though the roll
    was asked for before."""
    with _saga(tmp_path, MOUND) as (writer, saga):
        entered, release = holding(writer)
        switched = writer.submit(
            SwitchRule(actor=Desk(), key="realm_interaction", on=False)
        )
        entered.wait(10)
        waiting = writer.submit(_cast(ANA_SEAT))
        release.set()
        assert isinstance(switched.result(10), Applied)
        made = waiting.result(10)
        assert isinstance(made, Applied)
        assert not _of_the_aura(
            *made.rolls[0].lines, *made.rolls[0].breakdown.botch_dice
        )
        switch_rule(writer, "realm_interaction", on=True)
        assert _told(writer, saga, _cast(ANA_SEAT))[1]


def test_somewhere_else_is_said_with_its_aura_and_may_be_a_regio(tmp_path: Path):
    said = ActingAura(realm="faerie", rating=5, in_regio=True)
    with _saga(tmp_path) as (writer, saga):
        asked = replace(_cast(ANA_SEAT), place=said)
        assert _told(writer, saga, asked) == (
            (("Faerie aura 5", 2, 411),),
            ((IN_REGIO, 10, 422),),
        )
        assert _told(writer, saga, replace(asked, place=NO_AURA)) == ((), ())


STATED: dict[str, Any] = {"realm": "faerie", "aura": 5}
ROLL: dict[str, Any] = {
    "type": "roll_ability",
    "character_id": "ch-flamma",
    "read": {"ch-flamma": 1},
    "mode": "stress",
    "characteristic": "stamina",
}


SPELL: dict[str, Any] = {
    "type": "cast_spell",
    "character_id": "ch-flamma",
    "read": {"ch-flamma": 1},
    "mode": "stress",
    "spell_id": "spell_pilum_of_fire",
}


def _raw(message: dict[str, Any]) -> bytes:
    return json.dumps(message).encode()


@pytest.mark.parametrize(
    ("said", "place"),
    [
        ({"place_id": "mound"}, AtPlace("mound")),
        (STATED, ActingAura(realm="faerie", rating=5)),
        (
            {**STATED, "in_regio": True},
            ActingAura(realm="faerie", rating=5, in_regio=True),
        ),
        ({"realm": "mundane", "aura": 0}, NO_AURA),
        # A Place's aura, and whether it is in a regio, are never the asker's
        # to say.
        ({"place_id": "mound", **STATED}, None),
        ({"place_id": "mound", "aura": 5}, None),
        ({"place_id": "mound", "in_regio": True}, None),
        ({"place_id": "mound", "in_regio": False}, None),
        ({"place_id": "Not plain"}, None),
        ({"realm": "faerie"}, None),
        ({"aura": 5}, None),
        ({**STATED, "realm": "mundane"}, None),
        ({"realm": "mundane", "aura": 0, "in_regio": True}, None),
        ({**STATED, "in_regio": 1}, None),
        ({**STATED, "because_of": ["night"]}, None),
        ({**STATED, "realm_told": False}, None),
        ({}, None),
    ],
)
def test_a_message_names_a_place_or_says_an_aura_and_never_both(
    said: dict[str, Any], place: AtPlace | ActingAura | None
):
    envelope = {"request_id": "r1", "as_role": "player"}

    def build(roll: dict[str, Any]) -> AtPlace | ActingAura:
        asked = decode_client_message(
            _raw({"type": "base_botch_dice", "roll": {**roll, **said}, **envelope})
        )
        assert isinstance(asked, BaseBotchDiceMsg)
        return build_roll(asked.roll, "ana").place

    for roll in (ROLL, SPELL):
        if place is None:
            with pytest.raises(WireProtocolError):
                build(roll)
            with pytest.raises(WireProtocolError):
                decode_client_message(_raw({**roll, **said, **envelope}))
        else:
            assert build(roll) == place


async def test_a_roll_at_a_place_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    """The host works out the aura. A player isn't told which realm's a hidden
    one is, nor that a Place they can't read is there."""
    auras = (
        Aura(realm="magic", rating=3),
        Aura(realm="faerie", rating=5, known=False),
    )
    added = AddPlace(actor=Desk(), name="MOUND", auras=auras)
    assert isinstance(writer.submit(added).result(5), Applied)
    with SagaReader.open(saga_path) as saga:
        (mound,) = [each for each in saga.find(Place) if each.record.name == "MOUND"]
    place_id = mound.record.id
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def ask(place_id: str) -> list[dict[str, Any]]:
        roll = {
            "type": "cast_spell",
            "character_id": "ch-ana",
            "read": {"ch-ana": 1},
            "place_id": place_id,
            "mode": "stress",
            "spell_id": "spell_pilum_of_fire",
        }
        envelope = {"request_id": "r1", "as_role": "player"}
        answers: list[dict[str, Any]] = []
        for message in (
            {**roll, **envelope},
            {"type": "base_botch_dice", "roll": roll, **envelope},
        ):
            await send_json(ana_ch, message)
            answers.append(await recv_answer(ana_ch))
        return answers

    def of_the_aura(lines: list[dict[str, Any]]) -> list[tuple[str, int, int]]:
        return [
            (line["label"], line["amount"], line["page"])
            for line in lines
            if "aura" in line["label"].lower()
        ]

    assert await ask(place_id) == await ask("absent")
    for answer in await ask(place_id):
        assert answer["words"] == "There is no such Place to make the roll at."
    reveal = RevealPlace(
        actor=Desk(), read=RecordsRead({place_id: mound.version}), place_id=place_id
    )
    assert isinstance(writer.submit(reveal).result(5), Applied)
    rolled, base = await ask(place_id)
    (made,) = rolled["rolls"]
    assert of_the_aura(made["lines"]) == [("Aura", 2, 411)]
    assert of_the_aura(base["lines"]) == [("Aura", 5, 411)]
    assert "faerie" not in json.dumps((rolled, base)).lower()
    ana_pipe.close_peer()
