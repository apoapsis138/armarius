"""Opening a saga: `PRAGMA user_version` migrations, and the files refused."""

from __future__ import annotations

import json
import secrets
import sqlite3
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from conftest import bare, keep_line, new_saga, writer_on
from older_saga_kit import set_user_version, without_diary_lookups

from armarius.catalog import load_definitive_edition
from armarius.commands import AdvanceSeason, Applied, Desk, UndoAdvance, WholeSaga
from armarius.records import (
    AbilityXp,
    Character,
    Covenant,
    Grant,
    PersonalityTrait,
    Reputation,
    SagaDate,
    SagaSource,
    SourceEntry,
    TakenEntry,
)
from armarius.rules import ActingAura, RuleContext, soak_total
from armarius.store import (
    InvalidRecord,
    LinkError,
    NewerSaga,
    NotASaga,
    SagaReader,
    SagaStore,
    StoreError,
    writer,
)
from armarius.store.schema import MIGRATIONS

BRAVE = PersonalityTrait(name="Brave", score=2)


def _saga(tmp_path: Path) -> Path:
    return new_saga(tmp_path, Covenant(id="cov-1", name="Durenmar"))


def _user_version(path: Path) -> int:
    raw = sqlite3.connect(path)
    try:
        return raw.execute("PRAGMA user_version").fetchone()[0]
    finally:
        raw.close()


def test_an_older_sagas_diary_is_sorted_by_who_may_read_it(tmp_path: Path):
    def found() -> list[tuple[object, ...]]:
        raw = sqlite3.connect(path)
        rows = raw.execute("SELECT * FROM diary_about ORDER BY record_id, entry_id")
        kept = rows.fetchall()
        raw.close()
        return kept

    path = _saga(tmp_path)
    with SagaStore.open(path) as saga, saga.write() as tx:
        today = saga.info().date
        keep_line(tx, today, "ana", "Ana's.", {"ch-1", "ch-2"}, as_player=True)
        keep_line(tx, today, "ana", "As storyguide.", {"ch-1"})
        keep_line(tx, today, "", "Nobody's.", {"ch-1"}, as_player=True)
        keep_line(tx, today, "sg", "Everyone's.", {"ch-1"}, read_by_all=True)
    sorted_as_written = found()
    assert [row[2] for row in sorted_as_written] == ["ana", None, None, "", "ana"]
    set_user_version(path, 39)
    with SagaStore.open(path) as saga:
        read = [entry.words for entry in saga.diary_of("ch-1", "ana")]
        for unnamed in (saga.diary_of("ch-1", ""), saga.diary_since(0, "")):
            assert [entry.words for entry in unnamed] == ["Everyone's."]
    assert found() == sorted_as_written and read == ["Everyone's.", "Ana's."]


def test_a_new_saga_is_at_this_versions_schema(tmp_path: Path):
    assert _user_version(_saga(tmp_path)) == len(MIGRATIONS) == 45


def test_an_entry_typed_in_an_older_saga_gets_an_id_to_be_changed_by(tmp_path: Path):
    path = new_saga(tmp_path, Character(id="ch-1", name="Darius"))
    with SagaStore.open(path) as saga, saga.write() as tx:
        today = saga.info().date
        keep_line(tx, today, "ana", "Ana's.", {"ch-1"}, as_player=True, kind="typed")
        keep_line(tx, today, "", "Studied.", {"ch-1"}, kind="season")
    set_user_version(path, 44)
    with SagaStore.open(path) as saga:
        typed, season = saga.diary()
        assert (season.words, season.typed, season.brief) == ("Studied.", None, None)
        assert typed.typed and len(typed.typed.id) == 32
        with saga.write() as tx:
            tx.remove_entry("ch-1", typed.typed.id, "ana", as_player=True)
        assert saga.typed_in_use("ch-1") == 0 and len(saga.diary()) == 2


