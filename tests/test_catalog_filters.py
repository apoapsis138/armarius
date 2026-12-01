"""The catalog filter registry: each catalog's standard filters and
headings, declared once in the core, and what each kind of filter lets
through. Add a spell is the first catalog picker drawn from it."""

from __future__ import annotations

from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import arts, catalog, commands, models, sourcebooks
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager.commands import Choice, Choose
from ars_magica_manager.forms import ability as ability_forms
from ars_magica_manager.forms import activity as activity_forms
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.forms import device as device_forms
from ars_magica_manager.forms import familiar as familiar_forms
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.forms import spell_guideline as guideline_forms
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.forms import worksheet as worksheet_forms
from ars_magica_manager.models import Character, Familiar, Saga, Spell
from ars_magica_manager.rules import activity_groups as groups
from ars_magica_manager.rules import spell_guidelines as sg


def _add_a_spell() -> tuple[Saga, Character, Choose]:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    ops = spell_forms.known_spell_ops(saga, magus)
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Choose)
    return saga, magus, step


def test_add_a_spell_has_the_spells_catalogs_five_filters_headed_by_form():
    _, _, step = _add_a_spell()
    assert [f.name for f in commands.bar(step, step.choices())] == [
        "Technique",
        "Form",
        "Level",
        "Type",
        "Book",
    ]
    headings = list(dict.fromkeys(commands.heading(step, c) for c in step.choices()))
    # The ten Hermetic Forms in the book's order, then any other a
    # supplement's spell is of (Aethera).
    assert headings[: len(arts.FORMS)] == list(arts.FORMS)
    assert len(headings) == len(set(headings))


def _listed(saga: Saga, step: Choose, **wanted: object) -> list[Spell]:
    """The spells Add a spell lists with `wanted` chosen in its bar."""
    entries = step.choices()
    filters = commands.bar(step, entries)
    chosen = {**commands.blank(filters), **wanted}
    found = [
        catalog.find_spell(saga, c.value)
        for c in entries
        if commands.passes(c, chosen, filters)
    ]
    return [s for s in found if s is not None]


def test_facets_and_a_level_range_each_narrow_add_a_spell():
    saga, _, step = _add_a_spell()

    def _passing(**wanted: object) -> list[Spell]:
        return _listed(saga, step, **wanted)

    every = _passing()
    assert len(every) == len(step.choices())
    creo_ignem = _passing(Technique="Creo", Form="Ignem")
    assert creo_ignem and all(
        (s.technique, s.form) == ("Creo", "Ignem") for s in creo_ignem
    )
    # From and to are both kept in; a General spell, learnt at any level
    # (DE p. 313), stays listed.
    ten_to_twenty = _passing(Level=(10, 20))
    assert {s.level for s in ten_to_twenty} == {None, 10, 15, 20}
    up_to_five = _passing(Level=(None, 5))
    assert up_to_five and all(s.level is None or s.level <= 5 for s in up_to_five)
    # A spell is Formulaic or Ritual, "either type of spell" (ArM5 DE p. 213;
    # Errata p. 10); either can be listed alone.
    rituals = _passing(Type="Ritual")
    assert rituals and all(s.ritual for s in rituals)
    formulaic = _passing(Type="Formulaic")
    assert formulaic and not any(s.ritual for s in formulaic)
    assert len(rituals) + len(formulaic) == len(every)
    combined = _passing(Form="Vim", Type="Ritual", Level=(20, 40))
    assert combined and all(
        s.form == "Vim" and s.ritual and (s.level is None or 20 <= s.level <= 40)
        for s in combined
    )


def test_general_spells_stay_listed_whatever_level_range_is_set():
    # A General spell "may be learned at any level of difficulty" (ArM5 DE
    # p. 313), so a level range never hides one: not in Add a spell, not
    # on a page list.
    saga, _, step = _add_a_spell()
    general = {s.id for s in catalog.load_spell_catalog() if s.level is None}
    offered = {c.value for c in step.choices()}
    assert general & offered
    for wanted in ((10, 20), (None, 5), (50, None), (100, 100)):
        listed = {s.id for s in _listed(saga, step, Level=wanted)}
        assert general & offered <= listed, wanted


