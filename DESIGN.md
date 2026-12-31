# Armarius — Design

How Armarius 6 is built, on the `summer` branch. The rules for changing it
are in [CONTRIBUTING.md](CONTRIBUTING.md), and why each lasting choice was
made is in [docs/adr/](docs/adr/). An ADR whose first line under its title
is `Status: Superseded by ADR nnnn` describes 5.x: read the one it names
instead. `main` keeps the 5.x design until the cutover (ADR 0050).

Where a rule below has a check, the check is named and is the rule: this
page says what it holds and why, not how.

## 1. What it is

A storyguide's tool for the paperwork of an *Ars Magica 5th Edition* saga:
characters, covenants, laboratories, familiars, books and spells and the
links between them, the seasons they spend, creating them by the book, and
the world around them. The storyguide hosts Remote seats for the troupe
from their own app.

- **Sheet data first, then the rules on it.** A rule is built when a sheet
  or a season needs its figure.
- **Store what is typed, work out the rest** (ADR 0003). Scores come from
  xp and totals from modifiers, each total a breakdown citing book and page.
- **The Definitive Edition wins.** A supplement's rule applies only while
  its book is in play for the saga (ADR 0053).
- **Nothing changes unasked.** A season proposes, the storyguide ticks what
  happens, and each change is a Diary entry. The last move of the date can be undone.

## 2. Architecture: a core behind the desktop

```
   gui/ (PySide6)              remote/ (Wire, TLS 1.3)
       |  draws descriptions,       |  a seat's message, decoded
       |  submits Commands          |  and authenticated
       v                            v
   core:  port (views, forms)    --> Commands --> the one writer
              |                                     |
           rules, catalogs (authored data)       store (SQLite)
```

**Pattern: Ports and Adapters.** Everything outside `gui/` is the core, and
the core imports no UI library. The desktop, the SQLite store and the
`Wire` transport are its adapters. The desktop draws what the core
describes through a port the core defines (`port/`, ADR 0051): a sheet as
sections of entries, each with its book and page and the rules' `Breakdown`
where it has a total, worked out for one viewer; a `FormRequest` whose
answers become one Command (with stale-form retries reconciled through one
shared `FormBaseline` and `reconcile` helper in `port/form_retry.py`, so no
front-end tracks retry diffs or access-loss redaction on its own); and the
`Act`s that viewer may use, each a label and the form to ask, so a page
decides nothing about what may be done. The
port names no widget, markup or place on screen, and
`tests/test_desktop_port.py` holds it to that. A character sheet's sections
are a plain dict by key (`port.SECTIONS`, Strategy), which is where a later
feature adds its own.
`tests/test_import_contracts.py` holds the boundaries: no Qt in the core,
no `aiohttp` outside `remote/`, no `sqlite3` outside the store, the frozen
5.x reader imported by the converter alone, one module opening a write
connection, and seat-authentication readers, raw store reader openers and
credential types imported only by `store/`, `commands/` and `remote/`. It also holds the type check to strict for everything in
`armarius/` and `tools/` that isn't quarantined: a new module is checked
strictly from the start.

| Package | What lives there |
| --- | --- |
| `artwork.py` | The app's artwork by what it stands for, so no screen names an image file |
| `assets/` | Marks, heraldry, icons, sounds and the word list, each with its licence |
| `calendarium.py` | The Julian calendar (weekday, days between, a week, month or season later, Easter), which kinds of day a date is, and the reckoning, which alone knows which days make a season |
| `catalog/` | Authored catalog data shapes and the loader that checks files against them (`data/de/`), producing immutable entries with book and page citations |
| `commands/` | Commands and the single writer that applies each in one transaction, with its Diary entry and change event; who may ask for each; moving the date, casting a spell, using an Ability, rolling a Personality Trait or a Reputation, Confidence, a character's creation, taking or dropping a Virtue or Flaw, marking a day on the calendar, keeping a Place and switching a rule |
| `gui/` | The desktop, ported in place from 5.x |
| `help/` | The Help topics, Markdown keyed by topic id |
| `help_topics.py` | The Help topics read into a frozen book: the topic list, a topic's page, where a link leads, and the made About this App page |
| `host_desk.py` | What the desktop asks of a saga hosted for its players: the Players, their computers, Invites and the log |
| `markup.py` | The app's own markup, `[b]bold[/b]` |
| `markdown_sheet.py` | A sheet written out as Markdown |
| `paths.py` | Where the app keeps the sagas and its settings |
| `pdf_outline.py` | Bookmarks added to a written PDF |
| `port/` | The port a front-end draws (ADR 0051): a sheet's sections, entries and acts for one viewer, and the form requests that become Commands |
| `print_layout.py` | Page layout for printed sheets, with no UI library |
| `records.py` | The frozen records the store keeps (the saga, its covenants, characters, Calendar entries and Places, and their Secrets) and the core Value Objects (`SagaDate`, `CatalogId`, `NonBlankText`, `AbilityKey`) |
| `remote/` | The seat transport: `Wire`, its limits, and the host's identity |
| `rules/` | The injected die source and the one roll function, frozen `RuleContext`, data-driven `Modifier` Interpreter, `Breakdown`/`Line` provenance, Definitive Edition totals, joining a House, choosing a kind of Mythic Companion, taking and dropping a Virtue or Flaw and what each costs, creation experience, the checks of a character's creation and the list of rules a saga can switch |
| `saga_list.py` | The save folder: what the Saga list shows of each saga in it, and making a new one there |
| `seats/` | Who may read and change each field, and the seat view: the saga as one viewer may have it |
| `settings.py` | The app's own settings, tied to no saga |
| `store/` | The `.armarius` SQLite saga store: a Repository with one table per kind, its migrations, Pictures and JSON export, checking every record at its door |
| `style/` | The palettes and bundled fonts, with no UI library |

