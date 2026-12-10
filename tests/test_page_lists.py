"""Page lists on the filter bar: each declares its filters as a picker
does, and keeps the ones chosen (never its search) in the app settings
file, keyed by page list, so they come back after a restart."""

from __future__ import annotations

import json
from typing import get_type_hints

import pytest
from sagas import _sample_saga_with_covenant
from support import everything_saga

from ars_magica_manager import catalog_filters as cf
from ars_magica_manager import enchanted_devices as ed
from ars_magica_manager import page_lists as pls
from ars_magica_manager import saga_content as sc
from ars_magica_manager import settings, stores
from ars_magica_manager import spells as spl
from ars_magica_manager.commands import Choice, search_prompt
from ars_magica_manager.filter_state import blank, facet_options, filter_values
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.models import (
    Book,
    Character,
    Covenant,
    EnchantedDevice,
    KnownSpell,
    Laboratory,
    Saga,
)
from ars_magica_manager.models.books import TEXT_OTHER
from ars_magica_manager.models.devices import CHARGED, INVESTED


def _spells() -> list[Choice]:
    saga = _sample_saga_with_covenant()
    return pls.spell_entries(saga, spl.all_spells(saga))


def test_the_spell_lists_take_the_spells_catalogs_filters() -> None:
    for page in (pls.SAGA_CONTENT_SPELLS, pls.CHARACTER_SPELLS):
        # Known Spells' Level differs only in a General spell known
        # (test_known_spells_filter_a_general_spell_by_the_level_it_is_known_at).
        assert [f.name for f in page.filters] == [
            f.name for f in cf.CATALOGS["spells"].filters
        ]
        assert page.things == "spells"
    assert pls.SAGA_CONTENT_SPELLS.filters == cf.CATALOGS["spells"].filters
    assert {pls.SAGA_CONTENT_SPELLS.key, pls.CHARACTER_SPELLS.key} <= set(
        pls.PAGE_LISTS
    )


def test_the_saved_filters_types_name_every_page_list_and_filter() -> None:
    # The settings file's page_filters: one entry per page list, holding
    # what each of its filters keeps (a facet's value, a level range's
    # [from, to], a tick's True) and its view choices, by name.
    entries = get_type_hints(pls.PageFilters)
    assert set(entries) == set(pls.PAGE_LISTS)
    assert set(entries.values()) == {pls.SavedFilters}
    kept = get_type_hints(pls.SavedFilters)
    by_kind = {cf.Facet: str, cf.LevelRange: list[int | None], cf.Tick: bool}
    wrong = sorted(
        f"{page.key}: {each.name}"
        for page in pls.PAGE_LISTS.values()
        for each in page.filters
        if kept.get(each.name) != by_kind[type(each)]
    ) + sorted(
        f"{page.key}: {name}"
        for page in pls.PAGE_LISTS.values()
        for name in page.views
        if kept.get(name) is not str
    )
    assert not wrong, wrong


def test_lab_texts_declare_their_own_filters() -> None:
    page = pls.LAB_TEXTS
    assert pls.PAGE_LISTS[page.key] is page
    assert search_prompt(page.things) == "Search Lab Texts…"
    assert [f.name for f in page.filters] == [
        cf.KIND,
        cf.TECHNIQUE,
        cf.FORM,
        cf.LEVEL,
        pls.READABLE,
    ]
    assert isinstance(page.filters[3], cf.LevelRange)
    assert isinstance(page.filters[4], cf.Tick)


def _lab_texts() -> tuple[Saga, Character, list[Book]]:
    """A magus's two Lab Texts: one for general use, one raw by another
    magus, never decoded."""
    saga = _sample_saga_with_covenant()
    reader = saga.characters[0]
    texts = [
        Book(
            id="ward",
            name="Lab Text: Ward of Flame",
            type="Lab Text",
            text_kind=TEXT_OTHER,
            technique="Creo",
            form="Ignem",
            level=15,
        ),
        Book(
            id="eye",
            name="Lab Text: Eye of the Sage",
            type="Lab Text",
            text_kind=TEXT_OTHER,
            technique="Intellego",
            form="Vim",
            level=25,
            raw=True,
            author_id="someone-else",
        ),
    ]
    return saga, reader, texts


