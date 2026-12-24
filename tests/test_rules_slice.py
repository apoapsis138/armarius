"""End-to-end thin rules slice at the Command seam (ADR 0002, ADR 0003, ADR 0049).

Books cited:
- Virtues and Flaws repeats: Ars Magica Fifth Edition: Definitive Edition, p. 63
- Berserk: Ars Magica Fifth Edition: Definitive Edition, p. 72 (+2 Attack/Soak, -2 Defense while berserk)
- Tough: Ars Magica Fifth Edition: Definitive Edition, p. 113 (+3 Soak)
- Soak Total: Ars Magica Fifth Edition: Definitive Edition, p. 394
- Major Magical Focus: Ars Magica Fifth Edition: Definitive Edition, p. 94
- Casting Score: Ars Magica Fifth Edition: Definitive Edition, p. 213
- Requisites: Ars Magica Fifth Edition: Definitive Edition, p. 312
- Size: Ars Magica Fifth Edition: Definitive Edition, p. 26
- Child Characters: Ars Magica Fifth Edition: Definitive Edition, p. 44
- Social Status: Ars Magica Fifth Edition: Definitive Edition, pp. 45, 47
- Confidence: Ars Magica Fifth Edition: Definitive Edition, pp. 29, 52
- Stress dice left out: Ars Magica Fifth Edition: Definitive Edition, p. 524
"""

from __future__ import annotations

import json
from collections.abc import Callable, Generator, Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import Falls, bare, holding

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    Modifier,
    Spell,
    VirtueOrFlaw,
    load_catalog,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    AwardConfidence,
    BotchDice,
    CastSpell,
    Create,
    Desk,
    Put,
    RaiseConfidenceScore,
    RecordsRead,
    Refused,
    Result,
    RollAbility,
    RollEvent,
    Seat,
    SingleWriter,
    SpendConfidence,
    SwitchRule,
)
from armarius.commands.command import RefusedFor
from armarius.records import (
    CHARACTERISTICS,
    AbilityXp,
    ArtXp,
    Character,
    Grant,
    Reputation,
    SagaInfo,
    TakenEntry,
)
from armarius.remote.protocol import RollSummary
from armarius.rules import (
    MOST_BOTCH_DICE,
    OPTIONS,
    Breakdown,
    Line,
    Place,
    Roll,
    RuleContext,
    RuleKey,
    age,
    casting_score,
    characteristic_total,
    collect_modifiers,
    confidence_points,
    confidence_score,
    size_total,
    soak_total,
    social_statuses,
)
from armarius.rules.dice import SeededDice
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore, Transaction

INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")
MUNDANE = Place(realm="mundane", aura=0)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    saga = tmp_path / "Durenmar.armarius"
    SagaStore.create(saga, INFO).close()
    return saga


def _seed(path: Path, *records: Character) -> None:
    """Keep records no edit could make, before the writer opens the saga."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        for record in records:
            tx.put(record)


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    single = SingleWriter(path, dice=SeededDice(1220))
    yield single
    single.close()


def _line(
    source_id: str,
    label: str,
    amount: int,
    page: int,
    *,
    book: str = DE_BOOK,
    verified: bool = True,
) -> Line:
    return Line(
        source_id=source_id,
        label=label,
        amount=amount,
        citation=Citation(book=book, page=page, verified=verified),
    )


def _create(writer: SingleWriter, record: Character, words: str) -> str:
    result = writer.submit(
        Create(actor=Desk(), record=replace(record, id=""), words=words)
    ).result(timeout=10)
    assert isinstance(result, Applied)
    assert result.created_id is not None
    return result.created_id


def _put(
    writer: SingleWriter,
    record: Character,
    read_version: int,
    words: str,
) -> None:
    result = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({record.id: read_version}),
            record=record,
            words=words,
        )
    ).result(timeout=10)
    assert isinstance(result, Applied)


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

    plain_id = _create(writer, plain, "Added Aldric.")
    tough_id = _create(writer, tough, "Added Bram.")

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
            _line("stamina", "Stamina", -1, 394),
            _line("armor_protection", "Armor Protection", 4, 394),
        ),
    )
    assert plain_breakdown.total == 3, "DE p. 394: Stamina (-1) + Armor (4)"

    tough_breakdown = soak_total(
        RuleContext(saga=info, character=tough_loaded, place=MUNDANE, catalog=catalog)
    )
    assert tough_breakdown == Breakdown(
        total_kind="soak",
        lines=(
            _line("stamina", "Stamina", 2, 394),
            _line("armor_protection", "Armor Protection", 5, 394),
            _line("vf_tough", "Tough", 3, 113),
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

    _seed(path, character)
    with closing(SingleWriter(path, dice=SeededDice(1220))) as writer:
        _put(writer, replace(character, concept="A crow"), 1, "Described Corvus.")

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
            _line("stamina", "Stamina", 1, 394),
            _line("vf_tough", "Tough", 3, 113),
        ),
        unknown=("vf_from_unloaded_book",),
    )
    assert breakdown.total == 4


def _given(by: str) -> Grant:
    return Grant(by=by, reason="A gift", book=DE_BOOK, page=9)


@pytest.mark.parametrize(
    ("field", "holding_id", "wrong_kind", "what"),
    [
        ("house", lambda id: id, "vf_tough", "House"),
        ("mythic_kind", lambda id: id, "house_tremere", "Mythic Companion kind"),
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
            "giver for this Virtue or Flaw",
        ),
        ("abilities", lambda id: (AbilityXp(id=id, xp=5),), "vf_tough", "Ability"),
        (
            "abilities",
            lambda id: (
                AbilityXp(id="ab_swim", xp=5, granted_xp=5, grants=(_given(id),)),
            ),
            None,
            "giver for this Ability",
        ),
        ("spells", lambda id: (TakenEntry(id=id),), "vf_tough", "Spell"),
        (
            "spells",
            lambda id: (TakenEntry(id="spell_pilum_of_fire", grant=_given(id)),),
            None,
            "giver for this Spell",
        ),
        (
            "reputations",
            lambda id: (Reputation(content="Theft", type=id, xp=5),),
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
    what: str,
) -> None:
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
        reputations=(Reputation(content="Theft", type="gone_one", xp=5),),
    )
    bare = Character(id="plain", name="Corvus")
    plain = replace(everywhere, **cast(Any, {field: getattr(bare, field)}))
    holder = having(Character(id="holder", name="Darius"), "gone_one")
    _seed(path, plain, holder)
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
        assert writer.submit(asked).result(timeout=10) == Refused(
            "invalid", f"The catalog has no such {what}."
        )
        with SagaReader.open(path) as saga:
            assert (saga.change_counter, saga.diary(), saga.find(Character)) == before

    for wrong in ("gone_one", *([wrong_kind] if wrong_kind else [])):
        refuses(having(Character(id="", name="New"), wrong))
        refuses(having(plain, wrong))
    refuses(having(holder, "gone_two"))

    _put(writer, replace(holder, name="Darius the Elder"), 1, "Renamed.")
    _put(writer, Character(id="holder", name="Darius"), 2, "Cleared.")
    refuses(holder, 3)


def test_an_edit_adds_no_second_copy_of_an_id_the_catalog_lost(path: Path) -> None:
    """One already there may be rewritten, as long as there are no more of it."""
    paris = AbilityXp(id="ab_gone", detail="Paris", xp=5)
    held = Character(id="ch", name="Darius", abilities=(paris,))
    _seed(path, held)
    with closing(SingleWriter(path, dice=SeededDice(1220))) as writer:
        rome = replace(paris, detail="Rome", xp=15)
        _put(writer, replace(held, abilities=(rome,)), 1, "Corrected.")
        both = Put(
            actor=Desk(),
            read=RecordsRead({"ch": 2}),
            record=replace(held, abilities=(rome, paris)),
            words="Added.",
        )
        assert writer.submit(both).result(timeout=10) == Refused(
            "invalid", "The catalog has no such Ability."
        )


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
    doubled_id = _create(writer, doubled_non_repeatable, "Added Doubled.")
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
            _line("stamina", "Stamina", 0, 394),
            _line("vf_tough", "Tough", 3, 113),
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

    warrior_id = _create(writer, warrior, "Added Ulf.")
    # Nothing she holds lets her go berserk, so nobody can say she has.
    refused = Refused("invalid", "Nothing they hold lets them be in that state.")
    raging = Create(actor=Desk(), record=replace(calm_bystander, id=""), words="No.")
    assert writer.submit(raging).result(timeout=10) == refused
    bystander_id = _create(writer, replace(calm_bystander, states=()), "Added Hilda.")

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
            _line("stamina", "Stamina", 1, 394),
            _line("armor_protection", "Armor Protection", 3, 394),
            _line("vf_tough", "Tough", 3, 113),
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
    _put(writer, enraged, warrior_saved.version, "Ulf went berserk.")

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
            _line("stamina", "Stamina", 1, 394),
            _line("armor_protection", "Armor Protection", 3, 394),
            _line("vf_tough", "Tough", 3, 113),
            _line("vf_berserk", "Berserk", 2, 72),
        ),
    )
    assert berserk_breakdown.total == 9, (
        "DE p. 394, p. 113 & p. 72: Stamina (1) + Armor (3) + Tough (3) + Berserk (2)"
    )
    assert collect_modifiers(berserk_ctx, "attack") == (
        (_line("vf_berserk", "Berserk", 2, 72),),
        (),
    ), "DE p. 72: +2 Attack while berserk"
    assert collect_modifiers(berserk_ctx, "defense") == (
        (_line("vf_berserk", "Berserk", -2, 72),),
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
    _put(writer, calmed, warrior_enraged.version, "Ulf calmed down.")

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


UNKNOWN_AGE = "Age unknown, so no child modifier is counted."


@pytest.mark.parametrize(
    ("born", "years", "characteristic", "size", "notes"),
    [
        (1214, 6, -4, -2, ()),
        (1213, 7, -4, -2, ()),
        (1212, 8, -3, -2, ()),
        (1211, 9, -3, -2, ()),
        (1210, 10, -2, -2, ()),
        (1209, 11, -2, -2, ()),
        (1208, 12, -1, -1, ()),
        (1207, 13, -1, -1, ()),
        (1206, 14, None, None, ()),
        (1150, 70, None, None, ()),
        (1215, 5, None, None, ("Aged 5, and the child modifiers start at 6.",)),
        (1220, 0, None, None, ("Aged 0, and the child modifiers start at 6.",)),
        (1221, None, None, None, (UNKNOWN_AGE,)),
        (None, None, None, None, (UNKNOWN_AGE,)),
    ],
)
def test_a_childs_age_lowers_every_characteristic_and_size(
    path: Path,
    writer: SingleWriter,
    born: int | None,
    years: int | None,
    characteristic: int | None,
    size: int | None,
    notes: tuple[str, ...],
) -> None:
    """The table on DE p. 44, by the age the character reaches in 1220. A
    larger total takes the child's line with the Characteristic."""
    child_id = _create(writer, Character(id="", name="Pia", stamina=2), "Added Pia.")
    pia = Character(id=child_id, name="Pia", stamina=2, year_of_birth=born)
    if born is not None:
        _put(writer, pia, 1, "Pia's birth was set.")
    with SagaReader.open(path) as saga:
        saved, info = saga.get(Character, child_id).record, saga.info()
    context = RuleContext(
        saga=info, character=saved, place=MUNDANE, catalog=load_definitive_edition()
    )

    def child(amount: int | None) -> tuple[Line, ...]:
        if amount is None:
            return ()
        return (_line("age", f"Child aged {years}", amount, 44),)

    assert (saved, age(context)) == (pia, years)
    for name in CHARACTERISTICS:
        score = _line(name, name.capitalize(), 2 if name == "stamina" else 0, 27)
        assert characteristic_total(context, name) == Breakdown(
            total_kind="characteristic",
            lines=(score, *child(characteristic)),
            notes=notes,
        )
    assert size_total(context) == Breakdown(
        total_kind="size",
        lines=(_line("size", "Size", 0, 26), *child(size)),
        notes=notes,
    )
    assert soak_total(context).lines == (
        _line("stamina", "Stamina", 2, 394),
        *child(characteristic),
    )


