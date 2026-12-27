# Threat model: Content packs and Saga sources

Status: reviewed for Armarius 6 on 2026-12-27. Design: [ADR 0049](adr/0049-catalogs-and-packs-are-authored-data.md), with plain ids from [ADR 0028](adr/0028-ids-are-plain-names-checked-as-they-come-in.md) and versioned envelopes from [ADR 0043](adr/0043-an-export-versions-its-envelope-its-body-migrates-with-the-save.md). Terms: see GLOSSARY.md (Content pack, House rule, Saga source, storyguide, Remote seat).

Every control below is **built**, naming its module and test.

## 1. What we protect

Ranked by what a leak or a change would cost.

1. **The storyguide's computer and files outside the pack folder**: loading a pack from someone else must never read files outside its folder, run code, or exhaust memory or disk traversal.
2. **The integrity of the loaded catalog and the saga**: a pack must not replace shipped Definitive Edition entries, hijack single-measure tables, allowances or Characteristics, smuggle malformed ids into saved records, or leave a half-loaded catalog behind when it fails.
3. **Privacy of local paths and secrets**: error messages must never disclose local machine directory paths, symlink targets, or rejected untrusted text.
4. **Continuity of saved sagas**: whatever becomes of a pack, or of the sources a saga copied from packs, the saga still opens and can still be edited.

## 2. Who we defend against

| | Actor | What they can do with no exploit |
|---|---|---|
| A | A hostile or careless pack author | Craft any folder tree, file names, symlinks or junctions, JSON structure, sizes, entry ids, citations and references inside a pack folder they share with a storyguide |
| C | The author of a saga file or an export from someone else | Write anything into its Saga sources and House rules, with no pack folder and so no pack loader in the way |
| B | A player holding a Remote seat | Send any wire message the protocol allows, naming arbitrary catalog ids or record ids, and probe catalog entries permitted commands accept |

An attacker who already controls the storyguide's computer or account is out of scope ([SECURITY.md](../SECURITY.md)).

## 3. Parties and trust boundaries

```mermaid
flowchart LR
    PA["Pack author (untrusted)"]
    PF[("Pack folder on disk: pack.json + entry .json files")]
    LD["Pack loader: armarius/catalog/packs.py (read_pack, then the entry checks)"]
    CMD["Commands: AddSource, SwitchSource, ReplaceSource, RemoveSource"]
    SRC[("Saga sources and House rules in the saga file")]
    BUILD["saga_catalog: armarius/catalog/sources.py"]
    CAT["Immutable Catalog (books + sources in play)"]
    WIRE["Wire decoder: armarius/remote/protocol.py"]
    RS["Remote seat (untrusted input)"]
    CORE["Core rules, Commands, SingleWriter, port"]
    SAGA[("Saga file (.armarius) and exports")]

    PA --> PF
    PF -. "B1: untrusted directory tree and JSON bytes" .-> LD
    LD --> CMD
    CMD -. "B5: one transaction of the single writer" .-> SRC
    SRC -. "B5: kept entries, checked again every time" .-> BUILD
    BUILD -. "B2: validated immutable entries" .-> CAT
    RS -. "B3: wire JSON with catalog and record ids" .-> WIRE
    WIRE --> CORE
    CAT --> CORE
    CORE -. "B4: records with prefixed catalog ids" .-> SAGA
    SAGA -. "B4: reopened with or without pack loaded" .-> CORE
```

1. **B1**: a pack folder on disk to `read_pack` (`armarius/catalog/packs.py`). Untrusted input lands here; all containment, size, naming, manifest, prefix and schema checks run before the saga keeps anything. The folder is read once, when the storyguide brings it in, and never again.
2. **B2**: the validated immutable `Catalog` to the core rules, Commands and port.
3. **B3**: a Remote seat's wire message to `armarius/remote/protocol.py` (`CatalogIdStr` vs `PlainId`).
4. **B4**: saved `.armarius` records and JSON exports to `armarius/store/boundary.py` and `armarius/records.py`, including when a source is out of play or a pack is gone.
5. **B5**: Saga sources and House rules in a saga file, a season snapshot or an export to `saga_catalog` (`armarius/catalog/sources.py`). They were checked when they were brought in, but by another version of the app, or never if someone else wrote the file.

## 4. Decisions made while modelling

