"""Confidence: its Score and Points, and spending them on a roll.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 29, 52
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, Falls, writer_on
from rules_kit import (
    CAST,
    FLAMMA,
    LOOK,
    MUNDANE,
    Tens,
    cited_line,
    dice_fixture,  # noqa: F401
    roll_made,
    tens_fixture,  # noqa: F401
    virtue_pack,
)

from armarius.catalog import (
    Catalog,
    load_catalog,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    AwardConfidence,
    CastSpell,
    Desk,
    RaiseConfidenceScore,
    RecordsRead,
    Refused,
    Result,
    RollAbility,
    RollEvent,
    SingleWriter,
    SpendConfidence,
)
from armarius.records import (
    Character,
    TakenEntry,
)
from armarius.rules import (
    Breakdown,
    Line,
    RuleContext,
    confidence_points,
    confidence_score,
)
from armarius.store import SagaReader, SagaStore, Transaction


def _spend(
    writer: SingleWriter, roll_id: str, *, points: int = 1, version: int = 1
) -> Result:
    asked = SpendConfidence(
        actor=Desk(),
        read=RecordsRead({"ch-flamma": version}),
        character_id="ch-flamma",
        roll_id=roll_id,
        points=points,
    )
    return writer.submit(asked).result(10)


#: Rolls whose die falls on a 0 that adds nothing and isn't a botch.
SAFE_CAST = replace(CAST, mode="stress", cant_botch=True)


SAFE_LOOK = replace(LOOK, cant_botch=True, ease_factor=3)


NOT_HELD = Refused("invalid", "That roll can no longer have Confidence spent on it.")


@pytest.mark.parametrize(
    ("asked", "total", "outcomes"),
    [
        (SAFE_CAST, 23, (None, None)),
        (SAFE_LOOK, 1, ((False, -2), (True, 1))),
    ],
)
def test_a_point_spent_adds_three_and_judges_the_roll_again(
    path: Path,
    tens: SingleWriter,
    dice: Tens,
    asked: CastSpell | RollAbility,
    total: int,
    outcomes: tuple[object, object],
) -> None:
    """DE p. 29: after the die is seen, on a 0 that isn't a botch. A spent
    point is gone for good, and only the latest roll can have one."""
    heard: list[RollEvent] = []
    tens.on_roll(heard.append)
    _, older = roll_made(tens, asked)
    made, latest = roll_made(tens, asked)
    thrown = dice.thrown
    assert _spend(tens, older) == NOT_HELD

    spent = _spend(tens, latest)

    assert isinstance(spent, Applied) and spent.event is not None
    assert spent.roll_ids == (latest,)
    (amended,) = spent.rolls
    assert (made.total, amended.total, dice.thrown) == (total, total + 3, thrown)
    assert (made.outcome, amended.outcome) == outcomes
    assert amended.lines == (
        *made.breakdown.lines,
        cited_line("confidence", "Confidence Points spent: 1", 3, 29),
    )
    assert [(e.id, e.roll) for e in heard[1:]] == [(latest, made), (latest, amended)]
    # Its reader saw the roll before the point went: a second send is stale.
    again = _spend(tens, latest)
    assert isinstance(again, Refused) and again.reason == "stale"
    tens.close()
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "ch-flamma").record.confidence_spent == 1
        assert saga.diary()[-1].words == "Flamma spent 1 Confidence Point on a roll."
    with writer_on(path, dice=dice) as reopened:
        assert _spend(reopened, latest, version=2) == NOT_HELD


BRAVE = {
    "id": "vf_brave",
    "name": "Brave",
    "modifiers": [
        {"total": "confidence_score", "amount": 1},
        {"total": "confidence_points", "amount": 2},
    ],
}


MEEK = {"id": "vf_meek", "name": "Meek", "facts": [{"name": "removes_confidence"}]}


PAST_SCORE = "A roll takes no more Confidence Points than the Confidence Score."


@pytest.mark.parametrize(
    ("asked", "season", "changed", "points", "words"),
    [
        (LOOK, False, {}, 1, "Confidence can't be spent on a roll that botched."),
        (
            SAFE_LOOK,
            True,
            {},
            1,
            "Confidence can't be spent on a whole season's roll.",
        ),
        (SAFE_LOOK, False, {}, 2, PAST_SCORE),
        (
            SAFE_LOOK,
            False,
            {"confidence_spent": 3},
            1,
            "Flamma hasn't that many Confidence Points left.",
        ),
        (SAFE_LOOK, False, {}, 0, "points must be a positive integer."),
        (SAFE_LOOK, False, {"type": "grog"}, 1, "Grogs have no Confidence."),
        (
            SAFE_LOOK,
            False,
            {"virtues_and_flaws": (TakenEntry(id="vf_meek"),)},
            1,
            "Meek: no Confidence.",
        ),
    ],
)
def test_confidence_that_cant_be_spent_is_refused_and_kept(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    asked: RollAbility,
    season: bool,
    changed: dict[str, Any],
    points: int,
    words: str,
) -> None:
    monkeypatch.setattr(RollAbility, "whole_season", season)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(FLAMMA, **changed))
        tx.write_diary("", "Added Flamma.")
    with writer_on(path, dice=Tens(), catalog=_house_rules(tmp_path)) as writer:
        _, roll_id = roll_made(writer, asked)

        assert _spend(writer, roll_id, points=points) == Refused("invalid", words)
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (1, 1)


def _house_rules(folder: Path) -> Catalog:
    pack = folder / "house"
    virtue_pack(pack, BRAVE, MEEK)
    return load_catalog(pack, base=load_definitive_edition())


def test_a_roll_takes_points_up_to_the_score_in_all(
    path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DE p. 29: with a Score of 2, one and then another or both at once, and
    no third. A 0 whose botch dice show no 0 takes them too."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(FLAMMA, virtues_and_flaws=(TakenEntry(id="vf_brave"),)))
        tx.write_diary("", "Added Flamma.")
    dice = Falls(0, 5, 5, 5, 5, 0, 5, 5, 5, 5)
    with writer_on(path, dice=dice, catalog=_house_rules(tmp_path)) as writer:
        made, roll_id = roll_made(writer, LOOK)
        assert (made.die.faces, made.die.botch_faces) == ((0,), (5, 5, 5, 5))
        real_write = SagaStore.write

        @contextmanager
        def failing_commit(self: SagaStore) -> Generator[Transaction]:
            with real_write(self) as tx:
                yield tx
                raise RuntimeError("commit failed")

        # Neither a refusal nor a failed save uses up any of what the roll takes.
        assert _spend(writer, roll_id, points=3) == Refused("invalid", PAST_SCORE)
        with monkeypatch.context() as patched:
            patched.setattr(SagaStore, "write", failing_commit)
            with pytest.raises(RuntimeError, match="commit failed"):
                _spend(writer, roll_id)
        first = _spend(writer, roll_id)
        second = _spend(writer, roll_id, version=2)
        assert isinstance(first, Applied) and isinstance(second, Applied)
        assert [r.total - made.total for r in (*first.rolls, *second.rolls)] == [3, 6]
        assert _spend(writer, roll_id, version=3) == Refused("invalid", PAST_SCORE)

        made, roll_id = roll_made(
            writer, replace(LOOK, read=RecordsRead({"ch-flamma": 3}))
        )
        both = _spend(writer, roll_id, points=2, version=3)
        assert isinstance(both, Applied)
        assert both.rolls[0].total - made.total == 6
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "ch-flamma").record.confidence_spent == 4
        assert (saga.change_counter, len(saga.diary())) == (4, 4)


def test_confidence_shows_each_part_of_its_score_and_points(tmp_path: Path) -> None:
    """DE p. 29 and p. 52: a Score of 1 and 3 Points, before what the
    character's entries change and what has happened since."""
    brave = _house_rules(tmp_path)

    def totals(**fields: Any) -> tuple[Breakdown, Breakdown]:
        who = Character(id="ch-c", name="Milo", **fields)
        context = RuleContext(saga=INFO, character=who, place=MUNDANE, catalog=brave)
        return confidence_score(context), confidence_points(context)

    def house(key: str, label: str, amount: int) -> Line:
        return cited_line(key, label, amount, 9, book="House Rules", verified=False)

    held = (TakenEntry(id="vf_brave"),)
    for kind in ("magus", "companion", "Mythic Companion"):
        assert [made.total for made in totals(type=kind)] == [1, 3]
    assert [made.total for made in totals(virtues_and_flaws=held)] == [2, 5]
    score, points = totals(
        virtues_and_flaws=held,
        confidence_gained=4,
        confidence_spent=2,
        confidence_raises=1,
    )
    assert (score.total, points.total) == (3, 7)
    assert score.lines == (
        cited_line("starting", "Starting Confidence Score", 1, 29),
        house("vf_brave", "Brave", 1),
        cited_line("raised", "Raised by story events", 1, 29),
    )
    assert points.lines == (
        cited_line("starting", "Starting Confidence Points", 3, 29),
        house("vf_brave", "Brave", 2),
        cited_line("gained", "Gained", 4, 29),
        cited_line("spent", "Spent", -2, 29),
    )
    # None at all, whatever else they hold or were given before.
    for fields, line in (
        ({"type": "grog"}, cited_line("grog", "Grogs have no Confidence", 0, 52)),
        (
            {"virtues_and_flaws": (*held, TakenEntry(id="vf_meek"))},
            house("vf_meek", "Meek: no Confidence", 0),
        ),
    ):
        for made in totals(**fields, confidence_gained=4):
            assert (made.lines, made.notes) == ((line,), (f"{line.label}.",))


