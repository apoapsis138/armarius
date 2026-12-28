"""Who may learn an Ability, and what the creation checklist says of one that
they may not (DE pp. 64, 157-159, 165 and 167)."""

from __future__ import annotations

import re
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    made_up_pack,
    taken_as,
    writer_on,
)
from creation_kit import (
    APPRENTICE,
    CHILDHOOD,
    LATER,
    LEAST,
    MAKING,
    RANKED,
    SERVED,
    SUITED,
    TAUGHT,
    checks_of,
    drawn,
    edit,
    everything,
    path_fixture,  # noqa: F401
    place,
    send,
    stands,
    strict_fixture,  # noqa: F401
)

from armarius.catalog import (
    ABILITY_TYPES,
    Ability,
    AbilityType,
    AbilityTypeEntry,
    Catalog,
    CatalogError,
    CreationStage,
    MythicCompanionKind,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    FinishCreation,
    RefundCreationXp,
    Refused,
    SpendCreationXp,
)
from armarius.records import AbilityXp, Chosen, CreationSpend, TakenEntry
from armarius.rules import NO_AURA, Access, RuleContext, ability_access
from armarius.rules.modifiers import matches


def _virtue(key: str, *facts: dict[str, Any], **more: Any) -> dict[str, Any]:
    entry = {"id": key, "name": key, "kind": "virtue", "size": "free"}
    return {**entry, "category": "general", "facts": list(facts), **more}


def _opens(target: str, **more: Any) -> dict[str, Any]:
    return {"name": "opens", "target": target, **more}


def _closes(target: str, **more: Any) -> dict[str, Any]:
    return {"name": "closes", "target": target, **more}


MAGUS = {"type": "magus"}
FIRST = {"blank": "which", "value": "first"}
SECOND = {"blank": "which", "value": "second"}
HOLINESS = "ab_sense_holiness_and_unholiness"
WIND = "ab_whistle_up_the_wind"
SECOND_ONLY = {
    "name": "which",
    "kind": "list",
    "options": [{"id": "second", "name": "Second"}],
}
GROUP = {"name": "group", "kind": "ability", "several": True}
ASKS_ANOTHERS_BLANK = {
    "condition": {
        "kind": "holds",
        "entry": "vf_tough",
        "most": 0,
        "if_chosen": FIRST,
    },
    "words": "That one.",
}
ASKS_OF_ONE_AWAY = {
    "kind": "holds",
    "entry": "vf_away",
    "least": 1,
    "if_chosen": FIRST,
}
ASKS_AN_ANSWER = {
    "condition": {"kind": "fact", "fact": _opens("ab_swim", if_chosen=FIRST)},
    "words": "That fact.",
}

LATIN = {"id": "ab_dead_language", "detail": "Latin"}
SCHOOLING = {"xp": 25, "abilities": [LATIN, {"id": "ab_music"}]}
HEALING = {"xp": 10, "abilities": [LATIN, {"id": "ab_medicine"}]}

#: Three that must be spent on, the first sharing its Abilities with the others.
SHARING = {
    "vf_first": ("ab_artes_liberales", "ab_medicine", "ab_philosophiae"),
    "vf_second": ("ab_artes_liberales",),
    "vf_third": ("ab_medicine", "ab_philosophiae"),
}

HOUSE_RULES = (
    _virtue("vf_arcane", _opens("abtype_arcane")),
    _virtue("vf_academic", _opens("abtype_academic")),
    _virtue("vf_lore", _opens("ab_magic_lore")),
    _virtue("vf_greek", _opens("ab_dead_language", detail="Greek")),
    _virtue("vf_dead", _opens("ab_dead_language")),
    _virtue("vf_no_greek", _closes("ab_dead_language", detail="Greek")),
    _virtue("vf_child", _opens("ab_judaic_lore", stage=CHILDHOOD)),
    _virtue("vf_prodigy", _opens("abtype_arcane", stage=CHILDHOOD)),
    _virtue("vf_block", _closes("abtype_arcane")),
    _virtue("vf_sheltered", _closes("ab_charm", creation_only=True)),
    _virtue("vf_fumbler", _closes("ab_craft", detail="Pottery")),
    _virtue("vf_opened", _opens("ab_piercing")),
    _virtue("vf_rudiments", _opens("ab_magic_lore", most_score=1)),
    _virtue("vf_dabbler", _opens("abtype_arcane", most_score=2)),
    _virtue("vf_glimpse", _opens("ab_piercing", most_score=1)),
    _virtue("vf_glimmer", _opens("ab_holy", most_score=1)),
    _virtue("vf_primer", _opens("ab_dead_language", detail="Latin", most_score=1)),
    _virtue("vf_schooled", must_spend=SCHOOLING),
    _virtue("vf_healer", must_spend=HEALING),
    *(
        _virtue(key, must_spend={"xp": 10, "abilities": [{"id": a} for a in on]})
        for key, on in SHARING.items()
    ),
    _virtue("vf_tutored", creation_xp={"xp": 30, "abilities": [LATIN]}),
    {"id": "abgroup_sharp", "name": "Sharp", "kind": "ability_group"}
    | {"abilities": ["ab_piercing"]},
    _virtue(
        "vf_half_again",
        creation={
            "xp_increases": [
                {"numerator": 1, "denominator": 2, "ability_groups": ["abgroup_sharp"]}
            ]
        },
    ),
    *(
        {"id": key, "name": key, "kind": "ability", "type": kind}
        | {"needs_experience": True, **more}
        for key, kind, more in (
            ("ab_piercing", "supernatural", {"may_penetrate": True}),
            ("ab_holy", "supernatural", {"realm": "divine"}),
            ("ab_mastery", "spell_mastery", {}),
            ("ab_plain", "general", {"takes_specialization": False}),
            ("ab_sense", "supernatural", {"name": "Sense {thing}"}),
        )
    ),
)


