"""What the entries a character holds do at the Command seam: they change a
total, survive a save, and are refused or kept when the catalog lacks them.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Virtues and Flaws repeats: p. 63
- Berserk: p. 72 (+2 Attack/Soak, -2 Defense while berserk)
- Tough: p. 113 (+3 Soak)
- Soak Total: p. 394
- Social Status: pp. 45, 47
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import INFO, assert_refused_unchanged, bare, writer_on
from rules_kit import MUNDANE, cited_line, create_record, put_record, seed, virtue_pack

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    Modifier,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Create,
    Desk,
    Put,
    RecordsRead,
    Refused,
    SingleWriter,
)
from armarius.records import (
    AbilityXp,
    Character,
    Grant,
    Reputation,
    TakenEntry,
)
from armarius.rules import (
    Breakdown,
    Line,
    Place,
    RuleContext,
    collect_modifiers,
    soak_total,
    social_statuses,
)
from armarius.store import SagaReader


def test_flat_virtue_changes_soak_breakdown_and_survives_save_reopen(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 394 (Stamina + Armor Protection) and DE p. 113 (Tough: +3 Soak)."""
    catalog = load_definitive_edition()
    plain = Character(id="", name="Aldric", stamina=-1, armor_protection=4)
    tough = Character(
        id="",
        name="Bram",
        stamina=2,
        armor_protection=5,
        virtues_and_flaws=(TakenEntry(id="vf_tough"),),
    )

    plain_id = create_record(writer, plain, "Added Aldric.")
    tough_id = create_record(writer, tough, "Added Bram.")

    with SagaReader.open(path) as saga:
        info = saga.info()
        plain_loaded = saga.get(Character, plain_id).record
        tough_loaded = saga.get(Character, tough_id).record

    plain_breakdown = soak_total(
        RuleContext(saga=info, character=plain_loaded, place=MUNDANE, catalog=catalog)
    )
    assert plain_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            cited_line("stamina", "Stamina", -1, 394),
            cited_line("armor_protection", "Armor Protection", 4, 394),
        ),
    )
    assert plain_breakdown.total == 3, "DE p. 394: Stamina (-1) + Armor (4)"

    tough_breakdown = soak_total(
        RuleContext(saga=info, character=tough_loaded, place=MUNDANE, catalog=catalog)
    )
    assert tough_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            cited_line("stamina", "Stamina", 2, 394),
            cited_line("armor_protection", "Armor Protection", 5, 394),
            cited_line("vf_tough", "Tough", 3, 113),
        ),
    )
    assert tough_breakdown.total == 10, (
        "DE p. 394 & p. 113: Stamina (2) + Armor (5) + Tough (3)"
    )


def test_unknown_catalog_entry_is_kept_across_save_and_shown_as_unknown(
    path: Path,
) -> None:
    """A saved entry id missing from the catalog is kept on the record and
    surfaced in `Breakdown.unknown`, while known entries beside it still count."""
    catalog = load_definitive_edition()
    character = Character(
        id="ch-unknown",
        name="Corvus",
        stamina=1,
        virtues_and_flaws=(
            TakenEntry(id="vf_from_unloaded_book"),
            TakenEntry(id="vf_tough"),
            TakenEntry(id="vf_from_unloaded_book"),
        ),
        states=("from_unloaded_pack",),
    )

    seed(path, character)
    with writer_on(path) as writer:
        put_record(writer, replace(character, concept="A crow"), 1, "Described Corvus.")

    with SagaReader.open(path) as saga:
        info = saga.info()
        reopened = saga.get(Character, "ch-unknown").record

    kept = bare(reopened.virtues_and_flaws)
    assert replace(reopened, virtues_and_flaws=kept) == replace(
        character, concept="A crow"
    )
    assert reopened.states == ("from_unloaded_pack",)
    breakdown = soak_total(
        RuleContext(saga=info, character=reopened, place=MUNDANE, catalog=catalog)
    )
    assert breakdown == Breakdown(
        total_kind="soak",
        lines=(
            cited_line("stamina", "Stamina", 1, 394),
            cited_line("vf_tough", "Tough", 3, 113),
        ),
        unknown=("vf_from_unloaded_book",),
    )
    assert breakdown.total == 4


