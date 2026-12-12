"""Cast a Ritual (beside Known Spells, on a laboratory's A Season's Work,
and as Cast on a covenant's Aegis of the Hearth, with the Aegis chosen and
that covenant set: aegis_on, hermetic_works.py): a magus casts one Ritual
they know, now, and pays for it at once. The rules are rules.rituals' (DE
pp. 213, 216): a pawn of vis a magnitude, of the Form first and then the
Technique, at most the caster's score in each; extra pawns of either Art
beyond those, +2 to the Casting Score each, the Ritual's own pawns
counting against that limit too; a stress die always, a
botch die a pawn and none for a mastered Ritual cast calmly; long-term
Fatigue by the table, a wound past unconsciousness. A failure or a botch
still spends its vis and Fatigue; a botch warps the roller a point a zero
(DE pp. 228, 390), the rest of what it does the storyguide's. Warping
that risks Wizard's Twilight asks Resist or Enter next, as for any spell
botch (DE pp. 148, 228). The casting goes in the
caster's Diary. A General Ritual is cast at the
level its Known Spells entry sets, and refused until one is set. A Ritual whose effect the app keeps does it on a success
(rules.ritual_effects): the Aegis of the Hearth asks which covenant it
protects and who takes part, and raises that covenant's Aegis.

Cast from "A Casting Tablet" casts instead from a Ritual tablet the caster,
their laboratory or their covenant holds, if they can read it (Artes
Liberales 1, Latin 4: DE p. 271). The tablet fixes the spell and its vis;
its roll is Stamina + Technique + Form + aura + stress die, with its own
table (DE p. 263): Fatigue even when it works, Warping Points far short of
the level, with a botch's as one event.

"Through a Wizard's Vigil" (not at a Session) casts it with other magi
(rules.vigil, DE p. 370): those who cast the Vigil roll it first, and only
if their Vigils reach twice the Ritual's level does the caster roll,
against that level shared by the members, with a botch die more for each.
The caster pays; each Vigil costs its caster Fatigue; a botched Ritual
warps every member, and a botched Vigil its caster; the line goes in
every member's Diary, and an Aegis takes the members as participants.
"""

from __future__ import annotations

import random
from collections.abc import Callable, MutableMapping, Sequence
from typing import Any, NamedTuple

from .. import (
    at_table,
    cast_posts,
    chronicle,
    diaries,
    mobile_covenants,
    ritual_posts,
    roll_record,
    seasons,
    seat,
    table_rolls,
    viewing,
    vis,
    warping_response,
)
from .. import entered_dice as entering
from .. import spells as spl
from ..commands import Command, Form, Refuse, Then, after_ending, notes
from ..dice_text import die_text
from ..form_spec import DialogField, focus_tick
from ..markup import escape
from ..models import (
    Book,
    Character,
    Covenant,
    CovenantDiaryEntry,
    DiaryEntry,
    KnownSpell,
    Laboratory,
    Saga,
    Spell,
)
from ..rules import (
    casting,
    dice,
    general_spells,
    harm,
    house_magic,
    magical_focus,
    realms,
    ritual_effects,
    rituals,
    spell_effects,
    table_cast,
    warping,
)
from ..rules import vigil as vigil_rules
from ..rules.book_seasons import tablet_reading_problem
from ..rules.breakdown import Breakdown
from ..rules.casting_virtues import incompatible
from ..rules.roll_engine import RollContext
from . import participants, spell_target, travel
from .page import Page
from .settled import settled
from .spell_start import chosen_known_spell, start_spell

TITLE = ritual_posts.RITUAL_ROLL
#: Cast a Ritual's own help page.
HELP_ID = "cast-ritual"

#: Cast from: a Ritual the caster knows, or a Casting Tablet.
KNOWN, TABLET = "known", "tablet"
CAST_FROM = [("A spell they know", KNOWN), ("A Casting Tablet", TABLET)]

#: The Aegis of the Hearth's own fields: the covenant it protects, and who
#: else takes part, its natives besides the caster (DE p. 371).
AEGIS_COVENANT, AEGIS_PARTICIPANTS = "aegis_covenant", "aegis_participants"

#: Extra pawns of the Form's and the Technique's vis, beyond the Ritual's
#: own (DE p. 216).
EXTRA_FORM, EXTRA_TECHNIQUE = "extra_form_vis", "extra_technique_vis"

#: Through a Wizard's Vigil (DE p. 370): the tick, whether the caster casts
#: the Vigil too, and each other magus's part in it.
VIGIL, CASTER_CASTS = "vigil", "vigil_caster_casts"
NOT_IN, TAKES_PART, CASTS = "out", "member", "casts"
VIGIL_PARTS = [
    ("Not in the Vigil", NOT_IN),
    ("Takes part", TAKES_PART),
    ("Casts the Vigil", CASTS),
]
CASTER_VIGIL_FOCUS = "vigil_in_focus"
VIGIL_FOCUS_LABEL = "Vigil within caster's Focus"


# -- who casts what --


def casts_rituals(saga: Saga, magus: Character) -> bool:
    """Whether the magus knows a Ritual or has a Ritual tablet to hand."""
    return bool(
        rituals.rituals_known(saga, magus) or rituals.ritual_tablets(saga, magus)
    )


def casters(saga: Saga, first: Character | None = None) -> list[Character]:
    """Everyone who knows a Ritual or has a Ritual tablet, and whose vis
    and Fatigue whoever sits here may spend, `first` first."""
    found = [
        c
        for c in saga.characters
        if casts_rituals(saga, c) and (c is first or seat.may_change(saga, c))
    ]
    if first is not None and first in found:
        found.remove(first)
        found.insert(0, first)
    return found


def _aegis_first[P: tuple[Any, Spell]](pairs: list[P], aegis: bool) -> P | None:
    """The first of `pairs` (a Ritual known or a tablet, with its spell),
    the first Aegis of the Hearth among them when `aegis`."""
    if aegis:
        return next((p for p in pairs if ritual_effects.is_aegis(p[1])), None)
    return pairs[0] if pairs else None


def _start_known(
    known: list[tuple[KnownSpell, Spell]], spell_id: str | None, aegis: bool
) -> Spell | None:
    """The Ritual `known` opens on: the first Aegis of the Hearth when
    `aegis`, else `spell_id`'s or the first (spell_start)."""
    if aegis:
        first = _aegis_first(known, True)
        return first[1] if first else None
    return start_spell(known, spell_id)


def casts_aegis(saga: Saga, magus: Character) -> bool:
    """Whether the magus knows an Aegis of the Hearth or has a tablet of
    one to hand."""
    return (
        _aegis_first(rituals.rituals_known(saga, magus), True) is not None
        or _aegis_first(rituals.ritual_tablets(saga, magus), True) is not None
    )


def aegis_casters(saga: Saga) -> list[Character]:
    """Those who may cast the Aegis of the Hearth here (casters)."""
    return [c for c in casters(saga) if casts_aegis(saga, c)]


def spell_key(magus: Character) -> str:
    """The form's field choosing the Ritual `magus` casts."""
    return f"spell_{magus.id}"


def tablet_key(magus: Character) -> str:
    """The form's field choosing the tablet `magus` casts from."""
    return f"tablet_{magus.id}"


