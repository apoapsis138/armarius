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
from typing import Any

from .. import (
    arts,
    at_table,
    cast_posts,
    catalog,
    chronicle,
    scene_aura,
    seasons,
    seat,
    table_rolls,
)
from .. import entered_dice as entering
from .. import spells as spl
from ..commands import Command, Form, Then, notes
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, KnownSpell, Saga, Spell
from ..rules import (
    casting_virtues,
    general_spells,
    options,
    penetration,
    realms,
    spell_effects,
    virtue_states,
)
from ..rules import table_cast as rules
from . import warping_response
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
OTHER = "other"

NO_CONNECTION = ""


# -- who casts what --


def spells_known(saga: Saga, magus: Character) -> list[tuple[KnownSpell, Spell]]:
    """The Formulaic spells the magus knows (no Rituals), in their Known
    Spells' order."""
    found = []
    for known in magus.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        if spell is not None and not spell.ritual:
            found.append((known, spell))
    return found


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


def _other(values: dict[str, Any]) -> bool:
    return values.get("target") == OTHER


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
            )
        )
    return found


def _targets(saga: Saga) -> list[tuple[str, str]]:
    return [
        ("No one", ""),
        *((escape(c.name), c.id) for c in saga.characters),
        ("Another target", OTHER),
    ]


def fields(
    saga: Saga, caster: Character, *, spell_id: str | None = None
) -> list[DialogField]:
    """The form, starting on `caster` and `spell_id` (their first spell
    unless they know it as a Formulaic spell). At a Session only `caster`
    casts: the roll is theirs in the Chronicle."""
    who = [caster] if chronicle.under_way(saga) else (casters(saga, caster) or [caster])
    aura, realm = scene_aura.aura_now(saga, caster)

    def caster_fills(values: dict[str, Any]) -> dict[str, Any]:
        magus = saga.character(values.get("caster"))
        if magus is None:
            return {}
        aura, realm = scene_aura.aura_now(saga, magus)
        return {"aura": aura, "aura_realm": realm}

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
        ),
        *_spell_fields(saga, who, spell_id),
        DialogField(
            "technique",
            "Technique",
            "select",
            arts.TECHNIQUES[0],
            options=[(t, t) for t in arts.TECHNIQUES],
            show_if=_spontaneous,
        ),
        DialogField(
            "form",
            "Form",
            "select",
            arts.FORMS[0],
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
        DialogField(
            "target",
            "Target",
            "select",
            "",
            options=_targets(saga),
            hint="Whom the spell must penetrate or hit. Another target's "
            "figures are typed below.",
        ),
        DialogField(
            "resistance",
            "Magic Resistance",
            "optint",
            None,
            hint="Blank for none. A Magic Resistance of 0 still needs a "
            "Penetration of 1 (DE p. 221).",
            show_if=_other,
        ),
        DialogField("soak", "Soak", "int", 0, show_if=_other),
        DialogField("size", "Size", "int", 0, show_if=_other),
        DialogField(
            "defence",
            "Defence",
            "int",
            0,
            hint="Against a missile: what an aimed spell rolls against.",
            show_if=_other,
        ),
        DialogField(
            "aimed",
            "Aimed",
            "check",
            False,
            hint="An indirect spell, aimed with Perception + Finesse against "
            "Defence and not stopped by Magic Resistance (DE p. 223). A spell "
            "Houses of Hermes: Societates calls indirect is aimed without it.",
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
        ),
        DialogField(
            "aura",
            "Aura",
            "int",
            aura,
            hint="The playing Scene's, or where the caster is, to start.",
        ),
        DialogField(
            "aura_realm",
            "Aura realm",
            "select",
            realm,
            options=[(r, r) for r in realms.aura_realms(saga, realm)],
        ),
    ]


def problem(saga: Saga, values: dict[str, Any]) -> str | None:
    """Why the form's values can't be cast, or None."""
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
    target = values.get("target") or ""
    if target and target != OTHER and saga.character(target) is None:
        return "Choose the target again: that character is no longer in the saga."
    return None


def _aura(values: dict[str, Any]) -> tuple[int, str]:
    """The aura the form's values cast in: its score and realm."""
    return values.get("aura") or 0, values.get("aura_realm") or realms.HERMETIC


def _target(saga: Saga, values: dict[str, Any], form: str) -> rules.Target | None:
    aura, realm = _aura(values)
    target = values.get("target") or ""
    if target == OTHER:
        return rules.Target(
            "The target",
            values.get("resistance"),
            values.get("soak") or 0,
            values.get("size") or 0,
            values.get("defence") or 0,
        )
    character = saga.character(target) if target else None
    if character is None:
        return None
    return rules.character_target(saga, character, form, aura, realm)


def casting(saga: Saga, values: dict[str, Any]) -> rules.Casting:
    """The casting the form's values describe (problem() is None)."""
    magus = saga.character(values.get("caster"))
    assert magus is not None
    aura, realm = _aura(values)
    arcane = values.get("arcane") or None
    aimed = bool(values.get("aimed"))
    kind = realms.kind_of_aura(saga, magus, aura, realm)
    if _spontaneous(values):
        form = str(values.get("form") or arts.FORMS[0])
        return rules.spontaneous(
            magus,
            str(values.get("technique") or arts.TECHNIQUES[0]),
            form,
            values.get("level") or 0,
            fatiguing=bool(values.get("fatiguing")),
            aura=aura,
            aura_realm=realm,
            aura_kind=kind,
            arcane_connection=arcane,
            target=_target(saga, values, form),
            aimed=aimed,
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
        aura_kind=kind,
        arcane_connection=arcane,
        target=_target(saga, values, spell.form),
        aimed=aimed,
        leaves=cast_posts.begun(saga),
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
        words = f"Casting Score {score} + stress die"
    line = f"{words}, against level {c.level}"
    target = c.target
    if target is not None:
        if c.aimed:
            line += f"; aimed against {escape(target.name)}'s Defence {target.defence}"
        else:
            line += (
                f"; Penetration bonus {int(c.penetration.total)} against "
                f"{escape(target.name)}'s {rules.against(target.resistance)}"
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
    if target is None:
        return notes(escape(said), escape(working))
    if not table_rolls.posting():
        if options.is_on(saga, options.CONFIRM_SPELL_EFFECTS):
            told = notes(escape(said), escape(working))
            return Then(cast_posts.effects_form(saga, target, done.harms, told, None))
        applied = [spell_effects.apply(harm, target) for harm in done.harms]
        said = spell_effects.retold(said, target.name, done.harms, applied)
        said = " ".join([said, *virtue_states.end_at_unconscious(target)])
        return notes(escape(said), escape(working))
    # A Table roll: the effects are kept on it. A seat's always wait for the
    # storyguide, who checks them.
    kept = (
        cast_posts.waiting_on(target, done.harms)
        if at_table.seat() is not None
        else cast_posts.settle(saga, target, done.harms)
    )
    held = list(target.conditions)
    if "pending" in kept:
        said += " The storyguide confirms its effects in the Chronicle."
    else:
        said = spell_effects.retold(
            said, target.name, done.harms, kept.get("applied", [])
        )
        said = " ".join([said, *virtue_states.end_at_unconscious(target)])

    def unless_kept() -> None:
        """The roll refused: its effects don't land, nor what they ended."""
        cast_posts.take_back(saga, kept.get("applied", []))
        target.conditions = held

    return table_rolls.Posted(notes(escape(said), escape(working)), kept, unless_kept)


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