@pytest.fixture(name="ours")
def ours_fixture(tmp_path: Path) -> Catalog:
    return made_up_pack(tmp_path / "ours", *HOUSE_RULES, base=drawn())


def answer(
    catalog: Catalog,
    at: str,
    ability: str,
    detail: str | None = None,
    leaving_out: str = "",
    **who: Any,
) -> Access:
    """What the rules say of Darius, changed as asked, learning the Ability at
    that stage or in play."""
    if holds := who.pop("holds", ()):
        who["virtues_and_flaws"] = tuple(
            TakenEntry(id=key, copy_id=f"copy_{key}") for key in holds
        )
    context = RuleContext(
        saga=INFO, character=replace(MAKING, **who), place=NO_AURA, catalog=catalog
    )
    entry, stage = catalog.get(ability), catalog.get(at)
    assert isinstance(entry, Ability)
    when = stage if isinstance(stage, CreationStage) else "in_play"
    return ability_access(context, entry, when, detail, leaving_out=leaving_out)


@pytest.mark.parametrize(
    ("holds", "at", "ability", "detail", "reason"),
    [
        # DE p. 158: an Arcane Ability takes a Virtue for all of them, or for it.
        ((), LATER, "ab_magic_lore", "", "unopened"),
        (("vf_arcane",), LATER, "ab_magic_lore", "", "opened"),
        (("vf_lore",), LATER, "ab_magic_lore", "", "opened"),
        (("vf_lore",), LATER, "ab_faerie_lore", "", "unopened"),
        (("vf_greek",), LATER, "ab_dead_language", "greek", "opened"),
        (("vf_greek",), LATER, "ab_dead_language", "Hebrew", "unopened"),
        # Nothing yet says which kind, and one of them is open.
        (("vf_greek",), LATER, "ab_dead_language", None, "opened"),
        (("vf_greek", "vf_no_greek"), LATER, "ab_dead_language", None, "unopened"),
        (("vf_dead", "vf_no_greek"), LATER, "ab_dead_language", None, "opened"),
        # Only one that names the stage adds to what the stage lists.
        ((), CHILDHOOD, "ab_judaic_lore", "", "unlisted"),
        (("vf_child",), CHILDHOOD, "ab_judaic_lore", "", "opened"),
        (("vf_child",), CHILDHOOD, "ab_etiquette", "", "unlisted"),
        (("vf_arcane",), CHILDHOOD, "ab_magic_lore", "", "unlisted"),
        (("vf_prodigy",), CHILDHOOD, "ab_magic_lore", "", "opened"),
        (("vf_prodigy",), LATER, "ab_magic_lore", "", "unopened"),
        # What closes one counts before all that opens it.
        (("vf_arcane", "vf_lore", "vf_block"), LATER, "ab_magic_lore", "", "closed"),
        (("vf_block",), "in play", "ab_magic_lore", "", "closed"),
        (("vf_sheltered",), LATER, "ab_charm", "", "closed"),
        (("vf_sheltered",), "in play", "ab_charm", "", "anyone"),
        (("vf_fumbler",), LATER, "ab_craft", "pottery", "closed"),
        (("vf_fumbler",), LATER, "ab_craft", "Weaving", "anyone"),
        (("vf_fumbler",), LATER, "ab_craft", None, "anyone"),
        # DE pp. 122, 136: only so far, and only as they are made.
        (("vf_rudiments",), LATER, "ab_magic_lore", "", "opened"),
        (("vf_rudiments",), LATER, "ab_faerie_lore", "", "unopened"),
        (("vf_rudiments",), CHILDHOOD, "ab_magic_lore", "", "unlisted"),
        (("vf_rudiments", "vf_block"), LATER, "ab_magic_lore", "", "closed"),
        (("vf_glimpse",), LATER, "ab_piercing", "", "opened"),
        (("vf_glimpse",), "in play", "ab_piercing", "", "supernatural"),
        (("vf_schooled",), LATER, "ab_dead_language", "latin", "opened"),
        (("vf_schooled",), LATER, "ab_dead_language", None, "opened"),
        (("vf_schooled",), LATER, "ab_dead_language", "Greek", "unopened"),
        (("vf_schooled",), LATER, "ab_medicine", "", "unopened"),
        (("vf_schooled",), LATER, "ab_music", "", "anyone"),
    ],
)
def test_what_they_hold_opens_an_ability_and_what_closes_it_wins(
    ours: Catalog,
    holds: tuple[str, ...],
    at: str,
    ability: str,
    detail: str | None,
    reason: str,
):
    said = answer(ours, at, ability, detail, holds=holds)
    assert (said.reason, said.allowed) == (reason, reason in ("anyone", "opened"))


