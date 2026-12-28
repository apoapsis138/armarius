"""A theme's palette as a Qt style sheet."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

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
    M,
)
from .vellum import translucent


def styled(widget: QWidget, p: Palette, name: str) -> None:
    """Have the app's style sheet draw `widget` by its rules for `name`, in
    the colours of the page it is on: a draft's (`p` is ruled) or the
    theme's own."""
    widget.setObjectName(name)
    widget.setProperty("draft", p.ruled)


def _page_rules(p: Palette, page: str = "") -> str:
    """The rules of what a page is made of (styled), whose colours a draft
    changes. `page`, added to each selector, narrows them to one kind of page."""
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
    QListWidget#rail{page} {{ background: transparent; border: none; }}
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
    QPushButton#fold-grip{page}:hover {{
        background: {translucent(p["accent"], 28)};
    }}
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
    return f"""
    QWidget {{
        background: transparent;
        color: {p["foreground"]};
    }}
    QDialog {{
        background: {p["background"]};
    }}
    QMenu {{
        background: {p["surface"]};
        color: {p["foreground"]};
        border: 1px solid {p["rule-strong"]};
        font-family: "{serif}";
        font-size: {VALUE.size}pt;
        font-style: normal;
        padding: 4px 0;
    }}
    QMenu::item {{
        padding: 4px 22px 4px 14px;
    }}
    QMenu::item:selected {{
        background: {wash_style(p)};
        color: {p["foreground"]};
    }}
    QMenu::separator {{
        height: 1px;
        background: {p["rule-strong"]};
        margin: 4px 8px;
    }}
    QToolTip {{
        background: {p["surface"]};
        color: {p["foreground"]};
        border: 1px solid {p["accent"]};
        border-radius: 0px;
        padding: 3px 7px;
        font-family: "{serif}";
        font-size: {HINT.size}pt;
        font-style: italic;
    }}
    QComboBox QAbstractItemView, QListView#formChoices {{
        background: {p["surface"]};
        border: 1px solid {p["label"]};
        outline: none;
        font-family: "{serif}";
        font-size: {VALUE.size}pt;
        font-style: normal;
        padding: 6px 0;
    }}
    /* A completer sizes its list by the rows alone. */
    QListView#formChoices {{ padding: 0; }}
    QSplitter::handle {{ background: {p["rule-strong"]}; }}
    QCheckBox::indicator {{
        width: 13px;
        height: 13px;
        border: 1px solid {p["label"]};
        border-radius: 2px;
        background: {p["background"]};
    }}
    QCheckBox::indicator:checked {{
        background: {p["primary"]};
        border-color: {p["primary"]};
    }}
    QCheckBox:disabled, QRadioButton:disabled, QLineEdit:disabled,
    QPlainTextEdit:disabled, QAbstractSpinBox:disabled {{
        color: {p["disabled"]};
    }}
    QCheckBox::indicator:disabled {{ border-color: {p["disabled"]}; }}
    QCheckBox::indicator:checked:disabled {{
        background: {p["disabled"]};
        border-color: {p["disabled"]};
    }}
    QTreeWidget, QListWidget {{
        background: {p["surface"]};
        border: 1px solid {p["rule-strong"]};
        outline: none;
    }}
    QTreeWidget::item, QListWidget::item {{ padding: 3px 4px; }}
    QTreeWidget::item:selected, QListWidget::item:selected {{
        background: {wash_style(p)};
        color: {p["foreground"]};
        border-left: 2px solid {p["primary"]};
    }}
    QTabWidget::pane {{
        border: none;
        border-top: 1px solid {p["rule-strong"]};
    }}
    QTabBar::tab {{
        font-family: "{heading}";
        font-size: {HEADING.size}pt;
        background: transparent;
        color: {p["label"]};
        padding: 4px 12px;
        border-bottom: 2px solid transparent;
    }}
    QTabBar::tab:selected {{
        color: {p["heading"]};
        border-bottom: 2px solid {p["heading"]};
    }}
    QTabBar::tab:hover {{ color: {p["foreground"]}; }}
    QLabel#sectionTitle {{
        font-family: "{heading}";
        font-size: {HEADING.size}pt;
        font-weight: 600;
        color: {p[look.heading_ink]};
        border-bottom: 1px solid {p["rule-strong"]};
        padding-bottom: 2px;
    }}
    QLabel#sheetName {{
        font-family: "{title}";
        font-size: {PAGE_TITLE.size}pt;
        color: {p["foreground"]};
    }}
    QFrame#details {{
        background: {p["panel"]};
        border-radius: 4px;
    }}
    QFrame#details QLabel {{ background: transparent; }}
    QPushButton#crumb {{
        font-family: "{serif}";
        font-size: {VALUE.size}pt;
        color: {p["label"]};
        background: transparent;
        border: none;
        padding: 2px 4px;
    }}
    QPushButton#crumb:hover {{ color: {p["heading"]}; }}
    QPushButton#crumb:disabled {{ color: {p["foreground"]}; }}
    QComboBox, QPushButton#formPicker {{
        background: transparent;
        border: none;
        font-family: "{DATA.face}";
        font-size: {DATA.size}pt;
        font-style: normal;
        padding: 3px 30px 7px 6px;
    }}
    QComboBox::drop-down {{ width: 0; border: none; }}
    QComboBox#quiet {{ padding: 1px 30px 6px 4px; }}
    QAbstractSpinBox {{
        background: transparent;
        border: none;
        font-family: "{DATA.face}";
        font-size: {DATA.size}pt;
        font-style: normal;
        padding: 3px 2px 7px 6px;
    }}
    QAbstractSpinBox QLineEdit {{ background: transparent; border: none; padding: 0; }}
    QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
        width: 16px;
        border: none;
    }}
    QAbstractSpinBox::up-arrow, QAbstractSpinBox::down-arrow {{ image: none; }}
    QLineEdit, QPlainTextEdit {{
        background: {p["surface"]};
        border: 1px solid {p["rule"]};
        border-radius: 3px;
        padding: 3px 6px;
        selection-background-color: {p["selection"]};
        selection-color: {p["foreground"]};
    }}
    QLineEdit:focus, QPlainTextEdit:focus {{
        border: 1px solid {p["mark"]};
    }}
    QComboBox#formPick QLineEdit, QComboBox#formPick QLineEdit:focus {{
        background: transparent;
        border: none;
        padding: 0;
    }}
    QPlainTextEdit#chronicle-line {{
        font-family: "{VALUE.face}";
        font-size: {VALUE.size}pt;
    }}
    QPushButton {{
        font-family: "{serif}";
        font-size: {LABEL.size}pt;
        color: {p["label"]};
        background: transparent;
        border: 1px solid transparent;
        border-right-color: {p["button-shadow"]};
        border-bottom-color: {p["button-shadow"]};
        border-radius: 4px;
        padding: 2px 8px;
        outline: none;
    }}
    QPushButton:hover {{
        color: {p["heading"]};
        background: {p["panel"]};
    }}
    QPushButton:disabled {{
        color: {p["disabled"]};
        border-color: transparent;
    }}
    QDialog QPushButton {{ padding: 3px 14px; }}
    QDialog QPushButton:default, QPushButton[main="true"] {{
        color: {p["heading"]};
    }}
    QDialog QPushButton:default:disabled {{ color: {p["disabled"]}; }}
    QPushButton#picker {{
        color: {p["foreground"]};
        background: {p["surface"]};
        border: 1px solid {p["rule"]};
        border-radius: 3px;
    }}
    QPushButton#picker:hover {{ border: 1px solid {p["mark"]}; }}
    QScrollArea {{ border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 14px; }}
    QScrollBar::handle:vertical {{ background: {p["rule"]}; min-height: 36px; }}
    QScrollBar:horizontal {{ background: transparent; height: 14px; }}
    QScrollBar::handle:horizontal {{ background: {p["rule"]}; min-width: 36px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QTableCornerButton::section {{ background: {p["surface"]}; border: none; }}
    /* Only the right: the rest of a row's padding is every list's. */
    QListWidget#chooseList::item {{ padding-right: {M}px; }}
    QPushButton#roster-show {{
        color: {p["foreground"]};
        background: transparent;
        border: none;
        padding: 0;
        text-decoration: underline;
    }}
    /* The leaf shows through all of it, a button under the pointer too. */
    QFrame#inspector QScrollArea *:!window {{ background: transparent; }}
    {_page_rules(p)}
    {_page_rules(for_mode(p, True), '[draft="true"]')}
    """
