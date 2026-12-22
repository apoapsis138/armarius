"""End-to-end thin rules slice at the Command seam (ADR 0002, ADR 0003, ADR 0049).

Books cited (verified against Definitive Edition and Errata):
- Virtues and Flaws repeats: Ars Magica Fifth Edition: Definitive Edition, p. 63
- Berserk: Ars Magica Fifth Edition: Definitive Edition, p. 72 (+2 Attack/Soak, -2 Defense while berserk)
- Tough: Ars Magica Fifth Edition: Definitive Edition, p. 113 (+3 Soak)
- Soak Total: Ars Magica Fifth Edition: Definitive Edition, p. 394
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    CatalogEntry,
    Citation,
    Modifier,
    load_definitive_edition,
)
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
            TakenEntry(id="vf_from_unloaded_book"),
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
    """DE p. 63 (repeatability) and DE p. 410 (aura range 1..10): invalid
    inputs fail construction and store validation leaving no trace, while
    repeatability follows the catalog entry's `repeatable` flag."""
    with pytest.raises(ValueError, match="plain id"):
        TakenEntry(id="")
    with pytest.raises(ValueError, match="plain id"):
        TakenEntry(id="Bad Id!")
    with pytest.raises(ValueError, match="armor_protection"):
        Character(id="ch-bad", name="Bad", armor_protection=-1)
    with pytest.raises(ValueError, match="duplicate"):
        Character(
            id="ch-dup-state",
            name="DupState",
            states=("berserk", "berserk"),
        )
    with pytest.raises(ValueError, match="between 1 and 10"):
        Place(realm="magic", aura=11)
    with pytest.raises(ValueError, match="aura 0"):
        Place(realm="mundane", aura=1)
    with pytest.raises(ValueError, match="positive integer"):
        Citation(book=DE_BOOK, page=0)
    with pytest.raises(ValueError, match="integer"):
        Citation(book=DE_BOOK, page=cast(Any, 1.5))
    with pytest.raises(ValueError, match="integer"):
        Place(realm="magic", aura=cast(Any, 1.5))
    with pytest.raises(ValueError, match="integer"):
        Line(
            source_id="stamina",
            label="Stamina",
            amount=cast(Any, 1.5),
            citation=Citation(book=DE_BOOK, page=394),
        )
    with pytest.raises(ValueError, match="integer"):
        Character(id="ch-float", name="Float", stamina=cast(Any, 1.5))

    context = RuleContext(
        saga=INFO,
        character=Character(id="ch-hash", name="Hashable"),
        place=MUNDANE,
        catalog=load_definitive_edition(),
    )
    assert isinstance(hash(context), int)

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

    # DE p. 63: non-repeatable entries count at most once even if repeated;
    # repeatable entries count per occurrence.
    catalog = load_definitive_edition()
    doubled_non_repeatable = Character(
        id="ch-dup-vf",
        name="Doubled",
        stamina=0,
        virtues_and_flaws=(TakenEntry(id="vf_tough"), TakenEntry(id="vf_tough")),
    )
    applied = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-dup-vf": 0}),
            record=doubled_non_repeatable,
            words="Added Doubled.",
        )
    ).result(timeout=10)
    assert isinstance(applied, Applied)
    with SagaReader.open(path) as saga:
        info = saga.info()
        reopened = saga.get(Character, "ch-dup-vf").record
    assert reopened.virtues_and_flaws == doubled_non_repeatable.virtues_and_flaws
    once_breakdown = soak_total(
        RuleContext(saga=info, character=reopened, place=MUNDANE, catalog=catalog)
    )
    assert once_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            Line(
                source_id="stamina",
                label="Stamina",
                amount=0,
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
    repeatable_catalog = Catalog(
        {
            "vf_stack": CatalogEntry(
                id="vf_stack",
                kind="virtue",
                name="Stacking",
                size="minor",
                category="general",
                citation=Citation(book=DE_BOOK, page=63),
                verified=True,
                repeatable=True,
                modifiers=(Modifier(total="soak", amount=1),),
            )
        }
    )
    stacked_char = Character(
        id="ch-stack",
        name="Stacked",
        stamina=0,
        virtues_and_flaws=(TakenEntry(id="vf_stack"), TakenEntry(id="vf_stack")),
    )
    stacked_breakdown = soak_total(
        RuleContext(
            saga=info,
            character=stacked_char,
            place=MUNDANE,
            catalog=repeatable_catalog,
        )
    )
    assert stacked_breakdown.total == 2
    assert [line.source_id for line in stacked_breakdown.lines] == [
        "stamina",
        "vf_stack",
        "vf_stack",
    ]


def test_conditional_virtue_appears_when_met_and_vanishes_when_failed(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 72 (Berserk: +2 Attack and Soak, -2 Defense while berserk) and
    DE p. 113 (Tough: +3 Soak): condition toggles Berserk's Soak line on/off
    across save/reopen, while Tough stays and non-Soak modifiers stay out."""
    catalog = load_definitive_edition()
    warrior = Character(
        id="ch-warrior",
        name="Ulf",
        stamina=1,
        armor_protection=3,
        virtues_and_flaws=(TakenEntry(id="vf_tough"), TakenEntry(id="vf_berserk")),
        states=(),
    )
    calm_bystander = Character(
        id="ch-bystander",
        name="Hilda",
        stamina=1,
        armor_protection=3,
        virtues_and_flaws=(TakenEntry(id="vf_tough"),),
        states=("berserk",),
    )

    for character in (warrior, calm_bystander):
        res = writer.submit(
            Put(
                actor=Desk(),
                read=RecordsRead({character.id: 0}),
                record=character,
                words=f"Added {character.name}.",
            )
        ).result(timeout=10)
        assert isinstance(res, Applied)

    # Off-case 1: warrior has Berserk Virtue, but is not berserk -> only Tough counts.
    # Off-case 2: bystander is in berserk state without Berserk Virtue -> no Berserk bonus.
    with SagaReader.open(path) as saga:
        info = saga.info()
        w_v1 = saga.get(Character, "ch-warrior")
        b_v1 = saga.get(Character, "ch-bystander")

    calm_breakdown = soak_total(
        RuleContext(saga=info, character=w_v1.record, place=MUNDANE, catalog=catalog)
    )
    assert calm_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            Line(
                source_id="stamina",
                label="Stamina",
                amount=1,
                citation=Citation(book=DE_BOOK, page=394),
            ),
            Line(
                source_id="armor_protection",
                label="Armor Protection",
                amount=3,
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
    assert calm_breakdown.total == 7

    bystander_breakdown = soak_total(
        RuleContext(saga=info, character=b_v1.record, place=MUNDANE, catalog=catalog)
    )
    assert bystander_breakdown.total == 7

    # Meet condition: enter berserk state, save via Put, reopen.
    enraged = Character(
        id="ch-warrior",
        name="Ulf",
        stamina=1,
        armor_protection=3,
        virtues_and_flaws=w_v1.record.virtues_and_flaws,
        states=("berserk",),
    )
    res_on = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-warrior": w_v1.version}),
            record=enraged,
            words="Ulf went berserk.",
        )
    ).result(timeout=10)
    assert isinstance(res_on, Applied)

    with SagaReader.open(path) as saga:
        info = saga.info()
        w_v2 = saga.get(Character, "ch-warrior")

    berserk_breakdown = soak_total(
        RuleContext(saga=info, character=w_v2.record, place=MUNDANE, catalog=catalog)
    )
    assert berserk_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            Line(
                source_id="stamina",
                label="Stamina",
                amount=1,
                citation=Citation(book=DE_BOOK, page=394),
            ),
            Line(
                source_id="armor_protection",
                label="Armor Protection",
                amount=3,
                citation=Citation(book=DE_BOOK, page=394),
            ),
            Line(
                source_id="vf_tough",
                label="Tough",
                amount=3,
                citation=Citation(book=DE_BOOK, page=113),
            ),
            Line(
                source_id="vf_berserk",
                label="Berserk",
                amount=2,
                citation=Citation(book=DE_BOOK, page=72),
            ),
        ),
    )
    assert berserk_breakdown.total == 9

    # Fail condition again (two-step reversal): calm down, save via Put, reopen.
    calmed = Character(
        id="ch-warrior",
        name="Ulf",
        stamina=1,
        armor_protection=3,
        virtues_and_flaws=w_v2.record.virtues_and_flaws,
        states=(),
    )
    res_off = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-warrior": w_v2.version}),
            record=calmed,
            words="Ulf calmed down.",
        )
    ).result(timeout=10)
    assert isinstance(res_off, Applied)

    with SagaReader.open(path) as saga:
        info = saga.info()
        w_v3 = saga.get(Character, "ch-warrior")

    after_calm = soak_total(
        RuleContext(saga=info, character=w_v3.record, place=MUNDANE, catalog=catalog)
    )
    assert after_calm == calm_breakdown
    assert after_calm.total == 7
