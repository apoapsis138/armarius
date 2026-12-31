"""Properties of the core's pure functions over its values: no saga file, no
writer, nothing on disk."""

from __future__ import annotations

import ast
import string
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from typing import Any, cast, get_args

from ast_kit import parsed
from conftest import INFO, PURE_MEMORY
from hypothesis import given
from hypothesis import strategies as st

from armarius.catalog import (
    Citation,
    RatioChange,
    TotalKind,
    load_definitive_edition,
)
from armarius.records import (
    TROUPE,
    Aura,
    Character,
    Covenant,
    DayKind,
    DayRating,
    GearItem,
    Place,
    Record,
    RuleChoice,
    SagaInfo,
    Secret,
    SupernaturalRealm,
)
from armarius.rules import (
    ActingAura,
    RuleContext,
    Sway,
    Today,
    burden_total,
    encumbrance_total,
    handed_over,
    load_total,
    sway_over,
)
from armarius.rules.breakdown import Breakdown, Line, RatioLine
from armarius.rules.dice import SeededDice
from armarius.rules.rolls import (
    Die,
    Roll,
    base_botch_dice,
    botch_chance,
    roll,
)
from armarius.rules.scores import (
    increased,
    multiplied,
    score_from_xp,
    score_progress,
    xp_for_score,
)
from armarius.seats import Viewer
from armarius.seats.seat_view import as_seen, seat_view
from armarius.seats.viewer import Standing
from armarius.store import DiaryEntry, SagaReads, Stored

_STEPS = st.sampled_from([1, 5])
_PARTS = st.fractions(Fraction(1, 12), 4, max_denominator=12)


@PURE_MEMORY
@given(st.integers(0, 10**12), st.integers(0, 10**6), _STEPS)
def test_a_score_and_its_cost_agree(xp: int, score: int, step: int):
    assert score_from_xp(xp_for_score(score, step), step) == score
    reached = score_from_xp(xp, step)
    assert xp_for_score(reached, step) <= xp < xp_for_score(reached + 1, step)
    assert 0.0 <= score_progress(xp, step) < 1.0


@PURE_MEMORY
@given(st.integers(-(10**9), 10**9), _PARTS)
def test_a_ratio_rounds_a_product_down_and_an_increase_up(total: int, part: Fraction):
    exact = total * part
    assert multiplied(total, part) <= exact < multiplied(total, part) + 1
    more = max(0, total) * part
    added = increased(total, part) - total
    assert added - 1 < more <= added


_CITATION = Citation(book="House Rules", page=1, verified=False)


def _lines(name: str, amounts: st.SearchStrategy[int]) -> st.SearchStrategy[Any]:
    return st.lists(amounts, max_size=4).map(
        lambda each: tuple(
            Line(source_id=f"{name}{at}", label=name, amount=n, citation=_CITATION)
            for at, n in enumerate(each)
        )
    )


@st.composite
def _ratios(draw: st.DrawFn) -> tuple[RatioLine, ...]:
    changes: tuple[RatioChange, ...] = ("multiply", "increase")
    drawn = draw(st.lists(st.tuples(st.sampled_from(changes), _PARTS), max_size=4))
    return tuple(
        RatioLine(
            source_id=f"ratio{at}",
            label="ratio",
            change=change,
            part=part,
            citation=_CITATION,
        )
        for at, (change, part) in enumerate(drawn)
    )


@st.composite
def _botch_lines(draw: st.DrawFn) -> tuple[Line, ...]:
    drawn = draw(st.lists(st.tuples(st.integers(-4, 4), st.integers(0, 3)), max_size=4))
    return tuple(
        Line(
            source_id=f"botch{at}",
            label="botch",
            amount=amount,
            floor=floor if amount <= 0 else 0,
            citation=_CITATION,
        )
        for at, (amount, floor) in enumerate(drawn)
    )


@st.composite
def _breakdowns(draw: st.DrawFn) -> Breakdown:
    kinds: tuple[TotalKind, ...] = ("soak", "formulaic_casting")
    numbers = st.integers(-30, 30)
    most = draw(st.none() | numbers)
    return Breakdown(
        total_kind=draw(st.sampled_from(kinds)),
        lines=draw(_lines("line", numbers)),
        on_total=draw(_lines("after", numbers)),
        formula=draw(
            st.none()
            | _PARTS.map(
                lambda part: RatioLine(
                    source_id="formula",
                    label="formula",
                    change="multiply",
                    part=part,
                    citation=_CITATION,
                )
            )
        ),
        ratios=draw(_ratios()),
        botch_dice=draw(_botch_lines()),
        most=None
        if most is None
        else Line(source_id="most", label="most", amount=most, citation=_CITATION),
    )


