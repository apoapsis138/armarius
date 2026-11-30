"""The catalog filter registry: each catalog's standard filters and
headings, declared once in the core, and what each kind of filter lets
through. Add a spell is the first catalog picker drawn from it."""

from __future__ import annotations

from screen_helpers import _sample_saga_with_covenant

from ars_magica_manager import arts, catalog, commands, sourcebooks
from ars_magica_manager import catalog_filters as cf
from ars_magica_manager.commands import Choose, Refuse
from ars_magica_manager.forms import spell as spell_forms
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
        "Ritual",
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


def test_a_facet_a_level_range_and_a_tick_each_narrow_add_a_spell():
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
    rituals = _passing(Ritual=True)
    assert rituals and all(s.ritual for s in rituals)
    assert len(rituals) < len(every)
    combined = _passing(Form="Vim", Ritual=True, Level=(20, 40))
    assert combined and all(
        s.form == "Vim" and s.ritual and s.level is not None and 20 <= s.level <= 40
        for s in combined
    )


def test_show_everything_lists_spells_out_of_play_and_already_known_with_why():
    saga, magus, step = _add_a_spell()
    known = magus.spells_known[0].spell_id
    saga.books_in_play = [sourcebooks.CORE]
    out_of_play = next(
        s.id for s in catalog.load_spell_catalog() if s.source != sourcebooks.CORE
    )
    assert step.others is not None
    why = {c.value: c.label for c in step.others()}
    assert "(book not in play)" in why[out_of_play]
    assert "(already known)" in why[known]
    assert known not in {c.value for c in step.choices()}
    # Choosing a spell the magus knows already changes nothing.
    before = list(magus.spells_known)
    assert isinstance(step.apply(known), Refuse)
    assert magus.spells_known == before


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


def test_the_bars_words():
    assert cf.any_label("Form") == "Any Form"
    assert cf.count(312, 1319) == "312 of 1,319"
    assert cf.NOTHING_MATCHES == (
        "Nothing matches: clear the filters or tick Show everything."
    )
    assert not cf.as_chips(["Ritual"])
    assert cf.as_chips(["Virtue", "Flaw", "Quality", "Inferiority"])
    assert not cf.as_chips(list(arts.TECHNIQUES))