`tests/test_docs.py` fails when this table and `armarius/`
differ, so a package is listed in the change that adds it.

**The desktop while it is ported.** The shell (the window, its top bar, the
Saga list, the open saga's page and Settings) runs on the 6 core. The other
`gui/` modules still import the 5.x core they were written against, so each
is named on `pyproject.toml`'s pyright `exclude` list
(`tests/test_import_contracts.py` checks that list against its own and that
strict type-checking covers the rest). The import scans read all of `gui/`
all the same, apart from the Qt and `aiohttp` ones, which are about the
core. A module leaves the list when it is rewired. An open saga
(`gui/open_saga.py`) has its own single writer, which holds the operating
system's lock on the empty file `<saga>.lock` beside it, so a second Armarius
can't open it. The lock ends with the app, even one that crashes. Each change
that commits reaches the page as one Qt signal, `changed`, on Qt's own thread
(Observer); nothing watches the save file. The desktop shows what the host
may read as a storyguide (`seats.readable` with `seats.DESKTOP`), so another
storyguide's hidden records are neither named nor counted (ADR 0015). While
they are ported, the largest files are split and inline styling moves into
the theme:
`tests/test_ui_budgets.py` holds the `paintEvent`, `setStyleSheet` and
file-size ceilings in `tests/ui_budgets.json`. Every picture kept once drawn
goes through one cache, `gui/image_cache.py`, which drops the picture used
longest ago to stay within a budget of bytes; the same test refuses an
unbounded cache on anything returning a `QPixmap` or `QImage`.

## 3. Changes: Commands and one writer

Every change, from the desktop or a seat, is a Command: a frozen dataclass
naming the change, who asks for it, and the version of each record it read.
One single-writer executor applies each in one transaction (or, for one that
declares `writes = False`, on one commit of the saga), refusing it if
a record it read has changed since, writes its Diary entry (unless the Command
class opts out with `writes_diary: ClassVar[bool] = False`, audited in
`tests/test_disclosure_guard.py` for the creation-ledger Commands, which
still record storyguide actors in `storyguide_change` so Undo Advance holds
across restarts), then signals what changed (ADR 0048). Saved-seat persistence and seat admissions live on
its `SeatWriter` collaborator (`SingleWriter.seats`, `armarius/commands/seats.py`),
which shares the writer's transaction lock so revoking a seat waits for the
open transaction and a revoked seat's queued Command never applies.

- **Gather, then submit.** A desktop button asks all its questions in its
  dialogs first, then submits one Command, so no dialog is open while a
  transaction runs.
- **A move of the date is one Command**, in `armarius/commands/dates.py`.
  `Advance` asks each function in `DUE_SOURCES` for the first thing due by the
  day it is going to, moves the date to the earliest, works that out, and asks
  again; one that needs the storyguide stops it there. It never passes the
  season's last night. `AdvanceSeason` does the same to that night, then runs
  `SEASON_STEPS`, begins the next season and works out what is due by its first
  morning, the last night's rest included. Something that stops it before the
  season's work leaves the season open; something that stops it after leaves
  the work done, and once. `DUE_SOURCES` and `SEASON_STEPS` are plain lists
  each rule adds its own to (Strategy), since order and stopping matter; what a
  due source is given and gives is in `due.py`. `SetDate` works nothing out.
  A roll the app throws for a wound stops the move too if its character has
  Confidence to spend on it (`Outcome.offered`) and whoever asked runs them. It
  is given to them as a roll of their own, and to move the date again is to pass
  on it. On the host's desktop, a move may instead rest at each thing due that
  rolls a die (`Due.rolls`) for a character the desktop runs, for a person to
  throw it with the roll's own Command. That it waits is worked out from the
  saga and never saved, and another such move from there is refused.
  Each thing worked out has its own Diary entry, which names every record it
  tells of whether or not it
  changed them, and the answer lists those its asker may read. Every seat reads
  `SetDate`'s own entry, which its class marks with
  `read_by_all: ClassVar[bool] = True`; no other Command's is.
- **Undo Advance.** The writer snapshots the saga before each of those. Undo
  lists whatever changed since and discards it only once the storyguide
  confirms, and is refused once the saga's date has moved on. The saga keeps
  which move can be undone (`undoable_at`), so a snapshot file that couldn't be
  replaced or removed is refused.
- **One permission rule per Command**, in `armarius/commands/permissions.py`,
  asked inside the transaction and the same for the desktop and a seat. A
  Command with no rule is refused to everyone. Every `SagaCommand` defaults to
  `discloses = True` (`tests/test_disclosure_guard.py`), so an answer asked
  for in a role a seat no longer holds is dropped unless a Command explicitly
  opts out. An edit keeps the saga's own
  value in each field its sender couldn't see or may not change, and is
  refused if it alters one that is `closed` (`armarius/seats/fields.py`):
  what a Command of its own changes, such as a Characteristic.
- **A change to one character is a `CharacterCommand`**
  (`armarius/commands/character_command.py`, a Template Method): it is read,
  changed by a rule, saved and checked in one order, and each kind says only
  what the character becomes (`changed`), its `checks` and the Diary's words.
  A form previews by asking the Command's `changed`, so it shows what the save
  writes. Checks and words are given the character as whoever plays them may
  read them. A Command that also changes another record or a roll has an
  `apply` of its own.
- **Rolls are Commands too.** The host throws the die once the roll has
  passed the same checks, and the roll goes on the Command's answer. Most
  change nothing in the saga, so they never wait for the file to be free to
  write. One that costs something as it is thrown, such as a Fatigue roll, says
  it `writes`, and saves the cost in the transaction it is thrown in: a roll
  whose cost can't be saved is never told to anyone. One roll Command may make
  several throws (`throws`), each worked out from what the last one cost, held
  and amended on its own, and saved together or not at all. A roll that claims a
  circumstance may write too (`may_write`), since a botch then can aggravate a
  Lingering Injury.
  Each `SingleWriter.on_roll` listener, the hook an extension uses, also gets
  the character as they were and who asked. A Command that depends on a rule
  carries the person's choices, never a figure worked out before, and is
  refused if a rule it needs has been switched off while it waited. Every
  roll is a `RollCommand` (`armarius/commands/rolling.py`, a Template
  Method): the checks and the throw are shared, and each kind says only what
  its total is made of.
- **A roll may be amended.** The writer holds the latest roll each asker made
  for each character, in memory alone (a small Memento), so that
  `SpendConfidence` can add to it and judge it again. The amended roll keeps
  its id and goes where the first one went. A Fatigue roll is let go once
  its character has rested or the date has changed, since Confidence would give
  back a later loss.
  One for a wound is let go once anything else changes its character's wounds or
  death, the date is moved, or anyone rolls for one of their wounds again. One
  for tonight's sleep is let go once the date moves.
  Otherwise one asker's roll never replaces another's. Confidence changes only by the
  Commands in `armarius/commands/confidence.py`; an edit can't touch it.
- **A question about a Command isn't one.** What base botch dice a roll would
  have is read outside the writer's queue, on the asker's thread or, for a
  seat, the host's worker, from the Command that would be sent and through
  the same checks (`armarius/commands/questions.py`), so both are refused
  alike. How each step of a character's creation stands is asked the same way.
- **Creation advises** (ADR 0052). While a character is In Creation, each
  step has a check (`armarius/rules/creation.py`) that says `✔`, `✘`, `○` or
  `☞` with its book and page. What goes over its points is saved and marked.
  `FinishCreation` runs an ordered list, every check and then every effect,
  in one transaction and moves the character In Play; `run_finish`
  (`armarius/commands/creation.py`) runs such a list over anything being
  made. Only the saga's strict switch lets a `✘` or a `○` refuse it, and never
  for points left to spend. A step on the Worksheet wears the worst of its
  checks' marks, and no better than `○` until anyone has got to it.
- **Every spend of what a character is made with is a saved fact, and every
  budget is worked out from them.** `SpendCreationXp` puts experience in an Art
  or an Ability, `TakeStartingSpell` adds a spell, each with a line in the
  character's creation ledger, `SetCreationXp` saves one budget's Ability
  row edits, `RefundCreationXp` takes a line back, and `RenameAbility` changes what fills
  an Ability's blank, on it and on every line that paid for it
  (`armarius/rules/experience.py`, `armarius/rules/starting_spells.py`). Each
  budget is a `CreationStage` entry in the catalog, which says who it is for,
  what it buys and which Abilities it asks for, so a pack adds one without a
  change to a Command. A stage that follows another, as a magus's years after
  apprenticeship do, goes one by one: a spend names the age reached in its
  year, what a year leaves goes into the next, a spell is held to the scores
  they had by its year (one from the apprenticeship, to those it ended with, as
  its least Abilities are), and `DeclareLabSeasons` keeps the seasons of lab
  work that take from it in the same ledger (`armarius/rules/stage_years.py`).
  A saga may switch on spending those years as one sum, and then a spend needs no
  year, and a spell from any of them is held to the scores they end with.
- **What an entry gives for free is data.** A House is a catalog entry whose
  `Grants` lists Virtues and Flaws, choices among them, open slots and
  Abilities at 1. `ChooseHouse` writes each onto the character with a `Grant`
  saying what gave it, why and on which page, in place of what the House
  before gave (`armarius/rules/houses.py`). A kind of Mythic Companion is one
  too, with a second `Grants` for what it requires, the least Abilities it
  asks for and the points its text gives, which are declared and not yet
  totalled; `ChooseMythicKind` writes it (`armarius/rules/mythic_kinds.py`).
  Both read `Grants` through `armarius/rules/grants.py`. A magical tradition
  (`MagicalTradition`) answers a tradition-bearing House's three free slots as
  House gifts and lists any paid required entries through `Grants` as well;
  `ChooseTradition` (and `ChooseHouse` with a tradition) writes membership and
  marks newly added required entries `by_tradition` (`armarius/rules/magical_traditions.py`).
  A player's edit can't touch those marks.
- **A Virtue or Flaw is taken and dropped one at a time.** Every Command
  that changes what a character holds does it through
  `armarius/rules/taking.py`, choosing a House included, and a player has no
  other way to. An entry says how many times it may be taken, in all and with the
  same detail, or it may be taken once, and a take past that is refused. A
  limit of creation is not: Flaw points, Minor Flaws, Virtue points the
  Flaws don't pay for and what a character's type may not have are marked
  (`armarius/rules/virtue_points.py`). What a House gives is free and outside
  the points. In Play only a storyguide takes or drops one; the `Grant` then
  says how it was gained, and nothing is checked.

## 4. Data

One SQLite file per saga, `<saga>.armarius`, with Pictures as files named
by their hash in a folder per kind beside it (ADR 0047, ADR 0029). Each
record kind is a table: typed columns for the id, owner, version and
every link to another saga record, and a JSON body for the rest (including
catalog entry references such as `virtues_and_flaws`, which stay in the body
so entries from unloaded supplements or packs are kept rather than refused by
a foreign key), checked against the record's schema on every write and read.
Schema changes are `PRAGMA user_version` migrations; a file from a newer
Armarius is refused unopened. The store is a Repository: nothing else sees a
table. `SagaReads` exposes domain reads and non-credential player roster
entries (`SagaPlayer`) alone; seat authentication material (passcode hashes,
Device credential hashes, Invites and requests) is segregated on
`SeatAuthReads` (`SeatAuthReader` and `SeatRepository` in
`armarius/store/seats.py`), imported only by `store/`, `commands/` and
`remote/` (`tests/test_import_contracts.py`, `tests/test_disclosure_guard.py`).

Game time is saved as a Saga date (`SagaDate`, ADR 0054): a Julian year, month
and day, by day or by night. The saga has one, and so do each Diary entry and
each revealed Secret. No season is saved. `season_of` in
`armarius/calendarium.py` works out a date's season and that season's year, and
no other module decides which days make a season. `store/season_stamps.py` dates
what an older Armarius saved by year and season, in a saga file, an export or a
season snapshot.

What a character has is a list of `GearItem`s in their JSON body, each a
catalog weapon or armor or a plain item with its own Load. `rules/gear.py` works
out Load, Burden and Encumbrance from it, and none of them is saved (ADR 0003).
A piece keeps its place when its entry leaves the catalog, and counts for
nothing until the entry is back. `GiveGear` moves a piece between two characters
in one transaction.

A 5.x `.json` saga converts on first open, through a frozen copy of the 5.x
reader, into a temporary file that is checked before the original moves to
`migrated/`. Every field a 5.x save can hold gets a home, an overflow entry
or a reason it is dropped when the converter lands.

## 5. Effects: one modifier model

Every catalog entry that can change a number carries its effects as
`Modifier`s: which total it applies to (`TotalKind`), an amount, whether it
changes the total itself or its stress-roll `botch_dice` (`affects`, where
the total accepts it), and optionally a declarative `when` condition
(`Condition`) evaluated by the data-driven `Modifier` Interpreter
(`armarius/rules/modifiers.py`) against a frozen `RuleContext` holding the
saga, character, the aura they act in (`ActingAura`), loaded `Catalog`, the
circumstances a roller claims and the other person, whom a roll is with (ADR 0002, ADR 0053). A
condition is a state the character holds, a circumstance, such as a roll that
involves sight, the other person, of one kind of being or any, or gear in use:
a weapon in hand or armor worn, of any cost but the one it names (`UsesGear`).
`activity` joins the shape as rules need it. The `every_roll` and `stress_roll` totals reach any roll
made. A bonus that doesn't add to every other is `Unstacked`: only the best
`among` a named group counts, or, with none named, it counts only if it is more
than all the other bonuses together, and then they don't. A `Ratio` multiplies
or increases a whole total, or, with `chosen`, only a total that adds the Art its
entry's blank names. An amount the book prints as
a range names its far end in `amount_to`, botch dice taken away may leave a
`floor`, and `if_chosen` limits a Modifier to one answer to its entry's blank.
`TARGETS`
(`armarius/catalog/effects.py`) declares which `TotalKind`s take a required
`target` from a closed list (such as `"characteristic"`), which take an
optional catalog entry `target` and `detail` (such as `"ability"`, checked
by `REFERENCE_CHECKS` in `armarius/catalog/references.py`), and which accept
`botch_dice` modifiers; a pack naming anything else is refused. Every rule reads a Characteristic through
`characteristic_total` (`armarius/rules/characteristics.py`), so a child's
age or an entry that changes it reaches every total that uses it. `Breakdown.worked` holds the one order every total is worked in: what is added
to the score, the rule's own formula, what is added to the total, what
multiplies it (the least first, each rounded down), what increases it (the
largest first, each rounded up), then the most a roll may come to. An entry
may be written `same_as` another, whose numbers, gifts, facts and handler are
copied as the catalog loads (`armarius/catalog/same_as.py`); it never counts
as holding that other. Nothing looks an entry up by name or id to decide
what it does (`tests/test_catalog_gate.py` enforces this for
`armarius/rules/` by refusing `vf_*`, `ab_*`, `spell_*` and `table_*`
literals). A
structural rule that data can't express, such as a Magical Focus adding the
lowest applicable Art again, is a function with its book and page in
`armarius/rules/structural.py`: the entry names its `handler`, a plain dict
finds the function, and the same test holds the dict to a list of approved
names, each with its reason. Every total
returns a `Breakdown` of `Line`s citing source id, book, optional printed page and
verification status (ADR 0003), and says in its `notes` what couldn't be
counted, such as a child's modifier while their age is unknown. A saved
entry id missing from the loaded catalog is kept on the record: a Virtue or
Flaw is reported in `Breakdown.unknown`, and a spell or an Ability can't be
cast or rolled. An edit keeps such an id where it is saved, and one that
adds an id naming nothing loaded is refused (`armarius/commands/edits.py`).

## 6. Rules and catalogs

- **A ready-made character is a Prototype** (`armarius/catalog/templates.py`,
  `armarius/rules/templates.py`): plain catalog data as its page prints it,
  copied once by the same functions that build a character by hand, so gifts are
  marked and experience is in the ledger. `CreateFromTemplate` carries only the
  entry's id and the answers to its blanks, and the character keeps no link to
  it. Content packs can't bring one. A quick start is a Prototype too, but only
  the form reads it: `CreateAndTake` carries the Virtues and Flaws chosen, so
  the host judges them as it does any others.
- **The recipe** (ADR 0053): a rule's numbers are data citing book and
  page, one roll engine throws every die from an injected, seeded source,
  and one rules function makes each change a rule works out.
- **Every roll is a `Breakdown` and a die** (`armarius/rules/rolls.py`). A
  rule that adds botch dice, such as a foreign aura, adds them to its
  `Breakdown` as cited lines. The base is one die and those lines; whoever
  rolls may add to it or take away, or say the roll can't botch, and the
  `Roll` keeps what they asked. It also keeps its Ease Factor as a cited
  line, and `against`, one plain function of a total and a target line, says
  whether the total reached it and by how much. None of that is stored: a
  `Roll` is a Value Object that works it out.
- **A roller may claim circumstances on any roll.** `RollCommand`
  (`armarius/commands/rolling.py`) carries the claims into the `RuleContext`,
  and a `Line` a claim added names its circumstance. A circumstance
  may be claimed if the roll's terms differ with and without it, so a new kind
  of roll offers what its totals read with no list of its own;
  `own_circumstances` adds any the roll itself declares. A claim on an Art
  a spell compares and doesn't use is kept in `Breakdown.passed_over`, so it
  counts and is shown though the total doesn't add it. A claim that would
  change nothing is refused before a die is thrown. A bonus to every roll
  that adds a Characteristic goes on the Characteristics, each added once.
  Where the claimed amount is a range, the character's own storyguide picks
  within it for each roll (`picked_amounts`), and no seat's message carries
  the pick. Unlike copies of one entry in one circumstance count once.
- **A roll may be with someone** (`RollCommand.with_whom`): a kind of being, or
  a character the asker can read. The rules see an `OtherPerson`, a Value
  Object of what a rule may ask of them, and never the record.
  `gift_line` (`armarius/rules/the_gift.py`) is the one function that says what
  The Gift adds between two people, for whatever is based on social
  interaction. A roll's terms are worked out from the whole record and again
  from what the asker may read of it (`OtherPerson.as_read`), so `Roll`s of one
  throw differ only by the lines that would tell them more: `RollEvent.roll`
  is the host's, and `RollEvent.shown` answers the asker.
- **Rules a saga can switch** are one list, `armarius/rules/options.py`
  (ADR 0053). Each says whether it starts on, and whatever applies the rule
  asks `is_on`, so off leaves no effect. Counting the years after
  apprenticeship as a lump sum and enforcing the creation rules strictly
  (ADR 0052) start off. With Stress dice off, `roll` throws a simple die for
  a stress one and the `Roll` says so. `roll` can't be called without the
  saga, so no Command that rolls can leave the switch out.
- **Catalogs and packs are authored data** (ADR 0049): JSON files under
  `data/de/` (shipped books, loaded unprefixed via `load_catalog`) and
  Content pack folders (read via `read_pack`) are validated whole at the
  boundary by `armarius/catalog/`, which reads each shape strictly into the
  one dataclass that defines it (non-blank `book`, optional `page >= 1`
  required on shipped books, boolean `verified`, no duplicates across loaded
  folders or subfolders). A Content pack folder carries one
  root `pack.json` (`name`, a plain id up to 64 characters, and
  `format_version`, a whole number starting at 1; newer versions are refused
  with `NewerPack` and a message to update) plus lowercase `.json` entry
  files whose entry ids all carry `<pack>:` as prefix (`parse_catalog_id`,
  up to 200 characters total), while non-catalog ids (records, seats, copies,
  choices, states, rules) stay plain ids without `:`. One bad entry, an
  unprefixed or wrong-prefix id, a duplicate pack name, a symlink/escaping
  path or a size/count/depth breach refuses the whole pack
  (`docs/threat-model-content-packs.md`). A Content pack file
  (`read_pack_file`, written by `pack_file_text`) is one Saga source as one
  JSON file with the source's lasting id; it becomes the same `ReadPack` as a
  folder, for the same checks. A pack's entries are copied into the
  saga as one Saga source, and may reference shipped entries or another
  source's. `saga_catalog` adds the sources in play to the shipped catalog,
  checking them again; the single writer puts a whole new catalog in place just
  before it commits a change to a source, and whoever reads the saga is given
  the one that goes with what they read (`catalog_for`). An entry
  the saga no longer has any source for leaves its holder be: the saga still
  opens, with missing Abilities, Virtues, Flaws and Spells listed on the
  sheet by prefixed id as not in the catalog (and missing Houses, kinds or
  creation budgets reported by creation checks without echoing unknown ids
  over the wire).
  - **Cited tables (`kind: "table"`):** a book's lookup table mapping
    numbers or inclusive ranges (closed or open on one end) to named text
    or integer columns (`CitedTable`, `TableRow`), with disjoint rows and
    declared column types. Each table declares what it `measures` from
    `TABLE_MEASURES`: a single-table measure (`"one"`) allows at most one
    table across `base` and loaded packs and is resolved by measure alone
    (`Catalog.table_for`), never by id; a multi-table measure (`"several"`)
    holds multiple tables resolved by `(entry_id, measures=...)`
    (`Catalog.table`). The Reputation types are tables of a multi-table
    measure, so a pack adds a type of its own as data.
  - **What a Virtue or Flaw does** is four lists on its entry. `modifiers`
    change a number. `grants` are what it gives. `facts` are what is so of its
    holder that is no number, from a closed list in code (`FACTS`): they have no
    Confidence, they may choose something their type alone couldn't, or they may
    be in a state. `requires` is what must be so of whoever takes it, or of
    whoever takes it with one answer to its blank (`if_chosen`). A state a
    modifier waits on counts only while something they hold offers it, and a
    pack that names one nothing offers is refused. A requirement alone may
    also ask an age (`IsAged`), a score in any of some Abilities (`HasScore`)
    or a Characteristic (`HasCharacteristic`), and say what no record holds,
    as a reminder that blocks nothing (`JudgedAtTable`). They are read as the
    character stands, so none of them turns a modifier or a fact on or off
    (`armarius/rules/requirements.py`).
  - **Given Reputations:** a Virtue or Flaw entry may give Reputations
    (`GivenReputation`), each naming its type's table and saying whether it
    is good or bad. They are worked out from the held entry each time and
    never saved, so they go when it does (`armarius/rules/reputations.py`).
    A declared type that no loaded table has refuses the pack.
  - **Given and limited Personality Traits:** an entry may give Traits
    (`GivenTrait`), worked out and never saved, as Reputations are. One the
    character also keeps by hand is one Trait: the entry's score stands,
    unless it says "or more" and the kept one is higher. An entry may also
    hold every Trait to a least and a most, and a Personality roll to a most
    (`TraitLimit`). A Trait beyond the limits is saved and marked, and only a
    saga with strict creation refuses to finish the character
    (`armarius/rules/personality.py`, `check_trait_limits`).
  - **Abilities opened only so far:** an `opens` fact may name a highest score
    (`most_score`), and an entry may ask for experience to be spent on certain
    Abilities (`MustSpend`), which opens them for that much and no more. A
    `MustSpend` that names a Supernatural Ability refuses the pack. Both
    count only while the character is made, and only for experience that
    nothing else lets them spend so. A spend past either is saved and marked
    (`armarius/rules/access.py`, `check_access`, `check_must_spend`).
  - **Rules of creation an entry changes** are its `creation` field
    (`CreationRules`), about the Ability or Art its blank names or every
    Ability of a group. An `XpIncrease` makes experience spent there count for
    a part as much again. The saved experience and the ledger keep only what
    was paid. What it counts for is worked out from both each time, and every
    score is read from that (`armarius/rules/counted_xp.py`). The increases of
    a catalog may leave out experience from four stages in all, or it is
    refused. An `AbilityCap`
    sets, halves or lifts how high an Ability may start, and `halves_xp`
    halves what each stage gives, after all that is added to it and a year at
    a time for years gone through one by one
    (`armarius/rules/creation_limits.py`).
  - **A stage only an entry opens** (`CreationStage.only_if_opened`) is for no
    character type. One may stop another's years for its own, which go on
    after it (`interrupts`), so ages are kept as runs with gaps between them
    (`Years` in `armarius/rules/stage_years.py`).
  - **Allowances:** what Virtues and Flaws a character's type may start
    with is one entry for each type (`Catalog.allowance_for`), and a pack
    can't replace one or add a second. What else is so of everyone of the
    type is a field of it, as having no Confidence is of a grog, so a rule
    reads `RuleContext.allowance` and compares no character type.
  `tests/test_catalog_gate.py`
  holds that every shipped entry carries a listed book and `verified: true`
  and passes with no supplement loaded; supplements return a book at a time,
  each rule switchable per saga.

## 7. Remote seats

The storyguide's app hosts them (ADR 0048). The listener runs on a thread
of its own with asyncio and never touches Qt; a worker thread reads the saga
for it (Active Object), so a slow read never holds up the listener. A seat's
message is checked for size before it is parsed, decoded and authenticated,
then submitted to the same writer as the desktop's Commands. What a seat
reads comes from one read model, the seat view (`armarius/seats/`): a table says who may read and
change each field, a kind or field left out of it reaches nobody, and
`tests/test_seat_view.py` holds both. For the desktop port, `seats.as_seen`
returns a `Seen[R]` for a record of any kind, which nothing else can build, so
strict pyright refuses an unredacted record wherever a seen one is asked for
(`tests/test_disclosure_guard.py`). `SeenCharacter` is `Seen[Character]`,
carried in `SeenContext` across `port/`. A joined player's app keeps the
records of every kind in the store's registry (`RemoteView.records_of`), and
refuses a view that names any other. The wire is `remote/secure.py`'s,
carried from 5.x unchanged and held by `tests/test_remote_secure.py`: TLS
1.3, the host's key pinned (ADR 0009) and kept in the keychain
(`tests/test_remote_identity.py`). Passcodes never cross the internet
(ADR 0013), each storyguide reads only their own and unassigned records
(ADR 0015), every non-catalog id coming in is a plain id (ADR 0028) and
every catalog entry id is a plain id or `<pack>:<name>` (ADR 0049). The
threat model, `docs/threat-model-remote-seats.md`, marks each control as built or
as one the listener may not ship without.

## 8. UI conventions

The desktop keeps 5.x's look; these are the standing decisions a ported or
new page follows. Where a check is named, it holds the rule; the rest are
checked by screenshots until their checks are ported with the pages.

- **No generative-AI art.** Every image, icon, symbol, texture or font is
  drawn in code or taken from a source under a free licence, with its
  licence beside it and a credit in [NOTICE.md](NOTICE.md).
- **The same verbs and forms everywhere.** A section's Add, Edit and Delete
  and its More actions come from the core's tables, every form is the
  core's fields drawn by one dialog, and Delete always confirms.
- **Colour comes only from the theme's named roles** (problem, success,
  warning, muted), from `style/palettes.py`.
