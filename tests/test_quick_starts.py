"""Making a character with a kind of Mythic Companion or a few Virtues and
Flaws already chosen, at the Command seam.

Books: Ars Magica Fifth Edition: Definitive Edition, pp. 47, 55-58.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    new_saga,
    ref,
    value_of,
    writer_on,
)

from armarius.catalog import QuickStart, SampleChildhood, load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    CreateAndTake,
    Desk,
    RecordsRead,
    Seat,
    SetCreationXp,
    SingleWriter,
    Take,
    XpSpend,
)
from armarius.commands.taking import MOST_CHANGES
from armarius.port import FormRequest
from armarius.port.childhoods import ChildhoodAnswersForm, SampleChildhoodForm
from armarius.port.forms import Ticked
from armarius.port.quick_starts import QuickStartForm
from armarius.port.taking import with_room
from armarius.records import AbilityXp, Character, Covenant, CreationSpend
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    ability_score,
)
from armarius.seats import DESKTOP
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Seat("ana")
#: What a Faerie Doctor must choose (DE p. 57).
DOCTOR: dict[str, Any] = {
    "type": "Mythic Companion",
    "kind": "kind_faerie_doctor",
    "picks": (
        Pick(choice="social_status", entry=ref("vf_wise_one", "arcane")),
        Pick(choice="story_flaw", entry=ref("vf_faerie_friend")),
        Pick(choice="personality_flaw", entry=ref("vf_dutybound")),
    ),
    "least": {},
}
LAIR = Covenant(id="lair", name="Lair", storyguide_id="sg")
HOME = Covenant(id="home", name="Home", known=True)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, LAIR, HOME)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        single.admit("ana", "player")
        yield single


def making(actor: Actor = ANA, **asked: Any) -> CreateAndTake:
    asked = {"name": "Morwen", "type": "companion", **asked}
    return CreateAndTake(actor=actor, **asked)


def made(
    writer: SingleWriter, path: Path, asked: CreateAndTake
) -> tuple[Character, Applied]:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied) and result.created_id, result
    with SagaReader.open(path) as saga:
        return saga.get(Character, result.created_id).record, result


def rules_of(who: Character) -> RuleContext:
    return RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=CATALOG)


def scores(who: Character) -> dict[tuple[str, str], int]:
    rules = rules_of(who)
    return {(row.id, row.detail): ability_score(rules, row) for row in who.abilities}


def test_a_player_makes_a_faerie_doctor_with_the_least_abilities_paid_for(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 57. Each Virtue that gives an Ability gives its first point, so
    the ledger pays for the rest."""
    asked = making(**DOCTOR, takes=(Take(entry=ref("vf_second_sight")),))
    who, _ = made(writer, path, asked)
    assert (who.owner, who.play_state, who.mythic_kind) == (
        *("ana", "In Creation"),
        "kind_faerie_doctor",
    )
    free = {each.id for each in who.virtues_and_flaws if each.grant}
    assert free == {
        *("vf_faerie_doctor", "vf_dowsing", "vf_curse_throwing", "vf_wise_one"),
        *("vf_faerie_friend", "vf_dutybound"),
    }
    assert [e.id for e in who.virtues_and_flaws if not e.grant] == ["vf_second_sight"]
    assert scores(who) == {
        ("ab_curse_throwing", ""): 4,
        ("ab_dowsing", ""): 1,
        ("ab_faerie_lore", ""): 3,
        ("ab_profession", "Storyteller"): 1,
        ("ab_second_sight", ""): 1,
    }
    paid = [each for each in who.creation_ledger if isinstance(each, CreationSpend)]
    assert {each.budget for each in paid} == {"stage_later_life"}
    assert sum(each.amount for each in paid) == 90 - 2 * 5


