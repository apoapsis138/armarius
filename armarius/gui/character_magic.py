"""The Character sheet's Hermetic Magic chapter: the Arts, the Casting
Scores and the spells known."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QModelIndex, QSize, QSortFilterProxyModel, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .. import (
    artwork,
    casting_text,
    catalog,
    saga_index,
    section_verbs,
)
from .. import page_lists as pls
from .. import spells as spl
from ..arts import (
    ART_ABBREVIATIONS,
    FORMS,
    TECHNIQUES,
    Technique,
    is_art,
    is_technique,
)
from ..arts import Form as ArtForm
from ..commands import Choice
from ..forms import character as cf
from ..forms import row_cast
from ..forms import whereabouts as whereabouts_forms
from ..markup import escape
from ..models import (
    Character,
)
from ..rules import hybrid_magic
from ..sheets import character as cs
from . import pictures
from .cards import edit_button
from .editing import (
    Chooser,
    choose_rows,
    section,
    verb_buttons,
)
from .filter_bar import FilterBar, page_list_bar
from .sheet_parts import TextBlock, side_by_side
from .style.pieces import (
    chapter_title,
    scrolling_page,
    serif,
    text,
)
from .style.tokens import HINT, LABEL, VALUE
from .themes import Palette
from .widgets.tables import arts_heat_grid, offer_rows
from .widgets.tables import table_style as _table_style
from .xp_table import (
    ART_SYMBOL,
    ROW,
    XpTable,
    fit_height,
    score_item,
    table_item,
    xp_words,
)


class _ShownRows(QSortFilterProxyModel):
    """A sorting model that shows only the rows whose first column's
    UserRole is among those a filter bar lets through (all, until told).
    The `unsorted` column (the row Casts) isn't sorted by: clicking its
    header keeps the order there was."""

    def __init__(self, unsorted: int) -> None:
        super().__init__()
        self._shown: set[int] | None = None
        self._unsorted = unsorted

    def sort(
        self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder
    ) -> None:
        if column != self._unsorted:
            super().sort(column, order)

    def show_only(self, shown: set[int]) -> None:
        self.beginFilterChange()
        self._shown = shown
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)

    def filterAcceptsRow(self, source_row: int, source_parent: QModelIndex) -> bool:
        model = self.sourceModel()
        index = model.index(source_row, 0, source_parent)
        return (
            self._shown is None or index.data(Qt.ItemDataRole.UserRole) in self._shown
        )


def _offer_spell_rows(
    view: QTableView, proxy: QSortFilterProxyModel, character: Character, bar: FilterBar
) -> None:
    """Let Find choose a Known Spell's row (offer_rows), through the
    sorted view to the spell's place in spells_known; where `bar`'s
    search or filters hide it, they are cleared first, so it is chosen."""

    def row_of(index: int | None) -> int | None:
        return next(
            (
                r
                for r in range(proxy.rowCount())
                if index is not None
                and proxy.index(r, 0).data(Qt.ItemDataRole.UserRole) == index
            ),
            None,
        )

    def choose(spell_id: str) -> QWidget | None:
        index = saga_index.spell_row(character, spell_id)
        if index is None:
            return None
        row = row_of(index)
        if row is None:
            bar.clear_search_and_filters()
            row = row_of(index)
        if row is None:
            return None
        view.selectRow(row)
        return view

    offer_rows(view, saga_index.SPELLS, choose)


class HermeticMagic:
    """The Hermetic Magic chapter, mixed into the page (CharacterSheet), whose
    saga, character, palette and inspector it draws with."""

    def _hermetic(self) -> QWidget:
        p, saga, c = self.p, self.saga, self.character
        spells = Chooser()
        moving = self.placer.buttons("Current Location") if self.placer else []
        others = self.placer.buttons("Magic Outside the Lab") if self.placer else []
        parts: list[QWidget] = [
            *(
                [
                    section(
                        "Current Location",
                        p,
                        TextBlock(whereabouts_forms.where_line(saga, c), p),
                        buttons=moving,
                    )
                ]
                if moving
                else []
            ),
            section(
                "Magical Arts",
                p,
                self._arts(),
                edits={"Edit": lambda: self.run(cf.arts_form(c))},
            ),
            chapter_title("Casting Scores", p),
            self._casting_grid(),
            *(
                [TextBlock(escape("\n".join(halved)), p)]
                if (halved := casting_text.halved_notes(self.casting_scores))
                else []
            ),
            *(
                [TextBlock("\n".join(virtues), p)]
                if (virtues := casting_text.casting_virtue_lines(c))
                else []
            ),
            *(
                [TextBlock(escape("\n".join(hybrid)), p)]
                if (hybrid := hybrid_magic.summary(c))
                else []
            ),
            *(
                [TextBlock("\n".join(casting_text.certamen_lines(c)), p)]
                if c.type == "magus"
                else []
            ),
            self._known_spells(spells),
            self._raw_vis(),
            *([section("Magic Outside the Lab", p, buttons=others)] if others else []),
        ]
        return scrolling_page(p, *parts)

    def _known_spells(self, spells: Chooser) -> QWidget:
        """Known Spells: Add, Edit and Delete beside the title, and the cast
        buttons on a row of their own, opening on the chosen spell."""
        p, c = self.p, self.character
        placer = (
            self.placer.choosing(
                section_verbs.KNOWN_SPELLS_SECTION,
                lambda: spells.row(len(c.spells_known)),
            )
            if self.placer
            else None
        )
        beside, own = placer.split("Known Spells") if placer else ([], [])
        return section(
            f"Known Spells ({len(c.spells_known)})",
            p,
            self._spells(spells),
            buttons=[
                *verb_buttons(
                    self._table()[section_verbs.KNOWN_SPELLS_SECTION],
                    spells,
                    self.run,
                    p,
                ),
                *beside,
            ],
            own_row=own,
        )

    def _show_art(self, art: object) -> None:
        assert is_art(art)
        kind = "Technique" if is_technique(art) else "Form"
        self.inspect(
            art,
            f"{kind}  ·  {ART_ABBREVIATIONS[art]}",
            cs.art_info_text(self.character, art),
            artwork.art_symbol(art),
        )

    def _arts(self) -> QWidget:
        """The Arts as tables like the Abilities, the Techniques beside the
        Forms: each Art with its symbol, score and experience."""
        p, c = self.p, self.character
        views = []
        for title, arts in (("Technique", TECHNIQUES), ("Form", FORMS)):
            table = XpTable(
                [title, "Score", "Experience"],
                p,
                self._show_art,
                memory=f"{c.id}:{title}",
            )
            for row in cs.art_rows(c, arts):
                name = table_item(row.art, font=serif(VALUE, italic=True))
                symbol = artwork.art_symbol(row.art)
                name.setIcon(
                    QIcon(pictures.pixmap(symbol, p["foreground"], ART_SYMBOL, 2.0))
                )
                name.setToolTip(f"{row.art} ({row.abbreviation})")
                table.add(
                    None,
                    row.art,
                    [name, score_item(row.score)],
                    row.fraction,
                    xp_words(row.xp, row.next_xp),
                )
            table.finish()
            views.append(table)
        self.technique_view, self.form_view = views
        return side_by_side(*views, spacing=14)

    def _casting_grid(self) -> QWidget:
        """Every Casting Score as a heat map, Forms across and Techniques
        down; choosing a cell shows its terms. Keeps the scores for the
        note under the grid."""
        scores = self.casting_scores = cs.casting_grid(self.saga, self.character)

        def show(technique: Technique, form: ArtForm) -> None:
            self.inspect(
                f"{technique} {form}",
                f"{ART_ABBREVIATIONS[technique]}{ART_ABBREVIATIONS[form]}"
                " Casting Score",
                cs.casting_cell_text(
                    scores[technique, form],
                    cs.spontaneous_score(self.saga, self.character, technique, form),
                    self.character,
                ),
                artwork.art_symbol(form),
            )

        self.casting_view = arts_heat_grid(
            {pair: int(score.total) for pair, score in scores.items()},
            self.p,
            show,
            {pair: casting_text.halved_mark(score) for pair, score in scores.items()},
        )
        return self.casting_view

    def _known_spell_shower(self) -> Callable[[QModelIndex, QModelIndex], None]:
        """What Known Spells does as its current row changes: the spell in
        the inspector, or, when the filters hid every spell, nothing."""
        saga, c = self.saga, self.character
        #: The title and line the inspector was last given for a spell here.
        last_shown: tuple[str, str] | None = None

        def show(current: QModelIndex, _previous: QModelIndex) -> None:
            nonlocal last_shown
            index = current.siblingAtColumn(0).data(Qt.ItemDataRole.UserRole)
            if index is None:
                # The spell shown was hidden by the filters with every
                # other: cleared, unless something else is shown since.
                inspector = self.codex.inspector
                if last_shown is not None and inspector.showing(*last_shown):
                    inspector.clear()
                return
            known = c.spells_known[index]
            spell = catalog.find_spell(saga, known.spell_id)
            subtitle = (
                f"{spl.shorthand(spell)}  ·  {spell.range}/{spell.duration}/{spell.target}"
                if spell
                else ""
            )
            symbol = artwork.art_symbol(spell.form) if spell else None
            title = spell.name if spell else known.spell_id
            self.inspect(
                title, subtitle, cs.known_spell_info_text(saga, c, index), symbol
            )
            last_shown = (title, subtitle)

        return show

    def _row_casts(
        self,
        view: QTableView,
        proxy: QSortFilterProxyModel,
        rows: Sequence[cs.SpellRow],
    ) -> None:
        """A Cast button in each Known Spells row's last cell, casting that
        row's spell (row_cast): set again for rows the filters bring back,
        since a filtered-out row's button goes with it."""
        saga, c, p = self.saga, self.character, self.p
        named = {row.index: row.name for row in rows}

        def cast(index: int) -> Callable[[], None]:
            spell_id = c.spells_known[index].spell_id
            return lambda: self.run(row_cast.row_cast(saga, c, spell_id))

        def place(*_args: object) -> None:
            last = proxy.columnCount() - 1
            for r in range(proxy.rowCount()):
                cell = proxy.index(r, last)
                if view.indexWidget(cell) is not None:
                    continue
                index = proxy.index(r, 0).data(Qt.ItemDataRole.UserRole)
                button = edit_button("Cast", p, cast(index), "magic")
                button.setAccessibleName(f"Cast {named[index]}")
                button.setToolTip(f"Cast {named[index]}")
                button.setAutoDefault(True)  # Enter presses it, as Space does
                view.setIndexWidget(cell, button)

        place()
        proxy.layoutChanged.connect(place)
        proxy.rowsInserted.connect(place)
        proxy.modelReset.connect(place)

    def _spells(self, chooser: Chooser | None = None) -> QWidget:
        """Known Spells as a table that sorts by any column, under the
        filter bar of the spells catalog's filters (page_lists), which come
        back as last chosen; choosing a row chooses it for `chooser`."""
        p, saga, c = self.p, self.saga, self.character
        rows = cs.spell_table(saga, c)
        model = _spell_model(rows, p)
        casts = model.columnCount() - 1
        proxy = _ShownRows(unsorted=casts)
        proxy.setSourceModel(model)
        view = QTableView()
        view.setModel(proxy)
        view.setSortingEnabled(True)
        view.sortByColumn(2, Qt.SortOrder.DescendingOrder)
        view.setIconSize(QSize(18, 18))
        view.verticalHeader().hide()
        view.verticalHeader().setDefaultSectionSize(ROW)
        view.setShowGrid(False)
        view.setAlternatingRowColors(True)
        view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        header = view.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

        def keep_sort(section: int, _order: Qt.SortOrder) -> None:
            # The Casts' header isn't sorted by (_ShownRows): its arrow
            # goes back to the column the rows are sorted by.
            if section == casts:
                header.setSortIndicator(proxy.sortColumn(), proxy.sortOrder())

        header.sortIndicatorChanged.connect(keep_sort)
        _table_style(view, p)
        fit_height(view, max(len(rows), 1))
        view.selectionModel().currentRowChanged.connect(self._known_spell_shower())
        if chooser is not None:
            choose_rows(view, chooser, lambda row: rows[row].index)
        if row_cast.casts_from_rows(saga, c):
            self._row_casts(view, proxy, rows)
        else:
            view.setColumnHidden(casts, True)

        entries = pls.known_spell_entries(saga, c)
        #: What the table says when the search and filters hide every spell
        #: (shown or hidden, and worded, by the bar as it starts).
        empty = text("", p["dim"], serif(HINT, italic=True))

        def show_only(shown: list[Choice], said: str) -> None:
            proxy.show_only({entry.value for entry in shown})
            empty.setText(said)
            empty.setVisible(bool(entries) and not shown)

        bar = page_list_bar(pls.CHARACTER_SPELLS, lambda: entries, p, show_only)
        _offer_spell_rows(view, proxy, c, bar)
        self.spell_view, self.spell_bar, self.spell_empty = view, bar, empty
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(bar)
        column.addWidget(empty)
        column.addWidget(view)
        return box


