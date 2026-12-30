"""Making a character from one of the book's templates, at the Command seam.

Books: Ars Magica Fifth Edition: Definitive Edition, pp. 31-42, a page to each
template, as its catalog entry cites.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from catalog_kit import TEMPLATE, write_entries
from conftest import (
    INFO,
    assert_refused_unchanged,
    new_saga,
    value_of,
    write_content_pack,
    writer_on,
)

from armarius.catalog import (
    Catalog,
    CatalogError,
    CharacterTemplate,
    Spell,
    load_catalog,
    load_definitive_edition,
    load_pack,
    with_answers,
)
from armarius.commands import (
    Actor,
    Applied,
    CreateFromTemplate,
    Desk,
    Seat,
    SingleWriter,
    SwitchRule,
)
from armarius.records import CHARACTERISTICS, Character, Covenant, CreationSpend
from armarius.rules import (
    NO_AURA,
    RuleContext,
    ability_score,
    art_score,
    burden_total,
    casting_score,
    characteristic_total,
    creation_stages,
    encumbrance_total,
    experience_left,
    held_gear,
)
from armarius.rules.counted_xp import counted_art_xp
from armarius.rules.scores import ART_STEP, xp_for_score
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
TEMPLATES = {
    key: each
    for key, each in CATALOG.entries.items()
    if isinstance(each, CharacterTemplate)
}
ANA = Seat("ana")
FLAMBEAU = "template_flambeau"
RHINE = {"area": "Rhine", "language": "German"}
KEEP = Covenant(id="keep", name="Keep", known=True)
#: Known only to their storyguide.
LAIR = Covenant(id="lair", name="Lair", storyguide_id="sg")


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, KEEP, LAIR)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        yield single


#: Which spells the Mercere's weather Focus counts in, and each Casting Score as
#: printed (DE p. 41).
MERCERE_CASTS = {
    "spell_clouds_of_rain_and_thunder": (True, 35),
    "spell_clouds_of_summer_snow": (True, 35),
    "spell_wings_of_the_soaring_wind": (True, 27),
    "spell_jupiters_resounding_blow": (False, 26),
    "spell_pull_of_the_skybound_winds": (False, 26),
}


#: Each printed Encumbrance and the Burden in brackets after it (DE pp. 31-35),
#: where they aren't 0 (0).
ENCUMBERED = {
    "template_berserker": (0, 3),
    "template_grizzled_veteran": (4, 4),
    "template_hunter": (2, 2),
    "template_specialist": (2, 4),
    "template_standard_soldier": (3, 4),
    "template_tough_guy": (3, 4),
    "template_knight": (2, 3),
}


def spell_of(spell_id: str) -> Spell:
    spell = CATALOG.entries[spell_id]
    assert isinstance(spell, Spell)
    return spell


def making(
    template: str = FLAMBEAU,
    *,
    actor: Actor = ANA,
    answers: Mapping[str, str] = RHINE,
    **asked: Any,
) -> CreateFromTemplate:
    asked = {"name": "Leandro", "start_in_play": True, **asked}
    return CreateFromTemplate(
        actor=actor, template_id=template, answers=answers, **asked
    )


def made(writer: SingleWriter, path: Path, asked: CreateFromTemplate) -> Character:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied) and result.created_id, result
    with SagaReader.open(path) as saga:
        return saga.get(Character, result.created_id).record


def rules_of(who: Character, catalog: Catalog = CATALOG) -> RuleContext:
    return RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=catalog)


def spent(who: Character) -> dict[str, int]:
    """What the ledger says each budget has paid."""
    paid = Counter[str]()
    for line in who.creation_ledger:
        assert isinstance(line, CreationSpend)
        paid[line.budget] += line.amount
    return dict(paid)


#: Every point a magus has who was apprenticed at 10 and is just out of
#: apprenticeship (DE pp. 48-49).
A_YOUNG_MAGUS = {
    "stage_native_language": 75,
    "stage_childhood": 45,
    "stage_later_life": 75,
    "stage_apprenticeship": 240,
    "stage_starting_spells": 120,
}


def test_a_seat_makes_a_templates_character_and_names_only_the_template(
    path: Path, writer: SingleWriter
) -> None:
    """The Flambeau, line by line as DE p. 39 prints them."""
    who = made(writer, path, making(covenant_id="keep"))
    assert (who.name, who.owner, who.storyguide_id) == ("Leandro", "ana", "")
    assert (who.type, who.play_state, who.covenant_id) == ("magus", "In Play", "keep")
    assert (who.house, who.year_of_birth) == ("house_flambeau", INFO.date.year - 25)
    rules = rules_of(who)
    assert [characteristic_total(rules, each).total for each in CHARACTERISTICS] == [
        *(2, 1, 0, -1, 0, 2, 0, 1)
    ]
    held = [(each.id, value_of(each)) for each in who.virtues_and_flaws]
    assert sorted(held) == sorted(
        [
            ("vf_the_gift", ""),
            ("vf_hermetic_magus", ""),
            ("vf_greater_immunity", "Fire"),
            ("vf_major_magical_focus", "Flames"),
            ("vf_affinity_with_art", "creo"),
            ("vf_affinity_with_art", "ignem"),
            ("vf_life_boost", ""),
            ("vf_puissant_art", "ignem"),
            ("vf_enemies", ""),
            ("vf_necessary_condition", "Must clap their hands"),
            ("vf_major_wrathful", ""),
        ]
    )
    assert {each.name: each.score for each in who.personality_traits} == {
        "Brave": 3,
        "Wrathful": 6,
        "Thoughtful": -2,
    }
    assert {
        (row.id, row.detail): (ability_score(rules, row), row.specialty)
        for row in who.abilities
    } == {
        ("ab_area_lore", "Rhine"): (2, "hiding places"),
        ("ab_artes_liberales", ""): (1, "logic"),
        ("ab_athletics", ""): (2, "running"),
        ("ab_awareness", ""): (3, "in combat"),
        ("ab_brawl", ""): (2, "dodging"),
        ("ab_folk_ken", ""): (1, "people in authority over them"),
        ("ab_guile", ""): (3, "claiming not to have done something"),
        ("ab_organization_lore", "Order of Hermes"): (1, "House Flambeau"),
        ("ab_dead_language", "Latin"): (4, "insults"),
        ("ab_living_language", "German"): (5, "insults"),
        ("ab_magic_theory", ""): (3, "Ignem"),
        ("ab_parma_magica", ""): (1, "Mentem"),
        ("ab_penetration", ""): (2, "Ignem"),
        ("ab_stealth", ""): (1, "entering buildings or rooms"),
        ("ab_survival", ""): (1, "woods"),
    }
    assert {row.art: art_score(rules, row.art) for row in who.arts} == {
        "creo": 12,
        "perdo": 4,
        "rego": 5,
        "ignem": 12,
        "terram": 1,
    }
    assert {each.id for each in who.spells} == {
        "spell_palm_of_flame",
        "spell_pilum_of_fire",
        "spell_arc_of_fiery_ribbons",
        "spell_ball_of_abysmal_flame",
        "spell_circle_of_encompassing_flames",
    }
    assert [(each.name, each.description) for each in who.gear] == [
        ("Wizardly robes", "Smelling slightly of smoke.")
    ]
    assert who.private_notes == (
        "Gear from the book: Dodge; wizardly robes, smelling slightly of smoke."
    )
    assert spent(who) == A_YOUNG_MAGUS
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()] == [
            "Leandro was made from the Flambeau template."
        ]


def test_one_not_started_in_play_waits_in_creation_with_its_experience_spent(
    path: Path, writer: SingleWriter
) -> None:
    """A storyguide's belongs to no one yet."""
    who = made(writer, path, making(actor=Desk(), start_in_play=False))
    assert (who.play_state, who.owner) == ("In Creation", "")
    assert spent(who) == A_YOUNG_MAGUS


