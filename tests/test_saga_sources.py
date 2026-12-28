"""Saga sources: a Content pack copied into a saga, and in or out of play."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on
from sources_kit import CITED, FEN_LORE, MARSH_BORN, damage, pack

from armarius import port
from armarius.catalog import (
    Ability,
    Catalog,
    NotApplied,
    VirtueOrFlaw,
    copies_held,
    held_by,
    holders,
    load_definitive_edition,
    load_pack,
    problem_of,
    read_pack,
    saga_catalog,
    source_entries,
)
from armarius.commands import (
    AddEmptySource,
    AddSource,
    AdvanceSeason,
    Applied,
    Command,
    Desk,
    DropVirtueOrFlaw,
    EditSource,
    NeedsConfirmation,
    Put,
    RecordsRead,
    Refused,
    RemoveSource,
    ReplaceSource,
    Result,
    Seat,
    SingleWriter,
    SwitchSource,
    UndoSeason,
    WholeSaga,
)
from armarius.port import (
    PackForm,
    PageView,
    RemoveSourceForm,
    SheetView,
    SwitchSourceForm,
    Told,
    character_sheet,
    character_worksheet,
    saga_content_view,
    saga_view,
)
from armarius.records import AbilityXp, Character, Chosen, SagaSource, TakenEntry
from armarius.rules import (
    Place,
    RuleContext,
    check_house,
    check_mythic_kind,
    points_held,
    soak_total,
)
from armarius.seats import DESKTOP, Role, Viewer
from armarius.store import (
    InvalidRecord,
    SagaReader,
    SagaStore,
    export_saga,
    import_saga,
    sources,
)


def bring_in(
    writer: SingleWriter,
    folder: Path,
    abbreviation: str = "PP",
    title: str = "Practice Pack",
) -> str:
    """The new source's id."""
    read = read_pack(folder)
    done = answer(
        writer,
        AddSource(
            actor=Desk(),
            prefix=read.info.name,
            abbreviation=abbreviation,
            title=title,
            entries=source_entries(read),
        ),
    )
    assert isinstance(done, Applied), done
    with SagaReader.open(folder.parent / "Durenmar.armarius") as saga:
        return saga.saga_sources()[-1].id


def answer(writer: SingleWriter, command: Command | UndoSeason) -> Result:
    return writer.submit(command).result(timeout=10)


def played(writer: SingleWriter, path: Path) -> Catalog:
    """What the saga is played by now."""
    with SagaReader.open(path) as saga:
        return writer.catalog_for(saga)


def test_a_source_changes_the_open_sagas_catalog_as_it_is_switched(
    tmp_path: Path, path: Path
):
    fen_with_notes = {
        **FEN_LORE,
        "not_applied": [
            {
                "effect": "Navigating mist by taste",
                "moment": "Roll at the table",
                "rules": "Abilities",
            }
        ],
    }
    folder = pack(tmp_path, {**MARSH_BORN, "verified": True}, fen_with_notes)
    with writer_on(path) as writer:
        books = played(writer, path)
        told = load_pack(folder, base=books).entries["practice:marsh_born"]
        assert not told.citation.verified  # whatever its author says of it
        seen: list[bool] = []
        writer.on_change(
            lambda _: seen.append("practice:fen_lore" in played(writer, path))
        )

        source = bring_in(writer, folder)
        for child in folder.iterdir():
            child.unlink()
        with SagaReader.open(path) as saga, saga.snapshot():
            loaded_fen = writer.catalog_for(saga).get("practice:fen_lore")
            assert isinstance(loaded_fen, Ability)
            assert loaded_fen.not_applied == (
                NotApplied(
                    effect="Navigating mist by taste",
                    moment="Roll at the table",
                    rules="Abilities",
                ),
            )
            for on in (False, True, False, True, False):
                switch = SwitchSource(actor=Desk(), source_id=source, in_play=on)
                answer(writer, switch)
                # A page half drawn goes on by the entries its characters had.
                assert "practice:fen_lore" in writer.catalog_for(saga)
        assert "practice:fen_lore" not in played(writer, path)
        assert played(writer, path).entries == books.entries
        kept = played(writer, path).known("practice:marsh_born")
        assert kept is not None and kept.name == "Marsh-Born"
        assert not kept.citation.verified

        answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=True))
    # Whoever hears of a change finds the catalog already changed.
    assert seen == [True, False, True, False, True, False, True]
    with writer_on(path) as reopened:
        reopened_fen = played(reopened, path).get("practice:fen_lore")
        assert isinstance(reopened_fen, Ability)
        assert reopened_fen.not_applied == (
            NotApplied(
                effect="Navigating mist by taste",
                moment="Roll at the table",
                rules="Abilities",
            ),
        )
    damage(path, "practice:fen_lore", {**FEN_LORE, "not_applied": [{"effect": "Bad"}]})
    with SagaReader.open(path) as saga:
        damaged = saga_catalog(load_definitive_edition(), saga.saga_sources())
        assert "practice:fen_lore" not in damaged.entries
        assert any(out.source_id == source for out in damaged.out_of_play)


