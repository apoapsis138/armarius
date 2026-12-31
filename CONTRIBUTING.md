# Working on Armarius

The rules for changing Armarius 6 on the `summer` branch.
[DESIGN.md](DESIGN.md) has the architecture, and [docs/adr/](docs/adr/) why
each lasting choice was made (skip an ADR marked `Status: Superseded`).
`main` keeps the 5.x rules until the cutover (ADR 0050).

Most rules here are a check: the check is named, its failure message says
what to do, and this page says only why it is there. The few rules no check
can hold yet are listed at the end with what will hold them.

## Checks

- **While working:** `uv run python tools/story_check.py` runs `pytest`
  in parallel on 8 workers (`-n 8 --dist worksteal`), import sorting,
  `ruff format`, `ruff check` and `pyright` in one call.
- **Before handing a change over:** `uv run python tools/story_check.py
  --full` runs the same checks on a clean commit and records HEAD and
  pytest's summary line in `.git/story-check-passed/`. A single test runs on
  its own with `uv run python -m pytest -p no:xdist tests/<file>.py::<test>`.
- **pyright reports 0 errors in strict mode**, for every module in
  `armarius/` and `tools/` but the unported ones on `pyproject.toml`'s
  `exclude` list. `tests/test_import_contracts.py` refuses a rule turned
  down or a module left out.
- **ruff checks every tracked Python file**, by the `include` patterns in
  `pyproject.toml` (the same test).
- **Every test can fail, and none is skipped** outside `ALLOWED_SKIPS`
  (`tests/test_tests_can_fail.py`).
- **Tests drive public seams.** No test imports a `_private` name from the
  app (`tests/test_test_hygiene.py`). A check that scans every module is one
  test whose message names each offender, not a case per file.
- **Guard tests reuse `tests/ast_kit.py`
(`parsed` shares one tree of each file, so never change it).** New AST and tracked-file scans use
  `tracked_files`, `tracked_python_files`, `module_name`,
  `resolve_import_from`, and `walk_scopes` / `Scope` from `tests/ast_kit.py`
  instead of hand-rolling `git ls-files` or alias maps (`tests/test_ast_kit.py`).
- **A function body or module constant is written once.** Keep one definition
  and import it (`tests/test_duplicate_guard.py`). `tests/duplicates.json`
  stays empty: the guard takes no copy, listed or not, but one it names in
  `KEPT` with its reason. It can't trace a copied
  block inside a larger function, bodies that reach different modules, or a
  value spelled another way.
- **Tests are isolated**: each gets a temporary saga folder and settings,
  and `tests/conftest.py` closes every window a test leaves open, so
  parallel runs are safe.
- **A new test uses the shared helpers.** `tests/conftest.py` has the saga
  and writer setup (`new_saga`, `writer_on`, and the `path` and `writer`
  fixtures), `assert_refused_unchanged` for asserting a Command refusal left
  the saga (and any die source) untouched, `made_up_pack` for unprefixed test
  catalogs, and `write_content_pack` for Content pack folders (`pack.json`
  and prefixed entry files). A creation test
  also uses `tests/creation_kit.py`, with `send` to ask a Command of its
  character. The actor, saved version or budget a test is about stays written
  in the test.
  A new `SingleWriter(` call or bare `Refused` assertion outside
  `tests/conftest.py` fails the suite (`tests/test_test_hygiene.py`).
- **Tests do not add `time.sleep` or `asyncio.sleep` calls.** Wait on
  `threading.Event`, `asyncio.Event`, or an injected clock/wait callable
  (such as `SeatClient(..., wait=...)`) instead; new sleep calls fail the
  suite (`tests/test_test_hygiene.py`).
- **A test file is at most 1,000 lines.** Split a longer one by what it
  tests, with the shared set-up in a kit module, as `tests/creation_kit.py`
  and `tests/rules_kit.py` are.
- **A listed debt only goes down.** `tests/test_test_hygiene.py` lists the
  hand-built writers, the bare `Refused` assertions, the remaining sleep
  calls and the long test files left. Remove some and the suite fails until
  you lower or remove the entry its message names.
