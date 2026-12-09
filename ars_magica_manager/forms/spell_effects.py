"""A spell's effects (ADR 0002) as a list field any spell form can carry,
independent of how it is drawn: what the spell does to whoever it lands
on, each effect added or edited on its own form, whose fields follow its
kind. A Condition's changes to totals are a list of their own inside it,
each on its own small form.

An effect is checked as the catalog's are (models.SpellEffect), so the
form refuses one the catalog would, in words for the player.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

from ..arts import FORMS
from ..commands import Form, picked
from ..form_spec import DialogField, ListEditor, attr, pairs
from ..markup import escape
from ..models import WOUND_SOURCES, Modifier, Spell, SpellEffect
from ..models.traits import (
    CONDITION,
    DAMAGE,
    EFFECT_KINDS,
    FATIGUE,
    HEALABLE,
    HEALING,
    WOUND,
    WOUND_LEVELS,
)
from ..rules.spell_effects import reach
from ..totals import MODIFIER_TYPES, describe_modifier

KEY = "effects"
_KINDS = {
    DAMAGE: "Damage",
    WOUND: "Wound",
    FATIGUE: "Fatigue",
    HEALING: "Healing",
    CONDITION: "Condition",
}
#: The totals a Condition can change: those whose rules read the
#: Conditions on a character (rules.scores.sources), a typed fighter's
#: written-down figures among them.
CONDITION_TOTALS: tuple[str, ...] = (
    "combat_initiative",
    "combat_attack",
    "combat_defense",
    "combat_damage",
    "soak",
    "size",
    "casting_total",
    "spontaneous_total",
    "certamen_total",
    "lab_total",
    "study_total",
    "recovery",
    "aging_roll",
    "botch_dice",
)
#: The fields each kind shows (the rest are hidden and not kept).
_KIND_FIELDS: dict[str, tuple[str, ...]] = {
    DAMAGE: ("amount", "form", "no_soak", "no_armour"),
    WOUND: ("wound",),
    FATIGUE: ("amount",),
    HEALING: ("wound", "amount", "sources"),
    CONDITION: ("condition", "modifiers"),
}
#: A tick for each wound source healing reaches, by its field's key.
_SOURCE_KEYS: dict[str, str] = {f"heals_{s}": s for s in WOUND_SOURCES}


def _kind(values: dict[str, Any]) -> str:
    return values.get("kind") or DAMAGE


def _shown(key: str) -> Any:
    return lambda values: key in _KIND_FIELDS[_kind(values)]


def _sources_shown(values: dict[str, Any]) -> bool:
    """The wound sources show for healing that names a wound."""
    return _kind(values) == HEALING and bool(values.get("wound"))


def _source_fields(existing: SpellEffect | None) -> list[DialogField]:
    """A tick for each wound source healing a wound reaches (none: any)."""
    held = attr(existing, "sources", [])
    return [
        DialogField(
            key,
            f"Heals {source}",
            "check",
            source in held,
            show_if=_sources_shown,
            hint=(
                ""
                if i
                else "Tick where the wounds it heals came from; with none "
                "ticked it heals a wound from any source (DE p. 332)."
            ),
        )
        for i, (key, source) in enumerate(_SOURCE_KEYS.items())
    ]


# --------------------------------------------------- a Condition's changes


def change_row(modifier: Modifier) -> str:
    """A Condition's change to a total, as its list shows it."""
    return describe_modifier(
        modifier.applies_to, modifier.activity, modifier.amount, modifier.multiplier
    )


def change_fields(existing: Modifier | None) -> list[DialogField]:
    """One change a Condition makes: the total and how much. One already
    on a total not offered (a spell loaded from a file) keeps it."""
    total = attr(existing, "applies_to", CONDITION_TOTALS[0])
    totals = CONDITION_TOTALS + (() if total in CONDITION_TOTALS else (total,))
    return [
        DialogField(
            "applies_to",
            "Total",
            "select",
            total,
            options=[(MODIFIER_TYPES.get(k, k), k) for k in totals],
        ),
        DialogField(
            "amount",
            "Change",
            "int",
            int(attr(existing, "amount", 0) or 0),
            hint="Added to the total while the Condition holds; negative takes off.",
        ),
    ]


