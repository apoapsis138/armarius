"""Supernatural, learned-magic and mystery totals count Puissant: +2 to an
Ability and +3 to an Art in every total it is part of (DE p. 105), the Form
Bonus included (DE p. 206)."""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from typing import Any

import pytest

from ars_magica_manager import mystery_cults, staged_projects
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Saga,
    SeasonPlan,
    VirtueFlawInstance,
)
from ars_magica_manager.models.mystery_cults import MysteryCult
from ars_magica_manager.rules import (
    criamon,
    derived,
    faerie_blood,
    font_of_knowledge,
    gauntlet,
    gods_aid,
    harm,
    infernalists,
    mysticism,
    realm_warping,
    warping,
)
from ars_magica_manager.rules import learned_magic as lm
from ars_magica_manager.rules import supplement_work as sw
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _puissant_art(art: str) -> VirtueFlawInstance:
    return VirtueFlawInstance("vf_puissant_art", {"art": art.lower()})


def _puissant(ability: str) -> VirtueFlawInstance:
    return VirtueFlawInstance("vf_puissant_ability", {"ability": ability})


def _magus(*virtues: VirtueFlawInstance, **arts: int) -> Character:
    magus = Character(id="m", name="Magus", type="magus")
    for art, level in arts.items():
        magus.arts[art] = ArtScore(xp=art_xp(level))
    magus.virtues_flaws = list(virtues)
    return magus


@pytest.mark.parametrize(
    ("ignem", "plain", "puissant"),
    [(0, 0, 1), (2, 1, 1), (5, 1, 2), (7, 2, 2), (8, 2, 3)],
)
def test_the_form_bonus_counts_puissant_art(ignem: int, plain: int, puissant: int):
    # DE p. 206: Form score / 5, rounded up; p. 105: Puissant Art's +3
    # counts in every total the Art is part of.
    assert derived.form_bonus(_magus(ignem=ignem), "Ignem") == plain
    magus = _magus(_puissant_art("Ignem"), ignem=ignem)
    assert derived.form_bonus(magus, "Ignem") == puissant


def test_puissant_art_raises_the_form_bonus_against_harm():
    # The Form Bonus's own use: resisting harm of its Form (DE p. 207).
    assert harm.resisting_form(_magus(ignem=5), ("Ignem",)) == ("Ignem", 1)
    magus = _magus(_puissant_art("Ignem"), ignem=5)
    assert harm.resisting_form(magus, ("Ignem",)) == ("Ignem", 2)


def test_puissant_in_another_form_leaves_the_bonus_alone():
    magus = _magus(_puissant_art("Aquam"), ignem=5)
    assert derived.form_bonus(magus, "Ignem") == 1


def _character(*virtues: VirtueFlawInstance, **abilities: int) -> Character:
    character = Character(id="c", name="Clara", type="magus")
    character.abilities = [
        Ability(name.replace("_", " "), xp=ability_xp(level))
        for name, level in abilities.items()
    ]
    character.virtues_flaws = list(virtues)
    return character


_CULT = MysteryCult(id="cult", name="The Cult", lore="Cult Lore: Mithras")

#: Each total, the Ability it uses, and how much Puissant's +2 raises it.
TOTALS: list[tuple[str, Callable[[Character], int], str, int]] = [
    ("finding a text", lambda c: lm.find_text_total(c, 0), "Divine Lore", 2),
    ("recitation", lambda c: lm.recitation_score(c), lm.ARS_NOTORIA, 2),
    ("auspicious time", lm.auspicious_bonus, lm.ARS_NOTORIA, 2),
    # 3 a point of Ars Notoria off a Divine aura's penalty (p. 100).
    ("divine aura", lambda c: lm.divine_aura_relief(c, -30), lm.ARS_NOTORIA, 6),
    (
        "Shinnui Shem",
        lambda c: lm.shinnui_shem_bonus(c, die=0, book_quality=0, aura=0),
        "Gematria",
        1,
    ),
    ("golem", lambda c: lm.golem_total(c), "Kabbalah", 2),
    ("golem's Wonders", lambda c: lm.golem_total(c), "Wonders", 2),
    ("Merkavah", lambda c: lm.merkavah_total(c), "Merkavah", 2),
    ("Adjuration", lambda c: lm.merkavah_total(c), "Adjuration", 2),
    ("integration", mysticism.integration_total, mysticism.CONCENTRATION, 2),
    ("folk charm", lambda c: faerie_blood.folk_charm_total(c), "Faerie Lore", 2),
    ("God's aid", lambda c: gods_aid.total(c, ceremony=True), gods_aid.CEREMONY, 2),
    ("infernalists", infernalists.avoid_total, "Concentration", 2),
    ("Font of Knowledge", font_of_knowledge.total, font_of_knowledge.ABILITY, 2),
    ("Gauntlet", lambda c: gauntlet.roll_base(c, "Magic Theory"), "Magic Theory", 2),
    ("cult lore", lambda c: mystery_cults.lore_score(c, _CULT), _CULT.lore, 2),
    (
        "initiation total",
        lambda c: int(mystery_cults.initiation_total(c, _CULT, 0).total),
        _CULT.lore,
        2,
    ),
    ("Criamon lore", criamon.cult_lore, criamon.LORE_NAMES[0], 2),
    ("Enigmatic Wisdom", criamon.wisdom, criamon.WISDOM, 2),
]


