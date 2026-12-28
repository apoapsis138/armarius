---
status: accepted
---

# A saga is one SQLite file, with its Pictures beside it

Supersedes ADR 0004, ADR 0005, ADR 0012 and ADR 0041. Keeps ADR 0029.

A 5.x saga is one JSON file of flat record lists linked by id (ADR 0004), and every copy that saves it runs a three-way merge against what is on disk (ADR 0005). The merge exists because two processes, the desktop and the Remote seats listener, each hold the saga and each save it whole. Once one writer owns the saga (ADR 0048), nothing is left to merge, and a JSON file written whole gives no step of its own to a crash: a save is all of it or none.

So in Armarius 6 a saga is one SQLite file, `<saga>.armarius`, and its schema is a hybrid:

- **A table per record kind.** Its typed columns are the record's id, kind, owner, season, its `version`, and every link to another saga record, held by foreign keys. References to authored catalog entries (such as a character's `virtues_and_flaws`) stay in the JSON body so entries from unloaded supplements or packs are kept and shown as unknown rather than refused by a foreign key.
- **One JSON body per record** for its inner detail, checked against the record's schema at the store's door on every write and every read.
- **A field goes in a column** when the database must enforce it or the app searches by it; anything else stays in the body. The first converted slice decides which links need columns.
- **Schema changes are migrations** keyed by `PRAGMA user_version`, each one run in one transaction. A file whose `user_version` is newer than the app knows is refused, unopened, with a message.
- **The store is a Repository.** The rest of the core asks it for records and never sees a table, so a field can move from body to column without touching a rule.
- **Each change is one transaction** (ADR 0048), so a crash leaves the saga as it was before the change or after it.
- **A whole saga still exports and imports as JSON**, through the same checks at the door as any file coming in.

Pictures stay files beside the saga, one folder per kind, each named by the hash of its bytes, with a size cap per kind, as ADR 0029 has them. Only the store's writer adds one. The saga's rows name them; a missing Picture file is drawn as missing, never a reason to refuse the saga.

A 5.x `.json` saga converts when it is first opened. A frozen copy of the 5.x loader, imported by nothing but the converter, reads it; the converter writes a temporary `.armarius`, checks it, and only then renames it into place and moves the original to `migrated/`. Anything it can't place yet goes to a flagged overflow table rather than being dropped. `tests/test_v5_landing.py` fails until every field a 5.x save can hold has a home in Armarius 6, an overflow entry or a reason it is dropped.

## Considered options

- **Keep one JSON file and the merge:** the format players already have, but the merge, the polling and the lock files are the parts that kept breaking, and they are only needed while two processes save.
- **Full normalization, a table per value:** the database checks everything, at the cost of a migration for every new field of every record. The hybrid gives the database the links and the searches, and leaves the inner detail to the schema check.
- **A document store or an ORM:** another dependency for what the standard library's `sqlite3` and one Repository already give.
- **Pictures as blobs in the file:** one file to copy, but a saga with maps runs to hundreds of megabytes, and every backup copies them again.

## Consequences

- The `.armarius` format and its first `user_version` are a one-way door: every later change to the schema is a migration.
- `sqlite3` is imported by the store alone, and only one module opens a write connection (`tests/test_import_contracts.py`).
- A saga converted to 6 can still be opened by 5.x from the copy in `migrated/`, but a change made in 6 never reaches that copy.
- What a saga's records looked like after an advance is the season snapshot's job (ADR 0048), not the file's.