class _Choice(NamedTuple):
    """Who casts what: from a Ritual they know, or from a tablet."""

    magus: Character | None
    spell: Spell | None
    known: KnownSpell | None = None
    tablet: Book | None = None


def _from_tablet(values: dict[str, Any]) -> bool:
    return values.get("cast_from") == TABLET


def _chosen(saga: Saga, values: dict[str, Any]) -> _Choice:
    magus = saga.character(values.get("caster"))
    if magus is None:
        return _Choice(None, None)
    if _from_tablet(values):
        book_id = values.get(tablet_key(magus))
        for book, spell in rituals.ritual_tablets(saga, magus):
            if book.id == book_id:
                return _Choice(magus, spell, tablet=book)
        return _Choice(magus, None)
    spell_id = values.get(spell_key(magus))
    for known, spell in rituals.rituals_known(saga, magus):
        if spell.id == spell_id:
            return _Choice(magus, spell, known=known)
    return _Choice(magus, None)


def aims(spell: Spell | None) -> bool:
    """Whether `spell` is cast at a target: a Ritual whose own effects the
    app knows (a healing Ritual's), not the Aegis of the Hearth, which
    protects a covenant."""
    return (
        spell is not None and bool(spell.effects) and not ritual_effects.is_aegis(spell)
    )


def _pawns(magus: Character, spell: Spell, *, halved: bool = True) -> int | None:
    """The pawns the Ritual takes from this caster (None: they can't put
    vis in a casting, or it has no level); `halved` as rituals.ritual_pawns."""
    if spell.level is None:
        return None
    return rituals.ritual_pawns(magus, spell.level, halved=halved)


def _split(
    saga: Saga,
    magus: Character,
    spell: Spell,
    pool: dict[str, int],
    *,
    halved: bool = True,
) -> tuple[int, int]:
    """The pawns of Form and of Technique vis a Ritual draws: from `pool`
    when it holds enough, else as the caster's Arts alone would allow."""
    if spell.level is None:
        return 0, 0
    level = spell.level
    taken = rituals.draw_vis(
        magus, spell.technique, spell.form, level, pool, saga=saga, halved=halved
    )
    if taken is None:
        plenty = {spell.form.lower(): 999, spell.technique.lower(): 999}
        taken = (
            rituals.draw_vis(
                magus,
                spell.technique,
                spell.form,
                level,
                plenty,
                saga=saga,
                halved=halved,
            )
            or {}
        )
    return taken.get(spell.form, 0), taken.get(spell.technique, 0)


def _suggested(saga: Saga, values: dict[str, Any]) -> dict[str, Any]:
    """The vis split for the caster, Ritual, Vigil and pool now chosen."""
    choice = _chosen(saga, values)
    magus, spell = choice.magus, choice.spell
    if magus is None or spell is None:
        return {}
    pool = dict(vis.pool_of(saga, magus, values.get("vis_from") or vis.CHARACTER))
    form_vis, technique_vis = _split(
        saga, magus, spell, pool, halved=_halved(saga, values)
    )
    return {"form_vis": form_vis, "technique_vis": technique_vis}


# -- a Wizard's Vigil --


def vigil_key(magus_id: str) -> str:
    """The form's field for that magus's part in a Wizard's Vigil."""
    return f"vigil_{magus_id}"


def vigil_focus_key(magus_id: str) -> str:
    """The form's "Within my Focus" tick for that member's Wizard's Vigil."""
    return f"vigil_in_focus_{magus_id}"


def _vigil_asks(saga: Saga, magus: Character | None) -> bool:
    if magus is None:
        return False
    found = vigil_rules.vigil_known(saga, magus)
    return found is not None and magical_focus.asks(magus, found[0])


def _vigil_ticked(values: dict[str, Any], magus: Character) -> bool:
    if magus.id == values.get("caster"):
        return bool(values.get(CASTER_VIGIL_FOCUS))
    return bool(values.get(vigil_focus_key(magus.id)))


def _vigil_magi(saga: Saga) -> list[Character]:
    """Who may be in a Wizard's Vigil from here: those whose Arts are
    opened, and whom whoever sits here may change (their Fatigue, Warping
    and Diary)."""
    return [
        c
        for c in saga.characters
        if warping.opened_to_arts(c) and seat.may_change(saga, c)
    ]


class _Vigil(NamedTuple):
    """A Wizard's Vigil's members, the caster first, and those of them who
    cast it."""

    members: list[Character]
    casters: list[Character]


def _vigil(saga: Saga, values: dict[str, Any]) -> _Vigil | None:
    """The Vigil the form chooses, or None when the Ritual is cast alone."""
    magus = saga.character(values.get("caster"))
    if magus is None or not values.get(VIGIL):
        return None
    members, vigil_casters = [magus], [magus] if values.get(CASTER_CASTS) else []
    for other in _vigil_magi(saga):
        part = values.get(vigil_key(other.id))
        if other is magus or part not in (TAKES_PART, CASTS):
            continue
        members.append(other)
        if part == CASTS:
            vigil_casters.append(other)
    return _Vigil(members, vigil_casters)


def _halved(saga: Saga, values: dict[str, Any]) -> bool:
    """Whether Mercurian Magic may halve the vis: always cast alone, and
    through a Vigil only when every member has it (DE p. 98)."""
    chosen = _vigil(saga, values)
    return chosen is None or vigil_rules.all_mercurian(chosen.members)


def _vigil_fields(saga: Saga, fills: Any) -> list[DialogField]:
    """The Vigil's tick, the caster's own part, and each other magus's.
    None at a Session, where only the caster casts: a Table roll is one
    magus's."""
    if chronicle.under_way(saga):
        return []

    def ticked(values: dict[str, Any]) -> bool:
        return bool(values.get(VIGIL))

    def caster_asked(values: dict[str, Any]) -> bool:
        return (
            ticked(values)
            and bool(values.get(CASTER_CASTS))
            and _vigil_asks(saga, saga.character(values.get("caster")))
        )

    def member_rows(magus: Character) -> list[DialogField]:
        def part(values: dict[str, Any]) -> bool:
            return ticked(values) and values.get("caster") != magus.id

        row = DialogField(
            vigil_key(magus.id),
            escape(magus.name),
            "select",
            NOT_IN,
            options=list(VIGIL_PARTS),
            show_if=part,
            fills=fills,
        )
        if not _vigil_asks(saga, magus):
            return [row]
        tick = focus_tick(
            lambda values: part(values) and values.get(vigil_key(magus.id)) == CASTS,
            key=vigil_focus_key(magus.id),
            label=VIGIL_FOCUS_LABEL,
        )
        return [row, tick]

    return [
        DialogField(
            VIGIL,
            "Through a Wizard's Vigil",
            "check",
            False,
            hint="Magi cast the Ritual together: those who cast Wizard's Vigil "
            "roll first, and the caster rolls against the level shared by "
            "the members (DE p. 370).",
            fills=fills,
        ),
        DialogField(
            CASTER_CASTS,
            "The caster casts the Vigil too",
            "check",
            True,
            show_if=ticked,
            fills=fills,
        ),
        focus_tick(caster_asked, key=CASTER_VIGIL_FOCUS, label=VIGIL_FOCUS_LABEL),
        *(row for magus in _vigil_magi(saga) for row in member_rows(magus)),
    ]


