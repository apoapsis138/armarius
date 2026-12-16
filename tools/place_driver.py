"""The desktop's driver for a Place's recipe (place_recipes.py): it opens
the Place in a MainWindow on a saga, offscreen, and saves a picture of it.

    png = open_place(index_locorum.find(trail), saga_id, out_folder)

The screen tests run it on a fixture saga; place_shot.py runs it on a
throwaway copy of a real save (probe_kit). Sounds and motion are off
under both. A process window is pictured on its own while open, then
closed unanswered, so nothing is saved; the windows a step asks before it
are answered as they open, with what they show.
"""

from __future__ import annotations

import contextlib
import copy
import random
import re
from collections.abc import Callable, Generator, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Self
from unittest import mock

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QDialog,
    QFileDialog,
    QLabel,
    QScrollArea,
    QWidget,
)

from ars_magica_manager import (
    choice_templates,
    chronicle,
    grog_templates,
    hosting,
    library_holding,
    packs,
    seasons,
    storage,
    stores,
    storyguides,
    table_rolls,
    traditions,
    transfer,
    viewing,
    virtual_tabletop,
)
from ars_magica_manager import index_locorum as il
from ars_magica_manager import place_recipes as pr
from ars_magica_manager.commands import ChooseFile
from ars_magica_manager.forms import advance, creation
from ars_magica_manager.forms import choice_templates as choice_forms
from ars_magica_manager.forms.more import registry
from ars_magica_manager.gui import window as w
from ars_magica_manager.gui.atlas import MapView
from ars_magica_manager.gui.chronicle_pane import ChroniclePane
from ars_magica_manager.gui.editing import Section
from ars_magica_manager.gui.forms import (
    FieldsDialog,
    MenuDrop,
    _PickerField,
    ask_question,
)
from ars_magica_manager.gui.hosting import HostingWindow, RailPages
from ars_magica_manager.gui.widgets import ClickableCard, Codex
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    ExperimentalEffect,
    KnownSpell,
    Possession,
    Saga,
    SeasonPlan,
    Spell,
    SpellDesign,
    VirtueFlawInstance,
    XpAllocation,
)
from ars_magica_manager.remote.identity import KeychainStore, MemoryStore
from ars_magica_manager.remote.passcodes import RemotePasscodes, passcodes_path
from ars_magica_manager.remote.plan import RemotePlan
from ars_magica_manager.rules import activities, lab_seasons, laboratory_seasons
from ars_magica_manager.rules.xp import ability_xp, art_xp
from ars_magica_manager.sheets import region as region_sheet

#: The window's size for a picture: room for the rail, a chapter and the
#: inspector.
SIZE = (1400, 900)

#: How many windows a step may answer on the way to the one pictured.
ANSWERS = 40

_SEASON_SEEDS = {"advance-experiment-results": 1, "advance-twilight": 10}


def _arrange_season_plan(saga: Saga, kind: str) -> None:
    if not saga.characters:
        raise pr.NotFound("the saga has no character")
    magus = saga.characters[0]
    magus.abilities.append(Ability("Magic Theory", xp=ability_xp(6)))
    magus.arts.update(creo=ArtScore(xp=art_xp(10)), ignem=ArtScore(xp=art_xp(10)))
    plan = SeasonPlan(
        magus.id, saga.current_year, saga.current_season, lab_seasons.INVENT
    )
    if kind == "advance-new-lab":
        saga.laboratories.clear()
        magus.assigned_lab_id = None
        plan.activity = laboratory_seasons.NEW
    elif kind == "advance-season-dice":
        saga.who_rolls = "every"
        plan.activity = activities.VIS_STUDY
        plan.allocations = [XpAllocation("art:Creo")]
        plan.vis_from = "character"
    else:
        if not saga.laboratories:
            raise pr.NotFound("the saga has no laboratory")
        plan.lab_id = saga.laboratories[0].id
        plan.design = SpellDesign(
            key="experimental-ward",
            name="Hot Ward",
            technique="Creo",
            form="Ignem",
            base_level=4,
            range="Personal",
            duration="Momentary",
            target="Individual",
        )
        if kind == "advance-retire-flawed":
            flawed = Spell(
                "flawed-ward",
                "Hot Ward",
                "Creo",
                "Ignem",
                level=4,
                experimental_effects=[
                    ExperimentalEffect(
                        "side",
                        "major flaw",
                        year=saga.current_year - 1,
                        season="Spring",
                        magic_theory=4,
                    )
                ],
            )
            magus.invented_spells.append(flawed)
            magus.spells_known.append(KnownSpell(spell_id=flawed.id))
            plan.design.source_spell_id = flawed.id
            plan.recreating = f"spell:{flawed.id}"
        elif kind == "advance-interrupted":
            plan.until_done = True
        else:
            plan.experimenting = True
            plan.risk = 1
            if kind == "advance-twilight":
                saga.laboratories[0].characteristics.safety = -5
    seasons.set_plan(saga, plan)


