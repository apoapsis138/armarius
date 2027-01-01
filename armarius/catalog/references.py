"""Which entries each entry names, and the check that each is there and of the
right kind."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Final

from .abilities import Ability, AbilityGroup, AbilityTypeEntry
from .asking import Answer, HasScore, Holds
from .conditions import (
    AbilityFact,
    Asked,
    BarsPositiveReputation,
    Closes,
    CreatedAsAnotherHouse,
    Fact,
    HasFact,
    HeldByTurns,
    Measured,
    Opens,
    ZeroAlwaysBotches,
    leaves,
)
from .creation import CreationStage
from .effects import TARGETS, AmountModifier, OtherPersonIs, Ratio
from .entries import Culture, House, MagicalTradition, MythicCompanionKind, Spell
from .entry_reference import EntryReference
from .gear import Armor, Weapon
from .grants import Grants
from .named import entries_named, houses_named
from .quick_start_references import childhood_references, quick_start_references
from .reading import CatalogError
from .shapes import CatalogEntry, EntryRef
from .tables import CitedTable
from .templates import CharacterTemplate
from .virtues import VirtueFlawAllowance, VirtueOrFlaw
from .vocabulary import STAGE_TOTALS

ReferenceExtractor = Callable[[CatalogEntry], Iterable[EntryReference]]


def _modifier_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, VirtueOrFlaw):
        return ()
    refs: list[EntryReference] = []
    for index, mod in enumerate(entry.modifiers):
        if isinstance(mod.when, OtherPersonIs) and mod.when.of_house:
            refs.append(
                EntryReference(
                    where=f"modifiers.{index}.when.of_house",
                    target_id=mod.when.of_house,
                    expected_kind=House,
                )
            )
        if isinstance(mod, Ratio):
            refs += [
                EntryReference(
                    where=f"modifiers.{index}.ability_groups.{at}",
                    target_id=group,
                    expected_kind=AbilityGroup,
                )
                for at, group in enumerate(mod.ability_groups)
            ]
        if not isinstance(mod, AmountModifier):
            continue
        if mod.total in STAGE_TOTALS and mod.target is not None:
            refs.append(
                EntryReference(
                    where=f"modifiers.{index}.target",
                    target_id=mod.target,
                    expected_kind=(CreationStage, VirtueOrFlaw),
                    may_await=True,
                )
            )
        spec = TARGETS.get(mod.total)
        if spec is not None and spec.entry_kind is not None and mod.target is not None:
            refs.append(
                EntryReference(
                    where=f"modifiers.{index}.target",
                    target_id=mod.target,
                    expected_kind=spec.entry_kind,
                    detail=mod.detail,
                )
            )
    return tuple(refs)


def _stage_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, CreationStage):
        return ()
    named = [("minimums", need) for need in entry.minimums]
    if entry.advice:
        named += [("advice.recommended", need) for need in entry.advice.recommended]
        named += [("advice.seldom_above", need) for need in entry.advice.seldom_above]
    refs = [
        EntryReference(
            where=where, target_id=need.id, expected_kind=Ability, detail=need.detail
        )
        for where, need in named
    ]
    if entry.lab_ability:
        refs.append(
            EntryReference(
                where="lab_ability", target_id=entry.lab_ability, expected_kind=Ability
            )
        )
    refs += [
        EntryReference(
            where=where,
            target_id=stage,
            expected_kind=CreationStage,
            counts_from_an_age=where == "interrupts",
            takes_years=where == "during",
        )
        for where, stage in (
            ("until", entry.until),
            ("follows", entry.follows),
            ("interrupts", entry.interrupts),
            ("during", entry.during),
        )
        if stage
    ]
    refs += [
        EntryReference(
            where="abilities", target_id=each, expected_kind=Ability, may_await=True
        )
        for each in entry.abilities
    ]
    if entry.apart_from:
        refs.append(
            EntryReference(
                where="apart_from",
                target_id=entry.apart_from,
                expected_kind=CreationStage,
                may_await=True,
            )
        )
    return refs


def given_by(entry: CatalogEntry) -> dict[str, Grants]:
    """What `entry` gives whoever has it, by where it says so."""
    match entry:
        case House() | VirtueOrFlaw() | VirtueFlawAllowance():
            return {"grants": entry.grants}
        case MythicCompanionKind():
            return {"free": entry.free, "required": entry.required}
        case MagicalTradition():
            return {"required": entry.required}
        case _:
            return {}


def virtues_given(entry: CatalogEntry) -> Iterator[tuple[str, EntryRef]]:
    """Each Virtue or Flaw `entry` gives or offers, after where it says so."""
    if isinstance(entry, MagicalTradition):
        for index, gift in enumerate(entry.house_gifts):
            yield f"house_gifts.{index}.entry", gift.entry
    if isinstance(entry, CharacterTemplate):
        for index, pick in enumerate(entry.house_picks):
            yield f"house_picks.{index}.entry", pick.entry
        for index, ref in enumerate(entry.virtues_and_flaws):
            yield f"virtues_and_flaws.{index}", ref
    for where, grants in given_by(entry).items():
        for name, refs in (
            ("entries", grants.entries),
            ("flaws", [flaw.entry for flaw in grants.flaws]),
            ("picks", [ref for pick in grants.picks for ref in pick.options]),
        ):
            for ref in refs:
                yield f"{where}.{name}", ref


def _grant_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What is given, and what is offered to pick from."""
    # A book may grant what isn't written yet. A pack, the only source of a
    # prefixed id, has all of it to hand, so an unknown one is its mistake.
    may_await = ":" not in entry.id
    for where, grants in given_by(entry).items():
        for given in grants.reputations:
            taken = isinstance(entry, VirtueOrFlaw)
            for each in entry.reputation_types(given) if taken else (given.type,):
                yield EntryReference(
                    where=f"{where}.reputations",
                    target_id=each,
                    expected_kind=CitedTable,
                    may_await=True,
                )
        # An option is judged as it is picked.
        for ref in (ref for pick in grants.picks for ref in pick.options):
            yield EntryReference(
                where=f"{where}.picks",
                target_id=ref.id,
                expected_kind=CatalogEntry,
                may_await=may_await,
            )
        flaws = [flaw.entry for flaw in grants.flaws]
        for name, refs, expected in (
            ("entries", grants.entries, VirtueOrFlaw),
            ("flaws", flaws, VirtueOrFlaw),
        ):
            for ref in refs:
                yield EntryReference(
                    where=f"{where}.{name}",
                    target_id=ref.id,
                    expected_kind=expected,
                    detail=ref.detail,
                    may_await=may_await,
                    virtue_kind="flaw" if name == "flaws" else None,
                )
        for index, slot in enumerate(grants.slots):
            if slot.entry is not None:
                yield EntryReference(
                    where=f"{where}.slots.{index}.entry",
                    target_id=slot.entry,
                    expected_kind=VirtueOrFlaw,
                    may_await=may_await,
                    virtue_kind=slot.kind,
                    category=slot.category,
                )
        for index, ref in enumerate(grants.abilities):
            yield EntryReference(
                where=f"{where}.abilities.{index}",
                target_id=ref.id,
                expected_kind=Ability,
                # A blank of the entry's says which kind, as a detail would.
                detail=ref.detail or ref.chosen,
                detail_field="chosen" if ref.chosen else "",
                may_await=may_await,
                needs_detail=True,
            )