def test_a_lab_texts_entry_has_its_kind_arts_level_and_whether_it_reads() -> None:
    saga, reader, texts = _lab_texts()
    ward, eye = pls.lab_text_entries(saga, reader, texts)
    assert (ward.label, ward.value) == ("Lab Text: Ward of Flame", 0)
    assert dict(ward.facets) == {
        cf.KIND: "Other",
        cf.TECHNIQUE: "Creo",
        cf.FORM: "Ignem",
        cf.LEVEL: "15",
        pls.READABLE: pls.READABLE,
    }
    assert dict(eye.facets)[pls.READABLE] == ""
    page = pls.LAB_TEXTS
    chosen = blank(page.filters) | {pls.READABLE: True}
    assert pls.matching(page, [ward, eye], "", chosen) == [ward]
    assert pls.matching(page, [ward, eye], "sage", blank(page.filters)) == [eye]


def test_a_lab_text_is_found_by_its_authors_and_spells_names_as_shown() -> None:
    saga, reader, texts = _lab_texts()
    ward = texts[0]
    # Its author linked, then renamed; its spell linked, its typed name old.
    ward.author, ward.author_id = "Old Name", reader.id
    spell = spl.all_spells(saga)[0]
    ward.spell_id, ward.spell_name = spell.id, "Old Spell"
    page = pls.LAB_TEXTS
    entries = pls.lab_text_entries(saga, reader, texts)
    for words in (reader.name, spell.name):
        assert pls.matching(page, entries, words, blank(page.filters)) == [entries[0]]


def test_the_armarium_and_custodia_filter_by_holder_and_type() -> None:
    for store, things in ((stores.ARMARIUM, "books"), (stores.CUSTODIA, "devices")):
        page = pls.STORE_LISTS[store]
        assert pls.PAGE_LISTS[page.key] is page
        assert things in page.things
        assert [cf.any_label(f.name) for f in page.filters] == [
            "Any holder",
            "Any type",
        ]


def test_a_store_entry_has_its_holder_and_type() -> None:
    saga = everything_saga()
    saga.books.append(Book(id="b-lost", name="Quires Lost", type="Art Summa"))
    store = stores.STORES[stores.ARMARIUM]
    page = pls.STORE_LISTS[stores.ARMARIUM]
    entries = pls.store_entries(saga, store)
    assert [e.value for e in entries] == list(range(len(store.items(saga))))
    lost = next(e for e in entries if e.label == "Quires Lost")
    assert dict(lost.facets) == {"holder": "Unassigned", "type": "Art Summa"}
    holders = page.filters[0]
    assert isinstance(holders, cf.Facet)
    offered = [words for words, _value in facet_options(holders, entries)]
    # Unassigned first, then each holder A-Z by its words.
    assert offered[0] == "Unassigned"
    assert offered[1:] == [
        "Covenant: Keep",
        "Laboratory: Tower",
        "Leandro (magus)",
    ]
    unassigned = blank(page.filters) | {"holder": "Unassigned"}
    assert [e.label for e in pls.matching(page, entries, "", unassigned)] == [
        "Loose",
        "Quires Lost",
    ]
    # The search finds a word of any column: here the type.
    assert lost in pls.matching(page, entries, "art summa", blank(page.filters))


def _two_fenghelds() -> Saga:
    """Two covenants named Fengheld, each holding a book of its own."""
    saga = Saga(id="s", name="S")
    saga.covenants += [
        Covenant(id="north", saga_id="s", name="Fengheld"),
        Covenant(id="south", saga_id="s", name="Fengheld"),
    ]
    saga.books += [
        Book(
            id=f"{at}-book",
            name=f"{at.title()} book",
            type="Art Summa",
            owner_kind="covenant",
            owner_id=at,
        )
        for at in ("north", "south")
    ]
    return saga


