"""What a character has with them, and how much it weighs them down: their
weapons, armor and other things as the sheet and the Creation Worksheet list
them, and the forms that add, change, move, give and delete one (DE pp.
399-403)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Final, Literal, cast

from ..catalog import Ability, Armor, Catalog, Weapon
from ..commands import GiveGear, Put, RecordsRead
from ..records import (
    UNNAMED,
    ArmorCoverage,
    Character,
    GearItem,
    GearPlace,
    closed_words,
)
from ..rules import (
    BURDEN_CITATION,
    BURDENS,
    Breakdown,
    HeldGear,
    RuleContext,
    burden_total,
    characteristic_total,
    count,
    encumbrance_total,
    held_gear,
    load_total,
    protection_total,
    worn_armor,
)
from ..seats import Viewer, can_read
from ..store import SagaReads, Stored
from .creation import called, deleting, saving, signed
from .description import OUT_OF_PLAY, UNKNOWN
from .entry_choices import Asking
from .forms import Act, Answer, Asked, FormRequest
from .gear_form import COSTS
from .sheet import (
    CellPick,
    Entry,
    Fact,
    Passage,
    Remark,
    SectionView,
    SeenContext,
    Summary,
    with_text,
)
from .subject import Subject, subject

Kind = Literal["weapon", "armor", "item"]
_KINDS: Final[Mapping[Kind, str]] = MappingProxyType(
    {"weapon": "Weapon or shield", "armor": "Armor", "item": "Other item"}
)
PLACES: Final[Mapping[GearPlace, str]] = MappingProxyType(
    {
        "in_hand": "In hand",
        "worn": "Worn",
        "carried": "Carried",
        "left_behind": "Left behind",
    }
)
#: What the Diary says they did with a piece they moved there.
_MOVED: Final[Mapping[GearPlace, str]] = MappingProxyType(
    {
        "in_hand": "has {} in hand",
        "worn": "wears {}",
        "carried": "carries {}",
        "left_behind": "left {} behind",
    }
)
_PLACES_OF: Final[Mapping[Kind, tuple[GearPlace, ...]]] = MappingProxyType(
    {
        "weapon": ("in_hand", "carried", "left_behind"),
        "armor": ("worn", "carried", "left_behind"),
        "item": ("carried", "left_behind"),
    }
)
GIVE: Final = "Give to…"
GIFT_RECORDED: Final = "Both sides' Diaries record the gift."
_WHERE: Final = "Where"
WEAPON_COLUMNS: Final = (
    "Name",
    _WHERE,
    "Cost",
    "Qty",
    "Init",
    "Atk",
    "Dfn",
    "Dam",
    "Load",
)
ARMOR_COLUMNS: Final = ("Name", _WHERE, "Cost", "Qty", "Prot", "Load")
ITEM_COLUMNS: Final = ("Name", _WHERE, "Qty", "Load")
#: What an Armor Protection ends in, and its note opens with, when it isn't the
#: armor's own.
CHANGED: Final = "*"
#: What the Creation Worksheet has, of every kind in one list.
_STARTING_COLUMNS: Final = ("Item", _WHERE, "Cost", "Qty", "Load")
#: What a piece's details call each figure of its entry's, by its column.
_WORTH: Final[Mapping[str, str]] = MappingProxyType(
    {
        "Init": "Init",
        "Atk": "Attack",
        "Dfn": "Defense",
        "Dam": "Damage",
        "Prot": "Protection",
    }
)
#: The columns of figures, which each list has some of.
_FIGURES: Final = ("Qty", *_WORTH, "Load")


def figures_among(columns: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(each for each in columns if each in _FIGURES)


# --- What is said of a piece ---


def _kind(piece: GearItem) -> Kind:
    if piece.entry is None:
        return "item"
    return "armor" if piece.coverage else "weapon"


def _named(held: HeldGear) -> str:
    """What its row is called: armor with how much of them it covers."""
    coverage = held.piece.coverage
    return f"{held.label}, {coverage}" if coverage else held.label


def _too_weak(context: RuleContext, held: HeldGear) -> str:
    """That they aren't strong enough for it, with no full stop; empty if they
    are."""
    if held.needs is None:
        return ""
    strength = characteristic_total(context, "strength").total
    who = context.character.name or UNNAMED
    return f"Needs Strength {signed(held.needs)} and {who} has {signed(strength)}"


def _figures(held: HeldGear) -> dict[str, str]:
    """What its row says under each column of figures."""
    said = {"Qty": str(held.piece.quantity), "Load": str(held.load)}
    match held.entry:
        case Weapon() as weapon:
            said |= {
                "Init": signed(weapon.initiative),
                "Atk": signed(weapon.attack or 0),
                "Dfn": signed(weapon.defense),
                "Dam": signed(weapon.damage or 0),
            }
        case _ if held.covers:
            said["Prot"] = signed(held.covers.protection)
        case _:
            pass
    return said


def _cost(held: HeldGear) -> str:
    entry = held.entry
    return COSTS[entry.cost] if entry and entry.cost else ""


def _missing(catalog: Catalog, piece: GearItem) -> str:
    """Why the catalog has nothing to say of it; empty if it has."""
    if piece.entry is None or catalog.get(piece.entry):
        return ""
    return OUT_OF_PLAY if catalog.known(piece.entry) else UNKNOWN


def _made_of(held: HeldGear, catalog: Catalog) -> tuple[Fact, ...]:
    """The weapon it is with what it takes to use, or the armor it is if it
    goes by a name of its own."""
    match held.entry:
        case Weapon() as weapon:
            ability = catalog.known(weapon.ability)
            asks = (
                ability.name if isinstance(ability, Ability) else "",
                f"Min Str {signed(weapon.min_strength or 0)}",
                f"range {count(weapon.range, 'pace')}" if weapon.range else "",
            )
            label = "Shield" if weapon.type == "shield" else "Weapon"
            said = f"{weapon.name} ({', '.join(filter(None, asks))})"
            return (Fact(label=label, value=said),)
        case Armor() as armor if held.piece.name:
            return (Fact(label="Armor", value=armor.name),)
        case _:
            pass
    return ()


def _details(context: RuleContext, held: HeldGear) -> Summary:
    piece, cost, figures = held.piece, _cost(held), _figures(held)
    weak = _too_weak(context, held)
    broken = Remark(mark="✘", words=f"{weak}, so it can't be used.")
    said = Summary(
        title=_named(held),
        facts=(
            *_made_of(held, context.catalog),
            Fact(label=_WHERE, value=PLACES[piece.place]),
            *((Fact(label="Cost", value=cost),) if cost else ()),
            Fact(label="Quantity", value=str(piece.quantity)),
            *(
                Fact(label=label, value=figures[column])
                for column, label in _WORTH.items()
                if column in figures
            ),
            *(() if held.uncounted else (Fact(label="Load", value=str(held.load)),)),
            *(
                (Fact(label="Description", value=piece.description),)
                if piece.description
                else ()
            ),
        ),
        remarks=(broken,) if weak else (),
        note=held.uncounted,
    )
    return with_text(said, held.entry) if held.entry else said


def _entry(
    context: RuleContext, key: str, held: HeldGear, columns: tuple[str, ...]
) -> Entry:
    """Its row under `columns`: its name, then what each of the rest asks."""
    said = {_WHERE: PLACES[held.piece.place], "Cost": _cost(held)} | _figures(held)
    if held.uncounted:
        said |= {"Cost": _missing(context.catalog, held.piece), "Load": ""}
    return Entry(
        key=key,
        cells=(_named(held), *(said.get(each, "") for each in columns[1:])),
        citation=held.entry.citation if held.entry else None,
        details=_details(context, held),
        is_broken=bool(_too_weak(context, held)),
    )


def _listed(
    columns: tuple[str, ...], kind: Kind | None = None
) -> Callable[..., tuple[Entry, ...]]:
    """Their gear of one kind, or of every kind, under `columns`."""

    def entries(context: SeenContext) -> tuple[Entry, ...]:
        rules = context.rules
        return tuple(
            # A piece never saved by the writer may have no id to know it by.
            _entry(rules, held.piece.id or f"#{at}", held, columns)
            for at, held in enumerate(held_gear(rules))
            if kind in (None, _kind(held.piece))
        )

    return entries


weapons = _listed(WEAPON_COLUMNS, "weapon")
armor = _listed(ARMOR_COLUMNS, "armor")
other_items = _listed(ITEM_COLUMNS, "item")


# --- What it all weighs ---


def encumbrance(context: SeenContext) -> tuple[Entry, ...]:
    """Load, Burden and Encumbrance, each worked out in its details, and the
    Protection of the armor they wear."""
    rules = context.rules
    load, burden = load_total(rules), burden_total(rules)
    least = max(each for each in BURDENS if load.total >= each)
    loads = Fact(label="Load", value=str(load.total))
    # A Burden that a Flaw makes higher isn't what the table has for a Load.
    of_load = f", from a Load of {least}" if least else ""
    burdens = Fact(
        label="Burden",
        value=f"{burden.total}{of_load if burden.total == BURDENS[least] else ''}",
    )
    weighed = _weighed(rules, load)

    def worked(
        name: str, total: Breakdown, facts: tuple[Fact, ...], *, by_line: bool = True
    ) -> Entry:
        return Entry(
            key=name,
            cells=(name, str(total.total)),
            citation=BURDEN_CITATION,
            # Its notes name what isn't counted, which `weighed` already does.
            breakdown=replace(total, notes=()) if by_line else None,
            details=Summary(
                title=name, subtitle=str(total.total), facts=facts, passages=weighed
            ),
        )

    mark = CHANGED if _protection_notes(rules) else ""
    protection = f"{protection_total(rules).total}{mark}"
    return (
        worked("Load", load, (), by_line=False),
        worked("Burden", burden, (loads,)),
        worked("Encumbrance", encumbrance_total(rules), (loads, burdens)),
        Entry(key="Armor Protection", cells=("Armor Protection", protection)),
    )


def _protection_notes(context: RuleContext) -> tuple[str, ...]:
    """Why their Armor Protection isn't what their armor's own row says."""
    worn = worn_armor(context)
    changes = ", ".join(
        f"{signed(line.amount)} from {line.label}"
        for line in protection_total(context).lines
        if not worn or line.source_id != worn.piece.entry
    )
    return (f"{CHANGED} Includes {changes}",) if changes else ()


def _weighed(context: RuleContext, load: Breakdown) -> tuple[Passage, ...]:
    """What makes up their Load, the heaviest first, and what doesn't count."""
    carried = tuple(
        f"{line.label}: {line.amount}"
        for line in sorted(load.lines, key=lambda line: -line.amount)
        if line.amount
    )
    uncounted = tuple(
        f"{held.several}: "
        + ("left behind" if held.piece.place == "left_behind" else held.uncounted)
        for held in held_gear(context)
        if held.uncounted or held.piece.place == "left_behind"
    )
    said = (
        Passage(title="Load carried:", lines=carried),
        Passage(title="Not counted:", lines=uncounted),
    )
    return tuple(each for each in said if each.lines)


