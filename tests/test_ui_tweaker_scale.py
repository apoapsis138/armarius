"""Setting the app's shared scale while it runs, as against starting it so."""

from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

#: Loads all of the desktop, with the scale changed before it (`early`) or
#: after it, and prints every plain value its modules, classes and functions'
#: defaults hold.
_LOAD = """
import contextlib, importlib, inspect, pkgutil, sys, types
import armarius.gui
from armarius.gui.style import tokens
from tools.ui_tweaker import scale

NEW = {"Page title": 30, "Heading": 16, "Label": 13, "Value": 16, "Data": 9.5,
       "Hint": 10, "XS": 5, "S": 9, "M": 15, "L": 19, "XL": 29,
       "Narrow": 440, "Medium": 560, "Wide": 780}
plain = (int, float, str, tuple)

def load():
    for found in pkgutil.walk_packages(armarius.gui.__path__, "armarius.gui."):
        if not found.name.endswith("__main__"):
            # Some wait for what they draw to be written.
            with contextlib.suppress(ImportError):
                importlib.import_module(found.name)

def held(where, holder, seen):
    for name, value in sorted(vars(holder).items()):
        at = f"{where}.{name}"
        value = getattr(value, "__func__", value)
        value = getattr(value, "fget", value)
        if name.startswith("__"):
            if name not in ("__init__", "__new__"):
                continue
        if isinstance(value, plain):
            if "0x" not in repr(value):
                print(at, repr(value))
        elif isinstance(value, types.FunctionType):
            value = inspect.unwrap(value)
            given = repr((value.__defaults__, value.__kwdefaults__))
            if "0x" not in given:
                print(at, given)
        elif isinstance(value, type) and value.__module__ == where and value not in seen:
            seen.add(value)
            held(at, value, seen)

order = sys.argv[1]
if order == "early":
    scale.put(NEW)
load()
if order == "late":
    scale.put(NEW)
if order == "back":
    scale.put(NEW)
    scale.put({})
for name in sorted(sys.modules):
    if name.startswith("armarius.gui"):
        held(name, sys.modules[name], set())
"""


def _held(order: str) -> list[str]:
    run = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", _LOAD, order],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert run.returncode == 0, run.stderr
    return run.stdout.splitlines()


def test_changing_the_scale_is_as_if_the_app_had_started_with_it() -> None:
    with ThreadPoolExecutor() as pool:
        never, early, late, back = pool.map(_held, ("never", "early", "late", "back"))

    assert late == early
    assert back == never
    changed = set(late) - set(never)
    for copied in (
        "style.pieces.Card.__init__",
        "form_fields.Rows.__init__",
        "points_strip.MeterBar.WORDS",
        "style.pills._PILL_TYPE",
        "style.titles.INITIAL_SCALE",
        "style.pieces.PAGE_MARGIN",
        "style.tokens.SPACING",
        "widgets.rail.RAIL_ROW",
        "form_window.PICKER_WIDTH",
    ):
        assert any(line.startswith(f"armarius.gui.{copied} ") for line in changed)