def test_a_reversed_level_range_is_a_problem_and_passes_nothing():
    level = cf.LevelRange(cf.LEVEL)
    filters = (cf.Facet(cf.FORM), level, cf.Tick(cf.RITUAL))
    reversed_range = {cf.FORM: None, cf.LEVEL: (20, 10), cf.RITUAL: False}
    assert level.problem((20, 10)) == "The lowest level is above the highest."
    assert cf.problem(filters, reversed_range) == cf.REVERSED_RANGE
    for fine in ((10, 20), (10, 10), (None, 5), (5, None), level.blank):
        assert cf.problem(filters, {**reversed_range, cf.LEVEL: fine}) == ""
    # Not even a General spell, which passes any range (ArM5 DE p. 313).
    assert not level.passes("", (20, 10))
    assert not level.passes("15", (20, 10))


def test_a_label_cut_to_a_width_keeps_its_start_and_its_bracketed_end():
    clash = "Covenant: Rabenstein (2)"
    assert cf.cut_label(clash, 30) == clash
    assert cf.cut_label(clash, len(clash)) == clash
    cut = cf.cut_label(clash, 13)
    assert cut == "Cove…tein (2)" and len(cut) == 13
    # With no part in brackets, the middle goes.
    assert cf.cut_label("Ars Magica Fifth Edition", 11) == "Ars M…ition"
    # Too narrow for the bracketed part and more: the middle goes all the same.
    assert cf.cut_label(clash, 5) == "Co…2)"
    assert cf.cut_label(clash, 1) == "…"
    assert cf.cut_label(clash, 0) == ""


def test_show_everything_lists_spells_out_of_play_with_why_but_not_those_known():
    saga, magus, step = _add_a_spell()
    known = {k.spell_id for k in magus.spells_known}
    saga.books_in_play = [sourcebooks.CORE]
    out_of_play = next(
        s.id
        for s in catalog.load_spell_catalog()
        if s.source != sourcebooks.CORE and s.id not in known
    )
    assert step.others is not None
    why = {c.value: c.label for c in step.others()}
    assert "(book not in play)" in why[out_of_play]
    # A spell the magus knows already is neither offered nor listed.
    assert not known & why.keys()
    assert not known & {c.value for c in step.choices()}


def test_show_everything_keeps_each_form_under_one_heading():
    saga, _, step = _add_a_spell()
    saga.books_in_play = [sourcebooks.CORE]
    assert step.others is not None
    every = [*step.choices(), *step.others()]
    runs = [commands.heading(step, every[i]) for i in commands.in_headings(step, every)]
    starts = [h for i, h in enumerate(runs) if i == 0 or runs[i - 1] != h]
    assert starts[: len(arts.FORMS)] == list(arts.FORMS)
    assert len(starts) == len(set(starts))
    # Headed by Form, an extra spell joins its Form, not "Not offered".
    offered = len(step.choices())
    assert commands.NOT_OFFERED not in {
        commands.heading(step, every[i], offered=i < offered)
        for i in commands.in_headings(step, every, offered)
    }


def test_an_extra_entry_with_no_heading_value_goes_under_not_offered():
    # Headed by Kind, Show everything's entry with no Kind doesn't slip in
    # unmarked after the last Kind's entries.
    step = Choose(
        "Pick",
        list,
        lambda _v: None,
        headings="Kind",
        filters=("Kind",),
        kind=commands.PickerKind.RECORD,
    )
    kindless = Choice("Stray", 9)
    assert commands.heading(step, kindless, offered=False) == commands.NOT_OFFERED
    assert commands.heading(step, kindless) == ""


