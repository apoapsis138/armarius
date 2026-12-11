"""The Theban meeting: the Hermetic Assembly's decrees and ostrakismos, and
the Council of Archai's end-of-term tokens, sortition and election of the
archon and polemarch."""

from __future__ import annotations

import random

import pytest
from support import everything_saga

from ars_magica_manager import hall, meeting, theban_meeting
from ars_magica_manager.commands import Form
from ars_magica_manager.models import Character, Covenant, Saga, Tribunal
from ars_magica_manager.tribunal_packages import theban


def _values(form: Form, **changes):
    values = {f.key: f.value for f in form.fields() if f.kind != "info"}
    values.update(changes)
    return values


def _save(form, **changes):
    assert isinstance(form, Form)
    values = _values(form, **changes)
    assert form.validate is None or form.validate(values) is None
    form.apply(values)


@pytest.fixture(autouse=True)
def _seeded(monkeypatch):
    monkeypatch.setattr(meeting, "rng", lambda: random.Random(7))


def _polity(saga: Saga, per_phyle: int = 6):
    """The sample Theban Tribunal with a covenant in each phyle, each with
    `per_phyle` magi, and the Keep (Aegean) moved into it."""
    thebes = saga.tribunal("thebes")
    assert thebes is not None
    for covenant in saga.covenants:
        covenant.tribunal_id = "thebes"
    for phyle in theban.PHYLAI:
        cid = f"cov_{phyle.lower()}"
        saga.covenants.append(
            Covenant(id=cid, saga_id="s", name=f"{phyle} Hall", tribunal_id="thebes")
        )
        theban.phylai(thebes)[cid] = phyle
        for n in range(per_phyle):
            saga.characters.append(
                Character(
                    id=f"{cid}_{n}",
                    name=f"{phyle} {n}",
                    type="magus",
                    covenant_id=cid,
                )
            )
    _save(meeting.hold(saga, thebes))
    return thebes


def _step(tribunal, key: str):
    return next(s for s in meeting.steps(tribunal, tribunal.meeting) if s.key == key)


def _hold(saga, tribunal, key: str, **changes):
    _save(meeting.step_form(saga, tribunal, _step(tribunal, key)), **changes)


def _entry(tribunal, ident):
    return theban_meeting.entry_of(tribunal, ident)


def test_the_four_phases_are_held_in_the_books_order():
    saga = everything_saga()
    thebes = _polity(saga)
    keys = [s.key for s in meeting.steps(thebes, thebes.meeting)]
    assert keys.index("assembly") < keys.index("ostrakismos") < keys.index("rulings")
    at = keys.index("end_of_term")
    assert keys[at : at + 4] == [
        "end_of_term",
        "sortition",
        "archon_polemarch",
        "rulings",
    ]
    titles = [s.title for s in meeting.steps(thebes, thebes.meeting)]
    assert "The Assembly's decrees" in titles and "The sortition" in titles


def test_the_principal_phyle_turns_from_meeting_to_meeting():
    saga = everything_saga()
    thebes = _polity(saga)
    assert theban_meeting.next_principal(thebes) == "Ionian"
    _hold(saga, thebes, "assembly")
    assert theban.data(thebes, theban.KEY)["principal_phyle"] == "Ionian"
    assert theban_meeting.next_principal(thebes) == "Aegean"
    _hold(saga, thebes, "assembly", principal="Kretan")
    assert theban.data(thebes, theban.KEY)["principal_phyle"] == "Kretan"


