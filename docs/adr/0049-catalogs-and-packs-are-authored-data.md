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
- **A homebrew pack loads through the same schema** at runtime (`load_pack`), and a pack that fails it is refused whole, with the field named, rather than half loaded. Each homebrew pack is a folder with one lowercase `pack.json` manifest at its root holding the pack's `name` (a plain id of at most 64 characters) and `format_version` (a whole number starting at 1), and lowercase `.json` entry files holding only `entries`. The root manifest is read first and `format_version` is checked before v1 fields or v1 folder-layout rules, so a parseable newer version is refused whole (`NewerPack`) with a message to update Armarius (as for exports, ADR 0043). Every entry id in a pack carries the pack's name as prefix (`<pack>:<name>`, up to 200 characters in all, parsed by `parse_catalog_id`); an entry without its pack's prefix refuses the whole pack, naming the entry. Books shipped with Armarius stay unprefixed (`load_catalog` refuses prefixed ids), so a pack can never collide with a shipped entry and a saga saves exactly what the file says. A pack entry may reference shipped entries or entries from other loaded packs. When a pack is later removed, a saga that used it still opens: saved entries remain on the record, the character sheet lists missing Abilities, Virtues, Flaws and Spells by prefixed id as not in the catalog, `Breakdown.unknown` lists missing Virtues and Flaws, and creation checks report missing Houses, kinds or budgets without echoing unknown ids over the wire. Pack loading treats the folder as untrusted input ([docs/threat-model-homebrew-packs.md](../threat-model-homebrew-packs.md)): symlinks, junctions, escaping paths and resource-limit breaches are refused before parsing.
- **When the pack `format_version` rises.** It stays at 1 until 6.0.0 ships. After that, any release that adds or changes a key packs may write raises it by one, so an older Armarius says to update instead of calling the new key a mistake. Older packs still load when a change only adds. The lowest version accepted rises only on a breaking change.
- **Each shape is defined once.** The frozen dataclasses in `armarius/catalog/models.py` say what may be written and make every check on it. They import no pydantic. `armarius/catalog/loader.py` reads JSON straight into them, with one step for the places where a file is written another way: an entry's `kind`, a book, page and `verified` flag written beside the rest, and a table row's `at`, `min` and `max`.
- **It replaces ADR 0007 and ADR 0039.** A pack is no longer built by code and imported like a saga export (0007), and a pack that gives a Choice key its catalog entry doesn't declare fails the schema, so a wrong key is refused at its source rather than renamed on load (0039). The 5.x rename table of 0039 is still read, but only by the frozen 5.x reader the converter uses (ADR 0047), so a saga converted from 5.x keeps its Virtue and Flaw choices.
- **Catalogs load as JSON at start-up.** A build-time SQLite catalog with full-text search waits until a benchmark on the finished Definitive Edition catalog shows the load is too slow.

## Considered options

- **Keep the builders:** one place to compute repeated entries, but code that writes data is code that can invent it, and a reviewer has to run it to see what it made.
- **A SQLite catalog built at release:** faster searches, and one more build step and file format, before anything shows the plain load is slow.
- **Ingest every book again at once:** quickest to parity with 5.x, and the way the unverified entries got in.

## Consequences

- The catalog and pack schema is a one-way door: homebrew packs are written against it.
- A saga converted from 5.x may hold supplement data for a book not yet added. It waits in the converter's overflow (ADR 0047) and binds again when its book lands.
- Whether a pack brought in again matches what it brought before by name, rather than adding a second copy (as ADR 0007 decided for 5.x), is decided when the shipped packs come back.
- The rule recipe (ADR 0053) stands: a rule's numbers come from these entries, with their book and page.