def _pack(folder: Path, *entries: dict[str, Any]) -> Catalog:
    """A pack of Virtues loaded as a homebrew one is."""
    virtue = {
        "kind": "virtue",
        "size": "minor",
        "category": "general",
        "book": "House Rules",
        "page": 9,
        "verified": False,
    }
    whole = {"entries": [{**virtue, **entry} for entry in entries]}
    (folder / "pack.json").write_text(json.dumps(whole), encoding="utf-8")
    return load_catalog(folder)


@pytest.mark.parametrize(
    ("held", "total"),
    [
        (("vf_tall",), 1),
        (("vf_short",), -1),
        # Past the +2 the book says humans reach, and not held back to it.
        (("vf_tall", "vf_giant"), 3),
    ],
)
def test_size_adds_a_line_for_each_entry_that_changes_it(
    tmp_path: Path, held: tuple[str, ...], total: int
) -> None:
    amounts = {"vf_tall": 1, "vf_short": -1, "vf_giant": 2}
    catalog = _pack(
        tmp_path,
        *(
            {"id": key, "name": key, "modifiers": [{"total": "size", "amount": amount}]}
            for key, amount in amounts.items()
        ),
    )
    who = Character(
        id="ch-size",
        name="Milo",
        year_of_birth=1190,
        virtues_and_flaws=tuple(TakenEntry(id=key) for key in held),
    )
    made = size_total(
        RuleContext(saga=INFO, character=who, place=MUNDANE, catalog=catalog)
    )
    assert made.total == total
    assert made.lines == (
        _line("size", "Size", 0, 26),
        *(
            _line(key, key, amounts[key], 9, book="House Rules", verified=False)
            for key in held
        ),
    )