def _vigil_problem(saga: Saga, chosen: _Vigil, spell: Spell) -> str:
    """Why the Vigil can't cast `spell`; "" when it can."""
    level = spell.level or 0
    most = vigil_rules.most_members(level)
    if len(chosen.members) > most:
        return (
            f"A Ritual of level {level} takes at most {most} magi in its Wizard's "
            "Vigil, the caster among them (DE p. 370)."
        )
    if not chosen.casters:
        return "Choose who casts the Vigil: at least one member casts Wizard's Vigil."
    for magus in chosen.casters:
        found = vigil_rules.vigil_known(saga, magus)
        if found is None:
            return (
                f"{escape(magus.name)} doesn't know Wizard's Vigil, so can't cast it."
            )
        if found[1].level is None:
            return escape(general_spells.not_set_reason(found[1].name, magus.name))
    reach = vigil_rules.most_effective_level(saga, chosen.casters, spell)
    if reach < vigil_rules.needed(level):
        return (
            f"The Vigils could reach at most {reach}, short of "
            f"{vigil_rules.needed(level)}, twice "
            "the Ritual's level: more members must cast it, or know it higher "
            "(DE p. 370)."
        )
    return ""


# -- the form --


def _named(spell: Spell) -> str:
    """A Ritual as the form lists it (markup)."""
    return f"{escape(spell.name)} ({escape(spl.shorthand(spell))})"


def _spell_fields(
    saga: Saga,
    who: list[Character],
    fills: Any,
    spell_id: str | None,
    aegis: bool,
) -> list[DialogField]:
    """Each caster's Ritual and Casting Tablet choices, shown for them; the
    first caster's Ritual starts on `spell_id` when they know it, and each
    starts on their first Aegis of the Hearth when `aegis`."""
    spell_fields: list[DialogField] = []
    for magus in who:
        known = rituals.rituals_known(saga, magus)
        tablets = rituals.ritual_tablets(saga, magus)
        start = _start_known(known, spell_id if magus is who[0] else None, aegis)
        first_tablet = _aegis_first(tablets, aegis)
        spell_fields += [
            DialogField(
                spell_key(magus),
                "Ritual",
                "select",
                start.id if start else None,
                options=[(_named(s), s.id) for _k, s in known],
                hint="A Ritual they know.",
                show_if=lambda values, magus_id=magus.id: (
                    values.get("caster") == magus_id and not _from_tablet(values)
                ),
                fills=fills,
            ),
            DialogField(
                tablet_key(magus),
                "Casting Tablet",
                "select",
                first_tablet[0].id if first_tablet else None,
                options=[(f"{_named(s)}: {escape(b.name)}", b.id) for b, s in tablets],
                hint="A Ritual tablet of theirs, their laboratory's or their "
                "covenant's. It fixes the spell and its vis (DE p. 263).",
                show_if=lambda values, magus_id=magus.id: (
                    values.get("caster") == magus_id and _from_tablet(values)
                ),
            ),
        ]

    def asked(values: dict[str, Any]) -> bool:
        if _from_tablet(values):
            return False
        choice = _chosen(saga, values)
        return (
            choice.magus is not None
            and choice.known is not None
            and magical_focus.asks(choice.magus, choice.known)
        )

    return [*spell_fields, focus_tick(asked)]


def _aegis_covenants(saga: Saga) -> list[Covenant]:
    """The covenants an Aegis may be cast on: at a Session, any whoever
    sits here can read, the storyguide confirming it when they may not
    change it (ritual_posts); else those they may change."""
    if chronicle.under_way(saga):
        viewer = viewing.current()
        return [c for c in saga.covenants if viewing.readable(viewer, c, saga)]
    return [c for c in saga.covenants if seat.may_change(saga, c)]


def _vis_holder(
    saga: Saga, magus: Character, where: str
) -> Character | Laboratory | Covenant | None:
    """Whose vis `where` (vis.PLACES) pays from for `magus`, if anyone's."""
    if where == vis.LABORATORY:
        return saga.laboratory(magus.assigned_lab_id)
    if where == vis.COVENANT:
        return saga.covenant(magus.covenant_id)
    return magus


def _may_spend(saga: Saga, magus: Character, where: str) -> bool:
    """Whether whoever sits here may spend `magus`'s vis from `where`: a
    pool they may change (or none at all, which holds nothing)."""
    holder = _vis_holder(saga, magus, where)
    return holder is None or seat.may_change(saga, holder)


def vis_places(saga: Saga, *magi: Character) -> list[tuple[str, str]]:
    """Where vis may come from for any of `magi`, as whoever sits here may
    spend it."""
    return [
        (label, where)
        for label, where in vis.PLACES
        if any(_may_spend(saga, magus, where) for magus in magi)
    ]


def _spendable(saga: Saga, magus: Character, where: str) -> str:
    """`where`, if whoever sits here may spend `magus`'s vis from it; else
    the first place they may (or `where`, if none)."""
    places = [place for _label, place in vis_places(saga, magus)]
    return where if where in places or not places else places[0]


def _aegis_fields(saga: Saga, covenant_id: str | None) -> list[DialogField]:
    """The covenant the Aegis of the Hearth protects (`covenant_id` to
    start) and who else takes part, shown only while the Ritual chosen is
    the Aegis."""

    def aegis_shown(values: dict[str, Any]) -> bool:
        return ritual_effects.is_aegis(_chosen(saga, values).spell)

    name = travel.traveller_name(saga)
    return [
        DialogField(
            AEGIS_COVENANT,
            "Covenant",
            "select",
            covenant_id,
            options=[(escape(c.name), c.id) for c in _aegis_covenants(saga)],
            hint="The covenant the Aegis protects: the caster's, or the one "
            "whose Hermetic Works it was cast from.",
            show_if=aegis_shown,
        ),
        DialogField(
            AEGIS_PARTICIPANTS,
            "Who takes part",
            "picker",
            [],
            display=lambda chosen: (
                "; ".join(name(c) for c in chosen) or "(the caster alone)"
            ),
            items=participants.participant_list(
                saga,
                "Who Takes Part",
                picker="aegis_participants",
                covenant_of=lambda values: values.get(AEGIS_COVENANT),
            ),
            hint="Those who take part besides the caster: they and the caster "
            "are the Aegis' natives until it is cast again (DE p. 371).",
            show_if=aegis_shown,
        ),
    ]


def _extra_vis_fields() -> list[DialogField]:
    """Extra pawns of the Form's and the Technique's vis, beyond the
    Ritual's own, for a Ritual they know: a tablet fixes its vis (DE p.
    263)."""

    def known_shown(values: dict[str, Any]) -> bool:
        return not _from_tablet(values)

    return [
        DialogField(
            EXTRA_FORM,
            "Extra pawns of the Form's vis",
            "int",
            0,
            hint="+2 to the Casting Score and a botch die a pawn. Each Art's "
            "pawns, the Ritual's own among them, are at most the caster's "
            "score in it: to make room in one Art, move the Ritual's pawns "
            "to the other (DE p. 216).",
            show_if=known_shown,
        ),
        DialogField(
            EXTRA_TECHNIQUE,
            "Extra pawns of the Technique's vis",
            "int",
            0,
            show_if=known_shown,
        ),
    ]


