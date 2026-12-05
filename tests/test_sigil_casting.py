"""How each sigil is cast on a case (sigil_casting.py): each link of the
chain beats the ones after it, a bloc's five stances, split covenants,
abstentions, free and directed proxies, With gild, a betrayed direction,
the debate's sway and rebels."""

from __future__ import annotations

from ars_magica_manager import blocs, meeting, sigil_casting
from ars_magica_manager.blocs import ABSTAIN, AGAINST, FOR, FREE, UNDECIDED
from ars_magica_manager.commands import Answer, Confirm, Form, Then
from ars_magica_manager.forms import tribunal as tribunal_forms
from ars_magica_manager.models import Bloc, Case, Character, Covenant, Saga, Tribunal
from ars_magica_manager.models.tribunal import Meeting
from ars_magica_manager.sigil_casting import Room
from ars_magica_manager.tribunal_packages import Sigil, rhine
from ars_magica_manager.tribunal_proxies import AGAINST as DIRECT_AGAINST
from ars_magica_manager.tribunal_proxies import FOR as DIRECT_FOR
from ars_magica_manager.tribunal_proxies import GILD as DIRECT_GILD


def hall(package: str = "core") -> Saga:
    """Fengheld (c) brings case k against Arnhaven (d); Crintera (e) is
    neither. Custos (m) and Hugo (h) are of Fengheld, Altera (n) and
    Bruno (b) of Crintera."""
    case = Case(
        "Fengheld v. Arnhaven", brought_by="Fengheld", against="Arnhaven", id="k"
    )
    tribunal = Tribunal(id="t", name="Stonehenge", package=package, cases=[case])
    saga = Saga(id="s", name="S", tribunals=[tribunal])
    saga.covenants = [
        Covenant(id="c", saga_id="s", name="Fengheld", tribunal_id="t"),
        Covenant(id="d", saga_id="s", name="Arnhaven", tribunal_id="t"),
        Covenant(id="e", saga_id="s", name="Crintera", tribunal_id="t"),
    ]
    saga.characters = [
        Character(id="m", name="Custos", type="magus", covenant_id="c"),
        Character(id="h", name="Hugo", type="magus", covenant_id="c"),
        Character(id="n", name="Altera", type="magus", covenant_id="e"),
        Character(id="b", name="Bruno", type="magus", covenant_id="e"),
    ]
    return saga


def room(saga: Saga, met: Meeting | None = None, **lean: str) -> Room:
    tribunal = saga.tribunals[0]
    leans = {"c": FOR, "d": AGAINST, "e": UNDECIDED, **lean}
    return Room(
        saga,
        tribunal,
        met if met is not None else {},
        tribunal.cases[0],
        leans,
        {k: f"{k} leans so" for k in leans},
        blocs.blocs_of(saga, tribunal),
    )


def own(saga: Saga, magus_id: str) -> Sigil:
    magus = saga.character(magus_id)
    assert magus is not None
    return Sigil(magus.name, None, magus.covenant_id or "", magus.id)


def held(saga: Saga, owner: str, holder: str) -> Sigil:
    """`owner`'s sigil, held by `holder` and sat with their covenant."""
    by = saga.character(holder)
    assert by is not None
    return Sigil(
        "x",
        None,
        by.covenant_id or "",
        owner,
        holder=by.name,
        proxy=True,
        holder_id=holder,
    )


def char(saga: Saga, magus_id: str) -> Character:
    found = saga.character(magus_id)
    assert found is not None
    return found


def ally(saga: Saga, *magi: str, covenants: tuple[str, ...] = ()) -> Bloc:
    bloc = Bloc("The Alliance", magi=list(magi), covenants=list(covenants), id="al")
    saga.tribunals[0].blocs.append(bloc)
    return bloc


# -- each link beats the ones after it --


def test_a_fixed_side_beats_a_direction():
    saga = hall()
    char(saga, "m").hermetic.proxy_directions["k"] = DIRECT_FOR
    met: Meeting = {"fixes": {"k": {"m": AGAINST}}}
    found = sigil_casting.cast(room(saga, met), held(saga, "m", "h"), 0)
    assert (found.side, found.link) == (AGAINST, sigil_casting.FIXED)
    assert not found.swayable