def test_a_search_lists_the_entries_it_names_first_under_each_heading():
    entries = [
        Choice("Arcane Lore  [dim]fire[/]", 0, search="fire"),
        Choice("Fire Lover  [Minor Virtue]", 1),
        Choice("Banish  [dim]Ignem[/]", 2, search="fire"),
        Choice("Pilum of Fire  [dim]Ignem[/]", 3),
    ]
    assert commands.name_first(entries, ["fire"]) == [1, 3, 0, 2]
    # Under headings, each heading's entries are ranked apart.
    under = ["Vim", "Vim", "Ignem", "Ignem"]
    assert commands.name_first(entries, ["fire"], under) == [1, 0, 3, 2]
    # Every word has to be in the name.
    assert commands.name_first(entries, ["pilum", "fire"]) == [3, 0, 1, 2]
    assert commands.name_first(entries, []) == [0, 1, 2, 3]


def test_show_everything_lists_its_extras_after_the_a_to_z_under_not_offered():
    _, _, step = _add_a_virtue()
    assert step.others is not None
    offered, others = step.choices(), step.others()
    assert others
    every = [*offered, *others]
    order = commands.in_headings(step, every, len(offered))
    heads = [commands.heading(step, every[i], offered=i < len(offered)) for i in order]
    # The A-Z list, unheaded, then every extra under one heading.
    assert heads == [""] * len(offered) + ["Not offered"] * len(others)
    assert [every[i] for i in order] == every


def test_the_worksheets_spell_picker_filters_like_add_a_spell():
    saga, magus, _ = _add_a_spell()
    step = worksheet_forms.learn_spell(saga, magus, "apprenticeship_spells")
    entries = step.choices()
    filters = commands.bar(step, entries)
    wanted = {**commands.blank(filters), "Form": "Ignem"}
    ignem = [c for c in entries if commands.passes(c, wanted, filters)]
    assert ignem and all(commands.heading(step, c) == "Ignem" for c in ignem)


def _add_a_virtue(kind: str = "grog") -> tuple[Saga, Character, Choose]:
    saga = _sample_saga_with_covenant()
    saga.characters.append(Character(id="grog1", name="Wulf", type="grog"))
    who = next(c for c in saga.characters if c.type == kind)
    ops = virtue_forms.virtue_flaw_ops(saga, who, "Virtue")
    assert ops.add is not None
    step = ops.add()
    assert isinstance(step, Choose)
    return saga, who, step


def test_add_a_virtue_has_type_tier_category_and_book_listed_a_to_z():
    _, _, step = _add_a_virtue()
    offered = step.choices()
    assert [f.name for f in commands.bar(step, offered)] == [
        "Type",
        "Tier",
        "Category",
        "Book",
    ]
    assert {commands.heading(step, c) for c in offered} == {""}
    names = [c.value.name for c in offered]
    assert names == sorted(names, key=str.lower)


def test_add_a_virtues_filters_read_the_catalogs_own_fields():
    _, _, step = _add_a_virtue("magus")
    entries = step.choices()
    filters = commands.bar(step, entries)

    def passing(**wanted: object) -> list:
        chosen = {**commands.blank(filters), **wanted}
        return [c.value for c in entries if commands.passes(c, chosen, filters)]

    minor_hermetic = passing(Tier="Minor", Category="Hermetic")
    assert minor_hermetic and all(
        e.tier == "Minor" and "Hermetic" in (e.category, *e.extra_categories)
        for e in minor_hermetic
    )
    core = passing(Book="Ars Magica Definitive Edition")
    assert core and all(
        sourcebooks.CORE in sourcebooks.books_of(e.source) for e in core
    )
    assert passing(Type="Virtue") == passing()


