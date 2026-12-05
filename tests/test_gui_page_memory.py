"""What the desktop's pages remember for the whole process, by saga and
Tribunal (a wedge chosen in a Hall, a polemic's argument, a cult's choice),
starts afresh in each test: every everything_saga() has the same ids, so
one test's choice would otherwise show in the next one's page."""

from __future__ import annotations

import importlib

import pytest

pytest.importorskip("PySide6")

from support import PAGE_MEMORY

#: Each memory as its module holds it before any test runs.
_ORIGINALS = {
    (name, attr): getattr(importlib.import_module(name), attr)
    for name, kept in PAGE_MEMORY.items()
    for attr in kept
}


def test_each_test_starts_with_nothing_remembered_from_another() -> None:
    for (name, attr), original in _ORIGINALS.items():
        now = getattr(importlib.import_module(name), attr)
        assert not now, (name, attr)
        assert now is not original, (name, attr)


@pytest.mark.parametrize(
    ("name", "attr"),
    [
        ("ars_magica_manager.gui.hall", "CHOSEN"),
        ("ars_magica_manager.gui.polemic", "_CHOICES"),
        ("ars_magica_manager.gui.mystery_cults", "_CHOICES"),
    ],
)
def test_the_memories_keyed_by_saga_are_among_them(name: str, attr: str) -> None:
    assert attr in PAGE_MEMORY[name]
