"""What a sheet's Add, Edit and Delete buttons do, independent of how
they are drawn.

A command is one step the user answers: a form to fill (`Form`), a list
to choose from (`Choose`), a question to confirm (`Confirm`) or a file to
read (`ChooseFile`); an `Act` asks nothing and runs at once. Answering
it runs its `apply`, which changes the saga and returns the next step: a
further command (choose an Ability, then fill in its score), the notes to
show the user, None when there is nothing more, a `Then`: the steps so
far kept and saved, and another begun, or a `Go`: another record's page
to open. A form field's chooser runs the same steps and ends with a
`Picked` value instead. A `Refuse`, as the first step or the next, says
why the button can't act, changing nothing. The desktop runs the steps,
then saves the saga and redraws the page.

`SectionOps` holds a section's three verbs, as actions.SECTION_VERBS
names them: `add` builds the first step of adding a row, `edit` and
`remove` the first step of changing or deleting the chosen row (by its
index in the section's list).
"""

from __future__ import annotations

import unicodedata
from collections.abc import (
    Callable,
    Collection,
    Generator,
    MutableSequence,
    Sequence,
)
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import Any

from . import record_links
from .catalog_filters import (
    CATALOGS,
    KIND,
    NOTHING_MATCHES_UNFILTERED,
    CatalogFilters,
    Facet,
    Filter,
    Tick,
)
from .form_spec import DialogField, select_choices
from .handout_layout import Preview, Reading
from .markup import escape, plain
from .models import Saga


@dataclass(frozen=True)
class FormCard:
    """A form's check field drawn as a card: `key` is the field's ("" for a
    choice that can't be changed, which `fixed` then names), `summary` and
    `count` its lines, `detail` (markup) what its inspector shows. A card
    that isn't `usable` is faded and can't be switched, and keeps its value."""

    key: str
    title: str
    summary: str
    count: str
    detail: str
    usable: bool = True
    fixed: str = ""


@dataclass(frozen=True)
class Form:
    """A form of `fields`; `apply` gets its values when it is saved.
    `validate` (the values -> an error, or None) can refuse a save the
    fields alone allow; `live` (the values -> markup) is a line under the
    fields kept up to date as the user types."""

    title: str
    fields: Callable[[], list[DialogField]]
    apply: Callable[[dict[str, Any]], Any]
    validate: Callable[[dict[str, Any]], str | None] | None = None
    live: Callable[[dict[str, Any]], str] | None = None
    save_label: str = "Save"
    #: The button that leaves without saving (Close for a calculator).
    cancel_label: str = "Cancel"
    #: A picture drawn beside the live line from the values, which the
    #: desktop paints: an arms.Arms (or None for none).
    picture: Callable[[dict[str, Any]], Any] | None = None
    #: The form's own help page (help/*.md), if it has one.
    help_id: str = ""
    #: When set, the live text is an inspector: a framed panel at the
    #: form's foot under this heading, saying what the choices so far will
    #: do, rather than a bare line.
    inspector: str = ""
    #: When set, the desktop, given the room, draws the form's check fields
    #: as these cards beside an inspector, under the line `cards_lead`; the
    #: values it gives `apply` are the fields' all the same.
    cards: Callable[[], list[FormCard]] | None = None
    cards_lead: str = ""
    #: When set, a Preview button beside the form's own shows what the
    #: values as they stand will look like, without saving: a written
    #: Handout on its Stationery.
    preview: Callable[[dict[str, Any]], Preview] | None = None
    #: When set, the form only reads: the desktop draws this shown
    #: written Handout on its Stationery in place of the fields, and
    #: closing it answers with no values.
    reading: Reading | None = None
    #: When set, the desktop offers Save as PDF beside Close: this builds
    #: the print_layout.Document to print (a Handout's copy;
    #: print_handouts).
    printed: Callable[[], Any] | None = None
    #: When set, closing the form without saving answers it too: this runs
    #: and what it returns is the next step, as `apply`'s would be (a
    #: question whose silence has a meaning, such as Wizard's Twilight's,
    #: where closing resists). The desktop's Cancel and close do it.
    closed: Callable[[], Any] | None = None

    def dialog_fields(self) -> list[DialogField]:
        """Fields to draw, with long selects exposed as record pickers."""
        build = self.fields
        name = getattr(build, "__qualname__", type(build).__qualname__)
        form_id = self.help_id or f"{build.__module__}.{name}"
        return [
            _picker_for_long_select(spec, picker=f"form-select:{form_id}:{spec.key}")
            for spec in self.fields()
        ]