@pytest.mark.parametrize(
    ("status", "chosen", "opened"),
    [
        # DE p. 75: Latin comes with the two types that don't have it.
        ("vf_custos", "academic", {"ab_dead_language", "ab_medicine"}),
        ("vf_custos", "arcane", {"ab_dead_language", "ab_magic_lore"}),
        ("vf_custos", "martial", {"ab_dead_language", "ab_single_weapon"}),
        ("vf_custos", "", set[str]()),
        # DE p. 116: one or the other, never both.
        ("vf_wise_one", "academic", {"ab_dead_language", "ab_medicine"}),
        ("vf_wise_one", "arcane", {"ab_magic_lore"}),
        ("vf_wise_one", "martial", set[str]()),
        # DE p. 113.
        ("vf_templar_specialist", "martial", {"ab_single_weapon"}),
        # DE pp. 76, 93, 94: a doctor is a master of arts already.
        ("vf_doctor_in_faculty", "", {"ab_dead_language", "ab_medicine"}),
        ("vf_magister_in_medicina", "", {"ab_dead_language", "ab_medicine"}),
        # DE pp. 88, 167.
        ("vf_knight", "", {"ab_single_weapon"}),
        ("vf_rabbi", "", {"ab_judaic_lore"}),
        # DE pp. 70, 72, 77, 98, 115: a General Virtue opens a type, or several.
        ("vf_arcane_lore", "", {"ab_magic_lore"}),
        ("vf_educated", "", {"ab_dead_language", "ab_medicine"}),
        (
            "vf_mentored_by_demons",
            "",
            {"ab_dead_language", "ab_medicine", "ab_magic_lore", "ab_single_weapon"},
        ),
        ("vf_warrior", "", {"ab_single_weapon"}),
        ("vf_berserk", "", {"ab_single_weapon"}),
        # DE p. 104: experience for them, and leave to take none.
        ("vf_privileged_upbringing", "", set[str]()),
        # DE p. 110: the one Lore, and no other Arcane Ability.
        ("vf_student_of_realm", "magic", {"ab_magic_lore"}),
        ("vf_student_of_realm", "faerie", set[str]()),
    ],
)
def test_a_status_opens_what_the_book_says_and_what_was_chosen(
    status: str, chosen: str, opened: set[str]
):
    catalog = load_definitive_edition()
    who = {"virtues_and_flaws": (taken_as(status, chosen),)}
    asked = {
        "ab_dead_language": (LATER, "Latin"),
        "ab_medicine": (LATER, ""),
        "ab_magic_lore": (LATER, ""),
        "ab_single_weapon": (LATER, ""),
        "ab_judaic_lore": (CHILDHOOD, ""),
    }
    allowed = {
        ability
        for ability, (at, detail) in asked.items()
        if answer(catalog, at, ability, detail, **who).allowed
    }
    assert allowed == opened


def test_arcane_lore_opens_parma_magica_only_to_the_gifted():
    """DE p. 70."""
    catalog, parma = load_definitive_edition(), "ab_parma_magica"
    for gift, allowed in (((), False), ((TakenEntry(id="vf_the_gift"),), True)):
        held = (TakenEntry(id="vf_arcane_lore"), *gift)
        said = answer(catalog, LATER, parma, "", virtues_and_flaws=held)
        assert said.allowed == allowed


def test_an_answer_names_the_widest_opener_and_can_leave_one_closer_out(ours: Catalog):
    """DE p. 119: what Ability Block closes must otherwise be learnable."""
    holds = ("vf_lore", "vf_arcane", "vf_block")

    def said(leaving_out: str, *held: str) -> str:
        return answer(ours, LATER, "ab_magic_lore", "", leaving_out, holds=held).words

    assert said("", *holds) == "vf_block keeps them from learning Magic Lore."
    assert said("copy_vf_block", *holds) == "vf_arcane opens Magic Lore to them."
    assert said("copy_vf_block", "vf_block").startswith("They need a Virtue")
    # One kept with no copy id is never the one left out.
    kept = (TakenEntry(id="vf_block"),)
    now = answer(ours, LATER, "ab_magic_lore", "", "", virtues_and_flaws=kept)
    assert now.reason == "closed"


@pytest.mark.parametrize(
    ("holds", "at", "ability", "detail", "opener"),
    [
        (("vf_greek", "vf_dead"), LATER, "ab_dead_language", "Greek", "vf_dead"),
        # What opens every Academic one adds nothing to what this stage lists.
        (("vf_academic", "vf_child"), CHILDHOOD, "ab_judaic_lore", "", "vf_child"),
    ],
)
def test_an_answer_names_what_opens_it_then(
    ours: Catalog,
    holds: tuple[str, ...],
    at: str,
    ability: str,
    detail: str,
    opener: str,
):
    said = answer(ours, at, ability, detail, holds=holds)
    assert said.words.startswith(f"{opener} opens ")


def test_the_gift_lets_them_have_one_kind_of_a_supernatural_ability(ours: Catalog):
    """DE p. 159: a single Supernatural Ability, and each kind is one."""
    who = {
        "holds": ("vf_the_gift",),
        "abilities": (AbilityXp(id="ab_sense", detail="Gold", xp=5),),
    }
    assert answer(ours, LATER, "ab_sense", "gold", **who).reason == "gifted"
    assert answer(ours, LATER, "ab_sense", "Iron", **who).reason == "supernatural"
    assert answer(ours, LATER, "ab_sense", None, **who).reason == "gifted"