def _kind_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, MythicCompanionKind):
        return ()
    return (
        EntryReference(
            where="type_virtue",
            target_id=entry.type_virtue,
            expected_kind=VirtueOrFlaw,
            may_await=True,
            virtue_kind="virtue",
        ),
        *(
            EntryReference(
                where="minimums",
                target_id=need.id,
                expected_kind=Ability,
                detail=need.detail,
                may_await=True,
            )
            for need in entry.minimums
        ),
    )


def _condition_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    asked: list[tuple[str, Asked | Measured]] = []
    if isinstance(entry, VirtueOrFlaw | VirtueFlawAllowance):
        asked += ((f"requires.{i}", n.condition) for i, n in enumerate(entry.requires))
    if isinstance(entry, VirtueOrFlaw):
        asked += (
            (f"facts.{i}.when", fact.when)
            for i, fact in enumerate(entry.facts)
            if fact.when
        )
        asked += (
            (f"modifiers.{i}.when", mod.when)
            for i, mod in enumerate(entry.modifiers)
            if isinstance(mod.when, Holds)
        )
        asked += (
            (f"grants.reputations.{i}.when", given.when)
            for i, given in enumerate(entry.grants.reputations)
            if given.when
        )
    for where, condition in asked:
        for ids, expected in (
            (entries_named(condition), VirtueOrFlaw),
            (houses_named(condition), House),
        ):
            for named in ids:
                yield EntryReference(
                    where=where, target_id=named, expected_kind=expected, may_await=True
                )
        for leaf in leaves(condition):
            if isinstance(leaf, HasScore):
                for need in leaf.any_of:
                    yield EntryReference(
                        where=where,
                        target_id=need.id,
                        expected_kind=Ability,
                        detail=need.detail,
                        may_await=True,
                    )
            elif isinstance(leaf, Holds) and leaf.entry and leaf.if_chosen:
                yield EntryReference(
                    where=where,
                    target_id=leaf.entry,
                    expected_kind=VirtueOrFlaw,
                    may_await=True,
                    answer=leaf.if_chosen,
                )
            elif isinstance(leaf, HasFact):
                yield from _fact_references(f"{where}.fact", leaf.fact, may_await=True)


