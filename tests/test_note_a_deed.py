"""A deed noted for a character's Reputations, at the Command seam, over the
wire and on the form that asks for one.

Books cited:
- Changing Reputations: Ars Magica Fifth Edition: Definitive Edition, pp.
  386-387
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, writer_on
from pydantic import ValidationError
from seat_permissions_kit import ANA, BEN, OTHER_SG, SG

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Applied,
    Desk,
    NoteDeed,
    RecordsRead,
    Result,
    Seat,
    SingleWriter,
)
from armarius.records import Character, Chosen, Reputation, TakenEntry
from armarius.remote.protocol import NoteDeedMsg, build_command
from armarius.rules import (
    NO_AURA,
    DeedFor,
    RuleContext,
    StartsReputation,
    held_reputations,
    note_deed,
    reputation_at,
    reputation_score,
)
from armarius.store import SagaReader

LOCAL = "table_reputation_local"
CHURCH = "table_reputation_ecclesiastical"
WISE = reputation_at(1, content="Wise", type=LOCAL, bad=False)
RASH = reputation_at(2, content="Rash", type=LOCAL, bad=True)
#: Started to take the place of Rash.
STEADY = replace(
    reputation_at(1, content="Steady", type=LOCAL, bad=False),
    replaces="Rash",
    replaces_type=LOCAL,
)
DARIUS = Character(
    id="ch", name="Darius", owner="ana", storyguide_id="sg", reputations=(WISE,)
)
#: Run from the host's own desktop.
OURS = replace(DARIUS, storyguide_id="")
HIDDEN = Character(id="hidden", name="Tremere", storyguide_id="sg")
ONE = DeedFor(content="Wise", type=LOCAL, bad=False)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(tmp_path, DARIUS, HIDDEN)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path) as single:
        for seat in ("ana", "ben"):
            single.admit(seat, "player")
        for seat in ("sg", "other"):
            single.admit(seat, "storyguide")
        yield single


def note(
    to: DeedFor | StartsReputation,
    deed: str = "Settled a quarrel",
    *,
    actor: Actor | None = None,
    who: str = "ch",
    version: int = 1,
) -> NoteDeed:
    return NoteDeed(
        actor=actor or Desk(),
        read=RecordsRead({who: version}),
        character_id=who,
        deed=deed,
        to=to,
    )


def noted(
    folder: Path, held: tuple[Reputation, ...], *deeds: DeedFor | StartsReputation
) -> tuple[dict[str, tuple[int, int]], list[str]]:
    """The score and experience of each Reputation once every deed is noted,
    and what the Diary says of them."""
    path = new_saga(folder, replace(OURS, reputations=held))
    with writer_on(path) as writer:
        for to in deeds:
            with SagaReader.open(path) as saga:
                version = saga.get(Character, "ch").version
            answer = writer.submit(note(to, version=version)).result(10)
            assert isinstance(answer, Applied), answer
    with SagaReader.open(path) as saga:
        after = saga.get(Character, "ch").record.reputations
        said = [entry.words for entry in saga.diary()]
    return {each.content: (reputation_score(each), each.xp) for each in after}, said


@pytest.mark.parametrize(
    ("actor", "who", "expected"),
    [
        (SG, "ch", "applied"),
        # The host and a storyguide who don't run them, and any player.
        (Desk(), "ch", "not permitted"),
        (ANA, "ch", "not permitted"),
        (BEN, "ch", "not permitted"),
        (OTHER_SG, "ch", "not permitted"),
        # One hidden from the asker is answered as one that isn't there.
        (ANA, "hidden", "not permitted"),
        (SG, "nobody", "not permitted"),
        (Seat("stranger"), "ch", "revoked"),
    ],
)
def test_only_a_characters_storyguide_notes_a_deed(
    path: Path, writer: SingleWriter, actor: Actor, who: str, expected: str
):
    start = StartsReputation(content="Dragon slayer", type=LOCAL, bad=False)
    if expected == "applied":
        answer: Result = writer.submit(note(ONE, actor=actor, who=who)).result(10)
        assert isinstance(answer, Applied)
        with SagaReader.open(path) as saga:
            assert saga.get(Character, who).record.reputations[0].xp == 6
        return
    for to in (ONE, start):
        asked = note(to, actor=actor, who=who)
        refused = assert_refused_unchanged(writer, path, asked)
        assert refused.reason == expected


FOR_STEADY = DeedFor(content="steady", type=LOCAL, bad=False)
GENERAL = replace(FOR_STEADY, general=True)
LOWERS = replace(FOR_STEADY, lowers_old=True)


def steady(xp: int) -> Reputation:
    return replace(STEADY, xp=xp)


@pytest.mark.parametrize(
    ("held", "deed", "after", "said"),
    [
        pytest.param(
            (WISE,),
            replace(ONE, xp=10),
            {"Wise": (2, 15)},
            "Reputation Wise gained 10 experience and rose to 2",
            id="a deed adds experience, and a score once it is paid for",
        ),
        pytest.param(
            (RASH, STEADY),
            FOR_STEADY,
            {"Rash": (2, 15), "Steady": (1, 6)},
            "Reputation Steady gained 1 experience",
            id="one that supports the new one counts to it at once",
        ),
        pytest.param(
            (RASH, STEADY),
            GENERAL,
            {"Rash": (2, 16), "Steady": (1, 5)},
            "bad Reputation Rash gained 1 experience",
            id="a general one counts to the old while it is higher",
        ),
        pytest.param(
            (RASH, steady(15)),
            GENERAL,
            {"Rash": (2, 16), "Steady": (2, 15)},
            "bad Reputation Rash gained 1 experience",
            id="and while they are level",
        ),
        pytest.param(
            (RASH, steady(30)),
            GENERAL,
            {"Rash": (2, 15), "Steady": (3, 31)},
            "Reputation Steady gained 1 experience",
            id="and then to the new one",
        ),
        pytest.param(
            (RASH, steady(49)),
            replace(LOWERS, general=True, xp=3),
            {"Rash": (1, 5), "Steady": (3, 32)},
            "bad Reputation Rash fell to 1",
            id="a rise may be given up to lower the old by 1",
        ),
        pytest.param(
            (replace(RASH, xp=7), steady(29)),
            LOWERS,
            {"Steady": (2, 15)},
            "bad Reputation Rash is gone",
            id="an old one lowered to 0 is gone",
        ),
        pytest.param(
            (RASH, steady(30)),
            replace(LOWERS, xp=45),
            {"Rash": (1, 5), "Steady": (4, 55)},
            "bad Reputation Rash fell to 1, and Steady rose to 4",
            id="one rise of two is given up",
        ),
    ],
)
def test_what_a_deed_does(
    tmp_path: Path,
    held: tuple[Reputation, ...],
    deed: DeedFor,
    after: dict[str, tuple[int, int]],
    said: str,
):
    """DE pp. 386-387."""
    found, words = noted(tmp_path, held, deed)
    assert found == after
    assert f"Darius's {said}: Settled a quarrel" in words


def test_a_new_reputation_starts_at_1_and_a_third_only_when_asked(tmp_path: Path):
    """DE pp. 386-387: most characters should have no more than two."""
    second = StartsReputation(content="Pious", type=CHURCH, bad=False)
    third = StartsReputation(content="Cruel", type=LOCAL, bad=True, beyond_most=True)
    found, words = noted(tmp_path, (WISE,), second, third)
    assert found == {"Wise": (1, 5), "Pious": (1, 5), "Cruel": (1, 5)}
    assert "Darius started the bad Reputation Cruel: Settled a quarrel" in words


@pytest.mark.parametrize(
    ("to", "deed", "words"),
    [
        (ONE, " ", "Say what they did."),
        (ONE, "x" * 501, "A deed is described in at most 500 characters."),
        (replace(ONE, xp=0), "x", "A deed's experience"),
        (replace(ONE, bad=True), "x", "Darius has no such Reputation."),
        (replace(ONE, content=" "), "x", "Darius has no such Reputation."),
        (replace(ONE, general=True), "x", "isn't replacing another"),
        (replace(ONE, lowers_old=True), "x", "isn't replacing another"),
        (LOWERS, "x", "and rise, for"),
        (
            StartsReputation(content="WISE", type=LOCAL, bad=True),
            "x",
            "They have that Reputation already.",
        ),
        (
            StartsReputation(content="Pious", type="vf_rank", bad=False),
            "x",
            "no such type of Reputation",
        ),
        (
            StartsReputation(content="Pious", type=CHURCH, bad=False),
            "x",
            "no more than 2",
        ),
    ],
)
def test_a_deed_that_cant_be_noted_changes_nothing(
    tmp_path: Path, to: DeedFor | StartsReputation, deed: str, words: str
):
    path = new_saga(tmp_path, replace(OURS, reputations=(WISE, RASH, STEADY)))
    with writer_on(path) as writer:
        refused = assert_refused_unchanged(writer, path, note(to, deed))
    assert refused.reason == "invalid"
    assert words in refused.words


def test_a_deed_over_the_wire_is_the_command_it_says():
    """A seat names no Diary words and nobody else's record, and leaves out
    nothing that says which Reputation it means."""
    asked = {
        "type": "note_deed",
        "request_id": "r-1",
        "as_role": "storyguide",
        "character_id": "ch",
        "read": {"ch": 1},
        "deed": "Settled a quarrel",
    }
    named = {"content": "Wise", "reputation_type": LOCAL, "bad": False}
    gains = {"type": "deed_for", **named}
    starts = {"type": "starts_reputation", **named}

    def built(to: Mapping[str, object]) -> object:
        return build_command(NoteDeedMsg.model_validate({**asked, "to": to}), "sg")

    more = {"general": True, "xp": 2, "lowers_old": True}
    assert built({**gains, **more}) == note(
        replace(ONE, general=True, xp=2, lowers_old=True),
        actor=Seat("sg"),
    )
    assert built({**starts, "beyond_most": True}) == note(
        StartsReputation(content="Wise", type=LOCAL, bad=False, beyond_most=True),
        actor=Seat("sg"),
    )
    for wrong in (
        {"type": "deed_for", "content": "Wise", "reputation_type": LOCAL},
        {**gains, "xp": 0},
        {**gains, "xp": 10_001},
        {**gains, "score": 3},
        {**starts, "xp": 5},
        {**starts, "content": "x" * 501},
        {**named, "type": "raises"},
    ):
        with pytest.raises(ValidationError):
            built(wrong)


def test_a_deed_for_one_an_entry_gives_starts_their_own_in_its_place():
    """DE p. 386: a Reputation a Virtue or Flaw gives grows by deeds as any
    other does. One lowered to 0 isn't given back at its old score."""
    sheep = TakenEntry(
        id="vf_black_sheep",
        choices=(
            Chosen(blank="known among", value="local"),
            Chosen(blank="reputation", value="Drunkard"),
        ),
    )
    catalog = load_definitive_edition()
    drunkard = "Drunkard, among those who respect their family"
    #: Named by what was chosen for the Flaw alone.
    sober = replace(
        reputation_at(3, content="Sober", type=LOCAL, bad=False),
        replaces="Drunkard",
        replaces_type=LOCAL,
    )

    def after(deed: DeedFor, *held: Reputation) -> list[tuple[str, int, bool]]:
        character = replace(DARIUS, virtues_and_flaws=(sheep,), reputations=held)
        context = RuleContext(
            saga=INFO, character=character, aura=NO_AURA, catalog=catalog
        )
        noted_deed = note_deed(context, deed)
        assert not noted_deed.gone
        made = replace(context, character=noted_deed.character)
        return [
            (each.content, each.line.amount, each.given_by is None)
            for each in held_reputations(made)
        ]

    bad = DeedFor(content=drunkard, type=LOCAL, bad=True, xp=15)
    assert after(bad) == [(drunkard, 3, True)]
    good = DeedFor(content="Sober", type=LOCAL, bad=False, general=True, xp=15)
    level = replace(sober, xp=15)
    assert after(good, level) == [("Sober", 2, True), (drunkard, 3, True)]
    lowers = replace(good, general=False, lowers_old=True, xp=20)
    assert after(lowers, sober) == [("Sober", 3, True), (drunkard, 1, True)]
    worn = Reputation(content=drunkard, type=LOCAL, bad=True, xp=5)
    assert after(lowers, sober, worn) == [("Sober", 3, True), (drunkard, 0, True)]
    with pytest.raises(ValueError, match="at 0 already"):
        after(lowers, sober, replace(worn, xp=0))
    good_of_that_name = replace(worn, bad=False)
    with pytest.raises(ValueError, match="a good and a bad"):
        after(bad, good_of_that_name)
