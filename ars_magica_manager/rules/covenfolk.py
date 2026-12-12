"""A covenant's inhabitants as the rules count them: each list's entries
(the characters whose sheets place them there, then the ones entered),
the Points of Inhabitants they come to, and the Servants and Teamsters
the covenant needs at the least. The Inhabitants tab, its forms and its
text are inhabitants.py's."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from ..models import (
    COMPANION_TYPES,
    Arrival,
    Character,
    Covenant,
    Inhabitant,
    Saga,
)
from ..models.common import CharacterType, value_for, value_of
from ..models.holdings import CovenantRole, GiftChoice, InhabitantKind
from . import derived, effects, living, medicine, scores
from .menagerie import covenant_upkeep, points_by_size
from .rounding import round_away_from_zero, round_up

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Six: Covenants, Points for Inhabitants of a "
    "Typical Covenant, pp. 190-191; Magic, p. 195. Covenants, The Finances of "
    "Semita Errabunda, p. 68"
)


#: Minimum servants: SERVANTS_PER_TEN for every 10 inhabitant points or part
#: of 10 (2 x ceil(points / 10): 25 points -> 6); minimum teamsters: one per
#: 10 or part of 10 of those points plus the servants needed, less
#: TEAMSTER_POINTS_PER_LABORER per laborer (teamster_working). Fractions
#: round up (covenant finances).
SERVANTS_PER_TEN = 2


TEAMSTER_POINTS_PER_LABORER = 2


#: Kinds whose characters are listed automatically from their sheets.
AUTO_KINDS: tuple[CharacterType, ...] = ("magus", "companion")


#: Points of one person by kind: (Spring/Winter covenant, Summer/Autumn
#: covenant). The animals count by Size instead (ANIMAL_POINT_KINDS).
INHABITANT_POINTS: dict[InhabitantKind, tuple[int, int]] = {
    "magus": (5, 10),
    "companion": (3, 5),
    "specialist": (2, 3),
    "craftsperson": (2, 3),
    "turb": (1, 2),
    "inhabitant": (1, 2),
}

#: The lists of animals, which count by Size and diet in every season: a
#: Size +3 horse 1 point, halved for each Size smaller, doubled for each
#: larger, a carnivore double, all the covenant's animals added before
#: rounding up (rules.menagerie.points_by_size). The book gives this for a
#: menagerie's beasts; the DE's table (p. 190) counts a horse at 1 and is
#: silent on other animals, so the app uses it for every animal.
ANIMAL_POINT_KINDS: tuple[InhabitantKind, ...] = ("horse", "hound", "livestock")
ANIMALS_SOURCE = "Hermetic Projects, p. 123; Errata (Ars Magica 5th Edition), p. 82"

#: Each list's usual animal: (Size, carnivore). A hound is the Running Dog
#: (Lords of Men p. 50); livestock has no usual Size, so its form asks.
ANIMAL_DEFAULTS: dict[InhabitantKind, tuple[int | None, bool]] = {
    "horse": (3, False),
    "hound": (-2, True),
    "livestock": (None, False),
}


#: Other People (the one Inhabitants-summary figure with no list behind it)
#: scores the same as the "inhabitant" kind (Other Covenfolk) -- 1/2 points.
OTHER_COVENFOLK_POINTS: tuple[int, int] = (1, 2)


#: "Gentle Gift"/"The Gift"/"Blatant Gift" display text -> Loyalty's Gift
#: modifier to Base Loyalty. A magus with "No Gift" (a deliberate choice, not
#: the default) scores the same as Gentle Gift: no social penalty.
GIFT_LOYALTY_MODIFIERS: dict[str, int] = {
    "Gentle Gift": 0,
    "The Gift": -30,
    "Blatant Gift": -105,
    "No Gift": 0,
}


#: A Gift modifier -> its display text (No Gift is only ever chosen by hand).
_GIFT_BY_MODIFIER: dict[int, str] = {
    0: "Gentle Gift",
    -30: "The Gift",
    -105: "Blatant Gift",
}


#: GIFT_CHOICES (models/holdings.py) -> the display text above.
_GIFT_DISPLAY: dict[GiftChoice, str] = {
    "Gentle": "Gentle Gift",
    "Normal": "The Gift",
    "Blatant": "Blatant Gift",
    "None": "No Gift",
}


#: A Covenant Role's Loyalty bonus is Presence plus the role's Ability,
#: once for each task it covers: an Autocrat does a Steward's and a
#: Chamberlain's job and adds the points of both roles (DE p. 186;
#: Covenants p. 37), so Presence counts twice. Covenants' example (a turb
#: captain 6, an autocrat 12) doesn't settle whether Presence counts once
#: or twice; this is the app's reading of "add loyalty points for both
#: roles".
ROLE_ABILITY_MAP: dict[CovenantRole, tuple[str, ...]] = {
    "Turb Captain": ("Leadership",),
    "Steward": ("Profession: Steward",),
    "Chamberlain": ("Profession: Chamberlain",),
    "Autocrat": ("Profession: Chamberlain", "Profession: Steward"),
}
#: The three tasks a covenant may hand to specialists, and which each role
#: covers: at most one specialist counts for each task (DE p. 186).
ROLE_TASKS: dict[CovenantRole, frozenset[str]] = {
    "Turb Captain": frozenset({"Turb Captain"}),
    "Steward": frozenset({"Steward"}),
    "Chamberlain": frozenset({"Chamberlain"}),
    "Autocrat": frozenset({"Steward", "Chamberlain"}),
}
ROLES_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Six: Covenants, Modifying Loyalty Due "
    "to Covenant Situation, p. 186; Covenants, p. 37"
)


@dataclass
class InhabitantEntry:
    """One row of a list, whatever it was built from.

    `auto` entries are characters (magi/companions) listed straight from their
    sheets: name, year born and house are read live from the character, and
    `record` -- if the user has edited it -- only holds the covenant-side extras.
    Every other entry is its own `record`.
    """

    kind: str
    record: Inhabitant | None
    character: Character | None = None
    auto: bool = False

    def _own(self, attribute: str, default: Any):
        return getattr(self.record, attribute) if self.record is not None else default

    @property
    def name(self) -> str:
        if self.auto and self.character is not None:
            return self.character.name
        return self._own("name", "")

    @property
    def arrivals(self) -> list[Arrival]:
        return self._own("arrivals", [])

    @property
    def year_born(self) -> int | None:
        if self.auto and self.character is not None:
            return self.character.background.year_born
        return self._own("year_born", None)

    @property
    def house_id(self) -> str | None:
        if self.auto and self.character is not None:
            return self.character.hermetic.house
        return self._own("house", None)

    @property
    def gift(self) -> str:
        """Display text ("Gentle Gift"/"The Gift"/"Blatant Gift"/"No Gift"):
        "" if not applicable (not a magus), or if this is a manual entry with
        no choice made yet -- base_loyalty() then assumes the magus default,
        The Gift. A sheet-linked magus's Gift is read from their Virtues."""
        if self.kind != "magus":
            return ""
        if self.character is not None:
            # The ordinary Gift, changed by Virtues and Flaws that carry a
            # gift_loyalty effect (Gentle Gift, Blatant Gift).
            modifier = GIFT_LOYALTY_MODIFIERS["The Gift"] + int(
                effects.amount_total(
                    effects.collect(
                        [scores.character_source(self.character.virtues_flaws)],
                        "gift_loyalty",
                    )
                )
            )
            return _GIFT_BY_MODIFIER.get(modifier, "The Gift")
        return _GIFT_DISPLAY.get(self._own("gift", ""), "")

    @property
    def quantity(self) -> int:
        return 1 if self.auto else self._own("quantity", 1)

    @property
    def responsibility(self) -> str:
        return self._own("responsibility", "")

    @property
    def role(self) -> str:
        return self._own("role", "")

    @property
    def on_council(self) -> bool:
        return self._own("on_council", False)

    @property
    def skill_from_ability(self) -> int | None:
        """The Level of the linked Ability on the character's sheet, or None when
        the score isn't tied to one (no sheet, no Ability chosen, or the sheet
        no longer has it)."""
        if self.character is None or not self.linked_ability:
            return None
        ability = next(
            (a for a in self.character.abilities if a.name == self.linked_ability),
            None,
        )
        return ability.level if ability is not None else None

    @property
    def skill_value(self) -> int:
        """A Craftsperson's score: the linked Ability's Level when tied to a
        sheet, otherwise the number typed in."""
        from_ability = self.skill_from_ability
        return from_ability if from_ability is not None else self._own("skill_value", 0)

    @property
    def field_of_work(self) -> str:
        return self._own("field_of_work", "None")

    @property
    def rare(self) -> bool:
        return self._own("rare", False)

    @property
    def linked_ability(self) -> str:
        return self._own("linked_ability", "")

    @property
    def role_presence(self) -> int:
        """The Presence behind a Specialist role's Loyalty bonus: the linked
        character's Characteristic when tied to a sheet, else the number
        typed in."""
        if self.character is not None:
            return self.character.characteristics.presence
        return self._own("presence", 0)

    @property
    def role_ability_total(self) -> int:
        """The Ability portion of a Specialist role's Loyalty bonus: the
        level(s) of ROLE_ABILITY_MAP's ability/abilities on the linked
        character (summed, for Autocrat's two), else the number typed in."""
        names = value_for(ROLE_ABILITY_MAP, self.role, ())
        if not names:
            return 0
        if self.character is not None:
            levels = {a.name: a.level for a in self.character.abilities}
            return sum(levels.get(name, 0) for name in names)
        return self._own("skill_value", 0)

    @property
    def role_presence_total(self) -> int:
        """Presence once for each task the role covers (twice for an
        Autocrat)."""
        return self.role_presence * len(value_for(ROLE_TASKS, self.role, ()))

    @property
    def role_bonus(self) -> int | None:
        """The covenant Role's Loyalty bonus (Presence + Ability for each
        task it covers), or None when the role isn't one of the four the
        book gives a bonus for."""
        if self.role not in ROLE_ABILITY_MAP:
            return None
        return self.role_presence_total + self.role_ability_total

    @property
    def description(self) -> str:
        return self._own("description", "")

    @property
    def size(self) -> int:
        """An animal's Size: an animal grog's from its sheet, else the
        entry's, else its kind's usual (0 for livestock with none)."""
        if self.character is not None:
            return int(derived.size(self.character).total)
        stored = self._own("size", None)
        if stored is not None:
            return stored
        return value_for(ANIMAL_DEFAULTS, self.kind, (None, False))[0] or 0

    @property
    def carnivore(self) -> bool:
        """Whether the animals eat meat: an animal grog's kind decides (a
        hound does, a horse doesn't), else the entry, else its kind's
        usual."""
        usual = value_for(ANIMAL_DEFAULTS, self.kind, (None, False))[1]
        if self.character is not None:
            return usual
        stored = self._own("carnivore", None)
        return usual if stored is None else stored

    @property
    def animal_points(self) -> Fraction:
        """The row's share of the animals' Points of Inhabitants, before
        the covenant's total is rounded up."""
        return points_by_size(self.size, self.carnivore) * self.quantity

    @property
    def linked(self) -> bool:
        """Tied to a character sheet (auto-listed, or a grog assigned here)."""
        return self.character is not None


