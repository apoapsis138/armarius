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
`tests/test_import_contracts.py` holds the boundaries (CONTRIBUTING.md,
"Structure") and holds the type check to strict for everything in `armarius/`
and `tools/` that isn't quarantined: a new module is checked strictly from the
start.

| Package | What lives there |
| --- | --- |
| `artwork.py` | The app's artwork by what it stands for, so no screen names an image file |
| `assets/` | Marks, heraldry, icons, sounds and the word list, each with its licence |
| `calendarium.py` | The Julian calendar (weekday, days between, a week, month or season later, Easter), which days an event falls on and when it is next, which kinds of day a date is, and the reckoning, which alone knows which days make a season |
| `catalog/` | Authored catalog data shapes and the loader that checks files against them (`data/de/`), producing immutable entries with book and page citations |
| `commands/` | Commands, who may ask for each, and the single writer that applies each in one transaction with its Diary entry and change event |
| `diary_lines.py` | The kinds of line the Diary has: who may read each, which are bookkeeping, and what a season's line says of its book or teacher |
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
| `records.py` | The frozen records the store keeps (the saga, its covenants, characters, Calendar entries and Places, and their Secrets) and the core Value Objects (`SagaDate`, `Recurrence`, `CatalogId`, `NonBlankText`, `AbilityKey`) |
| `remote/` | The seat transport: `Wire`, its limits, and the host's identity |
| `rules/` | The game rules over records and catalogs: the injected die source and one roll function, the `Modifier` Interpreter and each total's `Breakdown` |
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
the theme, under budgets that only go down (CONTRIBUTING.md, "Structure").
Every picture kept once drawn goes through one cache, `gui/image_cache.py`,
which drops the picture used longest ago to stay within a budget of bytes.

## 3. Changes: Commands and one writer

Every change, from the desktop or a seat, is a Command: a frozen dataclass
naming the change, who asks for it, and the version of each record it read.
One single-writer executor applies each in one transaction (or, for one that
writes nothing, on one commit of the saga), refusing it if a record it read
has changed since, writes its Diary entry unless the Command class opts out,
then signals what changed (ADR 0048). Each class that opts out is listed in
`tests/test_disclosure_guard.py`, and still records which storyguide acted, so
Undo Advance holds across restarts. Saved-seat persistence and seat
admissions live on its `SeatWriter` collaborator (`armarius/commands/seats.py`),
which shares the writer's transaction lock, so revoking a seat waits for the
open transaction and a revoked seat's queued Command never applies.

- **Gather, then submit.** A desktop button asks all its questions in its
  dialogs first, then submits one Command, so no dialog is open while a
  transaction runs.
- **A move of the date is one Command** (`armarius/commands/dates.py`).
  `Advance` asks each due source for the first thing due by the day it is going
  to, moves the date to the earliest, works that out, and asks again, stopping
  at one that needs the storyguide and never passing the season's last night.
  `AdvanceSeason` does the same to that night, runs the season's steps, begins
  the next season and works out what is due by its first morning. A stop before
  the season's work leaves the season open; a stop after it leaves the work
  done, and done once. A season doesn't begin to end while a player's magus or
  companion has no Season plan they can carry out. `season_work.py` works every
  plan out from the saga as it stood and only then saves them, so their order
  changes nothing, and what each activity gives is a Strategy in
  `rules/seasons.py`. `DUE_SOURCES` and `SEASON_STEPS` are plain lists each
  rule adds its own to (Strategy), since order and stopping matter; what a due
  source is given and gives is in `due.py`. A move also stops for a wound roll
  that whoever asked may spend Confidence on, and on the host's desktop it may
  rest at a die for a person to throw; that it waits is worked out from the
  saga and never saved. Each thing worked out has its own Diary entry naming
  every record it tells of, and the answer lists those its asker may read.
  `SetDate` works nothing out, and its own entry is the one every seat reads.
- **Undo Advance.** The writer snapshots the saga before each of those. Undo
  lists whatever changed since and discards it only once the storyguide
  confirms, and is refused once the saga's date has moved on or the snapshot
  couldn't be replaced or removed. The Diary isn't put back: every entry since
  the undone move began is marked Undone, but for those somebody typed.
- **Every Diary entry has a kind.** A Command sets `line_kind`, or gives a
  `DiaryLine` where one kind won't do, as whatever falls due and each season's
  work always does. `DIARY_KINDS` says whether players may read it. Words that
  name a record the entry isn't about give its id in `named`, or as the season's
  `source`, which comes with words for a reader who doesn't know of it.
