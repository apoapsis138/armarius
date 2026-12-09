"""What the Bestiary and a creature's sheet show, worked out from the
saga's records for the desktop: the Bestiary's facts, and a
creature's facts, combat, powers and vis."""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence

from .. import (
    bestiary_book,
    bestiary_filter,
    connections,
    creatures,
    places,
    references,
)
from .. import possessions as pos
from ..grids import Grid
from ..markup import escape, plural
from ..models import REALMS, Character, Creature, Saga
from ..references import Fact
from ..rules import (
    creature_build,
    divine_build,
    faerie_build,
    infernal_build,
    jinn_build,
    magic_build,
    sites,
    spirit_build,
    transylvania,
    vis_kinds,
)
from . import character as cs

#: The Characteristics as a stat block abbreviates them, in its order.
CHARACTERISTICS: tuple[tuple[str, str], ...] = (
    ("Int", "intelligence"),
    ("Per", "perception"),
    ("Pre", "presence"),
    ("Com", "communication"),
    ("Str", "strength"),
    ("Sta", "stamina"),
    ("Dex", "dexterity"),
    ("Qik", "quickness"),
)


def _signed(value: int) -> str:
    return f"{value:+d}"


# -- the Bestiary --


def bestiary_facts(saga: Saga) -> list[Fact]:
    """How many creatures, and how many of each realm."""
    found = saga.creatures
    by_realm = [
        f"{sum(1 for c in found if c.realm == realm)} {realm}"
        for realm in REALMS
        if any(c.realm == realm for c in found)
    ]
    mundane = sum(1 for c in found if not c.realm)
    if mundane:
        by_realm.append(f"{mundane} mundane")
    placed = sum(1 for c in found if c.place_id)
    return [
        Fact("Creatures", str(len(found))),
        Fact("By realm", ", ".join(by_realm)),
        Fact("Found at a place", str(placed)),
    ]


def bestiary_groups(
    listed: Sequence[Creature], shown: Collection[str], narrowed: bool
) -> list[tuple[str, str, list[Creature]]]:
    """The Bestiary's realm headings in the book's order over the
    creatures `listed` (A-Z), each as (its heading, its title, the
    creatures `shown`, by id, under it): "Magic (36)", or "Magic (5 of
    36)" while the filters or the search narrow the list (`narrowed`). A
    heading with none shown is left out."""
    groups = []
    for group in bestiary_book.GROUPS:
        every = [c for c in listed if bestiary_filter.heading(c) == group]
        under = [c for c in every if c.id in shown]
        if not under:
            continue
        count = f"{len(under)} of {len(every)}" if narrowed else str(len(every))
        groups.append((group, f"{group} ({count})", under))
    return groups


# -- a creature --


def subtitle(creature: Creature) -> str:
    """The line under its name: its Might, and how many there are."""
    parts = [creatures.might_text(creature)]
    if creature.many:
        parts.append(creature.how_many or "Many of a kind")
    return "  ·  ".join(parts)


def facts(saga: Saga, creature: Creature) -> list[Fact]:
    c = creature
    pool = (
        [Fact("Might Pool", f"{c.might_pool} of {c.might}")]
        if creatures.has_might(c) and c.might_pool is not None
        else []
    )
    return [
        Fact("Might", creatures.might_text(c)),
        *pool,
        *magic_vis_facts(saga, c),
        *build_facts(c),
        *infernal_facts(c),
        *faerie_role_facts(c),
        *vampire_facts(saga, c),
        Fact("Size", _signed(c.size)),
        Fact("Season", c.season),
        *([Fact("Warping", str(c.warping_score))] if c.warping_score else []),
        *([Fact("Age", c.age)] if c.age else []),
        *([Fact("Confidence", confidence_text(c))] if confidence_text(c) else []),
        Fact("How many", c.how_many if c.many else "One"),
        Fact(
            "Found at",
            places.where_text(saga, c.place_id, c.place_level),
            references.refs(sites.place(saga, c.place_id)),
        ),
        Fact("Detail", c.detail),
        Fact("Source", c.source),
        *connections.rules_facts(saga, c),
        *connections.links_back(saga, c),
    ]


def magic_vis_facts(saga: Saga, creature: Creature) -> list[Fact]:
    """How fast a Magic Might creature regains Might resting in the Magic
    aura where it is found (RoP: Magic p. 30)."""
    c = creature
    place = sites.place(saga, c.place_id)
    if c.realm != "Magic" or c.might <= 0 or place is None:
        return []
    aura, realm = sites.aura_at(place, c.place_level)
    recovery = vis_kinds.recovery_text(aura, c.might) if realm == "Magic" else ""
    return [Fact("Might recovery", recovery)] if recovery else []


