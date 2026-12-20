"""Virtues and Flaws, independent of how they are drawn: adding one from
the catalog (choose it, then fill in what it names: "Affinity with
{art}"), changing what it names, and deleting one, for a character, a
familiar or a laboratory (commands.SectionOps). Which Virtue it is can't
be changed: that is a delete and an add.

A character and a familiar choose from the character catalog, each entry
checked against who is choosing (VirtueFlawChooser) and what
they hold already; a character's Great or Poor (Characteristic) moves
the Characteristic it names as it is added, changed or deleted. A laboratory
chooses from its own catalog (ArM5 Covenants, Chapter 9); deleting a
Feature Virtue takes its Feature too.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from dataclasses import replace
from functools import partial
from typing import Any, get_args

from .. import catalog, entry_reading, sourcebooks
from .. import catalog_filters as cf
from .. import laboratories as lab_rules
from .. import sheet_text as st
from ..arts import ARTS, FORMS, TECHNIQUES
from ..commands import (
    BatchPick,
    Choice,
    Choose,
    Command,
    Confirm,
    Form,
    Picked,
    PickerKind,
    Refuse,
    SectionOps,
    not_offered,
)
from ..form_spec import DialogField, pairs
from ..handout_layout import Reading
from ..markup import escape, markdown_text
from ..models import (
    FOCUS_FLAWS,
    Character,
    CovenantBoonHookDef,
    Creature,
    Familiar,
    Laboratory,
    LabVirtueFlawDef,
    Saga,
    VirtueFlawDef,
    VirtueFlawInstance,
    link_unlinked_features,
    new_instance_id,
)
from ..models.checked import ordered
from ..models.common import Realm
from ..models.definitions import BlankChoice, RollCharacteristic
from ..rules import (
    creation_access,
    faerie_sympathy,
    magical_focus,
    schools,
    vf_change,
    virtue_states,
)
from ..rules import creation_characteristics as cch
from ..rules import hedge_casting as hc
from ..rules.vf_eligibility import VirtueFlawChooser
from ..sections import CHARACTER_VF_SIDES, FAMILIAR_VF_SIDES

Owner = Character | Familiar | Creature | Laboratory

#: The eight Characteristics, as a Virtue or Flaw's {characteristic}.
CHARACTERISTIC_NAMES: tuple[RollCharacteristic, ...] = get_args(RollCharacteristic)

#: The four realms, as a Virtue or Flaw's {realm}.
REALM_NAMES: tuple[Realm, ...] = ordered(
    Realm, ("Divine", "Faerie", "Infernal", "Magic")
)

#: The kinds of Faerie Blood (the Definitive Edition's and Realms of
#: Power: Faerie's), as a {blood}.
BLOOD_NAMES: tuple[str, ...] = (
    "Bee King",
    "Bloodcap",
    "Brownie",
    "Dwarf",
    "Ettin",
    "Faerie God",
    "Ghul",
    "Goblin",
    "Huldra",
    "Nymph",
    "Padfoot",
    "Satyr",
    "Selkie",
    "Sidhe",
    "Spinnen",
    "Undine",
    # A Faerie God's blood naming its Olympian (The Sundered Eagle p. 127).
    *(f"Faerie God: {god}" for god in faerie_sympathy.OLYMPIANS),
)

#: The group of Abilities or the Lore a Virtue or Flaw opens, by the
#: parameter that names it and the entry's id (creation_access.ONE_GROUP
#: and ONE_LORE).
ONE_OF: dict[BlankChoice, dict[str, tuple[str, ...]]] = {
    "ability_group": creation_access.ONE_GROUP,
    "lore": creation_access.ONE_LORE,
}

#: Parameters that may be left blank: (label, placeholder).
OPTIONAL_PARAMS: dict[str, tuple[str, str]] = {
    "arts": (
        "The Arts it spans",
        "e.g. Corpus, Mentem (blank: tick it on each plan)",
    ),
    "school": (
        "Where (Art & Academe p. 79)",
        "(blank: no school's limits)",
    ),
    "since": (
        "Ages twice as fast since (year)",
        "blank: since birth",
    ),
    "favored": (
        "Favoured Craft or Profession",
        "Dwarf or Brownie Blood only, e.g. Craft: Smith",
    ),
    "chosen": (
        "Its five Abilities",
        "e.g. Athletics, Awareness, Brawl, Hunt, Survival",
    ),
    "connected": (
        "Its three connected Abilities",
        "e.g. Magic Lore, Dominion Lore, Premonitions",
    ),
    "bonus": (
        "Damage bonus (up to +5)",
        "nominated before each combat; above +2 it shows",
    ),
    "status": (
        "Posing as of lower status",
        "lower, to halve the second household's cost",
    ),
    "ability_group": (
        "The group of Abilities it opens",
        "(blank: any of the groups it allows)",
    ),
    "lore": (
        "The Lore it opens",
        "(blank: either)",
    ),
    "detail": (
        "What it is",
        "e.g. spiders; for Obsessed, Gold (Greedy) counts toward a sin",
    ),
}

#: An Add list's title, by the side it lists (None: both).
ADD_TITLES: dict[str | None, str] = {
    "Virtue": "Add a Virtue",
    "Flaw": "Add a Flaw",
    None: "Add a Virtue or Flaw",
}
#: What each side's Add picker lists, as its search prompt names it.
ADD_THINGS: dict[str | None, str] = {
    "Virtue": "Virtues",
    "Flaw": "Flaws",
    None: "Virtues and Flaws",
}
#: What each side's empty Add picker says.
NONE_LEFT: dict[str | None, str] = {
    "Virtue": "No more Virtues to take.",
    "Flaw": "No more Flaws to take.",
    None: "No more Virtues or Flaws to take.",
}


def param_choices(
    entry: VirtueFlawDef | CovenantBoonHookDef,
    taken: Sequence[VirtueFlawInstance] = (),
    own_abilities: Sequence[str] = (),
) -> dict[str, list[tuple[str, str]]]:
    """The valid values of each of `entry`'s parameters that name a
    Characteristic, an Ability, an Art, a Technique, a Form, a realm or a
    kind of Faerie Blood,
    as (label, stored value) pairs; other parameters are typed. A value
    the character already holds this Virtue or Flaw for, as often as the
    book allows, is left out (a Boon or Hook may be taken again freely)."""
    named: dict[str, Sequence[str]] = {
        "characteristic": CHARACTERISTIC_NAMES,
        "art": ARTS,
        "technique": TECHNIQUES,
        "form": FORMS,
        "realm": REALM_NAMES,
        "blood": BLOOD_NAMES,
        # Educated's school sets the Limits of Education.
        "school": schools.NAMES,
        # A natural weapon's Quality or Inferiority names the weapon.
        "weapon": list(
            dict.fromkeys(
                w.name
                for w in catalog.load_weapon_catalog()
                if w.cost is None and w.attack is not None
            )
        ),
    }
    found: dict[str, list[tuple[str, str]]] = {}
    for param in entry.parameters:
        if param == "ability":
            listed = {
                d.name for d in catalog.load_ability_catalog() if not d.parameters
            }
            choices: Sequence[str] = sorted(listed | set(own_abilities))
        elif param in named:
            choices = named[param]
        elif param in ONE_OF and entry.id in ONE_OF[param]:
            choices = ONE_OF[param][entry.id]
        else:
            continue
        single = len(entry.parameters) == 1 and isinstance(entry, VirtueFlawDef)
        found[param] = [
            (escape(name), name.lower())
            for name in choices
            if not single
            or not isinstance(entry, VirtueFlawDef)
            or not catalog.virtue_flaw_repeat_refusal(
                entry, taken, {param: name.lower()}
            )
        ]
    return found


def param_fields(
    parameters: Sequence[str],
    choices: dict[str, list[tuple[str, str]]] | None = None,
    current: dict[str, str] | None = None,
    *,
    entry_id: str = "",
) -> list[DialogField]:
    """Fill in a catalog entry's {placeholders} ("Affinity with {art}"): a
    parameter with `choices` is picked from them; the rest are typed, with
    the entry's own hint where it has one (TYPED_ENTRY_HINTS). `current`
    holds what an instance names now, for changing it. params_from reads
    the values."""
    choices = choices or {}
    current = current or {}

    def field(param: str) -> DialogField:
        if param in choices:
            optional = OPTIONAL_PARAMS.get(param)
            return DialogField(
                param,
                optional[0] if optional else param.title(),
                "select",
                current.get(param) or None,
                options=choices[param],
                required=optional is None,
                allow_blank=True,
                placeholder=optional[1] if optional else f"(choose the {param})",
            )
        if param in OPTIONAL_PARAMS:
            label, hint = OPTIONAL_PARAMS[param]
            return DialogField(
                param, label, "text", current.get(param, ""), placeholder=hint
            )
        value = current.get(param, "")
        return DialogField(
            param,
            param.title(),
            "text",
            value if param in catalog.AS_TYPED_CHOICES else value.title(),
            required=True,
            placeholder=TYPED_HINTS.get(param, "e.g. Creo"),
            hint=TYPED_ENTRY_HINTS.get((entry_id, param), ""),
        )

    return [field(param) for param in parameters]


#: A typed Choice's placeholder, where "e.g. Creo" would mislead.
TYPED_HINTS: dict[str, str] = {
    "power": "e.g. Drown",
    "focus": "e.g. Fire, or Crafter of Herbam",
    "runes": "e.g. Fehu, Uruz, Thurisaz",
}

#: What a typed Choice of one entry does, under its field.
TYPED_ENTRY_HINTS: dict[tuple[str, str], str] = {
    (hc.MINOR_DEFICIENCY, "runes"): (
        "Three runes: a script with one of them casts at half. One rune: it "
        "can't be used at all (Hedge Magic RE p. 123)."
    ),
    (hc.MAJOR_DEFICIENCY, "runes"): (
        "An aett, all eight of its runes: a script with one of them casts at "
        "half. Three runes: they can't be used at all (Hedge Magic RE pp. "
        "122-123)."
    ),
}


def params_from(parameters: Sequence[str], values: dict[str, Any]) -> dict[str, str]:
    """{parameter: value} from param_fields' values, as an entry keeps
    them (catalog.stored_choice)."""
    return {
        param: catalog.stored_choice(param, values.get(param) or "")
        for param in parameters
    }


def lab_needs_input(entry: LabVirtueFlawDef) -> bool:
    """Whether adding the laboratory Virtue or Flaw asks for anything: a
    Specialization to choose, or what its effect is read from."""
    return bool(entry.choices or entry.parameters)


def lab_param_fields(
    saga: Saga | None,
    lab: Laboratory | None,
    entry: LabVirtueFlawDef,
    current: dict[str, str] | None = None,
) -> list[DialogField]:
    """What adding a laboratory Virtue or Flaw asks for: its Specialization
    (lab_choice_fields), and for one whose effect is read from an
    Intelligence, the servant (one of the saga's grogs, whose Intelligence
    is then used) or the Intelligence typed in. `current` holds what an
    instance names now, for changing it. lab_params_from reads the
    values."""
    current = current or {}
    fields = lab_choice_fields(entry, current)
    grogs = servant_options(saga, lab) if "servant" in entry.parameters else []
    if grogs:
        fields.append(
            DialogField(
                "servant",
                "Servant",
                "select",
                current.get("servant") or None,
                options=grogs,
                allow_blank=True,
                placeholder="(none: type the Intelligence)",
                hint="A grog of the saga: their Intelligence is used, and follows "
                "any change to their sheet.",
            )
        )
    if "intelligence" in entry.parameters:
        whose = "the servant's" if "servant" in entry.parameters else "the creature's"
        divisor = max(
            (m.amount_divisor for m in entry.characteristic_readings), default=1
        )
        fields.append(
            DialogField(
                "intelligence",
                "Intelligence",
                "optint",
                _int_or_none(current.get("intelligence")),
                hint=f"{whose[0].upper()}{whose[1:]} Intelligence; Safety "
                + ("+half of it, rounded up." if divisor == 2 else "+that much."),
                show_if=(lambda values: not values.get("servant")) if grogs else None,
            )
        )
    if "cost" in entry.parameters:
        fields.append(
            DialogField(
                "cost",
                "What it costs",
                "select",
                current.get("cost") or None,
                options=[("+1 Upkeep", "Upkeep"), ("-1 Health", "Health")],
                required=True,
                allow_blank=True,
                placeholder="(choose)",
            )
        )
    if "illusory" in entry.parameters:
        fields.append(
            DialogField(
                "illusory",
                "The Virtue that is an illusion",
                "select",
                current.get("illusory") or None,
                options=illusion_options(lab),
                allow_blank=True,
                placeholder="(not yet chosen)",
                hint="It has no effect (DE p. 296).",
            )
        )
    return fields


def illusion_options(lab: Laboratory | None) -> list[tuple[str, str]]:
    """The lab's Virtues by name, for the one an Illusion makes illusory."""
    if lab is None:
        return []
    by_id = catalog.load_lab_virtue_flaw_catalog_by_id()
    names = sorted(
        {
            by_id[vf.vf_id].name
            for vf in lab.virtues_flaws
            if vf.vf_id in by_id and by_id[vf.vf_id].type == "Virtue"
        }
    )
    return [(name, name) for name in names]


