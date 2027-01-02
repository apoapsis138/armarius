"""Who may ask for each change (docs/threat-model-remote-seats.md, sections 4
and 6), at the Command seam: a Command goes in, and its answer and the saga
are read back."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, bare, diary_read, holding, new_saga, writer_on
from creation_kit import take_one
from seat_permissions_kit import (
    ANA,
    AWARE,
    BEN,
    BENS,
    BRAVE,
    CREO,
    GIVEN,
    GIVEN_ENTRY,
    GIVEN_SPELL,
    GIVEN_XP,
    HIDDEN,
    IGNEM,
    KNOWN,
    KNOWN_FOR,
    MAKING,
    NEW,
    OPEN,
    OTHER_SG,
    OWN_ENTRY,
    PACKED,
    PALM,
    PILUM,
    POOLED,
    RESAID,
    SEEDED,
    SEEN,
    SG,
    SPENT,
    THEIRS,
    UNSEEN,
    outcome,
    path_fixture,  # noqa: F401
    put,
    writer_fixture,  # noqa: F401
)

from armarius.catalog import EntryRef, load_definitive_edition
from armarius.commands import (
    Actor,
    Advance,
    AdvanceSeason,
    Applied,
    AwardConfidence,
    BotchDice,
    BuyCharacteristics,
    CastSpell,
    ChangeVirtuesAndFlaws,
    ChooseHouse,
    ChooseMythicKind,
    DeclareLabSeasons,
    Desk,
    DropVirtueOrFlaw,
    FinishCreation,
    LatestRoll,
    NeedsConfirmation,
    RaiseConfidenceScore,
    RecordsRead,
    RefundCreationXp,
    Refused,
    RenameAbility,
    Result,
    RollAbility,
    RollEvent,
    RollPersonality,
    RollReputation,
    Seat,
    SetCreationXp,
    SetDate,
    SingleWriter,
    SpendConfidence,
    SpendCreationXp,
    SwitchRule,
    Take,
    TakeStartingSpell,
    TakeStartingSpells,
    UndoAdvance,
    WholeSaga,
    XpSpend,
)
from armarius.port.taking import AddVirtuesForm
from armarius.port.traditions import ChooseTraditionForm
from armarius.port.views import character_sheet
from armarius.records import (
    AbilityXp,
    Character,
    Covenant,
    CreationSpend,
    LabSeasons,
    PlayState,
    Record,
    SagaDate,
    TakenEntry,
)
from armarius.rules import OPTIONS, ActingAura
from armarius.rules.dice import SeededDice
from armarius.seats import DESKTOP, TROUPE, Role, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()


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
        # In Play, type, year_of_birth, apprenticed_at and abandoned_at are
        # closed to a player's plain edit; In Creation they are open to the
        # player, and a storyguide may change them in either state.
        (ANA, replace(SEEN, type="magus"), 1, "invalid"),
        (ANA, replace(SEEN, year_of_birth=1190), 1, "invalid"),
        (ANA, replace(SEEN, apprenticed_at=10), 1, "invalid"),
        (ANA, replace(SEEN, abandoned_at=15), 1, "invalid"),
        (
            ANA,
            replace(
                MAKING,
                type="companion",
                year_of_birth=1190,
                apprenticed_at=10,
                abandoned_at=17,
            ),
            1,
            "applied",
        ),
        (
            SG,
            replace(
                BENS,
                type="Mythic Companion",
                year_of_birth=1190,
                apprenticed_at=10,
                abandoned_at=17,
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
            replace(MAKING, virtues_and_flaws=(), abilities=()),
            1,
            "applied",
        ),
        (SG, replace(MAKING, stamina=3), 1, "applied"),
        (SG, replace(BENS, stamina=3), 1, "applied"),
        (SG, replace(BENS, play_state="In Creation"), 1, "applied"),
        # In Creation experience is spent by a Command, and only the words
        # beside it are the player's to edit.
        *(
            (actor, replace(MAKING, abilities=abilities), 1, expected)
            for actor, expected in ((ANA, "invalid"), (SG, "applied"))
            for abilities in (
                (GIVEN_XP, replace(AWARE, xp=16)),
                (GIVEN_XP,),
                (GIVEN_XP, AWARE, AbilityXp(id="ab_swim", xp=0)),
            )
        ),
        # Awareness has no kinds, whoever says so.
        (SG, replace(MAKING, abilities=(replace(AWARE, detail="Eyes"),)), 1, "invalid"),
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
        (ANA, replace(SEEN, spells=(PALM,)), 1, "applied"),
        # Whether a spell is within their Magical Focus is theirs to say.
        *(
            (
                actor,
                replace(MAKING, spells=(replace(PALM, within_focus=True), PACKED)),
                1,
                "applied",
            )
            for actor in (ANA, SG)
        ),
        (
            ANA,
            replace(MAKING, spells=(replace(PALM, within_focus=True),)),
            1,
            "invalid",
        ),
        # In Play, Hermetic magic is learned only by one who can work it, whoever
        # says so. What they have may still go.
        *(
            (actor, replace(who, spells=(PILUM, PALM)), 1, "applied")
            for actor, who in ((ANA, SEEN), (BEN, POOLED), (SG, BENS))
        ),
        # Experience comes of a season. All but a specialty of an Ability is its
        # storyguide's to put right, and every Art.
        *(
            (actor, replace(who, **changed), 1, expected)
            for actor, who, expected in (
                (ANA, SEEN, "invalid"),
                (BEN, POOLED, "invalid"),
                (Desk(), SEEN, "applied"),
                (SG, BENS, "applied"),
            )
            for changed in (
                {"arts": (CREO,)},
                {"abilities": (replace(AWARE, xp=16),)},
                {"abilities": (AWARE, AbilityXp(id="ab_swim", xp=0))},
            )
        ),
        (ANA, replace(SEEN, abilities=()), 1, "invalid"),
        (Desk(), replace(SEEN, abilities=()), 1, "applied"),
        (ANA, replace(BENS, spells=(PILUM, PALM)), 1, "not permitted"),
        (BEN, replace(UNSEEN, arts=(CREO,)), 1, "not permitted"),
        *(
            (SG, replace(who, **changed), 1, expected)
            for who, changed, expected in (
                (UNSEEN, {"spells": (PILUM, PALM)}, "invalid"),
                (UNSEEN, {"arts": (CREO,)}, "invalid"),
                (UNSEEN, {"spells": ()}, "applied"),
                (OPEN, {"arts": (CREO,)}, "invalid"),
            )
        ),
        (
            ANA,
            replace(SEEN, abilities=(replace(AWARE, specialty="Traps"),)),
            1,
            "applied",
        ),
        (ANA, replace(SEEN, abilities=(AbilityXp(id="ab_gone", xp=5),)), 1, "invalid"),
        (ANA, replace(SEEN, spells=(PILUM, OWN_ENTRY)), 1, "invalid"),
        # A Trait is the player's own, In Creation and In Play.
        (ANA, replace(MAKING, personality_traits=(BRAVE,)), 1, "applied"),
        (ANA, replace(SEEN, personality_traits=()), 1, "applied"),
        (ANA, replace(BENS, personality_traits=()), 1, "not permitted"),
        # A Reputation is the storyguide's to give, take, raise or call bad.
        *(
            (ANA, replace(SEEN, reputations=known), 1, "invalid")
            for known in ((), *((replace(KNOWN_FOR, **said),) for said in RESAID))
        ),
        (ANA, replace(MAKING, reputations=(KNOWN_FOR,)), 1, "invalid"),
        (SG, replace(BENS, reputations=(replace(KNOWN_FOR, bad=True),)), 1, "applied"),
        (SG, replace(MAKING, reputations=(KNOWN_FOR,)), 1, "applied"),
        (SG, replace(BENS, reputations=()), 1, "applied"),
        (OTHER_SG, replace(BENS, reputations=()), 1, "not permitted"),
        # In Play is reached by finishing, whoever asks.
        (SG, replace(MAKING, play_state="In Play"), 1, "invalid"),
        (ANA, replace(BENS, type="grog"), 1, "not permitted"),
        (ANA, replace(BENS, year_of_birth=1210), 1, "not permitted"),
        (ANA, replace(BENS, abandoned_at=15), 1, "not permitted"),
        (OTHER_SG, replace(BENS, type="grog"), 1, "not permitted"),
        (OTHER_SG, replace(BENS, year_of_birth=1210), 1, "not permitted"),
        (OTHER_SG, replace(BENS, abandoned_at=15), 1, "not permitted"),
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
                    "abandoned_at",
                    "stamina",
                ),
                *("play_state", "house", "virtues_and_flaws", "abilities", "arts"),
                *("spells", "mythic_kind", "personality_traits", "reputations"),
            ):
                now, sent = getattr(kept, name), getattr(record, name)
                if name == "virtues_and_flaws":
                    now, sent = bare(now), bare(sent)
                assert now == sent


@pytest.mark.parametrize("play_state", ["In Play", "In Creation"])
def test_a_given_spells_focus_is_its_players_to_say_and_nothing_else_of_it(
    tmp_path: Path, play_state: PlayState
) -> None:
    """Only a spell is ever within one, so no message can say it of another."""
    with pytest.raises(ValueError, match="Only a spell"):
        replace(SEEN, virtues_and_flaws=(replace(OWN_ENTRY, within_focus=True),))
    given = replace(PILUM, grant=GIVEN)
    who = replace(SEEN, play_state=play_state, spells=(given,))
    path = new_saga(tmp_path, who)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        ticked = replace(given, within_focus=True)
        for spells, expected in (
            ((replace(ticked, grant=None),), "invalid"),
            ((), "invalid"),
            ((ticked,), "applied"),
        ):
            assert outcome(put(writer, ANA, replace(who, spells=spells))) == expected
    with SagaReader.open(path) as saga:
        assert saga.get(Character, who.id).record.spells == (ticked,)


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
def test_who_may_move_the_date_or_switch_a_rule(
    path: Path, writer: SingleWriter, actor: Actor, expected: str
):
    later, earlier = SagaDate(year=1220, month=6, day=9), INFO.date
    for asked in (
        AdvanceSeason(actor=actor, read=WholeSaga(SEEDED)),
        Advance(actor=actor, read=WholeSaga(SEEDED + 1), target=later),
        SetDate(actor=actor, read=WholeSaga(SEEDED + 2), target=earlier),
        UndoAdvance(actor=actor),
        *(
            SwitchRule(actor=actor, key=key, on=not option.on_by_default)
            for key, option in OPTIONS.items()
        ),
    ):
        assert outcome(writer.submit(asked).result(10)) == expected
    made = 4 + len(OPTIONS) if expected == "applied" else 0
    seasons = 4 if expected == "applied" else 0  # A line for each who spent one.
    with SagaReader.open(path) as saga:
        counted = (saga.change_counter, len(saga.diary()))
    assert counted == (SEEDED + made, made + seasons)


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
        # Ben can't see them, and learns nothing of whether they could cast.
        (BEN, "unseen", "not permitted"),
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
    path: Path,
    writer: SingleWriter,
    monkeypatch: pytest.MonkeyPatch,
    actor: Actor,
    character_id: str,
    expected: str,
):
    thrown: list[int] = []
    monkeypatch.setattr(
        SeededDice, "face", lambda _, sides: thrown.append(sides) or sides
    )
    heard: list[RollEvent] = []
    writer.on_roll(heard.append)
    read = RecordsRead({character_id: SEEDED})
    nowhere = ActingAura(realm="mundane", rating=0)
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
    role: Role = "player" if actor in (ANA, BEN) else "storyguide"
    # The words say nothing of which character, or whether there is one.
    refused = Refused("not permitted", f"A {role} may not make that change.")
    if expected == "revoked":
        refused = Refused("revoked", "That seat has been closed.")
    with SagaReader.open(path) as saga:
        for asked in (casting, looking, dared, heard_of):
            heard.clear()
            thrown.clear()
            result = writer.submit(asked).result(10)
            assert outcome(result) == expected
            assert len(heard) == bool(thrown) == (expected == "applied")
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
        place=ActingAura(realm="mundane", rating=0),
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
    asks = replace(look(ANA, "anas", SEEDED + 1), request_id="r1")
    rolled = writer.submit(asks).result(10)
    assert isinstance(rolled, Applied)
    (roll_id,) = rolled.roll_ids
    assert outcome(spend(writer, ANA, "anas", roll_id, SEEDED + 1)) == "applied"

    asked = writer.submit(UndoAdvance(actor=Desk())).result(10)
    assert isinstance(asked, NeedsConfirmation)
    undo = UndoAdvance(actor=Desk(), confirm_at=asked.change_counter)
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
            told = [
                f"{kept.name} was awarded 3 Confidence Points.",
                f"{kept.name}'s Confidence Score rose by 1.",
                f"{kept.name}'s Confidence Score rose for: Their Gauntlet",
            ]
            assert [entry.words for entry in saga.diary()][-3:] == told
            theirs = diary_read(saga, Viewer(kept.owner, "player"))
            # What the storyguide wrote of it is for storyguides.
            assert [entry.words for entry in theirs] == (told[:2] if kept.owner else [])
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
    of_them: Any = {"actor": actor, "read": read, "character_id": character_id}
    buying = BuyCharacteristics(**of_them, scores={"stamina": 1})
    renaming = RenameAbility(**of_them, target="ab_awareness", detail="", to="b")
    finishing = FinishCreation(**of_them)
    joining = ChooseHouse(**of_them, house=None)
    being = ChooseMythicKind(**of_them, kind=None)
    spending = SpendCreationXp(
        **of_them,
        budget="stage_childhood",
        target="ab_awareness",
        amount=5,
    )
    six = (XpSpend(target="ab_awareness", amount=6),)
    setting = SetCreationXp(**of_them, budget="stage_childhood", spends=six)
    learning = TakeStartingSpell(
        **of_them,
        budget="stage_starting_spells",
        spell="spell_pilum_of_fire",
    )
    working = DeclareLabSeasons(
        **of_them,
        budget="stage_after_apprenticeship",
        age=26,
        seasons=2,
    )
    refunding = RefundCreationXp(**of_them, line=0)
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
            several = TakeStartingSpells(
                **of_them, budget=learning.budget, spells=(learning.spell,)
            )
            spends = spending, setting, learning, several, working, refunding
            for step in (joining, being, renaming, *spends):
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
            (spending, learning, working, refunding, setting), SEEDED + 2
        ):
            step = replace(step, read=RecordsRead({"making": version}))
            if actor == ANA:  # Sent before their role changed.
                since = writer.submit(step, expected_role="storyguide").result(10)
                assert outcome(since) == "stale"
            assert outcome(writer.submit(step).result(10)) == "applied"
        again = replace(finishing, read=RecordsRead({"making": SEEDED + 7}))
        assert outcome(writer.submit(again).result(10)) == "applied"
        assert saga.get(Character, "making").record == replace(
            MAKING,
            stamina=1,
            play_state="In Play",
            house=None,
            virtues_and_flaws=(),
            abilities=(replace(AWARE, xp=6, specialty=""),),
            spells=(PALM, PACKED, TakenEntry(id="spell_pilum_of_fire")),
            creation_ledger=(
                replace(SPENT, amount=6),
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
    viewer = DESKTOP
    if isinstance(actor, Seat):
        role = "player" if actor in (ANA, BEN) else "storyguide"
        viewer = Viewer(actor.id, role)
    if expected != "revoked":
        may = expected == "applied"
        with SagaReader.open(path) as saga:
            sheet = character_sheet(saga, viewer, character_id, CATALOG)
            chooser = ChooseTraditionForm(character_id=character_id)
            assert (chooser.request(saga, viewer, CATALOG) is not None) == may
            state = "In Creation" if character_id == "making" else "In Play"
            adds = AddVirtuesForm(
                character_id=character_id, kind="virtue", play_state=state
            )
            assert (adds.request(saga, viewer, CATALOG) is not None) == may
        sections = sheet.sections if sheet else ()
        held = [each for each in sections if each.key == "virtues_and_flaws"]
        assert any(group.acts for each in held for group in each.groups) == may
        # All the one being made holds was given, so none of it can be taken off.
        takes_off = may and character_id != "making"
        assert any(e.acts for each in held for e in each.entries) == takes_off
        labels = [act.label for each in sections for act in each.acts]
        assert ("Choose tradition" in labels) == may
    tough = EntryRef(id="vf_tough")
    take = take_one(
        actor=actor,
        read=RecordsRead({character_id: SEEDED}),
        character_id=character_id,
        entry=tough,
    )
    drop = DropVirtueOrFlaw(
        actor=actor, read=take.read, character_id=character_id, copy_id="given"
    )
    both = ChangeVirtuesAndFlaws(
        actor=actor,
        read=take.read,
        character_id=character_id,
        drops=("given",),
        takes=(Take(entry=tough),),
    )
    if expected != "applied":
        refused = writer.submit(take).result(10)
        assert outcome(refused) == expected
        assert writer.submit(drop).result(10) == refused
        assert writer.submit(both).result(10) == refused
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
        for stale in (take, drop, both):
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
