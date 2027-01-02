"""Whole-saga JSON export and import, through the store's door."""

from __future__ import annotations

import functools
import json
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import JSON_VALUES, drop_places, keep_line
from hypothesis import given
from hypothesis import strategies as st

from armarius.diary_lines import DiarySource
from armarius.records import (
    Activity,
    Character,
    Covenant,
    PlanSubject,
    SagaDate,
    SagaInfo,
    SagaSource,
    SeasonPlan,
    Secret,
    SourceEntry,
    TakenEntry,
    TypedBook,
    TypedTeacher,
)
from armarius.store import (
    DiaryEntry,
    InvalidRecord,
    LinkError,
    NewerSaga,
    Overflow,
    SagaStore,
    SavedInvite,
    SavedJoinRequest,
    SavedPasscodeRequest,
    SavedPlayer,
    StoreError,
)
from armarius.store.game_state import FORMAT_VERSION
from armarius.store.transfer import export_saga, import_saga

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x01" * 32
AUTUMN = SagaDate(year=1220, month=9, day=1)
WINTER = SagaDate(year=1220, month=12, day=1)
LAMP = DiarySource(
    record_ids=frozenset({"lamp", "owls"}),
    unnamed="Bonisagus read a book.",
    player_knew=True,
    known_to=frozenset({"host", "sg"}),
)


@pytest.fixture
def saga(tmp_path: Path):
    store = SagaStore.create(
        tmp_path / "Durenmar.armarius",
        SagaInfo(name="Durenmar", date=AUTUMN),
    )
    with store.write() as tx:
        portrait = tx.keep_picture("portraits", PNG)
        tx.keep_picture("maps", JPEG)
        tx.put(Covenant(id="cov-1", name="Durenmar"))
        tx.put(
            Character(
                id="ch-1",
                name="Bonisagus",
                covenant_id="cov-1",
                owner="seat-1",
                portrait=portrait,
                concept="Founder",
            )
        )
        # Each holds the other's voting sigil, so neither can be read in first.
        tx.put(
            Character(
                id="ch-2",
                name="Tremere",
                sigil_holder_id="ch-1",
                parens_name="Fortunata",
                parens_house="house_bonisagus",
            )
        )
        founder = store.get(Character, "ch-1").record
        tx.put(replace(founder, sigil_holder_id="ch-2", parens_id="ch-2"))
        tx.keep_overflow("ch-1", "Houses of Hermes: Societates", "lineage", ["a"])
        tx.write_diary("", "Durenmar was founded.", {"cov-1", "ch-1"})
    with store.write() as tx:
        tx.set_info(SagaInfo(name="Durenmar", date=WINTER))
        tx.write_diary("seat-1", "The saga moved on to Winter 1220.", as_player=True)
    with store.write() as tx:
        tx.set_info(SagaInfo(name="Durenmar", date=WINTER))
        tx.write_diary("", "The date was set by hand.", read_by_all=True)
        keep_line(
            tx,
            WINTER,
            "seat-1",
            "Bonisagus read the Lamp.",
            {"ch-1"},
            kind="season",
            named={"cov-1"},
            named_known_to=set(),
            source=LAMP,
            activity="Study",
        )
    with store.write() as tx:
        tx.mark_undone(store.change_counter)
        keep_line(tx, WINTER, "", "The date was put back.", kind="a later kind")
    yield store
    store.close()


def _target(tmp_path: Path) -> Path:
    (tmp_path / "copy").mkdir(exist_ok=True)
    return tmp_path / "copy" / "Durenmar.armarius"


