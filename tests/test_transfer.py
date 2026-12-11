"""Exporting a covenant, laboratory or character and importing it into
another saga."""

from __future__ import annotations

import json
import zipfile

import pytest

from ars_magica_manager import catalog, storage, transfer
from ars_magica_manager import house_rules as hr
from ars_magica_manager import spells as spl
from ars_magica_manager.models import (
    Book,
    Character,
    CharterSeal,
    Covenant,
    DiaryEntry,
    EnchantedDevice,
    Familiar,
    GuestStay,
    Inhabitant,
    InstilledEffect,
    KnownSpell,
    LabItemBenefit,
    Laboratory,
    LabSpecialtyGrant,
    LabTextAccess,
    Possession,
    Saga,
    Spell,
    VirtueFlawInstance,
)


def _source() -> Saga:
    covenant = Covenant(id="keep", saga_id="src", name="Keep")
    magus = Character(id="leandro", name="Leandro", type="magus", covenant_id="keep")
    other = Character(id="flavia", name="Flavia", type="magus", covenant_id="keep")
    grog = Character(id="hugo", name="Hugo", type="grog", covenant_id="keep")
    lab = Laboratory(id="tower", covenant_id="keep", name="Tower", owner_id="leandro")
    magus.assigned_lab_id = "tower"
    magus.raw_vis = {"creo": 3}
    magus.diary = [DiaryEntry(1220, "Spring", "Arrived")]
    magus.lab_text_access = {
        "flavia": LabTextAccess(20, "decoded"),
        "Old Jacobus": LabTextAccess(10),
    }
    saga = Saga(
        id="src",
        name="Source Saga",
        covenants=[covenant],
        characters=[magus, other, grog],
        laboratories=[lab],
    )
    virtue = hr.add(
        saga, hr.CHARACTER, {"name": "Storm-Touched", "type": "Virtue", "tier": "Minor"}
    )
    hook = hr.add(
        saga, hr.COVENANT, {"name": "Feuding Abbot", "type": "Hook", "tier": "Major"}
    )
    lab_flaw = hr.add(
        saga, hr.LABORATORY, {"name": "Leaky Roof", "type": "Flaw", "tier": "Free"}
    )
    hr.add(saga, hr.CHARACTER, {"name": "Unused", "type": "Flaw", "tier": "Minor"})
    magus.virtues_flaws = [VirtueFlawInstance(virtue.id)]
    covenant.boons_hooks = [VirtueFlawInstance(hook.id)]
    lab.virtues_flaws = [VirtueFlawInstance(lab_flaw.id)]
    own = spl.add_invented_spell(saga, magus, "Spark of Wit", "Creo", "Mentem")
    own.level = 10
    shared = Spell(
        id="saga_ward", name="Ward of Thorns", technique="Rego", form="Herbam", level=15
    )
    saga.spells.append(shared)
    catalog_spell = next(iter(catalog.load_spell_catalog_by_id()))
    magus.spells_known = [
        KnownSpell(spell_id=own.id),
        KnownSpell(spell_id=shared.id),
        KnownSpell(spell_id=catalog_spell),
    ]
    saga.familiars.append(Familiar(id="corax", character_id="leandro", name="Corax"))
    saga.enchanted_devices.append(
        EnchantedDevice(
            "wand",
            "Wand",
            holder_kind="character",
            holder_id="leandro",
            maker_id="flavia",
        )
    )
    saga.books += [
        Book(
            id="notes",
            name="Lab Text: Spark of Wit",
            type="Lab Text",
            text_kind="Spell",
            spell_id=own.id,
            spell_name="Spark of Wit",
            owner_kind="character",
            owner_id="leandro",
            author="Leandro",
            author_id="leandro",
            raw=True,
        ),
        Book(
            id="lab_book",
            name="Lab Text: Ward of Thorns",
            type="Lab Text",
            text_kind="Spell",
            spell_id=shared.id,
            spell_name="Ward of Thorns",
            owner_kind="laboratory",
            owner_id="tower",
            author="Flavia",
            author_id="flavia",
        ),
        Book(
            id="summa",
            name="Summa of Flame",
            type="Art Summa",
            art="Ignem",
            level=10,
            quality=8,
            owner_kind="covenant",
            owner_id="keep",
        ),
    ]
    covenant.inhabitants = [
        Inhabitant(id="i1", kind="turb", name="Hugo", character_id="hugo")
    ]
    covenant.possessions = [
        Possession(
            id="v1",
            kind="vis_store",
            name="Cask",
            art="Vim",
            pawns=4,
            location_kind="laboratory",
            location_id="tower",
        ),
        Possession(id="s1", kind="sanctum", lab_id="tower", usage="Heavy (3+ Seasons)"),
    ]
    catalog.use_saga(None)
    return saga