def test_a_virtue_printed_under_two_categories_or_books_is_found_under_each():
    _, _, step = _add_a_virtue("magus")
    assert step.others is not None
    listed = [*step.choices(), *step.others()]
    filters = commands.bar(step, listed)

    def passing(**wanted: object) -> set[str]:
        chosen = {**commands.blank(filters), **wanted}
        return {c.value.id for c in listed if commands.passes(c, chosen, filters)}

    two_categories = next(c.value for c in listed if c.value.extra_categories)
    second = two_categories.extra_categories[0]
    assert two_categories.id in passing(Category=second)
    assert second in commands.filter_values(listed, "Category")

    two_books = next(c.value for c in listed if ";" in c.value.source)
    later = sourcebooks.first_book(two_books.source.split(";")[1].strip())
    assert later is not None
    title = sourcebooks.SOURCEBOOKS.get(later, later)
    assert two_books.id in passing(Book=title)


def test_show_everything_marks_a_virtue_the_grog_cant_take_with_why():
    _, grog, step = _add_a_virtue()
    assert step.others is not None
    others = step.others()
    gift = next(c for c in others if c.value.id in catalog.GIFT_IDS)
    assert "(not for grogs)" in gift.label
    # Out of play and not allowed both go under the same filters.
    assert commands.facet(gift, "Type") == "Virtue"
    # Listed, it can still be taken: the troupe decides.
    assert step.apply(gift.value) is None
    assert gift.value.id in {vf.vf_id for vf in grog.virtues_flaws}


def test_every_virtue_picker_offers_the_catalogs_filters():
    saga, _, _ = _add_a_virtue()
    magus = next(c for c in saga.characters if c.type == "magus")
    pickers = [
        virtue_forms.choose_virtue_flaw(saga, magus, "Flaw"),
        worksheet_forms.mythic_status(saga, magus),
    ]
    for step in pickers:
        choices = step.choices()
        assert [f.name for f in commands.bar(step, choices)] == [
            "Type",
            "Tier",
            "Category",
            "Book",
        ]
        assert choices and all(commands.facet(c, "Tier") for c in choices), step.title


def test_mythic_status_shows_everything_with_why_each_is_not_offered():
    saga, _, _ = _add_a_virtue()
    saga.books_in_play = [sourcebooks.CORE]
    saga.hidden_entries = {"virtues_flaws": ["vf_nephilim"]}
    catalog.use_saga(saga)
    magus = next(c for c in saga.characters if c.type == "magus")
    step = worksheet_forms.mythic_status(saga, magus)
    offered = {c.value for c in step.choices()}
    assert "vf_faerie_doctor" in offered
    assert offered.isdisjoint({"vf_nephilim", "vf_blood_of_heroes"})
    assert step.others is not None
    why = {c.value: c for c in step.others()}
    # Blood of Heroes is The Lineages' (HoH:TL), Nephilim the core book's.
    assert "(book not in play)" in why["vf_blood_of_heroes"].label
    assert "(hidden in this saga)" in why["vf_nephilim"].label
    assert "Not offered: hidden in this saga" in why["vf_nephilim"].detail
    assert "vf_faerie_doctor" not in why


def test_mythic_status_reads_the_status_virtues_once(monkeypatch):
    # Not once per catalog entry: that walk of the catalog per entry is a
    # pause on every click.
    saga, _, _ = _add_a_virtue()
    magus = next(c for c in saga.characters if c.type == "magus")
    calls = []
    every = worksheet_forms.cc.mythic_status_ids

    def counted() -> set[str]:
        calls.append(1)
        return every()

    monkeypatch.setattr(worksheet_forms.cc, "mythic_status_ids", counted)
    worksheet_forms.mythic_status(saga, magus)
    assert len(calls) == 1


def test_add_house_virtue_shows_everything_with_why_each_is_not_offered():
    saga, _, _ = _add_a_virtue()
    magus = next(c for c in saga.characters if c.type == "magus")
    magus.hermetic.house = "house_flambeau"
    saga.hidden_entries = {"virtues_flaws": ["vf_puissant_art"]}
    catalog.use_saga(saga)
    step = worksheet_forms.add_house_virtue(saga, magus)
    assert isinstance(step, Choose)
    assert step.choices() == []
    assert step.others is not None
    others = step.others()
    assert [o.value["params"]["art"] for o in others] == ["perdo", "ignem"]
    assert all("(hidden in this saga)" in o.label for o in others)


