"""What joining a tradition adds, and what the book only suggests."""

import pytest
from support import offer_only

from ars_magica_manager.commands import Form
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.forms.leave_tradition import LEAVE_KEY, leave_fields, leave_then
from ars_magica_manager.markup import plain
from ars_magica_manager.models import Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import creation_tradition as ct
from ars_magica_manager.rules.creation_base import checks


def _join(tradition_id: str) -> list[str]:
    character = Character(id="c", name="Hild", type="companion")
    ct.join(character, tradition_id)
    return [vf.vf_id for vf in character.virtues_flaws]


@pytest.mark.parametrize(
    ("tradition_id", "never"),
    [
        # Skinchanger (hyena) is among the favored Abilities, not the
        # required Virtues: Between Sand and Sea pp. 118-119.
        ("trad_bouda", "vf_skinchanger"),
        # Elysian Ecstasy is gained by Initiation: The Sundered Eagle
        # pp. 23, 125-127.
        ("trad_children_of_olympos", "vf_elysian_ecstasy"),
        # Slow Caster is only what a member "should take": Between Sand and
        # Sea pp. 93-94.
        ("trad_imhergi", "vf_slow_caster"),
    ],
)
def test_joining_leaves_out_what_the_book_does_not_require(
    tradition_id: str, never: str
):
    assert never not in _join(tradition_id)


def _detail(saga: Saga, character: Character, tradition_id: str) -> str:
    choices = wf.choose_tradition(saga, character).choices()
    return plain(next(c.detail for c in choices if c.value == tradition_id))


def test_the_details_list_what_joining_adds_and_the_flaw_it_requires():
    # Pharmacopoeians: the package, with one of Soft-Hearted, Noncombatant
    # or Vow (Pacifism): Houses of Hermes: Societates pp. 123, 125.
    saga = offer_only(Saga(id="s", name="S"), "trad_pharmacopoeians")
    magus = Character(id="m", name="Galla", type="magus")
    magus.hermetic.house = "house_ex_miscellanea"
    # What the character already holds isn't added again.
    magus.virtues_flaws = [VirtueFlawInstance("vf_hermetic_magus")]
    detail = _detail(saga, magus, "trad_pharmacopoeians")
    assert detail.endswith(
        "\n\nJoining adds\n"
        "• Mythic Herbalism\n• Root-Cutter\n• Deficient Technique\n"
        "• Minor Magical Focus\n\n"
        "Joining requires one of these Flaws\n"
        "• Soft-Hearted\n• Noncombatant\n• Vow (Pacifism)\n\n"
        "Add your choice manually in the Virtues and Flaws step."
    )


def test_a_tradition_with_no_suggestions_shows_only_what_joining_adds():
    saga = offer_only(Saga(id="s", name="S"), "trad_nightwalkers")
    detail = _detail(
        saga, Character(id="c", name="A", type="companion"), "trad_nightwalkers"
    )
    assert detail.endswith(
        "\n\nJoining adds\n• Nightwalker\n• Nightwalker Tradition (Tradition)"
    )
    assert "Suggested" not in detail


def test_a_tradition_that_adds_nothing_says_so():
    saga = offer_only(Saga(id="s", name="S"), "trad_debterah")
    detail = _detail(
        saga, Character(id="c", name="A", type="companion"), "trad_debterah"
    )
    assert "\n\nJoining adds nothing\n\n" in detail


def test_suggested_virtues_show_their_choose_one_groups_and_specs():
    # Without Realms of Power: The Divine a debtera should have Clerk or
    # Educated, Enchanting Music, and Sense Holiness/Unholiness or Wise One:
    # Lands of the Nile p. 114.
    saga = offer_only(Saga(id="s", name="S"), "trad_debterah")
    detail = _detail(
        saga, Character(id="c", name="A", type="companion"), "trad_debterah"
    )
    assert detail.endswith(
        "\n\nJoining adds nothing\n\n"
        "Suggested, choose one\n• Clerk\n• Educated\n\n"
        "Suggested\n• Enchanting Music\n\n"
        "Suggested, choose one\n• Sense Holiness and Unholiness\n• Wise One\n\n"
        "Add any you want manually in the Virtues and Flaws step."
    )


def test_a_gifted_members_opening_virtues_are_part_of_what_joining_adds():
    saga = offer_only(Saga(id="s", name="S"), "trad_imhergi")
    gifted = Character(id="c", name="A", type="companion")
    gifted.virtues_flaws = [VirtueFlawInstance("vf_the_gift")]
    assert "• Entreat the Powers" in _detail(saga, gifted, "trad_imhergi")
    ungifted = Character(id="u", name="B", type="companion")
    assert "• Entreat the Powers" not in _detail(saga, ungifted, "trad_imhergi")


def test_leaving_also_offers_to_take_back_a_suggested_virtue_held():
    bouda = Character(id="c", name="A", type="companion")
    bouda.traditions = ["trad_bouda"]
    bouda.virtues_flaws = [VirtueFlawInstance("vf_skinchanger")]
    assert ct.leave_list(bouda, ["trad_bouda"], []) == ["vf_skinchanger"]


