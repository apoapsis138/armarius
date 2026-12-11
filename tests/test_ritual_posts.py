"""A Ritual cast at the table (Cast a Ritual during a Session): its vis
only from pools whoever sits here may change, and its Aegis of the Hearth.
A seat's Aegis, or one cast by someone who may not change the covenant,
waits on the roll for the storyguide's Confirm; the host checks it and
words it again from its own saga. The storyguide's own lands at once. A
Strike puts the covenant's old Aegis back (DE pp. 370-371)."""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from ars_magica_manager import (
    at_table,
    cast_posts,
    chronicle,
    mobile_covenants,
    ritual_posts,
    seat,
    table_rolls,
    viewing,
    vis,
)
from ars_magica_manager.commands import Form, Refuse
from ars_magica_manager.forms import cast_ritual, free_roll
from ars_magica_manager.models import (
    AegisInvitation,
    Book,
    Casting,
    Character,
    Covenant,
    KnownSpell,
    Player,
    Saga,
    Session,
    Spell,
)
from ars_magica_manager.rules import ritual_effects
from tests.test_cast_aegis import _saga
from tests.test_chronicle import Faces

# -- a Session -----------------------------------------------------------------


def _session(saga: Saga, monkeypatch: Any, *faces: int) -> chronicle.Chronicle:
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [
        Session(
            "s1", coming=["ana"], castings=[Casting(player_id="ana", character_id="m")]
        )
    ]
    book = chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(*faces))
    return book


def _cast_at_table(saga: Saga, magus: Character, **changes: Any) -> Any:
    form = cast_ritual.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_ritual.spell_key(magus): "aegis20"}
    values |= cast_ritual._suggested(saga, values)
    return form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC} | changes)


def _last_roll(saga: Saga) -> chronicle.Entry:
    book = chronicle.read(saga, saga.sessions[0])
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL][-1]


class _SeatRoll:
    """A seat's form roll: the host's dice, and what the form finished with."""

    def __init__(self) -> None:
        self.dice = Faces(5)
        self.kept: Any = None

    def finish(self, lines: list[str], kept: Any = None) -> str | None:
        self.kept = kept
        return None

    def cancel(self) -> None:
        pass


class _Seat:
    def __init__(self) -> None:
        self.roll = _SeatRoll()

    def open_form_roll(self, opening: Any, entered: Any = None) -> _SeatRoll:
        return self.roll


# -- vis -----------------------------------------------------------------------


