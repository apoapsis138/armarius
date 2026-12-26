"""Who may learn an Ability, and when (DE pp. 64, 157-159, 165).

Pattern: Specification as data. An `AbilityTypeEntry`, an `Ability`, a
`CreationStage` and the facts of what a character holds each say a part of the
rule, and `ability_access` puts them together.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from typing import Final, Literal

from ..catalog import (
    Ability,
    AbilityType,
    AbilityTypeEntry,
    Citation,
    CreationStage,
    GivenStage,
    House,
    folded,
)
from ..records import AbilityXp, SupernaturalRealm
from .abilities import (
    USE_CITATION,
    ability_key,
    ability_score,
    lacks_specialization,
)
from .context import RuleContext
from .creation import Check
from .ledger import label_of, listed, spends_from
from .modifiers import has_the_gift
from .openings import SaidBy, closer, kinds_named, opener
from .stage_years import is_open_to
from .supernatural import SUPERNATURAL_CITATION, may_learn

#: The realm The Gift is of, and so of all it lets anyone learn (DE p. 159).
GIFT_REALM: Final[SupernaturalRealm] = "magic"

#: When they learn it: at a creation stage, or at any time in play.
TimeOfLife = CreationStage | Literal["in_play"]

#: Why they may learn an Ability: anyone may then, something they hold opens it
#: or gave it to them, they have it already, or The Gift lets them. Or why they
#: may not: something they hold closes it, they are no one who ever may, the
#: stage isn't open to them, it lists others, it needs a Virtue, or The Gift
#: lets them learn only one or only those of its own realm.
AccessReason = Literal[
    "anyone",
    "opened",
    "given",
    "held",
    "gifted",
    "closed",
    "barred",
    "not_theirs",
    "unlisted",
    "unopened",
    "supernatural",
]
_MAY: Final[frozenset[AccessReason]] = frozenset(
    ("anyone", "opened", "given", "held", "gifted")
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Access:
    """Whether a character may put experience into an Ability at one time of
    life, and what says so."""

    reason: AccessReason
    words: str
    citation: Citation
    #: What they should have first and lack, though they may learn it.
    advice: Check | None = None

    @property
    def allowed(self) -> bool:
        return self.reason in _MAY


def ability_access(
    context: RuleContext,
    ability: Ability,
    at: TimeOfLife,
    detail: str | None = None,
    *,
    leaving_out: str = "",
    creation_over: bool = False,
) -> Access:
    """Whether they may put experience into the Ability then. No `detail` asks
    whether they may in some kind of it. What closes an Ability counts before
    all that opens it, and `leaving_out` is the copy id of one closing entry
    not to count. `creation_over` asks what the stage would teach them by now,
    with nothing closed for creation alone."""
    if detail is None:
        each = [
            ability_access(
                context,
                ability,
                at,
                kind,
                leaving_out=leaving_out,
                creation_over=creation_over,
            )
            for kind in _kinds(context, ability, at)
        ]
        return next((access for access in each if access.allowed), each[0])
    in_play = creation_over or at == "in_play"
    shut = closer(context, ability, detail, in_play=in_play, leaving_out=leaving_out)
    access = _access(context, ability, at, detail, shut)
    rule = context.catalog.ability_type(ability.type)
    if not access.allowed or ability.is_language or rule is None:
        return access
    return replace(
        access, advice=_language_advice(context, rule, {ability.label(detail)})
    )


def _access(
    context: RuleContext,
    ability: Ability,
    at: TimeOfLife,
    detail: str,
    shut: SaidBy | None,
) -> Access:
    """The first of the rules that has an answer."""
    name = ability.label(detail)
    if shut:
        return Access(
            reason="closed",
            words=f"{shut.label} keeps them from learning {name}.",
            citation=shut.citation,
        )
    return (
        _barred(context, ability, name)
        or (None if at == "in_play" else _off_stage(context, ability, at, detail, name))
        or _open_to_them(context, ability, at, detail, name)
        or _by_type(context, ability, at, detail, name)
    )


def check_access(
    context: RuleContext, stages: Iterable[CreationStage]
) -> Iterator[Check]:
    """A broken limit for each Ability their creation experience went into that
    something they hold closes to them, or that only others may learn. Where
    a stage's own list or types bar one, the stage's check says so."""
    found: dict[tuple[str, str], Check] = {}
    for stage in stages:
        for spend in spends_from(context, stage.id):
            ability = context.catalog.get(spend.target)
            if spend.buys != "abilities" or not isinstance(ability, Ability):
                continue
            access = ability_access(context, ability, stage, spend.detail)
            if access.reason in ("closed", "barred"):
                check = Check(
                    step=ability.label(spend.detail),
                    mark="✘",
                    words=access.words,
                    citation=access.citation,
                )
                found.setdefault(ability_key(ability.id, spend.detail), check)
    yield from found.values()


def check_specializations(context: RuleContext) -> Check | None:
    """Advice about the Abilities they have yet to choose a specialty in; None
    if there are none."""
    lacking = {
        label_of(context, "abilities", held.id, held.detail)
        for held in context.character.abilities
        if lacks_specialization(context, held)
    }
    if not lacking:
        return None
    return Check(
        step="Specializations",
        mark="☞",
        words=f"Each should have a specialty: {listed(lacking)}.",
        citation=USE_CITATION,
    )


def check_languages_known(context: RuleContext) -> Iterator[Check]:
    """Advice for each type of Ability that normally takes a language they
    don't know well enough, about those of it they learned. A language takes
    no other (DE pp. 158, 168)."""
    learned: dict[AbilityType, set[str]] = {}
    for held in context.character.abilities:
        ability = context.catalog.get(held.id)
        if not isinstance(ability, Ability) or ability.is_language:
            continue
        if held.xp > held.granted_xp:
            learned.setdefault(ability.type, set()).add(ability.label(held.detail))
    for type, labels in learned.items():
        rule = context.catalog.ability_type(type)
        if rule and (advice := _language_advice(context, rule, labels)):
            yield advice


def _language_advice(
    context: RuleContext, rule: AbilityTypeEntry, labels: set[str]
) -> Check | None:
    """Advice about learning those Abilities of the type, if it normally takes
    a language and they know none of its languages well enough."""
    tongues = {folded(each) for each in rule.languages}
    if not tongues or any(
        isinstance(ability := context.catalog.get(held.id), Ability)
        and ability.is_language
        and folded(held.detail) in tongues
        and ability_score(held) >= rule.language_score
        for held in context.character.abilities
    ):
        return None
    return Check(
        step=f"{rule.name}: language",
        mark="☞",
        words=f"Learning {listed(labels)} normally takes a score of at least "
        f"{rule.language_score} in one of these: {', '.join(rule.languages)}.",
        citation=rule.citation,
    )


def _kinds(context: RuleContext, ability: Ability, at: TimeOfLife) -> tuple[str, ...]:
    """One kind nothing they hold names, then each that something does: the
    only kinds that the rules may answer differently for."""
    if not ability.has_blank:
        return ("",)
    held = {a.detail for a in context.character.abilities if a.id == ability.id}
    if isinstance(at, GivenStage):
        held |= at.kinds(ability)
    return "", *sorted((held | kinds_named(context, ability)) - {""})


def _barred(context: RuleContext, ability: Ability, name: str) -> Access | None:
    """No if only another House, or another type of character, ever learns it,
    even with something that opens it (DE pp. 158, 165)."""
    if ability.house and ability.house != context.character.house:
        house = context.catalog.get(ability.house)
        whose = f"House {house.name}" if isinstance(house, House) else "another House"
        return Access(
            reason="barred",
            words=f"Only {whose} may learn {name}.",
            citation=ability.citation,
        )
    rule = context.catalog.ability_type(ability.type)
    if rule is None or not rule.character_types:
        return None
    if context.character.type in rule.character_types:
        return None
    who = " or ".join(rule.character_types)
    return Access(
        reason="barred",
        words=f"Only a {who} may learn {name}.",
        citation=rule.citation,
    )


def _off_stage(
    context: RuleContext,
    ability: Ability,
    stage: CreationStage,
    detail: str,
    name: str,
) -> Access | None:
    """No if they never have the stage, or it lists its Abilities and this
    isn't one, unless something they hold opens it at that very stage."""
    if not is_open_to(context, stage):
        return Access(
            reason="not_theirs",
            words=f"{stage.name} isn't open to them.",
            citation=stage.citation,
        )
    if stage.lists(ability, detail):
        return None
    if opener(context, ability, detail, stage.id, only_at_stage=True):
        return None
    return Access(
        reason="unlisted",
        words=f"{stage.name} doesn't teach {name}.",
        citation=stage.citation,
    )