# --- What the viewer may do ---


def _acts(found: Subject, piece: GearItem, *, gives: bool) -> tuple[Act, ...]:
    who = {"character_id": found.character.id, "item_id": piece.id}
    return (
        Act(label="Edit", form=EditGearForm(**who)),
        Act(label="Delete", form=DeleteGearForm(**who), intent="take_off"),
        *((Act(label=GIVE, form=GiveGearForm(**who)),) if gives else ()),
    )


def with_gear_acts(
    found: Subject, listed: SectionView, *, gives: bool = True
) -> SectionView:
    """Pieces of their gear, each with where it is to change in its row and
    what else may be done with it, for whoever runs or plays them."""
    if found.standing == "anyone":
        return listed
    who = found.character
    had = {piece.id: piece for piece in who.gear}

    def acting(entry: Entry) -> Entry:
        if (piece := had.get(entry.key)) is None:
            return entry
        moves = tuple(
            Act(
                label=PLACES[place],
                form=MoveGearForm(
                    character_id=who.id,
                    version=found.read.versions[who.id],
                    item_id=piece.id,
                    place=place,
                ),
            )
            for place in _PLACES_OF[_kind(piece)]
            # Of several suits, none is worn.
            if place != "worn" or piece.quantity == 1
        )
        return replace(
            entry,
            acts=_acts(found, piece, gives=gives),
            pick=CellPick(column=_WHERE, choices=moves),
        )

    return replace(
        listed,
        entries=tuple(acting(each) for each in listed.entries),
        entry_acts=("Edit", "Delete", *((GIVE,) if gives else ())),
    )


