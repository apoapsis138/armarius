"""A covenant's own forms, independent of how they are drawn: Edit
Covenant and its Description, the Boons and Hooks (add from the catalog,
edit, delete), and the Treasury's Wealth, Sources of Income and the
Yearly Expenditure and Cost Savings rows.

Inhabitants are in forms/inhabitant.py, possessions in
forms/possession.py, the library's books in forms/library.py and the
Diary in forms/diary.py.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from .. import (
    boon_hook_text,
    catalog,
    entry_reading,
    places,
    sourcebooks,
    vassals,
    vis_harvest,
)
from .. import catalog_filters as cf
from .. import covenants as cov_rules
from .. import economics as eco
from .. import goods as gd
from ..commands import (
    Answer,
    Choice,
    Choose,
    Command,
    Confirm,
    Form,
    PickerKind,
    Refuse,
    SectionOps,
    delete,
    names,
    notes,
)
from ..covenants import boon_hook_is_unknown
from ..form_spec import EMPHASIS_HINT, DialogField, description_field, pairs
from ..handout_layout import Reading
from ..markup import escape
from ..models import (
    BOON_HOOK_DESCRIPTION,
    BOON_HOOK_DETAIL,
    BOON_HOOK_RESOURCE,
    BREAD_SHARES,
    DEVICE_WORK_KINDS,
    GRAIN_CARE,
    INCOME_TYPE_DEFAULTS,
    INCOME_TYPES,
    PURCHASE_GOODS,
    PURCHASE_KINDS,
    SEASONS,
    Covenant,
    CovenantBoonHookDef,
    CovenantDiaryEntry,
    DeviceWork,
    DeviceWorkKind,
    EnchantedDevice,
    GoodDef,
    IncomeSource,
    Possession,
    Purchase,
    Saga,
    VirtueFlawInstance,
    boon_hook_params,
    new_instance_id,
)
from ..models.common import BoonHookType
from ..rules import realms, sites, tme_books
from ..seasons.covenant import SEASON_KINDS, covenant_people
from .possession import contested_fields
from .tribunal import package_fields, save_package_fields, tribunal_field
from .virtue import param_choices, param_fields, params_from

# Edit Covenant and its Description

#: Edit Covenant's whole-number fields after Year Founded, as (attribute,
#: label).
_COVENANT_INT_FIELDS: tuple[tuple[str, str], ...] = (("aura", "Aura"),)
#: Edit Covenant's Living Conditions: blank follows the season.
_LIVING_FIELDS: tuple[tuple[str, str, str], ...] = (
    (
        "living_conditions_magi",
        "Living Conditions (Magi)",
        "For magi and nobles. Blank: the season's, +1 in Spring or Winter, +2 in Summer or Autumn "
        "(DE p. 190).",
    ),
    (
        "living_conditions_mundane",
        "Living Conditions (Mundane)",
        "Blank: the season's, 0 in Spring or Winter, +1 in Summer or Autumn "
        "(DE p. 190).",
    ),
)


def covenant_fields(saga: Saga, covenant: Covenant) -> list[DialogField]:
    """Edit Covenant: its name, Tribunal, founding, living conditions,
    aura (unless its place gives it one), place and season. Its Aegis is
    Hermetic Works' Edit Aegis (hermetic_works)."""
    cov = covenant
    placed = sites.covenant_place(saga, cov) is not None
    fields = [
        DialogField("name", "Name", "text", cov.name, required=True),
        tribunal_field(saga, cov.tribunal_id),
        DialogField("year_founded", "Year Founded", "optint", cov.year_founded),
        *(
            DialogField(
                attribute,
                label,
                "int",
                getattr(cov, attribute),
                hint=(
                    "The base aura of every laboratory in this covenant."
                    if attribute == "aura"
                    else ""
                ),
            )
            for attribute, label in _COVENANT_INT_FIELDS
            if not (placed and attribute == "aura")
        ),
        *(
            DialogField(attribute, label, "optint", getattr(cov, attribute), hint=hint)
            for attribute, label, hint in _LIVING_FIELDS
        ),
        DialogField(
            "aura_realm",
            "Aura Realm",
            "select",
            cov.aura_realm,
            options=pairs(realms.aura_realms(saga, cov.aura_realm)),
            hint="Hermetic magic gains the full aura only in a Magic aura.",
        ),
        places.where_field(saga, cov, "Place", _PLACE_HINT),
        DialogField(
            "covenant_season",
            "Covenant Season",
            "select",
            cov.covenant_season,
            options=pairs(SEASONS),
        ),
        DialogField(
            "played",
            "Played by the troupe",
            "check",
            cov.played,
            hint="A player covenant: other records' attitudes point at it.",
        ),
        *package_fields(saga, cov),
        *vassals.fields(saga, cov),
    ]
    if placed:
        fields = [f for f in fields if f.key != "aura_realm"]
    return fields


