"""Who may ask for each change (docs/threat-model-remote-seats.md, sections 4
and 6), at the Command seam: a Command goes in, and its answer and the saga
are read back."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from conftest import bare, holding, made_up_pack, new_saga, writer_on

from armarius import commands
from armarius.catalog import EntryRef, load_definitive_edition
from armarius.commands import (
    PERMISSIONS,
    Actor,
    AdvanceSeason,
    Applied,
    AwardConfidence,
    BotchDice,
    BuyCharacteristic,
    CastSpell,
    Change,
    ChooseHouse,
    ChooseMythicKind,
    Command,
    Create,
    DeclareLabSeasons,
    Desk,
    DropVirtueOrFlaw,
    FinishCreation,
    LatestRoll,
    NeedsConfirmation,
    Put,
    RaiseConfidenceScore,
    RecordsRead,
    RefundCreationXp,
    Refused,
    Result,
    RollAbility,
    RollEvent,
    RollPersonality,
    RollReputation,
    Seat,
    SingleWriter,
    SpendConfidence,
    SpendCreationXp,
    SwitchRule,
    TakeStartingSpell,
    TakeVirtueOrFlaw,
    UndoSeason,
    WholeSaga,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    CreationSpend,
    Grant,
    LabSeasons,
    PersonalityTrait,
    Record,
    Reputation,
    Secret,
    TakenEntry,
)
from armarius.rules import OPTIONS, Place
from armarius.rules.dice import SeededDice
from armarius.seats import HOST, TROUPE, Field, Role
from armarius.store import InvalidRecord, SagaReader, SagaStore, SavedPlayer

ANA, BEN = Seat("ana"), Seat("ben")
SG, OTHER_SG = Seat("sg"), Seat("other")

KNOWN = Covenant(id="known", name="Durenmar", known=True, storyguide_id="sg")
HIDDEN = Covenant(id="hidden", name="Unknown", storyguide_id="sg")
SECRET = Secret(id="s-1", title="Lineage", text="Merinita's.")
PILUM = TakenEntry(id="spell_pilum_of_fire")
BRAVE = PersonalityTrait(name="Brave", score=3)
KNOWN_FOR = Reputation(
    content="Dragons", type="table_reputation_local", bad=False, xp=5
)
BAD = replace(KNOWN_FOR, bad=True)
#: Ana's magus, run by no storyguide in particular.
ANAS = Character(
    id="anas",
    name="Tytalus",
    owner="ana",
    covenant_id="hidden",
    secrets=(SECRET,),
    private_notes="Hates Tremere.",
    spells=(PILUM,),
    personality_traits=(BRAVE,),
    reputations=(KNOWN_FOR,),
)
#: The same as anyone but `sg` reads it, its link to a hidden record as none.
SEEN = replace(ANAS, covenant_id=None)
BENS = Character(
    id="bens",
    name="Bonisagus",
    owner="ben",
    storyguide_id="sg",
    spells=(PILUM,),
    personality_traits=(BRAVE,),
    reputations=(KNOWN_FOR,),
)
OPEN = Character(id="open", name="A grog", known=True)
#: The magus of a storyguide who also plays, run by another.
THEIRS = Character(
    id="theirs", name="Merinita", type="magus", owner="other", storyguide_id="sg"
)
#: A pooled grog, whom every Player plays.
POOLED = Character(
    id="pooled",
    name="Hugo",
    type="grog",
    owner=TROUPE,
    storyguide_id="sg",
    private_notes="Fears wolves.",
    spells=(PILUM,),
    personality_traits=(BRAVE,),
    reputations=(KNOWN_FOR,),
)
GIVEN = Grant(by="house_a", by_house=True, reason="House A", book="House Rules", page=9)
GIVEN_ENTRY = TakenEntry(id="vf_given", grant=GIVEN, copy_id="given")
GIVEN_SPELL = TakenEntry(id="vf_given", grant=GIVEN)
GIVEN_XP = AbilityXp(id="ab_given", xp=5, granted_xp=5, grants=(GIVEN,))
AWARE = AbilityXp(id="ab_awareness", xp=15)
SPENT = CreationSpend(budget="stage_childhood", target="ab_awareness", amount=15)
IGNEM, CREO = ArtXp(art="ignem", xp=5), ArtXp(art="creo", xp=1)
PALM = TakenEntry(id="spell_palm_of_flame")
PACKED = TakenEntry(id="spell_from_a_pack")
#: Ana's character still being made, with a score and experience a plain edit
#: must keep and what their House gave them.
MAKING = Character(
    id="making",
    name="Trianoma",
    owner="ana",
    type="magus",
    play_state="In Creation",
    presence=-1,
    house="house_a",
    virtues_and_flaws=(GIVEN_ENTRY,),
    arts=(IGNEM, CREO),
    abilities=(GIVEN_XP, AWARE),
    spells=(PALM, PACKED),
    creation_ledger=(SPENT,),
)
OWN_ENTRY = TakenEntry(id="vf_tough")
#: The version every record in the fixture is at.
SEEDED = 1


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return new_saga(tmp_path, KNOWN, HIDDEN, ANAS, BENS, OPEN, THEIRS, MAKING, POOLED)


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        single.admit("ben", "player")
        single.admit("sg", "storyguide")
        single.admit("other", "storyguide")
        yield single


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
        # Every Player plays what the troupe does. Who plays a character is
        # changed only by their storyguide.
        *(
            (
                actor,
                replace(POOLED, name="Changed", private_notes="Told."),
                1,
                "applied",
            )
            for actor in (ANA, BEN, SG)
        ),
        (OTHER_SG, replace(POOLED, name="Changed"), 1, "not permitted"),
        (ANA, replace(POOLED, reputations=()), 1, "invalid"),
        (ANA, replace(POOLED, owner="ana"), 1, "not permitted"),
        (ANA, replace(POOLED, owner=""), 1, "not permitted"),
        (ANA, replace(SEEN, owner=TROUPE), 1, "not permitted"),
        (ANA, replace(SEEN, owner=""), 1, "not permitted"),
        (SG, replace(POOLED, owner="ana"), 1, "applied"),
        (SG, replace(BENS, owner=TROUPE), 1, "applied"),
        # In Play, type, year_of_birth and apprenticed_at are closed to a
        # player's plain edit; In Creation they are open to the player, and a
        # storyguide may change them in either state.
        (ANA, replace(SEEN, type="magus"), 1, "invalid"),
        (ANA, replace(SEEN, year_of_birth=1190), 1, "invalid"),
        (ANA, replace(SEEN, apprenticed_at=10), 1, "invalid"),
        (
            ANA,
            replace(MAKING, type="companion", year_of_birth=1190, apprenticed_at=10),
            1,
            "applied",
        ),
        (
            SG,
            replace(
                BENS, type="Mythic Companion", year_of_birth=1190, apprenticed_at=10
            ),
            1,
            "applied",
        ),
        # A Characteristic is bought, never edited, by a player in either
        # state, and only a storyguide says a character is In Creation.
        (ANA, replace(SEEN, stamina=1), 1, "invalid"),
        (ANA, replace(SEEN, play_state="In Creation"), 1, "invalid"),
        (ANA, replace(MAKING, stamina=1), 1, "invalid"),
        (ANA, replace(MAKING, play_state="In Play"), 1, "invalid"),
        (ANA, replace(MAKING, name="Changed"), 1, "applied"),
        # So is a House chosen, and what it gave, or a claim that something
        # was given, is no player's to edit. Nor is any Virtue or Flaw: each is
        # taken and dropped by its own Command.
        (ANA, replace(MAKING, house=None), 1, "invalid"),
        (ANA, replace(MAKING, house="house_b"), 1, "invalid"),
        (ANA, replace(MAKING, mythic_kind="kind_devil_child"), 1, "invalid"),
        (SG, replace(MAKING, mythic_kind="kind_devil_child"), 1, "applied"),
        (ANA, replace(MAKING, virtues_and_flaws=()), 1, "invalid"),
        (ANA, replace(MAKING, abilities=()), 1, "invalid"),
        (ANA, replace(SEEN, virtues_and_flaws=(GIVEN_ENTRY,)), 1, "invalid"),
        (ANA, replace(SEEN, abilities=(GIVEN_XP,)), 1, "invalid"),
        (ANA, replace(SEEN, spells=(GIVEN_SPELL,)), 1, "invalid"),
        (
            ANA,
            replace(MAKING, abilities=(AWARE, replace(GIVEN_XP, specialty="Shapes"))),
            1,
            "applied",
        ),
        (
            ANA,
            replace(MAKING, virtues_and_flaws=(OWN_ENTRY, GIVEN_ENTRY)),
            1,
            "invalid",
        ),
        (ANA, replace(SEEN, virtues_and_flaws=(OWN_ENTRY,)), 1, "invalid"),
        (SG, replace(BENS, virtues_and_flaws=(OWN_ENTRY,)), 1, "applied"),
        (
            SG,
            replace(MAKING, house=None, virtues_and_flaws=(), abilities=()),
            1,
            "applied",
        ),
        (SG, replace(MAKING, stamina=5), 1, "applied"),
        (SG, replace(BENS, stamina=5), 1, "applied"),
        (SG, replace(BENS, play_state="In Creation"), 1, "applied"),
        # In Creation experience is spent by a Command, and only the words
        # beside it are the player's to edit.
        *(
            (actor, replace(MAKING, abilities=abilities), 1, expected)
            for actor, expected in ((ANA, "invalid"), (SG, "applied"))
            for abilities in (
                (GIVEN_XP, replace(AWARE, xp=16)),
                (GIVEN_XP, replace(AWARE, detail="At night")),
                (GIVEN_XP,),
                (GIVEN_XP, AWARE, AbilityXp(id="ab_swim", xp=0)),
            )
        ),
        (
            ANA,
            replace(MAKING, abilities=(GIVEN_XP, replace(AWARE, specialty="Traps"))),
            1,
            "applied",
        ),
        # So are its Arts and spells, in any order.
        *(
            (actor, replace(MAKING, **changed), 1, expected)
            for actor, expected in ((ANA, "invalid"), (SG, "applied"))
            for changed in (
                {"arts": (IGNEM, replace(CREO, xp=2))},
                {"arts": (IGNEM,)},
                {"spells": (PALM,)},
                {"spells": (PALM, PACKED, PILUM)},
            )
        ),
        (ANA, replace(MAKING, arts=(CREO, IGNEM), spells=(PACKED, PALM)), 1, "applied"),
        (ANA, replace(SEEN, arts=(CREO,), spells=(PALM,)), 1, "applied"),
        (ANA, replace(SEEN, abilities=(AWARE,)), 1, "applied"),
        (ANA, replace(SEEN, abilities=(AbilityXp(id="ab_gone", xp=5),)), 1, "invalid"),
        (ANA, replace(SEEN, spells=(PILUM, OWN_ENTRY)), 1, "invalid"),
        (SG, replace(BENS, house="house_gone"), 1, "invalid"),
        # A Trait is the player's own, In Creation and In Play.
        (ANA, replace(MAKING, personality_traits=(BRAVE,)), 1, "applied"),
        (ANA, replace(SEEN, personality_traits=()), 1, "applied"),
        (ANA, replace(BENS, personality_traits=()), 1, "not permitted"),
        # A Reputation is the storyguide's to give, take, raise or call bad.
        (ANA, replace(SEEN, reputations=()), 1, "invalid"),
        (ANA, replace(SEEN, reputations=(replace(KNOWN_FOR, xp=15),)), 1, "invalid"),
        (ANA, replace(SEEN, reputations=(BAD,)), 1, "invalid"),
        (ANA, replace(MAKING, reputations=(KNOWN_FOR,)), 1, "invalid"),
        (SG, replace(BENS, reputations=(BAD,)), 1, "applied"),
        (SG, replace(MAKING, reputations=(KNOWN_FOR,)), 1, "applied"),
        (SG, replace(BENS, reputations=()), 1, "applied"),
        (OTHER_SG, replace(BENS, reputations=()), 1, "not permitted"),
        # In Play is reached by finishing, whoever asks.
        (SG, replace(MAKING, play_state="In Play"), 1, "invalid"),
        (ANA, replace(BENS, type="grog"), 1, "not permitted"),
        (ANA, replace(BENS, year_of_birth=1210), 1, "not permitted"),
        (OTHER_SG, replace(BENS, type="grog"), 1, "not permitted"),
        (OTHER_SG, replace(BENS, year_of_birth=1210), 1, "not permitted"),
        # Put only changes a record the saga has; version 0 never creates.
        (ANA, replace(NEW, owner="ana"), 0, "not permitted"),
        (ANA, replace(NEW, owner="ben"), 0, "not permitted"),
        (ANA, NEW, 0, "not permitted"),
        (SG, replace(HIDDEN, name="Changed"), 1, "applied"),
        (SG, replace(OPEN, name="Changed"), 1, "applied"),
        (OTHER_SG, replace(BENS, name="Changed"), 1, "not permitted"),
        (OTHER_SG, replace(BENS, storyguide_id="other"), 1, "not permitted"),
        # What they play is theirs to change only while they are a player.
        (OTHER_SG, replace(THEIRS, name="Changed"), 1, "not permitted"),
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
        # A record its sender can't read is refused as absent.
        (ANA, replace(NEW, id="hidden", owner="ana"), 0, "not permitted"),
        (OTHER_SG, replace(HIDDEN, storyguide_id=""), 0, "not permitted"),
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
    with SagaReader.open(path) as saga:
        before = [*saga.find(Character), *saga.find(Covenant)]

    assert outcome(put(writer, actor, record, version)) == expected
    with SagaReader.open(path) as saga:
        after = [*saga.find(Character), *saga.find(Covenant)]
        assert saga.change_counter == SEEDED + (expected == "applied")
        assert len(saga.diary()) == (expected == "applied")
        if expected != "applied":
            assert after == before
        elif isinstance(record, Character):
            kept = saga.get(Character, record.id).record
            for name in (
                *(
                    "name",
                    "owner",
                    "private_notes",
                    "type",
                    "year_of_birth",
                    "apprenticed_at",
                    "stamina",
                ),
                *("play_state", "house", "virtues_and_flaws", "abilities", "arts"),
                *("spells", "mythic_kind", "personality_traits", "reputations"),
            ):
                now, sent = getattr(kept, name), getattr(record, name)
                if name == "virtues_and_flaws":
                    now, sent = bare(now), bare(sent)
                assert now == sent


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
def test_who_may_advance_the_season_or_switch_a_rule(
    path: Path, writer: SingleWriter, actor: Actor, expected: str
):
    for asked in (
        AdvanceSeason(actor=actor, read=WholeSaga(SEEDED)),
        *(
            SwitchRule(actor=actor, key=key, on=not option.on_by_default)
            for key, option in OPTIONS.items()
        ),
    ):
        assert outcome(writer.submit(asked).result(10)) == expected
    made = 1 + len(OPTIONS) if expected == "applied" else 0
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (SEEDED + made, made)


@pytest.mark.parametrize(
    ("actor", "character_id", "expected"),
    [
        (ANA, "anas", "applied"),
        (SG, "bens", "applied"),
        (Desk(), "anas", "applied"),
        (ANA, "pooled", "applied"),
        (BEN, "pooled", "applied"),
        (SG, "pooled", "applied"),
        (OTHER_SG, "pooled", "not permitted"),
        # Reading a character isn't enough to roll for them.
        (ANA, "open", "not permitted"),
        (ANA, "bens", "not permitted"),
        (OTHER_SG, "bens", "not permitted"),
        # Theirs to roll for only while they are a player.
        (OTHER_SG, "theirs", "not permitted"),
        # Hidden, absent and no character at all, answered alike.
        (ANA, "hidden", "not permitted"),
        (ANA, "nobody", "not permitted"),
        (SG, "known", "not permitted"),
        (Seat("stranger"), "anas", "revoked"),
    ],
)
def test_who_may_roll_for_which_character(
    path: Path, writer: SingleWriter, actor: Actor, character_id: str, expected: str
):
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    read = RecordsRead({character_id: SEEDED})
    nowhere = Place(realm="mundane", aura=0)
    casting = CastSpell(
        actor=actor,
        read=read,
        character_id=character_id,
        place=nowhere,
        mode="simple",
        spell_id=PILUM.id,
        within_focus=False,
    )
    looking = RollAbility(
        actor=actor,
        read=read,
        character_id=character_id,
        place=nowhere,
        mode="simple",
        ability_id="ab_awareness",
        characteristic="perception",
        specialty=False,
    )
    dared = RollPersonality(
        actor=actor,
        read=read,
        character_id=character_id,
        trait=BRAVE.name,
        ease_factor=6,
    )
    heard_of = RollReputation(
        actor=actor,
        read=read,
        character_id=character_id,
        content=KNOWN_FOR.content,
        reputation_type=KNOWN_FOR.type,
        step=6,
    )
    role: Role = "player" if actor == ANA else "storyguide"
    # The words say nothing of which character, or whether there is one.
    refused = Refused("not permitted", f"A {role} may not make that change.")
    if expected == "revoked":
        refused = Refused("revoked", "That seat has been closed.")
    with SagaReader.open(path) as saga:
        for asked in (casting, looking, dared, heard_of):
            heard.clear()
            result = writer.submit(asked).result(10)
            assert outcome(result) == expected
            assert len(heard) == (expected == "applied")
            answer = writer.base_botch_dice(asked, saga)
            if expected == "applied":
                assert isinstance(answer, BotchDice)
            else:
                assert result == answer == refused
        # A role other than the one its asker thought they had.
        if actor == ANA:
            assert writer.base_botch_dice(
                looking, saga, expected_role="storyguide"
            ) == Refused("stale", "That seat's role has changed since it asked.")
        assert saga.change_counter == SEEDED


def look(actor: Actor, character_id: str, version: int = SEEDED) -> RollAbility:
    """A roll that can't botch."""
    return RollAbility(
        actor=actor,
        read=RecordsRead({character_id: version}),
        character_id=character_id,
        place=Place(realm="mundane", aura=0),
        mode="simple",
        ability_id="ab_awareness",
        characteristic="perception",
        specialty=False,
    )


