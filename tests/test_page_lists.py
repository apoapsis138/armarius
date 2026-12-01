"""Page lists on the filter bar: each declares its filters as a picker
does, and keeps the ones chosen (never its search) in the app settings
file, keyed by page list, so they come back after a restart."""

from __future__ import annotations

import json

import pytest
from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import catalog_filters as cf
from ars_magica_manager import hosting, settings
from ars_magica_manager import page_lists as pls
from ars_magica_manager import spells as spl
from ars_magica_manager.commands import Choice, blank
from ars_magica_manager.models import KnownSpell


def _spells() -> list[Choice]:
    saga = _sample_saga_with_covenant()
    return pls.spell_entries(saga, spl.all_spells(saga))


def test_the_spell_lists_take_the_spells_catalogs_filters() -> None:
    for page in (pls.SAGA_CONTENT_SPELLS, pls.CHARACTER_SPELLS):
        assert page.filters == cf.CATALOGS["spells"].filters
        assert page.things == "spells"
    assert set(pls.PAGE_LISTS) == {
        pls.SAGA_CONTENT_SPELLS.key,
        pls.CHARACTER_SPELLS.key,
    }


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


def test_a_players_hosted_copy_neither_keeps_nor_reads_the_filters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A copy hosted for a player (browser or SSH) runs on the storyguide's
    # computer: the settings file there is the storyguide's own.
    page = pls.SAGA_CONTENT_SPELLS
    entries = _spells()
    theirs = blank(page.filters) | {cf.FORM: "Ignem"}
    pls.keep(page, theirs)
    monkeypatch.setenv(hosting.TRANSPORT_VAR, "web")
    assert pls.kept(page, entries) == blank(page.filters)
    pls.keep(page, blank(page.filters) | {cf.FORM: "Vim"})
    monkeypatch.delenv(hosting.TRANSPORT_VAR)
    assert pls.kept(page, entries) == theirs


def test_a_level_range_is_saved_as_plain_json() -> None:
    page = pls.SAGA_CONTENT_SPELLS
    pls.keep(page, blank(page.filters) | {cf.LEVEL: (None, 25)})
    saved = json.loads(settings.settings_path().read_text(encoding="utf-8"))
    assert saved["page_filters"][page.key][cf.LEVEL] == [None, 25]
