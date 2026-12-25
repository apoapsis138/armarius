"""The sections more than one record's page draws: a table with the core's
Add, Edit and Delete, its Secrets, Connections, traits and Enchanted Devices,
a Virtue or Flaw as a card, and a record's Attitude, Favours and Links."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QPushButton,
    QWidget,
)

from .. import (
    connections,
    entry_reading,
    giving,
    saga_index,
    section_verbs,
    vis,
)
from .. import enchanted_devices as ed
from .. import sheet_text as st
from ..commands import Command, SectionOps
from ..forms import device as device_forms
from ..forms import go_to as go_to_forms
from ..forms import read_in_full as read_forms
from ..forms import reveal as reveal_forms
from ..forms import secrets as secret_forms
from ..forms import world as world_forms
from ..markup import escape
from ..models import (
    CHARGED,
    Saga,
    ScoredTrait,
)
from ..rules import enchantment
from ..sections import (
    SECRETS_SECTION,
)
from ..sheets import character as cs
from ..tables import Table
from .cards import ClickableCard, edit_button
from .editing import (
    Chooser,
    RowVerb,
    Run,
    empty_line,
    follower,
    give_verb,
    opening,
    section,
    verb_buttons,
)
from .figures import (
    fact_grid,
    trait_list,
)
from .sheet_parts import TextBlock
from .style.pieces import (
    scrolling_page,
    serif,
    text,
    tier_badge,
)
from .style.tokens import HEADING, LABEL, VALUE
from .themes import Palette
from .widgets.tables import choose_key, offer_rows, table_view


def secrets_chapter(
    saga: Saga, record: Any, p: Palette, run: Callable[[Command], None]
) -> QWidget:
    """A record's Secrets chapter (forms/secrets.py): the storyguide's list
    of every secret, each revealed or not, with Add, Edit, Delete, Reveal,
    Hide and Split; for anyone else (viewing.py) its Known section, the
    secrets revealed."""
    if not secret_forms.storyguides(record):
        return scrolling_page(
            p, section("Known", p, TextBlock(secret_forms.known_text(record), p))
        )
    table = Table(
        ["Secret", "Revealed"],
        [
            [escape(secret_forms.title_of(s)), secret_forms.state_text(s)]
            for s in record.secrets
        ],
        markup=True,
    )

    def is_revealed(row: int) -> bool:
        return 0 <= row < len(record.secrets) and record.secrets[row].revealed

    verbs: list[RowVerb] = [
        (
            "Reveal",
            "open",
            lambda row: reveal_forms.reveal_secret(saga, record, row),
            lambda row: 0 <= row < len(record.secrets) and not is_revealed(row),
        ),
        (
            "Hide Again",
            "secrets",
            lambda row: reveal_forms.conceal_secret(saga, record, row),
            is_revealed,
        ),
        (
            "Split",
            "edit",
            lambda row: secret_forms.split(record, row),
            lambda row: secret_forms.splits(record, row),
        ),
    ]
    return scrolling_page(
        p,
        table_section(
            f"Secrets ({len(record.secrets)})",
            table,
            section_verbs.ops_of(saga, record)[SECRETS_SECTION],
            p,
            run,
            empty=secret_forms.NONE_YET,
            more=verbs,
        ),
        TextBlock(secret_forms.secrets_text(record), p)
        if record.secrets
        else QWidget(),
    )


def connections_section(
    saga: Saga, record: Any, p: Palette, run: Callable[[Command], None]
) -> QWidget:
    """A character's, covenant's or laboratory's Connections: the records
    that point at it or that it sits in (connections.py), each name a
    link that opens it."""
    found = connections.facts(saga, record)
    return section(
        "Connections",
        p,
        fact_grid(found, p, 2, follow=follower(run))
        if found
        else text("No connections.", p["dim"], serif(VALUE, italic=True)),
    )


def trait_section(
    title: str,
    traits: list[ScoredTrait],
    ops: SectionOps,
    p: Palette,
    run: Callable[[Command], None],
    more: Sequence[QWidget] = (),
) -> QWidget:
    """A Personality Traits or Reputations section, with Add, Edit and
    Delete for the row clicked (`ops`, the section's entry in the core's
    table), and `more`: the page's own buttons placed there (Reward or
    Punish on a grog)."""
    chooser = Chooser()
    # A Reputation marked bad (an Academic one) keeps a positive score.
    rows = [(f"{t.name} (bad)" if t.bad else t.name, t.score) for t in traits]
    return section(
        f"{title} ({len(rows)})",
        p,
        trait_list(rows, p, chooser.choose, [st.trait_xp(t) for t in traits])
        if rows
        else empty_line(ops, p, otherwise="None recorded."),
        buttons=[*verb_buttons(ops, chooser, run, p), *more],
    )


def device_section(
    saga: Saga,
    kind: str,
    holder_id: str,
    ops: SectionOps,
    p: Palette,
    run: Callable[[Command], None],
    inspect: Callable[[str, str, str], None],
) -> QWidget:
    """The Enchanted Devices a character, laboratory or covenant holds:
    each device and its effects, with Add, Edit and Delete for the row
    clicked (`ops`, the sheet's Devices entry in the core's table), and
    Instill an Effect, Use a Charge and Use (an effect) where they can act
    (device_forms)."""
    chooser = Chooser()
    targets = ed.device_targets(saga, kind, holder_id)

    def show(index: int) -> None:
        chooser.choose(index)
        device, effect = targets[index]
        name = enchantment.effect_name(effect) if effect is not None else device.name
        inspect(name, "Enchanted Device", ed.target_info_text(saga, targets[index]))

    more = [
        (
            "Instill",
            "magic",
            lambda row: device_forms.instill(saga, kind, holder_id, row),
            lambda row: device_forms.can_take_effect(targets[row][0]),
        ),
        (
            "Use Charge",
            "enchanted_item",
            lambda row: device_forms.use_charge(saga, kind, holder_id, row),
            lambda row: targets[row][1] is None and targets[row][0].type == CHARGED,
        ),
        (
            "Use",
            "magic",
            lambda row: device_forms.use_effect(saga, kind, holder_id, row),
            lambda row: ed.can_use(*targets[row]),
        ),
    ]
    holder = vis.find_holder(saga, kind, holder_id)
    if holder is not None:
        more.append(
            give_verb(saga, giving.DEVICE, holder, lambda: [t[0] for t in targets])
        )
    devices = len(enchantment.held_by(saga, kind, holder_id))
    table = ed.device_table(saga, kind, holder_id)
    view = table_view(table, p, show)
    offer_rows(
        view,
        saga_index.DEVICES,
        lambda device_id: choose_key(
            view, table, saga_index.device_row(saga, kind, holder_id, device_id)
        ),
    )
    return section(
        f"Enchanted Devices ({devices})",
        p,
        view if targets else empty_line(ops, p, otherwise="None recorded."),
        buttons=verb_buttons(ops, chooser, run, p, more=more),
    )


def read_in_full_button(
    record: object,
    section: str,
    index: int,
    p: Palette,
    run: Callable[[Command], None],
) -> QPushButton | None:
    """Read in full, under a long entry's summary in the inspector: the
    row at `index` of `section` (a Virtue or Flaw, an Ability, a Boon or
    Hook), by the More registry's read_in_full rule; None for an entry
    short enough to show whole."""
    if not read_forms.offered(record, section, index):
        return None
    return edit_button(
        entry_reading.READ_TITLE,
        p,
        lambda: run(read_forms.read_in_full(record, section, index)),
        "lab_text",
    )


def vf_card(
    card: cs.VirtueFlawCard, colour: str, p: Palette, on_click: Callable[[], None]
) -> ClickableCard:
    """A Virtue or Flaw as a card edged in `colour`: its name, tier, summary,
    what's wrong with it (✘) and category."""
    frame = ClickableCard(p, edge=colour, pad=10)
    top = QHBoxLayout()
    top.addWidget(text(card.name, p["foreground"], serif(HEADING, bold=True)))
    top.addStretch(1)
    top.addWidget(tier_badge(card.tier, colour, p), 0, Qt.AlignmentFlag.AlignTop)
    frame.column.addLayout(top)
    if card.summary:
        frame.column.addWidget(text(card.summary, p["label"], wrap=True))
    if card.problem:
        problem = text(card.problem, p["text-error"], wrap=True)
        problem.setTextFormat(Qt.TextFormat.PlainText)
        frame.column.addWidget(problem)
    frame.column.addWidget(text(card.category, p["dim"], serif(LABEL, caps=True)))
    frame.clicked = on_click
    return frame