def test_a_rank_comes_from_the_status_entry_held_and_nothing_else(
    tmp_path: Path,
) -> None:
    """DE pp. 45, 47: a knight needs that status, and arms, armor and the
    Abilities for them give none. Nor does an entry whose id only sounds like
    one: its category says what it is."""
    catalog = _pack(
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
        return [label for _, label in found], unknown

    assert statuses("vf_warrior", "vf_knight") == ([], ())
    assert statuses("vf_warrior", "vf_house_rank", "vf_house_rank") == (["Knight"], ())
    assert statuses("vf_house_rank", "vf_house_order") == (["Knight", "Friar"], ())
    assert statuses("vf_gone") == ([], ("vf_gone",))


def test_magical_focus_adds_the_lowest_applicable_art_again_after_reopen(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 94's own examples: Muto 14, Animal 18, Ignem 10 and a focus on
    birds. MuAn (Ig) is 34, MuAn with no requisite 46."""
    cite = Citation(book=DE_BOOK, page=94, verified=True)
    to_flame = Spell(
        id="spell_bird_to_flame",
        name="Bird to Flame",
        citation=cite,
        technique="muto",
        form="animal",
        requisites=("ignem",),
        level=25,
    )
    to_bird = replace(to_flame, requisites=())
    catalog = load_definitive_edition()
    arts = (
        ArtXp(art="muto", xp=105),
        ArtXp(art="animal", xp=171),
        ArtXp(art="ignem", xp=55),
    )
    focus = TakenEntry(id="vf_major_magical_focus", detail="birds")
    minor = TakenEntry(id="vf_minor_magical_focus", detail="wings")
    focused = Character(
        id="ch-avis",
        name="Avis",
        arts=arts,
        # One Magical Focus counts, major or minor (DE p. 94).
        virtues_and_flaws=(focus, focus, minor),
    )
    plain = Character(id="ch-plain", name="Aldric", arts=arts)
    avis_id = _create(writer, focused, "Added Avis.")
    with SagaReader.open(path) as saga:
        info = saga.info()
        reopened = saga.get(Character, avis_id).record
    kept = bare(reopened.virtues_and_flaws)
    assert replace(reopened, virtues_and_flaws=kept) == replace(focused, id=avis_id)

    def score(who: Character, spell: Spell, *, within_focus: bool) -> Breakdown:
        context = RuleContext(saga=info, character=who, place=MUNDANE, catalog=catalog)
        return casting_score(context, spell, within_focus=within_focus)

    assert score(reopened, to_flame, within_focus=True) == Breakdown(
        total_kind="formulaic_casting",
        lines=(
            _line("muto", "Muto", 14, 213),
            _line("ignem", "Ignem (requisite)", 10, 312),
            _line("stamina", "Stamina", 0, 213),
            _line("vf_major_magical_focus", "Major Magical Focus (birds)", 10, 94),
        ),
    )
    assert score(reopened, to_flame, within_focus=True).total == 34
    assert score(reopened, to_bird, within_focus=True).total == 46
    assert score(reopened, to_flame, within_focus=False).total == 24
    assert score(plain, to_flame, within_focus=True).total == 24


def _switch(writer: SingleWriter, key: str, *, on: bool) -> Result:
    asked = SwitchRule(actor=Desk(), key=cast("RuleKey", key), on=on)
    return writer.submit(asked).result(timeout=10)


#: Creo 5, Ignem 10, Stamina 1 and a focus on fire, for Pilum of Fire (CrIg).
#: The catalog has no such spell as her second, and her third is a Virtue.
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    spells=(
        TakenEntry(id="spell_pilum_of_fire"),
        TakenEntry(id="spell_from_a_pack"),
        TakenEntry(id="vf_tough"),
    ),
    virtues_and_flaws=(TakenEntry(id="vf_major_magical_focus", detail="fire"),),
)


def test_a_rule_switched_off_loses_every_effect_and_gets_them_back(
    path: Path, writer: SingleWriter
) -> None:
    """In a Faerie aura of 5 (DE p. 411: +2 and five botch dice), with a focus
    (DE p. 94: Creo's 5 again): 5 + 10 + 1 + 2 + 5."""
    catalog = load_definitive_edition()
    pilum = catalog.get("spell_pilum_of_fire")
    assert isinstance(pilum, Spell)

    def score() -> tuple[int, int]:
        with SagaReader.open(path) as saga:
            context = RuleContext(
                saga=saga.info(),
                character=FLAMMA,
                place=Place(realm="faerie", aura=5),
                catalog=catalog,
            )
        made = casting_score(context, pilum, within_focus=True)
        return made.total, sum(line.amount for line in made.botch_dice)

    assert score() == (23, 5)
    assert isinstance(_switch(writer, "magical_focus", on=False), Applied)
    assert score() == (18, 5)
    assert isinstance(_switch(writer, "realm_interaction", on=False), Applied)
    assert score() == (16, 0)
    assert _switch(writer, "realm_interaction", on=False) == Applied(None)
    assert isinstance(_switch(writer, "magical_focus", on=True), Applied)
    assert score() == (21, 0)
    assert isinstance(_switch(writer, "realm_interaction", on=True), Applied)
    assert score() == (23, 5)
    assert _switch(writer, "no_such_rule", on=False) == Refused(
        "invalid", "'no_such_rule' is not a rule that can be switched."
    )
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()] == [
            "Magical Focus was switched off.",
            "Realm Interaction was switched off.",
            "Magical Focus was switched on.",
            "Realm Interaction was switched on.",
        ]


class Tens:
    """Dice that always fall on the 0."""

    thrown = 0

    def face(self, sides: int) -> int:
        self.thrown += 1
        return sides


@pytest.fixture
def dice() -> Tens:
    return Tens()


@pytest.fixture
def tens(path: Path, dice: Tens) -> Iterator[SingleWriter]:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(FLAMMA)
        tx.write_diary("", "Added Flamma.")
    single = SingleWriter(path, dice=dice)
    yield single
    single.close()


#: Flamma casts Pilum of Fire in a Faerie aura of 5: a Casting Score of 23.
CAST = CastSpell(
    actor=Desk(),
    read=RecordsRead({"ch-flamma": 1}),
    character_id="ch-flamma",
    spell_id="spell_pilum_of_fire",
    place=Place(realm="faerie", aura=5),
    mode="simple",
    botch_adjustment=1,
    within_focus=True,
)


def test_a_cast_reports_its_roll_and_writes_nothing(
    path: Path, tens: SingleWriter
) -> None:
    """DE p. 213 and p. 7: a simple 0 adds ten; a stress 0 with the base
    botch die, one more asked for and the aura's five botches seven times, for a total of 0."""
    heard: list[RollEvent] = []

    def fails(_: RollEvent) -> None:
        raise RuntimeError("No window to show it in.")

    tens.on_roll(fails)
    tens.on_roll(heard.append)

    simple = tens.submit(CAST).result(10)
    stress = tens.submit(replace(CAST, mode="stress")).result(10)

    assert isinstance(simple, Applied) and isinstance(stress, Applied)
    assert (simple.event, stress.event) == (None, None)
    # The asker is told the roll alone: the character holds what they may not read.
    assert (*simple.rolls, *stress.rolls) == tuple(event.roll for event in heard)
    assert [(e.asked_by, e.character) for e in heard] == [(DESKTOP, FLAMMA)] * 2
    assert [(e.roll.total, e.roll.botches) for e in heard] == [(33, 0), (0, 7)]
    # Said to be unable to botch, the same 0 is only a 0.
    safe = tens.submit(replace(CAST, mode="stress", cant_botch=True)).result(10)
    assert isinstance(safe, Applied)
    assert (safe.rolls[0].total, safe.rolls[0].botches) == (23, 0)
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (1, 1)


NO_SUCH_SPELL = "Flamma knows no such spell."
BAD_ADJUSTMENT = "Botch dice can be changed by -100 to 100."


@pytest.mark.parametrize(
    ("asked", "words"),
    [
        (replace(CAST, spell_id="spell_unknown"), NO_SUCH_SPELL),
        (replace(CAST, spell_id="spell_from_a_pack"), NO_SUCH_SPELL),
        (replace(CAST, spell_id="vf_tough"), NO_SUCH_SPELL),
        (replace(CAST, botch_adjustment=-101), BAD_ADJUSTMENT),
        (replace(CAST, botch_adjustment=101), BAD_ADJUSTMENT),
        (
            replace(CAST, botch_adjustment=True),
            "botch_adjustment must be an integer.",
        ),
        (
            replace(CAST, botch_adjustment=cast(Any, 1.5)),
            "botch_adjustment must be an integer.",
        ),
        (
            replace(CAST, mode=cast(Any, "streess")),
            "A die is thrown as 'simple' or 'stress'.",
        ),
        (
            replace(CAST, read=RecordsRead({})),
            "'ch-flamma' wasn't read before the spell was cast.",
        ),
    ],
)
def test_a_cast_that_cant_be_made_is_refused_and_throws_nothing(
    path: Path, tens: SingleWriter, dice: Tens, asked: CastSpell, words: str
) -> None:
    """A spell not known, one no loaded folder has and an id that isn't a
    spell's are answered alike."""
    heard: list[RollEvent] = []
    tens.on_roll(heard.append)

    assert tens.submit(asked).result(10) == Refused("invalid", words)
    assert (heard, dice.thrown) == ([], 0)
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (1, 1)


#: Flamma uses Awareness, which she has no experience of, in the same aura.
LOOK = RollAbility(
    actor=Desk(),
    read=RecordsRead({"ch-flamma": 1}),
    character_id="ch-flamma",
    place=Place(realm="faerie", aura=5),
    mode="stress",
    ability_id="ab_awareness",
    characteristic="stamina",
    specialty=False,
    ease_factor=0,
)


def test_an_ability_roll_is_judged_and_writes_nothing(
    path: Path, tens: SingleWriter
) -> None:
    """DE p. 157 and p. 158: Stamina 1 + no score + the die, and three more
    botch dice for having no experience. A botch makes it 0, which an Ease
    Factor of 0 is still met by (DE p. 7)."""
    heard: list[RollEvent] = []
    tens.on_roll(heard.append)

    botched = tens.submit(LOOK).result(10)
    simple = tens.submit(
        replace(LOOK, mode="simple", ease_factor=12, characteristic="stamina")
    ).result(10)

    assert isinstance(botched, Applied) and isinstance(simple, Applied)
    assert (botched.event, simple.event) == (None, None)
    assert [e.roll for e in heard] == [*botched.rolls, *simple.rolls]
    made, plain = botched.rolls[0], simple.rolls[0]
    assert (made.total, made.botches, made.outcome) == (0, 4, (True, 0))
    assert (plain.total, plain.botches, plain.outcome) == (11, 0, (False, -1))
    assert made.breakdown.lines == (
        _line("stamina", "Stamina", 1, 158),
        _line("ab_awareness", "Awareness", 0, 161),
    )
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (1, 1)


NO_SUCH_ABILITY = "There is no such Ability."


@pytest.mark.parametrize(
    ("asked", "reason", "words"),
    [
        (replace(LOOK, ability_id="ab_unknown"), "invalid", NO_SUCH_ABILITY),
        (replace(LOOK, ability_id="vf_tough"), "invalid", NO_SUCH_ABILITY),
        (
            replace(LOOK, detail="forest"),
            "invalid",
            "Awareness is a single Ability, with no kinds.",
        ),
        (
            replace(LOOK, ability_id="ab_area_lore", detail="Rhine"),
            "invalid",
            "Flamma has no experience in Area Lore: Rhine.",
        ),
        (
            replace(LOOK, specialty=True),
            "invalid",
            "Flamma has no specialty in Awareness.",
        ),
        (
            replace(LOOK, characteristic=cast(Any, "encumbrance")),
            "invalid",
            "'encumbrance' is not a Characteristic.",
        ),
        (replace(LOOK, botch_adjustment=101), "invalid", BAD_ADJUSTMENT),
        (
            replace(LOOK, cant_botch=cast(Any, "no")),
            "invalid",
            "A roll can botch or it can't: say yes or no.",
        ),
        (
            replace(LOOK, ease_factor=1001),
            "invalid",
            "An Ease Factor is from -1000 to 1000.",
        ),
        (
            replace(LOOK, read=RecordsRead({})),
            "invalid",
            "'ch-flamma' wasn't read before the Ability was used.",
        ),
        (
            replace(LOOK, read=RecordsRead({"ch-flamma": 2})),
            "stale",
            "Changed since it was read: ch-flamma.",
        ),
    ],
)
def test_an_ability_roll_that_cant_be_made_is_refused_and_throws_nothing(
    path: Path,
    tens: SingleWriter,
    dice: Tens,
    asked: RollAbility,
    reason: RefusedFor,
    words: str,
) -> None:
    """The question about its botch dice is refused in the same words."""
    heard: list[RollEvent] = []
    tens.on_roll(heard.append)

    refused = Refused(reason, words)
    assert tens.submit(asked).result(10) == refused
    with SagaReader.open(path) as saga:
        assert tens.base_botch_dice(asked, saga) == refused
        assert (saga.change_counter, len(saga.diary())) == (1, 1)
    assert (heard, dice.thrown) == ([], 0)


def test_the_base_botch_dice_are_answered_as_the_roll_would_be(
    path: Path, tens: SingleWriter, dice: Tens
) -> None:
    """DE p. 7 for the base die, p. 157 for having no experience and p. 411
    for the aura, which is asked about again once its rule is off."""
    base = _line("base", "Base botch die", 1, 7)
    with SagaReader.open(path) as saga:

        def ask(asked: CastSpell | RollAbility) -> BotchDice | Refused:
            return tens.base_botch_dice(asked, saga)

        stress = replace(CAST, mode="stress")
        aura = _line("aura", "Faerie aura 5", 5, 411)
        assert ask(stress) == BotchDice((base, aura), can_botch=True)
        untrained = _line("untrained", "No Awareness", 3, 157)
        looked = BotchDice((base, untrained), can_botch=True)
        assert ask(LOOK) == looked
        # The base comes before the adjustment, which it leaves out.
        assert ask(replace(LOOK, botch_adjustment=-9)) == looked
        for never in (replace(LOOK, mode="simple"), replace(LOOK, cant_botch=True)):
            assert ask(never) == replace(looked, can_botch=False)

        assert isinstance(_switch(tens, "realm_interaction", on=False), Applied)
        assert ask(stress) == BotchDice((base,), can_botch=True)
    assert dice.thrown == 0
    # The throw goes by the rules as they are now: the base, and one more asked.
    cast_now = tens.submit(stress).result(10)
    assert isinstance(cast_now, Applied)
    assert (cast_now.rolls[0].botches, dice.thrown) == (2, 3)


def test_stress_dice_switched_off_make_every_roll_a_simple_one(
    path: Path, tens: SingleWriter, dice: Tens
) -> None:
    """DE p. 524. A simple 0 adds ten: 23 + 10 to cast, and Stamina 1 + 10 to
    look. Switched on again, the same rolls botch as they did (p. 7)."""
    option = OPTIONS["stress_dice"]
    assert option.citation == Citation(book=DE_BOOK, page=524, verified=True)
    assert "Virtues and Flaws" in option.description
    asked = (replace(CAST, mode="stress"), LOOK)

    def rolled() -> list[tuple[int, int, bool]]:
        made: list[tuple[int, int, bool]] = []
        with SagaReader.open(path) as saga:
            for each in asked:
                base = tens.base_botch_dice(each, saga)
                result = tens.submit(each).result(10)
                assert isinstance(base, BotchDice) and isinstance(result, Applied)
                (one,) = result.rolls
                assert base.can_botch != one.stress_switched_off
                made.append((one.total, one.botches, one.stress_switched_off))
        return made

    stressed = [(0, 7, False), (0, 4, False)]
    assert rolled() == stressed
    assert isinstance(_switch(tens, "stress_dice", on=False), Applied)
    dice.thrown = 0
    assert rolled() == [(33, 0, True), (11, 0, True)]
    assert dice.thrown == len(asked)
    assert isinstance(_switch(tens, "stress_dice", on=True), Applied)
    assert rolled() == stressed


def test_a_cast_goes_by_the_rules_switched_off_while_it_waited(
    tens: SingleWriter,
) -> None:
    entered, release = holding(tens)
    switching = tens.submit(SwitchRule(actor=Desk(), key="magical_focus", on=False))
    assert entered.wait(10)
    casting = tens.submit(CAST)
    tens.submit(SwitchRule(actor=Desk(), key="stress_dice", on=False))
    unfocused = tens.submit(replace(CAST, within_focus=False, mode="stress"))
    release.set()

    assert isinstance(switching.result(10), Applied)
    assert casting.result(10) == Refused(
        "invalid", "Magical Focus is switched off in this saga."
    )
    made = unfocused.result(10)
    assert isinstance(made, Applied)
    assert made.rolls[0].stress_switched_off


def test_entries_added_as_data_alone_change_a_cast(tens: SingleWriter) -> None:
    """Palm of Flame (DE p. 343, CrIg 5) with a Minor Magical Focus (DE
    p. 98): 5 + 10 + 1 + 5."""
    learned = replace(
        FLAMMA,
        spells=(TakenEntry(id="spell_palm_of_flame"),),
        virtues_and_flaws=(TakenEntry(id="vf_minor_magical_focus", detail="candles"),),
    )
    _put(tens, learned, 1, "Flamma studied.")

    asked = replace(
        CAST,
        read=RecordsRead({"ch-flamma": 2}),
        spell_id="spell_palm_of_flame",
        place=MUNDANE,
    )
    cast_now = tens.submit(asked).result(10)

    assert isinstance(cast_now, Applied)
    breakdown = cast_now.rolls[0].breakdown
    assert breakdown.total == 21
    assert breakdown.lines[-1] == _line(
        "vf_minor_magical_focus", "Minor Magical Focus (candles)", 5, 98
    )
    assert "ab_magic_theory" in load_definitive_edition()


def test_ability_roll_names_printed_ease_factor_and_leaves_between_steps_unnamed(
    path: Path, tens: SingleWriter
) -> None:
    """DE p. 8: an Ability roll against a printed step names its Ease Factor
    line from the catalog table, including 24+; a value between steps has no
    name and cites DE p. 7."""
    cases = [
        (9, "Ease Factor (Average)", 8),
        (24, "Ease Factor (Almost impossible)", 8),
        (27, "Ease Factor (Almost impossible)", 8),
        (7, "Ease Factor", 7),
    ]
    for ef, expected_label, expected_page in cases:
        result = tens.submit(replace(LOOK, mode="simple", ease_factor=ef)).result(10)
        assert isinstance(result, Applied)
        target = result.rolls[0].target
        assert target is not None
        assert (target.label, target.amount, target.citation.page) == (
            expected_label,
            ef,
            expected_page,
        )
    untargeted = tens.submit(replace(LOOK, mode="simple", ease_factor=None)).result(10)
    assert isinstance(untargeted, Applied)
    assert untargeted.rolls[0].target is None
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (1, 1)


def _made(writer: SingleWriter, asked: CastSpell | RollAbility) -> tuple[Roll, str]:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied)
    return result.rolls[0], result.roll_ids[0]


def _spend(
    writer: SingleWriter, roll_id: str, *, points: int = 1, version: int = 1
) -> Result:
    asked = SpendConfidence(
        actor=Desk(),
        read=RecordsRead({"ch-flamma": version}),
        character_id="ch-flamma",
        roll_id=roll_id,
        points=points,
    )
    return writer.submit(asked).result(10)


#: Rolls whose die falls on a 0 that adds nothing and isn't a botch.
SAFE_CAST = replace(CAST, mode="stress", cant_botch=True)
SAFE_LOOK = replace(LOOK, cant_botch=True, ease_factor=3)
NOT_HELD = Refused("invalid", "That roll can no longer have Confidence spent on it.")


@pytest.mark.parametrize(
    ("asked", "total", "outcomes"),
    [
        (SAFE_CAST, 23, (None, None)),
        (SAFE_LOOK, 1, ((False, -2), (True, 1))),
    ],
)
def test_a_point_spent_adds_three_and_judges_the_roll_again(
    path: Path,
    tens: SingleWriter,
    dice: Tens,
    asked: CastSpell | RollAbility,
    total: int,
    outcomes: tuple[object, object],
) -> None:
    """DE p. 29: after the die is seen, on a 0 that isn't a botch. A spent
    point is gone for good, and only the latest roll can have one."""
    heard: list[RollEvent] = []
    tens.on_roll(heard.append)
    _, older = _made(tens, asked)
    made, latest = _made(tens, asked)
    thrown = dice.thrown
    assert _spend(tens, older) == NOT_HELD

    spent = _spend(tens, latest)

    assert isinstance(spent, Applied) and spent.event is not None
    assert spent.roll_ids == (latest,)
    (amended,) = spent.rolls
    assert (made.total, amended.total, dice.thrown) == (total, total + 3, thrown)
    assert (made.outcome, amended.outcome) == outcomes
    assert amended.lines == (
        *made.breakdown.lines,
        _line("confidence", "Confidence Points spent: 1", 3, 29),
    )
    assert [(e.id, e.roll) for e in heard[1:]] == [(latest, made), (latest, amended)]
    # Its reader saw the roll before the point went: a second send is stale.
    again = _spend(tens, latest)
    assert isinstance(again, Refused) and again.reason == "stale"
    tens.close()
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "ch-flamma").record.confidence_spent == 1
        assert saga.diary()[-1].words == "Flamma spent 1 Confidence Point on a roll."
    reopened = SingleWriter(path, dice=dice)
    assert _spend(reopened, latest, version=2) == NOT_HELD
    reopened.close()


