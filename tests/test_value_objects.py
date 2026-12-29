"""Value Objects for normalized Ability keys and non-blank text identity."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import new_saga

from armarius.catalog import (
    DE_BOOK,
    Ability,
    Blank,
    Catalog,
    Citation,
    CreationStage,
    EntryRef,
    GivenAbility,
    Grants,
    Modifier,
    VirtueOrFlaw,
    abbreviation_problem,
    load_definitive_edition,
)
from armarius.port import Typed, character_worksheet
from armarius.port.traits import ReputationForm, TraitForm
from armarius.records import (
    AbilityKey,
    AbilityXp,
    Character,
    Chosen,
    CreationSpend,
    Grant,
    NonBlankText,
    PersonalityTrait,
    Reputation,
    SagaInfo,
    TakenEntry,
)
from armarius.rules import (
    RuleContext,
    ability_held,
    ability_key,
    ability_score_total,
    check_experience,
    collect_modifiers,
    grant_ability,
    held_traits,
    personality_roll,
    refund_xp,
    replaced_by,
    reputation_roll,
    spend_xp,
    take_entry,
    with_reputation,
)
from armarius.rules.ledger import as_they_were
from armarius.rules.taking import paid_copies
from armarius.seats import DESKTOP
from armarius.store import SagaReader
from armarius.store.transfer import export_saga

CATALOG = load_definitive_edition()
SAGA = SagaInfo(name="Test", year=1220, season="Spring")
CITE = Citation(book=DE_BOOK, page=49, verified=True)


def test_non_blank_text_trims_preserves_display_and_folds_identity() -> None:
    """NonBlankText trims display text, rejects blank/non-text input, and
    compares by canonical whitespace-collapsed, case-folded identity."""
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
    with pytest.raises(ValueError, match="must be text"):
        NonBlankText(cast(Any, None))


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
    with pytest.raises(ValueError, match="must be text"):
        AbilityKey("ab_area_lore", cast(Any, 42))


def test_ability_lookups_grants_ledger_and_modifiers_match_across_case_and_spaces(
    tmp_path: Path,
) -> None:
    """Case and whitespace variants of an Ability detail resolve to the same
    held Ability across grants, ledger spends/refunds, ability_use, modifiers,
    and SQLite JSON round-trips while keeping display casing."""
    grant = Grant(reason="given by House", book=DE_BOOK, page=49)
    character = Character(id="ch-1", name="Elena", play_state="In Creation")
    character = grant_ability(
        character, EntryRef(id="ab_dead_language", detail="Latin"), grant
    )
    spend = CreationSpend(
        budget="stage_later_life", target="ab_dead_language", detail="latin", amount=10
    )
    character = spend_xp(character, spend, specialty="Hermetic")

    held = ability_held(character, "ab_dead_language", "  LATIN  ")
    assert held.detail == "Latin"
    assert held.xp == 15
    assert ability_key("ab_dead_language", "LATIN") == held.key

    # Rolling with padded/different-case detail finds both held Ability and modifiers.
    ability = CATALOG.get("ab_dead_language")
    assert isinstance(ability, Ability)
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
    used = ability_score_total(vctx, ability, detail="  latin  ", specialty=True)
    assert used.total == 5  # score 2 (15 xp) + 1 specialty + 2 Latin Scholar
    mod_lines, _ = collect_modifiers(
        vctx, "ability", "ab_dead_language", detail="latin"
    )
    assert sum(line.amount for line in mod_lines) == 2

    # Refunding the normalized spend removes the 10 xp while keeping the 5 granted xp.
    refunded = refund_xp(character, 0)
    assert ability_held(refunded, "ab_dead_language", "Latin").xp == 5

    # A line in another case is still the Ability's, and with the last of its
    # experience its specialty goes.
    for left, specialty in ((5, "Prayers"), (0, "")):
        respelt = replace(
            character,
            abilities=(
                AbilityXp(
                    id="ab_dead_language",
                    detail="LATIN",
                    xp=10 + left,
                    specialty="Prayers",
                ),
            ),
        )
        back = ability_held(refund_xp(respelt, 0), "ab_dead_language", "latin")
        assert (back.xp, back.specialty) == (left, specialty)

    saga_path = new_saga(tmp_path, character)
    with SagaReader.open(saga_path) as saga:
        payload = json.loads(export_saga(saga))
        stored = saga.get(Character, "ch-1")
    chars = cast(list[dict[str, Any]], payload["records"]["character"])
    assert chars[0]["abilities"][0]["detail"] == "Latin"
    assert stored is not None
    assert stored.record == character


def test_legacy_case_twins_stay_separate_across_refund_as_they_were_and_advice() -> (
    None
):
    """Legacy saved characters holding two case-twin Abilities keep each twin
    distinct in `as_they_were`, `refund_xp` (regardless of refund order), and
    hand-edited advice without losing display casing."""
    after_app = CATALOG.get("stage_after_apprenticeship")
    childhood = CATALOG.get("stage_childhood")
    assert isinstance(after_app, CreationStage) and after_app.follows
    assert isinstance(childhood, CreationStage)
    twins = Character(
        id="ch-2",
        name="Titus",
        play_state="In Creation",
        year_of_birth=1195,
        abilities=(
            AbilityXp(id="ab_dead_language", detail="Latin", xp=30),
            AbilityXp(id="ab_dead_language", detail="latin", xp=30),
        ),
        creation_ledger=(
            CreationSpend(
                budget="stage_after_apprenticeship",
                target="ab_dead_language",
                detail="Latin",
                amount=20,
                age=23,
            ),
        ),
    )
    earlier = as_they_were(
        RuleContext(saga=SAGA, character=twins, place=None, catalog=CATALOG),
        childhood,
        None,
    )
    by_exact = {(a.id, a.detail): a.xp for a in earlier.abilities}
    assert by_exact["ab_dead_language", "Latin"] == 10
    assert by_exact["ab_dead_language", "latin"] == 30

    # A line whose own twin was deleted is the survivor's, in either order, as it
    # is where what a budget paid is counted.
    deleted_twin = Character(
        id="ch-2",
        name="Titus",
        play_state="In Creation",
        abilities=(AbilityXp(id="ab_dead_language", detail="latin", xp=20),),
        creation_ledger=(
            CreationSpend(
                budget="stage_later_life",
                target="ab_dead_language",
                detail="Latin",
                amount=10,
            ),
            CreationSpend(
                budget="stage_later_life",
                target="ab_dead_language",
                detail="latin",
                amount=5,
            ),
        ),
    )
    order_a = refund_xp(refund_xp(deleted_twin, 0), 0)
    order_b = refund_xp(refund_xp(deleted_twin, 1), 0)
    assert ability_held(order_a, "ab_dead_language", "latin").xp == 5
    assert ability_held(order_b, "ab_dead_language", "latin").xp == 5

    # Deleted Ability with a "Latin" ledger line preserves "Latin" display casing.
    unheld = Character(
        id="ch-2",
        name="Titus",
        play_state="In Creation",
        creation_ledger=(
            CreationSpend(
                budget="stage_later_life",
                target="ab_dead_language",
                detail="Latin",
                amount=10,
            ),
        ),
    )
    checks = check_experience(
        RuleContext(saga=SAGA, character=unheld, place=None, catalog=CATALOG)
    )
    by_hand = next(c for c in checks if c.step == "Experience by hand")
    assert "Latin" in by_hand.words


def test_catalog_book_titles_specialties_grants_and_abbreviations_normalize() -> None:
    """Catalog Citations trim book titles and reject whitespace-only or non-text
    titles; specialties, Grants abilities, and source abbreviations reject case
    duplicates."""
    trimmed = Citation(book=f"  {DE_BOOK}  ", page=49, verified=True)
    assert trimmed.book == DE_BOOK
    assert trimmed.printed == "DE p. 49"

    with pytest.raises(ValueError, match="must not be empty"):
        Citation(book="   ", page=1, verified=True)
    with pytest.raises(ValueError, match="must be text"):
        Citation(book=cast(Any, None), page=1, verified=True)

    with pytest.raises(ValueError, match="duplicates"):
        Ability(
            id="ab_craft",
            name="Craft",
            type="general",
            needs_experience=False,
            citation=CITE,
            specialties=("Smithing", "smithing"),
        )

    with pytest.raises(ValueError, match="must not repeat"):
        Grants(
            abilities=(
                GivenAbility(id="ab_dead_language", detail="Latin"),
                GivenAbility(id="ab_dead_language", detail="latin"),
            )
        )

    assert "already a book's abbreviation" in abbreviation_problem("  de  ", ())
    assert "Give the source an abbreviation" in abbreviation_problem("   ", ())


def test_traits_and_reputations_match_canonically_and_preserve_legacy_twins(
    tmp_path: Path,
) -> None:
    """Personality Traits and Reputations compare canonically across rules and
    forms while keeping legacy case-twin Reputations addressable individually."""
    rep_type = "table_reputation_local"
    coward_upper = Reputation(content="Coward", type=rep_type, bad=True, xp=5)
    coward_lower = Reputation(content="coward", type=rep_type, bad=True, xp=30)
    hero = Reputation(
        content="Hero",
        type=rep_type,
        bad=False,
        xp=5,
        replaces="coward",
        replaces_type=rep_type,
    )
    legacy_self = Reputation(
        content="Brave",
        type=rep_type,
        bad=False,
        xp=5,
        replaces="brave",
        replaces_type=rep_type,
    )
    character = Character(
        id="ch-3",
        name="Marcus",
        known=True,
        personality_traits=(PersonalityTrait(name="Brave", score=2),),
        reputations=(coward_upper, coward_lower, hero, legacy_self),
    )
    saga_path = new_saga(tmp_path, character)
    with SagaReader.open(saga_path) as saga:
        stored = saga.get(Character, "ch-3")
        assert stored is not None and stored.record == character
        trait_form = TraitForm(character_id="ch-3").request(saga, DESKTOP, CATALOG)
        assert trait_form is not None
        assert "already" in trait_form.asks({"name": "  brave  ", "score": 1}).problem

        rep_form = ReputationForm(character_id="ch-3").request(saga, DESKTOP, CATALOG)
        assert rep_form is not None
        dup_asked = rep_form.asks(
            {"content": "  hero ", "type": rep_type, "score": 1, "bad": False}
        )
        assert "already" in dup_asked.problem

        # Editing score of one legacy case-twin Reputation succeeds.
        edit_lower = ReputationForm(
            character_id="ch-3", reputation=coward_lower
        ).request(saga, DESKTOP, CATALOG)
        assert edit_lower is not None
        assert edit_lower.asks({"score": 4}).problem == ""

        # Editing score of a legacy Reputation that replaces its case-twin succeeds.
        edit_self = ReputationForm(character_id="ch-3", reputation=legacy_self).request(
            saga, DESKTOP, CATALOG
        )
        assert edit_self is not None
        assert edit_self.asks({"score": 2}).problem == ""

    ctx = RuleContext(saga=SAGA, character=character, place=None, catalog=CATALOG)
    assert held_traits(ctx)[0].name == "Brave"
    breakdown, _ = personality_roll(ctx, trait="  brave  ", ease_factor=9)
    assert breakdown.total == 2

    # Legacy case-twin Reputations resolve exact-first on roll, replaced_by, and delete.
    lower_roll, _ = reputation_roll(
        ctx, content="coward", type=rep_type, given_by=None, step=6
    )
    assert lower_roll.total == 3
    replaced = replaced_by(ctx, hero)
    assert replaced is not None and replaced.content == "coward"
    after_delete = with_reputation(ctx, coward_upper, None)
    hero_after = next(r for r in after_delete.reputations if r.content == "Hero")
    assert hero_after.replaces == "coward"

    # Deleting the second twin does not clear a link that resolved to the first twin.
    hero_upper_ref = Reputation(
        content="Hero",
        type=rep_type,
        bad=False,
        xp=5,
        replaces="COWARD",
        replaces_type=rep_type,
    )
    twin_ctx = RuleContext(
        saga=SAGA,
        character=Character(
            id="ch-3b",
            name="Marcus",
            reputations=(coward_upper, coward_lower, hero_upper_ref),
        ),
        place=None,
        catalog=CATALOG,
    )
    after_del_second = with_reputation(twin_ctx, coward_lower, None)
    assert after_del_second.reputations[1].replaces == "COWARD"

    # Non-twin canonical lookup still works across case/whitespace.
    hero_roll, _ = reputation_roll(
        ctx, content="  hero ", type=rep_type, given_by=None, step=6
    )
    assert hero_roll.total == 1


def test_takes_drops_and_ui_drafts_collide_case_variants(tmp_path: Path) -> None:
    """Case variants collide on repeated Virtue/Flaw takes, matching paid copies
    for drops, and worksheet UI drafts."""
    entry = VirtueOrFlaw(
        id="vf_minor_focus",
        name="Focus {subject}",
        kind="virtue",
        size="minor",
        category="general",
        citation=CITE,
        blanks=(Blank(name="subject", kind="words"),),
        most_copies=2,
        most_alike=1,
    )
    cat = Catalog(entries={**CATALOG.entries, entry.id: entry})
    character = Character(
        id="ch-4",
        name="Celia",
        known=True,
        play_state="In Creation",
        year_of_birth=1200,
    )
    ctx = RuleContext(saga=SAGA, character=character, place=None, catalog=cat)
    once = take_entry(
        ctx, EntryRef(id=entry.id, choices=(Chosen(blank="subject", value="Fire"),))
    )
    ctx2 = RuleContext(saga=SAGA, character=once, place=None, catalog=cat)
    lower_ref = EntryRef(id=entry.id, choices=(Chosen(blank="subject", value="fire"),))
    with pytest.raises(ValueError):
        take_entry(ctx2, lower_ref)
    assert len(paid_copies(cat, once, lower_ref)) == 1

    from armarius.port import xp_table_rows

    saga_path = new_saga(tmp_path, character)
    with SagaReader.open(saga_path) as saga:
        ws = character_worksheet(saga, DESKTOP, "ch-4", CATALOG)
        assert ws is not None
        later = next(s for s in ws.steps if s.key == "stage_later_life")
        assert later.table is not None
        draft = Typed(added=(("ab_area_lore", "Alps"), ("ab_area_lore", "alps")))
        evaluated = xp_table_rows(
            saga, DESKTOP, "ch-4", later.table.stage_id, CATALOG, draft
        )
    assert evaluated is not None
    rows = [r for r in evaluated.rows if r.key.startswith("ab_area_lore")]
    assert len(rows) == 1