def test_a_fixed_undecided_seat_may_still_be_swayed():
    saga = hall()
    met: Meeting = {"fixes": {"k": {"n": UNDECIDED}}}
    found = sigil_casting.cast(room(saga, met), own(saga, "n"), 0)
    assert found.side == UNDECIDED and found.swayable


def test_a_direction_beats_the_owners_standing_leaning():
    saga = hall()
    custos = char(saga, "m")
    custos.hermetic.proxy_directions["k"] = DIRECT_AGAINST
    custos.hermetic.standing_leanings["c"] = FOR
    found = sigil_casting.cast(room(saga), held(saga, "m", "h"), 0)
    assert (found.side, found.link) == (AGAINST, sigil_casting.DIRECTED)
    assert (found.owner_id, found.holder_id) == ("m", "h")
    assert not found.swayable and "Custos directed it Against" in found.why


def test_a_standing_leaning_beats_the_bloc():
    saga = hall()
    bloc = ally(saga, "n")
    met: Meeting = {}
    blocs.set_stance(met, saga.tribunals[0].cases[0], bloc, AGAINST)
    char(saga, "n").hermetic.standing_leanings["c"] = FOR
    found = sigil_casting.cast(room(saga, met), own(saga, "n"), 0)
    assert (found.side, found.link) == (FOR, sigil_casting.STANDING)
    assert "stands with Fengheld" in found.why


def test_a_standing_leaning_against_a_party_takes_the_other_side():
    saga = hall()
    char(saga, "n").hermetic.standing_leanings["d"] = AGAINST
    found = sigil_casting.cast(room(saga), own(saga, "n"), 0)
    # Against Arnhaven, which the case is against: for the case.
    assert found.side == FOR


def test_a_standing_leaning_toward_no_party_passes_it_on():
    saga = hall()
    char(saga, "n").hermetic.standing_leanings["e"] = AGAINST
    found = sigil_casting.cast(room(saga, e=AGAINST), own(saga, "n"), 0)
    assert found.link == sigil_casting.COVENANT


def test_the_bloc_beats_the_covenants_leaning():
    saga = hall()
    bloc = ally(saga, "n")
    met: Meeting = {}
    blocs.set_stance(met, saga.tribunals[0].cases[0], bloc, AGAINST)
    found = sigil_casting.cast(room(saga, met, e=FOR), own(saga, "n"), 0)
    assert (found.side, found.link) == (AGAINST, sigil_casting.BLOC)
    assert (found.bloc, found.asked) == ("The Alliance", AGAINST)


def test_the_covenants_leaning_beats_undecided():
    saga = hall()
    found = sigil_casting.cast(room(saga, e=FOR), own(saga, "n"), 0)
    assert (found.side, found.link, found.why) == (
        FOR,
        sigil_casting.COVENANT,
        "e leans so",
    )
    found = sigil_casting.cast(room(saga), own(saga, "n"), 0)
    assert (found.side, found.link) == (UNDECIDED, sigil_casting.NONE)


# -- a bloc's stances --


def _stance(chosen: str, **lean: str) -> sigil_casting.Cast:
    saga = hall()
    bloc = ally(saga, covenants=("e",))
    met: Meeting = {}
    blocs.set_stance(met, saga.tribunals[0].cases[0], bloc, chosen)
    return sigil_casting.cast(room(saga, met, **lean), own(saga, "n"), 0)


def test_a_bloc_for_or_against_casts_its_members_so():
    assert _stance(FOR).side == FOR
    assert _stance(AGAINST).side == AGAINST


def test_a_bloc_that_abstains_casts_seats_the_debate_cannot_sway():
    found = _stance(ABSTAIN)
    assert found.side == ABSTAIN and not found.swayable


def test_a_bloc_following_a_covenant_casts_as_it_leans():
    assert _stance(f"{blocs.FOLLOW}d").side == AGAINST
    assert _stance(f"{blocs.FOLLOW}c").side == FOR
    # A covenant still undecided leaves its followers undecided, swayable.
    found = _stance(f"{blocs.FOLLOW}e")
    assert found.side == UNDECIDED and found.swayable


