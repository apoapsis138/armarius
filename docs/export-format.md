# The export format

An export is one JSON file, `name.amm.json`, or a zip, `name.amm.zip`, that holds that one JSON file at its top level beside the pictures it carries (`maps/`, `portraits/`, `handouts/`). Characters, laboratories, covenants, whole sagas, content packs and overlays are all exports. The app writes them with Export, Export Saga and Export Pack, and the content packs in `data/packs/` are built in the same format by `tools/build_packs.py`.

The file is an **envelope** around a **body**:

- The body is the `saga` key: a saga in the save's own shape, holding only the records the export carries. It changes as the save does, and an older body is brought up to date as it loads, the way an older save is (ADR 0007, 0039, 0041). This page doesn't describe it.
- The envelope is every other key. This page describes the envelope, and `format_version` is the version of the envelope only (ADR 0043).

## Every export

| Key | Type | What it holds |
| --- | --- | --- |
| `format` | text | `"armarius-export"`. Exports made before the app was named Armarius say `"ars-magica-manager-export"`, which is read the same. |
| `format_version` | whole number | The envelope's shape: `1` today. See "The format version" below. |
| `app_version` | text | The Armarius release that wrote the file, such as `"5.2.0"`. Information only: nothing is refused for it. |
| `kind` | text | What the file is: `"character"`, `"laboratory"`, `"covenant"`, `"saga"` or `"pack"`. An import also accepts `"neighbour"` and `"creature"`, which the app doesn't write. |
| `name` | text | The name of the record exported, or of the saga or pack. |
| `from_saga` | text | The name of the saga it was exported from. |
| `links` | object | The records the exported ones point at but that aren't in the file, by kind (`character`, `laboratory`, `covenant`, `neighbour`, `creature`), each `{id: name}`. An import matches them by name in the saga it goes into, or drops the link. A whole saga's export has every kind, each empty. |
| `stubs` | object | `{"covenant": {id: {"name", "aura", "aura_realm"}}}`: the covenant a character or laboratory belongs to when the covenant itself isn't in the file, so its aura can come along. Missing from whole-saga exports, and may be missing in older ones. |
| `saga` | object | The body. |

## Content packs

A pack has `kind: "pack"` and may also hold:

| Key | Type | What it holds |
| --- | --- | --- |
| `key` | text | A shipped pack's own name, its file's stem (`"rhine"`). |
| `book` | text | The abbreviation of the book a shipped pack comes from (`"GotF"`). |
| `source` | text | The credit line for that book. |
| `assumptions` | text | The Help topic listing what the pack inferred or chose where its book is silent. |
| `introduction` | text | A few paragraphs, separated by blank lines, shown under the pack in Start from a pack. |
| `base` | text | The `key` of the shipped pack this one is built on, which Start from a pack brings in first. |
| `generated` | object | `{character id: sketch}`: the sketch each generated magus was made from, so an import can offer generated or sketched magi. |
| `variants` | object | `{character id: [{"label", "age", "character"}]}`: a magus printed at several ages, one entry for each. |
| `homes` | object | `{character id: covenant name}`: the covenant a book ties each of those magi to. |
| `replaces` | object | `{character id: sketch name}`: the sketch a Tribunal pack holds each of those magi as. |

`variants`, `homes` and `replaces` come together or not at all.

## Overlays

An overlay is a pack that changes other packs (a supplement's additions to each Tribunal it touches). Its `saga` is empty, and it holds:

| Key | Type | What it holds |
| --- | --- | --- |
| `overlay` | list | One section for each Tribunal pack it touches: `{"tribunal": name, "pack": a pack envelope of the records it adds, "changes": [...]}`. Each change is `{"list", "name", "kind", "field", "was", "value"}`: a field of a record the Tribunal pack already has. |

The pack inside each section is a full envelope and carries its own `format_version`. The outer file's number is the one that is read and counts for the whole file: each section is upgraded with it, and a section's own number is not read.

## The format version

`format_version` is raised only when an older copy of the app would misread the file:

- an envelope key is renamed or removed,
- a key's meaning changes, or
- a new key is added that an older app must not ignore (as `overlay` was: an older app would have imported an overlay as an empty pack).

A new optional key that an older app can safely ignore doesn't raise it. A change to the body never does: the body migrates as the save does.

Reading a file:

- **No `format_version`** (every export made before it was added) reads as 1.
- **A value that isn't a whole number of 1 or more** (text, 0, a negative or fractional number, `true`) is refused as an incomplete export.
- **A version newer than the app knows** is refused with a message saying the file was made by a newer version of Armarius and to update it.
- **An older version** is brought up to date one step at a time, oldest first, before anything else reads it. Each step takes the envelope from one version to the next; a step is never removed.

## Changing the format

When a change to the envelope needs a new version:

1. Raise `FORMAT_VERSION` in `ars_magica_manager/transfer.py`.
2. Add the step from the old version to the new one to `UPGRADES` there, with a test that an export in the old shape reads as the new.
3. Update this page.
4. Rebuild the shipped packs with `tools/build_packs.py`.
