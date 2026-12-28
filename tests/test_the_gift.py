"""Whom a roll is with, and what The Gift and the entries like it add to it.

Book cited: The Gift, Ars Magica Fifth Edition: Definitive Edition, pp. 203-205
and 488-489;
Parma Magica, p. 169;
Virtues and Flaws, pp. 69, 80, 82, 86, 114, 120, 129, 136, 139, 146 and 148
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, get_args

import pytest
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
    made_up_pack,
    writer_on,
)
from rules_kit import FLAMMA, LOOK, MUNDANE, roll_made

from armarius.catalog import (
    DE_BOOK,
    BeingKind,
    CatalogError,
    Citation,
    OtherPersonIs,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    BotchDice,
    LatestRoll,
    RollEvent,
    Seat,
    SingleWriter,
    SpendConfidence,
    WithCharacter,
)
from armarius.commands.rolling import With
from armarius.records import AbilityXp, Character, Chosen, Covenant, TakenEntry
from armarius.rules import (
    OtherPerson,
    Roll,
    RuleContext,
    base_botch_dice,
    gift_line,
    other_person,
)
from armarius.rules.context import GiftExcuse
from armarius.rules.modifiers import standing
from armarius.seats import FIELDS, Field
from armarius.store import SagaReader, SagaStore

ANA = Seat("ana")
BEN = WithCharacter("ch-ben")
GIFT = TakenEntry(id="vf_the_gift")
PARMA = AbilityXp(id="ab_parma_magica", xp=5)
KINDS: tuple[BeingKind, ...] = get_args(BeingKind)
PROTECTED = GiftExcuse(
    words="protected by Parma Magica",
    citation=Citation(book=DE_BOOK, page=169, verified=True),
)


def _held(*ids: str) -> tuple[TakenEntry, ...]:
    return tuple(TakenEntry(id=f"vf_{each}") for each in ids)


def _to(entry: str, kind: BeingKind) -> TakenEntry:
    """Offensive to, or the like, chosen for that kind."""
    chosen = Chosen(blank="beings", value=kind)
    return TakenEntry(id=f"vf_{entry}_to_beings", choices=(chosen,))


def _context(*held: TakenEntry, **fields: Any) -> RuleContext:
    who = Character(id="ch-x", name="X", virtues_and_flaws=held, **fields)
    return RuleContext(
        saga=INFO, character=who, place=MUNDANE, catalog=load_definitive_edition()
    )


def _line(holder: RuleContext, other: OtherPerson) -> tuple[str, int, int] | None:
    line = gift_line(replace(holder, other=other))
    return line and (line.label, line.amount, line.citation.page)


@pytest.mark.parametrize(
    ("held", "line"),
    [
        ((), None),
        (_held("the_gift"), ("Gift", -3, 204)),
        (_held("the_gift", "blatant_gift"), ("Gift (Blatant)", -6, 120)),
        (_held("the_gift", "gentle_gift"), ("Gift (Gentle)", 0, 82)),
        (_held("magical_air"), ("Magical Air", -3, 136)),
        (_held("blatant_magical_air"), ("Magical Air (Blatant)", -6, 120)),
        (
            _held("the_gift", "blatant_magical_air"),
            ("Magical Air (Blatant)", -6, 120),
        ),
        # Neither manner of The Gift is felt without it, and a Suppressed Gift
        # still is.
        (_held("blatant_gift"), None),
        (_held("gentle_gift"), None),
        (_held("the_gift", "suppressed_gift"), ("Gift", -3, 204)),
    ],
)
def test_the_gift_adds_one_line_with_each_kind_of_being_it_bothers(
    held: tuple[TakenEntry, ...], line: tuple[str, int, int] | None
) -> None:
    """DE pp. 204-205 and 488-489: it bothers all but demons and divine beings,
    and nor does Magical Air."""
    unbothered = {
        "demons": ("demons aren't bothered", 0, 205),
        "divine_beings": ("divine beings aren't bothered", 0, 488),
    }
    holder = _context(*held)
    for kind in KINDS:
        found = _line(holder, OtherPerson(kinds=frozenset({kind})))
        if kind in unbothered and line and line[1]:
            words, amount, page = unbothered[kind]
            assert found == (f"{line[0]}, {words}", amount, page)
        else:
            assert found == line
    assert gift_line(holder) is None


@pytest.mark.parametrize(
    ("holder", "other", "line"),
    [
        ("cov-1", _context(covenant_id="cov-1"), ("Gift, used to them", 0, 204)),
        ("cov-1", _context(covenant_id="cov-2"), ("Gift", -3, 204)),
        ("cov-1", _context(GIFT, covenant_id="cov-1"), ("Gift", -3, 204)),
        # No covenant is not one they share.
        (None, _context(), ("Gift", -3, 204)),
        (None, _context(GIFT), ("Gift", -3, 204)),
        (
            None,
            _context(abilities=(PARMA,)),
            ("Gift, protected by Parma Magica", 0, 169),
        ),
        # A Parma Magica nobody learned, or that is barred (DE p. 146), is none.
        (None, _context(abilities=(replace(PARMA, xp=0),)), ("Gift", -3, 204)),
        (
            None,
            _context(*_held("suppressed_gift"), abilities=(PARMA,)),
            ("Gift", -3, 204),
        ),
        (
            None,
            _context(*_held("unaffected_by_the_gift")),
            ("Gift, unaffected by it", 0, 114),
        ),
    ],
)
def test_the_gift_is_nothing_to_whoever_is_used_to_it_or_protected(
    holder: str | None, other: RuleContext, line: tuple[str, int, int]
) -> None:
    """DE pp. 114, 169 and 204."""
    assert _line(_context(GIFT, covenant_id=holder), other_person(other)) == line


@pytest.mark.parametrize(
    ("held", "kinds"),
    [
        (_held("tough"), {"mundane_humans"}),
        (_held("faerie_blood"), {"faeries"}),
        (_held("demonic_blood"), {"demons"}),
        (_held("strong_angelic_heritage"), {"divine_beings"}),
        (_held("magical_blood", "faerie_blood"), {"magical_creatures", "faeries"}),
        # Magic, unless whoever took it says which realm (DE p. 64).
        (_held("second_sight"), {"magical_creatures"}),
        ((TakenEntry(id="vf_second_sight", realm="faerie"),), {"faeries"}),
    ],
)
def test_a_character_is_of_the_realm_a_supernatural_entry_ties_them_to(
    held: tuple[TakenEntry, ...], kinds: set[BeingKind]
) -> None:
    """DE pp. 69, 86, 139 and 148."""
    assert other_person(_context(*held)).kinds == kinds


def _flamma(*held: TakenEntry, **changed: Any) -> Character:
    return replace(FLAMMA, owner="ana", virtues_and_flaws=held, **changed)


@contextmanager
def _saga(
    path: Path, *people: Character, dice: Any, **options: Any
) -> Generator[SingleWriter]:
    """A writer for a saga where Ana plays Flamma, with a covenant kept from
    the players and one that isn't."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Covenant(id="cov-hidden", name="Hidden", known=False))
        tx.put(Covenant(id="cov-known", name="Known", known=True))
        for each in people:
            tx.put(each)
    with writer_on(path, dice=dice, **options) as single:
        single.admit("ana", "player")
        yield single