#: The hint on a covenant's Place.
_PLACE_HINT = (
    "Its aura then comes from the place; the aura entered here comes back if "
    "it is moved out."
)


def apply_covenant(covenant: Covenant, values: dict[str, Any]) -> None:
    values = dict(values)
    if "where" in values:
        places.put(covenant, values.pop("where"))
    for attribute, value in values.items():
        setattr(covenant, attribute, value)


def covenant_form(saga: Saga, covenant: Covenant) -> Form:
    def apply(values: dict[str, Any]) -> None:
        values = dict(values)
        covenant.tribunal_id = values.get("tribunal_id", covenant.tribunal_id)
        save_package_fields(saga, covenant, values)
        vassals.save(saga, covenant, values)
        apply_covenant(covenant, values)
        places.sync(saga)

    return Form(
        "Edit Covenant",
        lambda: covenant_fields(saga, covenant),
        apply,
        validate=lambda values: vassals.problem(saga, covenant, values),
    )


def description_fields(covenant: Covenant) -> list[DialogField]:
    return [
        DialogField("notes", "Description", "area", covenant.notes, hint=EMPHASIS_HINT)
    ]


def description_form(covenant: Covenant) -> Form:
    def apply(values: dict[str, Any]) -> None:
        covenant.notes = values["notes"]

    return Form(
        "Edit Covenant Description", lambda: description_fields(covenant), apply
    )


# Boons and Hooks


def boon_hook_fields(
    detail: str = "",
    description: str = "",
    *,
    can_be_unknown: bool = False,
    unknown: bool = False,
    sources: list[tuple[str, str]] | None = None,
    source: str = "",
) -> list[DialogField]:
    """A covenant Boon's or Hook's own Detail (shown in the list) and
    Description (shown ahead of the rules text); both optional. A Minor
    Hook that may be Unknown also gets an Unknown checkbox, and a Resource
    Hook (`sources` given: (label, id) pairs) the vis or income source it is
    about, `source` now."""
    source_fields = (
        [
            DialogField(
                "resource",
                "About which source",
                "select",
                source or None,
                options=list(sources),
                allow_blank=True,
                placeholder="(not yet)",
                hint="Marks that source Contested or Dwindling. It can wait "
                "until the source exists."
                if sources
                else "Add the vis or income source first, then choose it here.",
            )
        ]
        if sources is not None
        else []
    )
    unknown_fields = (
        [
            DialogField(
                "unknown",
                "Unknown",
                "check",
                unknown,
                hint="Only the player who storyguides it knows it; "
                "counts 3 points, as a Major Hook.",
            )
        ]
        if can_be_unknown
        else []
    )
    return (
        unknown_fields
        + source_fields
        + [
            DialogField(
                "detail",
                "Detail",
                "text",
                detail,
                placeholder="e.g. the specific building or resource",
            ),
            DialogField(
                "description", "Description", "area", description, hint=EMPHASIS_HINT
            ),
        ]
    )


def boon_hook_entry_fields(
    entry: CovenantBoonHookDef,
    instance: VirtueFlawInstance | None = None,
    *,
    sources: list[tuple[str, str]] | None = None,
) -> list[DialogField]:
    """Taking or changing a Boon or Hook: what it names (its {parameters},
    as a Virtue's: a Form or an Ability from a list, the rest typed), then
    its own Detail, Description, Unknown and source (boon_hook_fields).
    `instance` is the one being changed, None for a new one; `sources` as
    boon_hook_fields'. boon_hook_entry_params reads the values."""
    params = instance.params if instance is not None else {}
    return param_fields(
        entry.parameters, param_choices(entry), params
    ) + boon_hook_fields(
        params.get(BOON_HOOK_DETAIL, ""),
        params.get(BOON_HOOK_DESCRIPTION, ""),
        can_be_unknown=entry.unknown,
        unknown=(
            boon_hook_is_unknown(instance, entry) if instance is not None else False
        ),
        sources=sources,
        source=params.get(BOON_HOOK_RESOURCE, ""),
    )


