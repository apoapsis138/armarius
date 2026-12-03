"""Invitations into a covenant's Aegis of the Hearth (DE p. 371): a
participating magus (a participant with The Gift opened to the Hermetic
Arts) gives someone its token, making them a native; any participating
magus may revoke an invitation by name. Natives and the invited reset when
the Aegis is cast again or ends."""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Any

import pytest
from test_cast_aegis import _Dice, _saga, _values

from ars_magica_manager import (
    aegis,
    aegis_invites,
    hermetic_works,
    players,
    print_records,
    seat,
    section_verbs,
    storage,
    viewing,
)
from ars_magica_manager.commands import Confirm, Form, Refuse
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.models import (
    AegisInvitation,
    ArtScore,
    Character,
    Covenant,
    Player,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.sections import AEGIS_SECTION, INVITED_SECTION


def _raised(saga: Saga, participants: list[str]) -> Covenant:
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_penetration = 20, 5
    keep.aegis_cast_season, keep.aegis_cast_year = "Winter", 1220
    keep.aegis_participant_ids = participants
    return keep


def _guest(saga: Saga) -> Character:
    guest = Character(id="v", name="Viator", type="companion")
    saga.characters.append(guest)
    return guest


def _invite(saga: Saga, covenant: Covenant) -> Form:
    form = hermetic_works.invite_form(saga, covenant)
    assert isinstance(form, Form)
    return form


def _form_values(form: Form, changes: dict[str, Any]) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields()} | changes


# -- the record ----------------------------------------------------------------


def test_an_older_save_loads_with_nobody_invited():
    covenant = Covenant.from_dict({"id": "c", "saga_id": "s", "name": "Keep"})
    assert covenant.aegis_invited == []


def test_an_invitation_survives_saving_and_loading():
    covenant = Covenant(id="c", saga_id="s", name="Keep")
    covenant.aegis_invited = [AegisInvitation("v", "m")]
    again = Covenant.from_dict(asdict(covenant))
    assert again.aegis_invited == [AegisInvitation("v", "m")]


def test_an_invitation_naming_nobody_is_refused_on_loading():
    with pytest.raises(ValueError, match="invit"):
        Covenant.from_dict(
            {
                "id": "c",
                "saga_id": "s",
                "name": "Keep",
                "aegis_invited": [{"giver_id": "m"}],
            }
        )


@pytest.mark.parametrize("invited", [["v"], "v", [None]])
def test_an_invited_list_of_the_wrong_shape_is_refused_on_loading(invited: Any):
    with pytest.raises(ValueError, match="invit"):
        Covenant.from_dict(
            {"id": "c", "saga_id": "s", "name": "Keep", "aegis_invited": invited}
        )


# -- participating magi --------------------------------------------------------


def test_a_participating_magus_is_a_gifted_participant_opened_to_the_arts():
    saga, magus = _saga()
    apprentice = Character(
        id="a",
        name="Discipula",
        type="companion",
        virtues_flaws=[VirtueFlawInstance(vf_id="vf_the_gift")],
        arts={"creo": ArtScore(xp=5)},
    )
    unopened = Character(
        id="u",
        name="Rudis",
        type="companion",
        virtues_flaws=[VirtueFlawInstance(vf_id="vf_the_gift")],
    )
    outsider = Character(id="o", name="Peregrinus", type="magus")
    saga.characters += [apprentice, unopened, outsider]
    keep = _raised(saga, ["m", "g", "a", "u"])
    assert aegis.participating_magi(saga, keep) == [magus, apprentice]


# -- Invite --------------------------------------------------------------------


def test_invite_gives_the_token_and_writes_the_diary():
    saga, _magus = _saga()
    guest = _guest(saga)
    keep = _raised(saga, ["m"])
    form = _invite(saga, keep)
    assert form.title == hermetic_works.INVITE
    values = _form_values(form, {hermetic_works.INVITED: guest.id})
    assert values[hermetic_works.GIVER] == "m"
    assert form.validate is not None and form.validate(values) is None
    form.apply(values)
    assert keep.aegis_invited == [AegisInvitation("v", "m")]
    line = keep.diary[-1]
    assert (line.year, line.season) == (1220, "Winter")
    assert line.category == aegis.DEFENCE
    assert "Viator" in line.details and "Custos" in line.details


