"""Great and Poor (Characteristic) move the score they name: taking one
adds (or takes) a point, only from +3/+4 (-3/-4), and removing it gives
the point back."""

from ars_magica_manager.models import Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import creation_characteristics as cch


def _great(key: str = "intelligence") -> VirtueFlawInstance:
    return VirtueFlawInstance("vf_great_characteristic", {"characteristic": key})


def _poor(key: str = "presence") -> VirtueFlawInstance:
    return VirtueFlawInstance("vf_poor_characteristic", {"characteristic": key})


def _magus(**scores: int) -> tuple[Saga, Character]:
    saga = Saga(id="s", name="S", current_year=1220)
    character = Character(id="c", name="Corvinus", type="magus")
    for key, score in scores.items():
        setattr(character.characteristics, key, score)
    return saga, character


def test_great_needs_three_and_stops_at_five():
    saga, corvinus = _magus(intelligence=2)
    assert cch.virtue_refusal(saga, corvinus, _great()) == (
        "Great Intelligence needs Intelligence at +3 first (it is +2)."
    )
    for score in (3, 4):
        corvinus.characteristics.intelligence = score
        assert cch.virtue_refusal(saga, corvinus, _great()) == ""
    corvinus.characteristics.intelligence = 5
    assert "already +5" in cch.virtue_refusal(saga, corvinus, _great())


def test_two_copies_take_three_to_five_and_back():
    saga, corvinus = _magus(intelligence=3)
    for expected in (4, 5):
        cch.apply_virtue(saga, corvinus, _great())
        corvinus.virtues_flaws.append(_great())
        assert corvinus.characteristics.intelligence == expected
    assert cch.removal_changes(saga, corvinus, _great()) == [
        ("intelligence", "Intelligence", 5, 4)
    ]
    cch.unapply_virtue(saga, corvinus, _great())
    assert corvinus.characteristics.intelligence == 4


def test_removing_great_from_a_score_it_never_raised_moves_nothing():
    # A save from before Great raised the score: Int +3 with two copies.
    saga, corvinus = _magus(intelligence=3)
    assert cch.removal_changes(saga, corvinus, _great()) == []
    cch.unapply_virtue(saga, corvinus, _great())
    assert corvinus.characteristics.intelligence == 3


def test_poor_mirrors_great():
    saga, character = _magus(presence=-2)
    assert "at -3 first" in cch.virtue_refusal(saga, character, _poor())
    character.characteristics.presence = -3
    assert cch.virtue_refusal(saga, character, _poor()) == ""
    cch.apply_virtue(saga, character, _poor())
    assert character.characteristics.presence == -4
    assert cch.removal_changes(saga, character, _poor()) == [
        ("presence", "Presence", -4, -3)
    ]


def test_great_on_a_child_counts_from_the_score_before_the_age_modifier():
    # Age 10: -2 on each, so Int +1 shown is +3.
    saga, child = _magus(intelligence=1)
    child.background.year_born = 1210
    assert cch.virtue_refusal(saga, child, _great()) == ""
    cch.apply_virtue(saga, child, _great())
    assert child.characteristics.intelligence == 2