def spend(
    writer: SingleWriter, actor: Actor, who: str, roll_id: str, version: int = SEEDED
) -> Result:
    asked = SpendConfidence(
        actor=actor,
        read=RecordsRead({who: version}),
        character_id=who,
        roll_id=roll_id,
        points=1,
    )
    return writer.submit(asked).result(10)


NOT_HELD = Refused("invalid", "That roll can no longer have Confidence spent on it.")


def test_only_whoever_asked_for_a_roll_may_spend_confidence_on_it(
    writer: SingleWriter,
):
    """A roll goes to its asker and the host alone (ADR 0018), so anyone else
    who may act for the character is answered as if there were no such roll."""
    rolled = writer.submit(look(SG, "bens")).result(10)
    assert isinstance(rolled, Applied)
    (roll_id,) = rolled.roll_ids

    assert spend(writer, BEN, "bens", roll_id) == NOT_HELD
    assert spend(writer, BEN, "bens", "no-such-roll") == NOT_HELD
    for actor in (ANA, OTHER_SG, Desk()):
        assert outcome(spend(writer, actor, "bens", roll_id)) == "not permitted"
    # Someone else's character, with a roll held for this one.
    assert spend(writer, SG, "open", roll_id) == NOT_HELD
    # Another's roll takes nothing from this one, or its asker would learn of it.
    assert outcome(writer.submit(look(BEN, "bens")).result(10)) == "applied"
    spent = spend(writer, SG, "bens", roll_id)
    assert isinstance(spent, Applied) and spent.roll_ids == (roll_id,)
    # A seat let in again has none of the rolls it made before.
    again = writer.submit(look(SG, "bens", SEEDED + 1)).result(10)
    assert isinstance(again, Applied)
    writer.revoke("sg")
    writer.admit("sg", "storyguide")
    assert spend(writer, SG, "bens", again.roll_ids[0], SEEDED + 1) == NOT_HELD
    # Nor does a seat given another role have those it made in the old one.
    before = writer.submit(look(ANA, "anas")).result(10)
    assert isinstance(before, Applied)
    writer.admit("ana", "storyguide")
    assert spend(writer, ANA, "anas", before.roll_ids[0]) == NOT_HELD
    # Every roll an answer carries has its id.
    with pytest.raises(ValueError, match="one id"):
        replace(before, roll_ids=())


