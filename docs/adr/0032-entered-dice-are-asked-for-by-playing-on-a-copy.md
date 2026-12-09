---
status: accepted
---

# Entered dice are asked for by playing on a copy

When a person rolls a fight's dice at the table and enters them, the app can't know in advance how many dice a blow needs: a stress die's 1 is rolled again and doubled, a first 0 calls for botch dice (DE p. 7), and which rolls happen at all depends on earlier ones. So a blow is played with a source of chance that gives out the faces entered so far (`entered_dice.EnteringDice`) and stops with `NeedDie` at the first die it lacks, saying which die and why. The form asks for that one face and plays again from the start with one more.

Each try is played on a copy of the saga (`copy.deepcopy`), never the saga itself. Once a try needs no more dice, the blow is played once on the real saga with the same faces, and only then does anything change: wounds, Fatigue, the order, the chronicle. Stopping part way, by cancelling a die prompt, leaves the saga exactly as it was.

## Considered options

- **Reorder every rule so its dice come before its changes, and replay on the saga itself:** the spec's first plan. It needs an audit of every rolling module and a rewrite of the fight rules, which tire a charger, wound, split groups and move the order between one roll and the next. A slip leaves a half-made change on a stopped roll.
- **Ask for every face up front:** impossible, since the number of dice depends on the faces.

## Consequences

- The rules stay as they are; they take any source of chance (Strategy), and the recording source (Decorator) wraps the entering one as it wraps any other.
- A try costs a copy of the saga: about 1 ms for a small saga and 43 ms for the largest saved so far, once per die entered.
- Dice-made helpers (`rules.dice`) tell the source each throw's part ("stress die", "a 1: roll again and double", "a 0: botch die 1 of 2"), and a rule may tell it whose roll comes next (`dice.rolling`), so the prompt can say what to throw.
- Only d10s are asked for. A draw that is no die anyone throws, such as a tie broken by chance, is settled the same way every time.
- The same approach can serve the other rolling forms (the rest of "Who rolls the dice") without auditing them first.

## Amendment: one wrapper for the other forms

Every rolling form outside a fight goes through one wrapper, `table_rolls.rolled(saga, build)`. The form gives a build: a function that makes the form against a given saga and source of chance, looking its records up by id or place so the build works as well on a copy. The wrapper adds the Dice choice beside the form's fields, plays the trial on a copy with the faces so far, and asks for each whole die it lacks in one prompt (the face, then a box for each further throw a 1 calls for, then the botch dice a first 0 calls for), rather than die by die as a fight does. The rules tell the source how many botch dice the situation calls for before the stress die is thrown (`taking_botch_dice`), so the prompt can grow its boxes as the faces are typed. A fight keeps its own prompt, die by die, since a blow's dice belong to both sides.

- During a Session the wrapper still offers the choice on the host's computer; the trial writes nothing to the Chronicle, and the real play posts the faces typed, its line ending with who entered them. A Blind roll's dice are the storyguide's to enter. A Remote seat isn't offered the choice: its dice are drawn from the host.
- A form is now a Decorator chain: the form, wrapped by `table_rolls.form` (the Chronicle), wrapped by `rolled` (the choice), its rules drawing from a recording source over the entering one.

## Amendment: tied Initiatives are re-rolled

A fight's tied Initiatives are no longer broken by chance: the tied units re-roll a stress die each (DE p. 394), so the example above of a draw that is no die no longer applies to a fight. Each re-roll is asked for die by die like the first.
