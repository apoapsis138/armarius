"""The activity picker on both front-ends: the Plan Season form's
Activity field opens a searchable list headed by Type, narrowed by the
Type and Book filters, with the character's recent activities first."""

from __future__ import annotations

import os

import pytest
from test_seasons import everything_saga

from ars_magica_manager.forms import activity as activity_forms
from ars_magica_manager.models import DiaryEntry
from ars_magica_manager.rules import activities as rules
from ars_magica_manager.rules import activity_groups as groups


def test_the_desktop_picker_has_the_same_filters_headings_and_recent():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from ars_magica_manager.gui.forms import ChooseDialog
    from ars_magica_manager.gui.themes import SCRIPTORUM

    QApplication.instance() or QApplication([])
    saga = everything_saga()
    character = saga.characters[0]
    character.diary.append(
        DiaryEntry(saga.current_year - 1, "Winter", activity="Practice")
    )
    step = activity_forms.choose_activity(saga, character)
    dialog = ChooseDialog(step.title, step.choices(), SCRIPTORUM, step=step)
    rows = [dialog.list.item(i).text() for i in range(dialog.list.count())]
    # A rule (a row with no words) closes the recent entries.
    assert rows[:4] == ["Recent", "Practice", "", "Study"]
    assert dialog.shown()[0] == "Practice"

    kind = dialog.bar.controls[activity_forms.TYPE]
    kind.setCurrentIndex(kind.findData(groups.TEACHING))
    rows = [dialog.list.item(i).text() for i in range(dialog.list.count())]
    assert rows[0] == groups.TEACHING
    assert "Recent" not in rows
    assert all(
        rules.ACTIVITIES[k].group == groups.TEACHING
        for k in (
            next(a.key for a in rules.ACTIVITIES.values() if a.label == label)
            for label in dialog.shown()
        )
    )
    dialog.try_save()
    assert rules.ACTIVITIES[dialog.chosen].group == groups.TEACHING
