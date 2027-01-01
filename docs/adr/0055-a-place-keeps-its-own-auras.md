---
status: accepted
---

# A Place keeps its own auras, and everything else asks it

Builds on ADR 0015, ADR 0043 and ADR 0048, which stand.

An aura belongs to a spot of ground. A covenant, a laboratory and a clearing in the wood each have one because of where they are, and a storyguide who changes it should change it once.

So a saga keeps **Places**, and a Place alone keeps auras.

- **A Place is a record of its own,** `Place` in `armarius/records.py`: a name, the auras on it in order, and the Place it is inside, if any. The order settles which of two equally strong auras holds sway. A Place has at most one aura of each realm.
- **A covenant stands on one,** by `Covenant.place_id`, and keeps no aura. The host makes that Place with the covenant, by the same name, known to the players if the covenant is, and run by whoever runs it. Handing on the covenant hands on its Place, if the same storyguide runs both. Revealing the covenant leaves its Place as it was.
- **A Place inside another takes its aura from it** unless it has one of its own or is marked mundane. A regio is a Place inside another too, and always has an aura of its own (DE p. 420).
- **An aura may be rated apart for a kind of day, one Calendar entry or one imported event,** in place of its usual rating. A usual rating of 0 is an aura there only on such days.
- **No saga holds a loop of Places.** The store refuses one from a Command, an import and an undo alike, so whatever walks up from a Place always reaches the top.
- **What is hidden is left out, not marked hidden.** A reader who may not know of a Place sees no link to it. One who knows none of its auras sees a Place with none set. Ratings for particular days are for whoever runs the Place alone.

A covenant saved before this is given a Place with no aura set. A saga file changes in its next migration. An export or a season snapshot is upgraded as it is read, and its file is left alone. `armarius/store/covenant_places.py` does all three.

## Considered options

- **An aura on the covenant, and another on each laboratory and regio:** nothing new to keep, but one change of aura would be made in several records, and a roll away from home would have no record to ask.
- **Auras as records of their own, linked to a Place:** they could be asked for by realm, but an aura means nothing apart from its Place, and each would need its own rule for who may read it.
- **One aura to a Place:** simpler, but two realms do hold sway over one spot (DE p. 410), and which of them wins has to be worked out from both.
- **A place in a covenant's own fields, with no record until one is needed:** an older saga would need no migration, but everything that asks for an aura would have two answers to look for.
- **Refusing a loop in the Command alone:** the refusal could be worded better, but an import or an undo could still bring one in.

## Consequences

- Whatever needs an aura is given a Place and asks it. Nothing copies a rating to keep.
- A Place can't be deleted while a covenant stands on it or another Place is inside it. The refusal names only what the asker may know of.
- A known covenant shown with no Place has a hidden one. That much can't be kept back.
- An older Armarius refuses a saga, an export or a season snapshot written with Places, as it does anything from a newer one.
