---
status: superseded
---

# Pickers declare their filters in the core

Status: Superseded by [ADR 0051](0051-the-core-defines-the-port-the-desktop-draws.md):
a list is narrowed by the facets its entries carry (`port/filters.py`), and `catalog_filters` is gone.

A picker is one of four kinds (`commands.PickerKind`), and its kind, not how many entries it has, decides its parts:

- a **catalog picker** (Virtues and Flaws, spells, Abilities) has search, the count, its catalog's filters, Show everything and the highlighted entry's rules beside the list;
- a **record picker** (the saga's characters, books, places) has search and the count, and a Kind filter when its entries are of more than one kind;
- a **menu** is a few things to do next, with no search;
- a **question** has only answers to give.

Size would split one kind across two looks: a spell picker in a saga with one book in play would lose its filters, and a short record list would turn into a menu. Kind keeps a picker the same wherever it opens, so the storyguide learns each kind once.

A catalog picker's filters and headings are declared once, in `catalog_filters.CATALOGS`, keyed by the catalog a `Choose` names. Each filter is one of a few kinds, and each kind says which entries pass it from the entry's value (`Choice.facets`) and what is wanted:

- a **Facet**: one value per entry, chosen from the values the entries have, in a set order (the Arts' order) or A-Z;
- a **LevelRange**: a level from one figure to another, either end open;
- a **Tick**: only the entries that have it. (A spell's Ritual was one, until either Ritual or Formulaic had to be listed alone: it is now a facet, Type.)

**Show everything**, the fourth, stays the picker's own (`Choose.others`): it adds entries rather than narrowing them.

`commands.bar` gives a step's filters (the step's own, else its catalog's, else a record picker's Kind), `commands.passes` tests an entry against them, and `commands.heading` gives the value that heads it. Each front-end builds its bar from the same declaration: the desktop's `FilterBar` and the terminal's filter row. On the desktop a facet with two to four values is drawn as chips, one with more as a drop-down, and Book always as a drop-down, as a book's title is too long for a chip; the terminal draws every facet as a drop-down, as its row has no room for chips. Show everything gathers the entries it adds under the same headings as the offered ones (`commands.in_headings`), or, in a list with no headings, after them under "Not offered" (`commands.NOT_OFFERED`), and offers their values in the facets. Whether a facet is chips or a drop-down follows the values it offers now, so one that Show everything brings back, or gives more values, is drawn as if the bar had been built with them. The words ("Any Form", "312 of 1,319", the nothing-matches sentence) are the core's.

The kind of a filter is declared, not worked out from its values: a level is a range, not a drop-down of sixty figures, and a spell's Type is a facet of Ritual and Formulaic however many of each a saga has. Only the drawing of a Facet depends on how many values it has, and whether a record picker offers Kind at all: a filter of one kind would narrow nothing. For the same reason, a Facet offering a single value is not drawn (`Facet.shows`), in a picker or a page list, until Show everything gives it more.

## Considered options

- **Each front-end builds its own filters** (as before, from `Choose.filters` and the first filter as the heading): the two drifted, and every picker over spells had to name its filters again.
- **The kind worked out from the values** (a number becomes a range, two values a tick): fewer declarations, but a catalog's bar would change shape as books come in and out of play.

## Consequences

- A catalog's filters are one entry in `CATALOGS`; its entries give a facet for each filter's name.
- A record picker has no registry entry: `commands.bar` gives it a Kind facet from its entries (`catalog_filters.KIND` in `Choice.facets`) when they, with Show everything's, hold more than one value, so a saga of magi alone shows no Kind filter of one value.
- A catalog picker can't name its own `filters` or `headings`: `Choose` refuses them, and a guard test scans every catalog picker for them. A catalog picker that needs another bar gets a catalog of its own (a spell template picker's `spell_templates`: From, then the spells' filters).
- A record picker may name its own `filters`. A filter heads nothing by itself: a list is headed only by the `headings` it declares (`Choose.headings`) or its catalog's, and is otherwise A-Z.
- Every picker with filters draws the same bar and says the same words when nothing matches.
- A picker opens with the filters it had last while the app is open (never its search): each front-end's app object holds a plain dict (`commands.PickerMemory`) keyed by the id each catalog and record picker declares where it is built (`Choose.picker`, such as `"add_spell"`; never its title, so two pickers of one title keep their own, and a guard test holds every id unique), written by both front-ends through `commands.remembered` (a filter left off the row keeps what it had), read back with `commands.restored` as a page list's saved filters are. The desktop's main window hands its dict down to each picker it opens (`run_steps(..., memory=)`), never found by walking up the parent windows. Nothing of it is saved, and a seat keeps its own.