def test_two_same_named_holders_are_two_choices_each_keeping_its_own_items() -> None:
    saga = _two_fenghelds()
    page = pls.STORE_LISTS[stores.ARMARIUM]
    entries = pls.store_entries(saga, stores.STORES[stores.ARMARIUM])
    holders = page.filters[0]
    assert isinstance(holders, cf.Facet)
    options = facet_options(holders, entries)
    # A covenant has nothing else to tell them apart by: a number does.
    assert [words for words, _value in options] == [
        "Covenant: Fengheld (1)",
        "Covenant: Fengheld (2)",
    ]
    for (_words, value), only in zip(
        options, ("North book", "South book"), strict=True
    ):
        chosen = blank(page.filters) | {pls.HOLDER: value}
        assert [e.label for e in pls.matching(page, entries, "", chosen)] == [only]


def test_same_named_holders_at_two_covenants_are_told_apart_by_covenant() -> None:
    saga = _two_fenghelds()
    saga.covenants[1].name = "Crintera"
    saga.laboratories += [
        Laboratory(id=f"{at}-lab", covenant_id=at, name="Tower")
        for at in ("north", "south")
    ]
    for book, at in zip(saga.books, ("north", "south"), strict=True):
        book.owner_kind, book.owner_id = "laboratory", f"{at}-lab"
    page = pls.STORE_LISTS[stores.ARMARIUM]
    entries = pls.store_entries(saga, stores.STORES[stores.ARMARIUM])
    holders = page.filters[0]
    assert isinstance(holders, cf.Facet)
    assert [words for words, _value in facet_options(holders, entries)] == [
        "Laboratory: Tower (Crintera)",
        "Laboratory: Tower (Fengheld)",
    ]


def test_a_name_is_told_apart_only_when_it_clashes() -> None:
    saga = _two_fenghelds()
    saga.covenants[1].name = "Crintera"
    page = pls.STORE_LISTS[stores.ARMARIUM]
    entries = pls.store_entries(saga, stores.STORES[stores.ARMARIUM])
    holders = page.filters[0]
    assert isinstance(holders, cf.Facet)
    assert [words for words, _value in facet_options(holders, entries)] == [
        "Covenant: Crintera",
        "Covenant: Fengheld",
    ]


def test_an_old_saved_holder_name_finds_its_lone_holder_or_is_ignored() -> None:
    # Before facets kept ids, the holder filter saved the holder's words.
    page = pls.STORE_LISTS[stores.ARMARIUM]
    store = stores.STORES[stores.ARMARIUM]
    settings.update_settings(
        page_filters={page.key: {pls.HOLDER: "Covenant: Fengheld"}}
    )
    saga = _two_fenghelds()
    # Two Fenghelds: the old words can't say which, so they choose nothing.
    assert pls.kept(page, pls.store_entries(saga, store)) == blank(page.filters)
    saga.covenants[1].name = "Crintera"
    entries = pls.store_entries(saga, store)
    north = pls.kept(page, entries)
    assert [e.label for e in pls.matching(page, entries, "", north)] == ["North book"]


def test_an_old_saved_holder_name_is_saved_back_as_its_id_once() -> None:
    # Read back, the old words are rewritten to the record's id, so a
    # rename later keeps the filter; a second read writes nothing.
    page = pls.STORE_LISTS[stores.ARMARIUM]
    store = stores.STORES[stores.ARMARIUM]
    settings.update_settings(
        page_filters={page.key: {pls.HOLDER: "Covenant: Fengheld", pls.TYPE: "Gone"}}
    )
    saga = _two_fenghelds()
    saga.covenants[1].name = "Crintera"
    pls.kept(page, pls.store_entries(saga, store))
    path = settings.settings_path()
    saved = settings.load_settings()[pls.SETTING][page.key]
    # Only the name found is rewritten; the rest stays as it was saved.
    assert saved == {pls.HOLDER: "covenant:north", pls.TYPE: "Gone"}
    written = path.read_text(encoding="utf-8") + " "
    path.write_text(written, encoding="utf-8")
    pls.kept(page, pls.store_entries(saga, store))
    assert path.read_text(encoding="utf-8") == written
    saga.covenants[0].name = "Fengheld Renamed"
    entries = pls.store_entries(saga, store)
    north = pls.kept(page, entries)
    assert [e.label for e in pls.matching(page, entries, "", north)] == ["North book"]