def test_a_house_virtue_keeps_its_real_tier():
    # "a free Minor Virtue" (ArM5 DE p. 272): free is what it costs at
    # creation, not its tier, so the list gives its catalog Tier.
    saga, _, _ = _add_a_virtue()
    magus = next(c for c in saga.characters if c.type == "magus")
    magus.hermetic.house = "house_flambeau"
    step = worksheet_forms.add_house_virtue(saga, magus)
    assert isinstance(step, Choose)
    offered = step.choices()
    assert [commands.facet(c, "Tier") for c in offered] == ["Minor", "Minor"]
    values = {
        f.name: f.values(commands.filter_values(offered, f.name))
        for f in commands.bar(step, offered)
        if isinstance(f, cf.Facet)
    }
    assert values == {
        "Type": ["Virtue"],
        "Tier": ["Minor"],
        "Category": ["Hermetic"],
        "Book": ["Ars Magica Definitive Edition"],
    }
    assert _passing(step, Tier="Minor") == offered


def test_a_facet_of_one_value_is_hidden_as_it_narrows_nothing():
    saga, _, _ = _add_a_virtue()
    magus = next(c for c in saga.characters if c.type == "magus")
    add = virtue_forms.virtue_flaw_ops(saga, magus, "Virtue").add
    assert add is not None
    step = add()
    assert isinstance(step, Choose)
    offered = step.choices()
    shown = {
        f.name: f.shows(f.values(commands.filter_values(offered, f.name)))
        for f in commands.bar(step, offered)
        if isinstance(f, cf.Facet)
    }
    # Every entry of Add a Virtue is a Virtue: Type has one value.
    assert shown == {"Type": False, "Tier": True, "Category": True, "Book": True}
    assert not cf.Facet("Kind").shows([])


def _passing(step: Choose, **wanted: object) -> list[Choice]:
    """The entries `step` lists with `wanted` chosen in its bar."""
    entries = step.choices()
    filters = commands.bar(step, entries)
    chosen = {**commands.blank(filters), **wanted}
    return [c for c in entries if commands.passes(c, chosen, filters)]


def _ability_pickers() -> list[Choose]:
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    pickers = [
        ability_forms.ability_ops(magus.abilities).add,
        familiar_forms.ability_ops(saga, Familiar(id="f", character_id=magus.id)).add,
        lambda: worksheet_forms.choose_ability(saga),
    ]
    steps = [make() for make in pickers if make is not None]
    assert all(isinstance(step, Choose) for step in steps)
    return [step for step in steps if isinstance(step, Choose)]


def test_every_ability_picker_has_category_and_book_listed_a_to_z():
    for step in _ability_pickers():
        offered = step.choices()
        assert [f.name for f in commands.bar(step, offered)] == ["Category", "Book"]
        assert {commands.heading(step, c) for c in offered} == {""}, step.title
        names = [c.value.name for c in offered]
        assert names == sorted(names, key=str.lower), step.title
        martial = [c.value for c in _passing(step, Category="Martial")]
        assert martial and all(e.category == "Martial" for e in martial)
        core = [c.value for c in _passing(step, Book="Ars Magica Definitive Edition")]
        assert core and all(
            sourcebooks.CORE in sourcebooks.books_of(e.source) for e in core
        )


def test_add_a_boon_or_hook_has_tier_category_and_book_listed_a_to_z():
    saga = _sample_saga_with_covenant()
    covenant = saga.covenants[0]
    for kind in ("Boon", "Hook"):
        step = covenant_forms.add_boon_hook(saga, covenant, kind)
        offered = step.choices()
        assert [f.name for f in commands.bar(step, offered)] == [
            "Tier",
            "Category",
            "Book",
        ]
        assert {commands.heading(step, c) for c in offered} == {""}
        names = [c.value.name for c in offered]
        assert names == sorted(names, key=str.lower), kind
        major_site = [c.value for c in _passing(step, Tier="Major", Category="Site")]
        assert major_site and all(
            e.tier == "Major" and e.category == "Site" and e.type == kind
            for e in major_site
        )
        covenants = [c.value for c in _passing(step, Book="Covenants")]
        assert covenants and all("Covenants" in e.source for e in covenants)


