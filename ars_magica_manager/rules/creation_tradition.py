"""Creation for a hedge tradition's member: the Tradition Training step.

A character who joins a tradition at creation (its catalog record's
`training`) takes its required Virtues, and, if Gifted, its Opening: the
tradition's Arts and Abilities at 0, and any Virtue it gives. The
apprenticeship the book gives (a vitki's 240 xp and 120 levels of rune
scripts, a folk witch's 200 xp, a gruagach's 160 xp and 80 spell levels)
is spent on the tradition's Arts and the Abilities open to the
character, changed by the Well-Trained and Poorly Trained Virtues, and
leaves the minimum scores the book sets.

Each tradition's rules are data on its catalog record, read by the
functions here, as a House's are (creation_virtues.house_benefit).

Rules: each Hedge Magic tradition's Character Creation.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import catalog
from ..models import Ability, Character, Saga, TraditionDef, VirtueFlawInstance
from ..models.definitions import matches_listed
from . import creation_access as access
from .creation_base import CHARACTER_CHECKS, Check, Record, check, judged
from .creation_character import THE_GIFT
from .creation_xp import entries, spent
from .scores import learned_level

SOURCE = "Hedge Magic, Revised Edition, each tradition's Character Creation, pp. 17-141"
STEP = "training"


def tradition(character: Character) -> TraditionDef | None:
    """The tradition a non-magus is made a member of: their first."""
    if character.type == "magus":
        return None
    found = access.traditions_of(character)
    return found[0] if found else None


def gifted(character: Character) -> bool:
    return any(vf.vf_id == THE_GIFT for vf in character.virtues_flaws)


def _modifier(character: Character, t: TraditionDef, which: int) -> int:
    """The Well-Trained / Poorly Trained Virtues' change to the xp
    (which=0) or the spell levels (which=1), each instance counted."""
    return sum(
        t.training.modifiers[vf.vf_id][which]
        for vf in character.virtues_flaws
        if vf.vf_id in t.training.modifiers
    )


def xp_budget(character: Character) -> int:
    t = tradition(character)
    if t is None:
        return 0
    base = t.training.xp if gifted(character) else t.training.ungifted_xp
    return max(base + _modifier(character, t, 0), 0) if base else 0


def level_budget(character: Character) -> int:
    t = tradition(character)
    if t is None:
        return 0
    base = t.training.levels if gifted(character) else t.training.ungifted_levels
    return max(base + _modifier(character, t, 1), 0) if base else 0


def opening(character: Character) -> list[str]:
    """What a Gifted member's Opening gives at 0 (none when unGifted)."""
    t = tradition(character)
    return list(t.training.opening) if t is not None and gifted(character) else []


def unopened(character: Character) -> list[str]:
    """The Opening's Arts and Abilities the character doesn't have yet."""
    held = {a.name for a in character.abilities}
    return [name for name in opening(character) if name not in held]


def takes_training(record: Record) -> bool:
    """Whether the record goes through the Tradition Training step: a
    member with an apprenticeship or an Opening to take."""
    if not isinstance(record, Character):
        return False
    return bool(xp_budget(record) or level_budget(record) or opening(record))


def required_virtues(character: Character) -> list[str]:
    """The Virtues membership requires (catalog ids), and the Opening's
    free ones for a Gifted member who isn't a magus (a magus of House Ex
    Miscellanea takes his tradition's Virtues as the House's)."""
    found = access.traditions_of(character)
    t = found[0] if found else None
    if t is None:
        return []
    wanted = [*t.virtues, *([t.social_status] if t.social_status else [])]
    if gifted(character) and character.type != "magus":
        wanted += t.training.opening_virtues
    return list(dict.fromkeys(wanted))


def missing_virtues(character: Character) -> list[str]:
    held = {vf.vf_id for vf in character.virtues_flaws}
    return [vf_id for vf_id in required_virtues(character) if vf_id not in held]


def targets(character: Character) -> list[str]:
    """What the apprenticeship xp may buy: the tradition's Arts and
    Abilities it may learn, the minimums' Abilities, and the Abilities
    open to the character."""
    t = tradition(character)
    if t is None:
        return []
    own = [name for name in t.abilities if access.may_learn(character, name)]
    return list(
        dict.fromkeys(
            [*own, *t.training.minimums, *access.learnable_abilities(character)]
        )
    )


def allowed(character: Character, target: str) -> bool:
    t = tradition(character)
    return t is not None and (
        target in t.training.minimums
        or access.may_learn(character, target)
        # The Gift's one Supernatural Ability; Later Life checks the one.
        or access.gift_opens(character, target)
    )