def lab_params_from(entry: LabVirtueFlawDef, values: dict[str, Any]) -> dict[str, str]:
    """The new instance's params from lab_param_fields' values: the chosen
    Specialization, the grog's id, the typed Intelligence; blanks left out."""
    params = {param: values[param] for param in entry.choices if values.get(param)}
    if values.get("servant"):
        params["servant"] = str(values["servant"])
    elif values.get("intelligence") is not None and "intelligence" in entry.parameters:
        params["intelligence"] = str(values["intelligence"])
    for param in ("illusory", "cost"):
        if values.get(param) and param in entry.parameters:
            params[param] = str(values[param])
    return params


def servant_options(saga: Saga | None, lab: Laboratory | None) -> list[tuple[str, str]]:
    """The saga's grogs as (label, id), those of the laboratory's covenant
    first, each group by name."""
    if saga is None:
        return []
    covenant_id = lab.covenant_id if lab is not None else None
    grogs = sorted(
        (c for c in saga.characters if c.type == "grog"),
        key=lambda c: (c.covenant_id != covenant_id, c.name.casefold()),
    )
    return [(escape(c.name), c.id) for c in grogs]


def _int_or_none(text: str | None) -> int | None:
    try:
        return int(text) if text else None
    except ValueError:
        return None


#: A laboratory Virtue or Flaw's choice: its label, whether it may be left
#: blank, and its hint ({name}: the entry's name).
LAB_CHOICES: dict[str, tuple[str, bool, str]] = {
    "specialization": (
        "Specialization",
        False,
        "{name} grants its points to the one you choose.",
    ),
    "art": (
        "Technique or Form",
        False,
        "Lab Totals with it are halved (DE p. 294).",
    ),
    "second_form": (
        "Second Form",
        True,
        "With two Forms instead of a Technique: Lab Totals with either are halved.",
    ),
    "activity": (
        "Activity",
        False,
        "Missing Equipment: no lab work of this kind; Elementary: only this kind "
        "(DE p. 295).",
    ),
    "second_activity": (
        "Second activity",
        True,
        "Unless the first is Items, Spells or Texts, Missing Equipment names two.",
    ),
    "forbidden": (
        "Activity it forbids",
        True,
        "Or leave it blank: tiresome rituals instead, -1 General Quality or +2 "
        "Upkeep (DE p. 296).",
    ),
}


