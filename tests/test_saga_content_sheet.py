"""The Saga Content page's figures (saga_content_sheet), without a
front-end."""

from __future__ import annotations

import json
from dataclasses import asdict

from sagas import _sample_saga_with_covenant

from ars_magica_manager import book_overviews, catalog, packs, sourcebooks
from ars_magica_manager import house_rules as hr
from ars_magica_manager import players as pl
from ars_magica_manager import saga_content as sc
from ars_magica_manager import sessions as ss
from ars_magica_manager import spells as spl
from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.forms import goods as goods_forms
from ars_magica_manager.forms import saga_content as scf
from ars_magica_manager.models import GoodDef, MysteryCult, Saga, Session, Spell
from ars_magica_manager.sheets import saga_content as scs


def _saga():
    saga = _sample_saga_with_covenant()
    catalog.use_saga(saga)
    return saga


def test_every_book_is_a_card_marked_in_play_or_not():
    saga = _saga()
    sc.add_source(saga, {"abbreviation": "RhT", "title": "Rhine Homebrew"})
    sc.set_books_in_play(saga, ["RhT"])
    cards = {c.book: c for c in scs.book_cards(saga)}
    assert cards[sourcebooks.CORE].state == scs.ALWAYS
    assert (cards["RhT"].state, cards["RhT"].own) == (scs.IN_PLAY, True)
    assert cards[sourcebooks.SUPPLEMENTS[0]].state == scs.OUT_OF_PLAY
    assert scs.sources_table(saga).rows == [["RhT", "Rhine Homebrew", "0"]]


def test_the_sessions_list_planned_soonest_first_then_played_newest():
    saga = _saga()
    saga.sessions = [
        Session("old", real_date="2026-10-03", played=True),
        Session("later", real_date="2026-12-19"),
        Session("new", real_date="2026-11-21", played=True),
        Session("soon", real_date="2026-12-05"),
    ]
    by_id = {s.id: s for s in saga.sessions}
    table = scs.sessions_table(saga)
    assert table.columns == ["Date", "Game date", "Status", "Storyguide"]
    order = [s.id for s in ss.in_order(saga)]
    assert order == ["soon", "later", "new", "old"]
    assert table.rows == [ss.row_cells(saga, by_id[i]) for i in order]


def test_the_catalogs_count_their_entries_and_what_is_hidden():
    saga = _saga()
    spell = catalog.load_spell_catalog()[0]
    sc.hide_entry(saga, "spells", spell.id)
    sc.set_catalog_shown(saga, "abilities", False)
    rows = {row[0]: row for row in scs.catalogs_table(saga).rows}
    assert rows["Spells"][3] == "1"
    assert rows["Abilities"][1] == "No"
    assert scs.hidden_table(saga).rows == [[spell.name, "Spells"]]


def test_house_rules_are_cards_that_cost_or_give_points():
    saga = _saga()
    for name, kind_type in (("Roman Cellars", "Boon"), ("Ravens", "Hook")):
        hr.add(
            saga,
            hr.COVENANT,
            {"name": name, "type": kind_type, "tier": "Minor", "category": "Site"},
        )
    cellars, ravens = scs.house_rule_cards(saga)
    assert (cellars.kind, cellars.gives, cellars.points) == (
        "Covenant",
        False,
        "Minor Boon: costs 1 point",
    )
    assert ravens.gives


def test_a_spell_row_sorts_a_general_spell_by_number():
    saga = _saga()
    general = Spell("s1", "Wizard's Reach", "Rego", "Vim", None, ritual=True)
    (row,) = scs.spell_rows(saga, [general])
    assert (row.level, row.level_text, row.arts, row.ritual) == (
        None,
        "Gen",
        "ReVi",
        True,
    )


def test_the_players_say_whom_they_play():
    saga = _saga()
    player = pl.add(saga, {"name": "Alex", "passcode": "x"})
    saga.characters[0].background.player_ids = [player.id]
    assert scs.players_table(saga).rows == [["Alex", "Player", saga.characters[0].name]]


