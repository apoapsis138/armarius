"""The one lookup every total uses (DESIGN.md section 5): collect every
Modifier of a type from the Virtues, Flaws, Boons and Hooks attached to the
records involved, then combine them with a base figure.

Each attached *instance* counts, so a repeatable entry taken twice applies
twice. An entry's effect is data on the catalog entry (`modifiers`); nothing
here looks an entry up by name or id to decide what it does.

How flat amounts and multipliers stack: every flat
amount is added to the base first, then the multipliers run as the total's
stages (rules.stages): the halvings multiplied together, then the
increases. This follows the Definitive
Edition's advancement pipeline, where the xp gained is the Advancement Total
(with its flat bonuses) "then modified by e.g. Affinity" (rules reference
section 10, Advancement Total and xp pipeline).

Totals come back whole, rounded down (DE p. 6), so no caller rounds them
by hand. A rule the book rounds another way passes `rounding=` (Affinity
rounds up); a total that feeds another sum asks for `exact=True` and rounds
once at the end through rules.rounding.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal, Protocol, overload

from ..models import Modifier, VirtueFlawInstance
from . import stages
from .breakdown import Breakdown, Line
from .rounding import round_down, round_up

type Rounding = Callable[[float], int]


class _Entry(Protocol):
    """What a catalog entry needs for its effects to be collected: every
    catalog (character, laboratory, covenant) has these."""

    id: str
    name: str
    type: str
    modifiers: list[Modifier]


@dataclass(frozen=True)
class EffectSource:
    """One record's attached entries: its instances and the catalog they
    come from. `kind` names the record ("character", "laboratory",
    "covenant") for the breakdown. `params`, when given, is what an
    instance's parameters come to once the record has looked up what they
    point at (a laboratory's Servant naming a grog -> that grog's
    Intelligence); without it the instance's own parameters are used."""

    kind: str
    instances: Sequence[VirtueFlawInstance]
    catalog: Mapping[str, Any]
    params: Callable[[VirtueFlawInstance], Mapping[str, str]] | None = None

    def params_of(self, instance: VirtueFlawInstance) -> Mapping[str, str]:
        return self.params(instance) if self.params else instance.params


@dataclass(frozen=True)
class Effect:
    """One modifier from one attached instance, with its target resolved
    from the instance's parameters ("{art}" -> "creo") and its flat amount
    worked out (the modifier's own, or read from a parameter: see
    Modifier.amount_param)."""

    kind: str
    entry: _Entry
    instance: VirtueFlawInstance
    modifier: Modifier
    target: str | None
    amount: float | None = None

    @property
    def is_negative_side(self) -> bool:
        """True for a Flaw, Inferiority or Hook (the entry's costly side)."""
        return self.entry.type in ("Flaw", "Inferiority", "Hook")

    @property
    def name(self) -> str:
        """The entry's name as the instance fills it ("Affinity with
        {art}" -> "Affinity with Ignem"), as a breakdown line names it."""
        return fill_name(self.entry.name, self.instance.params)


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def fill_name(name: str, params: Mapping[str, str]) -> str:
    """A catalog name with the instance's parameters put in, title-cased as
    `catalog.describe_virtue_flaw` writes them; one not chosen yet stays
    as written."""
    return _PLACEHOLDER.sub(
        lambda m: params[m.group(1)].title() if params.get(m.group(1)) else m.group(0),
        name,
    )


def resolve_target(target: str | None, params: Mapping[str, str]) -> str | None:
    """A modifier's target with any "{param}" filled in from the instance's
    parameters; a placeholder the instance doesn't fill stays as written."""
    if target is None:
        return None
    return _PLACEHOLDER.sub(lambda m: params.get(m.group(1), m.group(0)), target)


def _same(a: str, b: str) -> bool:
    """Whether target `a` names `b`; a target ending in "*" names every
    name it begins ("Craft: *" names "Craft: Smith")."""
    a, b = a.strip().casefold(), b.strip().casefold()
    if a.endswith("*"):
        return b.startswith(a.removesuffix("*").strip())
    return a == b


def _chosen(modifier: Modifier, params: Mapping[str, str]) -> bool:
    """Whether the instance's parameters are those the modifier is for."""
    return all(
        params.get(key, "").strip().casefold() == value.casefold()
        for key, value in (modifier.when or {}).items()
    )