@pytest.mark.parametrize(
    ("holds", "xp", "marked"),
    [
        # A score of 1 costs 5, and 15 buys a 2.
        (("vf_glimpse",), {"ab_piercing": 14}, set[str]()),
        (("vf_glimpse",), {"ab_piercing": 15}, {"ab_piercing"}),
        # The Gift's one may be the one that is past what opened it.
        (("vf_glimpse", "vf_the_gift"), {"ab_piercing": 15}, set[str]()),
        (
            ("vf_glimpse", "vf_glimmer", "vf_the_gift"),
            {"ab_piercing": 15, "ab_holy": 14},
            set[str](),
        ),
        (
            ("vf_glimpse", "vf_glimmer", "vf_the_gift"),
            {"ab_piercing": 15, "ab_holy": 15},
            {"ab_piercing", "ab_holy", "Supernatural Abilities"},
        ),
        # What it counts for is what is held to the limit: 10 is 15 here.
        (
            ("vf_glimpse", "vf_glimmer", "vf_half_again", "vf_the_gift"),
            {"ab_piercing": 10, "ab_holy": 15},
            {"ab_piercing", "ab_holy", "Supernatural Abilities"},
        ),
    ],
)
def test_the_gift_covers_one_supernatural_ability_past_what_opened_it(
    ours: Catalog, holds: tuple[str, ...], xp: dict[str, int], marked: set[str]
):
    """DE pp. 64, 136."""
    checks = stands(
        ours,
        virtues_and_flaws=(*RANKED, *(TakenEntry(id=key) for key in holds)),
        abilities=tuple(AbilityXp(id=key, xp=spent) for key, spent in xp.items()),
        creation_ledger=tuple(
            CreationSpend(budget=LATER, buys="abilities", target=key, amount=spent)
            for key, spent in xp.items()
        ),
    )
    assert {step for step, check in checks.items() if check.mark == "✘"} == marked


CONDITIONED = ("vf_greek", "vf_child", "vf_sheltered", "vf_rudiments")


@pytest.mark.parametrize(
    ("asked", "so"),
    [
        (_opens("ab_dead_language", detail="greek"), True),
        (_opens("ab_dead_language"), False),
        (_opens("ab_judaic_lore", stage=CHILDHOOD), True),
        (_opens("ab_judaic_lore"), False),
        (_closes("ab_charm", creation_only=True), True),
        (_closes("ab_charm"), False),
        (_opens("ab_magic_lore", most_score=1), True),
        (_opens("ab_magic_lore"), False),
        # A Virtue whose pack isn't loaded is known by its id and its answers.
        (ASKS_OF_ONE_AWAY, True),
        ({**ASKS_OF_ONE_AWAY, "if_chosen": SECOND}, False),
        ({**ASKS_OF_ONE_AWAY, "least": 0, "most": 0}, False),
        ({**ASKS_OF_ONE_AWAY, "least": 0, "most": 0, "if_chosen": SECOND}, True),
    ],
)
def test_a_condition_asks_for_that_very_fact_or_answer(
    tmp_path: Path, ours: Catalog, asked: dict[str, Any], so: bool
):
    condition = asked if "kind" in asked else {"kind": "fact", "fact": asked}
    needs = {"condition": condition, "words": "That very one."}
    virtue = _virtue("vf_x", requires=[needs])
    catalog = made_up_pack(tmp_path / "asks", virtue, base=ours)
    entry = catalog.get("vf_x")
    assert isinstance(entry, VirtueOrFlaw)
    held = tuple(TakenEntry(id=k) for k in CONDITIONED)
    away = TakenEntry(id="vf_away", choices=(Chosen(**FIRST),))
    character = replace(MAKING, virtues_and_flaws=(*held, away))
    context = RuleContext(
        saga=INFO, character=character, place=NO_AURA, catalog=catalog
    )
    assert matches(entry.requires[0].condition, context) is so


@pytest.mark.parametrize(
    ("who", "at", "ability", "reason", "page"),
    [
        # DE p. 165: no one of another House, even with every Arcane Ability.
        ({"holds": ("vf_arcane",)}, LATER, "ab_heartbeast", "barred", 165),
        ({"house": "house_merinita"}, "in play", "ab_heartbeast", "barred", 165),
        ({**MAGUS, "house": "house_merinita"}, APPRENTICE, "ab_faerie_magic")
        + ("anyone", 158),
        ({**MAGUS, "house": "house_bjornaer"}, APPRENTICE, "ab_heartbeast")
        + ("anyone", 158),
        (MAGUS, APPRENTICE, "ab_enigmatic_wisdom", "anyone", 158),
        ({}, LATER, "ab_enigmatic_wisdom", "unopened", 158),
        # DE p. 158: Spell Mastery Abilities can only be taken by magi.
        ({}, "in play", "ab_mastery", "barred", 158),
        (MAGUS, "in play", "ab_mastery", "anyone", 158),
        (MAGUS, APPRENTICE, "ab_mastery", "anyone", 158),
        (MAGUS, LATER, "ab_mastery", "unopened", 158),
        # DE p. 43: only a Hermetic magus has an apprenticeship.
        ({}, APPRENTICE, "ab_magic_lore", "not_theirs", 49),
        # Nothing but a Virtue is asked of the others, and only in creation.
        ({}, LATER, "ab_swim", "anyone", 158),
        ({}, "in play", "ab_magic_lore", "anyone", 158),
        ({}, "in play", "ab_single_weapon", "anyone", 158),
        # DE pp. 64, 159: Supernatural ones, by The Gift and by its realm.
        ({}, "in play", "ab_second_sight", "supernatural", 64),
        ({"holds": ("vf_the_gift",)}, "in play", "ab_second_sight", "gifted", 64),
        ({"holds": ("vf_the_gift",)}, "in play", "ab_holy", "supernatural", 159),
        ({"abilities": ("ab_holy",)}, "in play", "ab_holy", "held", 64),
        ({"abilities": ("ab_holy",)}, "in play", "ab_piercing", "supernatural", 64),
        ({"holds": ("vf_opened",)}, "in play", "ab_piercing", "opened", 9),
        # DE p. 158: given one that may need to Penetrate, they may learn to.
        ({"given": ("ab_piercing",)}, LATER, "ab_penetration", "opened", 158),
        ({"given": ("ab_holy",)}, LATER, "ab_penetration", "unopened", 158),
        ({"abilities": ("ab_piercing",)}, LATER, "ab_penetration", "unopened", 158),
        # DE p. 170: nothing Second Sight does has to Penetrate.
        ({"given": ("ab_second_sight",)}, LATER, "ab_penetration", "unopened", 158),
        ({"given": ("ab_entrancement",)}, LATER, "ab_penetration", "opened", 158),
        # DE pp. 221, 246: its wind is made by magic, and can knock someone over.
        ({"given": (WIND,)}, LATER, "ab_penetration", "opened", 158),
        ({"holds": ("vf_the_gift",)}, "in play", "ab_dowsing", "gifted", 64),
        # DE p. 170: the Divine realm grants this one, whoever has it.
        ({"holds": ("vf_the_gift",)}, "in play", HOLINESS, "supernatural", 159),
    ],
)
def test_the_type_house_and_realm_of_an_ability_say_who_learns_it(
    ours: Catalog, who: dict[str, Any], at: str, ability: str, reason: str, page: int
):
    given = (
        AbilityXp(id=key, xp=5, granted_xp=5, grants=(TAUGHT,))
        for key in who.get("given", ())
    )
    learned = (AbilityXp(id=key, xp=5) for key in who.get("abilities", ()))
    who = {key: value for key, value in who.items() if key != "given"}
    said = answer(ours, at, ability, "", **{**who, "abilities": (*given, *learned)})
    assert (said.reason, said.citation.page) == (reason, page)
    assert said.words.endswith(".")