def test_a_card_counts_what_its_book_brings_leaving_out_the_zeros():
    saga = _saga()
    sc.add_source(saga, {"abbreviation": "RhT", "title": "Rhine Homebrew"})
    hr.add(
        saga,
        hr.CHARACTER,
        {"name": "Ours", "type": "Virtue", "tier": "Minor", "source": "RhT"},
    )
    cards = {c.book: c for c in scs.book_cards(saga)}
    lab = sum(
        "Covenants" in sourcebooks.books_of(e.source)
        for e in sc.CATALOGS["lab_virtues_flaws"].shared()
    )
    covenants = cards["Covenants"].brings
    assert covenants.startswith(f"{lab} Laboratory Virtues & Flaws, ")
    assert "1 optional rule," in covenants and "kinds of book" in covenants
    assert not any(part.startswith("0 ") for part in covenants.split(", "))
    # A book with nothing in the app's catalogs or rules says nothing.
    assert cards["HtM"].brings == ""
    # A saga source counts the saga's own entries citing it.
    assert cards["RhT"].brings == "1 Virtue or Flaw"


def test_the_counts_list_each_catalog_once_for_every_card(monkeypatch):
    saga = _saga()
    calls: dict[str, int] = {}

    def counted(key, shared):
        def listing():
            calls[key] = calls.get(key, 0) + 1
            return shared()

        return listing

    for key, info in list(sc.CATALOGS.items()):
        monkeypatch.setitem(
            sc.CATALOGS,
            key,
            sc.SagaCatalog(info.key, info.label, counted(key, info.shared)),
        )
    scs.book_cards(saga)
    assert calls == dict.fromkeys(sc.CATALOGS, 1)


def test_every_supplement_is_in_exactly_one_group():
    grouped = [book for _, _, books in sourcebooks.BOOK_GROUPS for book in books]
    twice = sorted({b for b in grouped if grouped.count(b) > 1})
    missing = [b for b in sourcebooks.SUPPLEMENTS if b not in grouped]
    assert (twice, missing) == ([], [])
    # The core book has a group of its own, before them.
    assert sourcebooks.CORE not in grouped


def test_the_cards_come_grouped_core_book_first_and_saga_sources_last():
    saga = _saga()
    sc.add_source(saga, {"abbreviation": "RhT", "title": "Rhine Homebrew"})
    groups = scs.book_groups(saga, scs.book_cards(saga))
    assert [c.book for c in groups[0].cards] == [sourcebooks.CORE]
    assert (groups[1].heading, groups[1].subheading) == (
        "The Order",
        "Houses of Hermes",
    )
    assert [c.book for c in groups[1].cards] == ["HoH:TL", "HoH:MC", "HoH:S"]
    assert (groups[-1].heading, [c.book for c in groups[-1].cards]) == (
        "The Saga's Own Sources",
        ["RhT"],
    )
    tribunals = next(g for g in groups if g.heading == "Tribunals")
    # Books not yet in the app are skipped; SiS sits beside B&S.
    assert [c.book for c in tribunals.cards][-2:] == ["B&S", "SiS"]
    shown = [c.book for g in groups for c in g.cards]
    assert sorted(shown) == sorted(sc.every_book(saga))


def test_a_card_switch_sets_one_book_and_leaves_the_others():
    saga = _saga()
    sc.set_books_in_play(saga, ["Covenants", "HP"])
    scf.set_book_state(saga, "RoP:F", scs.CONTENT_ONLY).apply()
    assert (saga.books_in_play, saga.content_only) == (
        ["Covenants", "HP", "RoP:F"],
        ["RoP:F"],
    )
    cards = {c.book: c.state for c in scs.book_cards(saga)}
    assert (cards["RoP:F"], cards["HP"]) == (scs.CONTENT_ONLY, scs.IN_PLAY)
    scf.set_book_state(saga, "RoP:F", scs.IN_PLAY).apply()
    scf.set_book_state(saga, "Covenants", scs.OUT_OF_PLAY).apply()
    assert (saga.books_in_play, saga.content_only) == (["HP", "RoP:F"], [])


