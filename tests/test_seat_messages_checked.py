"""Every message a host answers declares its rate limit, and refuses bad
input field by field: a wrong type, a negative, an oversized value or a
malformed id gets a refusal, never an exception or a silent drop.

A ratchet over the whole registry, like tests/test_more_registry.py: a new
message is held to it the day it is registered."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from ars_magica_manager import __version__, chronicle, players, storage
from ars_magica_manager.models import (
    CHARACTER_FIGHTER,
    CREATURE_FIGHTER,
    Casting,
    Character,
    Combatant,
    Creature,
    Fight,
    FightSide,
    Saga,
    Scene,
    SceneUse,
)
from ars_magica_manager.models import Session as PlayedSession
from ars_magica_manager.remote import identity as ident
from ars_magica_manager.remote.passcodes import RemotePasscodes, passcodes_path
from ars_magica_manager.remote.protocol import (
    PROTOCOL_VERSION,
    REFUSED_TYPE,
    Field,
    Limit,
    MessageSpec,
    Registry,
    Reply,
    Session,
    Unlimited,
)
from ars_magica_manager.remote.serve import build

PASSCODE = "a long enough passcode"

#: The text fields that name something by id: a malformed one must be
#: refused, never taken as nothing at all.
ID_FIELDS = frozenset(
    {
        "id",
        "character_id",
        "story_id",
        "handout",
        "player",
        "covenant",
        "invited",
        "magus",
        "holder",
        "entry",
        "fight_id",
        "unit_id",
        "use",
        "session",
        "credential",
        "code",
        "secret",
        "speaker",
        "target",
        "key",
        "record",
        "folder",
        "name",
    }
)

#: Answers that refuse, besides the one uniform refusal and the `*_refused`
#: replies that carry a reason.
REFUSALS = frozenset({REFUSED_TYPE, "no_undo", "locked", "denied"})

#: A malformed id: a path, a control character, nothing any id is.
MALFORMED = "../\x00<id>"


@dataclass(frozen=True)
class Case:
    message: str
    field: str
    sent: object
    #: "schema": the one uniform refusal, before any handler runs; "refusal":
    #: any refusal; "answer": any answer at all, never an exception.
    expect: str

    def __str__(self) -> str:
        return f"{self.message}.{self.field}={self.sent!r:.40} ({self.expect})"


def _plain(rule: Field) -> object:
    """A value the field's own check takes."""
    if rule.kind is bool:
        return False
    if rule.kind is int:
        return max(rule.low, min(rule.high, 1))
    return "x"


def _good(saga: Saga, who: str) -> dict[str, dict[str, object]]:
    """A body each message takes as far as it can go for `who`, so a bad
    value in any one field is met by that field's own check. Every message
    has one (test_every_message_has_a_good_body)."""
    fight = saga.fights[0]
    seen: dict[str, object] = {
        "visibility": chronicle.PUBLIC,
        "character_id": "aelfric",
    }
    return {
        "hello": {"protocol": PROTOCOL_VERSION, "app": __version__},
        "ping": {},
        "ask_reset": {"credential": "c" * 32},
        "begin_signin": {"credential": "c" * 32},
        "prove": {"proof": "p" * 64},
        "redeem": {"code": "ABCD-EFGH", "device": "laptop", "secret": "s" * 43},
        "request_status": {"secret": "s" * 43},
        "act": {
            "fight_id": fight.id,
            "unit_id": fight.sides[0].combatants[0].id,
            "action": "attack",
            "target": fight.sides[1].combatants[0].id,
            "spell": "",
            "arts": "",
            "level": 0,
            "fatiguing": False,
            "standing_off": False,
            "horse_size": 0,
            "saddle": "",
            "effect": "",
            "indirect": False,
            "aim_steps": 0,
            "arcane": "",
            "named": False,
            "symbol": False,
            "blind": False,
            "requisite_technique": "",
            "requisite_form": "",
        },
        "aegis_invite": {"covenant": "cov", "invited": "aelfric", "magus": "aelfric"},
        "aegis_revoke": {"covenant": "cov", "invited": "aelfric", "magus": "aelfric"},
        "answer": {"request": 1, "character_id": "aelfric"},
        "disown_vote": {"magus": "aelfric", "entry": "vote"},
        "proxy_directions": {"magus": "aelfric", "holder": "", "directions": ""},
        "arrange_handouts": {"player": who, "key": "handout-1", "pinned": True},
        "change": {
            "kind": "characters",
            "key": "aelfric",
            "size": 3,
            "sha256": "0" * 64,
            "parts": 1,
            "data": "AAAA",
        },
        "change_part": {"index": 1, "data": "AAAA"},
        "picture_up": {
            "folder": "maps",
            "record": "saga",
            "size": 3,
            "sha256": "0" * 64,
            "parts": 1,
            "data": "AAAA",
        },
        "picture_part": {"index": 1, "data": "AAAA"},
        "change_passcode": {"salt": "0" * 32, "digest": "0" * 64},
        "confidence": {"roll": 1, "points": 1},
        "mythic_feat": {"character_id": "a", "feat": "Hear grass grow"},
        "dice": {"count": 1, "sides": 6, "modifier": 0, **seen},
        "end_scene": {},
        "events_since": {"session": "s1", "since": 0},
        "form_cancel": {},
        "form_die": {"form": "Personality Trait", "start": 1, "stop": 11, "step": 1}
        | seen,
        "form_done": {"lines": "A roll"},
        "form_secret": {"rolled": 9},
        "handout_arrangement": {"player": who},
        "here": {"record": "characters:aelfric"},
        "picture": {"folder": "maps", "name": "ford.png"},
        "played_session": {"session": "s1"},
        "roll": {"die": "simple", "modifier": 0, "botch_dice": 0, **seen},
        "say": {"words": "Hail"},
        "set_scene": {"use": "u-ford"},
        "show": {"title": "Aelfric", "kind": "characters", "id": "aelfric"},
        "snapshot": {},
        "switched": {"playing": True},
        "undo_offer": {},
        "undo_season": {"now": "Spring 1220"},
        "withdraw_show": {"number": 1},
    }


