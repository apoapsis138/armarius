"""What a saga's magi, companions and grogs without a player do with a season
nobody planned: who may set it, who may read it, and whom it is for."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    new_saga,
    saga_snapshot,
    writer_on,
)
from season_kit import advance, plans
from seat_kit import (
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
    Command,
    Desk,
    Seat,
    SetSagaDefault,
    SingleWriter,
    UndoAdvance,
)
from armarius.port import FormRequest, load_settings_form, saga_view
from armarius.port.saga_defaults import SagaDefaultForm
from armarius.records import (
    TROUPE,
    AbilityXp,
    Activity,
    Character,
    DefaultPlans,
    PlanSubject,
    SeasonPlan,
)
from armarius.remote import identity as ident
from armarius.remote.host import RemoteHost
from armarius.remote.protocol import WireProtocolError, decode_client_message
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.settings import (
    SAVED_SAGA_SETTINGS_KEY,
    load_settings,
    save_saga_settings,
    saved_saga_settings,
    update_settings,
)
from armarius.store import SagaReader, SagaStore
from armarius.store.transfer import export_saga, import_saga

CATALOG = load_definitive_edition()
ANA, SG = Viewer("ana", "player"), Viewer("sg", "storyguide")
BRAWL = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_brawl"),))
CREO = Activity(name="exposure", subjects=(PlanSubject(art="creo"),))
STEALTH = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_stealth"),))
#: With an Ability to go on with, which is what the rule has them do.
GROG = Character(
    id="marcus",
    name="Marcus",
    type="grog",
    abilities=(AbilityXp(id="ab_athletics", xp=5),),
)
#: With the Ability that `BRAWL` is for, and a better one.
FIGHTER = replace(GROG, abilities=(*GROG.abilities, AbilityXp(id="ab_brawl", xp=1)))
NAMED_ONLY = replace(
    GROG,
    abilities=(*GROG.abilities, AbilityXp(id="ab_brawl", xp=0, specialty="Dodging")),
)
MSG: dict[str, Any] = {
    "type": "set_saga_default",
    "request_id": "r",
    "as_role": "storyguide",
    "group": "grogs",
    "instead_of": None,
    "activity": {"name": "exposure", "subjects": [{"ability_id": "ab_brawl"}]},
}


def setting(activity: Activity | None = BRAWL, **said: Any) -> SetSagaDefault:
    asked: dict[str, Any] = {"actor": Desk(), "group": "grogs", "instead_of": None}
    return SetSagaDefault(activity=activity, **(asked | said))


def sent(writer: SingleWriter, command: Command) -> None:
    assert isinstance(writer.submit(command).result(10), Applied)


def test_only_a_storyguide_sets_one_and_a_stale_or_impossible_one_is_refused(
    tmp_path: Path,
):
    path = new_saga(tmp_path)
    wrong_subjects = (
        PlanSubject(ability_id="vf_tough"),
        PlanSubject(ability_id="ab_area_lore"),
        PlanSubject(ability_id="ab_brawl", detail="Fists"),
    )
    wrongs = [replace(BRAWL, subjects=(each,)) for each in wrong_subjects]
    wrongs += [replace(BRAWL, name=each) for each in ("taught", "reading")]
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        writer.admit("ana", "player")
        writer.admit("sg", "storyguide")
        by_ana = setting(actor=Seat("ana"))
        assert_refused_unchanged(writer, path, by_ana, reason="not permitted")
        for wrong in wrongs:
            assert_refused_unchanged(writer, path, setting(wrong), reason="invalid")
        sent(writer, setting(actor=Seat("sg")))
        assert saga.info() == replace(INFO, default_plans=DefaultPlans(grogs=BRAWL))
        assert_refused_unchanged(writer, path, setting(CREO), reason="stale")
        sent(writer, setting(None, instead_of=BRAWL))
        assert saga.info() == INFO


@pytest.mark.parametrize(
    "who, default, used",
    [
        (FIGHTER, BRAWL, True),
        (replace(FIGHTER, type="companion"), BRAWL, False),
        (replace(FIGHTER, default_plan=STEALTH), BRAWL, False),
        # A grog has no Arts to learn.
        (FIGHTER, CREO, False),
        (GROG, BRAWL, False),
        (NAMED_ONLY, BRAWL, False),
        (replace(FIGHTER, owner="ana"), BRAWL, False),
        (replace(FIGHTER, owner=TROUPE), BRAWL, False),
    ],
    ids=[
        "a grog",
        "no grog",
        "own default",
        "can't",
        "without the Ability",
        "a specialty and no score",
        "a player's",
        "the troupe's",
    ],
)
def test_it_is_for_those_of_its_type_without_a_player_or_a_default_of_their_own(
    tmp_path: Path, who: Character, default: Activity, used: bool
):
    info = replace(INFO, default_plans=DefaultPlans(grogs=default))
    path = new_saga(tmp_path, who, info=info)
    with writer_on(path) as writer:
        assert isinstance(advance(writer, path), Applied)
    [did] = plans(path)
    assert (did.activity == default) is used


def test_a_player_reads_them_and_is_offered_no_form_to_set_them(tmp_path: Path):
    """They name nobody, and are read as the rules the saga plays by are."""
    info = replace(INFO, default_plans=DefaultPlans(grogs=BRAWL))
    path = new_saga(tmp_path, GROG, info=info)
    with SagaReader.open(path) as saga:
        assert seat_view(saga, ANA).info["default_plans"] == asdict(info.default_plans)
        assert SagaDefaultForm(group="grogs").request(saga, ANA, CATALOG) is None
        assert saga_view(saga, ANA, CATALOG).settings is None


def test_the_form_sets_one_and_sets_it_back_and_the_settings_say_which(tmp_path: Path):
    path = new_saga(tmp_path)
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        writer.admit("sg", "storyguide")

        def choices() -> list[str]:
            settings = saga_view(saga, SG, CATALOG).settings
            assert settings is not None
            return [each.choice for each in settings.defaults]

        def form() -> FormRequest:
            asked = SagaDefaultForm(group="grogs").request(saga, SG, CATALOG)
            assert asked is not None
            return asked

        by_rule = "As the rules suggest"
        assert choices() == [by_rule] * 3
        activity, *_ = form().asked({}).questions
        assert activity.now == "by_rule" and activity.listing is not None
        # A lesson has somebody else in it, so it is nobody's default.
        offered = [each.key for each in activity.listing.entries]
        assert offered == ["by_rule", "exposure", "practice", "other"]
        asked = form().asked({activity.key: "exposure"})
        assert "Passed over for a character who can't use it." in asked.says
        subject = asked.questions[1]
        assert subject.listing is not None
        keys = {each.cells[0]: each.key for each in subject.listing.entries}
        assert "Brawl" in keys and "Creo" not in keys
        picked = {activity.key: "exposure", subject.key: keys["Brawl"]}
        picked |= {each.key: each.now for each in asked.questions[2:]}
        sent(writer, form().command(picked))
        assert choices() == [by_rule, by_rule, "Exposure: Brawl"]
        sent(writer, form().command({activity.key: "by_rule"}))
        assert choices() == [by_rule] * 3


def test_saved_settings_bring_them_and_older_or_damaged_ones_leave_the_sagas_own(
    tmp_path: Path,
):
    held = DefaultPlans(grogs=BRAWL)
    path = new_saga(tmp_path, info=replace(INFO, default_plans=held))
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        assert save_saga_settings(saga.info(), date(2026, 12, 28), expected=None)
        saved = cast("dict[str, object]", load_settings()[SAVED_SAGA_SETTINGS_KEY])
        older = {key: saved[key] for key in saved if key != "default_plans"}
        sent(writer, setting(CREO, group="magi"))
        sent(writer, setting(None, instead_of=BRAWL))
        own = saga.info().default_plans
        for entry, after, lines in (
            (older, own, []),
            ({**saved, "default_plans": {"grogs": 7}}, own, []),
            (saved, held, ["Default for Grogs: Exposure: Brawl"]),
        ):
            update_settings(**{SAVED_SAGA_SETTINGS_KEY: entry})
            preset = saved_saga_settings()
            assert preset is not None
            view = saga_view(saga, DESKTOP, CATALOG, saved_settings=preset)
            assert view.settings is not None and view.settings.saved is not None
            said = [x for x in view.settings.saved.general_lines if "for Grogs" in x]
            assert said == lines
            sent(writer, load_settings_form(saga.info(), preset).command({}).command)
            assert saga.info().default_plans == after


@pytest.mark.parametrize(
    "wrong",
    [
        {"group": "covenfolk"},
        {"activity": {"name": "nothing", "subjects": []}},
        {"activity": "exposure"},
        {"read": {}},
    ],
)
def test_a_message_that_says_no_such_default_is_malformed(wrong: dict[str, Any]):
    assert decode_client_message(json.dumps(MSG).encode()).type == MSG["type"]
    with pytest.raises(WireProtocolError) as caught:
        decode_client_message(json.dumps({**MSG, **wrong}).encode())
    assert caught.value.code == "malformed"


async def test_a_storyguides_seat_sets_one_over_the_wire_and_a_player_doesnt(
    host: RemoteHost, identity: ident.HostIdentity, saga_path: Path
) -> None:
    sg_ch, sg_pipe, _ = await join_and_sign_in(host, identity.pin, "sg", "storyguide")
    ana_ch, ana_pipe, _ = await join_and_sign_in(host, identity.pin, "ana")
    before = saga_snapshot(saga_path)
    await send_json(ana_ch, {**MSG, "as_role": "player"})
    assert (await recv_answer(ana_ch))["reason"] == "not permitted"
    assert saga_snapshot(saga_path) == before
    await send_json(sg_ch, MSG)
    assert (await recv_answer(sg_ch))["status"] == "applied"
    with SagaReader.open(saga_path) as saga:
        assert saga.info().default_plans == DefaultPlans(grogs=BRAWL)
    for pipe in (sg_pipe, ana_pipe):
        pipe.close_peer()


def test_they_and_a_plan_that_says_only_who_is_away_survive_export_and_undo(
    tmp_path: Path,
):
    away = SeasonPlan(
        id="p",
        character_id="marcus",
        year=1220,
        season="Spring",
        activity=None,
        days_away=20,
    )
    info = replace(INFO, default_plans=DefaultPlans(grogs=BRAWL))
    path = new_saga(tmp_path, GROG, away, info=info)
    with SagaStore.open(path) as store:
        text = export_saga(store)
    with import_saga(text, tmp_path / "copy.armarius") as copy:
        assert (copy.info(), copy.get(SeasonPlan, "p").record) == (info, away)
    with writer_on(path) as writer:
        assert isinstance(advance(writer, path), Applied)
        assert isinstance(writer.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    with SagaStore.open(path) as store:
        assert (store.info(), store.get(SeasonPlan, "p").record) == (info, away)