def test_an_old_saved_name_of_two_records_is_left_as_saved() -> None:
    page = pls.STORE_LISTS[stores.ARMARIUM]
    old = {page.key: {pls.HOLDER: "Covenant: Fengheld"}}
    settings.update_settings(page_filters=old)
    pls.kept(page, pls.store_entries(_two_fenghelds(), stores.STORES[stores.ARMARIUM]))
    assert settings.load_settings()[pls.SETTING] == old


def test_an_old_saved_name_is_still_found_where_the_file_cannot_be_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = pls.STORE_LISTS[stores.ARMARIUM]
    store = stores.STORES[stores.ARMARIUM]
    settings.update_settings(
        page_filters={page.key: {pls.HOLDER: "Covenant: Fengheld"}}
    )

    def held(**_values: object) -> None:
        raise PermissionError("held by another program")

    monkeypatch.setattr(settings, "update_settings", held)
    saga = _two_fenghelds()
    saga.covenants[1].name = "Crintera"
    assert pls.kept(page, pls.store_entries(saga, store))[pls.HOLDER] == (
        "covenant:north"
    )


def _holder_words(saga: Saga) -> dict[str, str]:
    """The Armarium's holder filter's words, by the holder's value."""
    entries = pls.store_entries(saga, stores.STORES[stores.ARMARIUM])
    holders = pls.STORE_LISTS[stores.ARMARIUM].filters[0]
    assert isinstance(holders, cf.Facet)
    return {o.value: o.words for o in facet_options(holders, entries)}


def test_same_named_holders_are_numbered_in_saga_order_whatever_the_items() -> None:
    saga = _two_fenghelds()
    before = _holder_words(saga)
    saga.books.reverse()
    assert (
        _holder_words(saga)
        == before
        == {
            "covenant:north": "Covenant: Fengheld (1)",
            "covenant:south": "Covenant: Fengheld (2)",
        }
    )


def test_a_numbered_holder_never_takes_another_holders_own_name() -> None:
    saga = _two_fenghelds()
    saga.covenants.append(Covenant(id="third", saga_id="s", name="Fengheld (2)"))
    saga.books.append(
        Book(
            id="third-book",
            name="Third book",
            type="Art Summa",
            owner_kind="covenant",
            owner_id="third",
        )
    )
    assert _holder_words(saga) == {
        "covenant:north": "Covenant: Fengheld (1)",
        "covenant:south": "Covenant: Fengheld (3)",
        "covenant:third": "Covenant: Fengheld (2)",
    }


def test_three_records_of_one_name_are_numbered_one_to_three() -> None:
    assert pls.told_apart(
        [("c", "Rabenstein", ""), ("a", "Rabenstein", ""), ("b", "Rabenstein", "")]
    ) == {"c": "Rabenstein (1)", "a": "Rabenstein (2)", "b": "Rabenstein (3)"}


def test_an_unfiltered_core_list_says_nothing_matches_without_building_entries() -> (
    None
):
    page = pls.STORE_LISTS[stores.ARMARIUM]
    pls.choose(page, "unbuilt-saga", {}, "nothing here")

    def entries() -> list[Choice]:
        raise AssertionError("built the entries")

    assert pls.nothing_matches_in(page, "unbuilt-saga", entries) == "Nothing matches."


def test_a_name_told_by_its_covenant_never_takes_another_records_own_name() -> None:
    assert pls.told_apart(
        [
            ("a", "Tower", "Fengheld"),
            ("b", "Tower", "Crintera"),
            ("c", "Tower (Fengheld)", ""),
        ]
    ) == {"a": "Tower (1)", "b": "Tower (2)", "c": "Tower (Fengheld)"}


def test_a_page_list_hidden_by_its_search_alone_says_nothing_matches() -> None:
    page = pls.STORE_LISTS[stores.ARMARIUM]
    assert pls.nothing_matches(page, blank(page.filters)) == "Nothing matches."
    chosen = blank(page.filters) | {pls.TYPE: "Art Summa"}
    assert pls.nothing_matches(page, chosen) == "Nothing matches: clear the filters."


def _device_saga() -> Saga:
    """Three devices: a talisman, a plain invested device and a charged
    item."""
    saga = Saga(id="devices", name="Devices")
    saga.enchanted_devices = [
        EnchantedDevice(id="ring", name="Ring", type=INVESTED, talisman=True),
        EnchantedDevice(id="staff", name="Staff", type=INVESTED),
        EnchantedDevice(id="wand", name="Wand", type=CHARGED),
    ]
    return saga