def _cases(
    spec: MessageSpec, good: dict[str, object]
) -> Iterator[tuple[Case, dict[str, object]]]:
    plain = {
        name: good.get(name, _plain(rule))
        for name, rule in spec.fields.items()
        if name in good or rule.required
    }
    yield Case(spec.name, "", "", "answer"), dict(plain)
    for name, rule in spec.fields.items():

        def body(value: object, name: str = name) -> dict[str, object]:
            return {**plain, name: value}

        wrong: object = "1" if rule.kind is int else (1 if rule.kind is bool else 5)
        yield Case(spec.name, name, wrong, "schema"), body(wrong)
        yield Case(spec.name, name, [wrong], "schema"), body([wrong])
        if rule.kind is int:
            negative = -1 if rule.low >= 0 else rule.low
            expect = "schema" if negative < rule.low else "answer"
            yield Case(spec.name, name, negative, expect), body(negative)
            yield Case(spec.name, name, rule.low - 1, "schema"), body(rule.low - 1)
            yield Case(spec.name, name, rule.high + 1, "schema"), body(rule.high + 1)
        if rule.kind is str:
            over = "x" * (rule.max_length + 1)
            yield Case(spec.name, name, over, "schema"), body(over)
            malformed = MALFORMED[: rule.max_length]
            expect = "refusal" if name in ID_FIELDS else "answer"
            yield Case(spec.name, name, malformed, expect), body(malformed)


def _saga() -> Saga:
    """A storyguide running a Session begun, a player and her character,
    a Scene loaded and a fight against a creature."""
    saga = Saga(id="checked", name="Checked")
    sigrun = players.add(
        saga, {"name": "Sigrun", "role": players.STORYGUIDE, "passcode": PASSCODE}
    )
    anna = players.add(
        saga, {"name": "Anna", "role": players.PLAYER, "passcode": PASSCODE}
    )
    saga.characters = [Character(id="aelfric", name="Aelfric", type="magus")]
    saga.characters[0].background.player_ids = [anna.id]
    saga.scenes = [Scene("ford", title="The ford", place_name="A ford")]
    saga.creatures = [Creature("wyrm", "Wyrm of Hexham", realm="Magic", might=20)]
    saga.fights = [
        Fight(
            "At the ford",
            sides=[
                FightSide(
                    "Ours",
                    combatants=[
                        Combatant("Aelfric", kind=CHARACTER_FIGHTER, ref_id="aelfric")
                    ],
                ),
                FightSide(
                    "Theirs",
                    combatants=[
                        Combatant("Wyrm", kind=CREATURE_FIGHTER, ref_id="wyrm")
                    ],
                ),
            ],
        )
    ]
    saga.sessions = [
        PlayedSession(
            "s1",
            storyguide_id=sigrun.id,
            castings=[Casting(player_id=anna.id, character_id="aelfric")],
            scenes=[SceneUse("u-ford", scene_id="ford")],
        )
    ]
    return saga


