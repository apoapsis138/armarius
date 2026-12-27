# Working on Armarius

The working rules for changing the code. [DESIGN.md](DESIGN.md) has the
architecture and the lasting decisions, and [docs/adr/](docs/adr/) why each
was made. Before building a desktop button or window, read DESIGN.md's "How
a desktop page runs a command".

## Checks

Tests run in two tiers.

- **While working:** `uv run python tools/story_check.py` runs the tests
  for what you changed, import sorting, `ruff format`, `ruff check` and
  `pyright` in one call. `tools/slice_tests.py --dry-run` lists which tests
  it picks: the fast tier (every test file that isn't a screen test) plus
  the screen tests matching the files changed since the last commit.
- **Runs share the computer's cores:** other test runs may be going
  at once, and runs that together ask for far more workers than
  there are cores stop at their time limit and flake. So each run takes a
  fixed share (`tools/runner_turns.py`): a slice uses `-n 4` and starts
  at once; the full suite uses `-n 12` (half the cores on a smaller
  machine), and at most two full runs go at once: a third waits
  (story_check says whose runs it is waiting for). The lint and type
  checks don't wait, and neither does a single test run on its own
  (`uv run python -m pytest -p no:xdist tests/<file>.py::<test>`). A bare
  `-n auto` is refused outside CI.
- **Before handing a change over:** `uv run python tools/story_check.py
  --full` runs the whole suite in parallel (`python -m pytest -q -n 12
  --dist worksteal`), printing how far it has got every 30 seconds
  (`tests  1200/8700 done, 1 m 30 s`). Both modes rerun each failure
  once alone, by its exact test id. One that fails again is real; one
  that passes alone is flaky, and **a flaky test fails the check too**:
  fix its waits. Flaky ones are named and added to
  `.pytest_cache/flaky_tests.txt`, the list still to fix.
- **pyright must report 0 errors.** It checks `ars_magica_manager/`,
  `tools/` and `main.py` in basic mode. Every parameter is annotated
  (`self`/`cls` aside); `reportMissingParameterType` is on.
- Then boot the app (`uv run python gui.py`), and
  for a UI change look at what it really draws (see "Seeing the screen").

**Every flake becomes a story the same day.** A flaky test is a bug in its
waits, not bad luck: the day one shows up, locally or in CI, it gets a
story of its own to find the cause and fix it. In CI
(`tools/ci_tests.py`) a failed test is run once more alone, sharing
story_check's rerun (`tools/rerun_once.py`): one that passes then keeps
the job green but is flagged as a "Flaky test" warning on the pull request
and in the job's summary, and one that fails again, or a collection or
setup error, fails the job.

Tests are isolated per test (a temporary saga folder and settings path, and
conftest closes every Qt window a test leaves open and starts each test with
no focus ring and with nothing the pages remember by saga, `support.py`'s
`PAGE_MEMORY`, so a new such memory goes there), so parallel runs are
safe. Screen tests (they build Qt widgets; `tools/tiers.py` says which)
are marked `ui`, so `-m "not ui"` runs the fast tier alone. When a new
source file's name doesn't say which screen tests check it, add it to
`tools/slice_tests.py`'s `AREA_TESTS`.

Most of the suite's time is the screen tests building pages and dialogs;
the rules and data tests take seconds. Keep a screen test to what it
checks, and test a rule or a form's checks in the core where it can be. A
check that scans every module or file is one test whose message names
each offender, not a parametrized case per file.

**Every test can fail, and none is skipped.** `tests/test_tests_can_fail.py`
fails on a test with nothing in it, or in a helper it calls, that can
fail, and on any skip or xfail not in its `ALLOWED_SKIPS`, which holds
only skips by test for a platform the test can't run on, each with its
reason. A test that checks only that something doesn't raise says what
it expects with an assert. Import Qt plainly: if it can't be loaded,
conftest stops the run saying so.

## Structure

**The core never imports a UI library.** Only the front-end package may:
`gui/` (PySide6, from the `gui` dependency group). Everything else in
`ars_magica_manager/` is the core it draws. `tests/test_core_boundary.py`
fails if a core module imports a UI library or the front-end, even inside
a function, or if anything imports Textual or Rich, the libraries of the
terminal front-end that has gone. Logic a screen needs that isn't about
drawing belongs in the core (as with `form_spec.py` and `actions.py`), so
that a later front-end would only draw (docs/adr/0036). A new core module
goes in `LAYERS` in `tests/test_core_boundary.py`, in the lowest layer
whose modules are all it imports; the test fails, naming the layers, on
any top-level module no layer names, and on a name whose module has gone.

**The look lives in the app.** The palettes and bundled fonts are in
`style/`, with no UI library; the desktop's ornaments, paper, gilding,
window frame and page pieces are `gui/style/`. A widget that knows
Armarius's records stays in `gui/` proper.

**Forms and lists.** A new form is a `commands.Form` built in the core
`forms/` package (one module per kind of record or process), its fields
`form_spec.DialogField`s. A list's Add, Edit and Delete are a
`commands.SectionOps` registered in `section_verbs.py`. The desktop draws
them; a desktop test answers their dialogs with `tests/gui_steps.py`.

**Help.** A new sheet tab or section needs a help topic (its widget id) in
`ars_magica_manager/help/*.md`, and a new process dialog a `help_id` and a
page; `tests/test_help.py` fails otherwise. A topic's `<!-- help: id -->`
goes on the line straight after its `#`, `##` or `###` heading and nowhere
else. Help has no front-end markers: the parser refuses them.
`help_text.py`'s docstring has the rules. A change to how something works
updates its help in the same change.

**Verbs and More actions.** A new section gets its Add, Edit and Delete
buttons from its entry in `actions.SECTION_VERBS` plus its handlers in
its record's builder in `section_verbs.py` (`tests/test_section_verbs.py`
checks the two agree);
Delete always confirms. A new rare action is one `MoreAction` entry in its
area's module of `forms/more/` (its label, where it shows, when it's
offered, its first step and what it changes) plus its id in
`registry.ORDER`. An action that belongs on a row of its own under the
section's verbs says `own_row=True`, and that section's page draws it
with `Placer.split`; `tests/test_more_registry.py` and
`tests/test_menu_items.py` hold the registry together.

