---
status: accepted
---

# Handouts are live pages with Reads and Edits

A Handout is one kind of page kept in the saga: its title, Stationery, text, pictures, finder, place and Story as before, plus its **owner** (the storyguide, written as no one, or a Player), its **grants** (for each Player, **Reads** or **Edits**) and an optional **about** character. Whoever may read it reads it as it is now, so a change its owner or an editor saves reaches every reader. This supersedes ADR 0020's frozen Show copy and the dated copies a Show again adds; ADR 0021 still holds for the markup and the Stationery.

Who may do what is one rule in the core (`handout_access`), asked by the host's own window, by `viewing` and by `seat_view`:

- the owner and each Player with Edits change it;
- the owner, Edits, Reads and the storyguide (the host's, or a Storyguide-role Player) read it; no one else gets it at all, not even that it exists;
- only the owner Shares it (changes the grants) and deletes it.

Handouts live in the saga, so the host writes them alone (Single Writer, ADR 0014). A seat asks for a Handout change as for any record (ADR 0010): the record as its Seat view had it and as the Player left it, merged three ways onto the host's, the later save kept and the overlap reported to whoever saved it. A seat holds only the Handouts it may read, and of their grants only its own (the owner's seat, all of them), so the merge puts back what it couldn't see. Sharing while a Session is Under way also writes a "handout shared" Chronicle entry for those newly given Reads or Edits.

Pattern: Protection Proxy, the one rule in front of every reader and writer; the seat's ask is the Remote Proxy and Command it already was for records; readers follow a change by the saga's change push (Observer).

## Considered options

- **Frozen copies (as before):** simple, but a copy goes stale as the troupe learns more, every Show again adds another, and no player can keep a page of their own.
- **Live, with one switch (shown or not):** fewer choices, but no way to let a player change a page, and no page shared by some Players and not others.
- **Foundry's four levels (None, Limited, Observer, Owner):** "Limited" (the title alone) has no use here, and a level per page for everyone at once is less clear than choosing each Player.

## Consequences

- A Handout gains `owner`, `grants` and `about`, each empty by default; no migration, since no saga has used Handouts in play.
- A storyguide's written Handouts still travel in packs (`packs.handouts_of`), their grants left behind; a Player's Handouts never do, as the Players never do.
- The storyguide reads every Handout, a Player's included, and the page tells the Player so.
- A Show gives Reads on a storyguide's Handout to those it reaches: the written Handout shown, or one it makes of a record or picture (its `source`), which keeps each Show's given Secrets and whom it reached (`shows`); Withdraw takes back the Reads its Show gave. Frozen copies are retired: the files an older Show left are no longer read, and its Chronicle entry reads by title alone.
- A record Handout's own record is held by its readers' seats even when the troupe doesn't know it, so it can be drawn for them; the record's pages still read it as unknown.
- Record and picture Handouts never travel in an export or pack.
- The Remote seats threat model's rows for Handouts, at boundary B3, list the host's refusals.