def test_an_exported_saga_imports_whole(saga: SagaStore, tmp_path: Path):
    with saga.write() as tx:
        founder = saga.get(Character, "ch-1").record
        tx.put(replace(founder, seasons_start_age=5))
        brawl = PlanSubject(ability_id="ab_brawl")
        plan = SeasonPlan(
            id="plan-1",
            character_id="ch-1",
            year=1200,
            season="Spring",
            activity=Activity(name="trained", subjects=(brawl,)),
            typed_teacher=TypedTeacher(name="Old Wat", score=5, has_parma=True),
        )
        tx.put(plan)
        read = Activity(name="reading", subjects=(brawl,))
        typed = TypedBook(title="De Arte", kind="summa", quality=6, level=4)
        tx.put(
            replace(
                plan,
                id="plan-2",
                season="Summer",
                activity=read,
                typed_teacher=None,
                typed_book=typed,
            )
        )
    text = export_saga(saga)

    with import_saga(text, _target(tmp_path)) as copy:
        assert copy.info() == saga.info()
        assert [s.record for s in copy.find(Character)] == [
            s.record for s in saga.find(Character)
        ]
        assert [s.record for s in copy.season_plans(character_id="ch-1")] == [
            s.record for s in saga.season_plans(character_id="ch-1")
        ]
        assert copy.find(Covenant)[0].record == Covenant(id="cov-1", name="Durenmar")
        assert copy.overflow("ch-1") == [
            Overflow("ch-1", "Houses of Hermes: Societates", "lineage", ["a"])
        ]
        portrait = copy.get(Character, "ch-1").record.portrait
        assert portrait is not None and copy.picture(portrait) == PNG
        assert export_saga(copy) == text


def test_the_diary_imports_in_its_order(saga: SagaStore, tmp_path: Path):
    with import_saga(export_saga(saga), _target(tmp_path)) as copy:
        assert [replace(e, change_counter=0) for e in copy.diary()] == [
            DiaryEntry(
                0,
                AUTUMN,
                "",
                "Durenmar was founded.",
                frozenset({"cov-1", "ch-1"}),
                kind="unlisted",
            ),
            DiaryEntry(
                0,
                WINTER,
                "seat-1",
                "The saga moved on to Winter 1220.",
                as_player=True,
                kind="unlisted",
            ),
            DiaryEntry(
                0,
                WINTER,
                "",
                "The date was set by hand.",
                read_by_all=True,
                kind="unlisted",
                undone=True,
            ),
            DiaryEntry(
                0,
                WINTER,
                "seat-1",
                "Bonisagus read the Lamp.",
                frozenset({"ch-1"}),
                kind="season",
                named=frozenset({"cov-1"}),
                # Nobody, which isn't the None that is every storyguide.
                named_known_to=frozenset(),
                source=LAMP,
                activity="Study",
                undone=True,
            ),
            DiaryEntry(0, WINTER, "", "The date was put back.", kind="a later kind"),
        ]
        later = copy.change_counter + 1
        with copy.write() as tx:
            tx.put(Covenant(id="cov-2", name="Crintera"))
            tx.write_diary("", "Crintera was founded.")
        assert [e.change_counter for e in copy.diary()][-1] == later


def test_a_picture_whose_file_had_gone_stays_missing_after_import(
    saga: SagaStore, tmp_path: Path
):
    portrait = saga.get(Character, "ch-1").record.portrait
    assert portrait is not None
    (saga.path.with_name("Durenmar.pictures") / "portraits" / portrait).unlink()

    with import_saga(export_saga(saga), _target(tmp_path)) as copy:
        assert copy.missing_pictures() == [(portrait, "portraits")]


def _broken(text: str, change: Any) -> str:
    document = json.loads(text)
    change(document)
    return json.dumps(document)


def _drop_covenant(document: dict[str, Any]) -> None:
    document["records"]["covenant"] = []


def _drop_holder(document: dict[str, Any]) -> None:
    del document["records"]["character"][1]


def _bad_record(document: dict[str, Any]) -> None:
    document["records"]["character"][0]["name"] = 3


def _gear_with_no_id(document: dict[str, Any]) -> None:
    document["records"]["character"][0]["gear"] = [{"id": "", "name": "Rope"}]


def _swapped_picture(document: dict[str, Any]) -> None:
    document["pictures"][0]["data"] = document["pictures"][1]["data"]


def _newer(document: dict[str, Any]) -> None:
    """What a later version holds isn't what this one knows."""
    document["format_version"] = 99
    document["info"] = document["surprise"] = "elsewhere"


def _unknown_kind(document: dict[str, Any]) -> None:
    document["records"]["dragon"] = []