def test_the_custodia_type_filter_offers_the_words_its_column_shows() -> None:
    saga = _device_saga()
    store = stores.STORES[stores.CUSTODIA]
    page = pls.STORE_LISTS[stores.CUSTODIA]
    entries = pls.store_entries(saga, store)
    kinds = page.filters[1]
    assert isinstance(kinds, cf.Facet)
    column = store.columns.index("Type")
    shown = [store.cells(saga, item)[column] for item in store.items(saga)]
    assert shown == ["Talisman", "Invested", "Charged"]
    assert kinds.values(filter_values(entries, pls.TYPE)) == [
        "Invested",
        "Charged",
        "Talisman",
    ]
    talismans = blank(page.filters) | {pls.TYPE: "Talisman"}
    assert [e.label for e in pls.matching(page, entries, "", talismans)] == ["Ring"]
    # A talisman is not counted among the plain invested devices.
    invested = blank(page.filters) | {pls.TYPE: "Invested"}
    assert [e.label for e in pls.matching(page, entries, "", invested)] == ["Staff"]
    # The inspector's line under a device's name says the same word.
    ring, staff, _ = store.items(saga)
    assert stores.subtitle(saga, store, ring) == "Talisman  ·  Unassigned"
    assert stores.subtitle(saga, store, staff) == "Invested  ·  Unassigned"


def test_a_holders_device_list_says_the_custodias_type_words() -> None:
    # One function names a device's type everywhere, so the holder's sheet
    # and the Custodia can't drift; a type the app doesn't know shows as
    # saved rather than stopping the sheet.
    saga = _device_saga()
    saga.enchanted_devices.append(
        EnchantedDevice(id="odd", name="Odd", type="Greater Device")
    )
    for device in saga.enchanted_devices:
        device.holder_kind, device.holder_id = "character", "c"
    table = ed.device_table(saga, "character", "c")
    custodia = stores.STORES[stores.CUSTODIA]
    column = custodia.columns.index("Type")
    by_name = {
        custodia.cells(saga, item)[0]: custodia.cells(saga, item)[column]
        for item in custodia.items(saga)
    }
    assert {row[0]: row[1] for row in table.rows} == by_name
    assert by_name["Odd"] == "Greater Device"
    # The terminal's row fits the word to its column.
    rows = [label for _i, label in ed.device_rows(saga, "character", "c")]
    assert any(label.startswith("Odd") and "Greater" in label for label in rows)


def test_an_old_saved_raw_device_type_is_ignored() -> None:
    # Before the filter offered the column's words it saved the raw type.
    page = pls.STORE_LISTS[stores.CUSTODIA]
    settings.update_settings(page_filters={page.key: {pls.TYPE: INVESTED}})
    entries = pls.store_entries(_device_saga(), stores.STORES[stores.CUSTODIA])
    assert pls.kept(page, entries) == blank(page.filters)


def test_a_spells_entry_has_the_pickers_facets() -> None:
    saga = _sample_saga_with_covenant()
    pilum = next(s for s in spl.all_spells(saga) if s.name == "Pilum of Fire")
    (entry,) = pls.spell_entries(saga, [pilum])
    assert dict(entry.facets) == {
        cf.TECHNIQUE: "Creo",
        cf.FORM: "Ignem",
        cf.LEVEL: "20",
        cf.TYPE: cf.FORMULAIC,
        cf.BOOK: "Ars Magica Definitive Edition",
    }
    assert entry.label == "Pilum of Fire"
    # The search finds words of the description too, as before.
    assert pilum.description and pilum.description in entry.search


def test_a_known_spells_book_is_where_it_is_from() -> None:
    # A saga's own spell a magus knows is under Book "Saga", and a catalog
    # spell under its book's title, as on Saga Content.
    saga = _sample_saga_with_covenant()
    own = saga.spells[0]
    pilum = next(s for s in spl.all_spells(saga) if s.name == "Pilum of Fire")
    magus = saga.characters[0]
    magus.spells_known = [KnownSpell(spell_id=own.id), KnownSpell(spell_id=pilum.id)]
    books = [dict(e.facets)[cf.BOOK] for e in pls.known_spell_entries(saga, magus)]
    assert books == ["Saga", "Ars Magica Definitive Edition"]


