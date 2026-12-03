"""Cast a Ritual (beside Known Spells, on a laboratory's A Season's Work,
and as Cast on a covenant's Aegis of the Hearth, with the Aegis chosen and
that covenant set: aegis_on, hermetic_works.py): a magus casts one Ritual
they know, now, and pays for it at once. The rules are rules.rituals' (DE
pp. 213, 216): a pawn of vis a magnitude, of the Form first and then the
Technique, at most the caster's score in each; a stress die always, a
botch die a pawn and none for a mastered Ritual cast calmly; long-term
Fatigue by the table, a wound past unconsciousness. A failure or a botch
still spends its vis and Fatigue; what a botch does is the storyguide's.
The casting goes in the caster's Diary. A General Ritual is cast at the
level its Known Spells entry sets, and refused until one is set. A Ritual whose effect the app keeps does it on a success
(rules.ritual_effects): the Aegis of the Hearth asks which covenant it
protects and who takes part, and raises that covenant's Aegis.

Cast from "A Casting Tablet" casts instead from a Ritual tablet the caster,
their laboratory or their covenant holds, if they can read it (Artes
Liberales 1, Latin 4: DE p. 271). The tablet fixes the spell and its vis;
its roll is Stamina + Technique + Form + aura + stress die, with its own
table (DE p. 263): Fatigue even when it works, Warping Points far short of
the level, and a Twilight check at two or more, noted for the storyguide.
"""

from __future__ import annotations

import random
from collections.abc import MutableMapping
from fractions import Fraction
from typing import Any, NamedTuple

from .. import (
    at_table,
    chronicle,
    diaries,
    mobile_covenants,
    ritual_posts,
    seat,
    table_rolls,
    viewing,
    vis,
)
from .. import entered_dice as entering
from .. import spells as spl
from ..commands import Command, Form, Refuse, notes
from ..dice_text import die_text
from ..form_spec import DialogField
from ..markup import escape
from ..models import Book, Character, Covenant, KnownSpell, Laboratory, Saga, Spell
from ..rules import (
    casting,
    dice,
    general_spells,
    house_magic,
    realms,
    ritual_effects,
    rituals,
)
from ..rules.book_seasons import tablet_reading_problem
from ..rules.breakdown import Breakdown
from ..rules.casting_virtues import incompatible, ritual_vis
from . import participants, travel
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


def _pawns(magus: Character, spell: Spell) -> int | None:
    """The pawns the Ritual takes from this caster (None: they can't put
    vis in a casting, or it has no level)."""
    if spell.level is None:
        return None
    return ritual_vis(magus, casting.magnitude(spell.level))


def _split(magus: Character, spell: Spell, pool: dict[str, int]) -> tuple[int, int]:
    """The pawns of Form and of Technique vis a Ritual draws: from `pool`
    when it holds enough, else as the caster's Arts alone would allow."""
    if spell.level is None:
        return 0, 0
    taken = rituals.draw_vis(magus, spell.technique, spell.form, spell.level, pool)
    if taken is None:
        plenty = {spell.form.lower(): 999, spell.technique.lower(): 999}
        taken = (
            rituals.draw_vis(magus, spell.technique, spell.form, spell.level, plenty)
            or {}
        )
    return taken.get(spell.form, 0), taken.get(spell.technique, 0)