@dataclass(frozen=True)
class Choice:
    """One entry of a `Choose`: what it shows (markup), the value chosen,
    its details (markup, shown beside the list) and extra words a search
    matches besides the label."""

    label: str
    value: Any
    detail: str = ""
    search: str = ""
    #: The entry's value for each of its Choose's `filters`, as (filter,
    #: value) pairs: ("Type", "Study").
    facets: tuple[tuple[str, str], ...] = ()
    #: When set, the entry can be read in full before it is chosen: this
    #: builds its reading page (a long catalog entry), which the picker
    #: opens. Built only when asked for.
    read: Callable[[], Reading] | None = None
    #: The words a filter shows for a facet value that is a record's id
    #: (a holder, a Story), as (filter, value, words) triples: the value
    #: tells records apart, the words are what the user reads. A value
    #: with none is its own words ("Creo").
    facet_labels: tuple[tuple[str, str, str], ...] = ()
    #: An entry that does something rather than name a record ("A new
    #: picture file...", "Type a name..."): listed first, in italic,
    #: whatever is typed or chosen, and never counted.
    action: bool = False
    #: What A-Z lists the entry by (a_to_z), where not its label: a regio
    #: level by its Place's name and its number, so it stays under it.
    sort: str = ""


class PickerKind(Enum):
    """Which kind of picker a Choose is, which decides its parts: a
    catalog picker lists a catalog's entries (it names the catalog); a
    record picker lists things in the saga; a menu is a short fixed set of
    verbs or kinds, with no search, filters or Show everything, which the
    desktop drops from the button that opens it. The fourth kind, a
    yes-or-no question, is a `Confirm`, not a Choose."""

    CATALOG = "catalog"
    RECORD = "record"
    MENU = "menu"


@dataclass(frozen=True)
class BatchPick:
    """Prepare a tick without saving it and describe the current draft.

    The picker collects the resulting Picked values and passes them in
    order to Choose.apply once the user accepts.
    """

    prepare: Callable[[Any, Sequence[Any]], Command | Picked]
    preview: Callable[[Sequence[Any]], str | Refuse]
    repeatable: Callable[[Any], bool]


@dataclass(frozen=True)
class Choose:
    """A list to choose one entry from, searchable; `apply` gets the
    chosen entry's value. `others` are the entries not offered (from a
    book not in play, or ones the rules say this record can't take),
    listed too only when the user asks to see everything, each marked
    with why (`not_offered`). `kind` says which kind of picker it is, a
    catalog picker names its `catalog`, and a menu its `anchor`."""

    title: str
    choices: Callable[[], list[Choice]]
    apply: Callable[[Any], Any]
    kind: PickerKind = field(kw_only=True)
    #: The catalog a catalog picker lists ("spells", "virtues_flaws").
    catalog: str = field(default="", kw_only=True)
    #: The sentence naming what's missing when the list has nothing at all
    #: (catalog_filters.nothing_listed); none says "Nothing matches.".
    empty: str = ""
    others: Callable[[], list[Choice]] | None = None
    #: The list's own help page (help/*.md), if it has one.
    help_id: str = ""
    #: The filters offered above the list, in order, each narrowing it to
    #: the entries with the value chosen (Choice.facets). A catalog picker
    #: gives none: it takes its catalog's from catalog_filters.CATALOGS
    #: (`bar`). A filter heads nothing: only `headings` does. Each is a
    #: name, a Facet declared with its own words ("Any name"), or a Tick
    #: ("In this Scene").
    filters: tuple[str | Facet | Tick, ...] = ()
    #: Entries listed first, under RECENT, while no filter is chosen and
    #: nothing is typed (repeats of entries further down).
    recent: Callable[[], list[Choice]] | None = None
    #: The filter whose value heads the list's entries, declared apart
    #: from the filters ("" for A-Z with none); a catalog picker's comes
    #: from its catalog.
    headings: str = ""
    #: What the list holds, in the plural ("spells"), which its search
    #: prompt names (search_prompt); "" for a plain "Search…".
    things: str = ""
    #: What a search matches besides the name, which the search prompt
    #: says after `things` ("by name or Arts (e.g. CrIg)"); "" for none.
    search_hint: str = ""
    #: A menu's button: a name the button that asks it is marked with
    #: ("inventory_add", "buy_something"), which the desktop drops it
    #: from; never matched against the button's words, so two sections'
    #: Adds each drop their own.
    anchor: str = field(default="", kw_only=True)
    #: Which picker this is, fixed where it is declared ("add_spell"),
    #: under which its filters are remembered while the app is open
    #: (PickerMemory); never its title, so two pickers sharing a title
    #: each remember their own. "" remembers nothing.
    picker: str = field(default="", kw_only=True)
    #: What some filters open on, by filter name, over what the picker
    #: remembers: where the form knows better (who takes part in an Aegis
    #: starts on its covenant). A value no entry has is any.
    starts_on: dict[str, Any] = field(default_factory=dict, kw_only=True)
    batch: BatchPick | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        if (self.kind is PickerKind.CATALOG) != bool(self.catalog):
            raise ValueError(
                f"{self.title!r}: a catalog picker, and only one, names its catalog"
            )
        if self.kind is PickerKind.CATALOG and self.catalog not in CATALOGS:
            raise ValueError(
                f"{self.title!r}: catalog {self.catalog!r} has no entry in the "
                "registry (catalog_filters.CATALOGS)"
            )
        if self.kind is PickerKind.CATALOG and (self.filters or self.headings):
            raise ValueError(
                f"{self.title!r}: a catalog picker takes its filters and "
                "headings from the registry (catalog_filters.CATALOGS)"
            )
        if (self.kind is PickerKind.MENU) != bool(self.anchor):
            raise ValueError(
                f"{self.title!r}: a menu, and only one, names the button that asks it"
            )
        if self.kind is PickerKind.MENU and (
            self.filters or self.recent is not None or self.others is not None
        ):
            raise ValueError(
                f"{self.title!r}: a menu has no filters, recent entries or "
                "Show everything"
            )
        names = {f if isinstance(f, str) else f.name for f in self.filters}
        if self.catalog:
            names.update(f.name for f in CATALOGS[self.catalog].filters)
        if unknown := sorted(set(self.starts_on) - names):
            raise ValueError(
                f"{self.title!r}: starts on filters it doesn't offer: {unknown}"
            )