def test_a_suggested_virtue_on_the_leave_list_starts_unticked():
    # Joining never added it, so the player may have bought it themselves.
    bouda = Character(id="c", name="A", type="companion")
    bouda.traditions = ["trad_bouda"]
    bouda.virtues_flaws = [
        VirtueFlawInstance("vf_folk_witch"),
        VirtueFlawInstance("vf_skinchanger"),
    ]
    ticks = {
        f.key.removeprefix(LEAVE_KEY): f.value
        for f in leave_fields(bouda, ["trad_bouda"], [])
        if f.key.startswith(LEAVE_KEY)
    }
    assert ticks == {"vf_folk_witch": True, "vf_skinchanger": False}


@pytest.mark.parametrize(
    ("detail", "offered"), [("Pacifism", True), ("Chastity", False)]
)
def test_leaving_offers_a_required_flaw_only_with_the_spec_the_book_names(
    detail: str, offered: bool
):
    # The Pharmacopoeians' Vow is Vow (Pacifism): Houses of Hermes:
    # Societates pp. 123, 125. Another Vow is the player's own.
    member = Character(id="c", name="A", type="companion")
    member.traditions = ["trad_pharmacopoeians"]
    member.virtues_flaws = [VirtueFlawInstance("vf_vow", {"detail": detail})]
    taken = ct.leave_list(member, ["trad_pharmacopoeians"], [])
    assert ("vf_vow" in taken) is offered


def test_the_required_flaw_on_the_leave_list_starts_ticked():
    # The tradition required it, like the Virtues joining adds.
    member = Character(id="c", name="A", type="companion")
    member.traditions = ["trad_pharmacopoeians"]
    member.virtues_flaws = [VirtueFlawInstance("vf_noncombatant")]
    ticks = {
        f.key.removeprefix(LEAVE_KEY): f.value
        for f in leave_fields(member, ["trad_pharmacopoeians"], [])
        if f.key.startswith(LEAVE_KEY)
    }
    assert ticks == {"vf_noncombatant": True}


def test_leaving_takes_back_the_vow_the_tradition_required_not_another():
    member = Character(id="c", name="A", type="companion")
    member.traditions = ["trad_pharmacopoeians"]
    member.virtues_flaws = [
        VirtueFlawInstance("vf_vow", {"detail": "Pacifism"}),
        VirtueFlawInstance("vf_vow", {"detail": "Chastity"}),
    ]
    form = leave_then(member, [], list)
    assert isinstance(form, Form)
    (tick,) = [f for f in form.fields() if f.key == LEAVE_KEY + "vf_vow"]
    assert tick.label == "Vow (Pacifism)"
    form.apply({LEAVE_KEY + "vf_vow": True})
    assert member.virtues_flaws == [
        VirtueFlawInstance("vf_vow", {"detail": "Chastity"})
    ]


def _choice_check(
    *held: VirtueFlawInstance, magus: bool = True
) -> tuple[str, str, str]:
    member = Character(id="c", name="A", type="magus" if magus else "companion")
    if magus:
        member.hermetic.house = "house_ex_miscellanea"
    member.in_creation = True
    member.traditions = ["trad_pharmacopoeians"]
    member.virtues_flaws = list(held)
    found = [
        c
        for c in checks(Saga(id="s", name="S"), member, "virtues_flaws")
        if c.label.startswith("Take one of")
    ]
    assert len(found) == 1
    return found[0].step, found[0].status, found[0].detail


def test_a_member_without_the_required_flaw_is_told_to_take_one():
    # Houses of Hermes: Societates pp. 123, 125.
    assert _choice_check() == ("virtues_flaws", "todo", "none taken")
    assert _choice_check(magus=False)[1] == "todo"
    other_vow = VirtueFlawInstance("vf_vow", {"detail": "Chastity"})
    assert _choice_check(other_vow)[1] == "todo"


def test_the_required_flaws_check_names_the_group():
    member = Character(id="c", name="A", type="companion")
    member.in_creation = True
    member.traditions = ["trad_pharmacopoeians"]
    (found,) = [
        c
        for c in checks(Saga(id="s", name="S"), member, "virtues_flaws")
        if c.label.startswith("Take one of")
    ]
    assert found.label == "Take one of Soft-Hearted, Noncombatant or Vow (Pacifism)"


@pytest.mark.parametrize("detail", ["Pacifism", "pacifism ", " PACIFISM"])
def test_a_member_with_one_of_the_required_flaws_passes(detail: str):
    vow = VirtueFlawInstance("vf_vow", {"detail": detail})
    step, status, _ = _choice_check(vow)
    assert (step, status) == ("virtues_flaws", "pass")


def test_leaving_keeps_what_a_kept_tradition_suggests():
    # The faerie doctors require Wise One and the debterah suggest it.
    both = Character(id="c", name="A", type="companion")
    both.traditions = ["trad_faerie_doctors", "trad_debterah"]
    both.virtues_flaws = [VirtueFlawInstance("vf_wise_one")]
    assert "vf_wise_one" not in ct.leave_list(
        both, ["trad_faerie_doctors"], ["trad_debterah"]
    )


def test_joining_the_pharmacopoeians_leaves_the_flaw_to_choose():
    # One of Soft-Hearted, Noncombatant or Vow (Pacifism) is required, and
    # the player picks which: Houses of Hermes: Societates p. 125.
    joined = _join("trad_pharmacopoeians")
    assert "vf_mythic_herbalism" in joined
    assert not {"vf_soft_hearted", "vf_noncombatant", "vf_vow"} & set(joined)


def test_joining_the_debterah_adds_nothing():
    # With Realms of Power: The Divine the debterah have favored Abilities
    # only: Lands of the Nile p. 114.
    assert _join("trad_debterah") == []
