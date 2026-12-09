"""Show (shows.py; glossary: Show): the Session's storyguide shows a record
or a saga picture to the Table or chosen Players while the Session is
Under way. The Show gives Reads on a live storyguide's Handout (ADR 0038):
one made of the record or picture, reused when it is shown again; the
Chronicle's "show" entry names it, and who it is for. Withdraw takes those
Reads back."""

from __future__ import annotations

import pytest
from chronicle_support import line_of

from ars_magica_manager import (
    chronicle,
    handout_sharing,
    host_table,
    paths,
    references,
    shows,
    story_lines,
    table_rules,
    viewing,
)
from ars_magica_manager.forms import show as show_forms
from ars_magica_manager.models import (
    PAGE,
    AtlasMap,
    Casting,
    Character,
    Covenant,
    Handout,
    HandoutPicture,
    Player,
    Saga,
    Secret,
    Session,
)

HOST = viewing.HOST
PICTURE = b"\x89PNG\r\n\x1a\n" + b"rhine" * 20


def _hilda() -> Character:
    """Old Hilda, known to the troupe, with one Secret revealed and one
    not, and private notes; she lives at a covenant the troupe doesn't
    know of."""
    hilda = Character(id="hilda", name="Old Hilda", type="companion", covenant_id="k")
    hilda.known = True
    hilda.secrets = [
        Secret("Seen", "SHOWN-SECRET", 1220, "Spring"),
        Secret("Kept", "KEPT-SECRET"),
    ]
    hilda.private_notes = "PRIVATE-NOTE"
    return hilda


def _begun() -> tuple[Saga, Session, chronicle.Chronicle]:
    """Ana plays Aelfric and Ben Brigit tonight; Cara is Away. The host
    runs the Session, which is Under way."""
    saga = Saga(id="fengheld", name="Fengheld")
    saga.players = [Player("ana", "Ana"), Player("ben", "Ben"), Player("cara", "Cara")]
    saga.covenants = [
        Covenant(
            id="k", saga_id="fengheld", name="Hidden Keep", played=False, known=False
        ),
        Covenant(id="f", saga_id="fengheld", name="Fengheld", played=True),
    ]
    tower, line = story_lines.make(
        saga, saga.covenants[1], "The Black Tower", when=(1220, "Spring")
    )
    tower.id = line.story_id = "tower"
    saga.characters = [
        Character(id="aelfric", name="Aelfric", type="magus"),
        Character(id="brigit", name="Brigit", type="companion"),
        _hilda(),
    ]
    saga.maps = [AtlasMap(id="m", name="The Rhine", picture="rhine.png")]
    maps = paths.data_dir() / paths.MAPS
    maps.mkdir(parents=True, exist_ok=True)
    (maps / "rhine.png").write_bytes(PICTURE)
    session = Session(
        "s1",
        coming=["ana", "ben"],
        away=["cara"],
        castings=[Casting("ana", "aelfric"), Casting("ben", "brigit")],
    )
    saga.sessions = [session]
    return saga, session, chronicle.begin(saga, session, by=HOST)


def _hilda_ref() -> references.Ref:
    return references.Ref("characters", "hilda", "Old Hilda")


def test_showing_an_unambiguous_picture_reuses_its_older_handout() -> None:
    saga, session, book = _begun()
    old = _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The old title", picture=(paths.MAPS, "rhine.png")),
    )
    again = _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The new title", picture=(paths.MAPS, "rhine.png", "m")),
    )
    [handout] = saga.handouts
    assert old.body["handout"] == again.body["handout"] == handout.id
    assert handout.title == "The old title"
    assert handout.pictures == [HandoutPicture(paths.MAPS, "rhine.png", "m")]


def _show(
    book: chronicle.Chronicle,
    saga: Saga,
    session: Session,
    call: chronicle.ShowCall,
    by: str = HOST,
) -> chronicle.Entry:
    return shows.show(book, saga, session, call, by=by, save=lambda _saga: None)


def _handout(saga: Saga, entry: chronicle.Entry) -> Handout:
    return next(h for h in saga.handouts if h.id == entry.body["handout"])


def _read(saga: Saga, entry: chronicle.Entry, who: str) -> shows.Shown:
    found = show_forms.opened(saga, entry, who, lambda _f, _n: PICTURE)
    assert isinstance(found, shows.Shown), found
    return found


# -- who may --