def boon_hook_entry_params(
    entry: CovenantBoonHookDef,
    values: dict[str, Any],
    base: dict[str, str] | None = None,
) -> dict[str, str]:
    """The params from boon_hook_entry_fields' values: `base` (an existing
    instance's) with the detail, description, Unknown mark and what the
    entry names."""
    params = boon_hook_params(
        values["detail"],
        values["description"],
        base,
        unknown=values.get("unknown", False),
    )
    params.update(params_from(entry.parameters, values))
    return params


#: Each kind's section id.
BOON_HOOK_SECTIONS: dict[BoonHookType, str] = {
    "Boon": "section-cov-boons",
    "Hook": "section-cov-hooks",
}


def attached(covenant: Covenant, kind: str) -> list[int]:
    """The indexes into covenant.boons_hooks of its Boons or Hooks (`kind`),
    in the order attached (as the section lists them)."""
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    return [
        index
        for index, bh in enumerate(covenant.boons_hooks)
        if bh.vf_id in by_id and by_id[bh.vf_id].type == kind
    ]


def boon_hook_choice_label(entry: CovenantBoonHookDef, taken: int) -> str:
    """A catalog Boon or Hook as Add lists it: its name, type, tier and
    cost, what it needs or rules out, and how often it is taken already."""
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    facts = [entry.category] if entry.category else []
    facts.append(entry.tier)
    if entry.cost:
        facts.append(f"{abs(entry.cost):g} pt")
    label = f"{entry.name}  \\[{', '.join(facts)}]"
    if entry.requires:
        label += (
            f"  (requires: {boon_hook_text.boon_hook_names(entry.requires, by_id)})"
        )
    if entry.requires_any:
        names = boon_hook_text.boon_hook_names(entry.requires_any, by_id)
        label += f"  (requires one of: {names})"
    if entry.excludes:
        label += (
            f"  (not with: {boon_hook_text.boon_hook_names(entry.excludes, by_id)})"
        )
    if entry.unknown:
        label += "  (may be Unknown)"
    if taken:
        label += f"  (taken x{taken})"
    return label


def boon_hook_choices(saga: Saga, covenant: Covenant, kind: str) -> list[Choice]:
    """The catalog's Boons or Hooks from books in play (and not hidden),
    A to Z. One already attached can be taken again."""
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    books = sourcebooks.content_books(saga)
    taken = [bh.vf_id for bh in covenant.boons_hooks]
    entries = sorted(
        (
            e
            for e in by_id.values()
            if e.type == kind
            and sourcebooks.content_offered_in(books, e.source)
            and not catalog.hidden(e)
        ),
        key=lambda e: e.name.lower(),
    )
    return [
        Choice(
            boon_hook_choice_label(e, taken.count(e.id)),
            e,
            boon_hook_text.boon_hook_entry_text(e, by_id),
            f"{e.name} {e.category} {e.tier} {e.description}",
            boon_hook_facets(e),
            read=boon_hook_read(e),
        )
        for e in entries
    ]


def boon_hook_facets(entry: CovenantBoonHookDef) -> tuple[tuple[str, str], ...]:
    """A catalog Boon or Hook's value for each of the Boons & Hooks
    catalog's filters (catalog_filters.CATALOGS): its tier, its category
    and each book it cites, by title."""
    return (
        (cf.TIER, entry.tier),
        (cf.CATEGORY, entry.category),
        *((cf.BOOK, book) for book in sourcebooks.books_in_order(entry.source)),
    )


def boon_hook_page(definition: CovenantBoonHookDef) -> Reading:
    """The catalog Boon or Hook laid out to read in full (entry_reading):
    the page a sheet's Read in full and a picker's both open."""
    return entry_reading.reading(
        definition.name,
        f"{definition.tier} {definition.type}",
        definition.category,
        definition.summary,
        definition.description,
        definition.source,
        entry_reading.READ_HELP,
    )


def boon_hook_read(definition: CovenantBoonHookDef) -> Callable[[], Reading] | None:
    """A picker's Choice.read for the catalog Boon or Hook: its page, when
    it is long (entry_reading.is_long); None for a short one."""
    if not entry_reading.is_long(definition.description):
        return None
    return partial(boon_hook_page, definition)


