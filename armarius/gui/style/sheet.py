"""A theme's palette as a Qt style sheet."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from ...style import palettes as pal
from ...style.fonts import SYMBOL
from ...style.palettes import Palette, for_mode, wash_style
from . import liveries
from .tokens import (
    DATA,
    HEADING,
    HINT,
    LABEL,
    PAGE_TITLE,
    RAIL_ROW,
    SHORT_RAIL_ROW,
    VALUE,
    XS,
    L,
    M,
    S,
)
from .vellum import translucent

#: Palette tokens that can colour a Card's left edge, a SettingValue's ink, or
#: a non-default filter chip.
CARD_EDGE_TOKENS: tuple[str, ...] = (
    "text-success",
    "text-error",
    "text-warning",
    "text-accent",
    "dim",
    "mark",
    "heading",
    "accent",
    "primary",
    "label",
    "cord-golden",
    "cord-silver",
    "cord-bronze",
)


def card_edge_token(colour: str, p: Palette) -> str | None:
    """The palette token name for `colour`, if it matches one of CARD_EDGE_TOKENS."""
    if colour in CARD_EDGE_TOKENS:
        return colour
    target = colour.lower()
    for token in CARD_EDGE_TOKENS:
        if p[token].lower() == target:
            return token
    return None


def repolish(widget: QWidget) -> None:
    """Re-apply style sheet rules to `widget` after changing a dynamic property."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


def styled(widget: QWidget, p: Palette, name: str) -> None:
    """Have the app's style sheet draw `widget` by its rules for `name`, in
    the colours of the page it is on: a draft's (`p` is ruled) or the
    theme's own."""
    widget.setObjectName(name)
    widget.setProperty("draft", p.ruled)


def _card_rules(p: Palette, page: str) -> str:
    edges = "\n".join(
        f"""    QFrame#card[edge="{token}"]{page},
    QFrame#card[clickable="true"][faded="false"][edge="{token}"]{page}:hover {{
        border-left: 4px solid {p[token]};
    }}"""
        for token in CARD_EDGE_TOKENS
    )
    return f"""
    QFrame#card{page} {{
        background: {translucent(p["surface"], pal.CARD_OPACITY)};
        border: 1px solid {translucent(p["rule"], 150)};
        border-radius: 6px;
    }}
    QFrame#card{page} QWidget {{ background: transparent; }}
    QFrame#card[clickable="true"][faded="false"]{page}:hover {{
        border: 1px solid {p["mark"]};
    }}
    QFrame#card[faded="true"]{page} {{
        background: transparent;
        border: 1px dashed {p["rule-strong"]};
    }}
    QFrame#card[faded="true"][edged="true"]{page} {{
        border-left: 4px dashed {p["rule-strong"]};
    }}
{edges}
    """