def with_gear_notes(found: Subject, listed: SectionView) -> SectionView:
    """Personal Gear on a sheet, with what its Armor Protection includes."""
    noted = replace(listed, notes=_protection_notes(found.context))
    return _with_add(found, noted)


def _with_add(found: Subject, listed: SectionView) -> SectionView:
    if found.standing == "anyone":
        return listed
    form = AddGearForm(character_id=found.character.id)
    add = Act(label="Add", form=form, in_full="Add to Personal Gear")
    return replace(listed, acts=(add,))


def starting_gear(found: Subject) -> SectionView:
    """What someone In Creation starts with, in one list."""
    entries = _listed(_STARTING_COLUMNS)(found.viewed)
    listed = SectionView(
        key="gear",
        title=f"Gear ({len(entries)})",
        columns=_STARTING_COLUMNS,
        numeric_columns=figures_among(_STARTING_COLUMNS),
        entries=entries,
        empty="No gear yet.",
    )
    return _with_add(found, with_gear_acts(found, listed, gives=False))


def weights(context: RuleContext) -> tuple[Fact, ...]:
    """Load, Burden and Encumbrance, each as its total alone."""
    totals = {
        "Load": load_total(context),
        "Burden": burden_total(context),
        "Encumbrance": encumbrance_total(context),
    }
    return tuple(
        Fact(label=label, value=str(total.total)) for label, total in totals.items()
    )