def _target() -> Saga:
    return Saga(
        id="dst",
        name="Target Saga",
        covenants=[Covenant(id="hold", saga_id="dst", name="Keep")],
    )


def _roundtrip(saga: Saga, record, **options) -> dict:
    """What an export file would hold (through JSON, as on disk)."""
    return json.loads(json.dumps(transfer.export_data(saga, record, **options)))


def test_a_character_takes_its_familiar_devices_books_and_spells():
    source = _source()
    magus = source.character("leandro")
    data = _roundtrip(source, magus)
    assert (data["format"], data["kind"], data["name"]) == (
        transfer.FORMAT,
        "character",
        "Leandro",
    )
    held = data["saga"]
    assert [c["name"] for c in held["characters"]] == ["Leandro"]
    assert [f["name"] for f in held["familiars"]] == ["Corax"]
    assert [b["name"] for b in held["books"]] == ["Lab Text: Spark of Wit"]
    assert [d["name"] for d in held["enchanted_devices"]] == ["Wand"]
    # The saga's spell he knows travels; his own invention is on his sheet.
    assert [s["name"] for s in held["spells"]] == ["Ward of Thorns"]
    # Only the House Rule he holds, not the unused one or the others' kinds.
    assert [e["name"] for e in held["custom_virtues_flaws"]] == ["Storm-Touched"]
    assert held["custom_boons_hooks"] == [] and held["covenants"] == []
    # What it points at outside the file, by name.
    assert data["links"] == {
        "character": {"flavia": "Flavia"},
        "laboratory": {"tower": "Tower"},
        "covenant": {"keep": "Keep"},
        "neighbour": {},
        "creature": {},
    }


def test_importing_a_character_matches_links_by_name_or_drops_them():
    source = _source()
    data = _roundtrip(source, source.character("leandro"))
    target = _target()
    plan = transfer.plan_import(target, data)
    assert target.characters == []  # planning changes nothing
    text = transfer.preview(plan)
    assert text.splitlines()[0] == "Import Character: Leandro from Source Saga"
    assert "  Character: Leandro (magus)" in text and "  Familiar: Corax" in text
    assert "  1 book" in text and "  1 enchanted device" in text
    assert "  1 spell" in text and "  1 House Rule" in text
    assert plan.matched == ["Covenant Keep (matched by name)"]
    assert sorted(plan.dropped) == [
        "Character Flavia: not in this saga",
        "Laboratory Tower: not in this saga",
    ]
    transfer.apply(target, plan)
    [magus] = target.characters
    # The covenant of that name here, by its own id; no laboratory.
    assert (magus.covenant_id, magus.assigned_lab_id) == ("hold", None)
    assert magus.raw_vis == {"creo": 3} and magus.diary[0].name == "Arrived"
    assert target.familiars[0].character_id == magus.id
    [wand] = target.enchanted_devices
    # Its maker isn't here: remembered by name.
    assert (wand.holder_id, wand.maker_id, wand.maker_name) == (
        magus.id,
        None,
        "Flavia",
    )
    [book] = target.books
    assert (book.owner_id, book.author_id) == (magus.id, magus.id)
    assert catalog.find_spell(target, book.spell_id).name == "Spark of Wit"
    assert [catalog.find_spell(target, k.spell_id).name for k in magus.spells_known][
        :2
    ] == ["Spark of Wit", "Ward of Thorns"]
    assert [s.name for s in target.spells] == ["Ward of Thorns"]
    # His House Rule came too, and is in the catalogs of the saga in use.
    [virtue] = target.custom_virtues_flaws
    assert magus.virtues_flaws[0].vf_id == virtue.id
    assert virtue.id in catalog.load_virtue_flaw_catalog_by_id()
    # Whose Lab Texts he reads: the author who isn't here goes by name.
    assert magus.lab_text_access == {
        "Flavia": LabTextAccess(20, "decoded"),
        "Old Jacobus": LabTextAccess(10),
    }