def test_a_source_brought_in_as_the_saga_is_read_is_read_whole_or_not_at_all(
    tmp_path: Path, path: Path, monkeypatch: pytest.MonkeyPatch
):
    folder, load, brought = pack(tmp_path, FEN_LORE), sources.load, list[int]()

    def load_beside_a_change(rows: sources.Rows) -> tuple[SagaSource, ...]:
        def each(query: str) -> list[Any]:
            got = rows(query)
            if not brought:
                brought.append(1)
                bring_in(writer, folder)
            return got

        return load(each)

    with writer_on(path) as writer, SagaReader.open(path) as saga:
        monkeypatch.setattr(sources, "load", load_beside_a_change)
        assert saga.saga_sources() == ()
        [now] = saga.saga_sources()
        assert now.entries


@pytest.mark.parametrize(
    ("wrong", "said"),
    [({"type": "no such type"}, "a type"), ({"colour": "green"}, "something")],
)
def test_an_entry_kept_in_the_saga_passes_the_checks_a_file_does(
    tmp_path: Path, path: Path, wrong: dict[str, str], said: str
):
    """One that no longer does takes its source out of play, with those that use it,
    and the saga still opens."""
    vale = {**CHOOSER, "id": "vale:chooser"}
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, MARSH_BORN, REED, FEN_LORE))
        bring_in(writer, pack(tmp_path, vale, name="vale"), "HV", "The Vale")
    damage(path, "practice:fen_lore", {**FEN_LORE, **wrong})

    with writer_on(path) as writer:
        out, user = played(writer, path).out_of_play
        assert user.problem == (
            "It uses entries from Practice Pack, which is out of play."
        )
        assert out.problem == f"Ability: Fen Lore has {said} this version doesn't know."
        assert played(writer, path).get("practice:marsh_born") is None
        assert played(writer, path).known("practice:marsh_born") is not None
        off = SwitchSource(actor=Desk(), source_id=out.source_id, in_play=False)
        assert isinstance(answer(writer, off), Applied)


def edited_by_hand(path: Path) -> SagaSource:
    """Have the saga's source with its first entry its own and one deleted."""
    with SagaStore.open(path) as saga:
        [source] = saga.saga_sources()
        first, *rest = source.entries
        source = replace(
            source,
            entries=(replace(first, delivered=None), *rest),
            deleted_ids=("practice:gone",),
        )
        with saga.write() as tx:
            tx.keep_source(source)
        assert saga.saga_sources() == (source,)
    return source