def lab_choice_fields(
    entry: LabVirtueFlawDef, current: dict[str, str] | None = None
) -> list[DialogField]:
    """What a laboratory Virtue or Flaw's choices ask: the Specialization it
    grants points to, the Arts Missing Ingredients halves, the activities
    Missing Equipment, Elementary or Restriction concern (`current`: what is
    chosen now)."""
    current = current or {}
    fields = []
    for param, options in entry.choices.items():
        label, optional, hint = LAB_CHOICES.get(param, LAB_CHOICES["specialization"])
        fields.append(
            DialogField(
                param,
                label,
                "select",
                current.get(param) or None,
                options=pairs(options),
                required=not optional,
                allow_blank=True,
                placeholder="(none)" if optional else "(choose one)",
                hint=hint.format(name=entry.name),
            )
        )
    return fields


# -- which instances a side lists --


def _catalog_by_id(owner: Owner) -> dict[str, Any]:
    if isinstance(owner, Laboratory):
        return dict(catalog.load_lab_virtue_flaw_catalog_by_id())
    return dict(catalog.load_virtue_flaw_catalog_by_id())


def _side_of(definition: Any) -> str:
    """ "Virtue" or "Flaw": a character entry's side (a Quality is a
    Virtue), a laboratory entry's type."""
    return definition.side if isinstance(definition, VirtueFlawDef) else definition.type