@pytest.mark.parametrize(
    ("asked", "words"),
    [
        ({"template": "template_nobody"}, "The book has no such template."),
        ({"template": "house_flambeau"}, "The book has no such template."),
        ({"name": "  "}, "Give them a name."),
        ({"answers": {}}, "Answer everything the template leaves open."),
        (
            {"answers": {**RHINE, "score": "9"}},
            "Answer everything the template leaves open.",
        ),
        (
            {"answers": {**RHINE, "area": ""}},
            "An answer can't be empty or have spaces around it.",
        ),
        (
            {"answers": {**RHINE, "area": " Rhine"}},
            "An answer can't be empty or have spaces around it.",
        ),
        (
            {
                "template": "template_bjornaer",
                "answers": {**RHINE, "second": "rhine"},
            },
            "They would have one Ability twice, so change an answer.",
        ),
        # No one speaks Latin from birth (DE p. 164).
        (
            {"answers": {**RHINE, "language": "latin"}},
            "Native Language can't be spent on Latin.",
        ),
    ],
)
def test_what_a_template_is_refused_for_leaves_the_saga_as_it_was(
    path: Path, writer: SingleWriter, asked: dict[str, Any], words: str
) -> None:
    refused = assert_refused_unchanged(writer, path, making(**asked), reason="invalid")
    assert refused.words == words


