"""A beast the books give only as a sketch, or as changes to another beast,
has the Characteristics and Fatigue Levels its Qualities give (HoH:MC
pp. 39-43). A catalog entry built that way says so in "worked_out": the
p. 40 template (or its own Characteristic points) and its creature type, or
the catalog key of the beast it changes. Printed blocks have no such field
and stay as printed."""

from collections import Counter
from collections.abc import Callable

import pytest

from ars_magica_manager import bestiary_book
from ars_magica_manager.bestiary_book import BookCreature

#: HoH:MC p. 39: Cunning, Perception, Presence, Communication by type.
MENTAL = {
    "Clawed Beast": (0, 0, -2, -5),
    "Hoofed Beast": (-2, 0, -4, -5),
    "Bird": (-1, 2, -1, -2),
    "Fish": (-3, -2, -5, -6),
}

#: HoH:MC p. 40: Size, then Str, Sta, Dex, Qik, by type of creature.
TEMPLATES = {
    "small predator": (-5, (-7, 0, 1, 5)),
    "large predator": (-1, (0, 3, -1, 1)),
    "rodent": (-7, (-12, 1, 3, 5)),
    "small herbivore": (-3, (-7, 3, 2, 2)),
    "large herbivore": (0, (2, 2, 0, 1)),
    "songbird": (-6, (-12, 0, 3, 7)),
    "predatory bird": (-3, (-6, 0, 1, 6)),
    "reptile": (-4, (-8, 2, 2, 3)),
    "large fish": (-2, (-4, 4, 0, 0)),
}

CUN, PER, PRE, COM = range(4)


def _add(n: int) -> Callable[[int], int]:
    return lambda v: v + n


def _raise(v: int) -> int:
    """Raise to 0 if negative, or add 1."""
    return 0 if v < 0 else v + 1


def _if_negative(v: int) -> int:
    return v + 1 if v < 0 else v


#: HoH:MC pp. 42-43: what a Quality does to a mental Characteristic. The
#: sketches of p. 41 name Keen Eyesight "Keen Vision".
MENTAL_QUALITIES: dict[str, tuple[int, Callable[[int], int]]] = {
    "Aggressive": (CUN, _add(1)),
    "Crafty": (CUN, _raise),
    "Keen Eyesight": (PER, _add(1)),
    "Keen Vision": (PER, _add(1)),
    "Keen Sense of Smell": (PER, _add(1)),
    "Sharp Ears": (PER, _add(1)),
    "Imposing Appearance": (PRE, _raise),
    "Loathsome Appearance": (PRE, lambda _v: -6),
    "Timid": (PRE, _add(-1)),
    "Domesticated": (COM, _if_negative),
    "Mimicry": (COM, _raise),
    "Vocal": (COM, _raise),
    "Pack/Herd Leader": (COM, _add(1)),
}

#: The Qualities that undo cleanly, for a Quality a changed beast loses.
REVERSIBLE = {
    "Aggressive": 1,
    "Keen Eyesight": 1,
    "Keen Vision": 1,
    "Keen Sense of Smell": 1,
    "Sharp Ears": 1,
    "Timid": -1,
    "Pack/Herd Leader": 1,
}

#: HoH:MC pp. 42-43: extra Fatigue levels a Quality grants.
FATIGUE_QUALITIES = {
    "Tireless": 2,
    "Pursuit Predator": 1,
    "Hardy": 1,
    "Defensive Fighter": 1,
}

#: The standard track between OK and Unconscious: 0, -1, -3, -5.
STANDARD_LEVELS = 4


def _worked_out() -> list[BookCreature]:
    return [c for c in bestiary_book.catalog() if "worked_out" in c.entry]


def _qualities(book: BookCreature) -> list[str]:
    return [
        v if isinstance(v, str) else v[0] for v in book.entry["block"]["virtues_flaws"]
    ]