def _arrange_vis_waiting(saga: Saga) -> None:
    if not saga.covenants:
        raise pr.NotFound("the saga has no covenant")
    saga.harvest_vis_by_hand = True
    saga.covenants[0].possessions.append(
        Possession(
            id="spring-vis",
            kind="vis_source",
            name="The spring",
            art="Aquam",
            pawns=3,
            season=saga.current_season,
        )
    )


def _arrange_harvest_vis(saga: Saga) -> None:
    if not saga.covenants:
        raise pr.NotFound("the saga has no covenant")
    saga.harvest_vis_by_hand = True
    source = next(
        (p for p in saga.covenants[0].possessions if p.kind == "vis_source"),
        None,
    )
    if source is None:
        raise pr.NotFound("the covenant has no vis source")
    source.art, source.pawns, source.season = "Aquam", 3, saga.current_season


def _arrange_invent_guideline(saga: Saga) -> None:
    if not saga.characters or not saga.laboratories:
        raise pr.NotFound("the saga needs a character and laboratory")
    seasons.set_plan(
        saga,
        SeasonPlan(
            saga.characters[0].id,
            saga.current_year,
            saga.current_season,
            lab_seasons.INVENT,
            lab_id=saga.laboratories[0].id,
        ),
    )


def _arrange_issue_invite(saga: Saga) -> None:
    if not saga.players:
        raise pr.NotFound("the saga has no player")
    RemotePlan(saga.id, saga.name, "https://walk.example.invalid").remember()
    RemotePasscodes(passcodes_path(saga.name)).allow(saga.players[0])


def _arrange_session_flag(saga: Saga, *, playing_scene: bool = False) -> None:
    if not saga.sessions:
        return
    if playing_scene:
        if saga.sessions[0].scenes:
            saga.sessions[0].scenes[0].state = "playing"
    else:
        saga.sessions[0].under_way = False


def _arrange_character_attr(saga: Saga, setup: str) -> None:
    if not saga.characters:
        raise pr.NotFound("the saga has no character")
    magus = saga.characters[0]
    if setup == "handouts":
        magus.background.everyone_plays = True
    elif setup == "house-acclaim":
        magus.hermetic.house = "house_bonisagus"
    elif setup == "gauntlet":
        magus.virtues_flaws.append(VirtueFlawInstance("vf_apprentice"))


