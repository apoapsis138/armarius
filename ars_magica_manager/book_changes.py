"""Check what a change to a saga's books or rules affects, warn before
saving when anything is affected, and back up the saga on Go ahead.

Every change to a book's state, a rule switch or a clash goes through
`check_then_save`: it runs the same mutation on a shadow copy of the saga
and compares the rules list's lookup before and after, so the warning
never disagrees with what applies.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Collection
from dataclasses import dataclass

from . import catalog, sourcebooks, storage, traditions
from . import saga_content as sc
from .commands import Act, Confirm
from .markup import BULLET, TODO_GLYPH, and_list, escape, plural
from .models import Character, Saga
from .rules import activities
from .rules import options as rule_options

#: What the warning says at the bottom about the backup and Cancel.
FOOT = (
    "[i]Go ahead backs up the saga first, then makes the change. "
    "Cancel changes nothing.[/]"
)


@dataclass(frozen=True)
class CharacterHolding:
    """One character's entries from a supplement book."""

    character_id: str
    character_name: str
    items: tuple[str, ...]


@dataclass(frozen=True)
class WorkUnderWay:
    """A planned season governed by a rule or activity stopping under a
    change."""

    character_name: str
    when: str
    activity_label: str
    rule_label: str
    rule_cite: str


@dataclass(frozen=True)
class TurnedOffAuto:
    """A rule turned off on its own because a same-book alternative was
    ticked."""

    rule: rule_options.RuleOption
    by: rule_options.RuleOption


@dataclass(frozen=True)
class ChangeImpact:
    """Everything in the saga affected by a proposed book or rule change."""

    title: str
    headline: str
    holders: tuple[tuple[str, tuple[CharacterHolding, ...]], ...] = ()
    rules_stopped: tuple[rule_options.RuleOption, ...] = ()
    work: tuple[WorkUnderWay, ...] = ()
    turned_off: tuple[TurnedOffAuto, ...] = ()
    clashes_started: tuple[rule_options.Clash, ...] = ()
    clashes_ended: tuple[
        tuple[rule_options.Clash, tuple[rule_options.RuleOption, ...]], ...
    ] = ()

    @property
    def affected(self) -> bool:
        return bool(
            self.holders
            or self.work
            or self.turned_off
            or self.clashes_started
            or self.clashes_ended
        )


def _exclusive_books(source: str) -> set[str]:
    """The supplement books `source` cites, empty when the Definitive
    Edition also prints it (DE wins)."""
    books = sourcebooks.books_of(source)
    if sourcebooks.CORE in books:
        return set()
    return books


def _character_holdings(
    character: Character,
    vf_by_id: dict[str, tuple[str, str]],
    abilities_by_name: dict[str, tuple[str, str]],
    spells_by_id: dict[str, tuple[str, str]],
) -> dict[str, list[str]]:
    by_book: dict[str, list[str]] = {}

    def add(source: str, label: str) -> None:
        for book in _exclusive_books(source):
            items = by_book.setdefault(book, [])
            if label not in items:
                items.append(label)

    for vf in character.virtues_flaws:
        found = vf_by_id.get(vf.vf_id)
        if found is not None and found[0]:
            add(found[0], found[1])
    for ability in character.abilities:
        found = abilities_by_name.get(ability.name.casefold())
        if found is not None and found[0]:
            add(found[0], found[1])
    for known in character.spells_known:
        found = spells_by_id.get(known.spell_id)
        if found is not None and found[0]:
            add(found[0], found[1])
    for tradition_id in character.traditions:
        tradition = traditions.find(tradition_id)
        if tradition is not None and tradition.source:
            add(tradition.source, tradition.name)
    return by_book