def _categories(step: Choose) -> list[str]:
    offered = step.choices()
    (category,) = [f for f in commands.bar(step, offered) if f.name == "Category"]
    assert isinstance(category, cf.Facet)
    return category.values(commands.filter_values(offered, "Category"))


def test_ability_categories_come_in_the_books_order():
    # DE p. 158 (General, Academic, Arcane, Martial, Supernatural), then
    # Hedge Magic RE's Hedge Arts.
    book = ["General", "Academic", "Arcane", "Martial", "Supernatural", "Hedge Art"]
    assert set(cf.ABILITY_CATEGORIES) == set(models.ABILITY_CATEGORIES)
    for step in _ability_pickers():
        offered = _categories(step)
        assert offered == [c for c in book if c in offered], step.title


def test_boon_and_hook_categories_come_in_the_books_order():
    # Covenants p. 6 (its contents, p. 3).
    book = [
        "Site",
        "Fortifications",
        "Resources",
        "Residents",
        "External Relations",
        "Surroundings",
    ]
    assert set(cf.BOON_HOOK_CATEGORIES) == set(models.COVENANT_BOON_HOOK_CATEGORIES)
    saga = _sample_saga_with_covenant()
    for kind in ("Boon", "Hook"):
        step = covenant_forms.add_boon_hook(saga, saga.covenants[0], kind)
        assert _categories(step) == book, kind


def _add_a_lab_virtue_or_flaw(saga: Saga) -> Choose:
    lab = models.Laboratory("l", None, "L")
    add = virtue_forms.virtue_flaw_ops(saga, lab).add
    assert add is not None
    step = add()
    assert isinstance(step, Choose)
    return step


def test_add_a_lab_virtue_or_flaw_has_the_virtue_filters_with_the_labs_categories():
    # Covenants p. 113: a laboratory has Virtues and Flaws (no Qualities or
    # Inferiorities), Major, Minor or Free (p. 109), under Structure
    # (p. 113), Outfittings (p. 115) and Supernatural (p. 117).
    step = _add_a_lab_virtue_or_flaw(_sample_saga_with_covenant())
    offered = step.choices()
    assert [f.name for f in commands.bar(step, offered)] == [
        "Type",
        "Tier",
        "Category",
        "Book",
    ]
    assert _categories(step) == ["Structure", "Outfittings", "Supernatural"]
    names = [c.value.name for c in offered]
    assert names == sorted(names, key=str.lower)
    minor_flaws = [c.value for c in _passing(step, Type="Flaw", Tier="Minor")]
    assert minor_flaws and all(
        e.type == "Flaw" and e.tier == "Minor" for e in minor_flaws
    )
    outfittings = [c.value for c in _passing(step, Category="Outfittings")]
    assert outfittings and all(e.category == "Outfittings" for e in outfittings)
    projects = [c.value for c in _passing(step, Book="Hermetic Projects")]
    assert projects and all(e.source == "HP" for e in projects)


def test_add_a_lab_virtue_or_flaw_shows_everything_with_why_each_is_not_offered():
    saga = _sample_saga_with_covenant()
    saga.books_in_play = [sourcebooks.CORE, "Covenants"]
    saga.hidden_entries = {"lab_virtues_flaws": ["labvf_greater_feature"]}
    catalog.use_saga(saga)
    step = _add_a_lab_virtue_or_flaw(saga)
    offered = {c.value.id for c in step.choices()}
    assert offered and "labvf_greater_feature" not in offered
    assert step.others is not None
    why = {c.value.id: c for c in step.others()}
    assert "(hidden in this saga)" in why["labvf_greater_feature"].label
    from_projects = [c for c in why.values() if c.value.source == "HP"]
    assert from_projects and all("(book not in play)" in c.label for c in from_projects)
    assert offered.isdisjoint(why)


