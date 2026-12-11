"""A covenant's Hermetic Works: its Aegis of the Hearth on top (level,
Penetration, when it was cast, when its Year is up, and who took part,
DE pp. 304, 371; errata p. 32), Edit Aegis to set it by hand, and Cast to
cast it with Cast a Ritual; its Hermetic Projects below."""

from __future__ import annotations

from typing import Any

import pytest
from test_cast_aegis import _Dice, _saga, _values

from ars_magica_manager import (
    aegis,
    hermetic_works,
    mobile_covenants,
    print_records,
    seat,
    viewing,
)
from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.forms import covenant as covenant_forms
from ars_magica_manager.models import Book, Character, Covenant, Saga
from ars_magica_manager.ritual_posts import MOST_PENETRATION
from ars_magica_manager.sections import (
    AEGIS_SECTION,
    INVITED_SECTION,
    PROJECTS_SECTION,
)
from ars_magica_manager.sheets import covenant as covenant_sheet


def _facts(saga: Saga, covenant: Covenant) -> dict[str, str]:
    return {f.label: f.value for f in covenant_sheet.aegis_facts(saga, covenant)}


# -- the section ---------------------------------------------------------------


def test_a_cast_aegis_shows_its_date_its_year_and_who_took_part():
    saga, magus = _saga()
    values = _values(saga, magus, changes={cast_ritual.AEGIS_PARTICIPANTS: ["g"]})
    cast_ritual.cast(saga, values, _Dice(5))
    keep = saga.covenants[0]
    facts = _facts(saga, keep)
    assert facts["Level"] == "20"
    assert facts["Penetration"] == str(keep.aegis_penetration)
    assert facts["Cast"] == "Winter 1220"
    assert facts["Lapses"] == "Winter 1221"
    assert facts["Participants"] == "Custos, Bruna"


def test_an_undated_aegis_never_lapses():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_penetration = 20, 4
    facts = _facts(saga, keep)
    assert facts["Cast"] == "not dated"
    assert facts["Lapses"] == "never: no date cast"
    assert facts["Participants"] == "none recorded"


def test_no_aegis_says_so_and_nothing_more():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_cast_year, keep.aegis_cast_season = 1220, "Winter"
    keep.aegis_participant_ids = ["m"]
    assert _facts(saga, keep) == {"Level": "none"}


def test_the_tab_puts_the_aegis_above_the_hermetic_projects():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    tab = hermetic_works.tab(saga, keep)
    assert tab.title == "Hermetic Works"
    assert [p.section_id for p in tab.parts()] == [
        AEGIS_SECTION,
        INVITED_SECTION,
        PROJECTS_SECTION,
    ]
    ops = hermetic_works.covenant_ops(saga, keep)
    assert ops[AEGIS_SECTION].edit is not None


def test_a_participant_the_reader_cant_see_is_left_out(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    values = _values(saga, magus, changes={cast_ritual.AEGIS_PARTICIPANTS: ["g"]})
    cast_ritual.cast(saga, values, _Dice(5))
    grog = saga.character("g")
    monkeypatch.setattr(
        viewing, "reads", lambda record=None, part="": record is not grog
    )
    assert _facts(saga, saga.covenants[0])["Participants"] == "Custos"


def test_the_header_keeps_the_level_alone():
    saga, magus = _saga()
    cast_ritual.cast(saga, _values(saga, magus), _Dice(5))
    keep = saga.covenants[0]
    labels = {f.label for f in covenant_sheet.charter_facts(saga, keep)}
    assert "Aegis of the Hearth" in labels
    assert not labels & {"Aegis' Penetration", "Aegis cast", "Aegis' natives"}


def test_the_printed_record_has_the_aegis_under_hermetic_works():
    saga, magus = _saga()
    cast_ritual.cast(saga, _values(saga, magus), _Dice(5))
    document = print_records.covenant_document(saga, saga.covenants[0])
    words = repr(document.blocks)
    assert "Hermetic Works" in words and "Winter 1221" in words


# -- Edit Aegis ----------------------------------------------------------------


def _edit(saga: Saga, covenant: Covenant) -> Form:
    form = hermetic_works.aegis_form(saga, covenant)
    assert isinstance(form, Form)
    return form


def _edit_values(form: Form, changes: dict[str, Any]) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields()} | changes