def test_a_saga_spell_is_found_by_choosing_its_saga_source_as_book() -> None:
    # A saga spell citing a Saga Source is under that source's title in the
    # Book filter, beside the books; one citing none stays under "Saga".
    saga = _sample_saga_with_covenant()
    sc.add_source(saga, {"abbreviation": "RHR", "title": "Rhine House Rules"})
    errand = spl.add_own_spell(saga, "The Raven's Errand", "Rego", "Animal")
    errand.source = "RHR"
    plain = spl.add_own_spell(saga, "Plain", "Creo", "Ignem")
    page = pls.SAGA_CONTENT_SPELLS
    entries = pls.spell_entries(saga, [errand, plain])
    book = next(f for f in page.filters if f.name == cf.BOOK)
    assert isinstance(book, cf.Facet)
    assert facet_options(book, entries) == [
        cf.Option(words="Rhine House Rules", value="Rhine House Rules"),
        cf.Option(words="Saga", value="Saga"),
    ]
    chosen = blank(page.filters) | {cf.BOOK: "Rhine House Rules"}
    assert [e.label for e in pls.matching(page, entries, "", chosen)] == [
        "The Raven's Errand"
    ]
    # Add a spell and the other spell pickers file it under the same Book.
    picked = spell_forms.spell_choices(saga, set())
    errand_choice = next(c for c in picked if c.value == errand.id)
    assert dict(errand_choice.facets)[cf.BOOK] == "Rhine House Rules"


def test_a_picker_row_names_a_saga_spells_own_source() -> None:
    # As Saga Content's Source column does (spells.source_label): the
    # source's abbreviation, or "Saga" for one citing none of its sources.
    saga = _sample_saga_with_covenant()
    sc.add_source(saga, {"abbreviation": "RHR", "title": "Rhine House Rules"})
    errand = spl.add_own_spell(saga, "The Raven's Errand", "Rego", "Animal")
    errand.source = "RHR"
    plain = spl.add_own_spell(saga, "Plain", "Creo", "Ignem")
    booked = spl.add_own_spell(saga, "Booked", "Creo", "Ignem")
    booked.source = "ArM5"
    rows = {c.value: c.label for c in spell_forms.spell_choices(saga, set())}
    assert rows[errand.id].endswith("  RHR[/]")
    assert rows[plain.id].endswith("  Saga[/]")
    # One citing a book is still the saga's own, so "Saga" too.
    assert rows[booked.id].endswith("  Saga[/]")


def test_a_picker_leaves_out_a_saga_spell_whose_source_is_out_of_play() -> None:
    # As Saga Content does (spells.out_of_play): not offered, and Show
    # everything lists it marked why.
    saga = _sample_saga_with_covenant()
    sc.add_source(saga, {"abbreviation": "RHR", "title": "Rhine House Rules"})
    errand = spl.add_own_spell(saga, "The Raven's Errand", "Rego", "Animal")
    errand.source = "RHR"
    plain = spl.add_own_spell(saga, "Plain", "Creo", "Ignem")
    sc.set_books_in_play(saga, [])  # the core book only: RHR out
    offered = {c.value for c in spell_forms.spell_choices(saga, set())}
    assert errand.id not in offered and plain.id in offered
    others = {
        c.value: c.label for c in spell_forms.spell_choices(saga, set(), in_play=False)
    }
    assert others[errand.id].endswith("[dim](source not in play)[/]")
    assert plain.id not in others


def test_a_saga_sources_book_is_its_abbreviation_or_told_apart() -> None:
    # Untitled, a source is under its abbreviation; a title that is a
    # book's, "Saga" or another source's has its abbreviation added, so
    # choosing it never lists another book's spells too.
    saga = _sample_saga_with_covenant()
    for abbreviation, title in (
        ("U", ""),
        ("S", "Saga"),
        ("C", "Covenants"),
        ("T1", "Twins"),
        ("T2", "Twins"),
    ):
        sc.add_source(saga, {"abbreviation": abbreviation, "title": title})
    spells = []
    for abbreviation in ("U", "S", "C", "T1", "T2"):
        spell = spl.add_own_spell(saga, f"Of {abbreviation}", "Creo", "Ignem")
        spell.source = abbreviation
        spells.append(spell)
    books = [dict(e.facets)[cf.BOOK] for e in pls.spell_entries(saga, spells)]
    assert books == ["U", "Saga (S)", "Covenants (C)", "Twins (T1)", "Twins (T2)"]