def test_invite_offers_only_those_not_native_already():
    saga, _magus = _saga()
    guest = _guest(saga)
    keep = _raised(saga, ["m", "g"])
    form = _invite(saga, keep)
    (invited,) = [f for f in form.fields() if f.key == hermetic_works.INVITED]
    assert [value for _label, value in invited.options] == [guest.id]
    keep.aegis_invited = [AegisInvitation(guest.id, "m")]
    assert isinstance(hermetic_works.invite_form(saga, keep), Refuse)


def test_invite_offers_only_participating_magi_as_givers():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m", "g"])
    form = _invite(saga, keep)
    (giver,) = [f for f in form.fields() if f.key == hermetic_works.GIVER]
    assert [value for _label, value in giver.options] == ["m"]
    assert form.validate is not None
    values = _form_values(form, {hermetic_works.GIVER: "g"})
    assert form.validate(values)


def test_invite_with_no_aegis_up_is_refused():
    saga, _magus = _saga()
    _guest(saga)
    refused = hermetic_works.invite_form(saga, saga.covenants[0])
    assert isinstance(refused, Refuse)
    assert "no Aegis" in refused.why


def test_invite_with_no_participating_magus_is_refused():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["g"])
    refused = hermetic_works.invite_form(saga, keep)
    assert isinstance(refused, Refuse)
    assert "participating magus" in refused.why


def test_invite_and_revoke_need_covenant_rights_or_a_participating_magus_played(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("v", "m")]
    monkeypatch.setattr(players, "may_change_as", lambda *_args: False)
    assert isinstance(hermetic_works.invite_form(saga, keep), Refuse)
    assert isinstance(hermetic_works.revoke(saga, keep, 0), Refuse)


# -- Revoke --------------------------------------------------------------------


def test_revoke_takes_the_token_back_and_writes_the_diary():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("g", "m"), AegisInvitation("v", "m")]
    confirm = hermetic_works.revoke(saga, keep, 1)
    assert isinstance(confirm, Confirm) and "Viator" in confirm.question
    confirm.apply()
    assert keep.aegis_invited == [AegisInvitation("g", "m")]
    line = keep.diary[-1]
    assert line.category == aegis.DEFENCE and "Viator" in line.details


def test_revoke_with_no_aegis_up_is_refused():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_invited = [AegisInvitation("g", "m")]
    refused = hermetic_works.revoke(saga, keep, 0)
    assert isinstance(refused, Refuse) and "no Aegis" in refused.why


def test_revoke_with_no_participating_magus_is_refused():
    saga, _magus = _saga()
    keep = _raised(saga, ["g"])
    keep.aegis_invited = [AegisInvitation("m")]
    refused = hermetic_works.revoke(saga, keep, 0)
    assert isinstance(refused, Refuse) and "participating magus" in refused.why


def test_invite_checks_again_on_saving_that_the_aegis_is_up():
    saga, _magus = _saga()
    guest = _guest(saga)
    keep = _raised(saga, ["m"])
    form = _invite(saga, keep)
    values = _form_values(form, {hermetic_works.INVITED: guest.id})
    keep.aegis_of_the_hearth = 0
    assert form.validate is not None and form.validate(values)


def test_invite_refuses_someone_it_did_not_offer():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m"])
    form = _invite(saga, keep)
    values = _form_values(form, {hermetic_works.INVITED: "nobody"})
    assert form.validate is not None and form.validate(values)


def test_the_printed_record_lists_the_invited():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("v", "m")]
    words = repr(print_records.covenant_document(saga, keep).blocks)
    assert "Invited" in words and "Viator" in words


def test_the_invited_list_is_the_sections_invite_and_revoke():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("v", "m")]
    tab = hermetic_works.tab(saga, keep)
    assert [p.section_id for p in tab.parts()][:2] == [AEGIS_SECTION, INVITED_SECTION]
    ops = hermetic_works.covenant_ops(saga, keep)[INVITED_SECTION]
    assert ops.add is not None and ops.remove is not None and ops.edit is None
    assert ops.rows() == ["Viator"]
    (invited,) = [p for p in tab.lists if p.section_id == INVITED_SECTION]
    assert invited.nouns == (hermetic_works.INVITE, "", hermetic_works.REVOKE)
    grid = invited.grid(saga, hermetic_works.manors_of(keep))
    assert grid.rows == [["Viator", "Custos"]]


