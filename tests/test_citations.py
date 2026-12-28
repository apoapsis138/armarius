"""How citations and optional pages read across catalog, rules, store and sheet."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import new_saga, writer_on
from creation_kit import send

from armarius.catalog import (
    DE_BOOK,
    SHIPPED_CODES,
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
from armarius.port import Entry, Summary, character_sheet
from armarius.port.houses import EditHouseForm
from armarius.port.learned import AddAbilityForm
from armarius.port.starting_spells import AddSpellsForm
from armarius.port.taking import AddVirtuesForm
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
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader


@pytest.mark.parametrize(
    ("book", "page", "shown", "full"),
    [
        (DE_BOOK, 123, "DE p. 123", "Ars Magica Definitive Edition, p. 123"),
        (
            "Houses of Hermes: True Lineages",
            123,
            "HoH:TL p. 123",
            "Houses of Hermes: True Lineages, p. 123",
        ),
        (
            "The Icelandic Wars",
            123,
            "The Icelandic Wars, p. 123",
            "The Icelandic Wars, p. 123",
        ),
        (
            "My House Rules",
            123,
            "My House Rules, p. 123",
            "My House Rules, p. 123",
        ),
        (DE_BOOK, None, "DE", "Ars Magica Definitive Edition"),
        (
            "Houses of Hermes: True Lineages",
            None,
            "HoH:TL",
            "Houses of Hermes: True Lineages",
        ),
        ("The Icelandic Wars", None, "The Icelandic Wars", "The Icelandic Wars"),
        ("My House Rules", None, "My House Rules", "My House Rules"),
    ],
)
def test_a_citation_reads_the_books_code_or_its_full_title(
    book: str, page: int | None, shown: str, full: str
) -> None:
    citation = Citation(book=book, page=page, verified=page is not None)
    assert citation.printed == shown
    assert citation.in_full == full
    markup = summary_markup(
        Summary(title="An entry"), citation=citation, book_codes=SHIPPED_CODES
    )
    assert f"[i]{full}[/i]" in markup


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


def _assert_unpaged_rules_and_sheet(
    magus_path: Path, mythic_path: Path, catalog: Any
) -> None:
    with SagaReader.open(magus_path) as saga:
        saved_magus = saga.get(Character, "ch").record
        info = saga.info()
        sheet = character_sheet(saga, DESKTOP, "ch", catalog)
    with SagaReader.open(mythic_path) as saga:
        saved_mythic = saga.get(Character, "ch").record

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
    assert why_free == "House Custom (HR)"
    patron_entry = next(e for e in vf_section.entries if e.cells[0] == "Table Patron")
    assert patron_entry.citation is not None
    assert (patron_entry.citation.page, patron_entry.citation.printed) == (
        None,
        "House Rules",
    )


def test_unpaged_grants_flow_through_rules_store_and_sheet_views(
    tmp_path: Path,
) -> None:
    """Optional `Grant.page` validates at the boundary, coexists with
    integer-paged saves in SQLite, and flows cleanly through grants, houses,
    mythic kinds, virtue points and character sheets."""
    assert Grant(reason="Table", book="House Rules").page is None
    assert Grant(reason="Book", book=DE_BOOK, page=46).page == 46
    for bad_page in (0, -3, True, False, 1.5, "46"):
        with pytest.raises(ValueError, match="page"):
            Grant(reason="Bad", book="House Rules", page=cast(Any, bad_page))

    catalog = saga_catalog(load_definitive_edition(), (_unpaged_source(),))
    paged_grant = Grant(
        by="house_tremere",
        by_house=True,
        reason="House Tremere",
        book=DE_BOOK,
        page=46,
    )
    magus = Character(
        id="ch",
        name="Alys",
        type="magus",
        play_state="In Creation",
        virtues_and_flaws=(
            TakenEntry(id="vf_puissant_ability", copy_id="prior", grant=paged_grant),
        ),
    )
    mythic = Character(
        id="ch",
        name="Rowan",
        type="Mythic Companion",
        play_state="In Creation",
    )
    magus_dir, mythic_dir = tmp_path / "magus", tmp_path / "mythic"
    magus_dir.mkdir()
    mythic_dir.mkdir()
    magus_path = new_saga(magus_dir, magus)
    mythic_path = new_saga(mythic_dir, mythic)

    with writer_on(magus_path, catalog=catalog) as writer:
        assert isinstance(
            send(
                writer, magus_path, ChooseHouse, actor=Desk(), house="hr:house_custom"
            ),
            Applied,
        )
        assert isinstance(
            send(
                writer,
                magus_path,
                TakeVirtueOrFlaw,
                actor=Desk(),
                entry=EntryRef(id="hr:vf_patron"),
            ),
            Applied,
        )
    with writer_on(mythic_path, catalog=catalog) as writer:
        assert isinstance(
            send(
                writer,
                mythic_path,
                ChooseMythicKind,
                actor=Desk(),
                kind="hr:kind_custom",
            ),
            Applied,
        )

    with SagaReader.open(magus_path) as saga:
        stored = saga.get(Character, "ch")
        saved_magus = stored.record
    with SagaReader.open(mythic_path) as saga:
        saved_mythic = saga.get(Character, "ch").record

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

    _assert_unpaged_rules_and_sheet(magus_path, mythic_path, catalog)

    kept_paged = Grant(reason="Story", book=DE_BOOK, page=46, gained="In Play")
    updated = replace(
        stored.record,
        virtues_and_flaws=(
            *stored.record.virtues_and_flaws,
            TakenEntry(id="vf_large", grant=kept_paged),
        ),
    )
    with writer_on(magus_path, catalog=catalog) as writer:
        assert isinstance(
            writer.submit(
                Put(
                    actor=Desk(),
                    read=RecordsRead({"ch": stored.version}),
                    record=updated,
                    words="Kept paged grant.",
                )
            ).result(5),
            Applied,
        )
    with SagaReader.open(magus_path) as saga:
        reloaded = {e.id: e for e in saga.get(Character, "ch").record.virtues_and_flaws}
        assert (
            reloaded["vf_large"].grant is not None
            and reloaded["vf_large"].grant.page == 46
        )
        assert (
            reloaded["vf_tough"].grant is not None
            and reloaded["vf_tough"].grant.page is None
        )


def test_saga_source_abbreviations_reach_sheet_pickers_and_facets(
    tmp_path: Path,
) -> None:
    def _entry(id: str, data: dict[str, object]) -> SourceEntry:
        return SourceEntry(
            id=id,
            entry=json.dumps(
                {"id": id, "book": "Covenant Rules", "verified": False, **data}
            ),
        )

    entries = (
        _entry(
            "cr:vf_lore",
            {
                "kind": "virtue",
                "name": "Covenant Lore-Master",
                "size": "minor",
                "category": "general",
                "page": 4,
                "grants": {"traits": [{"name": "Studious", "score": 2}]},
            },
        ),
        _entry(
            "cr:vf_voice",
            {
                "kind": "virtue",
                "name": "Voice of the Council",
                "size": "minor",
                "category": "general",
            },
        ),
        _entry(
            "cr:ab_law",
            {
                "kind": "ability",
                "name": "Covenant Law",
                "type": "academic",
                "needs_experience": True,
                "page": 7,
            },
        ),
        _entry(
            "cr:spell_lantern",
            {
                "kind": "spell",
                "name": "Lantern of the Covenant",
                "technique": "creo",
                "form": "ignem",
                "level": 10,
                "range": "Touch",
                "duration": "Sun",
                "target": "Individual",
                "ritual": False,
            },
        ),
        _entry(
            "cr:house_charter",
            {
                "kind": "house",
                "name": "Charter",
                "page": 4,
                "grants": {"entries": [{"id": "vf_tough"}]},
                "warping": {"points": 1, "condition": "Always."},
            },
        ),
    )
    source = SagaSource(
        id="src-cr",
        prefix="cr",
        title="Covenant Rules",
        abbreviation="CR",
        in_play=True,
        entries=entries,
    )
    catalog = saga_catalog(load_definitive_edition(), (source,))
    grant = Grant(
        by="cr:house_charter",
        reason="free from Covenant Charter",
        book="Covenant Rules",
        page=4,
        by_house=True,
    )
    magus = Character(
        id="ch-cr",
        name="Aldus",
        known=True,
        type="magus",
        play_state="In Creation",
        owner="ana",
        virtues_and_flaws=(TakenEntry(id="cr:vf_lore", copy_id="c-lore", grant=grant),),
        spells=(
            TakenEntry(id="spell_pilum_of_fire"),
            TakenEntry(id="cr:spell_lantern"),
        ),
    )
    path, player = new_saga(tmp_path, magus), Viewer("ana", "player")

    def _facets(entry: Entry) -> dict[str, str]:
        return {f.label: f.value for f in entry.facets}

    def _facts(entry: Entry) -> dict[str, str]:
        assert entry.details is not None
        return {f.label: f.value for f in entry.details.facts}

    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, player, magus.id, catalog)
        assert sheet is not None
        assert dict(sheet.book_codes.books)["Covenant Rules"] == "CR"
        assert dict(sheet.book_codes.packs)["cr"] == "CR"
        sec = {section.key: section for section in sheet.sections}
        assert {e.key: _facets(e)["Book"] for e in sec["spells"].entries} == {
            "spell_pilum_of_fire": "DE",
            "cr:spell_lantern": "CR",
        }
        assert (
            _facts(sec["virtues_and_flaws"].entries[0])["Why it is free"]
            == "Free from Covenant Charter (CR p. 4)"
        )
        trait_details = sec["personality_traits"].entries[0].details
        assert trait_details is not None
        assert "Given by: Covenant Lore-Master (CR p. 4)" in trait_details.note
        vf_req = AddVirtuesForm(
            character_id=magus.id, kind="virtue", play_state="In Creation"
        ).request(saga, player, catalog)
        assert vf_req is not None and vf_req.asked().questions[0].listing is not None
        vf = {e.key: e for e in vf_req.asked().questions[0].listing.entries}
        assert (
            _facets(vf["cr:vf_voice"])["Book"],
            _facts(vf["cr:vf_voice"])["Source"],
        ) == ("CR", "CR")
        assert (_facets(vf["vf_tough"])["Book"], _facts(vf["vf_tough"])["Source"]) == (
            "DE",
            "DE p. 113",
        )
        ab_req = AddAbilityForm(character_id=magus.id).request(saga, DESKTOP, catalog)
        assert ab_req is not None and ab_req.asked().questions[0].listing is not None
        ab_law = {e.key: e for e in ab_req.asked().questions[0].listing.entries}[
            "cr:ab_law"
        ]
        assert (_facets(ab_law)["Book"], _facts(ab_law)["Source"]) == ("CR", "CR p. 7")
        sp_req = AddSpellsForm(
            character_id=magus.id, stage="stage_starting_spells"
        ).request(saga, player, catalog)
        assert sp_req is not None and sp_req.asked().questions[0].listing is not None
        sp = next(iter(sp_req.asked().questions[0].listing.entries))
        assert _facets(sp)["Book"] == "DE"
        assert _facts(sp)["Source"].startswith("DE p. ")
        house_req = EditHouseForm(character_id=magus.id).request(saga, player, catalog)
        assert (
            house_req is not None and house_req.asked().questions[0].listing is not None
        )
        houses = {e.key: e for e in house_req.asked().questions[0].listing.entries}
        assert _facts(houses["cr:house_charter"])["Source"] == "CR p. 4"