def _house_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if isinstance(entry, Ability) and entry.house:
        yield EntryReference(where="house", target_id=entry.house, expected_kind=House)


def _fact_references(
    where: str, fact: Fact, *, may_await: bool = False
) -> Iterable[EntryReference]:
    """What a fact opens, closes or botches, the stages it names, and the type of
    Reputation it bars and the House it bars it in."""
    if isinstance(fact, BarsPositiveReputation):
        for field, target, kind in (
            ("of_type", fact.of_type, CitedTable),
            ("in_house", fact.in_house, House),
        ):
            if target:
                yield EntryReference(
                    where=f"{where}.{field}",
                    target_id=target,
                    expected_kind=kind,
                    may_await=may_await,
                )
    if isinstance(fact, CreatedAsAnotherHouse):
        yield EntryReference(
            where=f"{where}.house",
            target_id=fact.house,
            expected_kind=House,
            may_await=may_await,
        )
    if isinstance(fact, HeldByTurns):
        for index, entry_id in enumerate(fact.entries):
            yield EntryReference(
                where=f"{where}.entries.{index}",
                target_id=entry_id,
                expected_kind=VirtueOrFlaw,
                may_await=may_await,
            )
    if not isinstance(fact, AbilityFact):
        return
    field, stage = (
        ("stage", fact.stage)
        if isinstance(fact, Opens)
        else ("apart_from", fact.apart_from if isinstance(fact, Closes) else None)
    )
    if stage:
        yield EntryReference(
            where=f"{where}.{field}",
            target_id=stage,
            expected_kind=CreationStage,
            may_await=may_await,
        )
    if fact.target is None:
        return
    takes_years = isinstance(fact, Opens) and fact.share is not None
    expected: tuple[type[CatalogEntry], ...] = (Ability,)
    if takes_years:
        expected = (CreationStage,)
    elif not fact.detail and not isinstance(fact, ZeroAlwaysBotches):
        expected += (AbilityTypeEntry, AbilityGroup)
        if isinstance(fact, Opens) and not fact.stage and not fact.most_score:
            expected += (House, MythicCompanionKind, CreationStage)
    yield EntryReference(
        where=f"{where}.target",
        target_id=fact.target,
        expected_kind=expected,
        detail=fact.detail,
        may_await=may_await,
        takes_years=takes_years,
        no_yearly_xp=takes_years,
    )


