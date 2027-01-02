"""A character's Conditions at the Command seam: who may change them, what is
refused, and when the date clears one."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, Literal

import pytest
from conftest import Falls, assert_refused_unchanged, new_saga, writer_on
from seat_kit import (
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_json,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)
from seat_permissions_kit import (
    ANA,
    ANAS,
    BEN,
    BENS,
    HIDDEN,
    KNOWN,
    MAKING,
    OPEN,
    OTHER_SG,
    POOLED,
    SEEDED,
    SG,
    outcome,
    put,
)

from armarius.calendarium import last_night, season_of
from armarius.commands import (
    Actor,
    AddCondition,
    Advance,
    AdvanceSeason,
    Applied,
    Create,
    DeleteCondition,
    Desk,
    EditCondition,
    EveryCondition,
    FatigueMarks,
    Move,
    OwnCondition,
    Put,
    RecordsRead,
    RefusedFor,
    RollAbility,
    Seat,
    SetConditions,
    SetDate,
    SingleWriter,
    UndoAdvance,
    WholeSaga,
)
from armarius.commands.dates import DUE_SOURCES
from armarius.commands.due import Due, Outcome, Working
from armarius.diary_lines import DiaryLine
from armarius.records import (
    MOST_CONDITION_NAME,
    MOST_CONDITION_NOTE,
    MOST_CONDITIONS,
    Character,
    Condition,
    SagaDate,
    SagaInfo,
    TakenEntry,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.secure import SecureChannel
from armarius.rules import NO_AURA
from armarius.store import SagaReader, SagaReads, SagaStore
from armarius.store.transfer import export_saga, import_saga


@contextmanager
def seated(path: Path) -> Generator[SingleWriter]:
    with writer_on(path) as writer:
        for player in ("ana", "ben"):
            writer.admit(player, "player")
        for storyguide in ("sg", "other"):
            writer.admit(storyguide, "storyguide")
        yield writer


def day(month: int, of_month: int, *, night: bool = False, year: int = 1220):
    return SagaDate(year=year, month=month, day=of_month, night=night)


def of(path: Path, character_id: str) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, character_id).record


def add(actor: Actor, who: str, name: str = "Blinded", note: str = "") -> AddCondition:
    read = RecordsRead({who: SEEDED})
    return AddCondition(actor=actor, read=read, character_id=who, name=name, note=note)


BLINDED = Condition(id="c-1", name="Blinded")
RIDING = FatigueMarks(travelling_hard=True)
LAMED = Condition(id="c-2", name="Lamed", note="Fell.", last_day=day(3, 9))


@pytest.mark.parametrize(
    ("actor", "who", "expected"),
    [
        (ANA, "anas", "applied"),
        (ANA, "pooled", "applied"),
        (SG, "anas", "applied"),
        (SG, "bens", "applied"),
        (Desk(), "anas", "applied"),
        (BEN, "anas", "not permitted"),
        (ANA, "open", "not permitted"),
        (OTHER_SG, "bens", "not permitted"),
        # Hidden, absent and no character, answered alike.
        (ANA, "unseen", "not permitted"),
        (ANA, "nobody", "not permitted"),
        (SG, "known", "not permitted"),
        (Seat("stranger"), "anas", "revoked"),
    ],
)
def test_who_may_add_edit_and_delete_whose_conditions(
    tmp_path: Path, actor: Actor, who: str, expected: Literal["applied"] | RefusedFor
):
    people = [replace(c, conditions=(BLINDED,)) for c in (ANAS, BENS, OPEN, POOLED)]
    hidden = Character(id="unseen", name="Tremere", conditions=(BLINDED,))
    path = new_saga(tmp_path, KNOWN, HIDDEN, *people, hidden)
    with seated(path) as writer:
        read = RecordsRead({who: SEEDED})
        edited = EditCondition(
            actor=actor, read=read, character_id=who, condition_id="c-1", name="Dazed"
        )
        for version, asked in enumerate(
            (
                add(actor, who, " Turned\n to stone ", note=" Until kissed. "),
                edited,
                DeleteCondition(
                    actor=actor, read=read, character_id=who, condition_id="c-1"
                ),
                SetConditions(
                    actor=actor,
                    read=read,
                    character_id=who,
                    conditions=EveryCondition(marks=RIDING),
                ),
            ),
            SEEDED,
        ):
            if expected != "applied":
                refused = assert_refused_unchanged(writer, path, asked, reason=expected)
                elsewhere = replace(
                    asked, character_id="absent", read=RecordsRead({"absent": SEEDED})
                )
                none_such = assert_refused_unchanged(writer, path, elsewhere)
                if who in ("unseen", "nobody", "known"):
                    assert refused == none_such
                continue
            asked = replace(asked, read=RecordsRead({who: version}))
            assert outcome(writer.submit(asked).result(10)) == "applied"
    if expected != "applied":
        return
    assert of(path, who).conditions == ()
    assert of(path, who).travelling_hard
    name = of(path, who).name
    with SagaReader.open(path) as saga:
        entries = saga.diary()
    seat = actor.id if isinstance(actor, Seat) else ""
    assert [(entry.actor, entry.words) for entry in entries[:3]] == [
        (seat, f"{name} gained the Condition Turned to stone."),
        (seat, f"{name}'s Condition Blinded was changed, and is called Dazed."),
        (seat, f"{name}'s Condition Dazed was removed."),
    ]
    assert "Turned to stone was removed" in entries[3].words


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ({"name": " \n "}, "name must not be empty"),
        ({"name": "x" * (MOST_CONDITION_NAME + 1)}, "name is too long"),
        ({"note": "x" * (MOST_CONDITION_NOTE + 1)}, "note is too long"),
        ({"last_day": day(3, 9, night=True)}, "a day, not a night"),
    ],
)
def test_a_condition_that_cant_be_kept_is_refused(
    tmp_path: Path, said: dict[str, Any], words: str
):
    path = new_saga(tmp_path, KNOWN, HIDDEN, replace(ANAS, conditions=(BLINDED,)))
    asked = replace(add(ANA, "anas"), **said)
    edit = EditCondition(
        actor=ANA,
        read=asked.read,
        character_id="anas",
        condition_id="c-1",
        name=asked.name,
        note=asked.note,
        last_day=asked.last_day,
    )
    with seated(path) as writer:
        for each in (asked, edit):
            assert_refused_unchanged(writer, path, each, reason="invalid", match=words)


def holder(**changed: Any) -> Character:
    """Someone with a state to be in, Reserves to draw on and two Conditions."""
    held = tuple(
        TakenEntry(id=each, copy_id=each)
        for each in ("vf_berserk", "vf_reserves_of_strength")
    )
    return replace(ANAS, virtues_and_flaws=held, conditions=(BLINDED, LAMED), **changed)


def every(conditions: EveryCondition, version: int = SEEDED) -> SetConditions:
    read = RecordsRead({"anas": version})
    return SetConditions(
        actor=ANA, read=read, character_id="anas", conditions=conditions
    )


def test_every_condition_is_changed_as_one(tmp_path: Path):
    path = new_saga(tmp_path, KNOWN, HIDDEN, holder())
    wanted = EveryCondition(
        marks=RIDING,
        states=("berserk",),
        reserves_on=True,
        own=(
            OwnCondition(id="c-1", name="Dazzled"),
            OwnCondition(name="Turned\n to stone ", note=" Until kissed. "),
        ),
    )
    with seated(path) as writer:
        assert outcome(writer.submit(every(wanted)).result(10)) == "applied"
        after = of(path, "anas")
        dazzled, stone = after.conditions
        assert (after.travelling_hard, after.states) == (True, ("berserk",))
        assert after.reserves_on
        assert dazzled == Condition(id="c-1", name="Dazzled")
        assert (stone.name, stone.note) == ("Turned to stone", "Until kissed.")
        assert stone.id not in ("", "c-1")
        with SagaReader.open(path) as saga:
            (entry,) = saga.diary()
        for part in ("Berserk was switched on", "Lamed was removed", "drew on"):
            assert part in entry.words
        kept = EveryCondition.of(after)
        off = every(replace(kept, reserves_on=False), version=SEEDED + 1)
        assert_refused_unchanged(writer, path, off, match="two Fatigue rolls")


@pytest.mark.parametrize(
    ("held", "asked", "said"),
    [
        ({}, {"states": ("guardian_angel",)}, "lets them be in that state"),
        ({}, {"own": (OwnCondition(id="c-9", name="Lost"),)}, "Condition"),
        ({}, {"own": (OwnCondition(id="c-1", name="A"),) * 2}, "duplicate"),
        ({"long_term_fatigue": 5}, {"reserves_on": True}, "is Unconscious"),
        ({"dead_on": day(3, 1), "death_cause": "injury"}, {}, "is dead"),
    ],
)
def test_one_thing_refused_changes_none_of_their_conditions(
    tmp_path: Path, held: dict[str, Any], asked: dict[str, Any], said: str
):
    path = new_saga(tmp_path, KNOWN, HIDDEN, holder(**held))
    with seated(path) as writer:
        wanted = every(EveryCondition(marks=RIDING, **asked))
        assert_refused_unchanged(writer, path, wanted, match=said)


def test_one_too_many_one_not_held_and_one_in_creation_are_refused(tmp_path: Path):
    full = tuple(Condition(id=f"c-{n}", name="Hexed") for n in range(MOST_CONDITIONS))
    path = new_saga(
        tmp_path,
        KNOWN,
        HIDDEN,
        replace(ANAS, conditions=full),
        replace(MAKING, conditions=(BLINDED,)),
    )
    both = RecordsRead({"anas": SEEDED, "making": SEEDED})
    with seated(path) as writer:
        for asked, words in (
            (add(ANA, "anas"), f"at most {MOST_CONDITIONS}"),
            (_edit("anas", "elsewhere"), "no longer has that Condition"),
            (_delete("anas", "elsewhere"), "no longer has that Condition"),
            (add(ANA, "making"), "In Creation"),
            (_edit("making", "c-1"), "In Creation"),
            (_delete("making", "c-1"), "In Creation"),
            (replace(add(ANA, "anas"), read=RecordsRead({})), "wasn't read"),
            # Another's id would keep the Diary line from her storyguide.
            (replace(_delete("anas", "c-0"), read=both), "nobody else"),
        ):
            assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)
        gone = _delete("anas", "c-0")
        assert outcome(writer.submit(gone).result(10)) == "applied"
        assert_refused_unchanged(writer, path, gone, reason="stale")


def _edit(who: str, which: str) -> EditCondition:
    read = RecordsRead({who: SEEDED})
    return EditCondition(
        actor=ANA, read=read, character_id=who, condition_id=which, name="Dazed"
    )


def _delete(who: str, which: str) -> DeleteCondition:
    read = RecordsRead({who: SEEDED})
    return DeleteCondition(actor=ANA, read=read, character_id=who, condition_id=which)


def test_no_edit_of_the_character_changes_a_condition(tmp_path: Path):
    held = replace(ANAS, conditions=(BLINDED, LAMED))
    path = new_saga(tmp_path, KNOWN, HIDDEN, held)
    seen = replace(ANAS, covenant_id=None, conditions=(BLINDED,))
    new = Character(id="", name="New", conditions=(LAMED,))
    asked = Put(
        actor=ANA, read=RecordsRead({"anas": SEEDED}), record=seen, words="Changed."
    )
    with seated(path) as writer:
        assert_refused_unchanged(
            writer, path, asked, reason="invalid", match="conditions"
        )
        own = replace(new, owner="ana", play_state="In Creation")
        by_player = Create(actor=ANA, record=own, words="Made.")
        assert_refused_unchanged(
            writer, path, by_player, reason="invalid", match="conditions"
        )
        assert outcome(put(writer, SG, ANAS, SEEDED)) == "applied"
        assert of(path, "anas").conditions == held.conditions
        made = Create(actor=Desk(), record=new, words="Made.")
        done = writer.submit(made).result(10)
    assert isinstance(done, Applied) and done.created_id
    assert of(path, done.created_id).conditions == ()


@pytest.fixture(name="dated")
def dated_fixture(tmp_path: Path) -> Path:
    """The morning of 1 March 1220, with one who has Conditions that end."""
    until = {"a": day(3, 9), "b": day(3, 9), "c": day(3, 20), "d": None}
    held = tuple(Condition(id=k, name=k.upper(), last_day=v) for k, v in until.items())
    making = replace(MAKING, conditions=held)
    return new_saga(
        tmp_path,
        Character(id="ann", name="Ann", conditions=held),
        Character(id="bob", name="Bob", conditions=held[:1]),
        making,
        info=SagaInfo(name="Durenmar", date=day(3, 1)),
    )


def left(path: Path, who: str = "ann") -> str:
    return "".join(held.name for held in of(path, who).conditions)


def move(
    writer: SingleWriter, path: Path, target: SagaDate, by: type[Advance | SetDate]
) -> Move:
    with SagaReader.open(path) as saga:
        read = WholeSaga(saga.change_counter)
    done = writer.submit(by(actor=Desk(), read=read, target=target)).result(10)
    assert isinstance(done, Applied) and done.move
    return done.move


def test_the_date_clears_a_condition_the_morning_after_its_last_day(dated: Path):
    before = [of(dated, who).conditions for who in ("ann", "bob")]
    with writer_on(dated) as writer:
        assert move(writer, dated, day(3, 9, night=True), Advance).worked == ()
        assert left(dated) == "ABCD"

        cleared = move(writer, dated, day(3, 25), Advance)
        assert [(each.date, each.words) for each in cleared.worked] == [
            (day(3, 10), "Ann no longer has the Conditions A and B."),
            (day(3, 10), "Bob no longer has the Condition A."),
            (day(3, 21), "Ann no longer has the Condition C."),
        ]
        assert (cleared.reached, cleared.stopped) == (day(3, 25), "target")
        assert (left(dated), left(dated, "bob")) == ("D", "")
        assert left(dated, MAKING.id) == "ABCD"

        assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
        assert [of(dated, who).conditions for who in ("ann", "bob")] == before


def test_a_last_day_already_past_is_kept_until_the_date_next_advances(dated: Path):
    with writer_on(dated) as writer:
        # On the night of a last day, only one that ended before it clears.
        assert move(writer, dated, day(3, 9), SetDate).worked == ()
        early = replace(add(Desk(), "bob", "Y"), last_day=day(3, 1))
        assert isinstance(writer.submit(early).result(10), Applied)
        assert len(move(writer, dated, day(3, 9, night=True), Advance).worked) == 1
        assert left(dated, "bob") == "A"

        assert move(writer, dated, day(3, 25), SetDate).worked == ()
        assert left(dated) == "ABCD"
        with SagaReader.open(dated) as saga:
            read = RecordsRead({"bob": saga.get(Character, "bob").version})
        late = replace(add(Desk(), "bob", "Z"), read=read, last_day=day(1, 1))
        assert isinstance(writer.submit(late).result(10), Applied)

        cleared = move(writer, dated, day(3, 26), Advance).worked
        # By character, though Bob's ended first.
        assert [(each.date, each.words) for each in cleared] == [
            (day(3, 25), "Ann no longer has the Conditions A, B and C."),
            (day(3, 25), "Bob no longer has the Conditions A and Z."),
        ]
        assert (left(dated), left(dated, "bob")) == ("D", "")


@pytest.mark.parametrize("start", [day(3, 1), day(3, 10), day(3, 25)])
def test_what_else_is_due_the_morning_they_clear_comes_first(
    dated: Path, start: SagaDate
):
    """However long ago the last day was."""

    def rises(saga: SagaReads, _: SagaDate, __: object) -> Due | None:
        bob = saga.get(Character, "bob").record

        def work(working: Working) -> Outcome:
            working.put(replace(bob, concept="Risen."))
            return Outcome(DiaryLine("Bob rises.", "condition"))

        due = Due(when=max(start, day(3, 10)), record_id="bob", work=work)
        return None if bob.concept else due

    with writer_on(dated) as writer:
        if start != day(3, 1):
            move(writer, dated, start, SetDate)
        with SagaReader.open(dated) as saga:
            read = WholeSaga(saga.change_counter)
        asked = AdvanceSeason(actor=Desk(), read=read, sources=(rises, *DUE_SOURCES))
        done = writer.submit(asked).result(10)
    assert isinstance(done, Applied) and done.move
    first, second, *_ = done.move.worked
    assert first.words == "Bob rises."
    assert second.words.startswith("Ann no longer has the Conditions A")
    assert first.date == second.date == max(start, day(3, 10))
    assert left(dated) == "D"


def test_fatigue_passes_before_a_condition_clears_at_the_same_moment(tmp_path: Path):
    path = new_saga(
        tmp_path,
        Character(id="ann", name="Ann", conditions=(LAMED,)),
        Character(id="bob", name="Bob", short_term_fatigue=1),
        info=SagaInfo(name="Durenmar", date=day(3, 25)),
    )
    with writer_on(path) as writer:
        worked = move(writer, path, day(3, 26), Advance).worked
    assert [(each.date, each.words) for each in worked] == [
        (day(3, 25), "Bob's Short-Term Fatigue passed. They are Fresh."),
        (day(3, 25), "Ann no longer has the Condition Lamed."),
    ]


def test_one_until_a_seasons_last_day_clears_as_the_next_season_begins(
    tmp_path: Path,
):
    info = SagaInfo(name="Durenmar", date=day(3, 1))
    ends = last_night(season_of(info.date))
    held = replace(LAMED, last_day=replace(ends, night=False))
    path = new_saga(
        tmp_path, Character(id="ann", name="Ann", conditions=(held,)), info=info
    )
    with writer_on(path) as writer:
        with SagaReader.open(path) as saga:
            read = WholeSaga(saga.change_counter)
        done = writer.submit(AdvanceSeason(actor=Desk(), read=read)).result(10)
        assert isinstance(done, Applied) and done.move
        assert [each.date for each in done.move.worked] == [done.move.reached]
    assert of(path, "ann").conditions == ()


def test_a_condition_until_the_calendars_last_day_never_ends(tmp_path: Path):
    last = Condition(id="c-1", name="Cursed", last_day=day(12, 31, year=9999))
    who = Character(id="ann", name="Ann", conditions=(last,))
    info = SagaInfo(name="Durenmar", date=day(12, 30, year=9999))
    path = new_saga(tmp_path, who, info=info)
    with writer_on(path) as writer:
        end = day(12, 31, year=9999, night=True)
        assert move(writer, path, end, Advance).reached == end
    assert of(path, "ann").conditions == (last,)


def test_conditions_change_no_roll(tmp_path: Path):
    totals: list[object] = []
    for held in ((), (BLINDED, LAMED)):
        folder = tmp_path / str(len(held))
        folder.mkdir()
        path = new_saga(folder, Character(id="ann", name="Ann", conditions=held))
        asked = RollAbility(
            actor=Desk(),
            read=RecordsRead({"ann": SEEDED}),
            character_id="ann",
            place=NO_AURA,
            mode="stress",
            characteristic="perception",
        )
        with writer_on(path, dice=Falls(5)) as writer:
            done = writer.submit(asked).result(10)
        assert isinstance(done, Applied), done
        totals.append((done.rolls[0].total, done.rolls[0].lines))
    assert totals[0] == totals[1]


def test_conditions_are_exported_and_one_with_no_id_is_not_imported(
    dated: Path, tmp_path: Path
):
    with SagaStore.open(dated) as saga:
        text = export_saga(saga)
    copy = tmp_path / "copy.armarius"
    import_saga(text, copy).close()
    assert of(copy, "ann") == of(dated, "ann")

    damaged = text.replace('"id": "a"', '"id": ""')
    assert damaged != text
    with pytest.raises(ValueError, match="Condition's id"):
        import_saga(damaged, tmp_path / "bad.armarius")


async def ask_over(
    channel: SecureChannel, version: int, message: dict[str, Any]
) -> dict[str, Any]:
    whole = {
        "character_id": "ch-ana",
        "read": {"ch-ana": version},
        "request_id": f"r-{version}",
        "as_role": "player",
    }
    await send_json(channel, {**whole, **message})
    while (answer := await recv_json(channel))["type"] == "view_update":
        pass
    return answer


async def test_conditions_are_added_edited_and_deleted_over_wire(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    ask = partial(ask_over, ana_ch)
    until = {"year": 1221, "month": 3, "day": 9, "night": False}
    added = {
        "type": "add_condition",
        "name": "Blinded",
        "note": "By a flash.",
        "last_day": until,
    }
    assert (await ask(1, added))["status"] == "applied"
    (held,) = of(saga_path, "ch-ana").conditions
    last_day = day(3, 9, year=1221)
    said = Condition(id=held.id, name="Blinded", note="By a flash.", last_day=last_day)
    assert held == said
    named = {"condition_id": held.id}
    edited = {**named, "type": "edit_condition", "name": "Dazed"}
    assert (await ask(2, edited))["status"] == "applied"
    assert of(saga_path, "ch-ana").conditions == (Condition(id=held.id, name="Dazed"),)

    for bad in (
        {**added, "id": "mine"},
        {**added, "name": ""},
        {**added, "name": "x" * (MOST_CONDITION_NAME + 1)},
        {**added, "note": "x" * (MOST_CONDITION_NOTE + 1)},
        {**added, "last_day": {**until, "month": 2, "day": 30}},
        {**added, "last_day": "9 March"},
        {**edited, "condition_id": "../c"},
        {**edited, "actor": "sg"},
        {"type": "delete_condition"},
    ):
        assert (await ask(3, bad))["code"] == "malformed"
    deleted = {**named, "type": "delete_condition"}
    assert (await ask(3, deleted))["status"] == "applied"
    assert of(saga_path, "ch-ana").conditions == ()
    ana_pipe.close_peer()


async def test_every_condition_is_set_over_wire(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    ask = partial(ask_over, ana_ch)
    marks = dict.fromkeys(
        ("not_resting", "travelling_on_foot", "baneful_circumstances"), False
    )
    every_one: dict[str, Any] = {
        "type": "set_conditions",
        "marks": {**marks, "travelling_hard": True},
        "states": [],
        "reserves_on": False,
        "own": [{"name": "Blinded"}],
    }
    for bad in (
        {**every_one, "marks": marks},
        {**every_one, "states": ["x" * 1000]},
        {**every_one, "own": [{"name": "x"}] * (MOST_CONDITIONS + 1)},
        {**every_one, "own": [{"name": "x", "extra": 1}]},
    ):
        assert (await ask(1, bad))["code"] == "malformed"
    assert (await ask(1, every_one))["status"] == "applied"
    after = of(saga_path, "ch-ana")
    assert after.travelling_hard
    assert [each.name for each in after.conditions] == ["Blinded"]
    ana_pipe.close_peer()