BRAVE = {
    "id": "vf_brave",
    "name": "Brave",
    "modifiers": [
        {"total": "confidence_score", "amount": 1},
        {"total": "confidence_points", "amount": 2},
    ],
}
MEEK = {"id": "vf_meek", "name": "Meek", "facts": [{"name": "removes_confidence"}]}
PAST_SCORE = "A roll takes no more Confidence Points than the Confidence Score."


@pytest.mark.parametrize(
    ("asked", "season", "changed", "points", "words"),
    [
        (LOOK, False, {}, 1, "Confidence can't be spent on a roll that botched."),
        (
            SAFE_LOOK,
            True,
            {},
            1,
            "Confidence can't be spent on a whole season's roll.",
        ),
        (SAFE_LOOK, False, {}, 2, PAST_SCORE),
        (
            SAFE_LOOK,
            False,
            {"confidence_spent": 3},
            1,
            "Flamma hasn't that many Confidence Points left.",
        ),
        (SAFE_LOOK, False, {}, 0, "points must be a positive integer."),
        (SAFE_LOOK, False, {"type": "grog"}, 1, "Grogs have no Confidence."),
        (
            SAFE_LOOK,
            False,
            {"virtues_and_flaws": (TakenEntry(id="vf_meek"),)},
            1,
            "Meek: no Confidence.",
        ),
    ],
)
def test_confidence_that_cant_be_spent_is_refused_and_kept(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    asked: RollAbility,
    season: bool,
    changed: dict[str, Any],
    points: int,
    words: str,
) -> None:
    monkeypatch.setattr(RollAbility, "whole_season", season)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(FLAMMA, **changed))
        tx.write_diary("", "Added Flamma.")
    writer = SingleWriter(path, dice=Tens(), catalog=_house_rules(tmp_path))
    _, roll_id = _made(writer, asked)

    assert _spend(writer, roll_id, points=points) == Refused("invalid", words)
    writer.close()
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (1, 1)