def long_boon_hook(covenant: object, index: int | None) -> CovenantBoonHookDef | None:
    """The catalog entry of a covenant's Boon or Hook at `index` (into
    covenant.boons_hooks, as the sheet's lists give their rows), when it
    is long enough to read in full; None otherwise."""
    if not isinstance(covenant, Covenant):
        return None
    if index is None or not 0 <= index < len(covenant.boons_hooks):
        return None
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    definition = by_id.get(covenant.boons_hooks[index].vf_id)
    if definition is None or not entry_reading.is_long(definition.description):
        return None
    return definition


def add_boon_hook(saga: Saga, covenant: Covenant, kind: str) -> Choose:
    """Choose a Boon or Hook from the catalog, then name what it applies to."""

    def details(entry: CovenantBoonHookDef) -> Form:
        def apply(values: dict[str, Any]) -> list[str]:
            params = boon_hook_entry_params(entry, values)
            covenant.boons_hooks.append(
                VirtueFlawInstance(vf_id=entry.id, params=params, id=new_instance_id())
            )
            return notes(
                "Link this Hook to the vis or income source it is about "
                "(Edit on it, under Boons & Hooks), once that source exists."
                if entry.id in cov_rules.RESOURCE_HOOKS
                else ""
            )

        return Form(
            f"{kind}: {escape(entry.name)}",
            lambda: boon_hook_entry_fields(entry),
            apply,
        )

    return Choose(
        f"Add a {kind}",
        lambda: boon_hook_choices(saga, covenant, kind),
        details,
        empty=f"No more {kind}s to take.",
        things=f"{kind}s",
        kind=PickerKind.CATALOG,
        picker=f"add_boon_or_hook:{kind}",
        catalog="boons_hooks",
    )


def edit_boon_hook(covenant: Covenant, index: int) -> Form:
    """The Boon or Hook at `index` (into covenant.boons_hooks): what it
    names, its detail, description, whether it is Unknown and, for a
    Resource Hook, which source it is about."""
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    instance = covenant.boons_hooks[index]
    definition = by_id[instance.vf_id]

    def apply(values: dict[str, Any]) -> None:
        instance.params = boon_hook_entry_params(definition, values, instance.params)
        if "resource" in values:
            cov_rules.link_resource(covenant, instance, values["resource"] or "")

    return Form(
        f"{definition.type}: {escape(definition.name)}",
        lambda: boon_hook_entry_fields(
            definition,
            instance,
            sources=(
                cov_rules.resource_sources(covenant)
                if instance.vf_id in cov_rules.RESOURCE_HOOKS
                else None
            ),
        ),
        apply,
    )


def remove_boon_hook(covenant: Covenant, index: int) -> Confirm:
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    label = catalog.describe_boon_hook(covenant.boons_hooks[index], by_id)

    def apply() -> None:
        del covenant.boons_hooks[index]

    return Confirm(f"Delete {escape(label)}?", apply)


def boon_hook_ops(saga: Saga, covenant: Covenant, kind: str) -> SectionOps:
    """The Boons or Hooks section (`kind`): Add, Edit and Delete by the
    row's position among that kind's."""
    by_id = catalog.load_covenant_boon_hook_catalog_by_id()
    return SectionOps(
        add=lambda: add_boon_hook(saga, covenant, kind),
        edit=lambda row: edit_boon_hook(covenant, attached(covenant, kind)[row]),
        remove=lambda row: remove_boon_hook(covenant, attached(covenant, kind)[row]),
        rows=lambda: [
            catalog.describe_boon_hook(covenant.boons_hooks[i], by_id)
            for i in attached(covenant, kind)
        ],
    )


# The Treasury


def wealth_form(covenant: Covenant) -> Form:
    economics = covenant.economics

    def apply(values: dict[str, Any]) -> None:
        economics.wealth = values["wealth"]

    return Form(
        "Edit Wealth",
        lambda: [
            DialogField("wealth", "Wealth (pounds in stores)", "int", economics.wealth)
        ],
        apply,
    )


