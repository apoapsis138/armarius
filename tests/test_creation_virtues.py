"""Taking and dropping Virtues and Flaws in creation (DE pp. 61-63)."""

from __future__ import annotations

import re
import tempfile
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import INFO, bare, made_up_pack, ref, taken_as, writer_on
from creation_kit import (
    ANA,
    LEAST,
    MAKING,
    ON_POINTS,
    SERVED,
    checks_of,
    chooser_fixture,  # noqa: F401
    drop,
    edit,
    everything,
    from_copy,
    held,
    houses_fixture,  # noqa: F401
    path_fixture,  # noqa: F401
    saga_at,
    seed,
    send,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)
from hypothesis import example, given
from hypothesis import strategies as st

import armarius
from armarius.catalog import (
    DE_BOOK,
    Catalog,
    EntryRef,
    Modifier,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Actor,
    Applied,
    ChangeVirtuesAndFlaws,
    ChooseHouse,
    ChooseMythicKind,
    Create,
    Desk,
    DropVirtueOrFlaw,
    FinishCreation,
    FinishSteps,
    Put,
    Refused,
    Result,
    SingleWriter,
    Take,
    TakeVirtueOrFlaw,
)
from armarius.records import (
    AbilityXp,
    CharacterType,
    Grant,
    TakenEntry,
)
from armarius.rules import (
    CHARACTER_CHECKS,
    NO_AURA,
    Check,
    Pick,
    RuleContext,
    check_mythic_kind,
    check_requirements,
    exchange_with_gifts,
    flaw_points,
    gain_notes,
    gain_refusal,
    soak_total,
    take_entry,
    virtue_points,
)
from armarius.store import SagaReader


def test_a_take_or_drop_the_rules_dont_know_is_refused(
    path: Path, request: pytest.FixtureRequest
):
    """DE p. 63: most may be taken only once. One the catalog no longer has
    is kept until a storyguide's edit takes it off."""
    gone = TakenEntry(id="vf_elsewhere", copy_id="gone")
    seed(path, replace(held(path)[0], virtues_and_flaws=(gone,)))
    chooser: SingleWriter = request.getfixturevalue("chooser")
    assert isinstance(
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_tough")), Applied
    )
    before = everything(path)
    change = partial(send, chooser, path, ChangeVirtuesAndFlaws)
    tough = held(path)[0].virtues_and_flaws[-1].copy_id
    large = Take(entry=EntryRef(id="vf_large"))
    with pytest.raises(ValueError, match="which copy"):
        replace(large, exchange=True)
    for refused in (
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_elsewhere")),
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="ab_awareness")),
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="house_flambeau")),
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_tough")),
        send(
            chooser,
            path,
            TakeVirtueOrFlaw,
            entry=ref("vf_berserk", "hide"),
        ),
        drop(chooser, path, "vf_elsewhere"),
        drop(chooser, path, "vf_berserk"),
        drop(chooser, path, "vf_tough", "hide"),
        # Several at once are refused whole, for whichever of them can't be.
        change(),
        change(drops=(tough,), takes=(Take(entry=EntryRef(id="vf_elsewhere")),)),
        change(drops=(tough,), takes=(large, large)),
        change(drops=(tough, tough)),
        change(takes=(large, replace(large, instead_of="gone"))),
        change(takes=(replace(large, instead_of=tough),)),
        change(takes=(replace(large, instead_of="absent", exchange=True),)),
    ):
        assert isinstance(refused, Refused) and refused.reason == "invalid"
        assert "_" not in refused.words
        assert everything(path) == before
    assert isinstance(drop(chooser, path, "vf_tough"), Applied)
    assert held(path)[0].virtues_and_flaws == (gone,)
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()][-2:] == [
            "Tough was taken for Darius.",
            "Tough was dropped from Darius.",
        ]