def test_a_guest_s_stay_follows_its_host_by_name_or_ends():
    source = _source()
    leandro = source.character("leandro")
    assert leandro is not None
    leandro.stay = GuestStay("keep", 1220, "Spring", fee_kind="vis", fee=3)
    # A guest of another covenant than his own: only his own travels as a
    # stub, so a host this saga hasn't is not added for him.
    source.covenants.append(Covenant(id="abbey", saga_id="src", name="Abbey"))
    leandro.covenant_id = "abbey"
    target = _target()
    transfer.apply(target, transfer.plan_import(target, _roundtrip(source, leandro)))
    stay = target.characters[0].stay
    assert stay is not None and stay.host_id == "hold"

    target = _target()
    target.covenants[0].name = "Elsewhere"
    transfer.apply(target, transfer.plan_import(target, _roundtrip(source, leandro)))
    assert target.characters[0].stay is None


def _stubbed_source() -> Saga:
    source = _source()
    keep = source.covenant("keep")
    assert keep is not None
    keep.aura, keep.aura_realm = 5, "Faerie"
    return source


def test_a_character_s_covenant_travels_as_a_stub_with_its_aura():
    source = _stubbed_source()
    data = _roundtrip(source, source.character("leandro"))
    assert data["stubs"] == {
        "covenant": {"keep": {"name": "Keep", "aura": 5, "aura_realm": "Faerie"}}
    }
    # A saga with no covenant of that name gets one with just the stub.
    target = Saga(id="dst", name="Target Saga")
    plan = transfer.plan_import(target, data)
    assert "  Covenant: Keep (only its name and aura, 5 Faerie)" in (
        transfer.preview(plan)
    )
    assert not any(line.startswith("Covenant Keep") for line in plan.dropped)
    transfer.apply(target, plan)
    [keep] = target.covenants
    assert (keep.name, keep.aura, keep.aura_realm, keep.saga_id) == (
        "Keep",
        5,
        "Faerie",
        "dst",
    )
    assert keep.tribunal_id is None and keep.place_id is None
    assert target.characters[0].covenant_id == keep.id
    storage.save_saga(target)
    assert storage.load_saga("dst").covenants[0].aura == 5


def test_a_laboratory_s_covenant_travels_as_a_stub_too():
    source = _stubbed_source()
    data = _roundtrip(source, source.laboratory("tower"))
    target = Saga(id="dst", name="Target Saga")
    transfer.apply(target, transfer.plan_import(target, data))
    [keep] = target.covenants
    assert (keep.name, keep.aura) == ("Keep", 5)
    assert target.laboratories[0].covenant_id == keep.id


def test_the_stub_is_not_added_beside_a_covenant_of_that_name():
    source = _stubbed_source()
    data = _roundtrip(source, source.character("leandro"))
    # One of that name: linked to it, its own aura kept.
    target = _target()
    transfer.apply(target, transfer.plan_import(target, data))
    assert [(c.id, c.aura) for c in target.covenants] == [("hold", 0)]
    # Two of that name: the link is dropped, and nothing is added.
    target = _target()
    target.covenants.append(Covenant(id="hold2", saga_id="dst", name="Keep"))
    plan = transfer.plan_import(target, data)
    assert "Covenant Keep: more than one here" in plan.dropped
    transfer.apply(target, plan)
    assert len(target.covenants) == 2
    assert target.characters[0].covenant_id is None


def test_an_export_from_before_stubs_drops_the_covenant_as_it_did():
    source = _stubbed_source()
    data = _roundtrip(source, source.character("leandro"))
    del data["stubs"]
    target = Saga(id="dst", name="Target Saga")
    plan = transfer.plan_import(target, data)
    assert "Covenant Keep: not in this saga" in plan.dropped
    transfer.apply(target, plan)
    assert target.covenants == [] and target.characters[0].covenant_id is None


@pytest.mark.parametrize(
    "stub",
    [
        {"name": "", "aura": 5, "aura_realm": "Faerie"},
        {"name": "Keep", "aura": "5", "aura_realm": "Faerie"},
        {"name": "Keep", "aura": 5, "aura_realm": "Fae"},
        "Keep",
    ],
)
def test_a_bad_covenant_stub_is_reported(stub):
    source = _stubbed_source()
    data = _roundtrip(source, source.character("leandro"))
    data["stubs"]["covenant"]["keep"] = stub
    with pytest.raises(ValueError, match="covenant 'keep' needs a name"):
        transfer.plan_import(Saga(id="dst", name="Target Saga"), data)