def _open_to_them(
    context: RuleContext,
    ability: Ability,
    at: TimeOfLife,
    detail: str,
    name: str,
) -> Access | None:
    """Yes if something they hold gave them the Ability or opens it to them, or
    gave them a Supernatural one that opens this (DE p. 158)."""
    held = [
        (each, entry)
        for each in context.character.abilities
        if each.grants and isinstance(entry := context.catalog.get(each.id), Ability)
    ]
    if any(_is_same(each, ability, detail) for each, _ in held):
        return Access(
            reason="given",
            words=f"What they hold gave them {name}.",
            citation=ability.citation,
        )
    stage = None if at == "in_play" else at.id
    past = at != "in_play" and not at.lists(ability, detail)
    if found := opener(context, ability, detail, stage, only_at_stage=past):
        return Access(
            reason="opened",
            words=f"{found.label} opens {name} to them.",
            citation=found.citation,
        )
    piercing = [e.label(each.detail) for each, e in held if e.may_penetrate]
    if ability.opened_by_penetrating and piercing:
        rule = context.catalog.ability_type(ability.type)
        return Access(
            reason="opened",
            words=f"{piercing[0]} may need {name}, and so opens it to them.",
            citation=rule.citation if rule else ability.citation,
        )
    return None


def _by_type(
    context: RuleContext,
    ability: Ability,
    at: TimeOfLife,
    detail: str,
    name: str,
) -> Access:
    """What its type says of anyone who holds nothing about it."""
    if ability.type == "supernatural":
        return _supernatural(context, ability, at, detail, name)
    rule = context.catalog.ability_type(ability.type)
    if at != "in_play" and ability.type not in at.ability_types:
        return Access(
            reason="unopened",
            words=f"They need a Virtue to learn {name} then.",
            citation=rule.citation if rule else at.citation,
        )
    return Access(
        reason="anyone",
        words=f"Anyone may learn {name} then.",
        citation=rule.citation if rule else ability.citation,
    )


