"""A beast the books give only as a sketch, or as changes to another beast,
has the Characteristics and Fatigue Levels its Qualities give (HoH:MC
pp. 39-43)."""

from collections import Counter
from typing import Literal, NamedTuple

import pytest

from ars_magica_manager import bestiary_book
from ars_magica_manager.bestiary_book import BookCreature
from ars_magica_manager.rules.hunting import PERSON_FATIGUE, fatigue_penalties


class Mental(NamedTuple):
    cun: int
    per: int
    pre: int
    com: int


class Physical(NamedTuple):
    strength: int
    sta: int
    dex: int
    qik: int


class Template(NamedTuple):
    size: int
    physical: Physical


class Figures(NamedTuple):
    mental: Mental
    physical: Physical
    fatigue_levels: int


class Effect(NamedTuple):
    on: Literal["cun", "per", "pre", "com"]
    how: Literal["add", "raise", "raise_if_negative", "set"]
    n: int = 0


#: HoH:MC p. 39.
MENTAL = {
    "Clawed Beast": Mental(0, 0, -2, -5),
    "Hoofed Beast": Mental(-2, 0, -4, -5),
    "Bird": Mental(-1, 2, -1, -2),
    "Fish": Mental(-3, -2, -5, -6),
}

#: HoH:MC p. 40.
TEMPLATES = {
    "small predator": Template(-5, Physical(-7, 0, 1, 5)),
    "large predator": Template(-1, Physical(0, 3, -1, 1)),
    "rodent": Template(-7, Physical(-12, 1, 3, 5)),
    "small herbivore": Template(-3, Physical(-7, 3, 2, 2)),
    "large herbivore": Template(0, Physical(2, 2, 0, 1)),
    "songbird": Template(-6, Physical(-12, 0, 3, 7)),
    "predatory bird": Template(-3, Physical(-6, 0, 1, 6)),
    "reptile": Template(-4, Physical(-8, 2, 2, 3)),
    "large fish": Template(-2, Physical(-4, 4, 0, 0)),
}

#: HoH:MC pp. 40-43.
MENTAL_QUALITIES = {
    "Aggressive": Effect("cun", "add", 1),
    "Crafty": Effect("cun", "raise"),
    "Keen Eyesight": Effect("per", "add", 1),
    "Keen Sense of Smell": Effect("per", "add", 1),
    "Sharp Ears": Effect("per", "add", 1),
    "Imposing Appearance": Effect("pre", "raise"),
    "Loathsome Appearance": Effect("pre", "set", -6),
    "Timid": Effect("pre", "add", -1),
    "Domesticated": Effect("com", "raise_if_negative"),
    "Mimicry": Effect("com", "raise"),
    "Vocal": Effect("com", "raise"),
    "Pack/Herd Leader": Effect("com", "add", 1),
}

#: HoH:MC pp. 42-43.
FATIGUE_QUALITIES = {
    "Tireless": 2,
    "Pursuit Predator": 1,
    "Hardy": 1,
    "Defensive Fighter": 1,
}


def _changed(value: int, effect: Effect) -> int:
    match effect.how:
        case "add":
            return value + effect.n
        case "raise":
            return 0 if value < 0 else value + 1
        case "raise_if_negative":
            return value + 1 if value < 0 else value
        case "set":
            return effect.n


def _worked_out() -> list[BookCreature]:
    return [c for c in bestiary_book.catalog() if "worked_out" in c.entry]


def _from_base(book: BookCreature) -> bool:
    return "base" in book.entry["worked_out"]


def _qualities(book: BookCreature) -> list[str]:
    return [
        v if isinstance(v, str) else v[0] for v in book.entry["block"]["virtues_flaws"]
    ]


def _figures(book: BookCreature) -> Figures:
    creature = bestiary_book.build(book)
    c = creature.characteristics
    return Figures(
        Mental(c.intelligence, c.perception, c.presence, c.communication),
        Physical(c.strength, c.stamina, c.dexterity, c.quickness),
        len(fatigue_penalties(creature.fatigue_levels)),
    )


def _apply(mental: Mental, qualities: list[str]) -> Mental:
    for q in qualities:
        if effect := MENTAL_QUALITIES.get(q):
            value = _changed(getattr(mental, effect.on), effect)
            mental = mental._replace(**{effect.on: value})
    return mental


def _undo(mental: Mental, qualities: list[str], key: str) -> Mental:
    for q in qualities:
        if effect := MENTAL_QUALITIES.get(q):
            assert effect.how == "add", f"{key}: can't undo its base's {q}"
            mental = mental._replace(
                **{effect.on: getattr(mental, effect.on) - effect.n}
            )
    return mental


def _extra_levels(qualities: list[str]) -> int:
    return sum(FATIGUE_QUALITIES.get(q, 0) for q in qualities)


def _expected_from_sketch(book: BookCreature) -> Figures:
    how = book.entry["worked_out"]
    size = int(book.entry["size"])
    if "template" in how:
        template = TEMPLATES[how["template"]]
        points, grown = template.physical, size - template.size
    else:
        points, grown = Physical(*how["points"]), size
    physical = points._replace(
        strength=points.strength + 2 * grown, qik=points.qik - grown
    )
    # The sketches of HoH:MC p. 41 name the Keen Eyesight Quality "Keen Vision".
    qualities = ["Keen Eyesight" if q == "Keen Vision" else q for q in _qualities(book)]
    return Figures(
        _apply(MENTAL[how["type"]], qualities),
        physical,
        len(PERSON_FATIGUE) + _extra_levels(qualities),
    )


def _expected_from_base(book: BookCreature) -> Figures:
    """The base's mental Characteristics and Fatigue Levels, moved only by the
    Qualities this beast gains or loses. The books print its physical
    Characteristics, which the printed-block tests hold."""
    base = bestiary_book.by_key(book.entry["worked_out"]["base"])
    assert base is not None
    from_base = _figures(base)
    mine, theirs = Counter(_qualities(book)), Counter(_qualities(base))
    lost = list((theirs - mine).elements())
    gained = _gained(_qualities(book), mine - theirs)
    return Figures(
        _apply(_undo(from_base.mental, lost, book.key), gained),
        _figures(book).physical,
        from_base.fatigue_levels + _extra_levels(gained) - _extra_levels(lost),
    )


def _gained(qualities: list[str], extra: Counter[str]) -> list[str]:
    left = Counter(extra)
    out = []
    for q in qualities:
        if left[q]:
            out.append(q)
            left[q] -= 1
    return out


def _expected(book: BookCreature) -> Figures:
    if _from_base(book):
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
        if _from_base(book):
            assert set(how) == {"base"}, book.key
            assert how["base"] != book.key, book.key
            assert bestiary_book.by_key(how["base"]) is not None, book.key
        elif "template" in how:
            assert set(how) == {"template", "type"}, book.key
            assert how["template"] in TEMPLATES, book.key
        else:
            assert set(how) == {"points", "type"}, book.key
            assert len(how["points"]) == len(Physical._fields), book.key
        if not _from_base(book):
            assert how["type"] in MENTAL, book.key


def test_the_guard_sees_beasts_of_both_kinds():
    assert {_from_base(c) for c in _worked_out()} == {True, False}
