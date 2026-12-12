"""Cast a Spell (beside Known Spells): a magus casts a spell at the table,
outside a fight. Formulaic, a spell they know (Rituals have Cast a
Ritual), or Spontaneous, of the Arts and level declared, fatiguing or not;
at no one, at a character of the saga, or at another target whose Magic
Resistance, Soak, Size and Defence are typed. The aura starts on the
playing Scene's (scene_aura), else where the caster is. The rules are
rules.table_cast's: the Casting Total, then Penetration against Magic
Resistance or, for an aimed spell, the aim against Defence, then the
spell's effects where it lands. The caster's Fatigue, and a botch's
Warping (seasons.add_warping), are taken at once; when the Warping
risks Wizard's Twilight the player is asked next whether to resist it or
enter it willingly (warping_response, DE pp. 148, 228), an infernalist
whether to accept Vituperation (RoP: The Infernal p. 95), and any other
answer is rolled at once. The effects on a character
are cast_posts'.

While a Session is under way it is a Table roll (table_rolls.form): the
host draws its dice and keeps it in the Chronicle, with the effects, and
the caster is the one it opened on. A form opened before the Session began
is still cast off the table (table_rolls.posting)."""

from __future__ import annotations

import random
from collections.abc import Sequence
from typing import Any

from .. import (
    arts,
    cast_posts,
    chronicle,
    form_spec,
    scene_aura,
    seasons,
    seat,
    table_rolls,
    warping_response,
)
from .. import entered_dice as entering
from .. import spells as spl
from ..commands import Command, Form, Then, notes
from ..form_spec import DialogField, focus_tick
from ..markup import escape
from ..models import Character, KnownSpell, Saga, Spell
from ..rules import (
    casting_virtues,
    general_spells,
    magical_focus,
    penetration,
    realms,
    rituals,
    spell_effects,
    virtue_states,
)
from ..rules import table_cast as rules
from ..rules.roll_engine import RollContext
from . import spell_target
from .page import Page
from .settled import settled
from .spell_start import chosen_known_spell, start_spell

TITLE = cast_posts.SPELL_ROLL
#: Cast a Spell's own help page.
HELP_ID = "cast-spell"

#: How the spell is cast.
FORMULAIC, SPONTANEOUS = "formulaic", "spontaneous"
HOW = [("Formulaic: a spell they know", FORMULAIC), ("Spontaneous", SPONTANEOUS)]

#: The target choice for one typed in.
OTHER = spell_target.OTHER

NO_CONNECTION = ""


# -- who casts what --


def spells_known(saga: Saga, magus: Character) -> list[tuple[KnownSpell, Spell]]:
    """The Formulaic spells the magus knows (no Rituals), in their Known
    Spells' order."""
    return rituals.formulaic_known(saga, magus)


def casters(saga: Saga, first: Character | None = None) -> list[Character]:
    """Everyone with Arts whose Fatigue whoever sits here may change,
    `first` first."""
    found = [
        c
        for c in saga.characters
        if c.arts and (c is first or seat.may_change(saga, c))
    ]
    if first is not None and first in found:
        found.remove(first)
        found.insert(0, first)
    return found


def spell_key(magus: Character) -> str:
    """The form's field choosing the spell `magus` casts."""
    return f"spell_{magus.id}"


def _spontaneous(values: dict[str, Any]) -> bool:
    return values.get("how") == SPONTANEOUS


def _aim(
    saga: Saga, values: dict[str, Any], caster_id: str, casters: Sequence[str] = ()
) -> dict[str, Any]:
    """The target once the caster, how they cast or their spell changes
    (spell_target.fills)."""
    chosen = None if _spontaneous(values) else _chosen(saga, values)
    return spell_target.fills(values, caster_id, chosen[1] if chosen else None, casters)


def _chosen(saga: Saga, values: dict[str, Any]) -> tuple[KnownSpell, Spell] | None:
    magus = saga.character(values.get("caster"))
    if magus is None:
        return None
    spell_id = values.get(spell_key(magus))
    return next(
        ((k, s) for k, s in spells_known(saga, magus) if s.id == spell_id), None
    )


# -- the form --


def _named(spell: Spell) -> str:
    """A spell as the form lists it (markup)."""
    return f"{escape(spell.name)} ({escape(spl.shorthand(spell))})"