def test_a_supernatural_entry_keeps_its_realm(
    path: Path, tmp_path: Path, houses: Catalog
):
    """DE p. 64: of one of four realms, the Magic one unless they say or the
    entry does. A Tainted one is always Infernal (DE p. 66)."""
    sort = {"kind": "virtue", "size": "minor", "most_copies": None, "most_alike": None}
    entries = [
        {"id": key, "name": key, "category": category, **sort, **more}
        for key, category, more in (
            ("vf_any", "supernatural", {}),
            ("vf_fey", "supernatural", {"realm": "faerie"}),
            ("vf_sin", "supernatural", {"tainted": True}),
            ("vf_debt", "general", {"tainted": True}),
        )
    ]
    catalog = made_up_pack(tmp_path / "realms", *entries, base=houses)
    kept: list[tuple[str, str | None]] = []

    def realms() -> list[tuple[str, str | None]]:
        return [(t.id, t.realm) for t in held(path)[0].virtues_and_flaws]

    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        for key, asked, given in (
            *(("vf_any", each, each) for each in ("magic", "faerie", "divine")),
            *(("vf_any", "infernal", "infernal"), ("vf_any", None, "magic")),
            *(("vf_fey", None, "faerie"), ("vf_fey", "faerie", "faerie")),
            *(("vf_sin", None, "infernal"), ("vf_debt", None, None)),
        ):
            entry = EntryRef(id=key)
            result = send(writer, path, TakeVirtueOrFlaw, entry=entry, realm=asked)
            assert isinstance(result, Applied)
            kept.append((key, given))
            assert realms() == kept
        before = everything(path)
        now, read = held(path)
        wrong = (
            *(("vf_any", "mundane"), ("vf_any", "")),
            *(("vf_fey", "magic"), ("vf_sin", "divine")),
            *(("vf_debt", "infernal"), ("vf_tough", "magic")),
        )
        for key, asked in wrong:
            entry = EntryRef(id=key)
            result = send(writer, path, TakeVirtueOrFlaw, entry=entry, realm=asked)
            assert isinstance(result, Refused) and result.reason == "invalid"
            assert "_" not in result.words and everything(path) == before
        # A storyguide's edit can choose no more than a take can.
        edits = [
            replace(now, virtues_and_flaws=(TakenEntry(id=key, realm=realm),))
            for key, realm in cast("Any", wrong[2:])
        ]
        for record in edits:
            for asked in (
                Put(actor=Desk(), read=read, record=record, words="Set."),
                Create(actor=Desk(), record=replace(record, id=""), words="Added."),
            ):
                result = writer.submit(asked).result(10)
                assert isinstance(result, Refused) and result.reason == "invalid"
                assert everything(path) == before
        with pytest.raises(ValueError):
            replace(now, spells=(TakenEntry(id="spell_a", realm="magic"),))
        first, *rest = now.virtues_and_flaws
        moved = replace(first, realm="divine")
        added = TakenEntry(id="vf_sin")
        edit(writer, path, virtues_and_flaws=(moved, *rest, added))
        assert realms() == [("vf_any", "divine"), *kept[1:], ("vf_sin", "infernal")]
    # Once the catalog says otherwise, what is saved may stay as it was.
    entries[0]["realm"] = "faerie"
    changed = made_up_pack(tmp_path / "changed", *entries, base=houses)
    with writer_on(path, catalog=changed) as writer:
        edit(writer, path, stamina=1)
        assert realms()[0] == ("vf_any", "divine")


def test_a_picked_supernatural_virtue_is_of_the_realm_they_choose(
    path: Path, tmp_path: Path, houses: Catalog
):
    """DE p. 64: a House, a kind of Mythic Companion and another Virtue leave
    the choice of realm open as taking one directly does."""
    slot = {"key": "gift", "name": "Gift", "kind": "virtue", "size": "major"}
    giver = {"id": "vf_giver", "name": "Giver", "kind": "virtue", "size": "minor"}
    giver |= {"category": "general", "grants": {"slots": [slot]}}
    catalog = made_up_pack(tmp_path / "giver", giver, base=houses)

    def sight() -> TakenEntry:
        (one,) = (t for t in held(path)[0].virtues_and_flaws if t.id == "vf_sight")
        return one

    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        for kind, choice, command, chosen in (
            ("magus", "major_virtue", ChooseHouse, {"house": "house_ex_miscellanea"}),
            ("Mythic Companion", "supernatural_virtue", ChooseMythicKind)
            + ({"kind": "kind_spirit_votary"},),
            ("companion", "gift", TakeVirtueOrFlaw)
            + ({"entry": EntryRef(id="vf_giver")},),
        ):

            def choose(
                realm: Any,
                entry: str = "vf_sight",
                command: Any = command,
                choice: str = choice,
                chosen: dict[str, Any] = chosen,
            ) -> Result:
                pick = Pick(choice=choice, entry=EntryRef(id=entry), realm=realm)
                return send(writer, path, command, picks=(pick,), **chosen)

            edit(writer, path, type=kind, virtues_and_flaws=(), house=None)
            edit(writer, path, mythic_kind=None)
            before = everything(path)
            for realm, entry in (
                *(("mundane", "vf_sight"), ("", "vf_sight"), ("magic", "vf_weak")),
                *(("magic", "vf_elsewhere"),),
            ):
                refused = choose(realm, entry)
                assert isinstance(refused, Refused) and refused.reason == "invalid"
                assert "_" not in refused.words and everything(path) == before
            assert isinstance(choose("faerie"), Applied) and sight().realm == "faerie"
            if command is TakeVirtueOrFlaw:
                continue
            # Chosen again, it is the same copy, of another realm only if asked.
            copy = sight().copy_id
            for realm, now in (("divine", "divine"), (None, "divine")):
                assert isinstance(choose(realm), Applied)
                assert (sight().copy_id, sight().realm) == (copy, now)

        # One they paid for and a House then gives them is asked of the same way.
        for realm, now in ((None, "faerie"), ("infernal", "infernal")):
            paid = TakenEntry(id="vf_sight", realm="faerie")
            edit(writer, path, type="magus", virtues_and_flaws=(paid,), house=None)
            pick = Pick(
                choice="major_virtue", entry=EntryRef(id="vf_sight"), realm=realm
            )
            house = "house_ex_miscellanea"
            result = send(writer, path, ChooseHouse, house=house, picks=(pick,))
            assert isinstance(result, Applied)
            assert sight().grant and sight().realm == now

    # One of no realm has the one it is taken with, once a pack says it has one.
    gleam = {**giver, "id": "vf_gleam", "size": "major", "grants": {}}
    for category, now in (("general", None), ("supernatural", "magic")):
        entry = {**gleam, "category": category}
        changed = made_up_pack(tmp_path / category, entry, base=houses)
        with writer_on(path, catalog=changed) as writer:
            writer.admit("ana", "player")
            picks = (Pick(choice="major_virtue", entry=EntryRef(id="vf_gleam")),)
            house = "house_ex_miscellanea"
            result = send(writer, path, ChooseHouse, house=house, picks=picks)
            assert isinstance(result, Applied)
            taken = [t for t in held(path)[0].virtues_and_flaws if t.id == "vf_gleam"]
            assert [t.realm for t in taken] == [now]


