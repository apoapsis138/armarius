# Working on Armarius

The rules for changing Armarius 6 on the `summer` branch.
[DESIGN.md](DESIGN.md) has the architecture, and [docs/adr/](docs/adr/) why
each lasting choice was made (skip an ADR marked `Status: Superseded`).
`main` keeps the 5.x rules until the cutover (ADR 0050).

Most rules here are a check: the check is named, its failure message says
what to do, and this page says only why it is there. The few rules no check
can hold yet are listed at the end with what will hold them.

## Checks

- **While working:** `uv run python tools/story_check.py` runs the tests
  for what changed, import sorting, `ruff format`, `ruff check` and
  `pyright` in one call. `tools/slice_tests.py --dry-run` lists the tests
  it picks: every fast test plus the screen tests matching the files
  changed (`tools/tiers.py` says which are screen tests).
- **Before handing a change over:** `uv run python tools/story_check.py
  --full` runs the whole suite. A failure is run once more alone
  (`tools/rerun_once.py`): one that fails again is real, and one that
  passes alone is flaky, which **fails the check too**. A flaky test is a
  bug in its waits; the day one shows up it gets a fix of its own.
- **Runs share the cores** (`tools/runner_turns.py`): a slice uses 4
  workers, the full suite 12, at most two full runs go at once, and a bare
  `-n auto` is refused outside CI. A single test runs on its own with
  `uv run python -m pytest -p no:xdist tests/<file>.py::<test>`.
- **pyright reports 0 errors**, every parameter annotated. A core package
  joins the `strict` list in `pyproject.toml` when it is built, and
  `tests/test_import_contracts.py` refuses a core module left out of it.
- **Every test can fail, and none is skipped** outside `ALLOWED_SKIPS`
  (`tests/test_tests_can_fail.py`).
- **Tests drive public seams.** No test imports a `_private` name from the
  app, and the suite keeps to its time budget
  (`tests/test_test_hygiene.py`). A check that scans every module is one
  test whose message names each offender, not a case per file.
- **Tests are isolated**: each gets a temporary saga folder and settings,
  and `tests/conftest.py` closes every window a test leaves open, so
  parallel runs are safe.

## Structure

- **The boundaries are import contracts** (`tests/test_import_contracts.py`):
  the core imports no Qt and no `gui/` module, `aiohttp` only in `remote/`,
  `sqlite3` only in the store, and the frozen 5.x reader is imported by the
  converter alone. Logic a screen needs that isn't drawing belongs in the
  core, so the desktop only draws.
- **One module opens a write connection** to a saga, the store's writer;
  every other connection is read-only (the same test).
- **A new package is listed in DESIGN.md's package table**
  (`tests/test_docs.py`).
- **A ported desktop file leaves the quarantine.** `gui/` is on
  `pyproject.toml`'s pyright `exclude` list until it is rewired; a file
  that comes off it is strictly type-checked
  (`tests/test_import_contracts.py`) and held to the rule recipe
  (`tests/test_recipe_guard.py`).
- **The desktop's budgets only shrink** (`tests/test_ui_budgets.py` and
  `tests/ui_budgets.json`): `paintEvent` and `setStyleSheet` counts, files
  over 500 lines, and no unbounded cache returning a `QPixmap` or `QImage`.
  Lower a number in the change that earns it; never raise one.

## Code rules

- **An import inside a function says why** in a `# start-up:` or
  `# cycle:` comment above it (`tests/test_function_imports.py`). A cycle
  is better fixed by moving the shared code down, or passing it in.
- **A function stays within its limits** of lines, branches and
  parameters (`tests/test_sprawl.py`).
- **Comments state the rule, not who decided it or when.** Story and
  feature numbers and tracker ids stay out of the code, the workflows and
  changelog fragments, and no tracked file holds an invisible character
  (`tests/test_source_hygiene.py`).
- **Data coming in is checked at the boundary**, a network message, an
  imported saga or a pack, and refused whole with the field named; inside
  the core, records and Commands are frozen dataclasses.
- **A saved field is never renamed or dropped without a converter entry**:
  `tests/test_v5_landing.py` holds every 5.x field to a home.
- **No generative-AI art.** Every image, icon, symbol, texture or font is
  drawn in code or taken from a source under a free licence, with its
  licence file beside it and a credit in [NOTICE.md](NOTICE.md).

## Rules and the books

A rule is built from the books: the *Ars Magica Definitive Edition* first,
then the supplements that extend it, the Definitive Edition winning
wherever they disagree, and the official errata over both. A supplement's
rule counts only while its book is in play for the saga, and goes further
than the Definitive Edition only where the Definitive Edition touched the
subject without settling it (ADR 0046). Every book the app draws on is
released under CC BY-SA 4.0 (see [NOTICE.md](NOTICE.md)), so a catalog may
hold a book's full text. Catalogs hold only what the books print: never
invent a list or a figure to fill a gap.

**Every rule follows the recipe** (ADR 0045), and
`tests/test_recipe_guard.py` refuses a roll, hand-made total, record write
or Virtue id check that goes round it, saying what to use instead:

1. Its numbers are data that cite book and printed page.
2. The roll engine throws its dice, from the saga's injected die source.
3. Steps on the whole sum run after it, in the order its roll kind names.
4. A record changes through one rules function per kind of change.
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
  and Linux for every pull request to either branch: formatting, lint and
  pyright, then the suite in four shards per system balanced by
  `tools/test_durations.json` (`tools/shards.py`'s docstring says how to
  measure it again). Its last job, `checks`, is the one status branch
  protection requires. A pull request that changes only docs runs the fast
  tier in place of the shards.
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

Passing tests don't prove a layout is right. The offscreen probe kit and
the Place-by-Place screenshots come back with the desktop's port, and with
them screenshot parity: a ported page looks as it does in 5.x, and a page
whose look changes on purpose is agreed from a preview first.

## Rules with no check yet

Each holds by review until the check named beside it lands.

| Rule | What will hold it |
| --- | --- |
| Catch only the error you expect, never `AttributeError` or `TypeError` | The broad-catch scan, with the first core package |
| `assert` only for values the code made itself | A lint over `assert` on parsed data, with the store |
| User data lives in the data folder, asked for each time, and tests never touch it | A fixture and an import-time lint, with the store |
| A behaviour change updates its help in the same change | A pull request check, once help is ported |
| A user-visible change brings a changelog fragment | A pull request check over the diff |
| Text never says where something is on the screen | A banned-phrase scan of labels and help, as `tests/test_neutral_pronouns.py` does for pronouns, once help is ported |
| Every asset is credited in NOTICE.md | A scan of `ars_magica_manager/assets/` against NOTICE.md |
| A rule family's tests notice a wrong rule | Mutation runs per family, with the first rule family |
| A UI change is looked at on screen | The offscreen Place walk as a CI job, with the port |
| Guard performance with counts, not timings, and read a file once per flow | Read and redraw counts per flow, as each flow is built |
