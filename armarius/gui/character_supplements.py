"""The Character sheet's chapters and sections that only a supplement
brings: covers, Agents, Deeds and a season's work from them, and
Religion."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QWidget,
)

from .. import (
    deeds,
)
from ..forms import agents as agent_forms
from ..forms import church as church_forms
from ..forms import covers as cover_forms
from ..forms import religion as religion_forms
from ..markup import escape
from ..models import (
    Agent,
)
from ..references import Fact
from ..rules import agents as agent_rules
from ..rules import faiths
from ..sections import (
    AGENTS_SECTION,
    CANON_SECTION,
    COVERS_SECTION,
    ORDINATIONS_SECTION,
    PETITIONS_SECTION,
)
from .church import ledger as church_ledger
from .editing import (
    Chooser,
    RowVerb,
    empty_line,
    section,
    verb_buttons,
)
from .figures import fact_grid
from .markup_html import plain
from .pages import action_rows
from .sections import prose
from .sheet_parts import TextBlock
from .style.pieces import (
    scrolling_page,
    serif,
)
from .style.tokens import VALUE
from .widgets.tables import table_view


class SupplementChapters:
    """These chapters, mixed into the page (CharacterSheet), whose saga,
    character, palette and inspector they draw with."""

    def _covers(self) -> QWidget:
        """The character's deep covers and personae (HoH:S pp. 87-89)."""
        p, c = self.p, self.character
        chooser = Chooser()
        rows = cover_forms.table(c)
        chooser.listeners.append(
            lambda index: (
                self.inspect(
                    c.covers[index].name or "A cover",
                    c.covers[index].kind,
                    cover_forms.info(c, index),
                )
                if index is not None and index < len(c.covers)
                else None
            )
        )
        line = cover_forms.personae_line(c, saga=self.saga)
        widget = section(
            cover_forms.title(c),
            p,
            table_view(rows, p, chooser.choose)
            if rows.rows
            else TextBlock(cover_forms.EMPTY, p),
            *([TextBlock(line, p)] if line else []),
            buttons=[
                *verb_buttons(self._table()[COVERS_SECTION], chooser, self.run, p),
                *self._placed("Covers"),
            ],
        )
        widget.setObjectName(COVERS_SECTION)
        return widget

    def _agents(self) -> QWidget:
        """The people he controls through personal bonds: the limit and
        the Agency experience, the ledger, Add, Edit and Delete, and
        Impress, Spend Agency Experience, Set a Task and Resolve the Task
        on the chosen agent, who shows in full in the inspector."""
        saga, p, c = self.saga, self.p, self.character
        chooser = Chooser()

        def show(index: int) -> None:
            chooser.choose(index)
            name, subtitle = agent_forms.inspector_title(c, index)
            self.inspect(name, subtitle, agent_forms.info(c, index))

        def offered(test: Callable[[Agent], bool]) -> Callable[[int], bool]:
            return lambda row: row < len(c.agents) and test(c.agents[row])

        more: list[RowVerb] = [
            (
                "Impress",
                "character",
                lambda row: agent_forms.impress(saga, c, row),
                offered(agent_rules.can_impress),
            ),
            (
                "Spend Agency Experience",
                "season",
                lambda row: agent_forms.spend(c, row),
                offered(lambda found: agent_rules.can_spend(c, found)),
            ),
            (
                "Set a Task",
                "faction",
                lambda row: agent_forms.set_task(saga, c, row),
                offered(agent_rules.may_be_asked),
            ),
            (
                "Resolve the Task",
                "in_play",
                lambda row: agent_forms.resolve(saga, c, row),
                offered(agent_rules.recruited),
            ),
        ]
        return scrolling_page(
            p,
            section(
                agent_forms.title(c),
                p,
                TextBlock(agent_forms.header(c, saga=saga), p),
                table_view(agent_forms.table(c), p, show)
                if c.agents
                else empty_line(self._table()[AGENTS_SECTION], p),
                TextBlock(f"[dim]{escape(agent_forms.NOT_AGENTS)}[/]", p),
                buttons=verb_buttons(
                    self._table()[AGENTS_SECTION], chooser, self.run, p, more=more
                ),
            ),
        )

    def _season_work(self) -> list[QWidget]:
        """A Season's Work: the supplements' season-long actions, each
        button beside a line on what it does (none: no section)."""
        placed = self.placer.placed_buttons(deeds.SEASON_WORK) if self.placer else []
        rows = [(button, deeds.SEASON_NOTES[item.action]) for item, button in placed]
        return (
            [section(deeds.SEASON_WORK, self.p, action_rows(rows, self.p))]
            if rows
            else []
        )

    def _deeds(self) -> QWidget:
        """The actions the supplements bring for play, a section for each
        interest (deeds.INTERESTS), each button beside a line on what it
        does; while he is In Creation, only a line saying they wait."""
        p, c = self.p, self.character
        if c.in_creation:
            return scrolling_page(
                p,
                TextBlock(
                    f"[dim]{c.name}'s deeds open once the character is In Play.[/]",
                    p,
                ),
            )
        sections = []
        for interest in deeds.INTERESTS:
            placed = self.placer.placed_buttons(interest) if self.placer else []
            rows = [(button, deeds.NOTES[item.action]) for item, button in placed]
            if rows:
                sections.append(section(interest, p, action_rows(rows, p)))
        if not sections:
            return scrolling_page(
                p,
                TextBlock(
                    "[dim]Nothing here yet: deeds from the saga's books show here when "
                    "they fit this character.[/]",
                    p,
                ),
            )
        return scrolling_page(p, *sections)

    def _religion(self) -> QWidget:
        """His Faith (Edit Religion, and the actions his faith offers him),
        then, for a Christian with The Church in play, the Church's
        sections: Holy Orders (Edit Holy Orders, Perform an Exorcism) and
        the Ordinations for one who may hold orders, the Petitions and the
        Canon Court for all, as ledger entries, each with Add, Edit and
        Delete; the chosen one shows in the inspector."""
        saga, p, c = self.saga, self.p, self.character
        faith = section(
            "Faith",
            p,
            fact_grid(
                [Fact(k, plain(v)) for k, v in religion_forms.faith_facts(c)], p, 3
            ),
            prose(religion_forms.faith_note(c), p, initial=False),
            edits={
                "Edit Religion": lambda: self.run(religion_forms.religion_form(saga, c))
            },
            buttons=self._placed("Faith"),
        )
        parts: list[QWidget] = [faith]
        if not religion_forms.church_shown(saga, c):
            return scrolling_page(p, *parts)
        ops = self._table()
        career = c.church
        lists = [
            (
                church_forms.petitions_title(career),
                PETITIONS_SECTION,
                church_forms.petition_entries(c),
                "[dim]None yet: Add petitions the Church.[/]",
            ),
            (
                church_forms.canon_title(career),
                CANON_SECTION,
                church_forms.case_entries(c),
                "[dim]None yet: Add records a case.[/]",
            ),
        ]
        if religion_forms.orders_shown(saga, c):
            words = TextBlock(church_forms.orders_desk_text(saga, c), p)
            words.setFont(serif(VALUE))
            parts.append(
                section(
                    "Holy Orders",
                    p,
                    fact_grid(
                        [Fact(k, plain(v)) for k, v in church_forms.orders_facts(c)],
                        p,
                        3,
                    ),
                    *([prose(career.notes.strip(), p)] if career.notes.strip() else []),
                    words,
                    edits={
                        "Edit Holy Orders": lambda: self.run(
                            church_forms.holy_orders_form(saga, c)
                        ),
                        # Any clergyman's, not a layman's or a monk's.
                        **(
                            {
                                "Perform an Exorcism": lambda: self.run(
                                    church_forms.exorcism_form(saga, c)
                                )
                            }
                            if faiths.may_exorcise(c)
                            else {}
                        ),
                    },
                )
            )
            lists.insert(
                0,
                (
                    church_forms.ordinations_title(career),
                    ORDINATIONS_SECTION,
                    church_forms.ordination_entries(c),
                    church_forms.ordination_rows(c)[0][1],
                ),
            )
        for title, section_id, entries, empty in lists:
            chooser = Chooser()
            parts.append(
                section(
                    title,
                    p,
                    church_ledger(entries, p, chooser, self.inspect, empty)
                    if entries
                    else empty_line(ops[section_id], p, otherwise=plain(empty)),
                    buttons=verb_buttons(ops[section_id], chooser, self.run, p),
                )
            )
        return scrolling_page(p, *parts)
