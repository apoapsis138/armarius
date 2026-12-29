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
    Applied,
    ApplySagaSettings,
    Create,
    Desk,
    EditSaga,
    Seat,
    SetMedallionStyle,
    SwitchRule,
    current_settings_state,
)
from armarius.port import (
    FormBaseline,
    clear_settings_form,
    new_saga_form,
    reconcile,
    saga_view,
    save_settings_form,
    switch_rule,
)
from armarius.port.saga_settings import (
    EditSagaForm,
    LoadSavedSettingsForm,
    MedallionStyleForm,
    ToggleRuleForm,
)
from armarius.records import Character, RuleChoice, SagaInfo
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
        details = ("Durenmar", "Alex", "Old.")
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
                rule_choices=(RuleChoice(key="stress_dice", on=False),),
            ),
        ):
            assert_refused_unchanged(writer, path, command, reason="not permitted")

        # Invalid inputs are refused unchanged.
        assert_refused_unchanged(
            writer,
            path,
            EditSaga(
                actor=Desk(),
                instead_of=details,
                name="   ",
                storyguide="Alex",
                description="",
            ),
            reason="invalid",
        )
        assert_refused_unchanged(
            writer,
            path,
            SetMedallionStyle(
                actor=Desk(),
                instead_of="stained_glass",
                medallions=cast("Any", "marble"),
            ),
            reason="invalid",
        )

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
                instead_of=details,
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

        # SetMedallionStyle persists, writes Diary, and reaches both seats' views.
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


def test_saved_saga_settings_round_trip_preserves_v5_and_checks_expected_preset(
    tmp_path: Path, isolated_data: Path
) -> None:
    v5_entry = {
        "saved_on": "2026-10-01",
        "books_in_play": ["covenants"],
        "general": {"who_rolls": "app", "medallions": "enamel"},
        "rule_options": {"bruises": True},
    }
    update_settings(theme="Tremere", saved_saga_settings=v5_entry)
    assert saved_saga_settings() is None

    source_info = SagaInfo(
        name="Matrix",
        year=1220,
        season="Spring",
        medallions="book_of_hours",
        rule_choices=(
            RuleChoice(key="stress_dice", on=False),
            RuleChoice(key="strict_creation", on=True),
        ),
    )
    save_plan = save_settings_form(source_info, None).command({})
    assert save_saga_settings(
        save_plan.info,
        date(2026, 12, 28),
        expected=save_plan.expected,
        check_expected=True,
    )
    # 5.x saved settings and app theme survive untouched.
    assert load_settings()["theme"] == "Tremere"
    assert load_settings()["saved_saga_settings"] == v5_entry

    loaded = saved_saga_settings()
    assert loaded is not None
    assert loaded.saved_on == "2026-12-28"
    assert loaded.medallions == "book_of_hours"

    # A stale save or clear plan (matching an older preset) refuses without writing.
    assert not save_saga_settings(
        INFO, date(2026, 12, 29), expected=None, check_expected=True
    )
    stale_clear = clear_settings_form(replace(loaded, saved_on="2026-12-01")).command(
        {}
    )
    assert not clear_saga_settings(expected=stale_clear.expected, check_expected=True)
    assert saved_saga_settings() == loaded

    # New saga starts from saved settings.
    fresh_info = new_saga_form(loaded).command(
        {
            "name": "Fresh Saga",
            "storyguide": "Alex",
            "year": "1220",
            "season": "Spring",
            "description": "",
        }
    )
    assert fresh_info.medallions == "book_of_hours"
    assert not is_on(fresh_info, "stress_dice")
    assert is_on(fresh_info, "strict_creation")

    # Saved settings naming a rule this version lacks, or wrong types, degrade safely.
    raw = json.loads(paths.settings_file().read_text(encoding="utf-8"))
    raw[SAVED_SAGA_SETTINGS_KEY]["rule_options"]["future_rule"] = True
    raw[SAVED_SAGA_SETTINGS_KEY]["rule_options"]["magical_focus"] = "not_a_bool"
    raw[SAVED_SAGA_SETTINGS_KEY]["medallions"] = "stained_glass"
    paths.settings_file().write_text(json.dumps(raw), encoding="utf-8")
    cleaned = saved_saga_settings()
    assert cleaned is not None
    cleaned_keys = {choice.key: choice.on for choice in cleaned.rule_choices}
    assert "future_rule" not in cleaned_keys
    assert cleaned_keys["magical_focus"] is OPTIONS["magical_focus"].on_by_default

    # Loading saved settings into another saga applies atomically in one Diary entry.
    other = new_saga(tmp_path, info=INFO)
    with writer_on(other) as writer, SagaReader.open(other) as reader:
        request = LoadSavedSettingsForm(preset=cleaned).request(
            reader, DESKTOP, CATALOG
        )
        assert request is not None
        result = writer.submit(request.command({})).result(10)
        assert isinstance(result, Applied)
        assert reader.info().medallions == "stained_glass"
        assert not is_on(reader.info(), "stress_dice")
        assert is_on(reader.info(), "strict_creation")
        assert len(reader.diary()) == 1

    # Clearing removes only the v6 preset, keeping theme and 5.x saved settings.
    clear_plan = clear_settings_form(cleaned).command({})
    assert clear_saga_settings(expected=clear_plan.expected, check_expected=True)
    assert saved_saga_settings() is None
    assert load_settings()["theme"] == "Tremere"
    assert load_settings()["saved_saga_settings"] == v5_entry


def test_saga_settings_port_view_hides_from_players_and_keeps_preset_local(
    tmp_path: Path, isolated_data: Path
) -> None:
    save_saga_settings(replace(INFO, medallions="wax_seal"), date(2026, 12, 28))
    preset = saved_saga_settings()
    assert preset is not None
    path = new_saga(
        tmp_path, info=replace(INFO, storyguide="Alex", description="A young covenant.")
    )
    with SagaReader.open(path) as reader:
        desk_view = saga_view(reader, DESKTOP, CATALOG)
        remote_sg_view = saga_view(reader, SG2, CATALOG)
        player_view = saga_view(reader, ANA, CATALOG)

        assert player_view.settings is None
        assert remote_sg_view.settings is not None
        assert remote_sg_view.settings.saved is None
        assert (
            LoadSavedSettingsForm(preset=preset).request(reader, SG2, CATALOG) is None
        )
        assert EditSagaForm().request(reader, ANA, CATALOG) is None
        assert MedallionStyleForm().request(reader, ANA, CATALOG) is None
        assert (
            ToggleRuleForm(key="stress_dice", on=False).request(reader, ANA, CATALOG)
            is None
        )
        assert (
            LoadSavedSettingsForm(preset=preset).request(reader, ANA, CATALOG) is None
        )

        settings = desk_view.settings
        assert settings is not None and settings.saved is not None
        assert settings.saved.has_saved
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
        assert set(by_key) == set(OPTIONS)
        assert by_key["strict_creation"].entry.citation is None
        assert by_key["stress_dice"].entry.citation == OPTIONS["stress_dice"].citation

        # Strict creation question in port/forms.py must not read "Use Enforce creation rules strictly".
        (strict_q,) = (
            switch_rule(reader.info(), "strict_creation", Desk()).asked().questions
        )
        assert strict_q.label == "Enforce creation rules strictly"

        # Immediate rule switch form asks nothing and builds SwitchRule.
        toggle = ToggleRuleForm(key="strict_creation", on=True).request(
            reader, DESKTOP, CATALOG
        )
        assert toggle is not None
        assert toggle.asked().questions == ()
        assert toggle.command({}) == SwitchRule(
            actor=Desk(), key="strict_creation", on=True
        )
