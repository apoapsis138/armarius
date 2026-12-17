# Armarius — Design

How the app is built and the decisions that shape it. What it does, by
feature and version, is in [CHANGELOG.md](CHANGELOG.md); how to install and
run it is in [README.md](README.md); the working rules for changing it are
in [CONTRIBUTING.md](CONTRIBUTING.md). Why each lasting choice was made is in
[docs/adr/](docs/adr/), one short record per decision.

## 1. What it is

A storyguide's tool for the paperwork of an *Ars Magica 5th Edition* saga:
characters, covenants, laboratories, familiars, books and spells and the
links between them; the seasons they spend; creating them by the book; and
the world around them (Tribunals, neighbours, places, threats, what lies
ahead). The storyguide can host it for the troupe: players join the same
saga from their own copy of the app (Remote seats).

**Principles**

- **Sheet data first, then the rules on it.** Anything on a sheet is in
  scope; a rule is built when a sheet or a season needs its figure.
- **Store what is typed, work out the rest.** Scores come from xp, totals
  from modifiers, Economics and Loyalty from the covenant; none is saved.
- **The Definitive Edition wins.** A supplement's rule applies only while
  its book is in play for the saga, and a different version of a core rule
  is an optional rule, off by default. Every rule cites book and page.
- **Nothing changes unasked.** A season or a year proposes; the storyguide
  ticks what happens, and each change is a diary entry that can be undone.

## 2. Architecture: one core, one front-end

```
          gui/  (PySide6)
             |  draw sheets, forms, lists; bind keys, buttons, menus
             v
  core:  sheets/  forms/ + form_spec  actions + commands  grids/tables
             |
         rules/  seasons/  world_turns  catalogs  packs  tribunal_packages
             |
         models/  storage + merge  paths  settings
```

**Pattern: Ports and Adapters (hexagonal).** Everything outside `gui/` is
the core, and the core never imports a UI library. The desktop is the one
adapter, and draws what the core describes: a sheet as rows (`sheets/`), a
form as fields (`form_spec`), a list as cells (`grids`), what can be done
where (`actions`). The seam stays although only one adapter is left (ADR
0036): a later front-end, a web one say, would only draw.
`tests/test_core_boundary.py` enforces the line, and that nothing imports
the libraries of the terminal front-end that has gone. A command's hints
(`cards`, `anchor`, `inspector`) state what a step means and carry only
core values, never a widget, a size or a position;
`tests/test_command_hints.py` holds `commands.py` to it. The core also runs
with no window at all: the headless host (`armarius-host` in a Build) runs
the Remote seats listener (`remote/serve.py`) or the host's chores from a
terminal (`admin.py`), each a process of its own on the same core.

| Package | What lives there |
| --- | --- |
| `models/` | The dataclasses, one module per kind of record, and their load-time migrations |
| `rules/` | The Rules Engine: pure functions for the book's arithmetic, one module per area, each citing its sources |
| `seasons/` | Season plans and advancing the season |
| `sheets/` | What each sheet shows, as facts and rows |
| `forms/` | The forms and commands behind each sheet's buttons and keys |
| `book_packs/`, `packs.py` | The Tribunal and region books as importable packs |
| `tribunal_packages/` | Each Tribunal's customs |
| `help/` | The help, as Markdown pages keyed by widget id |
| `gui/` | The desktop app, its pages, artwork and printing |
| `remote/` | Remote seats: the host's listener and a seat's connection |
| `data/` | The shared catalogs (`*_catalog.json`) and the shipped packs (`packs/`) |
| `tools/` | Catalog and pack builders, the site builder, the probes, the test slicer |

### How a desktop page runs a command

A button never changes the saga itself. It asks the core for a command
(`commands.py`; its steps are listed under Command in section 3) and hands
it to `MainWindow.run` (`gui/window.py`). `run` steps through it with
`commands.drive`, showing each question as a window through
`gui/forms.py`'s `ask_question` (`step_dialog` picks `FieldsDialog`,
`ChooseDialog` or `ConfirmDialog`). Each window is shown with
`MainWindow.ask`, which tests replace to answer without showing anything.
When the steps finish, `run` saves the saga and redraws the page.

- **Where buttons appear.** A New or More action is placed on a page by
  `forms/menu.py`'s `PLACES` (a chapter or section by name); `gui/menus.py`'s
  `Placer` turns each into a button, and the page asks for the buttons of
  a spot with `placer.buttons(spot)`, or with `placer.split(spot)` to put
  the actions marked `own_row` on a row of their own under the section's
  title (`section(own_row=...)`). Section verbs (Add, Edit,
  Delete) come from `actions.SECTION_VERBS` and `section_verbs.ops_of`.