def test_a_saga_from_before_copies_had_ids_gives_each_one_its_own(tmp_path: Path):
    """Nothing else about the character changes, a spell included."""
    tough = TakenEntry(id="vf_tough")
    unknown = TakenEntry(id="vf_from_a_pack", detail="Über")
    old = Character(
        id="ch-1",
        name="Darius",
        stamina=1,
        virtues_and_flaws=(tough, tough, unknown),
        spells=(TakenEntry(id="spell_pilum_of_fire"),),
    )
    path = _saga(tmp_path)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(old)
        tx.put(Character(id="ch-2", name="Corvus"))
    with SagaStore.open(path) as saga:
        counter = saga.change_counter
        version = saga.get(Character, "ch-1").version
    raw = sqlite3.connect(path)
    (body,) = raw.execute("SELECT body FROM character WHERE id = 'ch-1'").fetchone()
    fields = json.loads(body)
    for held in (*fields["virtues_and_flaws"], *fields["spells"]):
        del held["copy_id"]
    fields["virtues_and_flaws"][1]["copy_id"] = ""
    raw.execute(
        "UPDATE character SET body = ? WHERE id = 'ch-1'", (json.dumps(fields),)
    )
    for table in (
        *("storyguide_change", "source_entry", "saga_source"),
        *("passcode_request", "join_request", "invite", "device"),
        *("player", "retired_player"),
    ):
        raw.execute(f"DROP TABLE {table}")
    without_diary_lookups(raw)
    raw.commit()
    raw.close()
    set_user_version(path, 5)

    with SagaStore.open(path) as saga:
        stored = saga.get(Character, "ch-1")
        now = stored.record
        ids = {held.copy_id for held in now.virtues_and_flaws}
        assert len(ids) == 3 and "" not in ids
        assert (stored.version, saga.change_counter) == (version, counter)
        held = bare(now.virtues_and_flaws)
        assert replace(now, virtues_and_flaws=held) == old
        assert saga.get(Character, "ch-2").record.name == "Corvus"
        totals = [
            soak_total(
                RuleContext(
                    saga=saga.info(),
                    character=each,
                    aura=ActingAura(realm="mundane", rating=0),
                    catalog=load_definitive_edition(),
                )
            )
            for each in (old, now)
        ]
        assert totals[0] == totals[1] and totals[0].total == 1 + 3
    # Opened again, each keeps the id it was given.
    with SagaStore.open(path) as saga:
        assert saga.get(Character, "ch-1").record == now


def test_a_spell_from_before_the_focus_was_kept_opens_as_outside_it(tmp_path: Path):
    path = _saga(tmp_path)
    pilum = TakenEntry(id="spell_pilum_of_fire")
    old = Character(id="ch-1", name="Darius", spells=(pilum,))
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(old)
    raw = sqlite3.connect(path)
    (body,) = raw.execute("SELECT body FROM character WHERE id = 'ch-1'").fetchone()
    fields = json.loads(body)
    del fields["spells"][0]["within_focus"]
    raw.execute(
        "UPDATE character SET body = ? WHERE id = 'ch-1'", (json.dumps(fields),)
    )
    without_diary_lookups(raw)
    raw.commit()
    raw.close()
    set_user_version(path, 12)

    ticked = replace(old, spells=(replace(pilum, within_focus=True),))
    with SagaStore.open(path) as saga:
        assert _user_version(path) == len(MIGRATIONS)
        assert saga.get(Character, "ch-1").record == old
        with saga.write() as tx:
            tx.put(ticked)
    with SagaStore.open(path) as saga:
        assert saga.get(Character, "ch-1").record == ticked


def _with_fields(path: Path, version: int, **fields: object) -> None:
    """Have `ch-1` hold `fields` as they are, in a saga from `version`."""
    raw = sqlite3.connect(path)
    for name, value in fields.items():
        raw.execute(
            f"UPDATE character SET body = json_set(body, '$.{name}', json(?))"
            " WHERE id = 'ch-1'",
            (json.dumps(value),),
        )
    raw.commit()
    raw.close()
    set_user_version(path, version)


def test_what_an_older_saga_holds_twice_in_another_case_becomes_one(tmp_path: Path):
    """The first one's spelling stays, with all the experience of an Ability,
    whose free score of 1 counts once however many gave it (DE p. 49), the
    score furthest from 0 of a Personality Trait, and the most experience in a
    Reputation."""
    path = _saga(tmp_path)
    alone = Character(id="ch-2", name="Corvus", personality_traits=(BRAVE,))
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Character(id="ch-1", name="Darius"))
        tx.put(alone)
    with SagaStore.open(path) as saga:
        kept_at = saga.get(Character, "ch-1").version, saga.change_counter
    house, friend = (
        Grant(reason=reason, book="House Rules", page=9)
        for reason in ("Taught by a House", "Taught by a friend")
    )
    latin, local = {"id": "ab_dead_language"}, {"type": "table_reputation_local"}
    _with_fields(
        path,
        14,
        abilities=[
            {
                **latin,
                "detail": "Latin",
                "xp": 20,
                "granted_xp": 5,
                "grants": [asdict(house)],
            },
            {"id": "ab_awareness", "xp": 5},
            {**latin, "detail": "LATIN", "xp": 15, "specialty": "Prayers"}
            | {"granted_xp": 5, "grants": [asdict(house), asdict(friend)]},
            {**latin, "detail": "Greek", "xp": 5},
            {**latin, "detail": "latin", "xp": 1, "specialty": "Verse"},
        ],
        personality_traits=[
            {"name": "Brave", "score": 2},
            {"name": "Loyal", "score": 1},
            {"name": "BRAVE", "score": -3},
            {"name": "brave", "score": 3},
        ],
        reputations=[
            {**local, "content": "Black  Knight", "bad": False, "xp": 5}
            | {"reach": "Rhine"},
            {**local, "content": "Hero", "bad": False, "xp": 5}
            | {"replaces": "BLACK knight", "replaces_type": "table_reputation_local"},
            {**local, "content": "black knight", "bad": True, "xp": 30}
            | {"replaces": "Black Knight", "replaces_type": "table_reputation_local"},
            {"type": "table_reputation_hermetic", "content": "hero"}
            | {"bad": False, "xp": 5},
        ],
    )

    with SagaStore.open(path) as saga:
        assert _user_version(path) == len(MIGRATIONS)
        stored = saga.get(Character, "ch-1")
        assert saga.get(Character, "ch-2").record == alone
        assert (stored.version, saga.change_counter) == kept_at
    hero = Reputation(content="Hero", type="table_reputation_local", bad=False, xp=5)
    assert stored.record == Character(
        id="ch-1",
        name="Darius",
        abilities=(
            AbilityXp(
                id="ab_dead_language",
                detail="Latin",
                xp=31,
                specialty="Prayers",
                granted_xp=5,
                grants=(house, friend),
            ),
            AbilityXp(id="ab_awareness", xp=5),
            AbilityXp(id="ab_dead_language", detail="Greek", xp=5),
        ),
        personality_traits=(
            PersonalityTrait(name="Brave", score=3),
            PersonalityTrait(name="Loyal", score=1),
        ),
        reputations=(
            Reputation(
                content="Black  Knight",
                type="table_reputation_local",
                bad=True,
                xp=30,
                reach="Rhine",
            ),
            replace(hero, replaces="BLACK knight", replaces_type=hero.type),
            replace(hero, content="hero", type="table_reputation_hermetic"),
        ),
    )
    with SagaStore.open(path) as saga:
        assert saga.get(Character, "ch-1") == stored