def character_kind(character: Character) -> str:
    """The Inhabitants list a character's sheet puts it on: its type, with a
    Mythic Companion listed among the Companions."""
    return "companion" if character.type in COMPANION_TYPES else character.type


def entries_for_kind(
    saga: Saga, covenant: Covenant, kind: str
) -> list[InhabitantEntry]:
    """The rows of `kind`'s list, in display order: characters listed from their
    sheets first (Magi/Companions), then stored entries in the order added."""
    entries: list[InhabitantEntry] = []
    if kind in AUTO_KINDS:
        for character in saga.characters:
            if (
                character_kind(character) == kind
                and character.covenant_id == covenant.id
            ):
                record = next(
                    (
                        r
                        for r in covenant.inhabitants
                        if r.kind == kind and r.character_id == character.id
                    ),
                    None,
                )
                if record is not None and record.departed:
                    continue  # still in the covenant on the sheet, not counted here
                entries.append(InhabitantEntry(kind, record, character, auto=True))
    for record in covenant.inhabitants:
        if record.kind != kind:
            continue
        if kind in AUTO_KINDS and record.character_id is not None:
            continue  # an override of an auto-listed character; shown above
        entries.append(
            InhabitantEntry(kind, record, saga.character(record.character_id))
        )
    return entries


def headcount(entries: list[InhabitantEntry]) -> int:
    """How many people or animals a list stands for: quantities added up, so
    "Servants x2" counts as two, not one."""
    return sum(entry.quantity for entry in entries)


