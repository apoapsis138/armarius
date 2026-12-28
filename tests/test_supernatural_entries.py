"""What the Supernatural Virtues and Flaws give, and who may hold them.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Blood of the Nephilim: p. 72
- Demonic Blood, Demonic Might and Demonic Powers: pp. 75-76
- Faerie Blood, Folk Magic and Magical Blood: pp. 79, 81-82 and 93
- Maker of Textured Vessels and Maker of Water Vessels: pp. 94-95
- Sense Holiness and Unholiness: pp. 107 and 170
- Strong Angelic Heritage and Strong Faerie Blood: pp. 109 and 110
- Bound to (Role), Cursed Guile and False Power: pp. 121, 124 and 128-129
- Flawed Powers, Manifest Sin and Monstrous Blood: pp. 130, 136 and 138
- Warped by Magic: p. 151
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
    new_saga,
    value_of,
    writer_on,
)
from creation_kit import (
    MAKING,
    checks_of,
    drop,
    edit,
    held,
    path_fixture,  # noqa: F401
    picked,
    send,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)
from rules_kit import FLAMMA, LOOK, MUNDANE, cited_line, roll_made

from armarius.catalog import (
    Ability,
    CreationStage,
    EntryRef,
    HoldsShare,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    BotchDice,
    ChooseHouse,
    Result,
    SingleWriter,
    TakeVirtueOrFlaw,
)
from armarius.port.houses import EditHouseForm
from armarius.records import CHARACTERISTICS, CharacterType, Chosen, TakenEntry
from armarius.rules import (
    NO_AURA,
    Breakdown,
    Pick,
    RuleContext,
    ability_access,
    ability_total,
    characteristic_total,
    check_raised_scores,
    collect_modifiers,
    held_reputations,
    points_held,
    size_total,
)
from armarius.rules.modifiers import standing
from armarius.seats import DESKTOP
from armarius.store import SagaReader


@pytest.mark.parametrize(("ability", "cursed"), [("ab_guile", 1), ("ab_charm", 0)])
def test_cursed_guile_throws_three_more_botch_dice_with_guile_alone(
    tmp_path: Path, ability: str, cursed: int
) -> None:
    """DE p. 124: "three extra botch dice when using Guile"."""
    guile = TakenEntry(id="vf_cursed_guile")
    path = new_saga(tmp_path, replace(FLAMMA, virtues_and_flaws=(guile,)))
    asked = replace(LOOK, ability_id=ability, place=MUNDANE)
    # No experience of the Ability adds 3 to the one.
    dice = Falls(0, *[5] * (4 + 3 * cursed))
    with writer_on(path, dice=dice) as writer:
        with SagaReader.open(path) as saga:
            base = writer.base_botch_dice(asked, saga)
        made, _ = roll_made(writer, asked)
    assert isinstance(base, BotchDice)
    line = cited_line("vf_cursed_guile", "Cursed Guile", 3, 124)
    assert base.lines[2:] == (line,) * cursed
    assert len(made.die.botch_faces) == 4 + 3 * cursed


def _taken(id: str, **chosen: str) -> TakenEntry:
    answers = (Chosen(blank=blank, value=value) for blank, value in chosen.items())
    return TakenEntry(id=id, choices=tuple(answers))


@pytest.mark.parametrize(
    ("giver", "page", "gift", "picks", "points"),
    [
        (_taken("vf_bound_to_role", role="Watchman"), 121, "vf_unaging", (), (0, 1)),
        (
            _taken("vf_strong_faerie_blood", heritage="satyr_blood"),
            110,
            "vf_second_sight",
            (),
            (3, 0),
        ),
        # The Flaw it gives "is not balanced by a Virtue".
        (
            _taken("vf_warped_by_magic"),
            151,
            "vf_evil_eye",
            picked(("warping_flaw", "vf_evil_eye", "")),
            (0, 1),
        ),
    ],
)
def test_what_one_gives_is_held_for_nothing_until_it_is_dropped(
    path: Path,
    writer: SingleWriter,
    giver: TakenEntry,
    page: int,
    gift: str,
    picks: tuple[Pick, ...],
    points: tuple[int, int],
) -> None:
    edit(writer, path, type="grog", virtues_and_flaws=())
    entry = EntryRef(id=giver.id, choices=giver.choices)
    taken = send(writer, path, TakeVirtueOrFlaw, entry=entry, picks=picks)
    assert isinstance(taken, Applied)
    now, _ = held(path)
    (given,) = (e for e in now.virtues_and_flaws if e.id == gift)
    assert given.grant and (given.grant.by, given.grant.page) == (giver.id, page)
    context = RuleContext(
        saga=INFO, character=now, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert (points_held(context, "virtue"), points_held(context, "flaw")) == points
    assert isinstance(drop(writer, path, giver.id, value_of(giver)), Applied)
    assert held(path)[0].virtues_and_flaws == ()


@pytest.mark.parametrize("blood", ["vf_faerie_blood", "vf_strong_faerie_blood"])
@pytest.mark.parametrize(
    ("heritage", "claimed", "saved", "added"),
    [
        ("sidhe_blood", (), 2, {"presence": 1}),
        # "add +1 to your Presence, but not to more than +3"
        ("sidhe_blood", (), 3, {}),
        ("dwarf_blood", (), 0, {"ab_craft": 1}),
        ("goblin_blood", ("stealth",), 0, dict.fromkeys(CHARACTERISTICS, 1)),
        ("undine_blood", ("underwater",), 0, dict.fromkeys(CHARACTERISTICS, 2)),
        (
            "satyr_blood",
            ("dealing_with_someone_sexually_compatible",),
            0,
            {"presence": 1, "communication": 1},
        ),
        ("spinnen_blood", (), 0, {}),
    ],
)
def test_a_fay_heritage_adds_what_that_blood_gives_and_no_other(
    blood: str,
    heritage: str,
    claimed: tuple[str, ...],
    saved: int,
    added: dict[str, int],
) -> None:
    """DE pp. 79 and 110: the types of Faerie Blood."""
    bearer = replace(
        MAKING, presence=saved, virtues_and_flaws=(_taken(blood, heritage=heritage),)
    )
    context = RuleContext(
        saga=INFO, character=bearer, place=NO_AURA, catalog=load_definitive_edition()
    )

    def lines(context: RuleContext) -> dict[str, int]:
        found = {
            name: collect_modifiers(context, "characteristic", name)[0]
            for name in CHARACTERISTICS
        }
        craft, _ = collect_modifiers(context, "ability", "ab_craft", detail="Potter")
        return {
            name: line.amount
            for name, those in {**found, "ab_craft": craft}.items()
            for line in those
        }

    assert lines(replace(context, claimed_circumstances=frozenset(claimed))) == added
    assert lines(context) == ({} if claimed else added)
    # They may be of that blood though it adds nothing.
    assert check_raised_scores(context) == ()


def test_the_blood_of_the_nephilim_makes_them_larger_and_opens_dominion_lore() -> None:
    """DE p. 72: Size +1, and Dominion Lore at Character Creation."""
    catalog = load_definitive_edition()
    lore, later = catalog.get("ab_dominion_lore"), catalog.get("stage_later_life")
    assert isinstance(lore, Ability) and isinstance(later, CreationStage)

    def known(*held: TakenEntry) -> tuple[Breakdown, bool]:
        character = replace(MAKING, virtues_and_flaws=held)
        context = RuleContext(
            saga=INFO, character=character, place=NO_AURA, catalog=catalog
        )
        return size_total(context), ability_access(context, lore, later).allowed

    (plain, before), (larger, after) = (
        known(),
        known(_taken("vf_blood_of_the_nephilim")),
    )
    added = [line for line in larger.lines if line not in plain.lines]
    line = cited_line("vf_blood_of_the_nephilim", "Blood of the Nephilim", 1, 72)
    assert (added, before, after) == ([line], False, True)


MIGHT, POWERS, BLOOD = (
    _taken(f"vf_demonic_{of}") for of in ("might", "powers", "blood")
)
ANGELIC = _taken("vf_strong_angelic_heritage")
MENTORED = _taken("vf_mentored_by_demons")
NEPHILIM, GREEDY = _taken("vf_blood_of_the_nephilim"), _taken("vf_minor_greedy")
FLAWED, UNAGING = _taken("vf_flawed_powers"), _taken("vf_unaging")
FIREPROOF = _taken("vf_greater_immunity", hazard="Fire")
FIRST = _taken("vf_major_false_power", virtue="Hex")
SECOND = _taken("vf_minor_false_power", virtue="Dowsing")
WATCHMAN = _taken("vf_bound_to_role", role="Watchman")
FAY = _taken("vf_strong_faerie_blood", heritage="satyr_blood")
FAINTER = _taken("vf_faerie_blood", heritage="satyr_blood")
HEALER = _taken("vf_folk_magic", magic="healing", realm="divine")
SEER, FAERIE_SEER = (
    _taken("vf_folk_magic", magic="divination", realm=realm)
    for realm in ("infernal", "faerie")
)
DEVILS_HEALER = _taken("vf_folk_magic", magic="healing", realm="infernal")
ANGELS_EYE, DEVILS_EYE = (
    _taken("vf_folk_magic", magic="evil_eye", realm=realm)
    for realm in ("divine", "infernal")
)


@pytest.mark.parametrize(
    ("page", "amiss", "well"),
    [
        (72, ("companion", NEPHILIM), ("companion", NEPHILIM, GREEDY)),
        (76, ("companion", MIGHT), ("companion", MIGHT, BLOOD)),
        (76, ("companion", POWERS), ("companion", POWERS, BLOOD)),
        (109, ("companion", ANGELIC), ("companion", ANGELIC, NEPHILIM)),
        # "at least one Major Supernatural Virtue", and Unaging is a Minor one.
        (130, ("companion", FLAWED, UNAGING), ("companion", FLAWED, FIREPROOF)),
        (128, ("companion", SECOND), ("companion", SECOND, FIRST)),
        # Only for grogs (DE p. 121), which the check for their type says.
        (63, ("companion", WATCHMAN), ("grog", WATCHMAN)),
        (75, ("companion", BLOOD, UNAGING), ("companion", BLOOD)),
        (110, ("companion", FAY, FAINTER), ("companion", FAY)),
        (81, ("companion", HEALER, SEER), ("companion", HEALER, FAERIE_SEER)),
        (81, ("companion", DEVILS_HEALER), ("companion", HEALER)),
        (81, ("companion", ANGELS_EYE), ("companion", DEVILS_EYE)),
        # A copy is of the realm chosen for it, and Magic if none is.
        (75, ("companion", BLOOD, FIREPROOF), ("companion", BLOOD, DEVILS_EYE)),
        (75, ("companion", BLOOD, FAERIE_SEER), ("companion", BLOOD, SEER)),
        (
            109,
            ("companion", ANGELIC, NEPHILIM, FIREPROOF),
            ("companion", ANGELIC, NEPHILIM, HEALER),
        ),
        # One that is Tainted and General is no supernatural power.
        (
            109,
            ("companion", ANGELIC, NEPHILIM, SEER),
            ("companion", ANGELIC, NEPHILIM, MENTORED),
        ),
        # "no more than half", of all their Virtues.
        (76, ("companion", BLOOD, MIGHT, MIGHT), ("companion", BLOOD, MIGHT)),
        (76, ("companion", BLOOD, POWERS, POWERS), ("companion", BLOOD, POWERS)),
    ],
)
def test_one_is_marked_with_its_page_while_what_it_asks_is_not_so(
    path: Path,
    writer: SingleWriter,
    page: int,
    amiss: tuple[CharacterType, *tuple[TakenEntry, ...]],
    well: tuple[CharacterType, *tuple[TakenEntry, ...]],
) -> None:
    """What each needs, and what it can't be held with."""
    for (kind, *taken), marked in ((amiss, True), (well, False)):
        edit(writer, path, type=kind, virtues_and_flaws=())
        for each in taken:
            entry = EntryRef(id=each.id, choices=each.choices)
            asked = send(writer, path, TakeVirtueOrFlaw, entry=entry)
            assert isinstance(asked, Applied)
        checks = checks_of(writer, path)
        assert (page in {c.citation.page for c in checks if c.mark == "✘"}) is marked