# --- The forms ---


def _with(character: Character, piece: GearItem) -> Character:
    """The character with `piece` as it is now, or new if it has no id. The
    armor they wore is carried once `piece` is worn instead."""
    others = (
        replace(each, place="carried")
        if piece.place == each.place == "worn" and each.id != piece.id
        else each
        for each in character.gear
    )
    if not piece.id:
        return replace(character, gear=(*others, piece))
    return replace(
        character, gear=tuple(piece if e.id == piece.id else e for e in others)
    )


def _found(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog, item_id: str
) -> tuple[Subject, HeldGear] | None:
    """The character and one piece they have; None if `viewer` may not change
    it or it is gone."""
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    if found is None or not item_id:
        return None
    held = held_gear(found.context)
    return next(((found, each) for each in held if each.piece.id == item_id), None)


#: A weapon or armor by catalog id, and how much of them the armor covers; None
#: twice for a plain item.
type _What = tuple[str | None, ArmorCoverage | None]
type _Ways = tuple[ArmorCoverage, ...]


def _asked(
    asking: Asking, kind: Kind, what: _What | None, was: GearItem | None = None
) -> GearItem | None:
    """Ask the rest of a piece that is `what`, starting from how it `was`; None
    while the answers make none."""
    plain = kind == "item"
    name = asking.words(
        "name",
        "Name",
        was.name if was else "",
        "Say what it is." if plain else "",
        "e.g. Rope" if plain else "",
        "" if plain else "Its own name, if it has one.",
    )
    quantity = asking.number("quantity", "Quantity", was.quantity if was else 1)
    load = 0
    if plain:
        load = asking.number("load", "Load", was.load if was else 0, "Of each.")
    where = asking.pick(
        f"{kind}_where",
        _WHERE,
        {each: PLACES[each] for each in _PLACES_OF[kind]},
        was.place if was else "carried",
    )
    description = asking.long_words(
        "description", "Description", was.description if was else ""
    )
    if what is None or asking.problem or asking.unmade:
        return None
    entry, coverage = what
    try:
        return GearItem(
            id=was.id if was else "",
            entry=entry,
            coverage=coverage,
            name=name,
            quantity=quantity,
            load=load,
            place=cast("GearPlace", where),
            description=description.strip(),
        )
    except ValueError as wrong:
        asking.wrong(str(wrong))
        return None