def _added(made: Roll) -> list[tuple[str, int]]:
    return [(line.label, line.amount) for line in made.lines if line.for_other_person]


@pytest.mark.parametrize(
    ("held", "with_whom", "added"),
    [
        (_held("feral_scent"), "animals", [("Feral Scent", -1)]),
        (_held("weak_personality"), "demons", [("Weak Personality", -1)]),
        (
            (
                TakenEntry(
                    id="vf_manifest_sin",
                    choices=(Chosen(blank="sin", value="Pride"),),
                ),
            ),
            "mundane_humans",
            [("Manifest Sin (Pride)", -1)],
        ),
        (
            _held("familiarity_with_the_fae"),
            "faeries",
            [("Familiarity with the Fae", 2)],
        ),
        (_held("familiarity_with_the_fae"), "animals", []),
        ((_to("offensive", "animals"),), "animals", [("Offensive to Animals", -3)]),
        ((_to("alluring", "animals"),), "animals", [("Alluring to Animals", 3)]),
        ((_to("offensive", "animals"),), "faeries", []),
        # Being inoffensive takes The Gift away, and no other penalty (DE p. 86).
        (
            (GIFT, _to("inoffensive", "animals"), *_held("feral_scent")),
            "animals",
            [("Feral Scent", -1), ("Gift, inoffensive to them", 0)],
        ),
        # Nor does what keeps The Gift off keep off any of the others.
        (
            (GIFT, _to("unbearable", "demons")),
            "demons",
            [("Gift, demons aren't bothered", 0), ("Unbearable to Demons", -3)],
        ),
        (
            (GIFT, _to("offensive", "divine_beings")),
            "divine_beings",
            [
                ("Gift, divine beings aren't bothered", 0),
                ("Offensive to Divine Beings", -3),
            ],
        ),
        (
            (
                GIFT,
                _to("offensive", "mundane_humans"),
                _to("unbearable", "mundane_humans"),
            ),
            WithCharacter("ch-unaffected"),
            [
                ("Gift, unaffected by it", 0),
                ("Offensive to Mundane Humans", -3),
                ("Unbearable to Mundane Humans", -3),
            ],
        ),
        (
            (
                *_held("the_gift", "gentle_gift"),
                _to("offensive", "animals"),
            ),
            "animals",
            [("Gift (Gentle)", 0), ("Offensive to Animals", -3)],
        ),
        # Parma Magica keeps off The Gift and the allure, and no offence.
        (
            (
                GIFT,
                _to("alluring", "magical_creatures"),
                _to("offensive", "magical_creatures"),
            ),
            BEN,
            [
                ("Gift, protected by Parma Magica", 0),
                ("Offensive to Magical Creatures", -3),
            ],
        ),
        (
            (_to("alluring", "magical_creatures"),),
            WithCharacter("ch-magical"),
            [("Alluring to Magical Beings", 3)],
        ),
        # It can affect a Hermetic magus, who isn't a magical being to any other.
        (
            (
                _to("alluring", "magical_creatures"),
                _to("offensive", "magical_creatures"),
            ),
            WithCharacter("ch-magus"),
            [("Alluring to Magical Beings", 3)],
        ),
        (
            (_to("alluring", "magical_creatures"),),
            WithCharacter("ch-wary-magus"),
            [],
        ),
        ((_to("alluring", "faeries"),), WithCharacter("ch-magus"), []),
        # The Gift alone makes no magus, nor does training without it.
        ((_to("alluring", "magical_creatures"),), WithCharacter("ch-gifted"), []),
        ((_to("alluring", "magical_creatures"),), WithCharacter("ch-taught"), []),
    ],
)
def test_what_a_character_holds_counts_only_with_whom_it_names(
    path: Path,
    held: tuple[TakenEntry, ...],
    with_whom: With,
    added: list[tuple[str, int]],
) -> None:
    """DE pp. 69, 80, 86, 114, 129, 136, 139, 148 and 153: each is a line of the roll,
    and none is there when nobody is named. The allure is only for Presence and
    Communication."""
    blood = _held("magical_blood")
    ben = Character(
        id="ch-ben", name="Ben", virtues_and_flaws=blood, abilities=(PARMA,)
    )
    magical = Character(id="ch-magical", name="Cy", virtues_and_flaws=blood)
    unaffected = Character(
        id="ch-unaffected",
        name="Una",
        virtues_and_flaws=_held("unaffected_by_the_gift"),
    )
    magus = Character(
        id="ch-magus",
        name="Mus",
        virtues_and_flaws=_held("the_gift", "hermetic_magus"),
    )
    wary = replace(magus, id="ch-wary-magus", abilities=(PARMA,))
    gifted = replace(magus, id="ch-gifted", virtues_and_flaws=(GIFT,))
    taught = replace(magus, id="ch-taught", virtues_and_flaws=_held("hermetic_magus"))
    people = (
        *(_flamma(*held), ben, magical, unaffected),
        *(magus, wary, gifted, taught),
    )
    unallured = [line for line in added if not line[0].startswith("Alluring")]
    with _saga(path, *people, dice=Falls(*[5] * 6)) as writer:
        for characteristic, lines in (
            ("presence", added),
            ("communication", added),
            ("stamina", unallured),
        ):
            asked = replace(LOOK, characteristic=characteristic)
            plain, _ = roll_made(writer, asked)
            made, _ = roll_made(writer, replace(asked, with_whom=with_whom))
            assert sorted(_added(made)) == sorted(lines)
            assert _added(plain) == []
            assert made.total == plain.total + sum(amount for _, amount in lines)