@pytest.mark.parametrize(
    ("entry", "words"),
    [
        (_virtue("vf_x", _opens("ab_elsewhere")), "facts.0.target names unknown"),
        (_virtue("vf_x", _opens("vf_tough")), "facts.0.target names unknown"),
        (_virtue("vf_x", _closes("abtype_elsewhere")), "facts.0.target names unknown"),
        (_virtue("vf_x", _closes("house_mercere")), "facts.0.target names unknown"),
        (
            _virtue("vf_x", _opens("ab_swim", stage="ab_swim")),
            "facts.0.stage names unknown",
        ),
        (
            _virtue("vf_x", _opens("house_mercere", stage=CHILDHOOD)),
            "facts.0.target names unknown",
        ),
        (_virtue("vf_x", _opens("ab_swim", detail="Lakes")), "which has no blank"),
        (
            _virtue("vf_x", _opens("abtype_arcane", detail="Greek")),
            "names unknown Ability ",
        ),
        (_virtue("vf_x", _closes("ab_swim", stage=CHILDHOOD)), "takes no stage"),
        (_virtue("vf_x", _opens("ab_swim", creation_only=True)), "never for creation"),
        (_virtue("vf_x", _closes("ab_swim", most_score=1)), "takes no most_score"),
        (_virtue("vf_x", _opens("ab_swim", most_score=0)), "facts.0.most_score"),
        (
            _virtue("vf_x", _opens("ab_swim", most_score=1, stage=CHILDHOOD)),
            "either a stage or a most_score",
        ),
        (
            _virtue("vf_x", _opens("house_mercere", most_score=1)),
            "facts.0.target names unknown",
        ),
        (_virtue("vf_x", must_spend={**SCHOOLING, "xp": 0}), "must_spend.xp"),
        (_virtue("vf_x", must_spend={"xp": 5, "abilities": []}), "needs an Ability"),
        (
            _virtue("vf_x", must_spend={"xp": 5, "abilities": [LATIN, LATIN]}),
            "each is named once",
        ),
        (
            _virtue("vf_x", must_spend={"xp": 5, "abilities": [{"id": "vf_tough"}]}),
            "must_spend.abilities.0 names unknown Ability",
        ),
        (
            _virtue(
                "vf_x",
                must_spend={"xp": 5, "abilities": [LATIN, {"id": "ab_second_sight"}]},
            ),
            "must_spend.abilities.1 names 'ab_second_sight', a Supernatural Ability",
        ),
        (
            _virtue(
                "vf_x",
                blanks=[{"name": "of", "kind": "ability"}],
                creation={
                    "xp_increases": [
                        {"numerator": 1, "denominator": 2, "chosen": "of"}
                        | {"apart_from": f"stage_{stage}"}
                        for stage in (
                            "childhood",
                            "later_life",
                            "apprenticeship",
                            "after_apprenticeship",
                        )
                    ]
                },
            ),
            "increases may be apart from 4 creation stages in all",
        ),
        (_virtue("vf_x", {"name": "closes"}), "closes needs a target"),
        (
            _virtue("vf_x", {"name": "zero_always_botches", "target": "vf_tough"}),
            "facts.0.target names unknown Ability",
        ),
        (
            _virtue("vf_x", {"name": "opens", "chosen": "group"}, blanks=[GROUP]),
            "opens takes no blank",
        ),
        (
            _virtue("vf_x", {"name": "closes", "chosen": "group"}),
            "facts.0.chosen: Value error, the entry has no such blank for an Ability",
        ),
        (
            _virtue(
                "vf_x",
                {"name": "zero_always_botches", "chosen": "group"},
                blanks=[GROUP],
            ),
            "facts.0.chosen: Value error, zero_always_botches is of one Ability",
        ),
        (
            _virtue("vf_x", _closes("ab_swim", chosen="group"), blanks=[GROUP]),
            "use 'chosen' or 'target', not both",
        ),
        (
            _virtue("vf_x", _closes("ab_swim", all_but_chosen=True)),
            "all_but_chosen: Value error, it needs a 'chosen' blank",
        ),
        (
            _virtue("vf_x", _closes("ab_swim", apart_from="ab_swim")),
            "facts.0.apart_from names unknown",
        ),
        (
            _virtue(
                "vf_x",
                {"name": "closes", "chosen": "group", "apart_from": "stage_no"},
                blanks=[GROUP],
            ),
            "facts.0.apart_from names unknown",
        ),
        (
            _virtue("vf_x", _opens("ab_swim", apart_from=CHILDHOOD)),
            "opens is apart from no stage",
        ),
        (
            _virtue("vf_x", blanks=[{**GROUP, "kind": "words"}]),
            "only an Ability blank takes several",
        ),
        (
            _virtue("vf_x", blanks=[{**GROUP, "several": False, "count": 5}]),
            "only a blank that takes several has a count",
        ),
        (
            _virtue("vf_x", blanks=[{**GROUP, "if_chosen": SECOND}, SECOND_ONLY]),
            "blanks.0.if_chosen: Value error, that isn't an answer to a list before it",
        ),
        (
            _virtue(
                "vf_x",
                blanks=[
                    SECOND_ONLY,
                    {"name": "place", "kind": "words", "if_chosen": SECOND},
                ],
                grants={"abilities": [{"id": "ab_area_lore", "chosen": "place"}]},
            ),
            "grants.abilities.0.chosen: Value error, the entry has no such blank",
        ),
        (
            _virtue("vf_x", replaces_stages=[CHILDHOOD]),
            "it has no experience in their place",
        ),
        (
            _virtue(
                "vf_x",
                replaces_stages=[CHILDHOOD, CHILDHOOD],
                creation_xp={"xp": 5, "abilities": [LATIN]},
            ),
            "replaces_stages: Value error, each is named once",
        ),
        (
            _virtue(
                "vf_x",
                replaces_stages=["ab_swim"],
                creation_xp={"xp": 5, "abilities": [LATIN]},
            ),
            "replaces_stages.0 names unknown",
        ),
        (
            _virtue("vf_x", _closes("ab_swim"), _closes("ab_swim", creation_only=True)),
            "the same fact is given twice",
        ),
        (
            _virtue(
                "vf_x",
                _opens("ab_swim"),
                _opens("ab_swim", if_chosen=SECOND),
                blanks=[SECOND_ONLY],
            ),
            "the same fact is given twice",
        ),
        (
            _virtue("vf_x", {"name": "has_the_gift", "detail": "Lakes"}),
            "takes no detail",
        ),
        (
            _virtue("vf_x", _opens("ab_swim", if_chosen=FIRST)),
            "facts.0.if_chosen: Value error, that isn't an answer to a list of the entry's",
        ),
        (
            _virtue("vf_x", _opens("ab_swim", if_chosen=FIRST), blanks=[SECOND_ONLY]),
            "facts.0.if_chosen: Value error, that isn't an answer to a list of the entry's",
        ),
        (
            _virtue("vf_x", requires=[ASKS_AN_ANSWER]),
            "if_chosen can't be written here",
        ),
        (
            _virtue("vf_x", requires=[ASKS_ANOTHERS_BLANK]),
            "asks for an answer that 'vf_tough' can't have",
        ),
        *(
            (
                _virtue(
                    "vf_x",
                    requires=[
                        {
                            "condition": {**ASKS_OF_ONE_AWAY, "if_chosen": empty},
                            "words": "It.",
                        }
                    ],
                ),
                "must not be empty",
            )
            for empty in ({**FIRST, "blank": ""}, {**FIRST, "value": " "})
        ),
        *(
            (
                _virtue("vf_x", requires=[{"condition": asked, "words": "It."}]),
                f"asks for an answer that '{asked['entry']}' can't have",
            )
            for asked in (
                {**ASKS_OF_ONE_AWAY, "entry": of, "if_chosen": answer}
                for of, answer in (
                    ("vf_tough", {"blank": "none", "value": "x"}),
                    (
                        "vf_major_magian_lineage",
                        {"blank": "first ability", "value": "ab_awareness"},
                    ),
                    ("vf_puissant_ability", {"blank": "ability", "value": "ab_no"}),
                    ("vf_puissant_art", {"blank": "art", "value": "ab_awareness"}),
                )
            )
        ),
        ({"type": "arcane", "house": "house_elsewhere"}, "house names unknown House"),
        ({"type": "arcane", "house": ""}, "House id"),
        ({"type": "arcane", "realm": "divine"}, "only a Supernatural Ability"),
        ({"type": "arcane", "may_penetrate": True}, "only a Supernatural Ability"),
        ({"kind": "ability_type", "type": "arcane"}, "'arcane' already has an entry"),
        (
            {"kind": "ability_type", "type": "arcane", "languages": ["Latin"]},
            "languages need a score",
        ),
        (
            {"kind": "ability_type", "type": "arcane", "languages": [""]}
            | {"language_score": 3},
            "each language is named",
        ),
    ],
)
def test_a_pack_that_opens_closes_or_limits_wrongly_is_refused(
    tmp_path: Path, entry: dict[str, Any], words: str
):
    sample: dict[str, Any] = {"id": "ab_x", "name": "X"}
    if "kind" not in entry:
        sample |= {"kind": "ability", "needs_experience": True}
    with pytest.raises(CatalogError) as raised:
        made_up_pack(
            tmp_path / "bad", {**sample, **entry}, base=load_definitive_edition()
        )
    assert words in str(raised.value)