def income_fields(source: IncomeSource | None) -> list[DialogField]:
    """A source of income: its name, type, income and description, and
    whether a Resource Hook covers it."""
    usual = ", ".join(f"{t} {n}" for t, n in INCOME_TYPE_DEFAULTS.items())
    return [
        DialogField(
            "name", "Name", "text", source.name if source else "", required=True
        ),
        DialogField(
            "type",
            "Type",
            "select",
            source.type if source else "Typical",
            options=pairs(INCOME_TYPES),
            required=True,
        ),
        DialogField(
            "income",
            "Current Income",
            "optint",
            source.income if source else None,
            placeholder="Usual",
            hint=f"Usual per year: {usual}.",
        ),
        description_field(source.description if source else ""),
        DialogField(
            "covenfolk_work",
            "Relies on the covenfolk's work",
            "check",
            bool(source and source.covenfolk_work),
            hint="Halved while Prevailing Loyalty is -6, with their "
            "productivity (DE p. 185).",
        ),
        *contested_fields(source),
    ]


def income_title(source: IncomeSource | None) -> str:
    if source is None:
        return "Add a Source of Income"
    return f"Edit {escape(source.name or 'this source of income')}"


def apply_income(
    covenant: Covenant, source: IncomeSource | None, values: dict[str, Any]
) -> None:
    if source is None:
        eco.add_income_source(covenant, values)
    else:
        for key, value in values.items():
            setattr(source, key, value)


def income_form(covenant: Covenant, source: IncomeSource | None) -> Form:
    return Form(
        income_title(source),
        lambda: income_fields(source),
        lambda values: apply_income(covenant, source, values),
    )


def settle_form(
    saga: Saga, covenant: Covenant, resource: Possession | IncomeSource
) -> Form:
    """Record the story that settled a contested resource: it is secured
    for five years from then, and the Diary says so."""
    name = resource.name or "This resource"

    def apply(values: dict[str, Any]) -> list[str]:
        year = values["year"]
        cov_rules.settle_resource(resource, year)
        secured = f"Secured through {resource.secured_until}."
        covenant.diary.append(
            CovenantDiaryEntry(
                year,
                saga.current_season,
                f"{name} settled",
                " ".join(part for part in (values["story"], secured) if part),
                category="Covenant Season",
            )
        )
        return notes(f"{escape(name)}: {secured}")

    return Form(
        f"Settle {escape(name)}",
        lambda: [
            DialogField("year", "Settled in (year)", "int", saga.current_year),
            DialogField("story", "What settled it", "text", ""),
        ],
        apply,
        live=lambda values: (
            f"Secured through {int(values.get('year') or 0) + cov_rules.SECURED_YEARS - 1}"
            f": one story secures it for {cov_rules.SECURED_YEARS} years (DE p. 181)."
        ),
        save_label="Settle",
    )


#: The Harvest form's help page.
HARVEST_HELP = "harvest-vis"


def harvesters(saga: Saga, covenant: Covenant) -> list[tuple[str, str]]:
    """Who may be named as harvester: the covenfolk ("" as its value), then
    the covenant's magi, companions and grogs."""
    people = [
        (escape(c.name), c.id)
        for kind, _title in SEASON_KINDS
        for c in covenant_people(saga, covenant, kind)
    ]
    return [(vis_harvest.COVENFOLK, ""), *people]


def harvest_form(saga: Saga, covenant: Covenant, source: Possession) -> Command:
    """Harvest a vis source by hand: who went, how many pawns this year (its
    usual yield, unless the year was poor or rich) and what happened. Refused,
    with the reason, when it can't be harvested now (vis_harvest)."""
    name = source.name or f"{source.art} vis source"
    why = vis_harvest.refusal(saga, source)
    if why:
        return Refuse(f"Harvest {escape(name)}", escape(why))

    def apply(values: dict[str, Any]) -> list[str]:
        person = saga.character(values["harvester"]) if values["harvester"] else None
        entry = vis_harvest.harvest(
            saga,
            covenant,
            source,
            values["pawns"],
            person.name if person is not None else vis_harvest.COVENFOLK,
            values["note"],
        )
        return notes(escape(entry.details))

    return Form(
        f"Harvest {escape(name)}",
        lambda: [
            DialogField(
                "harvester",
                "Harvester",
                "select",
                "",
                options=harvesters(saga, covenant),
                hint="Who went to gather it (Covenants p. 35).",
            ),
            DialogField(
                "pawns",
                "Pawns",
                "int",
                source.pawns,
                hint=f"Its usual yield is {source.pawns} pawn(s) of {source.art}: "
                "change it for this year's harvest only.",
            ),
            DialogField("note", "What happened", "text", ""),
        ],
        apply,
        validate=lambda values: (
            "Pawns can't be fewer than 0." if (values.get("pawns") or 0) < 0 else None
        ),
        save_label="Harvest",
        help_id=HARVEST_HELP,
    )


