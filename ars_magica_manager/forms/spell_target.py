"""Whom a spell cast at the table is aimed at, and what its effects then do
there: the part of the form Cast a Spell and Cast a Ritual share. The
target is no one, a character of the saga, or another target whose Magic
Resistance, Soak, Size and Defence are typed. A Personal spell affects
only its caster (DE p. 303), so it starts on them and is refused at anyone
else; on them, their own Magic Resistance doesn't stop it (DE p. 221;
Errata p. 26: rules.penetration). A magus who is the target may lower
their Parma to receive it, unless unconscious (DE p. 221: rules.table_cast).
The effects on a character land, wait
for the storyguide's Confirm, or are kept on the roll at a Session
(cast_posts); a typed target's are only said.

Pattern: a FieldsDialog builder (`fields`), as each form's other `_*_fields`
builders, with the landing beside it so both forms settle effects alike."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from .. import at_table, cast_posts, chronicle, table_rolls
from ..commands import Then
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, Saga, Spell
from ..references import kind_word
from ..rules import body, options, penetration, spell_effects, virtue_states
from ..rules import table_cast as rules

#: The target choice for one typed in.
OTHER = "other"

ShowIf = Callable[[dict[str, Any]], bool]


def other(values: dict[str, Any]) -> bool:
    """Whether the target is one typed in."""
    return values.get("target") == OTHER


def _choices(saga: Saga) -> list[tuple[str, str]]:
    return [
        ("No one", ""),
        *((escape(c.name), c.id) for c in saga.characters),
        ("Another target", OTHER),
    ]


def personal(spell: Spell | None) -> bool:
    """Whether `spell` is of Personal Range."""
    return spell is not None and spell.range == penetration.PERSONAL


def start(caster: Character, spell: Spell | None) -> str:
    """Whom the form starts aimed at: a Personal spell's caster, else no one."""
    return caster.id if personal(spell) else ""


def fills(
    values: dict[str, Any],
    caster_id: str,
    spell: Spell | None,
    casters: Sequence[str] = (),
) -> dict[str, Any]:
    """What choosing `spell` (None: a Spontaneous one) or its caster
    changes: a Personal spell aims at its caster; any other lets go of a
    caster it was left aimed at (`caster_id`, or any of `casters` once the
    caster changes), and keeps a target chosen otherwise."""
    if personal(spell):
        return {"target": caster_id}
    if values.get("target") in {caster_id, *casters}:
        return {"target": ""}
    return {}


def fields(
    saga: Saga,
    *,
    start: str = "",
    shown: ShowIf | None = None,
    defence: bool = True,
) -> list[DialogField]:
    """The target and, for another target, its typed figures: Magic
    Resistance, Soak, Size and (`defence`) Defence against an aimed spell;
    all shown only while `shown` holds."""

    def seen(values: dict[str, Any]) -> bool:
        return shown is None or shown(values)

    def typed(values: dict[str, Any]) -> bool:
        return seen(values) and other(values)

    def magus(values: dict[str, Any]) -> bool:
        return seen(values) and rules.may_lower(_chosen(saga, values))

    found = [
        DialogField(
            "target",
            "Target",
            "select",
            start,
            options=_choices(saga),
            option_kinds={c.id: kind_word(c) for c in saga.characters},
            hint="Whom the spell must penetrate or hit. Another target's "
            "figures are typed below.",
            show_if=seen if shown is not None else None,
        ),
        DialogField(
            "lowered",
            "Lowers their Parma",
            "check",
            False,
            hint="The target concentrates to suppress their Parma and Form "
            "resistance, which leaves them no Magic Resistance at all; an "
            "unconscious magus can't (DE p. 221).",
            show_if=magus,
        ),
        DialogField(
            "resistance",
            "Magic Resistance",
            "optint",
            None,
            hint="Blank for none. A Magic Resistance of 0 still needs a "
            "Penetration of 1 (DE p. 221).",
            show_if=typed,
        ),
        DialogField("soak", "Soak", "int", 0, show_if=typed),
        DialogField("size", "Size", "int", 0, show_if=typed),
    ]
    if defence:
        found.append(
            DialogField(
                "defence",
                "Defence",
                "int",
                0,
                hint="Against a missile: what an aimed spell rolls against.",
                show_if=typed,
            )
        )
    return found


def problem(
    saga: Saga, values: dict[str, Any], caster: Character, spell: Spell | None
) -> str | None:
    """Why the target chosen can't be: a character gone from the saga,
    anyone but its caster for a Personal spell, or a magus who can't lower
    the Parma ticked as lowered. None when it can."""
    target = values.get("target") or ""
    chosen = _chosen(saga, values)
    if target and target != OTHER and chosen is None:
        return "Choose the target again: that character is no longer in the saga."
    if personal(spell) and target and target != caster.id:
        return penetration.ONLY_ITS_CASTER
    if values.get("lowered"):
        return rules.why_not_lowered(chosen)
    return None