def test_edit_aegis_sets_its_level_penetration_date_and_participants():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    form = _edit(saga, keep)
    assert form.title == hermetic_works.EDIT_AEGIS
    values = _edit_values(
        form,
        {
            "aegis_of_the_hearth": 25,
            "aegis_penetration": 6,
            "aegis_cast_season": "Autumn",
            "aegis_cast_year": 1219,
            "aegis_participant_ids": ["m", "g"],
        },
    )
    assert form.validate is not None and form.validate(values) is None
    diary = list(keep.diary)
    form.apply(values)
    assert (keep.aegis_of_the_hearth, keep.aegis_penetration) == (25, 6)
    assert (keep.aegis_cast_season, keep.aegis_cast_year) == ("Autumn", 1219)
    assert keep.aegis_participant_ids == ["m", "g"]
    # Set by hand: no Diary line.
    assert keep.diary == diary


def test_edit_aegis_starts_from_the_aegis_as_it_stands():
    saga, magus = _saga()
    cast_ritual.cast(saga, _values(saga, magus), _Dice(5))
    keep = saga.covenants[0]
    values = _edit_values(_edit(saga, keep), {})
    assert values["aegis_of_the_hearth"] == 20
    assert values["aegis_cast_season"] == "Winter"
    assert values["aegis_cast_year"] == 1220
    assert values["aegis_participant_ids"] == ["m"]


def test_a_season_needs_its_year_and_a_year_its_season():
    saga, _magus = _saga()
    form = _edit(saga, saga.covenants[0])
    assert form.validate is not None
    up = {"aegis_of_the_hearth": 20}
    half = _edit_values(
        form, up | {"aegis_cast_season": "Spring", "aegis_cast_year": None}
    )
    assert "season and the year" in (form.validate(half) or "")
    other = _edit_values(form, up | {"aegis_cast_season": "", "aegis_cast_year": 1220})
    assert "season and the year" in (form.validate(other) or "")


def test_level_0_saves_whatever_half_a_date_it_had():
    saga, _magus = _saga()
    form = _edit(saga, saga.covenants[0])
    assert form.validate is not None
    values = _edit_values(
        form, {"aegis_of_the_hearth": 0, "aegis_cast_season": "Winter"}
    )
    assert form.validate(values) is None


def test_a_penetration_past_what_a_cast_may_reach_is_refused():
    saga, _magus = _saga()
    form = _edit(saga, saga.covenants[0])
    assert form.validate is not None
    values = _edit_values(
        form, {"aegis_of_the_hearth": 20, "aegis_penetration": MOST_PENETRATION + 1}
    )
    assert "Penetration" in (form.validate(values) or "")


def test_a_level_from_1_to_19_is_refused_as_every_ritual_is_at_least_20():
    saga, _magus = _saga()
    form = _edit(saga, saga.covenants[0])
    assert form.validate is not None
    for level in (1, 15, 19):
        problem = form.validate(_edit_values(form, {"aegis_of_the_hearth": level}))
        assert "at least level 20" in (problem or "")
    assert form.validate(_edit_values(form, {"aegis_of_the_hearth": 20})) is None


def test_an_aegis_the_covenant_already_holds_below_20_saves_unchanged():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth = 15
    form = _edit(saga, keep)
    assert form.validate is not None
    assert form.validate(_edit_values(form, {})) is None
    assert "at least level 20" in (
        form.validate(_edit_values(form, {"aegis_of_the_hearth": 16})) or ""
    )
    assert form.validate(_edit_values(form, {"aegis_of_the_hearth": 0})) is None


def test_an_aegis_held_below_20_cant_be_given_a_new_casting():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth = 15
    form = _edit(saga, keep)
    assert form.validate is not None
    recast = {"aegis_cast_season": "Winter", "aegis_cast_year": 1220}
    assert "at least level 20" in (form.validate(_edit_values(form, recast)) or "")