def purchase_fields(saga: Saga, purchase: Purchase | None) -> list[DialogField]:
    return [
        DialogField(
            "name", "What", "text", purchase.name if purchase else "", required=True
        ),
        DialogField(
            "kind",
            "Kind",
            "select",
            purchase.kind if purchase else "Other",
            options=pairs(PURCHASE_KINDS),
            required=True,
        ),
        DialogField(
            "pounds",
            "Pounds",
            "optfloat",
            purchase.pounds if purchase else None,
            required=True,
            hint="The Price List: Covenants p. 71.",
        ),
        DialogField(
            "season",
            "Season",
            "select",
            purchase.season if purchase else saga.current_season,
            options=pairs(SEASONS),
            required=True,
        ),
        DialogField("note", "Note", "text", purchase.note if purchase else ""),
    ]


def _pounds_problem(values: dict[str, Any]) -> str | None:
    return "A purchase costs something." if (values["pounds"] or 0) <= 0 else None


def purchase_form(saga: Saga, covenant: Covenant, purchase: Purchase | None) -> Form:
    """Add or edit a line of The Year's Purchases."""

    def apply(values: dict[str, Any]) -> None:
        if purchase is None:
            covenant.economics.purchases.append(
                Purchase(f"purchase_{new_instance_id()}", **values)
            )
            return
        for key, value in values.items():
            setattr(purchase, key, value)

    return Form(
        "Add a Purchase" if purchase is None else f"Edit {escape(purchase.name)}",
        lambda: purchase_fields(saga, purchase),
        apply,
        validate=_pounds_problem,
    )


def _buy_good_form(saga: Saga, covenant: Covenant, good: GoodDef) -> Form:
    """How much of a good, and of what quality."""
    prices = dict(gd.buying_prices(good))
    unit = gd.buying_unit(good)

    def cost(values: dict[str, Any]) -> float:
        return prices[values["quality"]] * (values.get("quantity") or 0)

    def apply(values: dict[str, Any]) -> None:
        quality, quantity = values["quality"], values["quantity"]
        covenant.economics.purchases.append(
            Purchase(
                f"purchase_{new_instance_id()}",
                f"{good.name} ({quality}), {gd.number(quantity)} {unit}",
                cost(values),
                PURCHASE_GOODS,
                saga.current_season,
                good.id,
            )
        )

    return Form(
        f"Buy {escape(good.name)}",
        lambda: [
            DialogField(
                "quality",
                "Quality",
                "select",
                "Standard" if "Standard" in prices else next(iter(prices)),
                options=[
                    (f"{quality}: £{gd.number(price)} a {unit}", quality)
                    for quality, price in prices.items()
                ],
                required=True,
            ),
            DialogField(
                "quantity", f"How many ({unit})", "optfloat", 1.0, required=True
            ),
        ],
        apply,
        validate=lambda values: (
            None if (values["quantity"] or 0) > 0 else "Buy at least some of it."
        ),
        live=lambda values: f"£{gd.number(cost(values))} onto this year's Sundry.",
        save_label="Buy",
    )


def buy_from_goods(saga: Saga, covenant: Covenant) -> Choose:
    """Choose a priced good from the Goods catalog, then how much."""
    return Choose(
        "Buy from Goods",
        lambda: [
            Choice(escape(good.name), good, escape(good.note))
            for good in gd.listed(saga)
            if gd.buying_prices(good)
        ],
        lambda good: _buy_good_form(saga, covenant, good),
        kind=PickerKind.CATALOG,
        picker="buy_goods",
        catalog="goods",
    )


def purchase_ops(saga: Saga, covenant: Covenant) -> SectionOps:
    """The Year's Purchases: Add, Edit and Delete. Buy from Goods adds too."""
    entries = covenant.economics.purchases
    return SectionOps(
        add=lambda: purchase_form(saga, covenant, None),
        edit=lambda index: purchase_form(saga, covenant, entries[index]),
        remove=lambda index: delete(entries, index, entries[index].name),
        rows=names(entries),
    )