def test_a_free_vote_leaves_each_member_to_their_covenant():
    found = _stance(FREE, e=AGAINST)
    assert (found.side, found.link) == (AGAINST, sigil_casting.COVENANT)


def test_a_bloc_sharing_a_member_with_a_party_takes_its_side():
    saga = hall()
    bloc = ally(saga, "n", "m")
    case = saga.tribunals[0].cases[0]
    assert blocs.default_stance(saga, saga.tribunals[0], case, bloc)[0] == FOR


def test_a_bloc_split_between_the_parties_leaves_a_free_vote():
    saga = hall()
    saga.characters.append(Character(id="z", name="Zed", type="magus", covenant_id="d"))
    bloc = ally(saga, "m", "z")
    case = saga.tribunals[0].cases[0]
    side, why = blocs.default_stance(saga, saga.tribunals[0], case, bloc)
    assert side == FREE and "split" in why


def test_the_bloc_naming_a_magus_beats_their_covenants_bloc():
    saga = hall()
    tribunal = saga.tribunals[0]
    named = Bloc("Lineage", magi=["n"], id="li")
    covenant = Bloc("Crintera's friends", covenants=["e"], id="cf")
    tribunal.blocs += [covenant, named]
    assert blocs.bloc_of(tribunal.blocs, "n", "e") is named
    assert blocs.bloc_of(tribunal.blocs, "b", "e") is covenant


def test_asks_names_the_bloc_with_its_emblem_first():
    saga = hall()
    bloc = Bloc("Oak Gild", emblem="🌳", id="oak")
    met: Meeting = {}
    case = saga.tribunals[0].cases[0]
    blocs.set_stance(met, case, bloc, FOR)
    assert (
        blocs.asks(saga, saga.tribunals[0], met, case, bloc) == "🌳 Oak Gild asks: For"
    )
    blocs.set_stance(met, case, bloc, "")
    assert "stances" not in met


# -- the hall: split covenants, abstentions, proxies --


def test_a_covenant_splits_when_its_magi_are_in_different_blocs():
    saga = hall()
    tribunal = saga.tribunals[0]
    case = tribunal.cases[0]
    bloc = ally(saga, "n")
    met: Meeting = {}
    blocs.set_stance(met, case, bloc, AGAINST)
    crintera = meeting.seat_casts(saga, tribunal, met, case, {"e": FOR})[2]
    assert crintera[0].name == "Crintera"
    assert {c.key: c.side for c in crintera[2]} == {"n": AGAINST, "b": FOR}


def test_abstentions_count_with_the_undecided():
    saga = hall()
    tribunal = saga.tribunals[0]
    case = tribunal.cases[0]
    met: Meeting = {"fixes": {"k": {"n": ABSTAIN}}}
    called = list(meeting.call_the_vote(saga, tribunal, met, case))
    crintera = called[2]
    assert (crintera.yes, crintera.no, crintera.abstain) == (0, 0, 2)
    assert called[-1].tally == (2, 0, 2)


def test_a_free_proxy_is_cast_as_its_holder_chooses():
    saga = hall()
    char(saga, "h").hermetic.standing_leanings["d"] = FOR
    found = sigil_casting.cast(room(saga), held(saga, "n", "h"), 0)
    assert found.free and (found.owner_id, found.holder_id) == ("n", "h")
    assert (found.side, found.link) == (AGAINST, sigil_casting.STANDING)


def test_a_free_proxy_with_no_view_follows_the_holders_covenant():
    saga = hall()
    found = sigil_casting.cast(room(saga), held(saga, "n", "h"), 0)
    assert found.free and (found.side, found.link) == (FOR, sigil_casting.COVENANT)


def test_a_held_seat_in_the_hall_is_directed_by_its_owner():
    saga = hall()
    altera = char(saga, "n")
    altera.hermetic.sigil_holder = "h"
    altera.hermetic.proxy_directions["k"] = DIRECT_AGAINST
    tribunal = saga.tribunals[0]
    groups = meeting.seat_casts(saga, tribunal, {}, tribunal.cases[0])
    fengheld = groups[0][2]
    directed = next(c for c in fengheld if c.owner_id == "n")
    assert directed.side == AGAINST and directed.holder_id == "h"