ONCE_EACH = "only once for each choice."


@pytest.mark.parametrize(
    ("limits", "tries"),
    [
        ({}, {"Creo": "", "Vim": "only once."}),
        (
            {"most_copies": 2},
            {"Creo": "", "creo": ONCE_EACH, "Vim": "", "Ignem": "only 2 times."},
        ),
        (
            {"most_copies": 2, "most_alike": 2},
            {"Creo": "", "creo": "", "Vim": "only 2 times."},
        ),
        (
            {"most_copies": None},
            {"Magic Theory": "", "magic  theory": ONCE_EACH, "Vim": "", "Ignem": ""},
        ),
        (
            {"most_copies": None, "most_alike": 2},
            {"Creo": "", "creo": "", "CREO": "only 2 times for each choice."}
            | {"Vim": ""},
        ),
        (
            {"most_copies": None, "most_alike": None},
            {"Creo": "", "creo": "", "CREO": "", "Vim": ""},
        ),
    ],
)
def test_one_is_taken_as_often_as_its_entry_says_and_no_more(
    path: Path, tmp_path: Path, limits: dict[str, int | None], tries: dict[str, str]
):
    """DE p. 63: once unless it says otherwise, as pp. 69, 83, 86, 105 and 152
    do. A copy past that, put there by an edit, neither counts nor takes the
    room of one that would."""
    folder = tmp_path / "fond"
    fond: dict[str, object] = {
        "id": "vf_fond",
        "name": "Fond of {thing}",
        "blanks": [{"name": "thing", "kind": "words"}],
        "kind": "virtue",
        "size": "minor",
        "category": "general",
        "modifiers": [{"total": "soak", "amount": 1}],
        **limits,
    }
    catalog = made_up_pack(folder, fond)
    every = [taken_as("vf_fond", value) for value in tries]
    taken = [value for value, words in tries.items() if not words]

    def counted() -> list[str]:
        context = RuleContext(
            saga=INFO, character=held(path)[0], place=NO_AURA, catalog=catalog
        )
        lines = soak_total(context).lines
        return [line.label for line in lines if line.source_id == "vf_fond"]

    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        for value, words in tries.items():
            before = everything(path)
            entry = ref("vf_fond", value)
            result = send(writer, path, TakeVirtueOrFlaw, entry=entry)
            if not words:
                assert isinstance(result, Applied)
                continue
            assert isinstance(result, Refused) and result.reason == "invalid"
            assert result.words.endswith(f" {words}") and "_" not in result.words
            assert everything(path) == before
        edit(writer, path, virtues_and_flaws=tuple(every), stamina=0)
        assert counted() == [f"Fond of {value}" for value in taken]

        last = taken[-1]
        there = tuple(every[: list(tries).index(last)])
        edit(writer, path, virtues_and_flaws=there)
        again = send(writer, path, TakeVirtueOrFlaw, entry=ref("vf_fond", last))
        assert isinstance(again, Applied)
        assert counted() == [f"Fond of {value}" for value in taken]
        assert isinstance(drop(writer, path, "vf_fond", last), Applied)
        assert bare(held(path)[0].virtues_and_flaws) == there