def _given(by: str) -> Grant:
    return Grant(by=by, reason="A gift", book=DE_BOOK, page=9)


@pytest.mark.parametrize(
    ("field", "holding_id", "wrong_kind", "what"),
    [
        (
            "virtues_and_flaws",
            lambda id: (TakenEntry(id=id),),
            "ab_swim",
            "Virtue or Flaw",
        ),
        (
            "virtues_and_flaws",
            lambda id: (TakenEntry(id="vf_tough", grant=_given(id)),),
            None,
            None,
        ),
        ("abilities", lambda id: (AbilityXp(id=id, xp=5),), "vf_tough", "Ability"),
        (
            "abilities",
            lambda id: (
                AbilityXp(id="ab_swim", xp=5, granted_xp=5, grants=(_given(id),)),
            ),
            None,
            None,
        ),
        ("spells", lambda id: (TakenEntry(id=id),), "vf_tough", "Spell"),
        (
            "spells",
            lambda id: (TakenEntry(id="spell_pilum_of_fire", grant=_given(id)),),
            None,
            None,
        ),
        (
            "reputations",
            lambda id: (Reputation(content="Theft", type=id, bad=True, xp=5),),
            "table_personality_rolls",
            "Reputation type",
        ),
    ],
)
def test_an_edit_adds_no_id_the_catalog_lacks_and_keeps_one_already_there(
    path: Path,
    request: pytest.FixtureRequest,
    field: str,
    holding_id: Callable[[str], object],
    wrong_kind: str | None,
    what: str | None,
) -> None:
    """What an edit says gave something is refused as that, whether or not the
    catalog has it."""
    words = (
        f"The catalog has no such {what}."
        if what
        else "An edit can't change what a character was given, or say what gave it."
    )

    def having(record: Character, id: str) -> Character:
        return replace(record, **cast(Any, {field: holding_id(id)}))

    # Everywhere but the field, "gone_one" was there when its pack was taken away.
    everywhere = Character(
        id="plain",
        name="Corvus",
        house="gone_one",
        mythic_kind="gone_one",
        virtues_and_flaws=(TakenEntry(id="gone_one", grant=_given("gone_one")),),
        abilities=(
            AbilityXp(id="gone_one", xp=5, granted_xp=5, grants=(_given("gone_one"),)),
        ),
        spells=(TakenEntry(id="gone_one", grant=_given("gone_one")),),
        reputations=(Reputation(content="Theft", type="gone_one", bad=True, xp=5),),
    )
    bare = Character(id="plain", name="Corvus")
    plain = replace(everywhere, **cast(Any, {field: getattr(bare, field)}))
    holder = having(Character(id="holder", name="Darius"), "gone_one")
    seed(path, plain, holder)
    writer: SingleWriter = request.getfixturevalue("writer")

    def refuses(record: Character, version: int = 1) -> None:
        asked = (
            Put(
                actor=Desk(),
                read=RecordsRead({record.id: version}),
                record=record,
                words="Changed.",
            )
            if record.id
            else Create(actor=Desk(), record=record, words="Added.")
        )
        with SagaReader.open(path) as saga:
            before = (saga.change_counter, saga.diary(), saga.find(Character))
        assert writer.submit(asked).result(timeout=10) == Refused("invalid", words)
        with SagaReader.open(path) as saga:
            assert (saga.change_counter, saga.diary(), saga.find(Character)) == before

    for wrong in ("gone_one", *([wrong_kind] if wrong_kind else [])):
        refuses(having(Character(id="", name="New"), wrong))
        refuses(having(plain, wrong))
    refuses(having(holder, "gone_two"))

    put_record(writer, replace(holder, name="Darius the Elder"), 1, "Renamed.")
    put_record(writer, Character(id="holder", name="Darius"), 2, "Cleared.")
    refuses(holder, 3)


