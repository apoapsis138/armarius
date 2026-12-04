"""A magus's Known Spells, independent of how they are drawn: adding a
spell from every spell there is, editing its Spell Mastery, and deleting
it (commands.SectionOps)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .. import catalog, sourcebooks
from .. import catalog_filters as cf
from .. import spells as spl
from ..arts import FORMS
from ..commands import (
    SPELL_SEARCH_HINT,
    Choice,
    Choose,
    Form,
    PickerKind,
    SectionOps,
    delete,
    facet,
    not_offered,
    picked,
)
from ..form_spec import DialogField, ListEditor, attr
from ..markup import escape
from ..models import Character, KnownSpell, MasteryAbility, Saga, Spell
from ..rules import casting_virtues, general_spells
from . import experimental_effects, spell_effects


def known_spell_name(saga: Saga, known: KnownSpell) -> str:
    """A known spell's name (plain text; its id if it's missing)."""
    spell = catalog.find_spell(saga, known.spell_id)
    return spell.name if spell else f"{known.spell_id} (unknown spell)"


def mastery_ability_row(ability: MasteryAbility) -> str:
    """A Mastery Ability as its list shows it (plain text)."""
    return f"{ability.name} {ability.level}/{ability.xp}"


def mastery_ability_fields(existing: MasteryAbility | None) -> list[DialogField]:
    """One Mastery Ability: its name, level and xp."""
    return [
        DialogField(
            "name",
            "Name",
            "text",
            attr(existing, "name", ""),
            required=True,
            placeholder="e.g. Fast Casting",
            hint="The book's (DE pp. 225-226) or a lineage's: Adaptive, Boosted, "
            "Disguised, Harnessed, Stalwart, Tethered Casting and more (HoH:TL p. "
            "99).",
        ),
        DialogField("level", "Level", "int", attr(existing, "level", 0)),
        DialogField("xp", "XP", "int", attr(existing, "xp", 0)),
    ]


def mastery_ability_title(existing: MasteryAbility | None) -> str:
    return "Add a Mastery Ability" if existing is None else "Edit a Mastery Ability"


def mastery_ability_form(existing: MasteryAbility | None) -> Form:
    """Add or edit one Mastery Ability, picked as a MasteryAbility."""
    return Form(
        mastery_ability_title(existing),
        lambda: mastery_ability_fields(existing),
        picked(lambda values: MasteryAbility(**values)),
        save_label="Add" if existing is None else "Save",
    )


def mastery_fields(
    known: KnownSpell,
    abilities: DialogField | None = None,
    *,
    spell_name: str = "",
) -> list[DialogField]:
    """A known spell's Mastery: its score, its xp and its Mastery
    Abilities. `abilities` is the front-end's own field for the list
    (one that opens a list to add to); by default the list is shown as it
    stands and kept as it is."""
    if abilities is None:
        abilities = DialogField(
            "mastery_abilities",
            "Mastery Abilities",
            "picker",
            list(known.mastery_abilities),
            display=lambda items: (
                "; ".join(mastery_ability_row(a) for a in items) or "(none)"
            ),
            items=ListEditor(
                mastery_ability_row,
                mastery_ability_form,
                f"Mastery Abilities: {escape(spell_name)}"
                if spell_name
                else "Mastery Abilities",
            ),
        )
    return [
        DialogField("mastery_score", "Score", "int", known.mastery_score),
        DialogField("mastery_xp", "XP", "int", known.mastery_xp),
        abilities,
        DialogField(
            "favourite",
            "Favourite",
            "check",
            known.favourite,
            hint="Shown on the cast at a glance, beside the mastered spells.",
        ),
    ]


def known_spell_from(known: KnownSpell, values: dict[str, Any]) -> KnownSpell:
    return KnownSpell(
        spell_id=known.spell_id,
        mastery_score=values["mastery_score"],
        mastery_xp=values["mastery_xp"],
        mastery_abilities=list(
            values.get("mastery_abilities", known.mastery_abilities)
        ),
        favourite=bool(values.get("favourite", known.favourite)),
        in_focus=bool(values.get("in_focus", known.in_focus)),
    )


def focus_fields(character: Character, known: KnownSpell) -> list[DialogField]:
    """The tick for a spell within the magus's Magical Focus, which counts
    its lowest applicable Art again (DE p. 94); none without a Focus."""
    if not casting_virtues.has_focus(character):
        return []
    return [
        DialogField(
            "in_focus",
            "Within the Magical Focus",
            "check",
            known.in_focus,
            hint="Its lowest Art, a requisite's if lower, counts again in its "
            "Casting Total (DE p. 94).",
        )
    ]


def mastery_title(spell_name: str) -> str:
    return f"Mastery: {escape(spell_name)}"


def spell_choices(
    saga: Saga, exclude: set[str], *, in_play: bool = True
) -> list[Choice]:
    """Every spell there is (the catalog, the saga's own, any magus's
    invented spells) but those in `exclude`, in play: its name, Arts and
    where it is from, with its details beside the list. `in_play` False:
    those out of play instead, marked why (for Show everything)."""
    books = sourcebooks.saga_books(saga)
    found = []
    for spell, origin in spl.pickable_spells(saga):
        if spell.id in exclude:
            continue
        why = _not_in_play(saga, spell, origin, books)
        if (not why) != in_play:
            continue
        choice = _spell_choice(saga, spell, origin)
        found.append(not_offered(choice, why) if why else choice)
    # Under the Form headings in the book's order, the saga's own and
    # invented spells among the catalog's.
    rank = {form: i for i, form in enumerate(FORMS)}
    return sorted(found, key=lambda c: rank.get(facet(c, cf.FORM), len(rank)))


def _not_in_play(
    saga: Saga, spell: Spell, origin: str, books: frozenset[str] | None
) -> str:
    """Why a picker leaves the spell out, or "" if it offers it: a catalog
    spell's book out of play; one of the saga's own citing a saga source
    out of play, as Saga Content has it (spells.out_of_play). A magus's
    invented spell is always in play."""
    if origin == spl.SAGA:
        return spl.out_of_play(saga, spell)
    if origin == spell.source and not sourcebooks.in_play(spell.source, books):
        return cf.OUT_OF_PLAY
    return ""


def _spell_choice(saga: Saga, spell: Spell, origin: str) -> Choice:
    """A spell as a picker row: its name, Arts and where it is from. A
    spell of the saga's own ends with its Source column label
    (spells.source_label): the saga source it cites, else "Saga"."""
    shorthand = spl.shorthand(spell)
    row_source = spl.source_label(saga, spell) if origin == spl.SAGA else origin
    return Choice(
        f"{escape(spell.name)}  [dim]{escape(shorthand)}  {escape(row_source)}[/]",
        spell.id,
        spl.detail_text(saga, spell),
        shorthand,
        spl.facets(spell, origin, saga),
    )


def shared_fields(
    saga: Saga, character: Character, spell: Spell | None
) -> list[DialogField]:
    """A spell the magus invented: the Shared tick, which puts it in the
    saga's Spells for anyone to learn; once shared it stays shared."""
    if spell is None:
        return []
    own = spl.invention(saga, character, spell.id)
    if own == "Shared":
        return [DialogField("_shared", "Shared", "info", "Yes, with the whole saga")]
    if own == "Own":
        return [
            DialogField(
                "shared",
                "Shared",
                "check",
                False,
                hint="Puts it in the saga's Spells, where anyone can learn it "
                "or write it up. Once shared, it stays shared.",
            )
        ]
    return []