@pytest.mark.parametrize(
    ("given", "note", "changed", "words"),
    [
        (
            {"points": 3, "difficult_task": 2},
            " ",
            {},
            (
                "An award has at most one point for a difficult task.",
                "Say which story event raised the Confidence Score.",
            ),
        ),
        (
            {"points": 3, "bonus": 2},
            "",
            {},
            (
                "An award has at most one bonus point.",
                "Say which story event raised the Confidence Score.",
            ),
        ),
        (
            {"points": 1, "difficult_task": 1, "bonus": 1},
            "x" * 501,
            {},
            (
                "An award's points include those for each reason.",
                "A story event is described in at most 500 characters.",
            ),
        ),
        (
            {"points": 1},
            "Gauntlet",
            {"type": "grog"},
            ("Grogs have no Confidence.",) * 2,
        ),
        (
            {"points": 1},
            "Gauntlet",
            {"virtues_and_flaws": (TakenEntry(id="vf_meek"),)},
            ("Meek: no Confidence.",) * 2,
        ),
    ],
)
def test_an_award_or_raise_the_book_doesnt_allow_is_refused(
    path: Path,
    tmp_path: Path,
    given: dict[str, int],
    note: str,
    changed: dict[str, Any],
    words: tuple[str, str],
) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(FLAMMA, **changed))
        tx.write_diary("", "Added Flamma.")
    with writer_on(path, dice=Tens(), catalog=_house_rules(tmp_path)) as writer:
        who: dict[str, Any] = {
            "actor": Desk(),
            "read": RecordsRead({"ch-flamma": 1}),
            "character_id": "ch-flamma",
        }
        award = writer.submit(AwardConfidence(**who, **given)).result(10)
        raised = writer.submit(RaiseConfidenceScore(**who, note=note)).result(10)

    assert (award, raised) == tuple(Refused("invalid", said) for said in words)
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (1, 1)