def test_an_invited_native_the_reader_cant_see_is_left_out(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    guest = _guest(saga)
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("g", "m"), AegisInvitation("v", "m")]
    monkeypatch.setattr(
        viewing, "reads", lambda record=None, part="": record is not guest
    )
    tab = hermetic_works.tab(saga, keep)
    (invited,) = [p for p in tab.lists if p.section_id == INVITED_SECTION]
    grid = invited.grid(saga, hermetic_works.manors_of(keep))
    assert grid.rows == [["Bruna", "Custos"]] and grid.keys == [0]


# -- a Player who plays a participating magus ----------------------------------


def _played(saga: Saga, *, rights: bool = False) -> Player:
    """Saga Player Pia, who plays Custos (m), with or without covenant
    rights; a second participating magus, Altera (n), nobody plays."""
    player = Player(id="pia", name="Pia", covenant_rights=rights)
    saga.players.append(player)
    saga.character("m").background.player_ids = ["pia"]  # type: ignore[union-attr]
    other = Character(id="n", name="Altera", type="magus", arts={"vim": ArtScore(xp=5)})
    saga.characters.append(other)
    return player


def _seated(saga: Saga, player: Player) -> None:
    """The saga saved, then Pia seated at the host's own window."""
    storage.save_saga(saga)
    seat.sign_in(saga, player)


def test_a_player_invites_as_their_own_magus_on_the_hosts_window():
    saga, _magus = _saga()
    guest = _guest(saga)
    keep = _raised(saga, ["m", "n"])
    _seated(saga, _played(saga))
    form = _invite(saga, keep)
    (giver,) = [f for f in form.fields() if f.key == hermetic_works.GIVER]
    assert [value for _label, value in giver.options] == ["m"]
    values = _form_values(form, {hermetic_works.INVITED: guest.id})
    assert form.validate is not None and form.validate(values) is None
    assert not form.apply(values)
    assert keep.aegis_invited == [AegisInvitation("v", "m")]
    assert "Viator" in keep.diary[-1].details
    # Saved past the guard, and kept by the window's own save after.
    storage.save_saga(saga)
    again = storage.load_saga(saga.id).covenants[0]
    assert again.aegis_invited == [AegisInvitation("v", "m")]
    assert "Viator" in again.diary[-1].details


def test_a_player_revokes_as_their_own_magus_on_the_hosts_window():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m", "n"])
    keep.aegis_invited = [AegisInvitation("v", "n")]
    _seated(saga, _played(saga))
    confirm = hermetic_works.revoke(saga, keep, 0)
    assert isinstance(confirm, Confirm)
    confirm.apply()
    assert keep.aegis_invited == []
    storage.save_saga(saga)
    assert storage.load_saga(saga.id).covenants[0].aegis_invited == []


@pytest.mark.parametrize("plays_a_participant", [True, False])
def test_invited_keeps_its_verbs_for_a_player_who_plays_a_participating_magus(
    plays_a_participant: bool,
):
    """Without covenant rights the covenant page has no Add, Edit or
    Delete, but Invited keeps Invite and Revoke for a Player who plays a
    participating magus of its Aegis."""
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m", "n"] if plays_a_participant else ["n"])
    _seated(saga, _played(saga))
    seat.show(saga, keep)
    table = section_verbs.ops_of(saga, keep)
    invited = table[INVITED_SECTION]
    assert (invited.add is not None, invited.remove is not None) == (
        plays_a_participant,
        plays_a_participant,
    )
    assert seat.read_only(INVITED_SECTION) is not plays_a_participant
    assert table[AEGIS_SECTION].edit is None
    assert seat.read_only(AEGIS_SECTION)