def resolve_amount(modifier: Modifier, params: Mapping[str, str]) -> float | None:
    """The modifier's flat amount: its own, or its `amount_param`'s whole
    number divided by `amount_divisor`, rounded up; None when that
    parameter isn't a number (not entered yet)."""
    if modifier.amount_param is None:
        return modifier.amount
    try:
        value = int(str(params.get(modifier.amount_param, "")).strip())
    except ValueError:
        return None
    return round_up(value / modifier.amount_divisor)


def collect(
    sources: Iterable[EffectSource],
    applies_to: str,
    *,
    activity: str | None = None,
    target: str | None = None,
) -> list[Effect]:
    """Every modifier of type `applies_to` on the sources' attached
    instances, one per instance (effects of a repeated entry stack).

    Given an `activity`, modifiers for that activity and general ones (no
    activity) both count. Given a `target`, modifiers whose resolved target
    matches it (ignoring case) and untargeted ones both count. Without an
    `activity` or `target`, every modifier of the type counts."""
    found: list[Effect] = []
    for source in sources:
        for instance in source.instances:
            entry = source.catalog.get(instance.vf_id)
            if entry is None:
                continue
            params = source.params_of(instance)
            for modifier in entry.modifiers:
                if modifier.applies_to != applies_to:
                    continue
                if activity is not None and modifier.activity not in (None, activity):
                    continue
                if not _chosen(modifier, params):
                    continue
                resolved = resolve_target(modifier.target, params)
                if (
                    target is not None
                    and resolved is not None
                    and not _same(resolved, target)
                ):
                    continue
                amount = resolve_amount(modifier, params)
                if modifier.amount_param is not None and amount is None:
                    continue
                found.append(
                    Effect(source.kind, entry, instance, modifier, resolved, amount)
                )
    return found


@overload
def amount_total(
    effects: Iterable[Effect], *, rounding: Rounding = ..., exact: Literal[False] = ...
) -> int: ...


@overload
def amount_total(effects: Iterable[Effect], *, exact: Literal[True]) -> float: ...


def amount_total(
    effects: Iterable[Effect],
    *,
    rounding: Rounding = round_down,
    exact: bool = False,
) -> int | float:
    """The sum of the effects' flat amounts, rounded once by `rounding`
    (down, DE p. 6, unless the rule says otherwise); `exact` leaves it as
    it is, for a sum that rounds later."""
    total = sum(effect.amount for effect in effects if effect.amount is not None)
    return total if exact else rounding(total)


@dataclass
class Combined(Breakdown):
    """A total combine() finished: its lines are the terms added, and
    `worked` the stages it ran, so no multiplier it applied comes back as
    a line a caller could apply again."""

    worked: tuple[stages.Worked, ...] = ()


@overload
def combine(
    base: float,
    effects: Iterable[Effect],
    *,
    base_label: str = ...,
    base_source: str = ...,
    rounding: Rounding = ...,
    exact: Literal[False] = ...,
) -> Combined: ...


@overload
def combine(
    base: float,
    effects: Iterable[Effect],
    *,
    base_label: str = ...,
    base_source: str = ...,
    exact: Literal[True],
) -> Combined: ...


def combine(
    base: float,
    effects: Iterable[Effect],
    *,
    base_label: str = "Base",
    base_source: str = "",
    rounding: Rounding = round_down,
    exact: bool = False,
) -> Combined:
    """`base` with the effects applied: flat amounts added first, a line
    for each, then the multipliers as the total's stages (rules.stages:
    the halvings, then the increases). Each stage rounds as its own rule
    says, then the total by `rounding` (down, DE p. 6, unless the rule says
    otherwise); `exact` rounds nothing, for a total that rounds later."""
    effects = list(effects)
    lines = [Line(base_label, amount=base, source=base_source)]
    lines += [
        Line(effect.name, amount=effect.amount, source=effect.kind)
        for effect in effects
        if effect.amount is not None
    ]
    multipliers = [
        Line(effect.name, multiplier=effect.modifier.multiplier, source=effect.kind)
        for effect in effects
        if effect.modifier.multiplier is not None
    ]
    found = stages.from_lines(multipliers)
    if exact:
        found = [replace(stage, rounding=None) for stage in found]
    finished = stages.finish(sum(line.amount or 0 for line in lines), found)
    total = finished.total if exact else rounding(finished.total)
    return Combined(total=total, lines=lines, worked=finished.worked)