#: The heading a Choose's recent entries are listed under.
RECENT = "Recent"
#: The heading Show everything's entries are listed under, after the
#: offered ones, in a list with no headings of its own.
NOT_OFFERED = "Not offered"


#: The search hint of a list of spells, whose search matches their Arts.
SPELL_SEARCH_HINT = "by name or Arts (e.g. CrIg)"


def search_prompt(things: str = "", hint: str = "") -> str:
    """A picker's search prompt, naming what it lists and, given a `hint`,
    what a search matches: "Search spells by name or Arts (e.g. CrIg)…"
    ("Search…" for a list that names nothing). Every picker asks this,
    so the words agree."""
    return " ".join(part for part in ("Search", things, hint) if part) + "…"


def facet(choice: Choice, name: str) -> str:
    """`choice`'s value for the filter `name` ("" for none)."""
    return next(iter(facet_values(choice, name)), "")


def facet_values(choice: Choice, name: str) -> list[str]:
    """Every value `choice` has for the filter `name`, `facet`'s first: an
    entry printed under two categories, or in two books, has both."""
    return [value for key, value in choice.facets if key == name and value]


def filter_values(choices: Sequence[Choice], name: str) -> list[str]:
    """The values the filter `name` offers: each one some entry has, in
    the order the entries first have them."""
    return list(dict.fromkeys(v for c in choices for v in facet_values(c, name)))


def facet_words(choices: Sequence[Choice], name: str) -> dict[str, str]:
    """The words the filter `name` shows for each of its values that is an
    id (Choice.facet_labels), by value; a value missing is its own words."""
    return {
        value: words
        for choice in choices
        for key, value, words in choice.facet_labels
        if key == name
    }


def facet_options(each: Facet, choices: Sequence[Choice]) -> list[tuple[str, str]]:
    """What the facet `each` offers over `choices`, as (words, value) in
    its order: what a filter bar draws, the words shown and the
    value chosen."""
    words = facet_words(choices, each.name)
    return [
        (words.get(value, value), value)
        for value in each.values(filter_values(choices, each.name), words)
    ]


def _declared(step: Choose) -> CatalogFilters | None:
    """The registry's filters and headings for `step`, a catalog picker
    (None for any other, or a catalog with none declared)."""
    return CATALOGS.get(step.catalog)


def bar(
    step: Choose, choices: Sequence[Choice], others: Sequence[Choice] | None = None
) -> tuple[Filter, ...]:
    """The filters `step` offers over `choices`, in bar order: its
    catalog's, or a facet (or tick) for each it names itself; a record picker that
    names none offers Kind when its entries, with Show everything's, are
    of more than one kind. A picker that has Show everything's entries
    already passes them as `others`, so the step isn't asked again."""
    declared = _declared(step)
    if declared is not None:
        return declared.filters
    if step.filters:
        return tuple(
            each if isinstance(each, Facet | Tick) else Facet(each)
            for each in step.filters
        )
    if step.kind is PickerKind.RECORD:
        if others is None:
            others = step.others() if step.others is not None else ()
        every = [*choices, *others]
        if len(filter_values(every, KIND)) > 1:
            return (Facet(KIND),)
    return ()


def blank(filters: Sequence[Filter]) -> dict[str, Any]:
    """Each of `filters` with nothing chosen, by name."""
    return {f.name: f.blank for f in filters}