def test_the_assemblys_decrees_change_status_and_shards():
    saga = everything_saga()
    thebes = _polity(saga)
    theban.magi(thebes).append({"character_id": "cov_ionian_0", "status": "metoikos"})
    theban.magi(thebes).append({"character_id": "cov_kretan_0", "shards": 2})
    labels = [
        f.label
        for f in meeting.step_form(saga, thebes, _step(thebes, "assembly")).fields()
    ]
    assert "Decree of citizenship: Ionian 0" in labels
    assert "Decree of contrition: Kretan 0 (2 shards)" in labels
    _hold(
        saga,
        thebes,
        "assembly",
        citizen_cov_ionian_0=True,
        contrition_cov_kretan_0=True,
        accused="cov_aegean_0",
        accuser="cov_aegean_1",
        verdict="rejected",
    )
    assert _entry(thebes, "cov_ionian_0")["status"] == "polites"
    assert _entry(thebes, "cov_kretan_0")["shards"] == 1
    assert _entry(thebes, "cov_aegean_1")["shards"] == 1
    assert _entry(thebes, "cov_aegean_0") is None
    # Holding it again undoes the first holding before doing it anew.
    _hold(
        saga,
        thebes,
        "assembly",
        citizen_cov_ionian_0=False,
        contrition_cov_kretan_0=False,
        accused="cov_aegean_0",
        verdict="upheld",
    )
    assert _entry(thebes, "cov_aegean_1")["shards"] == 0
    assert _entry(thebes, "cov_aegean_0")["shards"] == 1
    assert _entry(thebes, "cov_kretan_0")["shards"] == 2
    assert _entry(thebes, "cov_ionian_0")["status"] == "metoikos"


def test_a_rejected_defamation_needs_its_accuser():
    saga = everything_saga()
    thebes = _polity(saga)
    form = meeting.step_form(saga, thebes, _step(thebes, "assembly"))
    values = _values(form, accused="cov_aegean_0", verdict="rejected")
    assert form.validate is not None
    assert "accuser" in (form.validate(values) or "")


def test_the_ostrakismos_sends_out_the_one_most_named():
    saga = everything_saga()
    thebes = _polity(saga)
    form = meeting.step_form(saga, thebes, _step(thebes, "ostrakismos"))
    read = next(f.value for f in form.fields() if f.key == "read")
    assert "Leandro (1 shard)" in read
    _hold(saga, thebes, "ostrakismos", sherds_mag1=14, no_one=6)
    entry = _entry(thebes, "mag1")
    assert entry["status"] == "metoikos"
    assert (entry["tokens"], entry["shards"]) == (0, 0)
    assert entry["ostracised_until"] == thebes.meeting["year"] + 7
    form = meeting.step_form(saga, thebes, _step(thebes, "assembly"))
    assert not any("Leandro" in f.label for f in form.fields())
    # Counted again with "no one" on most sherds, the magus is restored.
    _hold(saga, thebes, "ostrakismos", sherds_mag1=4, no_one=16)
    entry = _entry(thebes, "mag1")
    assert (entry.get("status"), entry["tokens"], entry["shards"]) == (None, 2, 1)
    assert entry.get("ostracised_until") is None


def test_one_ostracised_before_their_shards_were_kept_is_listed_with_none():
    saga = everything_saga()
    thebes = _polity(saga)
    _hold(saga, thebes, "ostrakismos", sherds_mag1=14, no_one=6)
    del thebes.meeting["theban"]["ostrakismos"]["before"]
    candidates = theban_meeting.ostracism_candidates(saga, thebes, thebes.meeting)
    assert all(magus.id != "mag1" for magus, _ in candidates)


def test_a_tied_ostrakismos_is_voted_again_between_those_tied():
    saga = everything_saga()
    thebes = _polity(saga)
    theban.magi(thebes).append({"character_id": "cov_ionian_0", "shards": 1})
    step = _step(thebes, "ostrakismos")
    _hold(saga, thebes, "ostrakismos", sherds_mag1=9, sherds_cov_ionian_0=9, no_one=2)
    assert not meeting.held(thebes.meeting, step)
    assert _entry(thebes, "mag1").get("status") is None
    assert step.under_way(thebes.meeting)
    # The vote again: only the two tied, and no "no one" (it wasn't tied).
    form = meeting.step_form(saga, thebes, _step(thebes, "ostrakismos"))
    keys = {f.key for f in form.fields()}
    assert {"sherds_mag1", "sherds_cov_ionian_0"} <= keys and "no_one" not in keys
    _hold(saga, thebes, "ostrakismos", sherds_mag1=8, sherds_cov_ionian_0=12)
    assert meeting.held(thebes.meeting, step)
    assert _entry(thebes, "cov_ionian_0")["status"] == "metoikos"
    words, _margin = step.minutes(saga, thebes, thebes.meeting)
    assert "voted again" in words and "Ionian 0 was ostracised" in words


