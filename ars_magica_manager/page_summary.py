"""What the desktop Inspector shows while nothing on a page is chosen: a
short summary of the page's record, its name, a line under it and a few
facts, built from the same sheets the page and its card on the saga page
use.

One builder per kind of page, each giving its Codex the summary when the
page is built (a Codex can't be built without one). It stays until
something on the page is chosen, and comes back only when the page is
drawn again. A page whose header gives the record's line and facts (a
character's, familiar's, creature's, laboratory's, covenant's or
Tribunal's, the Creation Worksheet and Saga Content) keeps the record's
name but shows only the facts its header lacks, with no line under the
name.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import saga_overview as ov
from . import stores, viewing
from . import worksheet as ws
from .forms import advance
from .markup import PROBLEM_GLYPH, escape
from .models import (
    FULL,
    LINE,
    Character,
    Covenant,
    Creature,
    Familiar,
    Laboratory,
    Neighbour,
    Saga,
    Tribunal,
    character_age,
)
from .references import Fact
from .sheets import covenant as cvs
from .sheets import region as region_sheet
from .sheets import saga_content as scs

#: Under every summary: what the Inspector is for.
HINT = "Choose anything on the page to see it here."


@dataclass(frozen=True)
class Summary:
    """A record as the idle Inspector shows it: `facts` a line each, then
    `note` (app markup), then the hint."""

    title: str
    subtitle: str = ""
    facts: tuple[Fact, ...] = ()
    note: str = ""

    def markup(self) -> str:
        """The lines, as whoever is looking may read them: a record they
        don't know of is never named."""
        lines = [
            f"[$label]{escape(f.label)}:[/] {escape(f.value) if f.value else '—'}"
            for f in viewing.facts(self.facts)
        ]
        if self.note:
            lines.append(self.note)
        if lines:
            lines.append("")  # the hint set apart from the record's lines
        lines.append(f"[dim]{HINT}[/]")
        return "\n".join(lines)


def _picked(facts: list[Fact], labels: tuple[str, ...]) -> tuple[Fact, ...]:
    return tuple(f for f in facts if f.label in labels)


def saga(saga: Saga) -> Summary:
    """The saga page: its storyguide and season, and how many covenants
    and characters whoever is looking may read."""
    card = ov.saga_card(saga)
    return Summary(
        saga.name,
        card.subtitle,
        (
            Fact("Covenants", str(len(viewing.shown(saga.covenants)))),
            Fact("Characters", str(len(viewing.shown(saga.characters)))),
        ),
    )


def covenant(saga: Saga, covenant_id: str | None) -> Summary:
    """A covenant's page: only what its header lacks (its facts, and its
    aura seal but on a covenant told in a line): how many people and
    laboratories it has. For the characters of no covenant, how many of
    each kind."""
    found = saga.covenant(covenant_id) if covenant_id else None
    if found is None:
        return Summary(
            "Unassigned",
            facts=tuple(
                Fact(title, str(len(people)))
                for title, people in ov.people_groups(saga, None, every=True)
            ),
        )
    card = ov.covenant_card(saga, found)
    header = (
        cvs.charter_facts(saga, found)
        if found.detail == FULL
        else cvs.sketch_facts(saga, found)
    )
    shown = {f.label for f in header}
    if found.detail != LINE:
        shown.add(ov.AURA)  # its aura seal
    return Summary(
        card.name, facts=tuple(f for f in card.facts if f.label not in shown)
    )


def character(saga: Saga, character: Character, portrait_problem: str = "") -> Summary:
    """A character's sheet: only what its header lacks (which gives their
    House and covenant just above): their age, and a magus's laboratory
    or anyone else's profession; then why their portrait can't be drawn
    (`portrait_problem`, plain text, portraits.cant_draw), if it can't,
    led by ✘ (only the mark in the error colour, as agreed for the sheet)."""
    age = character_age(character.background.year_born, saga.current_year)
    # Always a line, a dash when unknown: a summary is never the hint alone.
    facts = [Fact("Age", "" if age is None else str(age))]
    lab = saga.laboratory(character.assigned_lab_id)
    if character.type == "magus":
        facts.append(Fact("Laboratory", viewing.name_of(lab) if lab else ""))
    elif character.background.title_profession:
        facts.append(Fact("Profession", character.background.title_profession))
    note = (
        f"[$text-error]{PROBLEM_GLYPH}[/] {escape(portrait_problem)}"
        if portrait_problem
        else ""
    )
    return Summary(character.name or "(unnamed)", facts=tuple(facts), note=note)


