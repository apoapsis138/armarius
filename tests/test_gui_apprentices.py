"""Apprentices on the desktop, clicked through offscreen: filling in
abandoned_at on the Creation Worksheet, verifying prorated Apprenticeship and
resumed Later Life figures and Parma Magica advice, and checking Hermetic Magic
sheet visibility for apprentices vs unopened Gifted companions.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Apprenticeship and Later Life: pp. 49-50
- Apprentice: p. 70
- Abandoned Apprentice: p. 119
- Opening the Arts: pp. 270-271
"""

from __future__ import annotations

from pathlib import Path

import pytest
from gui_kit import (
    answers,
    app_fixture,  # noqa: F401
    click_rail,
    press,
    press_on,
    saga,
    sagas_fixture,  # noqa: F401
    typed,
    window_fixture,  # noqa: F401
    words,
)
from PySide6.QtWidgets import QDialog, QWidget

from armarius.gui.character_sheet import CharacterSheet
from armarius.gui.form_window import FormWindow
from armarius.gui.points_strip import PointsBar
from armarius.gui.window import MainWindow
from armarius.gui.worksheet import WorksheetPage
from armarius.records import AbilityXp, Character, CreationSpend, TakenEntry
from armarius.store import SagaReader

GIFT = TakenEntry(id="vf_the_gift")
APPRENTICE_VF = TakenEntry(id="vf_apprentice")
ABANDONED_VF = TakenEntry(id="vf_abandoned_apprentice")

IDA = Character(
    id="ch-ida",
    name="Ida",
    type="companion",
    play_state="In Creation",
    year_of_birth=1198,  # age 22 in 1220
    apprenticed_at=10,
    virtues_and_flaws=(GIFT, ABANDONED_VF),
    abilities=(AbilityXp(id="ab_parma_magica", xp=5),),
    creation_ledger=(
        CreationSpend(budget="stage_later_life", target="ab_parma_magica", amount=5),
    ),
)

WILM = Character(
    id="ch-wilm",
    name="Wilm",
    type="companion",
    play_state="In Creation",
    year_of_birth=1208,  # age 12 in 1220
    apprenticed_at=7,
    virtues_and_flaws=(GIFT, APPRENTICE_VF),
)

WILD = Character(
    id="ch-wild",
    name="Wilda",
    type="companion",
    play_state="In Play",
    year_of_birth=1198,
    virtues_and_flaws=(GIFT,),
)


def _worksheet(window: MainWindow) -> WorksheetPage:
    page = window.page()
    assert isinstance(page, WorksheetPage)
    return page


def _step(window: MainWindow) -> QWidget:
    step = _worksheet(window).codex.pages.currentWidget()
    assert step is not None
    return step


def _rail_titles(page: CharacterSheet | WorksheetPage) -> list[str]:
    rail = page.codex.rail
    return [rail.item(i).text() for i in range(rail.count())]


@pytest.mark.shows("tab/worksheet/Apprenticeship")
@pytest.mark.shows(
    "tab/worksheet/Apprenticeship | Apprenticeship xp budget with meters"
)
@pytest.mark.shows("tab/worksheet/Apprenticeship | Spell level budget and meter")
def test_apprentice_worksheet_abandoned_age_and_hermetic_sheet_offscreen(
    window: MainWindow, sagas: Path
) -> None:
    """Offscreen GUI flow: Ida sets abandoned_at on Apprenticeship (invalid
    age refused inline, valid 17 saved), showing 112 xp / 56 spell levels,
    resumed Later Life (150 xp), and Parma Magica advice; Wilm's Character
    sheet shows Hermetic Magic while an unopened Gifted companion's does not."""
    path = saga(sagas, records=(IDA, WILM, WILD))
    window.open_saga(path)
    window.open_worksheet("ch-ida")

    concept_words = " ".join(words(_step(window)))
    assert "Age of Apprenticeship" not in concept_words

    # Apprenticeship step asks for Age Abandoned At; invalid age stays open
    # with inline error, valid age 17 saves and updates shared figures.
    click_rail(_worksheet(window).codex, "Apprenticeship")
    assert "(not set)" in words(_step(window))

    def set_abandoned(box: QDialog) -> None:
        assert isinstance(box, FormWindow)
        typed(box, "Age Abandoned At", "9")
        press(box, "Save")
        assert "before they began" in box.says.text() and box.isVisible()
        typed(box, "Age Abandoned At", "17")
        press(box, "Save")

    asked = answers(window, set_abandoned)
    press_on(_step(window), "Edit Age Abandoned At")
    assert asked == ["Edit Age Abandoned At"]
    with SagaReader.open(path) as reader:
        assert reader.get(Character, "ch-ida").record.abandoned_at == 17

    meters = [bar.accessibleName() for bar in _step(window).findChildren(PointsBar)]
    assert meters == [
        "Apprenticeship: 0 of 112 xp, 112 left",
        "Spell levels: 0 of 56 levels, 56 left",
    ]
    app_text = " ".join(words(_step(window)))
    assert "7 years, ages 10 to 17: 16 xp and 8 spell levels a year" in app_text
    assert "must join the Order or be slain" in app_text

    # 5 years before apprenticeship (ages 6-10) + 5 years after abandonment
    # (ages 18-22) at 15 xp/year = 150 xp.
    click_rail(_worksheet(window).codex, "Later Life")
    later_text = " ".join(words(_step(window)))
    assert "age 5 to 10 and 17 to 22 (now), 10 years at 15 xp = 150 xp" in later_text

    # Character sheet: Wilm (Apprentice + Gift) sees Hermetic Magic; Wilda
    # (unopened Gifted companion) does not.
    window.open_character("ch-wilm")
    wilm_sheet = window.page()
    assert isinstance(wilm_sheet, CharacterSheet)
    assert "Hermetic Magic" in _rail_titles(wilm_sheet)
    click_rail(wilm_sheet.codex, "Hermetic Magic")
    magic_text = " ".join(words(wilm_sheet.codex.pages.currentWidget()))
    assert "MAGICAL ARTS" in magic_text.upper()
    assert "CASTING SCORES" in magic_text.upper()
    assert "KNOWN SPELLS" in magic_text.upper()

    window.open_character("ch-wild")
    wild_sheet = window.page()
    assert isinstance(wild_sheet, CharacterSheet)
    assert "Hermetic Magic" not in _rail_titles(wild_sheet)