def _cast_from(saga: Saga, magus: Character, aegis: bool = False) -> str:
    """Where a caster's Ritual comes from at first: one they know, if any
    (an Aegis of the Hearth, when `aegis`)."""
    known = _aegis_first(rituals.rituals_known(saga, magus), aegis)
    return KNOWN if known is not None else TABLET


def fields(
    saga: Saga,
    caster: Character,
    *,
    vis_from: str = vis.CHARACTER,
    spell_id: str | None = None,
    aegis_on: Covenant | None = None,
) -> list[DialogField]:
    """The form, starting on `caster`, `spell_id` (their first Ritual
    unless they know it as one) and `vis_from`. At a Session only `caster`
    casts: the roll is theirs in the Chronicle. `aegis_on` (Hermetic Works'
    Cast): the Aegis of the Hearth on that covenant, cast by those who know
    one or have a tablet of it."""
    aegis = aegis_on is not None
    protected = aegis_on.id if aegis_on else None
    who = [caster] if chronicle.under_way(saga) else (casters(saga, caster) or [caster])
    if aegis:
        who = [c for c in who if casts_aegis(saga, c)] or [caster]
    places = vis_places(saga, *who)
    vis_from = _spendable(saga, caster, vis_from)
    aura, realm = realms.home_aura(saga, caster)

    def fills(values: dict[str, Any]) -> dict[str, Any]:
        return _suggested(saga, values)

    def aim(values: dict[str, Any], casters: Sequence[str] = ()) -> dict[str, Any]:
        # A Personal Ritual aims at its caster (spell_target.fills).
        return spell_target.fills(
            values, values.get("caster") or "", _chosen(saga, values).spell, casters
        )

    def from_fills(values: dict[str, Any]) -> dict[str, Any]:
        # A tablet's Ritual may not be the one they know.
        return {**_suggested(saga, values), **aim(values)}

    def ritual_fills(values: dict[str, Any]) -> dict[str, Any]:
        # Another Ritual (or caster) starts with no extra vis: the pawns
        # chosen were of the last one's Arts.
        return {
            **_suggested(saga, values),
            EXTRA_FORM: 0,
            EXTRA_TECHNIQUE: 0,
            "in_focus": False,
            **aim(values),
        }

    def aimed(values: dict[str, Any]) -> bool:
        return aims(_chosen(saga, values).spell)

    def caster_fills(values: dict[str, Any]) -> dict[str, Any]:
        # The aura is where the new caster's covenant is; a caster who
        # knows no Ritual casts from a tablet.
        magus = saga.character(values.get("caster"))
        if magus is None:
            return {}
        aura, realm = realms.home_aura(saga, magus)
        cast_from = _cast_from(saga, magus, aegis)
        vis_from = _spendable(saga, magus, values.get("vis_from") or vis.CHARACTER)
        changed = values | {"cast_from": cast_from, "vis_from": vis_from}
        return {
            **ritual_fills(changed),
            **aim(changed, [c.id for c in who]),
            "cast_from": cast_from,
            "vis_from": vis_from,
            "aura": aura,
            "aura_realm": realm,
            AEGIS_COVENANT: protected or magus.covenant_id,
            CASTER_VIGIL_FOCUS: False,
        }

    def known_shown(values: dict[str, Any]) -> bool:
        return not _from_tablet(values)

    spell = _start_known(rituals.rituals_known(saga, caster), spell_id, aegis)
    form_vis, technique_vis = (
        _split(saga, caster, spell, dict(vis.pool_of(saga, caster, vis_from)))
        if spell is not None
        else (0, 0)
    )
    return [
        DialogField(
            "caster",
            "Caster",
            "select",
            caster.id,
            options=[(escape(c.name), c.id) for c in who],
            fills=caster_fills,
        ),
        DialogField(
            "cast_from",
            "Cast from",
            "select",
            _cast_from(saga, caster, aegis),
            options=list(CAST_FROM),
            fills=from_fills,
        ),
        *_spell_fields(saga, who, ritual_fills, spell_id, aegis),
        DialogField("aura", "Aura", "int", aura, hint="The covenant's, to start."),
        DialogField(
            "aura_realm",
            "Aura realm",
            "select",
            realm,
            options=[(r, r) for r in realms.aura_realms(saga, realm)],
        ),
        DialogField(
            "calm",
            "Cast calmly",
            "check",
            True,
            hint="Untick when cast under stress. A mastered Ritual cast "
            "calmly has no botch dice (DE p. 213).",
            show_if=known_shown,
        ),
        *_vigil_fields(saga, fills),
        *_aegis_fields(saga, protected or caster.covenant_id),
        *spell_target.fields(
            saga,
            start=spell_target.start(caster, spell),
            shown=aimed,
            # A Ritual isn't aimed: Magic Resistance alone stops it.
            defence=False,
        ),
        DialogField(
            "vis_from",
            "Vis from",
            "select",
            vis_from,
            options=places,
            fills=fills,
        ),
        DialogField(
            "form_vis",
            "Pawns of the Form's vis",
            "int",
            form_vis,
            hint="A pawn a magnitude, drawn from the Form first, then the "
            "Technique, at most the caster's score in each (DE p. 213).",
            show_if=known_shown,
        ),
        DialogField(
            "technique_vis",
            "Pawns of the Technique's vis",
            "int",
            technique_vis,
            show_if=known_shown,
        ),
        *_extra_vis_fields(),
    ]


def problem(saga: Saga, values: dict[str, Any]) -> str | None:
    """Why the form's values can't be cast, or None."""
    choice = _chosen(saga, values)
    magus, spell = choice.magus, choice.spell
    if magus is None:
        return "Choose who casts the Ritual."
    from_tablet = _from_tablet(values)
    if from_tablet and (why := tablet_reading_problem(magus)):
        return escape(why)
    if spell is None:
        return (
            "Choose a Ritual tablet of theirs, their laboratory's or their covenant's."
            if from_tablet
            else "Choose the Ritual."
        )
    name = escape(spell.name)
    if spell.level is None and from_tablet:
        return (
            f"{name}'s tablet has no level: a General Ritual's tablet is cast at "
            "the level it was written at, set on the tablet in the library."
        )
    if spell.level is None:
        return escape(general_spells.not_set_reason(spell.name))
    if ritual_effects.is_aegis(spell) and (
        (why := ritual_effects.aegis_level_problem(spell.level))
        or (why := _aegis_problem(saga, values))
    ):
        return why
    if why := house_magic.cast_problem(magus, spell):
        return escape(why)
    if incompatible(magus, spell.technique, spell.form, tuple(spell.requisites)):
        return "Incompatible Arts: these Arts can't be used together (DE p. 134)."
    if aims(spell) and (why := spell_target.problem(saga, values, magus, spell)):
        return why
    chosen_vigil = _vigil(saga, values)
    if chosen_vigil is not None and chronicle.under_way(saga):
        return "A Session is under way: a Wizard's Vigil isn't cast at the table."
    if chosen_vigil is not None and (why := _vigil_problem(saga, chosen_vigil, spell)):
        return why
    pawns = _pawns(magus, spell, halved=_halved(saga, values))
    if pawns is None:
        return (
            f"Rigid Magic: {escape(magus.name)} can't put vis into a casting, so "
            "can't cast a Ritual."
        )
    if not _may_spend(saga, magus, values.get("vis_from") or vis.CHARACTER):
        return (
            "That vis isn't theirs to spend here: pay from their own, their "
            "laboratory's, or the covenant's with covenant rights."
        )
    paid = _paid(saga, choice, values)
    extra = _extra(choice, values)
    if any(n < 0 for n in (*paid.values(), *extra.values())):
        return "Pawns of vis can't be fewer than 0."
    if sum(paid.values()) != pawns:
        return (
            f"{name} takes {pawns} pawns of vis, of {spell.form} and {spell.technique}."
        )
    pool = _pool(saga, magus, values)
    for art, n in _spent(saga, choice, values)[0].items():
        cap = rituals.art_cap(magus, art, saga=saga)
        if n > cap:
            limit = (
                f"At most {cap} pawns of {art} vis: {escape(magus.name)}'s score in it"
            )
            if extra:
                return f"{limit}, the Ritual's own pawns among them (DE p. 216)."
            return f"{limit} (DE p. 213)."
        have = pool.get(art.lower(), 0)
        if n > have:
            fixed = (
                f"{name}'s tablet takes {pawns} pawns of vis "
                f"({rituals.vis_text(paid)}). "
                if from_tablet
                else ""
            )
            return f"{fixed}There are only {have} pawns of {art} vis to pay from."
    return None


