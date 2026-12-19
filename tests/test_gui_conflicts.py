"""Conflicts on the desktop: the saga page's chapter of fight and siege
cards, each opening its drawn page, the pages' buttons running the
core's commands, and the six sets of season medallions in both themes."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QFontMetricsF, QImage, QPainter
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from support import everything_saga

from ars_magica_manager import battles, conflicts, fights, medallions, sieges, storage
from ars_magica_manager.commands import CANCELLED, Form
from ars_magica_manager.gui import conflicts as drawing
from ars_magica_manager.gui import medallions as drawn
from ars_magica_manager.gui import pictures
from ars_magica_manager.gui.conflicts import FightPage, SiegeBody, SiegePage
from ars_magica_manager.gui.themes import PALETTES
from ars_magica_manager.gui.widgets import ClickableCard
from ars_magica_manager.gui.window import SAGA, MainWindow
from ars_magica_manager.models import SEASONS, Saga, Siege, SiegeEvent
from ars_magica_manager.style.palettes import LIGHT_AND_DARK, contrast


def test_the_incapacitation_pip_count_has_readable_contrast_in_every_theme():
    for themes in LIGHT_AND_DARK.values():
        for theme in themes:
            assert contrast(theme["background"], theme["heading"]) >= 4.5, theme.name


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def _defaults(form: Form) -> dict:
    return {f.key: f.value for f in form.fields() if f.kind != "info"}


def _saga() -> Saga:
    saga = everything_saga()
    add = fights.ops(saga).add
    assert add is not None
    made = add()
    assert isinstance(made, Form)
    made.apply(
        {
            **_defaults(made),
            "name": "The Fray at Testford",
            "first": "Ours",
            "second": "Theirs",
        }
    )
    fight = saga.fights[0]
    joining = fights.add_combatant(saga, fight)
    assert isinstance(joining, Form)
    for side, name in (("0", "Grog"), ("1", "Bandit")):
        joining.apply(
            {
                "side": side,
                "kind": "",
                "name": name,
                "count": 2,
                "init": 1,
                "attack": 7,
                "defence": 5,
                "damage": 5,
                "soak": 3,
                "size": 0,
            }
        )
    siege = sieges.ops(saga).add
    assert siege is not None
    form = siege()
    assert isinstance(form, Form)
    form.apply(
        {
            **_defaults(form),
            "name": "The Siege of Testburg",
            "miners": 1,
            "engine_Trebuchet": 2,
        }
    )
    return saga


def _window() -> tuple[MainWindow, Saga]:
    saga = _saga()
    storage.save_saga(saga)
    window = MainWindow(saga_ids=[saga.id])
    window.show()
    assert window.saga is not None
    return window, window.saga


def _words(widget) -> str:
    return " ".join(label.text() for label in widget.findChildren(QLabel))


def _button(page, words: str) -> QPushButton:
    return next(b for b in page.findChildren(QPushButton) if b.text().strip() == words)


def test_the_conflicts_chapter_opens_a_fight_and_a_siege(app):
    window, _ = _window()
    ran: list = []
    window.run = lambda command, *a, **k: ran.append(command)  # type: ignore[method-assign]
    window.go(window.trail)
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")  # type: ignore[attr-defined]
    adds = [b for b in page.findChildren(QPushButton) if b.text().strip() == "Add"]
    for add in adds:
        add.click()
    assert [c.title for c in ran] == ["Add a Battle", "Add a Fight", "Add a Siege"]
    [card] = [
        c
        for c in page.findChildren(ClickableCard)
        if "The Fray at Testford" in _words(c)
    ]
    card.clicked()
    assert isinstance(window.page(), FightPage)
    assert window.crumb_names()[-1] == "The Fray at Testford"
    window.go(window.trail[:2])
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")  # type: ignore[attr-defined]
    [card] = [
        c
        for c in page.findChildren(ClickableCard)
        if "The Siege of Testburg" in _words(c)
    ]
    card.clicked()
    assert isinstance(window.page(), SiegePage)
    assert window.crumb_names()[-1] == "The Siege of Testburg"
    assert window.menu_page() is None


def test_the_pages_buttons_run_the_commands(app, monkeypatch):
    window, saga = _window()
    asked: list[tuple[str, int | None]] = []
    monkeypatch.setattr(
        conflicts, "command", lambda _saga, action, row: asked.append((action, row))
    )
    window.run = lambda command, *a, **k: None  # type: ignore[method-assign]
    window.open_fight(saga.fights[0].id)
    page = window.page()
    assert isinstance(page, FightPage)
    page.grab()  # the leaf paints with its blows and seals
    for words in (
        "Next Blow",
        "Next Round",
        "Restart",
        "Add Combatant",
        "Edit Combatant",
        "Remove Combatant",
        "Form a Group",
        "Break up a Group",
    ):
        _button(page, words).click()
    assert asked == [
        (action, 0)
        for action in (
            "next_blow",
            "next_round",
            "restart_fight",
            "add_combatant",
            "edit_combatant",
            "remove_combatant",
            "form_group",
            "break_group",
        )
    ]
    window.open_siege(saga.sieges[0].id)
    page = window.page()
    assert isinstance(page, SiegePage)
    page.grab()
    _button(page, "Next Siege Event").click()
    assert asked[-1] == ("next_siege_event", 0)


def test_every_set_of_medallions_paints_in_both_themes(app):
    image = QImage(160, 160, QImage.Format.Format_ARGB32)
    for p in PALETTES:
        for key in medallions.KEYS:
            for season in SEASONS:
                image.fill(0)
                painter = QPainter(image)
                drawn.paint(
                    painter, key, QPointF(80, 80), 40, season, 1221, p, now=True
                )
                painter.end()
                assert image.pixelColor(80, 80).alpha() > 0, (key, season)
    assert set(drawn.PAINTERS) == set(medallions.KEYS)


def test_a_battle_card_plays_edits_and_deletes(app, monkeypatch):
    window, saga = _window()
    asked: list[tuple[str, int | None]] = []
    monkeypatch.setattr(
        conflicts, "command", lambda _saga, action, row: asked.append((action, row))
    )
    ran: list = []
    window.run = lambda command, *a, **k: ran.append(command)  # type: ignore[method-assign]
    window.go(window.trail)
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")  # type: ignore[attr-defined]
    titles = [label.text() for label in page.findChildren(QLabel)]
    assert titles.index(battles.title(saga)) < titles.index(fights.title(saga))
    assert saga.battles, "the sample saga fights a battle"
    _button(page, "Battle Event").click()
    assert asked == [("conflict_battle_event", 0)]
    _button(page, "Edit").click()
    _button(page, "Delete").click()
    assert [type(c).__name__ for c in ran[-2:]] == ["Form", "Confirm"]


def _conflicts_card(window: MainWindow, name: str) -> ClickableCard:
    """The card named `name` on the saga page's Conflicts chapter."""
    window.go(window._up_to(SAGA))
    page = window.page()
    assert page is not None
    page.codex.open_chapter("Conflicts")  # type: ignore[attr-defined]
    [card] = [c for c in page.findChildren(ClickableCard) if name in _words(c)]
    return card


