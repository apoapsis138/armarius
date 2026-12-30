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
from armarius.port.houses import told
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
    SagaDate,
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
from armarius.store import InvalidRecord, SagaReader
from armarius.store.transfer import export_saga, import_saga

CATALOG = load_definitive_edition()
SAGA = SagaInfo(name="Test", date=SagaDate(year=1220, month=3, day=1))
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


def test_lines_in_any_case_are_the_one_abilitys_in_as_they_were_refund_and_advice() -> (
    None
):
    """What each line paid for, in whatever case, comes off the one Ability,
    and an Ability taken away by hand is named as its line spells it."""
    childhood = CATALOG.get("stage_childhood")
    assert isinstance(childhood, CreationStage)

    def line(detail: str, amount: int, age: int | None = None) -> CreationSpend:
        return CreationSpend(
            budget="stage_after_apprenticeship" if age else "stage_later_life",
            target="ab_dead_language",
            detail=detail,
            amount=amount,
            age=age,
        )

    titus = Character(
        id="ch-2",
        name="Titus",
        play_state="In Creation",
        year_of_birth=1195,
        abilities=(AbilityXp(id="ab_dead_language", detail="Latin", xp=30),),
        creation_ledger=(line("LATIN", 15, 23), line("latin", 5, 24)),
    )

    def context(character: Character) -> RuleContext:
        return RuleContext(saga=SAGA, character=character, place=None, catalog=CATALOG)

    earlier = as_they_were(context(titus), childhood, None)
    assert [(held.detail, held.xp) for held in earlier.abilities] == [("Latin", 10)]
    for order in ((0, 0), (1, 0)):
        left = titus
        for index in order:
            left = refund_xp(left, index)
        assert [(held.detail, held.xp) for held in left.abilities] == [("Latin", 10)]

    unheld = replace(titus, abilities=(), creation_ledger=(line("Latin", 10),))
    checks = check_experience(context(unheld))
    by_hand = next(c for c in checks if c.step == "Experience by hand")
    assert "Latin" in by_hand.words


_LOCAL = "table_reputation_local"


@pytest.mark.parametrize(
    ("field", "one", "same"),
    [
        (
            "abilities",
            AbilityXp(id="ab_dead_language", detail="Latin", xp=5),
            {"detail": "LATIN"},
        ),
        (
            "personality_traits",
            PersonalityTrait(name="Brave", score=2),
            {"name": "brave"},
        ),
        (
            "reputations",
            Reputation(content="Black Hand", type=_LOCAL, bad=False, xp=5),
            {"content": "black  hand"},
        ),
    ],
    ids=["ability", "trait", "reputation"],
)
def test_a_character_holds_nothing_twice_in_another_case(
    tmp_path: Path, field: str, one: Any, same: dict[str, str]
) -> None:
    """Neither a new character nor one read from an import may."""
    character = replace(Character(id="ch-3", name="Marcus"), **{field: (one,)})
    with pytest.raises(ValueError, match="must not contain duplicate"):
        replace(character, **{field: (one, replace(one, **same))})

    path = new_saga(tmp_path, character)
    with SagaReader.open(path) as saga:
        exported = json.loads(export_saga(saga))
    (saved,) = exported["records"]["character"]
    saved[field].append({**saved[field][0], **same})
    with pytest.raises(InvalidRecord, match="must not contain duplicate"):
        import_saga(json.dumps(exported), tmp_path / "copy.armarius")
    assert not (tmp_path / "copy.armarius").exists()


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