def test_only_the_sessions_storyguide_shows_and_only_while_it_is_under_way() -> None:
    saga, session, book = _begun()
    call = chronicle.ShowCall("Hilda", record=_hilda_ref())

    assert shows.why_not_show(saga, session, call, "ana") == (
        "Only the Session's storyguide shows something."
    )
    assert shows.why_not_show(saga, session, call, HOST) is None
    with pytest.raises(ValueError, match="storyguide"):
        _show(book, saga, session, call, by="ana")
    session.under_way = False
    assert shows.why_not_show(saga, session, call, HOST) == (
        "The Session isn't under way."
    )


def test_the_who_may_rule_is_the_tables_one_for_every_storyguide_verb() -> None:
    saga, session, _book = _begun()
    assert table_rules.why_not_lead(saga, session, HOST, "shows something") is None
    assert table_rules.why_not_lead(saga, session, "ben", "ends a scene") == (
        "Only the Session's storyguide ends a scene."
    )


def test_a_show_is_to_players_at_the_session_and_of_something_showable() -> None:
    saga, session, _book = _begun()

    def why(**asked: object) -> str | None:
        call = chronicle.ShowCall(**{"title": "T", "record": _hilda_ref(), **asked})  # type: ignore[arg-type]
        return shows.why_not_show(saga, session, call, HOST)

    assert why(to=("cara",)) == "Show only to Players at the Session."
    assert why(to=(HOST,)) == "Show only to Players at the Session."
    assert why(title="  ") == "Give the Show a title."
    assert why(record=references.Ref("characters", "gone", "Gone")) == (
        "Choose a record or picture to show."
    )
    assert why(record=None) == "Choose a record or picture to show."
    assert why(record=None, picture=("maps", "nowhere.png")) == (
        "Choose a record or picture to show."
    )
    assert why(record=None, picture=("maps", "rhine.png")) is None


# -- the entry --


def test_a_show_to_chosen_players_is_for_each_of_them_and_seen_by_them_alone() -> None:
    saga, session, book = _begun()

    entry = _show(
        book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",))
    )

    assert entry.kind == chronicle.SHOW
    assert {
        w for w in ("ana", "ben", HOST) if chronicle.sees(entry, w, session, saga)
    } == {
        "ana",
        HOST,
    }
    assert chronicle.for_whom(entry, session, saga) == {"ana"}
    assert entry.body["title"] == "Hilda"
    assert entry.body["to_names"] == ["Ana"]
    assert entry.body["ref"] == ["characters", "hilda", "Old Hilda"]
    stamped = chronicle.stamped(entry, "ana", session, saga)
    assert "to" not in stamped.body and stamped.for_you is True
    assert shows.is_live(stamped)


def test_a_show_to_the_table_is_seen_by_all_and_pulses_no_one() -> None:
    saga, session, book = _begun()

    entry = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    assert entry.audience.to == chronicle.TABLE
    assert chronicle.for_whom(entry, session, saga) == frozenset()
    assert chronicle.line(entry, {}) == "The storyguide shows: Hilda"


def test_a_show_names_the_story_it_belongs_to() -> None:
    saga, session, book = _begun()

    entry = _show(
        book,
        saga,
        session,
        chronicle.ShowCall("Hilda", _hilda_ref(), story_id="tower"),
    )

    assert (entry.body["story_id"], entry.body["story"]) == ("tower", "The Black Tower")


def test_a_shows_typed_title_keeps_the_character_rule() -> None:
    saga, session, _book = _begun()
    call = chronicle.ShowCall("Bad\x07title", _hilda_ref())
    assert shows.why_not_show(saga, session, call, HOST) is not None


# -- the live Handout --


def test_a_record_shown_is_a_storyguides_handout_giving_reads_to_those_shown() -> None:
    saga, session, book = _begun()
    saved: list[Saga] = []

    entry = shows.show(
        book,
        saga,
        session,
        chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",)),
        by=HOST,
        save=saved.append,
    )

    handout = _handout(saga, entry)
    assert (handout.owner, handout.source, handout.title) == (
        "",
        "characters:hilda",
        "Hilda",
    )
    assert handout.stationery == PAGE
    assert handout.grants == {"ana": "reads"}
    [given] = handout.shows
    assert (given.show, given.to, given.granted) == (
        entry.body["show"],
        ["ana"],
        ["ana"],
    )
    assert saved == [saga]


def test_a_show_to_the_table_gives_reads_to_each_player_at_the_session() -> None:
    saga, session, book = _begun()

    entry = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    assert _handout(saga, entry).grants == {"ana": "reads", "ben": "reads"}