def test_an_aegis_dated_by_hand_lapses_and_an_undated_one_does_not():
    saga, _magus = _saga()
    keep, far = saga.covenants[0], saga.covenants[1]
    for covenant, season, year in ((keep, "Spring", 1219), (far, "", None)):
        form = _edit(saga, covenant)
        form.apply(
            _edit_values(
                form,
                {
                    "aegis_of_the_hearth": 25,
                    "aegis_cast_season": season,
                    "aegis_cast_year": year,
                },
            )
        )
    saga.current_season, saga.current_year = "Spring", 1220
    aegis.come_due(saga)
    assert keep.aegis_of_the_hearth == 0
    assert far.aegis_of_the_hearth == 25


def test_level_0_forgets_its_date_and_participants():
    saga, magus = _saga()
    cast_ritual.cast(saga, _values(saga, magus), _Dice(5))
    keep = saga.covenants[0]
    form = _edit(saga, keep)
    form.apply(_edit_values(form, {"aegis_of_the_hearth": 0}))
    assert keep.aegis_cast_year is None and keep.aegis_cast_season == ""
    assert keep.aegis_participant_ids == []
    assert keep.aegis_penetration == 0


def test_a_ship_covenant_that_cant_hold_a_higher_aegis_is_refused(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    monkeypatch.setattr(
        mobile_covenants, "aegis_refused", lambda _saga, _cov: "Not at sea."
    )
    form = _edit(saga, saga.covenants[0])
    assert form.validate is not None
    assert form.validate(_edit_values(form, {"aegis_of_the_hearth": 25})) == (
        "Not at sea."
    )


def test_edit_covenant_no_longer_sets_the_aegis():
    saga, _magus = _saga()
    keys = {f.key for f in covenant_forms.covenant_fields(saga, saga.covenants[0])}
    assert not keys & {"aegis_of_the_hearth", "aegis_penetration"}


def test_only_the_covenants_storyguide_may_edit_or_cast_its_aegis(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    keep = saga.covenants[0]
    monkeypatch.setattr(seat, "may_change", lambda _saga, record=None: False)
    assert isinstance(hermetic_works.aegis_form(saga, keep), Refuse)
    assert isinstance(hermetic_works.cast_aegis(saga, keep), Refuse)


# -- Cast ----------------------------------------------------------------------


def test_cast_opens_cast_a_ritual_on_this_covenant_with_the_aegis_chosen():
    saga, magus = _saga()
    far = saga.covenants[1]
    form = hermetic_works.cast_aegis(saga, far)
    assert isinstance(form, Form) and form.title == cast_ritual.TITLE
    values = {f.key: f.value for f in form.fields()}
    assert values["caster"] == magus.id
    assert values[cast_ritual.spell_key(magus)] == "aegis20"
    assert values[cast_ritual.AEGIS_COVENANT] == "far"


def test_only_magi_who_can_cast_an_aegis_are_offered():
    saga, magus = _saga()
    walls = Character(id="w", name="Murus", type="magus", covenant_id="c")
    walls.spells_known = [s for s in magus.spells_known if s.spell_id == "wall"]
    saga.characters.append(walls)
    form = hermetic_works.cast_aegis(saga, saga.covenants[0])
    assert isinstance(form, Form)
    (caster,) = [f for f in form.fields() if f.key == "caster"]
    assert [value for _label, value in caster.options] == [magus.id]


def test_a_caster_who_has_only_a_tablet_casts_from_it():
    saga, magus = _saga()
    magus.spells_known = [s for s in magus.spells_known if s.spell_id == "wall"]
    assert cast_ritual.aegis_casters(saga) == []
    saga.books.append(
        Book(
            "aegis_tab",
            "Casting Tablet: Aegis",
            "Casting Tablet",
            spell_id="aegis20",
            owner_kind="covenant",
            owner_id="c",
        )
    )
    assert cast_ritual.aegis_casters(saga) == [magus]
    form = hermetic_works.cast_aegis(saga, saga.covenants[0])
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()}
    assert values["cast_from"] == cast_ritual.TABLET
    assert values[cast_ritual.tablet_key(magus)] == "aegis_tab"


def test_no_one_to_cast_it_is_refused_with_a_reason():
    saga, magus = _saga()
    magus.spells_known = []
    refused = hermetic_works.cast_aegis(saga, saga.covenants[0])
    assert isinstance(refused, Refuse)
    assert "Aegis of the Hearth" in refused.why