def _house_rules(folder: Path) -> Catalog:
    pack = folder / "house"
    pack.mkdir()
    _pack(pack, BRAVE, MEEK)
    return load_catalog(pack, base=load_definitive_edition())


def test_a_roll_takes_points_up_to_the_score_in_all(
    path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DE p. 29: with a Score of 2, one and then another or both at once, and
    no third. A 0 whose botch dice show no 0 takes them too."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(FLAMMA, virtues_and_flaws=(TakenEntry(id="vf_brave"),)))
        tx.write_diary("", "Added Flamma.")
    dice = Falls(0, 5, 5, 5, 5, 0, 5, 5, 5, 5)
    writer = SingleWriter(path, dice=dice, catalog=_house_rules(tmp_path))
    made, roll_id = _made(writer, LOOK)
    assert (made.die.faces, made.die.botch_faces) == ((0,), (5, 5, 5, 5))
    real_write = SagaStore.write

    @contextmanager
    def failing_commit(self: SagaStore) -> Generator[Transaction]:
        with real_write(self) as tx:
            yield tx
            raise RuntimeError("commit failed")

    # Neither a refusal nor a failed save uses up any of what the roll takes.
    assert _spend(writer, roll_id, points=3) == Refused("invalid", PAST_SCORE)
    with monkeypatch.context() as patched:
        patched.setattr(SagaStore, "write", failing_commit)
        with pytest.raises(RuntimeError, match="commit failed"):
            _spend(writer, roll_id)
    first = _spend(writer, roll_id)
    second = _spend(writer, roll_id, version=2)
    assert isinstance(first, Applied) and isinstance(second, Applied)
    assert [r.total - made.total for r in (*first.rolls, *second.rolls)] == [3, 6]
    assert _spend(writer, roll_id, version=3) == Refused("invalid", PAST_SCORE)

    made, roll_id = _made(writer, replace(LOOK, read=RecordsRead({"ch-flamma": 3})))
    both = _spend(writer, roll_id, points=2, version=3)
    assert isinstance(both, Applied)
    assert both.rolls[0].total - made.total == 6
    writer.close()
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "ch-flamma").record.confidence_spent == 4
        assert (saga.change_counter, len(saga.diary())) == (4, 4)


def test_confidence_shows_each_part_of_its_score_and_points(tmp_path: Path) -> None:
    """DE p. 29 and p. 52: a Score of 1 and 3 Points, before what the
    character's entries change and what has happened since."""
    brave = _house_rules(tmp_path)

    def totals(**fields: Any) -> tuple[Breakdown, Breakdown]:
        who = Character(id="ch-c", name="Milo", **fields)
        context = RuleContext(saga=INFO, character=who, place=MUNDANE, catalog=brave)
        return confidence_score(context), confidence_points(context)

    def house(key: str, label: str, amount: int) -> Line:
        return _line(key, label, amount, 9, book="House Rules", verified=False)

    held = (TakenEntry(id="vf_brave"),)
    for kind in ("magus", "companion", "Mythic Companion"):
        assert [made.total for made in totals(type=kind)] == [1, 3]
    assert [made.total for made in totals(virtues_and_flaws=held)] == [2, 5]
    score, points = totals(
        virtues_and_flaws=held,
        confidence_gained=4,
        confidence_spent=2,
        confidence_raises=1,
    )
    assert (score.total, points.total) == (3, 7)
    assert score.lines == (
        _line("starting", "Starting Confidence Score", 1, 29),
        house("vf_brave", "Brave", 1),
        _line("raised", "Raised by story events", 1, 29),
    )
    assert points.lines == (
        _line("starting", "Starting Confidence Points", 3, 29),
        house("vf_brave", "Brave", 2),
        _line("gained", "Gained", 4, 29),
        _line("spent", "Spent", -2, 29),
    )
    # None at all, whatever else they hold or were given before.
    for fields, line in (
        ({"type": "grog"}, _line("grog", "Grogs have no Confidence", 0, 52)),
        (
            {"virtues_and_flaws": (*held, TakenEntry(id="vf_meek"))},
            house("vf_meek", "Meek: no Confidence", 0),
        ),
    ):
        for made in totals(**fields, confidence_gained=4):
            assert (made.lines, made.notes) == ((line,), (f"{line.label}.",))