def _change(existing: Modifier | None, values: dict[str, Any]) -> Modifier:
    """The change from the form; an edited one keeps what the form doesn't
    show (its target)."""
    if existing is None:
        return Modifier(values["applies_to"], amount=values["amount"])
    return replace(existing, applies_to=values["applies_to"], amount=values["amount"])


def change_form(existing: Modifier | None) -> Form:
    """Add or edit one change a Condition makes, picked as a Modifier."""
    return Form(
        "Add a Change" if existing is None else "Edit a Change",
        lambda: change_fields(existing),
        picked(lambda values: _change(existing, values)),
        save_label="Add" if existing is None else "Save",
        validate=lambda values: (
            None if values.get("amount") else "A change adds or takes off 1 or more."
        ),
    )


# -------------------------------------------------------------- one effect


def _level(wound: str) -> str:
    return wound.capitalize()


def row(effect: SpellEffect) -> str:
    """A spell's effect as its list shows it (plain text)."""
    if effect.kind == DAMAGE:
        notes = [
            n
            for n in (
                effect.form,
                "no Soak" if effect.no_soak else "",
                "armour doesn't count" if effect.no_armour else "",
            )
            if n
        ]
        extra = f" ({', '.join(notes)})" if notes else ""
        return f"Damage +{effect.amount}{extra}"
    if effect.kind == WOUND:
        return f"Wound: {_level(effect.wound)}"
    if effect.kind == FATIGUE:
        return f"Fatigue: {effect.amount} level{'s' if effect.amount != 1 else ''}"
    if effect.kind == HEALING:
        if effect.wound:
            article = "an" if effect.wound[0] in "aeiou" else "a"
            reached = reach(effect.sources)
            return f"Heals: {article} {_level(effect.wound)} wound{reached}"
        return f"Heals: +{effect.amount} to Recovery rolls"
    changes = "; ".join(change_row(m) for m in effect.modifiers)
    return f"Condition: {effect.condition}" + (f" ({changes})" if changes else "")


def effect_fields(existing: SpellEffect | None) -> list[DialogField]:
    """One effect: its kind, then only that kind's fields."""
    kind = attr(existing, "kind", DAMAGE)
    return [
        DialogField(
            "kind",
            "Kind",
            "select",
            kind,
            options=[(_KINDS[k], k) for k in EFFECT_KINDS],
            hint="What it does to whoever it lands on (see Spell effects in Help).",
        ),
        DialogField(
            "amount",
            "Amount",
            "int",
            attr(existing, "amount", 0),
            show_if=_shown("amount"),
            hint="Damage: the X of stress die + X. Fatigue: the levels lost. "
            "Healing: a bonus to Recovery rolls, with no wound chosen.",
        ),
        DialogField(
            "form",
            "Soak's Form",
            "select",
            attr(existing, "form", "") or None,
            options=pairs(FORMS),
            allow_blank=True,
            placeholder="(the spell's own Form)",
            show_if=_shown("form"),
            hint="The Form whose Bonus adds to the target's Soak.",
        ),
        DialogField(
            "no_soak",
            "No Soak",
            "check",
            attr(existing, "no_soak", False),
            show_if=_shown("no_soak"),
            hint="Rolled against no Soak at all, as most Perdo damage (DE p. 318).",
        ),
        DialogField(
            "no_armour",
            "Armour doesn't count",
            "check",
            attr(existing, "no_armour", False),
            show_if=_shown("no_armour"),
            hint="Soak leaves out the armour's Protection and keeps the rest, "
            "as Wizard's Icy Grip (DE p. 346).",
        ),
        DialogField(
            "wound",
            "Wound",
            "select",
            attr(existing, "wound", "") or None,
            options=[(_level(w), w) for w in WOUND_LEVELS],
            allow_blank=True,
            placeholder="(choose a wound)",
            show_if=_shown("wound"),
            hint="Wound: inflicted outright. Healing: one wound of that level "
            "healed, or the worst lesser one (Dead can't be healed).",
        ),
        *_source_fields(existing),
        DialogField(
            "condition",
            "Condition",
            "text",
            attr(existing, "condition", ""),
            placeholder="e.g. Slowed",
            show_if=_shown("condition"),
        ),
        DialogField(
            "modifiers",
            "Changes",
            "picker",
            list(attr(existing, "modifiers", [])),
            display=lambda chosen: "; ".join(change_row(m) for m in chosen) or "(none)",
            items=ListEditor(change_row, change_form, "A Condition's changes"),
            show_if=_shown("modifiers"),
            hint="What it changes on the target's totals while it holds.",
        ),
    ]


