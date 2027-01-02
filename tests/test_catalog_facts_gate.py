"""Every fact an entry can carry is read by a rule, and one that a single entry
carries is on an approved list with its reason (ADR 0053)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import get_args

from catalog_kit import fact_problems, facts_read

from armarius.catalog import (
    FACTS,
    FactName,
    VirtueOrFlaw,
    load_definitive_edition,
)

RULES_DIR = Path(__file__).resolve().parent.parent / "armarius" / "rules"

#: Facts no rule reads yet, each with the rules area that will.
AWAITING_A_RULE: dict[FactName, str] = {}
#: Facts on one shipped entry so far. Adding to either list is a design decision.
ONE_SO_FAR: dict[FactName, str] = {
    "weakened_by_circumstances": "Baneful Circumstances (DE p. 119) names its own",
}
#: Facts one entry of the book alone says, though a pack's could.
ONE_OF_A_KIND: dict[FactName, str] = {
    "cannot_own_vis": "Monastic Vows (Hermetic) alone forbids owning it (DE p. 138)",
    "practices_their_craft": "Guild Apprentice alone does by default (DE p. 84)",
    "hungers_for_vis": "Hunger for (Form) Magic alone needs it each season (DE p. 133)",
    "cant_die_until_met": "Death Prophecy alone puts a condition on a death (DE p. 75)",
    "sick_unless_on_foot": "Motion Sickness alone doubles what travel costs (DE p. 138)",
    "created_as_another_house": "Guest of House Criamon alone says it (DE p. 84)",
    "bound_to_aura": "Bound to (Realm) alone sickens away from one (DE pp. 120-121)",
    "attuned_to": "Faerie Magic alone attunes to a second realm (DE p. 236)",
    "no_untrained_use": "Restricted Learning alone bars it (DE p. 143)",
    "held_by_turns": "Fluctuating Fortune alone is rich and poor by turns (DE p. 130)",
    "has_the_gift": "a requirement asks for The Gift without naming its entry",
    "removes_confidence": "no number says Confidence Points are never had (DE p. 135)",
    "uses_untrained": "Jack-of-All-Trades alone lifts the untrained rule (DE p. 87)",
    "halved_outside_specialty": "Surgical Empiricus alone halves one (DE p. 146)",
    "zero_always_botches": "Careless with alone makes any zero a botch (DE p. 122)",
    "ignores_specialties": "Unspecialized alone takes them away (DE p. 149)",
    "terrors_at_night": "Night Terrors alone rolls against them (DE pp. 138-139)",
    "sleeps_poorly": "Sleep Disorder alone rolls to sleep through it (DE p. 144)",
    "reserves_of_strength": "the Virtue alone is drawn on once a day (DE p. 106)",
    "aggravated_by_botch": "Lingering Injury alone is worse for a botch (DE p. 135)",
    "ignores_the_gift": "Unaffected by The Gift alone says it of its holder (DE p. 114)",
    "gives_insight": "Secondary Insight alone gives some (DE pp. 106-107)",
    "improves_once_a_year": "Master of None alone limits it (DE pp. 136-137)",
    "decided_roll_teaches": "Corrupted Abilities alone teaches by a roll (DE p. 123)",
    "stops_at": "Gorgiastic alone stops an Ability at a score (DE p. 83)",
    "ponders_unread_books": "Wisdom from Ignorance alone learns from one (DE p. 116)",
}
#: Facts no shipped entry carries, each with the entries that will.
AWAITING_AN_ENTRY: dict[FactName, str] = {}


def test_every_fact_is_read_and_on_several_entries_or_approved(
    tmp_path: Path,
) -> None:
    lists = (AWAITING_A_RULE, ONE_SO_FAR, ONE_OF_A_KIND, AWAITING_AN_ENTRY)
    assert all(reason.strip() for each in lists for reason in each.values())
    assert not ONE_SO_FAR.keys() & ONE_OF_A_KIND.keys()
    assert set(FACTS) == set(get_args(FactName))

    shipped = load_definitive_edition()
    uses = Counter(
        name
        for entry in shipped.entries.values()
        if isinstance(entry, VirtueOrFlaw)
        for name in {fact.name for fact in entry.facts}
    )
    read = facts_read(shipped, RULES_DIR)
    approved_lists = {
        "awaiting_rule": AWAITING_A_RULE,
        "one_so_far": ONE_SO_FAR,
        "one_of_a_kind": ONE_OF_A_KIND,
        "awaiting_entry": AWAITING_AN_ENTRY,
    }
    assert fact_problems(uses, read, **approved_lists) == []

    assert fact_problems(
        {**uses, "bars_positive_reputation": 0}, read, **approved_lists
    ) == ["bars_positive_reputation is on no entry, and none is named"]
    assert fact_problems(
        {**uses, "bars_positive_reputation": 1}, read, **approved_lists
    ) == ["bars_positive_reputation is on one entry and isn't approved"]
    assert fact_problems(
        {**uses, "weakened_by_circumstances": 2}, read, **approved_lists
    ) == ["weakened_by_circumstances is listed for one entry and isn't on just one"]
    assert fact_problems(uses, read - {"opens"}, **approved_lists) == [
        "opens is read by nothing"
    ]
    # An entry's condition reads a fact as a rule does.
    assert facts_read(shipped, tmp_path) == {"has_the_gift", "opens"}