_ARRANGEMENTS: dict[str, Callable[[Saga], None]] = {
    "advance-unplanned": lambda s: setattr(s, "notify_npc_unplanned", True),
    "world-turns": lambda s: setattr(s, "current_season", "Winter"),
    "advance-vis-waiting": _arrange_vis_waiting,
    "advance-new-lab": lambda s: _arrange_season_plan(s, "advance-new-lab"),
    "advance-interrupted": lambda s: _arrange_season_plan(s, "advance-interrupted"),
    "advance-experiment-results": lambda s: _arrange_season_plan(
        s, "advance-experiment-results"
    ),
    "advance-retire-flawed": lambda s: _arrange_season_plan(s, "advance-retire-flawed"),
    "advance-season-dice": lambda s: _arrange_season_plan(s, "advance-season-dice"),
    "advance-twilight": lambda s: _arrange_season_plan(s, "advance-twilight"),
    "harvest-vis": _arrange_harvest_vis,
    "fights": lambda s: _arrange_session_flag(s, playing_scene=True),
    "spell-effects": lambda s: _arrange_session_flag(s, playing_scene=False),
    "boost-spell": lambda s: _arrange_session_flag(s, playing_scene=False),
    "invent-spell-guideline": _arrange_invent_guideline,
    "issue-invite": _arrange_issue_invite,
    "handouts": lambda s: _arrange_character_attr(s, "handouts"),
    "entered-dice": lambda s: setattr(s, "who_rolls", "every"),
    "house-acclaim": lambda s: _arrange_character_attr(s, "house-acclaim"),
    "gauntlet": lambda s: _arrange_character_attr(s, "gauntlet"),
}


def _template_values(saga: Saga, target: str) -> dict[str, str]:
    if target == "grog-templates":
        kind = "grog"
        choices = [t.id for t in grog_templates.templates(saga)]
    elif target == "animal-grogs":
        kind = "grog"
        choices = [t.id for t in grog_templates.animal_templates(saga)]
    elif target == "grog-template-companion":
        kind = "companion"
        choices = [key for _, key in choice_forms.grog_companion_options(saga)]
    else:
        kind = (
            "mythic companion"
            if target == "mythic-companion-templates"
            else "companion"
        )
        choices = [
            t.id
            for t in choice_templates.templates(saga, kind)
            if choice_forms.HELP_IDS[t.kind] == target
        ]
    if not choices:
        raise pr.NotFound(f"no template opens {target!r} with the books in play")
    return {
        "name": "A new character",
        "type": kind,
        creation.template_key(kind): choices[0],
    }


def _settle() -> None:
    for _ in range(8):
        QApplication.processEvents()


def _capture(dialog: QDialog) -> QPixmap:
    surface = dialog.menu if isinstance(dialog, MenuDrop) else dialog
    if isinstance(surface, QFileDialog):
        surface.setOption(QFileDialog.Option.DontUseNativeDialog)
    surface.show()
    _settle()
    picture = surface.grab()
    surface.close()
    return picture


def _choose_menu(dialog: MenuDrop, choice: str) -> int:
    if choice not in dialog.entries():
        raise pr.NotFound(f"no entry {choice!r} in {dialog.windowTitle()}")
    dialog.choose(choice)
    return int(dialog.result())


def _save_defaults(dialog: QDialog, told: list[str]) -> int:
    save = getattr(dialog, "try_save", None)
    if save is None:
        dialog.close()
        return int(QDialog.DialogCode.Accepted)
    save()
    _settle()
    done = dialog.result()
    if done != QDialog.DialogCode.Accepted:
        error = getattr(dialog, "error", None)
        why = error.text() if error is not None else ""
        told.append(f"{dialog.windowTitle()} refused{': ' + why if why else ''}")
    dialog.close()
    return int(done)


#: Where a shown title's count or qualifier starts: in brackets, or after a "·".
_SUFFIX = re.compile(r" \(|\s+·\s+")


def _bare_title(title: str) -> str:
    """A tab's or section's title with any count or qualifier left off, so
    "Effects and Items (Vitkir)" and "Seats · 2" match the Trail's words."""
    title = _SUFFIX.split(title, maxsplit=1)[0].strip()
    return "Cases" if re.fullmatch(r"Cases for \d+", title) else title


def button_label(button: QAbstractButton) -> str:
    """A button's words, its shortcut mark and any trailing dots left off."""
    return _control_label(button.text() or button.accessibleName())


def _control_label(text: str) -> str:
    return text.replace("&", "").strip().rstrip(".…").strip()