def side_indices(owner: Owner, side: str | None) -> list[int]:
    """The indices into `owner.virtues_flaws` of the side's instances (all
    of them for None), in the order taken; an instance not in the catalog
    is on neither side."""
    by_id = _catalog_by_id(owner)
    found = []
    for index, instance in enumerate(owner.virtues_flaws):
        definition = by_id.get(instance.vf_id)
        if side is None or (definition is not None and _side_of(definition) == side):
            found.append(index)
    return found


#: The Virtues and Flaws sections Read in full is offered in: a
#: character's and a familiar's.
READ_SECTIONS = frozenset({*CHARACTER_VF_SIDES, *FAMILIAR_VF_SIDES})


def long_entry(owner: object, index: int | None) -> VirtueFlawDef | None:
    """The catalog entry of a character's or familiar's Virtue or Flaw at
    `index` (into its whole list, as a sheet's Virtues or Flaws list gives
    its rows), when it is long enough to read in full; None otherwise."""
    if not isinstance(owner, Character | Familiar):
        return None
    if index is None or not 0 <= index < len(owner.virtues_flaws):
        return None
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    definition = by_id.get(owner.virtues_flaws[index].vf_id)
    if definition is None or not entry_reading.is_long(definition.description):
        return None
    return definition


def entry_page(definition: VirtueFlawDef) -> Reading:
    """The catalog entry laid out to read in full (entry_reading): the
    page a sheet's Read in full and a picker's both open."""
    return entry_reading.reading(
        definition.name,
        f"{definition.tier} {definition.type}",
        definition.category_label,
        definition.summary,
        definition.description,
        definition.source,
        entry_reading.READ_HELP,
    )


def vf_name(owner: Owner, index: int) -> str:
    """The owner's Virtue/Flaw at `index`, named with its parameters."""
    return catalog.describe_virtue_flaw(
        owner.virtues_flaws[index], _catalog_by_id(owner)
    )


# -- adding --


