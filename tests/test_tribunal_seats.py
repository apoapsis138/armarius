"""A seat for every sigil: each seat in the hall is one voting sigil, with
an owner and whoever holds it; a held sigil sits with its holder's
covenant, so it moves with them; the Tribunal's customs group the hall
and say who may vote, each seat that may not keeping its place, faded,
with its reason."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from support import everything_saga

from ars_magica_manager import hall, meeting, storage, tribunal_packages
from ars_magica_manager.forms import character as character_forms
from ars_magica_manager.forms import proxy as proxy_forms
from ars_magica_manager.models import (
    CORE_PACKAGE,
    Case,
    Character,
    Covenant,
    HermeticBackground,
    Saga,
    Tribunal,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import rhine_ranks as ranks
from ars_magica_manager.tribunal_packages import (
    ENVOYS_AND_REDCAPS,
    Envoy,
    Sigil,
    alps,
    grand,
    hibernia,
    provence,
)


def _tribunal(saga: Saga, package: str = CORE_PACKAGE) -> Tribunal:
    tribunal = saga.tribunal("rhine")
    assert tribunal is not None
    tribunal.package = package
    return tribunal


def _covenant(saga: Saga, ident: str) -> Covenant:
    found = saga.covenant(ident)
    assert found is not None
    return found


def _magus(
    ident: str, name: str, covenant: str, house: str = "house_tytalus", **hermetic: Any
) -> Character:
    return Character(
        id=ident,
        name=name,
        type="magus",
        covenant_id=covenant,
        hermetic=HermeticBackground(house=house, **hermetic),
    )


def _seats(saga: Saga, tribunal: Tribunal, covenant: str) -> list[Sigil]:
    return meeting.seats_of(
        saga, tribunal, meeting.record(saga, tribunal), _covenant(saga, covenant)
    )


def test_a_held_sigil_sits_with_its_holder():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    saga.characters += [
        _magus("m_away", "Aelfric", "cov1", sigil_holder="m_hold"),
        _magus("m_hold", "Holda", "cov_sketch", house="house_bonisagus"),
    ]
    keep = _seats(saga, tribunal, "cov1")
    assert [s.who for s in keep] == ["Leandro"]
    fengheld = _seats(saga, tribunal, "cov_sketch")
    held = [s for s in fengheld if s.magus_id == "m_away"]
    assert held == [
        Sigil(
            "Aelfric",
            "house_tytalus",
            "cov_sketch",
            "m_away",
            "Holda",
            True,
            holder_id="m_hold",
        )
    ]
    record = meeting.record(saga, tribunal)
    # Holda and two unnamed magi (Severinus, the Praeco, has no vote);
    # Aelfric's sigil and the proxy Fengheld carries.
    assert meeting.present(saga, tribunal, record, _covenant(saga, "cov_sketch")) == (
        3,
        2,
    )
    assert meeting.present(saga, tribunal, record, _covenant(saga, "cov1")) == (1, 0)
    # Holda moves to Keep, and the sigil goes with her.
    saga.character("m_hold").covenant_id = "cov1"  # type: ignore[union-attr]
    assert [s.who for s in _seats(saga, tribunal, "cov1")] == [
        "Leandro",
        "Holda",
        "Aelfric",
    ]


def test_a_tremere_parens_holds_their_filius_s_sigil():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    saga.characters += [
        _magus("m_fil", "Filius", "cov1", house="house_tremere", parens="Parens"),
        _magus("m_par", "Parens", "cov_sketch", house="house_tremere"),
    ]
    assert "m_fil" not in {s.magus_id for s in _seats(saga, tribunal, "cov1")}
    held = [s for s in _seats(saga, tribunal, "cov_sketch") if s.magus_id == "m_fil"]
    assert [(s.holder, s.proxy, s.out) for s in held] == [("Parens", True, "")]


def test_a_sigil_held_outside_the_hall_keeps_its_seat_out_of_the_vote():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    saga.covenants.append(
        Covenant(id="cov_far", saga_id="s", name="Far", tribunal_id="elsewhere")
    )
    saga.characters += [
        _magus("m_away", "Aelfric", "cov1", sigil_holder="m_far"),
        _magus("m_far", "Faramund", "cov_far"),
    ]
    seat = next(s for s in _seats(saga, tribunal, "cov1") if s.magus_id == "m_away")
    assert seat.out == "Held by Faramund, who doesn't sit at this Tribunal"


def test_a_held_sigil_whose_holder_is_absent_casts_no_vote():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    saga.characters += [
        _magus("m_away", "Aelfric", "cov1", sigil_holder="m_hold"),
        _magus("m_hold", "Holda", "cov_sketch"),
    ]
    meeting.mark_absent(saga, tribunal, _covenant(saga, "cov_sketch"), "m_hold")
    seats = {s.magus_id: s for s in _seats(saga, tribunal, "cov_sketch")}
    assert seats["m_hold"].out == meeting.ABSENT
    assert seats["m_away"].out == "Its holder, Holda, is absent"


def test_the_praeco_has_no_seat_but_casts_the_sigils_they_hold():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    saga.characters.append(
        _magus("m_away", "Aelfric", "cov1", sigil_holder="mag_sketch")
    )
    seats = _seats(saga, tribunal, "cov_sketch")
    assert "mag_sketch" not in {s.magus_id for s in seats if not s.proxy}
    held = next(s for s in seats if s.magus_id == "m_away")
    assert (held.holder, held.out) == ("Severinus", "")


def test_a_magus_with_no_vote_of_their_own_has_no_seat_with_a_holder():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    severinus = saga.character("mag_sketch")
    assert severinus is not None
    severinus.hermetic.sigil_holder = "mag1"
    assert [s.who for s in _seats(saga, tribunal, "cov1")] == ["Leandro"]


def test_a_tremere_whose_parens_is_not_in_the_saga_keeps_a_voting_seat():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    saga.characters.append(
        _magus("m_fil", "Filius", "cov1", house="house_tremere", parens="Nobody")
    )
    [seat] = [s for s in _seats(saga, tribunal, "cov1") if s.magus_id == "m_fil"]
    assert (seat.holder, seat.out) == ("Nobody", "")
    meeting.mark_absent(saga, tribunal, _covenant(saga, "cov1"), "m_fil")
    [seat] = [s for s in _seats(saga, tribunal, "cov1") if s.magus_id == "m_fil"]
    assert seat.out == meeting.ABSENT


def test_the_sigils_a_magus_holds_by_name_sit_with_them():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    leandro = saga.character("mag1")
    assert leandro is not None
    leandro.hermetic.held_sigils = ["Notatus"]
    seats = _seats(saga, tribunal, "cov1")
    assert seats[-1] == Sigil(
        "Notatus", None, "cov1", holder="Leandro", proxy=True, holder_id="mag1"
    )
    record = meeting.record(saga, tribunal)
    assert meeting.votes_of(saga, tribunal, record, _covenant(saga, "cov1")) == 2


def _outs(seats: list[Sigil]) -> list[tuple[str, str]]:
    return [(s.who, s.out) for s in seats]


def test_a_rhine_magus_holds_retired_sigils_as_their_rank_allows():
    saga = everything_saga()
    tribunal = _tribunal(saga, "rhine")
    saga.characters += [
        _magus("m_j", "Jorn", "cov1", held_sigils=["Old A"]),
        _magus("m_m", "Mara", "cov1", held_sigils=["Old B", "Old C"]),
        _magus("m_a", "Arno", "cov1", held_sigils=["Old D", "Old E", "Old F"]),
    ]
    saga.character("m_m").virtues_flaws.append(  # type: ignore[union-attr]
        VirtueFlawInstance(ranks.MASTER)
    )
    saga.character("m_a").virtues_flaws.append(  # type: ignore[union-attr]
        VirtueFlawInstance(ranks.ARCHMAGE)
    )
    held = [s for s in _seats(saga, tribunal, "cov1") if s.proxy]
    assert _outs(held) == [
        ("Old A", "A journeyman holds no retired magus's sigil (GotF p. 16)"),
        ("Old B", ""),
        ("Old C", "A master holds one retired magus's sigil (GotF p. 16)"),
        ("Old D", ""),
        ("Old E", ""),
        ("Old F", "An archmage holds two retired magi's sigils (GotF p. 16)"),
    ]


def test_an_alps_magus_votes_only_from_a_chair_and_not_ostracised():
    saga = everything_saga()
    tribunal = _tribunal(saga, "alps")
    saga.characters += [
        _magus("m_x", "Xaver", "cov1"),
        _magus("m_o", "Otmar", "cov1", held_sigils=["Old A"]),
    ]
    alps.chairs(tribunal)["cov1"] = 1
    alps.ostracised(tribunal).append(
        {"character_id": "m_o", "year": saga.current_year - 1}
    )
    seats = _outs(_seats(saga, tribunal, "cov1"))
    assert seats == [
        ("Leandro", ""),
        ("Xaver", "No chair bought for them (SoI pp. 9-10)"),
        ("Otmar", f"Ostracised until {saga.current_year + 20} (SoI p. 12)"),
        # The sigils an ostracised magus carries still count (p. 12).
        ("Old A", ""),
    ]


def test_an_ostracised_magus_s_own_sigil_casts_no_vote_whoever_holds_it():
    saga = everything_saga()
    tribunal = _tribunal(saga, "alps")
    saga.characters.append(_magus("m_o", "Otmar", "cov_sketch", sigil_holder="mag1"))
    alps.ostracised(tribunal).append(
        {"character_id": "m_o", "year": saga.current_year - 1}
    )
    held = [s for s in _seats(saga, tribunal, "cov1") if s.magus_id == "m_o"]
    assert _outs(held) == [
        ("Otmar", f"Ostracised until {saga.current_year + 20} (SoI p. 12)")
    ]


def test_a_newcomer_not_granted_residency_at_this_meeting_casts_no_vote():
    saga = everything_saga()
    tribunal = _tribunal(saga, "provence")
    year = saga.current_year
    provence.meetings(tribunal).extend([year - 14, year - 7, year])
    provence.attended(tribunal)["mag1"] = [year]
    record = tribunal.meeting = meeting.record(saga, tribunal)
    record["provence_residency"] = {"newcomers": ["mag1"], "granted": []}
    assert _outs(_seats(saga, tribunal, "cov1")) == [
        (
            "Leandro",
            "Not resident: a newcomer not granted residency at this meeting "
            "(F&F p. 22)",
        )
    ]
    record["provence_residency"]["granted"] = ["mag1"]
    assert _outs(_seats(saga, tribunal, "cov1")) == [("Leandro", "")]


def test_a_provencal_magus_votes_only_as_a_resident():
    saga = everything_saga()
    tribunal = _tribunal(saga, "provence")
    provence.departed(tribunal)["mag1"] = {"year": 1215}
    seats = _outs(_seats(saga, tribunal, "cov1"))
    assert seats == [
        ("Leandro", "Not resident: registered their departure in 1215 (F&F p. 22)")
    ]


def _envoy_groups(saga: Saga, tribunal: Tribunal) -> list[tuple[str, list[str]]]:
    return [
        (group.name, [s.who for s in seats])
        for group, seats in meeting.seating(
            saga, tribunal, meeting.record(saga, tribunal)
        )
        if isinstance(group, Envoy)
    ]


def test_hibernia_s_ambassadors_sit_together():
    saga = everything_saga()
    tribunal = _tribunal(saga, "hibernia")
    hibernia.ambassadors(tribunal).extend(
        [
            {"name": "Aed", "faction": "The Coill Trí", "confirmed": True},
            {"name": "Bran", "faction": "The Tuatha", "confirmed": True},
        ]
    )
    assert _envoy_groups(saga, tribunal) == [
        (ENVOYS_AND_REDCAPS, ["Aed, for The Coill Trí", "Bran, for The Tuatha"])
    ]


def test_stonehenge_s_quaesitores_have_a_redcap_cast_their_sigils():
    saga = everything_saga()
    tribunal = _tribunal(saga, "stonehenge")
    saga.characters.append(_magus("m_q", "Quintus", "cov1", house="house_guernicus"))
    assert [s.who for s in _seats(saga, tribunal, "cov1")] == ["Leandro"]
    assert _envoy_groups(saga, tribunal) == [
        (ENVOYS_AND_REDCAPS, ["An unGifted Redcap, for Quintus"])
    ]
    meeting.mark_absent(saga, tribunal, _covenant(saga, "cov1"), "m_q")
    assert _envoy_groups(saga, tribunal) == []


def test_stonehenge_s_presiding_quaesitor_has_no_redcap_and_no_sigil_counts_twice():
    saga = everything_saga()
    tribunal = _tribunal(saga, "stonehenge")
    saga.characters += [
        _magus("m_q", "Quintus", "cov1", house="house_guernicus"),
        _magus("m_p", "Prisca", "cov1", house="house_guernicus", sigil_holder="mag1"),
    ]
    tribunal.quaesitor_id = "m_q"
    assert _envoy_groups(saga, tribunal) == [
        (ENVOYS_AND_REDCAPS, ["An unGifted Redcap, for Prisca"])
    ]
    assert [s.who for s in _seats(saga, tribunal, "cov1")] == ["Leandro"]


def test_the_grand_tribunal_seats_each_delegation_together_and_the_primi_apart():
    saga = everything_saga()
    tribunal = Tribunal(id="grand", name="The Grand Tribunal", package="grand")
    saga.tribunals += [tribunal, Tribunal(id="t_n", name="Normandy")]
    grand.delegates(tribunal).extend(
        [
            {"name": "Ada", "sent_by": "t_n", "proxies": 2},
            {"name": "Bert", "sent_by": "t_n"},
            {"name": "Cyr", "house": "house_bonisagus"},
        ]
    )
    groups = _envoy_groups(saga, tribunal)
    assert groups == [
        (
            "Normandy",
            [
                "Ada, for Normandy",
                "A sigil carried by Ada",
                "A sigil carried by Ada",
                "Bert, for Normandy",
            ],
        ),
        ("The Primi", ["Cyr, for Primus of House Bonisagus"]),
    ]
    record = meeting.record(saga, tribunal)
    assert meeting.hall(saga, tribunal, record) == (5, 2)


def test_a_covenant_without_its_credential_keeps_every_seat_out_of_the_vote():
    saga = everything_saga()
    tribunal = _tribunal(saga, "hibernia")
    record = meeting.record(saga, tribunal)
    record.setdefault("attendance", {})["cov1"] = {"shows": False}
    seats = meeting.seats_of(saga, tribunal, record, _covenant(saga, "cov1"))
    assert {s.out for s in seats} == {"Did not show its cathach"}
    assert meeting.present(saga, tribunal, record, _covenant(saga, "cov1")) == (0, 0)


def test_opening_an_older_save_moves_the_rhine_s_held_sigils_onto_the_magi():
    saga = everything_saga()
    tribunal = _tribunal(saga, "rhine")
    saga.characters += [
        _magus("m_away", "Aelfric", "cov1"),
        _magus("m_hold", "Holda", "cov_sketch", house="house_tremere"),
    ]
    tribunal.package_data["rhine"] = {
        "sigil_held_by": {"m_away": "m_hold"},
        "entrusted": {"m_hold": ["Notatus"]},
    }
    tribunal.proxies["cov_sketch"] = 3
    opened = storage.saga_from_data(asdict(saga))
    holder = opened.character("m_hold")
    owner = opened.character("m_away")
    assert holder is not None and owner is not None
    assert owner.hermetic.sigil_holder == "m_hold"
    assert holder.hermetic.held_sigils == ["Notatus"]
    kept = opened.tribunal("rhine")
    assert kept is not None
    assert kept.proxies["cov_sketch"] == 1
    assert "sigil_held_by" not in kept.package_data["rhine"]
    assert "entrusted" not in kept.package_data["rhine"]


def test_an_older_save_keeps_each_name_a_master_was_entrusted():
    saga = everything_saga()
    tribunal = _tribunal(saga, "rhine")
    saga.characters.append(_magus("m_hold", "Holda", "cov_sketch"))
    tribunal.package_data["rhine"] = {
        "entrusted": {"m_hold": ["a retired magus", "a retired magus"]}
    }
    tribunal.proxies["cov_sketch"] = 3
    opened = storage.saga_from_data(asdict(saga))
    holder = opened.character("m_hold")
    kept = opened.tribunal("rhine")
    assert holder is not None and kept is not None
    assert holder.hermetic.held_sigils == ["a retired magus", "a retired magus"]
    assert kept.proxies["cov_sketch"] == 1


def test_an_older_save_s_absent_count_comes_off_the_magi_who_sit_here():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    saga.characters += [
        _magus("m_away", "Aelfric", "cov1", sigil_holder="m_hold"),
        _magus("m_hold", "Holda", "cov_sketch"),
    ]
    record = tribunal.meeting = meeting.record(saga, tribunal)
    record.setdefault("attendance", {})["cov1"] = {"absent": 1}
    named, _unnamed = meeting.answering(saga, tribunal, record, _covenant(saga, "cov1"))
    assert [m.name for m in named] == ["Aelfric"]
    assert _outs(_seats(saga, tribunal, "cov1")) == [("Leandro", meeting.ABSENT)]


def test_the_vote_grid_counts_a_delegate_s_carried_sigils():
    saga = everything_saga()
    tribunal = Tribunal(id="grand", name="The Grand Tribunal", package="grand")
    saga.tribunals += [tribunal, Tribunal(id="t_n", name="Normandy")]
    grand.delegates(tribunal).append({"name": "Ada", "sent_by": "t_n", "proxies": 2})
    grid = meeting.vote_grid(saga, tribunal)
    assert grid.rows == [["Ada", "", "", "2", "3"]]


def test_a_seat_the_customs_bar_says_why_on_its_card():
    saga = everything_saga()
    tribunal = _tribunal(saga, "provence")
    provence.departed(tribunal)["mag1"] = {"year": 1215}
    record = meeting.record(saga, tribunal)
    [bench] = [
        b for b in hall.benches(saga, tribunal, record, None) if b.covenant.id == "cov1"
    ]
    [seat] = bench.seats
    assert (
        "Vote",
        "None: not resident: registered their departure in 1215 (F&F p. 22)",
    ) in hall.seat_card(bench, seat).facts


def test_a_magus_s_sheet_says_who_casts_their_sigil_and_which_they_hold():
    saga = everything_saga()
    _tribunal(saga)
    saga.characters += [
        _magus("m_away", "Aelfric", "cov1", sigil_holder="m_hold"),
        _magus("m_hold", "Holda", "cov_sketch", held_sigils=["Notatus"]),
    ]
    away, hold = saga.character("m_away"), saga.character("m_hold")
    assert away is not None and hold is not None
    assert ("Sigil", "cast by Holda") in tribunal_packages.magus_facts(saga, away)
    assert ("Sigils held", "Aelfric, Notatus") in tribunal_packages.magus_facts(
        saga, hold
    )


def test_a_grouped_bench_gives_each_envoy_s_seats_the_side_it_voted():
    saga = everything_saga()
    tribunal = Tribunal(id="grand", name="The Grand Tribunal", package="grand")
    saga.tribunals += [tribunal, Tribunal(id="t_n", name="Normandy")]
    grand.delegates(tribunal).extend(
        [
            {"name": "Ada", "sent_by": "t_n", "proxies": 1},
            {"name": "Bert", "sent_by": "t_n"},
        ]
    )
    record = meeting.record(saga, tribunal)
    ada, bert = (e.id for e in grand.envoys(saga, tribunal, record))
    case = Case("A motion", kind="motion")
    tribunal.cases.append(case)
    leaning = {ada: meeting.FOR, bert: meeting.AGAINST}
    record.setdefault("votes", {})[case.id] = {"leanings": leaning}
    [normandy] = hall.benches(saga, tribunal, record, case)
    assert normandy.covenant.name == "Normandy"
    assert [s.side for s in normandy.seats] == [
        meeting.FOR,
        meeting.FOR,
        meeting.AGAINST,
    ]
    assert normandy.in_person == 2


def test_a_held_seat_s_card_says_who_holds_it():
    saga = everything_saga()
    tribunal = _tribunal(saga)
    saga.characters += [
        _magus("m_away", "Aelfric", "cov1", sigil_holder="m_hold"),
        _magus("m_hold", "Holda", "cov_sketch", house="house_bonisagus"),
    ]
    record = meeting.record(saga, tribunal)
    [bench] = [
        b
        for b in hall.benches(saga, tribunal, record, None)
        if b.covenant.id == "cov_sketch"
    ]
    [seat] = [s for s in bench.seats if s.magus_id == "m_away"]
    assert ("Held by", "Holda") in hall.seat_card(bench, seat).facts


def test_the_tribunal_form_sets_who_holds_a_sigil_and_hermetic_says_which_are_held():
    saga = everything_saga()
    saga.characters += [
        _magus("m_away", "Aelfric", "cov1", sigil_holder="m_hold"),
        _magus("m_hold", "Holda", "cov_sketch", house="house_bonisagus"),
    ]
    away, holda = saga.characters[-2:]
    form = proxy_forms.form(saga, away)
    fields = {f.key: f for f in form.fields()}
    holder = fields[proxy_forms.HOLDER]
    assert holder.label == "Sigil held by"
    assert holder.value == "m_hold"
    assert ("Holda", "m_hold") in (holder.options or [])
    assert "m_away" not in [v for _, v in holder.options or []]
    form.apply({k: f.value for k, f in fields.items() if f.kind != "info"})
    assert away.hermetic.sigil_holder == "m_hold"
    # The Hermetic Background form no longer asks, and keeps the proxy.
    away.hermetic.proxy_directions = {"case": "for"}
    away.hermetic.standing_leanings = {"cov_sketch": "For"}
    form = character_forms.description_edits(saga, away)["Hermetic Background"]
    fields = {f.key: f for f in form.fields()}
    assert "sigil_holder" not in fields
    form.apply({k: f.value for k, f in fields.items() if f.kind != "info"})
    assert (
        away.hermetic.sigil_holder,
        away.hermetic.proxy_directions,
        away.hermetic.standing_leanings,
    ) == ("m_hold", {"case": "for"}, {"cov_sketch": "For"})
    form = character_forms.description_edits(saga, holda)["Hermetic Background"]
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    form.apply(values | {"held_sigils": "Notatus\n\n  Wulf  \n"})
    assert holda.hermetic.held_sigils == ["Notatus", "Wulf"]