def test_an_edit_adds_no_second_copy_of_an_id_the_catalog_lost(path: Path) -> None:
    """One already there may be rewritten, as long as there are no more of it."""
    paris = AbilityXp(id="ab_gone", detail="Paris", xp=5)
    held = Character(id="ch", name="Darius", abilities=(paris,))
    seed(path, held)
    with writer_on(path) as writer:
        rome = replace(paris, detail="Rome", xp=15)
        put_record(writer, replace(held, abilities=(rome,)), 1, "Corrected.")
        both = Put(
            actor=Desk(),
            read=RecordsRead({"ch": 2}),
            record=replace(held, abilities=(rome, paris)),
            words="Added.",
        )
        assert writer.submit(both).result(timeout=10) == Refused(
            "invalid", "The catalog has no such Ability."
        )


def test_an_edit_adds_no_ability_twice_and_no_kind_of_one_that_has_none(
    path: Path,
) -> None:
    """As many as are saved may stay, so a character with either can still be
    edited."""
    latin = AbilityXp(id="ab_dead_language", detail="Latin", xp=5)
    twin = replace(latin, detail="LATIN")
    night = AbilityXp(id="ab_awareness", detail="At night", xp=5)
    held = Character(id="ch", name="Darius", abilities=(latin,))
    odd = Character(id="odd", name="Corvus", abilities=(latin, twin, night))
    gave = replace(_given("vf_tough"), by_copy="t")
    given = Character(
        id="given",
        name="Bram",
        virtues_and_flaws=(TakenEntry(id="vf_tough", copy_id="t"),),
        abilities=(replace(latin, granted_xp=5, grants=(gave,)),),
    )
    seed(path, held, odd, given)
    twice, no_kinds = "held only once", "with no kinds"
    with writer_on(path) as writer:
        for abilities, refused in (
            ((latin, twin), twice),
            ((latin, night), no_kinds),
        ):
            for asked in (
                Create(
                    actor=Desk(),
                    record=replace(held, id="", abilities=abilities),
                    words="Added.",
                ),
                Put(
                    actor=Desk(),
                    read=RecordsRead({"ch": 1}),
                    record=replace(held, abilities=abilities),
                    words="Added.",
                ),
            ):
                assert_refused_unchanged(
                    writer, path, asked, reason="invalid", match=refused
                )
        third = replace(odd, abilities=(*odd.abilities, replace(latin, detail="latin")))
        asked = Put(
            actor=Desk(), read=RecordsRead({"odd": 1}), record=third, words="Added."
        )
        assert_refused_unchanged(writer, path, asked, reason="invalid", match=twice)

        learnt = (latin, replace(twin, xp=15), replace(night, xp=15))
        put_record(writer, replace(odd, abilities=learnt), 1, "Learnt.")
        put_record(writer, replace(odd, abilities=(latin,)), 2, "Tidied.")
        put_record(writer, replace(held, abilities=(twin,)), 1, "Respelt.")
        # The one a dropped Virtue gave goes with it, so the other isn't twice.
        learnt = (*given.abilities, twin)
        without = replace(given, virtues_and_flaws=(), abilities=learnt)
        put_record(writer, without, 1, "Learnt it instead.")


