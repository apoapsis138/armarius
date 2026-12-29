"""Entered dice core seams: `EnteredDice` stopping with `NeedDie`,
`SingleWriter.entered_roll` read-only question, `SetWhoRolls`, `EnteredFaces`,
and `ApplySagaSettings` compatibility with presets without `who_rolls`.

Book cited: Ars Magica Fifth Edition: Definitive Edition, p. 7 (Simple Die,
Stress Die, Botch Dice) and p. 524 (Stress dice switched off).
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, writer_on

from armarius import paths
from armarius.catalog import DE_BOOK, Citation, load_definitive_edition
from armarius.commands import (
    Applied,
    ApplySagaSettings,
    Desk,
    EnteredRollProbe,
    Put,
    RecordsRead,
    RollPersonality,
    Seat,
    SetWhoRolls,
    SwitchRule,
    WithCharacter,
    current_settings_state,
    entered_roll_probe,
)
from armarius.records import (
    Character,
    Covenant,
    PersonalityTrait,
    RuleChoice,
    TakenEntry,
)
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.rules import (
    MOST_ENTERED_FACES,
    Breakdown,
    DieNeed,
    EnteredDice,
    EnteredFaces,
    Line,
    NeedDie,
    Roll,
    roll,
)
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.settings import (
    SAVED_SAGA_SETTINGS_KEY,
    save_saga_settings,
    saved_saga_settings,
)
from armarius.store import SagaReader

PAGE = Citation(book=DE_BOOK, page=7, verified=True)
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
#: Unrevealed covenant run by another storyguide, hidden from DESKTOP (ADR 0015).
HIDDEN_COV = Covenant(id="cov-hidden", name="Secret", known=False, storyguide_id="sg2")
#: Mundane character in that covenant, known to all, run by sg2.
OTHER_SG_MUNDANE = Character(
    id="ch-ben",
    name="Ben",
    type="companion",
    storyguide_id="sg2",
    known=True,
    covenant_id=HIDDEN_COV.id,
)
GIFTED_PIA = replace(
    PIA,
    covenant_id=HIDDEN_COV.id,
    virtues_and_flaws=(TakenEntry(id="vf_the_gift", copy_id="g1"),),
)


class _RecordingDice:
    """DieSource decorator forwarding prompts and entered flag."""

    def __init__(self, inner: EnteredDice) -> None:
        self._inner = inner
        self.seen_needs: list[DieNeed] = []

    @property
    def entered(self) -> bool:
        return self._inner.entered

    def asking(self, need: DieNeed) -> None:
        self.seen_needs.append(need)
        self._inner.asking(need)

    def face(self, sides: int) -> int:
        return self._inner.face(sides)


def _check_invalid_entered_inputs() -> None:
    for bad in ((True,), (-1,), (10,), ("5",), (0,) * (MOST_ENTERED_FACES + 1)):
        with pytest.raises(ValueError):
            EnteredDice(cast("Any", bad))
    with pytest.raises(ValueError):
        EnteredDice((5,)).face(6)
    with pytest.raises(ValueError):
        EnteredFaces(faces=(), mode="stress")
    with pytest.raises(ValueError):
        EnteredFaces(faces=(5,), mode=cast("Any", "d20"))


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
    # Initial stress DieNeed carries no botch_dice count (avoids leaking count early).
    with pytest.raises(NeedDie) as first:
        roll(EnteredDice(), _breakdown(botch_dice=2), saga=INFO, mode="stress")
    assert first.value.need == DieNeed(kind="stress", botch_dice=0)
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

    extra = EnteredDice((6, 4))
    roll(extra, _breakdown(), saga=INFO, mode="stress")
    assert extra.unused == 1

    wrapped = _RecordingDice(EnteredDice((1, 4)))
    decorated = roll(wrapped, _breakdown(2), saga=INFO, mode="stress")
    assert decorated.die.entered is True
    assert wrapped.seen_needs == [DieNeed(kind="stress"), DieNeed(kind="again")]

    _check_invalid_entered_inputs()


def test_set_who_rolls_is_host_only_and_preserves_older_presets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(paths.ENV_VAR, str(tmp_path / "app-data"))
    path = new_saga(tmp_path, info=INFO)
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        writer.admit("ana", "player")
        writer.admit("sg2", "storyguide")

        # Both player and remote storyguide seats are refused SetWhoRolls and ApplySagaSettings.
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
                ApplySagaSettings(
                    actor=actor,
                    instead_of=current_settings_state(reader.info()),
                    medallions="stained_glass",
                    who_rolls="allowed",
                    rule_choices=(),
                ),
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

        applied = writer.submit(
            SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="allowed")
        ).result(10)
        assert isinstance(applied, Applied)
        assert reader.info().who_rolls == "allowed"
        assert seat_view(reader, ANA).info["who_rolls"] == "allowed"
        assert seat_view(reader, SG2).info["who_rolls"] == "allowed"
        assert "Entered dice allowed" in reader.diary()[-1].words

        assert_refused_unchanged(
            writer,
            path,
            SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="every"),
            reason="stale",
        )

        # Loading a preset saved before `who_rolls` existed preserves the saga's setting.
        assert isinstance(
            writer.submit(
                SetWhoRolls(actor=Desk(), instead_of="allowed", who_rolls="every")
            ).result(10),
            Applied,
        )
        assert save_saga_settings(
            replace(INFO, medallions="enamel"), date(2026, 12, 28), expected=None
        )
        settings_path = paths.settings_file()
        raw = json.loads(settings_path.read_text(encoding="utf-8"))
        del raw[SAVED_SAGA_SETTINGS_KEY]["who_rolls"]
        settings_path.write_text(json.dumps(raw), encoding="utf-8")
        older_preset = saved_saga_settings()
        assert older_preset is not None and older_preset.who_rolls is None

        loaded = writer.submit(
            ApplySagaSettings(
                actor=Desk(),
                instead_of=current_settings_state(reader.info()),
                medallions=older_preset.medallions,
                who_rolls=older_preset.who_rolls,
                rule_choices=older_preset.rule_choices,
            )
        ).result(10)
        assert isinstance(loaded, Applied)
        loaded_info = reader.info()
        assert loaded_info.medallions == "enamel"
        assert loaded_info.who_rolls == "every"

        # ApplySagaSettings refuses an invalid who_rolls value and stale who_rolls.
        assert_refused_unchanged(
            writer,
            path,
            ApplySagaSettings(
                actor=Desk(),
                instead_of=current_settings_state(reader.info()),
                medallions="enamel",
                who_rolls=cast("Any", "everyone"),
                rule_choices=(),
            ),
            reason="invalid",
        )
        stale_state = replace(current_settings_state(reader.info()), who_rolls="app")
        assert_refused_unchanged(
            writer,
            path,
            ApplySagaSettings(
                actor=Desk(),
                instead_of=stale_state,
                medallions="enamel",
                who_rolls="every",
                rule_choices=(),
            ),
            reason="stale",
        )


def test_entered_roll_question_and_commands_at_host_and_refused_for_seats(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, HIDDEN_COV, GIFTED_PIA, OTHER_SG_MUNDANE, info=INFO)
    catalog = load_definitive_edition()
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        writer.admit("ana", "player")
        writer.admit("sg2", "storyguide")
        read = RecordsRead({GIFTED_PIA.id: 1})

        # Refused while who_rolls is "app".
        assert_refused_unchanged(
            writer,
            path,
            RollPersonality(
                actor=Desk(),
                read=read,
                character_id=GIFTED_PIA.id,
                trait="Brave",
                ease_factor=6,
                entered=EnteredFaces(faces=(5,), mode="stress"),
            ),
            reason="invalid",
        )

        assert isinstance(
            writer.submit(
                SetWhoRolls(actor=Desk(), instead_of="app", who_rolls="allowed")
            ).result(10),
            Applied,
        )

        # Joined seats (player or storyguide) may not send entered faces or probe entered_roll_probe.
        for actor, viewer in ((Seat("ana"), ANA), (Seat("sg2"), SG2)):
            seat_cmd = RollPersonality(
                actor=actor,
                read=read,
                character_id=GIFTED_PIA.id,
                trait="Brave",
                ease_factor=6,
                entered=EnteredFaces(faces=(5,), mode="stress"),
            )
            assert_refused_unchanged(writer, path, seat_cmd, reason="not permitted")
            probe_cmd = replace(seat_cmd, entered=None)
            assert_refused_unchanged(
                writer,
                path,
                lambda probe_cmd=probe_cmd, viewer=viewer: entered_roll_probe(
                    probe_cmd, viewer, reader, catalog
                ),
                reason="not permitted",
            )

        # Wire decoder rejects entered_faces / entered as unknown fields.
        for field_name in (
            '"entered_faces":[5]',
            '"entered":{"faces":[5],"mode":"stress"}',
        ):
            with pytest.raises(WireProtocolError) as wire_err:
                decode_client_message(
                    (
                        '{"type":"roll_personality","request_id":"r1","character_id":"ch-pia",'
                        '"read":{"ch-pia":1},"trait":"Brave","ease_factor":6,'
                        f'"as_role":"player",{field_name}}}'
                    ).encode(),
                    max_bytes=4096,
                )
            assert wire_err.value.code == "malformed"

        # entered_roll_probe goes through ask(), writes nothing, catches bad faces
        # as Refused, and returns ONLY shown lines (ADR 0015): DESKTOP cannot read
        # sg2's hidden covenant, so the dry-run hides why The Gift doesn't affect Ben.
        before_counter = reader.change_counter
        cmd = RollPersonality(
            actor=Desk(),
            read=read,
            character_id=GIFTED_PIA.id,
            trait="Brave",
            ease_factor=6,
            with_whom=WithCharacter(OTHER_SG_MUNDANE.id),
        )
        probe = entered_roll_probe(cmd, DESKTOP, reader, catalog)
        assert isinstance(probe, EnteredRollProbe)
        assert probe.step((1,)) == DieNeed(kind="again")
        assert_refused_unchanged(
            writer,
            path,
            lambda: probe.step((10,)),
            reason="invalid",
        )
        assert_refused_unchanged(
            writer,
            path,
            lambda: entered_roll_probe(
                replace(cmd, read=RecordsRead({GIFTED_PIA.id: 99})),
                DESKTOP,
                reader,
                catalog,
            ),
            reason="stale",
        )
        preview = probe.step((5,))
        assert isinstance(preview, Roll)
        gift_labels = [line.label for line in preview.lines if "Gift" in line.label]
        assert gift_labels == ["Gift, doesn't affect them"]
        assert reader.change_counter == before_counter

        # Incomplete or extra faces are refused unchanged.
        plain_cmd = replace(cmd, with_whom=None)
        for bad_faces in ((1,), (5, 4)):
            assert_refused_unchanged(
                writer,
                path,
                replace(
                    plain_cmd, entered=EnteredFaces(faces=bad_faces, mode="stress")
                ),
                reason="invalid",
            )

        # Exact entered faces succeed and mark the die as entered.
        applied = writer.submit(
            replace(plain_cmd, entered=EnteredFaces(faces=(1, 4), mode="stress"))
        ).result(10)
        assert isinstance(applied, Applied)
        made = applied.rolls[0]
        assert made.die.entered is True
        assert made.die.faces == (1, 4) and made.total == 10

        # Concurrent stress_dice switch refuses entered mode mismatch as stale.
        assert isinstance(
            writer.submit(SwitchRule(actor=Desk(), key="stress_dice", on=False)).result(
                10
            ),
            Applied,
        )
        assert_refused_unchanged(
            writer,
            path,
            replace(
                plain_cmd,
                entered=EnteredFaces(faces=(0,), mode="stress"),
                cant_botch=True,
            ),
            reason="stale",
        )
        assert isinstance(
            writer.submit(SwitchRule(actor=Desk(), key="stress_dice", on=True)).result(
                10
            ),
            Applied,
        )

        # Under "every", desktop roll without entered is refused, while a
        # remote seat still rolls with host dice.
        assert isinstance(
            writer.submit(
                SetWhoRolls(actor=Desk(), instead_of="allowed", who_rolls="every")
            ).result(10),
            Applied,
        )
        assert_refused_unchanged(writer, path, plain_cmd, reason="invalid")
        seat_roll = writer.submit(replace(plain_cmd, actor=Seat("ana"))).result(10)
        assert (
            isinstance(seat_roll, Applied) and seat_roll.rolls[0].die.entered is False
        )

        # Stale character edit while window was open refuses the entered roll.
        stored = reader.get(Character, GIFTED_PIA.id)
        assert isinstance(
            writer.submit(
                Put(
                    actor=Desk(),
                    read=RecordsRead({GIFTED_PIA.id: stored.version}),
                    record=replace(
                        stored.record,
                        covenant_id=None,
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
            replace(plain_cmd, entered=EnteredFaces(faces=(5,), mode="stress")),
            reason="stale",
        )
