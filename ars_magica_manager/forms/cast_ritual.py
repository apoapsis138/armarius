"""Cast a Ritual (beside Known Spells, and on a laboratory's A Season's
Work): a magus casts one Ritual they know, now, and pays for it at once. The
rules are rules.rituals' (DE pp. 213, 216): a pawn of vis a magnitude, of
the Form first and then the Technique, at most the caster's score in each;
a stress die always, a botch die a pawn and none for a mastered Ritual cast
calmly; long-term Fatigue by the table, a wound past unconsciousness. A
failure or a botch still spends its vis and Fatigue; what a botch does is
the storyguide's. The casting goes in the caster's Diary. A General Ritual
has no level to cast it at yet, so it is refused.
"""

from __future__ import annotations

import random
from collections.abc import MutableMapping
from fractions import Fraction
from typing import Any, NamedTuple

from .. import catalog, chronicle, diaries, seat, table_rolls, vis
from .. import entered_dice as entering
from .. import spells as spl
from ..commands import Command, Form, Refuse, notes
from ..dice_text import die_text
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, KnownSpell, Saga, Spell
from ..rules import casting, dice, house_magic, realms, rituals
from ..rules.breakdown import Breakdown
from ..rules.casting_virtues import incompatible, ritual_vis
from .page import Page

TITLE = "Cast a Ritual"
#: Cast a Ritual's own help page.
HELP_ID = "cast-ritual"


# -- who casts what --


def rituals_known(saga: Saga, magus: Character) -> list[tuple[KnownSpell, Spell]]:
    """The Rituals the magus knows, in their Known Spells' order."""
    found = []
    for known in magus.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        if spell is not None and spell.ritual:
            found.append((known, spell))
    return found


def casters(saga: Saga, first: Character | None = None) -> list[Character]:
    """Everyone who knows a Ritual and whose vis and Fatigue whoever sits
    here may spend, `first` first."""
    found = [
        c
        for c in saga.characters
        if rituals_known(saga, c) and (c is first or seat.may_change(saga, c))
    ]
    if first is not None and first in found:
        found.remove(first)
        found.insert(0, first)
    return found


def spell_key(magus: Character) -> str:
    """The form's field choosing the Ritual `magus` casts."""
    return f"spell_{magus.id}"


def _chosen(
    saga: Saga, values: dict[str, Any]
) -> tuple[Character | None, KnownSpell | None, Spell | None]:
    magus = saga.character(values.get("caster"))
    if magus is None:
        return None, None, None
    spell_id = values.get(spell_key(magus))
    for known, spell in rituals_known(saga, magus):
        if spell.id == spell_id:
            return magus, known, spell
    return magus, None, None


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
    magus, _known, spell = _chosen(saga, values)
    if magus is None or spell is None:
        return {}
    pool = dict(vis.pool_of(saga, magus, values.get("vis_from") or vis.CHARACTER))
    form_vis, technique_vis = _split(magus, spell, pool)
    return {"form_vis": form_vis, "technique_vis": technique_vis}


# -- the form --


def fields(
    saga: Saga, caster: Character, *, vis_from: str = vis.CHARACTER
) -> list[DialogField]:
    """The form, starting on `caster`, their first Ritual and `vis_from`."""
    who = casters(saga, caster) or [caster]
    aura, realm = realms.home_aura(saga, caster)

    def fills(values: dict[str, Any]) -> dict[str, Any]:
        return _suggested(saga, values)

    def caster_fills(values: dict[str, Any]) -> dict[str, Any]:
        # The aura is where the new caster's covenant is.
        magus = saga.character(values.get("caster"))
        if magus is None:
            return {}
        aura, realm = realms.home_aura(saga, magus)
        return {**_suggested(saga, values), "aura": aura, "aura_realm": realm}

    spell_fields = []
    for magus in who:
        known = rituals_known(saga, magus)
        spell_fields.append(
            DialogField(
                spell_key(magus),
                "Ritual",
                "select",
                known[0][1].id if known else None,
                options=[
                    (
                        f"{escape(s.name)} ({escape(spl.shorthand(s))})",
                        s.id,
                    )
                    for _k, s in known
                ],
                hint="A Ritual they know.",
                show_if=lambda values, magus_id=magus.id: (
                    values.get("caster") == magus_id
                ),
                fills=fills,
            )
        )
    first = rituals_known(saga, caster)
    form_vis, technique_vis = (
        _split(caster, first[0][1], dict(vis.pool_of(saga, caster, vis_from)))
        if first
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
        *spell_fields,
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
        ),
        DialogField(
            "vis_from",
            "Vis from",
            "select",
            vis_from,
            options=list(vis.PLACES),
            fills=fills,
        ),
        DialogField(
            "form_vis",
            "Pawns of the Form's vis",
            "int",
            form_vis,
            hint="A pawn a magnitude, drawn from the Form first, then the "
            "Technique, at most the caster's score in each (DE p. 213).",
        ),
        DialogField(
            "technique_vis", "Pawns of the Technique's vis", "int", technique_vis
        ),
        # While a Session is under way the roll is a Table roll, its dice
        # the host's.
        *([] if chronicle.under_way(saga) else entering.dice_fields(saga)),
    ]


