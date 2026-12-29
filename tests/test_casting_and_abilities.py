"""Casting Scores, casts and Ability rolls at the Command seam.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Major Magical Focus: p. 94
- Casting Score: p. 213
- Who may cast: pp. 70, 85, 119, 146 and 203
- Stress dice left out: p. 524
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, cast, get_args

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    Falls,
    assert_refused_unchanged,
    bare,
    holding,
    made_up_pack,
    taken_as,
    writer_on,
)
from rules_kit import (
    CAST,
    FLAMMA,
    LOOK,
    MUNDANE,
    Tens,
    cited_line,
    create_record,
    dice_fixture,  # noqa: F401
    put_record,
    roll_made,
    seed,
    switch_rule,
    tens_fixture,  # noqa: F401
)

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    Spell,
    Tradition,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    BotchDice,
    CastSpell,
    Desk,
    Put,
    RecordsRead,
    Refused,
    RollAbility,
    RollEvent,
    Seat,
    SingleWriter,
    SwitchRule,
)
from armarius.commands.command import RefusedFor
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    CharacterType,
    TakenEntry,
)
from armarius.rules import (
    MOST_BOTCH_DICE,
    OPTIONS,
    Breakdown,
    Place,
    RuleContext,
    casting_score,
    has_the_gift,
    hindrance,
)
from armarius.rules.traditions import TRADITIONS
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore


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
        range="Voice",
        duration="Momentary",
        target="Individual",
    )
    to_bird = replace(to_flame, requisites=())
    catalog = load_definitive_edition()
    arts = (
        ArtXp(art="muto", xp=105),
        ArtXp(art="animal", xp=171),
        ArtXp(art="ignem", xp=55),
    )
    focus = taken_as("vf_major_magical_focus", "birds")
    minor = taken_as("vf_minor_magical_focus", "wings")
    focused = Character(
        id="ch-avis",
        name="Avis",
        arts=arts,
        # One Magical Focus counts, major or minor (DE p. 94).
        virtues_and_flaws=(*bare(MAY_CAST), focus, focus, minor),
    )
    plain = Character(id="ch-plain", name="Aldric", arts=arts)
    avis_id = create_record(writer, focused, "Added Avis.")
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
            cited_line("muto", "Muto", 14, 213),
            cited_line("ignem", "Ignem (requisite)", 10, 312),
            cited_line("stamina", "Stamina", 0, 213),
            cited_line("vf_major_magical_focus", "Major Magical Focus (birds)", 10, 94),
        ),
    )
    assert score(reopened, to_flame, within_focus=True).total == 34
    assert score(reopened, to_bird, within_focus=True).total == 46
    assert score(reopened, to_flame, within_focus=False).total == 24
    assert score(plain, to_flame, within_focus=True).total == 24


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
    assert isinstance(switch_rule(writer, "magical_focus", on=False), Applied)
    assert score() == (18, 5)
    assert isinstance(switch_rule(writer, "realm_interaction", on=False), Applied)
    assert score() == (16, 0)
    assert switch_rule(writer, "realm_interaction", on=False) == Applied(None)
    assert isinstance(switch_rule(writer, "magical_focus", on=True), Applied)
    assert score() == (21, 0)
    assert isinstance(switch_rule(writer, "realm_interaction", on=True), Applied)
    assert score() == (23, 5)
    assert switch_rule(writer, "no_such_rule", on=False) == Refused(
        "invalid", "'no_such_rule' is not a rule that can be switched."
    )
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()] == [
            "Magical Focus was switched off.",
            "Realm Interaction was switched off.",
            "Magical Focus was switched on.",
            "Realm Interaction was switched on.",
        ]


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


GIFT, MAGUS = MAY_CAST
APPRENTICE = TakenEntry(id="vf_apprentice")
ABANDONED = TakenEntry(id="vf_abandoned_apprentice")
SUPPRESSED = TakenEntry(id="vf_suppressed_gift")
UNGIFTED = "Without The Gift, Flamma can't cast a Hermetic spell (DE p. 203)."
UNTAUGHT = "Flamma has no training in Hermetic magic (DE p. 203)."
BARRED = "Suppressed Gift bars Flamma from Hermetic magic (DE p. 146)."


@pytest.mark.parametrize(
    ("kind", "held", "words"),
    [
        # A member of the Order (DE p. 85), an apprentice (DE p. 70), and one
        # abandoned, who is no member and casts like other magi (DE p. 119).
        ("magus", (GIFT, MAGUS), None),
        ("companion", (GIFT, APPRENTICE), None),
        ("companion", (GIFT, ABANDONED), None),
        # Only the Gifted can be taught, and not all of them learn (DE p. 203).
        ("companion", (), UNGIFTED),
        ("magus", (MAGUS,), UNGIFTED),
        ("companion", (ABANDONED,), UNGIFTED),
        ("companion", (GIFT,), UNTAUGHT),
        # The Gift is suppressed, whatever they were taught (DE p. 146).
        ("magus", (GIFT, MAGUS, SUPPRESSED), BARRED),
        ("companion", (GIFT, SUPPRESSED, ABANDONED), BARRED),
    ],
)
def test_who_may_cast_a_hermetic_spell(
    path: Path,
    tens: SingleWriter,
    dice: Tens,
    kind: CharacterType,
    held: tuple[TakenEntry, ...],
    words: str | None,
) -> None:
    heard: list[RollEvent] = []
    tens.on_roll(heard.append)
    flamma = replace(FLAMMA, type=kind, virtues_and_flaws=held)
    put_record(tens, flamma, 1, "Flamma changed.")
    asked = replace(CAST, read=RecordsRead({"ch-flamma": 2}), within_focus=False)
    with SagaReader.open(path) as saga:
        if words is None:
            assert isinstance(tens.submit(asked).result(10), Applied)
            # Creo 5, Ignem 10, Stamina 1, the aura's 2 and the die (DE p. 213).
            assert [event.roll.total for event in heard] == [28]
            assert isinstance(tens.base_botch_dice(asked, saga), BotchDice)
            return
        for asking in (asked, lambda: tens.base_botch_dice(asked, saga)):
            refused = assert_refused_unchanged(
                tens, path, asking, reason="invalid", dice=dice
            )
            assert refused.words == words
    assert heard == []


def test_a_suppressed_gift_is_still_the_gift() -> None:
    """DE p. 146: what asks whether they have The Gift is told they do."""
    context = RuleContext(
        saga=INFO,
        character=replace(FLAMMA, virtues_and_flaws=(GIFT, SUPPRESSED)),
        place=MUNDANE,
        catalog=load_definitive_edition(),
    )
    assert has_the_gift(context)


def test_each_tradition_has_a_rule_of_its_own(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another tradition is a name and a rule, and leaves Hermetic magic's
    alone. A Content pack's own entries train and bar as the book's do."""
    assert set(TRADITIONS) == set(get_args(Tradition))
    hedge = cast(Tradition, "hedge_magic")
    monkeypatch.setitem(cast(Any, TRADITIONS), hedge, lambda context: None)
    taught = {"id": "vf_taught", "kind": "virtue", "name": "Taught", "size": "minor"}
    taught |= {"category": "general"}
    taught |= {"facts": [{"name": "trained_in", "target": "hermetic_magic"}]}
    stopped = taught | {"id": "vf_stopped", "kind": "flaw", "name": "Stopped"}
    stopped |= {"facts": [{"name": "barred_from", "target": "hermetic_magic"}]}
    fixed = stopped | {"id": "vf_fixed", "name": "Fixed"}
    fixed |= {"facts": [{"name": "barred_from", "target": "parma_magica"}]}
    book = load_definitive_edition()
    catalog = made_up_pack(tmp_path, taught, stopped, fixed, base=book)

    def pages(*held: str) -> list[int | None]:
        """Where what stops them is printed, for each tradition in turn."""
        entries = (GIFT, *(TakenEntry(id=each) for each in held))
        context = RuleContext(
            saga=INFO,
            character=replace(FLAMMA, virtues_and_flaws=entries),
            place=MUNDANE,
            catalog=catalog,
        )
        found = (hindrance(context, each) for each in ("hermetic_magic", hedge))
        return [stops and stops.citation.page for stops in found]

    assert pages() == [203, None]
    assert pages("vf_taught") == [None, None]
    # What stops something else leaves their casting alone.
    assert pages("vf_taught", "vf_fixed") == [None, None]
    assert pages("vf_taught", "vf_stopped") == [9, None]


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
        cited_line("stamina", "Stamina", 1, 158),
        cited_line("ab_awareness", "Awareness", 0, 161),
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
    base = cited_line("base", "Base botch die", 1, 7)
    with SagaReader.open(path) as saga:

        def ask(asked: CastSpell | RollAbility) -> BotchDice | Refused:
            return tens.base_botch_dice(asked, saga)

        stress = replace(CAST, mode="stress")
        aura = cited_line("aura", "Faerie aura 5", 5, 411)
        assert ask(stress) == BotchDice((base, aura), can_botch=True)
        untrained = cited_line("untrained", "No Awareness", 3, 157)
        looked = BotchDice((base, untrained), can_botch=True)
        assert ask(LOOK) == looked
        # The base comes before the adjustment, which it leaves out.
        assert ask(replace(LOOK, botch_adjustment=-9)) == looked
        for never in (replace(LOOK, mode="simple"), replace(LOOK, cant_botch=True)):
            assert ask(never) == replace(looked, can_botch=False)

        assert isinstance(switch_rule(tens, "realm_interaction", on=False), Applied)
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
    assert isinstance(switch_rule(tens, "stress_dice", on=False), Applied)
    dice.thrown = 0
    assert rolled() == [(33, 0, True), (11, 0, True)]
    assert dice.thrown == len(asked)
    assert isinstance(switch_rule(tens, "stress_dice", on=True), Applied)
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
        virtues_and_flaws=(
            taken_as("vf_minor_magical_focus", "candles"),
            *MAY_CAST,
        ),
    )
    put_record(tens, learned, 1, "Flamma studied.")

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
    assert breakdown.lines[-1] == cited_line(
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


def _ability_pack(tmp_path: Path) -> Catalog:
    pack = tmp_path / "ability_pack"
    entries: list[dict[str, Any]] = [
        {
            "id": "vf_all_abilities",
            "kind": "virtue",
            "name": "Gifted Learner",
            "size": "minor",
            "category": "general",
            "page": 3,
            "modifiers": [{"total": "ability", "amount": 1}],
        },
        {
            "id": "vf_hawk_eyes",
            "kind": "virtue",
            "name": "Hawk Eyes",
            "size": "minor",
            "category": "general",
            "page": 4,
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
            "page": 5,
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
            "page": 7,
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
            "page": 6,
        },
    ]
    return made_up_pack(pack, *entries, base=load_definitive_edition())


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
    # Normandy and lowercase normandy: 1 base + 2 Normandy Born -> 3 botch dice
    # (canonical detail match). Provence: 1 base only.
    dice = Falls(0, 0, 5, 0, 5, 5, 5, 0, 5, 5, 5, 0, 5)
    with writer_on(path, dice=dice, catalog=_ability_pack(tmp_path)) as writer:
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
        ("vf_normandy_born", 3),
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
    ) == (0, 1, 3, 3, 1)
    assert dice.left == []

    # Stacked repeatable botch-dice Modifiers stay capped at MOST_BOTCH_DICE.
    cursed = replace(
        character,
        virtues_and_flaws=(TakenEntry(id="vf_cursed_repeat"),) * 3,
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(cursed)
        tx.write_diary("", "Added cursed.")
    with writer_on(path, dice=Tens(), catalog=_ability_pack(tmp_path)) as cap_writer:
        capped = cap_writer.submit(
            replace(base_cmd, read=RecordsRead({"ch-flamma": 2}))
        ).result(10)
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
    with writer_on(path, dice=dice, catalog=_ability_pack(tmp_path)) as writer:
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
        rolled = writer.submit(
            replace(asked, read=RecordsRead({"ch-flamma": 2}))
        ).result(10)
    assert isinstance(rolled, Applied)
    assert dice.thrown == 1


JACK = "vf_jack_of_all_trades"
UNSCHOOLED = "Flamma has no experience in Magic Lore."


@pytest.mark.parametrize(
    ("holds", "kind", "ability_id", "outcome"),
    [
        ((JACK,), "companion", "ab_awareness", 0),
        ((), "companion", "ab_awareness", 3),
        # Asterisked, and of a type they can or can't take.
        ((JACK,), "companion", "ab_chirurgy", 3),
        ((JACK,), "magus", "ab_magic_lore", 3),
        ((JACK,), "companion", "ab_magic_lore", UNSCHOOLED),
        ((), "magus", "ab_magic_lore", UNSCHOOLED),
        ((JACK, "vf_arcane_lore"), "companion", "ab_magic_lore", 3),
        # Closed to them as they are made, and no longer.
        ((JACK, "vf_unschooled"), "companion", "ab_chirurgy", 3),
        # Experience for it, which doesn't let them take that type (DE p. 85).
        ((JACK, "vf_hermetic_experience"), "companion", "ab_magic_lore", UNSCHOOLED),
        (
            (JACK,),
            "magus",
            "ab_second_sight",
            "Flamma has no experience in Second Sight (Supernatural Abilities need "
            "experience, DE p. 157).",
        ),
    ],
)
def test_jack_of_all_trades_uses_an_ability_untrained(
    path: Path,
    tmp_path: Path,
    holds: tuple[str, ...],
    kind: CharacterType,
    ability_id: str,
    outcome: int | str,
) -> None:
    """DE p. 87: no additional botch dice, or 3 for an asterisked Ability of a
    type they can normally take, and never a Supernatural one."""
    held = tuple(TakenEntry(id=each) for each in holds)
    shut = {"name": "closes", "target": "ab_chirurgy", "creation_only": True}
    unschooled = {"id": "vf_unschooled", "kind": "flaw", "name": "Unschooled"}
    unschooled |= {"size": "minor", "category": "general", "facts": [shut]}
    catalog = made_up_pack(tmp_path / "p", unschooled, base=load_definitive_edition())
    character = replace(FLAMMA, type=kind, virtues_and_flaws=held)
    seed(path, character)
    asked = replace(LOOK, ability_id=ability_id, place=MUNDANE)
    extra = outcome if isinstance(outcome, int) else 0
    dice = Falls(0, *[5] * (1 + extra))
    with writer_on(path, dice=dice, catalog=catalog) as writer:
        if isinstance(outcome, str):
            refused = assert_refused_unchanged(
                writer, path, asked, reason="invalid", dice=dice
            )
            assert refused.words == outcome
            return
        made, _ = roll_made(writer, asked)
    # Stamina 1 and a score of 0.
    assert (made.total, len(made.die.botch_faces)) == (1, 1 + outcome)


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
    with writer_on(path, dice=dice, catalog=_ability_pack(tmp_path)) as writer:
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
        assert [(line.source_id, line.amount) for line in base_botch.lines] == [
            ("base", 1)
        ]
        assert base_botch.can_botch is True

        first = writer.submit(bare).result(10)
        second = writer.submit(bare).result(10)

    assert isinstance(first, Applied) and isinstance(second, Applied)
    made = first.rolls[0]
    assert [(line.source_id, line.amount) for line in made.breakdown.lines] == [
        ("stamina", 2)
    ]
    assert (made.total, made.outcome) == (9, (True, 0))
    assert len(second.rolls[0].die.botch_faces) == 1
    assert dice.left == []