- **Separate entry points for shipped books and user packs.** Shipped books load via `load_catalog`, which refuses any prefixed entry id. User packs load via `load_pack`, which always requires a root `pack.json` manifest and a matching `<pack>:` prefix on every entry id. Omitting `pack.json` can never fall back to unprefixed loading (built: `armarius/catalog/loader.py`, `test_shipped_load_catalog_refuses_prefixed_entry_ids`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`).
- **Containment before reading.** Every entry inside a pack folder is walked with `os.scandir` without following symlinks, checked with `is_symlink()`, `is_junction()` and `resolve().is_relative_to(root)`, and verified to be a regular file or directory (`stat.S_ISREG`/`S_ISDIR`). No symlink, junction, special file or escaping path is read (built: `armarius/catalog/packs.py`, `test_pack_loader_refuses_symlinks_junctions_and_paths_outside_pack_folder`).
- **Case-strict file naming across platforms.** Actual on-disk entry names from `os.scandir` are compared so Windows and Linux alike require exact lowercase `pack.json` at the root, refuse nested `pack.json` in any case, and refuse uppercase `.JSON` entry extensions (built: `armarius/catalog/packs.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`).
- **Bounded work before parsing.** `PackLimits` (`DEFAULT_PACK_LIMITS`: 10 MiB per JSON file, 50 MiB total per pack, 500 files or folders, 10 subfolder levels) counts both files and subdirectories while iterating `os.scandir` before sorting, and reads files through `_PackReader` with bounded reads (`handle.read(limit + 1)`) so a file growing during load cannot exhaust memory (built: `armarius/catalog/packs.py`, `test_pack_loader_enforces_size_file_count_and_depth_limits`).
- **Version checked before v1 schema and layout.** The root `pack.json` is located and its `format_version` is probed with pydantic (capping JSON nesting depth, never raising `RecursionError`) before strict v1 fields or v1 folder-layout rules run, so a parseable future format with added/renamed keys or a different folder layout raises `NewerPack` asking the user to update, without echoing the integer (built: `armarius/catalog/packs.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`).
- **Strict id separation.** Catalog entry ids accept plain ids or `<pack>:<name>` (pack name at most 64 plain-id characters, total at most 200 characters, single `:`), parsed by `parse_catalog_id`. Record, seat, request, copy, choice, rule, state and circumstance ids remain `PLAIN_ID` and refuse `:` (built: `armarius/records.py`, `armarius/remote/protocol.py`, `test_catalog_id_parses_unprefixed_and_prefixed_and_refuses_bad_shapes`, `test_prefixed_catalog_ids_cross_the_wire_while_record_ids_refuse_colons`).
- **All-or-nothing loading and order-independent checks.** `load_pack` builds into fresh dicts and re-checks `base` entries alongside new entries, so a wrong-kind reference or failing pack leaves `base` untouched in every load order (built: `armarius/catalog/loader.py`, `test_pack_entries_run_through_the_full_catalog_schema_and_checks`, `test_pack_entries_may_reference_shipped_and_other_pack_entries`).
- **Path-safe errors.** Errors name only `directory.name` or the POSIX relative path inside the pack folder and never echo ids that are no catalog id, symlink targets or local parent paths. An unknown key is named only if it is at most 32 ASCII letters and `_`, so an author can find a misspelled field. A well-formed id that names nothing is named (built: `armarius/catalog/reading.py`, `armarius/catalog/packs.py`, `armarius/records.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`, `test_pack_loader_refuses_symlinks_junctions_and_paths_outside_pack_folder`).

- **A saga keeps its own copy.** Bringing a pack in copies its entries into the saga. The saga never reads the folder again, and doesn't keep its path, so a folder changed, swapped or deleted later changes nothing (built: `armarius/commands/sources.py`, `test_a_source_changes_the_open_sagas_catalog_as_it_is_switched`).
- **Kept is not trusted.** The checks a pack's file gets run again on every kept entry each time the catalog is built: on opening, on each change to the sources and after Season Undo. A source that fails is out of play with the reason, as is any other that needs it, and the saga still opens (built: `saga_catalog`, `test_an_entry_kept_in_the_saga_passes_the_checks_a_file_does`).
- **One catalog, replaced whole.** Only the single writer changes a source. It builds the new catalog inside the transaction, refuses the change if a source would stop passing, and puts the new catalog beside the old just before the commit. Whoever reads the saga, the desktop included, asks for the one that goes with the moment they read it (built: `catalog_for`, `armarius/commands/writer.py`, `test_a_source_changes_the_open_sagas_catalog_as_it_is_switched`).
- **Sources are the storyguide's.** A player's seat may change none of them, and no wire message asks for it (built: `armarius/commands/permissions.py`, `test_only_a_storyguide_changes_the_sagas_sources`).

## 5. Threats and controls

S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege. Risk is likelihood and impact together, before the control: High, Medium or Low.

| Boundary | | Threat | Risk | Control |
|---|---|---|---|---|
| B1 pack folder to loader | E, I | Symlink, Windows junction or escaping path reads a file outside the pack folder (A) | High | `os.scandir` with `follow_symlinks=False`, `is_symlink()`, `is_junction()`, `resolve().is_relative_to(root)`, and `S_ISREG` check; never echoes targets or parent paths (built: `armarius/catalog/packs.py`, `tests/test_content_pack_boundaries.py::test_pack_loader_refuses_symlinks_junctions_and_paths_outside_pack_folder`) |
| | D | Oversized JSON file, huge pack, directory bomb, deep JSON nesting or deep folder tree exhausts memory or time (A) | High | `PackLimits` (`DEFAULT_PACK_LIMITS`: 10 MiB/file, 50 MiB total, 500 files or folders counted during `scandir` before sorting, depth 10) enforced before and during bounded `_PackReader` reads; pydantic JSON validation caps nesting depth (built: `armarius/catalog/packs.py`, `tests/test_content_pack_boundaries.py::test_pack_loader_enforces_size_file_count_and_depth_limits`, `tests/test_content_pack_boundaries.py::test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`) |
| | E | Arbitrary code execution via deserialiser or `handler` field (A) | High | JSON read strictly into plain dataclasses, with every unknown key refused (`Authored` in `armarius/catalog/shapes.py`); `handler` restricted to closed `HandlerName` literal (built: `armarius/catalog/reading.py`, `tests/test_catalog_gate.py::test_catalog_gate_refuses_missing_book_page_or_unverified_entry`) |
| | T, D | An entry gives a Personality Trait past 6, limits Traits to nothing or to a range that is empty, caps a roll below 0, opens an Ability to a score below 1, or asks for experience on something that is no Ability (A) | Low | Each shape checks itself as it is read, and what it names is checked against the catalog. What an entry limits is worked out from the character's own ledger and never saved (built: `TraitLimit` and `GivenTrait` in `armarius/catalog/grants.py`, `Opens` in `armarius/catalog/conditions.py`, `MustSpend` in `armarius/catalog/creation.py`, `tests/test_personality.py::test_a_pack_that_gives_or_limits_traits_wrongly_is_refused`, `tests/test_ability_access.py::test_a_pack_that_opens_closes_or_limits_wrongly_is_refused`) |
| | T | An entry is written as the same as one that is itself the same as another, as itself, or as one whose effects can't be copied, or changes a number by a ratio of nothing, one past 10 or of a total no rule works a ratio of, or by a bonus that doesn't stack and isn't one (A) | Low | Each shape checks itself as it is read. What is copied is taken once, from an entry that says what it does, and is checked again as the copy's own (built: `with_copied` in `armarius/catalog/same_as.py`, `Ratio` and `Unstacked` in `armarius/catalog/effects.py`, `tests/test_same_as.py::test_what_cannot_be_the_same_is_refused_naming_file_entry_and_field`, `tests/test_catalog_shapes.py::test_a_bad_entry_of_each_kind_is_refused_at_the_field_its_author_wrote`) |
| | T | Pack replaces a shipped entry, another pack's entry, a single-measure table, an allowance, one of the fifteen Arts or adds a 9th Characteristic or 16th Art (A) | High | Every pack entry id must carry `<pack>:` matching `pack.json`; pack names are unique lowercase plain ids up to 64 chars across `base.packs`, `base.entries` and all packs loaded together; single-measure tables, allowances, the eight Characteristics and the fifteen Arts are enforced across `base` and packs (built: `armarius/catalog/loader.py`, `tests/test_content_packs.py::test_pack_refuses_unprefixed_and_other_pack_entry_ids_naming_the_entry`, `tests/test_content_packs.py::test_duplicate_pack_names_and_case_variants_are_refused`, `tests/test_content_packs.py::test_pack_entries_run_through_the_full_catalog_schema_and_checks`, `tests/test_arts_catalog.py::test_art_entry_loads_by_art_and_refuses_duplicates_and_unknown_art`) |
| | T | Newer `format_version` silently misread by an older Armarius (A) | Medium | Root `pack.json` read first and `format_version` probed before v1 fields or layout rules; `> PACK_FORMAT_VERSION` raises `NewerPack` asking to update, `< 1` refused (built: `armarius/catalog/packs.py`, `tests/test_content_pack_boundaries.py::test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`) |
| | T | Layered load order lets a pack satisfy a `base` awaited reference with the wrong kind (A) | Medium | `CatalogBuild.finish` re-checks `base.entries` against the combined `loaded` map on every load and attributes the refusal to the offending pack's file (built: `armarius/catalog/loader.py`, `tests/test_content_packs.py::test_pack_entries_may_reference_shipped_and_other_pack_entries`) |
| | I | Error message discloses local directories, rejected strings or huge integers (A) | Low | Only `directory.name` or relative POSIX path reported; `check_plain_id`, `check_pack_name`, `parse_catalog_id`, `problem_in` and `NewerPack` never echo a rejected value or a version number, and `problem_in` names an unknown key only if it is a short word (built: `armarius/records.py`, `armarius/catalog/reading.py`, `armarius/catalog/packs.py`, `tests/test_content_pack_boundaries.py::test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`, `tests/test_catalog_shapes.py::test_a_bad_entry_of_each_kind_is_refused_at_the_field_its_author_wrote`, `tests/test_catalog_gate.py::test_a_pack_with_one_bad_entry_is_refused_whole`) |
| | T | Wrong-case `Pack.json` or `.JSON` behaves differently on Windows vs Linux (A) | Low | On-disk names from `os.scandir` enforce lowercase `pack.json` and `.json` identically on all platforms (built: `armarius/catalog/packs.py`, `tests/test_content_pack_boundaries.py::test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`) |
| B2 catalog to core | T | Partial pack left loaded after a later file or entry fails (A) | Medium | `load_pack` accumulates into local dicts and returns a new frozen `Catalog` only after all checks pass; `base` is immutable (built: `armarius/catalog/loader.py`, `tests/test_content_packs.py::test_pack_entries_run_through_the_full_catalog_schema_and_checks`) |
| | T | Pack named after a shipped Ability collides with form question keys (A) | Low | `_specialty_key` separates Ability id and detail with `/`, which catalog ids cannot contain (built: `armarius/port/creation.py`, `tests/test_content_packs.py::test_pack_entries_may_reference_shipped_and_other_pack_entries`) |
| B3 seat wire to core | E, T | Seat sends a prefixed id as a record, seat, request, copy, choice or rule id, or sends malformed `a:b:c` / path chars (B) | Medium | Wire models keep non-catalog ids as `PlainId` (refusing `:`) and validate catalog ids with `CatalogIdStr`; Commands still require the id to exist in the loaded `Catalog` (built: `armarius/remote/protocol.py`, `tests/test_content_pack_boundaries.py::test_prefixed_catalog_ids_cross_the_wire_while_record_ids_refuse_colons`) |
| B4 saga to core | D | Removing a pack breaks reopening or editing a saga that saved its entries (A) | Medium | Catalog ids live in record JSON bodies validated by `check_catalog_id`; missing Abilities, Virtues, Flaws and Spells stay saved and render on sheets by prefixed id as `"Not in the catalog"`, missing Virtues/Flaws appear in `Breakdown.unknown`, creation checks report missing Houses/kinds/budgets without echoing unknown ids over the wire, and edits keep already-saved missing ids while refusing new ones (built: `armarius/records.py`, `armarius/port/views.py`, `armarius/commands/edits.py`, `tests/test_content_packs.py::test_saga_whose_pack_is_gone_reopens_with_entries_listed_as_not_in_catalog`) |
| B5 saga to catalog | T, D | An entry kept in someone else's saga file or export is malformed, hostile or claims another source's prefix, and breaks the app on opening (C) | Medium | `SagaSource` refuses an entry without its source's prefix; the whole import is refused if two sources share an id, prefix or abbreviation (`tests/test_saga_sources.py::test_an_export_carries_the_sagas_sources`); each entry is then parsed and checked as a pack's is, and a source that fails is out of play (built: `armarius/records.py`, `armarius/store/sources.py`, `armarius/catalog/sources.py`, `tests/test_saga_sources.py::test_an_entry_kept_in_the_saga_passes_the_checks_a_file_does`) |
| | T | A pack brought in again takes away or remakes what a character has (A) | Medium | A held entry gone from the pack stays as it was, with what it names; one now of another kind, asking for other choices or allowed fewer times refuses the whole replacement. Who holds what is worked out in the transaction, and one that would keep other entries than the screen said is refused (built: `ReplaceSource`, `replacement`, `tests/test_saga_sources.py::test_a_pack_brought_in_again_keeps_what_a_character_has`) |
| | T, D | A source is removed or switched off under a character or another source that uses it | Medium | Removing is refused while a character has an entry from it; both are refused while another source in play names one of its entries (built: `armarius/commands/sources.py`, `tests/test_saga_sources.py::test_a_source_in_use_is_neither_removed_nor_switched_off`) |
| | T | The desktop and the writer play by different entries, or a reader sees half a change | High | Each `Catalog` is immutable and goes with the changes from one on. It is there before the commit, and a reader who began earlier still gets the one of that moment; one left by a change that failed is never read (built: `catalog_for`, `armarius/commands/writer.py`, `tests/test_saga_sources.py::test_a_source_changes_the_open_sagas_catalog_as_it_is_switched`, `tests/test_saga_sources.py::test_a_pack_brought_in_again_keeps_what_a_character_has`) |
| | T | Season Undo brings characters back without the sources they took entries from | Medium | The season snapshot holds the sources, restored in the same transaction, and the catalog is built again from them (built: `armarius/store/snapshot.py`, `tests/test_saga_sources.py::test_undoing_a_season_puts_the_sources_and_their_entries_back`) |
| | E | A player's seat changes the saga's sources (B) | Medium | The permission table lets only a storyguide ask, and a joined seat has no message for it (built: `armarius/commands/permissions.py`, `tests/test_saga_sources.py::test_only_a_storyguide_changes_the_sagas_sources`) |
| | I | A refusal names a character that whoever asked may not know of (B) | Low | Only characters the asker may read are named; the rest are "A character another storyguide runs" (built: `told_of` in `armarius/catalog/sources.py`, `tests/test_saga_sources.py::test_a_source_in_use_is_neither_removed_nor_switched_off`) |

## 6. Residual risks

- **Size of a saga file:** a pack at the limit adds up to twice 50 MiB to the saga, since each House rule keeps the entry as it is and as it was delivered, and the season snapshot and an export carry the same again. Only the storyguide can bring one in. A saga file from someone else has no such limit on its sources.
- **What a joined seat is told:** a joined seat is sent no source and no House rule text. A joined storyguide does read the Diary's line, by its title, that a source was added, switched, replaced or removed. A character's held ids reach whoever may read the character, as any catalog id does.

- **Pack citations:** a pack's author sets the `book` and `page` of their own entries, and could name a real book. No entry of a saga's own source counts as `verified`, whatever its author says (`unverified` in `armarius/catalog/reading.py`, `test_a_source_changes_the_open_sagas_catalog_as_it_is_switched`), and every pack entry's `source_id` carries its `<pack>:` prefix so the app and storyguide can tell it apart from shipped entries.
- **Shared state and circumstance names:** `Character.states` (offered by `may_enter`) and `circumstance` claims remain unprefixed plain ids so packs can interact with shipped states (such as `berserk`). Two packs defining the same plain state name share it on a character holding both entries.
- **Catalog presence probing by seats:** a seat permitted to act on a character can learn whether a prefixed catalog id is loaded on the host from acceptance vs `"The catalog has no such ..."` refusal. Loaded catalogs and packs are table-wide game rules, not Secrets.
- **Two packs of one name:** packs are told apart by name alone, so a different pack also named `mypack` is offered as a newer copy of the one the saga has. The storyguide is shown what it adds, changes and removes before agreeing.
- **Ignored non-JSON files:** files inside a pack folder whose names do not end in `.json` are not read, though they are still checked for containment and counted against `max_files`.
