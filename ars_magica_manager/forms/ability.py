"""Abilities, independent of how they are drawn: the form for one
Ability (its xp, with the score it buys shown live, and its Specialty)
and a list of Abilities' Add, Edit and Delete (commands.SectionOps).

Adding chooses the Ability from the catalog first, then names what a
templated one needs ("Craft: (Craft)"), then asks its xp and Specialty.
A character and a familiar share them.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from functools import partial
from typing import Any

from .. import catalog, entry_reading, sourcebooks
from .. import catalog_filters as cf
from .. import sheet_text as st
from ..commands import (
    Choice,
    Choose,
    Command,
    Form,
    PickerKind,
    SectionOps,
    delete,
    not_offered,
)
from ..form_spec import DialogField, attr
from ..handout_layout import Reading
from ..markup import escape
from ..models import Ability, AbilityDef, Character, Familiar, VirtueFlawInstance
from ..models.common import AbilityCategory
from ..rules import creation_access as access
from ..rules import scores
from .virtue import param_fields, params_from


def ability_fields(ability: Ability | None) -> list[DialogField]:
    """An Ability's total xp and Specialty (its name is the form's title)."""
    return [
        DialogField("xp", "XP", "int", attr(ability, "xp", 0)),
        DialogField(
            "specialty",
            "Specialty",
            "text",
            attr(ability, "specialty", None) or "",
            placeholder="e.g. Swords",
        ),
    ]


def ability_problem(values: dict[str, Any]) -> str | None:
    if values["xp"] < 0:
        return "XP can't be negative."
    return None


def ability_from(
    name: str, category: AbilityCategory, values: dict[str, Any]
) -> Ability:
    return Ability(
        name=name,
        category=category,
        xp=values["xp"],
        specialty=values["specialty"] or None,
        xp_table=access.ability_xp_table(name),
    )


def ability_live(
    name: str, virtues_flaws: Sequence[VirtueFlawInstance] = (), note: str = ""
) -> Callable[[dict[str, Any]], str]:
    """The form's live line: the score the xp buys, with the owner's
    Puissant (from `virtues_flaws`); `note` follows it (e.g. how much xp
    the Creation Worksheet gave it)."""
    bonus, _ = scores.ability_bonus(virtues_flaws, name)
    factor = access.ability_factor(name)

    def live(values: dict[str, Any]) -> str:
        score = st.live_score(values["xp"], factor, bonus)
        line = f"{escape(name)}: {score}"
        return f"{line}\n[$text-warning]{escape(note)}[/]" if note else line

    return live


def ability_form(
    name: str,
    ability: Ability | None,
    apply: Callable[[dict[str, Any]], Any],
    virtues_flaws: Sequence[VirtueFlawInstance] = (),
    *,
    save_label: str = "Save",
    note: str = "",
) -> Form:
    """Add or edit the Ability `name`; `apply` gets the form's values
    (ability_from builds the Ability from them)."""
    return Form(
        escape(name),
        lambda: ability_fields(ability),
        apply,
        validate=ability_problem,
        live=ability_live(name, virtues_flaws, note),
        save_label=save_label,
    )


def ability_label(ability: Ability) -> str:
    """An Ability as a row names it (markup): its name, Specialty and
    score."""
    specialty = f" ({escape(ability.specialty)})" if ability.specialty else ""
    return f"{escape(ability.name)}{specialty} {st.score_text(ability.progress)}"


def ability_choice(entry: AbilityDef) -> Choice:
    """A catalog Ability as the Add list offers it; a long one can be read
    in full from the list (ability_read)."""
    needs = catalog.needs_note(entry.name, entry.parameters)
    return Choice(
        escape(f"{catalog.blank_name(entry.name)}  [{entry.category}]{needs}"),
        entry,
        st.ability_entry_text(entry),
        entry.category,
        ability_facets(entry),
        read=ability_read(entry),
    )


def ability_facets(entry: AbilityDef) -> tuple[tuple[str, str], ...]:
    """A catalog Ability's value for each of the Abilities catalog's
    filters (catalog_filters.CATALOGS): its category and each book it
    cites, by title."""
    return (
        (cf.CATEGORY, entry.category),
        *((cf.BOOK, book) for book in sourcebooks.books_in_order(entry.source)),
    )


def ability_page(definition: AbilityDef) -> Reading:
    """The catalog Ability laid out to read in full (entry_reading): the
    page a sheet's Read in full and a picker's both open."""
    return entry_reading.reading(
        catalog.blank_name(definition.name),
        f"{definition.category} Ability",
        "",
        definition.summary,
        definition.description,
        definition.source,
        entry_reading.READ_HELP,
    )


def ability_read(definition: AbilityDef) -> Callable[[], Reading] | None:
    """A picker's Choice.read for the catalog Ability: its page, when it
    is long (entry_reading.is_long); None for a short one."""
    if not entry_reading.is_long(definition.description):
        return None
    return partial(ability_page, definition)


def long_ability(owner: object, index: int | None) -> tuple[AbilityDef, str] | None:
    """The catalog entry of a character's or familiar's Ability at `index`
    (into its Abilities, as a sheet's list gives its rows) and the name
    the owner holds it by (as "Area Lore: Rhine"), when it is long enough
    to read in full; None otherwise."""
    if not isinstance(owner, Character | Familiar):
        return None
    if index is None or not 0 <= index < len(owner.abilities):
        return None
    name = owner.abilities[index].name
    definition = st.ability_definition(name)
    if definition is None or not entry_reading.is_long(definition.description):
        return None
    return definition, name


def abilities_offered(
    held: Sequence[Ability],
    books: sourcebooks.ContentBooks = sourcebooks.ContentBooks.ALL,
) -> list[AbilityDef]:
    """The catalog Abilities an owner holding `held` may add: not one
    already held (a templated one always), from a book in play and not
    hidden in the saga."""
    return [
        entry
        for entry in catalog.abilities_to_offer({a.name for a in held})
        if books.offers(entry.source) and not catalog.hidden(entry)
    ]


def ability_ops(
    abilities: list[Ability],
    virtues_flaws: Sequence[VirtueFlawInstance] = (),
    *,
    books: sourcebooks.ContentBooks = sourcebooks.ContentBooks.ALL,
    note: Callable[[str], str] | None = None,
    only: Collection[str] | None = None,
) -> SectionOps:
    """Add, Edit and Delete for the list `abilities`; `virtues_flaws` are
    its owner's (for Puissant in the live score), `books` the books in
    play and `note` an Ability's note in its Edit form (by its name).
    `only` limits Add to Abilities of those names (a tradition's chapter)."""

    def details(entry: AbilityDef, name: str) -> Form:
        def apply(values: dict[str, Any]) -> None:
            abilities.append(ability_from(name, entry.category, values))

        return ability_form(name, None, apply, virtues_flaws, save_label="Confirm")

    def chosen(entry: AbilityDef) -> Command:
        if not entry.parameters:
            return details(entry, entry.name)
        return Form(
            escape(catalog.blank_name(entry.name)),
            lambda: param_fields(entry.parameters),
            lambda values: details(
                entry,
                catalog.resolve_ability_name(
                    entry, params_from(entry.parameters, values)
                ),
            ),
            save_label="Confirm",
        )

    def edit(index: int) -> Form:
        existing = abilities[index]

        def apply(values: dict[str, Any]) -> None:
            abilities[index] = ability_from(existing.name, existing.category, values)

        return ability_form(
            existing.name,
            existing,
            apply,
            virtues_flaws,
            note=note(existing.name) if note is not None else "",
        )

    return SectionOps(
        add=lambda: Choose(
            "Add an Ability",
            lambda: [
                ability_choice(e)
                for e in abilities_offered(abilities, books)
                if only is None or e.name in only
            ],
            chosen,
            empty="No more Abilities to take.",
            # Show everything: those from a book out of play or hidden here.
            others=lambda: [
                not_offered(ability_choice(e), why)
                for e in catalog.abilities_to_offer({a.name for a in abilities})
                if (only is None or e.name in only)
                and (why := catalog.why_not_offered(e, books))
            ],
            things="Abilities",
            kind=PickerKind.CATALOG,
            picker="add_ability",
            catalog="abilities",
        ),
        edit=edit,
        remove=lambda index: delete(abilities, index, abilities[index].name),
        rows=lambda: [ability_label(a) for a in abilities],
    )