def test_known_spells_filter_a_general_spell_by_the_level_it_is_known_at() -> None:
    # A General spell "may be learned at any level", but one known is known
    # at that level alone (ArM5 DE p. 314): Known Spells filters a version
    # learnt at 20 as a level 20 spell, and hides one known at no recorded
    # level once a range is set. A list to learn from keeps it listed.
    saga = _sample_saga_with_covenant()
    every = spl.all_spells(saga)
    aegis = next(s for s in every if s.name == "Aegis of the Hearth")
    pilum = next(s for s in every if s.name == "Pilum of Fire")
    assert aegis.level is None and pilum.level == 20
    magus = saga.characters[0]
    learnt = spl.add_invented_spell(
        saga, magus, aegis.name, aegis.technique, aegis.form
    )
    learnt.level = 20
    magus.spells_known = [KnownSpell(spell_id=s.id) for s in (pilum, aegis, learnt)]
    known = pls.known_spell_entries(saga, magus)

    def shown(page: pls.PageList, entries: list[Choice], low: int | None) -> list[int]:
        chosen = blank(page.filters) | {cf.LEVEL: (low, None)}
        return [entry.value for entry in pls.matching(page, entries, "", chosen)]

    assert shown(pls.CHARACTER_SPELLS, known, None) == [0, 1, 2]
    assert shown(pls.CHARACTER_SPELLS, known, 15) == [0, 2]
    assert shown(pls.CHARACTER_SPELLS, known, 25) == []
    catalog = pls.spell_entries(saga, [aegis])
    assert shown(pls.SAGA_CONTENT_SPELLS, catalog, 25) == [0]


def test_known_spells_search_matches_each_word_typed_as_the_pickers_do() -> None:
    # Words in any order and any case, as commands.has_words matches them
    # in every picker; both front-ends' Known Spells search goes through it.
    saga = _sample_saga_with_covenant()
    pilum = next(s for s in spl.all_spells(saga) if s.name == "Pilum of Fire")
    magus = saga.characters[0]
    magus.spells_known = [KnownSpell(spell_id=pilum.id)]
    known = pls.known_spell_entries(saga, magus)
    chosen = blank(pls.CHARACTER_SPELLS.filters)

    def found(words: str) -> list[str]:
        return [
            e.label for e in pls.matching(pls.CHARACTER_SPELLS, known, words, chosen)
        ]

    assert found("FIRE pilum") == ["Pilum of Fire"]
    assert found("pilum xyzzy") == []


def test_chosen_filters_come_back_from_the_settings_file() -> None:
    entries = _spells()
    page = pls.SAGA_CONTENT_SPELLS
    chosen = blank(page.filters) | {
        cf.TECHNIQUE: "Creo",
        cf.LEVEL: (10, None),
        cf.TYPE: cf.RITUAL,
    }
    pls.keep(page, chosen)
    assert pls.kept(page, entries) == chosen
    # The other page list keeps its own: nothing chosen there.
    assert pls.kept(pls.CHARACTER_SPELLS, entries) == blank(page.filters)


def test_keeping_filters_keeps_what_was_saved_for_a_facet_off_the_row() -> None:
    # The Form facet is left off the row (one value listed): changing the
    # Technique keeps the Form saved, for when the facet is back.
    page = pls.CHARACTER_SPELLS
    pls.keep(page, blank(page.filters) | {cf.FORM: "Ignem"})
    on_row = {f.name for f in page.filters} - {cf.FORM}
    pls.keep(page, blank(page.filters) | {cf.TECHNIQUE: "Creo"}, on_row)
    saved = settings.load_settings()[pls.SETTING][page.key]
    assert saved == {cf.FORM: "Ignem", cf.TECHNIQUE: "Creo"}
    # A filter on the row set back to any is no longer kept.
    pls.keep(page, blank(page.filters), on_row)
    assert settings.load_settings()[pls.SETTING][page.key] == {cf.FORM: "Ignem"}


