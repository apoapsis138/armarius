---
status: accepted
---

# Catalogs and packs are authored data

In 5.x a Tribunal or region book is a Python builder under `book_packs/` that writes a pack file, and the catalogs grew by bulk ingestion of forty-odd books. Entries were never uniformly checked against their pages, and a builder can compute a list the book never printed.

So in Armarius 6 the catalogs and the Tribunal and region packs are written as data, not code:

- **Each catalog and pack is a JSON or YAML file** checked against one schema when it loads. There are no builders.
- **Every shipped entry carries its book, printed page and a `verified` flag.** CI fails on an entry without them.
- **The schema is proven on one real slice** of the Definitive Edition before any bulk entry is written.
- **The Definitive Edition comes first.** It must pass with no supplement loaded. Supplements and the shipped packs come back afterwards, a book at a time, each entry verified.
- **Every rule a book adds can be turned off** for a saga, and turning it off removes all its effects (ADR 0053).
- **A Content pack goes through the same schema** (`read_pack`), and a pack that fails it is refused whole, with the field named, rather than half loaded. Each Content pack is a folder with one lowercase `pack.json` manifest at its root holding the pack's `name` (a plain id of at most 64 characters) and `format_version` (a whole number starting at 1), and lowercase `.json` entry files holding only `entries`. The root manifest is read first and `format_version` is checked before v1 fields or v1 folder-layout rules, so a parseable newer version is refused whole (`NewerPack`) with a message to update Armarius (as for exports, ADR 0043). Every entry id in a pack carries the pack's name as prefix (`<pack>:<name>`, up to 200 characters in all, parsed by `parse_catalog_id`); an entry without its pack's prefix refuses the whole pack, naming the entry. Books shipped with Armarius stay unprefixed (`load_catalog` refuses prefixed ids), so a pack can never collide with a shipped entry and a saga saves exactly what the file says. A pack entry may reference shipped entries or entries from other packs the saga has. Pack loading treats the folder as untrusted input ([docs/threat-model-content-packs.md](../threat-model-content-packs.md)): symlinks, junctions, escaping paths and resource-limit breaches are refused before parsing.
- **A pack is copied into the saga, not read from its folder.** Bringing one in keeps its entries in the saga as House rules of one Saga source, each as it is and as it was delivered. The saga never reads the folder again, so it opens the same wherever it goes, and its export, its season snapshot and its Remote seats need nothing beside it. The saga's catalog is the shipped books with its sources in play added, built by one function (`saga_catalog`) that runs the pack's checks again on what the saga kept.
- **A source is put in or out of play whole.** While it is out of play its entries can't be chosen and do nothing, and a character who has one keeps it. A source that no longer passes the checks, after an update to the app, is out of play with the reason, and the saga still opens. It can't be removed while a character has an entry from it.
- **A Saga source is shared as one file.** A Content pack file is one JSON object: `format` (`armarius-pack`) and `format_version`, always first and in that order, then the source's lasting `id`, its `name` (the prefix of its entry ids), `title`, `abbreviation`, `needs` (the `id`, `name` and `title` of each other source its entries use) and `entries`. It shares `format_version` with a pack's folder and goes through the same checks. It holds nothing else the saga keeps. The `id` is the source's own, `source-` and 32 random hex digits, and whoever takes the file in keeps it. A name is unique only in one saga, so entries take the prefix that source has where they arrive, and those of a needed source are found by its `id`; a file whose needed source isn't there is refused.
- **A pack brought in again is matched by its lasting id, or by its name if it is a folder,** which has no id. A file that comes back to the saga that wrote it is an update too: each entry written there that differs is asked about, and stays the saga's own. Re-importing merges each entry three ways against its last delivered copy: untouched entries take updates (carrying a renamed source's title), locally edited entries stay as edited when the pack didn't change them, conflicts ask field-by-field between **Keep saga's** (default) and **Take pack's** (advancing `delivered` either way), entries whose id was deleted or moved out stay deleted, entries gone from the pack stay in the saga as local rules (`delivered = None`), and local entries colliding on id with a folder's, or updates that no longer fit what a character holds are refused.
- **When the pack `format_version` rises.** It stays at 1 until 6.0.0 ships. After that, any release that adds or changes a key packs may write raises it by one, so an older Armarius says to update instead of calling the new key a mistake. Older packs still load when a change only adds. The lowest version accepted rises only on a breaking change.
- **Each shape is defined once.** The frozen dataclasses in `armarius/catalog/`, one module to a family, say what may be written and make every check on it. They import nothing from pydantic. `armarius/catalog/reading.py` does, and reads JSON straight into them, with one step for the places where a file is written another way: an entry's `kind`, a book, page and `verified` flag written beside the rest, and a table row's `at`, `min` and `max`.
- **It replaces ADR 0007 and ADR 0039.** A pack is no longer built by code and imported like a saga export (0007), and a pack that gives a Choice key its catalog entry doesn't declare fails the schema, so a wrong key is refused at its source rather than renamed on load (0039). The 5.x rename table of 0039 is still read, but only by the frozen 5.x reader the converter uses (ADR 0047), so a saga converted from 5.x keeps its Virtue and Flaw choices.
- **Catalogs load as JSON at start-up.** A build-time SQLite catalog with full-text search waits until a benchmark on the finished Definitive Edition catalog shows the load is too slow.

## Considered options

- **Read each pack from its folder every time:** a mended pack would reach every saga at once, but a saga would then play differently on each computer and break when a folder moved, and a pack changed by someone else would change a saga unasked.
- **Keep the builders:** one place to compute repeated entries, but code that writes data is code that can invent it, and a reviewer has to run it to see what it made.
- **A SQLite catalog built at release:** faster searches, and one more build step and file format, before anything shows the plain load is slow.
- **Ingest every book again at once:** quickest to parity with 5.x, and the way the unverified entries got in.

## Consequences

- The catalog and pack schema is a one-way door: Content packs are written against it. So are the one-file format and its lasting id, since files are passed around and must open in later versions.
- A saga converted from 5.x may hold supplement data for a book not yet added. It waits in the converter's overflow (ADR 0047) and binds again when its book lands.
- Two pack folders by different authors with one name count as one pack, and the second is offered in place of the first.
- A mistake mended in a pack reaches a saga only when the pack is brought in again.
- The rule recipe (ADR 0053) stands: a rule's numbers come from these entries, with their book and page.
