"""Leaving a tradition: the list of what it gave, all ticked, whose ticks
come off the sheet; from Choose a tradition ("(no tradition)" or another)
and from the Traditions form."""

from typing import Any

from support import offer_only

from ars_magica_manager import worksheet
from ars_magica_manager.commands import Choose, Form
from ars_magica_manager.forms import leave_tradition as lt
from ars_magica_manager.forms import menu_steps
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.models import Ability, Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import creation_tradition as ct


def _member(
    *vf_ids: str, traditions: tuple[str, ...] = ("trad_faerie_doctors",)
) -> Character:
    character = Character(id="c", name="Nuala", type="companion")
    character.traditions = list(traditions)
    character.virtues_flaws = [VirtueFlawInstance(v) for v in vf_ids]
    return character


def _choose(saga: Saga, character: Character) -> Choose:
    choose = wf.choose_tradition(saga, character)
    assert isinstance(choose, Choose)
    return choose


def _ticks(form: Form) -> dict[str, Any]:
    return {f.label: f.value for f in form.fields() if f.kind == "check"}


def test_the_leave_list_ticks_each_virtue_and_flaw_the_tradition_gave():
    doctor = _member(
        "vf_wise_one", "vf_curse_throwing", "vf_strong_willed", "vf_dutybound"
    )
    form = lt.leave_then(doctor, [], list)
    assert isinstance(form, Form)
    assert form.title == "Leave Faerie Doctors"
    assert form.save_label == "Leave"
    assert _ticks(form) == {"Wise One": True, "Curse-Throwing": True, "Dutybound": True}
    (intro,) = [f.value for f in form.fields() if f.kind == "info"]
    assert (
        intro
        == "Leaving Faerie Doctors. Select which Virtues/Flaws are removed (if any)"
    )


def test_in_play_the_leave_list_starts_ticked_too():
    doctor = _member("vf_wise_one")
    doctor.in_creation = False
    form = lt.leave_then(doctor, [], list)
    assert isinstance(form, Form)
    assert _ticks(form) == {"Wise One": True}


def test_an_older_criamon_sheet_gets_its_stations_listed():
    criamon = _member(
        "vf_the_enigma",
        "vf_station_of_the_perfect_tool",
        "vf_threshold_of_corporeal_repose",
        "vf_immortal_ascension_as_repose",
        traditions=("trad_criamon_mysteries",),
    )
    form = lt.leave_then(criamon, [], list)
    assert isinstance(form, Form)
    assert set(_ticks(form)) == {
        "The Enigma",
        "Station of the Perfect Tool",
        "Threshold of Corporeal Repose",
        "Immortal Ascension as Repose",
    }


def test_a_virtue_a_kept_tradition_requires_isnt_listed():
    both = _member(
        "vf_wise_one",
        "vf_dutybound",
        traditions=("trad_faerie_doctors", "trad_cailleach_phiseogach"),
    )
    form = lt.leave_then(both, ["trad_cailleach_phiseogach"], list)
    assert isinstance(form, Form)
    assert _ticks(form) == {"Dutybound": True}


def test_the_gift_is_never_listed():
    homunculus = _member(
        "vf_the_gift", "vf_homunculus_wizard", traditions=("trad_homunculus_wizards",)
    )
    assert ct.leave_list(homunculus, ["trad_homunculus_wizards"], []) == [
        "vf_homunculus_wizard"
    ]


def test_a_magus_keeps_hermetic_magus_and_their_houses_virtue():
    magus = _member(
        "vf_hermetic_magus",
        "vf_verditius_magic",
        "vf_whistle_up_the_wind",
        traditions=("trad_tempestaria", "trad_verditius_mysteries"),
    )
    magus.type = "magus"
    magus.hermetic.house = "house_verditius"
    left = ["trad_tempestaria", "trad_verditius_mysteries"]
    assert ct.leave_list(magus, left, []) == ["vf_whistle_up_the_wind"]


def test_the_openings_virtues_are_listed_only_for_a_gifted_member():
    # The Opening's free Virtues come only to a Gifted member who isn't a
    # magus (required_virtues), so only they are taken back.
    soqotran = ("trad_soqotran_sorcerers",)
    plain = _member("vf_puissant_ability", traditions=soqotran)
    assert ct.leave_list(plain, [*soqotran], []) == []
    gifted = _member("vf_the_gift", "vf_puissant_ability", traditions=soqotran)
    assert ct.leave_list(gifted, [*soqotran], []) == ["vf_puissant_ability"]


def test_leaving_two_traditions_asks_once_for_both():
    both = _member(
        "vf_wise_one",
        "vf_dutybound",
        traditions=("trad_faerie_doctors", "trad_cailleach_phiseogach"),
    )
    form = lt.leave_then(both, [], list)
    assert isinstance(form, Form)
    assert form.title == "Leave Faerie Doctors and Cailleach Phiseogach"
    assert set(_ticks(form)) == {"Wise One", "Dutybound"}


