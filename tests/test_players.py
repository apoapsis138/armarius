"""Players and signing in."""

from __future__ import annotations

from dataclasses import asdict

from support import everything_saga

from ars_magica_manager import players as pl
from ars_magica_manager import storage
from ars_magica_manager.models import Book, Character, Player, Saga


def _saga_with(*players: tuple[str, str, str]) -> Saga:
    saga = Saga(id="dammerstein", name="Dammerstein", storyguide="Hedda")
    for name, role, passcode in players:
        pl.add(saga, {"name": name, "role": role, "passcode": passcode})
    return saga


def test_a_passcode_is_kept_only_as_a_salted_hash():
    saga = _saga_with(("Ana", pl.PLAYER, "rosemary"), ("Ben", pl.PLAYER, "rosemary"))
    ana, ben = saga.players
    assert "rosemary" not in ana.passcode_hash
    assert ana.passcode_hash.startswith("scrypt$")
    # Same passcode, different salt: the stored hashes differ.
    assert ana.passcode_hash != ben.passcode_hash
    assert pl.passcode_matches(ana, "rosemary")
    assert not pl.passcode_matches(ana, "Rosemary")
    assert not pl.passcode_matches(ana, "")


def test_signing_in_takes_the_name_in_any_case_and_the_exact_passcode():
    saga = _saga_with(("Ana", pl.PLAYER, "rosemary"))
    assert pl.sign_in(saga, "  ana ", "rosemary") is saga.players[0]
    assert pl.sign_in(saga, "Ana", "thyme") is None
    assert pl.sign_in(saga, "Cid", "rosemary") is None


def test_a_damaged_hash_never_signs_in():
    saga = _saga_with(("Ana", pl.PLAYER, "rosemary"))
    for broken in ("", "rosemary", "md5$00$00", "scrypt$zz$00"):
        saga.players[0].passcode_hash = broken
        assert pl.sign_in(saga, "Ana", "rosemary") is None


def test_no_two_players_share_a_name():
    saga = _saga_with(("Ana", pl.PLAYER, "rosemary"))
    ana = saga.players[0]
    assert pl.name_problem(saga, "ANA", None) is not None
    assert pl.name_problem(saga, "Ana", ana) is None  # editing Ana herself
    assert pl.name_problem(saga, "Ben", None) is None


def test_editing_a_player_keeps_the_passcode_unless_a_new_one_is_given():
    saga = _saga_with(("Ana", pl.PLAYER, "rosemary"))
    ana = saga.players[0]
    pl.update(ana, {"name": "Anna", "role": pl.STORYGUIDE, "passcode": ""})
    assert (ana.name, ana.role) == ("Anna", pl.STORYGUIDE)
    assert pl.passcode_matches(ana, "rosemary")
    pl.update(ana, {"name": "Anna", "role": pl.STORYGUIDE, "passcode": "thyme"})
    assert pl.passcode_matches(ana, "thyme")
    assert not pl.passcode_matches(ana, "rosemary")


def test_players_are_saved_with_the_saga_and_older_saves_have_none():
    saga = _saga_with(("Ana", pl.STORYGUIDE, "rosemary"))
    storage.save_saga(saga)
    loaded = storage.load_saga(saga.id)
    assert [(p.id, p.name, p.role) for p in loaded.players] == [
        ("ana", "Ana", pl.STORYGUIDE)
    ]
    assert pl.sign_in(loaded, "Ana", "rosemary") is not None

    old = asdict(Saga(id="old", name="Old"))
    del old["players"]
    assert Saga.from_dict(old).players == []


# -- the app: a browser copy signs in, the storyguide's own window doesn't --


# -- who may change what --


def _troupe() -> tuple[Saga, Player, Player]:
    """everything_saga() with Ana playing Leandro (mag1, who owns lab1 and
    the familiar fam1) and Hedda as a storyguide."""
    saga = everything_saga()
    ana = pl.add(saga, {"name": "Ana", "role": pl.PLAYER, "passcode": "rosemary"})
    hedda = pl.add(saga, {"name": "Hedda", "role": pl.STORYGUIDE, "passcode": "sage"})
    saga.character("mag1").background.player_ids = [ana.id]
    return saga, ana, hedda