def test_with_gild_casts_as_the_owners_gild_asks():
    saga = hall("rhine")
    rhine.gilds(saga.tribunals[0]).append({"name": "Oak Gild", "members": ["c", "e"]})
    char(saga, "n").hermetic.proxy_directions["k"] = DIRECT_GILD
    found = sigil_casting.cast(room(saga, e=AGAINST), held(saga, "n", "h"), 0)
    assert (found.side, found.link, found.bloc) == (
        FOR,
        sigil_casting.DIRECTED,
        "Oak Gild",
    )
    assert "with the Oak Gild" in found.why


def test_a_seat_fixed_by_hand_may_not_be_marked_betrayed():
    saga = hall()
    char(saga, "n").hermetic.proxy_directions["k"] = DIRECT_FOR
    directed = sigil_casting.cast(room(saga), held(saga, "n", "h"), 0)
    met: Meeting = {"fixes": {"k": {"n": AGAINST}}}
    fixed = sigil_casting.cast(room(saga, met), held(saga, "n", "h"), 0)
    assert sigil_casting.may_be_betrayed(directed)
    assert not sigil_casting.may_be_betrayed(fixed)


def test_with_gild_and_no_gild_side_is_a_free_proxy_the_owner_may_disown():
    # A proxy may be part directed, part free (HoH: TL p. 48): where the
    # gild leaves the vote free, the holder's choice is free.
    saga = hall("rhine")
    char(saga, "n").hermetic.proxy_directions["k"] = DIRECT_GILD
    found = sigil_casting.cast(room(saga), held(saga, "n", "h"), 0)
    assert found.free and found.link == sigil_casting.COVENANT
    assert (found.owner_id, found.holder_id) == ("n", "h")


def test_a_blocs_stance_beats_a_leaning_set_by_hand_until_the_storyguide_frees_it():
    saga = hall()
    tribunal = saga.tribunals[0]
    case = tribunal.cases[0]
    # Sharing Fengheld, the bloc stands with it (For) unless told otherwise.
    bloc = ally(saga, covenants=("c", "e"))
    lean = {"c": FOR, "d": AGAINST, "e": AGAINST}  # Crintera's set by hand
    crintera = meeting.seat_casts(saga, tribunal, {}, case, lean)[2][2]
    assert [c.side for c in crintera] == [FOR, FOR]
    met: Meeting = {}
    blocs.set_stance(met, case, bloc, blocs.FREE)
    crintera = meeting.seat_casts(saga, tribunal, met, case, lean)[2][2]
    assert [c.side for c in crintera] == [AGAINST, AGAINST]


def test_a_betrayed_direction_is_cast_the_other_way_and_is_no_rebellion():
    saga = hall()
    char(saga, "n").hermetic.proxy_directions["k"] = DIRECT_FOR
    met: Meeting = {"betray": {"n": ["k"]}}
    found = sigil_casting.cast(room(saga, met), held(saga, "n", "h"), 0)
    assert found.side == AGAINST and found.betrayed
    assert "betrays" in found.why
    assert not sigil_casting.with_rebels([found])[0].rebel


# -- the debate's sway and rebels --


def test_the_debate_sways_only_seats_that_may_be_swayed():
    casts = [
        sigil_casting.Cast("a", UNDECIDED, "", sigil_casting.NONE),
        sigil_casting.Cast("b", ABSTAIN, "", sigil_casting.BLOC, swayable=False),
        sigil_casting.Cast("c", AGAINST, "", sigil_casting.DIRECTED, swayable=False),
        sigil_casting.Cast("d", AGAINST, "", sigil_casting.COVENANT),
        sigil_casting.Cast("e", UNDECIDED, "", sigil_casting.NONE),
    ]
    assert sigil_casting.counts(casts, AGAINST) == (2, 1)
    swayed = sigil_casting.sway(casts, FOR, 1, 1)
    assert [c.side for c in swayed] == [FOR, ABSTAIN, AGAINST, FOR, UNDECIDED]
    assert [c.swayed for c in swayed] == [True, False, False, True, False]


