"""Personality Traits and Reputations at the Command seam: how they are kept,
and the rolls made with them.

Books cited:
- Personality Traits: Ars Magica Fifth Edition: Definitive Edition, pp. 28, 52
- Traits a Virtue or Flaw gives, and holds to limits: the same, pp. 72, 130
  and 153
- Reputations: Ars Magica Fifth Edition: Definitive Edition, pp. 28-29, 52
- Changing Reputations: Ars Magica Fifth Edition: Definitive Edition, p. 386
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
    made_up_pack,
    new_saga,
    ref,
    taken_as,
    write_content_pack,
    write_pack,
    writer_on,
)

from armarius.catalog import (
    Catalog,
    CatalogEntry,
    CatalogError,
    TraitLimit,
    VirtueOrFlaw,
    load_definitive_edition,
    load_pack,
)
from armarius.commands import (
    Applied,
    Desk,
    Put,
    RecordsRead,
    Refused,
    Result,
    RollPersonality,
    RollReputation,
    SingleWriter,
    SpendConfidence,
    SwitchRule,
)
from armarius.port.forms import Answer
from armarius.port.rolls import dice_line
from armarius.port.sheet import Entry, SectionView
from armarius.port.traits import (
    DeleteTraitForm,
    ReputationRollForm,
    TraitForm,
    TraitRollForm,
)
from armarius.port.views import character_sheet
from armarius.records import (
    Character,
    Chosen,
    Grant,
    PersonalityTrait,
    Reputation,
    TakenEntry,
)
from armarius.remote.protocol import RollSummary
from armarius.rules import (
    NO_AURA,
    RuleContext,
    held_reputations,
    held_traits,
    replaced_by,
    reputation_at,
    reputation_score,
    with_reputation,
)
from armarius.rules.requirements import check_good_reputations
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

LOCAL = "table_reputation_local"
CHURCH = "table_reputation_ecclesiastical"
ORDER = "table_reputation_hermetic"
ACADEMIC = "table_reputation_academic"
DRAGONS = "Killing dragons"
DARIUS = Character(
    id="ch",
    name="Darius",
    stamina=3,
    personality_traits=(
        PersonalityTrait(name="Brave", score=3),
        PersonalityTrait(name="Loyal", score=-2),
    ),
    reputations=(
        reputation_at(3, content=DRAGONS, type=LOCAL, bad=False),
        reputation_at(3, content=DRAGONS, type=CHURCH, bad=True),
        reputation_at(3, content=DRAGONS, type=ORDER, bad=False),
        reputation_at(3, content=DRAGONS, type="table_from_elsewhere", bad=False),
        reputation_at(3, content=DRAGONS, type=ACADEMIC, bad=False),
    ),
)
READ = RecordsRead({"ch": 1})
HEARD = RollReputation(
    actor=Desk(),
    read=READ,
    character_id="ch",
    content=DRAGONS,
    reputation_type=LOCAL,
    step=6,
)

BRAVE = RollPersonality(
    actor=Desk(), read=READ, character_id="ch", trait="Brave", ease_factor=6
)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return new_saga(tmp_path, DARIUS)


def ask(
    path: Path,
    asked: RollPersonality | RollReputation | Put | SwitchRule,
    *faces: int,
    catalog: Catalog | None = None,
) -> Result:
    """The answer with the dice falling so, every one of them thrown."""
    dice = Falls(*faces)
    writer = SingleWriter(path, dice=dice, catalog=catalog)
    try:
        return writer.submit(asked).result(10)
    finally:
        writer.close()
        assert dice.left == []


#: Each type's distances (DE p. 29).
DISTANCES = [
    (LOCAL, 0, "Same village"),
    (LOCAL, 6, "Same town"),
    (LOCAL, 9, "Same county"),
    (LOCAL, 12, "Same country"),
    (CHURCH, 0, "Same parish/monastery"),
    (CHURCH, 6, "Same diocese"),
    (CHURCH, 9, "Same province"),
    (CHURCH, 12, "Whole Church"),
    (ORDER, 0, "Same covenant"),
    (ORDER, 6, "Same Tribunal"),
    (ORDER, 9, "Entire Order"),
]


@pytest.mark.parametrize(("kind", "step", "distance"), DISTANCES)
def test_a_reputation_is_heard_of_at_each_distance_of_its_type(
    path: Path, kind: str, step: int, distance: str
):
    """DE pp. 28-29: a stress die + the Reputation's 3 against the distance's
    Ease Factor. A 5 makes 8, and a 1 then a 5 makes 13."""
    asked = replace(HEARD, reputation_type=kind, step=step)

    for faces, total in (((5,), 8), ((1, 5), 13)):
        result = ask(path, asked, *faces)
        assert isinstance(result, Applied) and result.event is None
        (made,) = result.rolls
        assert (made.total, made.outcome) == (total, (total >= step, total - step))
        assert made.target is not None
        assert made.target.label == f"Ease Factor ({distance})"
        assert (made.target.amount, made.target.citation.page) == (step, 29)
        (line,) = made.breakdown.lines
        assert (line.label, line.amount) == (f"Reputation: {DRAGONS}", 3)
        assert (line.citation.page, made.breakdown.botch_dice) == (28, ())


@pytest.mark.parametrize("asked", [HEARD, BRAVE], ids=["Reputation", "Trait"])
def test_either_roll_takes_the_choices_and_the_switch_every_stress_roll_does(
    path: Path, asked: RollPersonality | RollReputation
):
    """DE p. 7: a 0, then a 0 on the base botch die or one asked for. Both are
    3 here, and with Stress dice off a 0 is a 10."""
    switch = SwitchRule(actor=Desk(), key="stress_dice", on=False)
    found: list[tuple[str, bool, int]] = []
    for roll, faces in (
        (replace(asked, botch_adjustment=1), (0, 7, 0)),
        (replace(asked, cant_botch=True), (0,)),
        (switch, ()),
        (asked, (0,)),
    ):
        result = ask(path, roll, *faces)
        assert isinstance(result, Applied)
        found += [(made.die.mode, made.botched, made.total) for made in result.rolls]
    assert found == [("stress", True, 0), ("stress", False, 3), ("simple", False, 13)]


@pytest.mark.parametrize(
    ("asked", "words"),
    [
        (
            replace(HEARD, reputation_type=ORDER, step=12),
            "A Hermetic Reputation has no distance at Ease Factor 12.",
        ),
        (
            replace(HEARD, step=3),
            "A Local Reputation has no distance at Ease Factor 3.",
        ),
        (replace(HEARD, content="Cowardice"), "Darius has no such Reputation."),
        (
            replace(HEARD, reputation_type="vf_tough"),
            "Darius has no such Reputation.",
        ),
        (
            replace(HEARD, reputation_type="table_from_elsewhere"),
            "That Reputation's type isn't one this app has, so it can't be rolled.",
        ),
        (
            replace(HEARD, reputation_type=ACADEMIC),
            "The book gives Academic Reputation no Ease Factors, so the storyguide "
            "says who has heard of it.",
        ),
    ],
)
def test_a_reputation_that_cant_be_rolled_throws_nothing(
    path: Path, asked: RollReputation, words: str
):
    assert ask(path, asked) == Refused("invalid", words)


@pytest.mark.parametrize("kind", ["table_from_elsewhere", ACADEMIC])
def test_the_roll_form_says_why_a_reputation_cant_be_rolled(path: Path, kind: str):
    """The form opens on it and gives the refusal the Command would."""
    with SagaReader.open(path) as saga:
        form = ReputationRollForm(
            character_id="ch", reputation=f"{kind} {DRAGONS}"
        ).request(saga, DESKTOP, load_definitive_edition())
    assert form is not None
    asked = form.asks({})
    refused = ask(path, replace(HEARD, reputation_type=kind))
    assert refused == Refused("invalid", asked.problem)
    assert [question.key for question in asked.questions] == ["reputation"]


def test_a_reputation_is_kept_as_experience_and_reopens_at_its_score(path: Path):
    """DE p. 386: as an Ability, so ten more points take 1 to 2."""
    assert [
        reputation_at(n, content="x", type=LOCAL, bad=False).xp for n in (1, 2, 3)
    ] == [
        5,
        15,
        30,
    ]
    known = tuple(
        reputation_at(score, content=f"Deed {score}", type=LOCAL, bad=score > 4)
        for score in range(1, 10)
    )
    # How far it reaches, and the bad one it is meant to replace (DE p. 386).
    known = (
        replace(known[0], reach="the Rhine", replaces="Deed 9", replaces_type=LOCAL),
        *known[1:],
    )
    edited = replace(DARIUS, reputations=known)
    saved = ask(path, Put(actor=Desk(), read=READ, record=edited, words="Known."))
    assert isinstance(saved, Applied)
    with SagaReader.open(path) as saga:
        kept = saga.get(Character, "ch").record.reputations
    assert kept == known
    assert [reputation_score(held) for held in kept] == list(range(1, 10))

    short = Reputation(content="Deed", type=LOCAL, bad=False, xp=14)
    assert reputation_score(short) == 1
    with pytest.raises(ValueError, match="positive"):
        reputation_at(0, content="Deed", type=LOCAL, bad=False)
    with pytest.raises(ValueError, match="empty"):
        replace(short, content=" ")
    for name in ("reach", "replaces"):
        with pytest.raises(ValueError, match="spaces"):
            replace(short, **{name: " Dragons"})
    for half in ({"replaces": "Deed"}, {"replaces_type": LOCAL}):
        with pytest.raises(ValueError, match="one of a type"):
            replace(short, **half)
    with pytest.raises(ValueError, match="duplicate"):
        replace(DARIUS, reputations=(short, replace(short, bad=True, xp=5)))

    # One follows the bad one it is meant to replace, by name and type, for as
    # long as that is a bad one, and keeps its own experience.
    bad, meant = (
        replace(short, bad=True),
        Reputation(
            content="M",
            type=LOCAL,
            bad=False,
            xp=8,
            replaces="Deed",
            replaces_type=LOCAL,
        ),
    )
    order, folly = replace(bad, type=ORDER), replace(bad, content="Folly", type=CHURCH)
    freed = replace(meant, replaces="", replaces_type="")

    def read(*held: Reputation) -> RuleContext:
        character = replace(DARIUS, reputations=held)
        catalog = load_definitive_edition()
        return RuleContext(
            saga=INFO, character=character, place=NO_AURA, catalog=catalog
        )

    for before, now, left in (
        (bad, folly, replace(meant, replaces="Folly", replaces_type=CHURCH)),
        (order, None, meant),
        (bad, None, freed),
        (bad, short, freed),
    ):
        made = with_reputation(read(bad, order, meant), before, now)
        assert made.reputations[-1] == left
        found = replaced_by(read(*made.reputations), left)
        assert (found and (found.content, found.type)) == (
            (left.replaces, left.replaces_type) if left.replaces else None
        )
    # A good one was never what it replaces, and none replaces itself.
    assert with_reputation(read(short, meant), short, folly).reputations[-1] == meant
    assert replaced_by(read(short, meant), meant) is None
    with pytest.raises(ValueError, match="another name or type"):
        replace(meant, content="Deed")


GUILD = "table_house_guild"


@pytest.fixture
def pack(tmp_path: Path) -> Catalog:
    """House rules: a Reputation type of their own, and entries that give a
    Reputation of it and of a shipped type."""
    guild = {
        "id": GUILD,
        "kind": "table",
        "name": "Guild Reputation",
        "measures": "reputation_type",
        "columns": {"distance": "text"},
        "rows": [
            {"at": 4, "values": {"distance": "Same guild"}},
            {"at": 15, "values": {"distance": "Every guild"}},
        ],
    }
    outcast = {
        "id": "vf_house_outcast",
        "kind": "flaw",
        "name": "Outcast from {place}",
        "blanks": [{"name": "place", "kind": "words"}],
        "size": "minor",
        "most_copies": None,
        "most_alike": None,
        "category": "general",
        "grants": {
            "reputations": [
                {
                    "type": GUILD,
                    "score": 4,
                    "content": "Exile from {place}",
                    "bad": True,
                },
                {"type": LOCAL, "score": 2, "content": DRAGONS, "bad": False},
            ]
        },
    }
    folder = tmp_path / "pack"
    # The type is in a file read after the one that names it.
    write_pack(folder, outcast, file="a.json")
    return made_up_pack(folder, guild, file="b.json", base=load_definitive_edition())


def test_a_held_entry_gives_its_reputations_while_it_is_held(path: Path, pack: Catalog):
    """DE p. 52: they come from the entry, so they are never saved, and one
    stands beside the character's own of the same content and type. A roll
    names the entry alone, whether or not it was given for free."""
    bath, york = (ref("vf_house_outcast", d) for d in ("Bath", "York"))
    free = Grant(reason="A gift", book="House Rules", page=9)
    entries = (
        taken_as("vf_house_outcast", "Bath"),
        taken_as("vf_house_outcast", "York", grant=free),
    )
    edited = replace(DARIUS, virtues_and_flaws=entries)
    held = Put(actor=Desk(), read=READ, record=edited, words="Cast out.")
    assert isinstance(ask(path, held, catalog=pack), Applied)
    asked = replace(HEARD, read=RecordsRead({"ch": 2}), given_by=york)
    exile = replace(asked, content="Exile from York", reputation_type=GUILD, step=15)

    with SagaReader.open(path) as saga:
        context = RuleContext(
            saga=saga.info(),
            character=saga.get(Character, "ch").record,
            place=NO_AURA,
            catalog=pack,
        )
    known = held_reputations(context)
    assert [(k.content, k.bad) for k in known if k.given_by == york] == [
        ("Exile from York", True),
        (DRAGONS, False),
    ]
    assert {k.type for k in known if k.given_by is None and k.bad} == {CHURCH}
    # Nobody is an exile from a place that isn't chosen yet.
    unsaid = (TakenEntry(id="vf_house_outcast"),)
    vague = replace(context.character, virtues_and_flaws=unsaid, reputations=())
    known = held_reputations(replace(context, character=vague))
    assert [k.content for k in known] == [DRAGONS]
    # One that is meant to replace it still is, once their own like it goes.
    own = Reputation(content="Exile from York", type=GUILD, bad=True, xp=5)
    meant = replace(own, content="M", replaces=own.content, replaces_type=GUILD)
    both = replace(context.character, reputations=(own, meant))
    left = with_reputation(replace(context, character=both), own, None)
    assert left.reputations == (meant,)

    found: list[tuple[str, int, int, str]] = []
    for roll in (
        exile,
        replace(exile, step=4),
        asked,
        replace(asked, given_by=bath),
        replace(asked, given_by=None),
    ):
        result = ask(path, roll, 5, catalog=pack)
        assert isinstance(result, Applied)
        (made,) = result.rolls
        (line,) = made.breakdown.lines
        assert made.target is not None
        found.append((line.label, made.total, line.citation.page, made.target.label))
    assert found == [
        ("Outcast from York: Exile from York", 9, 9, "Ease Factor (Every guild)"),
        ("Outcast from York: Exile from York", 9, 9, "Ease Factor (Same guild)"),
        (f"Outcast from York: {DRAGONS}", 7, 9, "Ease Factor (Same town)"),
        (f"Outcast from Bath: {DRAGONS}", 7, 9, "Ease Factor (Same town)"),
        (f"Reputation: {DRAGONS}", 8, 28, "Ease Factor (Same town)"),
    ]

    gone = replace(asked, read=RecordsRead({"ch": 3}))
    dropped = Put(
        actor=Desk(), read=RecordsRead({"ch": 2}), record=DARIUS, words="Forgiven."
    )
    assert isinstance(ask(path, dropped, catalog=pack), Applied)
    assert ask(path, gone, catalog=pack) == Refused(
        "invalid", "Darius has no such Reputation."
    )


@pytest.mark.parametrize("ease_factor", [0, 3, 6, 9, 12])
def test_a_personality_roll_adds_the_trait_alone(path: Path, ease_factor: int):
    """DE p. 28: a stress die + the Trait, against a printed Ease Factor. A 6
    and Brave +3 make 9; a 0 that botches makes nothing."""
    asked = replace(BRAVE, ease_factor=ease_factor)

    for roll, faces, total, amount in (
        (asked, (6,), 9, 3),
        (replace(asked, trait="Loyal"), (6,), 4, -2),
        (asked, (0, 5), 3, 3),
    ):
        result = ask(path, roll, *faces)
        assert isinstance(result, Applied) and result.event is None
        (made,) = result.rolls
        assert (made.total, made.outcome, made.botched) == (
            total,
            (total >= ease_factor, total - ease_factor),
            False,
        )
        assert made.target is not None and made.target.citation.page == 28
        (line,) = made.breakdown.lines
        assert (line.label, line.amount, line.citation.page) == (
            f"Personality Trait: {roll.trait}",
            amount,
            28,
        )

    botched = ask(path, asked, 0, 0)
    assert isinstance(botched, Applied)
    (made,) = botched.rolls
    assert (made.botched, made.total) == (True, 0)

    for bad, words in (
        (replace(asked, trait="Bold"), "Darius has no such Personality Trait."),
        (
            replace(asked, ease_factor=ease_factor + 1),
            f"A Personality roll has no Ease Factor {ease_factor + 1}.",
        ),
    ):
        assert ask(path, bad) == Refused("invalid", words)


def test_a_trait_is_kept_from_minus_six_to_six_and_no_further(path: Path):
    traits = tuple(
        PersonalityTrait(name=f"Trait {score}", score=score) for score in range(-6, 7)
    )
    edited = replace(DARIUS, personality_traits=traits)
    saved = ask(path, Put(actor=Desk(), read=READ, record=edited, words="Set."))
    assert isinstance(saved, Applied)
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "ch").record.personality_traits == traits

    for score in (-7, 7):
        with pytest.raises(ValueError, match="from -6 to \\+6"):
            PersonalityTrait(name="Brave", score=score)
    with pytest.raises(ValueError, match="empty"):
        PersonalityTrait(name=" ", score=1)
    with pytest.raises(ValueError, match="duplicate"):
        replace(DARIUS, personality_traits=(traits[0], replace(traits[0], score=1)))


def test_an_answer_says_which_reputation_an_entry_gives(tmp_path: Path):
    """DE p. 107: one a player says is good or bad, among two sorts of people."""
    names = {"good": "Good", "bad": "Bad"}
    options = [{"id": key, "name": name} for key, name in names.items()]

    def bishop(*answers: str) -> dict[str, Any]:
        given = [
            {"type": type, "score": 4, "content": "Bishop", "bad": answer == "bad"}
            | {"if_chosen": {"blank": "standing", "value": answer}}
            for answer in answers
            for type in (LOCAL, CHURCH)
        ]
        entry = {"id": "vf_bishop", "kind": "virtue", "name": "Bishop"}
        entry |= {"size": "major", "category": "social_status"}
        entry["blanks"] = [{"name": "standing", "kind": "list", "options": options}]
        return {**entry, "grants": {"reputations": given}}

    barred = {"id": "vf_barred", "kind": "flaw", "name": "Barred", "size": "minor"}
    barred |= {"category": "general", "facts": [{"name": "bars_positive_reputation"}]}
    shipped = load_definitive_edition()
    catalog = made_up_pack(tmp_path / "x", bishop("good", "bad"), barred, base=shipped)

    for chosen, said in (("good", [False] * 2), ("bad", [True] * 2), ("", [])):
        choices = (Chosen(blank="standing", value=chosen),) if chosen else ()
        entries = (TakenEntry(id="vf_bishop", choices=choices),)
        entries += (TakenEntry(id="vf_barred"),)
        character = replace(DARIUS, virtues_and_flaws=entries, reputations=())
        context = RuleContext(
            saga=INFO, character=character, place=NO_AURA, catalog=catalog
        )
        assert [known.bad for known in held_reputations(context)] == said
        assert bool(check_good_reputations(context)) is (chosen == "good")

    for number, answers in enumerate((("good", "good"), ("fair",))):
        with pytest.raises(CatalogError):
            made_up_pack(tmp_path / str(number), bishop(*answers), base=shipped)


#: House rules: one gives a Trait named as it is taken, two more one that Berserk
#: gives too, and another holds every Trait to a floor and its rolls to a most.
LOYAL = "vf_house_loyal"
SURLY = "vf_house_surly"
TOUCHY = "vf_house_touchy"
MILD = "vf_house_mild"


def house_flaw(key: str, name: str, **more: object) -> dict[str, object]:
    kind = {"kind": "flaw", "size": "minor", "category": "general"}
    return {"id": key, "name": name, **kind, **more}


def tempers(folder: Path) -> Catalog:
    """The shipped catalog with those four."""
    return made_up_pack(
        folder,
        house_flaw(
            LOYAL,
            "Loyal to {thing}",
            blanks=[{"name": "thing", "kind": "words"}],
            grants={"traits": [{"name": "Loyal to {thing}", "score": 3}]},
        ),
        house_flaw(
            SURLY,
            "Surly",
            grants={
                "traits": [
                    {"name": "Angry", "score": 1},
                    {"name": "Kind", "score": -2, "or_more": True},
                ]
            },
        ),
        house_flaw(
            TOUCHY, "Touchy", grants={"traits": [{"name": "Angry", "score": 2}]}
        ),
        house_flaw(MILD, "Mild", trait_limit={"least": -3, "most_roll": 9}),
        base=load_definitive_edition(),
    )


FICKLE = TakenEntry(
    id="vf_fickle_nature",
    choices=(
        Chosen(blank="trait", value="Happy"),
        Chosen(blank="opposite", value="Sad"),
    ),
)
BERSERK = TakenEntry(id="vf_berserk")


@pytest.mark.parametrize(
    ("entries", "kept", "has"),
    [
        ((BERSERK,), {}, [("Berserk: Angry", 2, 72)]),
        # Theirs to raise, and never to lower or turn round.
        ((BERSERK,), {"angry": 3}, [("Personality Trait: angry", 3, 28)]),
        ((BERSERK,), {"Angry": 1}, [("Berserk: Angry", 2, 72)]),
        ((BERSERK,), {"Angry": -4}, [("Berserk: Angry", 2, 72)]),
        (
            (BERSERK,),
            {"Brave": 3},
            [("Personality Trait: Brave", 3, 28), ("Berserk: Angry", 2, 72)],
        ),
        (
            (FICKLE,),
            {"Sad": 6},
            [
                ("Fickle Nature (Happy, Sad): Sad", 4, 130),
                ("Fickle Nature (Happy, Sad): Happy", 4, 130),
            ],
        ),
        (
            # Of two that give one Trait, the one further from 0 counts.
            (taken_as(LOYAL, "Bath"), taken_as(SURLY), BERSERK),
            {"Kind": -3},
            [
                ("Personality Trait: Kind", -3, 28),
                ("Loyal to Bath: Loyal to Bath", 3, 9),
                ("Berserk: Angry", 2, 72),
            ],
        ),
        # Of two as far from 0, the one they may raise, whichever is held first.
        (
            (taken_as(TOUCHY), BERSERK),
            {"Angry": 3},
            [("Personality Trait: Angry", 3, 28)],
        ),
        (
            (BERSERK, taken_as(TOUCHY)),
            {"Angry": 3},
            [("Personality Trait: Angry", 3, 28)],
        ),
        # Two kept under one name are one Trait.
        ((BERSERK,), {"Angry": 1, "angry": 3}, [("Personality Trait: angry", 3, 28)]),
        # Of two as far from 0, the higher, whichever was kept first.
        ((BERSERK,), {"Angry": 4, "angry": -4}, [("Personality Trait: Angry", 4, 28)]),
        ((BERSERK,), {"angry": -4, "Angry": 4}, [("Personality Trait: Angry", 4, 28)]),
        # What isn't chosen yet names no Trait.
        (
            (TakenEntry(id="vf_fickle_nature"),),
            {"Brave": 3},
            [("Personality Trait: Brave", 3, 28)],
        ),
    ],
)
def test_a_held_entry_gives_its_traits_while_it_is_held(
    tmp_path: Path,
    path: Path,
    entries: tuple[TakenEntry, ...],
    kept: dict[str, int],
    has: list[tuple[str, int, int]],
):
    """DE pp. 72, 130: they come from the entry, so they are never saved, and
    each is rolled as one of the character's own."""
    catalog = tempers(tmp_path / "pack")
    own = tuple(PersonalityTrait(name=n, score=score) for n, score in kept.items())
    edited = replace(DARIUS, virtues_and_flaws=entries, personality_traits=own)
    held = Put(actor=Desk(), read=READ, record=edited, words="Changed.")
    assert isinstance(ask(path, held, catalog=catalog), Applied)

    with SagaReader.open(path) as saga:
        now = saga.get(Character, "ch").record
        context = RuleContext(
            saga=saga.info(), character=now, place=NO_AURA, catalog=catalog
        )
    assert now.personality_traits == own
    traits = held_traits(context)
    lines = [trait.line for trait in traits]
    assert [(line.label, line.amount, line.citation.page) for line in lines] == has
    asked = replace(BRAVE, read=RecordsRead({"ch": 2}), trait=traits[-1].name.upper())
    result = ask(path, asked, 5, catalog=catalog)
    assert isinstance(result, Applied)
    assert result.rolls[0].breakdown.lines == (traits[-1].line,)

    bare = replace(DARIUS, personality_traits=())
    dropped = Put(
        actor=Desk(), read=RecordsRead({"ch": 2}), record=bare, words="Changed."
    )
    assert isinstance(ask(path, dropped, catalog=catalog), Applied)
    gone = replace(asked, read=RecordsRead({"ch": 3}))
    with writer_on(path, catalog=catalog) as writer:
        assert_refused_unchanged(
            writer, path, gone, match="Darius has no such Personality Trait."
        )