def test_importing_into_the_same_saga_makes_a_second_copy_with_new_ids():
    saga = _source()
    data = _roundtrip(saga, saga.character("leandro"))
    plan = transfer.plan_import(saga, data)
    assert any("already has a character named Leandro" in n for n in plan.notes)
    transfer.apply(saga, plan)
    first, second = [c for c in saga.characters if c.name == "Leandro"]
    assert first.id == "leandro" and second.id != "leandro"
    # Flavia is here, so the links to her are kept.
    assert "Character Flavia (matched by name)" in plan.matched
    assert second.lab_text_access["flavia"] == LabTextAccess(20, "decoded")
    # The Tower already has its owner: the copy gets no laboratory.
    assert second.assigned_lab_id is None
    assert saga.laboratory("tower").owner_id == "leandro"
    assert "Leandro's laboratory Tower: already has an owner here" in plan.dropped
    # Nothing is shared between the two: each has his own of everything.
    assert len({f.id for f in saga.familiars}) == 2
    assert len({d.id for d in saga.enchanted_devices}) == 2
    assert len({b.id for b in saga.books}) == 4
    copies = [s.id for s in first.invented_spells + second.invented_spells]
    assert len(set(copies)) == 2
    assert second.spells_known[0].spell_id == second.invented_spells[0].id
    # The saga's own spell and the House Rule are already here: reused.
    assert [s.id for s in saga.spells] == ["saga_ward"]
    assert len(saga.custom_virtues_flaws) == 2
    assert second.virtues_flaws[0].vf_id == first.virtues_flaws[0].vf_id
    # Still loads and saves.
    storage.save_saga(saga)
    assert len(storage.load_saga("src").characters) == 4


def test_a_laboratory_takes_its_books_and_finds_its_owner():
    source = _source()
    data = _roundtrip(source, source.laboratory("tower"))
    assert [b["name"] for b in data["saga"]["books"]] == ["Lab Text: Ward of Thorns"]
    assert [e["name"] for e in data["saga"]["custom_lab_virtues_flaws"]] == [
        "Leaky Roof"
    ]
    target = _target()
    leandro = Character(id="leo", name="Leandro", type="magus", covenant_id="hold")
    target.characters.append(leandro)
    plan = transfer.plan_import(target, data)
    transfer.apply(target, plan)
    [lab] = target.laboratories
    # A magus of that name with no laboratory here: he gets it.
    assert (lab.covenant_id, lab.owner_id) == ("hold", "leo")
    assert leandro.assigned_lab_id == lab.id
    [book] = target.books
    assert (book.owner_kind, book.owner_id) == ("laboratory", lab.id)
    # The author isn't here: the typed name stays, the link goes.
    assert (book.author, book.author_id) == ("Flavia", None)
    assert lab.virtues_flaws[0].vf_id == target.custom_lab_virtues_flaws[0].id


def test_a_covenant_alone_or_with_its_members():
    source = _source()
    covenant = source.covenants[0]
    alone = _roundtrip(source, covenant)
    assert alone["saga"]["characters"] == [] and alone["saga"]["laboratories"] == []
    assert [b["name"] for b in alone["saga"]["books"]] == ["Summa of Flame"]
    target = Saga(id="dst", name="Target Saga")
    plan = transfer.plan_import(target, alone)
    transfer.apply(target, plan)
    [keep] = target.covenants
    assert keep.saga_id == "dst"
    # No Hugo here: his line stays, as someone with no sheet.
    assert (keep.inhabitants[0].name, keep.inhabitants[0].character_id) == (
        "Hugo",
        None,
    )
    # No Tower here: the vis store is kept at the covenant, and the
    # laboratory's sanctum extras are left out.
    [cask] = keep.possessions
    assert (cask.location_kind, cask.location_id) == ("covenant", keep.id)
    assert keep.boons_hooks[0].vf_id == target.custom_boons_hooks[0].id

    everyone = _roundtrip(source, covenant, with_members=True)
    target = Saga(id="dst", name="Target Saga")
    plan = transfer.plan_import(target, everyone)
    assert plan.dropped == [] and plan.matched == []
    transfer.apply(target, plan)
    assert [c.name for c in target.characters] == ["Leandro", "Flavia", "Hugo"]
    keep, lab = target.covenants[0], target.laboratories[0]
    leandro = target.characters[0]
    assert (lab.covenant_id, lab.owner_id) == (keep.id, leandro.id)
    assert leandro.assigned_lab_id == lab.id
    assert keep.inhabitants[0].character_id == target.characters[2].id
    cask, sanctum = keep.possessions
    assert (cask.location_kind, cask.location_id) == ("laboratory", lab.id)
    assert sanctum.lab_id == lab.id
    assert len(target.books) == 3 and len(target.familiars) == 1
    assert target.enchanted_devices[0].maker_id == target.characters[1].id