def restored(
    filters: Sequence[Filter],
    saved: object,
    entries: Sequence[Choice],
    others: Sequence[Choice] = (),
) -> dict[str, Any]:
    """What each of `filters` wants, read back from `saved` (what was
    chosen, by filter name) over `entries` and Show everything's `others`
    together: its blank where nothing was kept, or what was kept is no
    longer offered (a facet's value no entry has) or has the wrong shape.
    A record's name, as saved before facets kept ids, still finds the one
    record of that name (Facet.restore)."""
    chosen = blank(filters)
    if not isinstance(saved, dict):
        return chosen
    every = [*entries, *others]
    for each in filters:
        if each.name not in saved:
            continue
        offered = facet_options(each, every) if isinstance(each, Facet) else []
        chosen[each.name] = each.restore(saved[each.name], offered)
    return chosen


def waiting(
    filters: Sequence[Filter], chosen: dict[str, Any], entries: Sequence[Choice]
) -> dict[str, Any]:
    """The facets' values in `chosen` (restored) that none of `entries`
    (those listed) has, by filter name: only Show everything's entries
    offer them. A picker opens with each at any, keeps it remembered, and
    chooses it once Show everything is ticked, unless something else was
    chosen for it first."""
    return {
        each.name: chosen[each.name]
        for each in filters
        if isinstance(each, Facet)
        and chosen.get(each.name) is not None
        and chosen[each.name] not in filter_values(entries, each.name)
    }


@dataclass
class Waiting:
    """The values a list's filters keep for Show everything, by filter
    name: values only Show everything's entries offer (waiting), which the
    list opens without and goes on remembering. Ticking Show everything
    chooses them; clearing it puts each value chosen that only its entries
    offer back to waiting. Choosing another value for a filter, or Clear
    filters, lets its waiting value go. Every picker and page list keeps
    this one account."""

    filters: Sequence[Filter]
    values: dict[str, Any] = field(default_factory=dict)

    def open(self, chosen: dict[str, Any], listed: Sequence[Choice]) -> dict[str, Any]:
        """`chosen` (read back over every entry) as the list opens on
        `listed`: each value only Show everything offers at any, and
        waiting."""
        self.values = waiting(self.filters, chosen, listed)
        return chosen | dict.fromkeys(self.values)

    def kept(self, chosen: dict[str, Any], shown: Collection[str]) -> set[str]:
        """The filters now want `chosen`: each waiting value whose filter
        has something else chosen is forgotten. The filters of those
        `shown` (by name) whose value is kept as chosen now: not one still
        waiting, which keeps what it had."""
        self.values = {n: v for n, v in self.values.items() if chosen.get(n) is None}
        return set(shown) - set(self.values)

    def show_everything(
        self, on: bool, chosen: dict[str, Any], listed: Sequence[Choice]
    ) -> dict[str, Any]:
        """Show everything ticked (`on`) or cleared, the filters wanting
        `chosen` just before and `listed` the entries listed now. Ticked:
        the waiting values, to choose, none left waiting. Cleared: each
        value chosen that `listed` doesn't offer waits again; nothing to
        choose."""
        if on:
            wanted, self.values = self.values, {}
            return wanted
        self.values = {**self.values, **waiting(self.filters, chosen, listed)}
        return {}

    def let_go(self) -> set[str]:
        """Forget every waiting value (Clear filters): the filters that
        had one, by name."""
        names, self.values = set(self.values), {}
        return names


#: The filters each picker had last, while the app is open: what was
#: chosen, by filter name, under the picker's declared id
#: (Choose.picker). The desktop's app object holds it (a seat its own,
#: never sent to the host), and nothing of it is saved; the typed
#: search is never kept.
PickerMemory = dict[str, dict[str, Any]]

#: The name of the PickerMemory the desktop's app object holds.
PICKER_MEMORY = "picker_filters"


def picker_memory(holder: object) -> PickerMemory | None:
    """The PickerMemory `holder` keeps (the desktop's app object), or None
    for one that keeps none."""
    kept = getattr(holder, PICKER_MEMORY, None)
    return kept if isinstance(kept, dict) else None


def remembered(
    kept: object, chosen: dict[str, Any], shown: Collection[str]
) -> dict[str, Any]:
    """What a picker remembers of its filters once they change: each
    filter on show (`shown`, by name) what it wants now (`chosen`), and
    one left off the row (one value or none) what was `kept` for it, so
    a narrower picker of the same id forgets nothing it couldn't show."""
    before = kept if isinstance(kept, dict) else {}
    return {**before, **{n: v for n, v in chosen.items() if n in shown}}


