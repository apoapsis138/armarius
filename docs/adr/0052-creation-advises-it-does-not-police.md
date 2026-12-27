---
status: accepted
---

# Creation advises, it does not police

The book makes a character in steps, each with a budget or a limit: seven points of Characteristics, so many experience points, ten points of Virtues. An app can hold a player to every one as they go, or it can add them up and say where they stand. Troupes bend these rules more than any others, and a character part-way through is over one budget and under another most of the time, so refusing each choice that doesn't add up yet would dictate the order of the steps and stop every saga with a house rule.

So creation advises, for characters now and for covenants and laboratories later:

- **Each step has a check, and a check says one of four things.** `✔`, the step is done. `✘`, something the book says must be so isn't, which includes a choice left empty in a step already begun. `○`, nobody has got to it yet. `☞`, advice, for what the book says should be so, for points left in a step already begun, and for a ruling only a storyguide can have made, such as experience no step paid for. Points left to spend never show `✔`. Each comes with words and with the book and page it is printed on, or with its points as a `Breakdown` (ADR 0003).
- **What goes over is saved and marked.** Buying a Characteristic the points don't cover keeps the score and marks the step `✘`. The steps go in any order.
- **A saga may be strict.** The rule switch "Enforce creation rules strictly" (ADR 0053) is off until a storyguide turns it on. In a strict saga a character with a `✘` or a `○` can't go In Play. `☞` never holds anyone back, in any saga, and neither do points left to spend, whatever their mark: whoever moves the character is told what is unspent and asked first. Nothing else changes while they are In Creation.
- **Some things are always refused**, because there is nothing to save or nobody to save it for: a change its sender may not make, a step that isn't open to that type of character, a choice with no meaning, such as an id that names nothing, and a step of creation for a character already In Play.
- **A hard limit the book prints on a value is refused for everyone**, in creation and after it, by a storyguide's edit too. A Characteristic is from -3 to +3 (DE p. 48), so no character is saved with another. What Virtues, Flaws and childhood change is worked out on top. Budgets, and how many of something may be chosen, are not such limits: going over one is still saved and marked. A later limit of this kind goes here with its page and needs no decision of its own.
- **Marks are worked out, never saved.** A check reads the record as it stands, so an edit by the storyguide's hand is priced like anything else, and taking away what paid for a score leaves the step marked. The checks stop once a character is In Play.

A character is In Creation or In Play, one saved field and a guard. A storyguide says a character is In Creation, by an ordinary edit. Only finishing moves one In Play, whoever asks, since that is when the checks are read and each effect of finishing runs. Whoever plays or runs the character may finish.

What creation counts is closed to a player's plain edit: they change it by a Command that knows its price. Such an edit is refused, not quietly undone, so that they know. The storyguide's edit stays open, to draft someone quickly or to make a ruling.

The checks, and then the effects, are an open, ordered list of plain functions over whatever is being made, and one function runs it. A feature adds a step to the list without touching the Command.

## Considered options

- **Refuse what breaks a rule:** a character would be right at every moment, but the steps would have to go in one order, a storyguide's ruling would need a way round each refusal, and lowering one score to raise another would depend on which came first.
- **Strict until switched off,** as the book's other rules are (ADR 0053): a rule switch turns off one rule, and this one says what the app does about all of creation's. A troupe that wants to be held to them can say so.
- **Save each mark with the character:** cheaper to show, and wrong as soon as anything it was worked out from changed.
- **Let the storyguide's edit move a character In Play:** one Command fewer, but it would skip the effects of finishing and walk round the switch they turned on. A storyguide who wants an unfinished character In Play leaves the switch off.

## Consequences

- A check must cite its page, and must know whether the book says "must" or "should": the mark follows from that, not from how much it matters.
- A check is given only what whoever plays the character may read, whoever asks, since its words are sent to them.
- A character can be In Play and break the book's rules, and nothing afterwards may take for granted that they don't.
- Finishing runs its effects again after a character is moved back, so each effect guards itself against doubling.
- `tests/test_creation_experience.py` holds that every overspend is marked and that a strict saga holds back whoever has one. A step that adds a budget widens that test.