AS_SIX = ", counted as 6 (Weak Personality)"
GIVEN = "Given by: Berserk (DE p. 72)"
FIXED = ", so it can't be edited or deleted here. It goes if that"
BOTH = "Edit and Delete change only that."


@pytest.mark.parametrize(
    ("entry", "kept", "shown", "note"),
    [
        (
            BERSERK,
            {},
            ("Angry", "+2"),
            f"{GIVEN}{FIXED} Virtue does. It may be higher: add an Angry of your "
            "own to raise it.",
        ),
        (
            taken_as(SURLY),
            {"Angry": 6},
            ("Kind", "-2"),
            f"Given by: Surly (House Rules, p. 9){FIXED} Flaw does. It may be lower: add a "
            "Kind of your own to lower it.",
        ),
        (
            FICKLE,
            {"Happy": 1},
            ("Sad", "+4"),
            f"Given by: Fickle Nature (Happy, Sad) (DE p. 130){FIXED} Flaw does.",
        ),
        # What they keep is still theirs to change, whether or not it counts.
        (
            BERSERK,
            {"angry": 4},
            ("angry", "+4"),
            f"{GIVEN}. It is also recorded at +4: {BOTH}",
        ),
        (
            BERSERK,
            {"Angry": 1},
            ("Angry", "+2"),
            f"{GIVEN}. It is also recorded at +1: {BOTH}",
        ),
        (
            BERSERK,
            {"Brave": 3, "Angry": 0},
            ("Angry", "+2"),
            f"{GIVEN}. It is also recorded at 0: {BOTH}",
        ),
    ],
)
def test_the_sheet_shows_what_gives_a_trait_and_what_of_it_is_theirs(
    tmp_path: Path,
    entry: TakenEntry,
    kept: dict[str, int],
    shown: tuple[str, str],
    note: str,
):
    catalog = tempers(tmp_path / "pack")
    own = tuple(PersonalityTrait(name=n, score=score) for n, score in kept.items())
    now = replace(DARIUS, virtues_and_flaws=(entry,), personality_traits=own)

    def trait_row(viewer: Viewer) -> tuple[SectionView, Entry]:
        sheet = character_sheet(saga, viewer, "ch", catalog)
        assert sheet is not None
        (listed,) = (s for s in sheet.sections if s.key == "personality_traits")
        return listed, next(e for e in listed.entries if e.cells[0] == shown[0])

    with SagaReader.open(new_saga(tmp_path, replace(now, known=True))) as saga:
        # Who can't change it is told of nothing they can't do.
        _, read_only = trait_row(Viewer("ben", "player"))
        assert (read_only.cells, read_only.acts) == (shown, ())
        assert read_only.details is not None
        page = note.rindex("p. ")
        assert read_only.details.note == note[: note.index(")", page) + 1] + "."
        listed, row = trait_row(DESKTOP)
        assert row.cells == shown and row.details is not None
        assert row.details.note == note
        *changes, rolls = row.acts
        edits = [act.form for act in changes]
        assert [act.label for act in changes] == (["Edit", "Delete"] if edits else [])
        assert bool(edits) == (BOTH in note)
        if edits:
            assert isinstance(edits[0], TraitForm)
            assert edits[0].trait in own
        assert isinstance(rolls.form, TraitRollForm)
        form = rolls.form.request(saga, DESKTOP, catalog)
    assert form is not None
    trait = form.asks({}).questions[0]
    assert trait.now == shown[0]
    names = [each.cells[0] for each in listed.entries]
    assert [choice.value for choice in trait.choices] == names