def _spell_fields(
    saga: Saga, who: list[Character], spell_id: str | None = None
) -> list[DialogField]:
    """Each caster's spell choice, shown for them; the first caster's
    starts on `spell_id` when they know it."""
    found: list[DialogField] = []
    for magus in who:
        known = spells_known(saga, magus)
        start = start_spell(known, spell_id if magus is who[0] else None)
        found.append(
            DialogField(
                spell_key(magus),
                "Spell",
                "select",
                start.id if start else None,
                options=[(_named(s), s.id) for _k, s in known],
                hint="A Formulaic spell they know. A Ritual is cast with "
                "Cast a Ritual.",
                show_if=lambda values, magus_id=magus.id: (
                    values.get("caster") == magus_id and not _spontaneous(values)
                ),
                # A Personal spell aims at its caster, and each spell's
                # Focus answer is asked afresh.
                fills=lambda values, magus=magus: {
                    **_aim(saga, values, magus.id),
                    "in_focus": False,
                },
            )
        )
    return found


def _focus_fields(saga: Saga, who: list[Character]) -> list[DialogField]:
    """The "Within my Focus" tick, when one of the casters has a Magical
    Focus, shown when one who has casts a Spontaneous spell or a spell whose
    answer depends on the target (DE p. 94)."""
    focused = {c.id: c for c in who if casting_virtues.has_focus(c)}
    if not focused:
        return []

    def asked(values: dict[str, Any]) -> bool:
        caster = focused.get(values.get("caster") or "")
        if caster is None:
            return False
        if _spontaneous(values):
            return True
        chosen = _chosen(saga, values)
        return chosen is not None and magical_focus.asks(caster, chosen[0])

    return [focus_tick(asked)]


def _below_target(
    target: list[DialogField], rows: list[DialogField]
) -> list[DialogField]:
    """`rows` just below the Target, since whether a spell is within the
    Focus depends on whom it is cast at."""
    at = next(i for i, f in enumerate(target) if f.key == "target") + 1
    return [*target[:at], *rows, *target[at:]]


def fields(
    saga: Saga, caster: Character, *, spell_id: str | None = None
) -> list[DialogField]:
    """The form, starting on `caster` and `spell_id` (their first spell
    unless they know it as a Formulaic spell). At a Session only `caster`
    casts: the roll is theirs in the Chronicle."""
    who = [caster] if chronicle.under_way(saga) else (casters(saga, caster) or [caster])
    aura, realm = scene_aura.aura_now(saga, caster)
    first = start_spell(spells_known(saga, caster), spell_id)

    def caster_fills(values: dict[str, Any]) -> dict[str, Any]:
        magus = saga.character(values.get("caster"))
        if magus is None:
            return {}
        aura, realm = scene_aura.aura_now(saga, magus)
        aim = _aim(saga, values, magus.id, [c.id for c in who])
        # Whether a spell is within the Focus is each caster's own answer.
        return {"aura": aura, "aura_realm": realm, "in_focus": False, **aim}

    def how_fills(values: dict[str, Any]) -> dict[str, Any]:
        return {**_aim(saga, values, values.get("caster") or ""), "in_focus": False}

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
            "how",
            "Cast",
            "select",
            FORMULAIC if spells_known(saga, caster) else SPONTANEOUS,
            options=list(HOW),
            fills=how_fills,
        ),
        *_spell_fields(saga, who, spell_id),
        DialogField(
            "technique",
            "Technique",
            "select",
            "Creo",
            options=[(t, t) for t in arts.TECHNIQUES],
            show_if=_spontaneous,
        ),
        DialogField(
            "form",
            "Form",
            "select",
            "Animal",
            options=[(f, f) for f in arts.FORMS],
            show_if=_spontaneous,
        ),
        DialogField("level", "Level", "int", 5, show_if=_spontaneous),
        DialogField(
            "fatiguing",
            "Fatiguing",
            "check",
            True,
            hint="A fatiguing spell rolls (score + stress die) / 2 for a "
            "Fatigue level; otherwise score / 5, with no die (DE p. 214).",
            show_if=_spontaneous,
        ),
        *_below_target(
            spell_target.fields(saga, start=spell_target.start(caster, first)),
            _focus_fields(saga, who),
        ),
        DialogField(
            "aimed",
            "Aimed",
            "check",
            False,
            hint="An indirect spell, aimed with Perception + Finesse against "
            "Defence and not stopped by Magic Resistance (DE p. 223). A spell "
            "Houses of Hermes: Societates calls indirect is aimed without it.",
            advanced=True,
        ),
        DialogField(
            "arcane",
            "Arcane Connection",
            "select",
            NO_CONNECTION,
            options=[
                ("None", NO_CONNECTION),
                *((name, name) for name in penetration.ARCANE_CONNECTIONS),
            ],
            hint="An Arcane Connection to the target and how long it lasts: "
            "it multiplies the Penetration bonus (DE p. 219).",
            advanced=True,
        ),
        DialogField(
            "aura",
            "Aura",
            "int",
            aura,
            hint="The playing Scene's, or where the caster is, to start.",
            advanced=True,
        ),
        DialogField(
            "aura_realm",
            "Aura realm",
            "select",
            realm,
            options=[(r, r) for r in realms.aura_realms(saga, realm)],
            advanced=True,
        ),
        DialogField(
            "calm",
            "Cast calmly",
            "check",
            False,
            hint="No pressure: a simple die and no botch (DE p. 213).",
            show_if=lambda values: not _spontaneous(values),
        ),
    ]


