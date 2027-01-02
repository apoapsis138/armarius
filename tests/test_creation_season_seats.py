"""Planning a character's seasons before play from a player's seat, and what the
other steps of their creation give then.

Books cited:
- Planning season by season: Ars Magica Fifth Edition: Definitive Edition, p. 55
- Experience from Later Life: the same, p. 49
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from conftest import INFO, new_saga, writer_on
from seat_kit import (
    edit_ana,
    host_fixture,  # noqa: F401
    identity_fixture,  # noqa: F401
    join_and_sign_in,
    recv_answer,
    saga_path_fixture,  # noqa: F401
    send_json,
    writer_fixture,  # noqa: F401
)

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Applied,
    Delete,
    Desk,
    RecordsRead,
    SingleWriter,
    replay,
)
from armarius.records import (
    AbilityXp,
    Activity,
    Character,
    PlanSubject,
    SeasonPlan,
    TakenEntry,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.rules import (
    NO_AURA,
    RuleContext,
    broken_seasons,
    creation_ability_cap,
    experience_left,
)
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
TRAINED = {"name": "trained", "subjects": [{"ability_id": "ab_brawl"}]}
WAT = {"name": "Old Wat, miller", "score": 5}


def context_of(who: Character) -> RuleContext:
    return RuleContext(saga=INFO, character=who, aura=NO_AURA, catalog=CATALOG)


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

    on = {"start_age": 5, "replaces": False, "drops": 0}
    assert (await asked("set_seasons_start_age", **on))["status"] == "applied"
    plan: dict[str, Any] = {"year": born + 5, "season": "Spring", "activity": TRAINED}
    typed = plan | {"typed_teacher": WAT}
    ruled = await asked("plan_season_before", **typed, ruling={"lifts_limit": True})
    assert (ruled["status"], ruled["reason"]) == ("refused", "not permitted")
    absent = await asked("plan_season_before", **plan, teacher_id="nobody")
    assert absent["status"] == "refused"
    assert (await asked("plan_season_before", **typed))["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        plans = [each.record for each in saga.season_plans(character_id="ch-ana")]
    (made,) = (each for each in plans if each.year == born + 5)
    assert made.typed_teacher and made.typed_teacher.score == 5
    pipe.close_peer()


def test_a_season_whose_teacher_is_gone_names_nobody(tmp_path: Path) -> None:
    who = Character(
        id="ch",
        name="Jocosa",
        type="companion",
        play_state="In Creation",
        year_of_birth=1214,
        seasons_start_age=5,
    )
    wat = Character(
        id="wat", name="Wat", known=True, abilities=(AbilityXp(id="ab_brawl", xp=75),)
    )
    subject = PlanSubject(ability_id="ab_brawl")
    plan = SeasonPlan(
        id="plan",
        character_id="ch",
        year=1219,
        season="Spring",
        activity=Activity(name="trained", subjects=(subject,)),
        teacher_id="wat",
    )
    path = new_saga(tmp_path, who, wat, plan)
    with SagaReader.open(path) as saga:
        assert not broken_seasons(replay(saga, context_of(who)))
        version = saga.get(Character, "wat").version
    with writer_on(path) as writer:
        gone = Delete(
            actor=Desk(), read=RecordsRead({"wat": version}), character_id="wat"
        )
        assert isinstance(writer.submit(gone).result(10), Applied)
    with SagaReader.open(path) as saga:
        (broken,) = broken_seasons(replay(saga, context_of(who)))
    assert broken.words and "Wat" not in broken.words


def test_a_step_planned_by_seasons_gives_no_experience_to_spend() -> None:
    """Later Life's 15 a year are the seasons' own then. What Educated gives to
    spend stays beside them, and no age limits an Ability (DE pp. 49 and 55)."""
    who = Character(
        id="ch",
        name="Jocosa",
        type="companion",
        year_of_birth=1200,
        virtues_and_flaws=(TakenEntry(id="vf_educated"),),
    )
    later = CATALOG.budget("stage_later_life")
    educated = CATALOG.budget("vf_educated")
    assert later and educated
    budgets = (later, educated)

    def given_from(start: int | None) -> tuple[int, int, bool]:
        context = context_of(replace(who, seasons_start_age=start))
        cap = creation_ability_cap(context, "ab_brawl")
        stage, gift = (experience_left(context, each).total for each in budgets)
        return stage, gift, cap is not None

    assert given_from(None) == (15 * 15, 50, True)
    assert given_from(5) == (0, 50, False)