def _twice_named(document: dict[str, Any]) -> None:
    document["records"]["character"].append(
        {**document["records"]["character"][0], "name": "Trianoma"}
    )


def _twice_kept(document: dict[str, Any]) -> None:
    document["overflow"].append({**document["overflow"][0], "value": ["b"]})


def _wordless_diary(document: dict[str, Any]) -> None:
    document["diary"][0]["words"] = ""


def _blank_diary(document: dict[str, Any]) -> None:
    document["diary"][0]["words"] = "   "


def _not_ascii(document: dict[str, Any]) -> None:
    document["pictures"][0]["data"] = "é"


def _far_year(document: dict[str, Any]) -> None:
    document["info"]["date"]["year"] = 2**63


def _no_such_day(document: dict[str, Any]) -> None:
    document["diary"][0]["date"]["day"] = 31


def _older(document: dict[str, Any]) -> None:
    """As version 1 had it, which dated by year and season alone."""

    def undated(fields: dict[str, Any], date: str, prefix: str = "") -> None:
        held = fields.pop(date)
        season = held and {3: "Spring", 6: "Summer", 9: "Autumn", 12: "Winter"}
        fields[f"{prefix}year"] = held and held["year"]
        fields[f"{prefix}season"] = season and season[held["month"]]

    drop_places(document)
    document["format_version"] = 1
    undated(document["info"], "date")
    for line in document["diary"]:
        undated(line, "date")
    for kind in document["records"].values():
        for secret in (each for record in kind for each in record["secrets"]):
            undated(secret, "revealed", "revealed_")


def _placeless(text: str) -> dict[str, Any]:
    """An export without the Place its covenant was given as it came in."""
    document = json.loads(text)
    assert len(document["records"]["place"]) == 1
    document["records"]["place"] = []
    document["records"]["covenant"][0]["place_id"] = None
    return document


def _older_with_a_date(document: dict[str, Any]) -> None:
    dated = dict(document["info"]["date"])
    _older(document)
    document["info"]["date"] = dated


def _older_with_no_such_season(document: dict[str, Any]) -> None:
    _older(document)
    document["diary"][0]["season"] = "Harvest"


@pytest.mark.parametrize(
    ("change", "error", "why"),
    [
        (_drop_covenant, LinkError, "links to something"),
        (_drop_holder, LinkError, "character 'ch-1' not saved: it links to something"),
        (_bad_record, InvalidRecord, "character 'ch-1' in the import is damaged"),
        (_gear_with_no_id, InvalidRecord, "a piece of gear has no id"),
        (_swapped_picture, InvalidRecord, "doesn't match its bytes"),
        (_newer, NewerSaga, "newer Armarius"),
        (_unknown_kind, InvalidRecord, "dragon"),
        (_twice_named, InvalidRecord, "'ch-1' twice"),
        (_twice_kept, InvalidRecord, "'lineage' twice"),
        (_not_ascii, InvalidRecord, "isn't base64"),
        (_wordless_diary, InvalidRecord, r"diary\.0\.words"),
        (_blank_diary, InvalidRecord, r"diary\.0\.words"),
        (_far_year, InvalidRecord, r"saga '\?' in the import is damaged"),
        (_no_such_day, InvalidRecord, r"diary\.0\.date"),
        (_older_with_a_date, InvalidRecord, "holds a Saga date already"),
        (_older_with_no_such_season, InvalidRecord, r"diary\.0\."),
    ],
)
def test_an_invalid_import_is_refused_whole(
    saga: SagaStore, tmp_path: Path, change: Any, error: type[Exception], why: str
):
    target = _target(tmp_path)

    with pytest.raises(error, match=why):
        import_saga(_broken(export_saga(saga), change), target)

    assert list(target.parent.iterdir()) == []