_LATIN = {"id": "ab_dead_language", "detail": "Latin", "xp": 5}
_UPPER = {**_LATIN, "detail": "LATIN"}
_TRAIT = {"name": "Brave", "score": 2}
_HERO = {"content": "Hero", "type": "table_reputation_local", "bad": False, "xp": 5}
_OWN = {"replaces": "HERO", "replaces_type": _HERO["type"]}


@pytest.mark.parametrize(
    ("field", "damaged"),
    [
        ("abilities", 7),
        ("abilities", [7]),
        ("abilities", [{**_LATIN, "xp": "5"}, _UPPER]),
        ("abilities", [_LATIN, {**_UPPER, "granted_xp": 9}]),
        ("abilities", [_LATIN, {**_UPPER, "extra": 1}]),
        ("abilities", [_LATIN, _LATIN]),
        ("abilities", [_LATIN, _UPPER, _LATIN]),
        ("personality_traits", [_TRAIT, {"name": "BRAVE", "score": 9}]),
        ("personality_traits", [_TRAIT, _TRAIT]),
        ("reputations", 7),
        ("reputations", [{**_HERO, "bad": "yes"}, {**_HERO, "content": "HERO"}]),
        ("reputations", [{**_HERO, "replaces_type": _HERO["type"]}]),
        ("reputations", [_HERO, _HERO]),
        ("reputations", [{**_HERO, **_OWN, "replaces": "Hero"}]),
        ("reputations", [{**_HERO, **_OWN, "replaces": " hero "}]),
        ("reputations", [{**_HERO, **_OWN}, {**_HERO, "content": "Fool", "xp": "5"}]),
    ],
)
def test_what_an_older_saga_couldnt_hold_is_left_as_it_is_and_refused(
    tmp_path: Path, field: str, damaged: object
):
    path = _saga(tmp_path)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Character(id="ch-1", name="Darius"))
    _with_fields(path, 14, **{field: damaged})

    with SagaStore.open(path) as saga, pytest.raises(StoreError):
        saga.get(Character, "ch-1")
    raw = sqlite3.connect(path)
    (body,) = raw.execute("SELECT body FROM character WHERE id = 'ch-1'").fetchone()
    raw.close()
    assert json.loads(body)[field] == damaged


@pytest.mark.parametrize("copy_id", [None, 7, "made_up"])
def test_an_older_saga_with_a_copy_id_it_cant_have_is_refused_untouched(
    tmp_path: Path, copy_id: object
):
    path = _saga(tmp_path)
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(Character(id="ch-1", name="Darius"))
    raw = sqlite3.connect(path)
    damaged = json.dumps([{"id": "vf_tough"}, {"id": "vf_tough", "copy_id": copy_id}])
    raw.execute(
        "UPDATE character SET body = json_set(body, '$.virtues_and_flaws', json(?))",
        (damaged,),
    )
    raw.commit()
    (body,) = raw.execute("SELECT body FROM character").fetchone()
    raw.close()
    set_user_version(path, 5)

    with pytest.raises(InvalidRecord, match="copy id"):
        SagaStore.open(path)

    assert _user_version(path) == 5
    raw = sqlite3.connect(path)
    assert raw.execute("SELECT body FROM character").fetchone() == (body,)
    raw.close()