def _suggested(saga: Saga, values: dict[str, Any]) -> dict[str, Any]:
    """The vis split for the caster, Ritual and pool now chosen."""
    choice = _chosen(saga, values)
    magus, spell = choice.magus, choice.spell
    if magus is None or spell is None:
        return {}
    pool = dict(vis.pool_of(saga, magus, values.get("vis_from") or vis.CHARACTER))
    form_vis, technique_vis = _split(magus, spell, pool)
    return {"form_vis": form_vis, "technique_vis": technique_vis}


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
    return spell_fields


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
            **_suggested(saga, changed),
            "cast_from": cast_from,
            "vis_from": vis_from,
            "aura": aura,
            "aura_realm": realm,
            AEGIS_COVENANT: protected or magus.covenant_id,
        }

    def known_shown(values: dict[str, Any]) -> bool:
        return not _from_tablet(values)

    spell = _start_known(rituals.rituals_known(saga, caster), spell_id, aegis)
    form_vis, technique_vis = (
        _split(caster, spell, dict(vis.pool_of(saga, caster, vis_from)))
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
            fills=fills,
        ),
        *_spell_fields(saga, who, fills, spell_id, aegis),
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
        *_aegis_fields(saga, protected or caster.covenant_id),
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
        # While a Session is under way the roll is a Table roll, its dice
        # the host's.
        *table_rolls.dice_choice(saga),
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
    if ritual_effects.is_aegis(spell) and (why := _aegis_problem(saga, values)):
        return why
    if why := house_magic.cast_problem(magus, spell):
        return escape(why)
    if incompatible(magus, spell.technique, spell.form, tuple(spell.requisites)):
        return "Incompatible Arts: these Arts can't be used together (DE p. 134)."
    pawns = _pawns(magus, spell)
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
    if any(n < 0 for n in paid.values()):
        return "Pawns of vis can't be fewer than 0."
    if sum(paid.values()) != pawns:
        return (
            f"{name} takes {pawns} pawns of vis, of {spell.form} and {spell.technique}."
        )
    pool = _pool(saga, magus, values)
    for art, n in paid.items():
        cap = rituals.art_cap(magus, art)
        if n > cap:
            return (
                f"At most {cap} pawns of {art} vis: "
                f"{escape(magus.name)}'s score in it (DE p. 213)."
            )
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
    """How the form says the Ritual is cast."""

    aura: int
    aura_realm: str
    calm: bool


def _terms(values: dict[str, Any]) -> _Terms:
    return _Terms(
        values.get("aura") or 0,
        values.get("aura_realm") or realms.HERMETIC,
        bool(values.get("calm")),
    )


def _paid(saga: Saga, choice: _Choice, values: dict[str, Any]) -> dict[str, int]:
    """The pawns of each Art the casting pays (Art -> pawns, none of 0):
    the form's, or the ones a tablet fixes (Form first, from the pool)."""
    spell = choice.spell
    assert spell is not None
    if choice.tablet is not None and choice.magus is not None:
        pool = dict(_pool(saga, choice.magus, values))
        form_vis, technique_vis = _split(choice.magus, spell, pool)
    else:
        form_vis = values.get("form_vis") or 0
        technique_vis = values.get("technique_vis") or 0
    return {
        art: n
        for art, n in ((spell.form, form_vis), (spell.technique, technique_vis))
        if n
    }


def _mastery(choice: _Choice) -> int:
    """The Ritual's Mastery score: none from a tablet."""
    return choice.known.mastery_score if choice.known is not None else 0


def _score(magus: Character, choice: _Choice, terms: _Terms) -> Breakdown:
    """The Casting Total before the die: the Ritual's, or the tablet's."""
    spell = choice.spell
    assert spell is not None
    if choice.known is None:
        return casting.tablet_casting_score(
            magus, spell, aura=terms.aura, aura_realm=terms.aura_realm
        )
    return rituals.ritual_score(
        magus,
        spell.technique,
        spell.form,
        aura=terms.aura,
        aura_realm=terms.aura_realm,
        mastery=choice.known.mastery_score,
        requisites=list(spell.requisites),
        mastery_abilities=casting.mastery_counts(choice.known.mastery_abilities),
    )


def _pool(
    saga: Saga, magus: Character, values: dict[str, Any]
) -> MutableMapping[str, int]:
    return vis.pool_of(saga, magus, values.get("vis_from") or vis.CHARACTER)


def total_words(score: Breakdown) -> str:
    """The Casting Total before the die, with any multiplier (a Deficient
    Art's) that acts on the die too (casting.casting_total)."""
    words = f"Casting Total {int(score.total)} + stress die"
    factor = 1.0
    for line in score.lines:
        if line.multiplier is not None:
            factor *= line.multiplier
    if factor == 1.0:
        return words
    shown = str(Fraction(factor).limit_denominator(100))
    return f"({words}) × {shown}"