def test_an_older_export_imports_with_no_diary_and_an_id_for_each_copy(
    saga: SagaStore, tmp_path: Path
):
    def no_diary(document: dict[str, Any]) -> None:
        del document["diary"]
        held = [{"id": "vf_tough"}, {"id": "vf_tough"}]
        document["records"]["character"][0]["virtues_and_flaws"] = held

    with import_saga(_broken(export_saga(saga), no_diary), _target(tmp_path)) as copy:
        assert copy.diary() == []
        record = copy.get(Character, "ch-1").record
        assert record.name == "Bonisagus"
        ids = {held.copy_id for held in record.virtues_and_flaws}
        assert len(ids) == 2 and "" not in ids

    def no_id_at_all(document: dict[str, Any]) -> None:
        held = [{"id": "vf_tough", "copy_id": None}]
        document["records"]["character"][0]["virtues_and_flaws"] = held

    target = _target(tmp_path).with_name("Second.armarius")
    with pytest.raises(InvalidRecord):
        import_saga(_broken(export_saga(saga), no_id_at_all), target)


def test_an_export_dated_by_season_imports_at_each_seasons_first_morning(
    saga: SagaStore, tmp_path: Path
):
    told = Secret(id="s-1", title="Debt", text="Owes the miller.", revealed=AUTUMN)
    hidden = Secret(id="s-2", title="Lineage", text="Born of the sea.")
    with saga.write() as tx:
        tx.put(Covenant(id="cov-1", name="Durenmar", secrets=(told, hidden)))
        magus = saga.get(Character, "ch-1").record
        tx.put(replace(magus, secrets=(hidden, told)))
    text = export_saga(saga)

    with import_saga(_broken(text, _older), _target(tmp_path)) as copy:
        assert _placeless(export_saga(copy)) == json.loads(text)

    huge = text.replace(f'"format_version": {FORMAT_VERSION}', '"format_version": 1')
    huge = huge.replace('"value": [', f'"value": [{"9" * 5000}, ')
    assert huge.count("9" * 5000) == huge.count('"format_version": 1,') == 1
    with pytest.raises(InvalidRecord):
        import_saga(huge, _target(tmp_path).with_name("Huge.armarius"))


def test_an_export_with_typed_armor_and_encumbrance_imports_without_them(
    saga: SagaStore, tmp_path: Path
):
    """Version 2 had them typed, version 1 too; at version 3 they are refused
    as anything unknown is."""

    def typed(document: dict[str, Any]) -> None:
        drop_places(document)
        document["format_version"] = 2
        for each in document["records"]["character"]:
            each |= {"armor_protection": 9, "encumbrance": 3}

    def typed_and_dated_by_season(document: dict[str, Any]) -> None:
        typed(document)
        _older(document)

    def unasked(document: dict[str, Any]) -> None:
        typed(document)
        document["format_version"] = 3

    text = export_saga(saga)
    for at, change in enumerate((typed, typed_and_dated_by_season)):
        target = _target(tmp_path).with_name(f"{at}.armarius")
        with import_saga(_broken(text, change), target) as copy:
            assert _placeless(export_saga(copy)) == json.loads(text)
    with pytest.raises(InvalidRecord, match="damaged"):
        import_saga(_broken(text, unasked), _target(tmp_path).with_name("3.armarius"))


def test_text_that_isnt_an_export_is_refused(tmp_path: Path):
    target = _target(tmp_path)

    with pytest.raises(InvalidRecord):
        import_saga("{not json", target)
    with pytest.raises(InvalidRecord):
        import_saga('{"format": "something else"}', target)

    assert list(target.parent.iterdir()) == []


def test_an_import_never_overwrites_a_saga(saga: SagaStore):
    with pytest.raises(FileExistsError):
        import_saga(export_saga(saga), saga.path)


def test_an_import_leaves_other_files_beside_it_alone(saga: SagaStore, tmp_path: Path):
    target = _target(tmp_path)
    neighbour = target.with_name("Durenmar.importing.armarius")
    neighbour.write_bytes(b"someone else's")

    import_saga(export_saga(saga), target).close()

    assert neighbour.read_bytes() == b"someone else's"
    assert sorted(p.name for p in target.parent.iterdir()) == [
        "Durenmar.armarius",
        "Durenmar.armarius.lock",
        "Durenmar.importing.armarius",
        "Durenmar.pictures",
    ]


