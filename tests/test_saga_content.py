"""The Saga Content view: the saga's own sources, and the shared catalogs
and single entries it hides from its pickers."""

from dataclasses import asdict

from support import strip_markup

from ars_magica_manager import catalog, sourcebooks, traditions
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager import house_rules as hr
from ars_magica_manager import saga_content as sc
from ars_magica_manager.commands import Choose
from ars_magica_manager.forms import saga_content as scf
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.models import Character, Saga, SagaSource
from ars_magica_manager.rules.vf_eligibility import VirtueFlawChooser


def _house_rule(saga: Saga, name: str, source: str = "") -> hr.Entry:
    hr.add(
        saga,
        hr.CHARACTER,
        {
            "name": name,
            "type": "Virtue",
            "tier": "Minor",
            "category": "General",
            "repeatable": False,
            "description": "",
            "source": source,
        },
    )
    return saga.custom_virtues_flaws[-1]


def _ids(entries) -> set[str]:
    return {e.id for e in entries}


# -- the saga's own sources --


def test_an_old_save_has_no_sources_and_hides_nothing():
    saga = Saga.from_dict({"id": "s", "name": "S"})
    assert (saga.sources, saga.hidden_catalogs, saga.hidden_entries) == ([], [], {})
    saga.sources.append(SagaSource("HR", "Ours"))
    again = Saga.from_dict(asdict(saga))
    assert again.sources == [SagaSource("HR", "Ours")]


def test_a_source_is_a_book_its_house_rules_cite():
    saga = Saga(id="s", name="S", books_in_play=[])
    assert sc.source_problem(saga, {"abbreviation": "Covenants"})
    assert sc.source_problem(saga, {"abbreviation": "hohtl"})  # another spelling
    source = sc.add_source(saga, {"abbreviation": " HR ", "title": "Ours"})
    assert source.abbreviation == "HR"
    assert saga.books_in_play == ["HR"]  # a new source starts in play
    assert sc.source_problem(saga, {"abbreviation": "hr"})  # taken
    assert sc.source_problem(saga, {"abbreviation": "HR"}, existing=source) is None
    assert sc.every_book(saga)[-1] == "HR"

    entry = _house_rule(saga, "Storm-Touched", source="HR")
    catalog.use_saga(saga)
    assert entry.id in _ids(catalog.load_virtue_flaw_catalog())
    assert sourcebooks.in_play(entry.source, sourcebooks.saga_books(saga))
    # Out of play, like a book: its entries leave the pickers.
    sc.set_books_in_play(saga, [])
    assert not sourcebooks.in_play(entry.source, sourcebooks.saga_books(saga))
    assert "(not in play)" in hr.detail_text(saga, (hr.CHARACTER, entry))

    # A new abbreviation goes with the entries citing it, in play or not.
    sc.set_books_in_play(saga, ["HR"])
    sc.update_source(saga, source, {"abbreviation": "OHR", "title": "Ours"})
    assert [e.id for e in hr.citing(saga, "OHR")] == [entry.id]
    assert saga.books_in_play == ["OHR"]
    assert [e.name for e in hr.citing(saga, "OHR")] == ["Storm-Touched"]


def test_every_book_and_source_in_play_is_stored_as_every_book():
    saga = Saga(id="s", name="S")
    sc.add_source(saga, {"abbreviation": "HR"})
    assert saga.books_in_play is None  # every book, sources included
    sc.set_books_in_play(saga, sourcebooks.SUPPLEMENTS)  # all but HR
    assert saga.books_in_play == list(sourcebooks.SUPPLEMENTS)
    assert not sc.is_in_play(saga, "HR")
    sc.set_books_in_play(saga, [*sourcebooks.SUPPLEMENTS, "HR"])
    assert saga.books_in_play is None


# -- hidden catalogs and entries --


def test_a_hidden_entry_leaves_the_pickers_and_comes_back():
    saga = Saga(id="s", name="S")
    athletics = next(a for a in catalog.load_ability_catalog() if a.name == "Athletics")
    sc.hide_entry(saga, "abilities", athletics.id)
    assert catalog.hidden(athletics)
    assert [e.name for _, e in sc.hidden_entries(saga)] == ["Athletics"]
    sc.show_entry(saga, "abilities", athletics.id)
    assert saga.hidden_entries == {}
    assert not catalog.hidden(athletics)


def test_why_a_picker_leaves_an_entry_out():
    saga = Saga(id="s", name="S", books_in_play=["Covenants"])
    entries = catalog.load_shape_material_catalog()
    hearth, book, platinum = (
        next(e for e in entries if e.name == name)
        for name in ("Hearth", "Book", "Platinum")
    )
    sc.hide_entry(saga, "shapes_materials", hearth.id)
    books = sourcebooks.saga_books(saga)
    assert catalog.why_not_offered(book, books) == ""
    assert catalog.why_not_offered(hearth, books) == "hidden in this saga"
    assert catalog.why_not_offered(platinum, books) == "book not in play"


