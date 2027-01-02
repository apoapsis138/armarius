"""The experience a roll gives or takes, for what alone decided it (DE p. 123)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import Falls, assert_refused_unchanged, new_saga, writer_on
from lesson_kit import person

from armarius.commands import (
    Applied,
    ConfirmDecidedRoll,
    Desk,
    RecordsRead,
    RollAbility,
    Seat,
    SpendConfidence,
)
from armarius.records import AbilityXp, Character, Chosen, Grant, TakenEntry
from armarius.rules import NO_AURA
from armarius.store import SagaReader

SIN, GOOD = "selfish_or_sinful_action", "neutral_or_selfless_action"
CORRUPTED = TakenEntry(
    id="vf_corrupted_abilities",
    copy_id="corrupted",
    choices=(Chosen(blank="abilities", value="ab_guile"),),
)


def uses(actor: Seat, claimed: str, target: int | None) -> RollAbility:
    return RollAbility(
        actor=actor,
        read=RecordsRead({"marcus": 1}),
        character_id="marcus",
        place=NO_AURA,
        mode="simple",
        ability_id="ab_guile",
        characteristic="communication",
        ease_factor=target,
        claimed_circumstances=(claimed,),
    )


@pytest.mark.parametrize(
    ("claimed", "target", "xp", "left"),
    [
        # Guile 1 and a die of 5, with 3 more or less: a total of 9 or of 3.
        (SIN, 9, 5, 10),
        (SIN, 7, 5, 10),
        (SIN, 6, 5, None),
        (SIN, 10, 5, None),
        (GOOD, 6, 5, 0),
        (GOOD, 4, 7, 2),
        (GOOD, 5, 3, 0),
        (GOOD, 3, 5, None),
        (GOOD, 7, 5, None),
        (SIN, None, 5, None),
    ],
)
def test_a_corrupted_ability_learns_or_forgets_by_a_roll_it_alone_decided(
    tmp_path: Path, claimed: str, target: int | None, xp: int, left: int | None
):
    """DE p. 123: 5 experience at once if the roll succeeds for the +3, and 5 lost
    if it fails for the -3."""
    who = person(
        "marcus",
        "Marcus",
        owner="ana",
        storyguide_id="sg",
        known=True,
        virtues_and_flaws=(CORRUPTED,),
        abilities=(AbilityXp(id="ab_guile", xp=xp),),
    )
    julia = replace(who, id="julia", name="Julia", virtues_and_flaws=())
    path = new_saga(tmp_path, who, julia)
    with writer_on(path, dice=Falls(5, 5, 5)) as writer:
        writer.admit("ana", "player")
        for storyguide in ("sg", "other"):
            writer.admit(storyguide, "storyguide")
        made = writer.submit(uses(Seat("ana"), claimed, target)).result(10)
        assert isinstance(made, Applied)
        (roll_id,) = made.roll_ids

        def confirms(actor: str, which: str = roll_id) -> ConfirmDecidedRoll:
            with SagaReader.open(path) as saga:
                read = RecordsRead(saga.versions(["marcus"]))
            return ConfirmDecidedRoll(
                actor=Seat(actor), read=read, character_id="marcus", roll_id=which
            )

        for actor in ("ana", "other"):
            asked = confirms(actor)
            assert_refused_unchanged(writer, path, asked, reason="not permitted")
        # One of another's, or of no Ability, is refused as one that isn't there.
        asked = uses(Seat("sg"), claimed, target)
        read = RecordsRead({"julia": 1})
        hers = replace(asked, character_id="julia", read=read, claimed_circumstances=())
        bare = replace(asked, ability_id=None, claimed_circumstances=())
        others = ["no-such-roll"]
        for odd in (hers, bare):
            other = writer.submit(odd).result(10)
            assert isinstance(other, Applied)
            others += other.roll_ids
        for each in others:
            asked = confirms("sg", each)
            words = "There is no such roll with an Ability to settle."
            assert_refused_unchanged(writer, path, asked, match=words)
        if left is None:
            asked = confirms("sg")
            assert_refused_unchanged(writer, path, asked, match="decided that roll")
            return
        settled = writer.submit(confirms("sg")).result(10)
        # Whoever confirms it isn't handed a roll another made.
        assert isinstance(settled, Applied) and not settled.rolls
        with SagaReader.open(path) as saga:
            held = saga.get(Character, "marcus").record.abilities
        assert sum(each.xp for each in held) == left
        asked = confirms("sg")
        assert_refused_unchanged(writer, path, asked, match="no such roll")
        spend = SpendConfidence(
            actor=Seat("ana"),
            read=asked.read,
            character_id="marcus",
            roll_id=roll_id,
            points=1,
        )
        assert_refused_unchanged(writer, path, spend, match="no longer")


@pytest.mark.parametrize(
    ("xp", "left"), [(5, None), (7, (2, 2)), (12, (7, 5))], ids=["all", "most", "own"]
)
def test_what_was_given_for_free_can_be_forgotten_too(
    tmp_path: Path, xp: int, left: tuple[int, int] | None
):
    """DE p. 123."""
    given = Grant(reason="Given.", book="Core")
    knows = AbilityXp(
        id="ab_guile", xp=xp, granted_xp=5, grants=(given,), specialty="lies"
    )
    who = person("marcus", "Marcus", virtues_and_flaws=(CORRUPTED,), abilities=(knows,))
    path = new_saga(tmp_path, who)
    with writer_on(path, dice=Falls(5)) as writer:
        made = writer.submit(uses(Desk(), GOOD, 6)).result(10)
        assert isinstance(made, Applied)
        read = RecordsRead({"marcus": 1})
        (roll_id,) = made.roll_ids
        settles = ConfirmDecidedRoll(
            actor=Desk(), read=read, character_id="marcus", roll_id=roll_id
        )
        assert isinstance(writer.submit(settles).result(10), Applied)
    with SagaReader.open(path) as saga:
        held = saga.get(Character, "marcus").record.abilities
    assert [(e.xp, e.granted_xp) for e in held] == ([left] if left else [])


def test_a_botch_costs_nothing_and_neither_does_what_they_dont_have(tmp_path: Path):
    for xp, mode, faces, said in (
        (5, "stress", (0, 0), "Nothing they hold decided"),
        (0, "simple", (5,), "no experience in it to lose"),
    ):
        knows = (AbilityXp(id="ab_guile", xp=xp),) if xp else ()
        who = person("marcus", "Marcus", virtues_and_flaws=(CORRUPTED,))
        folder = tmp_path / mode
        folder.mkdir()
        path = new_saga(folder, replace(who, abilities=knows))
        with writer_on(path, dice=Falls(*faces)) as writer:
            target = 5 if not xp else -2
            asked = replace(uses(Desk(), GOOD, target), mode=mode)
            made = writer.submit(asked).result(10)
            assert isinstance(made, Applied)
            settles = ConfirmDecidedRoll(
                actor=Desk(),
                read=RecordsRead({"marcus": 1}),
                character_id="marcus",
                roll_id=made.roll_ids[0],
            )
            assert_refused_unchanged(writer, path, settles, match=said)
