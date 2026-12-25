"""What age and Size change on a character's Characteristics.

Books cited, both in Ars Magica Fifth Edition: Definitive Edition:
- Size: p. 26
- Child Characters: p. 44
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import INFO
from rules_kit import MUNDANE, cited_line, create_record, put_record, virtue_pack

from armarius.catalog import (
    load_definitive_edition,
)
from armarius.commands import (
    SingleWriter,
)
from armarius.records import (
    CHARACTERISTICS,
    Character,
    TakenEntry,
)
from armarius.rules import (
    Breakdown,
    Line,
    RuleContext,
    age,
    characteristic_total,
    size_total,
    soak_total,
)
from armarius.store import SagaReader

UNKNOWN_AGE = "Age unknown, so no child modifier is counted."


@pytest.mark.parametrize(
    ("born", "years", "characteristic", "size", "notes"),
    [
        (1214, 6, -4, -2, ()),
        (1213, 7, -4, -2, ()),
        (1212, 8, -3, -2, ()),
        (1211, 9, -3, -2, ()),
        (1210, 10, -2, -2, ()),
        (1209, 11, -2, -2, ()),
        (1208, 12, -1, -1, ()),
        (1207, 13, -1, -1, ()),
        (1206, 14, None, None, ()),
        (1150, 70, None, None, ()),
        (1215, 5, None, None, ("Aged 5, and the child modifiers start at 6.",)),
        (1220, 0, None, None, ("Aged 0, and the child modifiers start at 6.",)),
        (1221, None, None, None, (UNKNOWN_AGE,)),
        (None, None, None, None, (UNKNOWN_AGE,)),
    ],
)
def test_a_childs_age_lowers_every_characteristic_and_size(
    path: Path,
    writer: SingleWriter,
    born: int | None,
    years: int | None,
    characteristic: int | None,
    size: int | None,
    notes: tuple[str, ...],
) -> None:
    """The table on DE p. 44, by the age the character reaches in 1220. A
    larger total takes the child's line with the Characteristic."""
    child_id = create_record(
        writer, Character(id="", name="Pia", stamina=2), "Added Pia."
    )
    pia = Character(id=child_id, name="Pia", stamina=2, year_of_birth=born)
    if born is not None:
        put_record(writer, pia, 1, "Pia's birth was set.")
    with SagaReader.open(path) as saga:
        saved, info = saga.get(Character, child_id).record, saga.info()
    context = RuleContext(
        saga=info, character=saved, place=MUNDANE, catalog=load_definitive_edition()
    )

    def child(amount: int | None) -> tuple[Line, ...]:
        if amount is None:
            return ()
        return (cited_line("age", f"Child aged {years}", amount, 44),)

    assert (saved, age(context)) == (pia, years)
    for name in CHARACTERISTICS:
        score = cited_line(name, name.capitalize(), 2 if name == "stamina" else 0, 27)
        assert characteristic_total(context, name) == Breakdown(
            total_kind="characteristic",
            lines=(score, *child(characteristic)),
            notes=notes,
        )
    assert size_total(context) == Breakdown(
        total_kind="size",
        lines=(cited_line("size", "Size", 0, 26), *child(size)),
        notes=notes,
    )
    assert soak_total(context).lines == (
        cited_line("stamina", "Stamina", 2, 394),
        *child(characteristic),
    )


@pytest.mark.parametrize(
    ("held", "total"),
    [
        (("vf_tall",), 1),
        (("vf_short",), -1),
        # Past the +2 the book says humans reach, and not held back to it.
        (("vf_tall", "vf_giant"), 3),
    ],
)
def test_size_adds_a_line_for_each_entry_that_changes_it(
    tmp_path: Path, held: tuple[str, ...], total: int
) -> None:
    amounts = {"vf_tall": 1, "vf_short": -1, "vf_giant": 2}
    catalog = virtue_pack(
        tmp_path,
        *(
            {"id": key, "name": key, "modifiers": [{"total": "size", "amount": amount}]}
            for key, amount in amounts.items()
        ),
    )
    who = Character(
        id="ch-size",
        name="Milo",
        year_of_birth=1190,
        virtues_and_flaws=tuple(TakenEntry(id=key) for key in held),
    )
    made = size_total(
        RuleContext(saga=INFO, character=who, place=MUNDANE, catalog=catalog)
    )
    assert made.total == total
    assert made.lines == (
        cited_line("size", "Size", 0, 26),
        *(
            cited_line(key, key, amounts[key], 9, book="House Rules", verified=False)
            for key in held
        ),
    )