def editable_spell(saga: Saga, character: Character, spell: Spell | None) -> bool:
    """Whether the spell's own record can be changed from the magus's
    sheet: one they invented, or one of the saga's own (not a catalog
    spell)."""
    if spell is None:
        return False
    return bool(spl.invention(saga, character, spell.id)) or spl.is_own(saga, spell)


def spell_effects_fields(
    saga: Saga, character: Character, spell: Spell | None
) -> list[DialogField]:
    """The spell's effects and its experimental effects, editable when its
    record is (editable_spell); shown on the Mastery form, which is where a
    magus's spell is opened."""
    if spell is None or not editable_spell(saga, character, spell):
        return []
    return [
        spell_effects.effects_field(spell.effects, spell.name),
        experimental_effects.effects_field(spell.experimental_effects, spell.name),
    ]


#: Why a General spell's level can't be saved.
LEVEL_TOO_LOW = "A General spell's level is 1 or more."


def general_level_fields(spell: Spell | None) -> list[DialogField]:
    """A General spell known at no level: the level to know it at, which
    makes the character's own version (spells.set_known_level)."""
    if spell is None or spell.level is not None:
        return []
    return [
        DialogField(
            "level",
            "Level",
            "optint",
            None,
            placeholder="e.g. 15",
            hint="The level of the version they know: any level, usually a "
            "multiple of 5 (DE p. 313). Once set it can't change; another "
            "level is another spell (DE p. 314).",
        )
    ]


