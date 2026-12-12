"""The page lists on the filter bar (Saga Content's Spells and Handouts, a
character's Spells and Diary, a laboratory's Lab Texts and Diary, the
covenant's and the Tribunal's Diaries, the Armarium, the Custodia
Mirabilium and The Region's neighbours and stories), each declared as a
picker is: what it lists and the filters it offers, a catalog's
(catalog_filters.CATALOGS) or its own. The desktop builds the page's
bar from the declaration (Builder), and narrow its entries (Choices with
their facets) with filter_state.passes.

A facet of records (a holder, a Story, a Region, a Tribunal) has the
record's id as its value and its name as its words, so two of one name
are two choices (told_apart). The lists the core narrows itself (the
Region's, the Handouts) keep what is chosen and typed here while the app
runs (chosen, choose, let_through).

The filters chosen on a page list (never its typed search) are kept in
the app settings file, under "page_filters" and the page list's key, on
the computer running the desktop: never in the saga, so a Remote seat
keeps its own and sends nothing to the host. Read back, a value no longer
offered or of the wrong shape is any, so an old or damaged file still
opens.
"""

from __future__ import annotations

from collections.abc import (
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from dataclasses import dataclass, replace
from itertools import count
from typing import Any, TypedDict, cast

from . import catalog, neighbours, settings, stores, story_kinds, tribunals
from . import covenant_diary as cov_diary
from . import lab_texts as lt
from . import spells as spl
from .arts import FORMS, TECHNIQUES
from .catalog_filters import (
    CATALOGS,
    FORM,
    KIND,
    LEVEL,
    SPELL_FILTERS,
    TECHNIQUE,
    Facet,
    Filter,
    LevelRange,
    Tick,
)
from .catalog_filters import nothing_matches as nothing_left
from .commands import Choice, has_words
from .creatures import MUNDANE
from .filter_state import blank, filter_values, passes, restored
from .models import (
    LAB_TEXT_KINDS,
    SEASONS,
    Book,
    Character,
    Covenant,
    CovenantDiaryEntry,
    DiaryEntry,
    Saga,
    Spell,
    Tribunal,
)
from .rules import book_seasons as bs
from .rules import library

#: The settings file's key for every page list's chosen filters.
SETTING = "page_filters"


@dataclass(frozen=True)
class PageList:
    """A list on a page with the filter bar over it: its key in the
    settings file, what it holds in the plural (its search prompt), and
    the catalog whose filters it offers, or its `own` filters where it
    lists no catalog (Lab Texts, the Armarium, the Region's neighbours) or
    filters one its own way (Known Spells, built from SPELL_FILTERS), and
    the names of the view choices kept beside its filters (`views`: the
    Bestiary's Group by)."""

    key: str
    things: str
    catalog: str = ""
    own: tuple[Filter, ...] = ()
    views: tuple[str, ...] = ()

    @property
    def filters(self) -> tuple[Filter, ...]:
        """Its filters, in bar order: its own, else its catalog's."""
        return self.own or CATALOGS[self.catalog].filters


SAGA_CONTENT_SPELLS = PageList("saga_content_spells", "spells", "spells")

#: Known Spells: the spells catalog's filters, a General spell filtered by
#: the level it is known at (ArM5 DE p. 314), none recorded being none.
CHARACTER_SPELLS = PageList(
    "character_spells",
    "spells",
    "spells",
    own=tuple(
        LevelRange(LEVEL, any_level=False) if each.name == LEVEL else each
        for each in SPELL_FILTERS
    ),
)

#: Lab Texts' tick for the texts the laboratory's owner can read.
READABLE = "Readable only"

#: The facets of Lab Texts and the stores are drop-downs, never chips: the
#: bar sits in a page's column, and a row of chips would run past its edge.
LAB_TEXTS = PageList(
    "lab_texts",
    "Lab Texts",
    own=(
        Facet(KIND, LAB_TEXT_KINDS, chips=False),
        Facet(TECHNIQUE, TECHNIQUES, chips=False),
        Facet(FORM, FORMS, chips=False),
        LevelRange(LEVEL),
        Tick(READABLE),
    ),
)

#: The Armarium's and the Custodia's filters: who holds an item and its
#: type, named in lower case so they read "Any holder", "Any type".
HOLDER, TYPE = "holder", "type"


def _store_list(store: stores.Store) -> PageList:
    return PageList(
        store.key,
        store.nouns,
        own=(
            Facet(HOLDER, (stores.UNASSIGNED_WORDS,), alphabetical=True, chips=False),
            Facet(TYPE, store.kinds, chips=False),
        ),
    )


#: The Armarium's and the Custodia's lists, by the store's key.
STORE_LISTS: dict[str, PageList] = {
    key: _store_list(store) for key, store in stores.STORES.items()
}

#: The Region's and the Handouts' filters (the names their entries'
#: facets use; Kind as a record picker's).
TRIBUNAL, REGION, STORY = "Tribunal", "Region", "Story"

#: The Region's neighbours: whose lands, which region (a place inside no
#: other) and which kind, in New Neighbour's order.
REGION_NEIGHBOURS = PageList(
    "region_neighbours",
    "neighbours",
    own=(
        Facet(TRIBUNAL, alphabetical=True),
        Facet(REGION, alphabetical=True),
        Facet(KIND, tuple(k.name for k in neighbours.offered())),
    ),
)

#: The Stories chapter's filters of how a story stands (story_kinds.STATES)
#: and of a record it Involves.
STATE, INVOLVES = "State", "Involves"

#: The Stories chapter: by kind, by how each stands, by the region where
#: what it Involves lies and by a record it Involves (drop-downs: a
#: record's name is too long for chips). Its key is the one the filters
#: kept in the settings were written under.
REGION_STORIES = PageList(
    "region_stories",
    "stories",
    own=(
        Facet(KIND, tuple(story_kinds.KINDS)),
        Facet(STATE, story_kinds.STATES),
        Facet(REGION, alphabetical=True, chips=False),
        Facet(INVOLVES, alphabetical=True, chips=False, any_words="Involves anything"),
    ),
)

#: The Bestiary's filter of a creature's realm (creatures.MUNDANE for one
#: with none).
REALM = "Realm"

#: The view choice of how a page list's cards are grouped (the Bestiary's).
GROUP_BY = "group_by"

#: The Bestiary: by realm (Mundane last), the Form of its Might and the
#: region it is found in, all drop-downs: five realms would draw as one
#: anyway, and a saga with only two shouldn't flip Realm to chips. Its
#: Group by is kept beside them.
BESTIARY = PageList(
    "bestiary",
    "creatures",
    own=(
        Facet(REALM, ("Magic", "Faerie", "Divine", "Infernal", MUNDANE), chips=False),
        Facet(FORM, FORMS, chips=False),
        Facet(REGION, alphabetical=True, chips=False),
    ),
    views=(GROUP_BY,),
)

#: The written Handouts, by the Story each belongs to.
HANDOUTS = PageList("handouts", "Handouts", own=(Facet(STORY, alphabetical=True),))

#: A Diary's filters: its entries' Activity Type, year and season.
ACTIVITY, YEAR, SEASON = "Activity", "Year", "Season"

#: The Activity of a Diary entry with none chosen.
NO_ACTIVITY = "No activity"

#: What a Diary's bar says while its first year is after its last.
REVERSED_YEARS = "The first year is after the last."

#: Every Diary's filters after its first: the years from and to (over the
#: years its entries have), and the season in the year's order.
_DIARY_YEARS = LevelRange(
    YEAR,
    lowest=1,
    highest=9999,
    step=1,
    backwards=REVERSED_YEARS,
    fitted=True,
)
_DIARY_SEASONS = Facet(SEASON, tuple(SEASONS))

#: A character's or a laboratory's Diary's filters: Activity A-Z, then the
#: years and season; a few values as chips, more as a drop-down, as every
#: page list's.
_DIARY_FILTERS: tuple[Filter, ...] = (
    Facet(ACTIVITY, alphabetical=True),
    _DIARY_YEARS,
    _DIARY_SEASONS,
)

#: A character's Diary and a laboratory's, each keeping its own filters.
CHARACTER_DIARY = PageList("character_diary", "Diary entries", own=_DIARY_FILTERS)
LAB_DIARY = PageList("lab_diary", "Diary entries", own=_DIARY_FILTERS)

#: The covenant Diary's filter of its lines' Category (a Story Event and a
#: Chapter are Categories), and the Category of a line with none.
CATEGORY = "Category"
NO_CATEGORY = "No category"

#: The covenant's Diary: a Diary's filters with Category for Activity.
COVENANT_DIARY = PageList(
    "covenant_diary",
    "Diary entries",
    own=(Facet(CATEGORY, alphabetical=True), _DIARY_YEARS, _DIARY_SEASONS),
)

#: The Tribunal's Diary: a Diary's years and season, its entries having
#: no Activity or Category.
TRIBUNAL_DIARY = PageList(
    "tribunal_diary", "Diary entries", own=(_DIARY_YEARS, _DIARY_SEASONS)
)

#: What a page list keeps in the settings file, by filter name: a facet's
#: value, a level range's [from, to] (either end None for open), a tick's
#: True, and the view choices kept beside them (the Bestiary's Group by);
#: a filter at any is left out. A page list holds the keys of its own
#: filters only. Read back, each value is checked by its filter's
#: `restore`, so a damaged file still opens. The keys are the filters'
#: names, which a test holds to every page list's: a name keeps one kind
#: of filter on every page list, as its one type here.
SavedFilters = TypedDict(
    "SavedFilters",
    {
        "Technique": str,
        "Form": str,
        "Level": list[int | None],
        "Type": str,
        "Book": str,
        "Kind": str,
        "Readable only": bool,
        "holder": str,
        "type": str,
        "Tribunal": str,
        "Region": str,
        "State": str,
        "Involves": str,
        "Story": str,
        "Realm": str,
        "group_by": str,
        "Activity": str,
        "Year": list[int | None],
        "Season": str,
        "Category": str,
    },
    total=False,
)


class PageFilters(TypedDict, total=False):
    """The settings file's "page_filters" (SETTING): each page list's
    SavedFilters, by its key."""

    saga_content_spells: SavedFilters
    character_spells: SavedFilters
    lab_texts: SavedFilters
    armarium: SavedFilters
    custodia: SavedFilters
    region_neighbours: SavedFilters
    region_stories: SavedFilters
    bestiary: SavedFilters
    handouts: SavedFilters
    character_diary: SavedFilters
    lab_diary: SavedFilters
    covenant_diary: SavedFilters
    tribunal_diary: SavedFilters


#: Every page list on the filter bar, by its key (Registry).
PAGE_LISTS: dict[str, PageList] = {
    page.key: page
    for page in (
        SAGA_CONTENT_SPELLS,
        CHARACTER_SPELLS,
        LAB_TEXTS,
        *STORE_LISTS.values(),
        REGION_NEIGHBOURS,
        REGION_STORIES,
        BESTIARY,
        HANDOUTS,
        CHARACTER_DIARY,
        LAB_DIARY,
        COVENANT_DIARY,
        TRIBUNAL_DIARY,
    )
}


def spell_entries(saga: Saga, spells: Sequence[Spell]) -> list[Choice]:
    """`spells` as a page list's entries, in their order: each its name,
    its position in `spells` as its value, its description for the search
    and the spells catalog's facets, as Add a spell gives them."""
    origins = {id(spell): origin for spell, origin in spl.pickable_spells(saga)}
    return [
        Choice(
            spell.name,
            index,
            search=spell.description,
            facets=spl.facets(spell, origins.get(id(spell), spell.source), saga),
        )
        for index, spell in enumerate(spells)
    ]


def left_out(saga: Saga, spells: Sequence[Spell]) -> list[str]:
    """Why the saga leaves each of `spells` out ("" for one in play):
    Show everything lists these too, each saying why."""
    return [spl.out_of_play(saga, spell) for spell in spells]


def listed(
    entries: Sequence[Choice], why: Sequence[str], everything: bool
) -> list[Choice]:
    """The `entries` a page list lists: those in play (no reason in `why`
    to leave them out), and with Show everything (`everything`) the rest
    too."""
    return [
        entry
        for entry, reason in zip(entries, why, strict=True)
        if everything or not reason
    ]


def known_spell_entries(saga: Saga, character: Character) -> list[Choice]:
    """`character`'s Known Spells as a page list's entries: each its
    position in spells_known as its value; a spell no longer found has
    its id and no facets, so it shows only while nothing is chosen."""
    spells = [catalog.find_spell(saga, k.spell_id) for k in character.spells_known]
    found = [s for s in spells if s is not None]
    entries = iter(spell_entries(saga, found))
    return [
        replace(next(entries), value=index)
        if spell is not None
        else Choice(known.spell_id, index)
        for index, (known, spell) in enumerate(
            zip(character.spells_known, spells, strict=True)
        )
    ]


def lab_text_entries(
    saga: Saga, reader: Character | None, texts: Sequence[Book]
) -> list[Choice]:
    """`texts` as Lab Texts' entries, in their order: each its name, its
    position in `texts` as its value, its spell and author (as the table
    names them) for the search,
    and its kind, Arts, level and whether `reader` (the laboratory's
    owner) can use it as its facets."""
    entries = []
    for index, book in enumerate(texts):
        technique, form = lt.arts(saga, book)
        spell = library.book_spell(saga, book)
        spell_name = spell.name if spell is not None else book.spell_name
        entries.append(
            Choice(
                book.name,
                index,
                search=f"{spell_name} {bs.author_name(saga, book)}",
                facets=(
                    (KIND, lt.kind(book)),
                    (TECHNIQUE, technique),
                    (FORM, form),
                    (LEVEL, str(lt.level(saga, book))),
                    (READABLE, READABLE if lt.can_use(reader, book) else ""),
                ),
            )
        )
    return entries


def diary_entries(diary: Sequence[DiaryEntry]) -> list[Choice]:
    """A character's or a laboratory's Diary as its page list's entries,
    in Diary order: each its name, its place in the Diary as its value
    (what Edit and Delete take), its details for the search, and its
    Activity (NO_ACTIVITY for none), year and season as its facets."""
    return [
        Choice(
            entry.name,
            index,
            search=entry.details,
            facets=(
                (ACTIVITY, entry.activity or NO_ACTIVITY),
                (YEAR, str(entry.year)),
                (SEASON, entry.season),
            ),
        )
        for index, entry in enumerate(diary)
    ]


def covenant_diary_entries(diary: Sequence[CovenantDiaryEntry]) -> list[Choice]:
    """The covenant's Diary as its page list's entries, newest first, as
    its cards are drawn (covenant_diary.shown_newest_first: a line kept
    from the viewer is left out): each its name, its place in the Diary as
    its value (what Edit, Delete and Take Up take), its details for the
    search, and its Category (NO_CATEGORY for none), year and season as its
    facets."""
    return [
        Choice(
            diary[index].name,
            index,
            search=diary[index].details,
            facets=(
                (CATEGORY, diary[index].category or NO_CATEGORY),
                (YEAR, str(diary[index].year)),
                (SEASON, diary[index].season),
            ),
        )
        for index in cov_diary.shown_newest_first(diary)
    ]


def tribunal_diary_entries(tribunal: Tribunal) -> list[Choice]:
    """The Tribunal's Diary as its page list's entries, newest first, as
    its table lists them: each its title, its place in the Diary as its
    value (what Edit, Delete, Print and Disown take), its numbers and
    details for the search, and its year and season (blank for none) as
    its facets."""
    entries = []
    for index in tribunals.diary_order(tribunal):
        entry = tribunal.diary[index]
        entries.append(
            Choice(
                entry.title,
                index,
                search=f"{entry.margin}\n{entry.details}",
                facets=((YEAR, str(entry.year)), (SEASON, entry.season)),
            )
        )
    return entries


def told_apart(named: Iterable[tuple[str, str, str]]) -> dict[str, str]:
    """The words a filter shows for each record, by its id, from (id,
    name, hint) in the saga's order: its name, unless another record has
    the same one; then its hint, where each sharing the name has its own
    (the covenant it is at) and none gives another record's own name,
    else its place among them: "Fengheld (2)", a number skipped where it
    would give another record's own name. Callers pass an order that holds
    still as the list's rows move (the saga's), so a number stays put."""
    first: dict[str, tuple[str, str]] = {}
    for value, words, hint in named:
        first.setdefault(value, (words, hint))
    sharing: dict[str, list[str]] = {}
    for value, (words, _hint) in first.items():
        sharing.setdefault(words, []).append(value)
    told: dict[str, str] = {}
    for words, values in sharing.items():
        hints = [first[value][1] for value in values]
        if len(values) == 1:
            told[values[0]] = words
        elif (
            all(hints)
            and len(set(hints)) == len(hints)
            and not {f"{words} ({h})" for h in hints} & sharing.keys()
        ):
            told |= {v: f"{words} ({h})" for v, h in zip(values, hints, strict=True)}
        else:
            told |= dict(zip(values, _numbered(words, set(sharing)), strict=False))
    return told


def _numbered(words: str, taken: Collection[str]) -> Iterator[str]:
    """ "Fengheld (1)", "Fengheld (2)" and on, leaving out any that is
    one of the `taken` names."""
    for number in count(1):
        if (said := f"{words} ({number})") not in taken:
            yield said


def _saga_order(saga: Saga, holders: Iterable[stores.Holder]) -> list[stores.Holder]:
    """`holders` in the order the saga holds them: covenants, laboratories,
    then characters, each as entered (not the order of the items they
    hold, which moves as items do); one the saga doesn't hold goes last."""
    every: list[stores.Holder] = [*saga.covenants, *saga.laboratories, *saga.characters]
    place = {stores.holder_value(h): n for n, h in enumerate(every)}
    return sorted(holders, key=lambda h: place.get(stores.holder_value(h), len(every)))


def _covenant_of(saga: Saga, holder: stores.Holder) -> str:
    """The covenant a laboratory or character is at, by name ("" for a
    covenant, or none): what tells two same-named holders apart."""
    if isinstance(holder, Covenant):
        return ""
    found = saga.covenant(holder.covenant_id)
    return found.name if found is not None else ""


def store_entries(saga: Saga, store: stores.Store) -> list[Choice]:
    """Every item of `store` as its list's entries, in list order: each
    its name, its position in the store's items as its value, its other
    columns for the search, and its holder and type as its facets. The
    holder's value is the record's kind and id, or Unassigned; its words
    "Covenant: Fengheld", told apart from another of that name."""
    items = store.items(saga)
    holders = [store.holder(saga, item) for item in items]
    told = told_apart(
        (stores.holder_value(h), stores.holder_label(h), _covenant_of(saga, h))
        for h in _saga_order(saga, (h for h in holders if h is not None))
    )
    entries = []
    for index, (item, holder) in enumerate(zip(items, holders, strict=True)):
        name, *rest = store.cells(saga, item)
        held = stores.holder_value(holder) if holder is not None else ""
        entries.append(
            Choice(
                name,
                index,
                search=" ".join(rest),
                facets=(
                    (HOLDER, held or stores.UNASSIGNED_WORDS),
                    (TYPE, store.kind(item)),
                ),
                facet_labels=((HOLDER, held, told[held]),) if held else (),
            )
        )
    return entries


def matching(
    page: PageList, entries: Sequence[Choice], words: str, chosen: dict[str, Any]
) -> list[Choice]:
    """The `entries` whose name or search words have every word of
    `words` (any case, any order) and that pass every filter `chosen`."""
    return [
        entry
        for entry in entries
        if has_words(f"{entry.label} {entry.search}", words)
        and passes(entry, chosen, page.filters)
    ]


#: The filters chosen and the words typed on each list the core narrows
#: (the Region's, the Handouts), by its key and the saga's id, while the
#: app runs: kept here in the core, so the list, its title and the rows
#: Edit and Delete act on always agree.
_CHOSEN: dict[tuple[str, str], tuple[dict[str, Any], str]] = {}


def chosen(
    page: PageList, saga_id: str, entries: Callable[[], Sequence[Choice]]
) -> tuple[dict[str, Any], str]:
    """The filters chosen on `page` for the saga and the words typed; at
    first the filters kept from the last launch (kept) over its
    `entries`, and nothing typed."""
    key = (page.key, saga_id)
    if key not in _CHOSEN:
        _CHOSEN[key] = (kept(page, entries()), "")
    return _CHOSEN[key]


def starting(
    page: PageList, saga_id: str | None, entries: Callable[[], Sequence[Choice]]
) -> tuple[dict[str, Any], str]:
    """What a bar over `page` starts on: for a list the core narrows (a
    saga's, `saga_id`) what was chosen there (chosen); else the filters
    kept from the last launch over its `entries`, and nothing typed."""
    if saga_id is None:
        return kept(page, entries()), ""
    return chosen(page, saga_id, entries)


def choose(
    page: PageList, saga_id: str, wanted: dict[str, Any], typed: str = ""
) -> None:
    """Narrow the saga's `page` to the filters `wanted` and the words
    `typed` (the page's bar calls this whenever either changes)."""
    _CHOSEN[(page.key, saga_id)] = (blank(page.filters) | wanted, typed)


def offered(
    page: PageList, entries: Sequence[Choice], wanted: dict[str, Any]
) -> dict[str, Any]:
    """`wanted`, each facet's value no entry has now (a Story since gone)
    let go to any."""
    still: dict[str, Any] = {}
    for each in page.filters:
        value = wanted.get(each.name, each.blank)
        gone = isinstance(each, Facet) and value not in filter_values(
            entries, each.name
        )
        still[each.name] = each.blank if gone else value
    return still


def filtered(page: PageList, wanted: dict[str, Any]) -> bool:
    """Whether a filter of `page` is set in `wanted` (not at any)."""
    return any(wanted.get(each.name, each.blank) != each.blank for each in page.filters)


def nothing_matches(page: PageList, wanted: dict[str, Any]) -> str:
    """What `page` says when its search and filters leave nothing, the
    filters `wanted`: a picker's words, naming the filters only where one
    is chosen (a page list has no Show everything to tick)."""
    return nothing_left(can_show_more=False, filtered=filtered(page, wanted))


def nothing_matches_in(
    page: PageList, saga_id: str, entries: Callable[[], Sequence[Choice]]
) -> str:
    """nothing_matches for a list the core narrows (the Region's, the
    Handouts), over what is chosen there: a value no entry has now is no
    filter chosen. The entries are built only once a filter is chosen."""
    wanted = chosen(page, saga_id, entries)[0]
    if not filtered(page, wanted):
        return nothing_matches(page, wanted)
    return nothing_matches(page, offered(page, entries(), wanted))


def narrows(page: PageList, wanted: dict[str, Any], typed: str) -> bool:
    """Whether a filter of `page` is set in `wanted` or words are typed."""
    return bool(typed.strip()) or filtered(page, wanted)


def let_through(
    page: PageList, saga_id: str, entries: Callable[[], Sequence[Choice]]
) -> list[Choice] | None:
    """The entries the saga's chosen filters and search let through on
    `page`, or None while nothing narrows it; a value no entry has now
    narrows nothing. The entries are built only once something is
    chosen."""
    wanted, typed = chosen(page, saga_id, entries)
    if not narrows(page, wanted, typed):
        return None
    found = entries()
    wanted = offered(page, found, wanted)
    if not narrows(page, wanted, typed):
        return None
    return matching(page, found, typed, wanted)


def _saved() -> PageFilters:
    """Every page list's saved filters, by key ({} for none or a damaged
    entry). Only the outer shape is checked here: each value is read back
    by its filter (restored), a page list's entry by `_entry`."""
    every = settings.load_settings().get(SETTING)
    return cast(PageFilters, every) if isinstance(every, dict) else {}


def _entry(every: PageFilters, page: PageList) -> SavedFilters:
    """`page`'s saved filters in `every` ({} for none, or a damaged entry
    that isn't a dict)."""
    entry: object = every.get(page.key)
    return cast(SavedFilters, entry) if isinstance(entry, dict) else {}


def kept(page: PageList, entries: Sequence[Choice]) -> dict[str, Any]:
    """The filters last chosen on `page`, read back from the settings file
    over its `entries`: each filter's blank where nothing was saved, or
    what was saved is no longer offered (a facet's value no entry has) or
    has the wrong shape. A record's name, as saved before facets kept ids,
    still finds the one record of that name (Facet.restore), and is saved
    back as its id, once, so renaming the record later keeps the filter;
    nothing else is written. Saved filters are shared by every saga, so
    another saga then finds the id no more than it would one chosen
    there, and opens with that filter at any."""
    every = _saved()
    saved = _entry(every, page)
    chosen = restored(page.filters, saved, entries)
    found = {
        each.name: chosen[each.name]
        for each in page.filters
        if isinstance(each, Facet)
        and isinstance(was := saved.get(each.name), str)
        and chosen[each.name] not in (None, was)
    }
    if found:
        _write(every, page, {**saved, **found})
    return chosen


def keep(
    page: PageList, chosen: dict[str, Any], shown: Collection[str] | None = None
) -> None:
    """Save the filters chosen on `page` (those set: a blank is left out)
    in the settings file, keeping every other setting; nothing is written
    when they are as saved, so opening a page writes nothing here (kept
    may save an old name back as its id, once). A filter
    left off the bar's row (not in `shown`, by name: a facet with one
    value) keeps what was saved for it, as a picker's memory does, and a
    view choice kept beside them (keep_view) stays as it is; any other
    key saved there is dropped."""
    every = _saved()
    before = _entry(every, page)
    views = {name: value for name, value in before.items() if name in page.views}
    wanted = {
        each.name: list(value) if isinstance(value, tuple) else value
        for each in page.filters
        if (value := chosen.get(each.name, each.blank)) != each.blank
    }
    if shown is not None:
        off_row = {
            each.name: before.get(each.name)
            for each in page.filters
            if each.name not in shown and each.name in before
        }
        wanted = {n: v for n, v in wanted.items() if n in shown} | off_row
    wanted = views | wanted
    if before == wanted:
        return
    _write(every, page, wanted)


def _write(every: PageFilters, page: PageList, entry: Mapping[str, object]) -> None:
    """Save `page`'s whole entry (its SavedFilters, built by filter name)
    into `every` page list's saved filters (as just read), keeping every
    other setting. A file that can't be written (held by another program)
    leaves it unkept: the filters and views are conveniences."""
    try:
        settings.update_settings(**{SETTING: every | {page.key: entry}})
    except OSError:
        pass


def view(page: PageList, name: str, values: Sequence[str]) -> str:
    """The view choice `name` kept beside `page`'s filters (the Bestiary's
    Group by), one of `values`: the first where nothing was saved, or what
    was saved isn't one of them."""
    saved = _entry(_saved(), page).get(name)
    return saved if isinstance(saved, str) and saved in values else values[0]


def keep_view(page: PageList, name: str, value: str) -> None:
    """Save the view choice `name` beside `page`'s filters, which stay as
    saved; nothing is written when it is as saved."""
    every = _saved()
    entry = _entry(every, page)
    if entry.get(name) != value:
        _write(every, page, {**entry, name: value})
