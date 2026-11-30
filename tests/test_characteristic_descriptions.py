"""What the inspector says of a Characteristic: the book's description
with its page (Ars Magica Definitive Edition p. 27; Cunning pp. 426, 436),
the score, and a character's Aging Points in it (DE p. 392)."""

from __future__ import annotations

from dataclasses import fields

from ars_magica_manager.models import Characteristics
from ars_magica_manager.rules import characteristics


def test_every_characteristic_and_cunning_has_a_description_and_its_page() -> None:
    names = [f.name for f in fields(Characteristics)]
    assert list(characteristics.DESCRIPTIONS) == [*names, "cunning"]
    for name in names:
        assert characteristics.DESCRIPTIONS[name].page == "DE p. 27"
    assert characteristics.DESCRIPTIONS["cunning"].page == "DE pp. 426, 436"
    assert all(d.text for d in characteristics.DESCRIPTIONS.values())


def test_the_inspector_shows_the_name_score_description_and_page() -> None:
    title, subtitle, markup = characteristics.inspected("strength", 1)
    assert (title, subtitle) == ("Strength", "Characteristic  ·  +1")
    assert characteristics.DESCRIPTIONS["strength"].text in markup
    assert "(DE p. 27)" in markup
    assert "Aging Points" not in markup
    assert characteristics.inspected("presence", 0)[1] == "Characteristic  ·  0"


def test_an_animals_cunning_is_described_as_cunning() -> None:
    title, subtitle, markup = characteristics.inspected(
        "intelligence", -2, cunning=True
    )
    assert (title, subtitle) == ("Cunning", "Characteristic  ·  -2")
    assert characteristics.DESCRIPTIONS["cunning"].text in markup
    assert "(DE pp. 426, 436)" in markup


def test_a_characters_aging_points_say_when_the_score_drops() -> None:
    """DE p. 392: Communication +2 drops to +1 at its third Aging Point,
    Stamina -3 to -4 at its fourth."""
    markup = characteristics.inspected("communication", 2, aging_points=2)[2]
    assert "[b]Aging Points:[/] 2; the 3rd drops it to +1 (DE p. 392)." in markup
    markup = characteristics.inspected("stamina", -3, aging_points=0)[2]
    assert "[b]Aging Points:[/] 0; the 4th drops it to -4 (DE p. 392)." in markup


def test_aging_points_past_a_lowered_score_drop_it_at_the_next_point() -> None:
    """A score lowered below its Aging Points (Strength set from +3 to +1
    with 2 Aging Points in it) drops at the very next point, as aging
    places it (DE p. 392: more Aging Points than the score's size)."""
    markup = characteristics.inspected("strength", 1, aging_points=2)[2]
    assert "[b]Aging Points:[/] 2; the 3rd drops it to 0 (DE p. 392)." in markup


def test_aging_points_that_never_lower_it_say_so() -> None:
    """A character whose Aging Points never lower their Characteristics
    (an unaging Virtue) keeps the score however many they gain."""
    markup = characteristics.inspected(
        "strength", 1, aging_points=4, lowered_by_aging=False
    )[2]
    assert "[b]Aging Points:[/] 4; they never lower it." in markup
    assert "drops" not in markup