def test_undoing_a_season_puts_the_sources_and_their_entries_back(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        first = bring_in(writer, pack(tmp_path, MARSH_BORN))
    edited_by_hand(path)
    with writer_on(path) as writer:
        with SagaReader.open(path) as saga:
            as_it_was = saga.saga_sources()
            counter = saga.change_counter
        answer(writer, AdvanceSeason(actor=Desk(), read=WholeSaga(counter)))
        answer(writer, RemoveSource(actor=Desk(), source_id=first))
        later = {**FEN_LORE, "id": "later:fen_lore"}
        bring_in(writer, pack(tmp_path, later, name="later"), "LP", "Later Pack")

        warned = answer(writer, UndoSeason(actor=Desk()))
        assert isinstance(warned, NeedsConfirmation)
        answer(writer, UndoSeason(actor=Desk(), confirm_at=warned.change_counter))

        assert "practice:marsh_born" in played(writer, path)
        assert "later:fen_lore" not in played(writer, path)
    with SagaReader.open(path) as saga:
        assert saga.saga_sources() == as_it_was


def test_an_export_carries_the_sagas_sources(tmp_path: Path, path: Path):
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=False))
    kept = edited_by_hand(path)
    (tmp_path / "copy").mkdir()
    with SagaStore.open(path) as saga:
        text = export_saga(saga)
        with import_saga(text, tmp_path / "copy" / path.name) as copy:
            assert copy.saga_sources() == saga.saga_sources() == (kept,)
    older = json.loads(text)
    del older["sources"][0]["deleted_ids"]
    (tmp_path / "older").mkdir()
    with import_saga(json.dumps(older), tmp_path / "older" / path.name) as copy:
        assert copy.saga_sources() == (replace(kept, deleted_ids=()),)
    for wrong in (
        ["practice:marsh_born"],
        ["practice:gone", "practice:gone"],
        ["vale:gone"],
        ["practice:../gone"],
    ):
        hostile = json.loads(text)
        hostile["sources"][0]["deleted_ids"] = wrong
        with pytest.raises(InvalidRecord):
            import_saga(json.dumps(hostile), tmp_path / "older" / "Hostile.armarius")
        assert not (tmp_path / "older" / "Hostile.armarius").exists()
    twice = json.loads(text)
    twice["sources"] *= 2
    (tmp_path / "other").mkdir()
    with pytest.raises(InvalidRecord, match="two sources"):
        import_saga(json.dumps(twice), tmp_path / "other" / path.name)


VALE = ({**FEN_LORE, "id": "vale:fen_lore", "book": "Practice Pack"},)
REED = {**MARSH_BORN, "id": "practice:reed", "name": "Reed", "modifiers": []}
CHOOSER = {
    **REED,
    "id": "practice:chooser",
    "name": "Chooser",
    "grants": {
        "picks": [
            {
                "key": "one",
                "name": "One",
                "options": [{"id": "practice:marsh_born"}, {"id": "practice:reed"}],
            }
        ]
    },
}
PLACE = {"name": "place", "kind": "words"}
TWICE = {
    **REED,
    "id": "practice:twice",
    "name": "Twice",
    "blanks": [PLACE],
    "most_copies": 2,
    "most_alike": 2,
}
PAIR = {**TWICE, "id": "practice:pair", "name": "Pair", "most_alike": 1}
BOUND = {
    **MARSH_BORN,
    "id": "practice:bound",
    "name": "Bound to a {place}",
    "blanks": [PLACE],
    "modifiers": [],
}
SKILLS = {"name": "skills", "kind": "ability", "several": True, "count": 3}
#: One of a realm, which the player names as well.
TIED = {
    **REED,
    "id": "practice:tied",
    "name": "Tied to {place}",
    "category": "supernatural",
    "blanks": [{"name": "place", "kind": "realm"}],
}
DRILLED = {
    **REED,
    "id": "practice:drilled",
    "name": "Drilled",
    "blanks": [SKILLS],
}


def holding(path: Path, *held: TakenEntry) -> None:
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Character(id="alys", name="Alys", virtues_and_flaws=held))
        wrote = AbilityXp(id="awareness", xp=5, specialty=held[0].id)
        tx.put(Character(id="gunnar", name="Gunnar", abilities=(wrote,)))