@pytest.mark.parametrize(
    ("total", "ability", "more"),
    [
        pytest.param(total, ability, more, id=name)
        for name, total, ability, more in TOTALS
    ],
)
def test_each_total_counts_puissant(
    total: Callable[[Character], int], ability: str, more: int
):
    # DE p. 105: +2 to the Ability whenever it is used.
    plain = total(_character(**{ability: 3}))
    with_puissant = total(_character(_puissant(ability), **{ability: 3}))
    assert with_puissant - plain == more


def _resist(pattern: str, notes: list[str]) -> int:
    found = re.search(pattern, " ".join(notes))
    assert found, notes
    return int(found.group(1))


@pytest.mark.parametrize(
    ("roll", "pattern", "ability"),
    [
        pytest.param(
            lambda c: warping.twilight(c, 2, 0, random.Random(3)).notes,
            r"Avoiding Twilight: (-?\d+)",
            "Concentration",
            id="Twilight",
        ),
        pytest.param(
            lambda c: warping.twilight(c, 2, 0, random.Random(3)).notes,
            r"Avoiding Twilight: -?\d+ \(Vim Form Bonus [+-]\d+\) against (-?\d+)",
            "Enigmatic Wisdom",
            id="Enigmatic Wisdom in Twilight",
        ),
        pytest.param(
            lambda c: (
                realm_warping.divine_ascent(
                    c, 2, 0, random.Random(3), None, False
                ).notes
            ),
            r"Divine Ascension: (-?\d+)",
            "Meditation",
            id="divine ascent",
        ),
        pytest.param(
            lambda c: (
                realm_warping.faerie_calling(
                    c, 2, 0, random.Random(3), None, False
                ).notes
            ),
            r"Concentration \+ stress die (-?\d+)",
            "Concentration",
            id="faerie calling",
        ),
    ],
)
def test_each_warping_roll_counts_puissant(
    roll: Callable[[Character], list[str]], pattern: str, ability: str
):
    plain = _resist(pattern, roll(_character(**{ability: 3})))
    puissant = _resist(pattern, roll(_character(_puissant(ability), **{ability: 3})))
    assert puissant - plain == 2


_LORE = "Mystery Cult Lore: Mithras"


def _initiation_plan(initiate_id: str, mystagogue_id: str, **kw: Any) -> SeasonPlan:
    return SeasonPlan(
        initiate_id,
        1220,
        "Spring",
        "undergo_initiation",
        [],
        teacher_id=mystagogue_id,
        **kw,
    )


def _hermetic_plan() -> SeasonPlan:
    return _initiation_plan("m", "v", title=_LORE, effect_id="vf_puissant_art")


def _initiation_total(mystagogue: Character) -> str:
    initiate = Character(id="m", name="Initiate", type="magus")
    initiate.abilities = [Ability(_LORE, xp=ability_xp(1))]
    saga = Saga(id="s", name="S", characters=[initiate, mystagogue])
    plan = _hermetic_plan()
    assert sw.problems(saga, initiate, plan) == []
    notes = sw.work(saga, initiate, plan, random.Random(1)).notes
    found = re.search(r"Initiation Total (-?\d+)", " ".join(notes))
    assert found, notes
    return found.group(1)


def _mystagogue(*virtues: VirtueFlawInstance) -> Character:
    mystagogue = _character(*virtues, **{_LORE: 4})
    mystagogue.id = "v"
    return mystagogue


def test_a_hermetic_initiation_total_counts_the_mystagogue_s_puissant_lore():
    plain = int(_initiation_total(_mystagogue()))
    assert int(_initiation_total(_mystagogue(_puissant(_LORE)))) == plain + 2


def test_puissant_doesn_t_stand_in_for_knowing_the_lore():
    initiate = Character(id="m", name="Initiate", type="magus")
    initiate.virtues_flaws = [_puissant(_LORE)]
    saga = Saga(id="s", name="S", characters=[initiate, _mystagogue()])
    assert sw.problems(saga, initiate, _hermetic_plan()) == [
        f"Initiate needs {_LORE} 1 to be Initiated."
    ]