def live(saga: Saga, values: dict[str, Any]) -> str:
    """The Casting Total before the die, the level, the botch dice and the
    pawns, or why it can't be cast."""
    why = problem(saga, values)
    if why is not None:
        return why
    choice = _chosen(saga, values)
    magus, spell = choice.magus, choice.spell
    assert magus is not None and spell is not None
    terms = _terms(values)
    paid = _paid(saga, choice, values)
    pawns = sum(paid.values())
    botches = rituals.botch_dice(
        saga,
        magus,
        vis_pawns=pawns,
        aura=terms.aura,
        aura_realm=terms.aura_realm,
        mastery=_mastery(choice),
        calm=terms.calm,
    )
    botch_words = (
        "no botch dice"
        if not botches
        else f"{botches} botch {'die' if botches == 1 else 'dice'}"
    )
    source_words = " from a Casting Tablet" if choice.tablet is not None else ""
    fixed = ", as the tablet fixes" if choice.tablet is not None else ""
    return (
        f"{total_words(_score(magus, choice, terms))}{source_words}, against level "
        f"{spell.level}; {botch_words}; {pawns} pawns of vis "
        f"({paid.get(spell.form, 0)} {spell.form}, "
        f"{paid.get(spell.technique, 0)} {spell.technique}){fixed}."
    )


def _roll(saga: Saga, values: dict[str, Any], rng: random.Random) -> rituals.Casting:
    """The Ritual's roll alone, changing nothing."""
    choice = _chosen(saga, values)
    magus, spell, known = choice.magus, choice.spell, choice.known
    assert magus is not None and spell is not None and spell.level is not None
    terms = _terms(values)
    paid_pawns = sum(_paid(saga, choice, values).values())
    dice.rolling(rng, f"{magus.name}'s {spell.name}")
    if known is None:
        return rituals.cast_tablet(
            saga,
            magus,
            spell,
            paid_pawns=paid_pawns,
            rng=rng,
            aura=terms.aura,
            aura_realm=terms.aura_realm,
        )
    return rituals.cast(
        saga,
        magus,
        spell.technique,
        spell.form,
        spell.level,
        paid_pawns=paid_pawns,
        rng=rng,
        aura=terms.aura,
        aura_realm=terms.aura_realm,
        mastery=known.mastery_score,
        calm=terms.calm,
        requisites=spell.requisites,
        mastery_abilities=casting.mastery_counts(known.mastery_abilities),
    )


def _sentence(text: str) -> str:
    """`text` with its first letter capital, the rest as it is."""
    return text[:1].upper() + text[1:]