- **No blanket `# noqa: F401` on multi-name imports.** Put `# noqa: F401` on
  one fixture import per line or export via `__all__`
  (`tests/test_test_hygiene.py`).
- **The suite has a time budget.** CI splits the test files into four
  shards (`--shard=K/N`, `tests/conftest.py`), stops a shard's test step at
  the limit set in `.github/workflows/checks.yml` and fails. Make the suite
  faster before raising it.

## Structure

- **The boundaries are import contracts** (`tests/test_import_contracts.py`):
  the core imports no Qt and no `gui/` module, `aiohttp` only in `remote/`,
  `sqlite3` only in the store, the frozen 5.x reader is imported by the
  converter alone, and seat-authentication readers, raw store reader openers
  and credential types are imported only by `store/`, `commands/` and
  `remote/`. Logic a screen needs that isn't drawing belongs in the
  core, so the desktop only draws.
- **One module opens a write connection** to a saga, the store's writer;
  every other connection is read-only (the same test).
- **A new package is listed in DESIGN.md's package table**
  (`tests/test_docs.py`).
- **Threat-model test citations resolve** (`tests/test_docs.py`): every
  `tests/<file>.py::<test>` citation in `docs/threat-model-*.md` resolves
  to a real test, and every built control row names at least one.
- **A ported desktop file leaves the quarantine.** `gui/` is on
  `pyproject.toml`'s pyright `exclude` list until it is rewired; a file
  that comes off it is strictly type-checked
  (`tests/test_import_contracts.py`).
- **A port card updates the Screen Registry.** `tests/screen_registry.json`
  lists every 5.x page, tab and dialog, and `tests/screen_parts.json` every
  part of one (section, button, pop-up part, Inspector gap), each as on
  screen, waiting for a moment, or left for later with the reason. A card
  that puts one on screen marks it `on_screen`, and a part also names the
  `test` that sees it. One it leaves off stays waiting with its moment. One
  that only a supplement brings is marked `left`. Then it lowers that
  moment's number in `tests/test_screen_registry.py`. Never delete an entry.
  `uv run python tools/screen_registry.py` prints the count for each moment.
  A waiting screen or part of the current moment also names the `card` that
  owns it.
- **The desktop's budgets only go down** (`tests/test_ui_budgets.py`
  and `tests/ui_budgets.json`): `paintEvent` and `setStyleSheet` counts,
  files over 500 lines, and no unbounded cache returning a `QPixmap` or
  `QImage`. Never raise one. When a port leaves fewer, the suite fails until
  you lower or remove the entry and the pinned total its message names. A
  long file may be shorter than its entry until it is back within 500 lines.
- **Ported desktop labels and tooltips render plain text by default**
  (`tests/test_gui_plain_text.py`): ported `armarius/gui/` code creates
  labels through `plain_label` / `rich_label` (or subclasses `PlainLabel` /
  `RichLabel`) and sets tooltips through `set_plain_tooltip` in
  `armarius/gui/plain_text.py`, never raw `QLabel(` or `.setToolTip(`.

## Code rules

- **An import inside a function says why** in a `# start-up:` or
  `# cycle:` comment above it (`tests/test_function_imports.py`). A cycle
  is better fixed by moving the shared code down, or passing it in.
- **A function stays within its limits** of lines, branches and
  parameters (`tests/test_sprawl.py`).
- **A catalog module is at most 700 lines, and a shape in it 12 fields**
  (`tests/test_catalog_shape_gates.py`). An entry may have more fields. Any
  other shape past 12 is several in one: give each kind a class and join
  them by `ByKind`, as `Asked` and `Fact` do.
- **Comments state the rule, not who decided it or when.** Story and
  feature numbers and tracker ids stay out of the code, the workflows and
  changelog fragments, and no tracked file holds an invisible character
  (`tests/test_source_hygiene.py`).
- **Help, labels, hints and Inspector text name the control or section, never
  where it sits on screen** (`tests/test_help_placement.py`, DESIGN.md §8).
  The test reads the help pages, `port/` and the ported `gui/`.