def holders_by_book(saga: Saga) -> dict[str, tuple[CharacterHolding, ...]]:
    """Every character holding content from each supplement book, keyed by
    book abbreviation."""
    vf_by_id = {
        k: (e.source, e.name)
        for k, e in catalog.load_virtue_flaw_catalog_by_id().items()
    }
    for custom_vf in saga.custom_virtues_flaws:
        vf_by_id[custom_vf.id] = (custom_vf.source, custom_vf.name)
    abilities_by_name = {
        e.name.casefold(): (e.source, e.name) for e in catalog.load_ability_catalog()
    }
    for custom_ab in saga.custom_abilities:
        abilities_by_name[custom_ab.name.casefold()] = (
            custom_ab.source,
            custom_ab.name,
        )
    spells_by_id = {e.id: (e.source, e.name) for e in catalog.load_spell_catalog()}
    for custom_spell in saga.spells:
        spells_by_id[custom_spell.id] = (custom_spell.source, custom_spell.name)

    per_book: dict[str, list[CharacterHolding]] = {}
    for character in saga.characters:
        by_book = _character_holdings(
            character, vf_by_id, abilities_by_name, spells_by_id
        )
        for book, items in by_book.items():
            per_book.setdefault(book, []).append(
                CharacterHolding(character.id, character.name, tuple(items))
            )
    return {book: tuple(rows) for book, rows in per_book.items()}


def holders_of(saga: Saga, book: str) -> tuple[CharacterHolding, ...]:
    """Characters in `saga` who hold content from `book`."""
    return holders_by_book(saga).get(book, ())


def still_held_line(holders: tuple[CharacterHolding, ...]) -> str:
    """Short line on a Disabled or Content only book card: "Still held by
    3 characters", or "" for none."""
    if not holders:
        return ""
    return f"Still held by {plural(len(holders), 'character')}"


def still_held_inspector(holders: tuple[CharacterHolding, ...]) -> str:
    """Full breakdown of characters holding content from a book, for the
    top of its Inspector; "" for none."""
    if not holders:
        return ""
    lines = [f"[b]Still held[/] by {plural(len(holders), 'character')}, who keep it:"]
    for holding in holders:
        items = ", ".join(escape(item) for item in holding.items)
        lines.append(f"{BULLET} {escape(holding.character_name)}: {items}")
    return "\n".join(lines)


def _shadow(saga: Saga) -> Saga:
    """A shallow copy of `saga` whose book and rule settings can be mutated
    without touching the real saga."""
    copied = copy.copy(saga)
    copied.books_in_play = (
        list(saga.books_in_play) if saga.books_in_play is not None else None
    )
    copied.content_only = list(saga.content_only)
    copied.rule_options = dict(saga.rule_options)
    return copied


def _clash_key(clash: rule_options.Clash) -> tuple[str, tuple[str, ...]]:
    return (clash.subject, tuple(r.key for r in clash.rules))


def _auto_turned_off(
    saga: Saga, after: Saga, explicitly_off: Collection[str]
) -> tuple[TurnedOffAuto, ...]:
    """Same-book alternatives turned off on their own when another rule was
    ticked on."""
    explicit_off_set = set(explicitly_off)
    turned_on_systems = {
        o.system
        for o in rule_options.SWITCHES
        if not rule_options.chosen(saga, o.key) and rule_options.chosen(after, o.key)
    }
    found: list[TurnedOffAuto] = []
    for option in rule_options.SWITCHES:
        if (
            rule_options.chosen(saga, option.key)
            and not rule_options.chosen(after, option.key)
            and option.system not in explicit_off_set
        ):
            rival = next(
                (
                    alt
                    for alt in rule_options.alternatives(option.key)
                    if alt.system in turned_on_systems
                ),
                None,
            )
            if rival is not None:
                found.append(TurnedOffAuto(option, rival))
    return tuple(found)


