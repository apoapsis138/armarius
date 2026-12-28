"""Hermetic Virtues and Flaws: blanks, wired totals, gifts, prerequisites and
Affinity with Art.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Affinity with Art: p. 69
- Clan Ilfetu, Cyclic Magic (positive), Deft Form, Diedne Magic: pp. 73, 75-76
- Faerie Magic, Faerie-Raised Magic, Heartbeast, Hermetic Prestige: pp. 79, 85
- Leper Magus, Life Boost, Method Caster, Mythic Blood: pp. 90-91, 98-99
- Quiet Magic, Skilled Parens, Special Circumstances, The Enigma: pp. 78, 105, 108-109
- Bound Magic, Brutal Artist, Ceremonial Spontaneous Magic: pp. 120-122
- Clumsy Magic, Consumed Casting Tools, Cyclic Magic (negative): pp. 122-124
- Deficient Form, Deficient Technique, Deleterious Circumstances: p. 125
- Elemental Magic, and the Tremere template that has it: pp. 77-78, 42
- Environmental Magic Condition, Fettered Magic, Flawed Parma Magica: pp. 127, 130
- Hedge Wizard, Incompatible Arts, Inconstant Magic, Infamous Master: pp. 132, 134
- Poor Formulaic Magic, Short-Ranged Magic, Spontaneous Casting Tools: pp. 141, 144-145
- Susceptibility to Infernal Power, Weak Parens: pp. 146, 152
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    MAY_CAST,
    Falls,
    assert_refused_unchanged,
    new_saga,
    writer_on,
)
from creation_kit import (
    APPRENTICE,
    MAKING,
    checks_of,
    drop,
    edit,
    held,
    path_fixture,  # noqa: F401
    picked,
    place,
    send,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)
from rules_kit import CAST, FLAMMA, LOOK, MUNDANE, roll_made

from armarius.catalog import (
    CreationStage,
    EntryRef,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    ChooseHouse,
    RefundCreationXp,
    Result,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)
from armarius.port.entry_choices import Asking
from armarius.records import (
    AbilityXp,
    Art,
    ArtXp,
    Character,
    Chosen,
    CreationSpend,
    Grant,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    art_score,
    collect_modifiers,
    counted_art_xp,
    experience_left,
    held_reputations,
    points_held,
)
from armarius.store import SagaReader


def _choices(**chosen: str) -> tuple[Chosen, ...]:
    return tuple(
        Chosen(blank=blank.replace("_", " "), value=value)
        for blank, value in chosen.items()
    )


def _taken(id: str, **chosen: str) -> TakenEntry:
    return TakenEntry(id=id, choices=_choices(**chosen))


def _entry(id: str, **chosen: str) -> EntryRef:
    return EntryRef(id=id, choices=_choices(**chosen))


@pytest.mark.parametrize(
    ("entries", "claims", "expected_total", "cited"),
    [
        # FLAMMA has Creo 5, Ignem 10, Stamina 1 -> base score 16; die falls 4 -> 20.
        (
            (_taken("vf_poor_formulaic_magic"),),
            (),
            15,
            ("Poor Formulaic Magic", -5, 141),
        ),
        (
            (_taken("vf_cyclic_magic_positive", cycle="lunar"),),
            ("positive_magic_cycle",),
            23,
            ("Cyclic Magic (positive)", 3, 75),
        ),
        (
            (_taken("vf_cyclic_magic_negative", cycle="winter"),),
            ("negative_magic_cycle",),
            17,
            ("Cyclic Magic (negative)", -3, 124),
        ),
        (
            (_taken("vf_method_caster"),),
            ("exact_casting_method",),
            23,
            ("Method Caster", 3, 98),
        ),
        # Special Circumstances does not stack across two copies (DE p. 109).
        (
            (
                replace(
                    _taken("vf_special_circumstances", circumstances="storm"),
                    copy_id="a",
                ),
                replace(
                    _taken("vf_special_circumstances", circumstances="touching target"),
                    copy_id="b",
                ),
            ),
            ("special_circumstances",),
            23,
            ("Special Circumstances", 3, 109),
        ),
        # Halving applies to the whole total: (16 + 4) / 2 = 10.
        (
            (_taken("vf_short_ranged_magic"),),
            ("not_touching_the_target",),
            10,
            ("Short-Ranged Magic", -10, 144),
        ),
        (
            (_taken("vf_deleterious_circumstances", circumstances="wet"),),
            ("deleterious_circumstances",),
            10,
            ("Deleterious Circumstances", -10, 125),
        ),
        (
            (_taken("vf_environmental_magic_condition", condition="indoors"),),
            ("environmental_magic_condition",),
            10,
            ("Environmental Magic Condition", -10, 127),
        ),
        # Ratio rounds down on odd totals: (16 + 4 - 5) / 2 = 7, not 8.
        (
            (_taken("vf_short_ranged_magic"), _taken("vf_poor_formulaic_magic")),
            ("not_touching_the_target",),
            7,
            ("Short-Ranged Magic", -8, 144),
        ),
    ],
)
def test_poor_formulaic_magic_and_casting_modifiers_change_cast_spell(
    tmp_path: Path,
    entries: tuple[TakenEntry, ...],
    claims: tuple[str, ...],
    expected_total: int,
    cited: tuple[str, int, int],
) -> None:
    """Poor Formulaic Magic and Hermetic casting modifiers reach CastSpell."""
    caster = replace(FLAMMA, virtues_and_flaws=(*MAY_CAST, *entries))
    path = new_saga(tmp_path, caster)
    asked = replace(
        CAST, place=MUNDANE, within_focus=False, claimed_circumstances=claims
    )
    with writer_on(path, dice=Falls(4)) as writer:
        made, _ = roll_made(writer, asked)
    assert made.total == expected_total
    label, amount, page = cited
    assert any(
        line.label.startswith(label)
        and line.amount == amount
        and line.citation.page == page
        for line in made.lines
    )


def test_hermetic_reputations_creation_xp_and_ability_modifiers(
    tmp_path: Path, path: Path, writer: SingleWriter
) -> None:
    """Order Reputations, apprenticeship/spell-level Modifiers, Clan Ilfetu xp,
    Finesse penalties, Brutal Artist and Susceptibility to Infernal Power."""
    catalog = load_definitive_edition()

    def of(*entries: TakenEntry) -> RuleContext:
        who = replace(MAKING, type="magus", virtues_and_flaws=entries)
        return RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=catalog)

    # Order Reputations (DE pp. 85, 132, 134).
    for entry, bad, score, content, page in (
        (_taken("vf_hermetic_prestige"), False, 4, "Hermetic Prestige", 85),
        (_taken("vf_hedge_wizard"), True, 3, "Hedge Wizard", 132),
        (
            _taken("vf_infamous_master", reputation="diabolist"),
            True,
            3,
            "diabolist",
            134,
        ),
    ):
        (rep,) = held_reputations(of(entry))
        assert (
            rep.type,
            rep.bad,
            rep.line.amount,
            rep.content,
            rep.line.citation.page,
        ) == ("table_reputation_hermetic", bad, score, content, page)

    # Skilled Parens (+60/+30, p. 108) and Weak Parens (-60/-30, p. 152).
    app = catalog.get("stage_apprenticeship")
    spells = catalog.get("stage_starting_spells")
    assert isinstance(app, CreationStage) and isinstance(spells, CreationStage)
    assert experience_left(of(_taken("vf_skilled_parens")), app).total == 300
    assert experience_left(of(_taken("vf_skilled_parens")), spells).total == 150
    assert experience_left(of(_taken("vf_weak_parens")), app).total == 180
    assert experience_left(of(_taken("vf_weak_parens")), spells).total == 90

    # Clan Ilfetu 50 xp grant (p. 73); dropping after spending leaves spent xp
    # in place and marks the overspent budget ✘ (ADR 0052).
    clan = catalog.budget("vf_clan_ilfetu")
    assert isinstance(clan, CreationStage)
    assert experience_left(of(_taken("vf_clan_ilfetu")), clan).total == 50
    place(
        writer,
        path,
        type="magus",
        house="house_bjornaer",
        virtues_and_flaws=(),
        abilities=(),
        creation_ledger=(),
    )
    assert isinstance(
        send(writer, path, TakeVirtueOrFlaw, entry=_entry("vf_clan_ilfetu")), Applied
    )
    assert isinstance(
        send(
            writer,
            path,
            SpendCreationXp,
            budget="vf_clan_ilfetu",
            target="ab_magic_lore",
            amount=50,
        ),
        Applied,
    )
    assert isinstance(drop(writer, path, "vf_clan_ilfetu"), Applied)
    after_drop, _ = held(path)
    assert [(a.id, a.xp) for a in after_drop.abilities] == [("ab_magic_lore", 50)]
    assert any(
        c.mark == "✘" and "50 experience points too many" in c.words
        for c in checks_of(writer, path)
    )

    # Clumsy Magic and Inconstant Magic subtract 3 from Finesse (pp. 122, 134).
    for flaw_id, page in (("vf_clumsy_magic", 122), ("vf_inconstant_magic", 134)):
        lines, _ = collect_modifiers(of(_taken(flaw_id)), "ability", "ab_finesse")
        assert [(line.amount, line.citation.page) for line in lines] == [(-3, page)]

    # Susceptibility to Infernal Power (-1 all rolls when ill, p. 146).
    for flaw_id, claim, amount, page in (
        ("vf_susceptibility_to_infernal_power", "ill_from_infernal_aura", -1, 146),
    ):
        bearer = replace(
            FLAMMA,
            abilities=(AbilityXp(id="ab_charm", xp=5),),
            virtues_and_flaws=(_taken(flaw_id),),
        )
        folder = tmp_path / flaw_id
        folder.mkdir()
        roll_path = new_saga(folder, bearer)
        base_ask = replace(
            LOOK, ability_id="ab_charm", characteristic="communication", place=MUNDANE
        )
        claimed_ask = replace(base_ask, claimed_circumstances=(claim,))
        with writer_on(roll_path, dice=Falls(5, 5)) as roller:
            plain_roll, _ = roll_made(roller, base_ask)
            penalized_roll, _ = roll_made(roller, claimed_ask)
        assert penalized_roll.total == plain_roll.total + amount
        assert any(
            line.amount == amount and line.citation.page == page
            for line in penalized_roll.lines
        )


def test_hermetic_blanks_and_copy_limits_save_and_survive_reload(
    path: Path, writer: SingleWriter
) -> None:
    """Art/Form/Technique blanks (including four-blank Incompatible Arts) save
    through TakeVirtueOrFlaw, enforce copy limits and survive reload."""

    def taking(ref: EntryRef) -> Callable[[], Result]:
        return lambda: send(writer, path, TakeVirtueOrFlaw, entry=ref)

    edit(writer, path, type="magus", virtues_and_flaws=())

    # Incompatible Arts: four blanks, repeatable for different combinations,
    # allowing the same Technique across the two pairs, refusing swapped
    # duplicate pairs and identical pairs in one copy (DE p. 134).
    pair_one = _entry(
        "vf_incompatible_arts",
        first_technique="intellego",
        first_form="herbam",
        second_technique="intellego",
        second_form="animal",
    )
    pair_swapped = _entry(
        "vf_incompatible_arts",
        first_technique="intellego",
        first_form="animal",
        second_technique="intellego",
        second_form="herbam",
    )
    pair_same = _entry(
        "vf_incompatible_arts",
        first_technique="creo",
        first_form="ignem",
        second_technique="creo",
        second_form="ignem",
    )
    pair_two = _entry(
        "vf_incompatible_arts",
        first_technique="creo",
        first_form="ignem",
        second_technique="perdo",
        second_form="aquam",
    )
    assert isinstance(taking(pair_one)(), Applied)
    assert isinstance(taking(pair_two)(), Applied)
    assert_refused_unchanged(writer, path, taking(pair_one), match="only once for each")
    assert_refused_unchanged(
        writer, path, taking(pair_swapped), match="only once for each"
    )
    assert_refused_unchanged(
        writer, path, taking(pair_same), match="choices must differ"
    )

    # Deficient Form saves its Form choice with no effect yet (p. 125).
    assert isinstance(taking(_entry("vf_deficient_form", form="ignem"))(), Applied)

    # Affinity with Art: most_copies 2, most_alike 1 (p. 69).
    aff_ig = _entry("vf_affinity_with_art", art="ignem")
    aff_cr = _entry("vf_affinity_with_art", art="creo")
    aff_te = _entry("vf_affinity_with_art", art="terram")
    assert isinstance(taking(aff_ig)(), Applied)
    assert_refused_unchanged(writer, path, taking(aff_ig), match="only once for each")
    assert isinstance(taking(aff_cr)(), Applied)
    assert_refused_unchanged(writer, path, taking(aff_te), match="only 2 times")

    # Quiet Magic: most_copies 2, most_alike 2 (p. 105).
    quiet = _entry("vf_quiet_magic")
    assert isinstance(taking(quiet)(), Applied)
    assert isinstance(taking(quiet)(), Applied)
    assert_refused_unchanged(writer, path, taking(quiet), match="only 2 times")

    # Flawed Parma Magica: repeatable for different Forms, once each (p. 130).
    flawed_ig = _entry("vf_flawed_parma_magica", form="ignem")
    flawed_aq = _entry("vf_flawed_parma_magica", form="aquam")
    assert isinstance(taking(flawed_ig)(), Applied)
    assert isinstance(taking(flawed_aq)(), Applied)
    assert_refused_unchanged(writer, path, taking(flawed_ig), match="only once for")

    # Performance Magic: General/Martial Abilities only, never Languages, once per Ability (p. 101).
    perf_music = _entry("vf_performance_magic", ability="ab_music")
    perf_arcane = _entry("vf_performance_magic", ability="ab_magic_theory")
    perf_lang = EntryRef(
        id="vf_performance_magic",
        choices=(Chosen(blank="ability", value="ab_living_language", detail="French"),),
    )
    assert isinstance(taking(perf_music)(), Applied)
    assert_refused_unchanged(writer, path, taking(perf_music), match="only once for")
    assert_refused_unchanged(
        writer, path, taking(perf_arcane), match="General or Martial"
    )
    assert_refused_unchanged(writer, path, taking(perf_lang), match="Language")

    # Corrupted Arts records affected Arts in its words blank, once only (p. 123).
    corrupted = _entry("vf_corrupted_arts", arts="Ignem, Perdo")
    assert isinstance(taking(corrupted)(), Applied)
    assert_refused_unchanged(writer, path, taking(corrupted), match="only once")

    # Mastered Spells: repeatable with no blank (p. 96).
    mastered = _entry("vf_mastered_spells")
    assert isinstance(taking(mastered)(), Applied)
    assert isinstance(taking(mastered)(), Applied)

    with SagaReader.open(path) as saga:
        reloaded = saga.get(Character, "ch").record
    incomp = [e for e in reloaded.virtues_and_flaws if e.id == "vf_incompatible_arts"]
    assert {(c.blank, c.value) for c in incomp[0].choices} == {
        ("first technique", "intellego"),
        ("first form", "herbam"),
        ("second technique", "intellego"),
        ("second form", "animal"),
    }
    deficient = [e for e in reloaded.virtues_and_flaws if e.id == "vf_deficient_form"]
    assert [(c.blank, c.value) for c in deficient[0].choices] == [("form", "ignem")]
    corrupted_saved = [
        e for e in reloaded.virtues_and_flaws if e.id == "vf_corrupted_arts"
    ]
    assert [(c.blank, c.value) for c in corrupted_saved[0].choices] == [
        ("arts", "Ignem, Perdo")
    ]


@pytest.mark.parametrize(
    ("page", "amiss", "well"),
    [
        # House prerequisites (wrong House is saved and marked ✘, ADR 0052).
        (
            121,
            ("house_flambeau", (_entry("vf_brutal_artist"),)),
            ("house_jerbiton", (_entry("vf_brutal_artist"),)),
        ),
        (
            123,
            ("house_flambeau", (_entry("vf_consumed_casting_tools"),)),
            ("house_verditius", (_entry("vf_consumed_casting_tools"),)),
        ),
        (
            145,
            ("house_flambeau", (_entry("vf_spontaneous_casting_tools"),)),
            ("house_verditius", (_entry("vf_spontaneous_casting_tools"),)),
        ),
        (
            73,
            ("house_flambeau", (_entry("vf_clan_ilfetu"),)),
            ("house_bjornaer", (_entry("vf_clan_ilfetu"),)),
        ),
        (
            90,
            ("house_tytalus", (_entry("vf_leper_magus"),)),
            ("house_tytalus", (_entry("vf_leprosy"), _entry("vf_leper_magus"))),
        ),
        (
            90,
            ("house_flambeau", (_entry("vf_leprosy"), _entry("vf_leper_magus"))),
            ("house_tytalus", (_entry("vf_leprosy"), _entry("vf_leper_magus"))),
        ),
        # Exclusion pairs.
        (
            120,
            (
                "house_flambeau",
                (_entry("vf_bound_magic"), _entry("vf_harnessed_magic")),
            ),
            ("house_flambeau", (_entry("vf_bound_magic"),)),
        ),
        (
            130,
            (
                "house_flambeau",
                (_entry("vf_fettered_magic"), _entry("vf_tethered_magic")),
            ),
            ("house_flambeau", (_entry("vf_fettered_magic"),)),
        ),
        (
            122,
            (
                "house_flambeau",
                (
                    _entry("vf_ceremonial_spontaneous_magic"),
                    _entry("vf_difficult_spontaneous_magic"),
                ),
            ),
            ("house_flambeau", (_entry("vf_ceremonial_spontaneous_magic"),)),
        ),
        (
            122,
            (
                "house_flambeau",
                (
                    _entry("vf_ceremonial_spontaneous_magic"),
                    _entry("vf_weak_spontaneous_magic"),
                ),
            ),
            ("house_flambeau", (_entry("vf_weak_spontaneous_magic"),)),
        ),
        (
            134,
            (
                "house_flambeau",
                (
                    _entry(
                        "vf_incompatible_arts",
                        first_technique="creo",
                        first_form="ignem",
                        second_technique="perdo",
                        second_form="aquam",
                    ),
                    _entry("vf_deficient_form", form="ignem"),
                ),
            ),
            ("house_flambeau", (_entry("vf_deficient_form", form="ignem"),)),
        ),
        (
            134,
            (
                "house_flambeau",
                (
                    _entry(
                        "vf_incompatible_arts",
                        first_technique="creo",
                        first_form="ignem",
                        second_technique="perdo",
                        second_form="aquam",
                    ),
                    _entry("vf_deficient_technique", technique="creo"),
                ),
            ),
            ("house_flambeau", (_entry("vf_deficient_technique", technique="creo"),)),
        ),
        (
            82,
            (
                "house_flambeau",
                (
                    _entry("vf_the_gift"),
                    _entry("vf_gentle_gift"),
                    _entry("vf_blatant_gift"),
                ),
            ),
            ("house_flambeau", (_entry("vf_the_gift"), _entry("vf_gentle_gift"))),
        ),
    ],
)
def test_hermetic_house_prerequisites_and_exclusions_mark_without_refusing(
    path: Path,
    writer: SingleWriter,
    page: int,
    amiss: tuple[str, tuple[EntryRef, ...]],
    well: tuple[str, tuple[EntryRef, ...]],
) -> None:
    """Wrong House and barred pairs are saved and marked ✘ with their page."""
    for (house, entries), marked in ((amiss, True), (well, False)):
        place(writer, path, type="magus", house=house, virtues_and_flaws=())
        for ref in entries:
            assert isinstance(send(writer, path, TakeVirtueOrFlaw, entry=ref), Applied)
        checks = checks_of(writer, path)
        assert (page in {c.citation.page for c in checks if c.mark == "✘"}) is marked


@pytest.mark.parametrize(
    ("giver", "page", "gift_ids", "picks", "points"),
    [
        # Fixed gifts: Leper Magus -> Life Boost (p. 90), Faerie-Raised Magic -> Spell Improvisation (p. 79).
        (_entry("vf_leper_magus"), 90, ("vf_life_boost",), (), (3, 0)),
        (_entry("vf_faerie_raised_magic"), 79, ("vf_spell_improvisation",), (), (3, 0)),
        # Open slots: Diedne Magic -> Major Story Flaw (p. 76), Mythic Blood -> Minor Focus + Minor Personality Flaw (p. 99).
        (
            _entry("vf_diedne_magic"),
            76,
            ("vf_dark_secret",),
            picked(("story_flaw", "vf_dark_secret", "")),
            (3, 0),
        ),
        (
            _entry("vf_mythic_blood"),
            99,
            ("vf_minor_magical_focus", "vf_minor_proud"),
            (
                Pick(
                    choice="minor_focus",
                    entry=_entry("vf_minor_magical_focus", focus="fire"),
                ),
                Pick(choice="personality_flaw", entry=_entry("vf_minor_proud")),
            ),
            (3, 0),
        ),
    ],
)
def test_hermetic_gifts_grant_and_drop_cleanly(
    path: Path,
    writer: SingleWriter,
    giver: EntryRef,
    page: int,
    gift_ids: tuple[str, ...],
    picks: tuple[Pick, ...],
    points: tuple[int, int],
) -> None:
    """Fixed gifts and open-slot gifts cost 0 points and drop with their giver."""
    edit(writer, path, type="magus", virtues_and_flaws=(), abilities=())
    taken = send(writer, path, TakeVirtueOrFlaw, entry=giver, picks=picks)
    assert isinstance(taken, Applied)
    now, _ = held(path)
    for gift_id in gift_ids:
        (given,) = (e for e in now.virtues_and_flaws if e.id == gift_id)
        assert given.grant and (given.grant.by, given.grant.page) == (giver.id, page)
    context = RuleContext(
        saga=INFO, character=now, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert (points_held(context, "virtue"), points_held(context, "flaw")) == points
    if giver.id == "vf_mythic_blood":
        mythic = context.catalog.get("vf_mythic_blood")
        assert isinstance(mythic, VirtueOrFlaw)
        focus_slot = mythic.grants.slots[0]
        asking = Asking(context, {})
        asking.gifts((focus_slot,))
        assert asking.questions[0].listing is not None
        assert {e.key for e in asking.questions[0].listing.entries} == {
            "vf_minor_magical_focus"
        }
        assert isinstance(drop(writer, path, giver.id), Applied)
        wrong_focus = (
            Pick(choice="minor_focus", entry=_entry("vf_life_boost")),
            Pick(choice="personality_flaw", entry=_entry("vf_minor_proud")),
        )
        assert isinstance(
            send(writer, path, TakeVirtueOrFlaw, entry=giver, picks=wrong_focus),
            Applied,
        )
        assert any(
            c.mark == "✘" and "Minor Magical Focus: Life Boost isn't one." in c.words
            for c in checks_of(writer, path)
        )
    assert isinstance(drop(writer, path, giver.id), Applied)
    assert held(path)[0].virtues_and_flaws == ()


def test_house_virtues_grant_their_ability_once_and_drop_cleanly(
    path: Path, writer: SingleWriter
) -> None:
    """Faerie Magic (p. 79), Heartbeast (p. 85) and The Enigma (p. 78) grant
    score 1 (5 xp) once whether taken via House or standalone."""
    for house, virtue_id, ability_id in (
        ("house_merinita", "vf_faerie_magic", "ab_faerie_magic"),
        ("house_bjornaer", "vf_heartbeast", "ab_heartbeast"),
        ("house_criamon", "vf_the_enigma", "ab_enigmatic_wisdom"),
    ):
        place(
            writer, path, type="magus", house=None, virtues_and_flaws=(), abilities=()
        )
        assert isinstance(send(writer, path, ChooseHouse, house=house), Applied)
        after_house, _ = held(path)
        assert [(a.id, a.xp) for a in after_house.abilities] == [(ability_id, 5)]
        assert any(e.id == virtue_id for e in after_house.virtues_and_flaws)
        assert isinstance(send(writer, path, ChooseHouse, house=None), Applied)
        assert held(path)[0].abilities == ()
        assert isinstance(
            send(writer, path, TakeVirtueOrFlaw, entry=_entry(virtue_id)), Applied
        )
        assert [(a.id, a.xp) for a in held(path)[0].abilities] == [(ability_id, 5)]
        assert isinstance(drop(writer, path, virtue_id), Applied)
        assert held(path)[0].abilities == ()


def test_affinity_with_art_increases_creation_art_xp_rounded_up_once(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 69: creation xp spent on the chosen Art counts for 1.5x rounded up
    from the total spent, nothing extra is saved, and refund/drop reverses it."""
    catalog = load_definitive_edition()
    edit(writer, path, type="magus", virtues_and_flaws=(), arts=(), creation_ledger=())
    ref = _entry("vf_affinity_with_art", art="ignem")
    assert isinstance(send(writer, path, TakeVirtueOrFlaw, entry=ref), Applied)

    # Two spends of 1 xp -> total 2 xp * 1.5 = 3 xp (rounded up once, not 2+2=4).
    for _ in range(2):
        spent: dict[str, Any] = {
            "budget": APPRENTICE,
            "target": "ignem",
            "amount": 1,
        }
        assert isinstance(send(writer, path, SpendCreationXp, **spent), Applied)
    # Spend 1 more xp -> total 3 xp * 1.5 = 4.5 -> 5 xp (rounded up, not floor 4).
    assert isinstance(
        send(
            writer,
            path,
            SpendCreationXp,
            budget=APPRENTICE,
            target="ignem",
            amount=1,
        ),
        Applied,
    )
    assert isinstance(
        send(
            writer,
            path,
            SpendCreationXp,
            budget=APPRENTICE,
            target="creo",
            amount=3,
        ),
        Applied,
    )

    def art_state(art: Art) -> tuple[int, int, int]:
        now, _ = held(path)
        saved = next((a.xp for a in now.arts if a.art == art), 0)
        ctx = RuleContext(saga=INFO, character=now, place=NO_AURA, catalog=catalog)
        return saved, counted_art_xp(ctx, art), art_score(ctx, art)

    assert art_state("ignem") == (3, 5, 2)
    assert art_state("creo") == (3, 3, 2)

    # Refund the 1 xp line -> total 2 xp -> counts as 3 xp.
    assert isinstance(send(writer, path, RefundCreationXp, line=2), Applied)
    assert art_state("ignem") == (2, 3, 2)

    # Drop Affinity with Ignem -> 2 xp counts as 2 xp (score 1).
    assert isinstance(drop(writer, path, "vf_affinity_with_art", "ignem"), Applied)
    assert art_state("ignem") == (2, 2, 1)