def test_a_personality_roll_is_told_what_the_table_says_of_the_trait(tmp_path: Path):
    """By a column of its own if the table has words there for it, as a pack's
    may for any Trait, and by the general one if not."""
    shipped = load_definitive_edition()
    table = shipped.table_for("personality_ease_factor")
    assert table is not None
    more = {"angry": "It smarts.", "tall": 2}
    ours = replace(
        table,
        columns={**table.columns, "angry": "text", "tall": "number"},
        rows=tuple(replace(r, values={**r.values, **more}) for r in table.rows),
    )
    names = ("Angry", "Brave", "Tall", "General")
    traits = tuple(PersonalityTrait(name=name, score=1) for name in names)
    path = new_saga(tmp_path, replace(DARIUS, personality_traits=traits))
    with SagaReader.open(path) as saga:
        form = TraitRollForm(character_id="ch").request(
            saga, DESKTOP, Catalog({**shipped.entries, table.id: ours})
        )
    assert form is not None
    row = ours.lookup(6)
    assert row is not None
    notes = [form.asks({"trait": n, "ease_factor": 6}).questions[1].note for n in names]
    general = row.text("general")
    assert notes == ["It smarts.", row.text("brave"), general, general]


@pytest.mark.parametrize(
    ("kept", "trait", "answers", "left"),
    [
        # Beside one that an entry gives, only what is recorded changes.
        ({"Brave": 3, "Angry": 1}, "Angry", None, {"Brave": 3}),
        (
            {"Brave": 3, "Angry": 1},
            "Angry",
            {"score": 5},
            {"Brave": 3, "Angry": 5},
        ),
        ({"Brave": 3}, "", {"name": "Angry", "score": 3}, {"Brave": 3, "Angry": 3}),
        # Two kept under one name are one Trait here too.
        ({"Kind": 1, "Brave": 3, "kind": 2}, "kind", None, {"Brave": 3}),
        (
            {"Kind": 1, "Brave": 3, "kind": 2},
            "kind",
            {"score": 4},
            {"Brave": 3, "kind": 4},
        ),
        ({"Brave": 3, "Kind": 1}, "Kind", {"name": "BRAVE"}, "called BRAVE already"),
        ({"Brave": 3}, "", {"name": " brave", "score": 1}, "called brave already"),
    ],
)
def test_a_trait_is_added_changed_or_deleted_as_the_one_the_sheet_shows(
    tmp_path: Path,
    kept: dict[str, int],
    trait: str,
    answers: dict[str, Answer] | None,
    left: dict[str, int] | str,
):
    own = tuple(PersonalityTrait(name=n, score=score) for n, score in kept.items())
    now = replace(DARIUS, virtues_and_flaws=(BERSERK,), personality_traits=own)
    path, catalog = new_saga(tmp_path, now), load_definitive_edition()
    before = next((each for each in own if each.name == trait), None)
    if answers is None:
        assert before is not None
        form = DeleteTraitForm(character_id="ch", trait=before)
    else:
        form = TraitForm(character_id="ch", trait=before)
    with SagaReader.open(path) as saga:
        asked = form.request(saga, DESKTOP, catalog)
    assert asked is not None
    if isinstance(left, str):
        assert left in asked.asks(answers or {}).problem
        return
    assert not asked.asks(answers or {}).problem
    put = asked.build(answers or {})
    assert isinstance(put, Put)
    assert isinstance(ask(path, put, catalog=catalog), Applied)
    with SagaReader.open(path) as saga:
        saved = saga.get(Character, "ch").record
    assert {t.name: t.score for t in saved.personality_traits} == left
    assert [entry.id for entry in saved.virtues_and_flaws] == ["vf_berserk"]