def _page_rules(p: Palette, page: str = "") -> str:
    """The rules of what a page is made of (styled), whose colours a draft
    changes. `page`, added to each selector, narrows them to one kind of page."""
    heading_ink = p[liveries.look(p).heading_ink]
    chip_tones = "\n".join(
        f"""    QPushButton[chip="true"][chosen="false"][tone="{token}"]{page},
    QPushButton[chip="true"][chosen="false"][tone="{token}"]{page}:hover,
    QPushButton[chip="true"][chosen="false"][tone="{token}"]{page}:default {{
        color: {p[token]}; border-color: {p[token]};
    }}"""
        for token in CARD_EDGE_TOKENS
        if token != "label"
    )
    setting_tones = "\n".join(
        f"""    QPushButton#picker[setting="true"][tone="{token}"]{page},
    QPushButton#picker[setting="true"][tone="{token}"]{page}:hover {{
        color: {p[token]};
    }}"""
        for token in CARD_EDGE_TOKENS
    )
    return f"""
    /* Named twice, as the Inspector's words are drawn clear below. */
    QFrame#rowRule{page}, QFrame#inspector QFrame#rowRule{page} {{
        background: {p["rule"]};
    }}
    QLabel#fieldLabel{page} {{ color: {p["label"]}; }}
    QFrame#newCard{page} {{
        border: 1.5px dashed {p["accent"]};
        border-radius: 6px;
    }}
    QFrame#newCard{page}:hover {{ background: {translucent(p["surface"], 160)}; }}
    QListWidget#rail{page}, QListWidget#untilRows{page} {{
        background: transparent; border: none;
    }}
    QListWidget#rail{page}::item {{
        padding: {RAIL_ROW}px 6px;
        color: {p["label"]};
        border: none;
    }}
    QListWidget#rail[short="true"]{page}::item {{ padding: {SHORT_RAIL_ROW}px 6px; }}
    QListWidget#rail{page}::item:selected {{
        background: transparent;
        color: {p["heading"]};
        border-left: 3px solid {p["heading"]};
    }}
    QListWidget#rail{page}::item:disabled {{
        color: {p["disabled"]};
        border-left-color: {p["disabled"]};
    }}
    QFrame#sheetRow{page} {{
        background: transparent;
        border: none;
        border-left: 3px solid transparent;
        padding-left: 6px;
    }}
    QFrame#sheetRow{page}:hover {{
        background: {translucent(p["accent"], 28)};
    }}
    QFrame#sheetRow[chosen="true"]{page} {{
        background: {wash_style(p)};
        border-left: 3px solid {p["accent"]};
    }}
    QPushButton#fold-grip{page} {{
        background: transparent;
        border: none;
        padding: 0;
    }}
    QPushButton#fold-heading{page} {{
        background: transparent; color: {heading_ink}; border: none; padding: 0; text-align: left;
        font-size: {HEADING.size}pt;
    }}
    QPushButton#fold-line{page} {{
        background: transparent; color: {p["text-accent"]}; border: none; padding: 0; text-align: left;
    }}
    QPushButton#fold-grip{page}:hover {{
        background: {translucent(p["accent"], 28)};
    }}
    QTextBrowser#helpPage{page} {{
        background: {p["surface"]}; color: {p["foreground"]}; border: none; padding: 8px 14px;
    }}
    QLabel#noteStrip{page} {{
        background: {p["panel"]}; color: {p["foreground"]}; border: 1px solid {p["rule"]}; padding: 6px 16px;
    }}
    QTableView[ledger="true"]{page}, QTreeView[ledger="true"]{page}, QListView[ledger="true"]{page} {{
        background: transparent; border: none; outline: 0;
        selection-background-color: transparent; selection-color: {p["foreground"]};
    }}
    QTableView[ledger="true"]{page} QHeaderView, QTreeView[ledger="true"]{page} QHeaderView {{
        background: transparent; border: none;
    }}
    QTableView[ledger="true"]{page} QHeaderView::section, QTreeView[ledger="true"]{page} QHeaderView::section {{
        background: transparent; color: {p["label"]}; border: none; padding: 4px 6px;
    }}
    QTableView[ledger="true"]{page} QHeaderView::section:horizontal, QTreeView[ledger="true"]{page} QHeaderView::section:horizontal {{
        border-bottom: 3px double {p["accent"]};
    }}
    QTableView[ledger="true"]{page} QHeaderView::section:vertical, QTreeView[ledger="true"]{page} QHeaderView::section:vertical {{
        font-weight: 600;
    }}
    QTableView[ledger="true"]{page} QTableCornerButton::section {{ background: transparent; border: none; }}
    QTableView[calendar="true"]{page} {{
        background: {p["surface"]}; border: 1px solid {p["rule-strong"]}; outline: 0;
    }}
    QTableView[calendar="true"]{page} QHeaderView, QTableView[calendar="true"]{page} QTableCornerButton::section {{
        background: transparent; border: none;
    }}
    QTableView[calendar="true"]{page} QHeaderView::section {{
        background: transparent; color: {p["label"]}; border: none; padding: 4px 10px;
        border-bottom: 1px solid {p["rule-strong"]};
    }}
    QPushButton[chip="true"]{page}, QPushButton[chip="true"]{page}:hover, QPushButton[chip="true"]{page}:default {{
        color: {p["label"]}; border: 1px solid {p["label"]}; border-radius: 9px;
        padding: 1px {S + XS // 2}px; background: transparent;
    }}
{chip_tones}
    QPushButton[chip="true"][chosen="true"]{page}, QPushButton[chip="true"][chosen="true"]{page}:hover, QPushButton[chip="true"][chosen="true"]{page}:default {{
        color: {p["background"]}; border: 1px solid {heading_ink}; background: {heading_ink};
    }}
    *[step]{page} {{
        color: {p["label"]}; background: {p["panel"]}; border: none; border-radius: 4px;
        padding: 3px {S}px; font-family: "{DATA.face}"; font-size: {DATA.size}pt;
    }}
    QPushButton[step]{page}:hover {{ color: {p["heading"]}; }}
    *[step="lit"]{page} {{
        color: {pal.words_on(p["mark"], p)}; background: {p["mark"]}; font-weight: 600;
    }}
{setting_tones}
    {_card_rules(p, page)}
    """


