"""Add the House Virtues for an Ex Miscellanea magus with no tradition:
the Concept step's form of three rows, the House's free Minor Hermetic
Virtue, Major non-Hermetic Virtue and compulsory Major Hermetic Flaw (DE
p. 46; HoH: Societates pp. 103, 106)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import catalog, commands, form_spec, sourcebooks, worksheet
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    Character,
    CharacterType,
    Saga,
    VirtueFlawDef,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import creation_virtues as cv

ADD = "Add the House Virtues"
SOCIETATES = "HoH:S"


def _ex_misc(*vf_ids: str, kind: CharacterType = "magus") -> Character:
    magus = Character(id="m", name="Ailith", type=kind, in_creation=True)
    magus.hermetic.house = "house_ex_miscellanea"
    magus.virtues_flaws = [
        VirtueFlawInstance(v) for v in ("vf_the_gift", "vf_hermetic_magus", *vf_ids)
    ]
    return magus


def _saga(character: Character, *books: str) -> Saga:
    saga = Saga(id="s", name="S", current_year=1220, characters=[character])
    if books:
        saga.books_in_play = list(books)
    return saga


def _labels(saga: Saga, character: Character) -> list[str]:
    panel = worksheet.panel_for(character, "concept")
    return [a.label for a in panel.actions(saga, character)]


def _form(saga: Saga, character: Character) -> commands.Form:
    panel = worksheet.panel_for(character, "concept")
    [action] = [a for a in panel.actions(saga, character) if a.label == ADD]
    form = action.start()
    assert isinstance(form, commands.Form)
    return form


def _fields(form: commands.Form) -> dict[str, form_spec.DialogField]:
    return {f.key: f for f in form.fields()}


def _values(form: commands.Form, **typed: Any) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields() if f.kind != "info"} | typed


def _offered(field: form_spec.DialogField) -> list[VirtueFlawDef]:
    assert field.choose is not None
    step = field.choose(field.value)
    assert isinstance(step, commands.Choose)
    return [c.value for c in step.choices()]


def test_only_an_ex_miscellanea_magus_without_a_tradition_gets_the_button():
    magus = _ex_misc()
    assert ADD in _labels(_saga(magus), magus)
    bonisagus = _ex_misc()
    bonisagus.hermetic.house = "house_bonisagus"
    assert ADD not in _labels(_saga(bonisagus), bonisagus)
    member = _ex_misc()
    member.traditions = ["trad_tempestaria"]
    assert ADD not in _labels(_saga(member), member)
    companion = _ex_misc(kind="companion")
    assert ADD not in _labels(_saga(companion), companion)


def test_each_row_offers_only_what_fits_it():
    magus = _ex_misc()
    fields = _fields(_form(_saga(magus), magus))
    assert [fields[s.key].label for s in cv.HOUSE_SLOTS] == [
        "Minor Hermetic Virtue",
        "Major non-Hermetic Virtue",
        "Major Hermetic Flaw",
    ]
    for slot in cv.HOUSE_SLOTS:
        offered = _offered(fields[slot.key])
        assert offered, slot.key
        for entry in offered:
            hermetic = "Hermetic" in (entry.category, *entry.extra_categories)
            assert (entry.side, entry.tier, hermetic) == (
                slot.side,
                slot.tier,
                slot.hermetic,
            ), (slot.key, entry.id)


def test_wealthy_is_offered_only_without_societates():
    magus = _ex_misc()
    core = _fields(_form(_saga(magus, sourcebooks.CORE), magus))["major_virtue"]
    assert "vf_wealthy" in {e.id for e in _offered(core)}
    assert "Wealthy" not in (core.hint or "")
    with_societates = _saga(magus, sourcebooks.CORE, SOCIETATES)
    major = _fields(_form(with_societates, magus))["major_virtue"]
    assert "vf_wealthy" not in {e.id for e in _offered(major)}
    assert "Not Wealthy (HoH: Societates p. 106)" in (major.hint or "")


def test_a_row_starts_at_the_entry_the_house_counts():
    magus = _ex_misc("vf_chthonic_magic", "vf_hermetic_prestige")
    fields = _fields(_form(_saga(magus), magus))
    assert fields["minor_virtue"].value is magus.virtues_flaws[3]
    assert fields["major_virtue"].value is None
    assert fields["major_flaw"].value is None


def test_picking_all_three_adds_them_free():
    magus = _ex_misc()
    saga = _saga(magus)
    form = _form(saga, magus)
    picks = {
        "minor_virtue": VirtueFlawInstance("vf_hermetic_prestige"),
        "major_virtue": VirtueFlawInstance("vf_entrancement"),
        "major_flaw": VirtueFlawInstance("vf_necessary_condition"),
    }
    assert form.live is not None
    assert plain(form.live(_values(form, **picks))) == (
        "House Ex Miscellanea gives all three free, outside the Virtue and "
        "Flaw balance. 3 of 3 picked."
    )
    form.apply(_values(form, **picks))
    assert [vf.vf_id for vf in magus.virtues_flaws[2:]] == [
        "vf_hermetic_prestige",
        "vf_entrancement",
        "vf_necessary_condition",
    ]
    benefit = cv.house_benefit(magus, books=sourcebooks.saga_books(saga))
    assert (benefit.missing, len(benefit.held)) == ((), 3)


def test_changing_a_held_pick_swaps_only_that_instance():
    magus = _ex_misc("vf_wealthy", "vf_necessary_condition")
    magus.virtues_flaws[2:2] = [
        VirtueFlawInstance("vf_puissant_art", {"art": "ignem"}),
        VirtueFlawInstance("vf_puissant_art", {"art": "perdo"}),
    ]
    perdo = magus.virtues_flaws[3]
    saga = _saga(magus, sourcebooks.CORE)
    form = _form(saga, magus)
    assert form.live is not None
    assert plain(form.live(_values(form))).endswith("3 of 3 picked.")
    form.apply(_values(form, minor_virtue=VirtueFlawInstance("vf_hermetic_prestige")))
    assert [vf.vf_id for vf in magus.virtues_flaws[2:]] == [
        "vf_hermetic_prestige",
        "vf_puissant_art",
        "vf_wealthy",
        "vf_necessary_condition",
    ]
    assert magus.virtues_flaws[3] is perdo
    benefit = cv.house_benefit(magus, books=sourcebooks.saga_books(saga))
    assert (benefit.missing, len(benefit.held)) == ((), 3)


def test_unchanged_rows_and_cancel_change_nothing():
    magus = _ex_misc("vf_hermetic_prestige")
    before = list(magus.virtues_flaws)
    form = _form(_saga(magus), magus)
    assert magus.virtues_flaws == before
    form.apply(_values(form))
    assert magus.virtues_flaws == before
    assert [a is b for a, b in zip(magus.virtues_flaws, before, strict=True)] == [
        True
    ] * len(before)


def test_wealthy_held_before_societates_leaves_the_row_blank_and_stays_paid():
    magus = _ex_misc("vf_wealthy")
    form = _form(_saga(magus, sourcebooks.CORE, SOCIETATES), magus)
    assert _fields(form)["major_virtue"].value is None
    form.apply(_values(form))
    assert [vf.vf_id for vf in magus.virtues_flaws[2:]] == ["vf_wealthy"]


def test_a_changed_row_keeps_the_new_pick_as_the_counted_one():
    magus = _ex_misc("vf_hermetic_prestige", "vf_wealthy", "vf_necessary_condition")
    magus.virtues_flaws.append(VirtueFlawInstance("vf_puissant_art", {"art": "ignem"}))
    saga = _saga(magus, sourcebooks.CORE)
    form = _form(saga, magus)
    picked = VirtueFlawInstance("vf_affinity_with_art", {"art": "creo"})
    form.apply(_values(form, minor_virtue=picked))
    books = sourcebooks.saga_books(saga)
    minor = cv.house_slot_indices(magus, books=books)["minor_virtue"]
    assert minor is not None and magus.virtues_flaws[minor] is picked
    assert _fields(_form(saga, magus))["minor_virtue"].value is picked


def test_a_rows_own_entry_is_offered_again_in_its_list():
    magus = _ex_misc("vf_necessary_condition")
    flaw = _fields(_form(_saga(magus), magus))["major_flaw"]
    assert "vf_necessary_condition" in {e.id for e in _offered(flaw)}


def test_a_row_shows_the_entry_by_its_name_alone():
    magus = _ex_misc("vf_hermetic_prestige")
    minor = _fields(_form(_saga(magus), magus))["minor_virtue"]
    assert minor.display is not None
    assert minor.display(minor.value) == "Hermetic Prestige"


def test_a_sagas_own_virtue_fills_its_row():
    magus = _ex_misc()
    saga = _saga(magus)
    saga.custom_virtues_flaws.append(
        VirtueFlawDef(
            "custom_vf_old_storms", "Old Storms", "Virtue", "Hermetic", "Minor", 1
        )
    )
    catalog.use_saga(saga)
    try:
        minor = _fields(_form(saga, magus))["minor_virtue"]
        assert "custom_vf_old_storms" in {e.id for e in _offered(minor)}
        form = _form(saga, magus)
        form.apply(
            _values(form, minor_virtue=VirtueFlawInstance("custom_vf_old_storms"))
        )
        books = sourcebooks.saga_books(saga)
        assert "a Minor Hermetic Virtue" in cv.house_benefit(magus, books=books).held
    finally:
        catalog.use_saga(None)


def test_joining_a_tradition_afterwards_counts_its_own_three():
    magus = _ex_misc()
    saga = _saga(magus)
    form = _form(saga, magus)
    form.apply(
        _values(
            form,
            minor_virtue=VirtueFlawInstance("vf_hermetic_prestige"),
            major_virtue=VirtueFlawInstance("vf_entrancement"),
            major_flaw=VirtueFlawInstance("vf_necessary_condition"),
        )
    )
    magus.traditions = ["trad_tempestaria"]
    wf.add_tradition_virtues(magus).apply()
    assert ADD not in _labels(saga, magus)
    benefit = cv.house_benefit(magus, books=sourcebooks.saga_books(saga))
    assert (benefit.virtue_points, benefit.flaw_points, benefit.missing) == (4, 3, ())