def test_an_ability_they_may_not_learn_is_saved_marked_and_may_hold_them_back(
    path: Path, strict: bool, ours: Catalog
):
    """Creation advises: no spend is refused, and only a saga that enforces
    the rules keeps them from play."""
    holds = (*SUITED, TakenEntry(id="vf_sheltered"), TakenEntry(id="vf_child"))
    with writer_on(path, catalog=ours) as writer:
        writer.admit("ana", "player")
        place(
            writer,
            path,
            type="magus",
            house="house_plain",
            year_of_birth=SERVED,
            stamina=1,
        )
        place(writer, path, abilities=LEAST, virtues_and_flaws=holds)

        def spend(budget: str, ability: str, step: str | None, words: str = "") -> None:
            asked = partial(SpendCreationXp, budget=budget, amount=5, target=ability)
            assert isinstance(send(writer, path, asked), Applied)
            before = everything(path)
            done = send(writer, path, FinishCreation)
            held_back = bool(step) and strict
            assert isinstance(done, Refused if held_back else Applied)
            assert (everything(path) == before) is held_back
            marked = {check.step: check for check in done.checks if check.mark == "✘"}
            assert set(marked) == ({step} if step else set())
            if step:
                assert words in marked[step].words
            edit(writer, path, play_state="In Creation")
            assert isinstance(send(writer, path, RefundCreationXp, line=0), Applied)

        spend(CHILDHOOD, "ab_judaic_lore", None)
        spend(CHILDHOOD, "ab_etiquette", "Early Childhood", "can't be spent on")
        spend(LATER, "ab_magic_lore", "Later Life", "needs a Virtue")
        spend(APPRENTICE, "ab_magic_lore", None)
        spend(APPRENTICE, "ab_heartbeast", "Heartbeast", "Only House Bjornaer")
        spend(CHILDHOOD, "ab_charm", "Charm", "vf_sheltered keeps them")


