---
status: superseded
---

# A value outside its set is repaired on load

Status: Superseded by [ADR 0047](0047-a-saga-is-one-sqlite-file-with-its-pictures-beside-it.md):
a stray word is refused at the store's door, with the record named, and nothing is reset.

Amends ADR 0012. A field with a fixed set of values is typed as a `Literal`, and the check after building refused any other word, so one stray word (hand-edited, from a newer copy of the app whose set has grown, or from a bug since fixed) stopped the whole saga from opening. As more fields are typed, more saves could be lost that way.

So a check that isn't strict now repairs such a word instead of refusing it (`shapes.check_built`):

- **What is reset:** a text value outside its field's `Literal` set, in a record, a list or the values of a dict. The word becomes the field's default if that is in the set, else the set's first value. A dict key outside its set drops its entry, since no other key can stand in for it (a bruise of an unknown severity is not a Light one). A value of the wrong kind (a number where a word belongs), even under such a key, and anything else wrong is still refused.
- **After the migrations:** the check runs after every `from_dict`, so an old word the app still knows (a retired story status) is rewritten to its current meaning first, and only words it doesn't know are reset.
- **Strict still refuses:** data from another computer is checked strictly and refused, so a Remote seat can't use the repair to put a default into the saga. The check before a save is strict too: a bad word there is the code's own, and a reset would hide the bug.
- **Always reported:** each reset is collected as the record by name, the field, the old word and the new. The desktop shows them in one note once the saga is on show, as "Saved by a newer Armarius" does; a headless host prints them to its log; a pack import, a record import and a record update list them in their summary. The reset value is written at the next save, like any edit.

A sound saga pays nothing extra: the walk only repairs when it meets a refusal, then walks again.

## Considered options

- **Refuse, as before:** safe, but a word the user can't see or fix in the app loses the whole saga.
- **Keep the stray word as it is:** the rest of the app then meets a value its code doesn't handle, which is what typing the field rules out.
- **Guess the word meant (the nearest in the set):** a guess can be wrong without anyone noticing; a default, reported, is plainly a default.