def _effect_kwargs(values: dict[str, Any]) -> dict[str, Any]:
    """The kind's own fields from `values`, the rest left at their
    defaults."""
    kind = _kind(values)
    own = _KIND_FIELDS[kind]
    parts: dict[str, Any] = {"kind": kind}
    if "amount" in own:
        parts["amount"] = int(values.get("amount") or 0)
    if "form" in own:
        parts["form"] = values.get("form") or ""
    if "no_soak" in own:
        parts["no_soak"] = bool(values.get("no_soak"))
    if "no_armour" in own:
        parts["no_armour"] = bool(values.get("no_armour"))
    if "wound" in own:
        parts["wound"] = values.get("wound") or ""
    if "sources" in own and _sources_shown(values):
        ticked = [s for k, s in _SOURCE_KEYS.items() if values.get(k)]
        # Every source ticked is the same as none: it heals any.
        parts["sources"] = [] if len(ticked) == len(_SOURCE_KEYS) else ticked
    if "condition" in own:
        parts["condition"] = (values.get("condition") or "").strip()
        parts["modifiers"] = list(values.get("modifiers") or [])
    return parts


def effect_problem(values: dict[str, Any]) -> str | None:
    """Why the effect can't be kept, in the player's words (None: it can);
    the catalog's own check (SpellEffect) has the last word."""
    parts = _effect_kwargs(values)
    kind, amount, wound = parts["kind"], parts.get("amount", 0), parts.get("wound")
    if kind == DAMAGE and amount < 0:
        return "Damage is +0 or more."
    if parts.get("no_soak") and parts.get("no_armour"):
        return "Choose No Soak or Armour doesn't count, not both."
    if kind == WOUND and wound not in WOUND_LEVELS:
        return "Choose the wound it inflicts."
    if kind == FATIGUE and amount < 1:
        return "A Fatigue effect takes 1 level or more."
    if kind == HEALING:
        if wound and wound not in HEALABLE:
            return "Dead can't be healed."
        if wound and amount:
            return "Choose the wound it heals or a Recovery bonus, not both."
        if not (wound in HEALABLE or amount >= 1):
            return "Choose the wound it heals, or give a Recovery bonus of 1 or more."
    if kind == CONDITION and not parts["condition"]:
        return "Name the Condition."
    try:
        SpellEffect(**parts)
    except ValueError as why:
        return str(why)
    return None


def effect_form(existing: SpellEffect | None) -> Form:
    """Add or edit one of a spell's effects, picked as a SpellEffect."""
    return Form(
        "Add an Effect" if existing is None else "Edit an Effect",
        lambda: effect_fields(existing),
        picked(lambda values: SpellEffect(**_effect_kwargs(values))),
        save_label="Add" if existing is None else "Save",
        validate=effect_problem,
    )


# ---------------------------------------------------------- the list field


def effects_field(effects: Sequence[SpellEffect], name: str = "") -> DialogField:
    """The list field: the spell's effects, each edited on its own form."""
    return DialogField(
        KEY,
        "Effects",
        "picker",
        list(effects),
        display=lambda chosen: "; ".join(row(e) for e in chosen) or "(none)",
        items=ListEditor(
            row,
            effect_form,
            f"Effects: {escape(name)}" if name else "Effects",
        ),
        hint="What it does to whoever it lands on, in a fight or cast at the "
        "table, once it gets through.",
    )


def keep(spell: Spell, values: dict[str, Any]) -> None:
    """Save the list on `spell`, when the form carried it."""
    if KEY in values:
        spell.effects = list(values[KEY])
