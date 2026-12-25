# Threat model: Homebrew packs

Status: reviewed for Armarius 6 on 2026-12-24. Design: [ADR 0049](adr/0049-catalogs-and-packs-are-authored-data.md), with plain ids from [ADR 0028](adr/0028-ids-are-plain-names-checked-as-they-come-in.md) and versioned envelopes from [ADR 0043](adr/0043-an-export-versions-its-envelope-its-body-migrates-with-the-save.md). Terms: see GLOSSARY.md (saga, storyguide, Remote seat).

Every control below is **built**, naming its module and test.

## 1. What we protect

Ranked by what a leak or a change would cost.

1. **The storyguide's computer and files outside the pack folder**: loading a pack from someone else must never read files outside its folder, run code, or exhaust memory or disk traversal.
2. **The integrity of the loaded catalog and the saga**: a pack must not replace shipped Definitive Edition entries, hijack single-measure tables, allowances or Characteristics, smuggle malformed ids into saved records, or leave a half-loaded catalog behind when it fails.
3. **Privacy of local paths and secrets**: error messages must never disclose local machine directory paths, symlink targets, or rejected untrusted text.
4. **Continuity of saved sagas**: removing a pack later must never prevent a saga that used it from opening or being edited.

## 2. Who we defend against

| | Actor | What they can do with no exploit |
|---|---|---|
| A | A hostile or careless pack author | Craft any folder tree, file names, symlinks or junctions, JSON structure, sizes, entry ids, citations and references inside a pack folder they share with a storyguide |
| B | A player holding a Remote seat | Send any wire message the protocol allows, naming arbitrary catalog ids or record ids, and probe catalog entries permitted commands accept |

An attacker who already controls the storyguide's computer or account is out of scope ([SECURITY.md](../SECURITY.md)).

## 3. Parties and trust boundaries

```mermaid
flowchart LR
    PA["Pack author (untrusted)"]
    PF[("Pack folder on disk: pack.json + entry .json files")]
    LD["Pack loader: armarius/catalog/loader.py (load_pack)"]
    CAT["Immutable Catalog (entries + packs)"]
    WIRE["Wire decoder: armarius/remote/protocol.py"]
    RS["Remote seat (untrusted input)"]
    CORE["Core rules, Commands, SingleWriter, port"]
    SAGA[("Saga file (.armarius) and exports")]

    PA --> PF
    PF -. "B1: untrusted directory tree and JSON bytes" .-> LD
    LD -. "B2: validated immutable entries" .-> CAT
    RS -. "B3: wire JSON with catalog and record ids" .-> WIRE
    WIRE --> CORE
    CAT --> CORE
    CORE -. "B4: records with prefixed catalog ids" .-> SAGA
    SAGA -. "B4: reopened with or without pack loaded" .-> CORE
```

1. **B1**: a pack folder on disk to `load_pack` (`armarius/catalog/loader.py`). Untrusted input lands here; all containment, size, naming, manifest, prefix and schema checks run here before any entry enters `Catalog`.
2. **B2**: the validated immutable `Catalog` to the core rules, Commands and port.
3. **B3**: a Remote seat's wire message to `armarius/remote/protocol.py` (`CatalogIdStr` vs `PlainId`).
4. **B4**: saved `.armarius` records and JSON exports to `armarius/store/boundary.py` and `armarius/records.py`, including when a previously used pack is no longer loaded.

## 4. Decisions made while modelling