def problem(saga: Saga, values: dict[str, Any]) -> str | None:
    """Why the form's values can't be cast, or None."""
    values = _quick(saga, values)
    magus = saga.character(values.get("caster"))
    if magus is None:
        return "Choose who casts the spell."
    if _spontaneous(values):
        technique = str(values.get("technique") or "")
        form = str(values.get("form") or "")
        if (values.get("level") or 0) < 1:
            return "A spontaneous spell's level is 1 or more."
        requisites: tuple[str, ...] = ()
    else:
        chosen = _chosen(saga, values)
        if chosen is None:
            return "Choose the spell."
        spell = chosen[1]
        if general_spells.at_no_level(spell):
            return escape(general_spells.not_set_reason(spell.name))
        technique, form = spell.technique, spell.form
        requisites = tuple(spell.requisites)
    if casting_virtues.incompatible(magus, technique, form, requisites):
        return "Incompatible Arts: these Arts can't be used together (DE p. 134)."
    chosen = None if _spontaneous(values) else _chosen(saga, values)
    return spell_target.problem(
        saga, values, magus, chosen[1] if chosen is not None else None
    )


def _quick(saga: Saga, values: dict[str, Any]) -> dict[str, Any]:
    """The form's values as they are cast: an Advanced row hidden (the
    form's Advanced toggle off) or left out of the values counts as the
    form opens it: not aimed, with no Arcane Connection, in the caster's
    aura now (scene_aura). Rows given with Advanced on, or with no toggle
    among the values, are cast as given. Safe to apply twice."""
    hidden = values.get(form_spec.ADVANCED) is False
    taken = [
        k
        for k in ("aimed", "arcane", "aura", "aura_realm")
        if hidden or k not in values
    ]
    if not taken:
        return values
    magus = saga.character(values.get("caster"))
    aura, realm = scene_aura.aura_now(saga, magus) if magus else (0, realms.HERMETIC)
    quick = {
        "aimed": False,
        "arcane": NO_CONNECTION,
        "aura": aura,
        "aura_realm": realm,
    }
    return values | {k: quick[k] for k in taken}


def _aura(values: dict[str, Any]) -> tuple[int, str]:
    """The aura the form's values cast in: its score and realm."""
    return values.get("aura") or 0, values.get("aura_realm") or realms.HERMETIC


def _site(start: RollContext, aura: int, realm: str) -> rules.AuraSite:
    """What the place the caster is at adds to the aura: nothing for an
    aura typed in its place, which may be anywhere."""
    typed_over = (aura, realm) != (start.aura, start.aura_realm)
    if typed_over:
        return rules.PLAIN_SITE
    return rules.AuraSite(start.aura_kind, start.in_regio, start.boundary_dice)


def _target(saga: Saga, values: dict[str, Any], form: str) -> rules.Target | None:
    return spell_target.target_of(saga, values, form, *_aura(values))


def casting(saga: Saga, values: dict[str, Any]) -> rules.Casting:
    """The casting the form's values describe (problem() is None)."""
    values = _quick(saga, values)
    magus = saga.character(values.get("caster"))
    assert magus is not None
    aura, realm = _aura(values)
    arcane = values.get("arcane") or None
    aimed = bool(values.get("aimed"))
    site = _site(scene_aura.roll_context(saga, magus), aura, realm)
    if _spontaneous(values):
        form = str(values.get("form") or "Animal")
        return rules.spontaneous(
            magus,
            str(values.get("technique") or "Creo"),
            form,
            values.get("level") or 0,
            fatiguing=bool(values.get("fatiguing")),
            aura=aura,
            aura_realm=realm,
            site=site,
            arcane_connection=arcane,
            target=_target(saga, values, form),
            aimed=aimed,
            focus=magical_focus.counts(None, bool(values.get("in_focus"))),
        )
    chosen = _chosen(saga, values)
    assert chosen is not None
    known, spell = chosen
    return rules.formulaic(
        magus,
        spell,
        known,
        aura=aura,
        aura_realm=realm,
        site=site,
        arcane_connection=arcane,
        target=_target(saga, values, spell.form),
        aimed=aimed,
        leaves=cast_posts.begun(saga),
        calm=bool(values.get("calm")),
        in_focus=bool(values.get("in_focus")),
    )