class _Adder:
    """Adding a character or familiar Virtue/Flaw: what is offered, and
    why one is refused."""

    def __init__(
        self,
        saga: Saga,
        owner: Character | Familiar | Creature,
        side: str | None,
        *,
        in_play: bool = False,
        category: str | None = None,
        fits: Callable[[VirtueFlawDef], bool] | None = None,
    ):
        self.saga, self.owner, self.side = saga, owner, side
        self.category, self.fits = category, fits
        books = sourcebooks.content_books(saga)
        self.chooser = (
            VirtueFlawChooser.for_familiar(owner, books)
            if isinstance(owner, Familiar)
            else VirtueFlawChooser.for_creature(owner, books)
            if isinstance(owner, Creature)
            else VirtueFlawChooser.for_character(owner, books)
        )
        if in_play:
            # A grog may come by a Major Virtue or Flaw during the saga,
            # though not at creation (Grogs pp. 62-63; DE p. 63).
            self.chooser = replace(self.chooser, grog=False)

    def _in_category(self, entry: VirtueFlawDef) -> bool:
        return (
            self.category is None or vf_change.in_category(entry, self.category)
        ) and (self.fits is None or self.fits(entry))

    def instance_refusal(self, instance: VirtueFlawInstance) -> str:
        """Why the owner can't take `instance`, from their own scores
        ("" if they can): only a character's are checked."""
        if isinstance(self.owner, Character):
            return cch.virtue_refusal(self.saga, self.owner, instance)
        return ""

    def choices(self, entry: VirtueFlawDef) -> dict[str, list[tuple[str, str]]]:
        """The parameter choices offered for `entry`: a lone parameter's
        values the owner's own refusal turns down are left out."""
        found = param_choices(
            entry, self.owner.virtues_flaws, [a.name for a in self.owner.abilities]
        )
        if isinstance(self.owner, Character) and len(entry.parameters) == 1:
            param = entry.parameters[0]
            if param in found:
                found[param] = [
                    (label, value)
                    for label, value in found[param]
                    if not self.instance_refusal(
                        VirtueFlawInstance(entry.id, {param: value})
                    )
                ]
        return found

    def no_choice_left(self, entry: VirtueFlawDef) -> bool:
        """Whether the owner's own refusal turns down every value of the
        entry's lone Characteristic."""
        if not isinstance(self.owner, Character) or list(entry.parameters) != [
            "characteristic"
        ]:
            return False
        return not self.choices(entry).get("characteristic")

    def others(self) -> list[Choice]:
        """The entries on the side asked for the owner may not take (and
        hasn't already), each marked with why, for Show everything."""
        taken = self.owner.virtues_flaws
        found = []
        for entry in catalog.load_virtue_flaw_catalog():
            if self.side not in (None, entry.side) or not self._in_category(entry):
                continue
            if not catalog.virtue_flaw_offerable(entry, taken):
                continue
            why = self.chooser.refusal(entry) or (
                "every Characteristic is refused" if self.no_choice_left(entry) else ""
            )
            if why:
                found.append(not_offered(virtue_flaw_choice(entry), why))
        return found

    def offered(self) -> list[VirtueFlawDef]:
        """The entries the owner may take, on the side asked for: not taken
        already (unless repeatable), allowed them (VirtueFlawChooser),
        from a book in play and not hidden."""
        taken = self.owner.virtues_flaws
        return catalog.virtue_flaws_by_name(
            entry
            for entry in catalog.load_virtue_flaw_catalog()
            if self.side in (None, entry.side)
            and self._in_category(entry)
            and catalog.virtue_flaw_offerable(entry, taken)
            and not self.chooser.refusal(entry)
            and not self.no_choice_left(entry)
        )

    def refusal(self, entry: VirtueFlawDef, params: dict[str, str]) -> str:
        """Why the owner can't take `entry` with `params` ("" if they can):
        a repeat the book doesn't allow, an unknown word in a Magical
        Focus's Arts, a rune count a Magical Deficiency can't have, or
        their own scores."""
        if wrong := magical_focus.params_arts_problem(entry.id, params):
            return wrong
        return (
            catalog.virtue_flaw_repeat_refusal(entry, self.owner.virtues_flaws, params)
            or hc.deficiency_refusal(entry.id, params)
            or self.instance_refusal(VirtueFlawInstance(entry.id, params))
        )

    def problem(self, entry: VirtueFlawDef, values: dict[str, Any]) -> str | None:
        """The form's refusal for `entry` with what it names typed in
        (`refusal`, escaped as the form shows it), or None."""
        why = self.refusal(entry, params_from(entry.parameters, values))
        return escape(why) if why else None

    def add(self, entry: VirtueFlawDef, params: dict[str, str]) -> None:
        instance = VirtueFlawInstance(vf_id=entry.id, params=params)
        self.owner.virtues_flaws.append(instance)
        if isinstance(self.owner, Character):
            cch.apply_virtue(self.saga, self.owner, instance)

    def chosen(self, entry: VirtueFlawDef) -> Command | None:
        if not entry.parameters:
            if why := self.refusal(entry, {}):
                return Refuse(escape(entry.name), escape(why))
            self.add(entry, {})
            return None

        return Form(
            escape(catalog.blank_name(entry.name)),
            lambda: param_fields(
                entry.parameters, self.choices(entry), entry_id=entry.id
            ),
            lambda values: self.add(entry, params_from(entry.parameters, values)),
            validate=lambda values: self.problem(entry, values),
            save_label="Confirm",
        )

    def picked(self, entry: VirtueFlawDef) -> Command | Picked:
        """As `chosen`, but the entry (with what it names) is handed back
        as the chosen value rather than taken."""
        if not entry.parameters:
            if why := self.refusal(entry, {}):
                return Refuse(escape(entry.name), escape(why))
            return Picked(VirtueFlawInstance(entry.id, {}))

        return Form(
            escape(catalog.blank_name(entry.name)),
            lambda: param_fields(
                entry.parameters, self.choices(entry), entry_id=entry.id
            ),
            lambda values: Picked(
                VirtueFlawInstance(entry.id, params_from(entry.parameters, values))
            ),
            validate=lambda values: self.problem(entry, values),
            save_label="Confirm",
        )


def pick_gained_trait(
    saga: Saga, character: Character, entry: VirtueFlawDef
) -> Command | Picked:
    return _Adder(saga, character, entry.side, in_play=True).picked(entry)


def choose_virtue_flaw(
    saga: Saga,
    character: Character,
    side: str | None,
    *,
    in_play: bool = False,
    category: str | None = None,
    fits: Callable[[VirtueFlawDef], bool] | None = None,
) -> Choose:
    """Choose a Virtue or Flaw (`side`; None: either) `character` could
    take, asking for anything it names, for a form field (nothing is
    taken). `in_play`: one gained during the saga, which a grog may have
    Major; `category`: only entries of that type ("Social Status"); `fits`:
    only entries it accepts."""
    adder = _Adder(saga, character, side, in_play=in_play, category=category, fits=fits)
    what = category or side or "Virtue or Flaw"
    return Choose(
        f"Choose the {what}",
        lambda: [virtue_flaw_choice(entry) for entry in adder.offered()],
        adder.picked,
        empty=(
            f"No {side}s to take." if side and not category else f"No {what} to take."
        ),
        others=adder.others,
        kind=PickerKind.CATALOG,
        picker="choose_virtue",
        catalog="virtues_flaws",
    )