_WAYS = cast("_Ways", closed_words(ArmorCoverage))


def _weapon(asking: Asking) -> _What | None:
    """Ask which weapon or shield it is. Two of one name go by their Abilities."""
    catalog = asking.context.catalog
    offered = [
        each
        for each in catalog.entries.values()
        if isinstance(each, Weapon) and not each.is_unarmed
    ]
    names = [each.name for each in offered]

    def told(weapon: Weapon) -> str:
        used = catalog.known(weapon.ability)
        if names.count(weapon.name) == 1 or used is None:
            return weapon.name
        return f"{weapon.name} ({used.name})"

    named = {each.id: told(each) for each in offered}
    picked = asking.pick("weapon", "Weapon", in_name_order(named))
    return (picked, None) if picked else None


def _suit(asking: Asking, suits: Iterable[Armor], now: str = "") -> _What | None:
    """Ask which of the `suits` it is, and how much of them it covers."""
    ways: dict[str, _What] = {}
    named: dict[str, str] = {}
    for suit in suits:
        for way in _WAYS:
            if suit.is_made_as(GearItem(entry=suit.id, coverage=way)):
                ways[f"{suit.id} {way}"] = (suit.id, way)
                named[f"{suit.id} {way}"] = f"{suit.name}, {way}"
    picked = asking.pick("armor", "Armor", in_name_order(named), now)
    return ways[picked] if picked else None


def in_name_order(named: Mapping[str, str]) -> dict[str, str]:
    """What may be picked, by the value of each, in the order of the names."""
    return dict(sorted(named.items(), key=lambda each: (each[1].casefold(), each[0])))


def _saves(
    found: Subject,
    title: str,
    asked: Callable[[Asking], GearItem | None],
    did: Callable[[HeldGear], str],
) -> FormRequest:
    """A form that keeps the piece its answers come to, saying what to know of
    it and refusing what they couldn't have beside the rest."""

    def alone(piece: GearItem) -> HeldGear:
        whose = replace(found.character, gear=(piece,))
        return held_gear(replace(found.context, character=whose))[0]

    def answered(given: Mapping[str, Answer]) -> tuple[Asking, Character | None, str]:
        asking = Asking(found.context, given)
        piece = asked(asking)
        if piece is None:
            return asking, None, ""
        held = alone(piece)
        if weak := _too_weak(found.context, held):
            asking.advice.append(f"☞ {weak}. It can still be carried.")
        try:
            return asking, _with(found.character, piece), did(held)
        except ValueError as wrong:
            asking.wrong(str(wrong))
            return asking, None, ""

    def asks(given: Mapping[str, Answer]) -> Asked:
        asking, _, _ = answered(given)
        return Asked(
            questions=tuple(asking.questions),
            problem=asking.problem,
            advice="\n".join(asking.advice),
        )

    def build(answers: Mapping[str, Answer]) -> Put:
        asking, then, words = answered(answers)
        if then is None:
            raise ValueError(asking.problem or "Say what it is.")
        return saving(found, then, words)

    return FormRequest(title=title, asks=asks, build=build, confirm="Save")