def table_section(
    title: str,
    table: Table,
    ops: SectionOps,
    p: Palette,
    run: Run,
    *,
    empty: str = "None yet.",
    on_choose: Callable[[int], None] | None = None,
    more: Sequence[RowVerb] = (),
    nouns: tuple[str, str, str] = ("Add", "Edit", "Delete"),
    opens: Callable[[int], object | None] | None = None,
) -> QWidget:
    """`table` under `title`, with the core's Add, Edit and Delete (named
    `nouns`, and `more`) acting on the row chosen. Given `opens` (the
    record a row names, None for none), Open follows Delete and a
    double-click on a row opens it too. Empty, it says what adds the first
    (editing.empty_line; `empty` for a section with no words in the
    table)."""
    chooser = Chooser()

    def choose(row: int) -> None:
        chooser.choose(row)
        if on_choose is not None:
            on_choose(row)

    more, on_open = opening(run, opens, more)
    body = (
        table_view(table, p, choose, on_open)
        if table.rows
        else empty_line(ops, p, otherwise=empty)
    )
    return section(
        title,
        p,
        body,
        buttons=verb_buttons(ops, chooser, run, p, nouns=nouns, more=more),
    )


def favours_section(record: Any, ops: SectionOps, p: Palette, run: Run) -> QWidget:
    """A world record's Favours owed, as a table with `ops`' verbs."""
    return table_section(
        f"Favours ({len(record.favours)})",
        world_forms.favour_table(record),
        ops,
        p,
        run,
    )


def relations(
    saga: Saga,
    record: Any,
    p: Palette,
    run: Run,
    *,
    attitude: bool = True,
    links: bool = True,
) -> list[QWidget]:
    """A world record's Attitude toward each player covenant, the favours
    owed and its links (left off when the page draws its own)."""
    ops = section_verbs.ops_of(saga, record)
    parts: list[QWidget] = []
    if attitude:
        parts.append(
            table_section(
                "Attitude",
                world_forms.attitude_table(saga, record),
                ops[world_forms.ATTITUDE_SECTION],
                p,
                run,
            )
        )
    parts.append(favours_section(record, ops[world_forms.FAVOURS_SECTION], p, run))
    if not links:
        return parts
    parts += [
        table_section(
            f"{world_forms.links_title(record)} ({len(record.links)})",
            world_forms.link_table(saga, record),
            ops[world_forms.LINKS_SECTION],
            p,
            run,
            opens=lambda row: go_to_forms.link_record(saga, record, row),
        ),
    ]
    return parts