def test_unplaced_values_whose_words_run_together_both_import(
    saga: SagaStore, tmp_path: Path
):
    with saga.write() as tx:
        tx.keep_overflow(None, "A B", "C", 1)
        tx.keep_overflow(None, "A", "B C", 2)

    with import_saga(export_saga(saga), _target(tmp_path)) as copy:
        assert len(copy.overflow(None)) == 2


def test_the_export_carries_its_format_version(saga: SagaStore):
    assert json.loads(export_saga(saga))["format_version"] == 19


def test_an_empty_saga_round_trips(tmp_path: Path):
    with SagaStore.create(
        tmp_path / "Empty.armarius", SagaInfo(name="Empty", date=WINTER)
    ) as empty:
        text = export_saga(empty)

    with import_saga(text, _target(tmp_path)) as copy:
        assert export_saga(copy) == text
        assert copy.find(Character) == []


def test_a_large_saga_round_trips(tmp_path: Path):
    with SagaStore.create(
        tmp_path / "Big.armarius", SagaInfo(name="Big", date=WINTER)
    ) as big:
        with big.write() as tx:
            tx.put(Covenant(id="cov", name="Covenant"))
            for n in range(3000):
                tx.put(Character(id=f"ch-{n:05}", name=f"Grog {n}", covenant_id="cov"))
        text = export_saga(big)

    with import_saga(text, _target(tmp_path)) as copy:
        assert len(copy.find(Character)) == 3000


def test_export_and_import_carry_player_names_and_roles_without_secrets(
    saga: SagaStore, tmp_path: Path
):
    """Exports carry Players' ids, names and roles only: never passcode salts
    or digests, Device credentials, unused Invites, join requests or passcode
    requests; imports refuse any file carrying those secret fields."""
    pin = "a1" * 32
    salt, digest = "11" * 16, "22" * 32
    cred_hash, req_cred, inv_hash = "33" * 32, "44" * 32, "55" * 32
    seats = saga.seats()
    ana = seats.add_player(
        SavedPlayer(
            id="seat-1",
            name="Ana",
            role="player",
            passcode_salt=salt,
            passcode_digest=digest,
        )
    )
    sg = seats.create_player("Marcus", "storyguide", salt, digest)
    seats.save_invite(
        SavedInvite(
            code_hash=inv_hash, player_id=ana.id, host_pin=pin, expires_at=9999999.0
        ),
        now=100.0,
    )
    seats.redeem_invite(
        inv_hash,
        SavedJoinRequest(
            id="dev-1",
            player_id=ana.id,
            credential_hash=cred_hash,
            name="Laptop",
            words=("alpha", "bravo", "charlie"),
            host_pin=pin,
            state="waiting",
            expires_at=9999999.0,
        ),
        now=100.0,
    )
    seats.approve_device("dev-1", host_pin=pin, now=100.0)
    seats.save_passcode_request(
        SavedPasscodeRequest(
            player_id=ana.id, computer_id="dev-1", host_pin=pin, requested_at=101.0
        )
    )
    seats.save_invite(
        SavedInvite(
            code_hash="66" * 32, player_id=sg.id, host_pin=pin, expires_at=9999999.0
        ),
        now=100.0,
    )
    seats.redeem_invite(
        "66" * 32,
        SavedJoinRequest(
            id="req-1",
            player_id=sg.id,
            credential_hash=req_cred,
            name="Study",
            words=("delta", "echo", "foxtrot"),
            host_pin=pin,
            state="waiting",
            expires_at=9999999.0,
        ),
        now=100.0,
    )
    seats.save_invite(
        SavedInvite(
            code_hash="77" * 32, player_id=sg.id, host_pin=pin, expires_at=9999999.0
        ),
        now=100.0,
    )

    text = export_saga(saga)
    for forbidden in (
        salt,
        digest,
        cred_hash,
        req_cred,
        "77" * 32,
        "Laptop",
        "alpha",
        pin,
    ):
        assert forbidden not in text

    document = json.loads(text)
    assert document["players"] == sorted(
        [
            {"id": ana.id, "name": "Ana", "role": "player"},
            {"id": sg.id, "name": "Marcus", "role": "storyguide"},
        ],
        key=lambda p: p["id"],
    )

    with import_saga(text, _target(tmp_path)) as copy:
        imported = copy.seats().saved_seats()
        assert imported.players == tuple(
            sorted(
                (
                    SavedPlayer(id=ana.id, name="Ana", role="player"),
                    SavedPlayer(id=sg.id, name="Marcus", role="storyguide"),
                ),
                key=lambda p: p.id,
            )
        )
        assert imported.devices == ()
        assert imported.invites == ()
        assert imported.join_requests == ()
        assert imported.passcode_requests == ()
        assert export_saga(copy) == text

    # Older exports without `players` still import cleanly.
    no_players = _broken(text, lambda d: d.pop("players"))
    with import_saga(no_players, _target(tmp_path).with_name("Old.armarius")) as old:
        assert old.players() == ()
        assert old.seats().saved_players() == ()

    # Exports smuggling secrets or duplicate Player ids are refused whole.
    for mutator in (
        lambda d: d["players"][0].update({"passcode_digest": digest}),
        lambda d: d.update({"devices": []}),
        lambda d: d["players"].append(d["players"][0]),
    ):
        bad_target = _target(tmp_path).with_name("Bad.armarius")
        with pytest.raises(InvalidRecord):
            import_saga(_broken(text, mutator), bad_target)
        assert not bad_target.exists()