- **Data coming in is checked at the boundary**, a network message, an
  imported saga or a pack, and refused whole with the field named; inside
  the core, records and Commands are frozen dataclasses. A Content pack
  folder holds one root `pack.json` (`name`, a plain id up to 64 characters,
  and `format_version`, a whole number starting at 1; newer versions are
  refused with a message to update) plus lowercase `.json` entry files whose
  entry ids all carry `<pack>:` as prefix (`read_pack`; threat model in
  `docs/threat-model-content-packs.md`). Shipped catalogs (`data/de/`) stay
  unprefixed (`load_catalog`).
- **Numeric checks reject `bool`.** Use `is_whole_number`, `check_int`, or
  `type(x) is int` rather than bare `isinstance(..., int)`
  (`tests/test_bool_as_int_guard.py`).
- **Closed sets stay strictly typed and single-sourced.** Declare closed
  vocabularies as `Literal` or `StrEnum`, derive tuples and error lists with
  `get_args` (for plain `Literal`), `closed_words`, `ordered`, or
  `choices_text`, and type tables keyed by their words with the alias
  (`tests/test_closed_sets_guard.py`).
- **Ability keys and non-blank text use frozen Value Objects.** Use
  `AbilityKey` and `NonBlankText` (`armarius/records.py`,
  `tests/test_value_objects.py`) for Ability `(id, detail)` identity, details,
  languages, specialties, and trait/reputation names so whitespace trimming,
  non-blank checks and canonical case-folded equality live in one place while
  display casing is preserved and saved/wire fields stay plain strings.
  `Citation.book` uses `NonBlankText` for trimming and non-blank validation
  with title and Saga source lookup in `Catalog.book_codes` / `BOOK_CODES`.
- **Every record and catalog field classifies entry-id references vs plain data.**
  Classify every field on `Kept` records and `Authored` catalog models in
  `FIELD_ROLES` (`armarius/catalog/field_roles.py`,
  `tests/test_field_classification.py`) as `"entry_id"` (wired into holder or
  dependency extraction), `"nested"`, or `"plain"` (never walked as an entry
  id).
- **A port question reads one snapshot of the saga**
  (`tests/test_single_snapshot.py`). A public function or method in
  `armarius/port/`, or of `SagaReads`, that reads the saga more than once
  does it inside one `with saga.snapshot():`, so a commit between two reads
  can't give a page from two sagas. A class in the port is handed the saga by
  each call and never keeps it in a field.
- **Catch only the error you expect, never `AttributeError` or `TypeError`**
  (`tests/test_error_handling.py`): a mistake in the code raises those too.
- **`assert` only that a value the code made isn't None**
  (`tests/test_error_handling.py`). Data that came in is refused with an
  error that says what is wrong. The test lists each exception with its
  reason, and says what it can't trace. These three checks leave out modules
  not yet ported.
- **A saved field is never renamed or dropped without a converter entry.**
- **No generative-AI art.** Every image, icon, symbol, texture or font is
  drawn in code or taken from a source under a free licence, with its
  licence file beside it and a credit in [NOTICE.md](NOTICE.md).
  `tests/test_notice.py` checks that each is credited there, and that each
  font's licence and each `LICENSE.txt` it points to is there.

## Rules and the books

A rule is built from the books: the *Ars Magica Definitive Edition* first,
then the supplements that extend it, the Definitive Edition winning
wherever they disagree, and the official errata over both. A supplement's
rule counts only while its book is in play for the saga, and goes further
than the Definitive Edition only where the Definitive Edition touched the
subject without settling it (ADR 0053). Every book the app draws on is
released under CC BY-SA 4.0 (see [NOTICE.md](NOTICE.md)), so a catalog may
hold a book's full text. Catalogs hold only what the books print: never
invent a list or a figure to fill a gap.

**Every rule follows the recipe** (ADR 0053):

1. Its numbers are data that cite book and printed page.
2. The roll engine throws its dice, from the saga's injected die source.
3. Flat amounts add to the base first, then multipliers multiply the sum
   (ADR 0002), each rounded in its turn, in the one order that
   `Breakdown.worked` holds.
4. A change the rule works out is made by one rules function.
5. Its tests take their expected values from the book, citing the page.
6. A Virtue's effect is a Modifier or declared field on its catalog entry,
   never a check of its id.

