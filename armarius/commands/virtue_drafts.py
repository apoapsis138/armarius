"""Virtue and Flaw drafts for House rule forms and round-trip JSON merging.

Pattern: Data Transfer Object (`VirtueFlawDraft` and its frozen sub-drafts)
paired with plain merge functions so unexposed pack-authored fields survive
edits untouched.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Final, Literal, cast, get_args

from ..catalog import (
    LONG_TEXT,
    RATIO_ONLY,
    STAGE_TOTALS,
    STUDY_TOTALS,
    AbilityType,
    AnyModifier,
    BarredFrom,
    BarsPositiveReputation,
    Blank,
    Citation,
    CreationRules,
    CreationXp,
    EntryRef,
    Fact,
    GivenAbility,
    GivenReputation,
    Grants,
    IsOfType,
    Modifier,
    Not,
    NoUntrainedUse,
    Opens,
    Option,
    Requirement,
    TotalKind,
    TrainedIn,
    VirtueCategory,
    VirtueKind,
    VirtueOrFlaw,
    VirtueSize,
)
from ..records import (
    MAX_ID_LENGTH,
    CharacterType,
    SupernaturalRealm,
)
from .field_sides import CITATION, EVERY_ENTRY, NO_FIELDS, FieldSides, Written
from .sources import plain_name, untaken

CHARACTER_TYPES: Final[tuple[CharacterType, ...]] = get_args(CharacterType)
#: Ability type entries that the Virtue/Flaw form can open directly.
OpenableType = Literal["abtype_martial", "abtype_academic", "abtype_arcane"]
OPENABLE_TYPES: Final[tuple[OpenableType, ...]] = get_args(OpenableType)
#: Blank kinds authored in the Virtue/Flaw form (`house` stays pack-authored).
AuthoredBlankKind = Literal[
    "ability",
    "art",
    "form",
    "technique",
    "characteristic",
    "realm",
    "words",
    "list",
]
AUTHORED_BLANK_KINDS: Final[tuple[AuthoredBlankKind, ...]] = get_args(AuthoredBlankKind)
HermeticFact = Literal["", "trained", "barred"]
#: Totals the Virtue/Flaw form can't add to; an entry that does keeps it unseen.
_UNOFFERED: Final[frozenset[TotalKind]] = (
    STAGE_TOTALS
    | RATIO_ONLY
    | STUDY_TOTALS
    | frozenset[TotalKind](
        {
            "protection",
            "burden",
            "fatigue_roll",
            "fatigue_penalty",
            "wound_penalty",
            "recovery",
            "seasons_of_work",
            "seasons_of_worship",
        }
    )
)
#: Totals editable as flat modifiers in the Virtue/Flaw form.
EDITABLE_TOTALS: Final[tuple[TotalKind, ...]] = tuple(
    total for total in get_args(TotalKind) if total not in _UNOFFERED
)


@dataclass(frozen=True, slots=True, kw_only=True)
class BlankDraft:
    """One choice asked when the Virtue or Flaw is taken."""

    name: str
    kind: AuthoredBlankKind
    options: tuple[str, ...] = ()
    types: tuple[AbilityType, ...] = ()
    no_languages: bool = False
    several: bool = False
    was_name: str = field(default="", compare=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class ModifierDraft:
    """One flat additive modifier authored in the Virtue/Flaw form."""

    total: TotalKind
    target: str | None = None
    detail: str = ""
    chosen: str = ""
    amount: int


@dataclass(frozen=True, slots=True, kw_only=True)
class GivenAbilityDraft:
    """One Ability granted at score 1."""

    id: str
    detail: str = ""
    chosen: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class GivenReputationDraft:
    """One Reputation granted while the Virtue or Flaw is held."""

    type: str
    bad: bool
    score: int
    content: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationXpDraft:
    """Extra creation experience spent on chosen Ability types."""

    xp: int
    ability_types: tuple[AbilityType, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class VirtueFlawDraft:
    """A Virtue or Flaw as its House rule form asks for it."""

    kind: VirtueKind
    name: str
    size: VirtueSize
    category: VirtueCategory
    realm: SupernaturalRealm | None = None
    repeatable: bool = False
    different_choice: bool = False
    page: int | None = None
    text: str = ""
    summary: str = ""
    blanks: tuple[BlankDraft, ...] = ()
    modifiers: tuple[ModifierDraft, ...] = ()
    granted_abilities: tuple[GivenAbilityDraft, ...] = ()
    granted_entries: tuple[str, ...] = ()
    granted_reputations: tuple[GivenReputationDraft, ...] = ()
    creation_xp: CreationXpDraft | None = None
    opens: tuple[OpenableType, ...] = ()
    hermetic_magic: HermeticFact = ""
    no_untrained_use: bool = False
    bars_positive_reputation: bool = False
    allowed_types: tuple[CharacterType, ...] = ()

    ids = "vf"


VIRTUE_FIELDS: Final[Mapping[type[object], FieldSides]] = MappingProxyType(
    {
        VirtueOrFlaw: EVERY_ENTRY.and_also(
            asked="kind size category realm blanks modifiers grants facts requires "
            "creation_xp most_copies most_alike text summary",
            left="and_categories or_categories beside_name choices_differ "
            "choice_groups not_applied status_class realm_blank usual_realm "
            "tainted same_as handler replaces_stages must_spend trait_limit "
            "creation advise_if_known",
        ),
        Citation: CITATION,
        Blank: NO_FIELDS.and_also(
            asked="name kind options types no_languages several",
            left="tells_apart if_chosen count or_none leaves_out starts",
        ),
        Option: NO_FIELDS.and_also(asked="name", left="id"),
        Modifier: NO_FIELDS.and_also(
            asked="total target detail chosen amount",
            left="when if_chosen affects amount_to floor least_score most_score",
        ),
        Grants: NO_FIELDS.and_also(
            asked="entries abilities reputations",
            left="picks slots flaws traits",
        ),
        EntryRef: NO_FIELDS.and_also(asked="id", left="detail choices"),
        GivenAbility: NO_FIELDS.and_also(asked="id detail chosen", left="choices"),
        GivenReputation: NO_FIELDS.and_also(
            asked="type bad score content",
            left="type_chosen score_chosen if_chosen when",
        ),
        CreationXp: NO_FIELDS.and_also(
            asked="xp ability_types",
            left="yearly_xp years years_chosen abilities ability_groups also",
        ),
        CreationRules: NO_FIELDS.and_also(
            left="xp_increases shared_xp ability_caps halves_xp"
        ),
        Opens: NO_FIELDS.and_also(
            asked="target",
            left="when if_chosen detail stage most_score share detail_chosen",
        ),
        TrainedIn: NO_FIELDS.and_also(asked="target", left="when if_chosen"),
        BarredFrom: NO_FIELDS.and_also(asked="target", left="when if_chosen"),
        NoUntrainedUse: NO_FIELDS.and_also(left="when if_chosen"),
        BarsPositiveReputation: NO_FIELDS.and_also(
            left="when if_chosen of_type in_house"
        ),
        Requirement: NO_FIELDS.and_also(
            asked="condition",
            left="strength if_chosen if_answered words name citation",
        ),
        IsOfType: NO_FIELDS.and_also(asked="type"),
        Not: NO_FIELDS.and_also(asked="condition"),
    }
)


def is_editable_blank(blank: Blank) -> bool:
    return blank.kind in AUTHORED_BLANK_KINDS and blank.if_chosen is None


def is_editable_modifier(mod: AnyModifier) -> bool:
    return (
        isinstance(mod, Modifier)
        and mod.total in EDITABLE_TOTALS
        and mod.when is None
        and mod.if_chosen is None
        and mod.affects == "total"
        and mod.amount_to is None
        and mod.least_score is None
        and mod.most_score is None
        and mod.floor == 0
    )


def is_editable_reputation(given: GivenReputation) -> bool:
    return (
        not given.type_chosen
        and not given.score_chosen
        and given.if_chosen is None
        and given.when is None
    )


def is_simple_creation_xp(gives: CreationXp | None) -> bool:
    return gives is not None and not (
        gives.yearly_xp
        or gives.years
        or gives.years_chosen
        or gives.abilities
        or gives.ability_groups
        or gives.also
    )


def is_editable_fact(fact: Fact) -> bool:
    if fact.when is not None or fact.if_chosen is not None:
        return False
    if isinstance(fact, Opens):
        return (
            fact.target in OPENABLE_TYPES
            and not fact.detail
            and not fact.detail_chosen
            and fact.stage is None
            and fact.most_score is None
            and fact.share is None
        )
    if isinstance(fact, TrainedIn | BarredFrom):
        return fact.target == "hermetic_magic"
    if isinstance(fact, NoUntrainedUse):
        return True
    if isinstance(fact, BarsPositiveReputation):
        return fact.of_type is None and fact.in_house is None
    return False


def is_editable_requirement(need: Requirement) -> bool:
    return need.bars_a_type and not need.words


def _allowed_types(requires: Sequence[Requirement]) -> tuple[CharacterType, ...]:
    editable = [need for need in requires if is_editable_requirement(need)]
    if not editable:
        return ()
    allowed: set[CharacterType] = set(CHARACTER_TYPES)
    for need in editable:
        cond = need.condition
        if isinstance(cond, IsOfType):
            allowed &= {cond.type}
        elif isinstance(cond, Not) and isinstance(cond.condition, IsOfType):
            allowed.discard(cond.condition.type)
    if len(allowed) == len(CHARACTER_TYPES):
        return ()
    return tuple(each for each in CHARACTER_TYPES if each in allowed)


def has_both_hermetic(facts: Sequence[Fact]) -> bool:
    editable = [
        f
        for f in facts
        if is_editable_fact(f) and isinstance(f, TrainedIn | BarredFrom)
    ]
    return any(isinstance(f, TrainedIn) for f in editable) and any(
        isinstance(f, BarredFrom) for f in editable
    )


def _hermetic_fact(facts: Sequence[Fact]) -> HermeticFact:
    if has_both_hermetic(facts):
        return ""
    for fact in facts:
        if is_editable_fact(fact):
            if isinstance(fact, TrainedIn):
                return "trained"
            if isinstance(fact, BarredFrom):
                return "barred"
    return ""


def virtue_draft_of(entry: VirtueOrFlaw) -> VirtueFlawDraft:
    """What `entry`'s House rule form starts from."""
    blanks = tuple(
        BlankDraft(
            name=blank.name,
            kind=cast("AuthoredBlankKind", blank.kind),
            options=tuple(option.name for option in blank.options),
            types=blank.types,
            no_languages=blank.no_languages,
            several=blank.several,
            was_name=blank.name,
        )
        for blank in entry.blanks
        if is_editable_blank(blank)
    )
    modifiers = tuple(
        ModifierDraft(
            total=mod.total,
            target=mod.target,
            detail=mod.detail,
            chosen=mod.chosen,
            amount=mod.amount,
        )
        for mod in entry.modifiers
        if is_editable_modifier(mod) and isinstance(mod, Modifier)
    )
    abilities = tuple(
        GivenAbilityDraft(id=ref.id, detail=ref.detail, chosen=ref.chosen)
        for ref in entry.grants.abilities
    )
    entries = tuple(
        ref.id for ref in entry.grants.entries if not ref.choices and not ref.detail
    )
    reputations = tuple(
        GivenReputationDraft(
            type=given.type,
            bad=given.bad,
            score=given.score,
            content=given.content,
        )
        for given in entry.grants.reputations
        if is_editable_reputation(given)
    )
    creation_xp = (
        CreationXpDraft(
            xp=entry.creation_xp.xp,
            ability_types=entry.creation_xp.ability_types,
        )
        if is_simple_creation_xp(entry.creation_xp) and entry.creation_xp is not None
        else None
    )
    editable_facts = [fact for fact in entry.facts if is_editable_fact(fact)]
    opens: tuple[OpenableType, ...] = tuple(
        target
        for target in OPENABLE_TYPES
        if any(isinstance(f, Opens) and f.target == target for f in editable_facts)
    )
    repeatable = entry.most_copies is None
    different = repeatable and entry.most_alike == 1
    return VirtueFlawDraft(
        kind=entry.kind,
        name=entry.name,
        size=entry.size,
        category=entry.category,
        realm=entry.realm if entry.category == "supernatural" else None,
        repeatable=repeatable,
        different_choice=different,
        page=entry.citation.page,
        text=entry.text,
        summary=entry.summary,
        blanks=blanks,
        modifiers=modifiers,
        granted_abilities=abilities,
        granted_entries=entries,
        granted_reputations=reputations,
        creation_xp=creation_xp,
        opens=opens,
        hermetic_magic=_hermetic_fact(editable_facts),
        no_untrained_use=any(isinstance(f, NoUntrainedUse) for f in editable_facts),
        bars_positive_reputation=any(
            isinstance(f, BarsPositiveReputation) for f in editable_facts
        ),
        allowed_types=_allowed_types(entry.requires),
    )