def arts_spent(character: Character) -> int:
    """The apprenticeship xp spent on the tradition's own Arts (its
    Abilities with a role: Techniques, Forms, runes...)."""
    t = tradition(character)
    if t is None:
        return 0
    arts = {
        name
        for name in t.abilities
        if (entry := access.ability_def(name)) is not None and entry.role
    }
    return sum(x.xp for x in entries(character, STEP) if x.target in arts)


def open_tradition(character: Character) -> list[str]:
    """Give the character the Opening's Arts and Abilities at 0 (each on
    its own xp table); returns their names."""
    added = unopened(character)
    for name in added:
        character.abilities.append(opened_ability(name))
    return added


def join(character: Character, tradition_id: str) -> list[str]:
    """A character joins a tradition in play (ticked on the sheet): the
    Virtues and Social Status membership requires. The Opening of the Gift
    isn't part of joining: a Gifted master of the tradition does it, a
    season's teaching (Open a student's Gift to a tradition; Hedge Magic
    Revised p. 7). What was added, for a note."""
    t = catalog.load_tradition_catalog_by_id().get(tradition_id)
    if t is None:
        return []
    wanted = [*t.virtues, *([t.social_status] if t.social_status else [])]
    held = {vf.vf_id for vf in character.virtues_flaws}
    names = catalog.load_virtue_flaw_catalog_by_id()
    added: list[str] = []
    for vf_id in dict.fromkeys(wanted):
        if vf_id not in held:
            character.virtues_flaws.append(VirtueFlawInstance(vf_id))
            added.append(names[vf_id].name if vf_id in names else vf_id)
    return added


def _membership_virtues(character: Character, t: TraditionDef) -> list[str]:
    """What joining `t` gives `character` (catalog ids): the Virtues and
    Social Status membership requires, and the Opening's free Virtues for a
    Gifted member who isn't a magus, as required_virtues has it."""
    opened = gifted(character) and character.type != "magus"
    return [
        *t.virtues,
        *([t.social_status] if t.social_status else []),
        *(t.training.opening_virtues if opened else []),
    ]


def joining_adds(character: Character, t: TraditionDef) -> list[str]:
    """What joining `t` would add to `character` (catalog ids, once each):
    what membership gives that they don't hold yet."""
    held = {vf.vf_id for vf in character.virtues_flaws}
    return [
        v for v in dict.fromkeys(_membership_virtues(character, t)) if v not in held
    ]


def _gave(character: Character, t: TraditionDef) -> list[str]:
    """What the tradition gave a member: what membership gives, and the
    Virtues its Initiation Scripts give (an older sheet holding Criamon's
    Stations)."""
    scripts = t.initiation.scripts if t.initiation is not None else []
    return [
        *_membership_virtues(character, t),
        *(s.virtue for s in scripts if s.virtue),
    ]


def _held_anyway(character: Character) -> set[str]:
    """What leaving never takes: The Gift, which is inborn, and a magus's
    Hermetic Magus Social Status and their House's free Virtue."""
    if character.type != "magus":
        return {THE_GIFT}
    house = catalog.load_house_catalog_by_id().get(character.hermetic.house or "")
    own = {v["vf_id"] for v in house.virtues} if house is not None else set()
    return {THE_GIFT, "vf_hermetic_magus", *own}


@dataclass(frozen=True)
class LeaveOffer:
    """One Virtue or Flaw leaving offers to take back: its place on the
    sheet, and whether its tick starts on (off when the tradition only
    suggested it, so the player may have bought it themselves)."""

    index: int
    ticked: bool


def leave_offers(
    character: Character, left: list[str], kept: list[str]
) -> dict[str, LeaveOffer]:
    """What leaving offers to take back, by catalog id, once each in the
    sheet's order: what the character holds from the traditions `left`
    that none of the traditions `kept` needs, requires or suggests, and
    that they don't hold for another reason (_held_anyway)."""
    by_id = catalog.load_tradition_catalog_by_id()
    left_defs = [t for i in left if (t := by_id.get(i))]
    kept_defs = [t for i in kept if (t := by_id.get(i))]
    gone = {v for t in left_defs for v in _gave(character, t)}
    needed = {v for t in kept_defs for v in _membership_virtues(character, t)}
    needed |= _held_anyway(character)

    offers: dict[str, LeaveOffer] = {}
    for index, vf in enumerate(character.virtues_flaws):
        if vf.vf_id in offers or vf.vf_id in needed:
            continue
        if any(t.suggests(vf) or t.required_choice(vf) for t in kept_defs):
            continue
        ticked = vf.vf_id in gone or any(t.required_choice(vf) for t in left_defs)
        if ticked or any(t.suggests(vf) for t in left_defs):
            offers[vf.vf_id] = LeaveOffer(index, ticked)
    return offers