def _opening_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What an entry's facts open, close and botch, and the stages its own
    experience replaces. Only an Ability has kinds, and only one, or a whole type
    or group of them, is learned at a stage."""
    if not isinstance(entry, VirtueOrFlaw):
        return
    for index, fact in enumerate(entry.facts):
        yield from _fact_references(f"facts.{index}", fact)
    for index, stage in enumerate(entry.replaces_stages):
        yield EntryReference(
            where=f"replaces_stages.{index}",
            target_id=stage,
            expected_kind=CreationStage,
        )
    for index, advice in enumerate(entry.advise_if_known):
        yield EntryReference(
            where=f"advise_if_known.{index}.ability",
            target_id=advice.ability,
            expected_kind=Ability,
        )


def _same_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if isinstance(entry, VirtueOrFlaw) and entry.same_as:
        yield EntryReference(
            where="same_as", target_id=entry.same_as, expected_kind=VirtueOrFlaw
        )


def _creation_xp_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, VirtueOrFlaw):
        return
    for field, spent in (
        ("creation_xp", entry.creation_xp),
        ("must_spend", entry.must_spend),
    ):
        for index, ref in enumerate(spent.abilities if spent else ()):
            yield EntryReference(
                where=f"{field}.abilities.{index}",
                target_id=ref.id,
                expected_kind=Ability,
                detail=ref.detail,
            )
    for index, blank in enumerate(entry.blanks):
        for at, left_out in enumerate(blank.leaves_out):
            yield EntryReference(
                where=f"blanks.{index}.leaves_out.{at}",
                target_id=left_out,
                expected_kind=House if blank.kind == "house" else Ability,
            )
    if entry.creation_xp is None:
        return
    for index, more in enumerate(entry.creation_xp.also):
        for at, ref in enumerate(more.abilities):
            yield EntryReference(
                where=f"creation_xp.also.{index}.abilities.{at}",
                target_id=ref.id,
                expected_kind=Ability,
                detail=ref.detail,
            )
    for index, group in enumerate(entry.creation_xp.ability_groups):
        yield EntryReference(
            where=f"creation_xp.ability_groups.{index}",
            target_id=group,
            expected_kind=AbilityGroup,
        )


def _creation_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    """What the rules of creation an entry changes are about."""
    if not isinstance(entry, VirtueOrFlaw):
        return
    for name, index, change in entry.creation.changes:
        where = f"creation.{name}.{index}"
        for at, group in enumerate(change.ability_groups):
            yield EntryReference(
                where=f"{where}.ability_groups.{at}",
                target_id=group,
                expected_kind=AbilityGroup,
            )
        if change.apart_from:
            yield EntryReference(
                where=f"{where}.apart_from",
                target_id=change.apart_from,
                expected_kind=CreationStage,
            )


def _group_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, AbilityGroup):
        return
    for index, ability in enumerate(entry.abilities):
        yield EntryReference(
            where=f"abilities.{index}", target_id=ability, expected_kind=Ability
        )
    if entry.adds_to:
        yield EntryReference(
            where="adds_to", target_id=entry.adds_to, expected_kind=AbilityGroup
        )


def _culture_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, Culture):
        return
    for index, status in enumerate(entry.statuses):
        yield EntryReference(
            where=f"statuses.{index}",
            target_id=status,
            expected_kind=VirtueOrFlaw,
            category="social_status",
        )


def _tradition_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, MagicalTradition):
        return
    may_await = ":" not in entry.id
    for index, gift in enumerate(entry.house_gifts):
        yield EntryReference(
            where=f"house_gifts.{index}.entry",
            target_id=gift.entry.id,
            expected_kind=VirtueOrFlaw,
            detail=gift.entry.detail,
            may_await=may_await,
            virtue_kind="flaw" if gift.slot == "major_flaw" else "virtue",
            category="hermetic" if gift.slot != "major_virtue" else None,
        )
    for index, ref in enumerate(entry.suggested):
        yield EntryReference(
            where=f"suggested.{index}",
            target_id=ref.id,
            expected_kind=VirtueOrFlaw,
            detail=ref.detail,
            may_await=may_await,
        )


def _template_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if not isinstance(entry, CharacterTemplate):
        return
    if entry.house:
        yield EntryReference(where="house", target_id=entry.house, expected_kind=House)
    for where, ref in virtues_given(entry):
        yield EntryReference(where=where, target_id=ref.id, expected_kind=VirtueOrFlaw)
    for index, ability in enumerate(entry.abilities):
        yield EntryReference(
            where=f"abilities.{index}",
            target_id=ability.id,
            expected_kind=Ability,
            detail=ability.detail,
            needs_detail=True,
        )
    for index, spell in enumerate(entry.spells):
        yield EntryReference(
            where=f"spells.{index}", target_id=spell, expected_kind=Spell
        )
    for index, gear in enumerate(entry.gear):
        if gear.entry:
            yield EntryReference(
                where=f"gear.{index}",
                target_id=gear.entry,
                expected_kind=(Weapon, Armor),
                piece=gear.piece(),
            )


def _weapon_references(entry: CatalogEntry) -> Iterable[EntryReference]:
    if isinstance(entry, Weapon):
        yield EntryReference(
            where="ability",
            target_id=entry.ability,
            expected_kind=Ability,
            needs_detail=True,
            is_rolled=True,
        )


#: Built-in cross-reference extractors run by `load_catalog`. New entry fields
#: that reference another catalog entry add their extractor here.
REFERENCE_CHECKS: Final[tuple[ReferenceExtractor, ...]] = (
    _modifier_references,
    _stage_references,
    _grant_references,
    _kind_references,
    _condition_references,
    _house_references,
    _opening_references,
    _same_references,
    _creation_xp_references,
    _creation_references,
    _group_references,
    _culture_references,
    _tradition_references,
    _template_references,
    _weapon_references,
    quick_start_references,
    childhood_references,
)


def _may_answer(
    entry: VirtueOrFlaw, answer: Answer, loaded: Mapping[str, CatalogEntry]
) -> bool:
    """Whether a blank of `entry` may have that answer. One in the player's own
    words is none that can be asked for."""
    for blank in entry.asks:
        if blank.name == answer.blank:
            if blank.asks_for_an_entry:
                return blank.takes(loaded.get(answer.value))
            return answer.value in blank.ids
    return False


def check_references(
    entries: Iterable[tuple[str, CatalogEntry]],
    loaded: Mapping[str, CatalogEntry],
    checks: tuple[ReferenceExtractor, ...],
    new_sources: Mapping[str, str] = {},
) -> None:
    for source, entry in entries:
        for check in checks:
            for ref in check(entry):
                found = loaded.get(ref.target_id)
                if found is None and ref.may_await:
                    continue
                where_source = (
                    new_sources.get(ref.target_id, source)
                    if source == "<base>"
                    else source
                )
                if not isinstance(found, ref.expected_kind):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"unknown {ref.expected} {ref.target_id!r}."
                    )
                if (
                    ref.virtue_kind
                    and isinstance(found, VirtueOrFlaw)
                    and found.kind != ref.virtue_kind
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which is no {ref.virtue_kind.capitalize()}."
                    )
                if (
                    ref.category
                    and isinstance(found, VirtueOrFlaw)
                    and ref.category not in found.all_categories
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which is no "
                        f"{ref.category.replace('_', ' ').title()}."
                    )
                if (
                    ref.piece
                    and isinstance(found, Weapon | Armor)
                    and not found.is_made_as(ref.piece)
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} has "
                        f"{found.id!r} in a form it isn't made in."
                    )
                if ref.is_rolled and isinstance(found, Ability) and found.never_rolled:
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which is never rolled."
                    )
                if ref.detail and not found.has_blank:
                    at = ".".join(filter(None, (ref.where, ref.detail_field)))
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {at} names a "
                        f"detail for {found.id!r}, which has no blank."
                    )
                if (
                    ref.answer
                    and isinstance(found, VirtueOrFlaw)
                    and not _may_answer(found, ref.answer, loaded)
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} asks for an "
                        f"answer that {found.id!r} can't have."
                    )
                if (
                    ref.counts_from_an_age
                    and isinstance(found, CreationStage)
                    and (found.follows or not found.yearly_xp)
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which doesn't give points for each year "
                        "from an age."
                    )
                if (
                    ref.takes_years
                    and isinstance(found, CreationStage)
                    and not found.years
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which takes no set number of years."
                    )
                if (
                    ref.no_yearly_xp
                    and isinstance(found, CreationStage)
                    and found.yearly_xp
                ):
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} names "
                        f"{found.id!r}, which doesn't give a fixed budget over "
                        "a set number of years."
                    )
                if ref.needs_detail and found.has_blank and not ref.detail:
                    raise CatalogError(
                        f"{where_source}: entry {entry.id!r} {ref.where} gives "
                        f"{found.id!r} and doesn't say which."
                    )