def test_the_window_keeps_back_what_else_the_player_may_not_change():
    saga, _magus = _saga()
    guest = _guest(saga)
    keep = _raised(saga, ["m"])
    _seated(saga, _played(saga))
    keep.aura = 9
    form = _invite(saga, keep)
    form.apply(_form_values(form, {hermetic_works.INVITED: guest.id}))
    again = storage.load_saga(saga.id).covenants[0]
    assert again.aegis_invited == [AegisInvitation("v", "m")]
    assert again.aura == 3


def test_given_by_offers_every_participating_magus_with_covenant_rights():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m", "n"])
    _seated(saga, _played(saga, rights=True))
    (giver,) = [
        f for f in _invite(saga, keep).fields() if f.key == hermetic_works.GIVER
    ]
    assert [value for _label, value in giver.options] == ["m", "n"]


def test_a_player_whose_magus_did_not_take_part_may_not_invite_or_revoke():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["n"])
    keep.aegis_invited = [AegisInvitation("v", "n")]
    _seated(saga, _played(saga))
    assert isinstance(hermetic_works.invite_form(saga, keep), Refuse)
    assert isinstance(hermetic_works.revoke(saga, keep, 0), Refuse)
    assert not aegis_invites.may_invite(saga, keep, viewing.current())


# -- the one rule --------------------------------------------------------------


def _call(**given: str) -> aegis_invites.AegisCall:
    found = {"covenant_id": "c", "invited_id": "v", "magus_id": "m"} | given
    return aegis_invites.AegisCall(aegis_invites.INVITE, **found)


def _pia(saga: Saga) -> viewing.Viewer:
    return viewing.viewer_for(_played(saga))


def test_the_rule_lets_a_player_invite_as_their_own_magus():
    saga, _magus = _saga()
    _guest(saga)
    _raised(saga, ["m", "n"])
    assert aegis_invites.why_not(saga, _pia(saga), _call()) is None


@pytest.mark.parametrize(
    "call",
    [
        _call(covenant_id="nowhere"),
        _call(invited_id="nobody"),
        _call(magus_id="nobody"),
        _call(magus_id="n"),
        replace(_call(), kind="bless"),
    ],
    ids=[
        "no covenant",
        "no invited",
        "no magus",
        "a magus the player doesn't play",
        "a verb not known",
    ],
)
def test_the_rule_refuses_a_name_it_cant_take_uniformly(call: aegis_invites.AegisCall):
    saga, _magus = _saga()
    _guest(saga)
    _raised(saga, ["m", "n"])
    assert aegis_invites.why_not(saga, _pia(saga), call) == aegis_invites.UNKNOWN


def test_the_rule_refuses_a_hidden_record_as_one_that_isnt_there():
    saga, _magus = _saga()
    guest = _guest(saga)
    keep = _raised(saga, ["m"])
    viewer = _pia(saga)
    guest.known = False
    assert aegis_invites.why_not(saga, viewer, _call()) == aegis_invites.UNKNOWN
    guest.known = True
    keep.played, keep.known = False, False
    assert aegis_invites.why_not(saga, viewer, _call()) == aegis_invites.UNKNOWN


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (lambda keep: setattr(keep, "aegis_of_the_hearth", 0), "no Aegis"),
        (lambda keep: setattr(keep, "aegis_participant_ids", ["n"]), "participating"),
        (
            lambda keep: setattr(keep, "aegis_invited", [AegisInvitation("v", "n")]),
            "native",
        ),
    ],
    ids=["no Aegis up", "no longer taking part", "native already"],
)
def test_the_rule_gives_a_plain_reason_for_what_may_have_changed_since(
    change: Any, why: str
):
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m", "n"])
    viewer = _pia(saga)
    change(keep)
    found = aegis_invites.why_not(saga, viewer, _call())
    assert found and found != aegis_invites.UNKNOWN and why in found


def test_the_rule_gives_a_plain_reason_for_an_invitation_revoked_since():
    saga, _magus = _saga()
    _guest(saga)
    _raised(saga, ["m"])
    revoking = replace(_call(), kind=aegis_invites.REVOKE)
    found = aegis_invites.why_not(saga, _pia(saga), revoking)
    assert found and found != aegis_invites.UNKNOWN


def test_the_rule_lets_any_participating_magus_revoke_whoever_gave_it():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m", "n"])
    keep.aegis_invited = [AegisInvitation("v", "n")]
    revoking = replace(_call(), kind=aegis_invites.REVOKE)
    assert aegis_invites.why_not(saga, _pia(saga), revoking) is None