def leave_list(character: Character, left: list[str], kept: list[str]) -> list[str]:
    """The catalog ids leave_offers offers to take back."""
    return list(leave_offers(character, left, kept))


def opened_ability(name: str) -> Ability:
    """An Art or Ability an Opening gives, at 0, with its catalog
    category and xp table."""
    entry = access.ability_def(name)
    return Ability(
        name=name,
        category=entry.category if entry is not None else "General",
        xp=0,
        xp_table=access.ability_xp_table(name),
    )


def _check(
    label: str, ok: bool, detail: str, *, advice: bool = False, step: str = STEP
) -> Check:
    return judged(step, label, ok, detail, SOURCE, advice=advice)


@check("concept", CHARACTER_CHECKS)
def tradition_concept_checks(saga: Saga, record: Record) -> list[Check]:
    """A member has The Gift if the tradition needs it (none if it
    allows none), and the Virtues membership requires."""
    assert isinstance(record, Character)
    t = tradition(record)
    if t is None:
        return []
    found = []
    rule = t.training.gift
    if rule != "optional":
        found.append(
            _check(
                f"A {t.name} member has "
                + ("The Gift" if rule == "required" else "no Gift"),
                gifted(record) == (rule == "required"),
                "Gifted" if gifted(record) else "unGifted",
                step="concept",
            )
        )
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    missing = [by_id[v].name if v in by_id else v for v in missing_virtues(record)]
    found.append(
        _check(
            "The tradition's Virtues taken",
            not missing,
            ", ".join(missing) or "all taken",
            step="concept",
        )
    )
    return found


def _either(names: list[str]) -> str:
    *rest, last = names
    return f"{', '.join(rest)} or {last}" if rest else last


@check("virtues_flaws", CHARACTER_CHECKS)
def required_choice_checks(saga: Saga, record: Record) -> list[Check]:
    """A member of each tradition, magi included, holds one of every
    group it requires them to choose from."""
    assert isinstance(record, Character)
    names = catalog.load_virtue_flaw_catalog_by_id()
    found = []
    for t in access.traditions_of(record):
        for group in t.required_choices:
            held = [
                catalog.describe_virtue_flaw(vf, names)
                for vf in record.virtues_flaws
                if any(matches_listed(r, vf) for r in group)
            ]
            found.append(
                judged(
                    "virtues_flaws",
                    "Take one of "
                    + _either([catalog.describe_virtue_flaw(r, names) for r in group]),
                    bool(held),
                    ", ".join(held) or "none taken",
                    f"{t.name}: {t.source}",
                    todo=True,
                )
            )
    return found


def _budget_checks(character: Character) -> list[Check]:
    budget = xp_budget(character)
    if not budget:
        return []
    used = spent(character, STEP)
    found = [
        _check(
            f"Apprenticeship xp: {budget}",
            used <= budget,
            f"{used} spent" + (f", {used - budget} too many" if used > budget else ""),
        )
    ]
    if used < budget:
        found.append(
            _check(
                "Apprenticeship xp spent",
                False,
                f"{budget - used} unspent",
                advice=True,
            )
        )
    wrong = sorted(
        {x.target for x in entries(character, STEP) if not allowed(character, x.target)}
    )
    if wrong:
        found.append(
            _check(
                "Only the tradition's Arts and open Abilities", False, ", ".join(wrong)
            )
        )
    return found


@check(STEP, CHARACTER_CHECKS)
def training_checks(saga: Saga, record: Record) -> list[Check]:
    assert isinstance(record, Character)
    character = record
    t = tradition(character)
    if t is None:
        return []
    found = _budget_checks(character)
    if t.training.arts_xp and xp_budget(character):
        used = arts_spent(character)
        found.append(
            _check(
                f"At least {t.training.arts_xp} xp on the tradition's Arts",
                used >= t.training.arts_xp,
                f"{used}",
            )
        )
    if gifted(character):
        left = unopened(character)
        if t.training.opening:
            found.append(
                _check(
                    "The Opening's Arts and Abilities given",
                    not left,
                    ", ".join(left) or "all given",
                )
            )
        for name, least in t.training.minimums.items():
            level = learned_level(character, name)
            found.append(_check(f"{name} at least {least}", level >= least, f"{level}"))
    if t.training.art_cap:
        over = [
            f"{a.name} {a.level}"
            for a in character.abilities
            if a.name in t.abilities
            and a.xp_table == "art"
            and a.level > t.training.art_cap
        ]
        found.append(
            _check(
                f"No Art above {t.training.art_cap} at creation",
                not over,
                ", ".join(over) or "none above",
            )
        )
    return found