def _to_the_ostrakismos(saga: Saga, thebes: Tribunal) -> None:
    """Hold each step before the ostrakismos as its form stands."""
    assert thebes.meeting is not None
    while meeting.current(thebes, thebes.meeting).key != "ostrakismos":
        _save(meeting.step_form(saga, thebes, meeting.current(thebes, thebes.meeting)))


def test_the_theban_hall_has_its_pillars_and_the_sherd_jar():
    # The marble pillars round the agora (The Sundered Eagle p. 76).
    theban_hall = hall.layout(
        hall.plan_of(Tribunal(id="t", name="T", package="theban")), [5, 5]
    )
    kinds = [d.kind for d in theban_hall.details]
    assert kinds.count(hall.PILLAR) == hall.PILLARS and kinds.count(hall.JAR) == 1
    plain = hall.layout(hall.plan_of(Tribunal(id="t", name="T")), [5, 5])
    assert not {hall.PILLAR, hall.JAR} & {d.kind for d in plain.details}


def _jar(thebes: Tribunal) -> int | None:
    """The sherds in the jar on the Hall's floor, or None for no jar."""
    assert thebes.meeting is not None
    step = hall.jar_step(thebes, thebes.meeting)
    return step.sherds(thebes.meeting) if step is not None else None


def test_the_jar_holds_the_sherds_while_the_ostrakismos_is_in_hand():
    saga = everything_saga()
    thebes = _polity(saga)
    assert _jar(thebes) is None
    _to_the_ostrakismos(saga, thebes)
    assert _jar(thebes) == 0
    theban.magi(thebes).append({"character_id": "cov_ionian_0", "shards": 1})
    _hold(saga, thebes, "ostrakismos", sherds_mag1=9, sherds_cov_ionian_0=9, no_one=2)
    # A draw: the sherds are written again, into an empty jar.
    assert _jar(thebes) == 0
    _hold(saga, thebes, "ostrakismos", sherds_mag1=8, sherds_cov_ionian_0=12)
    assert _jar(thebes) == 20
    # Once the next step is held the jar is gone.
    assert thebes.meeting is not None
    _save(meeting.step_form(saga, thebes, meeting.current(thebes, thebes.meeting)))
    assert _jar(thebes) is None


def test_an_ostrakismos_counted_again_into_a_draw_is_voted_again():
    saga = everything_saga()
    thebes = _polity(saga)
    assert thebes.meeting is not None
    _to_the_ostrakismos(saga, thebes)
    theban.magi(thebes).append({"character_id": "cov_ionian_0", "shards": 1})
    _hold(saga, thebes, "ostrakismos", sherds_mag1=14, no_one=6)
    assert meeting.held(thebes.meeting, _step(thebes, "ostrakismos"))
    # Counted again, a draw: the step is back in hand for the second vote.
    _hold(saga, thebes, "ostrakismos", sherds_mag1=9, sherds_cov_ionian_0=9)
    assert not meeting.held(thebes.meeting, _step(thebes, "ostrakismos"))
    assert meeting.current(thebes, thebes.meeting).key == "ostrakismos"


def test_the_jar_is_put_away_once_a_case_is_heard():
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    thebes = _polity(saga)
    thebes.cases.append(rhine.cases[0])
    assert thebes.meeting is not None
    _to_the_ostrakismos(saga, thebes)
    _hold(saga, thebes, "ostrakismos")
    assert isinstance(meeting.current(thebes, thebes.meeting), meeting.Hearing)
    assert _jar(thebes) is None


def test_the_outgoing_magistrates_are_paid_once():
    saga = everything_saga()
    thebes = _polity(saga)
    theban.archai(thebes)[1]["holder_id"] = "cov_ionian_5"
    theban.archai(thebes).append(
        {"office": "Arche (Kretan)", "holder_id": "cov_kretan_5"}
    )
    _hold(saga, thebes, "end_of_term")
    assert _entry(thebes, "mag1")["tokens"] == 2 + 3
    assert _entry(thebes, "cov_ionian_5")["tokens"] == 5
    assert _entry(thebes, "cov_kretan_5")["tokens"] == 2
    _hold(saga, thebes, "end_of_term", pay_1=False)
    assert _entry(thebes, "mag1")["tokens"] == 5
    assert _entry(thebes, "cov_ionian_5")["tokens"] == 0


