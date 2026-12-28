"""What the shipped Personality and Story Flaws open, close, give and ask for.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition: pp. 82, 106,
112, 120-122, 125, 128, 133, 136, 140, 142, 144 and 149, as each case says.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, made_up_pack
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
    DE_BOOK,
    Ability,
    CatalogError,
    CreationStage,
    EntryRef,
    load_definitive_edition,
)
from armarius.commands import Applied, SingleWriter, TakeVirtueOrFlaw
from armarius.records import Chosen, Grant, Reputation, TakenEntry
from armarius.rules import (
    NO_AURA,
    RuleContext,
    ability_access,
    check_requirements,
    held_reputations,
    points_held,
    replaced_by,
)
from armarius.rules.requirements import check_good_reputations

SHIPPED = load_definitive_edition()
HERMETIC = "table_reputation_hermetic"
HERO = Reputation(content="Hero", type="table_reputation_local", bad=False, xp=5)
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
        (
            "Ingrate, among those who respect their family",
            "table_reputation_academic",
            2,
            True,
        ),
        ("Excommunicate", "table_reputation_ecclesiastical", 3, True),
    ]

    deal = EntryRef(id="vf_a_deal_with_the_devil")
    taken = send(writer, path, TakeVirtueOrFlaw, entry=deal, picks=())
    assert isinstance(taken, Applied)
    pact, plague = held(path)[0].virtues_and_flaws
    assert SHIPPED.label(plague) == "Plagued by Supernatural Entity (Hell's agents)"
    assert plague.grant is not None and plague.grant.by_copy == pact.copy_id
    assert points_held(whoever(pact, plague), "flaw") == 3


@pytest.mark.parametrize(
    ("entry", "content"),
    [
        (
            flaw("black_sheep", reputation="Ingrate", known_among="local"),
            "Ingrate, among those who respect their family",
        ),
        (
            flaw("frightful_presence", reputation="Ingrate", kind_of_reputation="bad"),
            "Ingrate, among those they have affected",
        ),
        (flaw("rosh_beth_din"), "Rosh Beth Din, across their country"),
        (flaw("templar_prestige"), "Templar Prestige, among the Templars"),
    ],
)
def test_a_reputation_says_who_holds_it(entry: TakenEntry, content: str):
    """DE pp. 82, 106, 112, 120. What they chose for it is enough to say which bad
    one another is meant to replace, as older sagas do."""
    context = whoever(entry)
    (given,) = held_reputations(context)
    assert given.content == content
    for name in ("Ingrate", content):
        kept = replace(HERO, replaces=name, replaces_type=given.type)
        assert replaced_by(context, kept) == (given if given.bad else None)


def test_no_good_hermetic_reputation_is_known_in_the_house_that_scorns_them(
    tmp_path: Path,
):
    """DE p. 121: it may still be had, whoever gave it, so it is advised on."""
    kept = (
        replace(HERO, content="Painter", type=HERMETIC),
        replace(HERO, content="Vandal", type=HERMETIC, bad=True),
        HERO,
    )
    artist, prestige = flaw("brutal_artist"), flaw("hermetic_prestige")
    context = whoever(artist, prestige)
    context = replace(context, character=replace(context.character, reputations=kept))
    told = "They can't develop a good Reputation in House Jerbiton, so {} can't be"
    assert [(c.mark, c.words) for c in check_good_reputations(context)] == [
        ("☞", f"{told.format(name)} known there.")
        for name in ("Painter", "Hermetic Prestige")
    ]
    assert not check_good_reputations(whoever(artist))
    later = Grant(reason="A story", book=DE_BOOK, page=272, gained="In Play")
    won = replace(prestige, grant=later)
    assert len(check_good_reputations(whoever(artist, won))) == 1

    bars = {"name": "bars_positive_reputation"}
    pack = {"id": "vf_odd", "kind": "flaw", "name": "Odd", "size": "minor"}
    pack["category"] = "general"
    gift = {"name": "has_the_gift"}
    for number, (fact, why) in enumerate(
        (
            (bars | {"in_house": "house_jerbiton"}, "only with a type"),
            (bars | {"of_type": HERMETIC, "in_house": "house_nowhere"}, "in_house"),
            (bars | {"of_type": HERMETIC, "in_house": HERMETIC}, "in_house"),
            (bars | {"of_type": "table_ease_factors"}, "of a type no table has"),
            (gift | {"of_type": HERMETIC}, "takes no type of Reputation"),
            (gift | {"in_house": "house_jerbiton"}, "takes no House"),
        )
    ):
        with pytest.raises(CatalogError, match=why):
            made_up_pack(
                tmp_path / str(number), {**pack, "facts": [fact]}, base=SHIPPED
            )


def test_a_flaw_may_bar_good_reputations_of_one_type_alone(tmp_path: Path):
    """DE p. 134 has one that bars them all. Of one type, it bars only what
    another entry gives, as one added by hand is the storyguide's ruling."""
    shy = {"id": "vf_shy", "kind": "flaw", "name": "Shy", "size": "minor"}
    shy |= {"category": "general"}
    shy |= {"facts": [{"name": "bars_positive_reputation", "of_type": HERMETIC}]}
    catalog = made_up_pack(tmp_path, shy, base=SHIPPED)
    barred = TakenEntry(id="vf_shy", copy_id="shy")

    def told(*others: TakenEntry) -> list[tuple[str, str]]:
        context = replace(whoever(barred, *others), catalog=catalog)
        kept = (replace(HERO, type=HERMETIC),)
        who = replace(context.character, reputations=kept)
        found = check_good_reputations(replace(context, character=who))
        return [(each.mark, each.words) for each in found]

    assert not told()
    assert not told(flaw("templar_prestige"))
    words = "Shy lets no one have a good Hermetic Reputation, as they have from"
    both = told(flaw("templar_prestige"), flaw("hermetic_prestige"))
    assert both == [("✘", f"{words} Hermetic Prestige.")]