- **One permission rule per Command** (`armarius/commands/permissions.py`),
  asked inside the transaction and the same for the desktop and a seat. A
  Command with no rule is refused to everyone. By default an answer asked for
  in a role a seat no longer holds is dropped
  (`tests/test_disclosure_guard.py`). An edit keeps the saga's own value in each
  field its sender couldn't see or may not change, and is refused if it alters
  one that only a Command of its own changes (`armarius/seats/fields.py`).
- **A change to one character is a `CharacterCommand`**
  (`armarius/commands/character_command.py`, a Template Method): it is read,
  changed by a rule, saved and checked in one order, and each kind says only
  what the character becomes, its checks and the Diary's words. A form previews
  by asking the same change, so it shows what the save writes. Checks and words
  are given the character as whoever plays them may read them.
- **Rolls are Commands too.** Every roll is a `RollCommand`
  (`armarius/commands/rolling.py`, a Template Method): the checks and the throw
  are shared, and each kind says only what its total is made of. The host throws
  the die once the roll has passed the checks. Most rolls change nothing, so
  they never wait for the file to be free to write. One that costs something as
  it is thrown saves the cost in the same transaction, so a roll whose cost
  can't be saved is never told to anyone, and several throws of one Command are
  saved together or not at all. A roll that claims a circumstance may write
  too, since its botch can aggravate an injury. A `SingleWriter.on_roll`
  listener, the hook an extension uses, gets the character as they were and who
  asked. A Command that depends on a rule carries the
  person's choices, never a figure worked out before, and is refused if a rule
  it needs has been switched off while it waited.
- **A roll may be amended.** The writer holds the latest roll each asker made
  for each character, in memory alone (a small Memento), so that
  `SpendConfidence` can add to it and judge it again under the same id. It is
  let go once what it rested on has changed, so Confidence can't give back a
  later loss; otherwise one asker's roll never replaces another's. Confidence changes only by the Commands in
  `armarius/commands/confidence.py`; an edit can't touch it.
- **A question about a Command isn't one.** What a roll or a creation step
  would be is read outside the writer's queue from the Command that would be
  sent and through the same checks (`armarius/commands/questions.py`), so both
  are refused alike.
- **Creation advises** (ADR 0052). While a character is In Creation, each step
  has a check (`armarius/rules/creation.py`) that marks it with its book and
  page. What goes over its points is saved and marked. `FinishCreation` runs
  every check and then every effect, in one transaction, and moves the
  character In Play. Only the saga's strict switch lets a failed or unfinished
  check refuse it, and never for points left to spend.
- **Every spend of what a character is made with is a saved fact, and every
  budget is worked out from them.** Experience, spells and lab seasons are lines
  in the character's creation ledger (`armarius/rules/experience.py`,
  `armarius/rules/starting_spells.py`). Each budget is a `CreationStage` entry
  in the catalog, saying who it is for, what it buys and which Abilities it asks
  for, so a pack adds one without a change to a Command. A stage that follows
  another goes one year at a time (`armarius/rules/stage_years.py`), unless the
  saga switches on spending those years as one sum.
- **What an entry gives is data.** A House, a kind of Mythic Companion and a
  magical tradition are catalog entries naming what they give and require,
  mostly as `Grants` (`armarius/rules/grants.py`). Choosing one writes each
  onto the character with a `Grant` saying what gave it, why and on which page,
  in place of what the one before gave; a copy already paid for that meets what
  a tradition requires stays as it is. A player's edit can't touch those marks.
- **A Virtue or Flaw is taken and dropped one at a time,** always through
  `armarius/rules/taking.py`, and a player has no other way to. A take past how
  often an entry may be taken is refused; a limit of creation is only marked
  (`armarius/rules/virtue_points.py`). What a House gives is free. In Play only
  a storyguide takes or drops one, and nothing is checked.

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

A Calendar entry and an event in the catalog each say how they come round in a
`Recurrence` (ADR 0056), and `armarius/calendarium.py` works out their days.
`store/recurring_events.py` brings what an older Armarius saved of them up to
date, in the same three places.

An export and a season snapshot hold the same game state, a `GameStateMemento`
(`store/game_state.py`), each in an envelope of its own. That module alone
captures it, upgrades an older one and checks it, and both files share its
`FORMAT_VERSION`.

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
`Modifier`s: which total it applies to, an amount, and optionally a
declarative condition. The data-driven `Modifier` Interpreter
(`armarius/rules/modifiers.py`) evaluates them against a frozen `RuleContext`
holding the saga, the character, the aura they act in, the loaded `Catalog`,
the circumstances a roller claims and the other person a roll is with
(ADR 0002, ADR 0053). Bonuses that don't add to each other, ratios and ranges
are data on the `Modifier` too. `TARGETS` (`armarius/catalog/effects.py`)
declares what each total takes, and a pack naming anything else is refused.
Every rule reads a Characteristic through `characteristic_total`
(`armarius/rules/characteristics.py`), so what changes it reaches every total
that uses it. `Breakdown.worked` holds the one order every total is worked in:
what is added to the score, the rule's own formula, what is added to the total,
what multiplies it (the least first, each rounded down), what increases it (the
largest first, each rounded up), then the most a roll may come to. An entry may
be written `same_as` another and copies its effects as the catalog loads
(`armarius/catalog/same_as.py`); it never counts as holding that other.