@pytest.fixture
def hosted() -> tuple[Saga, Registry, Registry]:
    saga = _saga()
    for player in saga.players:
        RemotePasscodes(passcodes_path(saga.name)).note(player, PASSCODE)
    chronicle.begin(saga, saga.sessions[0], by=saga.sessions[0].storyguide_id)
    storage.save_saga(saga)
    host, _devices = build(saga.id, store=ident.MemoryStore())
    door, seat = host.registries()
    return saga, door, seat


def _refuses(reply: Reply) -> bool:
    return reply.type in REFUSALS or reply.type.endswith("_refused")


def _send(registry: Registry, who: str, kind: str, body: dict[str, object]) -> Reply:
    session = Session(label="c", player_id=who)
    session.device_id = "d"
    reply, _ok = registry.handle(
        session, json.dumps({"type": kind, "body": body}).encode()
    )
    return reply


def test_an_events_cursor_names_a_session_by_a_plain_id_or_is_refused(
    hosted: tuple[Saga, Registry, Registry],
) -> None:
    saga, _door, seat = hosted
    anna = next(p.id for p in saga.players if p.role == players.PLAYER)
    malformed = _send(seat, anna, "events_since", {"session": MALFORMED, "since": 0})
    assert malformed.type == REFUSED_TYPE
    # One the saga no longer has is followed from the Session under way.
    gone = _send(seat, anna, "events_since", {"session": "session-0", "since": 3})
    assert gone.type == "events"


def test_a_presence_note_names_a_record_by_kind_and_plain_id_or_is_refused(
    hosted: tuple[Saga, Registry, Registry],
) -> None:
    saga, _door, seat = hosted
    anna = next(p.id for p in saga.players if p.role == players.PLAYER)
    malformed = _send(seat, anna, "here", {"record": MALFORMED})
    assert malformed.type == REFUSED_TYPE
    # A well-formed one the seat can't read names no one, as before.
    unseen = _send(seat, anna, "here", {"record": "characters:someone-else"})
    assert unseen.type == "here"
    assert _send(seat, anna, "here", {"record": ""}).type == "here"


def test_every_message_declares_its_limit_or_why_it_has_none(
    hosted: tuple[Saga, Registry, Registry],
) -> None:
    _saga, door, seat = hosted
    undeclared = [
        spec.name
        for registry in (door, seat)
        for spec in registry.specs()
        if not (
            isinstance(spec.limit, Limit)
            or (isinstance(spec.limit, Unlimited) and spec.limit.reason.strip())
        )
    ]
    assert undeclared == []


def test_every_message_has_a_good_body(
    hosted: tuple[Saga, Registry, Registry],
) -> None:
    saga, door, seat = hosted
    good = _good(saga, "")
    names = {spec.name for registry in (door, seat) for spec in registry.specs()}
    assert sorted(names - set(good)) == []
    assert sorted(set(good) - names) == []


def test_every_message_refuses_bad_input_field_by_field(
    hosted: tuple[Saga, Registry, Registry],
) -> None:
    saga, door, seat = hosted
    signed_in = {p.role: p.id for p in saga.players}
    wrong: list[str] = []
    seq = 0
    for registry, who in (
        (door, ""),
        (seat, signed_in[players.STORYGUIDE]),
        (seat, signed_in[players.PLAYER]),
    ):
        good = _good(saga, who)
        for spec in registry.specs():
            for case, body in _cases(spec, good[spec.name]):
                seq += 1
                # A fresh connection and device each time: no limit is reached.
                session = Session(label=f"c{seq}", player_id=who)
                session.device_id = f"d{seq}" if who else ""
                raw = json.dumps({"type": spec.name, "body": body}).encode()
                try:
                    reply, ok = registry.handle(session, raw)
                except Exception as problem:  # noqa: BLE001 - the finding itself
                    wrong.append(f"{who or 'door'} {case}: raised {problem!r:.80}")
                    continue
                missed = {
                    "schema": ok or reply.type != REFUSED_TYPE,
                    "refusal": not _refuses(reply),
                    "answer": False,
                }[case.expect]
                if missed:
                    wrong.append(f"{who or 'door'} {case}: answered {reply.type}")
                for closing in session.on_close:
                    closing()
    assert wrong == []