def test_a_share_of_what_the_catalog_lacks_is_not_known() -> None:
    gone = TakenEntry(id="pack:vf_power")
    who = replace(MAKING, virtues_and_flaws=(gone, gone))
    context = RuleContext(
        saga=INFO, character=who, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert standing(HoldsShare(entry=gone.id, share=2), context) == "unknown"


def test_one_is_taken_as_often_and_of_the_realm_the_book_says(
    path: Path, writer: SingleWriter, tmp_path: Path
) -> None:
    """DE pp. 94-95: the leather version is "a separate version of this Virtue".
    DE pp. 93 and 138: "exposure to the Magic realm". DE p. 170: the Ability is
    "granted by the Divine realm", though a House's gift may be saved as Magic."""

    def taking(entry: TakenEntry, **asked: str) -> Callable[[], Result]:
        ref = EntryRef(id=entry.id, choices=entry.choices)
        return lambda: send(writer, path, TakeVirtueOrFlaw, entry=ref, **asked)

    def refused(command: Callable[[], Result], words: str) -> None:
        assert_refused_unchanged(writer, path, command, match=words)

    edit(writer, path, virtues_and_flaws=())
    for vessels in ("vf_maker_of_textured_vessels", "vf_maker_of_water_vessels"):
        pottery = taking(_taken(vessels, material="pottery"))
        assert isinstance(pottery(), Applied)
        assert isinstance(taking(_taken(vessels, material="leather"))(), Applied)
        refused(pottery, "only once for each choice")
    for blood in ("vf_magical_blood", "vf_monstrous_blood"):
        human = _taken(blood, being="magic_human", characteristic="stamina")
        refused(taking(human, realm="infernal"), "always of the Magic realm")
        assert isinstance(taking(human)(), Applied)
    holiness = _taken("vf_sense_holiness_and_unholiness")
    refused(taking(holiness, realm="magic"), "always of the Divine realm")
    assert isinstance(taking(holiness)(), Applied)
    assert held(path)[0].virtues_and_flaws[-1].realm == "divine"
    edit(writer, path, type="magus", virtues_and_flaws=())
    gift = picked(("virtue", "vf_sense_holiness_and_unholiness", ""))
    asked = send(writer, path, ChooseHouse, house="house_jerbiton", picks=gift)
    assert isinstance(asked, Applied)
    now, _ = held(path)
    given = tuple(replace(each, realm="magic") for each in now.virtues_and_flaws)
    (tmp_path / "older").mkdir()
    older = new_saga(tmp_path / "older", replace(now, virtues_and_flaws=given))
    catalog = load_definitive_edition()
    with writer_on(older, catalog=catalog) as again, SagaReader.open(older) as reader:
        form = EditHouseForm(character_id=now.id).request(reader, DESKTOP, catalog)
        assert form is not None and not form.asks({}).problem
        assert isinstance(again.submit(form.build({})).result(10), Applied)
    assert held(older)[0].virtues_and_flaws == given


@pytest.mark.parametrize(
    ("ability", "detail", "corrupted"),
    [
        ("ab_guile", "", True),
        ("ab_craft", "Potter", True),
        ("ab_craft", "Smith", False),
        ("ab_charm", "", False),
    ],
)
def test_each_corrupted_ability_is_better_for_sin_and_worse_for_good(
    ability: str, detail: str, corrupted: bool
) -> None:
    """DE p. 123: "a +3 bonus to the roll", "a –3 penalty", and "you can choose
    to have it affect multiple Abilities"."""
    choices = (
        Chosen(blank="abilities", value="ab_guile"),
        Chosen(blank="abilities", value="ab_craft", detail="Potter"),
    )
    taken = TakenEntry(id="vf_corrupted_abilities", choices=choices)
    catalog = load_definitive_edition()
    catalog.check_choices(taken)
    context = RuleContext(saga=INFO, character=MAKING, place=NO_AURA, catalog=catalog)

    def added(*claims: str, held: TakenEntry = taken) -> list[int]:
        claimed = replace(
            context,
            character=replace(MAKING, virtues_and_flaws=(held,)),
            claimed_circumstances=frozenset(claims),
        )
        found, _ = collect_modifiers(claimed, "ability", ability, detail=detail)
        return [line.amount for line in found]

    sin = "selfish_or_sinful_action"
    assert added() == []
    assert added(sin) == [3] * corrupted
    assert added("neutral_or_selfless_action") == [-3] * corrupted

    # Free words name no Ability, and an older copy's `detail` is read by name.
    words = (Chosen(blank="abilities", value="Guile and Craft"),)
    assert added(sin, held=replace(taken, choices=words)) == []
    older = replace(taken, choices=(), detail="Guile")
    assert added(sin, held=older) == [3] * (ability == "ab_guile")


@pytest.mark.parametrize(
    ("id", "claim", "picked", "added", "bad"),
    [
        ("vf_magical_blood", "their_animal_feature_helps", 2, 2, False),
        ("vf_monstrous_blood", "their_animal_feature_hinders", None, -3, True),
    ],
)
def test_magic_blood_gives_an_animal_s_feature_or_a_human_s_reputation(
    id: str, claim: str, picked: int | None, added: int, bad: bool
) -> None:
    """DE pp. 93 and 138: "as much as a +3 bonus to appropriate activities", "a
    –3 penalty to appropriate activities", and a Reputation of level 3."""
    catalog = load_definitive_edition()
    swim = catalog.get("ab_swim")
    assert isinstance(swim, Ability)

    def told(being: str) -> tuple[int, set[tuple[str, int, bool]]]:
        """What the claim changes on Strength + Swim, and their Reputations."""
        bearer = replace(MAKING, virtues_and_flaws=(_taken(id, being=being),))
        plain = RuleContext(saga=INFO, character=bearer, place=NO_AURA, catalog=catalog)
        claimed = replace(
            plain,
            claimed_circumstances=frozenset({claim}),
            picked_amounts={} if picked is None else {id: picked},
        )
        before, after = (
            ability_total(each, swim, characteristic="strength", specialty=False).total
            for each in (plain, claimed)
        )
        known = held_reputations(plain)
        return after - before, {(e.type, e.line.amount, e.bad) for e in known}

    assert told("magic_animal") == (added, set())
    assert told("magic_human") == (0, {("table_reputation_local", 3, bad)})


@pytest.mark.parametrize(
    ("id", "being", "saved", "added"),
    [
        ("vf_magical_blood", "magic_human", 2, 1),
        # "but not above +3", and "but not below –3".
        ("vf_magical_blood", "magic_human", 3, 0),
        ("vf_magical_blood", "magic_spirit", 0, 0),
        ("vf_monstrous_blood", "magic_human", -2, -1),
        ("vf_monstrous_blood", "magic_human", -3, 0),
        ("vf_monstrous_blood", "magic_thing", 0, 0),
    ],
)
def test_blood_of_a_magic_human_moves_the_characteristic_chosen(
    id: str, being: str, saved: int, added: int
) -> None:
    """DE pp. 93 and 138."""
    entry = _taken(id, being=being, characteristic="stamina")
    bearer = replace(MAKING, stamina=saved, virtues_and_flaws=(entry,))
    context = RuleContext(
        saga=INFO, character=bearer, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert characteristic_total(context, "stamina").total == saved + added
    assert characteristic_total(context, "strength").total == 0
    wasted = being == "magic_human" and not added
    assert [each.mark for each in check_raised_scores(context)] == ["✘"] * wasted