def test_a_saga_from_a_newer_armarius_is_refused_untouched(tmp_path: Path):
    path = _saga(tmp_path)
    set_user_version(path, len(MIGRATIONS) + 1)
    before = path.read_bytes()

    with pytest.raises(NewerSaga, match="newer Armarius"):
        SagaStore.open(path)

    assert path.read_bytes() == before


@pytest.mark.parametrize("content", [b"", b"not a database at all, just words"])
def test_a_file_that_isnt_a_saga_is_refused(tmp_path: Path, content: bytes):
    path = tmp_path / "Notes.armarius"
    path.write_bytes(content)

    with pytest.raises(NotASaga):
        SagaStore.open(path)

    assert path.read_bytes() == content


def test_a_saga_with_a_negative_version_is_refused_untouched(tmp_path: Path):
    path = _saga(tmp_path)
    set_user_version(path, -1)
    before = path.read_bytes()

    with pytest.raises(NotASaga):
        SagaStore.open(path)

    assert path.read_bytes() == before


def test_a_reader_refuses_what_the_writer_refuses(tmp_path: Path):
    path = _saga(tmp_path)
    set_user_version(path, len(MIGRATIONS) + 1)
    other = tmp_path / "Notes.armarius"
    other.write_bytes(b"not a database at all, just words")

    with pytest.raises(NewerSaga, match="newer Armarius"):
        SagaReader.open(path)
    with pytest.raises(NotASaga):
        SagaReader.open(other)


def test_a_reader_waits_for_an_older_saga_to_be_brought_up_to_date(
    tmp_path: Path,
):
    path = _saga(tmp_path)
    set_user_version(path, len(MIGRATIONS) - 1)

    with pytest.raises(StoreError, match="brought up to date"):
        SagaReader.open(path)


def test_a_new_kind_needs_only_a_migration_that_adds_its_table(tmp_path: Path):
    path = _saga(tmp_path)

    def add_familiars(connection: sqlite3.Connection) -> None:
        connection.execute(
            "CREATE TABLE familiar (id TEXT PRIMARY KEY, kind TEXT NOT NULL "
            "DEFAULT 'familiar' CHECK (kind = 'familiar'), body TEXT NOT NULL, "
            "FOREIGN KEY (id, kind) REFERENCES record (id, kind) ON DELETE CASCADE"
            ") STRICT"
        )
        connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) "
            "VALUES ('fam-1', 'familiar', 1, 0)"
        )
        connection.execute("INSERT INTO familiar (id, body) VALUES ('fam-1', '{}')")

    writer.open_existing(path, (*MIGRATIONS, add_familiars)).close()

    assert _user_version(path) == len(MIGRATIONS) + 1


def test_an_older_saga_runs_the_migrations_it_lacks_in_order(tmp_path: Path):
    path = _saga(tmp_path)

    def add_motto(connection: sqlite3.Connection) -> None:
        connection.execute("ALTER TABLE covenant ADD COLUMN motto TEXT")

    def fill_motto(connection: sqlite3.Connection) -> None:
        connection.execute("UPDATE covenant SET motto = 'Lux'")

    chain = (*MIGRATIONS, add_motto, fill_motto)
    writer.open_existing(path, chain).close()

    raw = sqlite3.connect(path)
    assert raw.execute("SELECT motto FROM covenant").fetchall() == [("Lux",)]
    raw.close()
    assert _user_version(path) == len(MIGRATIONS) + 2


def test_a_migration_that_fails_leaves_the_saga_as_it_was(tmp_path: Path):
    path = _saga(tmp_path)

    def add_motto(connection: sqlite3.Connection) -> None:
        connection.execute("ALTER TABLE covenant ADD COLUMN motto TEXT")

    def broken(connection: sqlite3.Connection) -> None:
        connection.execute("UPDATE nowhere SET x = 1")

    with pytest.raises(sqlite3.OperationalError):
        writer.open_existing(path, (*MIGRATIONS, add_motto, broken))

    assert _user_version(path) == len(MIGRATIONS)
    with SagaStore.open(path) as saga:
        assert saga.get(Covenant, "cov-1").record.name == "Durenmar"
    raw = sqlite3.connect(path)
    columns = [row[1] for row in raw.execute("PRAGMA table_info(covenant)")]
    raw.close()
    assert "motto" not in columns


def test_a_saga_made_before_the_diary_gains_one_when_opened(tmp_path: Path):
    path = tmp_path / "Durenmar.armarius"

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body) "
            "VALUES (1, 1220, 'Spring', 0, '{\"name\": \"Durenmar\"}')"
        )

    writer.create(path, seed, MIGRATIONS[:1]).close()

    with SagaStore.open(path) as saga:
        assert saga.diary() == []
        with saga.write() as tx:
            tx.put(Covenant(id="cov-1", name="Durenmar"))
            tx.write_diary("", "Durenmar was founded.")
        assert [entry.words for entry in saga.diary()] == ["Durenmar was founded."]
    assert _user_version(path) == len(MIGRATIONS)