def unexposed_virtue_parts(entry: VirtueOrFlaw) -> tuple[str, ...]:
    """Human-readable descriptions of fields on `entry` that the House rule
    form leaves untouched on round-trip."""
    parts: list[str] = []
    if entry.and_categories or entry.or_categories:
        parts.append("extra categories")
    if entry.status_class is not None:
        parts.append("Social Status class")
    if entry.tainted or entry.realm_blank or entry.usual_realm != "magic":
        parts.append("realm rules")
    if entry.same_as:
        parts.append("rules copied from another entry")
    if entry.most_copies not in (None, 1) or entry.most_alike not in (None, 1):
        parts.append("custom copy limits")
    if entry.choices_differ or entry.choice_groups or entry.beside_name:
        parts.append("advanced choice rules")
    if any(not is_editable_blank(b) or _blank_has_extras(b) for b in entry.blanks):
        parts.append("advanced choice options")
    if any(not is_editable_modifier(m) for m in entry.modifiers):
        parts.append("conditional or special modifiers")
    if entry.handler is not None:
        parts.append("special rule calculations")
    if (
        entry.grants.picks
        or entry.grants.slots
        or entry.grants.traits
        or any(ref.choices or ref.detail for ref in entry.grants.entries)
        or any(not is_editable_reputation(r) for r in entry.grants.reputations)
    ):
        parts.append("extra grants")
    if any(not is_editable_fact(f) for f in entry.facts) or has_both_hermetic(
        entry.facts
    ):
        parts.append("extra facts")
    if any(not is_editable_requirement(r) for r in entry.requires):
        parts.append("extra requirements")
    if entry.creation_xp is not None and not is_simple_creation_xp(entry.creation_xp):
        parts.append("advanced creation experience")
    if (
        entry.replaces_stages
        or entry.must_spend is not None
        or entry.creation.xp_increases
        or entry.creation.shared_xp
        or entry.creation.ability_caps
        or entry.creation.halves_xp
        or entry.advise_if_known
    ):
        parts.append("creation rules")
    if entry.trait_limit is not None:
        parts.append("Personality Trait limits")
    if entry.not_applied:
        parts.append("what of its text is left to you")
    return tuple(parts)