def test_puissant_makes_a_hedge_mystagogue_know_the_lore():
    # HMRE p. 13: the Mystagogue must know the tradition's Lore, a
    # prerequisite Puissant counts in (DE p. 105).
    witch_lore = "Folk Witch Magic Theory"
    initiate = Character(id="c", name="Wulf", type="companion")
    witch = Character(id="w", name="Agnes", type="companion")
    witch.traditions = ["trad_folk_witches"]
    witch.abilities = [Ability(witch_lore, xp=2)]
    witch.virtues_flaws = [VirtueFlawInstance("vf_flight"), _puissant(witch_lore)]
    saga = Saga(id="s", name="S", characters=[initiate, witch])
    plan = _initiation_plan(
        "c",
        "w",
        effect_id="vf_flight",
        hedge_script="trad_folk_witches/Unbound by Land",
        ordeal_kind="gain",
        device_id="vf_arthritis",
    )
    assert sw.problems(saga, initiate, plan) == []
    witch.virtues_flaws.pop()  # Puissant
    assert sw.problems(saga, initiate, plan) == [f"Agnes doesn't know {witch_lore}."]


def test_a_criamon_station_s_lore_counts_puissant():
    # HoH:MC p. 60: a station needs a House Criamon Lore score of its place
    # + 1, a prerequisite Puissant counts in (DE p. 105).
    lore = criamon.LORE_NAMES[0]
    magus = _character(_puissant(lore), **{lore: 2})
    assert criamon.prerequisite_lore(magus) == 4
    guide = _character(_puissant(lore))
    guide.abilities = [Ability(lore, xp=2)]
    guide.id = "g"
    saga = Saga(id="s", name="S", characters=[magus, guide])
    assert guide in criamon.guides(saga, magus)
    plain = _character()
    plain.id = "p"
    saga.characters.append(plain)
    assert plain not in criamon.guides(saga, magus)


def test_a_mystagogue_s_lore_counts_puissant():
    member = _character(_puissant(_CULT.lore))
    member.abilities = [Ability(_CULT.lore, xp=2)]
    assert mystery_cults.knows_lore(member, _CULT)
    member.virtues_flaws = []
    assert not mystery_cults.knows_lore(member, _CULT)


def test_a_cult_s_lore_is_written_with_its_bonus():
    member = _character(_puissant(_CULT.lore), **{_CULT.lore: 3})
    assert mystery_cults.lore_words(member, _CULT) == "3+2"
    assert mystery_cults.lore_words(_character(**{_CULT.lore: 3}), _CULT) == "3"


def test_the_criamon_lore_in_use_is_the_best_counting_puissant():
    # Card edge case: a best-of pick by effective value. Plain 3 under one
    # name loses to 2 + Puissant's 2 under the other.
    first, second = criamon.LORE_NAMES[0], criamon.LORE_NAMES[1]
    magus = _character(_puissant(second), **{first: 3, second: 2})
    assert criamon.cult_lore(magus) == 4
    assert criamon.lore_words(magus) == "2+2"
    assert criamon.prerequisite_lore(magus) == 4


def test_the_gauntlet_s_parma_line_shows_puissant():
    apprentice = _character(_puissant("Parma Magica"), Parma_Magica=1)
    said = gauntlet.pass_gauntlet(apprentice)
    assert "Parma Magica 1+2 now protects them" in said[0]


def test_the_initiation_line_shows_puissant():
    total = mystery_cults.initiation_total(
        _character(_puissant(_CULT.lore), **{_CULT.lore: 3}), _CULT, 0
    )
    assert f"{_CULT.lore} 3+2" in [line.label for line in total.lines]


def test_the_death_contest_counts_and_shows_puissant_lore():
    # Mythic Europe's staged projects: the dying magus's Magic Lore and the
    # storyguide's best realm Lore, each "3+2" with Puissant (DE p. 105).
    magus = _character(
        _puissant("Magic Lore"), _puissant("Faerie Lore"), Magic_Lore=3, Faerie_Lore=3
    )
    saga = Saga(id="s", name="S", characters=[magus])
    lines = staged_projects.death_lines(saga, magus, {}, random.Random(2))
    text = " ".join(lines)
    assert "Magic Lore 3+2" in text
    assert "Faerie Lore 3+2" in text


def test_puissant_vim_raises_avoiding_twilight():
    # The Form Bonus, DE p. 206, with Puissant Art (p. 105): Vim 5 is +1,
    # 5 + 3 is +2.
    def resist(magus: Character) -> int:
        notes = warping.twilight(magus, 2, 0, random.Random(3)).notes
        return _resist(r"Avoiding Twilight: (-?\d+)", notes)

    assert resist(_magus(_puissant_art("Vim"), vim=5)) - resist(_magus(vim=5)) == 1