MAGIC_LORE = (LATER, "ab_magic_lore", "")
LEARNS_LATIN = (LATER, "ab_dead_language", "Latin")
MUSIC = (LATER, "ab_music", "")
MEDICINE = (LATER, "ab_medicine", "")


@pytest.mark.parametrize(
    ("holds", "spends", "marked", "words"),
    [
        # DE p. 136: a score of 1 but no more, which 14 still buys and 15 doesn't.
        (("vf_rudiments",), [(MAGIC_LORE, 14)], None, ""),
        (("vf_rudiments",), [(MAGIC_LORE, 9), (MAGIC_LORE, 6)], ("Magic Lore", "✘"))
        + ("vf_rudiments opens Magic Lore to them only up to a score of 1.",),
        (("vf_rudiments", "vf_dabbler"), [(MAGIC_LORE, 15)], None, ""),
        (("vf_rudiments", "vf_lore"), [(MAGIC_LORE, 30)], None, ""),
        (("vf_glimpse",), [((LATER, "ab_piercing", ""), 14)], None, ""),
        # DE p. 122: 25 from the normal budget, and no more on Academic ones.
        (("vf_schooled",), [], ("vf_schooled", "○"), "at least 25 experience points"),
        (("vf_schooled",), [(LEARNS_LATIN, 24)], ("vf_schooled", "✘"), "24 so far"),
        (("vf_schooled",), [(LEARNS_LATIN, 20), (MUSIC, 5)], None, ""),
        (("vf_schooled",), [(LEARNS_LATIN, 26)], ("vf_schooled", "✘"))
        + ("no more than 25 experience points",),
        (("vf_schooled",), [(LEARNS_LATIN, 25), (MUSIC, 30)], None, ""),
        (("vf_schooled", "vf_dead"), [(LEARNS_LATIN, 30)], None, ""),
        # What a score of 1 allows takes nothing from what another opens.
        (("vf_healer", "vf_primer"), [(MEDICINE, 10), (LEARNS_LATIN, 14)], None, ""),
        (
            ("vf_healer", "vf_primer"),
            [(MEDICINE, 10), (LEARNS_LATIN, 15)],
            ("vf_healer", "✘"),
            "no more than 10 experience points in all, not 25",
        ),
        # One Ability that two open draws on both, whichever is held first.
        (("vf_schooled", "vf_healer"), [(MEDICINE, 5), (LEARNS_LATIN, 30)], None, ""),
        (("vf_healer", "vf_schooled"), [(LEARNS_LATIN, 30), (MEDICINE, 5)], None, ""),
        (
            ("vf_healer", "vf_schooled"),
            [(LEARNS_LATIN, 25), (MEDICINE, 11)],
            ("vf_healer", "✘"),
            "not 11",
        ),
        # Three find room for all, though the first could take any of them.
        (tuple(SHARING), [((LATER, a, ""), 10) for a in SHARING["vf_first"]], None, ""),
        # What another Virtue gives isn't from the experience everyone has.
        (
            ("vf_schooled", "vf_tutored"),
            [(("vf_tutored", "ab_dead_language", "Latin"), 30)],
            ("vf_schooled", "○"),
            "0 so far",
        ),
        (
            ("vf_schooled",),
            [(MUSIC, 25), (MEDICINE, 5)],
            ("Later Life", "✘"),
            "needs a Virtue",
        ),
    ],
)
def test_an_ability_opened_only_so_far_is_marked_past_it(
    path: Path,
    strict: bool,
    ours: Catalog,
    holds: tuple[str, ...],
    spends: list[tuple[tuple[str, str, str], int]],
    marked: tuple[str, str] | None,
    words: str,
):
    with writer_on(path, catalog=ours) as writer:
        writer.admit("ana", "player")
        held = tuple(TakenEntry(id=key) for key in holds)
        edit(writer, path, stamina=1, virtues_and_flaws=(*RANKED, *held))
        for (budget, ability, detail), amount in spends:
            asked = partial(SpendCreationXp, budget=budget, amount=amount)
            asked = partial(asked, target=ability, detail=detail)
            assert isinstance(send(writer, path, asked), Applied)
        finish = partial(send, writer, path, FinishCreation)
        if marked and strict:
            done = assert_refused_unchanged(writer, path, finish)
        else:
            done = finish()
            assert isinstance(done, Applied)
        unmet = {c.step: c for c in done.checks if c.is_unmet}
        assert {(c.step, c.mark) for c in unmet.values()} == {marked} - {None}
        if marked:
            assert words in unmet[marked[0]].words