def test_showing_the_same_record_again_reuses_its_handout() -> None:
    saga, session, book = _begun()

    first = _show(
        book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",))
    )
    again = _show(book, saga, session, chronicle.ShowCall("Old Hilda", _hilda_ref()))

    assert first.body["handout"] == again.body["handout"]
    handout = _handout(saga, again)
    assert handout.title == "Hilda"  # its first title stands
    assert [s.granted for s in handout.shows] == [["ana"], ["ben"]]
    assert len(saga.handouts) == 1


def test_a_picture_shown_is_a_handout_of_that_picture() -> None:
    saga, session, book = _begun()

    entry = _show(
        book,
        saga,
        session,
        chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png"), to=("ben",)),
    )

    handout = _handout(saga, entry)
    assert handout.source == "picture:maps:rhine.png"
    assert shows.picture_of(handout) == ("maps", "rhine.png")
    opened = _read(saga, entry, "ben")
    assert (opened.picture, opened.picture_name) == (PICTURE, "rhine.png")


def test_a_written_handout_shown_gives_reads_on_itself() -> None:
    saga, session, book = _begun()
    saga.handouts = [Handout("letter", "A letter", text="Hail")]

    entry = _show(
        book,
        saga,
        session,
        chronicle.ShowCall("A letter", handout="letter", to=("ben",)),
    )

    assert entry.body["handout"] == "letter"
    assert saga.handouts[0].grants == {"ben": "reads"}
    assert len(saga.handouts) == 1


def test_a_handout_a_show_made_or_a_players_isnt_shown_as_written() -> None:
    saga, session, book = _begun()
    made = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    saga.handouts.append(Handout("mine", "Mine", owner="ana"))

    for handout_id in (str(made.body["handout"]), "mine"):
        call = chronicle.ShowCall("T", handout=handout_id)
        assert shows.why_not_show(saga, session, call, HOST) == (
            "Choose a record or picture to show."
        )


# -- reading it --


def test_a_record_handout_is_the_readers_player_view() -> None:
    saga, session, book = _begun()

    entry = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    opened = _read(saga, entry, "ana")

    assert opened.title == "Hilda"
    assert "Old Hilda" in opened.text and "SHOWN-SECRET" in opened.text
    for hidden in ("KEPT-SECRET", "PRIVATE-NOTE", "Hidden Keep"):
        assert hidden not in opened.text
    assert opened.picture is None


def test_a_record_handout_reads_live() -> None:
    saga, session, book = _begun()
    entry = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    saga.characters[2].name = "Hilda the Changed"

    assert "Hilda the Changed" in _read(saga, entry, "ana").text


def test_the_secrets_ticked_go_to_those_shown_under_the_day_they_were_shown() -> None:
    saga, session, book = _begun()
    hilda = saga.characters[2]
    hilda.secrets.append(Secret("Other", "OTHER-SECRET"))

    entry = _show(
        book,
        saga,
        session,
        chronicle.ShowCall(
            "Hilda", _hilda_ref(), to=("ana",), secrets=_ticked(hilda, 1)
        ),
    )
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ben",)))

    for_ana = _read(saga, entry, "ana").text
    assert "Shown to you on" in for_ana and "KEPT-SECRET" in for_ana
    assert "OTHER-SECRET" not in for_ana
    assert "KEPT-SECRET" not in _read(saga, entry, "ben").text
    assert not hilda.secrets[1].revealed  # the saga's Secret stays kept


def _ticked(record: Character, *rows: int) -> tuple[tuple[int, str], ...]:
    return tuple((row, shows.secret_mark(record.secrets[row])) for row in rows)


def test_a_record_the_troupe_doesnt_know_still_reads_for_those_shown() -> None:
    saga, session, book = _begun()
    saga.characters[2].known = False

    entry = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    assert "Old Hilda" in _read(saga, entry, "ana").text
    assert not saga.characters[2].known


def test_a_record_gone_from_the_saga_says_so() -> None:
    saga, session, book = _begun()
    entry = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    del saga.characters[2]

    assert _read(saga, entry, "ana").text == show_forms.RECORD_GONE


def test_only_a_player_given_reads_opens_a_show() -> None:
    saga, session, book = _begun()
    entry = _show(
        book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",))
    )

    def opens(who: str) -> object:
        return show_forms.opened(saga, entry, who, lambda _f, _n: None)

    assert isinstance(opens("ana"), shows.Shown)
    assert isinstance(opens(HOST), shows.Shown)
    assert opens("ben") == shows.GONE_NOTE