@PURE_MEMORY
@given(_breakdowns(), st.integers(0, 40), st.data())
def test_a_breakdown_is_worked_in_stages_whatever_order_its_ratios_are_in(
    breakdown: Breakdown, die: int, data: st.DataObject
):
    worked = breakdown.worked(die)
    formula = ["formula"] if breakdown.formula else []
    before = [line.source_id for line in breakdown.lines]
    before += formula + [line.source_id for line in breakdown.on_total]
    assert [line.source_id for line in worked[: len(before)]] == before
    by_id = {ratio.source_id: ratio for ratio in breakdown.ratios}
    turns = [by_id[line.source_id].turn for line in worked[len(before) :]]
    assert turns == sorted(ratio.turn for ratio in breakdown.ratios)

    shuffled = tuple(data.draw(st.permutations(breakdown.ratios)))
    again = replace(breakdown, ratios=shuffled).worked(die)
    assert [line.amount for line in again] == [line.amount for line in worked]


@PURE_MEMORY
@given(_breakdowns(), st.integers(-10, 10), st.data())
def test_the_botch_dice_dont_depend_on_the_order_they_were_given_in(
    breakdown: Breakdown, adjustment: int, data: st.DataObject
):
    shuffled = tuple(data.draw(st.permutations(breakdown.botch_dice)))
    lines, again = (
        base_botch_dice(each, adjustment=adjustment)
        for each in (breakdown, replace(breakdown, botch_dice=shuffled))
    )
    assert sum(line.amount for line in again) == sum(line.amount for line in lines)


@PURE_MEMORY
@given(st.integers(-5, 300))
def test_the_chance_of_a_botch_grows_with_the_dice_and_stays_under_one_in_ten(
    botch_dice: int,
):
    chance = botch_chance(botch_dice)
    assert 0 <= chance < Fraction(1, 10)
    assert chance <= botch_chance(botch_dice + 1)


_SAGA = INFO
_NO_STRESS = replace(_SAGA, rule_choices=(RuleChoice(key="stress_dice", on=False),))


@PURE_MEMORY
@given(_breakdowns(), st.integers(), st.lists(st.integers(0, 9), max_size=6))
def test_a_roll_keeps_to_its_most_and_a_botch_to_nothing(
    breakdown: Breakdown, seed: int, botch_faces: list[int]
):
    simple = roll(SeededDice(seed), breakdown, saga=_SAGA, mode="simple")
    off = roll(SeededDice(seed), breakdown, saga=_NO_STRESS, mode="stress")
    assert off == replace(simple, asked_mode="stress")
    assert off.total == simple.total
    if breakdown.most:
        assert simple.total <= breakdown.most.amount

    fell = Die(mode="stress", faces=(0,), botch_faces=(*botch_faces, 0))
    botched = Roll(breakdown=breakdown, die=fell, asked_mode="stress")
    assert botched.botched
    if breakdown.total_kind == "formulaic_casting":
        assert botched.total == 0
    else:
        assert botched.total == min(0, breakdown.total)


@dataclass(frozen=True)
class _Saga:
    """What `seat_view` reads of a saga, held in memory."""

    records: tuple[Record, ...]
    entries: tuple[DiaryEntry, ...]
    change_counter: int = 1

    @contextmanager
    def snapshot(self) -> Iterator[None]:
        yield

    def info(self) -> SagaInfo:
        return _SAGA

    def diary(self) -> list[DiaryEntry]:
        return list(self.entries)

    def find(self, kind: type[Record]) -> list[Stored[Record]]:
        return [Stored(each, 1) for each in self.records if type(each) is kind]


_WORDS = st.text(string.ascii_letters, min_size=1, max_size=6)


def _secrets(name: str, *, revealed: bool) -> st.SearchStrategy[tuple[Secret, ...]]:
    return st.lists(st.tuples(_WORDS, _WORDS), max_size=2).map(
        lambda each: tuple(
            Secret(
                id=f"{name}{at}",
                title=title,
                text=text,
                revealed=INFO.date if revealed else None,
            )
            for at, (title, text) in enumerate(each)
        )
    )