def test_charter_seals_follow_their_magi_to_new_ids():
    source = _source()
    charter = source.covenants[0].charter_of_covenant
    charter.seals = [
        CharterSeal("leandro", 1220, "Spring"),
        CharterSeal("flavia", 1221),
    ]
    data = _roundtrip(source, source.covenants[0], with_members=True)
    # The target already has a Leandro and a Flavia under these ids, so
    # the imported magi are given new ones.
    target = Saga(
        id="dst",
        name="Target Saga",
        characters=[
            Character(id="leandro", name="Someone Else", type="magus"),
            Character(id="flavia", name="Another", type="magus"),
        ],
    )
    transfer.apply(target, transfer.plan_import(target, data))
    [keep] = target.covenants
    leandro, flavia = target.characters[2:4]
    assert "leandro" != leandro.id and "flavia" != flavia.id
    seals = keep.charter_of_covenant.seals
    assert [(s.character_id, s.year) for s in seals] == [
        (leandro.id, 1220),
        (flavia.id, 1221),
    ]


def test_a_seal_whose_magus_is_not_imported_is_dropped():
    source = _source()
    source.covenants[0].charter_of_covenant.seals = [
        CharterSeal("leandro", 1220),
        CharterSeal("flavia", 1221),
    ]
    data = _roundtrip(source, source.covenants[0])
    # Flavia is here by name, Leandro isn't.
    target = Saga(
        id="dst",
        name="Target Saga",
        characters=[Character(id="flav", name="Flavia", type="magus")],
    )
    plan = transfer.plan_import(target, data)
    assert "Character Leandro: not in this saga" in plan.dropped
    transfer.apply(target, plan)
    [keep] = target.covenants
    assert [s.character_id for s in keep.charter_of_covenant.seals] == ["flav"]


def test_an_export_file_is_written_and_read_back(tmp_path):
    source = _source()
    magus = source.character("leandro")
    assert transfer.default_file_name(magus) == "leandro.amm.json"
    path = transfer.export_to(tmp_path / "exports" / "leandro.amm.json", source, magus)
    data = transfer.read(path)
    assert data["name"] == "Leandro"
    # An older export (fields added since are missing) still imports.
    for book in data["saga"]["books"]:
        del book["text_kind"]
    for character in data["saga"]["characters"]:
        character["lab_text_access"] = {"Flavia": 20}
    plan = transfer.plan_import(_target(), data)
    assert plan.books[0].text_kind == "Spell"
    assert plan.characters[0].lab_text_access == {"Flavia": LabTextAccess(20)}


def test_exports_made_before_the_rename_are_read(tmp_path):
    data = _roundtrip(_source(), _source().character("leandro"))
    assert data["format"] == "armarius-export"
    data["format"] = "ars-magica-manager-export"
    old = tmp_path / "leandro.amm.json"
    old.write_text(json.dumps(data), "utf-8")
    assert transfer.read(old)["name"] == "Leandro"


def _written(tmp_path, data: dict, name: str = "leandro.amm.json"):
    path = tmp_path / name
    path.write_text(json.dumps(data), "utf-8")
    return path


def test_every_kind_of_export_carries_its_format_version(tmp_path):
    from ars_magica_manager import packs

    source = _source()
    record = transfer.export_to(
        tmp_path / "leandro.amm.json", source, source.character("leandro")
    )
    whole = transfer.export_saga_to(tmp_path / "all.amm.json", source)
    pack = transfer.write_export(
        tmp_path / "keep.amm.json",
        packs.pack_data(source, "Keep's pack", [], source.covenants, []),
    )
    for path in (record, whole, pack):
        assert json.loads(path.read_text("utf-8"))["format_version"] == 1
        assert transfer.read(path)["format_version"] == transfer.FORMAT_VERSION == 1