def test_a_named_magus_voting_against_their_bloc_is_a_rebel():
    saga = hall()
    tribunal = saga.tribunals[0]
    case = tribunal.cases[0]
    bloc = ally(saga, covenants=("e",))
    met: Meeting = {"fixes": {"k": {"n": AGAINST}}}
    blocs.set_stance(met, case, bloc, FOR)
    crintera = meeting.seat_casts(saga, tribunal, met, case)[2][2]
    assert {c.key: c.rebel for c in crintera} == {"n": True, "b": False}


# -- holding the vote --


def _hold_vote(saga: Saga, met: Meeting) -> object:
    """Hold the vote on k as the hall leans, its minutes written."""
    tribunal = saga.tribunals[0]
    vote = meeting.Vote(tribunal.cases[0], 1)
    values = {f"lean_{v}": side for v, side in {"c": FOR, "d": AGAINST}.items()}
    asked = vote.apply(saga, tribunal, met, values)
    for listener in meeting.LISTENERS:
        listener(saga, tribunal, met, vote)
    return asked


def test_holding_the_vote_keeps_each_seats_cast():
    saga = hall()
    met: Meeting = {"fixes": {"k": {"n": AGAINST}}}
    assert _hold_vote(saga, met) is None
    kept = met.get("votes", {})["k"]
    assert kept["casts"] == {"m": FOR, "h": FOR, "n": AGAINST, "b": UNDECIDED}
    assert (kept["for"], kept["against"], kept["abstain"]) == (2, 1, 1)
    # Changing a fix afterwards changes nothing already held ...
    met["fixes"] = {}
    tribunal = saga.tribunals[0]
    assert meeting.tally(saga, tribunal, met, tribunal.cases[0]) == (2, 1, 1)
    # ... but the Vote's form, held again, casts afresh.
    live = meeting.Vote(tribunal.cases[0], 1).live(
        saga, tribunal, met, {"lean_c": FOR, "lean_d": AGAINST, "lean_e": FOR}
    )
    assert live.startswith("For 4, against 0")


def _swayed(saga: Saga, met: Meeting) -> int:
    tribunal = saga.tribunals[0]
    called = meeting.call_the_vote(saga, tribunal, met, tribunal.cases[0])
    return sum(c.swayed for c in called)


def test_a_held_vote_still_says_how_many_the_debate_swayed():
    saga = hall()
    met: Meeting = {"debates": {"k": {"lost": [0, 15]}}}
    before = _swayed(saga, met)
    assert before > 0
    _hold_vote(saga, met)
    assert _swayed(saga, met) == before


def test_a_vote_held_before_each_seat_was_kept_stands_by_its_leanings():
    saga = hall()
    tribunal = saga.tribunals[0]
    char(saga, "n").hermetic.standing_leanings["c"] = AGAINST
    met: Meeting = {
        "votes": {
            "k": {
                "leanings": {"c": FOR, "d": AGAINST, "e": UNDECIDED},
                "for": 2,
                "against": 0,
                "abstain": 2,
                "tie": "",
            }
        }
    }
    assert meeting.tally(saga, tribunal, met, tribunal.cases[0]) == (2, 0, 2)
    # Its form, held again, casts afresh.
    live = meeting.Vote(tribunal.cases[0], 1).live(
        saga, tribunal, met, {"lean_c": FOR, "lean_d": AGAINST, "lean_e": UNDECIDED}
    )
    assert live.startswith("For 2, against 1")


def test_a_free_proxy_is_kept_in_the_votes_minutes_for_its_owner():
    saga = hall()
    char(saga, "n").hermetic.sigil_holder = "h"
    met: Meeting = {}
    _hold_vote(saga, met)
    entry = saga.tribunals[0].diary[-1]
    assert entry.free_proxies == {"n": "h"}