def _aegis_problem(saga: Saga, values: dict[str, Any]) -> str:
    """Why the Aegis can't be cast on the covenant chosen; "" when it can.
    A covenant not offered (_aegis_covenants) is refused: outside a Session,
    one they may not change; at one, one they can't read, as if missing."""
    covenant = saga.covenant(values.get(AEGIS_COVENANT))
    offered = any(c is covenant for c in _aegis_covenants(saga))
    if covenant is None or (not offered and chronicle.under_way(saga)):
        return "Choose the covenant the Aegis of the Hearth protects."
    if not offered:
        return f"Only {escape(covenant.name)}'s storyguide may change its Aegis."
    return escape(mobile_covenants.aegis_refused(saga, covenant))


class _Terms(NamedTuple):
    """How the form says the Ritual is cast: in which aura, of what kind
    (an aligned Magic aura counts again, RoP: Magic p. 16), and calmly."""

    aura: int
    aura_realm: str
    calm: bool
    aura_kind: str = ""
    in_focus: bool = False


def _terms(saga: Saga, values: dict[str, Any]) -> _Terms:
    aura = values.get("aura") or 0
    realm = values.get("aura_realm") or realms.HERMETIC
    magus = saga.character(values.get("caster"))
    kind = realms.kind_of_aura(saga, magus, aura, realm) if magus else ""
    return _Terms(
        aura, realm, bool(values.get("calm")), kind, bool(values.get("in_focus"))
    )


def _paid(saga: Saga, choice: _Choice, values: dict[str, Any]) -> dict[str, int]:
    """The pawns of each Art the casting pays (Art -> pawns, none of 0):
    the form's, or the ones a tablet fixes (Form first, from the pool)."""
    spell = choice.spell
    assert spell is not None
    if choice.tablet is not None and choice.magus is not None:
        pool = dict(_pool(saga, choice.magus, values))
        form_vis, technique_vis = _split(
            saga, choice.magus, spell, pool, halved=_halved(saga, values)
        )
    else:
        form_vis = values.get("form_vis") or 0
        technique_vis = values.get("technique_vis") or 0
    return {
        art: n
        for art, n in ((spell.form, form_vis), (spell.technique, technique_vis))
        if n
    }


def _extra(choice: _Choice, values: dict[str, Any]) -> dict[str, int]:
    """The extra pawns of each Art beyond the Ritual's own (Art -> pawns,
    none of 0), each +2 to the Casting Score (DE p. 216). None from a
    Casting Tablet: its author fixed the vis (DE p. 263)."""
    spell = choice.spell
    if spell is None or choice.tablet is not None:
        return {}
    return {
        art: n
        for art, n in (
            (spell.form, values.get(EXTRA_FORM) or 0),
            (spell.technique, values.get(EXTRA_TECHNIQUE) or 0),
        )
        if n
    }


def _spent(
    saga: Saga, choice: _Choice, values: dict[str, Any]
) -> tuple[dict[str, int], int]:
    """All the vis the casting uses, the Ritual's own and the extra (Art
    -> pawns), and how many of those pawns are extra."""
    spent = dict(_paid(saga, choice, values))
    extra = _extra(choice, values)
    for art, n in extra.items():
        spent[art] = spent.get(art, 0) + n
    return spent, sum(extra.values())


def _extra_words(extra: int) -> str:
    """ ", 3 of them extra" after the pawns spent, or "" for none."""
    return f", {extra} of them extra" if extra else ""


def _mastery(choice: _Choice) -> int:
    """The Ritual's Mastery score: none from a tablet."""
    return choice.known.mastery_score if choice.known is not None else 0


def _score(
    saga: Saga, magus: Character, choice: _Choice, terms: _Terms, extra: int = 0
) -> Breakdown:
    """The Casting Total before the die: the Ritual's, with its `extra`
    pawns of vis, or the tablet's."""
    spell = choice.spell
    assert spell is not None
    if choice.known is None:
        return casting.tablet_casting_score_in(
            RollContext(
                roller=magus,
                saga=saga,
                aura=terms.aura,
                aura_realm=terms.aura_realm,
                aura_kind=terms.aura_kind,
            ),
            spell,
        )
    return rituals.ritual_score(
        magus,
        spell.technique,
        spell.form,
        aura=terms.aura,
        aura_realm=terms.aura_realm,
        aura_kind=terms.aura_kind,
        mastery=choice.known.mastery_score,
        requisites=list(spell.requisites),
        mastery_abilities=casting.mastery_counts(choice.known.mastery_abilities),
        focus=magical_focus.counts(choice.known, terms.in_focus),
        vis_pawns=extra,
    )


def _pool(
    saga: Saga, magus: Character, values: dict[str, Any]
) -> MutableMapping[str, int]:
    return vis.pool_of(saga, magus, values.get("vis_from") or vis.CHARACTER)


def total_words(score: Breakdown) -> str:
    """The Casting Score and the die to come, with any multiplier (a
    Deficient Art's) that acts on the die too (casting.casting_total)."""
    words = f"Casting Score {int(score.total)} + stress die"
    times = casting.times_text(score)
    return f"({words}){times}" if times else words