def _chosen(saga: Saga, values: dict[str, Any]) -> Character | None:
    """The saga character the form aims at, or None."""
    target = values.get("target") or ""
    return saga.character(target) if target and target != OTHER else None


def target_of(
    saga: Saga, values: dict[str, Any], form: str, aura: int, realm: str
) -> rules.Target | None:
    """The target the form's values name (None: no one). A tick on Lowers
    their Parma left on from another target counts only for a magus
    (rules.character_target)."""
    if other(values):
        return rules.Target(
            "The target",
            values.get("resistance"),
            values.get("soak") or 0,
            values.get("size") or 0,
            values.get("defence") or 0,
        )
    character = _chosen(saga, values)
    if character is None:
        return None
    return rules.character_target(
        saga, character, form, aura, realm, lowered=bool(values.get("lowered"))
    )


def against(
    caster: Character, spell: Spell | None, target: rules.Target, bonus: int
) -> str:
    """The live line's words for the Penetration to come (markup)."""
    if spell is not None and penetration.personal_on_caster(
        spell.range, caster, target.character
    ):
        return escape(penetration.own_resistance_note(spell.name, caster)).rstrip(".")
    return (
        f"Penetration bonus {bonus} against "
        f"{escape(target.name)}'s {rules.against(target.resistance)}"
    )


@dataclass
class Settled:
    """The effects on a character, settled: the sentence that says what
    they did; at a Session, what the roll keeps of them (and how to take
    back what landed if it isn't kept); off the table with
    CONFIRM_SPELL_EFFECTS on, those the storyguide ticks first."""

    said: str
    kept: chronicle.FormRollKept | None = None
    unless_kept: Callable[[], None] = field(default=lambda: None)
    to_confirm: list[spell_effects.Harm] = field(default_factory=list)


def settle(
    saga: Saga,
    target: Character | None,
    harms: Sequence[spell_effects.Harm],
    said: str,
) -> Settled:
    """Settle `harms` on `target`, whom `said` names with each: off the
    table, landed now or left for the storyguide to tick; at a Session,
    kept on the roll, landed or waiting (always waiting from a seat). A
    typed target's (None) are only said."""
    if target is None or not harms:
        return Settled(said)
    if not table_rolls.posting():
        if options.is_on(saga, options.CONFIRM_SPELL_EFFECTS):
            said = spell_effects.told_waiting(said, target.name, harms)
            return Settled(said, to_confirm=list(harms))
        when = body.today(saga)
        applied = [spell_effects.apply(harm, target, when) for harm in harms]
        said = spell_effects.retold(said, target.name, harms, applied)
        return Settled(" ".join([said, *virtue_states.end_at_unconscious(target)]))
    # A Table roll: the effects are kept on it. A seat's always wait for the
    # storyguide, who checks them.
    kept = (
        cast_posts.waiting_on(target, harms)
        if at_table.seat() is not None
        else cast_posts.settle(saga, target, harms)
    )
    held = list(target.conditions)
    if "pending" in kept:
        said += " The storyguide confirms its effects in the Chronicle."
    else:
        said = spell_effects.retold(said, target.name, harms, kept.get("applied", []))
        said = " ".join([said, *virtue_states.end_at_unconscious(target)])

    def unless_kept() -> None:
        """The roll refused: its effects don't land, nor what they ended."""
        cast_posts.take_back(saga, kept.get("applied", []))
        target.conditions = held

    return Settled(said, kept, unless_kept)


def result(
    saga: Saga,
    target: Character | None,
    settled: Settled,
    lines: list[str],
    when_kept: Callable[[], None] = lambda: None,
    when_confirmed: Callable[[str], None] = lambda _landed: None,
) -> list[str] | Then:
    """What the form ends with once `settled`: its notes `lines`, kept on
    the roll at a Session (`when_kept` once it is), or followed by the
    storyguide's ticks (`when_confirmed` told what landed once they are
    confirmed); `when_kept` is done at once off the table."""
    if settled.kept is not None:
        return table_rolls.Posted(lines, settled.kept, settled.unless_kept, when_kept)
    when_kept()
    if target is not None and settled.to_confirm:
        return Then(
            cast_posts.effects_form(
                saga,
                target,
                settled.to_confirm,
                lines,
                None,
                when_confirmed=when_confirmed,
            )
        )
    return lines