def choose_virtue_flaws(
    saga: Saga,
    character: Character,
    side: str,
    summarize: Callable[[Character, Sequence[VirtueFlawInstance]], str],
    *,
    picker: str,
) -> Choose:
    """Gather completed Choices and apply them together on the worksheet."""
    current = _Adder(saga, character, side)
    by_id = catalog.load_virtue_flaw_catalog_by_id()
    title = f"Add {ADD_THINGS[side]}"

    def project(picks: Sequence[VirtueFlawInstance]) -> Character | Refuse:
        after = copy.deepcopy(character)
        for instance in picks:
            entry = by_id.get(instance.vf_id)
            if entry is None or entry.side != side:
                return Refuse(title, "This entry is no longer in the list.")
            adder = _Adder(saga, after, side)
            why = adder.chooser.refusal(entry) or adder.refusal(entry, instance.params)
            if why:
                return Refuse(escape(entry.name), escape(why))
            adder.add(entry, instance.params)
        return after

    def prepare(
        entry: VirtueFlawDef, picks: Sequence[VirtueFlawInstance]
    ) -> Command | Picked:
        after = project(picks)
        if isinstance(after, Refuse):
            return after
        adder = _Adder(saga, after, side)
        if why := adder.chooser.refusal(entry):
            return Refuse(escape(entry.name), escape(why))
        return adder.picked(entry)

    def preview(picks: Sequence[VirtueFlawInstance]) -> str | Refuse:
        after = project(picks)
        return after if isinstance(after, Refuse) else summarize(after, picks)

    def apply(picks: Sequence[VirtueFlawInstance]) -> Refuse | None:
        if not picks:
            return Refuse(title, "Tick at least one entry.")
        after = project(picks)
        if isinstance(after, Refuse):
            return after
        for instance in picks:
            current.add(by_id[instance.vf_id], dict(instance.params))
        return None

    return Choose(
        title,
        lambda: [virtue_flaw_choice(entry) for entry in current.offered()],
        apply,
        empty=NONE_LEFT[side],
        others=current.others,
        things=ADD_THINGS[side],
        kind=PickerKind.CATALOG,
        picker=picker,
        catalog="virtues_flaws",
        batch=BatchPick(prepare, preview, lambda entry: entry.repeatable),
    )


def virtue_flaw_choice(entry: VirtueFlawDef) -> Choice:
    """A character catalog entry as the Add list offers it: its name, tier,
    type and what it needs naming; its book text beside the list. A long
    entry (entry_reading.is_long) can be read in full from the list, and
    shows what a details panel shows of it there (entry_reading.panel_text:
    its summary, or with none its text without its tables) and its Effect
    lines. Its Source heads both."""
    needs = catalog.needs_note(entry.name, entry.parameters)
    facts = f"{entry.tier} {entry.type}, {entry.category_label}"
    source = f"[dim]{escape('Source: ' + entry.source)}[/]"
    long = entry_reading.is_long(entry.description)
    if long:
        shown = entry_reading.panel_text(entry.description, entry.summary)
        detail = "\n".join([source, shown, *st.effect_lines(entry.modifiers)])
    else:
        text = (
            markdown_text(entry.description)
            if entry.description
            else escape(entry.summary)
        )
        detail = f"{source}\n{text}"
    return Choice(
        escape(f"{catalog.blank_name(entry.name)}  [{facts}]{needs}"),
        entry,
        detail,
        f"{entry.type} {entry.category_label} {entry.tier} {entry.summary}",
        virtue_flaw_facets(entry),
        read=partial(entry_page, entry) if long else None,
    )


def virtue_flaw_facets(entry: VirtueFlawDef) -> tuple[tuple[str, str], ...]:
    """A character catalog entry's value for each of the Virtues & Flaws
    catalog's filters (catalog_filters.CATALOGS): its type, its tier, each
    category it is printed under and each book it cites, by title, in the
    order printed (the first is the one its label names)."""
    return (
        (cf.TYPE, entry.type),
        (cf.TIER, entry.tier),
        *((cf.CATEGORY, c) for c in (entry.category, *entry.extra_categories)),
        *((cf.BOOK, book) for book in sourcebooks.books_in_order(entry.source)),
    )


def lab_virtue_flaw_choice(entry: LabVirtueFlawDef) -> Choice:
    """A laboratory catalog entry as the Add list offers it, with its
    value for each of the catalog's filters (lab_virtue_flaw_facets)."""
    return Choice(
        escape(f"{entry.name}  [{entry.type}, {entry.tier}, cost {entry.cost}]"),
        entry,
        lab_rules.vf_entry_text(entry),
        f"{entry.type} {entry.category} {entry.tier}",
        lab_virtue_flaw_facets(entry),
    )


def lab_virtue_flaw_facets(entry: LabVirtueFlawDef) -> tuple[tuple[str, str], ...]:
    """A laboratory catalog entry's value for each of its catalog's filters
    (catalog_filters.CATALOGS): its type, tier, category and each book it
    cites, by title."""
    return (
        (cf.TYPE, entry.type),
        (cf.TIER, entry.tier),
        (cf.CATEGORY, entry.category),
        *((cf.BOOK, book) for book in sourcebooks.books_in_order(entry.source)),
    )