def _blank_has_extras(blank: Blank) -> bool:
    return bool(
        not blank.tells_apart
        or blank.count is not None
        or blank.or_none
        or blank.leaves_out
        or blank.starts
    )


def virtue_fields(draft: VirtueFlawDraft) -> Written:
    """Fresh JSON fields for a newly authored `VirtueFlawDraft`."""
    fields: Written = {
        "name": draft.name.strip(),
        "size": draft.size,
        "category": draft.category,
    }
    if draft.category == "supernatural" and draft.realm is not None:
        fields["realm"] = draft.realm
    if draft.page is not None:
        fields["page"] = draft.page
    said = draft.text.strip()
    if said:
        fields["text"] = said
    short = draft.summary.strip() if len(said) > LONG_TEXT else ""
    if short:
        fields["summary"] = short
    if blanks := _write_blanks(draft.blanks, ()):
        fields["blanks"] = blanks
    _write_copies(fields, draft, has_telling=bool(draft.blanks))
    if modifiers := [_write_modifier(m) for m in draft.modifiers]:
        fields["modifiers"] = modifiers
    if grants := _write_grants(draft):
        fields["grants"] = grants
    if draft.creation_xp is not None:
        fields["creation_xp"] = _write_creation_xp(draft.creation_xp)
    if facts := _write_facts(draft):
        fields["facts"] = facts
    if requires := _write_requires(draft.allowed_types):
        fields["requires"] = requires
    return fields