## Branches

- **Two long-lived branches until 6.0.0** (ADR 0050): `summer` for
  Armarius 6 and `main` for 5.x. Branch from an up-to-date `summer`, keep
  the branch to one change, and open a pull request into `summer`. Neither
  is committed to directly, and neither is merged into the other before the
  cutover.
- **The Checks workflow** (`.github/workflows/checks.yml`) runs on Windows
  and Linux for every pull request to either branch: formatting, lint,
  pyright, and the tests, in four shards on each system, each in parallel on
  every core of its runner (`pytest -n auto --dist worksteal`), so no test
  may depend on running alone or in order. Its last job, `checks`, is the one
  status branch protection requires from this workflow.
- **Merging and releases are the maintainer's.** Never push to `main` or
  `summer`, force-push, push a tag or delete a remote branch.
- Dependabot (`.github/dependabot.yml`) opens the week's dependency updates
  each Monday; the tests judge them like any change.

## Writing a pull request

Every description fills in `.github/pull_request_template.md`: Summary,
Evidence and Merge Danger, then the Armarius block. `tools/check_pr_body.py`
checks it in CI and on every edit (the `pr-description` workflow), and its
message says what to fix. Run it first:
`uv run python tools/check_pr_body.py body.md`.

- **Evidence** is a before and an after, and how each was seen: a test, a
  probe's screen text, a screenshot.
- **Merge Danger** says whether a revert undoes the change (two-way) or
  not (one-way: a saved format or an id changed), and what it touches:
  which saves, screens, catalogs or seats. Never just None or n/a.
- The description is about the change, not who made it or how.

## Changelog and versioning

**A change a user would notice adds a fragment** to `changelog.d/`;
`changelog.d/README.md` has the naming and writing rules. Never edit
CHANGELOG.md's versions by hand.

**The version** is `MAJOR.MINOR.PATCH`, set only in `pyproject.toml`
(`tests/test_version.py`), and goes up once per release by its largest
change. **Editions and features are named by the maintainer.**

## A release

Releases come from `main` alone until the cutover: `tools/release.py`
refuses anywhere but an up-to-date `origin/main`, so `summer` has none of
its own. 6.0.0 is the merge of `summer` into `main` (ADR 0050).

## Seeing the screen

`uv run python -m tools.ui_tweaker` opens the app on a throwaway copy of the
test saga with a panel beside it: switch theme, Light or Dark, window size and
Storyguide or player, then click anything to read what it is. Give it another
type size, spacing, colour or words, for it alone or for all built alike, or
move it, hide it or change its columns. Add a box beside it to stand for
something not built yet, and compare with Undo, Reset and Show original.
Its Shared tab changes a type size, spacing step or dialog width everywhere at
once, and says which files use it.
Copy changes puts the changes on the clipboard as a list to build from, and Save
pictures writes that list and a before and an after `.webp` picture to a folder
you choose. Changes last until it closes.

Passing tests don't prove a layout is right. The offscreen probe kit and
the Place-by-Place screenshots come back with the desktop's port, and with
them screenshot parity: a ported page looks as it does in 5.x, and a page
whose look changes on purpose is agreed from a preview first.

## Rules with no check yet

Each holds by review until the check named beside it lands.

| Rule | What will hold it |
| --- | --- |
| User data lives in the data folder, asked for each time, and tests never touch it | A fixture and an import-time lint, with the store |
| A behaviour change updates its help in the same change | A pull request check, once help is ported |
| A user-visible change brings a changelog fragment | A pull request check over the diff |
| A rule family's tests notice a wrong rule | Mutation runs per family, with the first rule family |
| A UI change is looked at on screen | The offscreen Place walk as a CI job, with the port |
| Guard performance with counts, not timings, and read a file once per flow | Read and redraw counts per flow, as each flow is built |
| A saved field is never renamed or dropped without a converter entry | The 5.x landing check, when the converter is built |
| Every rule follows steps 2 to 5 of the recipe (ADR 0053); `tests/test_catalog_gate.py` holds 1 and 6 | A rule gate, with the first rule family |
