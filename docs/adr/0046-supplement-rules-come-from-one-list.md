---
status: superseded
---

# Supplement rules come from one list

Status: Superseded by [ADR 0053](0053-rules-and-rolls-run-from-verified-catalog-data.md)

A supplement's rule was switched by asking for its book wherever the rule ran: a rules module called `rules_apply` for Art & Academe, another for Transforming Mythic Europe, each with its own idea of when a book's rule applies. The optional rules list said only a label and a book, so nothing could tell which subject a rule settled, whether it replaced the Definitive Edition's rule or added to it, or which two rules clashed.

So supplement rules come from one list, `rules/options.py`:

- **The Definitive Edition comes first.** Its rule settles a subject unless a supplement's replacement on it is on.
- **Every entry names its subject, kind and family.** A subject is a key in `SUBJECTS`, which cites the Definitive Edition's own rule on it, or nothing where it is silent. The kind says whether the rule adds, extends or replaces.
- **In play means all on.** A book in play turns on all its rules, replacements included. A rule its book calls an Optional Rule (`optional=True`) starts off, and so do the app's own readings.
- **Older saves keep their choices.** A save from before rules started on loads with each rule in `_LEGACY_OPT_IN`, of a book already in play, off unless it was saved on. A rule listed since keeps its default, so it needs no migration.
- **Only a book's own alternatives turn each other off.** Picking a rule turns off the other switches of its book on the same subject. Another book's rule stays on.
- **A book's rules switch as one system.** Entries sharing a `system` are one switch, saved under the system's key, so Art & Academe's injuries and disease are on or off together.
- **Neither until settled.** Where clashing rules on one subject are both on (two replacements, one book's two alternatives, or two books' rules that each add), neither applies until the troupe turns one off. Both keep their saved choice, so turning one off settles it. This supersedes the earlier "newer book until picked"; `sourcebooks.PUBLISHED` isn't read for it.
- **A Virtue keeps its rule.** A rule a character's Virtue needs stays on for that character even with its book out of play, while the saga has it on.

A rules module asks `options.rule_for(saga, subject)`, which returns the replacement that settles the subject or `None` for the Definitive Edition's, and raises `KeyError` for a subject that isn't listed. A rule that adds to or extends a subject applies beside whatever settles it, so a module asks `options.is_on(saga, key)` for it. The recipe guard (ADR 0045) lists the rules modules that still ask a book themselves, and any `sourcebooks.rules_apply` call in `rules/options.py`; the list may only shrink.

## Consequences

A rule's book, pages and kind are checked by tests over the list, and a subject can't be misspelled. Saves keep their keys: the system's key is the old option's key. An older save loads with the same rules on. A form that asks a book directly isn't seen by the guard, which reads only `rules/`.

## Considered options

- **Each rule asking its book:** the rule for when a supplement applies would stay spread over every module, and two clashing rules could both run.
- **A new saved field for picks:** saves already hold each switch under `rule_options`; keying it by system needs no migration.
- **Enums for subjects and systems:** string keys match how books are keyed today, and the `SUBJECTS` registry and guard tests catch a typo without an import web.