def _records(saga: Saga, page: str) -> Sequence[Any]:
    """The records a page of kind `page` can open on; one None for a page
    that has none of its own."""
    lists = {
        w.CHARACTER: saga.characters,
        w.FAMILIAR: saga.familiars,
        w.COVENANT: saga.covenants,
        w.LABORATORY: saga.laboratories,
        w.TRIBUNAL: saga.tribunals,
        w.NEIGHBOUR: saga.neighbours,
        w.CREATURE: saga.creatures,
        w.FIGHT: saga.fights,
        w.SIEGE: saga.sieges,
        w.SESSION: saga.sessions,
        w.WORKSHEET: [*saga.characters, *saga.covenants, *saga.laboratories],
    }
    return lists.get(page, [None])


def _openers(window: w.MainWindow) -> dict[str, Callable[[Any], None]]:
    """How the window opens a page of each kind, on a record (or None)."""
    up = [w.Place(w.SHELF), w.Place(w.SAGA)]

    def help_page(_: Any) -> None:
        window.go(up)
        window.open_help()

    return {
        w.SHELF: lambda _: window.go([w.Place(w.SHELF)]),
        w.SAGA: lambda _: window.go(up),
        w.HELP: help_page,
        w.CONTENT: lambda _: window.open_content(),
        w.SEASONS: lambda _: window.open_seasons(),
        w.ARMARIUM: lambda _: window.open_store(stores.ARMARIUM),
        w.CUSTODIA: lambda _: window.open_store(stores.CUSTODIA),
        w.CHARACTER: lambda r: window.show_character(r.id),
        w.FAMILIAR: lambda r: window.open_familiar(r.id),
        w.COVENANT: lambda r: window.open_covenant(r.id),
        w.LABORATORY: lambda r: window.open_laboratory(r.id),
        w.TRIBUNAL: lambda r: window.open_tribunal(r.id),
        w.NEIGHBOUR: lambda r: window.open_neighbour(r.id),
        w.CREATURE: lambda r: window.open_creature(r.id),
        w.FIGHT: lambda r: window.open_fight(r.id),
        w.SIEGE: lambda r: window.open_siege(r.id),
        w.SESSION: lambda r: window.open_session(r.id),
        w.WORKSHEET: lambda r: window.open_worksheet(r.id),
    }