- **Who a button is hidden from.** For a seat that may not change a record
  (`seat.may_change`), `section_verbs.ops_of` already returns its sections'
  ops with no Add, Edit or Delete, so a button drawn from the ops needs no
  check of its own. Every other button that plays or changes the record
  (Next Blow, Battle Event) asks `seat.read_only()` where its page builds
  it, never in a row helper other pages share: a player still reads Cast
  at a Glance or a Chronicle. `tests/test_gui_seat_pages.py` opens each
  kind of page in a player's seat.
- **How a page reaches the window.** A page is built with hooks (for
  the saga page, `gui/pages.py`'s `SagaHooks`: `run`, `open_*`, `placer`);
  the window wires them in its page builders (`MainWindow._saga_page` and
  its neighbours).
- **A window of its own.** A window that runs commands without saving the
  saga (the Host for Players window, `gui/hosting.py`) calls `drive` and
  `ask_question` itself, and is built on `gui/forms.py`'s `FormWindow`
  for Cancel and the error line. Every window builds on
  `gui/style/window_frame.py`'s `Window` for the app's paper and title bar
  (ADR 0033). Lists
  that refill as data changes use `widgets.ledger_table`; the core's
  fixed tables use `widgets.table_view`.

## 3. Design patterns in use

- **Strategy, as a registry: seasonal activities.** `rules/activities.ACTIVITIES`
  maps each activity's key to an `Activity` (who may plan it, its group, its
  book, whether it is lab work); `outcome()` looks the plan's activity up
  and works out what it gives. A new activity is a new entry, not a new
  branch in the season code. In Python a Strategy registry is just a dict
  of records and functions; no class hierarchy is needed.
- **Strategy, again: Tribunal customs.** `tribunal_packages.PACKAGES`
  registers each Tribunal's package (its book, notice period, roster
  columns, extra tabs and forms). A package's data sits under its own key
  in `Tribunal.package_data`, so switching package hides it and switching
  back finds it.
- **Declarative forms.** A form is a list of `form_spec.DialogField`s built
  by a `_*_fields` function; parsing and required-field rules live in
  `form_spec`. The desktop's `FieldsDialog` draws that list, so a form is
  written once and the contract tests drive it by its labels.
- **Command, as a chain of steps.** `commands.py` turns a button into steps
  the user answers: `Form`, `Read` (a page to read and close), `Choose`,
  `Confirm` or `ChooseFile`, or `Act` with nothing to ask. Answering runs
  `apply`, which changes the saga and returns the next step, notes, `Then`
  (keep this and show another step) or `Go` (open another record's page).
  A `Refuse`, as the first step or the next, says why the button can't act
  there and changes nothing. The front-end only runs the steps, saves and
  redraws.
- **Dispatch table: section verbs.** `actions.SECTION_VERBS` says which of
  add / edit / delete each section supports, and `section_verbs.py` says
  what they do: a plain dict of builders keyed by the record's type (a
  Strategy; Python needs no class for it) gives, per record, each sheet
  section's id and its `SectionOps` (the three commands). The desktop's
  Add, Edit and Delete buttons look their section up instead of branching
  on it, so each section offers the same verbs wherever it is drawn. A list
  whose rows count into what its page has chosen (a Tribunal's argument,
  Mystery Cults' cult) is left out of the table: the page builds its ops
  from its form module with the choice (`polemic.argument_ops`). A list a
  filter narrows either hands what it shows to its form module's ops (the
  Spells list, a store) or wraps the table's ops in `gui/editing.py`'s
  `listed_ops` (a Diary); either way Edit and Delete act on the row clicked.
  Edit and Delete rows are the section's own list index, except Virtues and
  Flaws and Boons and Hooks, whose core rows count within a side or kind
  (`section_verbs.table_row`); `section_verbs.refreshed` says what else a
  change redraws.
- **Data-driven content: packs.** A Tribunal or region book is built in
  code once (`book_packs/<book>/`, with the shared `Builder`), written to
  `data/packs/*.amm.json`, and imported like any export. Importing matches
  records by name, so a pack can be imported again without doubling. The
  app has no code per book beyond its builder and its Tribunal package.
- **One effect model (Interpreter over data).** Catalog entries carry their
  effects as data; see section 5.
- **Facade: hosting.** `hosting.HOST` starts and stops the Remote seats
  listener (`remote/serve.py`) as a separate process, from a checkout or
  a Build (`launch.py` names the program, `armarius-host` in a Build), so
  Host for Players never knows how the listener is run.
- **Composite: the widget tree.** Sheets are tabs of collapsible sections
  of lists, each part drawn and focused the same way.

## 4. Data