_EMPTY_HELD: Final[Mapping[str, frozenset[str]]] = MappingProxyType({})


def merge_virtue_json(
    stored: Mapping[str, object],
    entry: VirtueOrFlaw,
    before: VirtueFlawDraft,
    now: VirtueFlawDraft,
    *,
    held_values: Mapping[str, frozenset[str]] = _EMPTY_HELD,
) -> Written | None:
    """Merge changed fields from `now` onto `stored`, preserving unexposed
    pack-authored fields untouched. Returns None when nothing changed."""
    if now == before:
        return None
    fields: Written = dict(stored)
    if now.kind != before.kind:
        fields["kind"] = now.kind
    _merge_scalars(fields, entry, before, now)
    blanks_changed = now.blanks != before.blanks
    if blanks_changed:
        _merge_blanks(fields, entry, before.blanks, now.blanks, held_values)
    has_telling = _has_telling_blank(fields, entry)
    if (now.repeatable, now.different_choice) != (
        before.repeatable,
        before.different_choice,
    ) or (blanks_changed and now.repeatable and not has_telling):
        _write_copies(fields, now, has_telling=has_telling)
    if now.modifiers != before.modifiers:
        _merge_modifiers(fields, entry, now.modifiers)
    if (
        now.granted_abilities != before.granted_abilities
        or now.granted_entries != before.granted_entries
        or now.granted_reputations != before.granted_reputations
    ):
        _merge_grants(fields, entry, before, now)
    if now.creation_xp != before.creation_xp and (
        entry.creation_xp is None or is_simple_creation_xp(entry.creation_xp)
    ):
        if now.creation_xp is None:
            fields.pop("creation_xp", None)
        else:
            fields["creation_xp"] = _write_creation_xp(now.creation_xp)
    if (
        now.opens != before.opens
        or now.hermetic_magic != before.hermetic_magic
        or now.no_untrained_use != before.no_untrained_use
        or now.bars_positive_reputation != before.bars_positive_reputation
    ):
        _merge_facts(fields, entry, now)
    if now.allowed_types != before.allowed_types:
        _merge_requires(fields, entry, now.allowed_types)
    return None if fields == stored else fields