def passes(
    choice: Choice, chosen: dict[str, Any], filters: Sequence[Filter] = ()
) -> bool:
    """Whether `choice` passes every filter's wanted value in `chosen`
    (filter name -> what is wanted; a filter's blank: any). Each filter is
    a test an entry passes or not, its kind (`filters`, by name; a facet
    by default) saying how, and the list shows those passing them all
    (Specification). An entry with two values for a filter passes it by
    either; an action entry (Choice.action) passes every one."""
    if choice.action:
        return True
    kinds = {f.name: f for f in filters}
    return all(
        any(
            kinds.get(name, Facet(name)).passes(value, wanted)
            for value in facet_values(choice, name) or [""]
        )
        for name, wanted in chosen.items()
    )


def heading(step: Choose, choice: Choice, offered: bool = True) -> str:
    """The heading `choice` is listed under: its value of the step's
    headings filter, or its catalog's; "" for a list declaring none (a
    filter alone heads nothing). An entry only Show everything lists (not
    `offered`) with no heading of its own goes under NOT_OFFERED, so it
    never reads as one of the last heading's."""
    declared = _declared(step)
    by = step.headings or (declared.headings if declared is not None else "")
    under = facet(choice, by) if by else ""
    return under or ("" if offered else NOT_OFFERED)


def a_to_z(
    step: Choose,
    choices: Sequence[Choice],
    filters: Sequence[Filter] | None = None,
) -> bool:
    """Whether `step` lists its entries A-Z by name: a record picker with
    a filter (such as Kind) and no headings of its own. A
    picker that has built its filters already passes them, so the
    step's others aren't asked for again."""
    offered = filters if filters is not None else bar(step, choices)
    return step.kind is PickerKind.RECORD and not step.headings and bool(offered)


def _name(choice: Choice) -> str:
    """`choice`'s name, as A-Z sorts it: its label (or its own `sort`),
    plain, any case, an accented letter beside its plain one."""
    folded = unicodedata.normalize("NFKD", choice.sort or plain(choice.label))
    return "".join(c for c in folded if not unicodedata.combining(c)).casefold()


def in_headings(
    step: Choose,
    choices: Sequence[Choice],
    offered: int | None = None,
    *,
    filters: Sequence[Filter] | None = None,
) -> list[int]:
    """The positions of `choices` gathered under their headings, each
    heading once, in the order the headings first come (Show everything's
    entries joining the offered ones under the same Form, or after them
    all under NOT_OFFERED); within one, A-Z where the step lists so
    (a_to_z), else in their own order. The first `offered` are offered
    (all by default), the rest Show everything's."""
    first_other = len(choices) if offered is None else offered
    under = [heading(step, choice, i < first_other) for i, choice in enumerate(choices)]
    first: dict[str, int] = {}
    for each in under:
        first.setdefault(each, len(first))
    by_name = a_to_z(step, choices, filters)
    return sorted(
        range(len(choices)),
        key=lambda i: (
            not choices[i].action,
            first[under[i]],
            _name(choices[i]) if by_name else "",
        ),
    )


def counted(choices: Sequence[Choice]) -> int:
    """How many of `choices` a list's count counts: its records, not its
    action entries (Choice.action)."""
    return sum(not choice.action for choice in choices)


def has_words(text: str, typed: str) -> bool:
    """Whether `text` has every word of `typed`, in any case and order:
    a search's match, in every picker and page list (Find, which ranks
    its matches, keeps its own: saga_index.search)."""
    lower = text.lower()
    return all(word in lower for word in typed.lower().split())


def name_first(
    choices: Sequence[Choice], words: Sequence[str], under: Sequence[str] = ()
) -> list[int]:
    """The positions of `choices` (those a search for the lower-cased
    `words` matched), the entries whose name has every word first, then
    those matched by their other words; ranked within each run of
    entries under one heading (`under`, by position; none: one run), in
    their own order otherwise. An entry's name is its label up to the
    first double space ("Pilum of Fire  [dim]PeIg 15[/]")."""

    def named(choice: Choice) -> bool:
        name = plain(choice.label).split("  ", 1)[0].lower()
        return all(word in name for word in words)

    # Each entry's run: how many times the heading changed before it.
    run, runs = 0, [0] * len(choices)
    for i in range(1, len(under)):
        run += under[i] != under[i - 1]
        runs[i] = run
    return sorted(
        range(len(choices)),
        key=lambda i: (not choices[i].action, runs[i], not named(choices[i])),
    )


def not_offered(choice: Choice, why: str) -> Choice:
    """`choice` as Show everything lists it: marked with why it isn't
    offered."""
    return Choice(
        f"{choice.label}  [dim]({escape(why)})[/]",
        choice.value,
        f"[$text-warning]Not offered: {escape(why)}[/]\n{choice.detail}",
        f"{choice.search} {why}",
        choice.facets,
        choice.read,
        choice.facet_labels,
        choice.action,
    )


@dataclass(frozen=True)
class Answer:
    """One of a question's answers besides Yes (Confirm.others): its
    button's words, and what taking it runs. `safe` marks one that changes
    nothing (Skip, Keep), which alone may be the question's default."""

    label: str
    apply: Callable[[], Any]
    safe: bool = False


