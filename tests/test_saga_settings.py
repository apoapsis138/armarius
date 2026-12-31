"""Saga Settings core seams: EditSaga, SetMedallionStyle, ApplySagaSettings,
local saved settings persistence, and the port's SagaSettingsView and forms."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, writer_on

from armarius import paths
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    SAGA_DESCRIPTION_LIMIT,
    SAGA_NAME_LIMIT,
    Applied,
    ApplySagaSettings,
    Create,
    Desk,
    EditSaga,
    SagaDetails,
    Seat,
    SetAuraChanges,
    SetMedallionStyle,
    SwitchRule,
    current_saga_details,
    current_settings_state,
)
from armarius.port import (
    FormBaseline,
    clear_settings_form,
    load_settings_form,
    new_saga_form,
    reconcile,
    saga_view,
    save_settings_form,
)
from armarius.port.auras_by_day import AURAS_BY_DAY_KEY, AuraChangesForm
from armarius.port.saga_settings import (
    WHO_ROLLS_KEY,
    EditSagaForm,
    MedallionStyleForm,
    ToggleRuleForm,
    WhoRollsForm,
)
from armarius.records import AuraChange, Character, RuleChoice, SagaInfo
from armarius.rules import OPTIONS, is_on
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.settings import (
    SAVED_SAGA_SETTINGS_KEY,
    clear_saga_settings,
    load_settings,
    save_saga_settings,
    saved_saga_settings,
    update_settings,
)
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer("ana", "player")
SG2 = Viewer("sg2", "storyguide")
AURA_CHANGES = (
    AuraChange(realm="divine", day_kind="sunday", amount=1),
    AuraChange(realm="infernal", day_kind="night", amount=2),
)


@pytest.fixture
def isolated_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "data"
    monkeypatch.setenv(paths.ENV_VAR, str(data))
    return data


def test_edit_saga_and_medallion_style_are_storyguide_only_and_catch_stale_edits(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, info=replace(INFO, storyguide="Alex", description="Old."))
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        writer.admit("ana", "player")
        writer.admit("sg2", "storyguide")
        details = current_saga_details(reader.info())
        state = current_settings_state(reader.info())

        # A player seat is refused for every saga settings Command.
        for command in (
            EditSaga(
                actor=Seat("ana"),
                instead_of=details,
                name="Hijacked",
                storyguide="Ana",
                description="",
            ),
            SetMedallionStyle(
                actor=Seat("ana"),
                instead_of="stained_glass",
                medallions="wax_seal",
            ),
            ApplySagaSettings(
                actor=Seat("ana"),
                instead_of=state,
                medallions="enamel",
                who_rolls="app",
                rule_choices=(RuleChoice(key="stress_dice", on=False),),
            ),
        ):
            assert_refused_unchanged(writer, path, command, reason="not permitted")

        # Invalid and over-length inputs are refused unchanged.
        for bad in (
            EditSaga(
                actor=Desk(),
                instead_of=details,
                name="   ",
                storyguide="Alex",
                description="",
            ),
            EditSaga(
                actor=Desk(),
                instead_of=details,
                name="A" * (SAGA_NAME_LIMIT + 1),
                storyguide="Alex",
                description="",
            ),
            EditSaga(
                actor=Desk(),
                instead_of=details,
                name="Durenmar",
                storyguide="S" * (SAGA_NAME_LIMIT + 1),
                description="",
            ),
            EditSaga(
                actor=Desk(),
                instead_of=details,
                name="Durenmar",
                storyguide="Alex",
                description="D" * (SAGA_DESCRIPTION_LIMIT + 1),
            ),
            SetMedallionStyle(
                actor=Desk(),
                instead_of="stained_glass",
                medallions=cast("Any", "marble"),
            ),
            ApplySagaSettings(
                actor=Desk(),
                instead_of=state,
                medallions=cast("Any", "marble"),
                who_rolls="app",
                rule_choices=(),
            ),
            ApplySagaSettings(
                actor=Desk(),
                instead_of=state,
                medallions="wax_seal",
                who_rolls="app",
                rule_choices=(
                    RuleChoice(key="stress_dice", on=False),
                    RuleChoice(key="unknown_rule", on=True),
                ),
            ),
            ApplySagaSettings(
                actor=Desk(),
                instead_of=state,
                medallions="wax_seal",
                who_rolls="app",
                rule_choices=(
                    RuleChoice(key="stress_dice", on=False),
                    RuleChoice(key="stress_dice", on=True),
                ),
            ),
        ):
            assert_refused_unchanged(writer, path, bad, reason="invalid")

        # No-op edit writes no Diary entry.
        noop = writer.submit(
            EditSaga(
                actor=Desk(),
                instead_of=details,
                name="Durenmar",
                storyguide="Alex",
                description="Old.",
            )
        ).result(10)
        assert noop == Applied(None)
        assert reader.diary() == []

        # An unrelated player change does NOT make Edit Saga stale.
        opened_before_player = EditSagaForm().request(reader, DESKTOP, CATALOG)
        assert opened_before_player is not None
        assert isinstance(
            writer.submit(
                Create(
                    actor=Seat("ana"),
                    record=Character(
                        id="",
                        name="Gunnar",
                        owner="ana",
                        play_state="In Creation",
                    ),
                    words="Gunnar was made.",
                )
            ).result(10),
            Applied,
        )
        assert isinstance(
            writer.submit(
                opened_before_player.command(
                    {"name": "Durenmar", "storyguide": "Alex", "description": "Old."}
                )
            ).result(10),
            Applied,
        )

        # Storyguide opens Edit Saga while a second storyguide edits Description.
        opened = EditSagaForm().request(reader, DESKTOP, CATALOG)
        assert opened is not None
        baseline = FormBaseline(request=opened).answer("name", "Matrix")

        concurrent = writer.submit(
            EditSaga(
                actor=Seat("sg2"),
                instead_of=SagaDetails(
                    name="Durenmar", storyguide="Alex", description="Old."
                ),
                name="Durenmar",
                storyguide="Alex",
                description="Revised by second storyguide.",
            )
        ).result(10)
        assert isinstance(concurrent, Applied)

        # First storyguide's stale submit is refused unchanged and reconciled.
        stale_cmd = baseline.request.command(
            {q.key: q.now for q in baseline.asked().questions}
        )
        stale_result = assert_refused_unchanged(writer, path, stale_cmd, reason="stale")
        newer = EditSagaForm().request(reader, DESKTOP, CATALOG)
        reconciled = reconcile(baseline, stale_result, newer)
        assert reconciled.kept == {"name"}
        assert reconciled.conflicts == ()
        merged = {q.key: q.now for q in reconciled.baseline.asked().questions}
        assert merged == {
            "name": "Matrix",
            "storyguide": "Alex",
            "description": "Revised by second storyguide.",
        }
        retried = writer.submit(reconciled.baseline.request.command(merged)).result(10)
        assert isinstance(retried, Applied)
        assert reader.info().name == "Matrix"
        assert reader.info().description == "Revised by second storyguide."

        # SetMedallionStyle persists, writes Diary, reaches both seats, and refuses stale.
        before_style_state = current_settings_state(reader.info())
        styled = writer.submit(
            SetMedallionStyle(
                actor=Desk(),
                instead_of="stained_glass",
                medallions="wax_seal",
            )
        ).result(10)
        assert isinstance(styled, Applied)
        assert reader.info().medallions == "wax_seal"
        assert seat_view(reader, ANA).info["medallions"] == "wax_seal"
        assert seat_view(reader, SG2).info["medallions"] == "wax_seal"
        assert "A wax seal" in reader.diary()[-1].words

        assert_refused_unchanged(
            writer,
            path,
            SetMedallionStyle(
                actor=Seat("sg2"),
                instead_of="stained_glass",
                medallions="enamel",
            ),
            reason="stale",
        )
        assert_refused_unchanged(
            writer,
            path,
            ApplySagaSettings(
                actor=Desk(),
                instead_of=before_style_state,
                medallions="book_of_hours",
                who_rolls="app",
                rule_choices=(RuleChoice(key="stress_dice", on=False),),
            ),
            reason="stale",
        )


def _assert_v5_preserved(v5_entry: dict[str, object]) -> None:
    saved = load_settings()
    assert saved["theme"] == "Tremere"
    assert saved["saved_saga_settings"] == v5_entry


def _assert_damaged_and_missing_leave_no_residue(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    settings_path: Path,
    cleaned: object,
) -> None:
    from armarius.settings import SavedSagaSettings

    assert isinstance(cleaned, SavedSagaSettings)
    # Missing data directory: refused Clear leaves neither folder nor lock file.
    missing_dir = tmp_path / "never-created"
    with monkeypatch.context() as ctx:
        ctx.setenv(paths.ENV_VAR, str(missing_dir))
        assert not clear_saga_settings(expected=cleaned)
        assert not missing_dir.exists()

    # Damaged settings file: refused Clear/Save leaves file untouched, and a
    # failing recovery backup leaves app_settings.json intact rather than discarding it.
    original_bytes = settings_path.read_bytes()
    settings_path.write_text("{damaged", encoding="utf-8")
    assert not clear_saga_settings(expected=cleaned)
    assert not save_saga_settings(INFO, date(2026, 12, 29), expected=cleaned)
    assert settings_path.read_text(encoding="utf-8") == "{damaged"
    damaged_copy = settings_path.with_suffix(".damaged.json")
    assert not damaged_copy.exists()
    damaged_copy.mkdir()
    try:
        with pytest.raises(OSError):
            save_saga_settings(INFO, date(2026, 12, 29), expected=None)
        assert settings_path.read_text(encoding="utf-8") == "{damaged"
    finally:
        damaged_copy.rmdir()
    settings_path.write_bytes(original_bytes)


def test_saved_saga_settings_round_trip_preserves_v5_and_checks_expected_preset(
    tmp_path: Path, isolated_data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    v5_entry: dict[str, object] = {
        "saved_on": "2026-10-01",
        "books_in_play": ["covenants"],
        "general": {"who_rolls": "app", "medallions": "enamel"},
        "rule_options": {"bruises": True},
    }
    update_settings(theme="Tremere", saved_saga_settings=v5_entry)
    assert saved_saga_settings() is None

    source_info = SagaInfo(
        name="Matrix",
        date=INFO.date,
        medallions="book_of_hours",
        rule_choices=(
            RuleChoice(key="stress_dice", on=False),
            RuleChoice(key="strict_creation", on=True),
        ),
        aura_changes=AURA_CHANGES,
    )
    save_plan = save_settings_form(source_info, None).command({})
    assert save_saga_settings(
        save_plan.info, date(2026, 12, 28), expected=save_plan.expected
    )
    _assert_v5_preserved(v5_entry)

    loaded = saved_saga_settings()
    assert loaded is not None and loaded.saved_on == "2026-12-28"
    assert loaded.medallions == "book_of_hours"

    # A stale save or clear plan (matching an older preset) refuses without writing.
    assert not save_saga_settings(INFO, date(2026, 12, 29), expected=None)
    stale_clear = clear_settings_form(replace(loaded, saved_on="2026-12-01")).command(
        {}
    )
    assert not clear_saga_settings(expected=stale_clear.expected)
    assert saved_saga_settings() == loaded

    # New saga checks fields in form order (name before year) and applies preset.
    new_form = new_saga_form(loaded)
    assert new_form.asked({"name": "", "year": "x"}).problem == (
        "Name: give the saga one."
    )
    fresh_info = new_form.command(
        {
            "name": "Fresh Saga",
            "storyguide": "Alex",
            "year": "1220",
            "season": "Spring",
            "description": "",
        }
    )
    assert (
        fresh_info.medallions == "book_of_hours"
        and not is_on(fresh_info, "stress_dice")
        and is_on(fresh_info, "strict_creation")
        and fresh_info.aura_changes == AURA_CHANGES
    )

    # Saved settings naming a rule this version lacks, or wrong types, degrade safely.
    settings_path = paths.settings_file()
    raw = json.loads(settings_path.read_text(encoding="utf-8"))
    sunday, night = raw[SAVED_SAGA_SETTINGS_KEY]["aura_changes"]
    raw[SAVED_SAGA_SETTINGS_KEY]["aura_changes"] = [
        sunday,
        {**sunday, "amount": 3},
        *({**night, "amount": amount} for amount in (0, 10, "1", True, None)),
        {**night, "realm": "fae"},
        {**night, "day_kind": ["night"]},
        {"realm": "divine"},
        "night",
        night,
    ]
    raw[SAVED_SAGA_SETTINGS_KEY]["rule_options"]["future_rule"] = True
    raw[SAVED_SAGA_SETTINGS_KEY]["rule_options"]["magical_focus"] = "not_a_bool"
    raw[SAVED_SAGA_SETTINGS_KEY]["medallions"] = "stained_glass"
    settings_path.write_text(json.dumps(raw), encoding="utf-8")
    cleaned = saved_saga_settings()
    assert cleaned is not None
    cleaned_keys = {choice.key: choice.on for choice in cleaned.rule_choices}
    assert "future_rule" not in cleaned_keys
    assert cleaned_keys["magical_focus"] is OPTIONS["magical_focus"].on_by_default

    # Loading saved settings into another saga applies atomically in one Diary entry.
    other = new_saga(tmp_path, info=INFO)
    with writer_on(other) as writer, SagaReader.open(other) as reader:
        plan = load_settings_form(reader.info(), cleaned).command({})
        assert isinstance(writer.submit(plan.command).result(10), Applied)
        assert (
            reader.info().medallions == "stained_glass"
            and not is_on(reader.info(), "stress_dice")
            and is_on(reader.info(), "strict_creation")
            and reader.info().aura_changes == AURA_CHANGES
            and len(reader.diary()) == 1
        )

    _assert_damaged_and_missing_leave_no_residue(
        tmp_path, monkeypatch, settings_path, cleaned
    )

    # Clearing removes only the v6 preset, keeping theme and 5.x saved settings.
    clear_plan = clear_settings_form(cleaned).command({})
    assert clear_saga_settings(expected=clear_plan.expected)
    assert saved_saga_settings() is None
    _assert_v5_preserved(v5_entry)


def test_loading_saved_aura_changes_catches_a_stale_saga_and_older_settings_keep_its_own(
    tmp_path: Path, isolated_data: Path
) -> None:
    path = new_saga(tmp_path, info=replace(INFO, aura_changes=AURA_CHANGES))
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        assert save_saga_settings(reader.info(), date(2026, 12, 28), expected=None)
        preset = saved_saga_settings()
        assert preset is not None and preset.aura_changes == AURA_CHANGES
        opened = load_settings_form(reader.info(), preset).command({}).command
        emptied = SetAuraChanges(actor=Desk(), instead_of=AURA_CHANGES, changes=())
        assert isinstance(writer.submit(emptied).result(10), Applied)
        assert_refused_unchanged(writer, path, opened, reason="stale")

        reopened = load_settings_form(reader.info(), preset).command({}).command
        twice = replace(reopened, aura_changes=(*AURA_CHANGES, *AURA_CHANGES))
        assert_refused_unchanged(writer, path, twice)
        assert isinstance(writer.submit(reopened).result(10), Applied)
        assert reader.info().aura_changes == AURA_CHANGES

        saved = cast("dict[str, object]", load_settings()[SAVED_SAGA_SETTINGS_KEY])
        without = {key: saved[key] for key in saved if key != "aura_changes"}
        past = {"realm": "divine", "day_kind": "sunday", "amount": 10}
        cases: tuple[tuple[dict[str, object], object, str | None], ...] = (
            (without, AURA_CHANGES, None),
            ({**saved, "aura_changes": 7}, AURA_CHANGES, None),
            ({**saved, "aura_changes": [past]}, AURA_CHANGES, None),
            ({**saved, "aura_changes": []}, (), "Auras by Day: no changes"),
        )
        for held, kept, line in cases:
            update_settings(**{SAVED_SAGA_SETTINGS_KEY: held})
            preset = saved_saga_settings()
            assert preset is not None
            view = saga_view(reader, DESKTOP, CATALOG, saved_settings=preset)
            assert view.settings is not None and view.settings.saved is not None
            said = [x for x in view.settings.saved.general_lines if "Auras" in x]
            assert said == ([line] if line else [])
            loads = load_settings_form(reader.info(), preset).command({}).command
            assert isinstance(writer.submit(loads).result(10), Applied)
            assert reader.info().aura_changes == kept


def test_saga_settings_port_view_hides_from_players_and_keeps_preset_local(
    tmp_path: Path, isolated_data: Path
) -> None:
    assert save_saga_settings(
        replace(INFO, medallions="wax_seal"), date(2026, 12, 28), expected=None
    )
    preset = saved_saga_settings()
    assert preset is not None
    path = new_saga(
        tmp_path, info=replace(INFO, storyguide="Alex", description="A young covenant.")
    )
    with SagaReader.open(path) as reader:
        desk_view = saga_view(reader, DESKTOP, CATALOG, saved_settings=preset)
        remote_sg_view = saga_view(reader, SG2, CATALOG, saved_settings=preset)
        player_view = saga_view(reader, ANA, CATALOG, saved_settings=preset)

        assert player_view.settings is None
        assert remote_sg_view.settings is not None
        assert remote_sg_view.settings.saved is None
        assert EditSagaForm().request(reader, ANA, CATALOG) is None
        assert MedallionStyleForm().request(reader, ANA, CATALOG) is None
        assert (
            ToggleRuleForm(key="stress_dice", on=False).request(reader, ANA, CATALOG)
            is None
        )

        settings = desk_view.settings
        assert settings is not None and settings.saved is not None
        assert settings.saved.has_saved
        assert [a.key for a in settings.saved.actions] == ["save", "load", "clear"]
        assert all(a.enabled for a in settings.saved.actions)
        assert [f.label for f in settings.details] == [
            "Name",
            "Storyguide",
            "Description",
        ]
        assert settings.medallion.choice == "Stained glass"
        assert settings.rules_lead == "3 on."
        assert [g.heading for g in settings.rule_groups] == [
            "Dice and Combat",
            "Magi and Characters",
            "Realms and Auras",
        ]
        by_key = {
            item.key: item for group in settings.rule_groups for item in group.items
        }
        assert set(by_key) == set(OPTIONS) | {WHO_ROLLS_KEY, AURAS_BY_DAY_KEY}
        assert by_key[WHO_ROLLS_KEY].choice == "The app rolls"
        assert WhoRollsForm().request(reader, ANA, CATALOG) is None
        assert WhoRollsForm().request(reader, SG2, CATALOG) is None
        assert by_key["strict_creation"].entry.citation is None
        assert by_key["stress_dice"].entry.citation == OPTIONS["stress_dice"].citation

        # Immediate rule switch form asks nothing and builds SwitchRule.
        toggle = ToggleRuleForm(key="strict_creation", on=True).request(
            reader, DESKTOP, CATALOG
        )
        assert toggle is not None
        assert toggle.asked().questions == ()
        assert toggle.command({}) == SwitchRule(
            actor=Desk(), key="strict_creation", on=True
        )


def test_auras_by_day_is_asked_of_a_storyguide_as_a_table(tmp_path: Path) -> None:
    path = new_saga(tmp_path, info=replace(INFO, aura_changes=AURA_CHANGES))
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        assert AuraChangesForm().request(reader, ANA, CATALOG) is None
        writer.admit("sg2", "storyguide")
        asks = AuraChangesForm().request(reader, SG2, CATALOG)
        assert asks is not None
        questions = asks.asked().questions
        assert [(q.of, q.label) for q in questions] == [
            (realm, day)
            for realm in ("Divine", "Faerie", "Infernal", "Magic")
            for day in ("Sunday", "Holy day", "Evil day", "Easter Saturday", "Night")
        ]
        assert {q.key: q.now for q in questions if q.now} == {
            "divine_sunday": 1,
            "infernal_night": 2,
        }
        for amount, problem in (
            (-9, ""),
            (9, ""),
            (-10, "Divine, Sunday: from -9 to +9."),
            (10, "Divine, Sunday: from -9 to +9."),
        ):
            assert asks.asked({"divine_sunday": amount}).problem == problem

        # Back to 0 is no change at all, and what the form was opened on is
        # named, so a change made meanwhile isn't lost.
        given = {q.key: q.now for q in questions} | {
            "divine_sunday": 0,
            "divine_night": -1,
        }
        night = AuraChange(realm="divine", day_kind="night", amount=-1)
        command = asks.command(given)
        assert command == SetAuraChanges(
            actor=Seat("sg2"),
            instead_of=AURA_CHANGES,
            changes=(night, AURA_CHANGES[1]),
        )
        assert isinstance(writer.submit(command).result(10), Applied)
        stale = assert_refused_unchanged(writer, path, command, reason="stale")

        open_box = FormBaseline(request=asks).answer("divine_night", -3)
        newer = AuraChangesForm().request(reader, SG2, CATALOG)
        assert reconcile(open_box, stale, newer).conflicts == ("Divine, Night",)