def test_a_pack_brought_in_again_keeps_what_a_character_has(tmp_path: Path, path: Path):
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m")
    chooser = TakenEntry(id="practice:chooser", copy_id="c")
    placed = [
        TakenEntry(
            id=f"practice:{name}",
            copy_id=f"{name}{at}",
            choices=(Chosen(blank="place", value=place),),
        )
        for name, places in (
            ("bound", ["practice:fen_lore"]),  # Their own words, and no Ability.
            ("twice", ["fen", "mere"]),
            ("pair", ["fen", "mere"]),
            ("tied", ["faerie"]),
        )
        for at, place in enumerate(places)
    ]
    drilled = TakenEntry(
        id="practice:drilled",
        copy_id="d",
        choices=tuple(
            Chosen(blank="skills", value=f"ab_{a}") for a in ("swim", "ride", "guile")
        ),
    )
    holding(path, marsh, chooser, drilled, *placed)
    every = (MARSH_BORN, BOUND, REED, CHOOSER, TWICE, PAIR, TIED, DRILLED)
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, *every, FEN_LORE))

        def again(
            name: str, *entries: Mapping[str, Any], keeping: tuple[str, ...] = ()
        ) -> Result:
            read = read_pack(pack(tmp_path / name, *entries))
            return answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=source,
                    instead_of=seen,
                    entries=source_entries(read),
                    keeping=tuple(f"practice:{each}" for each in keeping),
                ),
            )

        with SagaReader.open(path) as saga:
            seen = saga.saga_sources()[0].entries

        before = played(writer, path)
        for name, wrong in {
            "kind": {**BOUND, "kind": "flaw"},
            "choices": {**BOUND, "blanks": [{"name": "place", "kind": "ability"}]},
            "realm": {**BOUND, "category": "supernatural", "realm": "magic"},
            "type": {**BOUND, "category": "supernatural"},
            "realm of": {**TIED, "realm_blank": "place"},
            "option": {
                **CHOOSER,
                "grants": {
                    "picks": [
                        {
                            "key": "one",
                            "name": "One",
                            "options": [
                                {"id": "practice:reed"},
                                {"id": "strong_willed"},
                            ],
                        }
                    ]
                },
            },
            "copies": {**TWICE, "most_copies": 1, "most_alike": 1},
            "alike": {
                **PAIR,
                "blanks": [
                    {**PLACE, "tells_apart": False},
                    {"name": "role", "kind": "words"},
                ],
            },
            "count": {**DRILLED, "blanks": [{**SKILLS, "count": 2}]},
        }.items():
            rest = [each for each in every if each["id"] != wrong["id"]]
            refused = again(name, *rest, wrong)
            assert isinstance(refused, Refused), name
            title = str(wrong["name"]).replace("{place}", "place")
            assert f"• Alys: {title}\n\nTake" in refused.words
            assert played(writer, path) is before

        longer = {**BOUND, "text": "Sworn to stay."}
        # What was agreed to is what is done, or nothing is.
        once_each = {**TWICE, "most_alike": 1}  # Which the two they have are.
        roomier = {**DRILLED, "blanks": [{**SKILLS, "count": 4}]}
        newer = (longer, once_each, PAIR, roomier, TIED)
        early = again("early", *newer, keeping=("marsh_born", "chooser"))
        assert isinstance(early, Refused) and "has changed since" in early.words
        done = again("newer", *newer, keeping=("marsh_born", "reed", "chooser"))
        assert isinstance(done, Applied), done
        assert "practice:reed" in played(writer, path)  # which the Chooser offers
        assert "practice:marsh_born" in played(writer, path)
        assert "practice:fen_lore" not in played(writer, path)
        now = played(writer, path).get("practice:bound")
        assert isinstance(now, VirtueOrFlaw) and now.text == "Sworn to stay."

        late = again("late", *every[:-1], roomier)
        assert isinstance(late, Refused) and "has changed since" in late.words


def test_a_disabled_source_is_replaced_only_by_what_could_be_put_in_play(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN))
        answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=False))
        with SagaReader.open(path) as saga:
            had = saga.saga_sources()

        def replaced_by(name: str, *entries: Mapping[str, Any]) -> Result:
            read = read_pack(pack(tmp_path / name, *entries))
            return answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=source,
                    instead_of=had[0].entries,
                    entries=source_entries(read),
                    keeping=(),
                ),
            )

        aimed = {"total": "ability", "target": "practice:marsh_born", "amount": 1}
        wrong = replaced_by("wrong", MARSH_BORN, {**REED, "modifiers": [aimed]})
        assert isinstance(wrong, Refused)
        with SagaReader.open(path) as saga:
            assert saga.saga_sources() == had
        assert isinstance(replaced_by("right", MARSH_BORN, REED), Applied)
        assert "practice:reed" not in played(writer, path)