@dataclass(frozen=True, slots=True, kw_only=True)
class AddGearForm:
    """A weapon, shield or suit of armor out of the catalog, or anything else by
    its name, for someone to have."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None:
            return None

        def asked(asking: Asking) -> GearItem | None:
            kind = cast(
                "Kind",
                asking.pick("kind", "Kind", {k: _KINDS[k] for k in _KINDS}, "weapon"),
            )
            if kind not in _KINDS:
                return None
            if kind == "item":
                return _asked(asking, kind, (None, None))
            suits = (e for e in catalog.entries.values() if isinstance(e, Armor))
            what = _weapon(asking) if kind == "weapon" else _suit(asking, suits)
            return _asked(asking, kind, what)

        return _saves(
            found,
            "Add to Personal Gear",
            asked,
            lambda held: f"has {held.several}",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditGearForm:
    """A piece of their gear, as anything but another weapon or armor."""

    character_id: str
    item_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        got = _found(saga, viewer, self.character_id, catalog, self.item_id)
        if got is None:
            return None
        found, was = got
        piece, entry = was.piece, was.entry

        def asked(asking: Asking) -> GearItem | None:
            what: _What | None = (piece.entry, piece.coverage)
            if isinstance(entry, Armor):
                now = f"{entry.id} {piece.coverage}"
                what = _suit(asking, (entry,), now)
            return _asked(asking, _kind(piece), what, piece)

        return _saves(
            found, f"Edit {was.label}", asked, lambda held: f"has {held.several}"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteGearForm:
    """Whether to delete a piece of their gear, or all of several alike."""

    character_id: str
    item_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        got = _found(saga, viewer, self.character_id, catalog, self.item_id)
        if got is None:
            return None
        found, gone = got
        left = tuple(e for e in found.character.gear if e.id != gone.piece.id)
        then = replace(found.character, gear=left)
        return deleting(found, gone.several, then, gone.several)


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveGearForm:
    """A piece of their gear put somewhere else, which asks nothing. Armor put
    on takes the place of what they wore, which they carry."""

    character_id: str
    #: The character's version as the page with the row was drawn.
    version: int
    item_id: str
    place: GearPlace

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        got = _found(saga, viewer, self.character_id, catalog, self.item_id)
        if got is None:
            return None
        found, held = got
        if held.piece.place == self.place:
            return None
        found = replace(found, read=RecordsRead({self.character_id: self.version}))
        try:
            then = _with(found.character, replace(held.piece, place=self.place))
        except ValueError:
            return None
        did = _MOVED[self.place].format(held.several)
        return FormRequest(
            title=_WHERE,
            asks=lambda _: Asked(questions=()),
            build=lambda _: saving(found, then, did),
        )


def others_known(
    saga: SagaReads, viewer: Viewer, character_id: str
) -> dict[str, Stored[Character]]:
    """Everyone else `viewer` knows of, for something to be given to, by id."""
    return {
        each.record.id: each
        for each in saga.find(Character)
        if each.record.id != character_id and can_read(viewer, each.record)
    }


def to_whom(
    asking: Asking, others: Mapping[str, Stored[Character]], note: str = ""
) -> str:
    """Ask which of the `others` something is given to."""
    named = {id: each.record.name or UNNAMED for id, each in others.items()}
    to = asking.pick("to", "To", in_name_order(named), note=note)
    if not named:
        asking.wrong("There is nobody to give it to.")
    return to


@dataclass(frozen=True, slots=True, kw_only=True)
class GiveGearForm:
    """Whom to give a piece of their gear to, of everyone the viewer knows of,
    and how many of several alike."""

    character_id: str
    item_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            got = _found(saga, viewer, self.character_id, catalog, self.item_id)
            others = others_known(saga, viewer, self.character_id)
        if got is None:
            return None
        found, held = got
        most, giver = held.piece.quantity, called(found.seen)

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, str, int]:
            asking = Asking(found.context, given)
            to = to_whom(asking, others, GIFT_RECORDED)
            many = most
            if most > 1:
                many = asking.number("many", "How many", 1, f"{giver} has {most}.")
            if not 1 <= many <= most:
                asking.wrong(f"Give from 1 to {most}.")
            return asking, to, many

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> GiveGear:
            _, to, many = answered(answers)
            return GiveGear(
                actor=found.actor,
                read=RecordsRead({**found.read.versions, to: others[to].version}),
                character_id=self.character_id,
                item_id=self.item_id,
                quantity=many,
                receiver_id=to,
            )

        return FormRequest(
            title=f"Give {held.label}", asks=asks, build=build, confirm="Give"
        )