def test_the_sortition_draws_four_from_each_phyle_and_one_may_be_set_aside():
    saga = everything_saga()
    thebes = _polity(saga)
    theban.archai(thebes).append(
        {"office": "Arche (Ionian)", "holder_id": "cov_ionian_0"}
    )
    _hold(saga, thebes, "sortition")
    seated = [o for o in theban.archai(thebes) if theban_meeting.is_arche(o)]
    assert len(seated) == 16
    by_phyle = {p: [o for o in seated if p in o["office"]] for p in theban.PHYLAI}
    assert all(len(found) == 4 for found in by_phyle.values())
    assert "cov_ionian_0" not in {o["holder_id"] for o in seated}
    assert {o["term_ends"] for o in seated} == {meeting._next(thebes, thebes.meeting)}
    out = by_phyle["Kretan"][0]["holder_id"]
    _hold(saga, thebes, "sortition", set_aside=out)
    seated = [o for o in theban.archai(thebes) if theban_meeting.is_arche(o)]
    kretan = [o["holder_id"] for o in seated if "Kretan" in o["office"]]
    assert out not in kretan and len(kretan) == 4
    assert [o["office"] for o in theban.archai(thebes)[:2]] == ["Archon", "Polemarch"]


def test_the_new_archai_elect_the_archon_and_polemarch():
    saga = everything_saga()
    thebes = _polity(saga)
    _hold(saga, thebes, "sortition")
    seated = [
        o["holder_id"] for o in theban.archai(thebes) if theban_meeting.is_arche(o)
    ]
    form = meeting.step_form(saga, thebes, _step(thebes, "archon_polemarch"))
    archon = next(f for f in form.fields() if f.key == "archon")
    assert {value for _, value in archon.options} == set(seated)
    _hold(saga, thebes, "archon_polemarch", archon=seated[3], polemarch="mag1")
    offices = {o["office"]: o["holder_id"] for o in theban.archai(thebes)}
    assert offices["Archon"] == seated[3] and offices["Polemarch"] == "mag1"
    assert thebes.praeco_id == seated[3]
    acta = meeting.acta_text(saga, thebes, thebes.meeting)
    assert "Polemarch" in acta


def test_the_minutes_say_what_the_council_did():
    saga = everything_saga()
    thebes = _polity(saga)
    _hold(saga, thebes, "ostrakismos", sherds_mag1=14, no_one=6)
    words, margin = _step(thebes, "ostrakismos").minutes(saga, thebes, thebes.meeting)
    assert "Leandro was ostracised" in words and margin == "Ostracised"
    assert "14 of 20 sherds" in words
    _hold(saga, thebes, "sortition")
    words, margin = _step(thebes, "sortition").minutes(saga, thebes, thebes.meeting)
    assert words.startswith("By sortition the new archai were drawn")
    assert margin == "16 archai"


def _live(saga: Saga, tribunal: Tribunal, key: str, **changes: object) -> str:
    """The line under the step's form, filled in with `changes`."""
    form = meeting.step_form(saga, tribunal, _step(tribunal, key))
    assert isinstance(form, Form) and form.live is not None
    return form.live(_values(form, **changes))


def _details(saga: Saga, tribunal: Tribunal, key: str) -> str:
    """The Meeting page's details panel for the step."""
    assert tribunal.meeting is not None
    found = meeting.steps(tribunal, tribunal.meeting)
    return meeting.step_text(saga, tribunal, found.index(_step(tribunal, key)))