def laboratory(saga: Saga, lab: Laboratory) -> Summary:
    """A laboratory: only what its header lacks (which gives whose
    sanctum it is, its aura and its Characteristics): how many Virtues and
    Flaws, Specializations and Equipment & Stores entries it has."""
    return Summary(
        lab.name or "(unnamed)",
        facts=(
            Fact("Virtues & Flaws", str(len(lab.virtues_flaws))),
            Fact("Specializations", str(len(lab.specialties))),
            Fact("Equipment & Stores", str(len(lab.inventory_items))),
        ),
    )


def familiar(familiar: Familiar) -> Summary:
    """A familiar: only what its header lacks (which gives whose it is,
    its Might and its Size): how many Bond Powers and Abilities it has."""
    return Summary(
        familiar.name or "(unnamed)",
        facts=(
            Fact("Bond Powers", str(len(familiar.bond_powers))),
            Fact("Abilities", str(len(familiar.abilities))),
        ),
    )


def tribunal(saga: Saga, tribunal: Tribunal) -> Summary:
    """A Tribunal: only what its header lacks (which gives when and where
    it next meets, its members and cases): how many rulings its
    Peripheral Code holds and how many entries its Diary."""
    return Summary(
        tribunal.name,
        facts=(
            Fact("Rulings", str(len(tribunal.rulings))),
            Fact("Diary entries", str(len(tribunal.diary))),
        ),
    )


def neighbour(saga: Saga, neighbour: Neighbour) -> Summary:
    """A neighbour, as its card on the saga page: what it is, and how it
    stands toward the home covenant."""
    facts = tuple(region_sheet.card_facts(saga, neighbour)) or _picked(
        region_sheet.neighbour_facts(saga, neighbour), ("Kind", "Realm", "Place")
    )
    return Summary(neighbour.name, region_sheet.card_subtitle(neighbour), facts)


def creature(creature: Creature) -> Summary:
    """A creature: only what its header lacks (which gives its Might,
    Size, where it is found and the rest of its facts): how many powers,
    Abilities and attacks it has."""
    return Summary(
        creature.name or "(unnamed)",
        facts=(
            Fact("Powers", str(len(creature.powers))),
            Fact("Abilities", str(len(creature.abilities))),
            Fact("Attacks", str(len(creature.attacks))),
        ),
    )


def store(saga: Saga, store: stores.Store) -> Summary:
    """The Armarium or the Custodia: how much it holds, and how much of
    it is held."""
    return Summary(store.title, store.subtitle, tuple(stores.card_facts(saga, store)))


def seasons(saga: Saga) -> Summary:
    """The Seasons page: the season it is, how many are recorded and
    planned (of what whoever is looking may read), and where the results
    are kept when not here."""
    note = "" if saga.keep_season_records else f"[dim]{advance.records_note(saga)}[/]"
    readable = {c.id for c in viewing.shown(saga.characters)}
    return Summary(
        "Seasons",
        f"It is {saga.current_season} {saga.current_year}",
        (
            Fact("Recorded", str(len(viewing.season_records(saga)))),
            Fact(
                "Planned ahead",
                str(sum(p.character_id in readable for p in saga.season_plans)),
            ),
        ),
        note,
    )


def saga_content(saga: Saga) -> Summary:
    """Saga Content: only what its header lacks (which counts the books
    in play, House Rules, spells and hidden entries): how many traditions
    are offered, and how many players the saga has."""
    groups = scs.tradition_groups(saga)
    offered = sum(row.on and g.in_play for g in groups for row in g.rows)
    every = sum(len(g.rows) for g in groups)
    return Summary(
        "Saga Content",
        facts=(
            Fact("Traditions offered", f"{offered} of {every}"),
            Fact("Players", str(len(saga.players))),
        ),
    )


def book_sheet(saga: Saga, book: str, title: str) -> Summary:
    return Summary(title, book, note=scs.book_text(saga, book))


def worksheet(saga: Saga, record: Character | Covenant | Laboratory) -> Summary:
    """A Creation Worksheet: only what its header lacks (which gives its
    mode, how many steps are done and every check's tally): the step to
    work on next (ws.next_step), or once none is left Move to In Play
    (none, for a record already In Play)."""
    step = ws.next_step(saga, record)
    if step is not None:
        next_step = step.title
    elif record.in_creation:
        next_step = "Move to In Play"
    else:
        next_step = "None: every check passes"
    return Summary(record.name or "(unnamed)", facts=(Fact("Next step", next_step),))