@pytest.mark.parametrize(
    "grants",
    [{"abilities": [{"id": "practice:fen_lore"}]}, CHOOSER["grants"]],
)
def test_a_source_in_use_is_neither_removed_nor_switched_off(
    tmp_path: Path, path: Path, grants: dict[str, Any]
):
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m")
    holding(path, marsh)
    with SagaStore.open(path) as saga, saga.write() as tx:
        hob = Character(id="hob", name="Hob", virtues_and_flaws=(marsh,))
        tx.put(replace(hob, storyguide_id="ana"))
    vale = {
        **REED,
        "id": "vale:warden",
        "name": "Warden",
        "grants": grants,
    }
    with writer_on(path) as writer:
        practice = bring_in(writer, pack(tmp_path, MARSH_BORN, REED, FEN_LORE))
        hidden = bring_in(
            writer, pack(tmp_path, vale, name="vale"), "HV", "The Hidden Vale"
        )

        def refusal(command: Command | UndoSeason) -> str:
            done = answer(writer, command)
            assert isinstance(done, Refused)
            return done.words

        remove = RemoveSource(actor=Desk(), source_id=practice)
        # Gunnar's specialty is only called what the entry's id is.
        hidden_one = "A character another storyguide runs"
        assert f"• Alys: Marsh-Born\n• {hidden_one}\n\nTake" in refusal(remove)
        writer.admit("ana", "storyguide")
        by_ana = refusal(RemoveSource(actor=Seat("ana"), source_id=practice))
        assert "• Alys: Marsh-Born\n• Hob: Marsh-Born\n\nTake" in by_ana
        off = SwitchSource(actor=Desk(), source_id=practice, in_play=False)
        assert "while The Hidden Vale is in play" in refusal(off)

        answer(writer, SwitchSource(actor=Desk(), source_id=hidden, in_play=False))
        assert isinstance(answer(writer, off), Applied)

        on = SwitchSource(actor=Desk(), source_id=hidden, in_play=True)
        assert "while Practice Pack is disabled" in refusal(on)


@pytest.mark.parametrize("kind", ["words", "ability"])
def test_only_what_asks_for_an_ability_uses_the_one_it_is_filled_with(
    tmp_path: Path, path: Path, kind: str
):
    bound = {**BOUND, "id": "vale:bound", "blanks": [{**PLACE, "kind": kind}]}
    filled = {
        "id": "vale:bound",
        "choices": [{"blank": "place", "value": "practice:fen_lore"}],
    }
    gives = {"entries": [filled]}
    warden = {**REED, "id": "vale:warden", "name": "Warden", "grants": gives}
    with writer_on(path) as writer:
        practice = bring_in(writer, pack(tmp_path, FEN_LORE))
        bring_in(writer, pack(tmp_path, bound, warden, name="vale"), "HV", "Vale")
        done = answer(writer, RemoveSource(actor=Desk(), source_id=practice))
    assert isinstance(done, Applied if kind == "words" else Refused), done