- **One JSON file per saga**, human-readable, in `paths.data_dir()` (by
  default `Armarius` in the user's app data folder), never in the repo. Records
  are flat lists linked by id (`covenant_id`, `owner_id`, `spell_id`),
  not nested; the dataclasses in `models/` are the field-by-field spec.
- **Migrations run on load**, so old saves, exports and packs keep
  working; a renamed or moved field needs one. A save from a newer version
  keeps the fields this one doesn't know.
- **Saving merges.** A save that finds the file changed since this copy
  read it goes through a three-way merge (`merge.py`), record by record,
  so two copies changing different things both keep them.
- **Backups**: the saga is backed up just before a season is applied.
- **Exports and packs** are small sagas of the same format (`transfer.py`),
  so importing one runs the same migrations.
- **Catalogs** are shared reference data in `data/`, each entry citing its
  `source` book(s). A saga chooses its books in play
  (`Saga.books_in_play`) and may add its own entries and sources
  (`house_rules.py`).

Ownership at a glance:

```
Saga
 ├─ Tribunals ── member covenants, meetings, cases (package customs)
 ├─ Covenants ── laboratories, inhabitants, Boons & Hooks, diary
 ├─ Characters (magus | companion | Mythic Companion | grog)
 │     Virtues & Flaws, Abilities, Arts, spells, familiar, season plans
 ├─ Books (owned by a covenant, laboratory, character, or none)
 ├─ Spells, enchanted devices
 └─ World: neighbours, places, threats, Ahead, the world's turns
```

A Book has one owner, and there is no separate Library record: a
covenant's Library lists its books and those of its laboratories and
characters. Scores are derived from stored xp (`rules/xp.py`).

## 5. Effects: one modifier model (decided, don't re-open)

Every catalog that can change a number (character Virtues & Flaws,
laboratory Virtues & Flaws, covenant Boons & Hooks, user-made entries)
carries its effects as `Modifier`s: `applies_to`, `amount` or
`multiplier`, and optionally `target` and `activity`. `totals.py` is the
registry they are checked against at load, so a mistyped type fails
loudly. `rules.effects.collect()` gathers every modifier of a type from
every record involved (a magus, their laboratory, their covenant), each
attached instance counting once. Flat amounts add to the base first, then
multipliers multiply the sum; rounding is the owning rule's call.

Nothing looks an entry up by name to decide what it does. Rejected:
per-purpose flags with the rule in code, one-off key-to-number maps, and
per-entry code hooks, since each keeps effects out of the data. Catalogs
gain effects as the totals that need them are built.

## 6. Seasons and the year

- A character's season is a `SeasonPlan` the user locks in: magi on their
  laboratory's Planning tab, others on their sheet or the covenant's
  Seasons tab. Grogs get a yearly update instead.
- **Advancing works out every outcome from the saga as it stood, then
  applies them all**, so no result changes another that same season.
  Outcomes go to the Diaries; the year's aging comes with Winter.
- **The world turns** (`world_turns.py`): in Winter the app proposes what
  the year brought beyond the covenants (places, threats, fairs, loans,
  neighbours); only what the storyguide ticks is applied, as one entry
  that can be deleted to undo it.

## 7. Creation

A new covenant, laboratory or character starts **In Creation**; its
Creation Worksheet walks the book's steps with their budgets and checks,
and its buttons open the sheet's own forms, so it edits the real record.
Moving it **In Play** puts the values on its sheet. A book's "must" warns
(a saga setting makes it block); a "should" is only advice.

## 8. UI conventions

The standing decisions.

**No generative-AI art.** Every image, icon, symbol, texture or font the
app ships or draws is drawn in code or taken from a
source under a free licence, with its licence beside it and a credit in
NOTICE.md. Never art from an image generator, nor its mockups.

**Decided in the core** (so a page can't drift from the rest)

- **The same verbs in the same places.** Each section's Add / Edit /
  Delete come from `actions.SECTION_VERBS` and `section_verbs`, and the
  More and New menus from the More registry's `available`
  (`forms/more/registry.py`); Delete always confirms,
  and Edit and Delete act on the chosen row.
- **The same forms.** Every add/edit form is `form_spec` fields, drawn by
  the desktop's `FieldsDialog`.
- **In Creation / In Play** and the Creation Worksheet behave the same:
  the mode changes only when asked, and the worksheet's buttons open the
  record's own forms.
- **Colour comes only from the theme**: `$text-error` for problems and
  penalties, `$text-success` for met targets and bonuses, `$text-warning`,
  `$text-muted`. The palettes are `style/palettes.py`'s, and
  `gui/markup_html.py` reads the same names; named and hex colours appear
  only in the theme modules (`tests/test_theme_colours.py`).
- **User text** goes through `markup.py` for escaping and emphasis.
- **Name it, don't place it.** The text the app shows (labels, hints,
  tooltips, empty states, a chapter's lines, and the Help pages) never says
  where something else is on the screen: not "at the top of the window",
  "on the left" or "below". It names the control or chapter in the
  screen's own words ("**Advance Season** plays the season out").
  Layouts move and a wrong place sends the reader hunting; a name stays
  true. Text found saying where something is, rightly or wrongly, is a
  bug, and its fix takes the place out (#482). Such text is corrected
  as it is found, not in a sweep.
- **Help** is Markdown in `help/`, a topic per tab, section and process
  dialog, opened on what has focus with `?` or F1. It has no front-end
  markers; `tests/test_help.py` fails on a missing topic.
- **Global keys** (`hotkeys.py`): `?`/F1 Help, Esc cancels or goes back,
  `q` quits, `Ctrl+F` Find, `c` My sheet; a typed key never acts while a
  field is being filled in.

**Colour vision** (every new screen)

About 1 man in 12 and 1 woman in 200 sees colour differently, its
maintainer among them. Design for them from the first sketch, not as a
fix afterwards.

- **Never signal by colour alone.** Every state, outcome or kind of thing
  that a colour marks has a second cue that needs no colour: a shape, a
  fill, an icon, a word, a pattern, a position or a weight. Colour may
  repeat the cue, never carry it alone. Take most care with red against
  green, and with gold against amber or orange: the pairs most often seen
  as one.
- **Contrast**, measured against the theme's own page, to the targets of
  WCAG 2.2 level AA: text at least 4.5:1 (1.4.3 Contrast (Minimum));
  large text, and the marks that carry meaning (icons, dice, rules that
  divide, focus rings) at least 3:1 (1.4.11 Non-text Contrast); and no
  information by colour alone (1.4.1 Use of Color). Every theme meets
  them, the dark House themes included: a mark drawn in a mid-tone accent
  that passes on Scriptorum's paper can fail on a dark House's.
- **How we check.** A test measures the contrast a new screen relies on
  in every theme (the Chronicle pane's, in
  `tests/test_gui_chronicle_pane.py`, holds the ink to 4.5:1 against the
  paper of each theme, and is the pattern to follow). A test shows that
  each state a colour marks is also told apart without it (by a widget's
  shape or text, not its pen). And a new screen's screenshots are looked
  at once in grayscale, or through a colour-vision simulator, before it
  ships.
- **The worked example: the Chronicle's d10.** A die is drawn in the
  theme's ink, not its gold. A zero (the botch check, or a botch die) is
  a solid die with its number knocked out in the paper's colour, and the
  outcome line says "botch" in words. A 1 that exploded has a second rim
  inside its face, and the chain is written beside it (×2, ×4) and once
  more in the outcome ("die 5 ×4 = 20"). The warning colour on a zero is
  a third cue, never the only one.
- **What this covers.** This is the rule new work follows, and the
  checks above hold it for the screens that have them. The older screens
  have been audited against it: for colour alone, the pages, tabs and
  dialogs a sample saga opens, in Scriptorum; for contrast, every page and
  a dozen busy tabs and dialogs, in every theme, light and dark. States
  the sample saga doesn't reach and printed copies were not audited, so
  the app doesn't claim WCAG conformance as a whole; a screen found to
  break the rule is a bug.

**The desktop** (PySide6)

- **One page at a time**, like a book: a trail across the top back to the
  pages above, a rail of chapters on a record's page, and an inspector
  for the chosen row.
- **One type scale and one spacing scale** (`gui/style/tokens.py`): six
  type roles, each one size in one face (page title 24 pt, heading 14,
  label 12, value 12.5, data 10, hint 11), EB Garamond for all but data
  (a table's figures, typed field text), which is the UI face;
  spacing in steps of 4, 8, 12, 18 and 24 px. A raw size, spacing or
  margin in `gui/` fails `tests/test_type_tokens.py`, whose list of the
  old ones only shrinks.
- **Choosing in a form.** Dropdowns and picker fields draw the current
  value on a dotted line with a bookmark. Both use `InkedChoices` and
  share the same sizing and type rules in the style sheet. An optional
  picker field has Clear beside it.
- **Buttons, not letters**: a section's Add / Edit / Delete are buttons
  (Edit and Delete greyed until a row is clicked), New and More are
  buttons and New cards where `menu_forms` places them, and a step opens
  in place of the section it belongs to.
- **Drawn, not printed**: laid paper, gilding and ornaments painted in
  code.
- **Motion and sound are few and short**: movements of 150 to 250 ms
  that never block a click, following Reduce motion; sounds only for
  moments that mean something, off in tests and probes
  (`ARMARIUS_MOTION`, `ARMARIUS_SOUNDS`).
- **Printing** adapts the page already drawn, so the PDF says what the
  screen does.

## 9. History and open questions

What shipped in each release is in [CHANGELOG.md](CHANGELOG.md).

Open question (not blocking): a history of ownership changes, such as who
owned this laboratory in 1215.
