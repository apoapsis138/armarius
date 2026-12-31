"""Which aura holds sway over a Place on a day, and at what rating.

All *Ars Magica Fifth Edition: Definitive Edition*, printed pages: auras and
which of two holds sway pp. 409-410, what the Infernal and the Divine do on some
days pp. 415 and 418, regiones pp. 420-422."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import pytest

from armarius.records import Aura, DayKind, DayRating, Place, Realm, SupernaturalRealm
from armarius.rules import Sway, Today, sway_over

MAGIC, FAERIE = Aura(realm="magic", rating=3), Aura(realm="faerie", rating=5)
DIVINE, INFERNAL = Aura(realm="divine", rating=4), Aura(realm="infernal", rating=4)
PLAIN = Today()
EVE = Today(named_days={"eve": "Midsummer Eve"})


def _today(*kinds: DayKind, **more: Any) -> Today:
    return Today(kinds=frozenset(kinds), **more)


def _rated(aura: Aura, *ratings: DayRating) -> Aura:
    return replace(aura, day_ratings=ratings)


def _on(kind: DayKind, rating: int) -> DayRating:
    return DayRating(rating=rating, day_kind=kind)


def _place(*auras: Aura, **more: Any) -> Place:
    return Place(**{"id": "here", "name": "Here", "auras": auras, **more})


#: "Most of the time, the village has a Dominion aura; however, at night, or on
#: days that correspond to ancient pagan holidays", the mound's Faerie aura
#: holds sway (DE p. 410).
VILLAGE = _place(
    replace(DIVINE, rating=3),
    replace(
        FAERIE,
        rating=2,
        day_ratings=(_on("night", 4), DayRating(rating=5, named_day="eve")),
    ),
)
#: "Some auras only appear at particular times" (DE p. 409).
NIGHTLY = Aura(realm="faerie", rating=0, day_ratings=(_on("night", 5),))
TIED = _place(FAERIE, replace(MAGIC, rating=5))


@pytest.mark.parametrize(
    ("place", "today", "expected"),
    [
        (VILLAGE, PLAIN, ("divine", 3, ())),
        (VILLAGE, _today("night"), ("faerie", 4, ("night",))),
        (VILLAGE, EVE, ("faerie", 5, ("Midsummer Eve",))),
        # One named day comes before any kind of day.
        (
            VILLAGE,
            replace(EVE, kinds=frozenset({"night"})),
            ("faerie", 5, ("Midsummer Eve",)),
        ),
        # The first listed wins a tie, judged after today's changes.
        (TIED, PLAIN, ("faerie", 5, ())),
        (replace(TIED, auras=TIED.auras[::-1]), PLAIN, ("magic", 5, ())),
        (
            _place(_rated(FAERIE, _on("night", 4)), DIVINE),
            _today("night"),
            ("faerie", 4, ("night",)),
        ),
        # Of two kinds of day, the furthest from usual; as far, the higher.
        (
            _place(_rated(DIVINE, _on("sunday", 5), _on("night", 2))),
            _today("sunday", "night"),
            ("divine", 2, ("night",)),
        ),
        (
            _place(_rated(DIVINE, _on("sunday", 6), _on("night", 2))),
            _today("sunday", "night"),
            ("divine", 6, ("Sunday",)),
        ),
        (
            _place(_rated(DIVINE, _on("sunday", 6), _on("holy_day", 6))),
            _today("sunday", "holy_day"),
            ("divine", 6, ("Sunday", "a holy day")),
        ),
        # A rating of its own that is the usual one is no change to explain.
        (_place(_rated(DIVINE, _on("night", 4))), _today("night"), ("divine", 4, ())),
        (_place(NIGHTLY), PLAIN, None),
        (
            _place(NIGHTLY),
            _today("night"),
            ("faerie", 5, ("night",)),
        ),
        (_place(_rated(FAERIE, _on("sunday", 0))), _today("sunday"), None),
        (_place(mundane=True), PLAIN, None),
        (_place(), PLAIN, None),
        # A day the catalog no longer has, or that isn't today, changes nothing.
        (
            _place(_rated(FAERIE, DayRating(rating=9, named_day="gone:feast"))),
            EVE,
            ("faerie", 5, ()),
        ),
        (
            _place(_rated(FAERIE, DayRating(rating=9, entry_id="eve"))),
            EVE,
            ("faerie", 5, ()),
        ),
    ],
)
def test_one_aura_holds_sway_at_todays_rating(
    place: Place, today: Today, expected: tuple[Realm, int, tuple[str, ...]] | None
):
    sway = sway_over((place,), today, {})
    if expected is None:
        assert sway == Sway()
        return
    realm, rating, because_of = expected
    assert sway == Sway(
        place_id="here", realm=realm, rating=rating, because_of=because_of
    )


SUNDAY_NIGHT = _today("sunday", "night")
CHANGES: Mapping[tuple[SupernaturalRealm, DayKind], int] = {
    ("divine", "sunday"): 1,
    ("divine", "holy_day"): 1,
    ("divine", "night"): -2,
    ("infernal", "night"): 1,
    ("infernal", "sunday"): -1,
    ("infernal", "easter_saturday"): 3,
    ("infernal", "holy_day"): -9,
}


@pytest.mark.parametrize(
    ("aura", "today", "rating", "because_of"),
    [
        # The biggest rise and the biggest fall, once each (DE pp. 415, 418).
        (DIVINE, SUNDAY_NIGHT, 3, ("Sunday", "night")),
        (DIVINE, _today("sunday", "holy_day"), 5, ("Sunday", "a holy day")),
        (INFERNAL, SUNDAY_NIGHT, 4, ()),
        (INFERNAL, _today("easter_saturday", "evil_day"), 7, ("Easter Saturday",)),
        # A change alone neither ends an aura nor takes it past 10.
        (INFERNAL, _today("holy_day"), 1, ("a holy day",)),
        (
            replace(INFERNAL, rating=9),
            _today("easter_saturday"),
            10,
            ("Easter Saturday",),
        ),
        (MAGIC, SUNDAY_NIGHT, 3, ()),
        # A rating of its own stands as it is.
        (_rated(DIVINE, _on("night", 2)), SUNDAY_NIGHT, 2, ("night",)),
    ],
)
def test_the_sagas_changes_move_an_aura_with_no_rating_of_its_own_today(
    aura: Aura, today: Today, rating: int, because_of: tuple[str, ...]
):
    sway = sway_over((_place(aura),), today, CHANGES)
    assert (sway.rating, sway.because_of) == (rating, because_of)


def test_a_place_with_no_aura_has_that_of_the_one_it_is_inside():
    """What stands inside a regio level is in the regio too, whatever aura it
    has of its own (DE p. 421)."""
    outer = _place(DIVINE, id="outer")
    regio = _place(FAERIE, id="regio", relation="regio", parent_id="outer")
    room = _place(id="room", parent_id="regio")
    of_outer = Sway(place_id="outer", realm="divine", rating=4)
    of_regio = Sway(place_id="regio", realm="faerie", rating=5, in_regio=True)
    assert sway_over((outer,), PLAIN, {}) == of_outer
    assert sway_over((regio, outer), PLAIN, {}) == of_regio
    assert sway_over((room, regio, outer), PLAIN, {}) == of_regio
    assert sway_over((_place(), outer), PLAIN, {}) == of_outer
    shrine = _place(DIVINE, id="shrine", parent_id="regio")
    held = sway_over((shrine, regio, outer), PLAIN, {})
    assert held == replace(of_outer, place_id="shrine", in_regio=True)

    mundane = _place(id="cell", mundane=True)
    asleep = _place(_rated(FAERIE, _on("sunday", 0)), id="mound")
    assert sway_over((mundane, outer), PLAIN, {}) == Sway()
    # Its own auras are the ones it has, even on a day none of them is there.
    assert sway_over((asleep, outer), _today("sunday"), {}) == Sway()
    # In a regio with no aura today is in it all the same.
    nightly = replace(regio, auras=(NIGHTLY,))
    assert sway_over((nightly, outer), PLAIN, {}) == Sway(in_regio=True)
    assert sway_over((mundane, regio, outer), PLAIN, {}) == Sway(in_regio=True)