def test_what_a_character_has_from_a_source_out_of_play_does_nothing_and_can_go(
    tmp_path: Path, path: Path
):
    """It keeps its name and its points, and is marked."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="alys",
                name="Alys",
                type="companion",
                virtues_and_flaws=(TakenEntry(id="practice:marsh_born", copy_id="m"),),
                abilities=(AbilityXp(id="practice:fen_lore", xp=15),),
            )
        )

    def standing() -> tuple[int, int, SheetView]:
        with SagaReader.open(path) as saga:
            alys = saga.get(Character, "alys").record
            at = Place(realm="mundane", aura=0)
            context = RuleContext(
                saga=saga.info(), character=alys, place=at, catalog=played(writer, path)
            )
            soak = soak_total(context)
            assert soak.unknown == ()
            sheet = character_sheet(saga, DESKTOP, "alys", played(writer, path))
            assert sheet is not None
            return soak.total, points_held(context, "virtue"), sheet

    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        assert standing()[:2] == (1, 1)

        answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=False))
        soak, points, sheet = standing()
        assert (soak, points) == (0, 1)
        listed = {part.key: part.entries for part in sheet.sections}
        [marsh], [fen] = listed["virtues_and_flaws"], listed["abilities"]
        assert marsh.cells == ("Marsh-Born", "Minor", "Out of play")
        assert (fen.cells, fen.note) == (("Fen Lore",), "Out of play")
        assert marsh.details and "Practice Pack is disabled" in marsh.details.note
        assert [act.label for act in marsh.acts] == ["Delete"]

        with SagaReader.open(path) as saga:
            read = RecordsRead({"alys": saga.get(Character, "alys").version})
        drop = DropVirtueOrFlaw(
            actor=Desk(), read=read, character_id="alys", copy_id="m"
        )
        assert isinstance(answer(writer, drop), Applied)
        assert standing()[1] == 0

        # Nor can it become a kind of an Ability that has none.
        with SagaReader.open(path) as saga:
            alys = saga.get(Character, "alys")
        [lore] = alys.record.abilities
        kind = replace(alys.record, abilities=(replace(lore, detail="Reeds"),))
        put = Put(
            actor=Desk(),
            read=RecordsRead({"alys": alys.version}),
            record=kind,
            words="Changed.",
        )
        assert_refused_unchanged(writer, path, put, match="with no kinds")


def test_a_house_or_a_kind_from_a_source_out_of_play_is_marked(
    tmp_path: Path, path: Path
):
    house = {**CITED, "id": "practice:fen", "kind": "house", "name": "Fen"}
    kind = {
        **CITED,
        "id": "practice:fen_kind",
        "kind": "mythic_companion_kind",
        "name": "Fen-Touched",
        "type_virtue": "practice:marsh_born",
        "free": {"entries": [{"id": "practice:marsh_born"}]},
    }
    making = Character(id="", name="Alys", play_state="In Creation")
    magus = replace(making, id="magus", type="magus", house="practice:fen")
    mythic = replace(
        making, id="mythic", type="Mythic Companion", mythic_kind="practice:fen_kind"
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(magus)
        tx.put(mythic)

    def said() -> tuple[str, str, str, str]:
        catalog = played(writer, path)
        with SagaReader.open(path) as saga:
            sheet = character_sheet(saga, DESKTOP, "magus", catalog)
            worksheet = character_worksheet(saga, DESKTOP, "magus", catalog)
            place = Place(realm="mundane", aura=0)
            of_magus, of_mythic = (
                RuleContext(
                    saga=saga.info(), character=each, place=place, catalog=catalog
                )
                for each in (magus, mythic)
            )
        assert sheet and worksheet
        listed = {part.key: part.entries for part in sheet.sections}
        facts = [fact for step in worksheet.steps for fact in step.facts]
        in_house, of_kind = check_house(of_magus), check_mythic_kind(of_mythic)
        assert in_house and of_kind
        return (
            listed["hermetic_background"][0].cells[1],
            next(fact.value for fact in facts if fact.label == "House"),
            in_house.words,
            of_kind[0].words,
        )

    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN, house, kind))
        shown = said()
        assert shown[:2] == ("Fen", "Fen") and "out of play" not in "".join(shown)
        answer(writer, SwitchSource(actor=Desk(), source_id=source, in_play=False))
        assert said() == (
            "Fen  ·  Out of play",
            "Fen  ·  Out of play",
            "Their House, Fen, is out of play, so it can't be checked.",
            "Their kind, Fen-Touched, is out of play, so it can't be checked.",
        )


@pytest.mark.parametrize("role", ["player", "storyguide"])
def test_only_a_storyguide_changes_the_sagas_sources(
    tmp_path: Path, path: Path, role: Role
):
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN))
        with SagaReader.open(path) as saga:
            before = saga.saga_sources(), saga.change_counter
        had = before[0][0].entries
        assert '"book": "Practice Pack"' in had[0].entry
        renamed = had[0].entry.replace('"Practice Pack"', '"Two"')
        if role == "storyguide":
            had = (replace(had[0], entry=renamed),)
        writer.admit("ana", role)
        ana = Seat("ana")
        for asked in (
            AddEmptySource(actor=ana, abbreviation="HR", title=""),
            EditSource(actor=ana, source_id=source, abbreviation="P2", title="Two"),
            SwitchSource(actor=ana, source_id=source, in_play=False),
            ReplaceSource(
                actor=ana, source_id=source, instead_of=had, entries=(), keeping=()
            ),
            RemoveSource(actor=ana, source_id=source),
            AddSource(
                actor=ana, prefix="own", abbreviation="O", title="Own", entries=()
            ),
        ):
            done = answer(writer, asked)
            assert isinstance(done, Applied) == (role == "storyguide")
        with SagaReader.open(path) as saga:
            unchanged = before == (saga.saga_sources(), saga.change_counter)
            assert unchanged == (role == "player")


def own_sources(path: Path) -> tuple[SagaSource, ...]:
    with SagaReader.open(path) as saga:
        return saga.saga_sources()


def test_a_new_source_is_empty_and_in_play_under_a_prefix_no_other_has(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, MARSH_BORN), "PP", "Something else")
        for abbreviation, title in (
            ("HR", " House Rules "),
            ("H2", "House  rules!"),
            ("Pr", "Practice"),
            ("Æ1", "Æthelréd's"),
            ("規", "規則"),
            ("則", ""),
            ("L1", "l" * 90),
            ("L2", "l" * 90),
        ):
            made = AddEmptySource(actor=Desk(), abbreviation=abbreviation, title=title)
            assert isinstance(answer(writer, made), Applied)
        for abbreviation in ("hr", "DE", " ", "a;b"):
            again = AddEmptySource(actor=Desk(), abbreviation=abbreviation, title="New")
            assert_refused_unchanged(writer, path, again)
        catalog = played(writer, path)
    _, *made = own_sources(path)
    assert [(each.prefix, each.title) for each in made] == [
        ("house_rules", "House Rules"),
        ("house_rules_2", "House  rules!"),
        ("practice_2", "Practice"),
        ("thelred_s", "Æthelréd's"),
        ("source", "規則"),
        ("source_2", "則"),
        ("l" * 64, "l" * 90),
        ("l" * 62 + "_2", "l" * 90),
    ]
    assert all(each.in_play and not each.entries for each in made)
    assert {each.prefix for each in made} <= catalog.packs.keys()


def test_editing_a_source_changes_only_its_names_and_what_cited_them(
    tmp_path: Path, path: Path
):
    elsewhere = {**FEN_LORE, "book": "Another Book"}
    marsh = TakenEntry(id="practice:marsh_born")
    with writer_on(path) as writer:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN, elsewhere))
        bring_in(writer, pack(tmp_path, *VALE, name="vale"), "VU", "Vale")
    holding(path, marsh)
    [was, vale] = own_sources(path)

    def edit(abbreviation: str, title: str) -> EditSource:
        return EditSource(
            actor=Desk(), source_id=source, abbreviation=abbreviation, title=title
        )

    with writer_on(path) as writer:
        for abbreviation in ("vu", "DE", ""):
            assert_refused_unchanged(writer, path, edit(abbreviation, "Usk"))
        gone = replace(edit("X", "X"), source_id="source-gone")
        assert_refused_unchanged(writer, path, gone, match="no longer has")

        assert isinstance(answer(writer, edit("pp", " Usk Rules ")), Applied)
        cited = played(writer, path).get("practice:marsh_born")
        assert cited is not None and cited.citation.book == "Usk Rules"
        now, beside = own_sources(path)
        assert beside == vale
        first, second = was.entries
        text = json.dumps({**json.loads(first.entry), "book": "Usk Rules"})
        assert now == replace(
            was,
            abbreviation="pp",
            title="Usk Rules",
            entries=(replace(first, entry=text), second),
        )
        assert isinstance(answer(writer, edit("UR", "")), Applied)
        assert own_sources(path)[0].title == "UR"


def test_source_holder_queries_and_refusal_line_cap(tmp_path: Path, path: Path):
    read = read_pack(pack(tmp_path, MARSH_BORN, FEN_LORE))
    entries = source_entries(read)
    source = SagaSource(
        id="src-1",
        prefix=read.info.name,
        title="Practice Pack",
        abbreviation="PP",
        in_play=True,
        entries=entries,
    )
    books = load_definitive_edition()
    catalog = saga_catalog(books, [source])
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m1")
    alys = Character(
        id="alys",
        name="Alys",
        virtues_and_flaws=(marsh,),
        abilities=(AbilityXp(id="practice:fen_lore", xp=5),),
    )
    gunnar = Character(id="gunnar", name="Gunnar")

    assert [e.id for e in held_by(alys, source, catalog)] == [
        "practice:marsh_born",
        "practice:fen_lore",
    ]
    found = holders([alys, gunnar], source, catalog)
    assert [(who.id, [e.id for e in held]) for who, held in found] == [
        ("alys", ["practice:marsh_born", "practice:fen_lore"])
    ]
    assert copies_held(found) == {
        "practice:marsh_born": [(marsh,)],
        "practice:fen_lore": [()],
    }
    assert problem_of(source, catalog) == ""

    broken = replace(
        source, entries=(replace(entries[0], entry='{"id": "practice:marsh_born"}'),)
    )
    broken_catalog = saga_catalog(books, [broken])
    assert problem_of(broken, broken_catalog) != ""

    with SagaStore.open(path) as saga, saga.write() as tx:
        for i in range(13):
            tx.put(
                Character(
                    id=f"ch-{i:02d}",
                    name=f"Holder {i:02d}",
                    virtues_and_flaws=(
                        TakenEntry(id="practice:marsh_born", copy_id=f"c{i}"),
                    ),
                )
            )
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN))
        with SagaReader.open(path) as saga:
            saved_entries = saga.saga_sources()[-1].entries
        removed = assert_refused_unchanged(
            writer, path, RemoveSource(actor=Desk(), source_id=src_id), reason="invalid"
        )
        bullets = [ln for ln in removed.words.splitlines() if ln.startswith("• ")]
        assert len(bullets) == 13 and bullets[-1] == "• and 1 more"

        unfit_pack = read_pack(pack(tmp_path / "unfit", {**MARSH_BORN, "kind": "flaw"}))
        replaced = assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=saved_entries,
                entries=source_entries(unfit_pack),
                keeping=(),
            ),
            reason="invalid",
        )
        rep_bullets = [ln for ln in replaced.words.splitlines() if ln.startswith("• ")]
        assert len(rep_bullets) == 13 and rep_bullets[-1] == "• and 1 more"


#: What a storyguide is answered about the practice source, by what they mean to
#: do. The last two bring in a copy without Marsh-Born.
ASKED: Mapping[str, Callable[[SagaReader, str, Path, Catalog], object]] = {
    "disable": lambda saga, source, _, catalog: _words(
        SwitchSourceForm(source_id=source, in_play=False), saga, catalog
    ),
    "remove": lambda saga, source, _, catalog: _words(
        RemoveSourceForm(source_id=source), saga, catalog
    ),
    "replace": lambda saga, _, folder, catalog: _words(
        PackForm(name="practice", entries=source_entries(read_pack(folder))),
        saga,
        catalog,
    ),
    "bring in": lambda saga, _, folder, catalog: port.bring_in(
        folder, saga, DESKTOP, lambda: _played_by(saga, catalog)
    ),
}


def _played_by(saga: SagaReader, catalog: Catalog) -> Catalog:
    """`catalog`, once the saga's sources are read, as the writer's own is."""
    saga.saga_sources()
    return catalog


def _words(form: port.ActForm, saga: SagaReader, catalog: Catalog) -> tuple[str, str]:
    asked = form.request(saga, DESKTOP, catalog)
    assert asked is not None
    return asked.title, asked.asked().says


@pytest.mark.parametrize("ask", ASKED.values(), ids=ASKED.keys())
def test_a_source_is_asked_about_as_one_commit_left_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ask: Callable[[SagaReader, str, Path, Catalog], object],
):
    """Whoever takes something of it while the question is made is in all of
    the question or in none of it."""
    alys = Character(id="ch-alys", name="Alys")
    path = new_saga(tmp_path, alys)
    marsh = TakenEntry(id="practice:marsh_born")
    takes = Put(
        actor=Desk(),
        read=RecordsRead({alys.id: 1}),
        record=replace(alys, virtues_and_flaws=(marsh,)),
        words="Alys was born on the marsh.",
    )
    first_read = SagaReader.saga_sources
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        source = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        less = pack(tmp_path / "less", FEN_LORE)
        catalog = played(writer, path)
        waiting = [takes]

        def read_then_taken(reader: SagaReader) -> tuple[SagaSource, ...]:
            found = first_read(reader)
            if reader is saga and waiting:
                assert isinstance(answer(writer, waiting.pop()), Applied)
            return found

        before = ask(saga, source, less, catalog)
        monkeypatch.setattr(SagaReader, "saga_sources", read_then_taken)
        during = ask(saga, source, less, catalog)
        assert not waiting
        after = ask(saga, source, less, catalog)

        ana = Viewer("ana", "player")
        told = port.bring_in(less, saga, ana, lambda: catalog)

    assert during == before != after
    assert isinstance(told, Told) and "Only a storyguide" in told.words


def test_every_page_says_which_saga_and_season_it_was_read_in(tmp_path: Path):
    alys = Character(id="ch-alys", name="Alys", play_state="In Creation")
    path = new_saga(tmp_path, alys)

    def pages(saga: SagaReader) -> list[PageView | None]:
        books = load_definitive_edition()
        return [
            saga_view(saga, DESKTOP, books),
            saga_content_view(saga, DESKTOP, books),
            character_sheet(saga, DESKTOP, alys.id, books),
            character_worksheet(saga, DESKTOP, alys.id, books),
        ]

    def heads(views: list[PageView | None]) -> set[tuple[str, str, int]]:
        assert None not in views
        return {(v.saga_name, v.season, v.year) for v in views if v is not None}

    with writer_on(path) as writer, SagaReader.open(path) as saga:
        assert heads(pages(saga)) == {("Durenmar", "Spring", 1220)}
        answer(writer, AdvanceSeason(actor=Desk(), read=WholeSaga(saga.change_counter)))
        assert heads(pages(saga)) == {("Durenmar", "Summer", 1220)}