def test_one_taken_in_play_says_how_it_was_gained(path: Path, writer: SingleWriter):
    """DE p. 272: what is gained after creation counts at once."""
    edit(writer, path, stamina=1)
    assert isinstance(
        send(writer, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_berserk")), Applied
    )
    unchecked = FinishSteps[RuleContext](checks=())
    assert isinstance(send(writer, path, FinishCreation, steps=unchecked), Applied)
    assert isinstance(
        send(writer, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_tough")), Refused
    )
    result = send(
        writer, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_tough"), actor=Desk()
    )
    assert isinstance(result, Applied) and result.checks == ()
    now, _ = held(path)
    berserk, tough = now.virtues_and_flaws
    assert berserk.grant is None
    assert tough.grant and (tough.grant.gained, tough.grant.page) == (
        "gained In Play",
        272,
    )
    context = RuleContext(
        saga=INFO, character=now, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert soak_total(context).total == 1 + 3
    # One chosen wrongly is exchanged as it was gained, in its own place, by
    # whichever step (Grogs p. 61), even where a damaged save has a bare copy.
    bare_after = replace(now, virtues_and_flaws=(berserk, tough, bare((tough,))[0]))
    for state in ("In Play", "In Creation"):
        then = replace(context, character=replace(bare_after, play_state=state))
        large = EntryRef(id="vf_large")
        for copy, grant in ((berserk, None), (tough, tough.grant)):
            after = exchange_with_gifts(then, copy.copy_id, large)
            entries = [each.id for each in after.virtues_and_flaws]
            at = entries.index("vf_large")
            assert entries[2:] == ["vf_tough"] and at == (copy is tough)
            assert after.virtues_and_flaws[at].grant == grant
            assert after.play_state == state
    # What the books say of it: DE p. 63 and Grogs pp. 61-63.
    house = Grant(by="house_tremere", reason="House", book=DE_BOOK, page=46)
    knight = TakenEntry(id="vf_knight")
    for kind, own, gained, refusal, notes in (
        ("companion", "vf_major_ambitious", "vf_major_ambitious", "(DE p. 63)", "62"),
        ("companion", knight, "vf_landed_noble", "replaces the old one", ""),
        ("companion", replace(knight, grant=house), "vf_landed_noble", "", "Knight"),
        ("grog", "vf_tough", "vf_landed_noble", "", "cautious, unless"),
        ("grog", "vf_visions", "vf_visions", "", "a Story Flaw unless it's"),
        ("companion", "vf_visions", "vf_visions", "", "a Story Flaw already"),
        ("grog", "vf_minor_ambitious", "vf_minor_ambitious", "", "no more than 1 (DE"),
    ):
        own = own if isinstance(own, TakenEntry) else TakenEntry(id=own)
        theirs = replace(now, type=kind, virtues_and_flaws=(own,))
        then, entry = replace(context, character=theirs), context.catalog.get(gained)
        assert isinstance(entry, VirtueOrFlaw)
        said = gain_refusal(then, entry, EntryRef(id=gained))
        assert refusal in said and bool(refusal) == bool(said)
        assert notes in " ".join(gain_notes(then, entry, EntryRef(id=gained)))
    # What gives it may say how instead.
    by = Grant(gained="gained in Twilight", reason="Twilight", book=DE_BOOK, page=230)
    given = take_entry(context, EntryRef(id="vf_redcap"), by)
    assert given.virtues_and_flaws[-1].grant == by
    # A giver the catalog has may name one it hasn't yet, and no other may.
    awaited = EntryRef(id="vf_awaited")
    from_redcap = replace(by, by="vf_redcap")
    given = take_entry(context, awaited, from_redcap)
    assert given.virtues_and_flaws[-1].grant == from_redcap
    with pytest.raises(ValueError, match="no such Virtue or Flaw"):
        take_entry(context, awaited, replace(by, by="vf_nobody"))
    # Of copies alike, the one named goes, whatever gave it and wherever it is.
    alike = replace(tough, copy_id="")
    three = tuple(replace(alike, grant=each) for each in (None, house, tough.grant))
    edit(writer, path, virtues_and_flaws=three)
    for at in (1, 1, 0):
        copies = list(held(path)[0].virtues_and_flaws)
        named = copies.pop(at)
        asked = DropVirtueOrFlaw(
            actor=Desk(),
            read=held(path)[1],
            character_id="ch",
            copy_id=named.copy_id,
        )
        assert isinstance(writer.submit(asked).result(10), Applied)
        assert held(path)[0].virtues_and_flaws == tuple(copies)


def test_a_copy_dropped_takes_with_it_all_it_gave_and_what_that_gave(
    path: Path, chooser: SingleWriter
):
    """By the Command, by a storyguide's edit, or by leaving the House that
    gave the first of them. What they earned themselves stays."""
    chooser.close()
    bjornaer = Grant(
        by="house_bjornaer", by_house=True, reason="House", book=DE_BOOK, page=45
    )
    chain = (
        TakenEntry(id="vf_tough", copy_id="first", grant=bjornaer),
        TakenEntry(id="vf_quiet", copy_id="own"),
        # Held before what gave it, and two that gave each other.
        TakenEntry(id="vf_sight", copy_id="third", grant=from_copy("second")),
        TakenEntry(id="vf_scholar", copy_id="second", grant=from_copy("first")),
        TakenEntry(id="vf_slip", copy_id="loop", grant=from_copy("round")),
        TakenEntry(id="vf_glow", copy_id="round", grant=from_copy("loop")),
    )
    third, own = from_copy("third"), from_copy("own")
    learnt = AbilityXp(id="ab_awareness", xp=20, granted_xp=5, grants=(third,))
    only_given = AbilityXp(id="ab_swim", xp=5, granted_xp=5, grants=(third,))
    twice = AbilityXp(id="ab_ride", xp=5, granted_xp=5, grants=(third, own))
    held_all = replace(
        held(path)[0],
        type="magus",
        house="house_bjornaer",
        virtues_and_flaws=chain,
        abilities=(learnt, only_given, twice),
        spells=(TakenEntry(id="spell_pilum_of_fire", grant=third),),
    )

    def dropped(writer: SingleWriter) -> Result:
        return drop(writer, path, "vf_tough")

    def edited(writer: SingleWriter) -> Result:
        now, read = held(path)
        left = replace(now, virtues_and_flaws=now.virtues_and_flaws[1:])
        asked = Put(actor=Desk(), read=read, record=left, words="Set.")
        return writer.submit(asked).result(10)

    def left_house(writer: SingleWriter) -> Result:
        return send(writer, path, ChooseHouse, house=None)

    for goes in (dropped, edited, left_house):
        seed(path, held_all)
        with writer_on(path) as writer:
            writer.admit("ana", "player")
            assert isinstance(goes(writer), Applied)
        now, _ = held(path)
        assert [t.copy_id for t in now.virtues_and_flaws] == [*("own", "loop", "round")]
        assert now.abilities == (
            replace(learnt, xp=15, granted_xp=0, grants=()),
            replace(twice, grants=(own,)),
        )
        assert now.spells == ()
    with writer_on(path) as writer:
        own_copy, loop, _ = held(path)[0].virtues_and_flaws
        edit(writer, path, virtues_and_flaws=(own_copy, loop))
    assert [t.copy_id for t in held(path)[0].virtues_and_flaws] == ["own"]


def test_an_edit_makes_up_no_copy_id_and_moves_none(path: Path, chooser: SingleWriter):
    """A storyguide's edit may add and drop what is held, and the writer alone
    says which copy is which."""
    edit(chooser, path, virtues_and_flaws=(TakenEntry(id="vf_tough"),))
    now, read = held(path)
    (tough,) = now.virtues_and_flaws
    assert tough.copy_id
    before = everything(path)
    new = replace(now, id="", virtues_and_flaws=(tough,))
    refused = [chooser.submit(Create(actor=Desk(), record=new, words="Added."))]
    for entries in (
        (tough, TakenEntry(id="vf_sight", copy_id="made_up")),
        (replace(tough, id="vf_sight"),),
        (tough, TakenEntry(id="vf_sight", grant=from_copy("made_up"))),
        (TakenEntry(id="vf_sight", grant=from_copy(tough.copy_id)),),
        # The copy named is of another entry.
        (tough, TakenEntry(id="vf_sight", grant=from_copy(tough.copy_id, "vf_quiet"))),
    ):
        record = replace(now, virtues_and_flaws=entries)
        asked = Put(actor=Desk(), read=read, record=record, words="Set.")
        refused.append(chooser.submit(asked))
    for each in refused:
        result = each.result(10)
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "made_up" not in result.words
    assert everything(path) == before

    given = TakenEntry(id="vf_sight", grant=from_copy(tough.copy_id))
    marked = replace(tough, grant=Grant(reason="Ours", book="House Rules", page=9))
    edit(chooser, path, virtues_and_flaws=(marked, given))
    first, second = held(path)[0].virtues_and_flaws
    assert first == marked
    assert second == replace(given, copy_id=second.copy_id, realm="magic")
    assert second.copy_id not in ("", tough.copy_id)

    # A mark saved with no such copy lets no other be added, nor moves to
    # another, and nor does one that goes in the same edit.
    chooser.close()
    stray = from_copy("lost")
    lost = TakenEntry(id="vf_quiet", detail="x", copy_id="kept", grant=stray)
    lore = AbilityXp(
        id="ab_area_lore", detail="Normandy", xp=5, granted_xp=5, grants=(stray,)
    )
    # One id may be both a spell and an Ability only where the save is damaged.
    spell = TakenEntry(id="ab_area_lore", detail="Provence", grant=stray)
    seed(
        path,
        replace(
            now,
            virtues_and_flaws=(first, second, lost),
            abilities=(lore,),
            spells=(spell,),
        ),
    )
    before = everything(path)
    now, read = held(path)
    of_second = from_copy(second.copy_id, "vf_sight")
    with writer_on(path) as writer:
        for changed in (
            {"virtues_and_flaws": (first, second, lost, replace(lost, copy_id=""))},
            {"virtues_and_flaws": (first, second, replace(lost, copy_id=""))},
            {
                "virtues_and_flaws": (
                    *(second, lost),
                    TakenEntry(id="vf_slip", grant=of_second),
                )
            },
            {"abilities": (replace(lore, detail="Rhine"),)},
            {"abilities": (lore, replace(lore, detail="Provence")), "spells": ()},
        ):
            asked = Put(
                actor=Desk(), read=read, record=replace(now, **changed), words="Set."
            )
            result = writer.submit(asked).result(10)
            assert isinstance(result, Refused) and result.reason == "invalid"
            assert everything(path) == before
        edit(writer, path, virtues_and_flaws=(first, second, replace(lost, detail="")))


def test_a_state_is_entered_only_while_something_they_go_on_holding_offers_it(
    path: Path, chooser: SingleWriter
):
    """DE p. 72. A player says it of their own character, and an edit that
    drops what gave the Virtue that offers it can't say it too."""

    def say(actor: Actor, **changed: Any) -> Result:
        now, read = held(path)
        record = replace(now, **changed)
        asked = Put(actor=actor, read=read, record=record, words="Set.")
        return chooser.submit(asked).result(10)

    before = everything(path)
    refused = say(ANA, states=("berserk",))
    assert isinstance(refused, Refused) and refused.reason == "invalid"
    assert "berserk" not in refused.words
    assert everything(path) == before

    edit(chooser, path, virtues_and_flaws=(TakenEntry(id="vf_tough"),))
    (tough,) = held(path)[0].virtues_and_flaws
    given = TakenEntry(id="vf_berserk", grant=from_copy(tough.copy_id))
    edit(chooser, path, virtues_and_flaws=(tough, given))
    berserk = held(path)[0].virtues_and_flaws[1]
    before = everything(path)
    refused = say(Desk(), states=("berserk",), virtues_and_flaws=(berserk,))
    assert isinstance(refused, Refused) and refused.reason == "invalid"
    assert everything(path) == before
    for states in (("berserk",), ()):
        assert isinstance(say(ANA, states=states), Applied)
        assert held(path)[0].states == states


def test_a_held_copy_and_what_it_gave_are_told_apart():
    """Two copies never share an id, a spell has none, and a mark names one
    giver by its entry too."""
    tough = TakenEntry(id="vf_tough", copy_id="one")
    for held_twice in (
        {"virtues_and_flaws": (tough, replace(tough, id="vf_quiet"))},
        {"spells": (TakenEntry(id="spell_pilum_of_fire", copy_id="one"),)},
    ):
        with pytest.raises(ValueError, match="copy id"):
            replace(MAKING, **held_twice)
    mark = from_copy("one")
    for wrong in ({"by": ""}, {"by_house": True}, {"by_kind": True}):
        with pytest.raises(ValueError, match="giver|not two"):
            replace(mark, **wrong)


#: House rules by what each is: its kind, size, category and whether it may
#: be taken again.
SORTS: dict[str, tuple[str, str, str, bool]] = {
    "vf_small": ("virtue", "minor", "general", True),
    "vf_great": ("virtue", "major", "general", True),
    "vf_once": ("virtue", "minor", "general", False),
    "vf_slight": ("flaw", "minor", "general", True),
    "vf_grave": ("flaw", "major", "general", True),
    "vf_rank": ("virtue", "free", "social_status", False),
    "vf_magic": ("flaw", "minor", "hermetic", False),
    "vf_gift": ("virtue", "free", "special", False),
    "vf_noble": ("virtue", "free", "general", False),
    "vf_seer": ("virtue", "free", "mythic_companion", False),
}


#: DE p. 63, copied here so a slip in the app's shows: the most points of Flaws,
#: the most Minor Flaws, what each point pays for and the most they pay for.
LIMITS: dict[CharacterType, tuple[int, int | None, int, int]] = {
    "grog": (3, None, 1, 3),
    "companion": (10, 5, 1, 10),
    "Mythic Companion": (10, 5, 2, 20),
    "magus": (10, 5, 1, 10),
}


WORTH = {"free": 0, "minor": 1, "major": 3}


#: What finishing asks, but for the kind a Mythic Companion must choose and what
#: each type must hold.
OF_NO_KIND = FinishSteps(
    checks=tuple(
        check
        for check in CHARACTER_CHECKS
        if check not in (check_mythic_kind, check_requirements)
    )
)


GAINED = Grant(gained="gained in Twilight", reason="Twilight", book=DE_BOOK, page=230)


NO_GROGS = {
    "condition": {
        "kind": "not",
        "condition": {"kind": "character_type", "type": "grog"},
    }
}


@pytest.fixture(scope="module")
def sorts(tmp_path_factory: pytest.TempPathFactory) -> Catalog:
    entries: list[dict[str, object]] = [
        {"id": key, "name": key, "kind": kind, "size": size}
        | {"category": category}
        | ({"most_copies": None, "most_alike": None} if again else {})
        | ({"requires": [NO_GROGS]} if key == "vf_noble" else {})
        for key, (kind, size, category, again) in SORTS.items()
    ]
    entries.append({"id": "house_plain", "kind": "house", "name": "Plain"})
    folder = tmp_path_factory.mktemp("sorts")
    return made_up_pack(folder, *entries, base=load_definitive_edition())


def broken_limits(kind: CharacterType, taken: tuple[TakenEntry, ...]) -> set[str]:
    """The steps at which what they hold is more than the book allows."""
    counted: list[str] = []
    for each in taken:
        again = SORTS[each.id][3]
        if not each.grant and (again or each.id not in counted):
            counted.append(each.id)
    most, most_minor, rate, ceiling = LIMITS[kind]
    flaws = [SORTS[key][1] for key in counted if SORTS[key][0] == "flaw"]
    virtues = [SORTS[key][1] for key in counted if SORTS[key][0] == "virtue"]
    gained = sum(WORTH[size] for size in flaws)
    spent = sum(WORTH[size] for size in virtues)
    minor = flaws.count("minor")
    broken: set[str] = set()
    if gained > most or (most_minor is not None and minor > most_minor):
        broken.add("Flaws")
    if spent > min(gained * rate, ceiling):
        broken.add("Virtues")
    barred = {"vf_great", "vf_grave", "vf_magic", "vf_gift", "vf_noble"}
    if kind == "grog" and barred.intersection(counted):
        broken.add("Virtues and Flaws for their type")
    return broken


def put_entries(
    writer: SingleWriter, path: Path, actor: Actor, entries: tuple[TakenEntry, ...]
) -> Result:
    now, read = held(path)
    edited = replace(now, virtues_and_flaws=entries)
    asked = Put(actor=actor, read=read, record=edited, words="Set.")
    return writer.submit(asked).result(10)


def marked(checks: tuple[Check, ...]) -> set[str]:
    """The steps on Virtues and Flaws marked as broken, out of all of them."""
    on_points = {c.step: c.mark for c in checks if c.step in ON_POINTS}
    assert tuple(on_points) == ON_POINTS and "○" not in on_points.values()
    return {step for step, mark in on_points.items() if mark == "✘"}


@pytest.mark.parametrize(
    ("kind", "taken", "broken", "words"),
    [
        ("grog", "3 slight 3 small rank", "", ""),
        ("grog", "4 slight", "Flaws", "1 point of Flaws too many. 3 points left"),
        ("grog", "slight great", "Virtues type", "Not for their type: vf_great."),
        ("grog", "grave", "type", "Not for their type: vf_grave."),
        ("grog", "magic", "type", "Not for their type: vf_magic."),
        ("grog", "gift", "type", "Not for their type: vf_gift."),
        ("grog", "noble", "type", "Not for their type: vf_noble."),
        ("companion", "slight 3 grave 3 great small gift noble", "", ""),
        ("companion", "2 slight 3 grave", "Flaws", "1 point of Flaws too many. 10"),
        ("companion", "5 slight rank", "", ""),
        ("companion", "6 slight", "Flaws", "6 Minor Flaws, and no more than 5"),
        ("companion", "slight 2 small", "Virtues", "1 point of Virtues their Flaws"),
        ("companion", "slight 3 grave 2 small 3 great", "Virtues", "1 point more than"),
        ("Mythic Companion", "slight 3 grave 6 great 2 small seer", "", ""),
        ("Mythic Companion", "grave 7 small", "Virtues", "1 point of Virtues their"),
        ("Mythic Companion", "slight 3 grave 7 great", "Virtues", "1 point more than"),
        ("Mythic Companion", "6 slight", "Flaws", "6 Minor Flaws"),
        ("Mythic Companion", "4 grave", "Flaws", "2 points of Flaws too many. 20"),
        ("magus", "slight 3 grave 3 great small gift", "", ""),
        ("magus", "6 slight", "Flaws", "6 Minor Flaws"),
        ("magus", "4 grave", "Flaws", "2 points of Flaws too many. 10 points left"),
        ("magus", "magic 2 small", "Virtues", "1 point of Virtues their Flaws"),
    ],
)
def test_a_limit_the_book_sets_on_a_type_is_marked_where_it_is_broken(
    path: Path,
    strict: bool,
    sorts: Catalog,
    kind: CharacterType,
    taken: str,
    broken: str,
    words: str,
):
    """DE pp. 61-63. One is taken by the Command and the rest are there
    already. The limit itself is no more than allowed."""
    entries: list[TakenEntry] = []
    count = 1
    for word in taken.split():
        if word.isdecimal():
            count = int(word)
        else:
            entries += [TakenEntry(id=f"vf_{word}")] * count
            count = 1
    with writer_on(path, catalog=sorts) as writer:
        writer.admit("ana", "player")
        steps = {step.split()[-1]: step for step in ON_POINTS}
        expected = {steps[word] for word in broken.split()}
        assert broken_limits(kind, tuple(entries)) == expected
        *there, last = entries
        edit(
            writer,
            path,
            type=kind,
            house="house_plain" if kind == "magus" else None,
            year_of_birth=SERVED,
            stamina=1,
            abilities=LEAST,
            virtues_and_flaws=tuple(there),
        )
        result = send(writer, path, TakeVirtueOrFlaw, entry=EntryRef(id=last.id))
        assert isinstance(result, Applied) and marked(result.checks) == expected
        assert words in " ".join(check.words for check in result.checks)
        pages = {c.citation.page for c in result.checks if c.step in ON_POINTS}
        assert pages == {63}
        before = everything(path)
        finished = send(writer, path, FinishCreation, steps=OF_NO_KIND)
    assert isinstance(finished, Refused if strict and expected else Applied)
    assert marked(finished.checks) == expected
    assert (everything(path) == before) == (strict and bool(expected))


_ENTRY = st.sampled_from(tuple(SORTS))


_HELD = st.builds(TakenEntry, id=_ENTRY, grant=st.sampled_from((None, None, GAINED)))


_CHANGE = st.one_of(
    st.tuples(st.just("takes"), st.lists(st.builds(TakenEntry, id=_ENTRY), min_size=1)),
    st.tuples(st.just("drops"), st.lists(_HELD, min_size=1, max_size=1)),
    st.tuples(st.sampled_from(("edits", "rules")), st.lists(_HELD, max_size=14)),
)


@example(
    steps=[("rules", [TakenEntry(id="vf_rank"), TakenEntry(id="vf_rank")])],
    kind="grog",
    strict=True,
)
@given(
    steps=st.lists(_CHANGE, max_size=5),
    kind=st.sampled_from(tuple(LIMITS)),
    strict=st.booleans(),
)
def test_every_broken_limit_is_marked_and_a_strict_saga_holds_it_back(
    sorts: Catalog,
    steps: list[tuple[str, list[TakenEntry]]],
    kind: CharacterType,
    strict: bool,
):
    """Taking and dropping by the player, their plain edit, which is refused if
    it changes anything, and a storyguide's edit by hand, which isn't."""
    with tempfile.TemporaryDirectory() as folder:
        path = saga_at(Path(folder), strict=strict)
        with writer_on(path, catalog=sorts) as writer:
            writer.admit("ana", "player")
            own = {"type": kind, "house": "house_plain" if kind == "magus" else None}
            edit(writer, path, **own, year_of_birth=SERVED, stamina=1, abilities=LEAST)
            for who, entries in steps:
                before, now = everything(path), held(path)[0].virtues_and_flaws
                if who in ("edits", "rules"):
                    listed = tuple(entries)
                    actor = ANA if who == "edits" else Desk()
                    result = put_entries(writer, path, actor, listed)
                    lands = who == "rules" or listed == now == ()
                    assert isinstance(result, Applied if lands else Refused)
                    if not lands:
                        assert everything(path) == before
                    after = held(path)[0].virtues_and_flaws
                    assert marked(checks_of(writer, path)) == broken_limits(kind, after)
                    continue
                for each in entries:
                    before, now = everything(path), held(path)[0].virtues_and_flaws
                    has = any(one.id == each.id for one in now)
                    if who == "takes":
                        result = send(
                            writer, path, TakeVirtueOrFlaw, entry=EntryRef(id=each.id)
                        )
                        lands = SORTS[each.id][3] or not has
                    else:
                        result = drop(writer, path, each.id)
                        lands = has
                    assert isinstance(result, Applied if lands else Refused)
                    after = held(path)[0].virtues_and_flaws
                    if lands:
                        assert len(after) - len(now) == (1 if who == "takes" else -1)
                        assert isinstance(result, Applied)
                        assert marked(result.checks) == broken_limits(kind, after)
                    else:
                        assert everything(path) == before

            now, _ = held(path)
            broken, before = (
                broken_limits(kind, now.virtues_and_flaws),
                everything(path),
            )
            creation_ids = [each.id for each in now.virtues_and_flaws if not each.grant]
            repeated_single = any(
                not SORTS[key][3] and creation_ids.count(key) > 1
                for key in set(creation_ids)
            )
            result = send(writer, path, FinishCreation, steps=OF_NO_KIND)
            assert isinstance(result, Applied | Refused)
            assert marked(result.checks) == broken
            if strict and (broken or repeated_single):
                assert isinstance(result, Refused)
                assert everything(path) == before
            else:
                assert isinstance(result, Applied)
                assert held(path)[0] == replace(now, play_state="In Play")


def test_what_was_free_or_gained_later_is_outside_the_points(sorts: Catalog):
    """DE p. 63: a House's Virtue needs no Flaw. DE p. 272: what is gained
    after creation was never bought. One the catalog lacks can't be priced."""
    house = Grant(
        by="house_plain", by_house=True, reason="House Plain", book="Ours", page=12
    )
    entries = (
        TakenEntry(id="vf_grave"),
        *(TakenEntry(id="vf_slight", grant=house) for _ in range(6)),
        TakenEntry(id="vf_great", grant=house),
        TakenEntry(id="vf_great", grant=GAINED),
        TakenEntry(id="vf_grave", grant=GAINED),
        TakenEntry(id="vf_later", grant=GAINED),
        TakenEntry(id="vf_given", grant=house),
        TakenEntry(id="vf_rank"),
        TakenEntry(id="vf_small", grant=replace(house, by="vf_rank", by_house=False)),
    )
    character = replace(MAKING, type="companion", virtues_and_flaws=entries)
    context = RuleContext(saga=INFO, character=character, place=NO_AURA, catalog=sorts)
    flaws, virtues = flaw_points(context), virtue_points(context)
    assert flaws and virtues
    assert [
        (line.label, line.amount, line.citation.book, line.citation.page)
        for line in (*flaws.lines, *virtues.lines)
    ] == [
        ("Points of Flaws a Companion may take", 10, DE_BOOK, 63),
        ("vf_grave", -3, "House Rules", 9),
        *([("vf_slight (free, House Plain)", 0, "Ours", 12)] * 6),
        ("Points of Virtues their Flaws pay for", 3, DE_BOOK, 63),
        ("vf_great (free, House Plain)", 0, "Ours", 12),
        ("vf_rank (free)", 0, "House Rules", 9),
        ("vf_small", -1, "House Rules", 9),
    ]
    assert flaws.unknown == virtues.unknown == ("vf_given",)

    def standing_now(entries: tuple[TakenEntry, ...]) -> list[tuple[str, str]]:
        now = replace(context, character=replace(character, virtues_and_flaws=entries))
        checks = FinishSteps(checks=CHARACTER_CHECKS).check(now)
        return [(check.mark, check.words) for check in checks if check.budget][:2]

    assert standing_now(entries) == [
        ("✔", "Room for 7 points more."),
        ("☞", "2 points left to spend."),
    ]
    # One of their own that can't be priced is advice, and isn't named.
    uncounted = "Something the catalog doesn't have isn't counted."
    assert standing_now((*entries, TakenEntry(id="vf_lost"))) == [
        ("☞", f"Room for 7 points more. {uncounted}"),
        ("☞", f"2 points left to spend. {uncounted}"),
    ]
    # An entry of the catalog's may change the points itself, by its data.
    rank = sorts.entries["vf_rank"]
    assert isinstance(rank, VirtueOrFlaw)
    more = replace(rank, modifiers=(Modifier(total="virtue_points", amount=2),))
    raised = replace(context, catalog=Catalog({**sorts.entries, "vf_rank": more}))
    points = virtue_points(raised)
    assert points and points.total == virtues.total + 2
    # A catalog that says nothing of their type has nothing to check them by.
    bare = replace(context, catalog=Catalog({"vf_grave": sorts.entries["vf_grave"]}))
    assert (flaw_points(bare), virtue_points(bare)) == (None, None)
    steps = {c.step for c in FinishSteps(checks=CHARACTER_CHECKS).check(bare)}
    assert steps.isdisjoint(ON_POINTS)


def test_nothing_else_writes_what_a_character_holds():
    """Every Command takes and drops through `rules/taking.py`. A plain edit
    carries the whole record, so it names no field."""
    writes = re.compile(
        r"""\bTakenEntry\(|\bvirtues_and_flaws\s*=[^=]|["']virtues_and_flaws["'](?!: F)"""
    )
    package = Path(armarius.__file__).parent
    found = {
        path.relative_to(package).as_posix()
        for folder in ("commands", "remote", "rules", "seats", "store")
        for path in (package / folder).rglob("*.py")
        if writes.search(path.read_text("utf-8"))
    }
    # A save from before copies had ids is given them as it opens.
    assert found == {"rules/taking.py", "store/schema.py"}