def _affected_work(
    saga: Saga,
    after: Saga,
    before_rules: sourcebooks.RuleBooks,
    after_rules: sourcebooks.RuleBooks,
) -> tuple[WorkUnderWay, ...]:
    """Planned seasons governed by a rule or book activity that stops
    applying."""
    found: list[WorkUnderWay] = []
    for plan in saga.season_plans:
        character = saga.character(plan.character_id)
        if character is None:
            continue
        activity = activities.ACTIVITIES.get(plan.activity)
        activity_label = activity.label if activity is not None else plan.activity
        when = f"{plan.season} {plan.year}"
        after_for_char = rule_options.applying(after, character)
        matched_rule = False
        for key in rule_options.plan_rules(saga, plan, activity):
            if key not in after_for_char and rule_options.is_on(
                saga, key, character, plan=plan
            ):
                rule = rule_options.OPTIONS_BY_KEY[key]
                found.append(
                    WorkUnderWay(
                        character.name,
                        when,
                        activity_label,
                        rule.label,
                        rule_options.cited(rule),
                    )
                )
                matched_rule = True
        if (
            not matched_rule
            and activity is not None
            and activity.book
            and before_rules.apply_to(activity.book)
            and not after_rules.apply_to(activity.book)
        ):
            found.append(
                WorkUnderWay(
                    character.name,
                    when,
                    activity_label,
                    sourcebooks.title_of(activity.book, saga),
                    activity.book,
                )
            )
    return tuple(found)


def impact(
    saga: Saga,
    mutate: Callable[[Saga], None],
    *,
    title: str,
    headline: str,
    explicitly_off: Collection[str] = (),
) -> ChangeImpact:
    """Work out what running `mutate` on `saga` would affect, comparing the
    rules list's lookup before and after."""
    after = _shadow(saga)
    mutate(after)

    before_content = sourcebooks.content_books(saga)
    after_content = sourcebooks.content_books(after)
    all_holders = holders_by_book(saga)
    holders = tuple(
        (book, all_holders[book])
        for book in sc.every_book(saga)
        if book != sourcebooks.CORE
        and before_content.offers(book)
        and not after_content.offers(book)
        and book in all_holders
    )

    before_applying = rule_options.applying(saga)
    after_applying = rule_options.applying(after)
    before_clashes = rule_options.clashes(saga)
    after_clashes = rule_options.clashes(after)
    before_clash_keys = {_clash_key(c) for c in before_clashes}
    after_clash_keys = {_clash_key(c) for c in after_clashes}
    clashes_started = tuple(
        c for c in after_clashes if _clash_key(c) not in before_clash_keys
    )
    clashes_ended = tuple(
        (c, tuple(r for r in (*c.rules, *c.held) if r.key in after_applying))
        for c in before_clashes
        if _clash_key(c) not in after_clash_keys
    )

    turned_off = _auto_turned_off(saga, after, explicitly_off)
    stopped_keys = before_applying - after_applying
    explained = {t.rule.key for t in turned_off} | {
        r.key for c in clashes_started for r in (*c.rules, *c.held)
    }
    rules_stopped = tuple(
        o
        for o in rule_options.OPTIONS
        if o.key in stopped_keys and o.key not in explained
    )
    work = _affected_work(
        saga,
        after,
        sourcebooks.rule_books(saga),
        sourcebooks.rule_books(after),
    )

    return ChangeImpact(
        title=title,
        headline=headline,
        holders=holders,
        rules_stopped=rules_stopped,
        work=work,
        turned_off=turned_off,
        clashes_started=clashes_started,
        clashes_ended=clashes_ended,
    )