def build_facts(creature: Creature) -> list[Fact]:
    """A magic creature's Quality points, and what doesn't fit the
    creature rules."""
    found: list[Fact] = []
    budget = creature_build.quality_budget(creature)
    if budget is not None:
        over = f", {-budget.left} over" if budget.left < 0 else ""
        found.append(
            Fact(
                "Qualities",
                f"{budget.spent} of {budget.from_might + budget.from_inferiorities} "
                f"points (Might {budget.from_might} + Inferiorities "
                f"{budget.from_inferiorities}{over})",
            )
        )
    problems = creature_build.problems(creature)
    if problems:
        found.append(Fact("Check", " ".join(problems)))
    faerie = faerie_build.problems(creature)
    if faerie:
        found.append(Fact("Faerie design", " ".join(faerie)))
    infernal = infernal_build.problems(creature)
    if infernal:
        found.append(Fact("Infernal design", " ".join(infernal)))
    spirit = spirit_build.problems(creature)
    if spirit:
        found.append(Fact("Spirit design", " ".join(spirit)))
    jinni = jinn_build.problems(creature)
    if jinni:
        found.append(Fact("Jinni design", " ".join(jinni)))
    magic = magic_build.problems(creature)
    if magic:
        found.append(Fact("Magic design", " ".join(magic)))
    # Divine beings and angels (RoP: The Divine pp. 16-26).
    divine = divine_build.problems(creature)
    if divine:
        found.append(Fact("Divine design", " ".join(divine)))
    return found


def nature_facts(saga: Saga, creature: Creature) -> list[Fact]:
    """What the books' rules make of a creature of its kind (a demon's
    weakness, a magic being's Acclimation...): too long for the header's
    facts, so its Traits chapter's Nature section shows them."""
    kinds = [
        (
            "As a demon",
            infernal_build.notes(creature)
            if infernal_build.order_of(creature) is not None
            else [],
        ),
        ("As a spirit", spirit_build.notes(creature)),
        ("As a jinni", jinn_build.notes(creature)),
        ("Magic being", magic_build.notes(creature, familiar_of(saga, creature))),
        ("As an angel", divine_build.notes(creature)),
    ]
    return [Fact(label, "; ".join(notes) + ".") for label, notes in kinds if notes]


#: A Link note naming the creature a magus's familiar, and one saying
#: that bond is gone (whole words: "unfamiliar" and "unbroken" aren't).
_FAMILIAR = re.compile(r"\bfamiliar\b", re.IGNORECASE)
_BOND_GONE = re.compile(r"\b(former|broken)\b", re.IGNORECASE)


def familiar_of(saga: Saga, creature: Creature) -> str:
    """The name of the magus whose bound familiar `creature` is: one whose
    Link to it names it their familiar and not a former one (the bond
    broken), among those whoever is looking may read; "" for none."""
    for record, note in connections.readable_linking(saga, creature):
        if (
            isinstance(record, Character)
            and record.type == "magus"
            and _FAMILIAR.search(note)
            and not _BOND_GONE.search(note)
        ):
            return record.name
    return ""


def infernal_facts(creature: Creature) -> list[Fact]:
    """A demon's Order, Hierarchy and Weakness, those it has."""
    c = creature
    found = [
        ("Order", c.order),
        ("Hierarchy", "" if c.hierarchy is None else str(c.hierarchy)),
        ("Weakness", c.weakness),
    ]
    return [Fact(label, value) for label, value in found if value]


def faerie_role_facts(creature: Creature) -> list[Fact]:
    """A faerie's role and the story it wants (RoP: Faerie pp. 140-142),
    and a vampire's precautions, limitations and death (Against the Dark
    pp. 115-117)."""
    text = faerie_build.role_text(creature)
    found = [Fact("Role", text)] if text else []
    for label, value in (
        ("Stopped by (all of)", creature.vampire_precautions),
        ("Limitations", creature.vampire_limitations),
        ("Killed for good by", creature.vampire_death),
    ):
        if value:
            found.append(Fact(label, value))
    return found


def confidence_text(creature: Creature) -> str:
    """ "2 (5)", its Confidence Score and Points, or "" with none."""
    c = creature
    if c.confidence_score is None:
        return ""
    return f"{c.confidence_score} ({c.confidence_points})"