@dataclass(frozen=True)
class Confirm:
    """A yes-or-no question (markup); `apply` runs on Yes. `title` heads
    it in the question's window ("" for the window's own).
    `roll_result` marks a question that shows a roll's result and asks
    whether to keep it (Take Harm, a Disputatio): a Table roll posts its
    text as the roll's result (table_rolls.result_lines). With `others`,
    a question with more answers than Yes, each on a button of its own:
    taking one (Other(i)) runs its own apply instead, and No still
    changes nothing. `default` names the answer Enter takes (one of
    `labels`), which must be marked safe where it is declared: `yes_safe`
    for the main answer, Answer.safe for another; "" leaves it No, so a
    stray Enter changes nothing. Escape is always No."""

    question: str
    apply: Callable[[], Any]
    yes_label: str = "Delete"
    title: str = ""
    roll_result: bool = False
    others: tuple[Answer, ...] = ()
    default: str = ""
    #: Whether the main answer changes nothing (an import's Skip), so it
    #: may be the default.
    yes_safe: bool = False

    def __post_init__(self) -> None:
        if len(set(self.labels)) != len(self.labels) or not all(self.labels):
            raise ValueError(
                f"{self.question!r}: each answer has words of its own: {self.labels}"
            )
        if self.default and self.default not in self.labels:
            raise ValueError(
                f"{self.question!r}: the default {self.default!r} is not one of "
                f"its answers {self.labels}"
            )
        if self.default and not self.safe[self.labels.index(self.default)]:
            raise ValueError(
                f"{self.question!r}: Enter takes an answer that changes nothing "
                f"(Cancel, or one marked safe), not {self.default!r}"
            )

    @property
    def labels(self) -> tuple[str, ...]:
        """Every answer's words, in order: Yes's, then the others'."""
        return (self.yes_label, *(answer.label for answer in self.others))

    @property
    def safe(self) -> tuple[bool, ...]:
        """Whether each answer, in `labels` order, is marked safe."""
        return (self.yes_safe, *(answer.safe for answer in self.others))

    @property
    def default_index(self) -> int | None:
        """The answer Enter takes, as its place in `labels` (0 the main
        answer, then the others); None for No (Cancel), the usual. The
        desktop reads this, never the default's words."""
        return self.labels.index(self.default) if self.default else None

    def reply(self, label: str) -> object:
        """The answer commands.steps wants for taking the answer called
        `label`: True for Yes, else Other(i)."""
        index = self.labels.index(label)
        return True if index == 0 else Other(index - 1)


@dataclass(frozen=True)
class Refuse:
    """Why a button can't act here (markup), shown with nothing changed
    and nothing saved: "X is held by Y: remove it there first"."""

    title: str
    why: str


@dataclass(frozen=True)
class Act:
    """A step with nothing to ask: `apply` runs at once (a button that
    just does its work, such as adding the Virtues a magus must have).
    `title` heads the notes it ends with."""

    apply: Callable[[], Any]
    title: str = ""


@dataclass(frozen=True)
class ChooseFile:
    """A file to read, chosen in the desktop's Open window: `suffix` the kind of file
    (".csv"), opening on the folder `start`; `apply` gets the chosen
    file's path. With `save`, a file to write instead (the desktop's Save
    window), `start` naming the file it suggests."""

    title: str
    suffix: str
    start: Path
    apply: Callable[[Path], Any]
    #: Other kinds of file it takes too (".jpg" beside ".png", ".zip"
    #: beside ".json" for an export that carries its pictures).
    more: tuple[str, ...] = ()
    save: bool = False

    @property
    def suffixes(self) -> tuple[str, ...]:
        return (self.suffix, *self.more)


@dataclass(frozen=True)
class Picked:
    """What a form field's chooser (form_spec.DialogField.choose) ends
    with: the field's new value. Nothing in the saga changes."""

    value: Any


def _picker_for_long_select(spec: DialogField, *, picker: str) -> DialogField:
    if spec.kind != "select":
        return spec
    options, _ = select_choices(spec)
    if len(options) + spec.allow_blank <= 15:
        return spec

    def display(value: str) -> str:
        for label, option in options:
            if option == value:
                return label
        return f"{escape(value)} (not in the list)"

    def choose(current: str | None) -> Choose:
        return Choose(
            f"Choose {spec.label}",
            lambda: [
                Choice(
                    label,
                    value,
                    facets=((KIND, spec.option_kinds[value]),)
                    if value in spec.option_kinds
                    else (),
                )
                for label, value in options
            ],
            lambda value: Picked(value) if value != current else None,
            kind=PickerKind.RECORD,
            picker=picker,
        )

    return replace(
        spec,
        kind="picker",
        options=options,
        placeholder=spec.placeholder or "(none)",
        display=display,
        choose=choose,
    )


