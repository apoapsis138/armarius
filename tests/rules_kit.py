"""What the rules tests share: Flamma, the rolls asked of them, dice that always
fall on the 0 and the Commands more than one file sends. A file imports a
fixture by its `_fixture` name, with every fixture it takes."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import INFO, MAY_CAST, made_up_pack, taken_as, writer_on

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    Citation,
)
from armarius.commands import (
    Applied,
    CastSpell,
    Create,
    Desk,
    Put,
    RecordsRead,
    Result,
    RollAbility,
    RollPersonality,
    SingleWriter,
    SwitchRule,
)
from armarius.records import (
    ArtXp,
    Character,
    TakenEntry,
    Wound,
    WoundLevel,
)
from armarius.rules import (
    ActingAura,
    Line,
    Roll,
    RuleKey,
)
from armarius.store import SagaStore

MUNDANE = ActingAura(realm="mundane", rating=0)


def wound(level: WoundLevel, wound_id: str = "w-1") -> Wound:
    """An injury taken on the day a test's saga begins."""
    return Wound(
        id=wound_id,
        level=level,
        cause="injury",
        day_taken=INFO.date,
        interval_from=INFO.date,
    )


def seed(path: Path, *records: Character) -> None:
    """Keep records no edit could make, before the writer opens the saga."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        for record in records:
            tx.put(record)


def cited_line(
    source_id: str,
    label: str,
    amount: int,
    page: int,
    *,
    book: str = DE_BOOK,
    verified: bool = True,
) -> Line:
    return Line(
        source_id=source_id,
        label=label,
        amount=amount,
        citation=Citation(book=book, page=page, verified=verified),
    )


def create_record(writer: SingleWriter, record: Character, words: str) -> str:
    result = writer.submit(
        Create(actor=Desk(), record=replace(record, id=""), words=words)
    ).result(timeout=10)
    assert isinstance(result, Applied)
    assert result.created_id is not None
    return result.created_id


def put_record(
    writer: SingleWriter,
    record: Character,
    read_version: int,
    words: str,
) -> None:
    result = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({record.id: read_version}),
            record=record,
            words=words,
        )
    ).result(timeout=10)
    assert isinstance(result, Applied)


def virtue_pack(folder: Path, *entries: dict[str, Any]) -> Catalog:
    """A pack of Virtues loaded as anyone's is."""
    virtue = {
        "kind": "virtue",
        "size": "minor",
        "category": "general",
    }
    return made_up_pack(folder, *({**virtue, **entry} for entry in entries))


def switch_rule(writer: SingleWriter, key: str, *, on: bool) -> Result:
    asked = SwitchRule(actor=Desk(), key=cast("RuleKey", key), on=on)
    return writer.submit(asked).result(timeout=10)


#: Creo 5, Ignem 10, Stamina 1 and a focus on fire, for Pilum of Fire (CrIg).
#: The catalog has no such spell as her second, and her third is a Virtue.
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    spells=(
        TakenEntry(id="spell_pilum_of_fire"),
        TakenEntry(id="spell_from_a_pack"),
        TakenEntry(id="vf_tough"),
    ),
    virtues_and_flaws=(taken_as("vf_major_magical_focus", "fire"), *MAY_CAST),
)


class Tens:
    """Dice that always fall on the 0."""

    entered = False
    thrown = 0

    def asking(self, need: object) -> None:
        pass

    def face(self, sides: int) -> int:
        self.thrown += 1
        return sides


@pytest.fixture(name="dice")
def dice_fixture() -> Tens:
    return Tens()


@pytest.fixture(name="tens")
def tens_fixture(path: Path, dice: Tens) -> Iterator[SingleWriter]:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(FLAMMA)
        tx.write_diary("", "Added Flamma.")
    with writer_on(path, dice=dice) as single:
        yield single


#: Flamma casts Pilum of Fire in a Faerie aura of 5: a Casting Score of 23.
CAST = CastSpell(
    actor=Desk(),
    read=RecordsRead({"ch-flamma": 1}),
    character_id="ch-flamma",
    spell_id="spell_pilum_of_fire",
    place=ActingAura(realm="faerie", rating=5),
    mode="simple",
    botch_adjustment=1,
    within_focus=True,
)


#: Flamma uses Awareness, which she has no experience of, in the same aura.
LOOK = RollAbility(
    actor=Desk(),
    read=RecordsRead({"ch-flamma": 1}),
    character_id="ch-flamma",
    place=ActingAura(realm="faerie", rating=5),
    mode="stress",
    ability_id="ab_awareness",
    characteristic="stamina",
    specialty=False,
    ease_factor=0,
)


def roll_made(
    writer: SingleWriter, asked: CastSpell | RollAbility | RollPersonality
) -> tuple[Roll, str]:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied)
    return result.rolls[0], result.roll_ids[0]
