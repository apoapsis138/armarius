"""True Faith Score and Faith Points."""

from ars_magica_manager import faith
from ars_magica_manager.models import Character, VirtueFlawInstance


def _believer(**background) -> Character:
    character = Character(
        id="c1",
        name="Brother Anselm",
        type="companion",
        virtues_flaws=[VirtueFlawInstance(vf_id=faith.TRUE_FAITH_ID)],
    )
    for key, value in background.items():
        setattr(character.background, key, value)
    return character


def test_the_sheet_shows_faith_for_the_virtue_or_any_points():
    assert faith.shows_faith(_believer())
    grog = Character(id="g", name="Hugo", type="grog")
    assert not faith.shows_faith(grog)
    grog.background.faith_points = 1  # from a pilgrimage
    assert faith.shows_faith(grog)


def test_warnings():
    believer = _believer()
    believer.in_creation = True
    assert faith.faith_warnings(believer, 1, "companion") == []
    assert faith.faith_warnings(believer, 2, "companion") == [
        "A True Faith Score of 2 or more is for a Mythic Companion."
    ]
    assert faith.faith_warnings(believer, 3, "mythic companion") == []
    grog = Character(id="g", name="Hugo", type="grog", in_creation=True)
    assert faith.faith_warnings(grog, 1, "grog") == [
        "Only a character with the True Faith Virtue has a Score."
    ]
    assert faith.faith_warnings(grog, 0, "grog") == []


def test_in_play_a_higher_score_is_no_mythic_companion_warning():
    believer = _believer()  # In Play
    assert faith.faith_warnings(believer, 3, "companion") == []
    grog = Character(id="g", name="Hugo", type="grog")
    assert (
        "saving adds the True Faith Virtue" in faith.faith_warnings(grog, 1, "grog")[0]
    )