@pytest.mark.parametrize(
    ("entries", "faces", "spent", "said", "most"),
    [
        ((), (9,), 0, "10", None),
        (("vf_weak_personality",), (4,), 0, "5", "Weak Personality"),
        (("vf_weak_personality",), (5,), 0, "6", "Weak Personality"),
        (("vf_weak_personality",), (9,), 0, f"10{AS_SIX}", "Weak Personality"),
        # A Confidence Point raises the roll, and the roll is still a 6.
        (("vf_weak_personality",), (5,), 1, f"9{AS_SIX}", "Weak Personality"),
        (("vf_weak_personality",), (0, 0), 0, "0", "Weak Personality"),
        # The lowest most counts, whichever was taken first.
        ((MILD, "vf_weak_personality"), (9,), 0, f"10{AS_SIX}", "Weak Personality"),
        (("vf_weak_personality", MILD), (9,), 0, f"10{AS_SIX}", "Weak Personality"),
        ((MILD,), (9,), 0, "10, counted as 9 (Mild)", "Mild"),
    ],
)
def test_an_entry_may_hold_a_personality_roll_to_a_most(
    tmp_path: Path,
    path: Path,
    entries: tuple[str, ...],
    faces: tuple[int, ...],
    spent: int,
    said: str,
    most: str | None,
):
    """DE p. 153: "treat any roll above 6 as merely 6"."""
    catalog = tempers(tmp_path / "pack")
    edited = replace(
        DARIUS,
        virtues_and_flaws=tuple(TakenEntry(id=entry) for entry in entries),
        personality_traits=(PersonalityTrait(name="Brave", score=1),),
    )
    held = Put(actor=Desk(), read=READ, record=edited, words="Changed.")
    assert isinstance(ask(path, held, catalog=catalog), Applied)
    asked = replace(BRAVE, read=RecordsRead({"ch": 2}))
    with writer_on(path, dice=Falls(*faces), catalog=catalog) as writer:
        result = writer.submit(asked).result(10)
        assert isinstance(result, Applied)
        if spent:
            spend = SpendConfidence(
                actor=Desk(),
                read=asked.read,
                character_id="ch",
                roll_id=result.roll_ids[0],
                points=spent,
            )
            result = writer.submit(spend).result(10)
            assert isinstance(result, Applied)
    (made,) = result.rolls
    total = int(said.partition("counted as ")[2].split()[0] if "," in said else said)
    assert (made.total, made.outcome) == (total, (total >= 6, total - 6))
    assert f" = {said} vs 6" in dice_line(made, "Brave +1")
    told = RollSummary.of(made, "r1")
    assert (told.total, told.most and told.most.label) == (total, most)

    heard = ask(
        path,
        replace(HEARD, read=RecordsRead({"ch": 3 if spent else 2})),
        9,
        catalog=catalog,
    )
    assert isinstance(heard, Applied)
    assert heard.rolls[0].total == 12