def test_shape_and_material_has_book_listed_a_to_z():
    step = device_forms.choose_shape_material()
    offered = step.choices()
    assert [f.name for f in commands.bar(step, offered)] == ["Book"]
    assert {commands.heading(step, c) for c in offered} == {""}
    shapes = [c.value.shape for c in offered]
    assert shapes == sorted(shapes, key=str.lower)
    houses = [c.value for c in _passing(step, Book="Houses of Hermes: Mystery Cults")]
    assert houses and len(houses) < len(offered)


def test_shape_and_material_offers_books_in_play_and_shows_everything_with_why():
    saga = Saga(id="s", name="S", books_in_play=["Covenants"])
    hearth = next(
        e for e in catalog.load_shape_material_catalog() if e.name == "Hearth"
    )
    saga.hidden_entries = {"shapes_materials": [hearth.id]}
    catalog.use_saga(saga)
    step = device_forms.choose_shape_material(sourcebooks.saga_books(saga))
    offered = step.choices()
    # The core book's rows and Covenants' Book (p. 88); not Mystery Cults'
    # Platinum (HoH:MC p. 137), nor the hidden Hearth.
    shapes = {c.value.shape for c in offered}
    assert {"Book", "Wand/Staff"} <= shapes
    assert shapes.isdisjoint({"Platinum", "Hearth"})
    assert step.others is not None
    why = {c.value.shape: c for c in step.others()}
    assert "(book not in play)" in why["Platinum"].label
    assert "(hidden in this saga)" in why["Hearth"].label
    assert shapes.isdisjoint(why)
    # Out of play still goes under its book.
    assert commands.facet(why["Platinum"], "Book") == "Houses of Hermes: Mystery Cults"


def test_a_shape_or_materials_bonus_words_find_it():
    offered = device_forms.choose_shape_material().choices()
    found = [c.value for c in offered if "heat" in c.search.lower()]
    # DE's Hearth: +7 create fire and heat.
    assert any(b.shape == "Hearth" and b.bonus == 7 for b in found)
    assert all("heat" in b.applies_to.lower() for b in found)


def test_the_guidelines_have_technique_form_and_book_headed_by_form():
    saga = _sample_saga_with_covenant()
    step = guideline_forms.choose_guideline(saga)
    offered = step.choices()
    assert [f.name for f in commands.bar(step, offered)] == [
        "Technique",
        "Form",
        "Book",
    ]
    headings = list(dict.fromkeys(commands.heading(step, c) for c in offered))
    assert headings == [f for f in arts.FORMS if f in headings]
    creo = [sg.find(c.value) for c in _passing(step, Technique="Creo")]
    assert creo and all(g is not None and g.technique == "Creo" for g in creo)
    # Magi of Hermes's New Guideline boxes (pp. 31, 49, 92, 113, 139).
    moh = [sg.find(c.value) for c in _passing(step, Book="Magi of Hermes")]
    assert moh and all(g is not None and g.source == "MoH" for g in moh)
    # Most are printed in the Definitive Edition too (pp. 320-370), and are
    # found under it.
    core = [
        sg.find(c.value) for c in _passing(step, Book="Ars Magica Definitive Edition")
    ]
    assert core and all(g is not None and g.de_page is not None for g in core)


