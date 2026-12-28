"""Who may learn an Ability, and when (DE pp. 64, 157-159, 165).

Pattern: Specification as data. An `AbilityTypeEntry`, an `Ability`, a
`CreationStage` and the facts of what a character holds each say a part of the
rule, and `ability_access` puts them together.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from typing import Final, Literal

from ..catalog import (
    Ability,
    AbilityType,
    AbilityTypeEntry,
    Citation,
    Closes,
    CreationStage,
    GivenStage,
    House,
    is_among,
)
from ..records import (
    AbilityKey,
    AbilityXp,
    CreationSpend,
    NonBlankText,
    SupernaturalRealm,
    TakenEntry,
)
from .abilities import (
    USE_CITATION,
    ability_key,
    lacks_specialization,
)
from .context import RuleContext
from .counted_xp import ability_score, counted_when_spent
from .creation import Check, Concern, Mark
from .ledger import count, label_of, listed, spends_from
from .modifiers import created_house, facts_in_force, has_the_gift, held_entries
from .openings import SaidBy, closer, is_of, kinds_named, opener, openers_so_far
from .stage_years import is_open_to, replacement_of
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
    #: What opens it to them if all that does sets a limit, the furthest first.
    so_far: tuple[SaidBy, ...] = ()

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
    shut = closer(
        context,
        ability,
        detail,
        stage="" if at == "in_play" else at.id,
        in_play=in_play,
        leaving_out=leaving_out,
    )
    access = _access(context, ability, at, detail, shut)
    rule = context.catalog.ability_type(ability.type)
    if not access.allowed or ability.is_language or rule is None:
        return access
    return replace(
        access, advice=_language_advice(context, rule, {ability.label(detail)})
    )


def may_ever_learn(
    context: RuleContext,
    stages: Iterable[CreationStage],
    ability: Ability,
    detail: str | None = None,
    *,
    leaving_out: str = "",
    creation_over: bool = False,
) -> bool:
    """Whether they may put experience into the Ability at any of the `stages`
    but one that gives it for certain Abilities alone, or whose experience
    something they hold replaces. The rest is as `ability_access` has it."""
    return any(
        ability_access(
            context,
            ability,
            stage,
            detail,
            leaving_out=leaving_out,
            creation_over=creation_over,
        ).allowed
        for stage in stages
        if not isinstance(stage, GivenStage) and not replacement_of(context, stage)
    )


def check_closed_classes(
    context: RuleContext, stages: Sequence[CreationStage]
) -> Iterator[Check]:
    """Each Virtue and Flaw that closes Abilities of their choice to them though
    they could have learned none of those without it (DE p. 119)."""
    abilities = [e for e in context.catalog.entries.values() if isinstance(e, Ability)]
    shut = {
        taken: False
        for entry, taken in held_entries(context)[0]
        if any(
            (fact.chosen or fact.if_chosen) and not fact.all_but_chosen
            for fact in entry.facts_of(Closes)
        )
    }
    for _, taken, fact in facts_in_force(context, Closes):
        if shut.get(taken) is False:
            shut[taken] = any(
                may_ever_learn(
                    context,
                    [stage for stage in stages if stage.id != fact.apart_from],
                    ability,
                    fact.detail or None,
                    leaving_out=taken.copy_id,
                )
                for ability in abilities
                if is_of(context, fact, ability, fact.detail)
            )
    for entry, taken in held_entries(context)[0]:
        if shut.get(taken) is False:
            words = "It must close Abilities that they could learn without it."
            yield Check(
                step=context.catalog.label(taken),
                mark="✘",
                words=words,
                citation=entry.citation,
                about=(Concern(taken.copy_id, words),),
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
    said = (
        _barred(context, ability, at, name)
        or (None if at == "in_play" else _off_stage(context, ability, at, detail, name))
        or _open_to_them(context, ability, at, detail, name)
        or _by_type(context, ability, at, detail, name)
    )
    if at == "in_play" or said.reason not in ("unopened", "supernatural"):
        return said
    return _open_so_far(context, ability, detail, name) or said


def check_access(
    context: RuleContext, stages: Iterable[CreationStage]
) -> Iterator[Check]:
    """A broken limit for each Ability their creation experience went into that
    something they hold closes to them, that only others may learn, or that is
    past the score it was opened to. Where a stage's own list or types bar one,
    the stage's check says so."""
    found: dict[AbilityKey, Check] = {}
    for ability, spend, access in _learned(context, stages):
        if access.reason in ("closed", "barred"):
            key = ability_key(ability.id, spend.detail)
            found.setdefault(key, _barring(ability.label(spend.detail), access))
    yield from found.values()
    for each in _limited(context, stages):
        if not each.is_covered and not each.pools:
            yield _barring(each.label, each.access)


def _barring(label: str, access: Access) -> Check:
    return Check(step=label, mark="✘", words=access.words, citation=access.citation)


def _learned(
    context: RuleContext, stages: Iterable[CreationStage]
) -> Iterator[tuple[Ability, CreationSpend, Access]]:
    """Every line of theirs that a stage paid for an Ability with, and whether
    they may learn it there."""
    for stage in stages:
        for spend in spends_from(context, stage.id):
            ability = context.catalog.get(spend.target)
            if spend.buys == "abilities" and isinstance(ability, Ability):
                access = ability_access(context, ability, stage, spend.detail)
                yield ability, spend, access