ELEMENTAL = _taken("vf_elemental_magic")


@pytest.mark.parametrize(
    ("entries", "assigned", "counts"),
    [
        # The book's own numbers (DE pp. 77-78): 15 more for Ignem, 21 for each other.
        ((ELEMENTAL,), (10, 10, 21, 10), (31, 31, 36, 31)),
        # Affinity adds half of what was assigned, and of nothing shared (p. 69).
        (
            (ELEMENTAL, _taken("vf_affinity_with_art", art="ignem")),
            (10, 10, 21, 10),
            (31, 31, 47, 31),
        ),
        (
            (_taken("vf_affinity_with_art", art="aquam"), ELEMENTAL),
            (10, 10, 21, 10),
            (36, 31, 36, 31),
        ),
        # The Tremere template's Forms, at 8, 9, 9 and 9 (p. 42).
        ((ELEMENTAL,), (6, 21, 21, 21), (39, 46, 46, 46)),
        ((ELEMENTAL,), (0, 0, 1, 0), (1, 1, 1, 1)),
        ((), (10, 10, 21, 10), (10, 10, 21, 10)),
        # Gained In Play, it adds nothing to what they were made with.
        (
            (
                replace(
                    ELEMENTAL,
                    grant=Grant(gained="In Play", reason="a story", book="DE", page=77),
                ),
            ),
            (10, 10, 21, 10),
            (10, 10, 21, 10),
        ),
    ],
)
def test_elemental_magic_shares_half_of_what_each_form_was_assigned(
    entries: tuple[TakenEntry, ...], assigned: tuple[int, ...], counts: tuple[int, ...]
) -> None:
    forms: tuple[Art, ...] = ("aquam", "auram", "ignem", "terram")
    paid: dict[Art, int] = {**dict(zip(forms, assigned, strict=True)), "creo": 15}
    who = replace(
        MAKING,
        type="magus",
        virtues_and_flaws=entries,
        # 4 of the Art's points came later, and count for themselves alone.
        arts=tuple(ArtXp(art=art, xp=xp + 4) for art, xp in paid.items()),
        creation_ledger=tuple(
            CreationSpend(budget=APPRENTICE, buys="arts", target=art, amount=xp)
            for art, xp in paid.items()
            if xp
        ),
    )
    context = RuleContext(
        saga=INFO, character=who, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert tuple(counted_art_xp(context, art) - 4 for art in forms) == counts
    assert counted_art_xp(context, "creo") == 19
    assert counted_art_xp(context, "herbam") == 0