def test_a_diary_entry_from_before_entries_kept_their_records_says_so(tmp_path: Path):
    path = tmp_path / "Durenmar.armarius"

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body) "
            "VALUES (1, 1220, 'Spring', 1, '{\"name\": \"Durenmar\"}')"
        )
        connection.execute(
            "INSERT INTO diary (change_counter, year, season, actor, words) "
            "VALUES (1, 1220, 'Spring', '', 'Durenmar was founded.')"
        )

    writer.create(path, seed, MIGRATIONS[:2]).close()

    with SagaStore.open(path) as saga:
        assert [(e.words, e.about) for e in saga.diary()] == [
            ("Durenmar was founded.", None)
        ]


def test_a_date_set_before_every_seat_read_of_it_keeps_its_readers(tmp_path: Path):
    path = tmp_path / "Durenmar.armarius"

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, month, day, night, change_counter, body, "
            "saga_id) VALUES (1, 1220, 3, 1, 0, 1, '{\"name\": \"Durenmar\"}', 'v22')"
        )
        connection.execute(
            "INSERT INTO diary (change_counter, year, month, day, night, actor, words, "
            "about) VALUES (1, 1220, 3, 1, 0, '', "
            "'The date was set by hand to the morning of 1 March 1220.', '[]')"
        )

    writer.create(path, seed, MIGRATIONS[:22]).close()
    with SagaStore.open(path) as saga:
        assert [(e.about, e.read_by_all) for e in saga.diary()] == [
            (frozenset(), False)
        ]


def test_a_saga_from_before_sigils_and_parentes_opens_with_neither(tmp_path: Path):
    path = tmp_path / "Durenmar.armarius"

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body) "
            "VALUES (1, 1220, 'Spring', 1, '{\"name\": \"Durenmar\"}')"
        )
        for record_id in ("filius", "parens"):
            connection.execute(
                "INSERT INTO record (id, kind, version, changed_at) "
                "VALUES (?, 'character', 1, 1)",
                (record_id,),
            )
            connection.execute(
                "INSERT INTO character (id, owner, body) VALUES (?, '', ?)",
                (record_id, '{"name": "Tremere"}'),
            )

    writer.create(path, seed, MIGRATIONS[:4]).close()

    filius = Character(id="filius", name="Tremere")
    held = replace(filius, sigil_holder_id="parens", parens_id="parens")
    with SagaStore.open(path) as saga:
        found = [stored.record for stored in saga.find(Character)]
        assert found == [filius, replace(filius, id="parens")]
        with saga.write() as tx:
            tx.put(held)
    assert _user_version(path) == len(MIGRATIONS)

    with SagaStore.open(path) as saga:
        assert saga.get(Character, "filius").record == held
        with pytest.raises(LinkError), saga.write() as tx:
            tx.delete(Character, "parens")
        with pytest.raises(ValueError, match="their own"):
            replace(held, sigil_holder_id="filius")
        with saga.write() as tx:
            tx.put(filius)
            tx.delete(Character, "parens")
        assert [stored.record for stored in saga.find(Character)] == [filius]


def test_a_v6_saga_gains_empty_saved_seat_tables_without_altering_game_state(
    tmp_path: Path,
):
    path = tmp_path / "Durenmar.armarius"

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body, saga_id) "
            "VALUES (1, 1220, 'Spring', 1, '{\"name\": \"Durenmar\"}', 'saga-v6')"
        )
        connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) "
            "VALUES ('cov-1', 'covenant', 1, 1)"
        )
        connection.execute(
            "INSERT INTO covenant (id, body) VALUES ('cov-1', '{\"name\": \"Durenmar\"}')"
        )

    writer.create(path, seed, MIGRATIONS[:6]).close()
    assert _user_version(path) == 6

    with SagaStore.open(path) as saga:
        assert _user_version(path) == len(MIGRATIONS)
        assert saga.change_counter == 1
        covenant = saga.get(Covenant, "cov-1").record
        assert replace(covenant, place_id=None) == Covenant(id="cov-1", name="Durenmar")
        saved = saga.seats().saved_seats()
        assert saved.players == ()
        assert saved.devices == ()
        assert saved.invites == ()
        assert saved.join_requests == ()
        assert saved.passcode_requests == ()
        assert saga.saga_sources() == ()