def test_a_picture_that_cant_be_read_says_so() -> None:
    saga, session, book = _begun()
    call = chronicle.ShowCall("The Rhine", picture=("maps", "rhine.png"))
    entry = _show(book, saga, session, call)

    found = show_forms.opened(saga, entry, "ana", lambda _f, _n: None)

    assert found == show_forms.NO_PICTURE


def test_the_storyguide_reads_a_record_handout_as_the_table_does() -> None:
    """A Storyguide-role Player reads it as the players may, never whole;
    and the Secrets beneath name whom they were shown to."""
    saga, session, book = _begun()
    saga.players.append(Player("gail", "Gail", role=viewing.STORYGUIDE))
    hilda = saga.characters[2]
    entry = _show(
        book,
        saga,
        session,
        chronicle.ShowCall(
            "Hilda", _hilda_ref(), to=("ana",), secrets=_ticked(hilda, 1)
        ),
    )

    for storyguide in (HOST, "gail"):
        text = _read(saga, entry, storyguide).text
        assert "PRIVATE-NOTE" not in text
        assert "Shown to Ana on" in text and "Shown to you" not in text


def test_an_older_shows_frozen_copy_is_no_longer_opened() -> None:
    saga, _session, book = _begun()
    old = book.add(
        chronicle.SHOW, HOST, chronicle.table(), {"title": "Hilda", "show": "abc"}
    )

    assert not shows.is_live(old)
    assert show_forms.opened(saga, old, "ana", lambda _f, _n: None) == (
        show_forms.OLD_SHOW
    )


# -- from the review --


def test_a_story_of_a_covenant_the_troupe_doesnt_play_isnt_offered() -> None:
    """The host's rule is the form's: open stories of the troupe's
    covenants only."""
    saga, session, _book = _begun()
    plot, _line = story_lines.make(saga, saga.covenants[0], "Their Plot")
    call = chronicle.ShowCall("Hilda", _hilda_ref(), story_id=plot.id)

    assert shows.why_not_show(saga, session, call, HOST) == "That story isn't open."


def test_only_a_records_secrets_not_yet_revealed_may_go_with_it() -> None:
    saga, session, _book = _begun()
    hilda = saga.characters[2]

    def why(**asked: object) -> str | None:
        call = chronicle.ShowCall(**{"title": "T", "record": _hilda_ref(), **asked})  # type: ignore[arg-type]
        return shows.why_not_show(saga, session, call, HOST)

    kept = _ticked(hilda, 1)
    assert why(secrets=kept) is None
    for wrong in (_ticked(hilda, 0), ((2, "x"),), ((-1, "x"),)):
        assert why(secrets=wrong) == shows.NOT_A_SECRET
    assert why(record=None, picture=("maps", "rhine.png"), secrets=kept) == (
        shows.NOT_A_SECRET
    )


def test_a_secret_ticked_is_the_one_sent_even_if_the_list_has_moved() -> None:
    saga, session, _book = _begun()
    hilda = saga.characters[2]
    kept = _ticked(hilda, 1)
    hilda.secrets.insert(1, Secret("New", "NEW-SECRET"))  # Kept is now third

    call = chronicle.ShowCall("T", _hilda_ref(), secrets=kept)
    assert shows.why_not_show(saga, session, call, HOST) == shows.NOT_A_SECRET


def test_only_the_records_own_storyguide_may_send_its_secrets() -> None:
    saga, session, _book = _begun()
    hilda = saga.characters[2]
    saga.players.append(Player("gail", "Gail", role=viewing.STORYGUIDE))
    hilda.storyguide_id = "gail"

    call = chronicle.ShowCall("T", _hilda_ref(), secrets=_ticked(hilda, 1))
    assert shows.why_not_show(saga, session, call, HOST) == shows.NOT_YOURS
    plain = chronicle.ShowCall("T", _hilda_ref())
    assert shows.why_not_show(saga, session, plain, HOST) is None


# -- withdrawing --


def test_the_storyguide_withdraws_a_show_and_its_reads_go() -> None:
    saga, session, book = _begun()
    shown = _show(
        book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",))
    )
    saved: list[Saga] = []

    entry = shows.withdraw(
        book, saga, session, shown.number, by=HOST, save=saved.append
    )

    assert entry.kind == chronicle.WITHDRAWN
    assert entry.audience == shown.audience  # seen by whoever saw the Show
    assert entry.body == {"withdraws": shown.number, "title": "Hilda"}
    assert chronicle.line(entry, {}) == "The storyguide withdraws: Hilda"
    assert chronicle.for_whom(entry, session, saga) == frozenset()
    assert shows.withdrawn(book) == {shown.number}
    handout = _handout(saga, shown)
    assert (handout.grants, handout.shows) == ({}, [])
    assert saved == [saga]
    assert show_forms.opened(saga, shown, "ana", lambda _f, _n: None) == (
        shows.GONE_NOTE
    )
    assert isinstance(_read(saga, shown, HOST), shows.Shown)  # the storyguide's