def test_a_covenant_they_cant_read_is_refused_as_an_absent_one_is(
    path: Path, writer: SingleWriter
) -> None:
    hidden, absent = (
        assert_refused_unchanged(writer, path, making(covenant_id=each))
        for each in ("lair", "nowhere")
    )
    assert hidden == absent


def test_a_strict_saga_starts_no_template_in_play_with_a_step_undone(
    path: Path,
) -> None:
    """One who never learned the least a magus must (DE p. 49) may still be
    made, to be put right in Character Creation."""
    whole = TEMPLATES[FLAMBEAU]
    untaught = replace(
        whole, abilities=tuple(a for a in whole.abilities if a.id != "ab_magic_theory")
    )
    catalog = Catalog({**CATALOG.entries, FLAMBEAU: untaught})
    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        strict = SwitchRule(actor=Desk(), key="strict_creation", on=True)
        assert isinstance(writer.submit(strict).result(10), Applied)
        refused = assert_refused_unchanged(writer, path, making(), reason="invalid")
        assert any(check.mark == "✘" for check in refused.checks)
        waiting = made(writer, path, making(start_in_play=False))
        assert waiting.play_state == "In Creation"


ASKS_AREA = {"key": "area", "label": "Area", "example": "e.g. Rhine"}
HELD = {"score": 1, "specialty": "any"}
WORN_MAIL = {"entry": "armor_chain_mail", "coverage": "full", "place": "worn"}


@pytest.mark.parametrize(
    ("patch", "where"),
    [
        ({"age": 0}, "age"),
        ({"characteristics": [0] * 7}, "characteristics"),
        ({"gear": [{"name": " "}]}, "gear.0.name"),
        ({"gear_note": " "}, "gear_note"),
        ({"gear": [{"entry": "weapon_axe", "load": 1}]}, "gear.0.load"),
        ({"gear": [{"entry": "weapon_nothing"}]}, ""),
        ({"gear": [{"entry": "ab_awareness"}]}, ""),
        ({"gear": [{"entry": "weapon_fist"}]}, ""),
        ({"gear": [{"entry": "weapon_axe", "coverage": "full"}]}, ""),
        ({"gear": [{"entry": "armor_heavy_leather", "coverage": "full"}]}, ""),
        ({"gear": [WORN_MAIL, WORN_MAIL]}, "gear"),
        ({"spells": ["spell_a", "spell_a"]}, "spells"),
        ({"arts": [{"art": "creo", "score": 0}]}, "arts.0.score"),
        ({"asks": [ASKS_AREA]}, "asks"),
        ({"abilities": [{"id": "ab_a", "detail": "{area}"} | HELD]}, "asks"),
        ({"asks": [{**ASKS_AREA, "key": "Area"}]}, "asks.0.key"),
        ({"abilities": [{"id": "ab_a", "detail": "{Area}"} | HELD]}, "asks"),
        (
            {
                "abilities": [
                    {"id": "ab_a", "detail": of} | HELD for of in ("A b", "a  B")
                ]
            },
            "abilities",
        ),
        ({"traits": [{"name": "Brave", "score": 7}]}, "traits.0.score"),
        (
            {"traits": [{"name": of, "score": 1} for of in ("Brave", "brave")]},
            "traits",
        ),
        ({"age": 9, "apprenticed_at": 10}, "apprenticed_at"),
        ({"abilities": [{"id": "ab_nothing"} | HELD]}, ""),
        ({"spells": ["ab_awareness"]}, ""),
        ({"within_focus": ["spell_palm_of_flame"]}, "within_focus"),
    ],
)
def test_a_template_written_wrong_is_refused(
    tmp_path: Path, patch: dict[str, Any], where: str
) -> None:
    file = tmp_path / "ours.json"
    cited = {"id": "template_a", "book": "Ours", "page": 1, "verified": False}
    write_entries(file, [{**TEMPLATE, **cited}])
    assert "template_a" in load_catalog(tmp_path, base=CATALOG).entries
    write_entries(file, [{**TEMPLATE, **cited, **patch}])
    with pytest.raises(CatalogError) as raised:
        load_catalog(tmp_path, base=CATALOG)
    if where:
        assert f"character_template.{where}: " in str(raised.value)