def _answering(monkeypatch: pytest.MonkeyPatch, answer: object) -> list:
    """Answer every step with `answer`, keeping the questions asked."""
    asked: list = []

    def reply(_window: MainWindow, question: object) -> object:
        asked.append(question)
        return answer

    monkeypatch.setattr(MainWindow, "_answer", reply)
    return asked


@pytest.mark.parametrize(
    ("name", "edit_title", "kept"),
    [
        ("The Fray at Testford", "Edit a Fight", "Wounds it dealt stay"),
        ("The Siege of Testburg", "Edit a Siege", "Delete the siege"),
    ],
)
def test_a_fight_or_siege_card_edits_and_deletes(
    app: QApplication,
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    edit_title: str,
    kept: str,
) -> None:
    window, saga = _window()
    asked = _answering(monkeypatch, CANCELLED)
    _button(_conflicts_card(window, name), "Edit").click()
    assert [q.title for q in asked] == [edit_title]
    _button(_conflicts_card(window, name), "Delete").click()
    assert kept in asked[-1].question
    assert name in [r.name for r in [*saga.fights, *saga.sieges]], "Cancel keeps it"
    _answering(monkeypatch, True)
    _button(_conflicts_card(window, name), "Delete").click()
    assert name not in [r.name for r in [*saga.fights, *saga.sieges]]