def test_traits_and_reputations_match_in_any_case(tmp_path: Path) -> None:
    """Rules and forms find a Personality Trait or Reputation by its name in
    any case, and one that replaces another follows it."""
    coward = Reputation(content="Coward", type=_LOCAL, bad=True, xp=30)
    hero = Reputation(
        content="Hero",
        type=_LOCAL,
        bad=False,
        xp=5,
        replaces="COWARD",
        replaces_type=_LOCAL,
    )
    with pytest.raises(ValueError, match="another name or type"):
        replace(hero, replaces="hero")
    character = Character(
        id="ch-3",
        name="Marcus",
        known=True,
        personality_traits=(PersonalityTrait(name="Brave", score=2),),
        reputations=(coward, hero),
    )
    with SagaReader.open(new_saga(tmp_path, character)) as saga:
        trait_form = TraitForm(character_id="ch-3").request(saga, DESKTOP, CATALOG)
        assert trait_form is not None
        assert "already" in trait_form.asks({"name": "  brave  ", "score": 1}).problem

        def asked(reputation: Reputation | None, **answers: Any) -> Any:
            form = ReputationForm(character_id="ch-3", reputation=reputation)
            request = form.request(saga, DESKTOP, CATALOG)
            assert request is not None
            return request.asks(answers)

        again = {"content": "  hero ", "type": _LOCAL, "score": 1, "bad": False}
        assert "already" in asked(None, **again).problem
        # The one it replaces is still chosen, however the link spells it.
        editing = asked(hero, content="HERO", score=2)
        assert editing.problem == ""
        (now,) = (q for q in editing.questions if q.key == "replaces")
        assert now.now == f"{_LOCAL} coward"
        assert [choice.label for choice in now.choices][1:] == ["Coward"]

    ctx = RuleContext(saga=SAGA, character=character, place=None, catalog=CATALOG)
    assert held_traits(ctx)[0].name == "Brave"
    breakdown, _ = personality_roll(ctx, trait="  brave  ", ease_factor=9)
    assert breakdown.total == 2
    for content, score in (("  hero ", 1), ("coward", 3)):
        roll, _ = reputation_roll(
            ctx, content=content, type=_LOCAL, given_by=None, step=6
        )
        assert roll.total == score

    replaced = replaced_by(ctx, hero)
    assert replaced is not None and replaced.content == "Coward"
    renamed = with_reputation(ctx, coward, replace(coward, content="Craven"))
    assert renamed.reputations[1].replaces == "Craven"
    assert with_reputation(ctx, coward, None).reputations == (
        replace(hero, replaces="", replaces_type=""),
    )


def test_a_reputation_is_edited_and_told_apart_by_its_name_in_any_case(
    tmp_path: Path,
) -> None:
    """One may take the name it was to replace once nobody is known for that,
    and two bad ones of a name are shown with their types."""
    hero = Reputation(
        content="Hero",
        type=_LOCAL,
        bad=False,
        xp=5,
        replaces="Coward",
        replaces_type=_LOCAL,
    )
    coward = Reputation(content="Coward", type=_LOCAL, bad=True, xp=5)
    other = replace(coward, content="COWARD", type="table_reputation_hermetic")
    alone = Character(id="ch-3", name="Marcus", known=True, reputations=(hero,))
    beside = replace(alone, id="ch-4", reputations=(coward, other, hero))
    with SagaReader.open(new_saga(tmp_path, alone, beside)) as saga:
        form = ReputationForm(character_id="ch-3", reputation=hero)
        request = form.request(saga, DESKTOP, CATALOG)
        assert request is not None
        assert request.asks({"content": "COWARD"}).problem == ""

        form = ReputationForm(character_id="ch-4", reputation=hero)
        request = form.request(saga, DESKTOP, CATALOG)
        assert request is not None
        (now,) = (q for q in request.asks({}).questions if q.key == "replaces")
        assert [choice.label for choice in now.choices][1:] == [
            "Coward (Local)",
            "COWARD (Hermetic)",
        ]


def test_an_ability_given_again_in_another_case_is_neither_lost_nor_gained() -> None:
    def taught(detail: str) -> Character:
        latin = AbilityXp(
            id="ab_dead_language",
            detail=detail,
            xp=5,
            granted_xp=5,
            grants=(Grant(reason="Taught by a House", book=DE_BOOK, page=49),),
        )
        return Character(id="ch-3", name="Marcus", abilities=(latin,))

    ctx = RuleContext(saga=SAGA, character=taught("Latin"), place=None, catalog=CATALOG)
    assert list(told(ctx, taught("LATIN"))) == []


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