def live(saga: Saga, values: dict[str, Any]) -> str:
    """The Casting Score and the level, the Penetration bonus and the
    target's Magic Resistance, or why it can't be cast."""
    why = problem(saga, values)
    if why is not None:
        return why
    c = casting(saga, values)
    score = int(c.score.total)
    if c.spontaneous:
        words = (
            f"(Casting Score {score} + stress die) × ½"
            if c.fatiguing
            else f"Casting Score {score} × ⅕"
        )
    else:
        words = f"Casting Score {score} + {rules.die_named(saga, c)}"
    line = f"{words}, against level {c.level}"
    target = c.target
    if target is not None:
        if c.aimed:
            line += f"; aimed against {escape(target.name)}'s Defence {target.defence}"
        else:
            line += "; " + spell_target.against(
                c.magus, c.spell, target, int(c.penetration.total)
            )
    return line + "."


def _roll(saga: Saga, values: dict[str, Any], rng: random.Random) -> rules.Cast:
    """The spell's roll alone, changing nothing."""
    return rules.cast(saga, casting(saga, values), rng)


def cast(
    saga: Saga, values: dict[str, Any], rng: random.Random | None = None
) -> list[str] | Then:
    """Cast the spell: roll it, take the caster's Fatigue, and settle its
    effects on a character of the saga (cast_posts): at a Session, kept on
    the roll, landed or waiting for the storyguide; elsewhere, landed, or
    ticked first in Spell Effects (CONFIRM_SPELL_EFFECTS). A typed
    target's are only said. A botch's Warping is added; Twilight it risks
    is asked next (a Then, the casting's notes kept with it), and any
    other answer to it rolls from the same dice."""
    values = _quick(saga, values)
    magus = entering.found(saga.character(values.get("caster")))
    rng = rng or table_rolls.dice()
    done = _roll(saga, values, rng)
    if done.roll is not None:
        table_rolls.record(done.roll)
    if done.fatigue:
        spell_effects.apply(spell_effects.Harm(fatigue=done.fatigue), magus)
    working = "; ".join(done.lines)
    said = done.said
    if done.fatigue:
        levels = (
            "a Fatigue level" if done.fatigue == 1 else f"{done.fatigue} Fatigue levels"
        )
        said += f" {magus.name} spends {levels}."
        said = " ".join([said, *virtue_states.end_at_unconscious(magus)])
    if zeros := done.botch_zeros:
        # A botched spell: a Warping Point a zero (DE p. 228), and Twilight
        # at two, or one for a Twilight Prone magus (DE p. 148): the
        # player resists it or enters it willingly, asked next.
        gained = f"{zeros} Warping Point{'s' if zeros != 1 else ''}"
        warping_response.unless_kept(magus)
        warped = seasons.add_warping(
            saga,
            magus,
            zeros,
            magical_botch=True,
            lines=[f"{magus.name} gains {gained} from the botch."],
        )
        said = " ".join([said, *warped.lines])
        told = notes(escape(said), escape(working))
        follow = warping_response.respond_or_ask(
            saga,
            magus,
            warped,
            rng,
            aura=_aura(values)[0],
            told=told,
            help_id=HELP_ID,
        )
        if isinstance(follow, Form):
            # A botched casting lands no effects: nothing else is asked.
            return Then(follow, told=tuple(told))
        said = " ".join([said, *follow])
    target = saga.character(values.get("target")) if done.harms else None
    settled_ = spell_target.settle(saga, target, done.harms, said)
    return spell_target.result(
        saga, target, settled_, notes(escape(settled_.said), escape(working))
    )


def _form(
    on: Saga, caster: Character, source: random.Random, spell_id: str | None
) -> Form:
    return Form(
        TITLE,
        lambda: fields(on, on.character(caster.id) or caster, spell_id=spell_id),
        lambda values: cast(on, values, source),
        validate=lambda values: problem(on, values),
        live=lambda values: live(on, values),
        save_label="Cast",
        help_id=HELP_ID,
    )


def cast_form(saga: Saga, caster: Character, *, spell_id: str | None = None) -> Form:
    return table_rolls.rolled(
        saga,
        lambda on, source: _form(on, caster, source, spell_id),
        character_id=caster.id,
        where=caster.name,
    )


def spell_form(saga: Saga, caster: Character, spell_id: str) -> Form:
    """Cast from a Known Spells row: `caster` casts `spell_id`, both
    settled and not shown, so only what's left to decide shows."""
    fixed = {"caster": caster.id, "how": FORMULAIC, spell_key(caster): spell_id}
    return table_rolls.rolled(
        saga,
        lambda on, source: settled(_form(on, caster, source, spell_id), fixed),
        character_id=caster.id,
        where=caster.name,
    )


def step(page: Page) -> Command:
    """More's step: the character on show casts, starting on the spell
    chosen in their Known Spells."""
    assert page.character is not None
    return cast_form(page.saga, page.character, spell_id=chosen_known_spell(page))
