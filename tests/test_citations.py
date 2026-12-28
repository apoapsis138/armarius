"""How citations and optional pages read across catalog, rules, store and sheet."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import new_saga, writer_on

from armarius.catalog import (
    DE_BOOK,
    Citation,
    EntryRef,
    load_definitive_edition,
    saga_catalog,
)
from armarius.commands import (
    Applied,
    ChooseHouse,
    ChooseMythicKind,
    Desk,
    Put,
    RecordsRead,
    TakeVirtueOrFlaw,
)
from armarius.gui.widgets.inspector import summary_markup
from armarius.port import Summary, character_sheet
from armarius.records import (
    Character,
    Grant,
    SagaSource,
    SourceEntry,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    check_house,
    check_mythic_kind,
)
from armarius.rules.grants import check_gifts
from armarius.rules.virtue_points import virtue_points
from armarius.seats import DESKTOP
from armarius.store import SagaReader


@pytest.mark.parametrize(
    ("book", "page", "shown"),
    [
        (DE_BOOK, 123, "DE p. 123"),
        ("Houses of Hermes: True Lineages", 123, "HoH:TL p. 123"),
        ("The Icelandic Wars", 123, "The Icelandic Wars, p. 123"),
        ("My House Rules", 123, "My House Rules, p. 123"),
        (DE_BOOK, None, "DE"),
        ("Houses of Hermes: True Lineages", None, "HoH:TL"),
        ("The Icelandic Wars", None, "The Icelandic Wars"),
        ("My House Rules", None, "My House Rules"),
    ],
)
def test_a_citation_reads_the_books_code_or_its_full_title(
    book: str, page: int | None, shown: str
) -> None:
    citation = Citation(book=book, page=page, verified=page is not None)
    assert citation.printed == shown
    markup = summary_markup(Summary(title="An entry"), citation=citation)
    assert f"[i]{shown}[/i]" in markup


def _unpaged_source() -> SagaSource:
    def raw_entry(entry: dict[str, Any]) -> SourceEntry:
        text = json.dumps(entry)
        return SourceEntry(id=entry["id"], entry=text, delivered=text)

    return SagaSource(
        id="src-hr",
        abbreviation="HR",
        title="House Rules",
        prefix="hr",
        in_play=True,
        entries=(
            raw_entry(
                {
                    "id": "hr:ab_lore",
                    "kind": "ability",
                    "name": "Table Lore",
                    "type": "general",
                    "needs_experience": False,
                    "book": "House Rules",
                    "verified": False,
                }
            ),
            raw_entry(
                {
                    "id": "hr:vf_gift",
                    "kind": "virtue",
                    "name": "Table Gift",
                    "size": "minor",
                    "category": "general",
                    "book": "House Rules",
                    "verified": False,
                }
            ),
            raw_entry(
                {
                    "id": "hr:vf_patron",
                    "kind": "virtue",
                    "name": "Table Patron",
                    "size": "minor",
                    "category": "general",
                    "grants": {
                        "entries": [{"id": "hr:vf_gift"}],
                        "abilities": [{"id": "hr:ab_lore"}],
                    },
                    "book": "House Rules",
                    "verified": False,
                }
            ),
            raw_entry(
                {
                    "id": "hr:house_custom",
                    "kind": "house",
                    "name": "Custom",
                    "grants": {
                        "entries": [{"id": "vf_tough"}],
                        "abilities": [{"id": "hr:ab_lore"}],
                    },
                    "warping": {"points": 1, "condition": "Always."},
                    "book": "House Rules",
                    "verified": False,
                }
            ),
            raw_entry(
                {
                    "id": "hr:kind_custom",
                    "kind": "mythic_companion_kind",
                    "name": "Custom Folk",
                    "type_virtue": "hr:vf_gift",
                    "free": {"entries": [{"id": "hr:vf_gift"}]},
                    "book": "House Rules",
                    "verified": False,
                }
            ),
        ),
    )


def _assert_unpaged_rules_and_sheet(saga_path: Path, catalog: Any) -> None:
    with SagaReader.open(saga_path) as saga:
        saved_magus = saga.get(Character, "ch-magus").record
        saved_mythic = saga.get(Character, "ch-mythic").record
        info = saga.info()
        sheet = character_sheet(saga, DESKTOP, "ch-magus", catalog)

    magus_ctx = RuleContext(
        saga=info, character=saved_magus, place=NO_AURA, catalog=catalog
    )
    mythic_ctx = RuleContext(
        saga=info, character=saved_mythic, place=NO_AURA, catalog=catalog
    )
    house_check = check_house(magus_ctx)
    assert house_check is not None
    assert (house_check.citation.page, house_check.citation.printed) == (
        None,
        "House Rules",
    )
    assert house_check.pending[0].citation.page is None
    assert check_gifts(magus_ctx) == ()

    kind_checks = check_mythic_kind(mythic_ctx)
    assert kind_checks is not None
    assert (kind_checks[0].citation.page, kind_checks[0].citation.printed) == (
        None,
        "House Rules",
    )

    vp = virtue_points(magus_ctx)
    assert vp is not None
    free_lines = [line for line in vp.lines if "free," in line.label]
    assert free_lines
    assert all(
        line.citation.page is None and line.citation.printed == "House Rules"
        for line in free_lines
    )

    assert sheet is not None
    vf_section = next(s for s in sheet.sections if s.key == "virtues_and_flaws")
    tough_entry = next(e for e in vf_section.entries if e.cells[0] == "Tough")
    assert tough_entry.details is not None
    why_free = next(
        f.value for f in tough_entry.details.facts if f.label == "Why it is free"
    )
    assert why_free == "House Custom (House Rules)"
    patron_entry = next(e for e in vf_section.entries if e.cells[0] == "Table Patron")
    assert patron_entry.citation is not None
    assert (patron_entry.citation.page, patron_entry.citation.printed) == (
        None,
        "House Rules",
    )


def test_unpaged_grants_flow_through_rules_store_and_sheet_views(
    tmp_path: Path,
) -> None:
    """Optional `Grant.page` validates at the boundary, coexists with legacy
    integer-paged saves in SQLite, and flows cleanly through grants, houses,
    mythic kinds, virtue points and character sheets."""
    assert Grant(reason="Table", book="House Rules").page is None
    assert Grant(reason="Book", book=DE_BOOK, page=46).page == 46
    for bad_page in (0, -3, True, False, 1.5, "46"):
        with pytest.raises(ValueError, match="page"):
            Grant(reason="Bad", book="House Rules", page=cast(Any, bad_page))

    catalog = saga_catalog(load_definitive_edition(), (_unpaged_source(),))
    legacy_grant = Grant(
        by="house_tremere",
        by_house=True,
        reason="House Tremere",
        book=DE_BOOK,
        page=46,
    )
    magus = Character(
        id="ch-magus",
        name="Alys",
        type="magus",
        play_state="In Creation",
        virtues_and_flaws=(
            TakenEntry(id="vf_puissant_ability", copy_id="legacy", grant=legacy_grant),
        ),
    )
    mythic = Character(
        id="ch-mythic",
        name="Rowan",
        type="Mythic Companion",
        play_state="In Creation",
    )
    saga_path = new_saga(tmp_path, magus, mythic)

    with writer_on(saga_path, catalog=catalog) as writer:
        assert isinstance(
            writer.submit(
                ChooseHouse(
                    actor=Desk(),
                    read=RecordsRead({"ch-magus": 1}),
                    character_id="ch-magus",
                    house="hr:house_custom",
                )
            ).result(5),
            Applied,
        )
        assert isinstance(
            writer.submit(
                TakeVirtueOrFlaw(
                    actor=Desk(),
                    read=RecordsRead({"ch-magus": 2}),
                    character_id="ch-magus",
                    entry=EntryRef(id="hr:vf_patron"),
                )
            ).result(5),
            Applied,
        )
        assert isinstance(
            writer.submit(
                ChooseMythicKind(
                    actor=Desk(),
                    read=RecordsRead({"ch-mythic": 1}),
                    character_id="ch-mythic",
                    kind="hr:kind_custom",
                )
            ).result(5),
            Applied,
        )

    with SagaReader.open(saga_path) as saga:
        saved_magus = saga.get(Character, "ch-magus").record
        saved_mythic = saga.get(Character, "ch-mythic").record
        stored = saga.get(Character, "ch-magus")

    by_id = {entry.id: entry for entry in saved_magus.virtues_and_flaws}
    assert by_id["vf_tough"].grant is not None and by_id["vf_tough"].grant.page is None
    assert (
        by_id["hr:vf_gift"].grant is not None and by_id["hr:vf_gift"].grant.page is None
    )
    assert saved_magus.abilities[0].grants[0].page is None
    assert (
        saved_mythic.virtues_and_flaws[0].grant is not None
        and saved_mythic.virtues_and_flaws[0].grant.page is None
    )

    _assert_unpaged_rules_and_sheet(saga_path, catalog)

    # Save a legacy integer-paged grant beside unpaged grants and reload from SQLite.
    kept_legacy = Grant(reason="Story", book=DE_BOOK, page=46, gained="In Play")
    updated = replace(
        stored.record,
        virtues_and_flaws=(
            *stored.record.virtues_and_flaws,
            TakenEntry(id="vf_large", grant=kept_legacy),
        ),
    )
    with writer_on(saga_path, catalog=catalog) as writer:
        assert isinstance(
            writer.submit(
                Put(
                    actor=Desk(),
                    read=RecordsRead({"ch-magus": stored.version}),
                    record=updated,
                    words="Kept legacy grant.",
                )
            ).result(5),
            Applied,
        )
    with SagaReader.open(saga_path) as saga:
        reloaded = {
            e.id: e for e in saga.get(Character, "ch-magus").record.virtues_and_flaws
        }
        assert (
            reloaded["vf_large"].grant is not None
            and reloaded["vf_large"].grant.page == 46
        )
        assert (
            reloaded["vf_tough"].grant is not None
            and reloaded["vf_tough"].grant.page is None
        )
