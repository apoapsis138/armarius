"""The catalog filter registry: each catalog's standard filters and
headings, declared once in the core, and what each kind of filter lets
through. Add a spell is the first catalog picker drawn from it."""

from __future__ import annotations

from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import arts, catalog, commands, sourcebooks
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager.commands import Choose
from ars_magica_manager.forms import spell as spell_forms
from ars_magica_manager.forms import virtue as virtue_forms
from ars_magica_manager.forms import worksheet as worksheet_forms
from ars_magica_manager.models import Character, Saga, Spell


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
    # From and to are both kept in; a General spell has no level to keep.
    ten_to_twenty = _passing(Level=(10, 20))
    assert {s.level for s in ten_to_twenty} == {10, 15, 20}
    up_to_five = _passing(Level=(None, 5))
    assert up_to_five and all(s.level is not None and s.level <= 5 for s in up_to_five)
    # A spell is Formulaic or Ritual, "either type of spell" (ArM5 DE p. 213;
    # Errata p. 10); either can be listed alone.
    rituals = _passing(Type="Ritual")
    assert rituals and all(s.ritual for s in rituals)
    formulaic = _passing(Type="Formulaic")
    assert formulaic and not any(s.ritual for s in formulaic)
    assert len(rituals) + len(formulaic) == len(every)
    combined = _passing(Form="Vim", Type="Ritual", Level=(20, 40))
    assert combined and all(
        s.form == "Vim" and s.ritual and s.level is not None and 20 <= s.level <= 40
        for s in combined
    )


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


def test_the_bars_words():
    assert cf.any_label("Form") == "Any Form"
    assert cf.count(312, 1319) == "312 of 1,319"
    assert cf.nothing_matches(can_show_more=True) == (
        "Nothing matches: clear the filters or tick Show everything."
    )
    assert cf.nothing_matches(can_show_more=False) == (
        "Nothing matches: clear the filters."
    )
    assert not cf.as_chips(["Ritual"])
    assert cf.as_chips(["Virtue", "Flaw", "Quality", "Inferiority"])
    assert not cf.as_chips(list(arts.TECHNIQUES))