def test_the_activities_have_type_and_book_headed_by_type_with_recent():
    saga = _sample_saga_with_covenant()
    magus = next(c for c in saga.characters if c.type == "magus")
    step = activity_forms.choose_activity(saga, magus)
    offered = step.choices()
    kind, book = commands.bar(step, offered)
    assert (kind.name, book.name) == ("Type", "Book")
    # Book is a drop-down however few books there are, as every catalog's.
    assert isinstance(book, cf.Facet)
    assert not book.draws_as_chips(["Ars Magica Definitive Edition", "Covenants"])
    headings = list(dict.fromkeys(commands.heading(step, c) for c in offered))
    assert headings[0] == groups.STUDY
    assert len(headings) == len(set(headings))
    teaching = _passing(step, Type=groups.TEACHING)
    assert teaching and all(
        commands.heading(step, c) == groups.TEACHING for c in teaching
    )
    assert step.recent is not None


def test_the_bars_words():
    assert cf.any_label("Form") == "Any Form"
    assert cf.count(312, 1319) == "312 of 1,319"
    assert cf.nothing_matches(can_show_more=True) == (
        "Nothing matches: clear the filters or tick Show everything."
    )
    assert cf.nothing_matches(can_show_more=False) == (
        "Nothing matches: clear the filters."
    )
    # A list with no filters, as Find's, has none to clear.
    assert cf.nothing_matches(can_show_more=False, filtered=False) == (
        "Nothing matches."
    )
    assert cf.nothing_matches(can_show_more=True, filtered=False) == (
        "Nothing matches: tick Show everything."
    )
    assert not cf.as_chips(["Ritual"])
    assert cf.as_chips(["Virtue", "Flaw", "Quality", "Inferiority"])
    assert not cf.as_chips(list(arts.TECHNIQUES))


def test_an_empty_list_with_nothing_typed_or_chosen_says_what_to_do():
    # Narrowed: the nothing-matches sentence, as ever.
    assert cf.nothing_listed(
        narrowed=True, can_show_more=True, filtered=True, own="No X."
    ) == ("Nothing matches: clear the filters or tick Show everything.")
    # Not narrowed, but Show everything would list more: tick it.
    assert cf.nothing_listed(
        narrowed=False, can_show_more=True, filtered=True, own="No X."
    ) == ("Nothing matches: tick Show everything.")
    # Nothing to loosen: the list's own sentence naming what's missing,
    # else just "Nothing matches."
    assert (
        cf.nothing_listed(
            narrowed=False,
            can_show_more=False,
            filtered=True,
            own="Every entry is hidden already.",
        )
        == "Every entry is hidden already."
    )
    assert (
        cf.nothing_listed(narrowed=False, can_show_more=False, filtered=False)
        == "Nothing matches."
    )


def test_the_terminal_names_show_everythings_key():
    # The terminal has no box to tick: Show everything is F3.
    assert cf.nothing_listed(
        narrowed=False, can_show_more=True, filtered=True, key="F3"
    ) == ("Nothing matches: press F3 for Show everything.")
    assert cf.nothing_listed(
        narrowed=True, can_show_more=True, filtered=True, key="F3"
    ) == ("Nothing matches: clear the filters or press F3 for Show everything.")


def test_any_label_capitalises_only_game_terms():
    ordinary = ["region", "kind", "story", "holder", "type", "category", "tier", "from"]
    for name in ordinary:
        assert cf.any_label(name.capitalize()) == f"Any {name}"
        assert cf.any_label(name) == f"Any {name}"
    for term in ("Technique", "Form", "Art", "Tribunal", "House", "Book"):
        assert cf.any_label(term) == f"Any {term}"
        assert cf.any_label(term.lower()) == f"Any {term}"
    # Only these, so a new term is added on purpose: "Any type", not "Any Type".
    assert cf.GAME_TERMS == {"Technique", "Form", "Art", "Tribunal", "House", "Book"}


def test_a_filter_reads_any_in_its_own_words_or_any_and_its_name():
    # "Any from" reads badly: Start from's filter says "Any source".
    from_ = cf.CATALOGS["spell_templates"].filters[0]
    assert isinstance(from_, cf.Facet) and from_.name == cf.FROM
    assert from_.prompt == "Any source"
    assert cf.Facet(cf.FORM).prompt == "Any Form"
    assert cf.Facet("Region").prompt == "Any region"