def test_a_group_switch_sets_every_book_in_it_and_clears_mixed():
    saga = _saga()
    sc.set_books_in_play(saga, ["RoP:F"])
    realms = next(
        g
        for g in scs.book_groups(saga, scs.book_cards(saga))
        if "RoP:F" in [c.book for c in g.cards]
    )
    assert scs.group_state(realms.cards) == scs.MIXED
    books = [c.book for c in realms.cards]
    scf.set_books_state(saga, books, scs.CONTENT_ONLY).apply()
    regrouped = {
        (g.heading, g.subheading): g
        for g in scs.book_groups(saga, scs.book_cards(saga))
    }
    assert (
        scs.group_state(regrouped[realms.heading, realms.subheading].cards)
        == scs.CONTENT_ONLY
    )
    assert sc.book_state(saga, "HP") == scs.OUT_OF_PLAY
    scf.set_books_state(saga, books, scs.OUT_OF_PLAY).apply()
    assert (saga.books_in_play, saga.content_only) == ([], [])


def test_all_books_counts_the_saga_sources():
    saga = _saga()
    sc.add_source(saga, {"abbreviation": "HR", "title": "Our rules"})
    sc.set_books_in_play(saga, [*sourcebooks.SUPPLEMENTS])
    assert scs.group_state(scs.book_cards(saga)) == scs.MIXED
    scf.set_books_state(saga, sc.every_book(saga), scs.CONTENT_ONLY).apply()
    assert sc.book_state(saga, "HR") == scs.IN_PLAY
    assert scs.group_state(scs.book_cards(saga)) == scs.CONTENT_ONLY


def test_all_books_skips_the_core_book_and_a_packs_book():
    saga = _saga()
    sc.set_books_in_play(saga, [])
    packs.after_import(saga, {"book": "GotF", "name": "The Rhine Tribunal"})
    every = [c.book for c in scs.switched(scs.book_cards(saga))]
    assert "DE" not in every and "GotF" not in every
    assert scs.group_state(scs.book_cards(saga)) == scs.OUT_OF_PLAY
    scf.set_books_state(saga, every, scs.CONTENT_ONLY).apply()
    states = {c.book: c.state for c in scs.book_cards(saga)}
    assert (states["DE"], states["GotF"], states["HP"]) == (
        scs.ALWAYS,
        scs.IN_PLAY,
        scs.CONTENT_ONLY,
    )
    assert scs.group_state(scs.book_cards(saga)) == scs.CONTENT_ONLY


def test_a_books_details_name_its_state():
    saga = _saga()
    sc.set_books_in_play(saga, ["HP"])
    sc.set_book_states(saga, {"HP": sc.CONTENT_ONLY})
    assert "Content only." in scs.book_text(saga, "HP")
    assert "Out of play." in scs.book_text(saga, "GotF")


def test_a_saga_source_set_content_only_goes_in_play():
    saga = _saga()
    sc.add_source(saga, {"abbreviation": "RhT", "title": "Rhine"})
    sc.set_books_in_play(saga, [])
    scf.set_book_state(saga, "RhT", scs.CONTENT_ONLY).apply()
    assert (sc.book_state(saga, "RhT"), saga.content_only) == (scs.IN_PLAY, [])


def test_a_packs_book_stays_in_play_while_its_pack_is_in_the_saga():
    saga = _saga()
    sc.set_books_in_play(saga, ["HP"])
    packs.after_import(saga, {"book": "GotF", "name": "The Rhine Tribunal"})
    card = {c.book: c for c in scs.book_cards(saga)}["GotF"]
    assert (card.state, card.pack) == (scs.IN_PLAY, "The Rhine Tribunal")
    scf.set_book_state(saga, "GotF", scs.OUT_OF_PLAY).apply()
    scf.set_book_state(saga, "GotF", scs.CONTENT_ONLY).apply()
    assert sc.book_state(saga, "GotF") == scs.IN_PLAY
    loaded = Saga.from_dict(json.loads(json.dumps(asdict(saga))))
    assert loaded.pack_books == {"GotF": "The Rhine Tribunal"}