def test_a_mythic_kinds_virtue_opens_none_of_the_abilities_its_kind_must_have(
    ours: Catalog,
):
    """DE pp. 57-58, 79, 99, 109: a kind asks for a score in Abilities that take
    a Virtue, and its own Virtue doesn't say it opens them."""
    asked: set[str] = set()
    for kind in ours.entries.values():
        if not isinstance(kind, MythicCompanionKind):
            continue
        for need in kind.minimums:
            entry = ours.get(need.id)
            if not isinstance(entry, Ability):
                continue  # Only what is learned is asked about, not what is given.
            if entry.type in {"general", "supernatural"}:
                continue
            holds = (kind.type_virtue,)
            asked_for = answer(ours, LATER, need.id, need.detail, holds=holds)
            assert asked_for.reason == "unopened"
            asked.add(need.id)
    lores = {"ab_faerie_lore", "ab_dominion_lore", "ab_magic_lore"}
    assert asked == {*lores, "ab_dead_language", "ab_penetration"}


ARTES = AbilityXp(id="ab_artes_liberales", xp=5)


@pytest.mark.parametrize(
    ("abilities", "mark"),
    [
        # DE p. 158: Latin, Greek, Hebrew or Arabic at 3, which costs 30.
        ((ARTES,), "☞"),
        ((ARTES, AbilityXp(id="ab_dead_language", detail="Greek", xp=29)), "☞"),
        ((ARTES, AbilityXp(id="ab_dead_language", detail="Greek", xp=30)), None),
        # DE p. 168: learned as a living language, it is the same one.
        ((ARTES, AbilityXp(id="ab_living_language", detail="arabic", xp=30)), None),
        ((ARTES, AbilityXp(id="ab_living_language", detail="Occitan", xp=75)), "☞"),
        # Learning a language takes no other, and what was given wasn't learned.
        ((AbilityXp(id="ab_dead_language", detail="Greek", xp=5),), None),
        ((replace(ARTES, granted_xp=5, grants=(TAUGHT,)),), None),
        ((AbilityXp(id="ab_magic_lore", xp=5),), None),
    ],
)
def test_an_academic_ability_advises_a_scholars_language(
    ours: Catalog, abilities: tuple[AbilityXp, ...], mark: str | None
):
    check = stands(ours, abilities=abilities).get("Academic Abilities: language")
    assert (check and check.mark) == mark
    assert check is None or check.citation.page == 158
    # Whoever has yet to learn one is told the same, and may.
    academic = answer(ours, "in play", ARTES.id, "", abilities=abilities)
    assert academic.allowed
    if ARTES in abilities:
        assert academic.advice == check


def test_an_ability_with_no_specialty_is_named_unless_it_takes_none(ours: Catalog):
    """DE p. 157: each Ability except Spell Mastery."""
    held = [
        AbilityXp(id=key, xp=xp)
        for key, xp in (("ab_swim", 5), ("ab_mastery", 5), ("ab_plain", 5))
    ]
    chosen = AbilityXp(id="ab_awareness", specialty="alertness", xp=5)
    yet_to_begin = AbilityXp(id="ab_charm", specialty="", xp=0)
    now = stands(ours, abilities=(*held, chosen, yet_to_begin))["Specializations"]
    assert (now.mark, now.citation.page) == ("☞", 157)
    assert now.words == "Each should have a specialty: Swim."
    assert "Specializations" not in stands(ours, abilities=(chosen, *held[1:]))


def test_advice_on_what_they_learned_never_holds_them_back(path: Path, ours: Catalog):
    with writer_on(path, catalog=ours) as writer:
        writer.admit("ana", "player")
        place(
            writer,
            path,
            type="magus",
            house="house_plain",
            year_of_birth=SERVED,
            stamina=1,
        )
        place(writer, path, abilities=LEAST, virtues_and_flaws=SUITED)
        asked = partial(SpendCreationXp, budget=APPRENTICE, amount=5, target=ARTES.id)
        assert isinstance(send(writer, path, asked), Applied)
        advised = {each.step for each in checks_of(writer, path) if each.mark == "☞"}
        assert advised >= {"Specializations", "Academic Abilities: language"}
        assert isinstance(send(writer, path, FinishCreation), Applied)


def test_every_type_ships_its_row(ours: Catalog):
    """DE pp. 157-159: who may ever learn one, and what else it takes."""
    tongues = ("Latin", "Greek", "Hebrew", "Arabic")
    anyone = (158, (), (), 0, True)
    rows: dict[AbilityType, tuple[object, ...]] = {
        "general": anyone,
        "academic": (158, (), tongues, 3, True),
        "arcane": anyone,
        "martial": anyone,
        "spell_mastery": (158, ("magus",), (), 0, False),
        "supernatural": (159, (), (), 0, True),
    }
    assert set(rows) == set(ABILITY_TYPES)
    for type, expected in rows.items():
        row = ours.ability_type(type)
        assert isinstance(row, AbilityTypeEntry)
        asks = (row.languages, row.language_score, row.takes_specialization)
        assert (row.citation.page, row.character_types, *asks) == expected
        assert row.text and not re.search(r"<|\]\(", row.text)
        assert bool(row.summary) == (len(row.text) > 750)