@dataclass(frozen=True)
class Go:
    """What a step ends with when it opens another record: the desktop
    shows the page of `ref` (a references.Ref). Nothing in the saga
    changes, so nothing is saved."""

    ref: Any


@dataclass(frozen=True)
class Then:
    """What a step ends with when another should follow once this one is
    kept: the desktop saves the saga and redraws the page as if the
    steps had ended, then shows `step` (holding a Tribunal's step opens
    the next). Cancelling `step` leaves what was kept. `told` is what the
    step kept said (notes, markup), for a Table roll to keep in the
    Chronicle; `step` shows it to the user itself, a Form in its first
    info field."""

    step: Any
    told: tuple[str, ...] = ()

    def telling(self, *lines: str) -> Then:
        """This step with `lines` (markup) told after what it told: kept
        for the Chronicle, and shown under the rest in a Form step's first
        info field (a Table roll's dice line, or why it isn't kept)."""
        step = self.step
        if isinstance(step, Form):
            shown = step.fields

            def fields() -> list[DialogField]:
                each = shown()
                at = next((i for i, f in enumerate(each) if f.kind == "info"), None)
                if at is not None:
                    said = "\n".join([str(each[at].value or ""), *lines])
                    each[at] = replace(each[at], value=said.strip("\n"))
                return each

            step = replace(step, fields=fields)
        return replace(self, step=step, told=(*self.told, *lines))

    def retold(self, told: Sequence[str]) -> Then:
        """This step with `told` in place of what it told, line for line
        (a dice line marked as entered): in a Form step's first info field
        too, where each line it shows is changed alike."""
        changed = [(old, new) for old, new in zip(self.told, told) if old != new]
        step = self.step
        if changed and isinstance(step, Form):
            shown = step.fields

            def fields() -> list[DialogField]:
                each = shown()
                at = next((i for i, f in enumerate(each) if f.kind == "info"), None)
                if at is not None:
                    said = str(each[at].value or "")
                    for old, new in changed:
                        said = said.replace(old, new)
                    each[at] = replace(each[at], value=said)
                return each

            step = replace(step, fields=fields)
        return replace(self, step=step, told=tuple(told))


Command = Form | Choose | Confirm | Act | Refuse | ChooseFile

#: The steps the desktop shows: each is answered, or the whole run cancelled.
Question = Form | Choose | Confirm | ChooseFile


@dataclass(frozen=True)
class Cancelled:
    """The answer to a step when the user backs out, and the outcome of a
    run that was backed out of: nothing more is asked or saved."""


CANCELLED = Cancelled()


@dataclass(frozen=True)
class Other:
    """The answer to a Confirm when the user takes one of its other
    answers (Confirm.others[index]) rather than Yes."""

    index: int = 0


#: The first of a question's other answers.
OTHER = Other()


@dataclass(frozen=True)
class Empty:
    """The outcome of a run whose list had nothing to choose from: the
    desktop tells the user `why` under `title`. Nothing is saved."""

    title: str
    why: str


@dataclass(frozen=True)
class Finished:
    """The outcome of a run that ended: `end` is what the last step
    returned (a list of notes, a Picked value, or None). The saga was
    changed, so the desktop saves it."""

    end: object


#: How a run ended. Only Finished and Then change the saga, and so are
#: saved (`saves`); Refuse, Go, Empty and Cancelled change nothing.
Outcome = Cancelled | Empty | Refuse | Go | Then | Finished


def saves(outcome: Outcome) -> bool:
    """Whether the desktop saves the saga (and shows it again) after a run
    that ended as `outcome`: the one place the rule is written."""
    return isinstance(outcome, Finished | Then)


def steps(first: object) -> Generator[Question, object, Outcome]:
    """Run `first` and each step it leads to: yields every step that needs
    an answer (a Form, Choose, Confirm or ChooseFile) and is sent the
    answer (the form's values, the chosen value, True or Other, the file's
    path) or CANCELLED (a Form with `closed` then goes on with what that
    returns); an Act runs at once. Returns the Outcome. Drawing the steps,
    saving and redrawing are the desktop's."""
    step = first
    while True:
        if isinstance(step, Act):
            step = step.apply()
        elif isinstance(step, Choose) and not step.choices() and step.others is None:
            return Empty(step.title, step.empty or NOTHING_MATCHES_UNFILTERED)
        elif isinstance(step, Form | Choose | Confirm | ChooseFile):
            given: Any = yield step
            if isinstance(given, Cancelled) and isinstance(step, Form) and step.closed:
                step = step.closed()
                continue
            if isinstance(given, Cancelled):
                return CANCELLED
            if isinstance(step, Form | Choose | ChooseFile):
                step = step.apply(given)
            elif isinstance(given, Other):
                if not 0 <= given.index < len(step.others):
                    raise ValueError(f"{step.question!r} has no other answer {given}")
                step = step.others[given.index].apply()
            else:
                step = step.apply()
        elif isinstance(step, Refuse | Go | Then):
            return step
        else:
            return Finished(step)


