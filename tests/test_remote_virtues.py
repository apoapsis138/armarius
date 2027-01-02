"""Changing several Virtues and Flaws at once, and renaming an Ability, from a
seat: the Commands the desk's forms send, and what a seat may not make of them."""

from __future__ import annotations

import ast
import inspect
from collections.abc import Awaitable, Callable
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any, get_args

from conftest import KeepAsIs, saga_snapshot
from seat_kit import (
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    place_ana,
    recv_answer,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.catalog import VirtueOrFlaw, load_definitive_edition
from armarius.commands import (
    HOST_ONLY_COMMANDS,
    PENDING_REMOTE_WIRE,
    PERMISSIONS,
    Applied,
    PlanPath,
    SingleWriter,
    TakeStartingSpells,
)
from armarius.commands.taking import MOST_CHANGES
from armarius.diary_lines import MOST_LONGER_TEXT
from armarius.records import (
    MOST_GEAR_QUANTITY,
    AbilityXp,
    Character,
    CreationSpend,
    GearItem,
    Grant,
    TakenEntry,
)
from armarius.remote import identity as ident
from armarius.remote import protocol
from armarius.remote.host import RemoteHost
from armarius.remote.secure import SecureChannel
from armarius.store import SagaReader

#: Ones with nothing to choose, which give nothing and may be taken once.
PLAIN = [
    entry.id
    for entry in load_definitive_edition().entries.values()
    if isinstance(entry, VirtueOrFlaw)
    and (entry.category, entry.size) == ("general", "minor")
    and not (entry.asks or entry.grants.entries or entry.grants.choices)
    and not entry.grants.abilities
]
LORE = "ab_area_lore"

type Ask = Callable[..., Awaitable[dict[str, Any]]]


def _ana(saga_path: Path) -> Character:
    with SagaReader.open(saga_path) as saga:
        return saga.get(Character, "ch-ana").record


def _asking(channel: SecureChannel, saga_path: Path, role: str = "player") -> Ask:
    """Sends a message about Ana's character, as the saga now keeps them."""

    async def ask(kind: str, **more: object) -> dict[str, Any]:
        with SagaReader.open(saga_path) as saga:
            version = saga.get(Character, "ch-ana").version
        message = {
            "type": kind,
            "request_id": "v",
            "character_id": "ch-ana",
            "read": {"ch-ana": version},
            "as_role": role,
            **more,
        }
        await send_json(channel, message)
        return await recv_answer(channel)

    return ask


def _place_ben(writer: SingleWriter) -> None:
    """A character that Ana can read and doesn't play."""
    ben = Character(id="ch-ben", name="Ben", owner="ben", known=True)
    placed = writer.submit(KeepAsIs(record=replace(ben, play_state="In Creation")))
    assert isinstance(placed.result(5), Applied)


def _refused(answer: dict[str, Any], reason: str = "invalid") -> str:
    assert (answer.get("status"), answer.get("reason")) == ("refused", reason), answer
    return answer["words"]


async def test_a_batch_is_as_long_as_its_cap_and_no_longer(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    edit_ana(writer, saga_path, play_state="In Creation", virtues_and_flaws=())
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    ask = _asking(channel, saga_path)
    takes = [{"id": each} for each in PLAIN[: MOST_CHANGES + 1]]
    assert len(takes) == MOST_CHANGES + 1

    before = saga_snapshot(saga_path)
    longer = await ask("change_virtues_and_flaws", takes=takes)
    assert (longer["type"], longer["code"]) == ("error", "malformed")
    assert saga_snapshot(saga_path) == before

    full = await ask("change_virtues_and_flaws", takes=takes[:-1])
    assert full["status"] == "applied"
    held = _ana(saga_path).virtues_and_flaws
    assert [each.id for each in held] == PLAIN[:MOST_CHANGES]

    # Counted together, though neither list is too long by itself.
    before, copies = saga_snapshot(saga_path), [each.copy_id for each in held]
    over = await ask("change_virtues_and_flaws", drops=copies, takes=takes[-1:])
    assert str(MOST_CHANGES) in _refused(over)
    assert saga_snapshot(saga_path) == before
    swapped = await ask("change_virtues_and_flaws", drops=copies[1:], takes=takes[-1:])
    assert swapped["status"] == "applied"
    assert [each.id for each in _ana(saga_path).virtues_and_flaws] == [
        PLAIN[0],
        PLAIN[MOST_CHANGES],
    ]
    pipe.close_peer()


async def test_one_chosen_again_over_wire_stays_the_same_copy(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    """With what it gives, but for what the new answer changes."""
    edit_ana(writer, saga_path, play_state="In Creation", virtues_and_flaws=())
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    ask = _asking(channel, saga_path)

    def servant_of(land: str) -> dict[str, object]:
        chosen = [{"blank": "land", "value": land}]
        return {"id": "vf_servant_of_the_land", "choices": chosen}

    taken = await ask("change_virtues_and_flaws", takes=[servant_of("Rhine")])
    assert taken["status"] == "applied"
    own, gift = _ana(saga_path).virtues_and_flaws
    again = {**servant_of("Provence"), "instead_of": own.copy_id}
    changed = await ask("change_virtues_and_flaws", takes=[again])
    assert changed["status"] == "applied"
    now, kept = _ana(saga_path).virtues_and_flaws
    assert (now.id, now.copy_id) == (own.id, own.copy_id)
    assert [each.value for each in now.choices] == ["Provence"]
    assert kept == gift and gift.grant and gift.grant.by_copy == own.copy_id
    pipe.close_peer()


async def test_what_a_seat_may_not_choose_again(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    """What something gave them, a copy they don't hold, or another entry. A
    mark that says it was gained later never passes to another In Creation."""
    by = Grant(by="house_flambeau", by_house=True, reason="House", book="de")
    later = Grant(gained="gained In Play", reason="A story", book="de")
    place_ana(
        writer,
        saga_path,
        play_state="In Creation",
        virtues_and_flaws=(
            TakenEntry(id=PLAIN[0], copy_id="given", grant=by),
            TakenEntry(id=PLAIN[1], copy_id="later", grant=later),
        ),
    )
    _place_ben(writer)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    sg_channel, sg_pipe, _ = await join_and_sign_in(
        host, identity.pin, "sg", "storyguide"
    )
    ask = _asking(channel, saga_path)
    before = saga_snapshot(saga_path)
    exchanged = {"id": PLAIN[2], "instead_of": "later", "exchange": True}
    for take in (
        {"id": PLAIN[0], "instead_of": "given"},
        {**exchanged, "instead_of": "given"},
        {"id": PLAIN[1], "instead_of": "nobodys"},
        {"id": PLAIN[2], "instead_of": "later"},
        exchanged,
    ):
        words = _refused(await ask("change_virtues_and_flaws", takes=[take]))
        assert "_" not in words and "nobodys" not in words
    # All of it or none, and one read before a change isn't judged.
    good, bad = {"id": PLAIN[2]}, {"id": "vf_none"}
    _refused(await ask("change_virtues_and_flaws", takes=[good, bad]))
    _refused(await ask("change_virtues_and_flaws"))
    old = {"read": {"ch-ana": 0}}
    _refused(await ask("change_virtues_and_flaws", takes=[good], **old), "stale")
    theirs = {"character_id": "ch-ben", "read": {"ch-ben": 1}}
    for more in (theirs, {**theirs, "character_id": "nobody"}):
        got = await ask("change_virtues_and_flaws", takes=[good], **more)
        _refused(got, "not permitted")
    assert saga_snapshot(saga_path) == before

    # In Play it is their storyguide's, and theirs alone.
    held = _ana(saga_path).virtues_and_flaws
    place_ana(writer, saga_path, play_state="In Play")
    before = saga_snapshot(saga_path)
    _refused(await ask("change_virtues_and_flaws", takes=[exchanged]), "not permitted")
    guide = _asking(sg_channel, saga_path, "storyguide")
    _refused(
        await guide(
            "change_virtues_and_flaws", takes=[{**exchanged, "instead_of": "given"}]
        )
    )
    assert saga_snapshot(saga_path) == before
    done = await guide("change_virtues_and_flaws", takes=[exchanged])
    assert done["status"] == "applied"
    given, now = _ana(saga_path).virtues_and_flaws
    assert (given, now.id, now.grant) == (held[0], PLAIN[2], later)
    pipe.close_peer()
    sg_pipe.close_peer()


async def test_the_retired_take_is_an_unknown_message(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    edit_ana(writer, saga_path, play_state="In Creation")
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    before = saga_snapshot(saga_path)
    ask = _asking(channel, saga_path)
    for message in (
        {"kind": "take_virtue_or_flaw", "id": PLAIN[0]},
        # An exchange says which copy it is for.
        {
            "kind": "change_virtues_and_flaws",
            "takes": [{"id": PLAIN[0], "exchange": True}],
        },
    ):
        got = await ask(**message)
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert saga_snapshot(saga_path) == before
    pipe.close_peer()


async def test_renaming_an_ability_over_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    given = Grant(by="vf_tough", reason="Given", book="de")
    paid = CreationSpend(
        budget="stage_later_life", target=LORE, detail="Rhine", amount=5
    )
    place_ana(
        writer,
        saga_path,
        play_state="In Creation",
        abilities=(
            AbilityXp(id=LORE, detail="Rhine", xp=5, specialty="legends"),
            AbilityXp(id=LORE, detail="Provence", xp=5),
            AbilityXp(id=LORE, detail="Iberia", xp=5, granted_xp=5, grants=(given,)),
            AbilityXp(id="ab_awareness", xp=5),
        ),
        creation_ledger=(paid,),
    )
    _place_ben(writer)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    ask = _asking(channel, saga_path)
    named = {"target": LORE, "detail": "Rhine", "to": "Normandy"}
    before = saga_snapshot(saga_path)
    for wrong in (
        {"detail": "Nowhere"},
        {"detail": "Iberia"},
        {"to": "Provence"},
        {"to": " Normandy"},
        {"target": "ab_awareness", "detail": ""},
        {"target": "creo", "detail": ""},
        {"target": "ab_none"},
    ):
        assert "_" not in _refused(await ask("rename_ability", **{**named, **wrong}))
    long = "b" * 1_000
    assert long not in _refused(
        await ask("rename_ability", **{**named, "detail": long})
    )
    _refused(await ask("rename_ability", **named, read={"ch-ana": 0}), "stale")
    theirs = {"character_id": "ch-ben", "read": {"ch-ben": 1}}
    _refused(await ask("rename_ability", **named, **theirs), "not permitted")
    for wrong in ({"to": ""}, {"to": "a" * 201}):
        got = await ask("rename_ability", **{**named, **wrong})
        assert (got["type"], got["code"]) == ("error", "malformed")
    assert saga_snapshot(saga_path) == before

    diary = _diary(saga_path)
    assert (await ask("rename_ability", **named))["status"] == "applied"
    now = _ana(saga_path)
    assert now.abilities[0] == AbilityXp(
        id=LORE, detail="Normandy", xp=5, specialty="legends"
    )
    assert now.creation_ledger == (replace(paid, detail="Normandy"),)
    assert _diary(saga_path) == diary
    # One saved under a longer name than a new one may be is still found.
    long = "a" * 201
    place_ana(
        writer,
        saga_path,
        abilities=(AbilityXp(id=LORE, detail=long, xp=5),),
        creation_ledger=(),
    )
    shorter = await ask("rename_ability", **{**named, "detail": long})
    assert shorter["status"] == "applied"
    assert _ana(saga_path).abilities[0].detail == "Normandy"
    place_ana(writer, saga_path, play_state="In Play")
    before = saga_snapshot(saga_path)
    _refused(await ask("rename_ability", target=LORE, detail="Normandy", to="Rhine"))
    assert saga_snapshot(saga_path) == before
    pipe.close_peer()


def _diary(saga_path: Path) -> list[Any]:
    with SagaReader.open(saga_path) as saga:
        return saga.diary()


def _names_built() -> set[str]:
    """What `build_command` calls, itself or by the functions it calls."""
    tree = ast.parse(inspect.getsource(protocol))
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    called, to_read = set[str](), ["build_command"]
    while to_read:
        for node in ast.walk(functions[to_read.pop()]):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id in functions and node.func.id not in called:
                    to_read.append(node.func.id)
                called.add(node.func.id)
    return called


async def test_a_player_adds_and_gives_gear_over_the_wire(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    """A new piece is sent with no id, and the host gives it one. A copy of a
    gift sent later is stale, and gives nothing more."""
    arrows = GearItem(id="arrows", name="Arrows", quantity=20)
    place_ana(writer, saga_path, gear=(arrows,))
    _place_ben(writer)
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    ask = _asking(channel, saga_path)
    with SagaReader.open(saga_path) as saga:
        read = {who: saga.get(Character, who).version for who in ("ch-ana", "ch-ben")}
    gift = {"item_id": "arrows", "receiver_id": "ch-ben", "quantity": 5, "read": read}

    before = saga_snapshot(saga_path)
    for wrong in (0, MOST_GEAR_QUANTITY + 1):
        got = await ask("give_gear", **{**gift, "quantity": wrong})
        assert (got["type"], got["code"]) == ("error", "malformed")
    theirs = await ask(
        "give_gear", **{**gift, "character_id": "ch-ben", "receiver_id": "ch-ana"}
    )
    _refused(theirs, "not permitted")
    assert saga_snapshot(saga_path) == before

    assert (await ask("give_gear", **gift))["status"] == "applied"
    after = saga_snapshot(saga_path)
    _refused(await ask("give_gear", **gift), "stale")
    assert saga_snapshot(saga_path) == after
    assert _ana(saga_path).gear == (replace(arrows, quantity=15),)
    with SagaReader.open(saga_path) as saga:
        [given] = saga.get(Character, "ch-ben").record.gear
    assert given == replace(arrows, id=given.id, quantity=5)

    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana")
    fields = asdict(ana.record)
    fields["gear"] = [*fields["gear"], {"name": "Rope"}]
    del fields["id"]
    edit = {
        "type": "put",
        "request_id": "p",
        "kind": "character",
        "id": "ch-ana",
        "fields": fields,
        "read": {"ch-ana": ana.version},
        "words": "Found a rope.",
        "as_role": "player",
    }
    await send_json(channel, edit)
    assert (await recv_answer(channel))["status"] == "applied"
    _, rope = _ana(saga_path).gear
    assert rope.id and rope == GearItem(id=rope.id, name="Rope")
    pipe.close_peer()


def test_every_command_has_a_message_or_a_reason_it_has_none() -> None:
    """A Command has a message if a seat may send one named for it, and
    `build_command` makes that Command. Pyright holds that it answers every one in
    `CommandMessage`."""
    called = _names_built()
    built = {each for each in PERMISSIONS if each.__name__ in called}
    assert all(vars(protocol)[each.__name__] is each for each in built)
    otherwise = {
        "Create": "CreateRecordMsg",
        "Delete": "DeleteRecordMsg",
        "Put": "PutRecordMsg",
        "LatestRoll": "GetLatestRollMsg",
    }
    named = {otherwise.get(n, f"{n}Msg") for n in (each.__name__ for each in built)}
    # A storyguide's own messages, for the same Commands with a Taint or a ruling.
    named |= {"AddTaintedRawVisMsg", "EditTaintedRawVisMsg", "PlanSeasonRuledMsg"}
    assert named == {each.__name__ for each in get_args(protocol.CommandMessage)}
    waiting = {**HOST_ONLY_COMMANDS, **PENDING_REMOTE_WIRE}
    assert len(waiting) == len(HOST_ONLY_COMMANDS) + len(PENDING_REMOTE_WIRE)
    assert all(waiting.values())
    # Sent only by answering a form, which the host makes the Command from.
    built |= {TakeStartingSpells, PlanPath}
    assert built | set(waiting) == set(PERMISSIONS)
    assert not built & set(waiting)


async def test_what_happened_is_sent_with_a_change_and_is_as_long_as_its_cap(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    place_ana(writer, saga_path, play_state="In Play", storyguide_id="sg")
    hers, her_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    ask = _asking(channel, saga_path, "storyguide")
    gained = {"takes": [{"id": "vf_missing_hand"}], "cause": "mishap"}
    longest = "x" * (MOST_LONGER_TEXT - 2) + "\ny"

    before = saga_snapshot(saga_path)
    for odd in ({"story": longest + "x"}, {"story": None}, {"cause": "fate"}):
        answer = await ask("change_virtues_and_flaws", **{**gained, **odd})
        assert answer["code"] == "malformed"
        assert "fate" not in str(answer) and "xx" not in str(answer)
    asked = _asking(hers, saga_path)
    _refused(await asked("change_virtues_and_flaws", **gained), "not permitted")
    assert saga_snapshot(saga_path) == before

    # Windows line endings and blank edges don't count against it.
    pasted = f" {longest}\n".replace("\n", "\r\n")
    sent = await ask("change_virtues_and_flaws", **gained, story=pasted)
    assert sent["status"] == "applied"
    [line] = [each for each in _diary(saga_path) if each.longer_text]
    assert line.longer_text == longest and "came about by mishap" in line.words
    pipe.close_peer()
    her_pipe.close_peer()