def fatigue_levels_text(creature: Creature) -> str:
    if not creature.tires:
        return "none: it never tires"
    return creature.fatigue_levels or "as a person's"


def combat_facts(creature: Creature) -> list[Fact]:
    encumbrance = (
        [Fact("Encumbrance", creature.encumbrance)] if creature.encumbrance else []
    )
    return [
        Fact("Soak", _signed(creature.soak)),
        Fact("Fatigue levels", fatigue_levels_text(creature)),
        *encumbrance,
    ]


def ability_table(creature: Creature) -> list[cs.AbilityRow]:
    return cs.abilities_table(creature.abilities, creature.virtues_flaws)


def attacks_grid(creature: Creature) -> Grid:
    rows = [
        [
            a.name or "(unnamed)",
            pos.signed(a.init),
            pos.signed(a.attack),
            pos.signed(a.defense),
            pos.signed(a.damage),
        ]
        for a in creature.attacks
    ]
    return Grid(
        ["Attack", "Init", "Atk", "Def", "Dam"],
        rows,
        list(range(len(rows))),
        "No attacks yet.",
    )


def wound_track(creature: Creature) -> list[cs.WoundBand]:
    return cs.damage_table(creature.wounds, creature.size)


def wounds_text(creature: Creature) -> str:
    """ "-1 (1-7), -3 (8-14), -5 (15-21), Incapacitated (22-28), Dead
    (29+)", its Wound Penalties as a stat block gives them."""
    if not creature.can_be_wounded:
        return "none: it cannot be wounded"
    parts = []
    for band in wound_track(creature):
        span = f"{band.low}+" if band.high is None else f"{band.low}-{band.high}"
        name = str(band.penalty) if band.penalty else band.name
        parts.append(f"{name} ({span})")
    return ", ".join(parts)


def fatigue_track(creature: Creature) -> list[tuple[str, int, bool]]:
    return cs.fatigue_levels(creature.fatigue_level, creature.virtues_flaws)


def power_rtd(reach: str, duration: str, target: str) -> str:
    """ "R: Per, D: Sun, T: Ind", leaving out what isn't entered."""
    parts = [
        f"{key}: {value}"
        for key, value in (("R", reach), ("D", duration), ("T", target))
        if value
    ]
    return ", ".join(parts)


def powers_grid(creature: Creature) -> Grid:
    """Its powers: what each costs, its Init and Form, and its
    Penetration (worked out)."""
    rows = [
        [
            p.name or "(unnamed)",
            f"{p.might_cost} pts",
            _signed(p.init),
            p.form,
            power_rtd(p.range, p.duration, p.target),
            str(creatures.penetration(creature, p)),
        ]
        for p in creature.powers
    ]
    return Grid(
        ["Power", "Cost", "Init", "Form", "Range, Duration, Target", "Pen"],
        rows,
        list(range(len(rows))),
        "No powers yet.",
        caps=[26, 7, 4, 9, 30, 0],
    )


def power_text(creature: Creature, index: int) -> str:
    """One power as markup for a details panel: its line, then what it
    does."""
    if not 0 <= index < len(creature.powers):
        return ""
    p = creature.powers[index]
    figures = [plural(p.might_cost, "point"), f"Init {_signed(p.init)}"]
    if p.form:
        figures.append(p.form)
    figures.append(f"Penetration {creatures.penetration(creature, p)}")
    lines = [f"[b]{escape(p.name)}[/], {escape(', '.join(figures))}"]
    rtd = power_rtd(p.range, p.duration, p.target)
    if rtd:
        lines.append(escape(rtd))
    if p.description:
        lines.append(escape(p.description))
    if p.level is not None:
        lines.append(f"[$label]Level {p.level} effect.[/]")
    return "\n".join(lines)


def vampire_facts(saga: Saga, creature: Creature) -> list[Fact]:
    """A Transylvanian vampire's design, what the book says of it, and a
    kukudhi's figures as a player character (Against the Dark pp.
    114-121)."""
    found: list[Fact] = []
    problems = transylvania.problems(creature)
    if problems:
        found.append(Fact("Vampire design", " ".join(problems)))
    notes = transylvania.notes(creature)
    if notes:
        found.append(Fact("As a vampire", "; ".join(notes) + "."))
    player = transylvania.player_notes(saga, creature)
    if player:
        found.append(Fact("As a player character", "; ".join(player) + "."))
    return found