def _lab_add(saga: Saga, lab: Laboratory, side: str | None) -> Choose:
    books = sourcebooks.content_books(saga)
    held = {vf.vf_id for vf in lab.virtues_flaws}

    def add(entry: LabVirtueFlawDef, params: dict[str, str]) -> None:
        # A Feature waiting for a Virtue gets a new Feature Virtue.
        lab.virtues_flaws.append(
            VirtueFlawInstance(vf_id=entry.id, params=params, id=new_instance_id())
        )
        link_unlinked_features(lab)

    def chosen(entry: LabVirtueFlawDef) -> Command | None:
        if not lab_needs_input(entry):
            add(entry, {})
            return None
        return Form(
            escape(entry.name),
            lambda: lab_param_fields(saga, lab, entry),
            lambda values: add(entry, lab_params_from(entry, values)),
            save_label="Confirm",
        )

    def takeable() -> list[LabVirtueFlawDef]:
        """The side's entries the lab doesn't hold (or may hold again), A
        to Z."""
        return sorted(
            (
                entry
                for entry in catalog.load_lab_virtue_flaw_catalog()
                if side in (None, entry.type)
                and (entry.repeatable or entry.id not in held)
            ),
            key=lambda entry: entry.name.lower(),
        )

    def offered() -> list[Choice]:
        return [
            lab_virtue_flaw_choice(e)
            for e in takeable()
            if not catalog.why_not_offered(e, books)
        ]

    def others() -> list[Choice]:
        """Those not offered, each marked with why, for Show everything."""
        return [
            not_offered(lab_virtue_flaw_choice(e), why)
            for e in takeable()
            if (why := catalog.why_not_offered(e, books))
        ]

    title = {
        "Virtue": "Add a Laboratory Virtue",
        "Flaw": "Add a Laboratory Flaw",
        None: "Add a Laboratory Virtue or Flaw",
    }[side]
    return Choose(
        title,
        offered,
        chosen,
        empty=NONE_LEFT[side],
        things=f"Laboratory {ADD_THINGS[side]}",
        others=others,
        kind=PickerKind.CATALOG,
        picker="lab_virtue_or_flaw",
        catalog="lab_virtues_flaws",
    )


# -- deleting --


def remove_virtue_flaw(saga: Saga, owner: Owner, index: int) -> Confirm:
    """Delete the owner's Virtue/Flaw at `index` after confirming, saying
    what goes with it: a character's Characteristic point, a laboratory's
    Feature or Focus."""
    name = vf_name(owner, index)
    instance = owner.virtues_flaws[index]
    if isinstance(owner, Laboratory):
        return _remove_lab(saga, owner, index, name)
    if isinstance(owner, Character):
        changes = cch.removal_changes(saga, owner, instance)
        if changes:

            def stepped() -> None:
                cch.unapply_virtue(saga, owner, instance)
                del owner.virtues_flaws[index]

            return Confirm(
                f"Delete {escape(name)}? {cch.moves_text(changes)}.", stepped
            )

    def apply() -> None:
        if isinstance(owner, Character):
            virtue_states.on_virtue_removed(owner, instance.vf_id, instance)
        del owner.virtues_flaws[index]

    return Confirm(f"Delete {escape(name)}?", apply)


def _remove_lab(saga: Saga, lab: Laboratory, index: int, name: str) -> Confirm:
    instance = lab.virtues_flaws[index]
    feature = lab_rules.feature_on(lab, instance)
    focus = lab_rules.focus_feature(lab)
    message = f"Delete {escape(name)}?"
    if feature is not None:
        message += f" Its Feature, {escape(feature.name)}, goes too."
    elif instance.vf_id in FOCUS_FLAWS and focus is not None:
        message += (
            f" {escape(focus.name)} stops being the Focus and loses its Focus points."
        )
    message += escape(lab_rules.item_delete_note(lab, instance))

    def apply() -> None:
        counted = lab_rules.counted_specializations(saga, lab)
        del lab.virtues_flaws[index]
        lab_rules.prune_features(lab)
        lab_rules.reconcile_dropped(saga, lab, counted)

    return Confirm(message, apply)


# -- changing what one names --


def edit_virtue_flaw(saga: Saga, owner: Owner, index: int) -> Command:
    """Change what the owner's Virtue/Flaw at `index` names (Puissant's
    Ability, a Great Characteristic's Characteristic, a laboratory
    Virtue's Specialization), in place: it keeps its place in the list,
    and anything built on it (a laboratory Feature) stays. One that names
    nothing is refused."""
    name = vf_name(owner, index)
    if isinstance(owner, Laboratory):
        return _edit_lab(saga, owner, index, name)
    instance = owner.virtues_flaws[index]
    entry = catalog.load_virtue_flaw_catalog_by_id().get(instance.vf_id)
    if entry is None or not entry.parameters:
        return Refuse(
            escape(name),
            f"{escape(name)} names nothing to change. To take a different "
            "Virtue or Flaw, delete this one and add the other.",
        )
    editor = _Editor(saga, owner, index, entry)
    return Form(
        f"Change {escape(name)}",
        lambda: param_fields(
            entry.parameters, editor.choices(), instance.params, entry_id=entry.id
        ),
        editor.apply,
        validate=editor.problem,
        live=editor.live,
    )