def test_a_roll_is_read_back_by_its_asker_alone_and_only_while_the_latest(
    writer: SingleWriter,
):
    """A seat whose answer was lost asks for the roll again, by the id of the
    request that made it. Anyone else who may act for the character is
    answered as if there were no such roll (ADR 0018)."""
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)

    def back(
        actor: Actor, character_id: str, request_id: str, role: Role | None = None
    ) -> Result:
        asked = LatestRoll(
            actor=actor, character_id=character_id, roll_request_id=request_id
        )
        return writer.submit(asked, expected_role=role).result(10)

    none = Refused("invalid", "There is no such roll to read again.")
    # Queued behind the roll it asks for, as when a seat reconnects at once.
    held, release = holding(writer)
    key, option = next(iter(OPTIONS.items()))
    writer.submit(SwitchRule(actor=Desk(), key=key, on=not option.on_by_default))
    assert held.wait(10)
    made = writer.submit(replace(look(SG, "bens"), request_id="r1"))
    asked = LatestRoll(actor=SG, character_id="bens", roll_request_id="r1")
    read = writer.submit(asked)
    assert not made.done() and not read.done()
    release.set()
    assert read.result(10) == made.result(10)
    for actor, character_id, request_id in (
        (SG, "bens", "r2"),
        (SG, "open", "r1"),
        (BEN, "bens", "r1"),
    ):
        assert back(actor, character_id, request_id) == none
    assert outcome(back(OTHER_SG, "bens", "r1")) == "not permitted"
    # Reading a roll again isn't a roll, so nobody hears of one.
    assert len(heard) == 1

    # A point spent on it is kept, though that answer was lost too.
    spent = spend(writer, SG, "bens", heard[0].id)
    assert isinstance(spent, Applied) and spent.event is not None
    version = spent.event.change_counter
    amended = back(SG, "bens", "r1")
    assert isinstance(amended, Applied) and amended.event is None
    assert (amended.rolls, amended.roll_ids) == (spent.rolls, spent.roll_ids)

    # An older roll is never offered for a later one.
    later = replace(look(SG, "bens", version), request_id="r2")
    assert outcome(writer.submit(later).result(10)) == "applied"
    assert back(SG, "bens", "r1") == none
    writer.revoke("sg")
    assert outcome(back(SG, "bens", "r2")) == "revoked"
    writer.admit("sg", "storyguide")
    assert back(SG, "bens", "r2") == none

    # Made as a player, and Ana may act for the character in either role.
    writer.submit(replace(look(ANA, "anas"), request_id="r3")).result(10)
    writer.admit("ana", "storyguide")
    assert outcome(back(ANA, "anas", "r3", "player")) == "stale"
    assert back(ANA, "anas", "r3") == none
    # One made with no request id has no name to ask for it by.
    unnamed = writer.submit(look(SG, "bens", version)).result(10)
    assert outcome(unnamed) == "applied"
    assert back(SG, "bens", "") == none