def test_a_hidden_catalog_keeps_the_sagas_own_entries():
    saga = Saga(id="s", name="S")
    own = _house_rule(saga, "Storm-Touched")
    sc.set_catalog_shown(saga, "virtues_flaws", False)
    assert saga.hidden_catalogs == ["virtues_flaws"]
    entries = catalog.load_virtue_flaw_catalog()
    assert [e.id for e in entries if not catalog.hidden(e)] == [own.id]
    # Other catalogs are untouched.
    assert not any(catalog.hidden(a) for a in catalog.load_ability_catalog())
    shared = next(e for e in entries if e.id != own.id)
    assert VirtueFlawChooser().refusal(shared) == "hidden in this saga"
    sc.set_catalog_shown(saga, "virtues_flaws", True)
    assert saga.hidden_catalogs == []
    assert not catalog.hides_any()


def test_the_rows_say_what_is_offered():
    saga = Saga(id="s", name="S", books_in_play=["Covenants"])
    sc.set_catalog_shown(saga, "spells", False)
    assert sc.catalog_row(saga, "spells").startswith("Spells")
    assert "[dim]no" in sc.catalog_row(saga, "spells")
    assert sc.book_row(saga, sourcebooks.CORE).startswith("always")
    assert sc.book_row(saga, "Covenants").startswith("yes")
    assert "[dim]no" in sc.book_row(saga, "HoH:TL")


def test_the_details_say_what_a_source_catalog_and_hidden_entry_are():
    saga = Saga(id="s", name="S")
    source = sc.add_source(saga, {"abbreviation": "HR", "title": "Ours"})
    assert sc.source_detail(saga, source) == (
        "[b]Ours[/] (HR)\nIn play. Cited by: (no entry yet)"
    )
    _house_rule(saga, "Storm-Touched", source="HR")
    assert "Cited by: Storm-Touched" in sc.source_detail(saga, source)

    athletics = next(a for a in catalog.load_ability_catalog() if a.name == "Athletics")
    sc.hide_entry(saga, "abilities", athletics.id)
    detail = sc.catalog_detail(saga, "abilities")
    assert "offered in this saga's pickers" in detail
    assert detail.endswith("Single entries hidden: 1.")
    sc.set_catalog_shown(saga, "abilities", False)
    assert "not offered: pickers list only" in sc.catalog_detail(saga, "abilities")
    hidden = sc.hidden_detail(sc.hidden_entries(saga)[0])
    assert hidden.startswith(f"[b]Athletics[/]\n{sc.CATALOGS['abilities'].label}, ")
    assert "Hidden in this saga." in hidden


def test_a_traditions_details_say_what_it_adds_and_whether_it_is_offered():
    saga = Saga(id="s", name="S")
    tradition = next(t for t in traditions.in_play(saga) if t.abilities)
    text = sc.tradition_text(saga, tradition)
    assert text.startswith(f"[b]{tradition.name}[/] (")
    assert "[b]Adds:[/] " in text
    on = traditions.is_on(saga, tradition.id)
    assert text.endswith(
        "Offered: characters can join it."
        if on
        else "Not offered: turn it on to let characters join it."
    )
    scf.toggle_tradition(saga, tradition.id).apply()
    assert sc.tradition_text(saga, tradition).endswith(
        "Not offered: turn it on to let characters join it."
        if on
        else "Offered: characters can join it."
    )
    saga.books_in_play = []
    assert "out of play: put it in play on Books in Play." in sc.tradition_text(
        saga, tradition
    )


def test_a_hidden_catalog_leaves_only_the_sagas_own_in_its_picker():
    companion = Character(id="c", name="Alys", type="companion")
    saga = Saga(id="s", name="S", characters=[companion])
    own = _house_rule(saga, "Storm-Touched")
    sc.set_catalog_shown(saga, "virtues_flaws", False)
    add = virtue_forms.virtue_flaw_ops(saga, companion, "Virtue").add
    assert add is not None
    step = add()
    assert isinstance(step, Choose)
    assert [c.value.id for c in step.choices()] == [own.id]


# -- the view --


def test_hide_an_entry_offers_its_catalogs_own_filters():
    """Hide an entry lists a catalog's entries under that catalog's name in
    the registry, each with its value for every filter there, so its
    filters are the ones the catalog's own picker offers."""
    saga = Saga(id="s", name="S")
    for key in sc.CATALOGS:
        step = scf.hide_entry_choose(saga, key)
        wanted = {f.name for f in cf.CATALOGS[key].filters}
        first = step.choices()[0]

        assert step.catalog == key
        assert wanted <= {name for name, _ in first.facets}, key


def test_hide_an_entrys_details_and_search_name_its_book_in_full():
    """The details name the book as the Book filter does, with its page
    where known, and typing its title finds the entry, as the search hint
    ("by name or book") says."""
    alexandrite = next(
        e for e in catalog.load_shape_material_catalog() if e.name == "Alexandrite"
    )
    choice = scf.entry_choice(alexandrite, "shapes_materials")
    assert strip_markup(choice.detail) == (
        "Source: Houses of Hermes: Mystery Cults, p. 137"
    )
    assert "Houses of Hermes: Mystery Cults" in choice.search
    # A catalog that keeps no page gives the book alone.
    lab = next(e for e in catalog.load_lab_virtue_flaw_catalog() if e.source == "HP")
    lab_choice = scf.entry_choice(lab, "lab_virtues_flaws")
    assert strip_markup(lab_choice.detail) == "Source: Hermetic Projects"