@pytest.mark.parametrize(
    ("given", "note", "changed", "words"),
    [
        (
            {"points": 3, "difficult_task": 2},
            " ",
            {},
            (
                "An award has at most one point for a difficult task.",
                "Say which story event raised the Confidence Score.",
            ),
        ),
        (
            {"points": 3, "bonus": 2},
            "",
            {},
            (
                "An award has at most one bonus point.",
                "Say which story event raised the Confidence Score.",
            ),
        ),
        (
            {"points": 1, "difficult_task": 1, "bonus": 1},
            "x" * 501,
            {},
            (
                "An award's points include those for each reason.",
                "A story event is described in at most 500 characters.",
            ),
        ),
        (
            {"points": 1},
            "Gauntlet",
            {"type": "grog"},
            ("Grogs have no Confidence.",) * 2,
        ),
        (
            {"points": 1},
            "Gauntlet",
            {"virtues_and_flaws": (TakenEntry(id="vf_meek"),)},
            ("Meek: no Confidence.",) * 2,
        ),
    ],
)
def test_an_award_or_raise_the_book_doesnt_allow_is_refused(
    path: Path,
    tmp_path: Path,
    given: dict[str, int],
    note: str,
    changed: dict[str, Any],
    words: tuple[str, str],
) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(replace(FLAMMA, **changed))
        tx.write_diary("", "Added Flamma.")
    writer = SingleWriter(path, dice=Tens(), catalog=_house_rules(tmp_path))
    who: dict[str, Any] = {
        "actor": Desk(),
        "read": RecordsRead({"ch-flamma": 1}),
        "character_id": "ch-flamma",
    }
    award = writer.submit(AwardConfidence(**who, **given)).result(10)
    raised = writer.submit(RaiseConfidenceScore(**who, note=note)).result(10)
    writer.close()

    assert (award, raised) == tuple(Refused("invalid", said) for said in words)
    with SagaReader.open(path) as saga:
        assert (saga.change_counter, len(saga.diary())) == (1, 1)


def _ability_pack(tmp_path: Path) -> Catalog:
    pack = tmp_path / "ability_pack"
    pack.mkdir(exist_ok=True)
    entries: list[dict[str, Any]] = [
        {
            "id": "vf_all_abilities",
            "kind": "virtue",
            "name": "Gifted Learner",
            "size": "minor",
            "category": "general",
            "book": "House Rules",
            "page": 3,
            "verified": False,
            "modifiers": [{"total": "ability", "amount": 1}],
        },
        {
            "id": "vf_hawk_eyes",
            "kind": "virtue",
            "name": "Hawk Eyes",
            "size": "minor",
            "category": "general",
            "book": "House Rules",
            "page": 4,
            "verified": False,
            "modifiers": [
                {"total": "ability", "target": "ab_awareness", "amount": 2},
                {
                    "total": "ability",
                    "target": "ab_awareness",
                    "affects": "botch_dice",
                    "amount": -2,
                },
            ],
        },
        {
            "id": "vf_normandy_born",
            "kind": "virtue",
            "name": "Normandy Born",
            "size": "minor",
            "category": "general",
            "book": "House Rules",
            "page": 5,
            "verified": False,
            "modifiers": [
                {
                    "total": "ability",
                    "target": "ab_area_lore",
                    "detail": "Normandy",
                    "amount": 3,
                },
                {
                    "total": "ability",
                    "target": "ab_area_lore",
                    "detail": "Normandy",
                    "affects": "botch_dice",
                    "amount": 2,
                },
            ],
        },
        {
            "id": "vf_cursed_repeat",
            "kind": "flaw",
            "name": "Stacked Curse",
            "size": "minor",
            "category": "general",
            "most_copies": None,
            "most_alike": None,
            "book": "House Rules",
            "page": 7,
            "verified": False,
            "modifiers": [
                {
                    "total": "ability",
                    "target": "ab_awareness",
                    "affects": "botch_dice",
                    "amount": 100,
                }
            ],
        },
        {
            "id": "ab_house_sight",
            "kind": "ability",
            "name": "House Sight",
            "type": "supernatural",
            "needs_experience": False,
            "book": "House Rules",
            "page": 6,
            "verified": False,
        },
    ]
    (pack / "pack.json").write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return load_catalog(pack, base=load_definitive_edition())