def test_a_season_undone_lets_no_roll_have_a_point_it_gave_back(
    path: Path, writer: SingleWriter
):
    advance = AdvanceSeason(actor=Desk(), read=WholeSaga(SEEDED))
    assert outcome(writer.submit(advance).result(10)) == "applied"
    rolled = writer.submit(replace(look(ANA, "anas"), request_id="r1")).result(10)
    assert isinstance(rolled, Applied)
    (roll_id,) = rolled.roll_ids
    assert outcome(spend(writer, ANA, "anas", roll_id)) == "applied"

    asked = writer.submit(UndoSeason(actor=Desk())).result(10)
    assert isinstance(asked, NeedsConfirmation)
    undo = UndoSeason(actor=Desk(), confirm_at=asked.change_counter)
    assert outcome(writer.submit(undo).result(10)) == "applied"

    with SagaReader.open(path) as saga:
        stored = saga.get(Character, "anas")
    assert stored.record.confidence_spent == 0
    assert spend(writer, ANA, "anas", roll_id, stored.version) == NOT_HELD
    again = LatestRoll(actor=ANA, character_id="anas", roll_request_id="r1")
    assert outcome(writer.submit(again).result(10)) == "invalid"


@pytest.mark.parametrize(
    ("actor", "character_id", "expected"),
    [
        (SG, "bens", "applied"),
        (SG, "anas", "applied"),
        (Desk(), "anas", "applied"),
        (BEN, "bens", "not permitted"),
        (ANA, "bens", "not permitted"),
        # Neither their player nor another storyguide, though they read them.
        (OTHER_SG, "bens", "not permitted"),
        (OTHER_SG, "theirs", "not permitted"),
        (SG, "nobody", "not permitted"),
        (SG, "known", "not permitted"),
        (Seat("stranger"), "anas", "revoked"),
    ],
)
def test_only_a_characters_storyguide_awards_or_raises_their_confidence(
    path: Path, writer: SingleWriter, actor: Actor, character_id: str, expected: str
):
    award = AwardConfidence(
        actor=actor,
        read=RecordsRead({character_id: SEEDED}),
        character_id=character_id,
        points=3,
        difficult_task=1,
        bonus=1,
    )
    version = SEEDED + (expected == "applied")
    raised = RaiseConfidenceScore(
        actor=actor,
        read=RecordsRead({character_id: version}),
        character_id=character_id,
        note=" Their\n Gauntlet ",
    )
    for asked in (award, raised):
        assert outcome(writer.submit(asked).result(10)) == expected
    with SagaReader.open(path) as saga:
        if expected == "applied":
            kept = saga.get(Character, character_id).record
            assert (kept.confidence_gained, kept.confidence_raises) == (3, 1)
            assert [entry.words for entry in saga.diary()][-2:] == [
                f"{kept.name} was awarded 3 Confidence Points.",
                f"{kept.name}'s Confidence Score rose by 1: Their Gauntlet",
            ]
        else:
            assert (saga.change_counter, saga.diary()) == (SEEDED, [])


