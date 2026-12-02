"""A Personality Flaw's trait on the creation worksheet: a Minor Flaw's
trait is +3 or -3 and a Major Flaw's +6 or -6 (DE p. 52)."""

from __future__ import annotations

from ars_magica_manager import catalog
from ars_magica_manager.models import Character, Saga, ScoredTrait, VirtueFlawInstance
from ars_magica_manager.rules import creation as rules
from ars_magica_manager.rules import flaw_traits


def _finish(*traits: tuple[str, int], flaws: tuple[str, ...] = (), grows: bool = False):
    character = Character(id="c", name="C", type="companion", in_creation=True)
    character.background.year_born = 1195
    character.virtues_flaws = [VirtueFlawInstance(vf_id) for vf_id in flaws]
    character.personality_traits = [
        ScoredTrait(n, s, gains_xp=grows) for n, s in traits
    ]
    saga = Saga(id="s", name="S", current_year=1220)
    found = rules.checks(saga, character, "finish")
    return {c.label: (c.status, c.detail) for c in found}


def _about(found: dict[str, tuple[str, str]], word: str):
    """The checks whose label names `word`, other than the general ones."""
    return {k: v for k, v in found.items() if word.lower() in k.lower()}


def test_a_major_flaw_trait_of_six_passes_either_way():
    for score in (6, -6):
        found = _finish(("Wrathful", score), flaws=("vf_wrathful_major",))
        assert _about(found, "Wrathful") == {
            "Wrathful ±6 for Wrathful (Major)": ("pass", f"{score:+d}")
        }


def test_a_major_flaw_trait_of_three_gets_advice_naming_six():
    found = _finish(("Wrathful", 3), flaws=("vf_wrathful_major",))
    assert _about(found, "Wrathful") == {
        "Wrathful ±6 for Wrathful (Major)": ("advice", "+3")
    }


def test_a_minor_flaw_trait_of_five_gets_advice_naming_three():
    found = _finish(("Greedy", 5), flaws=("vf_greedy",))
    assert _about(found, "Greedy") == {"Greedy ±3 for Greedy (Minor)": ("advice", "+5")}


def test_a_trait_past_three_with_no_flaw_needs_a_major_one():
    found = _finish(("Brave", 4))
    assert _about(found, "Brave") == {
        "Brave past ±3 needs a Major Personality Flaw": ("advice", "+4")
    }


def test_a_listed_flaw_with_no_trait_is_nudged():
    found = _finish(("Curious", 1), flaws=("vf_proud_major",))
    assert _about(found, "Proud") == {
        "Proud (Major): add a trait of ±6": ("advice", "missing")
    }


def test_an_unlisted_flaw_with_no_trait_is_quiet():
    found = _finish(("Curious", 1), flaws=("vf_vow_major",))
    assert _about(found, "Vow") == {}


def test_an_unlisted_flaw_with_a_same_named_trait_is_sized():
    found = _finish(("Vow", 3), flaws=("vf_vow_major",))
    assert _about(found, "Vow") == {"Vow ±6 for Vow (Major)": ("advice", "+3")}


def test_a_trait_names_its_flaw_in_brackets_or_any_capitals():
    found = _finish(("Quick to anger (Wrathful)", 6), flaws=("vf_wrathful_major",))
    assert found["Quick to anger (Wrathful) ±6 for Wrathful (Major)"] == (
        "pass",
        "+6",
    )
    found = _finish(("wrathful", -6), flaws=("vf_wrathful_major",))
    assert found["wrathful ±6 for Wrathful (Major)"] == ("pass", "-6")


def test_a_flaw_named_before_its_detail_is_its_trait():
    found = _finish(("Driven (Avenge Father)", 6), flaws=("vf_driven_major",))
    assert _about(found, "Driven") == {
        "Driven (Avenge Father) ±6 for Driven (Major)": ("pass", "+6")
    }


def test_a_trait_that_grows_by_xp_is_not_sized():
    """Hubris starts at 1 and grows by experience (its Flaw says so)."""
    character_traits = (("Hubris", 1), ("Wrathful", 7))
    found = _finish(*character_traits, flaws=("vf_hubris",), grows=True)
    assert _about(found, "Hubris") == {}
    assert _about(found, "Wrathful") == {}


def test_a_trait_past_three_beside_an_unnamed_major_flaw_says_to_name_it():
    found = _finish(("Quick-Tempered", 5), flaws=("vf_wrathful_major",))
    assert _about(found, "Quick-Tempered") == {
        "Quick-Tempered past ±3 names no Major Personality Flaw": ("advice", "+5")
    }


def test_every_trait_named_flaw_is_a_catalog_personality_flaw():
    names = {
        d.name
        for d in catalog.load_virtue_flaw_catalog_by_id().values()
        if d.type == "Flaw" and d.category == "Personality"
    }
    assert flaw_traits.TRAIT_NAMED <= names


def test_a_trait_past_six_warns():
    found = _finish(("Wrathful", 7), flaws=("vf_wrathful_major",))
    assert _about(found, "Wrathful") == {"Wrathful from -6 to +6": ("warn", "+7")}


def test_a_trait_that_only_starts_with_the_flaw_is_not_its_trait():
    found = _finish(("Wrathful at sea", 2), flaws=("vf_wrathful_major",))
    assert _about(found, "Wrathful") == {
        "Wrathful (Major): add a trait of ±6": ("advice", "missing")
    }