def test_a_v8_saga_keeps_what_its_packs_delivered_and_has_no_entry_deleted(
    tmp_path: Path,
):
    path = tmp_path / "Durenmar.armarius"
    entries = tuple(
        SourceEntry(id=f"pp:{name}", entry='{"now": 1}', delivered='{"then": 1}')
        for name in ("willow", "alder")
    )

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body, saga_id) "
            "VALUES (1, 1220, 'Spring', 1, '{\"name\": \"Durenmar\"}', 'saga-v8')"
        )
        connection.execute(
            "INSERT INTO saga_source (id, prefix, title, abbreviation, in_play) "
            "VALUES ('source-1', 'pp', 'Practice Pack', 'PP', 0)"
        )
        connection.executemany(
            "INSERT INTO source_entry (source_id, entry_id, entry, delivered) "
            "VALUES ('source-1', ?, ?, ?)",
            [(e.id, e.entry, e.delivered) for e in entries],
        )

    writer.create(path, seed, MIGRATIONS[:8]).close()

    with SagaStore.open(path) as saga:
        assert _user_version(path) == len(MIGRATIONS)
        [source] = saga.saga_sources()
        assert source == SagaSource(
            id="source-1",
            prefix="pp",
            title="Practice Pack",
            abbreviation="PP",
            in_play=False,
            entries=entries,
        )
        assert source.deleted_ids == ()
        with saga.write() as tx:
            tx.remove_source("source-1")
    raw = sqlite3.connect(path)
    assert raw.execute("SELECT count(*) FROM source_entry").fetchone() == (0,)
    raw.close()


def test_a_v9_saga_gains_storyguide_change_table_without_altering_data(
    tmp_path: Path,
):
    path = tmp_path / "Durenmar.armarius"

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body, saga_id) "
            "VALUES (1, 1220, 'Spring', 3, '{\"name\": \"Durenmar\"}', 'saga-v9')"
        )
        connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) "
            "VALUES ('cov-1', 'covenant', 2, 2)"
        )
        connection.execute(
            "INSERT INTO covenant (id, body) VALUES ('cov-1', '{\"name\": \"Durenmar\"}')"
        )

    writer.create(path, seed, MIGRATIONS[:9]).close()
    assert _user_version(path) == 9

    with SagaStore.open(path) as saga:
        assert _user_version(path) == len(MIGRATIONS) == 45
        assert saga.change_counter == 3
        covenant = saga.get(Covenant, "cov-1").record
        assert replace(covenant, place_id=None) == Covenant(id="cov-1", name="Durenmar")
        assert not saga.other_storyguide_changed_since(0, "sg1")
        with saga.write() as tx:
            tx.put(Covenant(id="cov-1", name="Durenmar"))
            tx.record_storyguide_change("sg2")
        assert saga.other_storyguide_changed_since(3, "sg1")
        assert not saga.other_storyguide_changed_since(3, "sg2")


def test_a_v10_saga_gains_stained_glass_medallion_style_without_altering_data(
    tmp_path: Path,
):
    path = tmp_path / "Durenmar.armarius"
    original_body = '{"name": "Durenmar"}'

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body, saga_id) "
            "VALUES (1, 1220, 'Spring', 4, ?, 'saga-v10')",
            (original_body,),
        )
        connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) "
            "VALUES ('cov-1', 'covenant', 2, 2)"
        )
        connection.execute(
            "INSERT INTO covenant (id, body) VALUES ('cov-1', '{\"name\": \"Durenmar\"}')"
        )

    # A failure after the body backfill rolls back whole to v10 and the original body.
    failing = tmp_path / "Rollback.armarius"
    writer.create(failing, seed, MIGRATIONS[:10]).close()
    original_v11 = MIGRATIONS[10]

    def failing_v11(connection: sqlite3.Connection) -> None:
        original_v11(connection)
        raise RuntimeError("disk full during v11 migration")

    with pytest.raises(RuntimeError, match="disk full"):
        writer.open_existing(failing, (*MIGRATIONS[:10], failing_v11)).close()
    assert _user_version(failing) == 10
    with sqlite3.connect(failing) as conn:
        assert conn.execute("SELECT body FROM saga WHERE id = 1").fetchone() == (
            original_body,
        )

    writer.create(path, seed, MIGRATIONS[:10]).close()
    assert _user_version(path) == 10

    with SagaStore.open(path) as saga:
        assert _user_version(path) == len(MIGRATIONS) == 45
        assert saga.change_counter == 4
        assert saga.info().medallions == "stained_glass"
        covenant = saga.get(Covenant, "cov-1").record
        assert replace(covenant, place_id=None) == Covenant(id="cov-1", name="Durenmar")
        with sqlite3.connect(path) as conn:
            raw_body = conn.execute("SELECT body FROM saga WHERE id = 1").fetchone()[0]
        assert json.loads(raw_body)["medallions"] == "stained_glass"
        with saga.write() as tx:
            tx.set_info(replace(saga.info(), medallions="wax_seal"))
    with SagaStore.open(path) as saga:
        assert saga.info().medallions == "wax_seal"