def _supernatural(
    context: RuleContext,
    ability: Ability,
    at: TimeOfLife,
    detail: str,
    name: str,
) -> Access:
    """Without a Virtue for it, only The Gift lets them learn one: in creation a
    single one, and in play any of its own realm. Whoever has one may still
    improve it in play (DE pp. 64, 159)."""

    def answer(reason: AccessReason, words: str) -> Access:
        return Access(reason=reason, words=words, citation=SUPERNATURAL_CITATION)

    if at != "in_play":
        if may_learn(context, ability, detail):
            return answer("gifted", f"The Gift lets them have {name} with no Virtue.")
        return answer("supernatural", f"They need a Virtue to have {name}.")
    if any(
        held.xp and _is_same(held, ability, detail)
        for held in context.character.abilities
    ):
        return answer("held", f"They have {name}, and may improve it.")
    if not has_the_gift(context):
        words = f"Without The Gift, they can't learn {name} in play."
        return answer("supernatural", words)
    if ability.own_realm != GIFT_REALM:
        rule = context.catalog.ability_type(ability.type)
        return Access(
            reason="supernatural",
            words=f"The Gift lets them learn nothing of {name}'s realm.",
            citation=rule.citation if rule else SUPERNATURAL_CITATION,
        )
    return answer("gifted", f"The Gift lets them learn {name}.")


def _is_same(held: AbilityXp, ability: Ability, detail: str) -> bool:
    """Whether what they have is that kind of the Ability."""
    return ability_key(held.id, held.detail) == ability_key(ability.id, detail)