- **Separate entry points for shipped books and user packs.** Shipped books load via `load_catalog`, which refuses any prefixed entry id. User packs load via `load_pack`, which always requires a root `pack.json` manifest and a matching `<pack>:` prefix on every entry id. Omitting `pack.json` can never fall back to unprefixed loading (built: `armarius/catalog/loader.py`, `test_shipped_load_catalog_refuses_prefixed_entry_ids`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`).
- **Containment before reading.** Every entry inside a pack folder is walked with `os.scandir` without following symlinks, checked with `is_symlink()`, `is_junction()` and `resolve().is_relative_to(root)`, and verified to be a regular file or directory (`stat.S_ISREG`/`S_ISDIR`). No symlink, junction, special file or escaping path is read (built: `armarius/catalog/loader.py`, `test_pack_loader_refuses_symlinks_junctions_and_paths_outside_pack_folder`).
- **Case-strict file naming across platforms.** Actual on-disk entry names from `os.scandir` are compared so Windows and Linux alike require exact lowercase `pack.json` at the root, refuse nested `pack.json` in any case, and refuse uppercase `.JSON` entry extensions (built: `armarius/catalog/loader.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`).
- **Bounded work before parsing.** `PackLimits` (`DEFAULT_PACK_LIMITS`: 10 MiB per JSON file, 50 MiB total per pack, 500 files or folders, 10 subfolder levels) counts both files and subdirectories while iterating `os.scandir` before sorting, and reads files through `_PackReader` with bounded reads (`handle.read(limit + 1)`) so a file growing during load cannot exhaust memory (built: `armarius/catalog/loader.py`, `test_pack_loader_enforces_size_file_count_and_depth_limits`).
- **Version checked before v1 schema and layout.** The root `pack.json` is located and its `format_version` is probed with pydantic (capping JSON nesting depth, never raising `RecursionError`) before strict v1 fields or v1 folder-layout rules run, so a parseable future format with added/renamed keys or a different folder layout raises `NewerPack` asking the user to update, without echoing the integer (built: `armarius/catalog/loader.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`).
- **Strict id separation.** Catalog entry ids accept plain ids or `<pack>:<name>` (pack name at most 64 plain-id characters, total at most 200 characters, single `:`), parsed by `parse_catalog_id`. Record, seat, request, copy, choice, rule, state and circumstance ids remain `PLAIN_ID` and refuse `:` (built: `armarius/records.py`, `armarius/remote/protocol.py`, `test_catalog_id_parses_unprefixed_and_prefixed_and_refuses_bad_shapes`, `test_prefixed_catalog_ids_cross_the_wire_while_record_ids_refuse_colons`).
- **All-or-nothing loading and order-independent checks.** `load_pack` builds into fresh dicts and re-checks `base` entries alongside new entries, so a wrong-kind reference or failing pack leaves `base` untouched in every load order (built: `armarius/catalog/loader.py`, `test_pack_entries_run_through_the_full_catalog_schema_and_checks`, `test_pack_entries_may_reference_shipped_and_other_pack_entries`).
- **Path-safe errors.** Errors name only `directory.name` or the POSIX relative path inside the pack folder and never echo rejected ids, unknown keys, symlink targets or local parent paths (built: `armarius/catalog/loader.py`, `armarius/records.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`, `test_pack_loader_refuses_symlinks_junctions_and_paths_outside_pack_folder`).

## 5. Threats and controls

S spoofing, T tampering, R repudiation, I information disclosure, D denial of service, E elevation of privilege. Risk is likelihood and impact together, before the control: High, Medium or Low.

| Boundary | | Threat | Risk | Control |
|---|---|---|---|---|
| B1 pack folder to loader | E, I | Symlink, Windows junction or escaping path reads a file outside the pack folder (A) | High | `os.scandir` with `follow_symlinks=False`, `is_symlink()`, `is_junction()`, `resolve().is_relative_to(root)`, and `S_ISREG` check; never echoes targets or parent paths (built: `armarius/catalog/loader.py`, `test_pack_loader_refuses_symlinks_junctions_and_paths_outside_pack_folder`) |
| | D | Oversized JSON file, huge pack, directory bomb, deep JSON nesting or deep folder tree exhausts memory or time (A) | High | `PackLimits` (`DEFAULT_PACK_LIMITS`: 10 MiB/file, 50 MiB total, 500 files or folders counted during `scandir` before sorting, depth 10) enforced before and during bounded `_PackReader` reads; pydantic JSON validation caps nesting depth (built: `armarius/catalog/loader.py`, `test_pack_loader_enforces_size_file_count_and_depth_limits`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`) |
| | E | Arbitrary code execution via deserialiser or `handler` field (A) | High | JSON read strictly into plain dataclasses, with every unknown key refused (`Authored` in `armarius/catalog/models.py`); `handler` restricted to closed `HandlerName` literal (built: `armarius/catalog/loader.py`, `test_catalog_gate_refuses_missing_book_page_or_unverified_entry`) |
| | T | Pack replaces a shipped entry, another pack's entry, a single-measure table, an allowance or adds a 9th Characteristic (A) | High | Every pack entry id must carry `<pack>:` matching `pack.json`; pack names are unique lowercase plain ids up to 64 chars across `base.packs`, `base.entries` and all packs loaded together; single-measure tables, allowances and the eight Characteristics are enforced across `base` and packs (built: `armarius/catalog/loader.py`, `test_pack_refuses_unprefixed_and_other_pack_entry_ids_naming_the_entry`, `test_duplicate_pack_names_and_case_variants_are_refused`, `test_pack_entries_run_through_the_full_catalog_schema_and_checks`) |
| | T | Newer `format_version` silently misread by an older Armarius (A) | Medium | Root `pack.json` read first and `format_version` probed before v1 fields or layout rules; `> PACK_FORMAT_VERSION` raises `NewerPack` asking to update, `< 1` refused (built: `armarius/catalog/loader.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`) |
| | T | Layered load order lets a pack satisfy a `base` awaited reference with the wrong kind (A) | Medium | `_CatalogBuild.finish` re-checks `base.entries` against the combined `loaded` map on every load and attributes the refusal to the offending pack's file (built: `armarius/catalog/loader.py`, `test_pack_entries_may_reference_shipped_and_other_pack_entries`) |
| | I | Error message discloses local directories, rejected strings or huge integers (A) | Low | Only `directory.name` or relative POSIX path reported; `check_plain_id`, `check_pack_name`, `parse_catalog_id`, `_problem` and `NewerPack` never echo untrusted text or version numbers (built: `armarius/records.py`, `armarius/catalog/loader.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`, `test_a_bad_entry_of_each_kind_is_refused_at_the_field_its_author_wrote`) |
| | T | Wrong-case `Pack.json` or `.JSON` behaves differently on Windows vs Linux (A) | Low | On-disk names from `os.scandir` enforce lowercase `pack.json` and `.json` identically on all platforms (built: `armarius/catalog/loader.py`, `test_pack_manifest_reads_name_and_version_and_refuses_newer_or_malformed`) |
| B2 catalog to core | T | Partial pack left loaded after a later file or entry fails (A) | Medium | `load_pack` accumulates into local dicts and returns a new frozen `Catalog` only after all checks pass; `base` is immutable (built: `armarius/catalog/loader.py`, `test_pack_entries_run_through_the_full_catalog_schema_and_checks`) |
| | T | Pack named after a shipped Ability collides with form question keys (A) | Low | `_specialty_key` separates Ability id and detail with `/`, which catalog ids cannot contain (built: `armarius/port/creation.py`, `test_pack_entries_may_reference_shipped_and_other_pack_entries`) |
| B3 seat wire to core | E, T | Seat sends a prefixed id as a record, seat, request, copy, choice or rule id, or sends malformed `a:b:c` / path chars (B) | Medium | Wire models keep non-catalog ids as `PlainId` (refusing `:`) and validate catalog ids with `CatalogIdStr`; Commands still require the id to exist in the loaded `Catalog` (built: `armarius/remote/protocol.py`, `test_prefixed_catalog_ids_cross_the_wire_while_record_ids_refuse_colons`) |
| B4 saga to core | D | Removing a pack breaks reopening or editing a saga that saved its entries (A) | Medium | Catalog ids live in record JSON bodies validated by `check_catalog_id`; missing Abilities, Virtues, Flaws and Spells stay saved and render on sheets by prefixed id as `"Not in the catalog"`, missing Virtues/Flaws appear in `Breakdown.unknown`, creation checks report missing Houses/kinds/budgets without echoing unknown ids over the wire, and edits keep already-saved missing ids while refusing new ones (built: `armarius/records.py`, `armarius/port/views.py`, `armarius/commands/edits.py`, `test_saga_whose_pack_is_gone_reopens_with_entries_listed_as_not_in_catalog`) |

## 6. Residual risks

- **Pack citations and `verified` flag:** a homebrew pack author sets the `book`, `page` and `verified` fields on their own entries. A dishonest author could mark a homebrew entry `verified: true` or name a real book; every pack entry's `source_id` still carries its `<pack>:` prefix so the app and storyguide can tell it apart from shipped entries.
- **Shared state and circumstance names:** `Character.states` (offered by `may_enter`) and `circumstance` claims remain unprefixed plain ids so packs can interact with shipped states (such as `berserk`). Two packs defining the same plain state name share it on a character holding both entries.
- **Catalog presence probing by seats:** a seat permitted to act on a character can learn whether a prefixed catalog id is loaded on the host from acceptance vs `"The catalog has no such ..."` refusal. Loaded catalogs and packs are table-wide game rules, not Secrets.
- **Pack replacement under the same name:** unloading one pack named `mypack` and later loading a different pack also named `mypack` rebinds any saved `mypack:<name>` ids in a saga to the new pack's entries.
- **Ignored non-JSON files:** files inside a pack folder whose names do not end in `.json` are not read, though they are still checked for containment and counted against `max_files`.
