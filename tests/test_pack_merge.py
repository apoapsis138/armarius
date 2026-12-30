"""Three-way Content pack updates (`ReplaceSource`)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, writer_on
from sources_kit import (
    FEN_LORE,
    MARSH_BORN,
    NIGHT_LORE,
    answer,
    bring_in,
    holding,
    pack,
    played,
)

from armarius import port
from armarius.catalog import (
    Ability,
    VirtueOrFlaw,
    is_house_rule,
    read_pack,
    replacement,
    source_entries,
)
from armarius.commands import (
    AbilityDraft,
    Applied,
    DeleteHouseRule,
    Desk,
    EditSource,
    ReplaceSource,
    SaveHouseRule,
    SeenEntry,
    SourceSnapshot,
    draft_of,
)
from armarius.records import Character, SagaSource, SourceEntry, TakenEntry
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore

RESTLESS: dict[str, Any] = {
    **MARSH_BORN,
    "id": "practice:restless",
    "name": "Restless Feet",
    "kind": "flaw",
    "text": "You wander.",
}
BOG_LORE: dict[str, Any] = {
    **FEN_LORE,
    "id": "practice:bog_lore",
    "name": "Bog Lore",
    "text": "Paths across deep bogs.",
}
TURNIP_FAIR: dict[str, Any] = {
    "id": "practice:turnip_fair",
    "kind": "named_day",
    "name": "Turnip Fair",
    "month": 6,
    "day": 24,
    "day_kind": "holy_day",
    "book": "Practice Pack",
    "page": 1,
    "verified": False,
}
REED_WALKER: dict[str, Any] = {
    **MARSH_BORN,
    "id": "practice:reed_walker",
    "name": "Reed-Walker",
    "text": "Quiet in the reeds.",
}


def _sources(path: Path) -> dict[str, SagaSource]:
    with SagaReader.open(path) as saga:
        return {source.title: source for source in saga.saga_sources()}


def _entry(source: SagaSource, entry_id: str) -> SourceEntry:
    return next(e for e in source.entries if e.id == entry_id)


def _json(entry: SourceEntry) -> dict[str, Any]:
    return json.loads(entry.entry)


def test_three_way_pack_update_covers_all_six_merge_cases(tmp_path: Path, path: Path):
    """Untouched updates, kept local edits, new vs stayed deleted,
    gone-from-pack clearing delivered, and local-only untouched."""
    with writer_on(path) as writer:
        src_id = bring_in(
            writer, pack(tmp_path, MARSH_BORN, FEN_LORE, RESTLESS, REED_WALKER)
        )
        src = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                DeleteHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:reed_walker",
                    instead_of=SeenEntry.of(_entry(src, "practice:reed_walker")),
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        fen_edit = AbilityDraft(
            name="Fen Lore",
            type="general",
            needs_experience=False,
            specialties=("reeds", "skiffs"),
            page=1,
            text="Local fen notes.",
        )
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:fen_lore",
                    instead_of=_entry(src, "practice:fen_lore").entry,
                    draft=fen_edit,
                ),
            ),
            Applied,
        )
        assert isinstance(
            answer(
                writer, SaveHouseRule(actor=Desk(), source_id=src_id, draft=NIGHT_LORE)
            ),
            Applied,
        )
        v2_marsh = {**MARSH_BORN, "text": "Pack v2 fen text."}
        v2_entries = source_entries(
            read_pack(pack(tmp_path / "v2", v2_marsh, FEN_LORE, REED_WALKER, BOG_LORE))
        )
        src = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src),
                    entries=v2_entries,
                ),
            ),
            Applied,
        )
        after = _sources(path)["Practice Pack"]
        assert {e.id for e in after.entries} == {
            "practice:marsh_born",
            "practice:fen_lore",
            "practice:restless",
            "practice:ab_night_lore",
            "practice:bog_lore",
        }
        assert after.deleted_ids == ("practice:reed_walker",)
        marsh = _entry(after, "practice:marsh_born")
        assert _json(marsh)["text"] == "Pack v2 fen text."
        assert marsh.delivered is not None
        assert json.loads(marsh.delivered)["text"] == "Pack v2 fen text."
        assert _json(_entry(after, "practice:fen_lore"))["text"] == "Local fen notes."
        assert _entry(after, "practice:restless").delivered is None
        assert _entry(after, "practice:ab_night_lore").delivered is None
        assert _entry(after, "practice:bog_lore").delivered is not None


def test_three_way_conflict_choices_advance_delivered_either_way(
    tmp_path: Path, path: Path
):
    """Conflicting edits require an explicit Keep saga's or Take pack's choice
    and advance delivered either way so the same conflict is not re-asked."""
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        src = _sources(path)["Practice Pack"]
        fen_edit = AbilityDraft(
            name="Fen Lore",
            type="general",
            needs_experience=False,
            specialties=("reeds", "skiffs"),
            page=1,
            text="Local fen notes.",
        )
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:fen_lore",
                    instead_of=_entry(src, "practice:fen_lore").entry,
                    draft=fen_edit,
                ),
            ),
            Applied,
        )
        v2_fen = {**FEN_LORE, "text": "Pack v2 fen notes."}
        v2_entries = source_entries(
            read_pack(pack(tmp_path / "v2", MARSH_BORN, v2_fen))
        )
        src = _sources(path)["Practice Pack"]
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(src),
                entries=v2_entries,
                choices=(),
            ),
        )
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src),
                    entries=v2_entries,
                    choices=(("practice:fen_lore", "saga"),),
                ),
            ),
            Applied,
        )
        after_v2 = _sources(path)["Practice Pack"]
        fen_v2 = _entry(after_v2, "practice:fen_lore")
        assert _json(fen_v2)["text"] == "Local fen notes."
        assert fen_v2.delivered is not None
        assert json.loads(fen_v2.delivered)["text"] == "Pack v2 fen notes."

        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(after_v2),
                    entries=v2_entries,
                    choices=(),
                ),
            ),
            Applied,
        )

        v3_fen = {**FEN_LORE, "text": "Pack v3 fen notes."}
        v3_entries = source_entries(
            read_pack(pack(tmp_path / "v3", MARSH_BORN, v3_fen))
        )
        after_v2 = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(after_v2),
                    entries=v3_entries,
                    choices=(("practice:fen_lore", "pack"),),
                ),
            ),
            Applied,
        )
        fen_v3 = _entry(_sources(path)["Practice Pack"], "practice:fen_lore")
        assert _json(fen_v3)["text"] == "Pack v3 fen notes."
        assert fen_v3.delivered is not None
        assert json.loads(fen_v3.delivered)["text"] == "Pack v3 fen notes."
        loaded = played(writer, path).get("practice:fen_lore")
        assert isinstance(loaded, Ability) and loaded.text == "Pack v3 fen notes."


def test_renamed_source_book_does_not_cause_false_conflict_on_pack_update(
    tmp_path: Path, path: Path
):
    """After EditSource renames a source, untouched entries whose book followed
    source.title still register as untouched and keep source.title on update."""
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        assert isinstance(
            answer(
                writer,
                EditSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=("PP", "Practice Pack"),
                    abbreviation="UR",
                    title="Usk Rules",
                ),
            ),
            Applied,
        )
        src = _sources(path)["Usk Rules"]
        assert _json(_entry(src, "practice:marsh_born"))["book"] == "Usk Rules"

        v2_entries = source_entries(
            read_pack(
                pack(
                    tmp_path / "v2",
                    {
                        **MARSH_BORN,
                        "book": "Practice Pack 2e",
                        "text": "Updated fen blessing.",
                    },
                    FEN_LORE,
                )
            )
        )
        unmarked = tuple(replace(e, delivered=None) for e in v2_entries)
        done = answer(
            writer,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(src),
                entries=unmarked,
                choices=(),
            ),
        )
        assert isinstance(done, Applied), done
        after = _sources(path)["Usk Rules"]
        marsh = _entry(after, "practice:marsh_born")
        assert _json(marsh)["text"] == "Updated fen blessing."
        assert _json(marsh)["book"] == "Usk Rules"
        assert marsh.delivered is not None
        assert json.loads(marsh.delivered)["book"] == "Practice Pack 2e"
        loaded = played(writer, path).get("practice:marsh_born")
        assert isinstance(loaded, VirtueOrFlaw) and loaded.citation.book == "Usk Rules"

        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(after),
                entries=(v2_entries[0], v2_entries[0]),
            ),
            match="same entry id twice",
        )
        wrong_prefix = SourceEntry(
            id="other:marsh_born",
            entry=json.dumps({**MARSH_BORN, "id": "other:marsh_born"}),
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(after),
                entries=(wrong_prefix,),
            ),
            match="must start with practice:",
        )


def test_replace_refuses_local_collision_unfit_conflict_and_stale_source(
    tmp_path: Path, path: Path
):
    """Refuses local-entry ID collision (including re-introduced gone-from-pack
    entries), unfit Take pack's on a held conflict (disclosure-safe), and
    concurrent source edits while Replace is open."""
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m1")
    holding(path, marsh)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="hob",
                name="Hob",
                storyguide_id="ana",
                virtues_and_flaws=(marsh,),
            )
        )
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        # Save a local entry whose ID will collide with a new pack entry.
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(actor=Desk(), source_id=src_id, draft=NIGHT_LORE),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        colliding = {**FEN_LORE, "id": "practice:ab_night_lore", "name": "Night Lore"}
        v_collide = source_entries(
            read_pack(pack(tmp_path / "col", MARSH_BORN, FEN_LORE, colliding))
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(src),
                entries=v_collide,
            ),
            match="already a House rule written in Practice Pack",
        )

        src = _sources(path)["Practice Pack"]
        marsh_entry = _entry(src, "practice:marsh_born")
        marsh_loaded = played(writer, path).get("practice:marsh_born")
        assert isinstance(marsh_loaded, VirtueOrFlaw)
        marsh_draft = replace(draft_of(marsh_loaded), text="Saga edited Marsh-Born.")
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id=marsh_entry.id,
                    instead_of=marsh_entry.entry,
                    draft=marsh_draft,
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        unfit_marsh = {**MARSH_BORN, "kind": "flaw", "text": "Pack turned flaw."}
        v_unfit = source_entries(
            read_pack(pack(tmp_path / "unfit", unfit_marsh, FEN_LORE))
        )
        refused = assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(src),
                entries=v_unfit,
                choices=(("practice:marsh_born", "pack"),),
            ),
        )
        assert "Alys: Marsh-Born" in refused.words
        assert "A character another storyguide runs" in refused.words
        assert "Hob" not in refused.words

        for stale in (
            replace(SourceSnapshot.of(src), deleted_ids=("practice:phantom",)),
            replace(SourceSnapshot.of(src), title="Old Title"),
        ):
            assert_refused_unchanged(
                writer,
                path,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=stale,
                    entries=v_unfit,
                    choices=(("practice:marsh_born", "saga"),),
                ),
                match="has changed since",
            )

        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src),
                    entries=v_unfit,
                    choices=(("practice:marsh_born", "saga"),),
                ),
            ),
            Applied,
        )
        after_keep = _entry(_sources(path)["Practice Pack"], "practice:marsh_born")
        assert after_keep.delivered is not None
        assert json.loads(after_keep.delivered)["text"] == "Pack turned flaw."

        src = _sources(path)["Practice Pack"]
        v_drop_fen = source_entries(read_pack(pack(tmp_path / "drop", unfit_marsh)))
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src),
                    entries=v_drop_fen,
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        assert _entry(src, "practice:fen_lore").delivered is None
        v_reintro = source_entries(
            read_pack(pack(tmp_path / "reintro", unfit_marsh, FEN_LORE))
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(src),
                entries=v_reintro,
            ),
            match="already a House rule written in Practice Pack",
        )


def test_pack_metadata_only_long_diffs_matched_edits_and_empty_update(
    tmp_path: Path, path: Path
):
    """Book/verified-only pack changes on an edited rule stay kept_edited,
    long shared prefixes window around their first difference, matching saga
    edits show under Already matches pack, and an empty update lists rules as
    Gone from pack."""
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        src = _sources(path)["Practice Pack"]
        marsh_loaded = played(writer, path).get("practice:marsh_born")
        assert isinstance(marsh_loaded, VirtueOrFlaw)
        shared_prefix = "Raised among the deep reed beds of the northern fens " * 3
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:marsh_born",
                    instead_of=_entry(src, "practice:marsh_born").entry,
                    draft=replace(
                        draft_of(marsh_loaded), text=f"{shared_prefix}local ending."
                    ),
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]

        meta_only = source_entries(
            read_pack(
                pack(
                    tmp_path / "meta",
                    {**MARSH_BORN, "book": "Practice Pack 2e", "verified": True},
                    FEN_LORE,
                )
            )
        )
        now_meta = replacement(src, meta_only, {})
        assert not now_meta.conflicts
        assert [e.id for e in now_meta.kept_edited] == ["practice:marsh_born"]

        long_pack = source_entries(
            read_pack(
                pack(
                    tmp_path / "long",
                    {**MARSH_BORN, "text": f"{shared_prefix}pack ending."},
                    FEN_LORE,
                )
            )
        )
        now_long = replacement(src, long_pack, {})
        assert len(now_long.conflicts) == 1
        [diff] = now_long.conflicts[0].diffs
        assert diff.saga != diff.pack
        assert "local ending" in diff.saga and "pack ending" in diff.pack

        matched_folder = pack(
            tmp_path / "matched",
            {**MARSH_BORN, "text": f"{shared_prefix}local ending."},
            FEN_LORE,
        )
        catalog = played(writer, path)
        with SagaReader.open(path) as saga:
            act = port.bring_in(matched_folder, saga, DESKTOP, lambda: catalog)
            assert isinstance(act, port.Act)
            req = act.form.request(saga, DESKTOP, catalog)
        assert req is not None
        asked = req.asks({})
        assert any(p.title == "Already matches pack" for p in asked.passages)

        empty_existing = pack(tmp_path / "empty_existing")
        with SagaReader.open(path) as saga:
            act_empty = port.bring_in(empty_existing, saga, DESKTOP, lambda: catalog)
            assert isinstance(act_empty, port.Act)
            req_empty = act_empty.form.request(saga, DESKTOP, catalog)
        assert req_empty is not None
        assert any(p.title == "Gone from pack" for p in req_empty.asks({}).passages)

        empty_new = pack(tmp_path / "empty_new", name="brand_new")
        with SagaReader.open(path) as saga:
            told_new = port.bring_in(empty_new, saga, DESKTOP, lambda: catalog)
        assert (
            isinstance(told_new, port.Told) and "holds no House rules" in told_new.words
        )


def test_pack_newline_diff_verified_match_and_malformed_kind(
    tmp_path: Path, path: Path
):
    """Whitespace-only conflict diffs stay visibly distinct, a matched edit
    with verified=True does not trigger a conflict on the next update, and a
    malformed non-string kind is safely rejected by is_house_rule."""
    shared_prefix = "Raised among the deep reed beds of the northern fens " * 3
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        src = _sources(path)["Practice Pack"]
        marsh_loaded = played(writer, path).get("practice:marsh_born")
        assert isinstance(marsh_loaded, VirtueOrFlaw)
        assert isinstance(
            answer(
                writer,
                SaveHouseRule(
                    actor=Desk(),
                    source_id=src_id,
                    entry_id="practice:marsh_born",
                    instead_of=_entry(src, "practice:marsh_born").entry,
                    draft=replace(
                        draft_of(marsh_loaded), text=f"{shared_prefix}local ending."
                    ),
                ),
            ),
            Applied,
        )
        src = _sources(path)["Practice Pack"]
        newline_pack = source_entries(
            read_pack(
                pack(
                    tmp_path / "newline",
                    {**MARSH_BORN, "text": f"{shared_prefix}local\n\nending."},
                    FEN_LORE,
                )
            )
        )
        now_nl = replacement(src, newline_pack, {})
        assert len(now_nl.conflicts) == 1
        [nl_diff] = now_nl.conflicts[0].diffs
        assert nl_diff.saga != nl_diff.pack and "\\n\\n" in nl_diff.pack

        v2_matched = source_entries(
            read_pack(
                pack(
                    tmp_path / "matched_v",
                    {
                        **MARSH_BORN,
                        "text": f"{shared_prefix}local ending.",
                        "verified": True,
                    },
                    FEN_LORE,
                )
            )
        )
        assert isinstance(
            answer(
                writer,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src),
                    entries=v2_matched,
                ),
            ),
            Applied,
        )
        src_v2 = _sources(path)["Practice Pack"]
        v3_entries = source_entries(
            read_pack(
                pack(
                    tmp_path / "v3_after_match",
                    {**MARSH_BORN, "text": "Pack v3 text.", "verified": True},
                    FEN_LORE,
                )
            )
        )
        now_v3 = replacement(src_v2, v3_entries, {})
        assert not now_v3.conflicts
        assert [e.id for e in now_v3.updated] == ["practice:marsh_born"]

        bad_kind = SourceEntry(
            id="practice:bad_kind", entry='{"id": "practice:bad_kind", "kind": []}'
        )
        assert not is_house_rule(bad_kind)


def test_replace_refuses_stale_abbreviation_and_invalid_conflict_choices(
    tmp_path: Path, path: Path
):
    """Changing only a source's abbreviation invalidates a queued ReplaceSource,
    and duplicate, unknown, or non-conflicting conflict choices are refused."""
    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        src_before = _sources(path)["Practice Pack"]
        assert isinstance(
            answer(
                writer,
                EditSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=("PP", "Practice Pack"),
                    abbreviation="P2",
                    title="Practice Pack",
                ),
            ),
            Applied,
        )
        v2 = source_entries(
            read_pack(
                pack(tmp_path / "v2", {**MARSH_BORN, "text": "Updated."}, FEN_LORE)
            )
        )
        assert_refused_unchanged(
            writer,
            path,
            ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(src_before),
                entries=v2,
            ),
            match="has changed since",
        )
        src_now = _sources(path)["Practice Pack"]
        for bad_choices in (
            (("practice:marsh_born", "saga"), ("practice:marsh_born", "pack")),
            (("practice:unknown", "saga"),),
            (("practice:marsh_born", "saga"),),
        ):
            assert_refused_unchanged(
                writer,
                path,
                ReplaceSource(
                    actor=Desk(),
                    source_id=src_id,
                    instead_of=SourceSnapshot.of(src_now),
                    entries=v2,
                    choices=bad_choices,
                ),
            )


def test_a_folder_brings_back_what_it_dropped_only_if_no_form_writes_its_kind(
    tmp_path: Path, path: Path
) -> None:
    """A named day has no form to move or delete the saga's copy with, as an
    Ability has."""
    evil = {**TURNIP_FAIR, "day_kind": "evil_day"}

    with writer_on(path) as writer:
        src_id = bring_in(writer, pack(tmp_path, TURNIP_FAIR, FEN_LORE))

        def newer(folder: str, *entries: dict[str, Any]) -> ReplaceSource:
            return ReplaceSource(
                actor=Desk(),
                source_id=src_id,
                instead_of=SourceSnapshot.of(_sources(path)["Practice Pack"]),
                entries=source_entries(read_pack(pack(tmp_path / folder, *entries))),
            )

        def fair() -> SourceEntry:
            return _entry(_sources(path)["Practice Pack"], TURNIP_FAIR["id"])

        first = fair()
        for turn, back in enumerate((TURNIP_FAIR, evil)):
            gone = newer(f"gone{turn}", MARSH_BORN, FEN_LORE)
            assert isinstance(answer(writer, gone), Applied)
            assert fair() == replace(first, delivered=None)
            assert [day.day_kind for day in played(writer, path).named_days] == [
                "holy_day"
            ]
            restored = newer(f"back{turn}", MARSH_BORN, FEN_LORE, back)
            assert isinstance(answer(writer, restored), Applied)
            assert fair().delivered == fair().entry and _json(fair()) == back

        assert isinstance(answer(writer, newer("no_fen", evil)), Applied)
        assert_refused_unchanged(
            writer,
            path,
            newer("fen_back", evil, FEN_LORE),
            match="Fen Lore (practice:fen_lore), which is already a House rule",
        )


@pytest.mark.parametrize("damaged", ["not json", "{}", '{"kind": []}'])
def test_an_entry_that_names_no_kind_is_never_written_over(damaged: str) -> None:
    """It may have been a House rule."""
    entry_id = TURNIP_FAIR["id"]
    source = _practice(SourceEntry(id=entry_id, entry=damaged))
    back = SourceEntry(id=entry_id, entry=json.dumps(TURNIP_FAIR))
    now = replacement(source, [back], {})
    assert now.collisions == now.entries == source.entries
    assert now.conflicts == ()


def test_a_dropped_entry_that_comes_back_as_it_was_is_told_as_matching() -> None:
    said = json.dumps(TURNIP_FAIR)
    source = _practice(SourceEntry(id=TURNIP_FAIR["id"], entry=said))
    now = replacement(source, [SourceEntry(id=TURNIP_FAIR["id"], entry=said)], {})
    assert now.matched == now.entries
    assert [entry.delivered for entry in now.entries] == [said]


def _practice(*entries: SourceEntry) -> SagaSource:
    return SagaSource(
        id="source-practice",
        prefix="practice",
        title="Practice Pack",
        abbreviation="PP",
        in_play=True,
        entries=entries,
    )