def test_a_content_only_book_taken_out_of_play_leaves_content_only():
    saga = _saga()
    sc.set_books_in_play(saga, ["HP"])
    scf.set_book_state(saga, "HP", scs.CONTENT_ONLY).apply()
    scf.set_book_state(saga, "HP", scs.OUT_OF_PLAY).apply()
    assert (saga.books_in_play, saga.content_only) == ([], [])
    assert {c.book: c.state for c in scs.book_cards(saga)}["HP"] == scs.OUT_OF_PLAY


def test_traditions_are_grouped_by_book_and_out_of_play_books_greyed():
    saga = _saga()
    sc.set_books_in_play(saga, ["HMRE"])
    groups = {g.book: g for g in scs.tradition_groups(saga)}
    assert groups["HMRE"].in_play and groups["HMRE"].state == scs.ALL_OFFERED
    assert groups["RoP:D"].state == scs.BOOK_OUT
    # A tradition of two books sits under the one in play: Faerie Doctors
    # (RoP:F; DE) under the core book while Faerie is out.
    assert "trad_faerie_doctors" in [r.id for r in groups["DE"].rows]
    scf.toggle_tradition(saga, "trad_vitkir").apply()
    groups = {g.book: g for g in scs.tradition_groups(saga)}
    assert groups["HMRE"].state == scs.SOME_OFFERED
    scf.toggle_tradition_book(saga, "HMRE").apply()
    assert scs.tradition_groups(saga)[0].book == "DE"
    assert {g.book: g for g in scs.tradition_groups(saga)}["HMRE"].state == (
        scs.ALL_OFFERED
    )
    scf.toggle_tradition_book(saga, "HMRE").apply()
    groups = {g.book: g for g in scs.tradition_groups(saga)}
    assert groups["HMRE"].state == scs.NONE_OFFERED
    assert sc.traditions_title(saga).startswith("Traditions Offered (")


def test_a_content_only_books_traditions_are_greyed_like_an_out_of_play_book():
    saga = _saga()
    sc.set_books_in_play(saga, ["HMRE"])
    sc.set_book_states(saga, {"HMRE": sc.CONTENT_ONLY})
    group = {g.book: g for g in scs.tradition_groups(saga)}["HMRE"]
    assert not group.in_play and group.state == scs.BOOK_OUT


def _sourced_saga():
    """A saga with its own source, HR, cited by a House Rule, a spell, a
    good and a Mystery Cult."""
    saga = _saga()
    sc.add_source(saga, {"abbreviation": "HR", "title": "Our rules"})
    hr.add(
        saga,
        hr.CHARACTER,
        {"name": "Ours", "type": "Virtue", "tier": "Minor", "source": "HR"},
    )
    spell = spl.add_own_spell(saga, "Spark", "Creo", "Ignem")
    spell.source = "HR"
    saga.custom_goods.append(GoodDef(id="custom_good_salt", name="Salt", source="HR"))
    saga.custom_cults.append(
        MysteryCult(
            id="custom_cult_ours", name="The Ours", lore="Ours Lore", source="HR"
        )
    )
    catalog.use_saga(saga)
    return saga


def test_everything_of_the_sagas_own_can_cite_a_source():
    saga = _sourced_saga()
    assert sorted(e.name for e in hr.citing(saga, "HR")) == [
        "Ours",
        "Salt",
        "Spark",
        "The Ours",
    ]
    assert scs.sources_table(saga).rows == [["HR", "Our rules", "4"]]
    card = next(c for c in scs.book_cards(saga) if c.book == "HR")
    assert card.brings == "1 Virtue or Flaw, 1 spell, 1 Good, 1 Mystery Cult"
    # Renaming the source carries to all of them.
    sc.update_source(saga, saga.sources[0], {"abbreviation": "HR2", "title": "x"})
    assert len(hr.citing(saga, "HR2")) == 4 and not hr.citing(saga, "HR")


