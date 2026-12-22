"""End-to-end thin rules slice at the Command seam (ADR 0002, ADR 0003, ADR 0049).

Books cited (verified against Definitive Edition and Errata):
- Virtues and Flaws repeats: Ars Magica Fifth Edition: Definitive Edition, p. 63
- Soak Total: Ars Magica Fifth Edition: Definitive Edition, p. 394
- Tough: Ars Magica Fifth Edition: Definitive Edition, p. 113 (+3 Soak)
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from armarius.catalog import DE_BOOK, Citation, load_definitive_edition
from armarius.commands import Applied, Desk, Put, RecordsRead, Refused, SingleWriter
from armarius.records import Character, SagaInfo, TakenEntry
from armarius.rules import Breakdown, Line, Place, RuleContext, soak_total
from armarius.rules.dice import SeededDice
from armarius.store import SagaReader, SagaStore

INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")
MUNDANE = Place(realm="mundane", aura=0)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    saga = tmp_path / "Durenmar.armarius"
    SagaStore.create(saga, INFO).close()
    return saga


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    single = SingleWriter(path, dice=SeededDice(1220))
    yield single
    single.close()


def test_flat_virtue_changes_soak_breakdown_and_survives_save_reopen(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 394 (Stamina + Armor Protection) and DE p. 113 (Tough: +3 Soak)."""
    catalog = load_definitive_edition()
    plain = Character(
        id="ch-plain",
        name="Aldric",
        stamina=-1,
        armor_protection=4,
    )
    tough = Character(
        id="ch-tough",
        name="Bram",
        stamina=2,
        armor_protection=5,
        virtues_and_flaws=(TakenEntry(id="vf_tough"),),
    )

    for character in (plain, tough):
        result = writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({character.id: 0}),
                record=character,
                words=f"Added {character.name}.",
            )
        ).result(timeout=10)
        assert isinstance(result, Applied)

    with SagaReader.open(path) as saga:
        info = saga.info()
        plain_loaded = saga.get(Character, "ch-plain").record
        tough_loaded = saga.get(Character, "ch-tough").record

    # Off-case: character without Tough gets Stamina (-1) + Armor (4) = 3.
    plain_breakdown = soak_total(
        RuleContext(saga=info, character=plain_loaded, place=MUNDANE, catalog=catalog)
    )
    assert plain_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            Line(
                source_id="stamina",
                label="Stamina",
                amount=-1,
                citation=Citation(book=DE_BOOK, page=394),
            ),
            Line(
                source_id="armor_protection",
                label="Armor Protection",
                amount=4,
                citation=Citation(book=DE_BOOK, page=394),
            ),
        ),
    )
    assert plain_breakdown.total == 3

    # On-case: Tough adds +3 to Stamina (2) + Armor (5) = 10.
    tough_breakdown = soak_total(
        RuleContext(saga=info, character=tough_loaded, place=MUNDANE, catalog=catalog)
    )
    assert tough_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            Line(
                source_id="stamina",
                label="Stamina",
                amount=2,
                citation=Citation(book=DE_BOOK, page=394),
            ),
            Line(
                source_id="armor_protection",
                label="Armor Protection",
                amount=5,
                citation=Citation(book=DE_BOOK, page=394),
            ),
            Line(
                source_id="vf_tough",
                label="Tough",
                amount=3,
                citation=Citation(book=DE_BOOK, page=113),
            ),
        ),
    )
    assert tough_breakdown.total == 10


def test_unknown_catalog_entry_is_kept_across_save_and_shown_as_unknown(
    path: Path, writer: SingleWriter
) -> None:
    """A saved entry id missing from the catalog is kept on the record and
    surfaced in `Breakdown.unknown`, while known entries beside it still count."""
    catalog = load_definitive_edition()
    character = Character(
        id="ch-unknown",
        name="Corvus",
        stamina=1,
        virtues_and_flaws=(
            TakenEntry(id="vf_from_unloaded_book"),
            TakenEntry(id="vf_tough"),
        ),
    )

    result = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-unknown": 0}),
            record=character,
            words="Added Corvus.",
        )
    ).result(timeout=10)
    assert isinstance(result, Applied)

    with SagaReader.open(path) as saga:
        info = saga.info()
        reopened = saga.get(Character, "ch-unknown").record

    assert reopened.virtues_and_flaws == character.virtues_and_flaws
    breakdown = soak_total(
        RuleContext(saga=info, character=reopened, place=MUNDANE, catalog=catalog)
    )
    assert breakdown == Breakdown(
        total_kind="soak",
        lines=(
            Line(
                source_id="stamina",
                label="Stamina",
                amount=1,
                citation=Citation(book=DE_BOOK, page=394),
            ),
            Line(
                source_id="vf_tough",
                label="Tough",
                amount=3,
                citation=Citation(book=DE_BOOK, page=113),
            ),
        ),
        unknown=("vf_from_unloaded_book",),
    )
    assert breakdown.total == 4


def test_invalid_entries_duplicates_and_bad_place_are_refused_cleanly(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 63 (no duplicate entries) and DE p. 410 (aura range 1..10):
    invalid inputs fail construction and store validation, leaving no trace."""
    with pytest.raises(ValueError, match="plain entry id"):
        TakenEntry(id="")
    with pytest.raises(ValueError, match="plain entry id"):
        TakenEntry(id="Bad Id!")
    with pytest.raises(ValueError, match="armor_protection"):
        Character(id="ch-bad", name="Bad", armor_protection=-1)
    with pytest.raises(ValueError, match="duplicate"):
        Character(
            id="ch-dup",
            name="Dup",
            virtues_and_flaws=(
                TakenEntry(id="vf_tough"),
                TakenEntry(id="vf_tough"),
            ),
        )
    with pytest.raises(ValueError, match="between 1 and 10"):
        Place(realm="magic", aura=11)
    with pytest.raises(ValueError, match="aura 0"):
        Place(realm="mundane", aura=1)
    with pytest.raises(ValueError, match="positive integer"):
        Citation(book=DE_BOOK, page=0)

    # A damaged instance bypassing __init__ is still refused at the store door,
    # leaving change_counter, records and diary untouched.
    bad_entry = object.__new__(TakenEntry)
    object.__setattr__(bad_entry, "id", "INVALID")
    bad_char = Character(
        id="ch-refused", name="Refused", virtues_and_flaws=(bad_entry,)
    )
    refused = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-refused": 0}),
            record=bad_char,
            words="Should fail.",
        )
    ).result(timeout=10)
    assert isinstance(refused, Refused)
    assert refused.reason == "invalid"
    with SagaReader.open(path) as saga:
        assert saga.change_counter == 0
        assert saga.look_up("ch-refused") is None
        assert saga.diary() == []
