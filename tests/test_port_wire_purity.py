"""Wire-purity and JSON round-trip tests for port page views and form questions."""

from __future__ import annotations

import json
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on

from armarius.catalog import Catalog, load_definitive_edition
from armarius.commands import Applied, Desk, RecordsRead, SetPortrait
from armarius.port import (
    Answer,
    Asked,
    Entry,
    FormRequest,
    Question,
    SectionView,
    SeenContext,
    character_sheet,
    character_worksheet,
    saga_content_view,
    saga_view,
)
from armarius.port.biography import AgeForm, BiographyForm
from armarius.port.houses import EditHouseForm
from armarius.port.in_play import GainOrLoseForm
from armarius.port.new_character import NewCharacterForm
from armarius.port.taking import AddVirtuesForm, EditVirtueForm
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Chosen,
    Covenant,
    CreationSpend,
    TakenEntry,
)
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaReads

CATALOG = load_definitive_edition()
KNOWN = Covenant(id="cov-1", name="Durenmar", known=True)
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    type="magus",
    known=True,
    play_state="In Play",
    year_of_birth=1195,
    intelligence=2,
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    abilities=(AbilityXp(id="ab_awareness", xp=30, specialty="searching"),),
    spells=(TakenEntry(id="spell_pilum_of_fire"),),
    virtues_and_flaws=(TakenEntry(id="vf_tough"),),
)


def _to_wire(value: Any, path: str = "root") -> Any:
    """Encode a pure frozen view/form graph to JSON-safe wire primitives,
    failing on callables, live handles, bytes, mutable sets, or non-string dict keys."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if callable(value):
        raise AssertionError(f"{path}: callable {value!r}")
    if isinstance(value, (Catalog, SagaReads, SeenContext)):
        raise AssertionError(f"{path}: live {type(value).__name__}")
    if is_dataclass(value) and not isinstance(value, type):
        return {
            "__type__": type(value).__qualname__,
            **{
                f.name: _to_wire(getattr(value, f.name), f"{path}.{f.name}")
                for f in fields(value)
            },
        }
    if isinstance(value, tuple):
        return {"__tuple__": [_to_wire(v, f"{path}[{i}]") for i, v in enumerate(value)]}
    if isinstance(value, frozenset):
        items = [_to_wire(v, f"{path}<{i}>") for i, v in enumerate(value)]
        return {
            "__frozenset__": sorted(items, key=lambda x: json.dumps(x, sort_keys=True))
        }
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise AssertionError(f"{path}: non-string key {k!r}")
            out[k] = _to_wire(v, f"{path}[{k!r}]")
        return out
    raise AssertionError(f"{path}: non-JSON-serializable {type(value).__name__}")


def _assert_json_roundtrip(value: object, name: str) -> None:
    encoded = _to_wire(value, name)
    raw = json.dumps(encoded, sort_keys=True, allow_nan=False)
    assert json.loads(raw) == encoded, name


def test_page_views_hold_only_pure_serializable_data(tmp_path: Path) -> None:
    """Every page view (`WorksheetView`, `SheetView`, `SagaView`,
    `SagaContentView`) round-trips cleanly through JSON/wire encoding with zero
    callables, `Catalog`, or `SagaReads` references."""
    creating = replace(
        FLAMMA,
        id="ch-creating",
        name="Creating",
        play_state="In Creation",
        creation_ledger=(
            CreationSpend(budget="stage_later_life", target="ab_awareness", amount=5),
        ),
    )
    path = new_saga(tmp_path, KNOWN, FLAMMA, creating)
    # Give `creating` a kept portrait so `PortraitEdits.another` is populated too.
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    with writer_on(path) as writer:
        result = writer.submit(
            SetPortrait(
                actor=Desk(),
                read=RecordsRead({creating.id: 1}),
                character_id=creating.id,
                picture=png,
            )
        ).result(timeout=10)
        assert isinstance(result, Applied)
    with SagaReader.open(path) as reader:
        views = {
            "SagaView": saga_view(reader, DESKTOP, CATALOG),
            "SagaContentView": saga_content_view(reader, DESKTOP, CATALOG),
            "SheetView(In Play)": character_sheet(reader, DESKTOP, FLAMMA.id, CATALOG),
            "SheetView(In Creation)": character_sheet(
                reader, DESKTOP, creating.id, CATALOG
            ),
            "WorksheetView": character_worksheet(reader, DESKTOP, creating.id, CATALOG),
        }
    for name, view in views.items():
        assert view is not None, name
        _assert_json_roundtrip(view, name)


def test_asked_and_questions_hold_no_callables(tmp_path: Path) -> None:
    """`Asked` and every `Question` round-trip through JSON/wire encoding, and
    a `several` question without a `tick` builder is rejected."""
    block = TakenEntry(
        id="vf_ability_block",
        copy_id="c-block",
        choices=(
            Chosen(blank="abilities", value="named"),
            Chosen(blank="name of the group", value="Street"),
            Chosen(blank="abilities in it", value="ab_guile"),
        ),
    )
    creating = replace(
        FLAMMA,
        id="ch-creating",
        name="Creating",
        play_state="In Creation",
        virtues_and_flaws=(block,),
    )
    path = new_saga(tmp_path, KNOWN, FLAMMA, creating)
    with SagaReader.open(path) as reader:
        forms = {
            "AddVirtuesForm": AddVirtuesForm(
                character_id=creating.id, kind="virtue", play_state="In Creation"
            ).request(reader, DESKTOP, CATALOG),
            "EditVirtueForm": EditVirtueForm(
                character_id=creating.id, copy_id="c-block"
            ).request(reader, DESKTOP, CATALOG),
            "BiographyForm": BiographyForm(character_id=creating.id).request(
                reader, DESKTOP, CATALOG
            ),
            "AgeForm": AgeForm(character_id=creating.id).request(
                reader, DESKTOP, CATALOG
            ),
            "NewCharacterForm": NewCharacterForm().request(reader, DESKTOP, CATALOG),
            "EditHouseForm": EditHouseForm(character_id=creating.id).request(
                reader, DESKTOP, CATALOG
            ),
            "GainOrLoseForm": GainOrLoseForm(character_id=FLAMMA.id).request(
                reader, DESKTOP, CATALOG
            ),
        }
    for name, form in forms.items():
        assert form is not None, name
        _assert_json_roundtrip(form.asked(), f"{name}.asked")

    listing = SectionView(
        key="items",
        title="Items",
        columns=("Item",),
        entries=(Entry(key="a", cells=("A",)),),
    )
    missing_tick = FormRequest[dict[str, Answer]](
        title="Missing Tick",
        asks=lambda _: Asked(
            questions=(
                Question(
                    key="k", label="Items", kind="several", now=(), listing=listing
                ),
            )
        ),
        build=dict,
    )
    with pytest.raises(ValueError, match="nothing to tick"):
        missing_tick.asked()

    add_virtues = forms["AddVirtuesForm"]
    assert add_virtues is not None
    sub = add_virtues.tick_request({}, "entries", "vf_puissant_ability", ())
    _assert_json_roundtrip(sub.asked(), "AddVirtuesForm.tick.asked")
    edit_block = forms["EditVirtueForm"]
    assert edit_block is not None
    craft = edit_block.tick_request(
        {"abilities": "named"}, "abilities in it", "ab_craft", ()
    )
    _assert_json_roundtrip(craft.asked(), "EditVirtueForm.tick.asked")