@pytest.mark.parametrize(
    ("actor", "character_id", "expected"),
    [
        (ANA, "making", "applied"),
        (SG, "making", "applied"),
        (Desk(), "making", "applied"),
        (BEN, "making", "not permitted"),
        # Theirs, but In Play already.
        (ANA, "anas", "invalid"),
        (Desk(), "anas", "invalid"),
        # Someone else's, hidden, absent and no character, answered alike.
        (ANA, "bens", "not permitted"),
        (ANA, "open", "not permitted"),
        (OTHER_SG, "theirs", "not permitted"),
        (ANA, "hidden", "not permitted"),
        (ANA, "nobody", "not permitted"),
        (SG, "known", "not permitted"),
        (Seat("stranger"), "making", "revoked"),
    ],
)
def test_who_may_buy_check_and_finish_for_which_character(
    path: Path, writer: SingleWriter, actor: Actor, character_id: str, expected: str
):
    read = RecordsRead({character_id: SEEDED})
    buying = BuyCharacteristic(
        actor=actor,
        read=read,
        character_id=character_id,
        characteristic="stamina",
        score=1,
    )
    finishing = FinishCreation(actor=actor, read=read, character_id=character_id)
    joining = ChooseHouse(actor=actor, read=read, character_id=character_id, house=None)
    being = ChooseMythicKind(
        actor=actor, read=read, character_id=character_id, kind=None
    )
    spending = SpendCreationXp(
        actor=actor,
        read=read,
        character_id=character_id,
        budget="stage_childhood",
        target="ab_awareness",
        amount=5,
    )
    learning = TakeStartingSpell(
        actor=actor,
        read=read,
        character_id=character_id,
        budget="stage_starting_spells",
        spell="spell_pilum_of_fire",
    )
    working = DeclareLabSeasons(
        actor=actor,
        read=read,
        character_id=character_id,
        budget="stage_after_apprenticeship",
        age=26,
        seasons=2,
    )
    refunding = RefundCreationXp(
        actor=actor, read=read, character_id=character_id, line=0
    )
    with SagaReader.open(path) as saga:
        checklist = writer.creation_checklist(finishing, saga)
        bought = writer.submit(buying).result(10)
        assert outcome(bought) == expected
        if expected != "applied":
            # The question is refused as finishing is.
            assert writer.submit(finishing).result(10) == checklist
            assert isinstance(checklist, Refused)
            assert checklist.reason == expected
            if expected == "not permitted":
                # The words say nothing of which character, or whether there is one.
                role: Role = "player" if actor in (ANA, BEN) else "storyguide"
                words = f"A {role} may not make that change."
                assert bought == checklist == Refused("not permitted", words)
            for step in (joining, being, spending, learning, working, refunding):
                assert writer.submit(step).result(10) == bought
            assert (saga.change_counter, saga.diary()) == (SEEDED, [])
            return
        assert isinstance(checklist, tuple)
        # Bought since, so what was read is stale to both.
        stale = writer.creation_checklist(finishing, saga)
        assert stale == writer.submit(finishing).result(10)
        assert stale == Refused("stale", "Changed since it was read: making.")
        left = replace(joining, read=RecordsRead({"making": SEEDED + 1}))
        assert outcome(writer.submit(left).result(10)) == "applied"
        # They are of no kind already, so this saves nothing.
        still = replace(being, read=RecordsRead({"making": SEEDED + 2}))
        assert outcome(writer.submit(still).result(10)) == "applied"
        for version, step in enumerate(
            (spending, learning, working, refunding), SEEDED + 2
        ):
            step = replace(step, read=RecordsRead({"making": version}))
            if actor == ANA:  # Sent before their role changed.
                since = writer.submit(step, expected_role="storyguide").result(10)
                assert outcome(since) == "stale"
            assert outcome(writer.submit(step).result(10)) == "applied"
        again = replace(finishing, read=RecordsRead({"making": SEEDED + 6}))
        assert outcome(writer.submit(again).result(10)) == "applied"
        assert saga.get(Character, "making").record == replace(
            MAKING,
            stamina=1,
            play_state="In Play",
            house=None,
            virtues_and_flaws=(),
            abilities=(replace(AWARE, xp=5),),
            spells=(PALM, PACKED, TakenEntry(id="spell_pilum_of_fire")),
            creation_ledger=(
                replace(SPENT, amount=5),
                CreationSpend(
                    budget="stage_starting_spells",
                    buys="spells",
                    target="spell_pilum_of_fire",
                    amount=20,
                ),
                LabSeasons(budget="stage_after_apprenticeship", age=26, seasons=2),
            ),
        )