@st.composite
def _worlds(draw: st.DrawFn, *, standing: str) -> tuple[_Saga, _Saga]:
    """A saga, and the same one changed only in what a viewer of that
    `standing` may not read."""
    owners = ["ana", TROUPE] if standing == "player" else ["bob", ""]
    subject = Character(
        id="ch-seen",
        name=draw(_WORDS),
        owner=draw(st.sampled_from(owners)),
        known=True,
        concept=draw(_WORDS),
        private_notes=draw(_WORDS),
        secrets=draw(_secrets("told", revealed=True)),
        intelligence=draw(st.integers(-3, 3)),
    )
    covenant = Covenant(
        id="cov-seen",
        name=draw(_WORDS),
        known=True,
        secrets=draw(_secrets("told", revealed=True)),
    )
    subject = replace(subject, covenant_id=covenant.id)
    # Links only to what the viewer doesn't know of, or to nothing.
    links = st.sampled_from([None, "ch-hidden", "ch-gone"])
    homes = st.sampled_from([None, "cov-hidden", "cov-gone"])
    hidden_home = draw(st.booleans())

    def changed(seen: Character) -> tuple[Record, ...]:
        notes = draw(_WORDS) if standing == "anyone" else seen.private_notes
        return (
            replace(
                seen,
                known=draw(st.booleans()) if seen.owner else True,
                storyguide_id=draw(st.sampled_from(["", "sg", "other"])),
                private_notes=notes,
                secrets=seen.secrets + draw(_secrets("kept", revealed=False)),
                sigil_holder_id=draw(links),
                covenant_id=draw(homes) if hidden_home else seen.covenant_id,
            ),
            replace(
                covenant,
                storyguide_id=draw(st.sampled_from(["", "sg", "other"])),
                secrets=covenant.secrets + draw(_secrets("kept", revealed=False)),
            ),
            Character(id="ch-hidden", name=draw(_WORDS), concept=draw(_WORDS)),
            Covenant(id="cov-hidden", name=draw(_WORDS)),
        )

    def unread() -> DiaryEntry:
        about, actor, as_player = draw(
            st.sampled_from(
                [
                    (None, "ana", True),
                    (frozenset({"ch-hidden"}), "ana", True),
                    (frozenset({"ch-seen", "ch-gone"}), "ana", True),
                    (frozenset({"ch-seen"}), "bob", True),
                    (frozenset({"ch-seen"}), "ana", False),
                    # Read but not played.
                    (frozenset({"cov-seen"}), "ana", True),
                    *(
                        [(frozenset({"ch-seen"}), "ana", True)]
                        if standing == "anyone"
                        else []
                    ),
                ]
            )
        )
        return DiaryEntry(1, INFO.date, actor, draw(_WORDS), about, as_player)

    records = changed(subject)
    other = changed(subject)
    return (
        _Saga(records, ()),
        _Saga(other, tuple(unread() for _ in range(draw(st.integers(0, 3))))),
    )


def _view(saga: _Saga):
    return seat_view(cast(SagaReads, saga), Viewer("ana", "player"))


@PURE_MEMORY
@given(st.sampled_from(["player", "anyone"]), st.data())
def test_what_a_viewer_may_not_read_changes_nothing_they_are_sent(
    standing: str, data: st.DataObject
):
    saga, other = data.draw(_worlds(standing=standing))
    assert {record.kind for record in _view(saga).records} == {"character", "covenant"}
    assert _view(other) == _view(saga)

    known = {"ch-seen", "cov-seen"}.__contains__
    seen, again = (
        as_seen(cast(Character, each.records[0]), cast(Standing, standing), known)
        for each in (saga, other)
    )
    assert again == seen
    covenant, changed = (
        as_seen(cast(Covenant, each.records[1]), "anyone", known)
        for each in (saga, other)
    )
    assert changed == covenant


_BOOK = load_definitive_edition()
_ALIKE = st.sampled_from(
    [
        GearItem(name="Rope", load=1),
        GearItem(entry="weapon_axe"),
        GearItem(entry="weapon_gone"),
        GearItem(entry="armor_chain_mail", coverage="full"),
        GearItem(entry="armor_heavy_leather", coverage="full"),
    ]
)
_GEAR = st.lists(
    st.builds(
        lambda piece, quantity, place: replace(piece, quantity=quantity, place=place),
        _ALIKE,
        st.integers(1, 20),
        st.sampled_from(["carried", "left_behind"]),
    ),
    max_size=4,
)