def known_already(
    saga: Saga, character: Character, spell: Spell | None, level: int | None
) -> str | None:
    """Why `character` can't learn the General `spell` at `level`: they
    know that version already (None: they don't)."""
    if level is None or not general_spells.at_no_level(spell):
        return None
    version = spl.known_version(saga, character, spell, level)
    if version is None:
        return None
    return f"{escape(character.name)} knows {escape(version.name)} already."


def general_level_problem(
    saga: Saga, character: Character, spell: Spell | None, level: int | None
) -> str | None:
    """Why `spell` can't be known at the level given (None: it can)."""
    if level is not None and level < 1:
        return LEVEL_TOO_LOW
    return known_already(saga, character, spell, level)


def general_level_form(
    saga: Saga, character: Character, spell: Spell, learn: Callable[[int], object]
) -> Form:
    """Learn a General spell: the level they know it at, which makes their
    own version; `learn` learns it at that level."""
    return Form(
        f"Learn {escape(spell.name)} at what level?",
        lambda: general_level_fields(spell),
        lambda values: learn(values["level"]),
        validate=lambda values: (
            LEVEL_TOO_LOW
            if values.get("level") is None
            else general_level_problem(saga, character, spell, values["level"])
        ),
        save_label="Learn",
    )


def known_spell_ops(saga: Saga, character: Character) -> SectionOps:
    """Add, Edit (its Mastery) and Delete for the magus's Known Spells."""
    known = character.spells_known

    def add() -> Choose:
        title = f"Add a spell {escape(character.name)} knows"

        def apply(spell_id: str) -> Form | None:
            spell = catalog.find_spell(saga, spell_id)
            if general_spells.at_no_level(spell):
                return general_level_form(
                    saga,
                    character,
                    spell,
                    lambda level: spl.learn_at_level(saga, character, spell_id, level),
                )
            spl.learn(character, spell_id)
            return None

        # Show everything adds the spells from books out of play; one the
        # magus knows already is never listed, and learn refuses it should
        # it be chosen all the same (a picker left open).
        return Choose(
            title,
            lambda: spell_choices(saga, {k.spell_id for k in known}),
            apply,
            empty="No more spells to learn.",
            others=lambda: spell_choices(
                saga, {k.spell_id for k in known}, in_play=False
            ),
            things="spells",
            search_hint=SPELL_SEARCH_HINT,
            kind=PickerKind.CATALOG,
            picker="add_spell",
            catalog="spells",
        )

    def edit(index: int) -> Form:
        existing = known[index]
        spell = catalog.find_spell(saga, existing.spell_id)
        name = spell.name if spell else existing.spell_id

        def apply(values: dict[str, Any]) -> None:
            known[index] = known_spell_from(existing, values)
            if spell is not None:
                spell_effects.keep(spell, values)
                experimental_effects.keep(spell, values)
            if values.get("shared") and spell in character.invented_spells:
                spl.share_invented_spell(saga, character, spell)
            if values.get("level") is not None:
                known[index] = spl.set_known_level(
                    saga, character, known[index], values["level"]
                )

        return Form(
            mastery_title(name),
            lambda: (
                general_level_fields(spell)
                + mastery_fields(existing)
                + focus_fields(character, existing)
                + spell_effects_fields(saga, character, spell)
                + shared_fields(saga, character, spell)
            ),
            apply,
            validate=lambda values: general_level_problem(
                saga, character, spell, values.get("level")
            ),
        )

    return SectionOps(
        add=add,
        edit=edit,
        remove=lambda index: delete(known, index, known_spell_name(saga, known[index])),
        rows=lambda: [known_spell_name(saga, k) for k in known],
    )
