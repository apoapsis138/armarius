"""Apprentices: prorated creation budgets, abandoned_at, Later Life resumption,
Parma Magica advice, and Hermetic Arts visibility.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Apprenticeship and Later Life: pp. 49-50
- Apprentice: p. 70
- Skilled Parens: p. 108
- Abandoned Apprentice: p. 119
- Weak Parens: p. 152
- Opening the Arts: pp. 270-271
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, writer_on
from creation_kit import (
    APPRENTICE,
    LATER,
    MAKING,
    SPELLS,
    stands,
)

from armarius.catalog import (
    DE_BOOK,
    Ability,
    CatalogError,
    Citation,
    CreationStage,
    Modifier,
    Opens,
    VirtueOrFlaw,
    load_catalog,
    load_definitive_edition,
)
from armarius.commands import Applied, Create, Desk, FinishCreation, Put, RecordsRead
from armarius.port.biography import AbandonedAgeForm
from armarius.port.views import character_sheet
from armarius.port.worksheet import character_worksheet
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    CreationSpend,
    PersonalityTrait,
    RuleChoice,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    hermetic_arts_open,
    is_unmet,
    years_given,
)
from armarius.seats import Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
DESKTOP = Viewer("sg", "storyguide")
GIFT = TakenEntry(id="vf_the_gift")
APPRENTICE_VF = TakenEntry(id="vf_apprentice")
ABANDONED_VF = TakenEntry(id="vf_abandoned_apprentice")
SKILLED_PARENS = TakenEntry(id="vf_skilled_parens")
WEAK_PARENS = TakenEntry(id="vf_weak_parens")


def test_abandoned_at_validation_saved_bad_dates_and_older_saves(
    tmp_path: Path,
) -> None:
    """abandoned_at refuses ages before apprenticed_at or after current age
    with nothing written, ignores leftover abandoned_at once Abandoned
    Apprentice is dropped, marks saved bad dates without double-counting Later
    Life, persists across save/reopen, and older saves without the key load
    with None."""
    ida = replace(
        MAKING,
        id="ch-ida",
        name="Ida",
        type="companion",
        year_of_birth=1198,  # age 22 in 1220
        apprenticed_at=10,
        virtues_and_flaws=(GIFT, ABANDONED_VF),
    )
    path = new_saga(tmp_path, ida)

    with writer_on(path) as writer:
        for bad in (
            replace(ida, abandoned_at=9),  # before apprenticed_at (10)
            replace(ida, abandoned_at=23),  # past current age (22)
        ):
            cmd = Put(
                actor=Desk(),
                read=RecordsRead({"ch-ida": 1}),
                record=bad,
                words="Set abandoned_at.",
            )
            assert_refused_unchanged(writer, path, cmd, reason="invalid")
            create_cmd = Create(
                actor=Desk(),
                record=replace(bad, id=""),
                words="Create with bad abandoned_at.",
            )
            assert_refused_unchanged(writer, path, create_cmd, reason="invalid")

        valid = Put(
            actor=Desk(),
            read=RecordsRead({"ch-ida": 1}),
            record=replace(ida, abandoned_at=17),
            words="Set abandoned_at.",
        )
        assert isinstance(writer.submit(valid).result(10), Applied)

        # Dropping Abandoned Apprentice leaves abandoned_at behind, and later
        # date edits are not blocked by the unused value.
        with SagaReader.open(path) as saga:
            stored = saga.get(Character, "ch-ida")
        dropped = Put(
            actor=Desk(),
            read=RecordsRead({"ch-ida": stored.version}),
            record=replace(
                stored.record,
                type="magus",
                virtues_and_flaws=(stored.record.virtues_and_flaws[0],),
                year_of_birth=1185,
                apprenticed_at=18,  # > leftover abandoned_at (17)
            ),
            words="Become a magus.",
        )
        assert isinstance(writer.submit(dropped).result(10), Applied)
        with SagaReader.open(path) as saga:
            ver = saga.get(Character, "ch-ida").version
            rec = saga.get(Character, "ch-ida").record
        younger = Put(
            actor=Desk(),
            read=RecordsRead({"ch-ida": ver}),
            record=replace(rec, year_of_birth=1204, apprenticed_at=10),
            words="Adjust birth year.",
        )
        assert isinstance(writer.submit(younger).result(10), Applied)

    # A saved bad pair (abandoned_at < apprenticed_at or > age) is marked ✘ on
    # the Apprenticeship step and never double-counts Later Life years.
    saved_bad = replace(ida, year_of_birth=1198, apprenticed_at=10, abandoned_at=7)
    bad_checks = stands(
        CATALOG,
        INFO,
        type="companion",
        year_of_birth=1198,
        apprenticed_at=10,
        abandoned_at=7,
        virtues_and_flaws=(GIFT, ABANDONED_VF),
    )
    assert bad_checks["Age Abandoned At"].mark == "✘"
    assert bad_checks["Age Abandoned At"].stage == APPRENTICE
    later_stage = CATALOG.get(LATER)
    assert isinstance(later_stage, CreationStage)
    years, _ = years_given(
        RuleContext(saga=INFO, character=saved_bad, place=NO_AURA, catalog=CATALOG),
        later_stage,
    )
    # Ages 6..22 = 17 years (ages 8..10 are NOT counted twice).
    assert years.count == 17

    # Saved future abandoned_at (> age) is marked ✘ and clamped to current age.
    future_checks = stands(
        CATALOG,
        INFO,
        type="companion",
        year_of_birth=1198,  # age 22
        apprenticed_at=10,
        abandoned_at=30,
        virtues_and_flaws=(GIFT, ABANDONED_VF),
    )
    assert future_checks["Age Abandoned At"].mark == "✘"
    assert future_checks["Apprenticeship"].budget is not None
    assert future_checks["Apprenticeship"].budget.total == 12 * 16  # clamped to 22-10

    # Saved future apprenticed_at (> age) on an abandoned apprentice is marked
    # on the Apprenticeship step (not Concept, which has no such control).
    future_begun = stands(
        CATALOG,
        INFO,
        type="companion",
        year_of_birth=1215,  # age 5
        apprenticed_at=10,
        virtues_and_flaws=(GIFT, ABANDONED_VF),
    )
    assert future_begun["Age of Apprenticeship"].mark == "✘"
    assert future_begun["Age of Apprenticeship"].stage == APPRENTICE

    # Older save with no abandoned_at key in JSON body reads as None.
    conn = sqlite3.connect(path)
    try:
        (body_raw,) = conn.execute(
            "SELECT body FROM character WHERE id = ?", ("ch-ida",)
        ).fetchone()
        body = json.loads(body_raw)
        assert body["abandoned_at"] == 17
        body.pop("abandoned_at", None)
        conn.execute(
            "UPDATE character SET body = ? WHERE id = ?",
            (json.dumps(body), "ch-ida"),
        )
        conn.commit()
    finally:
        conn.close()

    with SagaReader.open(path) as saga:
        older = saga.get(Character, "ch-ida").record
        assert older.abandoned_at is None


@pytest.mark.parametrize(
    ("opener", "age_now", "begun", "abandoned", "parens", "want_xp", "want_spells"),
    [
        # Current apprentice (DE pp. 49-50, 70): 16 xp & 8 spell levels/year.
        (APPRENTICE_VF, 7, 7, None, (), 0, 0),  # first year: 0 served
        (APPRENTICE_VF, 8, 7, None, (), 16, 8),  # 1 year
        (APPRENTICE_VF, 12, 7, None, (), 80, 40),  # 5 years (Wilm)
        (APPRENTICE_VF, 22, 7, None, (), 240, 120),  # 15 years = full magus
        (APPRENTICE_VF, 27, 7, None, (), 240, 120),  # capped at 15 years
        # Skilled Parens (DE p. 108): +60 xp / +30 spells over 15 yrs -> +4/+2/yr.
        (APPRENTICE_VF, 7, 7, None, (SKILLED_PARENS,), 0, 0),
        (APPRENTICE_VF, 12, 7, None, (SKILLED_PARENS,), 100, 50),
        (APPRENTICE_VF, 22, 7, None, (SKILLED_PARENS,), 300, 150),
        # Weak Parens (DE p. 152): -60 xp / -30 spells over 15 yrs -> -4/-2/yr.
        (APPRENTICE_VF, 8, 7, None, (WEAK_PARENS,), 12, 6),
        (APPRENTICE_VF, 12, 7, None, (WEAK_PARENS,), 60, 30),
        (APPRENTICE_VF, 22, 7, None, (WEAK_PARENS,), 180, 90),
        # Abandoned Apprentice (DE pp. 49-50, 119): served = abandoned_at - begun.
        (ABANDONED_VF, 22, 10, 10, (), 0, 0),  # abandoned in first year
        (ABANDONED_VF, 22, 10, 11, (), 16, 8),  # 1 year
        (ABANDONED_VF, 22, 10, 17, (), 112, 56),  # 7 years (Ida)
        (ABANDONED_VF, 25, 10, 25, (), 240, 120),  # 15 years
        (ABANDONED_VF, 22, 10, 17, (SKILLED_PARENS,), 140, 70),  # 7*(20, 10)
        (ABANDONED_VF, 22, 10, 17, (WEAK_PARENS,), 84, 42),  # 7*(12, 6)
    ],
)
def test_prorated_apprenticeship_budgets_and_parens_sharing(
    opener: TakenEntry,
    age_now: int,
    begun: int,
    abandoned: int | None,
    parens: tuple[TakenEntry, ...],
    want_xp: int,
    want_spells: int,
) -> None:
    """DE pp. 49-50, 70, 108, 119, 152: current and abandoned apprentices get
    prorated apprenticeship xp and starting spell levels per year served,
    with Skilled/Weak Parens shared per year and no magus minimum Abilities."""
    checks = stands(
        CATALOG,
        INFO,
        type="companion",
        year_of_birth=INFO.year - age_now,
        apprenticed_at=begun,
        abandoned_at=abandoned,
        virtues_and_flaws=(GIFT, opener, *parens),
    )
    assert checks["Apprenticeship"].budget is not None
    assert checks["Apprenticeship"].budget.total == want_xp
    assert checks["Starting Spells"].budget is not None
    assert checks["Starting Spells"].budget.total == want_spells
    assert "Apprenticeship: least Abilities" not in checks
    assert "Apprenticeship: advice" not in checks


def test_later_life_resumption_missing_ages_parma_advice_and_catalog_gates(
    tmp_path: Path,
) -> None:
    """Later Life resumes at 15 xp/yr after abandoned_at, missing ages return 0
    with guidance, Parma Magica raises advice (never refused) only for
    abandoned apprentices, and catalog share/during validation holds."""
    # 1. Later Life resumption cases (DE pp. 49, 119).
    for age_now, begun, abandoned, want_later in (
        (22, 10, 17, 150),  # 5 yrs (6-10) + 5 yrs (18-22) = 10 yrs * 15
        (22, 10, 10, 255),  # 0 yrs apprenticeship -> ages 6-22 = 17 yrs * 15
        (22, 10, 22, 75),  # abandoned at current age -> ages 6-10 = 5 yrs * 15
        (15, 4, 10, 75),  # apprenticed before 5 -> ages 11-15 = 5 yrs * 15
    ):
        got = stands(
            CATALOG,
            INFO,
            type="companion",
            year_of_birth=INFO.year - age_now,
            apprenticed_at=begun,
            abandoned_at=abandoned,
            virtues_and_flaws=(GIFT, ABANDONED_VF),
        )
        assert got["Later Life"].budget is not None
        assert got["Later Life"].budget.total == want_later
        assert got["Later Life"].stage == LATER
        assert got["Starting Spells"].stage == SPELLS

    # 2. Missing ages give 0 apprenticeship/spells with ☞ guidance, no crash.
    for opener, born, begun, abandoned, phrase in (
        (APPRENTICE_VF, None, 7, None, "age isn't known"),
        (APPRENTICE_VF, 1208, None, None, "began Apprenticeship"),
        (ABANDONED_VF, None, 0, 500, "age isn't known"),
        (ABANDONED_VF, 1198, None, 17, "began Apprenticeship"),
        (ABANDONED_VF, 1198, 10, None, "abandoned at isn't known"),
    ):
        missing = stands(
            CATALOG,
            INFO,
            type="companion",
            year_of_birth=born,
            apprenticed_at=begun,
            abandoned_at=abandoned,
            virtues_and_flaws=(GIFT, opener),
        )
        assert missing["Apprenticeship"].budget is not None
        assert missing["Apprenticeship"].budget.total == 0
        assert missing["Starting Spells"].budget is not None
        assert missing["Starting Spells"].budget.total == 0
        assert missing["Apprenticeship"].mark == "☞"
        assert phrase in missing["Apprenticeship"].words
        if (
            opener is ABANDONED_VF
            and born == 1198
            and begun == 10
            and abandoned is None
        ):
            assert missing["Later Life"].budget is not None
            assert missing["Later Life"].budget.total == 75
            assert missing["Later Life"].mark == "○"
            assert "abandoned at isn't known" in missing["Later Life"].words

    # 3. Parma Magica advice (DE p. 119): fires only for Abandoned Apprentice,
    # never refused even when finishing creation in a strict saga.
    parma_ability = (AbilityXp(id="ab_parma_magica", xp=5),)
    ida_checks = stands(
        CATALOG,
        INFO,
        type="companion",
        year_of_birth=1198,
        apprenticed_at=10,
        abandoned_at=17,
        virtues_and_flaws=(GIFT, ABANDONED_VF),
        abilities=parma_ability,
    )
    parma = ida_checks["Parma Magica"]
    assert (parma.mark, parma.stage, parma.citation.page) == ("☞", APPRENTICE, 119)
    assert "must join the Order or be slain" in parma.words
    assert "Parma Magica" not in stands(
        CATALOG,
        INFO,
        type="companion",
        year_of_birth=1198,
        apprenticed_at=10,
        abandoned_at=17,
        virtues_and_flaws=(GIFT, ABANDONED_VF),
    )
    assert "Parma Magica" not in stands(
        CATALOG,
        INFO,
        type="companion",
        year_of_birth=1208,
        apprenticed_at=7,
        virtues_and_flaws=(GIFT, APPRENTICE_VF),
        abilities=parma_ability,
    )
    # FinishCreation in a strict saga still permits an abandoned apprentice who
    # knows Parma Magica (advice is never a refusal).
    assert not is_unmet((parma,))
    ida_strict = replace(
        MAKING,
        id="ch-ida-parma",
        name="Ida",
        type="companion",
        year_of_birth=1198,
        apprenticed_at=10,
        abandoned_at=17,
        intelligence=2,
        stamina=2,
        perception=1,
        personality_traits=(PersonalityTrait(name="Cautious", score=2),),
        virtues_and_flaws=(
            TakenEntry(id="vf_the_gift"),
            TakenEntry(id="vf_wanderer"),
            TakenEntry(id="vf_gentle_gift"),
            TakenEntry(id="vf_abandoned_apprentice"),
        ),
        abilities=(
            AbilityXp(id="ab_living_language", detail="German", xp=75),
            AbilityXp(id="ab_parma_magica", xp=5),
        ),
        creation_ledger=(
            CreationSpend(
                budget="stage_native_language",
                target="ab_living_language",
                detail="German",
                amount=75,
            ),
            CreationSpend(
                budget=APPRENTICE,
                target="ab_parma_magica",
                amount=5,
            ),
        ),
    )
    strict_path = new_saga(
        tmp_path,
        ida_strict,
        info=replace(INFO, rule_choices=(RuleChoice(key="strict_creation", on=True),)),
    )
    with writer_on(strict_path) as writer:
        finish = FinishCreation(
            actor=Desk(),
            read=RecordsRead({"ch-ida-parma": 1}),
            character_id="ch-ida-parma",
        )
        assert isinstance(writer.submit(finish).result(10), Applied)

    # A pack Ability that sets protects_from_the_gift does not falsely trigger
    # Parma Magica's "must join the Order or be slain" advice.
    ward = Ability(
        id="pack:ab_hedge_ward",
        name="Hedge Ward",
        citation=Citation(book=DE_BOOK, page=1, verified=False),
        type="arcane",
        needs_experience=True,
        protects_from_the_gift=True,
    )
    with_ward = replace(CATALOG, entries={**CATALOG.entries, ward.id: ward})
    assert "Hedge Ward" not in stands(
        with_ward,
        INFO,
        type="companion",
        year_of_birth=1198,
        apprenticed_at=10,
        abandoned_at=17,
        virtues_and_flaws=(GIFT, ABANDONED_VF),
        abilities=(AbilityXp(id=ward.id, xp=5),),
    )
    _assert_catalog_share_gates(tmp_path)


def _assert_catalog_share_gates(tmp_path: Path) -> None:
    """Catalog validation for Opens.share, CreationStage.during, and full
    opener precedence."""
    with pytest.raises(ValueError, match="gives no yearly_xp"):
        CreationStage(
            id="stage_during_yearly",
            name="During Yearly",
            citation=Citation(book=DE_BOOK, page=49, verified=False),
            yearly_xp=5,
            during=APPRENTICE,
        )
    with pytest.raises(ValueError, match="same fact is given twice"):
        VirtueOrFlaw(
            id="pack:vf_dup_share",
            name="Dup Share",
            citation=Citation(book=DE_BOOK, page=49, verified=False),
            kind="virtue",
            size="minor",
            category="general",
            facts=(
                Opens(target=APPRENTICE),
                Opens(target=APPRENTICE, share="ongoing"),
            ),
        )
    bad_share_dir = tmp_path / "bad_share"
    bad_share_dir.mkdir()
    (bad_share_dir / "virtues.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "id": "vf_bad_share",
                        "kind": "virtue",
                        "name": "Bad Share",
                        "size": "minor",
                        "category": "general",
                        "book": "Pack",
                        "page": 1,
                        "verified": False,
                        "facts": [
                            {
                                "name": "opens",
                                "target": SPELLS,
                                "share": "ongoing",
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="no set number of years"):
        load_catalog(bad_share_dir, base=CATALOG)

    bad_during_dir = tmp_path / "bad_during"
    bad_during_dir.mkdir()
    (bad_during_dir / "creation_stages.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "id": "stage_bad",
                        "kind": "creation_stage",
                        "name": "Bad During",
                        "book": "Pack",
                        "page": 1,
                        "verified": False,
                        "xp": 30,
                        "during": LATER,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="no set number of years"):
        load_catalog(bad_during_dir, base=CATALOG)

    # An unshared 15-year yearly_xp parent with a fixed during child loads;
    # opening that parent with a share is still refused.
    ok_during_yearly = tmp_path / "ok_during_yearly"
    ok_during_yearly.mkdir()
    (ok_during_yearly / "pack.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "id": "stage_yearly_parent",
                        "kind": "creation_stage",
                        "name": "Yearly Parent",
                        "book": "Pack",
                        "page": 1,
                        "verified": False,
                        "yearly_xp": 16,
                        "years": 15,
                    },
                    {
                        "id": "stage_during_child",
                        "kind": "creation_stage",
                        "name": "During Child",
                        "book": "Pack",
                        "page": 1,
                        "verified": False,
                        "xp": 30,
                        "during": "stage_yearly_parent",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    loaded_ok = load_catalog(ok_during_yearly, base=CATALOG)
    assert "stage_during_child" in loaded_ok.entries

    bad_yearly_share_dir = tmp_path / "bad_yearly_share"
    bad_yearly_share_dir.mkdir()
    (bad_yearly_share_dir / "pack.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "id": "stage_yearly_fixed",
                        "kind": "creation_stage",
                        "name": "Yearly Fixed",
                        "book": "Pack",
                        "page": 1,
                        "verified": False,
                        "yearly_xp": 5,
                        "years": 15,
                    },
                    {
                        "id": "vf_share_yearly",
                        "kind": "virtue",
                        "name": "Share Yearly",
                        "size": "minor",
                        "category": "general",
                        "book": "Pack",
                        "page": 1,
                        "verified": False,
                        "facts": [
                            {
                                "name": "opens",
                                "target": "stage_yearly_fixed",
                                "share": "ongoing",
                            }
                        ],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="fixed budget over a set number of years"):
        load_catalog(bad_yearly_share_dir, base=CATALOG)

    # Full opener wins over a shared opener on the same character.
    full_opener = VirtueOrFlaw(
        id="pack:vf_full_app",
        name="Full Apprenticeship",
        citation=Citation(book=DE_BOOK, page=49, verified=False),
        kind="virtue",
        size="minor",
        category="general",
        facts=(Opens(target=APPRENTICE),),
    )
    extended = replace(
        CATALOG, entries={**CATALOG.entries, full_opener.id: full_opener}
    )
    full_checks = stands(
        extended,
        INFO,
        type="companion",
        year_of_birth=1208,
        apprenticed_at=7,
        virtues_and_flaws=(GIFT, APPRENTICE_VF, TakenEntry(id="pack:vf_full_app")),
    )
    assert full_checks["Apprenticeship"].budget is not None
    assert full_checks["Apprenticeship"].budget.total == 240
    assert full_checks["Starting Spells"].budget is not None
    assert full_checks["Starting Spells"].budget.total == 120


def test_hermetic_arts_open_and_character_sheet_visibility(tmp_path: Path) -> None:
    """DE pp. 70, 119, 270-271: Hermetic Arts sections appear on the Character
    sheet for magi, current and abandoned apprentices, and characters holding
    Art XP or spells, but NOT for an unopened Gifted companion or a grog."""
    magic_sections = {"arts", "casting_scores", "spells"}
    cases = (
        (
            "ch-magus",
            replace(MAKING, id="ch-magus", name="Flamma", type="magus"),
            True,
        ),
        (
            "ch-wilm",
            replace(
                MAKING,
                id="ch-wilm",
                name="Wilm",
                type="companion",
                virtues_and_flaws=(GIFT, APPRENTICE_VF),
            ),
            True,
        ),
        (
            "ch-ida",
            replace(
                MAKING,
                id="ch-ida",
                name="Ida",
                type="companion",
                virtues_and_flaws=(GIFT, ABANDONED_VF),
            ),
            True,
        ),
        (
            "ch-art-xp",
            replace(
                MAKING,
                id="ch-art-xp",
                name="Opened",
                type="companion",
                arts=(ArtXp(art="creo", xp=1),),
            ),
            True,
        ),
        (
            "ch-spell",
            replace(
                MAKING,
                id="ch-spell",
                name="Spelled",
                type="companion",
                spells=(TakenEntry(id="spell_pilum_of_fire"),),
            ),
            True,
        ),
        (
            "ch-unopened",
            replace(
                MAKING,
                id="ch-unopened",
                name="Wild Gifted",
                type="companion",
                virtues_and_flaws=(GIFT,),
            ),
            False,
        ),
        (
            "ch-grog",
            replace(MAKING, id="ch-grog", name="Grog", type="grog"),
            False,
        ),
    )
    path = new_saga(tmp_path, *(char for _, char, _ in cases))
    with SagaReader.open(path) as saga:
        for char_id, char, expected in cases:
            ctx = RuleContext(saga=INFO, character=char, place=NO_AURA, catalog=CATALOG)
            assert hermetic_arts_open(ctx) is expected, char_id
            sheet = character_sheet(saga, DESKTOP, char_id, CATALOG)
            assert sheet is not None
            shown = {section.key for section in sheet.sections}
            assert (magic_sections <= shown) is expected, char_id


def test_apprentice_and_abandoned_apprentice_worksheet_and_abandoned_form(
    tmp_path: Path,
) -> None:
    """Creation Worksheet for current and abandoned apprentices: shared
    Apprenticeship and Spell levels meters, Apprenticeship-step placement for
    an abandoned apprentice's ages, resumed Later Life wording,
    AbandonedAgeForm validation, and scoped during folding."""
    ana = Viewer("ana", "player")
    wilm = Character(
        id="ch-wilm",
        name="Wilm",
        owner="ana",
        known=True,
        play_state="In Creation",
        type="companion",
        year_of_birth=1208,  # age 12 in 1220
        apprenticed_at=7,
        virtues_and_flaws=(GIFT, APPRENTICE_VF),
    )
    ida = Character(
        id="ch-ida",
        name="Ida",
        owner="ana",
        known=True,
        play_state="In Creation",
        type="companion",
        year_of_birth=1198,  # age 22 in 1220
        apprenticed_at=10,
        abandoned_at=17,
        virtues_and_flaws=(GIFT, ABANDONED_VF),
        abilities=(AbilityXp(id="ab_parma_magica", xp=5),),
        creation_ledger=(
            CreationSpend(budget=LATER, target="ab_parma_magica", amount=5),
        ),
    )
    skilled_wilm = replace(
        wilm,
        id="ch-skilled",
        virtues_and_flaws=(*wilm.virtues_and_flaws, SKILLED_PARENS),
    )
    path = new_saga(tmp_path, wilm, ida, skilled_wilm)

    with SagaReader.open(path) as reader:
        wilm_sheet = character_worksheet(reader, DESKTOP, "ch-wilm", CATALOG)
        ida_sheet = character_worksheet(reader, DESKTOP, "ch-ida", CATALOG)
        skilled_sheet = character_worksheet(reader, DESKTOP, "ch-skilled", CATALOG)
        assert wilm_sheet and ida_sheet and skilled_sheet

        # Starting Spells folds into Apprenticeship for shared apprentices.
        assert [s.title for s in wilm_sheet.steps] == [
            "Concept",
            "Virtues and Flaws",
            "Characteristics",
            "Early Childhood",
            "Later Life",
            "Apprenticeship",
            "Finishing Touches",
        ]
        wilm_concept = wilm_sheet.steps[0]
        assert [f.label for f in wilm_concept.facts] == [
            "Type",
            "Age",
            "Age of Apprenticeship",
        ]
        assert [a.label for a in wilm_concept.acts] == [
            "Edit type",
            "Edit Age",
            "Edit Age of Apprenticeship",
        ]
        wilm_later = next(s for s in wilm_sheet.steps if s.key == LATER)
        assert wilm_later.phrases[0].words.startswith(
            "Later Life: age 5 to 7 (apprenticeship), 2 years at 15 xp = 30 xp, "
        )
        wilm_app = next(s for s in wilm_sheet.steps if s.key == APPRENTICE)
        assert [(m.label, m.words) for m in wilm_app.meters] == [
            ("Apprenticeship", "0 of 80 xp, 80 left"),
            ("Spell levels", "0 of 40 levels, 40 left"),
        ]
        assert [(f.label, f.value) for f in wilm_app.facts] == [
            ("Years served", "5 years, ages 7 to 12: 16 xp and 8 spell levels a year"),
        ]
        assert wilm_app.acts == ()

        # Skilled Parens updates per-year rate on the Apprenticeship step.
        skilled_app = next(s for s in skilled_sheet.steps if s.key == APPRENTICE)
        assert [(m.label, m.words) for m in skilled_app.meters] == [
            ("Apprenticeship", "0 of 100 xp, 100 left"),
            ("Spell levels", "0 of 50 levels, 50 left"),
        ]
        assert (
            skilled_app.facts[0].value
            == "5 years, ages 7 to 12: 20 xp and 10 spell levels a year"
        )

        # Ida's Concept omits Age of Apprenticeship; Apprenticeship carries
        # both age facts and buttons, plus Parma Magica advice.
        ida_concept = ida_sheet.steps[0]
        assert [f.label for f in ida_concept.facts] == ["Type", "Age"]
        assert [a.label for a in ida_concept.acts] == ["Edit type", "Edit Age"]
        ida_later = next(s for s in ida_sheet.steps if s.key == LATER)
        assert ida_later.phrases[0].words.startswith(
            "Later Life: age 5 to 10 and 17 to 22 (now), 10 years at 15 xp = 150 xp, "
        )
        ida_app = next(s for s in ida_sheet.steps if s.key == APPRENTICE)
        assert [(m.label, m.words) for m in ida_app.meters] == [
            ("Apprenticeship", "0 of 112 xp, 112 left"),
            ("Spell levels", "0 of 56 levels, 56 left"),
        ]
        assert [(f.label, f.value) for f in ida_app.facts] == [
            ("Age of Apprenticeship", "10"),
            ("Age Abandoned At", "17"),
            ("Years served", "7 years, ages 10 to 17: 16 xp and 8 spell levels a year"),
        ]
        assert [a.label for a in ida_app.acts] == [
            "Edit Age of Apprenticeship",
            "Edit Age Abandoned At",
        ]
        assert any(
            c.step == "Parma Magica" and c.mark == "☞" and c.citation.page == 119
            for c in ida_app.checks
        )

        # AbandonedAgeForm is only offered for abandoned apprentices and
        # validates bad ages inline.
        assert (
            AbandonedAgeForm(character_id="ch-wilm").request(reader, DESKTOP, CATALOG)
            is None
        )
        req = AbandonedAgeForm(character_id="ch-ida").request(reader, ana, CATALOG)
        assert req is not None and req.title == "Edit Age Abandoned At"
        assert "before they began" in req.asks({"abandoned_at": "9"}).problem
        assert "in the future" in req.asks({"abandoned_at": "23"}).problem
        assert "whole number" in req.asks({"abandoned_at": "-1"}).problem
        assert req.asks({"abandoned_at": "16"}).problem == ""
        built = req.build({"abandoned_at": "16"})
        assert isinstance(built, Put)
        assert isinstance(built.record, Character)
        assert built.record.abandoned_at == 16

    _assert_scoped_during_folding(tmp_path, wilm)


def _assert_scoped_during_folding(tmp_path: Path, wilm: Character) -> None:
    """A full magus keeps Starting Spells as its own step; a pack Ability-only
    stage during Apprenticeship keeps its typed step; and a non-integer
    per-year rate (+10 xp over 15 yrs) displays as an exact mixed fraction."""
    magus = Character(
        id="ch-magus",
        name="Flamma",
        play_state="In Creation",
        type="magus",
        year_of_birth=1180,
        apprenticed_at=10,
    )
    pack_stage = CreationStage(
        id="pack:stage_chores",
        name="Chores",
        citation=Citation(book=DE_BOOK, page=49, verified=False),
        xp=30,
        during=APPRENTICE,
    )
    pack_bonus = VirtueOrFlaw(
        id="pack:vf_odd_parens",
        name="Odd Parens",
        citation=Citation(book=DE_BOOK, page=49, verified=False),
        kind="virtue",
        size="minor",
        category="general",
        modifiers=(Modifier(total="creation_xp", target=APPRENTICE, amount=10),),
    )
    small_a = VirtueOrFlaw(
        id="pack:vf_small_a",
        name="Small A",
        citation=Citation(book=DE_BOOK, page=49, verified=False),
        kind="virtue",
        size="minor",
        category="general",
        modifiers=(Modifier(total="creation_xp", target=APPRENTICE, amount=2),),
    )
    small_b = replace(small_a, id="pack:vf_small_b", name="Small B")
    pack_cat = replace(
        CATALOG,
        entries={
            **CATALOG.entries,
            pack_stage.id: pack_stage,
            pack_bonus.id: pack_bonus,
            small_a.id: small_a,
            small_b.id: small_b,
        },
    )
    odd_wilm = replace(
        wilm,
        id="ch-odd-wilm",
        virtues_and_flaws=(*wilm.virtues_and_flaws, TakenEntry(id=pack_bonus.id)),
    )
    two_small_wilm = replace(
        wilm,
        id="ch-small-wilm",
        virtues_and_flaws=(
            *wilm.virtues_and_flaws,
            TakenEntry(id=small_a.id),
            TakenEntry(id=small_b.id),
        ),
    )
    extra_dir = tmp_path / "extra"
    extra_dir.mkdir()
    extra_path = new_saga(extra_dir, magus, odd_wilm, two_small_wilm)
    with SagaReader.open(extra_path) as reader:
        magus_sheet = character_worksheet(reader, DESKTOP, "ch-magus", CATALOG)
        assert magus_sheet is not None
        assert "Starting Spells" in [s.title for s in magus_sheet.steps]
        odd_sheet = character_worksheet(reader, DESKTOP, "ch-odd-wilm", pack_cat)
        assert odd_sheet is not None
        chores = next(s for s in odd_sheet.steps if s.key == pack_stage.id)
        assert chores.table is not None
        odd_app = next(s for s in odd_sheet.steps if s.key == APPRENTICE)
        assert odd_app.meters[0].words == "0 of 83 xp, 83 left"
        assert (
            odd_app.facts[0].value
            == "5 years, ages 7 to 12: 16 3/5 xp and 8 spell levels a year"
        )
        # Two +2 xp modifiers over 15 yrs round to 0 each at 5 yrs -> 80 xp
        # meter and matching 16 xp a year rate.
        small_sheet = character_worksheet(reader, DESKTOP, "ch-small-wilm", pack_cat)
        assert small_sheet is not None
        small_app = next(s for s in small_sheet.steps if s.key == APPRENTICE)
        assert small_app.meters[0].words == "0 of 80 xp, 80 left"
        assert (
            small_app.facts[0].value
            == "5 years, ages 7 to 12: 16 xp and 8 spell levels a year"
        )