def _merge_scalars(
    fields: Written,
    entry: VirtueOrFlaw,
    before: VirtueFlawDraft,
    now: VirtueFlawDraft,
) -> None:
    if now.name.strip() != before.name.strip():
        fields["name"] = now.name.strip()
    if now.size != before.size:
        fields["size"] = now.size
    if now.category != before.category:
        fields["category"] = now.category
        if now.category != "supernatural" and "supernatural" not in (
            *entry.and_categories,
            *entry.or_categories,
        ):
            fields.pop("realm", None)
    if now.realm != before.realm:
        if now.category == "supernatural" and now.realm is not None:
            fields["realm"] = now.realm
        else:
            fields.pop("realm", None)
    if now.page != before.page:
        if now.page is None:
            fields.pop("page", None)
        else:
            fields["page"] = now.page
    said = now.text.strip()
    if said != before.text.strip():
        fields["text"] = said
    short = now.summary.strip() if len(said) > LONG_TEXT else ""
    before_short = (
        before.summary.strip() if len(before.text.strip()) > LONG_TEXT else ""
    )
    if short != before_short or (len(said) <= LONG_TEXT and "summary" in fields):
        if short:
            fields["summary"] = short
        else:
            fields.pop("summary", None)


def _write_copies(
    fields: Written, draft: VirtueFlawDraft, *, has_telling: bool
) -> None:
    if not draft.repeatable:
        fields.pop("most_copies", None)
        fields.pop("most_alike", None)
        return
    fields["most_copies"] = None
    fields["most_alike"] = 1 if (draft.different_choice and has_telling) else None