def _control_colours(p: Palette, *, draft: bool = False) -> str:
    """Control colour rules for Play (`draft=False`) or scoped under drafting
    windows (`draft=True`), defined once so both modes stay in lockstep."""
    hosts = ('QMainWindow[draft="true"] ', 'QDialog[draft="true"] ') if draft else ("",)
    dialog = 'QDialog[draft="true"]' if draft else "QDialog"

    def scoped(*selectors: str) -> str:
        return ", ".join(f"{host}{sel}" for host in hosts for sel in selectors)

    return f"""
    {dialog} {{ background: {p["background"]}; }}
    {scoped("QMenu")} {{ background: {p["surface"]}; color: {p["foreground"]}; border: 1px solid {p["rule-strong"]}; }}
    {scoped("QToolTip")} {{ background: {p["surface"]}; color: {p["foreground"]}; border: 1px solid {p["accent"]}; }}
    {scoped("QComboBox QAbstractItemView", "QListView#formChoices")} {{
        background: {p["surface"]}; border: 1px solid {p["label"]};
    }}
    {scoped("QSplitter::handle")} {{ background: {p["rule-strong"]}; }}
    {scoped("QCheckBox::indicator", 'QListWidget[lists="Spells"]::indicator:unchecked', "QTableView::indicator")} {{
        border: 1px solid {p["label"]}; background: {p["background"]};
    }}
    {scoped("QCheckBox::indicator:checked", "QTableView::indicator:checked")} {{
        background: {p["primary"]}; border-color: {p["primary"]};
    }}
    {scoped("QCheckBox:disabled", "QRadioButton:disabled", "QLineEdit:disabled", "QPlainTextEdit:disabled", "QAbstractSpinBox:disabled")} {{ color: {p["disabled"]}; }}
    {scoped("QCheckBox::indicator:disabled")} {{ border-color: {p["disabled"]}; }}
    {scoped("QCheckBox::indicator:checked:disabled")} {{
        background: {p["disabled"]}; border-color: {p["disabled"]};
    }}
    {scoped("QTreeWidget", "QListWidget")} {{
        background: {p["surface"]}; border: 1px solid {p["rule-strong"]};
    }}
    {scoped("QTabWidget::pane")} {{ border-top: 1px solid {p["rule-strong"]}; }}
    {scoped("QTabBar::tab")} {{ color: {p["label"]}; }}
    {scoped("QTabBar::tab:selected")} {{ color: {p["heading"]}; }}
    {scoped("QTabBar::tab:hover")} {{ color: {p["foreground"]}; }}
    {scoped("QLabel#sectionTitle")} {{ border-bottom: 1px solid {p["rule-strong"]}; }}
    {scoped("QFrame#details")} {{ background: {p["panel"]}; }}
    {scoped("QPushButton#crumb")} {{ color: {p["label"]}; }}
    {scoped("QPushButton#crumb:hover")} {{ color: {p["heading"]}; }}
    {scoped("QPushButton#crumb:disabled")} {{ color: {p["foreground"]}; }}
    {scoped("QLineEdit", "QPlainTextEdit")} {{
        background: {p["surface"]}; border: 1px solid {p["rule"]};
        selection-background-color: {p["selection"]}; selection-color: {p["foreground"]};
    }}
    {scoped("QLineEdit:focus", "QPlainTextEdit:focus")} {{ border: 1px solid {p["mark"]}; }}
    {scoped("QPushButton")} {{
        color: {p["label"]}; border-right-color: {p["button-shadow"]};
        border-bottom-color: {p["button-shadow"]};
    }}
    {scoped("QPushButton:hover")} {{ color: {p["heading"]}; background: {p["panel"]}; }}
    {scoped("QPushButton:disabled")} {{ color: {p["disabled"]}; border-color: transparent; }}
    {scoped('QPushButton[danger="true"]')} {{ color: {p["text-error"]}; border-color: {p["text-error"]}; }}
    {scoped('QPushButton[main="true"]')}, {dialog} QPushButton:default {{ color: {p["heading"]}; }}
    {dialog} QPushButton:default:disabled {{ color: {p["disabled"]}; }}
    {scoped("QPushButton#picker")} {{
        background: {p["surface"]}; color: {p["foreground"]}; border: 1px solid {p["rule"]};
    }}
    {scoped("QPushButton#picker:hover")} {{ border: 1px solid {p["mark"]}; }}
    {scoped("QScrollBar::handle:vertical", "QScrollBar::handle:horizontal")} {{ background: {p["rule"]}; }}
    {scoped("QTableCornerButton::section")} {{ background: {p["surface"]}; }}
    """