def test_a_betrayal_is_revealed_in_the_minutes_with_an_offer_to_open_a_case():
    assert tribunal_forms.meeting.CASE_FORM  # the case form registers itself
    saga = hall()
    altera = char(saga, "n")
    altera.hermetic.sigil_holder = "h"
    altera.hermetic.proxy_directions["k"] = DIRECT_AGAINST
    met: Meeting = {"betray": {"n": ["k"]}}
    asked = _hold_vote(saga, met)
    tribunal = saga.tribunals[0]
    assert "Hugo cast Altera's sigil against Altera's directions" in (
        tribunal.diary[-1].details
    )
    assert isinstance(asked, Then) and isinstance(asked.step, Confirm)
    offer = asked.step
    assert offer.default == "Not now" and offer.yes_label == "Open a case"
    form = offer.apply()
    assert isinstance(form, Form)
    shown = {f.key: f.value for f in form.fields()}
    assert (shown["brought_by"], shown["against"]) == ("Altera", "Hugo")
    assert shown["kind"] == "charge" and "high crime" in str(shown["charge"])
    form.apply({**shown, "filed_year": None, "filed_season": None})
    assert tribunal.cases[-1].title == "Altera v. Hugo"


def test_a_secret_ballots_minutes_never_say_how_a_sigil_was_cast():
    saga = hall()
    tribunal = saga.tribunals[0]
    tribunal.package, tribunal.secret_ballot = "core", True
    altera = char(saga, "n")
    altera.hermetic.sigil_holder = "h"
    altera.hermetic.proxy_directions["k"] = DIRECT_AGAINST
    met: Meeting = {"betray": {"n": ["k"]}}
    asked = _hold_vote(saga, met)
    # The minutes reach every seat: under a secret ballot they keep the
    # tally alone. The storyguide is still offered the case.
    assert "Altera's sigil" not in tribunal.diary[-1].details
    assert isinstance(asked, Then)


def test_closing_the_case_form_unsaved_asks_about_the_next_betrayal():
    saga = hall()
    for owner, holder in (("n", "h"), ("b", "m")):
        magus = char(saga, owner)
        magus.hermetic.sigil_holder = holder
        magus.hermetic.proxy_directions["k"] = DIRECT_AGAINST
    met: Meeting = {"betray": {"n": ["k"], "b": ["k"]}}
    asked = _hold_vote(saga, met)
    assert isinstance(asked, Then) and isinstance(asked.step, Confirm)
    form = asked.step.apply()
    assert isinstance(form, Form) and form.closed is not None
    second = form.closed()
    assert isinstance(second, Confirm) and second.question != asked.step.question


def test_after_the_offer_the_meeting_goes_on():
    went: list[str] = []
    offer = Confirm(
        "?", lambda: None, yes_label="Open", others=(Answer("No", lambda: None),)
    )
    wrapped = meeting._then(Then(offer), lambda: went.append("on"))
    assert isinstance(wrapped, Then)
    wrapped.step.others[0].apply()
    wrapped.step.apply()
    assert went == ["on", "on"]


def test_a_nameless_seat_or_a_held_sigil_is_never_a_rebel():
    nameless = sigil_casting.Cast("e#2", AGAINST, "", sigil_casting.FIXED, asked=FOR)
    held_ = sigil_casting.Cast(
        "n", AGAINST, "", sigil_casting.FIXED, asked=FOR, owner_id="n", holder_id="h"
    )
    assert not any(c.rebel for c in sigil_casting.with_rebels([nameless, held_]))


def test_once_the_vote_is_held_each_seat_stands_as_it_was_cast():
    saga = hall()
    tribunal = saga.tribunals[0]
    case = tribunal.cases[0]
    met: Meeting = {"votes": {"k": {"casts": {"n": AGAINST}}}}
    found = sigil_casting.cast(room(saga, met, e=FOR), own(saga, "n"), 0)
    assert (found.side, found.link, found.swayable) == (
        AGAINST,
        sigil_casting.HELD,
        False,
    )
    crintera = meeting.seat_casts(saga, tribunal, met, case, {"e": FOR})[2][2]
    assert [c.side for c in crintera] == [AGAINST, FOR]