def test_a_v11_saga_gains_default_who_rolls_without_altering_data(
    tmp_path: Path,
):
    path = tmp_path / "Durenmar.armarius"
    original_body = '{"medallions": "wax_seal", "name": "Durenmar"}'

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body, saga_id) "
            "VALUES (1, 1220, 'Spring', 5, ?, 'saga-v11')",
            (original_body,),
        )

    failing = tmp_path / "Rollback.armarius"
    writer.create(failing, seed, MIGRATIONS[:11]).close()
    original_v12 = MIGRATIONS[11]

    def failing_v12(connection: sqlite3.Connection) -> None:
        original_v12(connection)
        raise RuntimeError("disk full during v12 migration")

    with pytest.raises(RuntimeError, match="disk full"):
        writer.open_existing(failing, (*MIGRATIONS[:11], failing_v12)).close()
    assert _user_version(failing) == 11
    with sqlite3.connect(failing) as conn:
        assert conn.execute("SELECT body FROM saga WHERE id = 1").fetchone() == (
            original_body,
        )

    writer.create(path, seed, MIGRATIONS[:11]).close()
    assert _user_version(path) == 11

    with SagaStore.open(path) as saga:
        assert _user_version(path) == len(MIGRATIONS) == 45
        assert saga.change_counter == 5
        assert saga.info().medallions == "wax_seal"
        assert (saga.info().who_rolls, saga.info().aura_changes) == ("app", ())
        with sqlite3.connect(path) as conn:
            raw_body = conn.execute("SELECT body FROM saga WHERE id = 1").fetchone()[0]
        assert json.loads(raw_body)["who_rolls"] == "app"
        with saga.write() as tx:
            tx.set_info(replace(saga.info(), who_rolls="allowed"))
    with SagaStore.open(path) as saga:
        assert saga.info().who_rolls == "allowed"


@pytest.mark.parametrize(
    ("damage", "info", "refused"),
    [
        ({}, {}, None),
        ({"revealed": None}, {}, "holds a Saga date already"),
        ({}, {"date": None}, "holds a Saga date already"),
        # More digits than Python reads, which SQLite takes for good JSON.
        ({"pages": "LONG"}, {}, "The saga is damaged"),
        ({}, {"pages": "LONG"}, "The saga is damaged"),
    ],
)
def test_a_v15_sagas_seasons_become_the_first_morning_of_each(
    tmp_path: Path,
    damage: dict[str, object],
    info: dict[str, object],
    refused: str | None,
):
    """Years the calendar lacks move to its nearest. A Secret with no year is
    hidden still, and one with a year alone was revealed that Spring."""
    seasons = [
        (1219, "Winter", SagaDate(year=1219, month=12, day=1)),
        (1220, "Summer", SagaDate(year=1220, month=6, day=1)),
        (0, "Autumn", SagaDate(year=1, month=9, day=1)),
        (12_000, "Winter", SagaDate(year=9999, month=12, day=1)),
    ]
    secrets_then: list[tuple[int | None, str | None, SagaDate | None]] = [
        *seasons,
        (None, None, None),
        (None, "Winter", None),
        (1218, None, SagaDate(year=1218, month=3, day=1)),
    ]
    held = [
        {"id": f"s-{at}", "title": "", "text": "Told."}
        | {"revealed_year": year, "revealed_season": season}
        for at, (year, season, _) in enumerate(secrets_then)
    ]
    held.append({"id": "s-bare", "title": "", "text": "Untold.", **damage})
    body, saga_body = (
        json.dumps(fields).replace('"LONG"', "9" * 5000)
        for fields in (
            {"name": "Durenmar", "secrets": held},
            {"name": "Durenmar", **info},
        )
    )
    held_by = (("covenant-1", body), ("character-1", body))

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body, saga_id) "
            "VALUES (1, 1220, 'Autumn', 3, ?, 'saga-v15')",
            (saga_body,),
        )
        connection.executemany(
            "INSERT INTO diary (change_counter, year, season, actor, words) "
            "VALUES (1, ?, ?, '', 'Old.')",
            [each[:2] for each in seasons],
        )
        connection.execute(
            "INSERT INTO record (id, kind, version, changed_at) VALUES "
            "('covenant-1', 'covenant', 2, 2), ('character-1', 'character', 2, 2)"
        )
        connection.execute("INSERT INTO covenant (id, body) VALUES (?, ?)", held_by[0])
        connection.execute(
            "INSERT INTO character (id, owner, body) VALUES (?, '', ?)", held_by[1]
        )

    path = tmp_path / "Durenmar.armarius"
    writer.create(path, seed, MIGRATIONS[:15]).close()
    before = path.read_bytes()
    if refused is not None:
        with pytest.raises(InvalidRecord, match=refused):
            SagaStore.open(path)
        assert path.read_bytes() == before
        return

    with SagaStore.open(path) as saga:
        assert saga.info().date == SagaDate(year=1220, month=9, day=1)
        assert [each.date for each in saga.diary()] == [each[2] for each in seasons]
        for stored in (
            saga.get(Covenant, "covenant-1"),
            saga.get(Character, "character-1"),
        ):
            assert (stored.version, saga.change_counter) == (2, 3)
            assert [each.revealed for each in stored.record.secrets] == [
                *(each[2] for each in secrets_then),
                None,
            ]


