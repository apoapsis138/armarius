"""What a storyguide's seat may change of a character by a plain edit, over the
wire: not what the grants of a House, a tradition or a kind hang on."""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest
from conftest import saga_snapshot
from seat_kit import (
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    place_ana,
    recv_answer,
    recv_result,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.commands import SingleWriter
from armarius.records import AbilityXp, Character, Chosen, Grant, TakenEntry
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.secure import SecureChannel
from armarius.store import SagaReader

HOUSE = Grant(by="house_flambeau", by_house=True, reason="Flambeau", book="de")
KIND = Grant(
    by="kind_devil_child", by_kind=True, reason="Devil Child", book="de", page=1
)
BEAST_MASTERS = "tradition_beast_masters"
TRADITION = Grant(
    by=BEAST_MASTERS, by_tradition=True, reason="Beast Masters", book="de"
)
#: By their type, or by nothing they hold.
TYPE = Grant(by="allowance_companion", reason="Companion", book="de")
GAINED = Grant(gained="gained In Play", reason="A story", book="de")
#: By what the catalog lacks, which the refusal doesn't tell of.
UNKNOWN = Grant(by="gone_one", reason="A gift", book="de")
NO_SAYING = "An edit can't change what a character was given, or say what gave it."


async def _put_ana(
    channel: SecureChannel, saga_path: Path, **changed: Any
) -> dict[str, Any]:
    """The answer to the storyguide's edit of Ana's character."""
    with SagaReader.open(saga_path) as saga:
        ana = saga.get(Character, "ch-ana")
    fields = asdict(replace(ana.record, **changed))
    del fields["id"]
    await send_json(
        channel,
        {
            "type": "put",
            "request_id": "p",
            "kind": "character",
            "id": "ch-ana",
            "fields": fields,
            "read": {"ch-ana": ana.version, "cov-1": 1},
            "words": "Edited.",
            "as_role": "storyguide",
        },
    )
    return await recv_result(channel, "p")


def _ana(saga_path: Path) -> Character:
    with SagaReader.open(saga_path) as saga:
        return saga.get(Character, "ch-ana").record


async def test_a_storyguides_edit_leaves_what_a_command_of_its_own_changes(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    for name, asked in (
        ("A", {"house": "house_flambeau", "mythic_kind": "kind_devil_child"}),
        ("B", {"tradition_id": BEAST_MASTERS}),
        ("C", {"tradition_name": "The Old Ways"}),
    ):
        answer = await _put_ana(channel, saga_path, name=name, **asked)
        assert answer["status"] == "applied"
        kept = _ana(saga_path)
        assert (kept.name, kept.house, kept.mythic_kind) == (name, None, None)
        assert (kept.tradition_id, kept.tradition_name) == (None, "")
    # What their forms do change by an edit still changes.
    answer = await _put_ana(
        channel, saga_path, stamina=2, reputations=(), play_state="In Creation"
    )
    assert answer["status"] == "applied"
    after = _ana(saga_path)
    assert (after.stamina, after.reputations) == (2, ())
    assert after.play_state == "In Creation"
    # What is set already is neither cleared nor changed.
    held = {
        "house": "house_flambeau",
        "mythic_kind": "kind_devil_child",
        "tradition_id": BEAST_MASTERS,
    }
    place_ana(writer, saga_path, **held)
    for name, asked in (
        ("D", dict.fromkeys(("house", "mythic_kind", "tradition_id"))),
        ("E", {"house": "house_bonisagus", "tradition_id": None}),
        ("F", {"tradition_id": None, "tradition_name": "The Old Ways"}),
    ):
        answer = await _put_ana(channel, saga_path, name=name, **asked)
        assert answer["status"] == "applied"
        kept = _ana(saga_path)
        assert (kept.name, kept.tradition_name) == (name, "")
        assert {each: getattr(kept, each) for each in held} == held
    pipe.close_peer()


async def test_a_storyguides_new_character_was_given_nothing(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")

    async def create(name: str, **more: Any) -> dict[str, Any]:
        fields = asdict(Character(id="", name=name, **more))
        del fields["id"]
        message = {
            "type": "create",
            "request_id": "c",
            "kind": "character",
            "fields": fields,
            "read": {},
            "words": "Added.",
            "as_role": "storyguide",
        }
        await send_json(channel, message)
        return await recv_answer(channel)

    before = saga_snapshot(saga_path)
    tough = TakenEntry(id="vf_tough", grant=HOUSE)
    answer = await create("Forged", virtues_and_flaws=(tough,))
    assert (answer["status"], answer["words"]) == ("refused", NO_SAYING)
    assert saga_snapshot(saga_path) == before
    answer = await create(
        "Plain",
        house="house_flambeau",
        mythic_kind="kind_devil_child",
        tradition_id=BEAST_MASTERS,
    )
    assert answer["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        (made,) = (s.record for s in saga.find(Character) if s.record.name == "Plain")
    assert (made.house, made.mythic_kind) == (None, None)
    assert made.tradition_id is None
    pipe.close_peer()


@pytest.mark.parametrize("grant", [HOUSE, KIND, TRADITION, TYPE, GAINED, UNKNOWN])
async def test_a_storyguides_edit_cant_say_that_something_was_given(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
    grant: Grant,
) -> None:
    edit_ana(writer, saga_path, abilities=(AbilityXp(id="ab_awareness", xp=5),))
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    before, ana = saga_snapshot(saga_path), _ana(saga_path)
    tough = TakenEntry(id="vf_tough", grant=grant)
    aware = AbilityXp(id="ab_awareness", xp=5, granted_xp=5, grants=(grant,))
    for forged in (
        {"virtues_and_flaws": (*ana.virtues_and_flaws, tough)},
        {"spells": (replace(ana.spells[0], grant=grant),)},
        {"abilities": (aware,)},
    ):
        answer = await _put_ana(channel, saga_path, **forged)
        assert (answer["status"], answer["reason"]) == ("refused", "invalid")
        assert answer["words"] == NO_SAYING
        assert saga_snapshot(saga_path) == before
    pipe.close_peer()


async def test_a_storyguides_edit_cant_change_what_was_given(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    """Neither what a kept mark is on, nor a mark that names a copy they hold,
    the marked copy itself among them."""
    focus = TakenEntry(
        id="vf_minor_magical_focus",
        copy_id="c-focus",
        choices=(Chosen(blank="focus", value="fire"),),
        grant=HOUSE,
    )
    tough = TakenEntry(id="vf_tough", copy_id="c-tough")
    aware = AbilityXp(id="ab_awareness", xp=5, granted_xp=5, grants=(HOUSE,))
    place_ana(writer, saga_path, virtues_and_flaws=(focus, tough), abilities=(aware,))
    by_tough = Grant(by=tough.id, by_copy=tough.copy_id, reason="Tough", book="de")
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    before = saga_snapshot(saga_path)
    water = replace(focus, choices=(Chosen(blank="focus", value="water"),))
    for forged in (
        {"virtues_and_flaws": (water, tough)},
        {"virtues_and_flaws": (focus, replace(tough, grant=by_tough))},
        {
            "virtues_and_flaws": (
                focus,
                tough,
                TakenEntry(
                    id="vf_second_sight",
                    grant=replace(by_tough, gained="gained In Play"),
                ),
            )
        },
        {"abilities": (replace(aware, xp=500, granted_xp=500),)},
    ):
        answer = await _put_ana(channel, saga_path, **forged)
        assert (answer["status"], answer["reason"]) == ("refused", "invalid")
        assert answer["words"] == NO_SAYING
        assert saga_snapshot(saga_path) == before
    # What was paid for beside it still changes, and so does what is theirs.
    more = replace(aware, xp=15, specialty="alertness")
    answer = await _put_ana(channel, saga_path, abilities=(more,))
    assert answer["status"] == "applied"
    assert _ana(saga_path).abilities == (more,)
    pipe.close_peer()


async def test_over_the_wire_the_storyguides_seat_deletes_and_a_player_may_not(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    ask: dict[str, Any] = {
        "type": "delete",
        "request_id": "d",
        "kind": "character",
        "id": "ch-ana",
        "read": {"ch-ana": 1},
        "as_role": "player",
    }
    ana, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    before = saga_snapshot(saga_path)
    await send_json(ana, ask)
    refused = await recv_answer(ana)
    assert (refused["status"], refused["reason"]) == ("refused", "not permitted")
    # The Diary's words, the actor and the kind aren't the sender's to choose.
    for extra in ({"words": "X"}, {"actor": "sg"}, {"kind": "covenant"}):
        await send_json(ana, ask | extra)
        assert (await recv_answer(ana))["code"] == "malformed"
    assert saga_snapshot(saga_path) == before

    seat, pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    await send_json(seat, ask | {"as_role": "storyguide"})
    assert (await recv_answer(seat))["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        assert saga.look_up("ch-ana") is None
    ana_pipe.close_peer()
    pipe.close_peer()


TRAINED = {"name": "trained", "subjects": [{"ability_id": "ab_brawl"}]}
WAT = {"name": "Old Wat, miller", "score": 5}


async def test_a_seat_plans_their_own_characters_seasons_and_rules_on_none(
    host: RemoteHost,
    writer: SingleWriter,
    identity: ident.HostIdentity,
    saga_path: Path,
) -> None:
    with SagaReader.open(saga_path) as saga:
        born = saga.info().date.year - 8
    edit_ana(
        writer,
        saga_path,
        play_state="In Creation",
        type="companion",
        year_of_birth=born,
    )
    channel, pipe, _ = await join_and_sign_in(host, identity.pin, "ana")

    async def asked(kind: str, **said: Any) -> dict[str, Any]:
        with SagaReader.open(saga_path) as saga:
            read = {"ch-ana": saga.get(Character, "ch-ana").version} | {
                each.record.id: each.version
                for each in saga.season_plans(character_id="ch-ana")
            }
        message = {"type": kind, "request_id": "r", "character_id": "ch-ana"}
        await send_json(channel, message | {"read": read, "as_role": "player"} | said)
        return await recv_answer(channel)

    on = {"start_age": 5, "replaces": False}
    assert (await asked("set_seasons_start_age", **on))["status"] == "applied"
    plan: dict[str, Any] = {"year": born + 5, "season": "Spring", "activity": TRAINED}
    typed = plan | {"typed_teacher": WAT}
    ruled = await asked("plan_season_before", **typed, ruling={"lifts_limit": True})
    assert (ruled["status"], ruled["reason"]) == ("refused", "not permitted")
    score = {"subject": {"ability_id": "ab_brawl"}, "score": 0}
    lowered = await asked("lower_teacher_scores", year=born + 5, scores=[score])
    assert (lowered["status"], lowered["reason"]) == ("refused", "not permitted")
    absent = await asked("plan_season_before", **plan, teacher_id="nobody")
    assert absent["status"] == "refused"
    assert (await asked("plan_season_before", **typed))["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        plans = [each.record for each in saga.season_plans(character_id="ch-ana")]
    (made,) = (each for each in plans if each.year == born + 5)
    assert made.typed_teacher and made.typed_teacher.score == 5
    pipe.close_peer()