def test_a_spell_good_and_cult_go_out_of_play_with_their_source():
    saga = _sourced_saga()
    spell = next(s for s in saga.spells if s.name == "Spark")
    assert spl.out_of_play(saga, spell) == ""
    sc.set_books_in_play(saga, [])  # the core book only: HR out
    assert spl.out_of_play(saga, spell) == "source not in play"
    # A spell of the saga's own citing a book stays in play.
    spell.source = "HP"
    assert spl.out_of_play(saga, spell) == ""
    assert sourcebooks.own_source_out(saga, "HR")
    assert not sourcebooks.own_source_out(saga, "HP")
    names = [row[0] for row in goods_forms.table(saga).rows]
    assert any("Salt (not in play)" in name for name in names)
    cult = catalog.load_tradition_catalog_by_id()["custom_cult_ours"]
    assert cult.source == "HR"


def test_a_source_a_spell_cites_cant_be_deleted():
    saga = _sourced_saga()
    for kind, entry in hr.all_entries(saga):
        hr.remove(saga, kind, entry)
    saga.custom_goods.clear()
    saga.custom_cults.clear()
    refused = scf.source_ops(saga).remove(0)
    assert isinstance(refused, Refuse) and "Spark" in refused.why


def test_move_to_source_moves_the_ticked_house_rules():
    saga = _saga()
    sc.add_source(saga, {"abbreviation": "HR", "title": "Our rules"})
    for name in ("One", "Two"):
        hr.add(saga, hr.CHARACTER, {"name": name, "type": "Virtue", "tier": "Minor"})
    form = scf.move_to_source(saga)
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()}
    assert form.validate is not None
    assert form.validate(values) == "Tick at least one entry to move."
    values[f"{scf.MOVE_KEY}1"] = True
    form.apply(values)
    assert [e.source for _, e in hr.all_entries(saga)] == ["", "HR"]
    # With no source to move to, there is nothing to do.
    assert isinstance(scf.move_to_source(_saga()), Refuse)


def test_a_spells_source_column_names_its_saga_source():
    saga = _sourced_saga()
    spark = next(s for s in saga.spells if s.name == "Spark")
    plain = spl.add_own_spell(saga, "Plain", "Creo", "Ignem")
    rows = {r.name: r.source for r in scs.spell_rows(saga, [spark, plain])}
    assert rows == {"Spark": "HR", "Plain": "Saga"}
    assert spl.row_label(saga, spark).rstrip().endswith("HR")


def test_every_book_has_a_short_overview_entry():
    assert set(book_overviews.OVERVIEWS) == set(sourcebooks.SOURCEBOOKS)
    too_long = [b for b, v in book_overviews.OVERVIEWS.items() if len(v.split()) > 60]
    assert too_long == []
    assert book_overviews.overview("MC") == book_overviews.NONE_YET


def test_a_books_details_say_what_it_is_holds_and_adds():
    saga = _saga()
    text = scs.book_text(saga, "Covenants")
    assert book_overviews.overview("Covenants") in text
    assert "[b]Holds:[/] " in text and "Boons & Hooks" in text
    assert "[b]Optional rules:[/] Extended book Quality" in text
    assert "[b]Kinds of book:[/] Commentary" in text
    # The core book lists its optional rules, not the game's own seasons.
    core = scs.book_text(saga, sourcebooks.CORE)
    assert "Optional rules" in core and "Season activities" not in core
    assert "No overview yet." in scs.book_text(saga, "MC")


def test_a_saga_sources_details_say_what_cites_it():
    saga = _sourced_saga()
    text = scs.book_text(saga, "HR")
    assert "[b]Cited by:[/] Ours, Spark, Salt, The Ours" in text
    assert "1 spell" in text and "overview" not in text