def test_a_content_pack_brings_no_templates(tmp_path: Path) -> None:
    cited = {"id": "ours:a", "book": "Ours", "page": 1, "verified": False}
    pack = write_content_pack(tmp_path, {"a.json": [TEMPLATE | cited]}, name="ours")
    with pytest.raises(CatalogError, match="a pack can't bring character templates"):
        load_pack(pack, base=CATALOG)


def test_the_book_has_these_templates() -> None:
    """All but the Criamon and the Verditius, who know spells the catalog
    lacks (DE pp. 38, 43)."""
    by_type = Counter(each.type for each in TEMPLATES.values())
    assert by_type == {"grog": 6, "companion": 5, "magus": 10}
    assert {each.house for each in TEMPLATES.values() if each.house}.isdisjoint(
        {"house_criamon", "house_verditius"}
    )


@pytest.mark.parametrize("template", TEMPLATES.values(), ids=lambda each: each.name)
def test_every_template_comes_out_as_printed_with_nothing_over_or_unspent(
    path: Path, writer: SingleWriter, template: CharacterTemplate
) -> None:
    """Each score as its page has it, bought within what creation gives."""
    answers = {ask.key: f"The {ask.key}" for ask in template.asks}
    strict = SwitchRule(actor=Desk(), key="strict_creation", on=True)
    assert isinstance(writer.submit(strict).result(10), Applied)
    who = made(writer, path, making(template.id, answers=answers))
    assert who.play_state == "In Play"
    rules = rules_of(who)
    assert (
        tuple(characteristic_total(rules, each).total for each in CHARACTERISTICS)
        == template.characteristics
    )
    scores = {
        (a.id, a.detail): (ability_score(rules, a), a.specialty) for a in who.abilities
    }
    printed = {
        (a.id, with_answers(a.detail, answers)): (a.score, a.specialty)
        for a in template.abilities
    }
    assert printed.items() <= scores.items()
    # Strong Faerie Blood gives this, and the page leaves it out (DE p. 41).
    assert {of for of, _ in scores.keys() - printed.keys()} <= {"ab_second_sight"}
    assert {a.art: art_score(rules, a.art) for a in who.arts} == {
        a.art: a.score for a in template.arts
    }
    for art in template.arts:
        paid = xp_for_score(art.score, ART_STEP) + art.xp
        # An Affinity adds half, so it may pass what is printed by one.
        assert counted_art_xp(rules, art.art) - paid in (0, 1), art.art
    assert {each.id for each in who.spells} == set(template.spells)
    if template.id == "template_mercere":
        assert {
            each.id: (
                each.within_focus,
                casting_score(
                    rules, spell_of(each.id), within_focus=each.within_focus
                ).total,
            )
            for each in who.spells
        } == MERCERE_CASTS
    else:
        assert not any(each.within_focus for each in who.spells)
    weighs = (encumbrance_total(rules).total, burden_total(rules).total)
    assert weighs == ENCUMBERED.get(template.id, (0, 0))
    assert [bool(piece.id) for piece in who.gear] == [True] * len(template.gear)
    assert not any(
        held.uncounted or held.needs is not None for held in held_gear(rules)
    )
    for stage in creation_stages(rules):
        if stage.id in spent(who):
            assert experience_left(rules, stage).total == 0, stage.id