def _season_column(pair: tuple[int, int], covenant: Covenant) -> int:
    return pair[1] if covenant.covenant_season in ("Summer", "Autumn") else pair[0]


def kind_points(kind: str, covenant: Covenant) -> int:
    """The Points of Inhabitants one entry of `kind` counts for here."""
    return _season_column(value_of(INHABITANT_POINTS, kind), covenant)


def inhabitant_points(
    saga: Saga, covenant: Covenant, *, exclude_roles: tuple[str, ...] = ()
) -> int:
    """Points of Inhabitants: each list's headcount times its kind's points
    (the covenant's Covenant Season picks the column), plus Other People
    counted by number. `exclude_roles` leaves out Other Covenfolk entries
    (the "inhabitant" kind) whose Covenant Role matches -- used by the
    minimum Servants/Teamsters formulas below, which each exclude
    themselves."""
    total = 0
    for kind, pair in INHABITANT_POINTS.items():
        entries = entries_for_kind(saga, covenant, kind)
        if kind == "inhabitant" and exclude_roles:
            entries = [e for e in entries if e.role not in exclude_roles]
        total += headcount(entries) * _season_column(pair, covenant)
    total += animal_points(saga, covenant)
    total += covenant.population.other_people * covenfolk_points_each(covenant)
    if not exclude_roles:
        total += regimen_points(saga, covenant)
    # A Menagerie's beasts cost points as horses do (Hermetic Projects p. 123).
    total += covenant_upkeep(covenant)
    return total


