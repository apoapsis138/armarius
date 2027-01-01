"""Note a Deed on the Character sheet's Reputations.

Books cited:
- Changing Reputations: Ars Magica Fifth Edition: Definitive Edition, pp.
  386-387
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    pick,
    press,
    press_on,
    rows,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
)
from PySide6.QtWidgets import QCheckBox, QComboBox

from armarius.gui.form_window import FormWindow
from armarius.gui.widgets import Codex
from armarius.gui.window import MainWindow
from armarius.records import Character, Reputation
from armarius.store import SagaReader

LOCAL, HERMETIC = "table_reputation_local", "table_reputation_hermetic"
ODD = Reputation(content="Keeps odd company", type=LOCAL, bad=True, xp=15)
GENEROUS = Reputation(
    content="Generous",
    type=LOCAL,
    bad=False,
    xp=49,
    replaces=ODD.content,
    replaces_type=LOCAL,
)
PIA = Character(id="ch-pia", name="Pia", type="magus", reputations=(ODD, GENEROUS))


def _noted(
    window: MainWindow, path: Path, drive: Callable[[FormWindow], None]
) -> dict[str, int]:
    """The experience in each Reputation once the form is driven."""

    def driven(box: object) -> None:
        assert isinstance(box, FormWindow)
        drive(box)

    window.open_character(PIA.id)
    titles = answers(window, driven)
    codex = window.page().findChild(Codex)
    assert codex is not None
    shown = codex.pages.currentWidget()
    assert shown is not None
    press_on(shown, "Note a Deed", "reputations")
    assert titles == ["Note a Deed"]
    with SagaReader.open(path) as reader:
        held = reader.get(Character, PIA.id).record.reputations
    return {each.content: each.xp for each in held}


def _tick(box: FormWindow, label: str) -> None:
    (found,) = [
        each
        for each in box.findChildren(QCheckBox)
        if each is rows(box).get(label) or each.text().replace("&", "") == label
    ]
    found.click()


def test_note_a_deed_says_what_it_would_do_and_does_it(window: MainWindow, sagas: Path):
    path = saga(sagas, records=(PIA,))
    window.open_saga(path)

    def supports(box: FormWindow) -> None:
        field = rows(box)["Reputation"]
        assert isinstance(field, QComboBox)
        assert [field.itemText(at) for at in range(field.count())] == [
            "Keeps odd company (Local, bad)",
            "Generous (Local)",
            "A general deed",
            "A new Reputation",
        ]
        press(box, "Note")
        assert box.isVisible() and "Say what they did." in box.says.text()
        typed(box, "Deed", "Brawled at the fair")
        assert "15/30 experience becomes 16/30." in box.says.text()
        press(box, "Note")

    assert _noted(window, path, supports) == {ODD.content: 16, "Generous": 49}

    def lowers(box: FormWindow) -> None:
        pick(box, "Reputation", f" general {LOCAL} good generous")
        typed(box, "Deed", "Fed the poor")
        assert "Generous rises to 4, unless you lower the old one." in box.says.text()
        _tick(box, "Lower Keeps odd company by 1 instead of raising Generous")
        assert (
            "Keeps odd company falls to 1, and Generous stays at 3." in box.says.text()
        )
        press(box, "Note")

    assert _noted(window, path, lowers) == {ODD.content: 5, "Generous": 30}

    cancels = True

    def third(box: FormWindow) -> None:
        pick(box, "Reputation", " new")
        typed(box, "Name", "Dragon slayer")
        pick(box, "Type", HERMETIC)
        typed(box, "Deed", "Slew a dragon")
        assert "They have two Reputations already." in box.says.text()
        press(box, "Note")
        assert box.isVisible()
        if cancels:
            press(box, "Cancel")
            return
        _tick(box, "Start a third Reputation")
        assert "Dragon slayer starts at +1." in box.says.text()
        press(box, "Note")

    assert _noted(window, path, third) == {ODD.content: 5, "Generous": 30}
    cancels = False
    assert _noted(window, path, third) == {
        ODD.content: 5,
        "Generous": 30,
        "Dragon slayer": 5,
    }
