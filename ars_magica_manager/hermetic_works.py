"""A covenant's Hermetic Works chapter: the magic worked on the whole
covenant. Its Aegis of the Hearth comes first, with Edit Aegis to set it
by hand and Cast to cast it with Cast a Ritual; then those invited into
it, with Invite and Revoke; its Hermetic Projects follow
(hermetic_projects.py builds the tab).

A participating magus (one who took part, with The Gift opened to the
Arts: aegis.participating_magi) may give anyone a token of the Aegis,
making them a native, and any participating magus may revoke it by name;
each writes a Diary line. Casting it again, losing it or setting it to
level 0 ends every invitation (DE p. 371).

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

from . import (
    aegis,
    aegis_invites,
    at_table,
    hermetic_projects,
    mobile_covenants,
    seat,
    viewing,
)
from .commands import Command, Confirm, Form, Refuse, SectionOps, notes
from .form_spec import DialogField, ListEditor, pairs
from .forms import cast_ritual, participants, travel
from .grids import Grid
from .manors import manors_of
from .markup import escape
from .models import (
    SEASONS,
    AegisInvitation,
    Character,
    Covenant,
    Neighbour,
    Saga,
)
from .neighbour_lists import KindBlock, KindList, KindTab, tab_ops
from .references import Fact
from .ritual_posts import MOST_PENETRATION
from .rules.spell_levels import RITUAL_MINIMUM
from .sections import AEGIS_SECTION, INVITED_SECTION
from .sheets import covenant as covenant_sheet

TITLE = "Hermetic Works"
AEGIS_TITLE = "Aegis of the Hearth"
INVITED_TITLE = "Invited"
EDIT_AEGIS = "Edit Aegis"
CAST = "Cast"
INVITE, REVOKE = "Invite", "Revoke"
#: Edit Aegis's fields, by the covenant's own attribute names, but for
#: the invited (INVITED_IDS: their ids, each keeping who gave its token).
LEVEL, PENETRATION = "aegis_of_the_hearth", "aegis_penetration"
SEASON, YEAR, PARTICIPANTS = (
    "aegis_cast_season",
    "aegis_cast_year",
    "aegis_participant_ids",
)
INVITED_IDS = "aegis_invited_ids"
#: Invite's fields: who is invited, and who gives them the token.
INVITED, GIVER = "invited", "giver"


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
            hint="0: no Aegis up, its Penetration, date, who took part and "
            "who was invited forgotten.",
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
            items=participants.participant_list(
                saga,
                "Participants",
                picker="aegis_set_participants",
                covenant_of=lambda _values: covenant.id,
            ),
            hint="Who took part in the casting: its natives until it is cast "
            "again (DE p. 371).",
        ),
        DialogField(
            INVITED_IDS,
            "Invited",
            "picker",
            [i.character_id for i in covenant.aegis_invited],
            display=lambda chosen: "; ".join(name(c) for c in chosen) or "(none)",
            items=ListEditor(
                name,
                travel.choose_traveller(saga, "Invited", picker="aegis_set_invited"),
                "Invited",
            ),
            hint="Those given a token since: natives too, until it is cast "
            "again (DE p. 371).",
        ),
    ]


def aegis_fields(saga: Saga, covenant: Covenant) -> list[DialogField]:
    """Edit Aegis: its level and Penetration, when it was cast, who took
    part and who has been invited since."""
    return [
        *_level_fields(covenant),
        *_date_fields(covenant),
        *_participant_fields(saga, covenant),
    ]


def _held(covenant: Covenant, values: dict[str, Any]) -> bool:
    """Whether `values` keep the Aegis the covenant holds: its level and
    when it was cast, as a pack or an older save gave them."""
    return (
        values.get(LEVEL) == covenant.aegis_of_the_hearth
        and (values.get(SEASON) or "") == covenant.aegis_cast_season
        and values.get(YEAR) == covenant.aegis_cast_year
    )


def aegis_problem(saga: Saga, covenant: Covenant, values: dict[str, Any]) -> str | None:
    """Why Edit Aegis's values can't be saved, or None: a level from 1 to 19,
    below every Ritual's least (DE p. 311), unless it keeps the Aegis held
    (_held), a Penetration no
    cast could reach (ritual_posts.MOST_PENETRATION), a date with only its
    season or its year (level 0 forgets it anyway), someone both taking part
    and invited, or a ship covenant away from a Port raising its Aegis
    (mobile_covenants)."""
    level, penetration = values.get(LEVEL) or 0, values.get(PENETRATION) or 0
    if level < 0 or penetration < 0:
        return "The level and Penetration can't be below 0."
    if 0 < level < RITUAL_MINIMUM and not _held(covenant, values):
        return (
            f"An Aegis of the Hearth is a Ritual, so at least level {RITUAL_MINIMUM} "
            "(DE p. 311); 0 means no Aegis."
        )
    if penetration > MOST_PENETRATION:
        return f"Penetration can't be above {MOST_PENETRATION:,}."
    if level and bool(values.get(SEASON)) != (values.get(YEAR) is not None):
        return "Give both the season and the year it was cast, or neither."
    participants = set(values.get(PARTICIPANTS, covenant.aegis_participant_ids))
    both = [c for c in values.get(INVITED_IDS, []) if c in participants]
    if both:
        return (
            f"{travel.traveller_name(saga)(both[0])} took part in the casting, so needs no "
            "invitation into it."
        )
    return mobile_covenants.aegis_problem(saga, covenant, values)


def _invitations(covenant: Covenant, ids: list[str]) -> list[AegisInvitation]:
    """The invited as Edit Aegis sets them, once its participants are set:
    each keeps who gave their token while the giver still took part, and
    one new to the list has no giver."""
    took_part = set(covenant.aegis_participant_ids)
    givers = {
        i.character_id: i.giver_id
        for i in covenant.aegis_invited
        if i.giver_id in took_part
    }
    return [AegisInvitation(c, givers.get(c, "")) for c in dict.fromkeys(ids)]


def apply_aegis(covenant: Covenant, values: dict[str, Any]) -> None:
    """Set the Aegis as given; at level 0 its Penetration, date, participants
    and invited are forgotten, so a level typed later has no date and never
    lapses (aegis.py)."""
    invited = [i.character_id for i in covenant.aegis_invited]
    for attribute, value in values.items():
        if attribute == INVITED_IDS:
            invited = list(value)
        else:
            setattr(
                covenant,
                attribute,
                list(value) if attribute == PARTICIPANTS else value,
            )
    covenant.aegis_invited = _invitations(covenant, invited)
    if not covenant.aegis_of_the_hearth:
        covenant.aegis_penetration = 0
        covenant.aegis_cast_year, covenant.aegis_cast_season = None, ""
        covenant.aegis_participant_ids = []
        covenant.aegis_invited = []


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


# -- Invite and Revoke ---------------------------------------------------------


def _not_up(saga: Saga, covenant: Covenant, title: str) -> Refuse | None:
    """Why nobody may invite into or revoke from its Aegis, or None: none
    is up, or no participating magus took part (DE p. 371)."""
    if not covenant.aegis_of_the_hearth:
        return Refuse(title, f"{escape(covenant.name)} has no Aegis of the Hearth up.")
    if not aegis.participating_magi(saga, covenant):
        return Refuse(
            title,
            "Only a participating magus may invite someone into the Aegis or "
            "revoke an invitation: one who took part in its casting, with The "
            "Gift opened to the Arts.",
        )
    return None


def _not_theirs(saga: Saga, covenant: Covenant, title: str) -> Refuse | None:
    """Why whoever sits here may not invite or revoke, or None: they may
    neither change the covenant nor act as a participating magus of its
    Aegis (aegis_invites.magi_for)."""
    if aegis_invites.magi_for(saga, covenant, viewing.current()):
        return None
    return Refuse(
        title,
        "Only a participating magus you play may invite someone into the "
        "Aegis or revoke an invitation.",
    )


def _ask(saga: Saga, covenant: Covenant, call: aegis_invites.AegisCall) -> list[str]:
    """Make `call`: here, for whoever may change the covenant (a seat's
    change then travels as any record's); else asked of the host, through
    the Remote seat while a game is joined, or on the host's own window.
    Notes saying why not, if it wasn't made."""
    if seat.may_change(saga, covenant):
        aegis_invites.carry_out(saga, call)
        return []
    table = at_table.seat()
    player = viewing.current().player
    if table is not None:
        why = table.aegis(call)
    elif player is not None:
        why = aegis_invites.at_window(saga, player, call)
    else:
        why = aegis_invites.UNKNOWN
    return notes(escape(why)) if why else []


def _invite_fields(
    guests: list[Character], givers: list[Character]
) -> list[DialogField]:
    return [
        DialogField(
            INVITED,
            "Invited",
            "select",
            guests[0].id,
            options=[(c.name, c.id) for c in guests],
            hint="Given a token of the Aegis: a native of it until it is cast "
            "again or ends (DE p. 371).",
        ),
        DialogField(
            GIVER,
            "Given by",
            "select",
            givers[0].id,
            options=[(c.name, c.id) for c in givers],
            hint="A participating magus: one who took part in the casting, "
            "with The Gift opened to the Arts.",
        ),
    ]


def invite_form(saga: Saga, covenant: Covenant) -> Command:
    """Invite: a participating magus gives a token of the Aegis to someone
    not native to it, who becomes a native (DE p. 371); the Diary says
    so."""
    if refused := _not_up(saga, covenant, INVITE) or _not_theirs(
        saga, covenant, INVITE
    ):
        return refused
    givers = aegis_invites.magi_for(saga, covenant, viewing.current())
    native_ids = aegis.natives(covenant)
    guests = [
        c
        for c in sorted(saga.characters, key=lambda c: c.name)
        if c.name and c.id not in native_ids and viewing.reads(c)
    ]
    if not guests:
        return Refuse(INVITE, "Everyone in the saga is native to the Aegis already.")
    guest_ids, giver_ids = {c.id for c in guests}, {c.id for c in givers}

    def problem(values: dict[str, Any]) -> str | None:
        if refused := _not_up(saga, covenant, INVITE):
            return refused.why
        if values.get(GIVER) not in giver_ids:
            return "Only a participating magus may give a token of the Aegis."
        if values.get(INVITED) not in guest_ids:
            return "Choose someone from the list to invite."
        if values.get(INVITED) in aegis.natives(covenant):
            return "They are native to the Aegis already."
        return None

    def apply(values: dict[str, Any]) -> list[str]:
        call = aegis_invites.AegisCall(
            aegis_invites.INVITE, covenant.id, values[INVITED], values[GIVER]
        )
        return _ask(saga, covenant, call)

    return Form(
        INVITE,
        lambda: _invite_fields(guests, givers),
        apply,
        validate=problem,
        save_label=INVITE,
        help_id=INVITED_SECTION,
    )


def revoke(saga: Saga, covenant: Covenant, index: int) -> Command:
    """Revoke: a participating magus names someone invited, who is native
    no more (DE p. 371); the Diary says so. Those who took part in the
    casting can't be revoked."""
    if refused := _not_up(saga, covenant, REVOKE) or _not_theirs(
        saga, covenant, REVOKE
    ):
        return refused
    invitation = covenant.aegis_invited[index]
    name = travel.traveller_name(saga)(invitation.character_id)
    # Any participating magus may revoke any invitation: the first they
    # may act as does.
    reviser = aegis_invites.magi_for(saga, covenant, viewing.current())[0]
    call = aegis_invites.AegisCall(
        aegis_invites.REVOKE, covenant.id, invitation.character_id, reviser.id
    )

    def apply() -> list[str]:
        return _ask(saga, covenant, call)

    return Confirm(
        f"Revoke {escape(name)}'s invitation into the Aegis?",
        apply,
        yes_label=REVOKE,
        title=REVOKE,
    )


def _shown_name(saga: Saga, character_id: str) -> str:
    character = saga.character(character_id)
    if character is None:
        return "(gone)"
    return character.name if viewing.reads(character) else "(not shown)"


def _invited_shown(saga: Saga, covenant: Covenant) -> list[int]:
    """Where each invited native the reader may see stands in the list."""
    return [
        n
        for n, i in enumerate(covenant.aegis_invited)
        if (c := saga.character(i.character_id)) is None or viewing.reads(c)
    ]


def invited_grid(saga: Saga, holder: Neighbour) -> Grid:
    """Those invited into the Aegis and who gave each a token, leaving out
    any the reader can't see."""
    covenant = saga.covenant(holder.id)
    invited = covenant.aegis_invited if covenant is not None else []
    keys = _invited_shown(saga, covenant) if covenant is not None else []
    return Grid(
        ["Invited", "Given by"],
        [
            [
                _shown_name(saga, invited[n].character_id),
                _shown_name(saga, invited[n].giver_id) if invited[n].giver_id else "",
            ]
            for n in keys
        ],
        list[int | None](keys),
        "Nobody has been invited into the Aegis.",
    )


def invited_record(saga: Saga, holder: Neighbour, row: int) -> Character | None:
    """The one invited at `row`, for Open."""
    covenant = saga.covenant(holder.id)
    invited = covenant.aegis_invited if covenant is not None else []
    return (
        saga.character(invited[row].character_id) if 0 <= row < len(invited) else None
    )


def invited_ops(saga: Saga, holder: Neighbour) -> SectionOps:
    """The Invited section's Invite and Revoke."""
    covenant = saga.covenant(holder.id)
    if covenant is None:
        return SectionOps()
    return SectionOps(
        add=lambda: invite_form(saga, covenant),
        remove=lambda index: revoke(saga, covenant, index),
        rows=lambda: [
            travel.traveller_name(saga)(i.character_id) for i in covenant.aegis_invited
        ],
    )


#: The Hermetic Works tab's second section: those invited into the Aegis.
INVITED_LIST = KindList(
    INVITED_SECTION,
    lambda _saga, _holder: INVITED_TITLE,
    invited_grid,
    invited_ops,
    nouns=(INVITE, "", REVOKE),
    opens=invited_record,
)


# -- the tab -------------------------------------------------------------------


def tab(saga: Saga, covenant: Covenant) -> KindTab:
    """The covenant's Hermetic Works tab: its Aegis of the Hearth and
    those invited into it first, then its Hermetic Projects tab's lists and
    sections (hermetic_projects.projects_tab)."""
    projects = hermetic_projects.projects_tab(saga, covenant)
    blocks = tuple(
        b if b.after else replace(b, after=INVITED_SECTION) for b in projects.blocks
    )
    return replace(
        projects,
        title=TITLE,
        lists=(INVITED_LIST, *projects.lists),
        blocks=(AEGIS_BLOCK, *blocks),
    )


def covenant_ops(saga: Saga, covenant: Covenant) -> dict[str, SectionOps]:
    """The Hermetic Works tab's lists and sections' Edits, by section."""
    return tab_ops(saga, manors_of(covenant), tab(saga, covenant))