def test_invalid_entries_and_bad_place_are_refused_cleanly(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 410 (aura range 1..10) and boundary guards: invalid inputs fail
    construction and store validation, leaving no trace."""
    with pytest.raises(ValueError, match="plain id"):
        TakenEntry(id="")
    with pytest.raises(ValueError, match="plain id"):
        TakenEntry(id="Bad Id!")
    for burden in ("armor_protection", "encumbrance"):
        with pytest.raises(ValueError, match=burden):
            Character(id="ch-bad", name="Bad", **cast(Any, {burden: -1}))
    with pytest.raises(ValueError, match="duplicate"):
        Character(id="ch-dup-state", name="DupState", states=("berserk", "berserk"))
    with pytest.raises(ValueError, match="plain id"):
        Character(id="ch-bad-state", name="BadState", states=("Not Plain!",))
    with pytest.raises(ValueError, match="spaces"):
        TakenEntry(id="vf_major_magical_focus", detail=" birds")
    with pytest.raises(ValueError, match="spaces"):
        AbilityXp(id="ab_area_lore", detail="Normandy ", xp=5)
    with pytest.raises(ValueError, match="spaces"):
        AbilityXp(id="ab_awareness", xp=5, specialty="   ")
    normandy = AbilityXp(id="ab_area_lore", detail="Normandy", xp=5)
    with pytest.raises(ValueError, match="duplicate"):
        Character(id="ch-dup-ab", name="Dup", abilities=(normandy, normandy))
    with pytest.raises(ValueError, match="duplicate"):
        Character(
            id="ch-dup-spell",
            name="Dup",
            spells=(TakenEntry(id="spell_x"), TakenEntry(id="spell_x", detail="y")),
        )
    with pytest.raises(ValueError, match="between 1 and 10"):
        Place(realm="magic", aura=11)
    with pytest.raises(ValueError, match="aura 0"):
        Place(realm="mundane", aura=1)
    with pytest.raises(ValueError, match="positive integer"):
        Citation(book=DE_BOOK, page=0, verified=True)
    with pytest.raises(ValueError, match="integer"):
        Citation(book=DE_BOOK, page=cast(Any, 1.5), verified=True)
    with pytest.raises(ValueError, match="integer"):
        Place(realm="magic", aura=cast(Any, 1.5))
    with pytest.raises(ValueError, match="integer"):
        Line(
            source_id="stamina",
            label="Stamina",
            amount=cast(Any, 1.5),
            citation=Citation(book=DE_BOOK, page=394, verified=True),
        )
    with pytest.raises(ValueError, match="integer"):
        Character(id="ch-float", name="Float", stamina=cast(Any, 1.5))

    context = RuleContext(
        saga=INFO,
        character=Character(id="ch-hash", name="Hashable"),
        place=MUNDANE,
        catalog=load_definitive_edition(),
    )
    assert isinstance(hash(context), int)

    # A damaged instance bypassing __init__ is still refused at the store door,
    # leaving change_counter, records and diary untouched.
    bad_entry = object.__new__(TakenEntry)
    fields = {"id": "INVALID", "detail": "", "grant": None, "copy_id": "held"}
    fields |= {"within_focus": False}
    for name, value in fields.items():
        object.__setattr__(bad_entry, name, value)
    bad_char = Character(id="", name="Refused", virtues_and_flaws=(bad_entry,))
    refused = writer.submit(
        Create(actor=Desk(), record=bad_char, words="Should fail.")
    ).result(timeout=10)
    assert isinstance(refused, Refused)
    assert refused.reason == "invalid"
    with SagaReader.open(path) as saga:
        assert saga.change_counter == 0
        assert saga.find(Character) == []
        assert saga.diary() == []


def test_repeatability_follows_catalog_entry(path: Path, writer: SingleWriter) -> None:
    """DE p. 63: one that may be taken only once counts once even if repeated on
    the saved record, while one with no limit counts per occurrence."""
    catalog = load_definitive_edition()
    doubled_non_repeatable = Character(
        id="ch-dup-vf",
        name="Doubled",
        stamina=0,
        virtues_and_flaws=(TakenEntry(id="vf_tough"), TakenEntry(id="vf_tough")),
    )
    doubled_id = create_record(writer, doubled_non_repeatable, "Added Doubled.")
    with SagaReader.open(path) as saga:
        info = saga.info()
        reopened = saga.get(Character, doubled_id).record
    assert bare(reopened.virtues_and_flaws) == doubled_non_repeatable.virtues_and_flaws
    assert len({held.copy_id for held in reopened.virtues_and_flaws} - {""}) == 2
    once_breakdown = soak_total(
        RuleContext(saga=info, character=reopened, place=MUNDANE, catalog=catalog)
    )
    assert once_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            cited_line("stamina", "Stamina", 0, 394),
            cited_line("vf_tough", "Tough", 3, 113),
        ),
    )
    repeatable_catalog = Catalog(
        {
            "vf_stack": VirtueOrFlaw(
                id="vf_stack",
                kind="virtue",
                name="Stacking",
                size="minor",
                category="general",
                citation=Citation(book=DE_BOOK, page=63, verified=True),
                most_copies=None,
                most_alike=None,
                modifiers=(Modifier(total="soak", amount=1),),
            )
        }
    )
    stacked_char = Character(
        id="ch-stack",
        name="Stacked",
        stamina=0,
        virtues_and_flaws=(TakenEntry(id="vf_stack"), TakenEntry(id="vf_stack")),
    )
    stacked_breakdown = soak_total(
        RuleContext(
            saga=info,
            character=stacked_char,
            place=MUNDANE,
            catalog=repeatable_catalog,
        )
    )
    assert stacked_breakdown.total == 2, "DE p. 63: repeatable entry counts twice"
    assert [line.source_id for line in stacked_breakdown.lines] == [
        "stamina",
        "vf_stack",
        "vf_stack",
    ]


def test_conditional_virtue_appears_when_met_and_vanishes_when_failed(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 72 (Berserk: +2 Attack and Soak, -2 Defense while berserk) and
    DE p. 113 (Tough: +3 Soak): condition toggles Berserk's Soak line on/off
    across save/reopen, while Tough stays and non-Soak modifiers stay out."""
    catalog = load_definitive_edition()
    warrior = Character(
        id="ch-warrior",
        name="Ulf",
        stamina=1,
        armor_protection=3,
        virtues_and_flaws=(TakenEntry(id="vf_tough"), TakenEntry(id="vf_berserk")),
        states=(),
    )
    calm_bystander = Character(
        id="ch-bystander",
        name="Hilda",
        stamina=1,
        armor_protection=3,
        virtues_and_flaws=(TakenEntry(id="vf_tough"),),
        states=("berserk",),
    )

    warrior_id = create_record(writer, warrior, "Added Ulf.")
    # Nothing she holds lets her go berserk, so nobody can say she has.
    refused = Refused("invalid", "Nothing they hold lets them be in that state.")
    raging = Create(actor=Desk(), record=replace(calm_bystander, id=""), words="No.")
    assert writer.submit(raging).result(timeout=10) == refused
    bystander_id = create_record(
        writer, replace(calm_bystander, states=()), "Added Hilda."
    )

    with SagaReader.open(path) as saga:
        info = saga.info()
        warrior_saved = saga.get(Character, warrior_id)
        bystander_saved = saga.get(Character, bystander_id)

    calm_ctx = RuleContext(
        saga=info, character=warrior_saved.record, place=MUNDANE, catalog=catalog
    )
    calm_breakdown = soak_total(calm_ctx)
    assert calm_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            cited_line("stamina", "Stamina", 1, 394),
            cited_line("armor_protection", "Armor Protection", 3, 394),
            cited_line("vf_tough", "Tough", 3, 113),
        ),
    )
    assert calm_breakdown.total == 7
    assert collect_modifiers(calm_ctx, "attack") == ((), ())
    assert collect_modifiers(calm_ctx, "defense") == ((), ())

    bystander_breakdown = soak_total(
        RuleContext(
            saga=info,
            character=replace(bystander_saved.record, states=("berserk",)),
            place=MUNDANE,
            catalog=catalog,
        )
    )
    assert bystander_breakdown == calm_breakdown

    # Its lines wait on a state something offers, though the state is saved.
    berserk = catalog.get("vf_berserk")
    assert isinstance(berserk, VirtueOrFlaw)
    unoffered = Catalog({**catalog.entries, berserk.id: replace(berserk, facts=())})
    saved = replace(warrior_saved.record, states=("berserk",))
    said = replace(calm_ctx, character=saved)
    assert soak_total(said).total == calm_breakdown.total + 2
    assert soak_total(replace(said, catalog=unoffered)) == calm_breakdown

    enraged = Character(
        id=warrior_id,
        name="Ulf",
        stamina=1,
        armor_protection=3,
        virtues_and_flaws=warrior_saved.record.virtues_and_flaws,
        states=("berserk",),
    )
    put_record(writer, enraged, warrior_saved.version, "Ulf went berserk.")

    with SagaReader.open(path) as saga:
        info = saga.info()
        warrior_enraged = saga.get(Character, warrior_id)

    berserk_ctx = RuleContext(
        saga=info, character=warrior_enraged.record, place=MUNDANE, catalog=catalog
    )
    berserk_breakdown = soak_total(berserk_ctx)
    assert berserk_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            cited_line("stamina", "Stamina", 1, 394),
            cited_line("armor_protection", "Armor Protection", 3, 394),
            cited_line("vf_tough", "Tough", 3, 113),
            cited_line("vf_berserk", "Berserk", 2, 72),
        ),
    )
    assert berserk_breakdown.total == 9, (
        "DE p. 394, p. 113 & p. 72: Stamina (1) + Armor (3) + Tough (3) + Berserk (2)"
    )
    assert collect_modifiers(berserk_ctx, "attack") == (
        (cited_line("vf_berserk", "Berserk", 2, 72),),
        (),
    ), "DE p. 72: +2 Attack while berserk"
    assert collect_modifiers(berserk_ctx, "defense") == (
        (cited_line("vf_berserk", "Berserk", -2, 72),),
        (),
    ), "DE p. 72: -2 Defense while berserk"

    calmed = Character(
        id=warrior_id,
        name="Ulf",
        stamina=1,
        armor_protection=3,
        virtues_and_flaws=warrior_enraged.record.virtues_and_flaws,
        states=(),
    )
    put_record(writer, calmed, warrior_enraged.version, "Ulf calmed down.")

    with SagaReader.open(path) as saga:
        info = saga.info()
        warrior_calmed = saga.get(Character, warrior_id)

    after_calm = soak_total(
        RuleContext(
            saga=info, character=warrior_calmed.record, place=MUNDANE, catalog=catalog
        )
    )
    assert after_calm == calm_breakdown
    assert after_calm.total == 7