@pytest.mark.parametrize(
    ("actor", "character_id", "expected"),
    [
        (ANA, "making", "applied"),
        (SG, "making", "applied"),
        (Desk(), "making", "applied"),
        (BEN, "making", "not permitted"),
        # In Play it is for the storyguide who runs them, and no player.
        (ANA, "anas", "not permitted"),
        (SG, "anas", "applied"),
        (Desk(), "anas", "applied"),
        (BEN, "bens", "not permitted"),
        (SG, "bens", "applied"),
        (OTHER_SG, "bens", "not permitted"),
        # Someone else's, hidden, absent and no character, answered alike.
        (ANA, "bens", "not permitted"),
        (ANA, "open", "not permitted"),
        (OTHER_SG, "theirs", "not permitted"),
        (ANA, "hidden", "not permitted"),
        (ANA, "nobody", "not permitted"),
        (SG, "known", "not permitted"),
        (Seat("stranger"), "making", "revoked"),
    ],
)
def test_who_may_take_or_drop_a_virtue_or_flaw(
    path: Path, writer: SingleWriter, actor: Actor, character_id: str, expected: str
):
    tough = EntryRef(id="vf_tough")
    take = TakeVirtueOrFlaw(
        actor=actor,
        read=RecordsRead({character_id: SEEDED}),
        character_id=character_id,
        entry=tough,
    )
    drop = DropVirtueOrFlaw(
        actor=actor, read=take.read, character_id=character_id, copy_id="given"
    )
    if expected != "applied":
        refused = writer.submit(take).result(10)
        assert outcome(refused) == expected
        assert writer.submit(drop).result(10) == refused
        if expected == "not permitted":
            role = "player" if actor in (ANA, BEN) else "storyguide"
            words = f"A {role} may not make that change."
            assert refused == Refused("not permitted", words)
        with SagaReader.open(path) as saga:
            assert (saga.change_counter, saga.diary()) == (SEEDED, [])
        return
    with SagaReader.open(path) as saga:
        before = saga.get(Character, character_id).record
        assert outcome(writer.submit(take).result(10)) == "applied"
        taken = saga.get(Character, character_id).record.virtues_and_flaws
        now = saga.change_counter, saga.diary()
        for stale in (take, drop):
            assert outcome(writer.submit(stale).result(10)) == "stale"
        assert (saga.change_counter, saga.diary()) == now
        again = replace(
            drop,
            read=RecordsRead({character_id: SEEDED + 1}),
            copy_id=taken[-1].copy_id,
        )
        assert outcome(writer.submit(again).result(10)) == "applied"
        assert saga.get(Character, character_id).record == before
    assert [entry.id for entry in taken[len(before.virtues_and_flaws) :]] == [
        "vf_tough"
    ]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("type", "creature"),
        ("type", "mythic companion"),
        ("type", None),
        ("year_of_birth", "1190"),
        ("year_of_birth", True),
    ],
)
def test_a_type_or_year_of_birth_the_saga_cant_hold_is_refused(
    path: Path, writer: SingleWriter, name: str, value: Any
):
    """The book's four types and no other (DE pp. 25-26)."""
    asked = replace(MAKING, **{name: value})

    assert outcome(put(writer, ANA, asked)) == "invalid"
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "making").record == MAKING
        assert (saga.change_counter, saga.diary()) == (SEEDED, [])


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
        spells=(PILUM,),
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
    sent = Character(
        id="",
        name="Trianoma",
        owner="ana",
        storyguide_id="sg",
        known=True,
        secrets=(SECRET,),
        concept="Bold",
        confidence_raises=5,
        creation_ledger=(SPENT,),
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
            id=first.created_id, name="Trianoma", owner="ana", concept="Bold"
        )

    pooled = replace(sent, owner=TROUPE)
    asked = Create(actor=ANA, record=pooled, words="Created.")
    third = writer.submit(asked).result(10)
    assert isinstance(third, Applied) and third.created_id
    with SagaReader.open(path) as saga:
        kept = saga.get(Character, third.created_id).record
        assert (kept.owner, kept.storyguide_id) == (TROUPE, "")

    for name, value in (
        ("type", "magus"),
        ("year_of_birth", 1190),
        ("apprenticed_at", 10),
        ("stamina", 1),
        ("play_state", "In Creation"),
        ("house", "house_a"),
        ("mythic_kind", "kind_a"),
        ("virtues_and_flaws", (OWN_ENTRY,)),
        ("abilities", (GIVEN_XP,)),
        ("reputations", (KNOWN_FOR,)),
    ):
        closed = replace(sent, **{name: value})
        asked = Create(actor=ANA, record=closed, words="Created.")
        # The words name the field and give back nothing of its value.
        assert writer.submit(asked).result(10) == Refused(
            "invalid", f"{name!r} can't be changed by editing the record."
        )
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (SEEDED + 3, 3)
        assert len(saga.find(Character)) == 6 + 3

    # A Create carrying an id is refused, and unauthorised Creates are refused.
    assert writer.submit(
        Create(actor=Desk(), record=Covenant(id="chosen", name="Bad"), words="No.")
    ).result(10) == Refused("invalid", "A new record must not carry an id.")
    for actor, record in (
        (ANA, Character(id="", name="Not hers", owner="ben")),
        (ANA, Covenant(id="", name="Not a player's")),
        (SG, Covenant(id="", name="For another", storyguide_id="other")),
    ):
        assert (
            outcome(
                writer.submit(Create(actor=actor, record=record, words="No.")).result(
                    10
                )
            )
            == "not permitted"
        )