def test_vis_is_offered_only_from_pools_whoever_sits_here_may_change(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    monkeypatch.setattr(
        seat, "may_change", lambda _saga, record=None: not isinstance(record, Covenant)
    )
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    offered = [value for _label, value in fields["vis_from"].options]
    assert vis.COVENANT not in offered and vis.CHARACTER in offered


def test_vis_from_a_pool_they_may_not_change_is_refused(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    saga.covenants[0].possessions = []
    monkeypatch.setattr(
        seat, "may_change", lambda _saga, record=None: not isinstance(record, Covenant)
    )
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    values |= {cast_ritual.spell_key(magus): "wall", "vis_from": vis.COVENANT}
    assert "covenant rights" in (cast_ritual.problem(saga, values) or "")


# -- the form at a Session -----------------------------------------------------


def test_at_a_session_only_the_one_it_opened_on_casts(monkeypatch: pytest.MonkeyPatch):
    saga, magus = _saga()
    other = Character(id="o", name="Other", type="magus", arts=dict(magus.arts))
    other.spells_known = list(magus.spells_known)
    saga.characters.append(other)
    _session(saga, monkeypatch, 5)
    [caster] = [f for f in cast_ritual.fields(saga, magus) if f.key == "caster"]
    assert [value for _label, value in caster.options] == ["m"]


def test_at_a_session_any_covenant_they_can_read_may_have_the_aegis(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    _session(saga, monkeypatch, 5)
    saga.covenants.append(
        Covenant(id="hid", saga_id="s", name="Hidden", played=False, known=False)
    )
    monkeypatch.setattr(seat, "may_change", lambda _saga, record=None: False)
    monkeypatch.setattr(
        viewing,
        "current",
        lambda: chronicle.viewer_of(saga, "ana"),
    )
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    offered = [value for _l, value in fields[cast_ritual.AEGIS_COVENANT].options]
    assert offered == ["c", "far"]


# -- a seat's Aegis ------------------------------------------------------------


def test_a_seat_s_aegis_waits_and_the_covenant_is_unchanged(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    _session(saga, monkeypatch, 5)
    at = _Seat()
    monkeypatch.setattr(at_table, "seat", lambda: at)
    said = " ".join(
        _cast_at_table(saga, magus, **{cast_ritual.AEGIS_PARTICIPANTS: ["g"]})
    )
    assert "waits for the storyguide" in said
    assert saga.covenants[0].aegis_of_the_hearth == 0
    kept = at.roll.kept
    assert kept["target"] == "m"
    assert kept["aegis"]["covenant"] == "c"
    assert kept["aegis"]["penetration"] == 14
    assert kept["aegis"]["participants"] == ["m", "g"]
    # Its own costs are the caster's, spent here as ever.
    assert magus.raw_vis["vim"] < 20


def test_what_a_seat_sends_names_its_spell_not_its_level(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    _session(saga, monkeypatch, 5)
    at = _Seat()
    monkeypatch.setattr(at_table, "seat", lambda: at)
    _cast_at_table(saga, magus)
    sent = json.loads(cast_posts.for_host(at.roll.kept))
    assert sent == {
        "target": "m",
        "aegis": {
            "covenant": "c",
            "spell_id": "aegis20",
            "penetration": 14,
            "participants": ["m"],
        },
    }


def _sent(**aegis: Any) -> str:
    whole = {
        "covenant": "c",
        "spell_id": "aegis20",
        "penetration": 14,
        "participants": ["m", "g"],
    }
    return json.dumps({"target": "m", "aegis": whole | aegis})


def _from_seat(saga: Saga, text: str, *, by: str = "ana") -> Any:
    return cast_posts.from_seat(
        saga, ritual_posts.RITUAL_ROLL, text, character_id="m", by=by
    )


def test_the_host_words_a_seat_s_aegis_again_from_its_own_saga():
    saga, _magus = _saga()
    saga.players = [Player("ana", "Ana")]
    kept = _from_seat(saga, _sent())
    assert not isinstance(kept, str)
    assert kept == {
        "target": "m",
        "aegis": {
            "covenant": "c",
            "level": 20,
            "penetration": 14,
            "year": 1220,
            "season": "Winter",
            "participants": ["m", "g"],
            "spell_id": "aegis20",
        },
    }


def test_a_seat_s_aegis_from_a_tablet_takes_the_tablet_s_level():
    saga, _magus = _saga()
    saga.players = [Player("ana", "Ana")]
    saga.books = [
        Book(
            "tab",
            "Aegis tablet",
            "Casting Tablet",
            spell_id="spell_aegis_of_the_hearth",
            level=35,
            owner_kind="covenant",
            owner_id="c",
        )
    ]
    whole = {"covenant": "c", "tablet_id": "tab", "penetration": 3, "participants": []}
    kept = _from_seat(saga, json.dumps({"target": "m", "aegis": whole}))
    assert not isinstance(kept, str)
    assert kept["aegis"]["level"] == 35
    # The caster is always one of its natives.
    assert kept["aegis"]["participants"] == ["m"]


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("not json", ritual_posts.UNREADABLE),
        (json.dumps({"target": "m"}), ritual_posts.UNREADABLE),
        (_sent(penetration="9"), ritual_posts.UNREADABLE),
        (_sent(spell_id="wall"), ritual_posts.NOT_AEGIS),
        (_sent(spell_id="nothing"), ritual_posts.NOT_AEGIS),
        (_sent(spell_id="", tablet_id=""), ritual_posts.NOT_AEGIS),
        (_sent(tablet_id="tab"), ritual_posts.NOT_AEGIS),
        (_sent(covenant="nowhere"), ritual_posts.NO_COVENANT),
        (
            _sent(penetration=ritual_posts.MOST_PENETRATION + 1),
            ritual_posts.OUT_OF_RANGE,
        ),
        (_sent(penetration=-1), ritual_posts.OUT_OF_RANGE),
        (_sent(participants=["g"] * 31), ritual_posts.TOO_MANY),
        (_sent(participants=["nobody"]), ritual_posts.NO_PARTICIPANT),
        (
            json.dumps({"target": "g", "aegis": json.loads(_sent())["aegis"]}),
            ritual_posts.NOT_THE_CASTER,
        ),
    ],
)
def test_a_seat_s_aegis_out_of_shape_is_refused(text: str, why: str):
    saga, _magus = _saga()
    saga.players = [Player("ana", "Ana")]
    assert _from_seat(saga, text) == why


def test_a_seat_s_aegis_below_level_20_is_refused_at_the_host():
    saga, magus = _saga()
    saga.players = [Player("ana", "Ana")]
    low = Spell("aegis15", "Aegis of the Hearth (15)", "Rego", "Vim", 15, ritual=True)
    saga.spells.append(low)
    magus.spells_known.append(KnownSpell(low.id))
    why = _from_seat(saga, _sent(spell_id=low.id))
    assert why == ritual_effects.aegis_level_problem(15)


def test_a_seat_s_aegis_may_have_the_penetration_of_an_exploding_die():
    saga, _magus = _saga()
    saga.players = [Player("ana", "Ana")]
    kept = _from_seat(saga, _sent(penetration=400))
    assert not isinstance(kept, str)
    assert kept["aegis"]["penetration"] == 400


def test_a_covenant_the_player_can_t_read_is_refused_as_if_missing():
    saga, _magus = _saga()
    saga.players = [Player("ana", "Ana")]
    saga.covenants[1].played, saga.covenants[1].known = False, False
    assert _from_seat(saga, _sent(covenant="far")) == ritual_posts.NO_COVENANT


def test_a_participant_the_player_can_t_read_is_refused_as_if_missing():
    saga, _magus = _saga()
    saga.players = [Player("ana", "Ana")]
    grog = saga.character("g")
    assert grog is not None
    grog.known = False
    assert _from_seat(saga, _sent()) == ritual_posts.NO_PARTICIPANT


def test_a_covenant_that_cant_hold_an_aegis_is_refused_at_the_host(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    saga.players = [Player("ana", "Ana")]
    monkeypatch.setattr(mobile_covenants, "aegis_refused", lambda _s, _c: "At sea.")
    assert _from_seat(saga, _sent()) == "At sea."


def test_only_cast_a_ritual_s_roll_keeps_an_aegis():
    saga, _magus = _saga()
    kept = cast_posts.from_seat(saga, "Cast a Spell", _sent(), character_id="m", by="")
    assert isinstance(kept, str)


# -- Confirm and Strike --------------------------------------------------------


def _waiting_roll(saga: Saga, monkeypatch: pytest.MonkeyPatch) -> chronicle.Entry:
    """Cast by someone who may not change the covenant: the Aegis waits."""
    with monkeypatch.context() as patched:
        patched.setattr(
            seat,
            "may_change",
            lambda _saga, record=None: not isinstance(record, Covenant),
        )
        _cast_at_table(
            saga, saga.characters[0], **{cast_ritual.AEGIS_PARTICIPANTS: ["g"]}
        )
    return _last_roll(saga)


def test_one_who_may_not_change_the_covenant_waits_at_the_host_too(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    book = _session(saga, monkeypatch, 5)
    entry = _waiting_roll(saga, monkeypatch)
    assert entry.body["aegis"]["level"] == 20
    assert saga.covenants[0].aegis_of_the_hearth == 0
    assert cast_posts.waiting(saga, book) == {entry.number}


def test_confirmed_it_raises_the_aegis_and_a_strike_puts_the_old_one_back(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_penetration = 15, 5
    keep.aegis_cast_year, keep.aegis_cast_season = 1210, "Spring"
    keep.aegis_participant_ids = ["old"]
    book = _session(saga, monkeypatch, 5)
    entry = _waiting_roll(saga, monkeypatch)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(5))
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)
    said = " ".join(confirm.apply({f.key: f.value for f in confirm.fields()}))
    assert "Keep's Aegis of the Hearth is now level 20, Penetration 14" in said
    assert (keep.aegis_of_the_hearth, keep.aegis_penetration) == (20, 14)
    assert keep.aegis_participant_ids == ["m", "g"]
    assert any("Penetration 14" in e.details for e in keep.diary)
    book.refresh()
    assert cast_posts.waiting(saga, book) == set()
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Wrong covenant"})
    assert (keep.aegis_of_the_hearth, keep.aegis_penetration) == (15, 5)
    assert (keep.aegis_cast_year, keep.aegis_cast_season) == (1210, "Spring")
    assert keep.aegis_participant_ids == ["old"]


def test_turned_down_the_aegis_is_left_as_it_was(monkeypatch: pytest.MonkeyPatch):
    saga, _magus = _saga()
    book = _session(saga, monkeypatch, 5)
    entry = _waiting_roll(saga, monkeypatch)
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)
    values = {f.key: f.value for f in confirm.fields()}
    said = " ".join(confirm.apply(values | {ritual_posts.RAISE: False}))
    assert said == ritual_posts.NOT_RAISED
    assert saga.covenants[0].aegis_of_the_hearth == 0
    book.refresh()
    assert cast_posts.waiting(saga, book) == set()


def test_a_struck_aegis_waits_no_more(monkeypatch: pytest.MonkeyPatch):
    saga, _magus = _saga()
    book = _session(saga, monkeypatch, 5)
    entry = _waiting_roll(saga, monkeypatch)
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Wrong covenant"})
    assert isinstance(cast_posts.confirm_effects(saga, book, entry.number), Refuse)


def test_a_confirmed_aegis_not_posted_is_put_back_and_still_waits(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    book = _session(saga, monkeypatch, 5)
    entry = _waiting_roll(saga, monkeypatch)
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)

    def unsaved(*_args: Any, **_kw: Any) -> Any:
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(chronicle.Chronicle, "add", unsaved)
        said = " ".join(confirm.apply({f.key: f.value for f in confirm.fields()}))
    assert "couldn't be saved" in said
    assert saga.covenants[0].aegis_of_the_hearth == 0
    assert cast_posts.waiting(saga, book) == {entry.number}


def test_the_storyguide_s_own_aegis_lands_at_once_and_a_strike_undoes_it(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth = 10
    book = _session(saga, monkeypatch, 5)
    _cast_at_table(saga, magus)
    entry = _last_roll(saga)
    assert keep.aegis_of_the_hearth == 20
    assert "aegis" not in entry.body
    assert cast_posts.waiting(saga, book) == set()
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Wrong covenant"})
    assert keep.aegis_of_the_hearth == 10


def test_a_struck_recast_gives_back_the_old_aegis_s_invitations(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_participant_ids = 10, ["m"]
    keep.aegis_invited = [AegisInvitation("g", "m")]
    book = _session(saga, monkeypatch, 5)
    _cast_at_table(saga, magus)
    assert keep.aegis_invited == []
    entry = _last_roll(saga)
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Cast by mistake"})
    assert keep.aegis_invited == [AegisInvitation("g", "m")]


def test_an_older_chronicle_s_aegis_puts_back_nobody_invited():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_participant_ids = 20, ["m"]
    keep.aegis_invited = [AegisInvitation("g", "m")]
    after: chronicle.AegisBody = {
        "covenant": "c",
        "level": 20,
        "penetration": 0,
        "year": None,
        "season": "",
        "participants": ["m"],
    }
    before: chronicle.AegisBody = {**after, "level": 10, "participants": []}
    ritual_posts.restore(saga, before, after)
    assert (keep.aegis_of_the_hearth, keep.aegis_invited) == (10, [])


def test_a_landed_aegis_is_put_back_when_the_roll_isn_t_kept(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    _session(saga, monkeypatch, 5)
    monkeypatch.setattr(
        table_rolls.HostRoll, "finish", lambda *_a: "The Chronicle couldn't be saved."
    )
    said = " ".join(_cast_at_table(saga, magus))
    assert "The roll isn't in the Chronicle" in said
    assert saga.covenants[0].aegis_of_the_hearth == 0


def test_a_refused_roll_leaves_no_diary_line_of_a_raised_aegis(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    _session(saga, monkeypatch, 5)
    monkeypatch.setattr(
        table_rolls.HostRoll, "finish", lambda *_a: "The Chronicle couldn't be saved."
    )
    _cast_at_table(saga, magus)
    assert not any("Aegis" in e.details for e in saga.covenants[0].diary)
    assert not any("now level 20" in e.details for e in magus.diary)


def test_the_storyguide_s_own_aegis_is_in_the_diaries_once_kept(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    _session(saga, monkeypatch, 5)
    _cast_at_table(saga, magus)
    assert any("now level 20" in e.details for e in saga.covenants[0].diary)
    assert any("now level 20" in e.details for e in magus.diary)


def test_striking_an_older_aegis_leaves_a_later_one_standing(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth = 10
    book = _session(saga, monkeypatch, 5, 5)
    _cast_at_table(saga, magus)
    first = _last_roll(saga)
    _cast_at_table(saga, magus, **{cast_ritual.AEGIS_PARTICIPANTS: ["g"]})
    free_roll.strike_form(
        book, saga.sessions[0], first.number, viewing.HOST, saga
    ).apply({"reason": "Wrong covenant"})
    assert keep.aegis_of_the_hearth == 20
    assert keep.aegis_participant_ids == ["m", "g"]


def test_striking_a_confirmed_aegis_since_replaced_leaves_the_new_one(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    keep = saga.covenants[0]
    book = _session(saga, monkeypatch, 5, 5)
    entry = _waiting_roll(saga, monkeypatch)
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)
    confirm.apply({f.key: f.value for f in confirm.fields()})
    _cast_at_table(saga, magus)  # the storyguide's own, raised at once
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Wrong covenant"})
    assert keep.aegis_of_the_hearth == 20
    assert keep.aegis_participant_ids == ["m"]


def test_confirm_checks_again_that_the_covenant_may_hold_an_aegis(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    book = _session(saga, monkeypatch, 5)
    entry = _waiting_roll(saga, monkeypatch)
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)
    monkeypatch.setattr(mobile_covenants, "aegis_refused", lambda _s, _c: "At sea.")
    said = " ".join(confirm.apply({f.key: f.value for f in confirm.fields()}))
    assert said == "At sea."
    assert saga.covenants[0].aegis_of_the_hearth == 0


def test_confirm_refuses_a_waiting_aegis_below_level_20(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, _magus = _saga()
    book = _session(saga, monkeypatch, 5)
    entry = _waiting_roll(saga, monkeypatch)
    monkeypatch.setattr(ritual_posts, "_aegis", _at_level(ritual_posts._aegis, 15))
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)
    said = " ".join(confirm.apply({f.key: f.value for f in confirm.fields()}))
    assert said == ritual_effects.aegis_level_problem(15)
    assert saga.covenants[0].aegis_of_the_hearth == 0


def _at_level(aegis_of: Any, level: int) -> Any:
    """`aegis_of`, as an older save might have kept it, at `level`."""
    return lambda pending: dataclasses.replace(aegis_of(pending), level=level)


def test_a_waiting_aegis_whose_caster_left_says_so(monkeypatch: pytest.MonkeyPatch):
    saga, _magus = _saga()
    book = _session(saga, monkeypatch, 5)
    entry = _waiting_roll(saga, monkeypatch)
    saga.characters = [c for c in saga.characters if c.id != "m"]
    refused = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(refused, Refuse)
    assert refused.why == "That Ritual's caster is no longer in the saga."


def test_a_form_opened_before_the_session_raises_no_aegis_it_may_not_change(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    form = cast_ritual.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_ritual.spell_key(magus): "aegis20"}
    values |= cast_ritual._suggested(saga, values)
    _session(saga, monkeypatch, 5)
    monkeypatch.setattr(
        seat, "may_change", lambda _saga, record=None: not isinstance(record, Covenant)
    )
    said = " ".join(form.apply(values))
    assert "Cast the Ritual again to roll at the table" in said
    assert saga.covenants[0].aegis_of_the_hearth == 0
    assert magus.raw_vis["vim"] == 20


def test_vis_is_offered_from_any_caster_s_pools_and_follows_the_caster(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    other = Character(id="o", name="Other", type="magus", arts=dict(magus.arts))
    other.spells_known = list(magus.spells_known)
    saga.characters.append(other)
    monkeypatch.setattr(
        seat,
        "may_change",
        lambda _saga, record=None: record is not other and record is not magus,
    )
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    offered = [value for _label, value in fields["vis_from"].options]
    assert vis.CHARACTER not in offered  # neither caster's own
    monkeypatch.setattr(
        seat, "may_change", lambda _saga, record=None: record is not other
    )
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    assert vis.CHARACTER in [value for _label, value in fields["vis_from"].options]
    values = {key: f.value for key, f in fields.items()}
    fills = fields["caster"].fills
    assert fills is not None
    assert fills(values | {"caster": "o"})["vis_from"] != vis.CHARACTER


def test_a_seat_never_reads_a_waiting_or_replaced_aegis():
    assert {"aegis", "aegis_before", "aegis_after"} <= set(
        chronicle.KINDS[chronicle.FORM_ROLL].held_back
    )
    assert {"aegis_before", "aegis_after"} <= set(
        chronicle.KINDS[chronicle.SPELL_EFFECTS].held_back
    )


def test_aegis_of_reads_back_what_set_aegis_wrote():
    keep = Covenant(id="c", saga_id="s", name="Keep")
    aegis = ritual_effects.Aegis(20, 14, 1220, "Winter", ("m",))
    ritual_effects.set_aegis(keep, aegis)
    assert ritual_effects.aegis_of(keep) == aegis