def animal_points(saga: Saga, covenant: Covenant) -> int:
    """The Points of Inhabitants of the covenant's Horses, Hounds and
    Livestock: each row's share added, the total rounded up (twelve wolves
    cost 3), the same in every season."""
    total = sum(
        (
            entry.animal_points
            for kind in ANIMAL_POINT_KINDS
            for entry in entries_for_kind(saga, covenant, kind)
        ),
        Fraction(0),
    )
    # Halvings and doublings of 1 are exact as a float.
    return round_up(float(total))


def regimen_points(saga: Saga, covenant: Covenant) -> int:
    """The Inhabitant points regimens add (Art & Academe p. 58): the points
    of the characters under one regimen, by where their Living Conditions
    start, multiplied for each step it raises them (to +1 x1.5, to +2 x2,
    to +3 or more x2.5, fractions rounded up), less what they cost
    without it. None while the covenant spends Emergency Savings, when no
    regimen can be kept."""
    if covenant.economics.emergency_savings > 0:
        return 0
    groups: dict[tuple[str, int, int], int] = {}
    for kind, pair in INHABITANT_POINTS.items():
        for entry in entries_for_kind(saga, covenant, kind):
            character = entry.character
            if character is None or not character.aging.regimen:
                continue
            physician = saga.character(character.aging.regimen_by)
            if physician is None:
                continue
            level = medicine.regimen_level(
                medicine.medicine(physician), character.aging.regimen
            )
            if not level:
                continue
            start = living.living_conditions(saga, character) - medicine.regimen_bonus(
                saga, character
            )
            key = (physician.id, start, level)
            points = entry.quantity * _season_column(pair, covenant)
            groups[key] = groups.get(key, 0) + points
    extra = 0
    for (_, start, level), points in groups.items():
        cost = points
        for step in range(start + 1, start + level + 1):
            cost = round_up(cost * medicine.regimen_multiplier(step))
        extra += cost - points
    return extra