@pytest.mark.parametrize("kind", ["fight", "siege"])
def test_delete_on_a_fight_or_siege_page_goes_back_to_conflicts(
    app: QApplication, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    window, saga = _window()
    window.go(window._up_to(SAGA))  # left at its first chapter, not Conflicts
    records = saga.fights if kind == "fight" else saga.sieges
    record_id = records[0].id
    opened = window.open_fight if kind == "fight" else window.open_siege
    delete = "Delete Fight" if kind == "fight" else "Delete Siege"
    _answering(monkeypatch, CANCELLED)
    opened(record_id)
    _button(window.page(), delete).click()
    assert record_id in [r.id for r in records], "Cancel keeps it"
    assert isinstance(window.page(), FightPage if kind == "fight" else SiegePage)
    _answering(monkeypatch, True)
    _button(window.page(), delete).click()
    assert record_id not in [r.id for r in records]
    codex = window.page().codex  # type: ignore[union-attr]
    assert codex.chapters()[codex.rail.currentRow()] == "Conflicts"


def test_a_siege_between_lords_names_and_flies_their_arms(app):
    from ars_magica_manager.gui.region import NeighbourPage

    saga = _saga()
    gottfried = saga.neighbour("gottfried")
    assert gottfried is not None
    siege = saga.sieges[-1]
    siege.castle, siege.besieger, siege.holder = "", "", ""
    siege.besieger_id = gottfried.id
    assert sieges.besieger_name(saga, siege) == gottfried.name
    page = SiegePage(
        saga, siege, PALETTES[0], lambda _command: None, lambda _command: None
    )
    page.grab()  # the shields and the names paint from the linked lord
    fief = NeighbourPage(saga, gottfried, PALETTES[0])
    for name in fief.chapters():
        fief.codex.open_chapter(name)
    titles = [label.text() for label in fief.findChildren(QLabel)]
    assert any(t.startswith("Sieges (") for t in titles)


def test_a_dead_fighter_shows_dead_in_the_fatigue_column_an_out_one_keeps_its_pips(
    app, monkeypatch
):
    saga = _saga()
    fight = saga.fights[0]
    dead, out = fight.sides[1].combatants[:2]
    dead.wounds.incapacitated = dead.wounds.dead = True
    out.out = "Disengaged"
    boxed: list[tuple[QRectF, str]] = []
    letters: list[tuple[QPointF, str]] = []
    real_boxed, real_text = drawing._boxed, drawing._text
    monkeypatch.setattr(
        drawing,
        "_boxed",
        lambda g, rect, words, *a: (
            boxed.append((rect, words)),
            real_boxed(g, rect, words, *a),
        ),
    )
    monkeypatch.setattr(
        drawing,
        "_text",
        lambda g, at, words, *a: (
            letters.append((at, words)),
            real_text(g, at, words, *a),
        ),
    )
    pips: list[QPointF] = []
    real_pips = drawing._pips
    monkeypatch.setattr(
        drawing,
        "_pips",
        lambda g, fx, cy, *a: (pips.append(QPointF(fx, cy)), real_pips(g, fx, cy, *a)),
    )
    page = FightPage(saga, fight, PALETTES[0], lambda _c: None, lambda _c: None)
    page.resize(1366, 768)
    page.grab()

    def on_row(rect: QRectF, at: QPointF, drop: float = 0) -> bool:
        # The two sides' rows share their lines; a side is ~400 px wide.
        return (
            abs(at.y() - drop - rect.center().y()) < 2
            and abs(at.x() - rect.center().x()) < 420
        )

    def row_letter(rect: QRectF, letter: str) -> float:
        return next(
            at.x() for at, words in letters if words == letter and on_row(rect, at, 4)
        )

    # Dead takes the pips' place, after the wound boxes, and fits there.
    [rect] = [r for r, words in boxed if words == "Dead"]
    assert rect.left() > row_letter(rect, "I") + 12 + 2  # the I box, and room after
    assert not [at for at in pips if on_row(rect, at)]
    assert (
        QFontMetricsF(drawing.font(drawing.HINT)).horizontalAdvance("Dead")
        <= rect.width()
    )
    # An out fighter's Fatigue still matters: its word goes beside its
    # name, before the wound boxes, and its pips stay.
    [rect] = [r for r, words in boxed if words == "Disengaged"]
    assert rect.right() <= row_letter(rect, "L")
    assert [at for at in pips if on_row(rect, at)]


# -- the siege page's chronicle --


def test_the_siege_chronicle_shows_every_event_and_wraps_long_lines(app):
    siege = Siege(
        "S",
        events=[
            SiegeEvent(7 * n, "Keep the stockade", f"Event {n}") for n in range(12)
        ],
    )
    siege.events.append(
        SiegeEvent(90, "Escalade", "The besiegers win a foothold " * 20, ["a " * 200])
    )
    body = SiegeBody(Saga(id="s", name="S", sieges=[siege]), siege, PALETTES[0])
    rows = body._chronicle_rows(980)
    words = [text for _, text, _ in rows]
    assert words[0] == "Day 0: Event 0" and "Day 77: Event 11" in words
    assert sum(1 for _, _, opens in rows if opens) == 13
    assert len(rows) > 13 + 2  # the long event and its working wrap
    short = body._height(1000)
    body.resize(1000, short)
    assert body.minimumHeight() >= short
    siege.events.append(SiegeEvent(97, "Keep the stockade", "One more"))
    assert body._height(1000) > short