@pytest.mark.parametrize(
    "hides", [{"read": "player"}, {"link": True}, {"picture": True}]
)
@pytest.mark.parametrize("closing", ["closed", "fixed"])
def test_a_field_that_can_hide_something_cant_be_closed(
    hides: dict[str, Any], closing: str
):
    """Refusing an edit of one would tell its sender that there is something."""
    with pytest.raises(ValueError, match="reads whole"):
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


def test_only_members_of_the_order_have_a_voting_sigil_or_hold_one(tmp_path: Path):
    """Magi and Redcaps are its members (DE pp. 15, 16, 22 and 224). What an
    entry opens says who is a Redcap, so a homebrew one can too."""
    virtue = {"kind": "virtue", "size": "minor", "category": "general"}
    ours = made_up_pack(
        tmp_path / "ours",
        *(
            {"id": key, "name": key, **virtue}
            | {"facts": [{"name": "opens", "target": target}]}
            for key, target in (
                ("vf_courier", "house_mercere"),
                ("vf_chosen", "kind_devil_child"),
            )
        ),
        base=load_definitive_edition(),
    )

    def made(name: str, **has: Any) -> Character:
        return Character(id=name, name=name, storyguide_id="sg", **has)

    def holding(name: str, entry: str) -> Character:
        return made(name, virtues_and_flaws=(TakenEntry(id=entry, copy_id=name),))

    magus, other = made("magus", type="magus"), made("other", type="magus")
    redcap, courier = holding("redcap", "vf_redcap"), holding("courier", "vf_courier")
    grog, chosen = made("grog", type="grog"), holding("chosen", "vf_chosen")
    # What a House gave doesn't make them a member once they are no magus.
    by_house = replace(GIVEN, by="house_ex_miscellanea")
    freed = TakenEntry(id="vf_redcap", grant=by_house, copy_id="given")
    given = made("given", virtues_and_flaws=(freed,))
    # A saga may hold links that an edit may not make.
    lent = made("lent", type="magus", sigil_holder_id="grog")
    lender = made("lender", type="grog", sigil_holder_id="magus")
    everyone = (magus, other, redcap, courier, grog, chosen, given, lent, lender)
    path = new_saga(tmp_path, *everyone)

    def asks(record: Character, holder: str | None) -> tuple[Command, Command]:
        with SagaReader.open(path) as saga:
            kept = {each.record.id: each.version for each in saga.find(Character)}
        named = replace(record, sigil_holder_id=holder)
        read = RecordsRead(kept)
        # A new character's copies have no ids yet.
        new = replace(named, id="", virtues_and_flaws=bare(named.virtues_and_flaws))
        return (
            Put(actor=SG, read=read, record=named, words="Set."),
            Create(actor=SG, record=new, words="Made."),
        )

    with writer_on(path, catalog=ours) as writer:
        writer.admit("sg", "storyguide")
        for record, holder in (
            *((magus, holder) for holder in ("grog", "chosen", "given")),
            *((record, "other") for record in (grog, chosen, given)),
            (lent, "chosen"),
            (lender, "other"),
        ):
            for ask in asks(record, holder):
                with SagaReader.open(path) as saga:
                    before = saga.change_counter, saga.find(Character), saga.diary()
                    refused = writer.submit(ask).result(10)
                    assert isinstance(refused, Refused)
                    assert "member of the Order" in refused.words
                    now = saga.change_counter, saga.find(Character), saga.diary()
                    assert now == before
        for record, holder in (
            *((magus, holder) for holder in ("redcap", "courier", "other", None)),
            *((record, "magus") for record in (redcap, courier)),
            # What was saved stays through another edit, and can be cleared.
            *(
                (replace(record, name="Changed"), record.sigil_holder_id)
                for record in (lent, lender)
            ),
            *((record, None) for record in (lent, lender)),
        ):
            assert outcome(writer.submit(asks(record, holder)[0]).result(10)) == (
                "applied"
            )
            with SagaReader.open(path) as saga:
                kept = saga.get(Character, record.id).record
            assert kept == replace(record, sigil_holder_id=holder)
        assert outcome(writer.submit(asks(lent, "grog")[0]).result(10)) == "invalid"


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
    writer = SingleWriter(path, dice=SeededDice(1220))
    writer.admit("ana", "player")

    asked = [put(writer, ANA, replace(SEEN, portrait=p)) for p in (hidden, "0" * 64)]
    taken = put(writer, ANA, replace(SEEN, portrait=shown))
    writer.close()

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
    writer: SingleWriter, actor: Actor, record: Record, was_read: bool
):
    def ask(record_id: str) -> tuple[str, str]:
        asked = Put(
            actor=actor,
            read=RecordsRead({record_id: SEEDED} if was_read else {}),
            record=replace(record, id=record_id),
            words="Probed.",
        )
        result = writer.submit(asked).result(10)
        assert isinstance(result, Refused)
        return result.reason, result.words.replace(record_id, "...")

    assert ask("hidden") == ask("nothing")


def test_a_link_shown_since_isnt_cleared_by_an_edit_that_never_saw_it(
    path: Path, writer: SingleWriter
):
    assert outcome(put(writer, SG, replace(HIDDEN, known=True))) == "applied"

    assert put(writer, ANA, replace(SEEN, name="Changed")) == Refused(
        "invalid", "'hidden' wasn't read before the link to it was cleared."
    )
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "anas").record == ANAS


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


@pytest.mark.parametrize("name", [HOST, TROUPE, ""])
def test_a_seat_cant_take_the_hosts_name_or_the_troupes(
    writer: SingleWriter, name: str
):
    with pytest.raises(ValueError, match="seat"):
        writer.admit(name, "storyguide")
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