class Desktop:
    """Runs a recipe's steps on a MainWindow, on its `record`th record of
    the page's kind, saving its picture to `picture`; used as a context
    manager, so what a step turns on for the run is turned off after."""

    def __init__(self, window: w.MainWindow, picture: Path, record: int = 0) -> None:
        self.window = window
        self.picture = picture
        self.record = record
        #: The process window a step opened, as it looked while open.
        self.held: QPixmap | None = None
        self.patches = contextlib.ExitStack()
        #: The window a press looks among, where it isn't the page.
        self.surface: QWidget | None = None

    def __enter__(self) -> Self:
        store = MemoryStore()
        self.patches.enter_context(
            mock.patch.multiple(
                KeychainStore, get=store.get, set=store.set, delete=store.delete
            )
        )
        return self

    def __exit__(self, *_: object) -> None:
        self.patches.close()

    def arrange(self, setup: str) -> None:
        saga = self.window.saga
        if saga is None:
            raise pr.NotFound("no saga is open")
        handler = _ARRANGEMENTS.get(setup)
        if handler is None:
            raise pr.NotFound(f"no arrangement {setup!r}")
        original = saga
        arranged = copy.deepcopy(saga)
        self.window.saga = arranged
        self.patches.callback(setattr, self.window, "saga", original)
        if setup == "handouts" and arranged.players:
            player_id = arranged.players[0].id
            self.patches.enter_context(
                mock.patch.object(chronicle, "here", lambda: player_id)
            )
        handler(arranged)

    def _codex(self) -> Codex:
        codex = getattr(self.window.page(), "codex", None)
        if not isinstance(codex, Codex):
            raise pr.NotFound("the page on show has no tabs")
        return codex

    def open_record(self, page: str) -> None:
        saga = self.window.saga
        if saga is None:
            raise pr.NotFound("no saga is open")
        opener = _openers(self.window).get(page)
        if opener is None:
            raise pr.NotFound(f"the driver can't open a {page} page")
        records = _records(saga, page)
        if self.record >= len(records):
            raise pr.NotFound(f"the saga has no {page} number {self.record + 1}")
        opener(records[self.record])
        _settle()
        shown = self.window.trail[-1].kind if self.window.trail else None
        if shown != page:
            raise pr.NotFound(f"a {page} page was asked for, a {shown} page opened")

    def open_tab(self, title: str) -> None:
        if isinstance(self.surface, HostingWindow):
            self._open_rail_tab(self.surface.tabs, title)
            return
        codex = self._codex()
        chapters = codex.chapters()
        if title not in chapters:
            raise pr.NotFound(f"no tab {title!r} among {', '.join(chapters)}")
        codex.open_chapter(title)
        _settle()

    def _open_rail_tab(self, tabs: RailPages, title: str) -> None:
        if not tabs.isEnabled():
            raise pr.NotFound("the hosting window's tabs are switched off")
        names = [
            _bare_title(tabs.rail.item(i).text()) for i in range(tabs.rail.count())
        ]
        if _bare_title(title) not in names:
            raise pr.NotFound(f"no tab {title!r} among {', '.join(names)}")
        tabs.setCurrentIndex(names.index(_bare_title(title)))
        _settle()

    def show_section(self, title: str) -> None:
        chapter = self._codex().pages.currentWidget()
        _scroll_to(_heading(chapter, title))
        _settle()

    def seek_section(self, title: str) -> None:
        page = self.window.page()
        codex = getattr(page, "codex", None)
        if not isinstance(codex, Codex):
            _scroll_to(_heading(page, title))
            _settle()
            return
        for chapter in codex.chapters():
            codex.open_chapter(chapter)
            _settle()
            found = _find_heading(codex.pages.currentWidget(), title)
            if found is not None:
                _scroll_to(found)
                _settle()
                return
        raise pr.NotFound(
            f"no section {title!r} on any of {', '.join(codex.chapters())}"
        )

    def tabletop_on(self) -> None:
        self.patches.enter_context(
            mock.patch.object(virtual_tabletop, "on", lambda: True)
        )

    def player_view(self) -> None:
        saga = self.window.saga
        if saga is None:
            raise pr.NotFound("no saga is open")
        if not viewing.player_view_on(saga.id):
            self.patches.enter_context(mock.patch.object(storyguides, "log_switch"))
            self.window.toggle_player_view()
            self.patches.callback(self.window.toggle_player_view)
        _settle()

    @contextlib.contextmanager
    def _holding(
        self,
        wanted: str,
        choice: str = "",
        file: Path | None = None,
        *,
        fields: dict[str, str] | None = None,
        picker: str = "",
    ) -> Generator[list[str]]:
        """While a step runs: the first window it opens (or, given
        `wanted`, the one with that help id) is held as it looks, then
        closed unanswered, so the step ends cancelled; windows before it
        are answered with what they show, as their own OK would (a window
        that refuses stops the step). Nothing is saved, backed up or
        hosted, nor waits on a window offscreen. Yields what the app told
        meanwhile."""
        window = self.window
        told: list[str] = []
        answered: list[str] = []
        reached = not wanted

        def catch(dialog: QDialog) -> int:
            if not reached:
                # A notice on the way to the window wanted.
                return accept(dialog)
            if self.held is None:
                self.held = _capture(dialog)
            return int(QDialog.DialogCode.Rejected)

        def accept(dialog: QDialog) -> int:
            nonlocal reached
            if len(answered) >= ANSWERS:
                raise pr.NotFound(f"no window {wanted!r} after {', '.join(answered)}")
            title = dialog.windowTitle() or "a window"
            answered.append(title)
            if isinstance(dialog, MenuDrop) and choice:
                return _choose_menu(dialog, choice)
            if isinstance(dialog, QFileDialog):
                told.append(f"{title} needs a file")
                return int(QDialog.DialogCode.Rejected)
            # Shown first, so its fields are drawn and give their values.
            dialog.show()
            _settle()
            if fields and len(answered) == 1 and isinstance(dialog, FieldsDialog):
                for key, value in fields.items():
                    dialog.set_value(key, value)
            if picker and len(answered) == 1 and isinstance(dialog, FieldsDialog):
                field = dialog.inputs.get(picker)
                if not isinstance(field, _PickerField) or not field.isVisibleTo(dialog):
                    raise pr.NotFound(f"no visible picker {picker!r} in {title}")
                reached = True
                dialog.ask = catch
                dialog.pick(picker)
                dialog.done(int(QDialog.DialogCode.Rejected))
                return int(QDialog.DialogCode.Rejected)
            return _save_defaults(dialog, told)

        given = window._answer

        def answer(question: Any) -> object:
            nonlocal reached
            help_id = getattr(question, "help_id", "")
            if not wanted or help_id == wanted or self.held is not None:
                reached = True
                return given(question)
            if (
                isinstance(question, ChooseFile)
                and file is not None
                and not question.save
                and file.suffix in question.suffixes
            ):
                return file
            return ask_question(
                question, window.palette_, window, accept, memory=window.picker_filters
            )

        def no_hosting(_: object) -> str:
            return "No hosting while a Place is pictured."

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(hosting.HOST, "start", no_hosting))
            stack.enter_context(
                mock.patch.object(storage, "backup_saga", lambda saga: Path())
            )
            stack.enter_context(mock.patch.object(window, "ask", catch))
            stack.enter_context(mock.patch.object(window, "_answer", answer))
            stack.enter_context(
                mock.patch.object(
                    window,
                    "tell",
                    lambda title, words: told.append(f"{title}: {words}"),
                )
            )
            stack.enter_context(mock.patch.object(window, "save_saga", lambda: None))
            stack.enter_context(mock.patch.object(QDialog, "exec", catch))
            yield told
        if self.held is None:
            seen = f" (answered {', '.join(answered)})" if answered else ""
            raise pr.NotFound(("; ".join(told) or "it opened no window") + seen)

    def run_action(self, action: str, window: str = "", *, choice: str = "") -> None:
        page = self.window.menu_page()
        if page is None:
            raise pr.NotFound("no page with actions is on show")
        with contextlib.ExitStack() as stack:
            file = None
            fields = (
                _template_values(page.saga, window)
                if action == "create_character" and window
                else None
            )
            if window == "spell-effects":
                stack.enter_context(
                    mock.patch.object(table_rolls, "dice", lambda: random.Random(5))
                )
            if window == "import-pack" and action == "import_data":
                folder = Path(
                    stack.enter_context(TemporaryDirectory(dir=self.picture.parent))
                )
                sample = Character(
                    id="sample-companion", name="An example companion", type="companion"
                )
                pack = packs.pack_data(
                    Saga(id="sample-saga", name="Example Saga"),
                    "Example Content Pack",
                    [],
                    [],
                    [],
                    characters_besides=[sample],
                )
                file = transfer.write_export(folder / "example.json", pack)
            stack.enter_context(self._holding(window, choice, file, fields=fields))
            self.window.run(registry.STEPS[action](page))

    def select_row(self, section: str, row: int = 0) -> None:
        holder = self._button_area(section)
        for view in holder.findChildren(QAbstractItemView):
            if not view.isVisibleTo(holder):
                continue
            model = view.model()
            if model is not None:
                rows = [
                    index
                    for i in range(model.rowCount())
                    if (index := model.index(i, 0)).flags()
                    & Qt.ItemFlag.ItemIsSelectable
                ]
                if row < len(rows):
                    view.setFocus()
                    view.setCurrentIndex(rows[row])
                    _settle()
                    return
        cards = [
            card
            for card in holder.findChildren(ClickableCard)
            if card.isVisibleTo(holder)
        ]
        if row < len(cards):
            QTest.mouseClick(cards[row], Qt.MouseButton.LeftButton)
            _settle()
            return
        raise pr.NotFound(f"no row {row + 1} in {section!r}")

    def press(
        self, label: str, window: str = "", section: str = "", *, picker: str = ""
    ) -> None:
        if isinstance(self.surface, ChroniclePane):
            for action in self.surface.more_menu.actions():
                if (
                    action.isVisible()
                    and action.isEnabled()
                    and _control_label(action.text()) == label
                ):
                    with self._holding(window):
                        action.trigger()
                    return
        button = self._button(label, section)
        with self._holding(window, picker=picker):
            button.click()
            if window == "atlas-scale":
                view = self.window.findChild(MapView)
                if view is None or view.picking is None:
                    raise pr.NotFound("the Atlas did not ask for the scale bar")
                rect = view.sceneRect()
                for fraction in (0.25, 0.75):
                    point = view.mapFromScene(
                        QPointF(rect.width() * fraction, rect.height() / 2)
                    )
                    QTest.mouseClick(
                        view.viewport(), Qt.MouseButton.LeftButton, pos=point
                    )
            _settle()

    def click(self, label: str) -> None:
        if label == "Chronicle":
            if not self.window.chronicle_button.isVisible():
                raise pr.NotFound("the Chronicle button is hidden")
            self.surface = self.window.chronicle_pane
            if self.window.chronicle_pane.collapsed:
                self.window.chronicle_button.click()
            _settle()
            return
        button = self._button(label)
        if label == "By place" and (saga := self.window.saga) is not None:
            self.patches.callback(
                region_sheet.choose_view, saga, region_sheet.view(saga)
            )
        elif label in {"Shelves", "By subject"}:
            self.patches.callback(
                library_holding.remember_library_view, library_holding.library_view()
            )
        button.click()
        _settle()

    def _button_area(self, section: str) -> QWidget:
        page = self.surface or self.window.page()
        if page is None:
            raise pr.NotFound("no page is on show")
        if section:
            shown = [s for s in page.findChildren(Section) if s.isVisibleTo(page)]
            return _section(shown, section)
        return page

    def _button(self, label: str, section: str = "") -> QAbstractButton:
        holder = self.window if label == "Read in full" else self._button_area(section)
        shown = [
            b
            for b in holder.findChildren(QAbstractButton)
            if b.isVisibleTo(holder) and b.isEnabled()
        ]
        matching = [b for b in shown if button_label(b).casefold() == label.casefold()]
        if not matching:
            labels = sorted({button_label(b) for b in shown} - {""})
            raise pr.NotFound(f"no button {label!r} among {', '.join(labels)}")
        if len(matching) > 1:
            raise pr.NotFound(
                f"{len(matching)} buttons {label!r}: name the section it's in"
            )
        return matching[0]

    def open_hosting(self) -> None:
        self.window.open_hosting()
        _settle()
        shown = [w for w in self.window.findChildren(HostingWindow) if w.isVisible()]
        if not shown:
            raise pr.NotFound("the hosting window didn't open")
        self.surface = shown[0]

    def advance_season(self, window: str) -> None:
        with self._holding(window):
            if window in _SEASON_SEEDS:
                form = advance.advance_season
                seed = _SEASON_SEEDS[window]
                self.patches.enter_context(
                    mock.patch.object(
                        advance,
                        "advance_season",
                        lambda saga, backup: form(
                            saga, backup, lambda: random.Random(seed)
                        ),
                    )
                )
            self.window.advance_season()
            _settle()

    def screenshot(self) -> None:
        _settle()
        picture = self.held if self.held is not None else self.window.grab()
        if not picture.save(str(self.picture)):
            raise pr.NotFound(f"couldn't save {self.picture.name}")