def drive(first: object, ask: Callable[[Question], object]) -> Outcome:
    """Run `first` to its Outcome, `ask` answering each step (or giving
    CANCELLED): the loop a test, or anything else that blocks on each
    answer, uses."""
    run = steps(first)
    try:
        question = next(run)
        while True:
            question = run.send(ask(question))
    except StopIteration as stop:
        return stop.value


def followed(form: Form, then: Callable[[Any], Any], **changes: Any) -> Form:
    """`form` (with any other `changes`) whose next step, saved or closed,
    goes through `then`: what its `apply` returns, and what its `closed`
    does when closing has a meaning of its own (Wizard's Twilight,
    resisted), so wrapping a form never loses what closing it means."""
    given, closed = form.apply, form.closed
    return replace(
        form,
        apply=lambda values: then(given(values)),
        closed=None if closed is None else (lambda: then(closed())),
        **changes,
    )


def after_ending(step: object, after: Callable[[list[str]], Any]) -> Any:
    """`step` run as it would be, with `after` run once it and every step
    it leads to have ended with notes (or one line, or nothing): it is
    given those notes and its result is the run's next step. A kept step
    (Then) stays kept; anything else it ends with (Refuse, Go, Picked)
    ends the run as it would."""
    if isinstance(step, Then):
        return replace(step, step=after_ending(step.step, after))
    if isinstance(step, Act):
        inner = step.apply
        return replace(step, apply=lambda: after_ending(inner(), after))
    if isinstance(step, Confirm):
        return replace(
            step,
            apply=lambda: after_ending(step.apply(), after),
            others=tuple(
                replace(
                    other,
                    apply=lambda other=other: after_ending(other.apply(), after),
                )
                for other in step.others
            ),
        )
    if isinstance(step, Form):
        return followed(step, lambda done: after_ending(done, after))
    if isinstance(step, Choose | ChooseFile):
        given = step.apply
        return replace(step, apply=lambda value: after_ending(given(value), after))
    if step is None:
        return after([])
    if isinstance(step, str):
        return after([step])
    if isinstance(step, list):
        return after([str(line) for line in step])
    return step


def picked(form: Callable[[dict[str, Any]], Any]) -> Callable[[dict[str, Any]], Picked]:
    """A Form's apply that hands back what `form` builds from the values
    as the chosen value."""
    return lambda values: Picked(form(values))


@dataclass(frozen=True)
class SectionOps:
    """A section's Add, Edit and Delete: each builds the first step (Edit
    and Delete for the chosen row's index). None: the section hasn't
    that verb."""

    add: Callable[[], Command] | None = None
    edit: Callable[[int], Command] | None = None
    remove: Callable[[int], Command] | None = None
    #: Each row's name, as the section lists them (for the desktop to
    #: say which row Edit and Delete will act on).
    rows: Callable[[], list[str]] = field(default=list)
    #: The row Edit and Delete act on while none is chosen (None: they
    #: wait for a choice), such as the meeting's step in hand.
    unchosen: Callable[[], int] | None = None
    #: The anchor the section's Add is marked with, when Add asks a menu
    #: (the menu's Choose.anchor); "" when it asks none.
    anchor: str = ""
    #: The section's id, as section_verbs.ops_of keys it (for the words an
    #: empty section shows, actions.EMPTY_WORDS).
    section: str = ""


def delete(entries: MutableSequence[Any], index: int, name: str) -> Confirm:
    """ "Delete <name>?", deleting `entries[index]` on Yes."""

    def apply() -> None:
        del entries[index]

    return Confirm(f"Delete {escape(name)}?", apply)


def confirm_delete(
    saga: Saga,
    record: Any,
    remove: record_links.Delete,
    question: str,
    consequences: Sequence[str] = (),
) -> Confirm:
    """Confirm deleting a top-level `record` with `remove`: `question`
    (markup), then each of the Delete's own `consequences` and what the
    links list will change besides (record_links.warning), a line each."""
    lines = [*consequences, *record_links.warning(saga, record, remove)]
    if lines:
        question += "\n\n" + "\n".join(map(escape, lines))
    return Confirm(question, lambda: remove(saga, record))


def notes(*lines: str) -> list[str]:
    """The notes a step returns, leaving out empty lines."""
    return [line for line in lines if line]


def names(entries: Sequence[Any], attribute: str = "name") -> Callable[[], list[str]]:
    """A section's row names: each entry's `attribute`."""
    return lambda: [getattr(entry, attribute) or "(unnamed)" for entry in entries]
