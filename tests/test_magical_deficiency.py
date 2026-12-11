"""A vitki's Magical Deficiency (Hedge Magic RE pp. 122-123): a script
holding a deficient rune casts at half its Casting Total, or, the grave
form, the rune can't be used at all. The count of runes named says which:
a Minor names three to halve or one that is grave, a Major an aett to
halve or three that are grave."""

from __future__ import annotations

from ars_magica_manager import catalog
from ars_magica_manager.entered_dice import EnteringDice
from ars_magica_manager.forms import hedge_cast
from ars_magica_manager.forms import virtue as virtue_form
from ars_magica_manager.models import (
    Ability,
    Character,
    Saga,
    TraditionDef,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import creation_tradition as ct
from ars_magica_manager.rules import hedge_casting as hc
from ars_magica_manager.rules.xp import xp_for_score

MINOR = "vf_minor_magical_deficiency"
MAJOR = "vf_major_magical_deficiency"


def _vitkir() -> TraditionDef:
    return catalog.load_tradition_catalog_by_id()["trad_vitkir"]


def _vitki(flaw: str, runes: str) -> tuple[Saga, Character]:
    """Ulf, Stamina 2, Fehu 6 and Isa 6, with a Magical Deficiency."""
    vitki = Character(id="v", name="Ulf", type="companion")
    vitki.traditions = ["trad_vitkir"]
    vitki.virtues_flaws = [
        VirtueFlawInstance("vf_the_gift"),
        VirtueFlawInstance(flaw, params={"runes": runes}),
    ]
    ct.open_tradition(vitki)
    vitki.characteristics.stamina = 2
    for name in ("Fehu", "Isa"):
        held = next((a for a in vitki.abilities if a.name == name), None)
        if held is None:
            held = Ability(name, xp=0)
            vitki.abilities.append(held)
        held.xp = xp_for_score(6, 1)
    return Saga(id="s", name="S", current_year=1220, characters=[vitki]), vitki


def _cast(saga: Saga, vitki: Character, rune: str) -> list[str]:
    """Ulf casts a script of `rune` at level 10, the die showing 7."""
    values = {f.key: f.value for f in hedge_cast.fields(saga, vitki)}
    values |= {"casting": rune, "level": 10, "aura": 0}
    assert hedge_cast.problem(saga, vitki, values) is None
    told = hedge_cast.cast(saga, vitki, values, EnteringDice((7,)))
    assert isinstance(told, list)
    return told


def test_a_minor_deficiency_halves_a_script_holding_one_of_its_three_runes() -> None:
    # p. 123: three runes; whenever a script includes one, the casting
    # total is halved. Fehu 6 + Stamina 2 + die 7 = 15, halved to 7.
    saga, vitki = _vitki(MINOR, "fehu, uruz, thurisaz")
    halved = _cast(saga, vitki, "Fehu")[0]
    plain = _cast(saga, vitki, "Isa")[0]
    assert ": 7 against level 10" in halved
    assert ": 15 against level 10" in plain


def test_the_line_says_the_total_was_halved() -> None:
    saga, vitki = _vitki(MINOR, "fehu, uruz, thurisaz")
    assert "Stress die 7 × 1/2: 7 against" in _cast(saga, vitki, "Fehu")[0]


def test_a_grave_minor_deficiency_bars_its_one_rune() -> None:
    # p. 123: a grave deficiency with a single rune; he can't use it.
    saga, vitki = _vitki(MINOR, "Fehu")
    offered = next(f for f in hedge_cast.fields(saga, vitki) if f.key == "casting")
    labels = [label for label, _ in offered.options]
    assert not any("Fehu" in label for label in labels)
    assert any("Isa" in label for label in labels)


def test_a_major_deficiency_over_an_aett_halves_and_over_three_runes_bars() -> None:
    # pp. 122-123: every rune of an aett halves; three runes are grave.
    aett = "Hagalaz Naudiz Isa Jera Ihwaz Perth Algiz Sowilo"
    saga, vitki = _vitki(MAJOR, aett)
    assert ": 7 against level 10" in _cast(saga, vitki, "Isa")[0]
    _, barred = hc.deficient_runes(_vitki(MAJOR, "Isa, Jera, Ihwaz")[1])
    assert barred == {"isa", "jera", "ihwaz"}


def test_a_capitalised_rune_from_an_apprenticeship_is_still_read() -> None:
    # p. 124: the master below 2 gives a Minor Flaw "with that rune", kept
    # as typed ("Gebo"); one rune is the grave form.
    _, vitki = _vitki(MINOR, "Gebo")
    assert hc.deficient_runes(vitki) == (set(), {"gebo"})


def test_the_runes_field_says_what_the_count_of_runes_does() -> None:
    (minor,) = virtue_form.param_fields(["runes"], entry_id=MINOR)
    (major,) = virtue_form.param_fields(["runes"], entry_id=MAJOR)
    assert minor.placeholder == "e.g. Fehu, Uruz, Thurisaz"
    assert minor.hint.startswith(
        "Three runes: a script with one of them casts at half."
    )
    assert major.hint.startswith("An aett, all eight of its runes:")


def test_a_lab_total_is_not_halved() -> None:
    _, vitki = _vitki(MINOR, "fehu, uruz, thurisaz")
    tradition = _vitkir()
    lab = next(r for r in tradition.casting if r.kind == "rune" and r.lab)
    score = hc.casting_score(vitki, tradition, lab, ("Fehu",), saga=None)
    assert not any(line.multiplier for line in score.lines)