def test_leaving_keeps_the_traditions_arts_and_abilities():
    doctor = _member("vf_wise_one")
    doctor.abilities = [Ability(name="Faerie Lore", xp=15)]
    form = lt.leave_then(doctor, [], list)
    assert isinstance(form, Form)
    form.apply({"leave-vf_wise_one": True})
    assert [a.name for a in doctor.abilities] == ["Faerie Lore"]


def test_leave_removes_the_ticked_once_each_then_changes_and_notes():
    doctor = _member("vf_wise_one", "vf_dutybound", "vf_wise_one", "vf_faerie_friend")
    changed: list[str] = []

    def change() -> list[str]:
        doctor.traditions = []
        changed.append("left")
        return ["Joined nothing."]

    form = lt.leave_then(doctor, [], change)
    assert isinstance(form, Form)
    assert changed == []  # nothing changes until Leave
    told = form.apply(
        {
            "leave-vf_wise_one": True,
            "leave-vf_dutybound": True,
            "leave-vf_faerie_friend": False,
        }
    )
    assert [vf.vf_id for vf in doctor.virtues_flaws] == [
        "vf_wise_one",
        "vf_faerie_friend",
    ]
    assert doctor.traditions == []
    assert told == ["Removed: Wise One, Dutybound.", "Joined nothing."]


def test_choose_a_tradition_offers_no_tradition_first_only_to_a_member():
    saga = offer_only(Saga(id="s", name="S"), "trad_faerie_doctors", "trad_vitkir")
    outsider = _member(traditions=())
    assert _choose(saga, outsider).choices()[0].label != wf.NO_TRADITION
    first = _choose(saga, _member()).choices()[0]
    assert (first.label, first.action) == (wf.NO_TRADITION, True)


def test_a_member_of_a_tradition_no_longer_offered_can_still_leave_it():
    saga = offer_only(Saga(id="s", name="S"))
    doctor = _member("vf_wise_one")
    labels = [
        a.label for a in worksheet.panel_for(doctor, "concept").actions(saga, doctor)
    ]
    assert "Choose tradition" in labels
    choose = _choose(saga, doctor)
    assert [c.label for c in choose.choices()] == [wf.NO_TRADITION]


def test_no_tradition_leaves_through_the_list():
    saga = offer_only(Saga(id="s", name="S"), "trad_faerie_doctors")
    doctor = _member("vf_wise_one", "vf_dutybound")
    choose = _choose(saga, doctor)
    form = choose.apply(choose.choices()[0].value)
    assert isinstance(form, Form)
    assert doctor.traditions == ["trad_faerie_doctors"]  # Cancel keeps it
    told = form.apply({"leave-vf_wise_one": True, "leave-vf_dutybound": True})
    assert doctor.traditions == []
    assert doctor.virtues_flaws == []
    assert told == ["Removed: Wise One, Dutybound."]


def test_another_tradition_leaves_the_old_then_joins_the_new():
    saga = offer_only(Saga(id="s", name="S"), "trad_faerie_doctors", "trad_vitkir")
    doctor = _member("vf_wise_one")
    form = _choose(saga, doctor).apply("trad_vitkir")
    assert isinstance(form, Form)
    form.apply({"leave-vf_wise_one": True})
    assert doctor.traditions == ["trad_vitkir"]
    assert [vf.vf_id for vf in doctor.virtues_flaws] == ["vf_vitki"]


def test_the_same_tradition_again_asks_nothing_and_restores_what_it_needs():
    saga = offer_only(Saga(id="s", name="S"), "trad_faerie_doctors")
    doctor = _member()
    assert not isinstance(_choose(saga, doctor).apply("trad_faerie_doctors"), Form)
    assert doctor.traditions == ["trad_faerie_doctors"]
    assert "vf_wise_one" in {vf.vf_id for vf in doctor.virtues_flaws}


def test_unticking_in_the_traditions_form_leaves_through_the_list():
    doctor = _member("vf_wise_one", "vf_dutybound")
    doctor.in_creation = False
    values = {"tradition-trad_faerie_doctors": False, "tradition-trad_vitkir": True}
    form = menu_steps.apply_character_traditions(doctor, values)
    assert isinstance(form, Form)
    assert doctor.traditions == ["trad_faerie_doctors"]  # Cancel keeps it
    assert _ticks(form) == {"Wise One": True, "Dutybound": True}
    told = form.apply({"leave-vf_wise_one": True, "leave-vf_dutybound": False})
    assert doctor.traditions == ["trad_vitkir"]
    assert [vf.vf_id for vf in doctor.virtues_flaws] == ["vf_dutybound", "vf_vitki"]
    assert told == ["Removed: Wise One.", "Joining brings Vitki."]


def test_leaving_with_nothing_to_take_back_asks_nothing():
    doctor = _member("vf_strong_willed")

    def change() -> list[str]:
        doctor.traditions = []
        return []

    assert lt.leave_then(doctor, [], change) == []
    assert doctor.traditions == []