def style_sheet(p: Palette, serif: str) -> str:
    """The whole window's Qt style sheet in palette `p`; `serif` is the
    serif family (EB Garamond) of tabs, menus and fields, and the theme's
    own heading type (a House family's) sets section titles and the tabs,
    its title type a sheet's name. The data font is the application's, set
    here only on spin boxes and drop-downs, whose typed text is data: a
    style sheet's font on every widget would override each one's own (the
    fixed-pitch lists, the Arts' italic serif names)."""
    look = liveries.look(p)
    heading, title = look.heading_family, look.title_family
    draft = for_mode(p, True)
    return f"""
    QWidget {{ background: transparent; }}
    QMenu {{
        font-family: "{serif}"; font-size: {VALUE.size}pt; font-style: normal; padding: 4px 0;
    }}
    QMenu::item {{ padding: 4px 22px 4px 14px; }}
    QMenu::item:selected {{ background: {wash_style(p)}; color: {p["foreground"]}; }}
    QMenu::separator {{ height: 1px; background: {p["rule-strong"]}; margin: 4px 8px; }}
    QToolTip {{
        border-radius: 0px; padding: 3px 7px;
        font-family: "{serif}"; font-size: {HINT.size}pt; font-style: italic;
    }}
    QComboBox QAbstractItemView, QListView#formChoices {{
        outline: none; font-family: "{serif}"; font-size: {VALUE.size}pt; font-style: normal; padding: 6px 0;
    }}
    /* A completer sizes its list by the rows alone. */
    QListView#formChoices {{ padding: 0; }}
    QCheckBox::indicator {{ width: 13px; height: 13px; border-radius: 2px; }}
    QTreeWidget, QListWidget {{ outline: none; }}
    QTreeWidget::item, QListWidget::item {{ padding: 3px 4px; }}
    QTreeWidget::item:selected, QListWidget::item:selected {{
        background: {wash_style(p)}; color: {p["foreground"]}; border-left: 2px solid {p["primary"]};
    }}
    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{
        font-family: "{heading}"; font-size: {HEADING.size}pt; background: transparent;
        padding: 4px 12px; border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:selected {{ border-bottom: 2px solid {p["heading"]}; }}
    QLabel#sectionTitle {{
        font-family: "{heading}"; font-size: {HEADING.size}pt; font-weight: 600;
        color: {p[look.heading_ink]}; padding-bottom: 2px;
    }}
    QLabel#sheetName {{ font-family: "{title}"; font-size: {PAGE_TITLE.size}pt; color: {p["foreground"]}; }}
    QLabel#sheetName[compact="true"] {{ font-size: {HEADING.size}pt; }}
    QFrame#details {{ border-radius: 4px; }}
    QFrame#details QLabel {{ background: transparent; }}
    QPushButton#crumb {{
        font-family: "{serif}"; font-size: {VALUE.size}pt; background: transparent; border: none; padding: 2px 4px;
    }}
    QPushButton#fleuron, QPushButton#turner {{
        background: transparent; border: none; padding: 0;
    }}
    QComboBox, QPushButton#formPicker {{
        background: transparent; border: none;
        font-family: "{DATA.face}"; font-size: {DATA.size}pt; font-style: normal;
        padding: 3px 30px 7px 6px;
    }}
    QComboBox::drop-down {{ width: 0; border: none; }}
    QComboBox#quiet {{ padding: 1px 30px 6px 4px; }}
    QAbstractSpinBox {{
        background: transparent; border: none;
        font-family: "{DATA.face}"; font-size: {DATA.size}pt; font-style: normal;
        padding: 3px 2px 7px 6px;
    }}
    QAbstractSpinBox QLineEdit {{ background: transparent; border: none; padding: 0; }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 16px; border: none; }}
    QAbstractSpinBox::up-arrow, QAbstractSpinBox::down-arrow {{ image: none; }}
    QLineEdit, QPlainTextEdit {{ border-radius: 3px; padding: 3px 6px; }}
    QPlainTextEdit#chronicle-line {{ font-family: "{VALUE.face}"; font-size: {VALUE.size}pt; }}
    QPushButton {{
        font-family: "{serif}"; font-size: {LABEL.size}pt; background: transparent;
        border: 1px solid transparent; border-radius: 4px; padding: 2px 8px; outline: none;
    }}
    QDialog QPushButton {{ padding: 3px 14px; }}
    QPushButton#marked {{ font-family: "{serif}", "{SYMBOL}"; }}
    QPushButton#picker {{ border-radius: 3px; }}
    QPushButton#picker[setting="true"] {{ text-align: left; padding: 3px {L + XS}px 3px {S}px; }}
    QScrollArea {{ border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 14px; }}
    QScrollBar::handle:vertical {{ min-height: 36px; }}
    QScrollBar:horizontal {{ background: transparent; height: 14px; }}
    QScrollBar::handle:horizontal {{ min-width: 36px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QTableCornerButton::section {{ border: none; }}
    /* Only the right: the rest of a row's padding is every list's. */
    QListWidget#chooseList::item {{ padding-right: {M}px; }}
    QPushButton#roster-show {{
        color: {p["foreground"]}; background: transparent; border: none; padding: 0; text-decoration: underline;
    }}
    /* The leaf shows through all of it, a button under the pointer too. */
    QFrame#inspector QScrollArea *:!window {{ background: transparent; }}
    {_control_colours(p)}
    {_control_colours(draft, draft=True) if not p.ruled else ""}
    QComboBox#formPick QLineEdit, QComboBox#formPick QLineEdit:focus {{
        background: transparent; border: none; padding: 0;
    }}
    {_page_rules(p)}
    {_page_rules(draft, '[draft="true"]')}
    """