@pytest.mark.parametrize(
    ("with_whom", "words"),
    [
        (WithCharacter("ch-unseen"), "There is no such character to make"),
        (WithCharacter("ch-nobody"), "There is no such character to make"),
        (WithCharacter("cov-hidden"), "There is no such character to make"),
        (WithCharacter("cov-known"), "There is no such character to make"),
        (WithCharacter("ch-flamma"), "can't make a roll with themselves"),
        ("ghosts", "with a character or a kind of being"),
        (5, "with a character or a kind of being"),
    ],
)
def test_a_roll_with_whoever_isnt_there_to_its_asker_is_refused(
    path: Path, with_whom: Any, words: str
) -> None:
    """One Ana can't read gets the words one that isn't there does, from the
    roll and from its base botch dice."""
    unseen = Character(id="ch-unseen", name="Unseen", known=False)
    asked = replace(LOOK, actor=ANA, with_whom=with_whom)
    dice = Falls(5)
    with (
        _saga(path, _flamma(GIFT), unseen, dice=dice) as writer,
        SagaReader.open(path) as saga,
    ):
        answers = [
            assert_refused_unchanged(
                writer, path, each, reason="invalid", match=words, dice=dice
            )
            for each in (asked, lambda: writer.base_botch_dice(asked, saga))
        ]
        assert answers[0] == answers[1]
        assert "nseen" not in answers[0].words
        if with_whom == WithCharacter("ch-unseen"):
            roll_made(writer, replace(asked, actor=LOOK.actor))