def test_the_ostrakismos_says_who_leaves_as_the_sherds_are_counted():
    saga = everything_saga()
    thebes = _polity(saga)
    assert thebes.meeting is not None
    assert _live(saga, thebes, "ostrakismos") == ""
    until = thebes.meeting.get("year", 0) + theban_meeting.OSTRACISM_YEARS
    assert _live(saga, thebes, "ostrakismos", sherds_mag1=14, no_one=6) == (
        f"Leandro leaves the Tribunal until {until}."
    )
    theban.magi(thebes).append({"character_id": "cov_ionian_0", "shards": 1})
    assert _live(
        saga, thebes, "ostrakismos", sherds_mag1=9, sherds_cov_ionian_0=9, no_one=2
    ) == ("A draw: the ballot is held again between those tied.")
    _hold(saga, thebes, "ostrakismos", sherds_mag1=14, no_one=6)
    assert "[$label]Ostracised:[/] Leandro" in _details(saga, thebes, "ostrakismos")


def test_the_assembly_and_the_election_show_what_they_decided():
    saga = everything_saga()
    thebes = _polity(saga)
    _hold(saga, thebes, "assembly", principal="Kretan")
    assert "[$label]Principal phyle:[/] Kretan" in _details(saga, thebes, "assembly")
    _hold(saga, thebes, "sortition")
    seated = [
        o["holder_id"] for o in theban.archai(thebes) if theban_meeting.is_arche(o)
    ]
    _hold(saga, thebes, "archon_polemarch", archon=seated[3], polemarch="mag1")
    archon = saga.character(seated[3])
    assert archon is not None
    assert f"[$label]Archon:[/] {archon.name}" in _details(
        saga, thebes, "archon_polemarch"
    )


def test_setting_an_arche_aside_says_who_takes_the_seat():
    saga = everything_saga()
    thebes = _polity(saga)
    assert _live(saga, thebes, "sortition") == ""
    _hold(saga, thebes, "sortition")
    kretan = [
        o["holder_id"]
        for o in theban.archai(thebes)
        if theban_meeting.is_arche(o) and "Kretan" in o["office"]
    ]
    said = _live(saga, thebes, "sortition", set_aside=kretan[0])
    assert said.endswith(" takes the seat.") and said.startswith("Kretan ")
    assert kretan[0] not in said.removeprefix("Kretan ")


def test_with_one_magus_a_phyle_has_no_one_left_to_take_a_set_aside_seat():
    saga = everything_saga()
    thebes = _polity(saga, per_phyle=1)
    assert _live(saga, thebes, "sortition", set_aside="cov_aegean_0") == (
        "No one is left in the phyle to take the seat."
    )


def test_a_presented_child_goes_to_the_highest_bidder_as_the_form_is_filled():
    saga = everything_saga()
    thebes = _polity(saga)
    for ident in ("cov_ionian_0", "cov_kretan_0"):
        entry = theban_meeting.entry_of(thebes, ident, create=True)
        assert entry is not None
        entry["tokens"] = 3
    bids = {
        "child_0": "Ione",
        "bidder_0_0": "cov_ionian_0",
        "tokens_0_0": 2,
        "bidder_0_1": "cov_kretan_0",
        "tokens_0_1": 1,
        "child_1": "Dion",
    }
    said = _live(saga, thebes, "apprentice_presentation", **bids)
    assert said == "Ione: to Ionian 0\nDion: unclaimed"
    _hold(saga, thebes, "apprentice_presentation", **bids)
    shown = _details(saga, thebes, "apprentice_presentation")
    assert "Ione to Ionian 0" in shown and "Dion, unclaimed" in shown
    # Once given, the children aren't given again from the form.
    assert _live(saga, thebes, "apprentice_presentation", **bids) == ""


def test_the_common_vis_and_the_offerings_add_up_their_pawns():
    saga = everything_saga()
    thebes = _polity(saga)
    assert _live(saga, thebes, "common_vis") == ""
    gathered = _live(
        saga,
        thebes,
        "common_vis",
        source_0="The bleeding olive",
        pawns_0=3,
        source_1="The salt spring",
        pawns_1=2,
        source_2="",
        pawns_2=9,
    )
    assert gathered == "5 pawns into the Tribunal's coffers."
    assert _live(saga, thebes, "propitiation") == ""
    offered = _live(saga, thebes, "propitiation", pawns_cov1=2, pawns_cov_ionian=1)
    assert offered == "3 pawns offered at the lake."
