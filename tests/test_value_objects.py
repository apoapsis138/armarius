"""Value Objects for normalized Ability keys and non-blank text identity."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import new_saga

from armarius.catalog import (
    DE_BOOK,
    Ability,
    Catalog,
    Citation,
    EntryRef,
    Modifier,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.records import (
    AbilityKey,
    AbilityXp,
    Character,
    CreationSpend,
    Grant,
    NonBlankText,
    SagaInfo,
    TakenEntry,
)
from armarius.rules import (
    RuleContext,
    ability_held,
    ability_key,
    ability_score_total,
    collect_modifiers,
    grant_ability,
    refund_xp,
    spend_xp,
)
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
SAGA = SagaInfo(name="Test", year=1220, season="Spring")
CITE = Citation(book=DE_BOOK, page=49, verified=True)


def test_non_blank_text_trims_preserves_display_and_folds_identity() -> None:
    """NonBlankText trims display text, rejects blank input, and compares by
    canonical whitespace-collapsed, case-folded identity."""
    latin = NonBlankText("  Latin  ")
    lower = NonBlankText("latin")
    spaced = NonBlankText("Area   Lore")
    compact = NonBlankText("area lore")

    assert latin.text == "Latin"
    assert str(latin) == "Latin"
    assert latin.canonical == "latin"
    assert latin == lower
    assert hash(latin) == hash(lower)
    assert spaced == compact
    assert hash(spaced) == hash(compact)
    assert {latin: 1}[lower] == 1

    for bad in ("", "   ", "\t\n "):
        with pytest.raises(ValueError, match="must not be empty"):
            NonBlankText(bad)


def test_ability_key_trims_preserves_display_and_matches_canonically() -> None:
    """AbilityKey validates catalog id, trims detail, preserves display text,
    and hashes/compares by canonical `(ability_id, folded_detail)`."""
    first = AbilityKey("ab_area_lore", "  Black   Forest ")
    second = AbilityKey("ab_area_lore", "black forest")
    bare = AbilityKey("ab_area_lore")
    blank_detail = AbilityKey("ab_area_lore", "   ")

    assert first.detail == "Black   Forest"
    assert first.canonical == ("ab_area_lore", "black forest")
    assert first == second
    assert hash(first) == hash(second)
    assert bare == blank_detail
    assert bare.matches(first)
    assert first.matches(second)
    assert not first.matches(AbilityKey("ab_area_lore", "Rhine"))

    with pytest.raises(ValueError, match="catalog id"):
        AbilityKey("Not Valid!", "Latin")


def test_ability_lookups_grants_ledger_and_modifiers_match_across_case_and_spaces(
    tmp_path: Path,
) -> None:
    """Case and whitespace variants of an Ability detail resolve to the same
    held Ability across grants, ledger spends/refunds, ability_use, modifiers,
    and store round-trips while keeping display casing."""
    grant = Grant(reason="given by House", book=DE_BOOK, page=49)
    character = Character(id="ch-1", name="Elena", play_state="In Creation")
    character = grant_ability(
        character, EntryRef(id="ab_dead_language", detail="Latin"), grant
    )
    spend = CreationSpend(
        budget="stage_later_life", target="ab_dead_language", detail="latin", amount=10
    )
    character = spend_xp(character, spend, specialty="Hermetic")

    # Display casing from the original grant is preserved; xp combines.
    held = ability_held(character, "ab_dead_language", "  LATIN  ")
    assert held.detail == "Latin"
    assert held.xp == 15
    assert ability_key("ab_dead_language", "LATIN") == held.key

    # Rolling with a different-case detail still finds the held Ability & specialty.
    ability = CATALOG.get("ab_dead_language")
    assert isinstance(ability, Ability)
    ctx = RuleContext(saga=SAGA, character=character, place=None, catalog=CATALOG)
    used = ability_score_total(ctx, ability, detail="latin", specialty=True)
    assert used.total == 3  # score 2 (15 xp) + 1 specialty

    # A Modifier targeting "Latin" matches a lookup for "latin".
    bonus = VirtueOrFlaw(
        id="vf_latin_bonus",
        name="Latin Scholar",
        kind="virtue",
        size="minor",
        category="general",
        citation=CITE,
        modifiers=(
            Modifier(
                total="ability",
                target="ab_dead_language",
                detail="Latin",
                amount=2,
            ),
        ),
    )
    cat = Catalog(entries={**CATALOG.entries, bonus.id: bonus})
    with_virtue = Character(
        id="ch-1",
        name="Elena",
        play_state="In Creation",
        abilities=character.abilities,
        virtues_and_flaws=(TakenEntry(id=bonus.id, copy_id="c1"),),
    )
    vctx = RuleContext(saga=SAGA, character=with_virtue, place=None, catalog=cat)
    mod_lines, _ = collect_modifiers(
        vctx, "ability", "ab_dead_language", detail="latin"
    )
    assert sum(line.amount for line in mod_lines) == 2

    # Refunding a mixed-case ledger spend removes xp from the held Ability.
    mismatch_ledger = Character(
        id="ch-1",
        name="Elena",
        play_state="In Creation",
        abilities=(AbilityXp(id="ab_dead_language", detail="Latin", xp=15),),
        creation_ledger=(spend,),
    )
    refunded = refund_xp(mismatch_ledger, 0)
    assert ability_held(refunded, "ab_dead_language", "Latin").xp == 5

    # Round-trip through SQLite store keeps plain string JSON representation.
    saga_path = new_saga(tmp_path, character)
    with SagaReader.open(saga_path) as saga:
        stored = saga.get(Character, "ch-1")
    assert stored is not None
    assert stored.record == character
    assert stored.record.abilities[0].detail == "Latin"