def test_the_rule_lets_a_player_revoke_an_invitation_of_someone_gone():
    saga, _magus = _saga()
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("gone", "m")]
    revoking = replace(_call(invited_id="gone"), kind=aegis_invites.REVOKE)
    assert aegis_invites.why_not(saga, _pia(saga), revoking) is None
    inviting = _call(invited_id="gone")
    assert aegis_invites.why_not(saga, _pia(saga), inviting) == aegis_invites.UNKNOWN


def test_with_covenant_rights_the_rule_lets_them_act_as_any_participating_magus():
    saga, _magus = _saga()
    _guest(saga)
    _raised(saga, ["m", "n"])
    viewer = viewing.viewer_for(_played(saga, rights=True))
    assert aegis_invites.why_not(saga, viewer, _call(magus_id="n")) is None


def test_a_grog_who_took_part_never_gives_a_token():
    saga, _magus = _saga()
    _guest(saga)
    _raised(saga, ["m", "g"])
    viewer = _pia(saga)
    saga.character("g").background.player_ids = ["pia"]  # type: ignore[union-attr]
    assert [c.id for c in aegis_invites.magi_for(saga, saga.covenants[0], viewer)] == [
        "m"
    ]
    assert aegis_invites.why_not(saga, viewer, _call(magus_id="g"))


# -- clearing ------------------------------------------------------------------


def test_casting_the_aegis_again_clears_the_invited():
    saga, magus = _saga()
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("g", "m")]
    cast_ritual.cast(saga, _values(saga, magus), _Dice(5))
    assert keep.aegis_invited == []


def test_a_lost_aegis_clears_the_invited():
    saga, _magus = _saga()
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("g", "m")]
    aegis.lost(keep, 1221, "Spring", "the covenant moved.")
    assert keep.aegis_invited == []


def test_edit_aegis_at_level_0_clears_the_invited():
    saga, _magus = _saga()
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("g", "m")]
    form = hermetic_works.aegis_form(saga, keep)
    assert isinstance(form, Form)
    form.apply(_form_values(form, {hermetic_works.LEVEL: 0}))
    assert keep.aegis_invited == []


# -- Edit Aegis ----------------------------------------------------------------


def test_edit_aegis_sets_the_invited_keeping_who_gave_each_token():
    saga, _magus = _saga()
    guest = _guest(saga)
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("g", "m")]
    form = hermetic_works.aegis_form(saga, keep)
    assert isinstance(form, Form)
    values = _form_values(form, {})
    assert values[hermetic_works.INVITED_IDS] == ["g"]
    values[hermetic_works.INVITED_IDS] = ["g", guest.id]
    assert form.validate is not None and form.validate(values) is None
    diary = list(keep.diary)
    form.apply(values)
    assert keep.aegis_invited == [AegisInvitation("g", "m"), AegisInvitation("v")]
    assert keep.diary == diary


def test_edit_aegis_forgets_a_giver_who_no_longer_took_part():
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m", "g"])
    keep.aegis_invited = [AegisInvitation("v", "m")]
    form = hermetic_works.aegis_form(saga, keep)
    assert isinstance(form, Form)
    form.apply(_form_values(form, {hermetic_works.PARTICIPANTS: ["g"]}))
    assert keep.aegis_invited == [AegisInvitation("v")]


def test_the_level_says_0_forgets_the_invited_too():
    saga, _magus = _saga()
    form = hermetic_works.aegis_form(saga, _raised(saga, ["m"]))
    assert isinstance(form, Form)
    (level,) = [f for f in form.fields() if f.key == hermetic_works.LEVEL]
    assert "invited" in level.hint


def test_edit_aegis_refuses_a_participant_among_the_invited():
    saga, _magus = _saga()
    keep = _raised(saga, ["m", "g"])
    form = hermetic_works.aegis_form(saga, keep)
    assert isinstance(form, Form) and form.validate is not None
    values = _form_values(form, {hermetic_works.INVITED_IDS: ["g"]})
    assert "Bruna" in (form.validate(values) or "")
