# Changelog fragments

Each change a user would notice adds its CHANGELOG.md entries here, one
file per entry. Contributor tooling, tests and release checks get none. A
release gathers them into the version's section with towncrier and deletes
them (CONTRIBUTING.md, "A release"; docs/adr/0026). Don't edit
CHANGELOG.md's versions by hand, except in a release's final pass.

## Adding a fragment

First search this folder for a fragment on the same behaviour. If there is
one, edit it instead of adding another. On `summer`, never edit a 5.x
fragment (docs/adr/0050): add one of your own.

Name the file `<slug>.<feature>.md`:

- `<slug>`: a few lowercase words joined by hyphens, saying what the
  change is (`report-a-bug-guide`). Different changes need different
  slugs.
- `<feature>`: the key of the feature it belongs to, one per row of
  CHANGELOG.md's Features table (the `directory` of each
  `[[tool.towncrier.type]]` in `pyproject.toml`):

  | Key | Feature |
  | --- | --- |
  | `pagina` | Pagina |
  | `computus` | Computus |
  | `hours` | Book of Hours |
  | `florilegium` | Florilegium |
  | `gauntlet` | Gauntlet |
  | `scriptorum` | Scriptorum |
  | `glossa` | Glossa |
  | `fundamenta` | Fundamenta |
  | `sodales` | Sodales |
  | `illuminatio` | Illuminatio |
  | `orbis` | Orbis |
  | `concilium` | Concilium |
  | `insignia` | Insignia |
  | `peregrinatio` | Peregrinatio |
  | `hedge` | Hedge Magic |
  | `mappa` | Mappa Mundi |
  | `liveries` | Liveries of the Houses |
  | `castellum` | Castellum |
  | `renovatio` | Renovatio |
  | `folia` | Folia |

## Writing an entry

- One change per entry. Unrelated fixes get separate entries, under their
  own features.
- One paragraph of plain English, at most 60 words: a bold headline, then
  the body, with no bullet or heading.
- A fix, here meaning any change to what the app already did, has a
  headline that is a full sentence with "now": **A tie now comprehends
  Twilight.**
- Its body says "Before, ..." with what the user saw go wrong, then what
  happens now. Check the diff; never guess the old behaviour.
- A new feature's headline names the thing: **A filter bar on the
  Tribunal's Diary.**
- Cite the book and page for a change to a rule, and only then. Don't
  write "our interpretation", "by the book" or "as the book says": the
  citation does that.
- Name the rolls or screens a user would look for. Don't list every one if
  a short group name covers them.
- Fixes stay under their feature, with no Fixes heading.

For example, `tie-comprehends.computus.md`:

```markdown
**A tie now comprehends Twilight.** Before, the magus had to beat the Twilight's total. Now equalling it is enough (DE p. 7).
```

A security fix starts with `**Security:**`, which marks its Release as a
security App update.

`tests/test_changelog.py` checks every fragment, and builds a release from
them to check that What's New, the release notes and the help site can
read it. To see the next version's section without writing it:

```
uv run towncrier build --draft --version X.Y.Z
```

## The final pass at a release

After the section is built and before it's committed, propose these changes
without making them:

1. Under each feature, merge entries about the same behaviour, roll or
   failure, even from different pull requests.
2. Drop entries a user wouldn't notice.
3. Apply "Writing an entry" to every entry.

Then list what would be merged, dropped or reworded, and any entry whose
old behaviour is unclear. Edit the section once the maintainer says OK, and
rerun `tests/test_changelog.py` and `tests/test_release_notes.py`.

## A new feature

Add its row to CHANGELOG.md's Features table and a
`[[tool.towncrier.type]]` with its key and name to `pyproject.toml`, in
the same place in the order, and a row to the table above.

`template.md.jinja` is the template a release renders the fragments with,
in the shape `armarius/changelog.py` reads.