@functools.cache
def _sound_export() -> str:
    """One export with something in every part of the document."""
    with tempfile.TemporaryDirectory() as folder:
        info = SagaInfo(name="Durenmar", date=AUTUMN)
        with SagaStore.create(Path(folder) / "Durenmar.armarius", info) as store:
            with store.write() as tx:
                portrait = tx.keep_picture("portraits", PNG)
                tx.put(Covenant(id="cov-1", name="Durenmar"))
                held = (TakenEntry(id="vf_tough", copy_id="tough"),)
                tx.put(
                    Character(
                        id="ch-1",
                        name="Bonisagus",
                        covenant_id="cov-1",
                        portrait=portrait,
                        virtues_and_flaws=held,
                    )
                )
                tx.keep_overflow("ch-1", "Societates", "lineage", ["a"])
                tx.write_diary("", "Durenmar was founded.", {"ch-1"})
                tx.keep_source(
                    SagaSource(
                        id="source-fen",
                        prefix="fen",
                        title="Fen Pack",
                        abbreviation="FP",
                        in_play=True,
                        entries=(SourceEntry(id="fen:vf_born", entry="{}"),),
                        deleted_ids=("fen:vf_gone",),
                    )
                )
            store.seats().add_player(
                SavedPlayer(id="seat-1", name="Ana", role="player")
            )
            return export_saga(store)


def _places(value: Any) -> list[tuple[Any, Any]]:
    """Every place in a JSON value that can be set, as its holder and key."""
    if isinstance(value, dict):
        keys: Any = list(value)
    elif isinstance(value, list):
        keys = range(len(value))
    else:
        return []
    return [place for key in keys for place in [(value, key), *_places(value[key])]]


@given(st.data())
def test_an_export_changed_anyhow_imports_whole_or_leaves_nothing(data: st.DataObject):
    document = json.loads(_sound_export())
    if data.draw(st.booleans()):
        _older(document)
    for _ in range(data.draw(st.integers(0, 3))):
        holder, key = data.draw(st.sampled_from(_places(document)))
        holder[key] = data.draw(JSON_VALUES)
    document |= data.draw(
        st.dictionaries(
            st.sampled_from([*document, "surprise"]), JSON_VALUES, max_size=1
        )
    )
    text = json.dumps(document)
    if data.draw(st.booleans()):
        cut = data.draw(st.integers(0, len(text)))
        text = text[:cut] + data.draw(st.text(max_size=5)) + text[cut:]

    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "Copy.armarius"
        try:
            import_saga(text, target).close()
        except StoreError:
            assert list(Path(folder).iterdir()) == []
        else:
            assert target.is_file()
