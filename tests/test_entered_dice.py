"""Entered dice core seams: `EnteredDice` stopping with `NeedDie`, dry-run
outside the single writer, `SetWhoRolls`, and `entered_faces` on rolls.

Book cited: Ars Magica Fifth Edition: Definitive Edition, p. 7 (Simple Die,
Stress Die, Botch Dice) and p. 524 (Stress dice switched off).
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, writer_on

from armarius.catalog import DE_BOOK, Citation, load_definitive_edition
from armarius.commands import (
    Applied,
    Desk,
    Put,
    RecordsRead,
    RollPersonality,
    Seat,
    SetWhoRolls,
    SwitchRule,
)
from armarius.records import (
    Character,
    PersonalityTrait,
    RuleChoice,
)
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.rules import (
    MOST_ENTERED_FACES,
    Breakdown,
    DieNeed,
    EnteredDice,
    Line,
    NeedDie,
    roll,
)
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader

PAGE = Citation(book=DE_BOOK, page=7, verified=True)
CATALOG = load_definitive_edition()
ANA = Viewer("ana", "player")
SG2 = Viewer("sg2", "storyguide")

PIA = Character(
    id="ch-pia",
    name="Pia",
    type="magus",
    owner="ana",
    known=True,
    personality_traits=(PersonalityTrait(name="Brave", score=2),),
)


def _breakdown(amount: int = 2, botch_dice: int = 0) -> Breakdown:
    line = Line(source_id="sample", label="Sample", amount=amount, citation=PAGE)
    extra = (
        (Line(source_id="botch", label="Extra", amount=botch_dice, citation=PAGE),)
        if botch_dice
        else ()
    )
    return Breakdown(total_kind="personality", lines=(line,), botch_dice=extra)


def test_entered_dice_stops_for_each_face_and_replays_from_the_start() -> None:
    """DE p. 7: EnteredDice yields faces 0-9 in order and stops with NeedDie."""
    # Stress die stops on initial throw, then after 1 for doubling, then completes.
    with pytest.raises(NeedDie) as first:
        roll(EnteredDice(), _breakdown(botch_dice=2), saga=INFO, mode="stress")
    assert first.value.need == DieNeed(kind="stress", botch_dice=3)
    assert first.value.need.label == "Stress die"

    with pytest.raises(NeedDie) as exploding:
        roll(EnteredDice((1,)), _breakdown(botch_dice=2), saga=INFO, mode="stress")
    assert exploding.value.need == DieNeed(kind="again")
    assert exploding.value.need.label == "A 1: roll again and double"

    doubled_source = EnteredDice((1, 0))
    doubled = roll(doubled_source, _breakdown(2), saga=INFO, mode="stress")
    assert doubled.die.entered is True
    assert doubled.die.result == 20
    assert doubled.total == 22
    assert doubled_source.unused == 0

    # Stress 0 calls for each botch die in turn (DE p. 7).
    with pytest.raises(NeedDie) as botch1:
        roll(EnteredDice((0,)), _breakdown(botch_dice=2), saga=INFO, mode="stress")
    assert botch1.value.need == DieNeed(kind="botch", botch_dice=3, botch_index=1)
    assert botch1.value.need.label == "A 0: botch die 1 of 3"

    with pytest.raises(NeedDie) as botch2:
        roll(EnteredDice((0, 4)), _breakdown(botch_dice=2), saga=INFO, mode="stress")
    assert botch2.value.need == DieNeed(kind="botch", botch_dice=3, botch_index=2)

    botched_source = EnteredDice((0, 4, 0, 7))
    botched = roll(
        botched_source, _breakdown(2, botch_dice=2), saga=INFO, mode="stress"
    )
    assert botched.botched and botched.botches == 1 and botched.total == 0
    assert botched.die.entered is True
    assert botched_source.unused == 0

    # Single botch die label reads "A 0: the botch die".
    with pytest.raises(NeedDie) as one_botch:
        roll(EnteredDice((0,)), _breakdown(), saga=INFO, mode="stress")
    assert one_botch.value.need.label == "A 0: the botch die"

    # cant_botch or Stress dice switched off needs no botch dice (DE pp. 7, 524).
    cant = roll(
        EnteredDice((0,)), _breakdown(), saga=INFO, mode="stress", cant_botch=True
    )
    assert not cant.botched and cant.total == 2

    no_stress = replace(INFO, rule_choices=(RuleChoice(key="stress_dice", on=False),))
    with pytest.raises(NeedDie) as simple:
        roll(EnteredDice(), _breakdown(), saga=no_stress, mode="stress")
    assert simple.value.need == DieNeed(kind="simple", botch_dice=0)
    simple_roll = roll(EnteredDice((0,)), _breakdown(2), saga=no_stress, mode="stress")
    assert simple_roll.die.mode == "simple" and simple_roll.total == 12

    # Unused faces are reported; invalid faces (bool, out of range, too many) are refused.
    extra = EnteredDice((6, 4))
    roll(extra, _breakdown(), saga=INFO, mode="stress")
    assert extra.unused == 1

    for bad in ((True,), (-1,), (10,), ("5",), (0,) * (MOST_ENTERED_FACES + 1)):
        with pytest.raises(ValueError):
            EnteredDice(cast("Any", bad))
    with pytest.raises(ValueError):
        EnteredDice((5,)).face(6)


def test_set_who_rolls_is_host_only_and_refuses_stale_and_invalid(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, info=INFO)
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        writer.admit("ana", "player")
        writer.admit("sg2", "storyguide")

        # Both player and remote storyguide seats are refused.
        for actor in (Seat("ana"), Seat("sg2")):
            assert_refused_unchanged(
                writer,
                path,
                SetWhoRolls(actor=actor, instead_of="app", who_rolls="allowed"),
                reason="not permitted",
            )

        assert_refused_unchanged(
            writer,
            path,
            SetWhoRolls(
                actor=Desk(),
                instead_of="app",
                who_rolls=cast("Any", "everyone"),
            ),
            reason="invalid",
        )

        # No-op writes no Diary entry.
        assert writer.submit(
            SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="app")
        ).result(10) == Applied(None)
        assert reader.diary() == []

        # Host sets allowed -> persists, writes Diary, reaches every seat view.
        applied = writer.submit(
            SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="allowed")
        ).result(10)
        assert isinstance(applied, Applied)
        assert reader.info().who_rolls == "allowed"
        assert seat_view(reader, ANA).info["who_rolls"] == "allowed"
        assert seat_view(reader, SG2).info["who_rolls"] == "allowed"
        assert "Entered dice allowed" in reader.diary()[-1].words

        # Stale instead_of is refused unchanged.
        assert_refused_unchanged(
            writer,
            path,
            SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="every"),
            reason="stale",
        )


def test_entered_faces_on_roll_commands_at_host_and_refused_for_seats(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, PIA, info=INFO)
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        writer.admit("ana", "player")
        writer.admit("sg2", "storyguide")
        read = RecordsRead({PIA.id: 1})

        # Refused while who_rolls is "app".
        assert_refused_unchanged(
            writer,
            path,
            RollPersonality(
                actor=Desk(),
                read=read,
                character_id=PIA.id,
                trait="Brave",
                ease_factor=6,
                entered_faces=(5,),
            ),
            reason="invalid",
        )

        # Allow entered dice.
        assert isinstance(
            writer.submit(
                SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="allowed")
            ).result(10),
            Applied,
        )

        # Joined seats (player or storyguide) may not send entered faces yet.
        for actor in (Seat("ana"), Seat("sg2")):
            assert_refused_unchanged(
                writer,
                path,
                RollPersonality(
                    actor=actor,
                    read=read,
                    character_id=PIA.id,
                    trait="Brave",
                    ease_factor=6,
                    entered_faces=(5,),
                ),
                reason="not permitted",
            )

        # Wire decoder rejects entered_faces as an unknown field.
        with pytest.raises(WireProtocolError) as wire_err:
            decode_client_message(
                b'{"type":"roll_personality","request_id":"r1","character_id":"ch-pia",'
                b'"read":{"ch-pia":1},"trait":"Brave","ease_factor":6,'
                b'"as_role":"player","entered_faces":[5]}',
                max_bytes=4096,
            )
        assert wire_err.value.code == "malformed"

        # Dry-run outside the single writer stops for a face and saves nothing.
        before_counter = reader.change_counter
        cmd = RollPersonality(
            actor=Desk(),
            read=read,
            character_id=PIA.id,
            trait="Brave",
            ease_factor=6,
        )
        ready = cmd.work_out(reader, CATALOG, DESKTOP)
        with pytest.raises(NeedDie) as need:
            cmd.dry_run(ready, (1,))
        assert need.value.need == DieNeed(kind="again")
        assert reader.change_counter == before_counter

        # Incomplete, extra, or invalid faces are refused unchanged.
        for bad_faces in ((1,), (5, 4), (10,), (True,)):
            assert_refused_unchanged(
                writer,
                path,
                replace(cmd, entered_faces=cast("Any", bad_faces)),
                reason="invalid",
            )

        # Exact entered faces succeed and mark the die as entered.
        applied = writer.submit(
            replace(cmd, entered_faces=(1, 4), entered_mode="stress")
        ).result(10)
        assert isinstance(applied, Applied)
        made = applied.rolls[0]
        assert made.die.entered is True
        assert made.die.faces == (1, 4) and made.total == 10

        # Concurrent stress_dice switch refuses entered_mode mismatch as stale
        # instead of reinterpreting 0 as 10.
        assert isinstance(
            writer.submit(SwitchRule(actor=Desk(), key="stress_dice", on=False)).result(
                10
            ),
            Applied,
        )
        assert_refused_unchanged(
            writer,
            path,
            replace(cmd, entered_faces=(0,), entered_mode="stress", cant_botch=True),
            reason="stale",
        )
        assert isinstance(
            writer.submit(SwitchRule(actor=Desk(), key="stress_dice", on=True)).result(
                10
            ),
            Applied,
        )

        # Under "every", desktop roll without entered_faces is refused, while a
        # remote seat still rolls with host dice.
        assert isinstance(
            writer.submit(
                SetWhoRolls(actor=Desk(), instead_of="allowed", who_rolls="every")
            ).result(10),
            Applied,
        )
        assert_refused_unchanged(writer, path, cmd, reason="invalid")
        seat_roll = writer.submit(replace(cmd, actor=Seat("ana"))).result(10)
        assert (
            isinstance(seat_roll, Applied) and seat_roll.rolls[0].die.entered is False
        )

        # Stale character edit while window was open refuses the entered roll.
        stored = reader.get(Character, PIA.id)
        assert isinstance(
            writer.submit(
                Put(
                    actor=Desk(),
                    read=RecordsRead({PIA.id: stored.version}),
                    record=replace(
                        stored.record,
                        personality_traits=(PersonalityTrait(name="Brave", score=3),),
                    ),
                    words="Braver.",
                )
            ).result(10),
            Applied,
        )
        assert_refused_unchanged(
            writer,
            path,
            replace(cmd, entered_faces=(5,)),
            reason="stale",
        )