def live(saga: Saga, values: dict[str, Any]) -> str:
    """The Casting Total before the die, the level, the botch dice and the
    pawns, or why it can't be cast."""
    why = problem(saga, values)
    if why is not None:
        return why
    choice = _chosen(saga, values)
    magus, spell = choice.magus, choice.spell
    assert magus is not None and spell is not None
    terms = _terms(saga, values)
    spent, extra = _spent(saga, choice, values)
    pawns = sum(spent.values())
    level = spell.level or 0
    chosen_vigil = _vigil(saga, values)
    members = len(chosen_vigil.members) if chosen_vigil is not None else 0
    botches = rituals.botch_dice(
        saga,
        magus,
        vis_pawns=pawns,
        aura=terms.aura,
        aura_realm=terms.aura_realm,
        mastery=_mastery(choice),
        calm=terms.calm,
        members=members,
    )
    botch_words = (
        "no botch dice"
        if not botches
        else f"{botches} botch {'die' if botches == 1 else 'dice'}"
    )
    source_words = " from a Casting Tablet" if choice.tablet is not None else ""
    fixed = ", as the tablet fixes" if choice.tablet is not None else ""
    against = f"against {_against(spell, chosen_vigil)}"
    if chosen_vigil is not None:
        reach = vigil_rules.most_effective_level(saga, chosen_vigil.casters, spell)
        against += (
            f", once their Vigils reach {vigil_rules.needed(level)} (at most {reach})"
        )
    return (
        f"{total_words(_score(saga, magus, choice, terms, extra))}{source_words}, {against}; "
        f"{botch_words}; {pawns} pawns of vis "
        f"({spent.get(spell.form, 0)} {spell.form}, "
        f"{spent.get(spell.technique, 0)} {spell.technique})"
        f"{_extra_words(extra)}{fixed}."
    )


class _Rolled(NamedTuple):
    """A casting's rolls: the Vigils', in order, and the Ritual's (None:
    the Vigils fell short, so it wasn't rolled)."""

    vigils: list[vigil_rules.VigilRoll]
    ritual: rituals.Casting | None


def _roll(saga: Saga, values: dict[str, Any], rng: random.Random) -> _Rolled:
    """The Vigils' rolls and the Ritual's, changing nothing."""
    choice = _chosen(saga, values)
    magus, spell, known = choice.magus, choice.spell, choice.known
    assert magus is not None and spell is not None and spell.level is not None
    terms = _terms(saga, values)
    spent, extra = _spent(saga, choice, values)
    paid_pawns = sum(spent.values())
    level, members, vigils = spell.level, 0, []
    chosen_vigil = _vigil(saga, values)
    if chosen_vigil is not None:
        for member in chosen_vigil.casters:
            found = vigil_rules.vigil_known(saga, member)
            if found is None:  # problem() refuses it
                continue
            vigils.append(
                vigil_rules.roll(
                    saga,
                    member,
                    *found,
                    rng=rng,
                    # A tablet has no Cast calmly: its Vigils are cast
                    # under stress.
                    calm=terms.calm and known is not None,
                    aura=terms.aura,
                    aura_realm=terms.aura_realm,
                    aura_kind=terms.aura_kind,
                    in_focus=_vigil_ticked(values, member),
                )
            )
        if vigil_rules.effective_level(vigils, spell) < vigil_rules.needed(spell.level):
            return _Rolled(vigils, None)
        members = len(chosen_vigil.members)
        level = vigil_rules.target(spell.level, members)
    vigil_botch = next((v.die for v in vigils if v.botched), None)
    if known is not None or vigil_botch is None:
        # A tablet's leader rolls no die of their own when a Vigil botched.
        dice.rolling(rng, f"{magus.name}'s {spell.name}")
    if known is None:
        return _Rolled(
            vigils,
            rituals.cast_tablet(
                saga,
                magus,
                spell,
                paid_pawns=paid_pawns,
                rng=rng,
                aura=terms.aura,
                aura_realm=terms.aura_realm,
                aura_kind=terms.aura_kind,
                level=level,
                members=members,
                vigil_botch=vigil_botch,
            ),
        )
    return _Rolled(
        vigils,
        rituals.cast(
            saga,
            magus,
            spell.technique,
            spell.form,
            level,
            paid_pawns=paid_pawns,
            rng=rng,
            aura=terms.aura,
            aura_realm=terms.aura_realm,
            aura_kind=terms.aura_kind,
            mastery=known.mastery_score,
            calm=terms.calm,
            members=members,
            requisites=spell.requisites,
            mastery_abilities=casting.mastery_counts(known.mastery_abilities),
            focus=magical_focus.counts(known, terms.in_focus),
            vis_pawns=extra,
        ),
    )


def _vigil_text(rolled: vigil_rules.VigilRoll) -> str:
    """One Vigil's roll, for the line."""
    rolls = f"Casting Score {rolled.score}, {die_text(rolled.die)}"
    if rolled.botched:
        did = f"botched ({rolled.die.botches} zero(es)); {rolls}"
    else:
        did = (
            f"{rolled.total} against level {rolled.level}, "
            f"{'cast' if rolled.cast else 'not cast'}; {rolls}"
        )
    tired = f"; {rolled.fatigue} Fatigue level(s)" if rolled.fatigue else ""
    return f"{rolled.magus.name}'s Wizard's Vigil {did}{tired}"


def _take_vigils(rolled: _Rolled, ended: list[str]) -> None:
    """Each Vigil's short-term Fatigue on its caster (DE p. 213); what
    falling unconscious ended goes on `ended`."""
    for each in rolled.vigils:
        for _ in range(each.fatigue):
            harm.lose_fatigue(each.magus, long_term=False, said=ended)


def _sentence(text: str) -> str:
    """`text` with its first letter capital, the rest as it is."""
    return text[:1].upper() + text[1:]


