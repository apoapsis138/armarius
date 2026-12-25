"""Who may learn an Ability, and what the creation checklist says of one that
they may not (DE pp. 64, 157-159, 165 and 167)."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, made_up_pack, writer_on
from creation_kit import (  # noqa: F401
    APPRENTICE,
    CHILDHOOD,
    LATER,
    LEAST,
    MAKING,
    SUITED,
    TAUGHT,
    drawn,
    edit,
    path_fixture,
    send,
    strict_fixture,
)

from armarius.catalog import (
    Ability,
    Catalog,
    CatalogError,
    CreationStage,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    FinishCreation,
    RefundCreationXp,
    Refused,
    SpendCreationXp,
)
from armarius.records import AbilityXp, TakenEntry
from armarius.rules import NO_AURA, Access, RuleContext, ability_access


def _virtue(key: str, *facts: dict[str, Any], **more: Any) -> dict[str, Any]:
    entry = {"id": key, "name": key, "kind": "virtue", "size": "free"}
    return {**entry, "category": "general", "facts": list(facts), **more}


def _opens(target: str, **more: Any) -> dict[str, Any]:
    return {"name": "opens", "target": target, **more}


def _closes(target: str, **more: Any) -> dict[str, Any]:
    return {"name": "closes", "target": target, **more}


HOMEBREW = (
    _virtue("vf_arcane", _opens("abtype_arcane")),
    _virtue("vf_lore", _opens("ab_magic_lore")),
    _virtue("vf_greek", _opens("ab_dead_language", detail="Greek")),
    _virtue("vf_child", _opens("ab_judaic_lore", stage=CHILDHOOD)),
    _virtue("vf_block", _closes("abtype_arcane")),
    _virtue("vf_sheltered", _closes("ab_charm", creation_only=True)),
    _virtue("vf_fumbler", _closes("ab_craft", detail="Pottery")),
    _virtue("vf_piercer", grants={"abilities": [{"id": "ab_piercing"}]}),
    _virtue("vf_opened", _opens("ab_piercing")),
    *(
        {"id": key, "name": key, "kind": "ability", "type": kind}
        | {"needs_experience": True, **more}
        for key, kind, more in (
            ("ab_piercing", "supernatural", {"may_penetrate": True}),
            ("ab_holy", "supernatural", {"realm": "divine"}),
            ("ab_mastery", "spell_mastery", {}),
        )
    ),
)


@pytest.fixture(name="ours")
def ours_fixture(tmp_path: Path) -> Catalog:
    return made_up_pack(tmp_path / "ours", *HOMEBREW, base=drawn())


def answer(
    catalog: Catalog,
    at: str,
    ability: str,
    detail: str | None = None,
    leaving_out: str | None = None,
    **who: Any,
) -> Access:
    """What the rules say of Darius, changed as asked, learning the Ability at
    that stage or in play."""
    who["virtues_and_flaws"] = tuple(
        TakenEntry(id=key, copy_id=f"copy_{key}") for key in who.pop("holds", ())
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
        # Only one that names the stage adds to what the stage lists.
        ((), CHILDHOOD, "ab_judaic_lore", "", "unlisted"),
        (("vf_child",), CHILDHOOD, "ab_judaic_lore", "", "opened"),
        (("vf_child",), CHILDHOOD, "ab_etiquette", "", "unlisted"),
        (("vf_arcane",), CHILDHOOD, "ab_magic_lore", "", "unlisted"),
        # What closes one counts before all that opens it.
        (("vf_arcane", "vf_lore", "vf_block"), LATER, "ab_magic_lore", "", "closed"),
        (("vf_block",), "in play", "ab_magic_lore", "", "closed"),
        (("vf_sheltered",), LATER, "ab_charm", "", "closed"),
        (("vf_sheltered",), "in play", "ab_charm", "", "anyone"),
        (("vf_fumbler",), LATER, "ab_craft", "pottery", "closed"),
        (("vf_fumbler",), LATER, "ab_craft", "Weaving", "anyone"),
        (("vf_fumbler",), LATER, "ab_craft", None, "anyone"),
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


def test_an_answer_names_the_widest_opener_and_can_leave_one_closer_out(ours: Catalog):
    """DE p. 119: what Ability Block closes must otherwise be learnable."""
    holds = ("vf_lore", "vf_arcane", "vf_block")

    def said(leaving_out: str | None, *held: str) -> str:
        return answer(ours, LATER, "ab_magic_lore", "", leaving_out, holds=held).words

    assert said(None, *holds) == "vf_block keeps them from learning Magic Lore."
    assert said("copy_vf_block", *holds) == "vf_arcane opens Magic Lore to them."
    assert said("copy_vf_block", "vf_block").startswith("They need a Virtue")


@pytest.mark.parametrize(
    ("who", "at", "ability", "reason", "page"),
    [
        # DE p. 165: no one of another House, even with every Arcane Ability.
        ({"holds": ("vf_arcane",)}, LATER, "ab_heartbeast", "barred", 165),
        ({"house": "house_merinita"}, "in play", "ab_heartbeast", "barred", 165),
        ({"house": "house_merinita"}, APPRENTICE, "ab_faerie_magic", "anyone", 158),
        ({"house": "house_bjornaer"}, APPRENTICE, "ab_heartbeast", "anyone", 158),
        ({}, APPRENTICE, "ab_enigmatic_wisdom", "anyone", 158),
        ({}, LATER, "ab_enigmatic_wisdom", "unopened", 158),
        # DE p. 158: Spell Mastery Abilities can only be taken by magi.
        ({}, "in play", "ab_mastery", "barred", 158),
        ({"type": "magus"}, "in play", "ab_mastery", "anyone", 158),
        # Nothing but a Virtue is asked of the others, and only in creation.
        ({}, LATER, "ab_swim", "anyone", 158),
        ({}, "in play", "ab_magic_lore", "anyone", 158),
        ({}, "in play", "ab_single_weapon", "anyone", 158),
        # DE pp. 64, 159: Supernatural ones, by The Gift and by its realm.
        ({}, "in play", "ab_second_sight", "supernatural", 64),
        ({"holds": ("vf_the_gift",)}, "in play", "ab_second_sight", "gifted", 64),
        ({"holds": ("vf_the_gift",)}, "in play", "ab_holy", "supernatural", 64),
        ({"abilities": ("ab_holy",)}, "in play", "ab_holy", "held", 64),
        ({"abilities": ("ab_holy",)}, "in play", "ab_piercing", "supernatural", 64),
        ({"holds": ("vf_opened",)}, "in play", "ab_piercing", "opened", 9),
        # DE p. 158: given one that may need to Penetrate, they may learn to.
        ({"given": ("ab_piercing",)}, LATER, "ab_penetration", "opened", 158),
        ({"given": ("ab_holy",)}, LATER, "ab_penetration", "unopened", 158),
        ({"abilities": ("ab_piercing",)}, LATER, "ab_penetration", "unopened", 158),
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
        (_virtue("vf_x", _closes("ab_swim", stage=CHILDHOOD)), "takes no stage"),
        (_virtue("vf_x", _opens("ab_swim", creation_only=True)), "never for creation"),
        (_virtue("vf_x", {"name": "closes"}), "closes needs a target"),
        (
            _virtue("vf_x", _closes("ab_swim"), _closes("ab_swim", creation_only=True)),
            "the same fact is given twice",
        ),
        (
            _virtue("vf_x", {"name": "has_the_gift", "detail": "Lakes"}),
            "takes no detail",
        ),
        ({"type": "arcane", "house": "house_elsewhere"}, "house names unknown House"),
        ({"type": "arcane", "realm": "divine"}, "only a Supernatural Ability"),
        ({"type": "arcane", "may_penetrate": True}, "only a Supernatural Ability"),
        ({"kind": "ability_type", "type": "arcane"}, "'arcane' already has an entry"),
        (
            {"kind": "ability_type", "type": "arcane", "languages": ["Latin"]},
            "languages need a score",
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
        edit(writer, path, type="magus", house="house_plain", stamina=1)
        edit(writer, path, abilities=LEAST, virtues_and_flaws=holds)

        def spend(budget: str, ability: str, step: str | None, words: str = "") -> None:
            """Spend on it, and see that `step` alone is then marked for it."""
            asked = partial(SpendCreationXp, budget=budget, amount=5, target=ability)
            assert isinstance(send(writer, path, asked), Applied)
            done = send(writer, path, FinishCreation)
            assert isinstance(done, Refused if step and strict else Applied)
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
