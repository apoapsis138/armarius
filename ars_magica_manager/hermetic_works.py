"""A covenant's Hermetic Works chapter: the magic worked on the whole
covenant. Its Aegis of the Hearth comes first, with Edit Aegis to set it
by hand and Cast to cast it with Cast a Ritual; its Hermetic Projects
follow (hermetic_projects.py builds the tab).

The Aegis lasts a Year, until the fourth equinox or solstice after it is
cast (DE p. 304); those who take part in the casting are its natives
until it is cast again (DE p. 371; errata p. 32). Edit Aegis sets the
level, Penetration, the season and year it was cast (blank: it never
lapses, aegis.py) and who took part, for a covenant set up without
casting it; it writes no Diary line. Both need the right to change the
covenant (seat.may_change, ADR 0015).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from . import hermetic_projects, mobile_covenants, seat
from .commands import Command, Form, Refuse, SectionOps
from .form_spec import DialogField, ListEditor, pairs
from .forms import cast_ritual, travel
from .manors import manors_of
from .markup import escape
from .models import SEASONS, Covenant, Neighbour, Saga
from .neighbour_lists import KindBlock, KindTab, tab_ops
from .references import Fact
from .ritual_posts import MOST_PENETRATION
from .sections import AEGIS_SECTION
from .sheets import covenant as covenant_sheet

TITLE = "Hermetic Works"
AEGIS_TITLE = "Aegis of the Hearth"
EDIT_AEGIS = "Edit Aegis"
CAST = "Cast"
#: Edit Aegis's fields, by the covenant's own attribute names.
LEVEL, PENETRATION = "aegis_of_the_hearth", "aegis_penetration"
SEASON, YEAR, PARTICIPANTS = (
    "aegis_cast_season",
    "aegis_cast_year",
    "aegis_participant_ids",
)


def _refused(saga: Saga, covenant: Covenant, title: str) -> Refuse | None:
    """Why whoever sits here can't change `covenant`'s Aegis, or None."""
    if seat.may_change(saga, covenant):
        return None
    return Refuse(title, f"You may not change {escape(covenant.name)}'s Aegis.")


# -- the section ---------------------------------------------------------------


def aegis_facts(saga: Saga, holder: Neighbour) -> list[Fact]:
    """The section's facts; `holder` is the covenant as the tab adapts it
    (manors.manors_of)."""
    covenant = saga.covenant(holder.id)
    return covenant_sheet.aegis_facts(saga, covenant) if covenant is not None else []


# -- Edit Aegis ----------------------------------------------------------------


def _level_fields(covenant: Covenant) -> list[DialogField]:
    return [
        DialogField(
            LEVEL,
            "Level",
            "int",
            covenant.aegis_of_the_hearth,
            hint="0: no Aegis up, its date and who took part forgotten.",
        ),
        DialogField(PENETRATION, "Penetration", "int", covenant.aegis_penetration),
    ]


def _date_fields(covenant: Covenant) -> list[DialogField]:
    return [
        DialogField(
            SEASON,
            "Cast in",
            "select",
            covenant.aegis_cast_season,
            options=[("(not dated)", ""), *pairs(SEASONS)],
            hint="Blank, with no year: it never lapses. Dated, it lapses "
            "when the saga reaches that season a year on (DE p. 304).",
        ),
        DialogField(YEAR, "Year cast", "optint", covenant.aegis_cast_year),
    ]


def _participant_fields(saga: Saga, covenant: Covenant) -> list[DialogField]:
    name = travel.traveller_name(saga)
    return [
        DialogField(
            PARTICIPANTS,
            "Participants",
            "picker",
            list(covenant.aegis_participant_ids),
            display=lambda chosen: "; ".join(name(c) for c in chosen) or "(none)",
            items=ListEditor(
                name,
                travel.choose_traveller(
                    saga, "Participants", picker="aegis_set_participants"
                ),
                "Participants",
            ),
            hint="Who took part in the casting: its natives until it is cast "
            "again (DE p. 371).",
        )
    ]


def aegis_fields(saga: Saga, covenant: Covenant) -> list[DialogField]:
    """Edit Aegis: its level and Penetration, when it was cast, and who
    took part."""
    return [
        *_level_fields(covenant),
        *_date_fields(covenant),
        *_participant_fields(saga, covenant),
    ]


def aegis_problem(saga: Saga, covenant: Covenant, values: dict[str, Any]) -> str | None:
    """Why Edit Aegis's values can't be saved, or None: a Penetration no
    cast could reach (ritual_posts.MOST_PENETRATION), a date with only its
    season or its year (level 0 forgets it anyway), or a ship covenant away
    from a Port raising its Aegis (mobile_covenants)."""
    level, penetration = values.get(LEVEL) or 0, values.get(PENETRATION) or 0
    if level < 0 or penetration < 0:
        return "The level and Penetration can't be below 0."
    if penetration > MOST_PENETRATION:
        return f"Penetration can't be above {MOST_PENETRATION:,}."
    if level and bool(values.get(SEASON)) != (values.get(YEAR) is not None):
        return "Give both the season and the year it was cast, or neither."
    return mobile_covenants.aegis_problem(saga, covenant, values)


def apply_aegis(covenant: Covenant, values: dict[str, Any]) -> None:
    """Set the Aegis as given; at level 0 its Penetration, date and
    participants are forgotten, so a level typed later has no date and
    never lapses (aegis.py)."""
    for attribute, value in values.items():
        setattr(
            covenant, attribute, list(value) if attribute == PARTICIPANTS else value
        )
    if not covenant.aegis_of_the_hearth:
        covenant.aegis_penetration = 0
        covenant.aegis_cast_year, covenant.aegis_cast_season = None, ""
        covenant.aegis_participant_ids = []


def aegis_form(saga: Saga, covenant: Covenant) -> Command:
    """Edit Aegis, for whoever may change the covenant."""
    if refused := _refused(saga, covenant, EDIT_AEGIS):
        return refused
    return Form(
        EDIT_AEGIS,
        lambda: aegis_fields(saga, covenant),
        lambda values: apply_aegis(covenant, values),
        validate=lambda values: aegis_problem(saga, covenant, values),
        help_id=AEGIS_SECTION,
    )


def aegis_edit(saga: Saga, holder: Neighbour) -> Command:
    """The Aegis section's Edit Aegis."""
    covenant = saga.covenant(holder.id)
    if covenant is None:
        return Refuse(EDIT_AEGIS, "Only a covenant has an Aegis of the Hearth.")
    return aegis_form(saga, covenant)