def test_a_format_version_is_read_by_its_number_under_the_old_label(tmp_path):
    data = _roundtrip(_source(), _source().character("leandro"))
    data["format"] = "ars-magica-manager-export"
    data["format_version"] = transfer.FORMAT_VERSION + 1
    with pytest.raises(ValueError, match="update Armarius to import it"):
        transfer.read(_written(tmp_path, data))


def test_every_format_version_below_the_current_has_its_upgrade_step():
    """A missing step would fail every older export it should bring up."""
    assert set(transfer.UPGRADES) == set(range(1, transfer.FORMAT_VERSION))


def test_an_overlay_s_sections_are_upgraded_with_it(tmp_path, monkeypatch):
    """The outer number counts for the whole file: each section's pack
    envelope goes through the same steps, whatever number it carries."""

    def step(data: dict) -> dict:
        return {**data, "stepped": True}

    monkeypatch.setattr(transfer, "FORMAT_VERSION", 2)
    monkeypatch.setattr(transfer, "UPGRADES", {1: step})
    section = _roundtrip(_source(), _source().character("leandro"))
    section["format_version"] = 7
    overlay = {
        **{k: v for k, v in section.items() if k not in ("saga", "links", "stubs")},
        "kind": transfer.PACK,
        "format_version": 1,
        "saga": {},
        "overlay": [{"tribunal": "Rhine", "pack": section, "changes": []}],
    }
    read = transfer.read(_written(tmp_path, overlay, "tta.amm.json"))
    [upgraded] = read["overlay"]
    assert read["stepped"] and upgraded["pack"]["stepped"]
    assert upgraded["pack"]["format_version"] == read["format_version"] == 2


def test_an_export_without_a_format_version_reads_as_version_1(tmp_path):
    data = _roundtrip(_source(), _source().character("leandro"))
    del data["format_version"]
    assert transfer.read(_written(tmp_path, data))["format_version"] == 1
    data["format"] = "ars-magica-manager-export"
    assert transfer.read(_written(tmp_path, data))["format_version"] == 1


@pytest.mark.parametrize("version", ["1", 0, -1, 1.5, 1.0, True, None, [1]])
def test_a_format_version_that_isn_t_a_whole_number_is_refused(tmp_path, version):
    data = _roundtrip(_source(), _source().character("leandro"))
    data["format_version"] = version
    with pytest.raises(
        ValueError,
        match=r"the export is incomplete: its format version \(.*\) isn't "
        r"written as a whole number of 1 or more, such as 1",
    ):
        transfer.read(_written(tmp_path, data))


def test_an_export_from_a_newer_armarius_is_refused(tmp_path):
    data = _roundtrip(_source(), _source().character("leandro"))
    data["format_version"] = transfer.FORMAT_VERSION + 1
    newer = (
        f"it was made by a newer version of Armarius \\(format "
        f"{transfer.FORMAT_VERSION + 1}; this version reads up to "
        f"{transfer.FORMAT_VERSION}\\): update Armarius to import it"
    )
    with pytest.raises(ValueError, match=newer):
        transfer.read(_written(tmp_path, data))
    zipped = tmp_path / "leandro.amm.zip"
    with zipfile.ZipFile(zipped, "w") as archive:
        archive.writestr("leandro.amm.json", json.dumps(data))
    with pytest.raises(ValueError, match=newer):
        transfer.read(zipped)


def test_import_refuses_a_newer_export_and_says_to_update(tmp_path):
    from ars_magica_manager.commands import Refuse
    from ars_magica_manager.forms import importing as import_forms

    saga = _source()
    data = _roundtrip(saga, saga.character("leandro"))
    data["format_version"] = transfer.FORMAT_VERSION + 1
    path = _written(tmp_path, data)
    refused = import_forms.import_file(saga, "characters", path)
    assert isinstance(refused, Refuse)
    assert "update Armarius to import it" in refused.why


def test_a_newer_app_version_alone_still_imports(tmp_path):
    data = _roundtrip(_source(), _source().character("leandro"))
    data["app_version"] = "99.0.0"
    assert transfer.read(_written(tmp_path, data))["name"] == "Leandro"


def test_an_older_export_is_upgraded_step_by_step_oldest_first(tmp_path, monkeypatch):
    def first(data: dict) -> dict:
        return {**data, "steps": [*data.get("steps", []), 1]}

    def second(data: dict) -> dict:
        return {**data, "steps": [*data.get("steps", []), 2]}

    monkeypatch.setattr(transfer, "FORMAT_VERSION", 3)
    monkeypatch.setattr(transfer, "UPGRADES", {2: second, 1: first})
    data = _roundtrip(_source(), _source().character("leandro"))
    data["format_version"] = 1
    read = transfer.read(_written(tmp_path, data))
    assert read["steps"] == [1, 2] and read["format_version"] == 3
    data["format_version"] = 2
    assert transfer.read(_written(tmp_path, data))["steps"] == [2]