def cast(
    saga: Saga, values: dict[str, Any], rng: random.Random | None = None
) -> list[str] | Then:
    """Cast the Ritual: pay its vis, roll it, take its Fatigue and any
    wound, and write it in the caster's Diary, marked when its dice were
    entered. At a Session its Aegis is kept on the roll
    (ritual_posts): raised at once by one who may change the covenant at
    the host, else waiting for the storyguide's Confirm; the Diary is
    written once the roll is kept. A Ritual with its own effects (aims)
    lands them on its target as Cast a Spell does (spell_target)."""
    rng = rng or table_rolls.dice()
    choice = _chosen(saga, values)
    magus, spell = entering.found(choice.magus), choice.spell
    assert spell is not None
    covenant = saga.covenant(values.get(AEGIS_COVENANT))
    if (
        ritual_effects.is_aegis(spell)
        and not table_rolls.posting()
        and (covenant is None or not seat.may_change(saga, covenant))
    ):
        # Opened before a Session began: the covenant was offered as one
        # read at the table, where its Aegis waits for the storyguide.
        return notes(
            "A Session is under way: its rolls are the host's. Cast the "
            "Ritual again to roll at the table."
        )
    chosen_vigil = _vigil(saga, values)
    if chosen_vigil is not None and table_rolls.posting():
        # Opened before a Session began: its fields aren't offered at one.
        return notes(
            "A Session is under way: a Wizard's Vigil isn't cast at the table. "
            "Cast the Ritual again to roll it alone."
        )
    members = chosen_vigil.members if chosen_vigil is not None else [magus]
    spent, extra = _spent(saga, choice, values)
    rolls = _roll(saga, values, rng)
    ended: list[str] = []
    _take_vigils(rolls, ended)
    cast_as = f"{magus.name}: {spell.name} ({spl.shorthand(spell)})"
    if choice.tablet is not None:
        cast_as += " from a Casting Tablet"
    vigil_words = _vigil_words(chosen_vigil, rolls, spell)
    if chosen_vigil is not None:
        cast_as += " through a Wizard's Vigil"
    done = rolls.ritual
    aura = _terms(saga, values).aura
    gains = _gains(magus, rolls, members)
    if done is None:
        warped, asks = _warp(saga, gains, rng, aura)
        line = " ".join(
            [
                f"{cast_as}.{vigil_words} So no Ritual is rolled, and no vis is spent.",
                *warped,
                *ended,
            ]
        )
        # Entered dice: the whole line ends with who entered them.
        line = table_rolls.marked(line)
        _write_diary(saga, spell, line, members, [])
        return _asked(saga, asks, rng, aura, notes(escape(line)))
    table_rolls.record(
        _record(
            magus,
            spell,
            done,
            _score(saga, magus, choice, _terms(saga, values), extra),
            chosen_vigil,
        )
    )
    vis.pay(_pool(saga, magus, values), spent)
    tired = rituals.cost_text(rituals.take_cost(magus, done.fatigue, ended))
    line = _ritual_line(
        cast_as,
        done,
        _against(spell, chosen_vigil),
        f"Casting Score {done.score}, {die_text(done.die)}",
        rituals.vis_text(spent),
        tired,
        _extra_words(extra),
    )
    line += vigil_words
    warped, asks = _warp(saga, gains, rng, aura)
    line = " ".join([line, *warped])
    # What the Ritual did, for those the app keeps; what it changed has the
    # line in its Diary too.
    working: list[str] = []
    did = (
        _did(saga, values, choice, members, done.total, rng, working)
        if done.outcome.cast and not done.botched
        else _Did()
    )
    line = " ".join([line, *did.said(), *ended])
    # Entered dice: the whole line, the Diary's too, ends with who entered them.
    line = table_rolls.marked(line)

    written: list[DiaryEntry | CovenantDiaryEntry] = []

    def write_diary() -> None:
        written[:] = _write_diary(saga, spell, line, members, list(did.done.covenants))

    if did.posted is not None:
        assert not asks, (
            "a Vigil, the only Warping a cast Ritual has, isn't at a Session"
        )
        return table_rolls.Posted(
            notes(escape(line)), did.posted.kept, did.posted.unless_kept, write_diary
        )
    if did.landed is not None:
        target = saga.character(values.get("target"))
        landed = spell_target.result(
            saga,
            target,
            did.landed,
            notes(escape(line), escape(" ".join(working))),
            write_diary,
            _rewritten(written, line, target, did.landed.to_confirm),
        )
        return _asked(saga, asks, rng, aura, landed)
    write_diary()
    return _asked(saga, asks, rng, aura, notes(escape(line)))


def _gains(
    magus: Character, rolls: _Rolled, members: Sequence[Character]
) -> list[rituals.Gain]:
    botched = [(v.magus, v.die) for v in rolls.vigils if v.botched]
    return rituals.warping_gains(magus, rolls.ritual, members, botched)


class _WarpOutcome(NamedTuple):
    said: list[str]
    asks: list[tuple[Character, seasons.Warped]]


def _warp(
    saga: Saga, gains: Sequence[rituals.Gain], rng: random.Random, aura: int
) -> _WarpOutcome:
    said: list[str] = []
    asks: list[tuple[Character, seasons.Warped]] = []
    for gain in gains:
        warping_response.unless_kept(gain.character)
        warped = seasons.add_warping(
            saga,
            gain.character,
            gain.points,
            magical_botch=gain.magical_botch,
            lines=[gain.said()],
        )
        said += warped.lines
        if warped.asks:
            asks.append((gain.character, warped))
        else:
            said += seasons.respond_to_warping(
                saga, gain.character, warped, rng, aura=aura
            )
    return _WarpOutcome(said, asks)


def _asked(
    saga: Saga,
    asks: Sequence[tuple[Character, seasons.Warped]],
    rng: random.Random,
    aura: int,
    told: list[str] | Then,
) -> list[str] | Then:
    if not asks:
        return told
    if isinstance(told, Then):
        return after_ending(told, lambda said: _asked(saga, asks, rng, aura, said))
    return warping_response.asked_in_turn(
        saga, asks, rng, aura=aura, told=told, help_id=HELP_ID
    )


class _Did(NamedTuple):
    """What a cast Ritual did, for those the app keeps: its own effect (the
    Aegis raised), that effect kept on a Table roll, and its effects on a
    target (aims)."""

    done: ritual_effects.Done = ritual_effects.Done()
    posted: table_rolls.Posted | None = None
    landed: spell_target.Settled | None = None

    def said(self) -> list[str]:
        """The sentences that say so, for the line."""
        landed = self.landed.said if self.landed is not None else ""
        return [text for text in (self.done.text, landed) if text]


def _did(
    saga: Saga,
    values: dict[str, Any],
    choice: _Choice,
    members: list[Character],
    total: int,
    rng: random.Random,
    working: list[str],
) -> _Did:
    """Do what the Ritual cast at Casting Total `total` does (ritual_effects),
    or keep it on the Table roll; and land its effects on its target."""
    magus, spell = entering.found(choice.magus), choice.spell
    assert spell is not None
    ritual = ritual_effects.Cast(
        magus,
        spell,
        ritual_effects.penetration(magus, spell, total, choice.known),
        saga.covenant(values.get(AEGIS_COVENANT)),
        _participants(saga, members, values),
        saga.current_year,
        saga.current_season,
    )
    landed = _land(saga, values, ritual, rng, working) if aims(spell) else None
    if table_rolls.posting() and ritual_effects.is_aegis(spell):
        done, posted = _aegis_at_table(saga, choice, ritual)
        return _Did(done, posted, landed)
    return _Did(ritual_effects.apply(ritual), None, landed)


def _land(
    saga: Saga,
    values: dict[str, Any],
    ritual: ritual_effects.Cast,
    rng: random.Random,
    working: list[str],
) -> spell_target.Settled:
    """A cast Ritual's own effects on the target the form names: stopped
    by its Magic Resistance unless the Ritual's Penetration gets through
    (DE p. 221), else landed, waiting or kept as a spell's are
    (spell_target.settle); nothing for no one. The working goes on
    `working`."""
    magus, spell = ritual.caster, ritual.spell
    aura, realm = _terms(saga, values)[:2]
    target = spell_target.target_of(saga, values, spell.form, aura, realm)
    if target is None:
        return spell_target.Settled("")
    why = table_cast.resisted(
        magus, spell, spell.name, target, ritual.penetration, working
    )
    if why:
        return spell_target.Settled(why)
    harms, said = table_cast.landing(
        saga,
        spell,
        spell.name,
        spell.form,
        target,
        table_cast.leaves_of(spell, cast_posts.begun(saga)),
        rng,
        working,
    )
    return spell_target.settle(saga, target.character, harms, said)


def _aegis_at_table(
    saga: Saga, choice: _Choice, ritual: ritual_effects.Cast
) -> tuple[ritual_effects.Done, table_rolls.Posted]:
    """A Table roll's Aegis (ritual_posts): raised now by one at the host
    who may change the covenant, its roll keeping the Aegis it replaced;
    from a seat, or by anyone else, kept waiting for the storyguide."""
    covenant, spell = ritual.covenant, ritual.spell
    aegis = ritual_effects.aegis_from(ritual)
    assert covenant is not None and aegis is not None  # problem()
    if at_table.seat() is None and seat.may_change(saga, covenant):
        did, kept, unless_kept = ritual_posts.raised_now(ritual.caster, covenant, aegis)
        return did, table_rolls.Posted([], kept, unless_kept)
    kept = ritual_posts.waiting_on(
        ritual.caster,
        covenant,
        aegis,
        spell_id=spell.id if choice.known is not None else "",
        tablet_id=choice.tablet.id if choice.tablet is not None else "",
    )
    waits = ritual_effects.Done(
        f"The Aegis of the Hearth on {covenant.name}, level {aegis.level} at "
        f"Penetration {aegis.penetration}, waits for the storyguide to confirm "
        "it in the Chronicle."
    )
    return waits, table_rolls.Posted([], kept)