**The Index Locorum.** `index_locorum.py` lists every Place in the app
by its Trail. A new section, tab, page, process dialog or More action is
listed there with its help topic in the same change;
`tests/test_index_locorum.py` fails otherwise and says what to add.
`uv run python tools/places_by_feature.py` prints the Places under each
Feature.

## Code rules

**No import inside a function to get round a cycle.** Move the shared code
down into the lower module, or pass it in as an argument. An import inside
a function is kept only to speed up start-up, with a comment saying so.

**Catch only the error you expect.** Name the narrowest exception the code
can really raise for a known reason (`OSError` reading a file, `ValueError`
parsing, `LookupError` for a record that's gone). Never catch
`AttributeError` or `TypeError` to mean "the data changed".
`tests/test_broad_catches.py` fails on either. Use `assert` only for values
the code made itself. Data coming in (a file, a pack, another computer)
goes through `shapes.py`, which refuses the wrong shape with a ValueError
naming the field: build a saga with `storage.saga_from_data`, a plain
record file with `shapes.build`, and a loosely typed number with
`shapes.whole` / `shapes.real`.

**A saved dict gets a type.** A record kept as a dict
(`Neighbour.details[...]`, a Tribunal meeting, a world-turn change) gets a
`TypedDict` describing its keys, so pyright checks them; the file format
doesn't change. Values are converted and checked once, when a saga is
loaded or a pack imported, with a message naming the record, not with
`int(entry.get("k") or 0)` where a sheet reads them: a bad value there
crashes a tab instead of being reported. A Tribunal package names its
records' types (`data_type`, `meeting_type`) and the load checks them.
`tests/test_saved_reads_guard.py` counts the old reads in each file
against `tests/saved_reads_ratchet.txt`; a count may only go down, and
its failure says which line to lower or remove.

**A field with a fixed set of values gets a `Literal` alias**, and the
tuple the code loops over is built from it:
`BOOK_TYPES: tuple[BookType, ...] = get_args(BookType)`. A table keyed
by the set is typed by the alias (`SIZES: dict[BattleSize, int]`).
Narrow a word read from text with `models.common.is_one_of`, or look a
table up with `value_for` or `value_of`; where unset is allowed, `""` is
in the field's type. Name a value by its word, not its place in the
tuple. A list in its own order uses `models.checked.ordered`. Free text
and sets a pack can extend stay `str`. `tests/test_closed_sets.py` and
`tests/test_closed_sets_guard.py` check this; a list or table that must
stay open goes in the guard's `EXEMPT` or `TABLE_EXEMPT` with its
reason. A saga file with a word outside the set opens with it reset and
a note; data from another computer is refused (ADR 0041).

**Renaming or moving a saved field breaks existing saves.** Add a load-time
migration, or use `models.known_fields()` to filter a stale dict to the
dataclass's current fields.

**A saved value with a rule that must always hold changes only through
its `rules/` function** (the recipe's step 4, under "Rules and the
books"). A starting value, set as a record is made, may be set directly.
An old save outside the rule loads clamped inside it, never refused.
`tests/test_recipe_guard.py` can't see a `setattr` loop over a form's
values, so keep guarded keys out of one.

**Look for an existing helper before writing one** (a season as a number,
an Ability's score by name, finding a record by id or name). Helpers shared
by the Tribunal packs go in `book_packs/builder.py`.

**User data** (sagas, backups, exports, settings) lives in
`paths.data_dir()`. Tests and probe scripts must never touch it: the
conftest fixtures point it at the test's temporary folder. Ask
`paths.data_dir()` each time; never cache a path from it in a module
constant.

**Comments** state the rule or design choice plainly, not who decided it
or when. Story and bug numbers belong in commit messages and pull request
titles or descriptions, not in changelog fragments (they're for the user),
code comments or docstrings. `tests/test_source_hygiene.py` fails on a new
STORY-n or FEAT-nn in code, a workflow or a fragment, and on an invisible
character (a NUL, a zero-width space, a byte-order mark, a bidirectional
control) in any tracked text file. It also fails on a tracker id (one of its
`CLAIM_PREFIXES` and a number) in any tracked text file: a rule cites the
book and printed page instead.

**No generative-AI art.** Every image, icon, symbol, texture or font the
app ships or draws is either drawn in code or taken from a source under a
free licence, with its licence file beside it and a credit in
[NOTICE.md](NOTICE.md).

## Rules and the books

A rule or game system is built from the books: the *Ars Magica Definitive
Edition* first, then the supplements that extend it, with the Definitive
Edition winning wherever they disagree, and the official errata over both.
A supplement's rules count only while its book is in play in the saga
(`Saga.books_in_play`): with it out of play, the Definitive Edition's rule
applies, or none. A supplement goes further than the Definitive Edition
only while it is in play, and only where the Definitive Edition touched the
subject without settling it. A supplement rule is an entry in the list in
`rules/options.py`, with its book, pages and the subject it settles, and a
rules module asks `options.rule_for(saga, subject)` which replacement
settles a subject, or `options.is_on(saga, key)` whether a rule that adds
or extends applies, rather than asking for the book itself (ADR 0046).
Cite book and printed page in the module's `SOURCE` and the commit message.
Every book the app draws on is released under CC BY-SA 4.0 (see
[NOTICE.md](NOTICE.md)), so a catalog or pack may hold a book's full text;
a summary is used only where it reads better. Packs hold only what the
books print: never invent lists or figures to fill a gap.

**Every rule follows the recipe** (ADR 0045):

1. Its numbers are data that cite book and page.
2. `roll_engine.roll` runs its roll kind (ADR 0044) and throws its die,
   in the saga of its context (`SagaOnly` for a roll with no roller);
   never throw one by hand beside `roll_engine.run`. A stress die's total
   is `dice.rolled_total`, which keeps a botch no higher than 0: the
   modifiers when they are below it, else 0 (DE p. 7).
3. Steps on the whole sum run after it, in the order its roll kind names.
4. A record changes through one rules function per kind of change:
   Warping, aging, Confidence, Fatigue, wounds, xp, raw vis.
5. Its tests take their expected values from the book.
6. A Virtue's effect is a Modifier or declared field on its catalog entry,
   never a check of its id; a Structural Virtue (GLOSSARY) is listed in
   `STRUCTURAL` with its page and checked with `catalog.has_virtue`.
7. An activity declares the roll kind behind its season's total
   (`total=`), or is in `NO_SEASON_TOTAL` with its reason.

`tests/test_recipe_guard.py` fails on a new roll, hand-made total,
record write, Virtue id check or undeclared season total that goes round
the recipe, and says what to use instead.
What goes round it today is listed there by rule family; a list may only
shrink, so lower or drop an entry once its site is on the recipe. A rule
whose own book treats a botch otherwise goes in `OWN_BOTCH` with its page.

### Mutation testing a rule family

Once a family's rules have book tests, check that those tests would notice
a wrong rule: `uv run python tools/mutants.py <module.py>...` changes one
piece of rule logic at a time (a threshold, a formula, a rounding or `int()`
truncation, a cap, a condition or book gate, the order of stages), leaving
plain table rows alone, and runs the fast tests against each change. It runs
the book tests (`tests/rules_books/`) first, those that import the module
ahead of the rest, then the older tests that import the module,
and says when only an older test caught a change, so a book test can be added. Every
change no test catches must be killed with a test, or listed in
`tools/mutants_known.py` with why no caller could see it (at 0 both branches
agree, say). That list only shrinks: a fixed entry is removed,
and each module's count is pinned in `tests/test_mutants.py`, set once on
the family's first run.

A family's run stops after 15 minutes (`--minutes` to change it); dice and
rounding together take about 4 on 12 workers. A run that passes says the
same thing when run again.

## Performance rules

The app's slowness has come from the screen, not the data: a saga saves in
under a millisecond, while redrawing more than a change needs, or building
every tab of a sheet on open, is what a user waits for.

- Guard with counts, not timings: timing asserts flake under parallel
  runs. Count what a change redraws or reads. Raise a budget only
  deliberately.
- Read a file once per flow: when one form or action needs a file's data
  in several places (the packs a New Saga form lists, then their
  stories), parse it once and pass the data along. Guard it with a count
  of reads.

## Branches

- `main` is the one long-lived branch, and it is always releasable.
  Branch from an up-to-date `main`, keep the branch short-lived (one
  change), and open a pull request into `main`. Never commit to `main`
  directly; it changes only through pull requests.
- Open the pull request once the checks above pass; its description
  follows "Writing a pull request" below. Merging and releases are the
  maintainer's. Never push to `main`, force-push, push a tag or delete a
  remote branch.
- A release is a version tag on `main` (see "A release" and "Release
  rhythm" below). Its `release/X.Y.Z` branch is an ordinary short-lived
  one, gone once it merges; there is no long-lived release branch.
- The Checks workflow (`.github/workflows/checks.yml`) runs on Windows and
  Linux for every push and pull request to `main`: formatting, lint and
  pyright once per system, and the full suite split into four shards per
  system that run side by side (`pytest --shard=k/4`). Its last job,
  `checks`, passes only when every job that should run did; it is the one
  status to require in branch protection.
- A pull request that changes only docs (README.md, CONTRIBUTING.md,
  SECURITY.md, `docs/` with the README's screenshots,
  `.github/ISSUE_TEMPLATE/`, changelog fragments, `changelog.d/*.md`, and
  the walkthroughs PDF, `data/tutorials/*.pdf`; not the tutorial saves)
  gets lighter checks: formatting, lint and
  pyright as usual, and the fast tier (`-m "not ui"`) once per system in
  place of the sharded suite. NOTICE.md is left out because tests read it.
  Pushes to `main` and runs by hand always run the full suite.
- The shards are balanced by each test file's running time, from
  `tools/test_durations.json`; a file not in it counts as a typical file of
  its tier. When the suite has changed a lot, measure it again (the steps
  are in `tools/shards.py`'s docstring) and commit the new file.
- Dependabot (`.github/dependabot.yml`) opens a pull request each Monday
  for the week's dependency updates (Python packages, the workflows'
  actions, the server image), minor and patch updates grouped, a major one
  alone. Its description is its own, so the description check passes it;
  the tests still judge it. CodeQL (`.github/workflows/codeql.yml`) scans
  the Python source (not `tests/`) for security and quality on each pull
  request, push to `main` and weekly, and files what it finds under the
  Security tab; it reports and doesn't gate. Its `query-filters`
  leave out the quality queries that are mostly false alarms here.

## Writing a pull request

Every pull request's description fills in
`.github/pull_request_template.md`, which GitHub puts in the box: Summary,
Evidence and Merge Danger, then an Armarius block of Story, Pattern, Rules,
Help, Changelog and Checks. Write "None" or "n/a" in a section that doesn't
apply; never leave one empty.

- **Summary**: opens with what the change does, in a few sentences, then
  the smallest diagram that shows it (a mermaid flowchart or a
  before/after table; not a diff, a text tree or other code block), or
  none when words are enough.
- **Evidence**: before and after, as the template lays them out: a bullet
  with `**Before:**`, and `**After:**` on the same line or the next,
  indented in the same bullet (not a table). What it did, what it does now, and how that was seen: a
  test, a probe's screen text, a screenshot. Further bullets may follow.
- **Merge Danger**: a `**Door:**` paragraph saying only one-way (a saved
  field renamed, a pack's ids changed: a revert won't undo it) or two-way
  (a revert puts everything back), then a `**Blast Radius:**` paragraph of
  one word, each followed by a paragraph of detail: what a revert puts
  back, and which saves, screens, packs or seats it touches (never just
  None, n/a or TBD).
- **Story** (STORY-n, or each story the change covers, then `Fixes #n` for
  each issue it fixes, so the issue closes when the pull request merges,
  or `Part of #n` for one it only partly fixes; each on its own line, with
  at most a colon and what it covers after it),
  **Pattern** (the design pattern and why), **Rules** (one line per rule:
  the rule in a few words, its book and printed page, errata too; or
  None), **Help** (topics changed),
  **Changelog** (the fragment's file) and **Checks** (`story_check --full`'s
  count, and anything else run).

The description is about the change, not about who made it or how.
`tools/check_pr_body.py` checks it in the Checks workflow and again on
every edit (branch protection requires both `checks` and
`pr-description`): the headings and layout above, no first-person or
gendered wording, no attribution lines, and no term or name from the
repo's private lists. Its message says what to fix (for a list hit, the
entry's position, never the word).

Run it before opening the pull request: `uv run python
tools/check_pr_body.py body.md`.

## Changelog and versioning

**With each change a user would notice** add a fragment to `changelog.d/`.
`changelog.d/README.md` has the naming and writing rules, which
`tests/test_changelog.py` checks in part. Don't change the version, and
never edit CHANGELOG.md's versions by hand, except in a release's final
pass. What's New shows released versions only.

**The version** is `MAJOR.MINOR.PATCH`, set only in `pyproject.toml`, and
goes up once per release, by the largest change in it: a change that adds
or changes what the app does is MINOR; a fix, code-health, test or docs
change is PATCH. MAJOR marks a finished phase of the plan, when the maintainer says.

**Editions and features are named by the maintainer.** When a round of
work on a feature is finished, its edition joins CHANGELOG.md's Editions
table: the feature's next numeral, a title with a medieval or Ars Magica
flavour, the version it was finished in, and one line on what it brought.
Until then that work shows on What's New as the feature's next edition, in
progress. A new feature is a row in the Features table, with a Plain name
(what it is in a word or two: Help, Self-hosting) that What's New and the
release notes show first. A new MAJOR version needs a row in the Major
versions table, which the title page shows; `tests/test_changelog.py` fails
until it has one.

**A release**, in order (see "Release rhythm" for when):

1. From an up-to-date `main` (`git switch main`, `git pull`), run
   `uv run python tools/release.py X.Y.Z`. It refuses, changing nothing,
   unless the working tree is clean, HEAD is `origin/main`, the version is
   newer than `pyproject.toml`'s and `changelog.d/` has fragments. Then it
   makes the branch `release/X.Y.Z`, builds the fragments into CHANGELOG.md
   as `## X.Y.Z — YYYY-MM-DD` (`towncrier build`, which deletes them), sets
   the version in `pyproject.toml`, runs `uv lock` and the tests that hold
   the changelog and the version together (`tests/test_version.py`,
   `tests/test_changelog.py`, `tests/test_release_notes.py`). It never
   commits or pushes. (`uv run towncrier build --draft --version X.Y.Z`
   shows the section beforehand without writing it.)
2. Do the final pass on the new section (`changelog.d/README.md`, "The
   final pass at a release"). Then stage, commit and push as the script
   prints, and open the pull request into `main` from the link it gives.
   Merge it once the checks pass.
3. Tag the merge commit on `main` with the commands the script printed
   (`git tag -a vX.Y.Z -m "Armarius X.Y.Z"`, then push the tag). The tag
   builds the rest: the Release workflow (`.github/workflows/release.yml`)
   checks that the tag matches `pyproject.toml` and is on `main`, then
   publishes the GitHub Release with that version's section of
   CHANGELOG.md as its notes (`tools/release_notes.py`); the Image
   workflow publishes the container image; and the Pages workflow
   rebuilds the help site, so the site matches the latest release.
4. Put the new version on the website's share card: in
   [armarius-website](https://github.com/apoapsis138/armarius-website),
   set `app_version` in `mkdocs.yml` to `X.Y.Z` and merge that into
   `main`. The site rebuilds its cards from it; nothing reaches across the
   two repositories on its own.
5. Time what players wait for: on the tagged commit, run
   `uv run python tools/release_timings.py`. It prints the median, fastest
   and slowest seconds for a cold start (the window opening on a small
   saga) and, on a fixed sample saga, opening it, opening a Character
   sheet, switching its tabs (one switch, on average) and advancing a
   season. The maintainer keeps the table with their own
   release records, beside the last release's; it isn't published, and
   nothing fails on a slow number.

### The experimental Mac Build

Releases carry no Mac Build. The Mac Build workflow
(`.github/workflows/mac.yml`) makes one for Apple silicon, with no Apple
developer certificate, and checks that it opens and can host
(`tools/mac_smoke.py`). A pull request
that touches its files only builds and checks it. To publish one, the
maintainer runs the workflow by hand from `main` (Actions, Mac Build, Run
workflow). That adds a pre-release with a `macos-` tag, which starts none
of a release's workflows and which the app's update check never offers.
For another, run the workflow again: re-running a finished run fails,
because its tag is taken.
Its notes are `.github/mac-build-notes.md`.

### Release rhythm

- **Weekly.** The maintainer releases on Sunday morning, US Eastern time.
  Whatever has merged into `main` by Saturday night ships in that release;
  a week with no fragments has no release.
- **Hotfixes any time.** An urgent fix ships as soon as it merges, as a
  PATCH release made the same way.
- **Every branch has a story** on the board, and the story moves to Done
  when its pull request merges.

## Seeing the screen

Passing tests don't prove a layout is right. For a layout change, look at
it:

- **A picture of the window:** a throwaway probe script, kept outside the
  repo, starts with `import probe_kit` (`tools/probe_kit.py`; its docstring
  has the API and a demo). It keeps the probe silent (sounds and motion
  off), offscreen, UTF-8 safe and on the right `sys.path`; `temp_saga()`
  gives a throwaway copy of the real save, `desktop()` dresses Qt as the
  app does, and `window_png` saves a window or dialog as a PNG
  (`contact_sheet` puts many on one page).
- **A picture of one Place, before and after:** `uv run python
  tools/place_shot.py "Sagas › Saga › Character › Abilities"` opens that
  Place of the Index Locorum on a throwaway copy of the save and writes its
  PNG (`--out`, `--saga`, `--theme`; `--kind` where a tab and a dialog
  share a Trail). Run it once on `main` and once on the branch for a
  matched pair. `--under "<Trail>"` opens every Place below a Trail and
  lists the ones that fail, each with the step that couldn't find its
  target. A Place shown only for some records (a tradition's chapter,
  say) opens on the first record that has it, so only on a save that has
  one. A process window is pictured open, then cancelled. The steps
  come from `ars_magica_manager/place_recipes.py`; the clicking is
  `tools/place_driver.py`. Every Place has a recipe, and a test fails on
  one that doesn't: a new process window not opened by a More action or
  section button of the same name gets its steps in that file's `OPENERS`.
- **A new formula against the real app:** before hand-computing a test's
  expected value, a one-off script that builds the exact fixture and prints
  the relevant `summarize`/`*_text` output catches rounding and
  exclusion-list slips. Expected values for a rule still come from the
  book.