def test_withdrawing_keeps_the_reads_another_show_still_gives() -> None:
    saga, session, book = _begun()
    first = _show(
        book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref(), to=("ana",))
    )
    _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    shows.withdraw(book, saga, session, first.number, by=HOST, save=lambda _s: None)

    handout = _handout(saga, first)
    assert handout.grants == {"ana": "reads", "ben": "reads"}
    [left] = handout.shows
    assert sorted(left.granted) == ["ana", "ben"]  # now the one that gave Ana hers


def test_withdrawing_leaves_edits_shared_since() -> None:
    saga, session, book = _begun()
    saga.handouts = [Handout("letter", "A letter", text="Hail")]
    shown = _show(
        book,
        saga,
        session,
        chronicle.ShowCall("A letter", handout="letter", to=("ana",)),
    )
    saga.handouts[0].grants["ana"] = "edits"

    shows.withdraw(book, saga, session, shown.number, by=HOST, save=lambda _s: None)

    assert saga.handouts[0].grants == {"ana": "edits"}


def test_a_reads_a_share_gives_stands_after_the_show_is_withdrawn() -> None:
    """The owner Shares Ana Reads after a Show gave Ben his: Ana's is the
    Share's, and stays; Ben's, left as the Show gave it, goes with it."""
    saga, session, book = _begun()
    saga.handouts = [Handout("letter", "A letter", text="Hail")]
    shown = _show(book, saga, session, chronicle.ShowCall("A", handout="letter"))
    letter = saga.handouts[0]
    letter.grants = {"ben": "reads"}  # Ana's taken off, then given again
    handout_sharing.share(
        saga,
        letter,
        {"ana": "reads", "ben": "reads"},
        viewer=viewing.STORYGUIDE_VIEWER,
    )

    shows.withdraw(book, saga, session, shown.number, by=HOST, save=lambda _s: None)

    assert letter.grants == {"ana": "reads"}


def test_a_show_that_cant_be_written_gives_no_reads() -> None:
    saga, session, book = _begun()
    saved: list[int] = []

    def refused(*_args: object, **_kwargs: object) -> chronicle.Entry:
        raise OSError("The Chronicle is locked.")

    book.add = refused  # type: ignore[method-assign]
    with pytest.raises(OSError):
        shows.show(
            book,
            saga,
            session,
            chronicle.ShowCall("Hilda", _hilda_ref()),
            by=HOST,
            save=lambda s: saved.append(len(s.handouts)),
        )

    assert saga.handouts == []
    assert saved[-1] == 0  # saved again as it was


def test_a_withdrawal_that_cant_be_written_takes_nothing_back() -> None:
    saga, session, book = _begun()
    shown = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    before = _handout(saga, shown).grants.copy()

    def refused(*_args: object, **_kwargs: object) -> chronicle.Entry:
        raise ValueError("That Show is already withdrawn.")

    book.add = refused  # type: ignore[method-assign]
    with pytest.raises(ValueError):
        shows.withdraw(book, saga, session, shown.number, by=HOST, save=lambda _s: None)

    handout = _handout(saga, shown)
    assert handout.grants == before and len(handout.shows) == 1


def test_only_the_sessions_storyguide_withdraws_and_only_a_show_once() -> None:
    saga, session, book = _begun()
    shown = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    def withdraw(number: int, by: str = HOST) -> None:
        shows.withdraw(book, saga, session, number, by=by, save=lambda _s: None)

    with pytest.raises(ValueError, match="Only the Session's storyguide withdraws"):
        withdraw(shown.number, by="ana")
    with pytest.raises(ValueError, match="There is no such Show"):
        withdraw(1)  # the Session's begin
    withdraw(shown.number)
    with pytest.raises(ValueError, match="already withdrawn"):
        withdraw(shown.number)