def _record(
    magus: Character,
    spell: Spell,
    done: rituals.Casting,
    score: Breakdown,
    chosen: _Vigil | None,
) -> roll_record.Roll:
    """The Ritual's roll as the standard card keeps it: against its level,
    or through a Vigil the level the members share (DE p. 213)."""
    level = spell.level or 0
    against = (
        vigil_rules.target(level, len(chosen.members)) if chosen is not None else level
    )
    roll = roll_record.casting_roll(
        magus.name, spell.name, score, done.die, done.total, against=against
    )
    return roll_record.casting_verdict(
        roll,
        cast=done.outcome.cast and not done.botched,
        fatigue=done.fatigue,
        long_term=True,
    )


def _vigil_words(chosen: _Vigil | None, rolls: _Rolled, spell: Spell) -> str:
    """The Vigils' rolls and what they reach, for the line ("" alone)."""
    if chosen is None:
        return ""
    reached = vigil_rules.effective_level(rolls.vigils, spell)
    each = "; ".join(_vigil_text(v) for v in rolls.vigils)
    return (
        f" {each}. The Vigils reach {reached} of the "
        f"{vigil_rules.needed(spell.level or 0)} "
        "the Ritual needs."
    )


def _against(spell: Spell, chosen: _Vigil | None) -> str:
    """What the Ritual was rolled against: its level, or through a Vigil
    that level shared by the members."""
    level = spell.level or 0
    if chosen is None:
        return f"level {level}"
    members = len(chosen.members)
    target = vigil_rules.target(level, members)
    return f"{target} (level {level} shared by {members} members)"


def _ritual_line(
    cast_as: str,
    done: rituals.Casting,
    against: str,
    rolled: str,
    spent: str,
    tired: str,
    extra: str = "",
) -> str:
    """The Ritual's roll and what it cost, in a sentence or two; `extra`
    says how many of the pawns spent were extra (_extra_words)."""
    if done.botched:
        # Its total is 0 (DE p. 213), and a botched Ritual never casts
        # (rules.rituals); what the spell does is the storyguide's (DE p. 227).
        return (
            f"{cast_as} botched ({done.die.botches} zero(es)): {done.total} "
            f"against {against}, not cast; {rolled}. Its {spent} vis is "
            f"spent{extra}, {tired}. {roll_record.BOTCHED}"
        )
    if not done.outcome.cast:
        return (
            f"{cast_as} fails: {done.total} against {against}; "
            f"{rolled}. {_sentence(tired)}, and its {spent} vis spent{extra}."
        )
    return (
        f"{cast_as} is cast: {done.total} against {against}; "
        f"{rolled}. {_sentence(tired)}, and {spent} vis spent{extra}."
    )


def _write_diary(
    saga: Saga,
    spell: Spell,
    line: str,
    members: list[Character],
    covenants: list[Covenant],
) -> list[DiaryEntry | CovenantDiaryEntry]:
    """The casting's line in the Diary of the caster and each Vigil member
    (`members`, the caster first), and of what it changed: the entries
    written, each once."""
    diaries.write(
        saga.current_year,
        saga.current_season,
        f"{TITLE}: {spell.name}",
        line,
        characters=members,
        covenants=covenants,
    )
    records: list[Character | Covenant] = [*members, *covenants]
    return list({id(r.diary[-1]): r.diary[-1] for r in records}.values())


def _rewritten(
    written: list[DiaryEntry | CovenantDiaryEntry],
    line: str,
    target: Character | None,
    harms: Sequence[spell_effects.Harm],
) -> Callable[[str], None]:
    """What the storyguide's Confirm does to the casting's Diary entries
    (`written`), whose `line` said `harms` wait: once confirmed, it says
    what landed instead, so the Diary keeps what happened."""
    name = target.name if target is not None else ""

    def when_confirmed(landed: str) -> None:
        told = spell_effects.told_confirmed(line, name, harms, landed)
        for entry in written:
            entry.details = told

    return when_confirmed


def _participants(
    saga: Saga, members: list[Character], values: dict[str, Any]
) -> list[str]:
    """Who takes part in an Aegis: the caster first, any Vigil members
    (`members`, the caster first), then each one chosen who is still in the
    saga, once."""
    found = [m.id for m in members]
    for character_id in values.get(AEGIS_PARTICIPANTS) or []:
        if character_id not in found and saga.character(character_id) is not None:
            found.append(character_id)
    return found


def cast_form(
    saga: Saga,
    caster: Character,
    *,
    vis_from: str = vis.CHARACTER,
    spell_id: str | None = None,
    aegis_on: Covenant | None = None,
) -> Form:
    """Cast a Ritual, starting on `caster` and `spell_id`; `aegis_on`: the
    Aegis of the Hearth on that covenant (fields)."""
    return table_rolls.rolled(
        saga,
        lambda on, source: _form(on, caster, source, vis_from, spell_id, aegis_on),
        character_id=caster.id,
        where=caster.name,
    )


def _form(
    on: Saga,
    caster: Character,
    source: random.Random,
    vis_from: str,
    spell_id: str | None,
    aegis_on: Covenant | None = None,
) -> Form:
    covenant = on.covenant(aegis_on.id) if aegis_on is not None else None
    return Form(
        TITLE,
        lambda: fields(
            on,
            on.character(caster.id) or caster,
            vis_from=vis_from,
            spell_id=spell_id,
            aegis_on=covenant,
        ),
        lambda values: cast(on, values, source),
        validate=lambda values: problem(on, values),
        live=lambda values: live(on, values),
        save_label="Cast",
        help_id=HELP_ID,
    )


def spell_form(saga: Saga, caster: Character, spell_id: str) -> Form:
    """Cast from a Known Spells row: `caster` casts the Ritual `spell_id`
    they know, all three settled and not shown, so only what's left to
    decide shows. No Casting Tablet: the header's Cast a Ritual has those."""
    fixed = {"caster": caster.id, "cast_from": KNOWN, spell_key(caster): spell_id}
    return table_rolls.rolled(
        saga,
        lambda on, source: settled(
            _form(on, caster, source, vis.CHARACTER, spell_id), fixed
        ),
        character_id=caster.id,
        where=caster.name,
    )


def step(page: Page) -> Command:
    """More's step: the character on show casts, starting on the Ritual
    chosen in their Known Spells, or the laboratory's owner from its vis."""
    saga = page.saga
    if page.character is not None:
        return cast_form(saga, page.character, spell_id=chosen_known_spell(page))
    lab = page.laboratory
    owner = saga.character(lab.owner_id) if lab is not None else None
    if owner is None:
        return Refuse(TITLE, "The laboratory has no owner to cast a Ritual.")
    return cast_form(saga, owner, vis_from=vis.LABORATORY)
