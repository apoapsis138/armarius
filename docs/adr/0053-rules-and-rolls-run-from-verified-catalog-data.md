---
status: accepted
---

# Rules and rolls run from verified catalog data

Supersedes ADR 0044, ADR 0045 and ADR 0046. Builds on ADR 0002, ADR 0003 and ADR 0049, which stand.

Those three ADRs fixed 5.x one layer at a time: an engine of declared sources for every roll's score (ADR 0044), a recipe with one guard listing what still went round it (ADR 0045), and one list of every supplement's rules with the settings that clash (ADR 0046). They kept the principles and carried a good deal of machinery, because the code they were laid over already did each thing several ways. Armarius 6 starts from the principles, with no older way to list, so most of that machinery has nothing to do.

So a rule is data where it can be, and a plain function where it can't:

- **A number is catalog data.** What an entry changes is a `Modifier` on it, a condition it needs is declared beside the `Modifier`, and a printed table is an entry too. Each carries its book, printed page and `verified` flag (ADR 0049). The code never looks an entry up by id to decide what it does.
- **What data can't say has a named handler.** A rule such as a Magical Focus adding the lowest applicable Art again is a function in `armarius/rules/structural.py` that cites its page, and the entry names it. There is one today, and a test holds the count.
- **A total is a function of one frozen `RuleContext`:** the saga, the character, the place, the loaded catalog and the circumstances the roller claims. The caller passes them in. Only the claims have a default, of none, so a total can't be worked out with the catalog or the place forgotten.
- **A total comes back as a `Breakdown` of `Line`s.** A `Line` says which entry or rule added it, how much, its book and page, and the circumstance claimed for it, if any. The `Breakdown` also holds the lines that add botch dice, the ids the catalog lacks, and in words what couldn't be counted. No total is a bare number, so any figure on a sheet or a roll can be traced to its page.
- **A roll is a Command** (ADR 0048). `RollCommand` in `armarius/commands/rolling.py` is a Template Method: each kind of roll gives its `terms`, and the base class checks the claims, throws and answers. A roll carries what was chosen, never a figure, so a seat can't send a total of its own.
- **One function throws a die.** `roll` in `armarius/rules/rolls.py` takes the `Breakdown`, the saga and the writer's `DieSource`, which a test replaces with dice it chooses. The `Roll` it returns is a Value Object that works out its total, botch and outcome from what it holds.
- **One rules function makes each kind of change to a record,** and a Command calls it.
- **A rule a saga can switch is in one list,** `OPTIONS` in `armarius/rules/options.py`, with its name, its citation and whether it starts on. The saga saves only the choices made. The rules function that works the rule out asks `is_on` first, so switched off it has no effect anywhere.
- **The Definitive Edition comes first.** Its rule settles a subject. A supplement's rule counts only while its book is in play for the saga, and goes further only where the Definitive Edition touched the subject without settling it. No supplement is loaded yet; how two books' rules on one subject are settled is decided with the first book that needs it.

`tests/test_catalog_gate.py` holds the data to this. The shipped catalog loads with no supplement and every entry verified, no catalog id is written in `armarius/rules/`, every fact an entry declares is read by a rule and is on more than one entry, and every circumstance is on a total some roll can claim.

## Considered options

- **Keep the three ADRs and note what changed:** a reader would have to know which half of each still holds, and they name modules and guards that are gone.
- **Declared sources per roll kind, as in ADR 0044:** a registry earns its place when many callers each add up a different subset. Here a total has one function, and what varies is already data on the entries.
- **One guard with a list by family of what goes round the recipe, as in ADR 0045:** useful while old rules move over, and an open invitation once none are left. The gate has no such list.
- **Every switch, subject and clash of ADR 0046 now:** it settles arguments between supplements that aren't loaded. The list keeps the one shape they will need, a rule with a citation and a default.
- **A rules language in the data, able to express anything:** no handlers at all, and a second programming language to test and explain for the sake of one rule.

## Consequences

- Adding an entry that does what others do is a data change with a page to check, and no code.
- An effect of a new shape needs a new field on `Modifier`, or a handler, and a reason why data can't say it.
- Correcting a figure means correcting the catalog, and every total that uses it follows.
- A shipped entry without its page is refused. A choice of the app's own, which no book prints, is a switch with no citation.