class _Editor:
    """Changing a character's, familiar's or creature's Virtue/Flaw: its
    choices and refusals are Add's (_Adder), worked out as if this copy
    weren't held, so it never stands in its own way."""

    def __init__(
        self,
        saga: Saga,
        owner: Character | Familiar | Creature,
        index: int,
        entry: VirtueFlawDef,
    ):
        self.saga, self.owner, self.index, self.entry = saga, owner, index, entry
        self.instance = owner.virtues_flaws[index]
        # The owner as it would be without this copy: its Characteristic
        # point (Great, Poor, a heritage) taken back too.
        without = copy.deepcopy(owner)
        if isinstance(without, Character):
            cch.unapply_virtue(saga, without, without.virtues_flaws[index])
        del without.virtues_flaws[index]
        self.without = without
        self.adder = _Adder(saga, without, None)

    def params(self, values: dict[str, Any]) -> dict[str, str]:
        """The instance's params with the form's choices; one left blank
        (the form half filled, for the live line) keeps its old value, but
        one that may be left blank is cleared."""
        chosen = [
            p
            for p in self.entry.parameters
            if values.get(p) or (p in OPTIONAL_PARAMS and p in values)
        ]
        params = {**self.instance.params, **params_from(chosen, values)}
        return {k: v for k, v in params.items() if v or k not in OPTIONAL_PARAMS}

    def choices(self) -> dict[str, list[tuple[str, str]]]:
        return self.adder.choices(self.entry)

    def problem(self, values: dict[str, Any]) -> str | None:
        params = self.params(values)
        if params == self.instance.params:
            return None
        why = self.adder.refusal(self.entry, params)
        return escape(why) if why else None

    def moves(self, params: dict[str, str]) -> list[str]:
        """The Characteristics the change moves, as "Strength +4 to +3"."""
        if not isinstance(self.owner, Character) or params == self.instance.params:
            return []
        after = copy.deepcopy(self.without)
        assert isinstance(after, Character)
        cch.apply_virtue(self.saga, after, VirtueFlawInstance(self.entry.id, params))
        found = []
        for key, label in cch.CHARACTERISTICS:
            old = getattr(self.owner.characteristics, key)
            new = getattr(after.characteristics, key)
            if old != new:
                found.append(f"{label} {old:+d} to {new:+d}")
        return found

    def live(self, values: dict[str, Any]) -> str:
        moved = self.moves(self.params(values))
        return f"Moves {escape(', '.join(moved))}." if moved else ""

    def apply(self, values: dict[str, Any]) -> list[str]:
        params = self.params(values)
        if params == self.instance.params:
            return []
        moved = self.moves(params)
        if isinstance(self.owner, Character):
            cch.unapply_virtue(self.saga, self.owner, self.instance)
        self.instance.params = params
        if isinstance(self.owner, Character):
            cch.apply_virtue(self.saga, self.owner, self.instance)
        return [f"Moved {', '.join(moved)}."] if moved else []


def _edit_lab(saga: Saga, lab: Laboratory, index: int, name: str) -> Command:
    instance = lab.virtues_flaws[index]
    entry = catalog.load_lab_virtue_flaw_catalog_by_id().get(instance.vf_id)
    if entry is None or not lab_needs_input(entry):
        return Refuse(
            escape(name),
            f"{escape(name)} names nothing to change. To take a different "
            "Virtue or Flaw, delete this one and add the other.",
        )

    def apply(values: dict[str, Any]) -> None:
        counted = lab_rules.counted_specializations(saga, lab)
        instance.params = lab_params_from(entry, values)
        lab_rules.reconcile_dropped(saga, lab, counted)

    return Form(
        f"Change {escape(name)}",
        lambda: lab_param_fields(saga, lab, entry, instance.params),
        apply,
    )


# -- a section's ops --


def virtue_flaw_ops(saga: Saga, owner: Owner, side: str | None = None) -> SectionOps:
    """Add, Edit and Delete for the owner's Virtues or Flaws (`side`:
    "Virtue" or "Flaw"; None: both in one list). Edit and Delete's row is
    an index into the side's own list (side_indices), in the order taken."""

    def add() -> Choose:
        if isinstance(owner, Laboratory):
            return _lab_add(saga, owner, side)
        adder = _Adder(saga, owner, side)
        return Choose(
            ADD_TITLES[side],
            lambda: [virtue_flaw_choice(entry) for entry in adder.offered()],
            adder.chosen,
            empty=NONE_LEFT[side],
            others=adder.others,
            things=ADD_THINGS[side],
            kind=PickerKind.CATALOG,
            picker="add_virtue_or_flaw",
            catalog="virtues_flaws",
        )

    def edit(row: int) -> Command:
        return edit_virtue_flaw(saga, owner, side_indices(owner, side)[row])

    def remove(row: int) -> Confirm:
        return remove_virtue_flaw(saga, owner, side_indices(owner, side)[row])

    return SectionOps(
        add=add,
        edit=edit,
        remove=remove,
        rows=lambda: [vf_name(owner, index) for index in side_indices(owner, side)],
    )