def _find_section(sections: Sequence[Section], title: str) -> Section | None:
    """The section titled `title` among `sections`, or None."""
    wanted = _bare_title(title)
    return next((s for s in sections if _bare_title(s.title) == wanted), None)


def _find_heading(root: QWidget | None, title: str) -> QWidget | None:
    if root is None:
        return None
    sections = [s for s in root.findChildren(Section) if s.isVisibleTo(root)]
    found = _find_section(sections, title)
    if found is not None:
        return found
    wanted = _bare_title(title)
    for label in root.findChildren(QLabel):
        words = label.property("chapterHeading")
        if (
            isinstance(words, str)
            and _bare_title(words) == wanted
            and label.isVisibleTo(root)
        ):
            return label
    return None


def _heading(root: QWidget | None, title: str) -> QWidget:
    found = _find_heading(root, title)
    if found is None:
        raise pr.NotFound(f"no section {title!r} on the chapter on show")
    return found


def _section(sections: Sequence[Section], title: str) -> Section:
    """The section titled `title` among `sections`."""
    found = _find_section(sections, title)
    if found is None:
        titles = ", ".join(_bare_title(s.title) for s in sections)
        raise pr.NotFound(f"no section {title!r} among {titles}")
    return found


def _scroll_to(found: QWidget) -> None:
    """Scroll the page so `found`'s heading is at the top of the view, as
    far as the page goes."""
    parent = found.parentWidget()
    while parent is not None and not isinstance(parent, QScrollArea):
        parent = parent.parentWidget()
    inner = parent.widget() if isinstance(parent, QScrollArea) else None
    if isinstance(parent, QScrollArea) and inner is not None:
        top = found.mapTo(inner, QPoint(0, 0)).y()
        parent.verticalScrollBar().setValue(top)


