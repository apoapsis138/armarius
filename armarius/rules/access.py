"""Who may learn an Ability, and when (DE pp. 64, 157-159, 165).

Pattern: Specification as data. An `AbilityTypeEntry`, an `Ability`, a
`CreationStage` and the facts of what a character holds each say a part of the
rule, and `ability_access` puts them together.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Final, Literal

from ..catalog import Ability, Citation, CreationStage, House, folded
from ..records import AbilityXp, SupernaturalRealm
from .context import RuleContext
from .creation import Check
from .ledger import spends_from
from .modifiers import has_the_gift
from .openings import closer, opener
from .supernatural import SUPERNATURAL_CITATION, may_learn

#: The realm The Gift is of, and so of all it lets anyone learn (DE p. 159).
GIFT_REALM: Final[SupernaturalRealm] = "magic"

#: When they would learn it: as part of a creation stage, or once play begins.
TimeOfLife = CreationStage | Literal["in_play"]

#: Why they may learn an Ability: anyone may then, something they hold opens it
#: or gave it to them, they have it already, or The Gift lets them. Or why they
#: may not: something they hold closes it, they are no one who ever may, the
#: stage lists others, it needs a Virtue, or The Gift lets them learn only one
#: or only those of its own realm.
AccessReason = Literal[
    "anyone",
    "opened",
    "given",
    "held",
    "gifted",
    "closed",
    "barred",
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

    @property
    def allowed(self) -> bool:
        return self.reason in _MAY


def ability_access(
    context: RuleContext,
    ability: Ability,
    at: TimeOfLife,
    detail: str | None = None,
    *,
    leaving_out: str | None = None,
) -> Access:
    """Whether they may put experience into the Ability then. No `detail` asks
    whether they may in some kind of it. What closes an Ability counts before
    all that opens it, and `leaving_out` is the copy id of one closing entry
    not to count."""
    name = ability.label(detail or "")
    in_play = at == "in_play"
    shut = closer(context, ability, detail, in_play=in_play, leaving_out=leaving_out)
    if shut:
        return Access(
            reason="closed",
            words=f"{shut.label} keeps them from learning {name}.",
            citation=shut.citation,
        )
    return (
        _barred(context, ability, name)
        or (None if at == "in_play" else _unlisted(context, ability, at, detail, name))
        or _open_to_them(context, ability, at, detail, name)
        or _by_type(context, ability, at, detail, name)
    )


def check_access(
    context: RuleContext, stages: Iterable[CreationStage]
) -> Iterator[Check]:
    """A broken limit for each Ability their creation experience went into that
    something they hold closes to them, or that only others may learn. Where
    a stage's own list or types bar one, the stage's check says so."""
    found: dict[str, Access] = {}
    for stage in stages:
        for spend in spends_from(context, stage.id):
            ability = context.catalog.get(spend.target)
            if spend.buys != "abilities" or not isinstance(ability, Ability):
                continue
            access = ability_access(context, ability, stage, spend.detail)
            if access.reason in ("closed", "barred"):
                found.setdefault(ability.label(spend.detail), access)
    for step, access in found.items():
        yield Check(step=step, mark="✘", words=access.words, citation=access.citation)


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


def _unlisted(
    context: RuleContext,
    ability: Ability,
    stage: CreationStage,
    detail: str | None,
    name: str,
) -> Access | None:
    """No if the stage lists its Abilities and this isn't one, unless something
    they hold opens it at that very stage."""
    if not stage.abilities or ability.id in stage.abilities:
        return None
    if opener(context, ability, detail, stage.id, past_its_list=True):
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
    detail: str | None,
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
    if found := opener(context, ability, detail, stage):
        return Access(
            reason="opened",
            words=f"{found.label} opens {name} to them.",
            citation=found.citation,
        )
    piercing = [entry for _, entry in held if entry.may_penetrate]
    if ability.opened_by_penetrating and piercing:
        rule = context.catalog.ability_type(ability.type)
        return Access(
            reason="opened",
            words=f"{piercing[0].name} may need {name}, and so opens it to them.",
            citation=rule.citation if rule else ability.citation,
        )
    return None


def _by_type(
    context: RuleContext,
    ability: Ability,
    at: TimeOfLife,
    detail: str | None,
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
    detail: str | None,
    name: str,
) -> Access:
    """Without a Virtue for it, only The Gift lets them learn one: in creation a
    single one, and in play any of its own realm. Whoever has one may still
    improve it in play (DE pp. 64, 159)."""

    def answer(reason: AccessReason, words: str) -> Access:
        return Access(reason=reason, words=words, citation=SUPERNATURAL_CITATION)

    if at != "in_play":
        if may_learn(context, ability):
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
        words = f"The Gift lets them learn nothing of {name}'s realm."
        return answer("supernatural", words)
    return answer("gifted", f"The Gift lets them learn {name}.")


def _is_same(held: AbilityXp, ability: Ability, detail: str | None) -> bool:
    """Whether what they have is the Ability, of that kind if one is named."""
    kinds = (None, folded(held.detail))
    return (
        held.id == ability.id and (None if detail is None else folded(detail)) in kinds
    )