def _spell_model(rows: Sequence[cs.SpellRow], p: Palette) -> QStandardItemModel:
    """The known spells as a model a table view shows, one row each."""
    columns = [
        "Spell",
        "Arts",
        "Level",
        "Range",
        "Duration",
        "Target",
        "Mastery",
        # Each row's Cast (CharacterSheet._row_casts); empty for a seat
        # that may not act for the magus.
        "",
    ]
    model = QStandardItemModel(0, len(columns))
    model.setHorizontalHeaderLabels(columns)
    for row in rows:
        name = table_item(row.name, font=serif(LABEL))
        name.setData(row.index, Qt.ItemDataRole.UserRole)
        if row.form:
            name.setIcon(
                QIcon(
                    pictures.pixmap(
                        artwork.art_symbol(row.form), p["foreground"], 18, 2.0
                    )
                )
            )
        level = table_item()
        level.setData(
            row.level if row.level is not None else -1, Qt.ItemDataRole.DisplayRole
        )
        if row.level is None:
            # A General spell known at no level: set from Edit.
            level.setText(row.level_text)
            level.setForeground(QBrush(QColor(p["dim"])))
            if row.level_text:
                level.setToolTip("A General spell known at no level: Edit sets it")
        mastery = table_item("★" * row.mastery if row.mastery else "")
        mastery.setForeground(QBrush(QColor(p["mark"])))
        mastery.setToolTip(f"Mastery {row.mastery}")
        duration = row.duration + (", Ritual" if row.ritual else "")
        model.appendRow(
            [
                name,
                table_item(row.arts),
                level,
                table_item(row.range),
                table_item(duration),
                table_item(row.target),
                mastery,
                table_item(),
            ]
        )
    return model