def cast(
    saga: Saga,
    values: dict[str, Any],
    rng: random.Random | None = None,
    *,
    entered: bool = False,
) -> list[str]:
    """Cast the Ritual: pay its vis, roll it, take its Fatigue and any
    wound, and write it in the caster's Diary. `entered`: its dice were
    entered by hand. At a Session its Aegis is kept on the roll
    (ritual_posts): raised at once by one who may change the covenant at
    the host, else waiting for the storyguide's Confirm; the Diary is
    written once the roll is kept."""
    choice = _chosen(saga, values)
    magus, spell = choice.magus, choice.spell
    assert magus is not None and spell is not None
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
    paid = _paid(saga, choice, values)
    done = _roll(saga, values, rng or table_rolls.dice())
    vis.pay(_pool(saga, magus, values), paid)
    ended: list[str] = []
    tired = rituals.cost_text(rituals.take_cost(magus, done.fatigue, ended))
    if warped := rituals.take_warping(magus, done.warping):
        tired += f"; {warped}"
    spent = rituals.vis_text(paid)
    cast_as = f"{magus.name}: {spell.name} ({spl.shorthand(spell)})"
    if choice.tablet is not None:
        cast_as += " from a Casting Tablet"
    rolled = entering.marked(
        f"Casting Score {done.score}, {die_text(done.die)}", entered
    )
    if done.botched:
        line = (
            f"{cast_as} botched ({done.die.botches} zero(es)); {rolled}. Its "
            f"{spent} vis is spent, {tired}, and the storyguide decides what "
            "the Ritual did instead."
        )
    elif not done.outcome.cast:
        line = (
            f"{cast_as} fails: {done.total} against level {spell.level}; "
            f"{rolled}. {_sentence(tired)}, and its {spent} vis spent."
        )
    else:
        line = (
            f"{cast_as} is cast: {done.total} against level {spell.level}; "
            f"{rolled}. {_sentence(tired)}, and {spent} vis spent."
        )
    # What the Ritual did, for those the app keeps; what it changed has the
    # line in its Diary too.
    did = ritual_effects.Done()
    posted: table_rolls.Posted | None = None
    if done.outcome.cast and not done.botched:
        ritual = ritual_effects.Cast(
            magus,
            spell,
            ritual_effects.penetration(magus, spell, done.total, choice.known),
            covenant,
            _participants(saga, magus, values),
            saga.current_year,
            saga.current_season,
        )
        if table_rolls.posting() and ritual_effects.is_aegis(spell):
            did, posted = _aegis_at_table(saga, choice, ritual)
        else:
            did = ritual_effects.apply(ritual)
        line += f" {did.text}" if did.text else ""
    line = " ".join([line, *ended])

    def write_diary() -> None:
        diaries.write(
            saga.current_year,
            saga.current_season,
            f"{TITLE}: {spell.name}",
            line,
            characters=[magus],
            covenants=list(did.covenants),
        )

    if posted is not None:
        return table_rolls.Posted(
            notes(escape(line)), posted.kept, posted.unless_kept, write_diary
        )
    write_diary()
    return notes(escape(line))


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


def _participants(saga: Saga, magus: Character, values: dict[str, Any]) -> list[str]:
    """Who takes part in an Aegis: the caster first, then each one chosen
    who is still in the saga, once."""
    found = [magus.id]
    for character_id in values.get(AEGIS_PARTICIPANTS) or []:
        if character_id not in found and saga.character(character_id) is not None:
            found.append(character_id)
    return found


def _cast_entered(saga: Saga, values: dict[str, Any]) -> Any:
    """Cast with the dice the person enters, one at a time."""

    def play(source: random.Random) -> list[str]:
        if chronicle.under_way(saga):  # begun while the dice were entered
            return notes(
                "A Session is under way: its rolls are the host's. Cast the "
                "Ritual again to roll at the table."
            )
        return cast(saga, values, source, entered=True)

    magus = saga.character(values.get("caster"))
    who = magus.name if magus is not None else TITLE
    return entering.entered(
        saga, who, lambda on, source: _roll(on, values, source), play
    )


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
    return table_rolls.form(
        _form(saga, caster, vis_from, spell_id, aegis_on),
        saga,
        character_id=caster.id,
    )


def _form(
    saga: Saga,
    caster: Character,
    vis_from: str,
    spell_id: str | None,
    aegis_on: Covenant | None = None,
) -> Form:
    return Form(
        TITLE,
        lambda: fields(
            saga, caster, vis_from=vis_from, spell_id=spell_id, aegis_on=aegis_on
        ),
        lambda values: (
            _cast_entered(saga, values)
            if entering.chosen(values)
            else cast(saga, values)
        ),
        validate=lambda values: problem(saga, values),
        live=lambda values: live(saga, values),
        save_label="Cast",
        help_id=HELP_ID,
    )


def spell_form(saga: Saga, caster: Character, spell_id: str) -> Form:
    """Cast from a Known Spells row: `caster` casts the Ritual `spell_id`
    they know, all three settled and not shown, so only what's left to
    decide shows. No Casting Tablet: the header's Cast a Ritual has those."""
    fixed = {"caster": caster.id, "cast_from": KNOWN, spell_key(caster): spell_id}
    form = settled(_form(saga, caster, vis.CHARACTER, spell_id), fixed)
    return table_rolls.form(form, saga, character_id=caster.id)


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