def warning_text(saga: Saga, effect: ChangeImpact) -> str:
    """Format `effect` into the warning's markup, one heading per kind of
    effect."""
    blocks = [effect.headline]

    if effect.holders:
        lines = [
            "[b]Characters with content from it[/]"
            if len(effect.holders) == 1
            else "[b]Characters with content from these books[/]",
            "They keep it, and the book's card lists them.",
        ]
        for book, holdings in effect.holders:
            prefix = (
                f"{escape(sourcebooks.title_of(book, saga))} — "
                if len(effect.holders) > 1
                else ""
            )
            for holding in holdings:
                items = ", ".join(escape(item) for item in holding.items)
                lines.append(
                    f"{BULLET} {prefix}{escape(holding.character_name)}: {items}"
                )
        blocks.append("\n".join(lines))

    if effect.turned_off:
        lines = ["[b]Turned off on its own[/]"]
        for auto in effect.turned_off:
            subject = rule_options.SUBJECTS[auto.rule.subject].description
            lines.append(
                f"{BULLET} {escape(rule_options.rule_cited(auto.rule))}: the same "
                f"book's alternative on {escape(subject.lower())}"
            )
        blocks.append("\n".join(lines))

    if effect.rules_stopped and effect.work:
        lines = ["[b]Rules that stop applying[/]"]
        for rule in effect.rules_stopped:
            lines.append(f"{BULLET} {escape(rule_options.rule_cited(rule))}")
        blocks.append("\n".join(lines))

    if effect.work:
        lines = [
            "[b]Work under way[/]",
            "It finishes under the rule it began with.",
        ]
        for item in effect.work:
            lines.append(
                f"{BULLET} {escape(item.character_name)}, {escape(item.when)}: "
                f"{escape(item.activity_label)}, under {escape(item.rule_label)} "
                f"({escape(item.rule_cite)})"
            )
        blocks.append("\n".join(lines))

    for clash in effect.clashes_started:
        named = and_list([escape(rule_options.rule_cited(r)) for r in clash.rules])
        books = list(dict.fromkeys(rule_options.book_of(r) for r in clash.rules))
        if len(books) == 1:
            where = f"{escape(sourcebooks.title_of(books[0], saga))}'s page"
        else:
            where = "its book's page"
        lines = [
            f"[$text-warning][b]{TODO_GLYPH} A rule clash starts[/][/]",
            f"{named} will both be on, so neither applies until you untick "
            f"the one you don't want on {where}.",
        ]
        if clash.held:
            held_names = and_list(
                [escape(rule_options.rule_cited(r)) for r in clash.held]
            )
            lines.append(f"Also held: {held_names}.")
        blocks.append("\n".join(lines))

    for _clash, resumed in effect.clashes_ended:
        lines = ["[b]A rule clash ends[/]"]
        if resumed:
            named = and_list([escape(rule_options.rule_cited(r)) for r in resumed])
            verb = "applies" if len(resumed) == 1 else "apply"
            pronoun = "it" if len(resumed) == 1 else "them"
            lines.append(
                f"{named} {verb} from now on. Until now the clash held {pronoun}."
            )
        else:
            lines.append("Neither rule is on now, so the clash is settled.")
        blocks.append("\n".join(lines))

    blocks.append(FOOT)
    return "\n\n".join(blocks)


def check_then_save(
    saga: Saga,
    mutate: Callable[[Saga], None],
    *,
    title: str,
    headline: str,
    explicitly_off: Collection[str] = (),
) -> Act | Confirm:
    """One gate for every book or rule change: apply immediately when
    nothing is affected; otherwise return a Confirm that re-checks if the
    saga changed while open, backs up the saga on Go ahead, and applies."""
    effect = impact(
        saga,
        mutate,
        title=title,
        headline=headline,
        explicitly_off=explicitly_off,
    )
    if not effect.affected:
        return Act(lambda: mutate(saga))

    def build_confirm(expected: ChangeImpact) -> Confirm:
        def go_ahead() -> Confirm | None:
            now = impact(
                saga,
                mutate,
                title=title,
                headline=headline,
                explicitly_off=explicitly_off,
            )
            if now != expected:
                if not now.affected:
                    mutate(saga)
                    return None
                return build_confirm(now)
            storage.backup_before_rule_change(saga)
            mutate(saga)
            return None

        return Confirm(
            warning_text(saga, expected),
            go_ahead,
            yes_label="Go ahead",
            title=expected.title,
        )

    return build_confirm(effect)