def income_ops(covenant: Covenant) -> SectionOps:
    """Sources of Income: Add, Edit and Delete."""
    sources = covenant.economics.income_sources
    return SectionOps(
        add=lambda: income_form(covenant, None),
        edit=lambda index: income_form(covenant, sources[index]),
        remove=lambda index: Confirm(
            f"Delete {escape(sources[index].name or 'this source of income')}?",
            lambda: sources.remove(sources[index]),
        ),
        rows=lambda: [s.name or "(unnamed)" for s in sources],
    )


#: What the user types on a table row, by `Economics` attribute.
ECONOMICS_TYPED_LABELS: dict[str, str] = {
    "tithes": "Amount (pounds a year)",
    "inflation": "Amount (pounds a year)",
    "sundry": "Amount (pounds a year, at least 1, before purchases)",
    "magic_savings": "Savings (pounds a year)",
    "emergency_savings": "Savings (pounds a year)",
}


def economics_row_fields(
    covenant: Covenant, which: str, row: eco.Row, saga: Saga | None = None
) -> list[DialogField]:
    """A Yearly Expenditure (`which` "expenditure") or Cost Savings row:
    the figures typed rather than calculated, and its Notes (the Magic row
    also its devices, Ritual castings and magical grain, given the saga)."""
    economics = covenant.economics
    first = "Cost" if which == "expenditure" else "Quantity"
    fields = [DialogField("_n", "Row", "info", row.name)]
    if row.typed:
        fields += [
            DialogField(
                attribute,
                ECONOMICS_TYPED_LABELS[attribute],
                "int",
                getattr(economics, attribute),
            )
            for attribute in row.typed
        ]
    else:
        fields += [
            DialogField("_c", f"{first} (calculated)", "info", eco.money(row.first)),
            DialogField("_s", "Savings (calculated)", "info", eco.money(row.savings)),
        ]
    if row.key == "wages":
        fields.append(
            DialogField(
                "soldier_pay",
                "Pence a day per soldier",
                "int",
                economics.soldier_pay,
                hint="Each adds a pound of Wages a year (DE p. 193).",
            )
        )
    if row.key == "magic" and saga is not None:
        fields += magic_savings_fields(saga, covenant)
    fields.append(
        DialogField("notes", "Notes", "text", economics.notes.get(row.key, ""))
    )
    return fields


#: What each kind of work is called on the Magic row's form.
_WORK_NAMES: dict[DeviceWorkKind, str] = {
    "labor": "Laborers' work",
    "craft": "A craft's work",
    "direct": "Saves a category directly",
}

#: A device's "work it does" choices on the Magic row's form.
_WORK_CHOICES: list[tuple[str, str]] = [("None", eco.NO_WORK)] + [
    (_WORK_NAMES[kind], kind) for kind in DEVICE_WORK_KINDS
]


def _device_work_fields(
    device: EnchantedDevice, work: DeviceWork | None, crafts: list[tuple[str, str]]
) -> list[DialogField]:
    """One device's work on the Magic row's form: the kind of work, then
    the craft or the cost it saves, shown only for that kind."""
    key = eco.WORK_PREFIX + device.id
    kind = work.kind if work else eco.NO_WORK
    offered = [value for _, value in crafts]
    craft = eco.craft_choice(work) if work and work.kind == "craft" else ""
    if craft not in offered:
        craft = offered[0]
    saves = work.saves if work and work.kind == "direct" else "Consumables"
    return [
        DialogField(
            key,
            f"{escape(device.name)}: work it does",
            "select",
            kind,
            options=_WORK_CHOICES,
            hint=f"{tme_books.device_magnitudes(device)} magnitude(s): a pound "
            "each a year (Covenants p. 67).",
        ),
        DialogField(
            eco.CRAFT_PREFIX + device.id,
            "Its craft",
            "select",
            craft,
            options=crafts,
            hint="Shares the craft's limit with its craftspeople.",
            show_if=lambda v: v.get(key) == "craft",
        ),
        DialogField(
            eco.DIRECT_PREFIX + device.id,
            "The cost it saves",
            "select",
            saves,
            options=eco.saved_cost_choices(),
            hint="At most the whole cost.",
            show_if=lambda v: v.get(key) == "direct",
        ),
    ]