def problem(saga: Saga, values: dict[str, Any]) -> str | None:
    """Why the form's values can't be cast, or None."""
    magus, _known, spell = _chosen(saga, values)
    if magus is None:
        return "Choose who casts the Ritual."
    if spell is None:
        return "Choose the Ritual."
    name = escape(spell.name)
    if spell.level is None:
        return (
            f"{name} is a General Ritual, cast at a level its caster knows it "
            "at, and the level a magus knows a General spell at can't be set "
            "yet."
        )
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
    paid = _paid(spell, values)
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
            return f"There are only {have} pawns of {art} vis to pay from."
    return None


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


def _paid(spell: Spell, values: dict[str, Any]) -> dict[str, int]:
    """The pawns of each Art the form pays (Art -> pawns, none of 0)."""
    return {
        art: n
        for art, n in (
            (spell.form, values.get("form_vis") or 0),
            (spell.technique, values.get("technique_vis") or 0),
        )
        if n
    }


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
    magus, known, spell = _chosen(saga, values)
    assert magus is not None and known is not None and spell is not None
    terms = _terms(values)
    score = rituals.ritual_score(
        magus,
        spell.technique,
        spell.form,
        aura=terms.aura,
        aura_realm=terms.aura_realm,
        mastery=known.mastery_score,
        requisites=list(spell.requisites),
        mastery_abilities=casting.mastery_counts(known.mastery_abilities),
    )
    paid = _paid(spell, values)
    pawns = sum(paid.values())
    botches = rituals.botch_dice(
        saga,
        magus,
        vis_pawns=pawns,
        aura=terms.aura,
        aura_realm=terms.aura_realm,
        mastery=known.mastery_score,
        calm=terms.calm,
    )
    botch_words = (
        "no botch dice"
        if not botches
        else f"{botches} botch {'die' if botches == 1 else 'dice'}"
    )
    return (
        f"{total_words(score)}, against level {spell.level}; "
        f"{botch_words}; {pawns} pawns of vis ({paid.get(spell.form, 0)} "
        f"{spell.form}, {paid.get(spell.technique, 0)} {spell.technique})."
    )


def _roll(saga: Saga, values: dict[str, Any], rng: random.Random) -> rituals.Casting:
    """The Ritual's roll alone, changing nothing."""
    magus, known, spell = _chosen(saga, values)
    assert magus is not None and known is not None and spell is not None
    assert spell.level is not None
    terms = _terms(values)
    dice.rolling(rng, f"{magus.name}'s {spell.name}")
    return rituals.cast(
        saga,
        magus,
        spell.technique,
        spell.form,
        spell.level,
        paid_pawns=sum(_paid(spell, values).values()),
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
    entered by hand."""
    magus, _, spell = _chosen(saga, values)
    assert magus is not None and spell is not None
    paid = _paid(spell, values)
    done = _roll(saga, values, rng or table_rolls.dice())
    vis.pay(_pool(saga, magus, values), paid)
    tired = rituals.cost_text(rituals.take_cost(magus, done.fatigue))
    spent = rituals.vis_text(paid)
    cast_as = f"{magus.name}: {spell.name} ({spl.shorthand(spell)})"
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
    diaries.write(
        saga.current_year,
        saga.current_season,
        f"{TITLE}: {spell.name}",
        line,
        characters=[magus],
    )
    return notes(escape(line))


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


def cast_form(saga: Saga, caster: Character, *, vis_from: str = vis.CHARACTER) -> Form:
    return table_rolls.form(
        Form(
            TITLE,
            lambda: fields(saga, caster, vis_from=vis_from),
            lambda values: (
                _cast_entered(saga, values)
                if entering.chosen(values)
                else cast(saga, values)
            ),
            validate=lambda values: problem(saga, values),
            live=lambda values: live(saga, values),
            save_label="Cast",
            help_id=HELP_ID,
        ),
        saga,
        character_id=caster.id,
    )


def step(page: Page) -> Command:
    """More's step: the character on show casts, or the laboratory's
    owner from its vis."""
    saga = page.saga
    if page.character is not None:
        return cast_form(saga, page.character)
    lab = page.laboratory
    owner = saga.character(lab.owner_id) if lab is not None else None
    if owner is None:
        return Refuse(TITLE, "The laboratory has no owner to cast a Ritual.")
    return cast_form(saga, owner, vis_from=vis.LABORATORY)