def test_targeted_ability_and_botch_dice_modifiers_apply_through_roll_ability(
    path: Path, tmp_path: Path
) -> None:
    """An Ability roll takes untargeted and matching-target Modifiers only,
    matches `detail` on a blanked Ability, and applies botch-dice Modifiers
    with the zero floor in both `RollAbility` and `base_botch_dice`."""
    character = replace(
        FLAMMA,
        perception=1,
        intelligence=2,
        abilities=(
            AbilityXp(id="ab_awareness", xp=5),
            AbilityXp(id="ab_area_lore", detail="Normandy", xp=15),
            AbilityXp(id="ab_area_lore", detail="normandy", xp=15),
            AbilityXp(id="ab_area_lore", detail="Provence", xp=15),
        ),
        virtues_and_flaws=(
            TakenEntry(id="vf_all_abilities"),
            TakenEntry(id="vf_hawk_eyes"),
            TakenEntry(id="vf_normandy_born"),
        ),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(character)
        tx.write_diary("", "Added Flamma.")
    # Awareness (adj 0): 1 base - 2 Hawk Eyes -> floored to 0 botch dice.
    # Awareness (adj +2): (1 - 2) + 2 = 1 botch die (floor runs after adjustment).
    # Normandy: 1 base + 2 Normandy Born -> 3 botch dice. Lowercase normandy
    # and Provence: 1 base only (exact detail match).
    dice = Falls(0, 0, 5, 0, 5, 5, 5, 0, 5, 0, 5)
    writer = SingleWriter(path, dice=dice, catalog=_ability_pack(tmp_path))
    base_cmd = RollAbility(
        actor=Desk(),
        read=RecordsRead({"ch-flamma": 1}),
        character_id="ch-flamma",
        place=MUNDANE,
        mode="stress",
        ability_id="ab_awareness",
        characteristic="perception",
        specialty=False,
    )
    adjusted_cmd = replace(base_cmd, botch_adjustment=2)
    normandy_cmd = replace(
        base_cmd,
        ability_id="ab_area_lore",
        detail="Normandy",
        characteristic="intelligence",
    )
    lower_cmd = replace(normandy_cmd, detail="normandy")
    provence_cmd = replace(normandy_cmd, detail="Provence")

    with SagaReader.open(path) as saga:
        aw_botch = writer.base_botch_dice(base_cmd, saga)
        no_botch = writer.base_botch_dice(normandy_cmd, saga)
        pr_botch = writer.base_botch_dice(provence_cmd, saga)

    aw_res = writer.submit(base_cmd).result(10)
    adj_res = writer.submit(adjusted_cmd).result(10)
    no_res = writer.submit(normandy_cmd).result(10)
    lo_res = writer.submit(lower_cmd).result(10)
    pr_res = writer.submit(provence_cmd).result(10)
    writer.close()

    assert isinstance(aw_botch, BotchDice) and isinstance(no_botch, BotchDice)
    assert isinstance(pr_botch, BotchDice)
    assert [(line.source_id, line.amount) for line in aw_botch.lines] == [
        ("base", 1),
        ("vf_hawk_eyes", -2),
    ]
    assert [(line.source_id, line.amount) for line in no_botch.lines] == [
        ("base", 1),
        ("vf_normandy_born", 2),
    ]
    assert [(line.source_id, line.amount) for line in pr_botch.lines] == [("base", 1)]

    assert isinstance(aw_res, Applied) and isinstance(adj_res, Applied)
    assert isinstance(no_res, Applied) and isinstance(lo_res, Applied)
    assert isinstance(pr_res, Applied)
    aw_roll, adj_roll = aw_res.rolls[0], adj_res.rolls[0]
    no_roll, lo_roll, pr_roll = no_res.rolls[0], lo_res.rolls[0], pr_res.rolls[0]
    assert [(line.source_id, line.amount) for line in aw_roll.breakdown.lines] == [
        ("perception", 1),
        ("ab_awareness", 1),
        ("vf_all_abilities", 1),
        ("vf_hawk_eyes", 2),
    ]
    assert [(line.source_id, line.amount) for line in no_roll.breakdown.lines] == [
        ("intelligence", 2),
        ("ab_area_lore", 2),
        ("vf_all_abilities", 1),
        ("vf_normandy_born", 3),
    ]
    assert [(line.source_id, line.amount) for line in lo_roll.breakdown.lines] == [
        ("intelligence", 2),
        ("ab_area_lore", 2),
        ("vf_all_abilities", 1),
    ]
    assert [(line.source_id, line.amount) for line in pr_roll.breakdown.lines] == [
        ("intelligence", 2),
        ("ab_area_lore", 2),
        ("vf_all_abilities", 1),
    ]
    assert (
        len(aw_roll.die.botch_faces),
        len(adj_roll.die.botch_faces),
        len(no_roll.die.botch_faces),
        len(lo_roll.die.botch_faces),
        len(pr_roll.die.botch_faces),
    ) == (0, 1, 3, 1, 1)
    assert dice.left == []

    # Stacked repeatable botch-dice Modifiers stay capped at MOST_BOTCH_DICE.
    cursed = replace(
        character,
        virtues_and_flaws=(TakenEntry(id="vf_cursed_repeat"),) * 3,
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(cursed)
        tx.write_diary("", "Added cursed.")
    cap_writer = SingleWriter(path, dice=Tens(), catalog=_ability_pack(tmp_path))
    capped = cap_writer.submit(
        replace(base_cmd, read=RecordsRead({"ch-flamma": 2}))
    ).result(10)
    cap_writer.close()
    assert isinstance(capped, Applied)
    assert len(capped.rolls[0].die.botch_faces) == MOST_BOTCH_DICE


def test_supernatural_ability_with_no_experience_is_refused_by_type(
    path: Path, tmp_path: Path
) -> None:
    """DE p. 157: a Supernatural-type Ability with no experience is refused by
    its type regardless of `needs_experience`, throws no die, and rolls once
    the character has at least 1 xp."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(FLAMMA)
        tx.write_diary("", "Added Flamma.")
    dice = Tens()
    writer = SingleWriter(path, dice=dice, catalog=_ability_pack(tmp_path))
    asked = RollAbility(
        actor=Desk(),
        read=RecordsRead({"ch-flamma": 1}),
        character_id="ch-flamma",
        place=MUNDANE,
        mode="simple",
        ability_id="ab_house_sight",
        characteristic="perception",
        specialty=False,
    )
    refused = writer.submit(asked).result(10)
    with SagaReader.open(path) as saga:
        botch_refused = writer.base_botch_dice(asked, saga)
        assert (saga.change_counter, len(saga.diary())) == (1, 1)
    assert isinstance(refused, Refused) and refused == botch_refused
    assert refused.reason == "invalid"
    assert "p. 157" in refused.words
    assert dice.thrown == 0

    trained = replace(FLAMMA, abilities=(AbilityXp(id="ab_house_sight", xp=1),))
    put = writer.submit(
        Put(
            actor=Desk(),
            read=RecordsRead({"ch-flamma": 1}),
            record=trained,
            words="Trained House Sight.",
        )
    ).result(10)
    assert isinstance(put, Applied)
    rolled = writer.submit(replace(asked, read=RecordsRead({"ch-flamma": 2}))).result(
        10
    )
    writer.close()
    assert isinstance(rolled, Applied)
    assert dice.thrown == 1


def test_bare_characteristic_roll_command_and_refusals(
    path: Path, tmp_path: Path
) -> None:
    """`RollAbility` with `ability_id=None` rolls the Characteristic total plus
    a die against an Ease Factor with no untrained botch dice and no Ability
    Modifiers, obeys `_may_act_for`, and refuses `detail` or `specialty=True`
    in both `RollAbility` and `base_botch_dice` without throwing a die."""
    character = replace(
        FLAMMA,
        owner="ana",
        stamina=2,
        virtues_and_flaws=(
            TakenEntry(id="vf_all_abilities"),
            TakenEntry(id="vf_hawk_eyes"),
        ),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(character)
        tx.write_diary("", "Added Flamma.")
    dice = Falls(7, 0, 5)
    writer = SingleWriter(path, dice=dice, catalog=_ability_pack(tmp_path))
    writer.admit("ana", "player")
    writer.admit("other", "player")

    bare = RollAbility(
        actor=Seat("ana"),
        read=RecordsRead({"ch-flamma": 1}),
        character_id="ch-flamma",
        place=MUNDANE,
        mode="stress",
        characteristic="stamina",
        ease_factor=9,
    )
    other = replace(bare, actor=Seat("other"))
    denied = Refused("not permitted", "A player may not make that change.")
    assert writer.submit(other).result(10) == denied
    with SagaReader.open(path) as saga:
        assert writer.base_botch_dice(other, saga) == denied
        for bad, words in (
            (
                replace(bare, detail="Normandy"),
                "A Characteristic roll takes no Ability detail.",
            ),
            (
                replace(bare, specialty=True),
                "A Characteristic roll takes no specialty.",
            ),
        ):
            refused = Refused("invalid", words)
            assert writer.submit(bad).result(10) == refused
            assert writer.base_botch_dice(bad, saga) == refused
        assert (saga.change_counter, len(saga.diary())) == (1, 1)
        base_botch = writer.base_botch_dice(bare, saga)

    assert len(dice.left) == 3  # No die thrown on any refusal.
    assert isinstance(base_botch, BotchDice)
    assert [(line.source_id, line.amount) for line in base_botch.lines] == [("base", 1)]
    assert base_botch.can_botch is True

    first = writer.submit(bare).result(10)
    second = writer.submit(bare).result(10)
    writer.close()

    assert isinstance(first, Applied) and isinstance(second, Applied)
    made = first.rolls[0]
    assert [(line.source_id, line.amount) for line in made.breakdown.lines] == [
        ("stamina", 2)
    ]
    assert (made.total, made.outcome) == (9, (True, 0))
    assert len(second.rolls[0].die.botch_faces) == 1
    assert dice.left == []


def _circumstance_pack(tmp_path: Path) -> Catalog:
    """Keen Vision's shape (DE p. 88: +3 to all rolls involving sight) as a
    homebrew entry. It changes the Characteristic, which each roll that adds one
    adds once."""
    sight = {"kind": "circumstance", "circumstance": "sight"}

    def entry(id: str, name: str, *modifiers: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": id,
            "kind": "virtue",
            "name": name,
            "size": "minor",
            "category": "general",
            "book": "House Rules",
            "page": 8,
            "verified": False,
            "modifiers": modifiers,
        }

    def everywhere(amount: int) -> list[dict[str, Any]]:
        return [
            {"total": "characteristic", "target": each, "amount": amount, "when": sight}
            for each in CHARACTERISTICS
        ]

    def when(circumstance: str, **modifier: Any) -> dict[str, Any]:
        named = {"kind": "circumstance", "circumstance": circumstance}
        return {**modifier, "when": named}

    pack = tmp_path / "circumstance_pack"
    pack.mkdir()
    entries = [
        entry("vf_eagle_eyes", "Eagle Eyes", *everywhere(3)),
        entry(
            "vf_dazzled",
            "Dazzled",
            *everywhere(-1),
            when(
                "sight",
                total="ability",
                target="ab_awareness",
                affects="botch_dice",
                amount=2,
            ),
        ),
        entry(
            "vf_local",
            "Local",
            when("at_home", total="ability", target="ab_area_lore", amount=1),
            when("in_armor", total="soak", amount=1),
        ),
        entry("vf_not_held", "Not Held", when("night", total="ability", amount=1)),
        *(
            entry(f"vf_{at}", at.title(), when(at, total="art", target=art, amount=3))
            for at, art in (("dawn", "creo"), ("dusk", "creo"), ("fog", "rego"))
        ),
        {
            "id": "spell_steered_fire",
            "kind": "spell",
            "name": "Steered Fire",
            "technique": "creo",
            "form": "ignem",
            "requisites": ["rego"],
            "level": 5,
            "book": "House Rules",
            "page": 9,
            "verified": False,
        },
    ]
    (pack / "pack.json").write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return load_catalog(pack, base=load_definitive_edition())


BARE = replace(LOOK, ability_id=None)


@contextmanager
def _sighted(path: Path, tmp_path: Path, dice: Any) -> Generator[SingleWriter]:
    """A writer for a saga whose pack declares `night` on an entry Flamma
    doesn't hold, and every other circumstance on ones Flamma does."""
    held = "eagle_eyes", "dazzled", "local", "dawn", "dusk", "fog"
    flamma = replace(
        FLAMMA,
        arts=(*FLAMMA.arts, ArtXp(art="rego", xp=21)),
        spells=(*FLAMMA.spells, TakenEntry(id="spell_steered_fire")),
        virtues_and_flaws=tuple(TakenEntry(id=f"vf_{each}") for each in held),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(flamma)
        tx.write_diary("", "Added Flamma.")
    single = SingleWriter(path, dice=dice, catalog=_circumstance_pack(tmp_path))
    try:
        yield single
    finally:
        single.close()


@pytest.mark.parametrize(
    ("asked", "botch_dice"),
    [
        (LOOK, [("base", 1), ("untrained", 3), ("vf_dazzled", 2)]),
        (BARE, [("base", 1)]),
        (replace(CAST, within_focus=False), [("base", 1), ("aura", 5)]),
    ],
)
def test_a_claimed_circumstance_counts_once_on_every_roll(
    path: Path,
    tmp_path: Path,
    asked: CastSpell | RollAbility,
    botch_dice: list[tuple[str, int]],
) -> None:
    """DE p. 88's +3, beside a penalty in the same circumstance: each is a line
    of its own, cited to its entry, and neither is there unless claimed."""
    claiming = replace(asked, claimed_circumstances=("sight",))
    house = {"book": "House Rules", "verified": False}
    with _sighted(path, tmp_path, Falls(5, 5)) as writer:
        heard: list[RollEvent] = []
        writer.on_roll(heard.append)
        plain, _ = _made(writer, asked)
        claimed, _ = _made(writer, claiming)
        with SagaReader.open(path) as saga:
            base = writer.base_botch_dice(claiming, saga)

    assert claimed.total == plain.total + 2
    added = [line for line in claimed.lines if line not in plain.lines]
    assert added == [
        replace(line, circumstance="sight")
        for line in (
            _line("vf_eagle_eyes", "Eagle Eyes", 3, 8, **house),
            _line("vf_dazzled", "Dazzled", -1, 8, **house),
        )
    ]
    assert len(claimed.lines) == len(plain.lines) + 2
    assert isinstance(base, BotchDice)
    assert [(line.source_id, line.amount) for line in base.lines] == botch_dice
    assert [event.roll for event in heard] == [plain, claimed]
    assert (plain.claimed_circumstances, claimed.claimed_circumstances) == (
        set(),
        {"sight"},
    )


UNDECLARED = "A circumstance claimed on this roll changes nothing on it."


@pytest.mark.parametrize(
    ("asked", "claimed", "words"),
    [
        (LOOK, ("moonlight",), UNDECLARED),
        (LOOK, ("sight", "moonlight"), UNDECLARED),
        # Declared by an entry not held, for another Ability, for another total.
        (LOOK, ("night",), UNDECLARED),
        (LOOK, ("at_home",), UNDECLARED),
        (LOOK, ("in_armor",), UNDECLARED),
        (BARE, ("at_home",), UNDECLARED),
        (CAST, ("at_home",), UNDECLARED),
        (LOOK, ("sight", "sight"), "Each circumstance can be claimed once."),
        (LOOK, ("Not Plain!",), "circumstance must be a plain id."),
        # One word where a list belongs is not a claim of each letter.
        (LOOK, "sight", "Circumstances must be a list."),
        (LOOK, 5, "Circumstances must be a list."),
        (
            LOOK,
            tuple(f"c{n}" for n in range(51)),
            "At most 50 circumstances can be claimed on a roll.",
        ),
    ],
)
def test_a_circumstance_nothing_declares_is_refused_and_throws_nothing(
    path: Path,
    tmp_path: Path,
    asked: CastSpell | RollAbility,
    claimed: Any,
    words: str,
) -> None:
    dice = Falls(5)
    bad = replace(asked, claimed_circumstances=claimed)
    with _sighted(path, tmp_path, dice) as writer:
        heard: list[RollEvent] = []
        writer.on_roll(heard.append)
        refused = Refused("invalid", words)
        assert writer.submit(bad).result(10) == refused
        with SagaReader.open(path) as saga:
            assert writer.base_botch_dice(bad, saga) == refused
            assert (saga.change_counter, len(saga.diary())) == (1, 1)
    assert (heard, dice.left) == ([], [5])


@pytest.mark.parametrize(
    ("claims", "outcome"),
    [
        # Stamina 1, 3 and -1 for sight, 1 for quiet, and the die.
        (("sight", "quiet", "crowded"), (9, (True, 8))),
        # Each changes the one target, and counts alone or with the other.
        (("crowded",), (6, (True, 5))),
        (("hurried",), (6, (True, 4))),
        (("crowded", "hurried"), (6, (True, 3))),
        # Darkness hides the crowd, so the two together claim one that is idle.
        (("dark",), (6, (True, 1))),
        (("dark", "crowded"), UNDECLARED),
        (("forgotten",), UNDECLARED),
        # The roll's own words for a claim it doesn't allow.
        (("impossible",), "It can't be done."),
    ],
)
def test_a_kind_of_roll_adds_circumstances_of_its_own(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    claims: tuple[str, ...],
    outcome: tuple[int, tuple[bool, int]] | str,
) -> None:
    """Whether each claim counts is judged beside the others claimed, not all
    that could be, so none hides another and one that is idle is refused."""
    printed = RollAbility.terms

    def own(self: RollAbility, context: RuleContext) -> frozenset[str]:
        return frozenset(
            {"quiet", "crowded", "hurried", "dark", "forgotten", "impossible"}
        )

    def terms(self: RollAbility, context: RuleContext) -> tuple[Breakdown, Line | None]:
        breakdown, target = printed(self, context)
        assert target is not None
        claimed = context.claimed_circumstances
        if "impossible" in claimed:
            raise ValueError("It can't be done.")
        if "quiet" in claimed:
            line = replace(_line("quiet", "Quiet", 1, 1), circumstance="quiet")
            breakdown = replace(breakdown, lines=(*breakdown.lines, line))
        if "dark" in claimed:
            return breakdown, replace(target, amount=5, circumstance="dark")
        for each, harder in (("crowded", 1), ("hurried", 2)):
            if each in claimed:
                target = replace(
                    target, amount=target.amount + harder, circumstance=each
                )
        return breakdown, target

    monkeypatch.setattr(RollAbility, "own_circumstances", own)
    monkeypatch.setattr(RollAbility, "terms", terms)
    with _sighted(path, tmp_path, Falls(5)) as writer:
        asked = replace(LOOK, claimed_circumstances=claims)
        if isinstance(outcome, str):
            assert writer.submit(asked).result(10) == Refused("invalid", outcome)
            return
        made, _ = _made(writer, asked)
    assert (made.total, made.outcome) == outcome
    assert made.claimed_circumstances == set(claims)


@pytest.mark.parametrize(
    ("claims", "technique", "passed_over"),
    [
        ((), [("Creo", 5)], []),
        # Creo is 8 or 11, so the spell uses Rego 6 whichever is claimed.
        (("dawn",), [("Rego (requisite)", 6)], ["dawn"]),
        (("dusk",), [("Rego (requisite)", 6)], ["dusk"]),
        (("dawn", "dusk"), [("Rego (requisite)", 6)], ["dawn", "dusk"]),
        # Rego was already the higher, and is still read.
        (("fog",), [("Creo", 5)], ["fog"]),
        # Creo 11, and Rego 9 with the fog.
        (
            ("dawn", "dusk", "fog"),
            [("Rego (requisite)", 6), ("Fog", 3)],
            ["dawn", "dusk"],
        ),
    ],
)
def test_a_claim_on_an_art_a_spell_compares_is_shown_though_another_is_used(
    path: Path,
    tmp_path: Path,
    claims: tuple[str, ...],
    technique: list[tuple[str, int]],
    passed_over: list[str],
) -> None:
    """DE p. 312 uses the lowest of an Art and its requisites. A claim on one
    not used isn't idle, however many others are claimed on it."""
    house = {"book": "House Rules", "verified": False}
    asked = replace(
        CAST,
        spell_id="spell_steered_fire",
        place=MUNDANE,
        within_focus=False,
        claimed_circumstances=claims,
    )
    with _sighted(path, tmp_path, Falls(5)) as writer:
        made, _ = _made(writer, asked)
    assert [(line.label, line.amount) for line in made.lines] == [
        *technique,
        ("Ignem", 10),
        ("Stamina", 1),
    ]
    # The die is 5.
    assert made.total == sum(amount for _, amount in technique) + 16
    assert made.breakdown.passed_over == tuple(
        replace(_line(f"vf_{at}", at.title(), 3, 8, **house), circumstance=at)
        for at in passed_over
    )
    assert [line.label for line in RollSummary.of(made, "r1").passed_over] == [
        at.title() for at in passed_over
    ]