def _having(who: str, gear: list[GearItem], **about: int) -> Character:
    held = tuple(replace(each, id=f"{who}{at}") for at, each in enumerate(gear))
    return Character(id=who, name=who, gear=held, **cast(Any, about))


@PURE_MEMORY
@given(_GEAR, st.integers(-3, 3))
def test_encumbrance_is_from_nothing_to_burden(gear: list[GearItem], strength: int):
    who = _having("a", gear, strength=strength)
    place = ActingAura(realm="mundane", rating=0)
    context = RuleContext(saga=INFO, character=who, aura=place, catalog=_BOOK)
    burden = burden_total(context).total
    assert 0 <= encumbrance_total(context).total <= burden <= load_total(context).total


@PURE_MEMORY
@given(_GEAR.filter(bool), _GEAR, st.data())
def test_giving_gear_loses_none_and_makes_none(
    gear: list[GearItem], had: list[GearItem], data: st.DataObject
):
    giver, receiver = _having("a", gear), _having("b", had)
    piece = data.draw(st.sampled_from(giver.gear))
    quantity = data.draw(st.integers(1, piece.quantity))

    def every(*people: Character) -> Counter[tuple[object, ...]]:
        owned: Counter[tuple[object, ...]] = Counter()
        for each in (each for who in people for each in who.gear):
            owned[each.entry, each.name, each.coverage] += each.quantity
        return owned

    left, got = handed_over(giver, replace(piece), quantity, receiver)
    assert every(left, got) == every(giver, receiver)
    assert got.gear[:-1] == receiver.gear
    assert (got.gear[-1].quantity, got.gear[-1].place) == (quantity, "carried")
    assert got.gear[-1].id not in {"", *(p.id for p in (*giver.gear, *receiver.gear))}
    whole = quantity == piece.quantity
    assert [each.id for each in left.gear] == [
        each.id for each in giver.gear if not (whole and each.id == piece.id)
    ]


_REALMS = st.sampled_from(get_args(SupernaturalRealm))
_KINDS = st.sampled_from(get_args(DayKind))
_DAY_RATINGS = st.builds(
    DayRating, rating=st.integers(0, 10), day_kind=_KINDS, entry_id=st.none()
)
_AURAS = st.lists(
    st.builds(
        Aura,
        realm=_REALMS,
        rating=st.integers(1, 10),
        day_ratings=st.lists(_DAY_RATINGS, unique_by=lambda each: each.day).map(tuple),
    ),
    min_size=1,
    unique_by=lambda each: each.realm,
).map(tuple)


@PURE_MEMORY
@given(
    _AURAS,
    st.frozensets(_KINDS),
    st.dictionaries(st.tuples(_REALMS, _KINDS), st.integers(-20, 20)),
)
def test_an_aura_stays_from_1_to_10_and_nothing_changes_it_unasked(
    auras: tuple[Aura, ...],
    kinds: frozenset[DayKind],
    changes: dict[tuple[SupernaturalRealm, DayKind], int],
):
    place, today = Place(id="p", name="Here", auras=auras), Today(kinds=kinds)
    sway = sway_over((place,), today, changes)
    assert 1 <= sway.rating <= 10 or sway == Sway()

    # With no rating of its own for a day, and no change that isn't 0.
    usual = replace(place, auras=tuple(replace(a, day_ratings=()) for a in auras))
    first = max(auras, key=lambda each: each.rating)
    assert 1 <= sway_over((usual,), today, changes).rating <= 10
    assert sway_over((usual,), today, dict.fromkeys(changes, 0)) == Sway(
        place_id="p", realm=first.realm, rating=first.rating
    )


#: What would put a disk, a database or a writer under these properties.
_DISK = frozenset(
    {"tempfile", "SagaStore", "SagaReader", "SingleWriter", "writer_on", "tmp_path"}
)


def test_these_properties_stay_in_memory():
    used: set[str] = set()
    for node in ast.walk(parsed(Path(__file__))):
        match node:
            case ast.Name(id=name) | ast.Attribute(attr=name) | ast.arg(arg=name):
                used.add(name)
            case ast.alias(name=name):
                used.update(name.split("."))
            case ast.ImportFrom(module=str(name)):
                used.update(name.split("."))
            case _:
                pass
    assert not used & _DISK