- **Name it, don't place it.** Text the app shows names a control or a
  chapter in the screen's own words and never says where it is ("at the
  top", "on the left").
- **Helper text that stays on screen earns its place**, in as few words as
  it can. Leave out what the page already shows, and cut or shorten a 5.x
  hint instead of carrying it over.
- **Long text is easy to scan**, Help and About this App alike: short
  headed sections, one subject to a paragraph, and a list wherever several
  things are named. Never a wall of text.
- **Words for people are neutral**: they and their, never he or she
  (`tests/test_neutral_pronouns.py`).
- **Never signal by colour alone**, and meet WCAG 2.2 AA contrast in every
  theme, light and dark: text 4.5:1, large text and marks that carry
  meaning 3:1. [docs/colour-vision.md](docs/colour-vision.md) has the
  reasons and a worked example.
- **One type scale and one spacing scale** (`gui/style/tokens.py`): six
  type roles in EB Garamond and the UI face, spacing in steps of 4, 8, 12,
  18 and 24 px.
- **One page at a time**, like a book: a trail back to the pages above, a
  rail of chapters on a record's page, and an inspector for the chosen row.
- **Help is Markdown keyed by widget id**, a topic per tab, section and
  process dialog, opened with `?` or F1, and changes with the behaviour it
  describes.
- **Motion and sound are few and short**: 150 to 250 ms, never blocking a
  click, off in tests and probes (`ARMARIUS_MOTION`, `ARMARIUS_SOUNDS`).
- **Printing lays out the sheet the port already hands the page**, so a PDF
  says what the screen does.
- **Plain text by default.** Ported desktop labels and `.setToolTip` calls
  go through `armarius/gui/plain_text.py` (`plain_label`, `rich_label` for
  trusted markup, `PlainLabel`/`RichLabel`, and `set_plain_tooltip`) so text
  with angle brackets renders literally (`tests/test_gui_plain_text.py`).
- **Row menus follow the row's `Act`s.** On every list of rows (table, cards
  or score bars), right-clicking a row (or pressing `Menu` or `Shift+F10`)
  selects it and opens a `QMenu` built from that row's own `Act`s in port
  order, a separator when both sides are non-empty, and the list's Add
  action(s), while text inputs keep their standard editing menu. Section
  headings carry **Delete** (disabled until an eligible row is chosen), and the
  `Delete` key invokes the chosen row's `take_off` `Act` whenever focus is not
  in a text or number field. `gui/acts.py` has one wiring call for a table or
  tree and one for rows that are widgets.
