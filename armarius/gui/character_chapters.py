"""The Character sheet's chapters that wait for a later moment: the
Statblock, the powers of Virtues, Research, Inventory with its raw vis,
Planning and the Diary."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget,
)

from .. import books as bk
from .. import (
    giving,
    saga_index,
    seasons,
    seat,
    section_verbs,
    vis,
)
from .. import laboratories as labs
from .. import page_lists as pls
from .. import saga_overview as ov
from ..commands import SectionOps
from ..forms import character as cf
from ..forms import player_handouts
from ..forms import power as power_forms
from ..forms import season as season_forms
from ..rules import activities as season_rules
from ..rules import bjornaer as bj
from ..rules import library
from ..sections import (
    CHAR_AHEAD_SECTION,
    POWERS_SECTION,
)
from ..sheets import character as cs
from .cards import edit_button
from .diary_list import diary_list
from .editing import (
    Chooser,
    empty_line,
    give_verb,
    listed_ops,
    section,
    verb_buttons,
)
from .markup_html import to_html
from .medallions import Medallion
from .record_sections import device_section
from .research import research_chapter
from .sheet_parts import TextBlock, subheading
from .style.pieces import (
    scrolling_page,
    serif,
    text,
)
from .style.tokens import VALUE
from .timeline import Calendar, legend, season_text
from .widgets.buttons import set_anchor
from .widgets.tables import choose_key, offer_rows, table_view


class LaterChapters:
    """These chapters, mixed into the page (CharacterSheet), whose saga,
    character, palette and inspector they draw with."""

    def _statblock(self) -> QWidget:
        """A Line or Sketch character as the books print an NPC; each part
        is edited where it lives, in the header or its own chapter."""
        p = self.p
        parts: list[QWidget] = []
        for heading, words in cs.statblock(self.saga, self.character):
            parts += [subheading(heading, p), TextBlock(words, p)]
        return scrolling_page(
            p,
            section(
                "Statblock",
                p,
                *parts,
                edits={
                    "Edit": lambda: self.run(
                        cf.character_info_form(self.saga, self.character)
                    )
                },
            ),
        )

    def _powers(self) -> QWidget:
        """The powers the character's Virtues grant, with their Initiative,
        Fatigue and Penetration, and what each Virtue has left."""
        p, c = self.p, self.character
        chooser = Chooser()
        rows = power_forms.table(c)
        chooser.listeners.append(
            lambda index: (
                self.inspect(
                    c.powers[index].name or "A power",
                    c.powers[index].virtue,
                    power_forms.info(c, index, self.saga),
                )
                if index is not None and index < len(c.powers)
                else None
            )
        )
        ops = self._table()[POWERS_SECTION]
        return section(
            power_forms.title(c),
            p,
            table_view(rows, p, chooser.choose) if rows.rows else empty_line(ops, p),
            TextBlock("\n".join(power_forms.budget_lines(c, self.saga)), p),
            buttons=verb_buttons(ops, chooser, self.run, p),
        )

    def _research(self) -> QWidget:
        return research_chapter(
            self.saga,
            self.character,
            self.p,
            self.run,
            lambda title, subtitle, markup: self.inspect(title, subtitle, markup),
        )

    def _inventory(self) -> QWidget:
        p, saga, c = self.p, self.saga, self.character
        parts: list[QWidget] = [self._raw_vis()]
        natural = cs.natural_weapons_table(c, self.saga)
        if natural is not None:
            parts.append(
                section(
                    f"Natural Weapons · {bj.form_name(c)} shape",
                    p,
                    table_view(natural, p, lambda _row: None),
                )
            )
        gear = Chooser()

        def show_item(index: int) -> None:
            gear.choose(index)
            self.inspect(
                c.inventory[index].name, "", cs.inventory_item_text(c, index, self.saga)
            )

        tables: list[QWidget] = []
        for title, table in cs.inventory_tables(c):
            tables.append(text(title, p["label"], serif(VALUE, italic=True)))
            tables.append(table_view(table, p, show_item))
        parts.append(
            section(
                cs.gear_title(c),
                p,
                *(
                    tables
                    or [
                        empty_line(
                            self._table()[section_verbs.INVENTORY_SECTION],
                            p,
                            otherwise="None recorded.",
                        )
                    ]
                ),
                buttons=[
                    *verb_buttons(
                        self._table()[section_verbs.INVENTORY_SECTION],
                        gear,
                        self.run,
                        p,
                        more=[give_verb(saga, giving.GEAR, c, lambda: c.inventory)],
                    ),
                    *(self.placer.buttons("Personal Gear") if self.placer else []),
                ],
            )
        )
        parts.append(
            device_section(
                saga,
                "character",
                c.id,
                self._table()["section-char-devices"],
                p,
                self.run,
                self.inspect,
            )
        )
        books = library.books_owned_by(saga, "character", c.id)
        chosen_book = Chooser()

        def show_book(index: int) -> None:
            chosen_book.choose(index)
            self.inspect(books[index].name, "", bk.detail_text(saga, books[index]))

        book_table = bk.book_table(saga, books)
        book_view = offer_rows(
            table_view(book_table, p, show_book),
            saga_index.BOOKS,
            lambda book_id: choose_key(
                book_view,
                book_table,
                next((n for n, b in enumerate(books) if b.id == book_id), None),
            ),
        )
        parts.append(
            section(
                f"Books ({len(books)})",
                p,
                book_view if books else TextBlock("[dim]None recorded.[/]", p),
                buttons=verb_buttons(
                    SectionOps(rows=lambda: [b.name for b in books]),
                    chosen_book,
                    self.run,
                    p,
                    more=[give_verb(saga, giving.BOOK, c, lambda: books)],
                ),
            )
        )
        return scrolling_page(p, *parts)

    def _raw_vis(self) -> QWidget:
        """The character's raw vis, by Art, with Add, Edit and Delete, and
        Give while there is someone to give it to."""
        c, p = self.character, self.p
        chooser = Chooser()
        # The Hermetic and Inventory chapters' lists share one set of verbs.
        ops = self._table()[section_verbs.RAW_VIS_SECTIONS[0]]
        return section(
            "Raw Vis",
            p,
            table_view(cs.raw_vis_table(c.raw_vis), p, chooser.choose)
            if c.raw_vis
            else empty_line(ops, p, otherwise="None recorded."),
            buttons=verb_buttons(
                ops,
                chooser,
                self.run,
                p,
                more=[give_verb(self.saga, giving.VIS, c, lambda: vis.held(c))],
            ),
        )

    def _planning(self) -> QWidget:
        """This Season: the plan and what it will give, with Plan, Edit
        and Clear (a grog's Yearly Update instead), then A Season's Work
        and the Seasons Ahead."""
        saga, p, c = self.saga, self.p, self.character
        table = self._table()
        buttons = verb_buttons(
            table[section_verbs.SEASON_SECTION],
            Chooser(),
            self.run,
            p,
            nouns=season_forms.season_nouns(c),
            part=seat.PLANS_PART,
        )
        # Plan Copying and Clear Copying.
        buttons += self.placer.buttons("This Season") if self.placer else []
        this_season = section(
            f"This Season ({saga.current_season} {saga.current_year})",
            p,
            TextBlock(seasons.plan_text(saga, c, "Click Plan to plan the season."), p),
            buttons=buttons,
            emblem=Medallion(
                saga, saga.current_season, saga.current_year, p, radius=20, now=True
            ),
            part=seat.PLANS_PART,
        )
        work = self._season_work()
        if not season_rules.is_planned(c):
            return scrolling_page(p, this_season, *work)
        chooser = Chooser()
        info = TextBlock(seasons.ahead_info(saga, c, None, "Click Edit"), p)

        def show(index: int) -> None:
            chooser.choose(index)
            info.setText(to_html(seasons.ahead_info(saga, c, index, "Click Edit"), p))

        ahead = section(
            seasons.ahead_title(saga),
            p,
            table_view(seasons.ahead_table(saga, c), p, show),
            info,
            buttons=verb_buttons(
                table[CHAR_AHEAD_SECTION],
                chooser,
                self.run,
                p,
                nouns=season_forms.PLAN_NOUNS,
            ),
        )
        return scrolling_page(p, this_season, *work, ahead)

    def _diary(self) -> QWidget:
        """The character's seasons as a calendar, a row per year, over the
        Diary's entries."""
        saga, c, p, diary = self.saga, self.character, self.p, self.character.diary
        self.calendar = Calendar(
            ov.calendar(saga, c),
            p,
            lambda who, when, season: self.inspect(who, when, season_text(season)),
            who=c.name,
            saga=saga,
        )
        # The row clicked among those listed.
        entries = Chooser()
        # The entries the bar lets through, by their place in the Diary.
        shown: list[int] = []

        def show_entry(row: int) -> None:
            entries.choose(row)
            self.inspect("Diary", "", labs.diary_info_text(diary, shown[row]))

        def draw(listed_now: list[int]) -> QWidget:
            if entries.index is not None and shown[entries.index] not in listed_now:
                # The entry inspected is filtered out: let go of it.
                self.inspect("Diary", "", labs.diary_info_text(diary, None))
            shown[:] = listed_now
            entries.choose(None)
            return table_view(
                labs.diary_table([diary[index] for index in shown]), p, show_entry
            )

        bar, box = diary_list(
            pls.CHARACTER_DIARY,
            pls.diary_entries(diary),
            p,
            draw,
            lambda: empty_line(
                self._table()[section_verbs.DIARY_SECTION],
                p,
                otherwise="None recorded.",
            ),
        )
        self.diary_bar = bar

        # A player's Handouts, from any character they play (VTT preview).
        handouts = (
            [
                section(
                    "Handouts",
                    p,
                    TextBlock(
                        "[dim]Yours, those Shared with you, and what has been "
                        "Shown to you.[/]",
                        p,
                    ),
                    buttons=[
                        set_anchor(
                            edit_button(
                                "Open Handouts",
                                p,
                                lambda: self.run(player_handouts.mine(saga, c)),
                            ),
                            player_handouts.MINE,
                        )
                    ],
                )
            ]
            if player_handouts.offered_on(saga, c)
            else []
        )
        return scrolling_page(
            p,
            *handouts,
            section("Seasons", p, legend(p), self.calendar),
            section(
                f"Diary ({len(diary)})",
                p,
                bar,
                box,
                buttons=verb_buttons(
                    listed_ops(
                        self._table()[section_verbs.DIARY_SECTION], lambda: shown
                    ),
                    entries,
                    self.run,
                    p,
                ),
            ),
        )