def _has_telling_blank(fields: Mapping[str, object], entry: VirtueOrFlaw) -> bool:
    raw = fields.get("blanks")
    if not isinstance(raw, list):
        return False
    items = cast("list[dict[str, object]]", raw)
    return any(item.get("tells_apart", True) is not False for item in items)


def _write_blanks(
    blanks: Sequence[BlankDraft],
    existing: Sequence[Mapping[str, object]],
    before_blanks: Sequence[BlankDraft] = (),
    held_values: Mapping[str, frozenset[str]] = _EMPTY_HELD,
) -> list[Written]:
    by_key = {
        (str(item.get("name", "")), str(item.get("kind", ""))): item
        for item in existing
    }
    before_by_key = {(b.name.strip(), b.kind): b for b in before_blanks}
    out: list[Written] = []
    for blank in blanks:
        name = blank.name.strip()
        lookup = blank.was_name.strip() or name
        prior = by_key.get((lookup, blank.kind)) or by_key.get((name, blank.kind)) or {}
        if (
            prior
            and before_by_key.get((lookup, blank.kind)) == blank
            and lookup == name
        ):
            out.append(dict(prior))
            continue
        written: Written = dict(prior)
        written["name"] = name
        written["kind"] = blank.kind
        for key in ("options", "types", "no_languages", "several"):
            written.pop(key, None)
        if blank.kind != "words":
            written.pop("starts", None)
        if blank.kind != "ability" or not blank.several:
            written.pop("count", None)
            written.pop("or_none", None)
        if blank.kind == "list":
            held_ids = held_values.get(name, frozenset()) | held_values.get(
                lookup, frozenset()
            )
            written["options"] = _write_options(
                blank.options, prior.get("options"), held_ids
            )
        elif blank.kind == "ability":
            if blank.types:
                written["types"] = [*blank.types]
            if blank.no_languages:
                written["no_languages"] = True
            if blank.several:
                written["several"] = True
        out.append(written)
    return out


def _write_options(
    labels: Sequence[str],
    prior: object,
    held_ids: frozenset[str] = frozenset(),
) -> list[dict[str, str]]:
    old_ids: dict[str, list[str]] = {}
    reserved: set[str] = set(held_ids)
    if isinstance(prior, list):
        for item in cast("list[dict[str, object]]", prior):
            old_name = item.get("name")
            old_id = item.get("id")
            if isinstance(old_id, str):
                reserved.add(old_id)
                if isinstance(old_name, str):
                    old_ids.setdefault(old_name, []).append(old_id)
    used: set[str] = set()
    options: list[dict[str, str]] = []
    for raw in labels:
        label = raw.strip()
        if not label:
            continue
        queued = old_ids.get(label)
        reused = ""
        while queued:
            candidate = queued.pop(0)
            if candidate not in used:
                reused = candidate
                break
        if reused:
            opt_id = reused
        else:
            preferred = plain_name((label,), "option")
            opt_id = untaken(preferred, reserved | used, MAX_ID_LENGTH)
        used.add(opt_id)
        options.append({"id": opt_id, "name": label})
    return options