Nothing looks an entry up by name or id to decide what it does
(`tests/test_catalog_gate.py`). A structural rule that data can't express is a
function with its book and page in `armarius/rules/structural.py`: the entry
names its handler, a plain dict finds the function, and the same test holds the
dict to a list of approved names, each with its reason. Every total returns a
`Breakdown` of cited `Line`s with their verification status (ADR 0003), and
says in its notes what couldn't be counted. A saved entry id missing from the
loaded catalog is kept on the record: a Virtue or Flaw is reported in
`Breakdown.unknown`, and a spell or an Ability can't be cast or rolled. An edit keeps such an id where it is saved, and one that adds
an id naming nothing loaded is refused (`armarius/commands/edits.py`).

## 6. Rules and catalogs

- **A ready-made character is a Prototype** (`armarius/catalog/templates.py`,
  `armarius/rules/templates.py`): plain catalog data as its page prints it,
  copied once by the same functions that build a character by hand, so gifts are
  marked and experience is in the ledger. The character keeps no link to it, and
  Content packs can't bring one. A quick start is read only by the form, so the
  host judges its Virtues and Flaws as it does any others.
- **The recipe** (ADR 0053): a rule's numbers are data citing book and
  page, one roll engine throws every die from an injected, seeded source,
  and one rules function makes each change a rule works out.
- **Every roll is a `Breakdown` and a die** (`armarius/rules/rolls.py`). A
  rule that adds botch dice adds them to its `Breakdown` as cited lines. A
  `Roll` is a Value Object: whether it reached its Ease Factor and by how much
  is worked out from it, never stored.
- **A roller may claim circumstances on any roll.** A circumstance may be
  claimed if the roll's terms differ with and without it, so a new kind of roll
  offers what its totals read with no list of its own. A claim that would change
  nothing is refused before a die is thrown, and unlike copies of one entry in
  one circumstance count once. Where the claimed amount is a range, the
  character's own storyguide picks within it, and no seat's message carries the
  pick.
- **A roll may be with someone.** The rules see an `OtherPerson`, a Value Object
  of what a rule may ask of them, and never the record. `gift_line`
  (`armarius/rules/the_gift.py`) is the one function that says what The Gift
  adds between two people. A roll's terms are worked out from the whole record
  and again from what the asker may read of it, so one throw's two views differ
  only by the lines that would tell the asker more.
- **Rules a saga can switch** are one list, `armarius/rules/options.py`
  (ADR 0053). Each says whether it starts on, and whatever applies the rule
  asks `is_on`, so off leaves no effect. `roll` can't be called without the
  saga, so no Command that rolls can leave a switch out.