def test_a_player_isnt_told_a_reason_they_cant_read(path: Path) -> None:
    """The covenant both live in is kept from Ana, so the line is 0 and doesn't
    say why."""
    flamma = _flamma(GIFT, covenant_id="cov-hidden")
    ben = Character(id="ch-ben", name="Ben", known=True, covenant_id="cov-hidden")
    asked = replace(LOOK, with_whom=BEN)
    with _saga(path, flamma, ben, dice=Falls(5, 5)) as writer:
        players, _ = roll_made(writer, replace(asked, actor=ANA))
        storyguides, _ = roll_made(writer, asked)
    assert _added(players) == [("Gift, doesn't affect them", 0)]
    assert _added(storyguides) == [("Gift, used to them", 0)]


def test_a_hidden_nature_is_in_no_line_or_total_its_asker_is_answered_with(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ben's faerie blood is kept from Ana here. Their answer, the roll once
    Confidence is spent on it and the roll read again all leave it out, and
    whoever hears of rolls on the host has it."""
    hidden = Field("storyguide")
    monkeypatch.setitem(FIELDS[Character].fields, "virtues_and_flaws", hidden)
    offensive = _to("offensive", "faeries")
    flamma = _flamma(GIFT, offensive, confidence_gained=3)
    ben = Character(
        id="ch-ben", name="Ben", known=True, virtues_and_flaws=_held("faerie_blood")
    )
    asked = replace(LOOK, actor=ANA, with_whom=BEN, request_id="r1")
    with _saga(path, flamma, ben, dice=Falls(5)) as writer:
        heard: list[RollEvent] = []
        writer.on_roll(heard.append)
        made, roll_id = roll_made(writer, asked)
        with SagaReader.open(path) as saga:
            base = writer.base_botch_dice(asked, saga)
        spend = SpendConfidence(
            actor=ANA,
            read=asked.read,
            character_id="ch-flamma",
            roll_id=roll_id,
            points=1,
        )
        spent = writer.submit(spend).result(10)
        again = writer.submit(
            LatestRoll(actor=ANA, character_id="ch-flamma", roll_request_id="r1")
        ).result(10)
    whole = heard[0].roll
    assert isinstance(base, BotchDice)
    # How many are thrown would tell it, so nothing of Ben's changes them.
    for each in (made, whole):
        assert base.lines == base_botch_dice(each.breakdown, adjustment=0) != ()
    assert _added(made) == [("Gift", -3)]
    assert _added(whole) == [("Gift", -3), ("Offensive to Faeries", -3)]
    assert made.total == whole.total + 3
    assert made.outcome and made.outcome.margin == made.total
    amended = replace(made, confidence_points=1)
    assert isinstance(spent, Applied) and isinstance(again, Applied)
    assert spent.rolls == again.rolls == (amended,)
    assert heard[-1].roll == replace(whole, confidence_points=1)


@pytest.mark.parametrize(
    ("whole", "read", "line"),
    [
        # Said in full, the -3 would tell that they have The Gift.
        (
            {"has_the_gift": True, "covenant_id": "cov-1"},
            {"covenant_id": "cov-1"},
            None,
        ),
        # What protects whoever has it comes before what a hidden part of them
        # could make untrue.
        (
            {"has_the_gift": True, "covenant_id": "cov-1", "protections": (PROTECTED,)},
            {"covenant_id": "cov-1", "protections": (PROTECTED,)},
            ("Gift, protected by Parma Magica", 0, 169),
        ),
        # Another reason in its place would tell that something bars them from it.
        (
            {"covenant_id": "cov-1"},
            {"covenant_id": "cov-1", "protections": (PROTECTED,)},
            ("Gift, protected by Parma Magica", 0, 169),
        ),
        # The first reason they can read is the one they are told.
        (
            {"kinds": frozenset({"demons"}), "covenant_id": "cov-1"},
            {"covenant_id": "cov-1"},
            ("Gift, used to them", 0, 204),
        ),
    ],
)
def test_the_gifts_line_gives_away_nothing_read_from_the_whole_record(
    whole: dict[str, Any], read: dict[str, Any], line: tuple[str, int, int] | None
) -> None:
    human: dict[str, Any] = {"kinds": frozenset({"mundane_humans"})}
    other = OtherPerson(**{**human, **whole}, as_read=OtherPerson(**human, **read))
    assert _line(_context(GIFT, covenant_id="cov-1"), other) == line


@pytest.mark.parametrize("is_a", ["faeries", "mundane_humans"])
def test_a_claim_is_refused_only_for_what_its_asker_can_read(
    tmp_path: Path, path: Path, monkeypatch: pytest.MonkeyPatch, is_a: BeingKind
) -> None:
    """The dance adds nothing past 3. Whether the first 3 is there turns on
    Ben's faerie blood, so an answer to the claim that went by it would tell Ana
    of it, whether it refused what looks right to them or the other way."""
    hidden = Field("storyguide")
    monkeypatch.setitem(FIELDS[Character].fields, "virtues_and_flaws", hidden)
    capped = {"total": "characteristic", "target": "presence", "most_score": 3}
    kind = {"kind": "other_person", "is_a": is_a}
    dance = {"kind": "circumstance", "circumstance": "dance"}
    odd = {
        "id": "vf_odd",
        "kind": "virtue",
        "name": "Odd",
        "size": "minor",
        "category": "general",
        "modifiers": [
            {**capped, "amount": 3, "when": kind},
            {**capped, "amount": 1, "when": dance},
        ],
    }
    pack = made_up_pack(tmp_path / "p", odd, base=load_definitive_edition())
    ben = Character(
        id="ch-ben", name="Ben", known=True, virtues_and_flaws=_held("faerie_blood")
    )
    asked = replace(
        LOOK,
        actor=ANA,
        characteristic="presence",
        with_whom=BEN,
        claimed_circumstances=("dance",),
    )
    with (
        _saga(path, _flamma(*_held("odd")), ben, dice=Falls(5), catalog=pack) as writer,
        SagaReader.open(path) as saga,
    ):
        if is_a == "mundane_humans":
            for each in (asked, lambda: writer.base_botch_dice(asked, saga)):
                assert_refused_unchanged(
                    writer, path, each, reason="invalid", match="changes nothing"
                )
            return
        made, _ = roll_made(writer, asked)
        assert isinstance(writer.base_botch_dice(asked, saga), BotchDice)
    assert ("Odd", 1) in [(line.label, line.amount) for line in made.lines]
    assert _added(made) == []


def test_a_pack_may_give_the_gift_to_some_and_say_once_how_it_is_felt(
    tmp_path: Path,
) -> None:
    odd = {
        "id": "vf_odd",
        "kind": "virtue",
        "name": "Odd",
        "size": "minor",
        "category": "general",
        "facts": [
            {
                "name": "has_the_gift",
                "when": {"kind": "character_type", "type": "companion"},
            },
            {"name": "felt_as", "manner": "the_gift", "amount": -3},
        ],
    }
    pack = made_up_pack(tmp_path / "p", odd, base=load_definitive_edition())
    human = OtherPerson(kinds=frozenset({"mundane_humans"}))
    companion = replace(_context(*_held("odd"), type="companion"), catalog=pack)
    grog = replace(_context(*_held("odd"), type="grog"), catalog=pack)
    assert _line(companion, human) == ("Gift", -3, 204)
    assert _line(grog, human) is None


def test_allure_is_kept_off_by_a_parma_magica_its_asker_can_read() -> None:
    """DE p. 69. That something bars them from it is for whoever can read that."""
    kinds: frozenset[BeingKind] = frozenset({"magical_creatures"})
    allure = OtherPersonIs(is_a="magical_creatures", parma_protects=True)
    for whole, read, stands in (
        (False, False, "met"),
        (True, False, "lacking"),
        (False, True, "lacking"),
    ):
        as_read = OtherPerson(kinds=kinds, has_parma=read)
        other = OtherPerson(kinds=kinds, has_parma=whole, as_read=as_read)
        assert standing(allure, replace(_context(), other=other)) == stands


def test_allure_tells_nobody_of_a_training_they_cant_read() -> None:
    """DE p. 69: it can affect Hermetic magi."""
    allure = OtherPersonIs(is_a="magical_creatures", or_trained_in="hermetic_magic")
    human = OtherPerson(kinds=frozenset({"mundane_humans"}))
    magus = replace(human, trained_in=frozenset({"hermetic_magic"}))
    for whole, read, stands in (
        (magus, magus, "met"),
        (magus, human, "lacking"),
        (human, magus, "lacking"),
    ):
        other = replace(whole, as_read=read)
        assert standing(allure, replace(_context(), other=other)) == stands


def test_brutal_artist_takes_3_with_a_magus_of_house_jerbiton_alone(
    path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DE p. 121. The players' answer leaves the line out while Ben's House is
    kept from them, and has it once it isn't."""
    ben = Character(id="ch-ben", name="Ben", known=True, house="house_jerbiton")
    gus = replace(ben, id="ch-gus", name="Gus", house="house_flambeau")
    nobody = replace(ben, id="ch-non", name="Non", house=None)
    people = _flamma(*_held("brutal_artist")), ben, gus, nobody
    line = [("Brutal Artist", -3)]
    asked = replace(LOOK, with_whom=BEN)
    with _saga(path, *people, dice=Falls(*[5] * 6)) as writer:
        for whom in ("ch-gus", "ch-non"):
            other = replace(asked, with_whom=WithCharacter(whom))
            assert _added(roll_made(writer, other)[0]) == []
        assert _added(roll_made(writer, replace(asked, actor=ANA))[0]) == line
        hidden = Field("storyguide")
        monkeypatch.setitem(FIELDS[Character].fields, "house", hidden)
        players, _ = roll_made(writer, replace(asked, actor=ANA))
        storyguides, _ = roll_made(writer, asked)
    assert (_added(players), _added(storyguides)) == ([], line)
    assert players.total == storyguides.total + 3


def test_a_condition_on_a_house_tells_nobody_of_one_they_cant_read() -> None:
    jerbiton = OtherPersonIs(of_house="house_jerbiton")
    human = OtherPerson(kinds=frozenset({"mundane_humans"}))
    member = replace(human, house="house_jerbiton")
    for whole, read, stands in (
        (member, member, "met"),
        (member, human, "lacking"),
        (human, member, "lacking"),
        (member, None, "met"),
    ):
        other = replace(whole, as_read=read)
        assert standing(jerbiton, replace(_context(), other=other)) == stands


@pytest.mark.parametrize(
    "circumstance",
    [
        "social_interaction",
        "influencing_animals",
        "influencing_faeries",
        "influencing_magical_beings",
        "social_interaction_with_faeries",
        "social_with_jerbiton_magi",
    ],
)
def test_a_pack_cant_claim_whom_a_roll_is_with_as_a_circumstance(
    tmp_path: Path, circumstance: str
) -> None:
    def entry(named: str) -> dict[str, Any]:
        when = {"kind": "circumstance", "circumstance": named}
        return {
            "id": "vf_odd",
            "kind": "virtue",
            "name": "Odd",
            "size": "minor",
            "category": "general",
            "modifiers": [{"total": "every_roll", "amount": 1, "when": when}],
        }

    made_up_pack(tmp_path / "kept", entry("social_in_their_community"))
    with pytest.raises(CatalogError, match="other_person"):
        made_up_pack(tmp_path / "gone", entry(circumstance))
