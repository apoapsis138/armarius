---
status: accepted
---

# An export versions its envelope; its body migrates with the save

An export (a record, a whole saga, a content pack or an overlay) said it was an Armarius export (`format`) and which app wrote it (`app_version`), but not which shape it was in. Eighteen content packs ship in that format, and the keys around the saga have grown release by release (`links`, `stubs`, `generated`, `variants`, `homes`, `replaces`, `overlay`, `base`, `introduction`). The saga inside is the save's own Saga schema, already brought up to date record by record as it loads (ADR 0007, 0039, 0041).

So an export carries `format_version`, a whole number, and it covers the envelope only:

- **What it versions.** The keys around the `saga` body. The body keeps migrating through the save's load-time migrations, so one schema has one migration path.
- **When it goes up.** Only when an older copy of the app would misread the file: an envelope key renamed or removed, a key's meaning changed, or a new key an older app must not ignore (as `overlay` was). A purely optional key doesn't raise it. Today's shape is 1.
- **Newer is refused.** An export whose `format_version` is above what the app knows is refused with a message to update Armarius. `app_version` stays information only: a newer one alone imports as before.
- **Older is upgraded.** `transfer.read`, the one way every export comes in, walks a chain of steps, one per version, each taking the envelope from n to n + 1, oldest first. It is empty while the format is at 1.
- **Missing or malformed.** No field (every export made before it), or the older `ars-magica-manager-export` label, reads as 1. A value that isn't a whole number of 1 or more is refused as an incomplete export.

`docs/export-format.md` describes the envelope key by key.

## Consequences

The upgrade chain only grows: a step is never removed, since an old export may still need it.

## Considered options

- **Version the whole file, body included:** every new record field would raise the number, and the saga's shape would have two migration paths, the save's and the export's.
- **No version, a tolerant reader only:** an older app can't tell a file it would misread from one it can read, as an overlay pack shows.
- **Refuse on a newer `app_version`:** refuses files nothing stops it reading.