def test_a_player_may_change_their_characters_and_what_belongs_to_them():
    saga, ana, hedda = _troupe()
    leandro, alys = saga.character("mag1"), saga.character("comp1")
    lab, familiar, covenant = (
        saga.laboratory("lab1"),
        saga.familiars[0],
        saga.covenants[0],
    )
    assert pl.characters_of(saga, ana) == [leandro]
    assert pl.may_change(saga, ana, leandro)
    assert pl.may_change(saga, ana, lab)
    assert pl.may_change(saga, ana, familiar)
    assert not pl.may_change(saga, ana, alys)
    assert not pl.may_change(saga, ana, covenant)
    assert not pl.may_change(saga, ana, None)  # the saga itself
    ana.covenant_rights = True
    assert pl.may_change(saga, ana, covenant)
    for anyone_in_charge in (hedda, None):  # a storyguide, or the own window
        assert pl.may_change(saga, anyone_in_charge, alys)
        assert pl.may_change(saga, anyone_in_charge, None)


def test_removing_a_player_frees_their_characters():
    saga, ana, _ = _troupe()
    pl.remove(saga, ana)
    assert saga.character("mag1").background.player_ids == []


def test_the_save_guard_takes_back_what_a_player_may_not_change():
    saga, ana, hedda = _troupe()
    before = asdict(saga)
    saga.character("mag1").name = "Leandro the Wise"  # hers
    saga.character("comp1").name = "Alys the Bold"  # not hers
    saga.current_year += 1  # the saga's
    saga.characters.append(Character(id="new1", name="Hugo", type="grog"))
    saga.books.append(Book(id="bk-new", name="Her notes", type="Tractatus"))
    after = asdict(saga)

    kept, refused = pl.guard_changes(ana, before, after)
    names = {c["id"]: c["name"] for c in kept["characters"]}
    assert names == {
        "mag1": "Leandro the Wise",
        "comp1": "Alys",
        "mag_sketch": "Severinus",
    }
    assert kept["current_year"] == before["current_year"]
    assert "bk-new" in {b["id"] for b in kept["books"]}  # books are shared
    assert sorted(refused) == ["characters[comp1]", "characters[new1]", "current_year"]

    # Deleting someone else's character is taken back too.
    after = dict(before)
    after["characters"] = [c for c in before["characters"] if c["id"] != "comp1"]
    kept, refused = pl.guard_changes(ana, before, after)
    assert "comp1" in {c["id"] for c in kept["characters"]}
    assert refused == ["characters[comp1]"]

    assert pl.guard_changes(hedda, before, after) == (after, [])
    assert pl.guard_changes(None, before, after) == (after, [])


def test_the_save_guard_leaves_the_save_s_own_bookkeeping_alone():
    # Saving stamps who saved and with which version: neither is a change
    # the player makes, so neither is taken back or told.
    saga, ana, _hedda = _troupe()
    before = asdict(saga)
    saga.character("mag1").name = "Leandro the Wise"
    after = asdict(saga) | {"saved_by": "Ana", "app_version": "9.9.9"}
    kept, refused = pl.guard_changes(ana, before, after)
    assert refused == []
    assert (kept["saved_by"], kept["app_version"]) == ("Ana", "9.9.9")


def test_what_a_save_took_back_is_named_in_words():
    saga, _ana, _hedda = _troupe()
    before = asdict(saga)
    named = pl.refused_names(
        before,
        ["characters[comp1]", "current_year", "covenants[cov1]", "handouts[gone]"],
    )
    assert named == [
        "Alys",
        "the saga's own settings",
        before["covenants"][0]["name"],
        "a Handout",
    ]


def test_a_part_of_a_record_taken_back_names_the_record():
    # Who plays a character is taken back on its own (_same_players).
    saga, _ana, _hedda = _troupe()
    named = pl.refused_names(asdict(saga), ["characters[comp1].background.player_ids"])
    assert named == ["Alys"]


def test_a_new_record_taken_back_is_named_as_the_player_named_it():
    saga, _ana, _hedda = _troupe()
    before = asdict(saga)
    after = before | {
        "characters": [*before["characters"], {"id": "new1", "name": "Gisela"}]
    }
    assert pl.refused_names(before, ["characters[new1]"], after) == ["Gisela"]


def test_a_whole_save_the_host_refused_is_named_as_the_saga():
    saga, _ana, _hedda = _troupe()
    assert pl.refused_names(asdict(saga), ["saga"]) == ["the saga"]