def _merge_blanks(
    fields: Written,
    entry: VirtueOrFlaw,
    before_blanks: Sequence[BlankDraft],
    blanks: Sequence[BlankDraft],
    held_values: Mapping[str, frozenset[str]],
) -> None:
    raw = fields.get("blanks")
    stored_list = cast("list[dict[str, object]]", raw) if isinstance(raw, list) else []
    kept_unexposed = [
        item
        for blank, item in zip(entry.blanks, stored_list, strict=False)
        if not is_editable_blank(blank)
    ]
    merged = [
        *_write_blanks(blanks, stored_list, before_blanks, held_values),
        *kept_unexposed,
    ]
    if merged:
        fields["blanks"] = merged
    else:
        fields.pop("blanks", None)


def _write_modifier(mod: ModifierDraft) -> Written:
    out: Written = {"total": mod.total, "amount": mod.amount}
    if mod.chosen:
        out["chosen"] = mod.chosen
    elif mod.target is not None:
        out["target"] = mod.target
        if mod.detail.strip():
            out["detail"] = mod.detail.strip()
    return out


def _merge_modifiers(
    fields: Written, entry: VirtueOrFlaw, modifiers: Sequence[ModifierDraft]
) -> None:
    raw = fields.get("modifiers")
    stored_list = cast("list[dict[str, object]]", raw) if isinstance(raw, list) else []
    kept_unexposed = [
        item
        for mod, item in zip(entry.modifiers, stored_list, strict=False)
        if not is_editable_modifier(mod)
    ]
    merged = [*(_write_modifier(m) for m in modifiers), *kept_unexposed]
    if merged:
        fields["modifiers"] = merged
    else:
        fields.pop("modifiers", None)


def _write_ability_grant(ref: GivenAbilityDraft) -> Written:
    out: Written = {"id": ref.id}
    if ref.chosen:
        out["chosen"] = ref.chosen
    elif ref.detail.strip():
        out["detail"] = ref.detail.strip()
    return out


def _write_reputation(given: GivenReputationDraft) -> Written:
    return {
        "type": given.type,
        "bad": given.bad,
        "score": given.score,
        "content": given.content.strip(),
    }


def _write_grants(draft: VirtueFlawDraft) -> Written:
    grants: Written = {}
    if draft.granted_abilities:
        grants["abilities"] = [_write_ability_grant(a) for a in draft.granted_abilities]
    if draft.granted_entries:
        grants["entries"] = [{"id": entry_id} for entry_id in draft.granted_entries]
    if draft.granted_reputations:
        grants["reputations"] = [
            _write_reputation(r) for r in draft.granted_reputations
        ]
    return grants


def _merge_grants(
    fields: Written,
    entry: VirtueOrFlaw,
    before: VirtueFlawDraft,
    now: VirtueFlawDraft,
) -> None:
    raw = fields.get("grants")
    grants: Written = (
        dict(cast("dict[str, object]", raw)) if isinstance(raw, dict) else {}
    )
    if now.granted_abilities != before.granted_abilities:
        if now.granted_abilities:
            grants["abilities"] = [
                _write_ability_grant(a) for a in now.granted_abilities
            ]
        else:
            grants.pop("abilities", None)
    if now.granted_entries != before.granted_entries:
        raw_entries = grants.get("entries")
        stored_entries = (
            cast("list[dict[str, object]]", raw_entries)
            if isinstance(raw_entries, list)
            else []
        )
        kept_entries = [
            item
            for ref, item in zip(entry.grants.entries, stored_entries, strict=False)
            if ref.choices or ref.detail
        ]
        merged_entries = [
            *({"id": entry_id} for entry_id in now.granted_entries),
            *kept_entries,
        ]
        if merged_entries:
            grants["entries"] = merged_entries
        else:
            grants.pop("entries", None)
    if now.granted_reputations != before.granted_reputations:
        raw_reps = grants.get("reputations")
        stored_reps = (
            cast("list[dict[str, object]]", raw_reps)
            if isinstance(raw_reps, list)
            else []
        )
        kept_reps = [
            item
            for rep, item in zip(entry.grants.reputations, stored_reps, strict=False)
            if not is_editable_reputation(rep)
        ]
        merged_reps = [
            *(_write_reputation(r) for r in now.granted_reputations),
            *kept_reps,
        ]
        if merged_reps:
            grants["reputations"] = merged_reps
        else:
            grants.pop("reputations", None)
    if grants:
        fields["grants"] = grants
    else:
        fields.pop("grants", None)


