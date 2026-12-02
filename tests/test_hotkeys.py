"""The page-wide keys (hotkeys.py), and the Keys help lists them."""

from __future__ import annotations

from ars_magica_manager import help_text as ht
from ars_magica_manager import hotkeys


def test_the_keys_help_lists_every_key():
    text = ht.book().topics["keys-always"].text
    for hotkey in hotkeys.HOTKEYS:
        for key in hotkey.keys:
            assert f"`{key}`" in text, key


def test_no_key_is_marked_for_one_front_end():
    """There is one front-end, so the help marks no key as the desktop's
    alone."""
    assert "desktop only" not in ht.book().topics["keys-always"].text


def test_my_sheet_is_c():
    assert hotkeys.keys_for(hotkeys.MY_SHEET) == ("c",)
    assert hotkeys.is_typed("c")


def test_typed_keys_are_the_letters_and_signs():
    assert hotkeys.is_typed("?") and hotkeys.is_typed("q")
    assert not hotkeys.is_typed("Esc") and not hotkeys.is_typed("F1")
    assert hotkeys.keys_for(hotkeys.QUIT) == ("q",)