@pytest.mark.parametrize(
    ("wrong", "words"),
    [
        ({"grants": {"traits": [{"name": "Angry", "score": 0}]}}, "0"),
        ({"grants": {"traits": [{"name": "Angry", "score": 7}]}}, "from -6 to"),
        ({"grants": {"traits": [{"name": " ", "score": 1}]}}, "empty"),
        ({"grants": {"traits": [{"name": "{mood}", "score": 1}]}}, "blanks"),
        (
            {
                "grants": {
                    "traits": [
                        {"name": "Angry", "score": 1},
                        {"name": "angry", "score": 2},
                    ]
                }
            },
            "twice",
        ),
        ({"trait_limit": {}}, "limits nothing"),
        ({"trait_limit": {"least": 2, "most": 1}}, "least"),
        ({"trait_limit": {"most": 7}}, "from -6 to"),
        ({"trait_limit": {"least": -7}}, "from -6 to"),
        ({"trait_limit": {"most_roll": -1}}, "trait_limit.most_roll"),
    ],
)
def test_a_pack_that_gives_or_limits_traits_wrongly_is_refused(
    tmp_path: Path, wrong: dict[str, object], words: str
):
    """Each is refused as a Content pack brings it in, beside one that isn't."""
    shipped = load_definitive_edition()

    def loaded(name: str, **more: object) -> CatalogEntry | None:
        cited = {"book": "House Rules", "page": 9, "verified": False}
        entry = {**cited, **house_flaw(f"{name}:{SURLY}", "Surly", **more)}
        folder = write_content_pack(tmp_path / name, {"x.json": [entry]}, name=name)
        return load_pack(folder, base=shipped).get(f"{name}:{SURLY}")

    good = loaded(
        "good",
        grants={"traits": [{"name": "Angry", "score": 1, "or_more": True}]},
        trait_limit={"least": -3, "most_roll": 9},
        facts=[{"name": "opens", "target": "ab_magic_lore", "most_score": 1}],
        must_spend={"xp": 5, "abilities": [{"id": "ab_music"}]},
    )
    assert isinstance(good, VirtueOrFlaw)
    assert good.trait_limit == TraitLimit(least=-3, most_roll=9)
    assert [(t.name, t.score, t.or_more) for t in good.grants.traits] == [
        ("Angry", 1, True)
    ]
    with pytest.raises(CatalogError, match=words):
        loaded("wrong", **wrong)
