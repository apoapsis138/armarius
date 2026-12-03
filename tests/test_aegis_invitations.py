"""Invitations into a covenant's Aegis of the Hearth (DE p. 371): a
participating magus (a participant with The Gift opened to the Hermetic
Arts) gives someone its token, making them a native; any participating
magus may revoke an invitation by name. Natives and the invited reset when
the Aegis is cast again or ends."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pytest
from test_cast_aegis import _Dice, _saga, _values

from ars_magica_manager import aegis, hermetic_works, print_records, seat, viewing
from ars_magica_manager.commands import Confirm, Form, Refuse
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.models import (
    AegisInvitation,
    ArtScore,
    Character,
    Covenant,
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


def test_invite_and_revoke_need_the_right_to_change_the_covenant(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    _guest(saga)
    keep = _raised(saga, ["m"])
    keep.aegis_invited = [AegisInvitation("v", "m")]
    monkeypatch.setattr(seat, "may_change", lambda _saga, record=None: False)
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
