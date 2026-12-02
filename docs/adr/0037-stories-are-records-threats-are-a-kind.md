---
status: accepted
---

# Stories are records; threats are a kind

A saga's tales, threats and opportunities are one kind of record, a **story**: a neighbour record of the kind `"story"` in `saga.neighbours`. What a story is about is its **story kind** (`story_kinds.KINDS`: Tale, Threat, Opportunity), which gives its lead's label and its stages' words and outcomes. How its stages come is its **movement**: it waits for the troupe, or moves on its own by dates, along a track or by an omen count. Stages, the clock, due, Delay or Hasten, threat clocks and Needs You work for every story moving on its own, whatever its kind.

A threat was a neighbour kind of its own. An older save's threat loads as a story of the kind Threat (`story_kinds.moved_threat`, called by `Neighbour.from_dict` and on a pack's import): its "moves" becomes its movement, its "antagonist" its lead. The move is idempotent, so a story already moved is left alone, and the saga is written in the new shape the next time it is saved.

Stories are kept apart from the neighbours wherever a neighbour is listed or chosen: the Region's Neighbours, its New Neighbour kinds, the ruler, liege and member pickers (`neighbours.listed`, `neighbours.offered`). The Region lists them in a Stories chapter of their own, with a filter bar by kind and state (`story_filter`, `page_lists.REGION_STORIES`), and New Story and Edit Story are their own forms (`forms/story.py`).

## Considered options

- **A story as a covenant Diary entry, with a separate threat record** (as open stories and threats were): a tale and a threat about the same thing were two records that had to be linked and kept in step, and only a threat had stages.
- **A new list on the saga (`saga.stories`)**: the cleanest shape, but every reference to a threat (Diary entries, triggers, packs, links, Remote seats' record edits) would move to a new list, and a save would need a second migration of its references.
- **A neighbour kind (chosen)**: a story keeps everything a threat had (its page, Diary, roll tables, links, the host's writes and a Remote seat's record edits, ADR 0010 and 0014) with no new list; the cost is that each place listing or choosing neighbours must leave stories out.

## Consequences

- A story is saved in `saga.neighbours` with `details` holding `story_kind`, `movement` and `lead` beside its stages; the old `"threat"` key lives on only in the move and in reading a pack's raw records.
- A kind is one entry in `story_kinds.KINDS`; a fourth kind adds no class.
- A list or picker of neighbours goes through `neighbours.listed` (records) or `neighbours.offered` (kinds), so stories stay out of it; a guard test checks the Region's groups and New Neighbour's kinds.
- A story's form hides a neighbour's ruler, liege, realm and place, and it has no attitude.