def test_a_show_withdrawn_meanwhile_by_another_copy_isnt_withdrawn_twice() -> None:
    """Two copies of the Chronicle (the host's window and its listener for
    a seat) each read before the other wrote: the second is refused once
    it catches up, under the file's lock."""
    saga, session, book = _begun()
    shown = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))
    other = chronicle.Chronicle(book.path, [])
    other.refresh()

    shows.withdraw(book, saga, session, shown.number, by=HOST, save=lambda _s: None)
    with pytest.raises(ValueError, match="already withdrawn"):
        shows.withdraw(
            other, saga, session, shown.number, by=HOST, save=lambda _s: None
        )

    book.refresh()
    assert [e.kind for e in book.entries].count(chronicle.WITHDRAWN) == 1


def test_a_damaged_withdrawal_is_passed_over() -> None:
    saga, session, book = _begun()
    for body in ({"title": "Hilda"}, {"withdraws": "x", "title": "H"}):
        with pytest.raises(ValueError, match="wrong shape"):
            book.add(chronicle.WITHDRAWN, HOST, chronicle.table(), body)
        entry = chronicle.Entry(
            len(book.entries) + 1,
            "",
            chronicle.WITHDRAWN,
            HOST,
            chronicle.table(),
            body,
        )
        with book.path.open("a", encoding="utf-8") as out:
            out.write(line_of(entry) + "\n")
        book.refresh()
    chronicle.forget_open()

    assert shows.withdrawn(chronicle.read(saga, session)) == set()


def test_a_withdrawals_title_keeps_the_character_rule() -> None:
    assert chronicle.TYPED[chronicle.WITHDRAWN] == ("title",)
    _saga, _session, book = _begun()
    with pytest.raises(ValueError):
        book.add(
            chronicle.WITHDRAWN,
            HOST,
            chronicle.table(),
            {"withdraws": 2, "title": "Bad\x07title"},
        )


def test_a_player_at_the_host_table_withdraws_nothing() -> None:
    saga, session, book = _begun()
    shown = _show(book, saga, session, chronicle.ShowCall("Hilda", _hilda_ref()))

    ana = host_table.HostTable(saga, session, "ana")

    assert ana.withdraw(shown.number) is not None
    assert _handout(saga, shown).grants == {"ana": "reads", "ben": "reads"}


def _not_yet(_folder: str, _name: str) -> bytes | None:
    """A seat's pictures before the host's have come."""
    return None


def _coming(_folder: str, _name: str) -> bool:
    return True


def test_a_picture_handout_whose_picture_is_coming_opens_with_a_placeholder() -> None:
    """At a seat a picture comes in the background: the Handout opens
    at once, saying it is on its way, where one the host hasn't got
    still can't be read."""
    saga, _session, _book = _begun()
    saga.handouts = [
        Handout("map", "The Rhine", source=f"{shows.PICTURE_SOURCE}:maps:rhine.png")
    ]
    handout = saga.handouts[0]

    found = show_forms.readable_shown(saga, handout, HOST, _not_yet, _coming)
    missing = show_forms.readable_shown(saga, handout, HOST, _not_yet)

    assert isinstance(found, shows.Shown)
    assert (found.picture, found.picture_name, found.coming) == (
        None,
        "rhine.png",
        True,
    )
    assert missing == show_forms.NO_PICTURE


def test_a_picture_that_comes_while_the_handout_opens_is_drawn() -> None:
    """The picture comes between asking for it and asking whether it is on
    its way: the Handout opens with it, not refused as one the host hasn't."""
    saga, _session, _book = _begun()
    saga.handouts = [
        Handout("map", "The Rhine", source=f"{shows.PICTURE_SOURCE}:maps:rhine.png")
    ]
    asked: list[str] = []

    def arrives(_folder: str, _name: str) -> bytes | None:
        asked.append("read")
        return PICTURE if len(asked) > 1 else None

    found = show_forms.readable_shown(
        saga, saga.handouts[0], HOST, arrives, lambda _f, _n: False
    )

    assert isinstance(found, shows.Shown)
    assert (found.picture, found.coming) == (PICTURE, False)


def test_a_written_handout_says_its_pictures_are_coming() -> None:
    saga, _session, _book = _begun()
    saga.handouts = [
        Handout(
            "letter",
            "A letter",
            stationery=PAGE,
            text="[picture 1]",
            pictures=[HandoutPicture(paths.MAPS, "rhine.png")],
        )
    ]
    handout = saga.handouts[0]

    found = show_forms.readable_shown(saga, handout, HOST, _not_yet, _coming)
    here = show_forms.readable_shown(saga, handout, HOST, lambda _f, _n: PICTURE)

    assert isinstance(found, shows.Shown) and found.coming
    assert isinstance(here, shows.Shown) and not here.coming
