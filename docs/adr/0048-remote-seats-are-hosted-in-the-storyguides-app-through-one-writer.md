---
status: accepted
---

# Remote seats are hosted in the storyguide's app, through one writer

Supersedes ADR 0010, ADR 0011, ADR 0014, ADR 0017, ADR 0019, ADR 0022 and ADR 0042. Restates the security decisions of ADR 0013, ADR 0015 and ADR 0028, which stand.

In 5.x the Remote seats listener is a process of its own beside the desktop, each with its own copy of the saga. A seat's change is merged onto the host's full record (ADR 0010), the desktop saves through a store that hides which copy it has (ADR 0011), a remote storyguide's season advance is folded back by the same merge (ADR 0014), and a headless host keeps its key in a file and follows the newest container image (ADR 0022, ADR 0042). Most of the hosting bugs lived in that seam: two copies, file polling, lock files and merges. Headless hosting is no longer offered.

So Armarius 6 hosts Remote seats inside the storyguide's own app, and every change goes through one writer:

- **A change is a Command:** a frozen dataclass naming the change, who asks for it, and the `version` of each record it read. The desktop asks all of a change's questions first, then submits one Command, so no dialog is open while a change is written.
- **One single-writer executor** (an Active Object) owns the only write connection and runs each Command in one transaction. In it the writer checks the actor's permission and, for a seat, that it hasn't been revoked; checks the version of every record the Command read; applies the change; writes the Diary entry; and bumps the version of each record it wrote and the saga's change counter. It then sends a "these records changed" event, which reaches the desktop as a Qt signal and each seat as a message.
- **A Command conflicts only when a record it read has changed since** (an optimistic lock per record). An edit to some other record never makes it conflict; a seat's permission is checked apart from that, when the Command is applied. A move of the date and its Undo read the whole saga, so they check the whole saga.
- **The saga-wide change counter** orders the Diary and the change events and tells Undo what changed after a move of the date. It is never the conflict check for an ordinary Command.
- **The listener runs on a thread of its own with asyncio** and never touches Qt. A seat's message is size-checked before it is parsed, decoded and authenticated, and handed to the writer as a Command; the answer goes back to the seat. A Command from a seat revoked while it waited never applies.
- **What a seat reads goes through one seat-view read model.** It, and each Command's permission rule, are written before the listener is.
- **Undo Advance restores a snapshot of the game state.** Before each move of the date (Advance, Advance Season or Set date) the writer captures a Memento: the saga's own fields, its records, their overflow and the list of pictures. It leaves out the Diary, who has been admitted or revoked, and the version numbers, which an Undo must not turn back. The Memento is a JSON file beside the saga, `<saga>.season-undo.json`, staged before the move commits and put in place after, so a move that fails leaves the last one as it was. If it can't be put in place, the move stands, the last Memento is removed and the move can't be undone. Only the last move can be: the saga keeps the change counter of the move that can be undone, written in that move's own transaction and cleared by its Undo, so a Memento that couldn't be replaced or removed is refused, and so is any Undo once the saga's date isn't the one that move left. If records changed after the move, Undo lists them and restores the snapshot, discarding them, only once the storyguide confirms; the confirmation checks the counter again, so a change that lands while the warning is open is listed rather than lost. The restore is one transaction, and every record it puts back is stamped with a new `change_counter`, which only goes up, so whatever read a record before the Undo conflicts. The Diary is never reversed: the Undo is one more entry in it.
- **No headless host.** Hosting is a button in the storyguide's app. There is no server image, no key file and no unattended update.

What carries across unchanged:

- **The wire.** `remote/secure.py`'s `Wire` is the transport port: TLS 1.3 only, the host's pin checked with `compare_digest` before anything is sent, and the length checked before every read. The host's key stays in the keychain (ADR 0009). Invites from 5.x are not honoured: each player is sent a fresh one.
- **Passcodes** (ADR 0013): a passcode never crosses the internet. A player's app proves it, bound to the pin, and a change of passcode sends only its scrambled form and salt. A forgotten passcode is reset by the storyguide, out of band.
- **Who reads what** (ADR 0014 and ADR 0015): the Storyguide role lives on the Player record and only the host grants it. A storyguide at a seat changes records, moves the date and undoes the last move, as a Command through the same writer and the same permission rules. Each storyguide reads only their own records and unassigned ones; a seat's Undo goes to the host whenever another storyguide changed records after the move. The host's own window keeps who may join and as what, and deleting the saga.
- **Ids** (ADR 0028): every id coming in is a plain id, checked at the door before anything is built, and an id that becomes a path is checked again against its folder.

## Considered options

- **Keep the listener in its own process:** it isolates the parser from the desktop, but it needs a second copy of the saga and the merge to reconcile it, which is the seam this replaces. The parser is hardened instead: limits before parsing, a fuzzed decoder, and no work before the TLS handshake and the pin.
- **A pre-authentication child process:** isolation for the riskiest bytes only, at the cost of a process to start, watch and update. Not for 6.0.0.
- **qasync or QtAsyncio:** one loop for Qt and the network, but a slow seat could then stall the window. The listener's thread never touches Qt.
- **Refuse a Command whenever the saga changed:** simple, but every seat's edit would refuse the storyguide's open dialog.
- **A per-Command undo journal:** finer than a move of the date, and another store to keep in step. Season Undo is what 5.x players use.

## Consequences

- The listener loses its process isolation from the window. The Remote seats threat model is written again for the in-process host, with the residual risk of in-process parsing recorded, and the list of what a seat must never see carried across as its requirement.
- Hosting needs the storyguide's app open; a troupe that played through a headless host plays while the storyguide hosts.
- The single writer is modelled before it is built, and its invariants are checked: one write transaction at a time, a revoked seat's queued Command never applies, a Command whose read records changed never applies, a change to another record never refuses one, and Undo never discards a change the storyguide wasn't shown.