def test_keeping_the_same_filters_again_writes_nothing() -> None:
    page = pls.CHARACTER_SPELLS
    chosen = blank(page.filters) | {cf.FORM: "Ignem"}
    pls.keep(page, chosen)
    path = settings.settings_path()
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    written = path.read_text(encoding="utf-8")
    pls.keep(page, dict(chosen))
    assert path.read_text(encoding="utf-8") == written


def test_keeping_nothing_chosen_writes_no_settings_file() -> None:
    page = pls.SAGA_CONTENT_SPELLS
    pls.keep(page, blank(page.filters))
    assert not settings.settings_path().exists()


def test_keeping_filters_keeps_every_other_setting() -> None:
    settings.update_settings(theme="Scriptorium")
    pls.keep(pls.CHARACTER_SPELLS, {cf.FORM: "Ignem"})
    assert settings.load_settings()["theme"] == "Scriptorium"


def test_a_saved_value_that_no_longer_exists_is_ignored() -> None:
    page = pls.SAGA_CONTENT_SPELLS
    settings.update_settings(
        page_filters={
            page.key: {
                cf.FORM: "Nonsense",
                cf.TECHNIQUE: 3,
                cf.LEVEL: ["ten", None],
                cf.TYPE: "yes",
                cf.BOOK: "A book out of play",
                "Gone": "a filter no longer declared",
            }
        }
    )
    assert pls.kept(page, _spells()) == blank(page.filters)


def test_a_saved_level_outside_the_range_is_taken_as_the_nearer_end() -> None:
    # Edited by hand past 0 to 100: read back as the bar's level boxes
    # take a figure typed outside them.
    page = pls.SAGA_CONTENT_SPELLS
    settings.update_settings(page_filters={page.key: {cf.LEVEL: [-5, 250]}})
    assert pls.kept(page, _spells())[cf.LEVEL] == (0, 100)


def test_an_old_ritual_tick_is_ignored() -> None:
    # Before the Type filter, a spell list had a Ritual tick, saved as
    # "Ritual": true; read back now, it chooses nothing and the rest stand.
    page = pls.SAGA_CONTENT_SPELLS
    settings.update_settings(
        page_filters={page.key: {cf.RITUAL: True, cf.FORM: "Ignem"}}
    )
    assert pls.kept(page, _spells()) == blank(page.filters) | {cf.FORM: "Ignem"}


def test_a_missing_or_old_settings_file_loads_cleanly() -> None:
    page = pls.SAGA_CONTENT_SPELLS
    entries = _spells()
    assert not settings.settings_path().exists()
    assert pls.kept(page, entries) == blank(page.filters)
    # A settings file from before page lists kept filters.
    settings.save_settings({"theme": "Scriptorium"})
    assert pls.kept(page, entries) == blank(page.filters)
    for damaged in ([], {page.key: "Ignem"}, "x"):
        settings.save_settings({"page_filters": damaged})
        assert pls.kept(page, entries) == blank(page.filters)
    settings.settings_path().write_text("{not json", encoding="utf-8")
    assert pls.kept(page, entries) == blank(page.filters)


def test_a_settings_file_that_cannot_be_written_leaves_the_filters_unkept() -> None:
    # Another copy of the app or a sync client may hold the file: the
    # filters still apply, they just aren't kept.
    path = settings.settings_path()
    path.mkdir(parents=True)
    page = pls.SAGA_CONTENT_SPELLS
    pls.keep(page, blank(page.filters) | {cf.FORM: "Ignem"})
    assert pls.kept(page, _spells()) == blank(page.filters)


def test_a_level_range_is_saved_as_plain_json() -> None:
    page = pls.SAGA_CONTENT_SPELLS
    pls.keep(page, blank(page.filters) | {cf.LEVEL: (None, 25)})
    saved = json.loads(settings.settings_path().read_text(encoding="utf-8"))
    assert saved["page_filters"][page.key][cf.LEVEL] == [None, 25]