@pytest.mark.parametrize("arcane_lore", [False, True])
def test_a_spirit_votary_is_left_short_of_what_nothing_opens_to_them(
    path: Path, writer: SingleWriter, arcane_lore: bool
) -> None:
    """DE p. 58: they say which area they know. Penetration is an Arcane Ability
    that no Virtue they must have opens (DE p. 158), so the checks name it."""
    asked = making(
        type="Mythic Companion",
        kind="kind_spirit_votary",
        takes=(Take(entry=ref("vf_arcane_lore")),) * arcane_lore,
        least={"ab_area_lore": "Brocéliande"},
    )
    who, result = made(writer, path, asked)
    assert scores(who) == {
        ("ab_area_lore", "Brocéliande"): 1,
        ("ab_magic_lore", ""): 4,
        ("ab_second_sight", ""): 3,
        **({("ab_penetration", ""): 1} if arcane_lore else {}),
    }
    unmet = "They must have at least Penetration 1."
    assert (unmet in [check.words for check in result.checks]) != arcane_lore
    # A sample childhood replaces what childhood paid for, so that pays for none.
    assert {each.budget for each in who.creation_ledger} == {"stage_later_life"}


def test_what_breaks_a_limit_is_saved_and_marked(
    path: Path, writer: SingleWriter
) -> None:
    """A storyguide's belongs to no one yet, and a grog may have no Major Flaw
    (DE p. 63)."""
    takes = tuple(
        Take(entry=each)
        for each in (
            ref("vf_covenfolk"),
            ref("vf_puissant_ability", "ab_bows"),
            ref("vf_major_wrathful"),
        )
    )
    who, result = made(writer, path, making(Desk(), type="grog", takes=takes))
    assert (who.owner, who.type, who.creation_ledger) == ("", "grog", ())
    assert [(e.id, value_of(e)) for e in who.virtues_and_flaws] == [
        ("vf_covenfolk", ""),
        ("vf_puissant_ability", "ab_bows"),
        ("vf_major_wrathful", ""),
    ]
    assert any(check.mark == "✘" for check in result.checks)