def test_only_export_files_are_read(tmp_path):
    other = tmp_path / "saga.json"
    other.write_text(json.dumps({"id": "x", "name": "A saga"}), "utf-8")
    with pytest.raises(ValueError, match="not an Armarius export"):
        transfer.read(other)
    other.write_text("not json", "utf-8")
    with pytest.raises(ValueError, match="not a JSON file"):
        transfer.read(other)


def test_a_whole_saga_exports_and_imports_every_record(tmp_path):
    source = _source()
    path = transfer.export_saga_to(tmp_path / "all.amm.json", source)
    data = transfer.read(path)
    assert data["kind"] == transfer.SAGA and data["name"] == "Source Saga"
    target = Saga(id="dst", name="Target")
    plan = transfer.plan_import(target, data)
    assert transfer.preview(plan).startswith("Import Saga: Source Saga")
    transfer.apply(target, plan)
    assert [c.name for c in target.characters] == ["Leandro", "Flavia", "Hugo"]
    assert [c.name for c in target.covenants] == ["Keep"]
    assert target.laboratory(target.characters[0].assigned_lab_id) is not None
    assert len(target.books) == len(source.books)
    assert len(target.familiars) == len(source.familiars)


def test_a_whole_saga_export_carries_no_players(tmp_path):
    from ars_magica_manager import players

    source = _source()
    anna = players.add(source, {"name": "Anna", "passcode": "a long enough passcode"})
    source.characters[0].background.player_ids = [anna.id]
    path = transfer.export_saga_to(tmp_path / "all.amm.json", source)
    text = path.read_text(encoding="utf-8")
    data = transfer.read(path)
    assert data["saga"]["players"] == []
    assert all(not c["background"]["player_ids"] for c in data["saga"]["characters"])
    assert "Anna" not in text and "scrypt$" not in text and anna.id not in text
    # A single character's export leaves the link out too.
    one = transfer.export_to(tmp_path / "one.amm.json", source, source.characters[0])
    assert anna.id not in one.read_text(encoding="utf-8")
    assert anna.id in source.characters[0].background.player_ids  # the saga keeps it
    assert [p.name for p in source.players] == ["Anna"]  # the saga keeps them


def test_import_names_the_entry_a_wrong_file_belongs_under(tmp_path):
    from ars_magica_manager.commands import Refuse
    from ars_magica_manager.forms import importing as import_forms

    saga = _source()
    path = transfer.export_saga_to(tmp_path / "all.amm.json", saga)
    refused = import_forms.import_file(saga, "characters", path)
    assert isinstance(refused, Refuse)
    assert "choose A Whole Saga in the Import list" in refused.why


def test_a_laboratory_s_magic_items_follow_its_device_to_its_new_id():
    source = _source()
    lab = source.laboratory("tower")
    source.enchanted_devices.append(
        EnchantedDevice(
            "lectern",
            "Lectern",
            holder_kind="laboratory",
            holder_id="tower",
            effects=[InstilledEffect(id="e1", name="Steady", level=20)],
        )
    )
    lab.virtues_flaws.append(
        VirtueFlawInstance("labvf_magic_item", {"device": "lectern"}, id="host")
    )
    lab.item_benefits = [
        LabItemBenefit(
            "b1",
            "lectern",
            "e1",
            virtue_id="host",
            name="Lectern",
            specializations=[LabSpecialtyGrant("Texts", 2)],
        )
    ]
    data = _roundtrip(source, lab)
    target = _target()
    # A device here already has that id: the imported one gets another.
    target.enchanted_devices.append(EnchantedDevice("lectern", "Old Lectern"))
    transfer.apply(target, transfer.plan_import(target, data))
    [imported] = [d for d in target.enchanted_devices if d.name == "Lectern"]
    assert imported.id != "lectern"
    [new_lab] = target.laboratories
    assert new_lab.item_benefits[0].device_id == imported.id
    host = next(vf for vf in new_lab.virtues_flaws if vf.vf_id == "labvf_magic_item")
    assert host.params["device"] == imported.id
