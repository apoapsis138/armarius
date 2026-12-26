"""What the shipped Personality and Story Flaws open, close, give and ask for.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition: pp. 120, 122,
125, 128, 133, 136, 140, 142, 144 and 149, as each case says.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO
from creation_kit import (
    LATER,
    MAKING,
    held,
    path_fixture,  # noqa: F401
    send,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius.catalog import (
    Ability,
    CreationStage,
    EntryRef,
    load_definitive_edition,
)
from armarius.commands import Applied, SingleWriter, TakeVirtueOrFlaw
from armarius.records import Chosen, TakenEntry
from armarius.rules import (
    NO_AURA,
    RuleContext,
    ability_access,
    check_requirements,
    held_reputations,
    points_held,
)

SHIPPED = load_definitive_edition()
SOCIAL = ("bargain", "charm", "etiquette", "folk_ken", "guile", "intrigue")
SOCIAL += ("leadership",)


def flaw(key: str, **choices: str) -> TakenEntry:
    return TakenEntry(
        id=f"vf_{key}",
        choices=tuple(
            Chosen(blank=blank.replace("_", " "), value=value)
            for blank, value in choices.items()
        ),
    )


def whoever(*holds: TakenEntry) -> RuleContext:
    now = replace(MAKING, virtues_and_flaws=holds)
    return RuleContext(saga=INFO, character=now, place=NO_AURA, catalog=SHIPPED)


def may_learn(context: RuleContext, *asked: str) -> dict[str, bool]:
    """Whether they may learn each as they are made, by its key and its kind."""
    stage = SHIPPED.get(LATER)
    assert isinstance(stage, CreationStage)
    found: dict[str, bool] = {}
    for each in asked:
        key, _, detail = each.partition(":")
        ability = SHIPPED.get(f"ab_{key}")
        assert isinstance(ability, Ability), key
        found[each] = ability_access(context, ability, stage, detail).allowed
    return found


@pytest.mark.parametrize(
    ("holds", "opened", "shut"),
    [
        ((), SOCIAL, ("magic_lore", "faerie_lore", "artes_liberales")),
        # DE p. 144.
        ((flaw("sheltered_upbringing"),), ("carouse",), SOCIAL),
        # DE p. 122.
        (
            (flaw("church_upbringing"),),
            ("artes_liberales", "dead_language:Latin", "music", "theology_christian"),
            ("medicine", "dead_language:Greek"),
        ),
        # DE pp. 133, 136, 140: the Lore they chose and no other.
        (
            (flaw("imagined_folk_tradition_vulnerability"),),
            ("faerie_lore",),
            ("magic_lore",),
        ),
        (
            (flaw("magical_fascination", lore="magic"),),
            ("magic_lore",),
            ("faerie_lore",),
        ),
        ((flaw("major_pagan", lore="faerie"),), ("faerie_lore",), ("magic_lore",)),
        ((flaw("major_pagan"),), (), ("faerie_lore", "magic_lore")),
    ],
)
def test_a_personality_flaw_opens_and_closes_what_its_text_says(
    holds: tuple[TakenEntry, ...], opened: tuple[str, ...], shut: tuple[str, ...]
):
    context = whoever(*holds)
    assert may_learn(context, *opened, *shut) == {
        **dict.fromkeys(opened, True),
        **dict.fromkeys(shut, False),
    }
    bargain = SHIPPED.get("ab_bargain")
    assert isinstance(bargain, Ability)
    assert ability_access(context, bargain, "in_play", "").allowed


@pytest.mark.parametrize(
    ("holds", "step", "words"),
    [
        # DE p. 142.
        (("rector_proctor",), "Rector/Proctor", ["Social Status"]),
        (("rector_proctor", "simple_student"), "Rector/Proctor", []),
        # DE p. 149, at 20 years old.
        (("university_dean",), "University Dean", ["Doctor in", "40 years"]),
        (("university_dean", "doctor_in_faculty"), "University Dean", ["40 years"]),
        (
            ("university_dean", "doctor_in_faculty", "excommunicate"),
            "University Dean",
            ["bad Reputation", "40 years"],
        ),
        # Printed at two sizes, it is one Flaw.
        (("major_proud", "minor_proud"), "Major Proud", ["both"]),
        (("major_proud", "minor_greedy"), "Major Proud", []),
    ],
)
def test_a_flaw_is_marked_while_what_it_asks_for_is_unmet(
    holds: tuple[str, ...], step: str, words: list[str]
):
    context = whoever(*(flaw(key) for key in holds))
    said = [
        check.words
        for check in check_requirements(context)
        if check.step == f"What {step} requires" and check.mark in ("✘", "○")
    ]
    assert len(said) == len(words)
    assert all(word in told for word, told in zip(words, said, strict=True))


def test_a_story_flaw_gives_its_reputation_and_its_other_flaw(
    path: Path, writer: SingleWriter
):
    """DE pp. 120, 125, 128: a bad Reputation of 2 where they chose, an
    Ecclesiastical one of 3, and Plagued by Supernatural Entity at no cost."""
    sheep = flaw("black_sheep", reputation="Ingrate", known_among="academic")
    given = held_reputations(whoever(sheep, flaw("excommunicate")))
    assert [(r.content, r.type, r.line.amount, r.bad) for r in given] == [
        ("Ingrate", "table_reputation_academic", 2, True),
        ("Excommunicate", "table_reputation_ecclesiastical", 3, True),
    ]

    deal = EntryRef(id="vf_a_deal_with_the_devil")
    taken = send(writer, path, TakeVirtueOrFlaw, entry=deal, picks=())
    assert isinstance(taken, Applied)
    pact, plague = held(path)[0].virtues_and_flaws
    assert SHIPPED.label(plague) == "Plagued by Supernatural Entity (Hell's agents)"
    assert plague.grant is not None and plague.grant.by_copy == pact.copy_id
    assert points_held(whoever(pact, plague), "flaw") == 3
