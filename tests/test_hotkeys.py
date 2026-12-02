"""The page-wide keys (hotkeys.py), and the desktop's Keys help lists
them."""

from __future__ import annotations

from ars_magica_manager import help_text as ht
from ars_magica_manager import hotkeys


def test_the_desktop_keys_help_lists_every_key():
    text = ht.book(ht.GUI).topics["keys-always"].text
    for hotkey in hotkeys.HOTKEYS:
        for key in hotkey.keys:
            assert f"`{key}`" in text, key


def test_the_desktop_keys_help_marks_its_own_keys():
    lines = ht.book(ht.GUI).topics["keys-always"].text.splitlines()
    for hotkey in hotkeys.HOTKEYS:
        if not hotkey.desktop_only:
            continue
        for key in hotkey.keys:
            line = next(line for line in lines if line.startswith(f"- `{key}`"))
            assert "desktop only" in line, key


def test_my_sheet_is_c_on_the_desktop_alone():
    assert hotkeys.keys_for(hotkeys.MY_SHEET) == ("c",)
    mine = next(h for h in hotkeys.HOTKEYS if h.action == hotkeys.MY_SHEET)
    assert mine.desktop_only and hotkeys.is_typed("c")
    assert not any(h.desktop_only for h in hotkeys.HOTKEYS if h is not mine)


def test_typed_keys_are_the_letters_and_signs():
    assert hotkeys.is_typed("?") and hotkeys.is_typed("q")
    assert not hotkeys.is_typed("Esc") and not hotkeys.is_typed("F1")
    assert hotkeys.keys_for(hotkeys.QUIT) == ("q",)