def test_a_v16_sagas_last_season_can_still_be_undone(tmp_path: Path):
    path = _saga(tmp_path)
    with SagaStore.open(path) as saga:
        before, read = saga.info(), WholeSaga(saga.change_counter)
    with writer_on(path) as single:
        asked = AdvanceSeason(actor=Desk(), read=read)
        assert isinstance(single.submit(asked).result(10), Applied)
    set_user_version(path, 16)

    with writer_on(path) as single:
        assert isinstance(single.submit(UndoAdvance(actor=Desk())).result(10), Applied)
    with SagaStore.open(path) as saga:
        assert saga.info() == before


def test_a_v17_saga_loses_its_typed_armor_and_encumbrance_and_nothing_else(
    tmp_path: Path,
):
    """A failure part way leaves the saga as it was."""
    typed = {"name": "Hugo", "stamina": 2, "armor_protection": 9, "encumbrance": 3}

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, month, day, night, change_counter, body, "
            "saga_id) VALUES (1, 1220, 3, 1, 0, 4, '{\"name\": \"Durenmar\"}', 'v17')"
        )
        for record_id in ("ch-1", "ch-2"):
            connection.execute(
                "INSERT INTO record (id, kind, version, changed_at) "
                "VALUES (?, 'character', 2, 2)",
                (record_id,),
            )
            connection.execute(
                "INSERT INTO character (id, owner, body) VALUES (?, 'ana', ?)",
                (record_id, json.dumps(typed)),
            )

    def failing(connection: sqlite3.Connection) -> None:
        MIGRATIONS[17](connection)
        raise RuntimeError("disk full")

    path = tmp_path / "Durenmar.armarius"
    writer.create(path, seed, MIGRATIONS[:17]).close()
    with pytest.raises(RuntimeError, match="disk full"):
        writer.open_existing(path, (*MIGRATIONS[:17], failing))
    assert _user_version(path) == 17
    with sqlite3.connect(path) as raw:
        bodies = raw.execute("SELECT body FROM character").fetchall()
    assert [json.loads(body) for (body,) in bodies] == [typed, typed]

    with SagaStore.open(path) as saga:
        assert saga.change_counter == 4
        for record_id in ("ch-1", "ch-2"):
            stored = saga.get(Character, record_id)
            hugo = Character(id=record_id, name="Hugo", stamina=2, owner="ana")
            assert (stored.record, stored.version) == (hugo, 2)


@pytest.mark.parametrize("filled", [False, True])
def test_a_v13_sagas_diary_ids_are_looked_up_once_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filled: bool
):
    """An id the Diary holds is never given to a new record, and an entry about
    a removed record isn't taken for one about the next to have its id."""
    old, read, fresh = "aa" * 12, "bb" * 12, "cc" * 12
    diary = [
        (json.dumps([f"covenant-{old}", "cov-1"]), json.dumps(["ch-1", "cov-1"])),
        ("[]", None),
        ("[]", json.dumps(["ch-1", f"covenant-{read}"])),
    ]
    if not filled:
        diary.clear()

    def seed(connection: sqlite3.Connection) -> None:
        connection.execute(
            "INSERT INTO saga (id, year, season, change_counter, body, saga_id) "
            "VALUES (1, 1220, 'Spring', 3, '{\"name\": \"Durenmar\"}', 'saga-v13')"
        )
        connection.executemany(
            "INSERT INTO diary (change_counter, year, season, actor, words, records, "
            "about) VALUES (1, 1220, 'Spring', '', 'Old.', ?, ?)",
            diary,
        )

    def failing(connection: sqlite3.Connection) -> None:
        MIGRATIONS[13](connection)
        raise RuntimeError("disk full")

    path = tmp_path / "Durenmar.armarius"
    writer.create(path, seed, MIGRATIONS[:13]).close()
    with pytest.raises(RuntimeError, match="disk full"):
        writer.open_existing(path, (*MIGRATIONS[:13], failing))
    assert _user_version(path) == 13

    tokens = iter((old, read, fresh))
    monkeypatch.setattr(secrets, "token_hex", lambda _n=12: next(tokens))
    with SagaStore.open(path) as saga:
        assert _user_version(path) == len(MIGRATIONS)
        assert [e.about for e in saga.diary()] == [
            None if about is None else frozenset(json.loads(about))
            for _, about in diary
        ]
        with saga.write() as tx:
            made = tx.create(Covenant(id="", name="Fengheld"))
            tx.put(Covenant(id="cov-1", name="Durenmar"))
        assert made == f"covenant-{fresh if filled else old}"
        kept = [None, None, frozenset({"ch-1", f"covenant-{read}"})] if filled else []
        assert [e.about for e in saga.diary()] == kept