# -- Cast ----------------------------------------------------------------------


def cast_aegis(saga: Saga, covenant: Covenant) -> Command:
    """Cast: Cast a Ritual with the Aegis of the Hearth chosen, on this
    covenant, its caster chosen in the form from the magi who know it or
    can reach a Casting Tablet of it (cast_ritual.aegis_casters), this
    covenant's first."""
    if refused := _refused(saga, covenant, cast_ritual.TITLE):
        return refused
    who = cast_ritual.aegis_casters(saga)
    if not who:
        return Refuse(
            cast_ritual.TITLE,
            "No magus here knows the Aegis of the Hearth or can reach a "
            "Casting Tablet of it.",
        )
    ours = [c for c in who if c.covenant_id == covenant.id]
    return cast_ritual.cast_form(saga, (ours or who)[0], aegis_on=covenant)


def cast_step(saga: Saga, holder: Neighbour) -> Command:
    """The Aegis section's Cast."""
    covenant = saga.covenant(holder.id)
    if covenant is None:
        return Refuse(cast_ritual.TITLE, "Only a covenant has an Aegis of the Hearth.")
    return cast_aegis(saga, covenant)


#: The Hermetic Works tab's first section.
AEGIS_BLOCK = KindBlock(
    AEGIS_SECTION,
    AEGIS_TITLE,
    edit=aegis_edit,
    edit_label=EDIT_AEGIS,
    facts=aegis_facts,
)


# -- the tab -------------------------------------------------------------------


def tab(saga: Saga, covenant: Covenant) -> KindTab:
    """The covenant's Hermetic Works tab: its Aegis of the Hearth first,
    then its Hermetic Projects tab's lists and sections
    (hermetic_projects.projects_tab)."""
    projects = hermetic_projects.projects_tab(saga, covenant)
    return replace(projects, title=TITLE, blocks=(AEGIS_BLOCK, *projects.blocks))


def covenant_ops(saga: Saga, covenant: Covenant) -> dict[str, SectionOps]:
    """The Hermetic Works tab's lists and sections' Edits, by section."""
    return tab_ops(saga, manors_of(covenant), tab(saga, covenant))