def _write_creation_xp(gives: CreationXpDraft) -> Written:
    return {"xp": gives.xp, "ability_types": [*gives.ability_types]}


def _write_facts(draft: VirtueFlawDraft) -> list[Written]:
    facts: list[Written] = [
        {"name": "opens", "target": target} for target in dict.fromkeys(draft.opens)
    ]
    if draft.hermetic_magic == "trained":
        facts.append({"name": "trained_in", "target": "hermetic_magic"})
    elif draft.hermetic_magic == "barred":
        facts.append({"name": "barred_from", "target": "hermetic_magic"})
    if draft.no_untrained_use:
        facts.append({"name": "no_untrained_use"})
    if draft.bars_positive_reputation:
        facts.append({"name": "bars_positive_reputation"})
    return facts


def _merge_facts(fields: Written, entry: VirtueOrFlaw, draft: VirtueFlawDraft) -> None:
    raw = fields.get("facts")
    stored_list = cast("list[dict[str, object]]", raw) if isinstance(raw, list) else []
    both_hermetic = has_both_hermetic(entry.facts)
    kept_unexposed = [
        item
        for fact, item in zip(entry.facts, stored_list, strict=False)
        if not is_editable_fact(fact)
        or (both_hermetic and isinstance(fact, TrainedIn | BarredFrom))
    ]
    effective = replace(draft, hermetic_magic="") if both_hermetic else draft
    merged = [*_write_facts(effective), *kept_unexposed]
    if merged:
        fields["facts"] = merged
    else:
        fields.pop("facts", None)


def _write_requires(allowed_types: Sequence[CharacterType]) -> list[Written]:
    chosen = tuple(each for each in CHARACTER_TYPES if each in allowed_types)
    if not chosen or len(chosen) == len(CHARACTER_TYPES):
        return []
    if len(chosen) == 1:
        return [{"condition": {"kind": "character_type", "type": chosen[0]}}]
    return [
        {
            "condition": {
                "kind": "not",
                "condition": {"kind": "character_type", "type": barred},
            }
        }
        for barred in CHARACTER_TYPES
        if barred not in chosen
    ]


def _merge_requires(
    fields: Written,
    entry: VirtueOrFlaw,
    allowed_types: Sequence[CharacterType],
) -> None:
    raw = fields.get("requires")
    stored_list = cast("list[dict[str, object]]", raw) if isinstance(raw, list) else []
    kept_unexposed = [
        item
        for need, item in zip(entry.requires, stored_list, strict=False)
        if not is_editable_requirement(need)
    ]
    merged = [*_write_requires(allowed_types), *kept_unexposed]
    if merged:
        fields["requires"] = merged
    else:
        fields.pop("requires", None)


def rule_fields_changed(before: VirtueFlawDraft, now: VirtueFlawDraft) -> bool:
    """Whether `now` changes anything beyond prose, name, summary, or page."""
    return replace(before, name="", page=None, text="", summary="") != replace(
        now, name="", page=None, text="", summary=""
    )
