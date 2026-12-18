---
status: accepted
---

# Supplement rules come from one list

A supplement's rule was switched by asking for its book wherever the rule ran: a rules module called `rules_apply` for Art & Academe, another for Transforming Mythic Europe, each with its own idea of when a book's rule applies. The optional rules list said only a label and a book, so nothing could tell which subject a rule settled, whether it replaced the Definitive Edition's rule or added to it, or which two rules clashed.

So supplement rules come from one list, `rules/options.py`:

- **The Definitive Edition comes first.** Its rule settles a subject unless the troupe has picked a supplement's rule on it.
- **Every entry names its subject, kind and family.** A subject is a key in `SUBJECTS`, which cites the Definitive Edition's own rule on it, or nothing where it is silent. The kind says whether the rule adds, extends or replaces.
- **In play means all on.** A book in play offers its rules, and those that only add or extend are on. Until saves are migrated, each keeps the default it had.
- **Replacements wait.** A rule that replaces the Definitive Edition's is used only once the troupe picks it, and picking it turns off any other replacement on the same subject.
- **A book's rules switch as one system.** Entries sharing a `system` are one switch, saved under the system's key, so Art & Academe's injuries and disease are on or off together.
- **Neither until settled.** Where two replacements on one subject are both on (two books, or a save from before they shared a subject), neither applies until the troupe turns one off. Both keep their saved choice, so turning one off settles it. This supersedes the earlier "newer book until picked"; `sourcebooks.PUBLISHED` isn't read for it.
- **A Virtue keeps its rule.** A rule a character's Virtue needs stays on for that character even with its book out of play, once the troupe has picked it.

A rules module asks `options.rule_for(saga, subject)`, which returns the replacement that settles the subject or `None` for the Definitive Edition's, and raises `KeyError` for a subject that isn't listed. A rule that adds to or extends a subject applies beside whatever settles it, so a module asks `options.is_on(saga, key)` for it. The recipe guard (ADR 0045) lists the rules modules that still ask a book themselves; the list may only shrink.

## Consequences

A rule's book, pages and kind are checked by tests over the list, and a subject can't be misspelled. Saves keep their keys: the system's key is the old option's key. Defaults stay as they were until saves are migrated, so a saga loads with the same rules on. A form that asks a book directly isn't seen by the guard, which reads only `rules/`.

## Considered options

- **Each rule asking its book:** the rule for when a supplement applies would stay spread over every module, and two clashing rules could both run.
- **A new saved field for picks:** saves already hold each switch under `rule_options`; keying it by system needs no migration.
- **Enums for subjects and systems:** string keys match how books are keyed today, and the `SUBJECTS` registry and guard tests catch a typo without an import web.