def _figures(book: BookCreature) -> tuple[tuple[int, ...], int]:
    """Its built Characteristics in the book's order (Cun, Per, Pre, Com,
    Str, Sta, Dex, Qik) and how many Fatigue levels lie between OK and
    Unconscious."""
    creature = bestiary_book.build(book)
    c = creature.characteristics
    levels = [
        lv.strip()
        for part in creature.fatigue_levels.split(",")
        for lv in part.split("/")
        if lv.strip() not in ("OK", "Unconscious", "")
    ]
    chars = (
        c.intelligence,
        c.perception,
        c.presence,
        c.communication,
        c.strength,
        c.stamina,
        c.dexterity,
        c.quickness,
    )
    return chars, len(levels)


def _apply(mental: tuple[int, ...], qualities: list[str]) -> tuple[int, ...]:
    out = list(mental)
    for q in qualities:
        if q in MENTAL_QUALITIES:
            which, effect = MENTAL_QUALITIES[q]
            out[which] = effect(out[which])
    return tuple(out)


def _extra_levels(qualities: list[str]) -> int:
    return sum(FATIGUE_QUALITIES.get(q, 0) for q in qualities)


def _expected_from_sketch(book: BookCreature) -> tuple[tuple[int, ...], int]:
    how = book.entry["worked_out"]
    size = int(book.entry["size"])
    if "template" in how:
        t_size, (st, sta, dex, qik) = TEMPLATES[how["template"]]
        st, qik = st + 2 * (size - t_size), qik - (size - t_size)
    else:
        st, sta, dex, qik = how["points"]
        st, qik = st + 2 * size, qik - size
    qualities = _qualities(book)
    mental = _apply(MENTAL[how["type"]], qualities)
    return (*mental, st, sta, dex, qik), STANDARD_LEVELS + _extra_levels(qualities)


def _expected_from_base(book: BookCreature) -> tuple[tuple[int, ...], int]:
    """The base's mental Characteristics and Fatigue Levels, moved only by the
    Qualities this beast gains or loses. Its physical Characteristics are
    printed (or follow its Size), so they are its own."""
    base = bestiary_book.by_key(book.entry["worked_out"]["base"])
    assert base is not None
    base_chars, base_levels = _figures(base)
    mine, theirs = Counter(_qualities(book)), Counter(_qualities(base))
    lost = list((theirs - mine).elements())
    gained = _gained(_qualities(book), mine - theirs)
    mental = list(base_chars[:4])
    for q in lost:
        if q in MENTAL_QUALITIES:
            if q not in REVERSIBLE:
                raise AssertionError(f"{book.key}: can't undo {q} of its base")
            which, _ = MENTAL_QUALITIES[q]
            mental[which] -= REVERSIBLE[q]
    mental = _apply(tuple(mental), gained)
    levels = base_levels + _extra_levels(gained) - _extra_levels(lost)
    return (*mental, *_figures(book)[0][4:]), levels


def _gained(qualities: list[str], extra: Counter[str]) -> list[str]:
    """The Qualities in `extra`, each as often as it is gained, in the
    beast's own order."""
    left = Counter(extra)
    out = []
    for q in qualities:
        if left[q]:
            out.append(q)
            left[q] -= 1
    return out


def _expected(book: BookCreature) -> tuple[tuple[int, ...], int]:
    if "base" in book.entry["worked_out"]:
        return _expected_from_base(book)
    return _expected_from_sketch(book)


@pytest.mark.parametrize("key", sorted(c.key for c in _worked_out()))
def test_a_worked_out_beast_has_the_figures_its_qualities_give(key: str):
    book = bestiary_book.by_key(key)
    assert book is not None
    assert _figures(book) == _expected(book)


def test_every_worked_out_beast_names_what_it_is_built_from():
    for book in _worked_out():
        how = book.entry["worked_out"]
        if "base" in how:
            assert bestiary_book.by_key(how["base"]) is not None, book.key
        else:
            assert how.get("type") in MENTAL, book.key
            assert how.get("template") in TEMPLATES or len(how.get("points", ())) == 4


def test_the_guard_sees_beasts_of_both_kinds():
    kinds = {"base" in c.entry["worked_out"] for c in _worked_out()}
    assert kinds == {True, False}