def test_a_rank_comes_from_the_status_entry_held_and_nothing_else(
    tmp_path: Path,
) -> None:
    """DE pp. 45, 47: a knight needs that status, and arms, armor and the
    Abilities for them give none. Nor does an entry whose id only sounds like
    one: its category says what it is."""
    catalog = virtue_pack(
        tmp_path,
        {"id": "vf_house_rank", "name": "Knight", "category": "social_status"},
        {"id": "vf_house_order", "name": "Friar", "category": "social_status"},
        {"id": "vf_knight", "name": "Trained by a Knight"},
        {"id": "vf_warrior", "name": "Warrior"},
    )

    def statuses(*held: str) -> tuple[list[str], tuple[str, ...]]:
        who = Character(
            id="ch-knight",
            name="Knight",
            concept="A knight",
            armor_protection=9,
            abilities=(AbilityXp(id="ab_single_weapon", xp=75),),
            virtues_and_flaws=tuple(TakenEntry(id=key) for key in held),
        )
        found, unknown = social_statuses(
            RuleContext(saga=INFO, character=who, place=MUNDANE, catalog=catalog)
        )
        return [entry.name for entry, _ in found], unknown

    assert statuses("vf_warrior", "vf_knight") == ([], ())
    assert statuses("vf_warrior", "vf_house_rank", "vf_house_rank") == (["Knight"], ())
    assert statuses("vf_house_rank", "vf_house_order") == (["Knight", "Friar"], ())
    assert statuses("vf_gone") == ([], ("vf_gone",))