@dataclass(frozen=True, slots=True, kw_only=True)
class _Limited:
    """The experience they put into one kind of an Ability that is open to them
    only up to a limit."""

    label: str
    access: Access
    xp: int
    #: What all of that counts for.
    counted: int = 0

    @property
    def is_covered(self) -> bool:
        """Whether something opens it to as high a score as that buys."""
        so_far = self.access.so_far
        return any(by.most_xp is None and self.counted <= by.xp for by in so_far)

    @property
    def pools(self) -> tuple[SaidBy, ...]:
        """What opens it for no more than so much experience in all."""
        return tuple(by for by in self.access.so_far if by.most_xp is not None)


def _limited(
    context: RuleContext, stages: Iterable[CreationStage]
) -> tuple[_Limited, ...]:
    found: dict[AbilityKey, _Limited] = {}
    spends: dict[AbilityKey, list[CreationSpend]] = {}
    for ability, spend, access in _learned(context, stages):
        if not access.so_far:
            continue
        key, label = ability_key(ability.id, spend.detail), ability.label(spend.detail)
        so_far = found.get(key) or _Limited(label=label, access=access, xp=0)
        found[key] = replace(so_far, xp=so_far.xp + spend.amount)
        spends.setdefault(key, []).append(spend)
    return tuple(
        replace(each, counted=counted_when_spent(context, key, spends[key]))
        for key, each in found.items()
    )


@dataclass(slots=True)
class _Pool:
    """What was learned only because one entry they hold opens it."""

    #: Its share of the experience in each Ability, by the Ability's place among
    #: those that draw on any.
    shares: Counter[int] = field(default_factory=Counter[int])
    #: What neither it nor the others that open the same have room for.
    beyond: Counter[int] = field(default_factory=Counter[int])


def _drawn(drawing: Sequence[_Limited]) -> dict[TakenEntry, _Pool]:
    """How much is drawn from each entry that opens Abilities for so much
    experience in all. It is more than the entry has only where no way of
    sharing what they spent among such entries has room for it (a maximum flow,
    found by augmenting paths)."""
    pools = {by.held: _Pool() for each in drawing for by in each.pools}

    def place(number: int, xp: int, tried: set[TakenEntry]) -> int:
        """Find room for up to that much of one Ability, moving others out of
        the way, and say how much of it found some."""
        left = xp
        for by in drawing[number].pools:
            if not left or by.held in tried:
                continue
            tried.add(by.held)
            shares = pools[by.held].shares
            part = min(left, by.xp - shares.total())
            for other in [each for each in shares if each != number]:
                if part < left:
                    moved = place(other, min(left - part, shares[other]), tried)
                    shares[other] -= moved
                    part += moved
            shares[number] += part
            left -= part
        return xp - left

    for number, each in enumerate(drawing):
        left = each.xp
        while left and (placed := place(number, left, set())):
            left -= placed
        for by in each.pools:
            pools[by.held].beyond[number] = left
    return pools


def check_must_spend(
    context: RuleContext, stages: Iterable[CreationStage]
) -> Iterator[Check]:
    """Each Virtue and Flaw that has them spend experience on certain
    Abilities, where they haven't or have spent too much. What another one
    gives them to spend doesn't count towards it."""
    normal = [each for each in stages if not isinstance(each, GivenStage)]
    spends = [spend for _, spend, _ in _learned(context, normal)]
    drawing = [each for each in _limited(context, normal) if not each.is_covered]
    pools = _drawn(drawing)
    for entry, taken in held_entries(context)[0]:
        if (must := entry.must_spend) is None:
            continue
        paid = sum(
            spend.amount
            for spend in spends
            if is_among(must.abilities, spend.target, spend.detail)
        )
        points = count(must.xp, "experience point")
        if paid < must.xp:
            mark: Mark = "✘" if paid else "○"
            names = (
                label_of(context, "abilities", each.id, each.detail)
                for each in must.abilities
            )
            words = (
                f"They must spend at least {points} on these: {listed(names)}. "
                f"{paid} so far."
            )
        elif (pool := pools.get(taken)) and pool.beyond.total():
            mark = "✘"
            drew = pool.shares + pool.beyond
            labels = {drawing[number].label for number in drew}
            words = (
                f"It opens {listed(labels)} to them for no more than {points} in "
                f"all, not {drew.total()}."
            )
        else:
            continue
        yield Check(
            step=context.catalog.label(taken),
            mark=mark,
            words=words,
            citation=entry.citation,
        )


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
    tongues = {NonBlankText(each) for each in rule.languages}
    if not tongues or any(
        isinstance(ability := context.catalog.get(held.id), Ability)
        and ability.is_language
        and bool(held.detail)
        and NonBlankText(held.detail) in tongues
        and ability_score(context, held) >= rule.language_score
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


def _barred(
    context: RuleContext, ability: Ability, at: TimeOfLife, name: str
) -> Access | None:
    """No if only another House, or another type of character, ever learns it,
    even with something that opens it (DE pp. 158, 165). In Play, both their
    House and the one they were created in are theirs (DE p. 84)."""
    theirs = {created_house(context)}
    if at == "in_play":
        theirs.add(context.character.house)
    if ability.house and ability.house not in theirs:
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


def _open_so_far(
    context: RuleContext, ability: Ability, detail: str, name: str
) -> Access | None:
    """Yes, up to a limit, if something they hold opens it to them only so far
    (DE pp. 122, 133, 136)."""
    openers = openers_so_far(context, ability, detail)
    if not openers:
        return None
    found = openers[0]
    limit = f"only up to a score of {found.most_score}"
    if found.most_score is None:
        limit = f"for no more than {count(found.xp, 'experience point')} in all"
    return Access(
        reason="opened",
        words=f"{found.label} opens {name} to them {limit}.",
        citation=found.citation,
        so_far=openers,
    )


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
    return held.key == AbilityKey(ability.id, detail)