- **Catalogs and packs are authored data** (ADR 0049): JSON files under
  `data/de/` (shipped books, loaded unprefixed by `load_catalog`) and Content
  pack folders (read by `read_pack`) are validated whole at the boundary by
  `armarius/catalog/`, which reads each shape strictly into the one dataclass
  that defines it. A shipped entry must cite a page. A Content pack folder
  carries one root `pack.json` (`name`, a plain id, and `format_version`, a
  whole number; a newer version is refused with a message to update) plus
  lowercase `.json` entry files whose entry ids all carry `<pack>:` as prefix,
  while other ids (records, seats, copies, choices, states, rules) stay plain,
  without `:`. One bad entry, a wrong prefix, a duplicate pack name, a path that
  escapes the folder or a size breach refuses the whole pack
  (`docs/threat-model-content-packs.md`). A Content pack file (`read_pack_file`)
  is one Saga source as one JSON file with the source's lasting id, and passes
  the same checks. A pack's entries are copied into the saga as one Saga source,
  and may reference shipped entries or another source's. `saga_catalog` adds the
  sources in play to the shipped catalog and checks them again; the single
  writer puts a whole new catalog in place just before it commits a change to a
  source, and whoever reads the saga gets the one that goes with what they read
  (`catalog_for`). An entry no source provides any more leaves its holder be:
  the saga still opens, with what is missing listed by prefixed id as not in the
  catalog, and creation checks and refusals never echo an unknown id.
  - **Cited tables (`CitedTable`):** a book's lookup table mapping numbers or
    ranges to named columns, with disjoint rows and declared column types. Each
    says what it measures (`TABLE_MEASURES`): a measure holding one table is
    resolved by measure alone (`Catalog.table_for`), never by id; one holding
    several is resolved by id and measure (`Catalog.table`), so a pack adds a
    Reputation type as data.
  - **What a Virtue or Flaw does** is four lists on its entry. `modifiers`
    change a number. `grants` are what it gives. `facts` are what is so of its
    holder that is no number, from a closed list in code. `requires` is what
    must be so of whoever takes it; it is read as the character stands, so it
    turns no modifier or fact on or off (`armarius/rules/requirements.py`). A
    state a modifier waits on counts only while something they hold offers it.
  - **Given Reputations and Traits are worked out, never saved:** Reputations
    (`armarius/rules/reputations.py`) and Personality Traits
    (`armarius/rules/personality.py`) come from the held entry each time, so
    they go when it does.
  - **Limits and openings are marked, not refused:** a Trait beyond an entry's
    limits, and experience spent past what a fact opens or in other than what an
    entry requires, are saved and marked (`armarius/rules/personality.py`,
    `armarius/rules/access.py`), and only
    a saga with strict creation refuses to finish the character.
  - **Rules of creation an entry changes** are its `creation` field
    (`CreationRules`). The saved experience and ledger keep only what was paid;
    what it counts for is worked out from both each time, and every score is
    read from that (`armarius/rules/counted_xp.py`,
    `armarius/rules/creation_limits.py`).
  - **A stage only an entry opens** is for no character type, and may interrupt
    another's years with its own, so ages are kept as runs with gaps between
    them (`armarius/rules/stage_years.py`).
  - **Allowances:** what Virtues and Flaws a character's type may start with,
    and what else is so of everyone of the type, is one catalog entry per type
    that a pack can't replace, so a rule reads `RuleContext.allowance` and
    compares no character type.

  `tests/test_catalog_gate.py` holds that every shipped entry carries a listed
  book and `verified: true` and passes with no supplement loaded; supplements
  return a book at a time, each rule switchable per saga.

## 7. Remote seats

The storyguide's app hosts them (ADR 0048). The listener runs on a thread
of its own with asyncio and never touches Qt; a worker thread reads the saga
for it (Active Object), so a slow read never holds up the listener. A seat's
message is checked for size before it is parsed, decoded and authenticated,
then submitted to the same writer as the desktop's Commands. What a seat
reads comes from one read model, the seat view (`armarius/seats/`): a table says who may read and
change each field, a kind or field left out of it reaches nobody, and
`tests/test_seat_view.py` holds both. The Diary is no part of that view: a seat
asks for one character's a page at a time, and `port/diary.py` gives it and the
desktop the same page, with what the viewer may not read dropped before
anything is searched, counted or paged. Each entry has a kind, and a player
reads only those whose kind `diary_lines.py` lists as for players (Strategy,
reduced to a dict). For the desktop port, `seats.as_seen`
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

- **No generative-AI art** (CONTRIBUTING.md, "Code rules").
- **The same verbs and forms everywhere.** A section's Add, Edit and Delete
  and its More actions come from the core's tables, every form is the
  core's fields drawn by one dialog, and Delete always confirms, except in a
  form not yet saved, where it only takes out a line and Cancel brings it
  back.
- **A form's warnings stay in view.** What the core advises before saving is
  drawn just above the form's buttons, outside the part that scrolls.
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
- **Plain text by default.** Ported desktop labels and tooltips go through
  `armarius/gui/plain_text.py`, so text with angle brackets renders literally
  (CONTRIBUTING.md, "Structure").
- **What is used up keeps its place.** A control whose uses are spent, such
  as one that works once a day, is greyed out where it stands, with the
  reason in words on the screen ("Used today"). It never disappears, and the
  reason is never only a tooltip. The port says it, in `Act.why_not`.
- **Row menus follow the row's `Act`s.** On every list of rows (table, cards
  or score bars), right-clicking a row (or pressing `Menu` or `Shift+F10`)
  selects it and opens a `QMenu` built from that row's own `Act`s in port
  order, a separator when both sides are non-empty, and the list's Add
  action(s) the row has no `Act` of its own for, while text inputs keep their standard editing menu. Section
  headings carry **Delete** (disabled until an eligible row is chosen), and the
  `Delete` key invokes the chosen row's `take_off` `Act` whenever focus is not
  in a text or number field. `gui/acts.py` has one wiring call for a table or
  tree and one for rows that are widgets.