@pytest.mark.parametrize(
    ("asked", "words"),
    [
        ({"name": " "}, "Give them a name."),
        (
            {"type": "Mythic Companion", "kind": "house_flambeau"},
            "The catalog has no such kind of Mythic Companion.",
        ),
        (
            {"kind": "kind_nephilim"},
            "Only a Mythic Companion can be of that kind.",
        ),
        (
            {"picks": DOCTOR["picks"]},
            "Only a kind of Mythic Companion offers those.",
        ),
        ({"least": {}}, "Only a kind of Mythic Companion asks for least scores."),
        (
            {**DOCTOR, "least": {"ab_dowsing": "well"}},
            "Say which of each Ability their kind leaves open.",
        ),
        (
            {
                "type": "Mythic Companion",
                "kind": "kind_spirit_votary",
                "least": {"ab_area_lore": " "},
            },
            "An answer can't be empty or have spaces around it.",
        ),
        (
            {"takes": (Take(entry=ref("vf_warrior"), instead_of="a1"),)},
            "Someone new has nothing to choose differently.",
        ),
        (
            {"takes": (Take(entry=ref("vf_warrior")),) * (MOST_CHANGES + 1)},
            f"One change takes and drops at most {MOST_CHANGES}.",
        ),
    ],
)
def test_what_one_is_refused_for_leaves_the_saga_as_it_was(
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


def answers(request: FormRequest[Any], **said: str | bool) -> dict[str, Any]:
    """An answer to each question: the one `said` for its label, with "_" for
    each space, or the one it starts from."""
    given: dict[str, Any] = {}
    while True:
        asked = request.asked(given)
        for each in asked.questions:
            answer = said.get(each.label.replace(" ", "_"))
            if answer is None or each.key in given:
                continue
            named = {c.label: c.value for c in each.choices}
            listed = each.listing.entries if each.listing else ()
            named |= {entry.cells[0]: entry.key for entry in listed}
            given[each.key] = named[str(answer)] if named else answer
            break
        else:
            return {each.key: each.now for each in asked.questions}


def of(path: Path, quick: str) -> FormRequest[Any]:
    """The choices of the quick start with that id."""
    form = QuickStartForm(quick_start_id=quick, name="Morwen", covenant_id="home")
    with SagaReader.open(path) as reader:
        request = form.request(reader, DESKTOP, CATALOG)
    assert request is not None
    return request


def taken(who: Character) -> set[str]:
    """What they hold but what their type or kind gave, as it is called."""
    return {CATALOG.label(held) for held in who.virtues_and_flaws if not held.grant}


STORY = {"Major_Personality_or_Story_Flaw": "Enemies"}
COVENFOLK = {"Enemies", "Covenfolk"}
#: Each quick set of DE p. 47 with what it is answered, and what comes of it.
QUICK: list[tuple[str, dict[str, str | bool], set[str]]] = [
    (
        "quick_martial",
        {**STORY, "Martial_Ability": "Bows"},
        {*COVENFOLK, "Warrior", "Puissant Bows", "Affinity with Bows"},
    ),
    (
        "quick_learned",
        {
            **STORY,
            "Learning": "Puissant in two Academic Abilities",
            "Academic_Ability": "Artes Liberales",
            "Second_Academic_Ability": "Philosophiae",
        },
        {*COVENFOLK, "Educated", "Puissant Artes Liberales", "Puissant Philosophiae"},
    ),
    (
        "quick_learned",
        {
            **STORY,
            "Learning": "Puissant and Affinity in one Academic Ability",
            "Academic_Ability": "Medicine",
        },
        {*COVENFOLK, "Educated", "Puissant Medicine", "Affinity with Medicine"},
    ),
    (
        "quick_social",
        {
            **STORY,
            "Social_Virtue": "Gossip",
            "Social_Ability": "Charm",
            "Second_Social_Ability": "Guile",
        },
        {*COVENFOLK, "Gossip", "Puissant Charm", "Puissant Guile"},
    ),
    (
        "quick_magical",
        {**STORY, "Minor_Supernatural_Virtue": "Dowsing"},
        {*COVENFOLK, "Dowsing", "Puissant Dowsing", "Affinity with Dowsing"},
    ),
    (
        "quick_grog",
        {
            "Minor_Personality_Flaw": "Carefree",
            "The_grog": "Anything else: Puissant Ability",
            "Specialty": "Hunt",
        },
        {"Carefree", "Covenfolk", "Puissant Hunt"},
    ),
    (
        "quick_magus",
        {
            **STORY,
            "Deficient_Form": "Aquam",
            "Minor_Magical_Focus": "Fire",
            "Technique": "Creo",
            "Form": "Ignem",
        },
        {
            "Enemies",
            "Deficient Aquam",
            "Minor Magical Focus (Fire)",
            "Puissant Creo",
            "Affinity with Creo",
            "Puissant Ignem",
        },
    ),
]


@pytest.mark.parametrize(("quick", "said", "held"), QUICK)
def test_each_quick_set_takes_what_page_47_says(
    path: Path,
    writer: SingleWriter,
    quick: str,
    said: dict[str, str | bool],
    held: set[str],
) -> None:
    request = of(path, quick)
    assert request.asked().problem
    command = request.command(answers(request, **said))
    assert isinstance(command, CreateAndTake)
    who, _ = made(writer, path, command)
    assert taken(who) == held
    assert (who.name, who.covenant_id, who.play_state) == (
        "Morwen",
        "home",
        "In Creation",
    )


#: What each kind of Mythic Companion leaves to choose, and what comes of it.
MYTHIC: list[tuple[str, dict[str, str | bool], set[str]]] = [
    (
        "quick_devil_child",
        {"Free_Virtue": "Demonic Might"},
        {
            "Devil Child",
            "Demonic Might",
            "Demonic Blood",
            "Puissant Guile",
            "Tragic Life",
        }
        | {"Covenfolk"},
    ),
    (
        "quick_faerie_doctor",
        {"Wise_One": "Wise One (Arcane)", "Dutybound": "Humble"},
        {"Faerie Doctor", "Dowsing", "Curse-Throwing", "Wise One (Arcane)"}
        | {"Faerie Friend", "Humble"},
    ),
    (
        "quick_nephilim",
        {},
        {"Nephilim", "Strong Angelic Heritage", "Blood of the Nephilim"}
        | {"Greater Immunity (Disease)", "Great (Stamina)", "Great (Strength)"}
        | {"Improved Characteristics", "Sense Holiness and Unholiness", "Covenfolk"},
    ),
    (
        "quick_spirit_votary",
        {
            "One_more_Major_Supernatural_Virtue_or_three_Minor": "Shapeshifter",
            "Area_Lore": "Rhine",
        },
        {"Spirit Votary", "Second Sight", "Spiritual Pact", "Shapeshifter"}
        | {"Pagan (Magic Lore) (Major)", "Covenfolk"},
    ),
]


@pytest.mark.parametrize(("quick", "said", "held"), MYTHIC)
@pytest.mark.parametrize("least", [True, False])
def test_each_mythic_companion_has_what_their_page_requires(
    path: Path,
    writer: SingleWriter,
    quick: str,
    said: dict[str, str | bool],
    held: set[str],
    least: bool,
) -> None:
    request = of(path, quick)
    asks_least = quick != "quick_devil_child"
    if asks_least:
        said = {**said, "The_book's_minimum_Abilities": least}
        if not least:
            said.pop("Area_Lore", None)
    given = answers(request, **said)
    who, _ = made(writer, path, request.command(given))
    called = {CATALOG.label(each) for each in who.virtues_and_flaws}
    assert held == called
    assert who.mythic_kind == quick.replace("quick_", "kind_")
    assert bool(who.creation_ledger) == (least and asks_least)
    # What more is offered counts all the kind gives, just as it is saved.
    asked = {each.key: each for each in request.asked(given).questions}
    for kind in ("virtue", "flaw"):
        listed = asked[f"more_{kind}"].listing
        assert listed is not None
        assert {entry.key for entry in listed.entries} == {
            entry.id for entry in with_room(rules_of(who)) if entry.kind == kind
        }


def test_every_quick_start_is_tried_here() -> None:
    entries = CATALOG.entries.values()
    offered = {each.id for each in entries if isinstance(each, QuickStart)}
    assert offered == {quick for quick, *_ in (*QUICK, *MYTHIC)}


def test_the_form_a_magus_is_best_in_is_not_their_deficient_one(path: Path) -> None:
    """Neither their focus nor that Form relies on it (DE p. 47)."""
    request = of(path, "quick_magus")
    [said] = [said for quick, said, _ in QUICK if quick == "quick_magus"]
    same = answers(request, **{**said, "Deficient_Form": "Ignem"})
    assert request.asked(same).problem == "The Form can't be the Deficient Form."


def test_a_few_more_are_ticked_and_no_more_than_that(
    path: Path, writer: SingleWriter
) -> None:
    request = of(path, "quick_martial")
    chosen = {**STORY, "Martial_Ability": "Bows"}
    given = answers(request, **chosen)
    ticks: tuple[Ticked, ...] = ()
    for each in ("vf_tough", "vf_keen_vision", "vf_clear_thinker"):
        form = request.tick_request(given, "more_virtue", each, ticks)
        ticks += (form.command({}),)
    too_many = request.asked({**given, "more_virtue": ticks})
    assert too_many.problem == "Choose at most 2 more Virtues."
    given["more_virtue"] = ticks[:2]
    who, _ = made(writer, path, request.command(given))
    assert {"Tough", "Keen Vision"} <= taken(who)
    # What they have already isn't asked about again.
    [virtues] = [q for q in request.asked(given).questions if q.key == "more_virtue"]
    assert "vf_warrior" not in virtues.values


#: What each childhood of DE p. 48 comes to, and what it is answered.
CHILDHOODS: list[tuple[str, dict[str, str], dict[str, int]]] = [
    ("athletic", {}, {"Athletics": 15, "Brawl": 15, "Swim": 15}),
    (
        "exploring",
        {"area": "Rhine"},
        {"Area Lore: Rhine": 15, "Athletics": 5, "Awareness": 5}
        | {"Stealth": 5, "Survival": 15},
    ),
    ("mischievous", {}, {"Brawl": 15, "Guile": 15, "Stealth": 15}),
    ("social", {}, {"Charm": 15, "Folk Ken": 15, "Guile": 15}),
    (
        "traveling",
        {"area": "Rhine", "second": "Provence", "language": "Occitan"},
        {"Area Lore: Rhine": 5, "Area Lore: Provence": 5, "Folk Ken": 15}
        | {"Living Language: Occitan": 5, "Survival": 15},
    ),
]


def changed(writer: SingleWriter, path: Path, asked: SetCreationXp) -> Character:
    result = writer.submit(asked).result(10)
    assert isinstance(result, Applied), result
    with SagaReader.open(path) as saga:
        return saga.get(Character, asked.character_id).record


def paid_by(who: Character) -> dict[str, dict[str, int]]:
    """What each budget paid for."""
    found: dict[str, dict[str, int]] = {}
    for line in who.creation_ledger:
        assert isinstance(line, CreationSpend)
        called = CATALOG.label(AbilityXp(id=line.target, detail=line.detail, xp=0))
        found.setdefault(line.budget, {})[called] = line.amount
    return found


@pytest.mark.parametrize(("name", "said", "taught"), CHILDHOODS)
def test_a_sample_childhood_replaces_what_childhood_taught_and_nothing_else(
    path: Path,
    writer: SingleWriter,
    name: str,
    said: dict[str, str],
    taught: dict[str, int],
) -> None:
    """Brawl and Ride are from the childhood before it, and some of Brawl from
    later."""
    spends = (
        ("stage_native_language", "ab_living_language", "German", 75),
        ("stage_childhood", "ab_brawl", "", 30),
        ("stage_childhood", "ab_ride", "", 15),
        ("stage_later_life", "ab_brawl", "", 5),
    )
    before, _ = made(writer, path, making(takes=(Take(entry=ref("vf_tough")),)))
    for budget, ability, detail, xp in spends:
        with SagaReader.open(path) as reader:
            version = reader.get(Character, before.id).version
        spend = SetCreationXp(
            actor=Desk(),
            read=RecordsRead({before.id: version}),
            character_id=before.id,
            budget=budget,
            spends=(XpSpend(target=ability, detail=detail, amount=xp),),
        )
        before = changed(writer, path, spend)
    asked = SampleChildhoodForm(character_id=before.id, stage="stage_childhood")
    with SagaReader.open(path) as reader:
        request = asked.request(reader, DESKTOP, CATALOG)
        assert request is not None
        assert request.asked().questions[0].unmade
        command = request.command({"childhood": f"childhood_{name}"})
        if said:
            assert isinstance(command, ChildhoodAnswersForm)
            blanks = command.request(reader, DESKTOP, CATALOG)
            assert blanks is not None
            assert blanks.asked().problem == "Say which area."
            for wrong, words in (
                ({"second": said["area"]}, "Area Lore: Rhine is there twice."),
                ({"language": "german"}, "german is their Native Language."),
            ):
                if wrong.keys() <= said.keys():
                    assert blanks.asked({**said, **wrong}).problem == words
            command = blanks.command(said)
    assert isinstance(command, SetCreationXp)
    after = changed(writer, path, command)
    assert sum(taught.values()) == 45
    assert paid_by(after) == {**paid_by(before), "stage_childhood": taught}
    assert after.virtues_and_flaws == before.virtues_and_flaws


def test_every_sample_childhood_is_tried_here() -> None:
    offered = {e.id for e in CATALOG.entries.values() if isinstance(e, SampleChildhood)}
    assert offered == {f"childhood_{name}" for name, *_ in CHILDHOODS}