def picture_name(place: il.Place) -> str:
    """A file name for a Place's picture, from its Trail below the saga
    and its kind (two Places may share a Trail)."""
    words = "-".join((*(place.trail[2:] or place.trail), place.kind))
    return re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-") + ".png"


def _first_page(steps: pr.Recipe) -> str:
    return next((s.page for s in steps if isinstance(s, pr.OpenRecord)), "")


def _record_indices(saga: Saga, page: str, place: il.Place) -> Sequence[int]:
    records = _records(saga, page)
    _, separator, tradition_suffix = place.key.partition("-trad_")
    if page == w.CHARACTER and place.kind == il.SECTION and separator:
        tradition = traditions.find(f"trad_{tradition_suffix}")
        if tradition is not None:
            return [
                i
                for i, character in enumerate(saga.characters)
                if next(
                    (
                        t.id
                        for t in traditions.of(character)
                        if t.title == tradition.title
                    ),
                    None,
                )
                == tradition.id
            ]
    return range(max(len(records), 1))


def open_place(place: il.Place, saga_id: str, out: Path) -> Path:
    """Open `place` in a window on the saga `saga_id` and save its picture
    in the folder `out`; the picture's path. Each record of the page's
    kind is tried in turn (a Place some records lack opens on the first
    that has it); fails with the first record's place_recipes.RecipeFailed
    if none has it."""
    window = w.MainWindow(saga_ids=[saga_id])
    window.resize(*SIZE)
    window.show()
    _settle()
    picture = out / picture_name(place)
    saga = window.saga
    try:
        page = _first_page(pr.recipe(place))
    except KeyError:
        page = ""
    records = _record_indices(saga, page, place) if saga is not None else [0]
    failed: pr.RecipeFailed | None = None
    try:
        if not records:
            raise pr.RecipeFailed(f"No follower for {il.trail_text(place.trail)}")
        for record in records:
            try:
                with Desktop(window, picture, record) as desktop:
                    pr.run(place, desktop)
            except pr.RecipeFailed as why:
                failed = failed or why
            else:
                return picture
    finally:
        window.close()
    assert failed is not None
    raise failed
