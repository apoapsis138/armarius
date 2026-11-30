"""What the desktop Inspector shows while nothing on a page is chosen: a
short summary of the page's record, its name, a line under it and a few
facts, built from the same sheets the page and its card on the saga page
use.

Each kind of page gives its own summary to its Codex when it is built;
NOTHING, the hint alone, stands for a page that gives none, so the
Inspector never asks whether something is chosen.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import saga_overview as ov
from . import stores, viewing
from . import worksheet as ws
from .forms import advance
from .markup import escape
from .models import (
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
from .sheets import creature as crs
from .sheets import familiar as fs
from .sheets import region as region_sheet
from .sheets import saga_content as scs
from .sheets import tribunal as tribunal_sheet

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


#: A page that gives no summary of its own.
NOTHING = Summary("Inspector")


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
    """A covenant's page: its season, aura and how many people and
    laboratories it has; for the characters of no covenant, how many of
    each kind."""
    found = saga.covenant(covenant_id) if covenant_id else None
    if found is None:
        return Summary(
            "Unassigned",
            "Characters who belong to no covenant",
            tuple(
                Fact(title, str(len(people)))
                for title, people in ov.people_groups(saga, None, every=True)
            ),
        )
    card = ov.covenant_card(saga, found)
    return Summary(card.name, card.subtitle, card.facts)


def character(saga: Saga, character: Character) -> Summary:
    """A character's sheet: what they are (a magus's House), their age,
    covenant, and a magus's laboratory or anyone else's profession."""
    card = ov.person_card(saga, character)
    facts = []
    age = character_age(character.background.year_born, saga.current_year)
    if age is not None:
        facts.append(Fact("Age", str(age)))
    home = saga.covenant(character.covenant_id)
    facts.append(Fact("Covenant", viewing.name_of(home) if home else "None"))
    lab = saga.laboratory(character.assigned_lab_id)
    if character.type == "magus":
        facts.append(Fact("Laboratory", viewing.name_of(lab) if lab else ""))
    elif character.background.title_profession:
        facts.append(Fact("Profession", character.background.title_profession))
    return Summary(card.name, card.subtitle, tuple(facts))


def laboratory(saga: Saga, lab: Laboratory) -> Summary:
    """A laboratory: whose sanctum it is, its aura and its totals."""
    card = ov.lab_card(saga, lab)
    return Summary(card.name, card.subtitle, card.facts)


def familiar(saga: Saga, familiar: Familiar) -> Summary:
    """A familiar: whose it is, its Might and its Bond Powers."""
    card = fs.familiar_card(saga, familiar)
    return Summary(
        card.name,
        card.subtitle,
        (
            Fact("Magic Might", str(familiar.magic_might)),
            Fact("Bond Powers", str(len(familiar.bond_powers))),
        ),
    )


def tribunal(saga: Saga, tribunal: Tribunal) -> Summary:
    """A Tribunal: when and where it next meets, its members and cases."""
    return Summary(
        tribunal.name,
        f"Next meeting: {tribunal_sheet.next_meeting(tribunal)}",
        _picked(
            tribunal_sheet.facts(saga, tribunal),
            ("Meeting place", "Covenants", "Magi", "Cases", "Your votes"),
        ),
    )


def neighbour(saga: Saga, neighbour: Neighbour) -> Summary:
    """A neighbour, as its card on the saga page: what it is, and how it
    stands toward the home covenant."""
    facts = tuple(region_sheet.card_facts(saga, neighbour)) or _picked(
        region_sheet.neighbour_facts(saga, neighbour), ("Kind", "Realm", "Place")
    )
    return Summary(neighbour.name, region_sheet.card_subtitle(neighbour), facts)


def creature(saga: Saga, creature: Creature) -> Summary:
    """A creature, as its card in the Bestiary: its Might, Size and where
    it is found."""
    return Summary(
        creature.name,
        crs.subtitle(creature),
        _picked(crs.facts(saga, creature), ("Size", "Found at")),
    )


def store(saga: Saga, store: stores.Store) -> Summary:
    """The Armarium or the Custodia: how much it holds, and how much of
    it is held."""
    return Summary(store.title, store.subtitle, tuple(stores.card_facts(saga, store)))


def seasons(saga: Saga) -> Summary:
    """The Seasons page: the season it is, how many are recorded and
    planned, and where the results are kept when not here."""
    note = "" if saga.keep_season_records else f"[dim]{advance.records_note(saga)}[/]"
    readable = {c.id for c in viewing.shown(saga.characters)}
    return Summary(
        "Seasons",
        f"It is {saga.current_season} {saga.current_year}",
        (
            Fact("Recorded", str(len(saga.season_records))),
            Fact(
                "Planned ahead",
                str(sum(p.character_id in readable for p in saga.season_plans)),
            ),
        ),
        note,
    )


def saga_content(saga: Saga) -> Summary:
    """Saga Content: how many books are in play, and the rest of its
    header's facts."""
    return Summary(
        "Saga Content",
        f"What {saga.name}'s pickers offer",
        tuple(scs.header_facts(saga)),
    )


def worksheet(
    record: Character | Covenant | Laboratory, progress: ws.Progress
) -> Summary:
    """A Creation Worksheet: how many steps pass, and every check's
    tally (`progress`, as the page's header worked it out)."""
    return Summary(
        record.name or "(unnamed)",
        f"Creation Worksheet  ·  {ws.mode(record)}",
        (Fact("Steps", f"{progress.done} of {progress.checked} pass"),),
        escape(progress.tally),
    )
