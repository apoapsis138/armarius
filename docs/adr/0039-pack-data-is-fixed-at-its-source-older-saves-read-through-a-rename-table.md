---
status: superseded
---

# Pack data is fixed at its source; older saves are read through a rename table

Status: Superseded by [ADR 0049](0049-catalogs-and-packs-are-authored-data.md):
the pack schema refuses an undeclared Choice key, and the rename table is
read only by the 5.x reader the converter uses.

Shipped packs gave Virtues, Flaws and Qualities values under Choice keys their catalog entry doesn't declare: free-text notes as `detail` on entries that take none, creature powers as `power` on Qualities that declared nothing, and keys such as Improved Attack's `detail` where its effect reads `weapon`. A misnamed key is silent: the effect finds nothing and the bonus is lost, and a note nothing declares is never shown.

So each is fixed where it was made. The catalog declares the Choice the books print (a free-text `detail`, or a Quality's `power` like its Virtue twin's), the pack sources give each value under its declared key, and the packs are rebuilt. A test refuses any undeclared key a shipped pack gives. A saga that already brought in an older pack is read through `traits.RENAMED_PARAMS`, a table of old key to declared key per entry, applied in `VirtueFlawInstance.from_dict`, so it heals the next time it opens; the rename only moves a value when the declared key is empty.

It is the tolerant-reader pattern: the current shape is written, older shapes are still read, in one place every saga passes on load.

## Considered options

- **Fix only at load:** every saga would heal, but the shipped data would stay wrong for good, every new pack builder would copy it, and the test could never be strict.
- **Fix only the pack sources:** the packs would be right, but every saga that already imported one would keep its lost effects until the character was rebuilt by hand.
- **Let any Virtue or Flaw take a `detail` without declaring it (as a covenant Boon or Hook does):** fewer catalog edits, but a stray `detail` on an entry whose effect reads another key would pass unnoticed, which is how the effects were lost.

## Consequences

- `RENAMED_PARAMS` only grows when a shipped pack once saved a wrong key; it is never pruned, since an old saga may still hold one.