def magic_savings_fields(saga: Saga, covenant: Covenant) -> list[DialogField]:
    """The Magic row's own figures (Covenants p. 67; Transforming Mythic
    Europe pp. 120-121): the work each of the covenant's devices does for
    its covenfolk, the magnitudes of Ritual spells cast for it this year,
    and its store of grain made by magic."""
    economics = covenant.economics
    crafts = eco.craft_choices(saga, covenant)
    fields: list[DialogField] = []
    for device in eco.covenant_devices(saga, covenant):
        fields += _device_work_fields(
            device, economics.device_work.get(device.id), crafts
        )
    fields += [
        DialogField(
            "ritual_magnitudes",
            "Ritual magnitudes cast this year",
            "int",
            economics.ritual_magnitudes,
            hint="Five pounds each (Covenants p. 67); back to 0 at the year's end.",
        ),
        DialogField(
            "magic_grain",
            "Magical grain in store (bushels)",
            "int",
            economics.magic_grain,
            hint=f"Fill the Capacious Silo makes {tme_books.SILO_BUSHELS:,}; each "
            f"point of inhabitants eats {tme_books.BUSHELS_PER_POINT} a year "
            "(TME pp. 120-121).",
        ),
        DialogField(
            "grain_care",
            "Its store",
            "select",
            economics.grain_care,
            options=pairs(GRAIN_CARE),
            hint="Protected well loses a twentieth a year, protected a tenth, "
            "covered only a fifth (TME p. 121).",
        ),
        DialogField(
            "bread_share",
            "Bread in the provisions",
            "select",
            economics.bread_share,
            options=pairs(BREAD_SHARES),
            hint="Half saves 5 shillings a point of inhabitants, three quarters "
            "7 1/2 (TME p. 120).",
        ),
    ]
    return fields


def economics_row_form(
    covenant: Covenant, which: str, row: eco.Row, saga: Saga | None = None
) -> Form:
    return Form(
        f"Edit {row.name}",
        lambda: economics_row_fields(covenant, which, row, saga),
        lambda values: eco.apply_row_edit(covenant.economics, row.key, values),
        validate=lambda values: eco.row_problem(row.key, values),
    )


#: What the emergency draw asks.
DRAW_QUESTION = "Draw from Wealth to cover the deficit?"


def emergency_draw(covenant: Covenant, row: eco.Row, summary: eco.Summary) -> Confirm:
    """With a deficit, editing Emergency Savings first asks whether to
    cover it from Wealth: all of it, or as much as Wealth holds; or to
    edit the row as usual instead."""
    deficit = -summary.surplus_deficit
    draw = eco.emergency_draw(summary)
    outcome = (
        f"This moves {draw} from Wealth into Emergency Savings."
        if draw == deficit
        else f"Wealth only covers {draw} of it: all of it is drawn, and "
        f"{deficit - draw} stays uncovered."
    )

    def apply() -> list[str]:
        eco.draw_from_wealth(covenant, draw)
        return notes(f"Drew {draw} from Wealth to cover the deficit.")

    return Confirm(
        f"{DRAW_QUESTION}\n\nDeficit: {deficit}    Wealth: {summary.wealth}\n"
        f"{outcome}\n\nOr edit {escape(row.name)} to type the savings yourself.",
        apply,
        yes_label="Draw from Wealth",
        title=row.name,
        others=(
            Answer(
                f"Edit {row.name}", lambda: economics_row_form(covenant, "savings", row)
            ),
        ),
    )


def edit_economics_row(saga: Saga, covenant: Covenant, which: str, index: int):
    """Edit a Yearly Expenditure or Cost Savings row (by its index in the
    table). Emergency Savings, with a deficit and Wealth to draw on, offers
    the draw first."""
    summary = eco.summarize(saga, covenant)
    rows = summary.expenditure if which == "expenditure" else summary.savings
    row = rows[index]
    if (
        row.key == "emergency_savings"
        and summary.surplus_deficit < 0
        and eco.emergency_draw(summary) > 0
    ):
        return emergency_draw(covenant, row, summary)
    return economics_row_form(covenant, which, row, saga)


def economics_row_ops(saga: Saga, covenant: Covenant, which: str) -> SectionOps:
    """Yearly Expenditure or Cost Savings (`which`): Edit only."""

    def rows() -> list[str]:
        summary = eco.summarize(saga, covenant)
        listed = summary.expenditure if which == "expenditure" else summary.savings
        return [row.name for row in listed]

    return SectionOps(
        edit=lambda index: edit_economics_row(saga, covenant, which, index),
        rows=rows,
    )