def other_covenfolk_count(saga: Saga, covenant: Covenant, role: str) -> int:
    """Total quantity of Other Covenfolk (the "inhabitant" kind) entries with
    this Covenant Role (one of OTHER_COVENFOLK_ROLES) -- what the Inhabitants
    summary's Teamsters/Servants/Laborers counts are read from."""
    return sum(
        e.quantity
        for e in entries_for_kind(saga, covenant, "inhabitant")
        if e.role == role
    )


def covenfolk_points_each(covenant: Covenant) -> int:
    """The points one of the Other Covenfolk (a servant, say) counts in
    the covenant's season: 1, or 2 in Summer and Autumn (DE p. 190)."""
    return _season_column(OTHER_COVENFOLK_POINTS, covenant)


@dataclass(frozen=True)
class TeamsterWorking:
    """The parts of the teamsters' total (DE pp. 190-191): everyone's points
    but the Laborers', Servants' and Teamsters', plus the points of the
    servants needed, less the laborers' share."""

    others: int
    servants_needed: int
    servant_points: int
    laborer_points: int

    @property
    def total(self) -> int:
        return self.others + self.servant_points - self.laborer_points


def minimum_servants(saga: Saga, covenant: Covenant) -> int:
    """2 Servants for every 10 points of inhabitants or part of 10,
    excluding Servants, Laborers and Teamsters themselves, less the Magic
    Servants: devices that do a servant's work (DE p. 195; Covenants
    p. 68, where magic items take the place of 4 of 20 servants)."""
    points = inhabitant_points(
        saga, covenant, exclude_roles=("Servant", "Laborer", "Teamster")
    )
    needed = SERVANTS_PER_TEN * round_away_from_zero(points / 10)
    return max(needed - covenant.population.magic_servants, 0)


def teamster_working(saga: Saga, covenant: Covenant) -> TeamsterWorking:
    """DE pp. 190-191: the points of everyone but Laborers, Servants and
    Teamsters, plus the points of the Servants needed (those
    `minimum_servants` asks for, so none hired yet still count and any
    beyond them don't; after the Magic Servants, as in Covenants p. 68),
    less twice the number of Laborers."""
    needed = minimum_servants(saga, covenant)
    return TeamsterWorking(
        others=inhabitant_points(
            saga, covenant, exclude_roles=("Servant", "Laborer", "Teamster")
        ),
        servants_needed=needed,
        servant_points=needed * covenfolk_points_each(covenant),
        laborer_points=TEAMSTER_POINTS_PER_LABORER
        * other_covenfolk_count(saga, covenant, "Laborer"),
    )


def minimum_teamsters(saga: Saga, covenant: Covenant) -> int:
    """1 Teamster for every 10 points or part of 10 of `teamster_working`'s
    total (at least 0), less the Magic Teamsters (DE pp. 190-191, 195)."""
    points = teamster_working(saga, covenant).total
    needed = round_away_from_zero(max(points, 0) / 10)
    return max(needed - covenant.population.magic_teamsters, 0)
