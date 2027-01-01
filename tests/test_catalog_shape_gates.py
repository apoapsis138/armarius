"""How long a module of the catalog may be, and how wide a shape written in it."""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Iterable
from dataclasses import fields, is_dataclass, make_dataclass
from pathlib import Path
from typing import Annotated

import pytest
from pydantic import TypeAdapter

from armarius import catalog
from armarius.catalog import Authored, CatalogEntry, Closes, Opens
from armarius.catalog.conditions import BY_NAME
from armarius.catalog.fact_names import facts_by_name

MOST_LINES = 700
MOST_FIELDS = 12


def long_modules(folder: Path) -> list[str]:
    """Each module in `folder` with more lines than a module may have."""
    lengths = {
        path.relative_to(folder).as_posix(): len(
            path.read_text(encoding="utf-8").splitlines()
        )
        for path in sorted(folder.rglob("*.py"))
    }
    return [
        f"{name}: {lines} lines"
        for name, lines in lengths.items()
        if lines > MOST_LINES
    ]


def shapes_below(base: type[Authored]) -> set[type[Authored]]:
    below = set(base.__subclasses__())
    return below.union(*(shapes_below(shape) for shape in below))


def wide_shapes(shapes: Iterable[type[Authored]]) -> list[str]:
    """Each shape with more fields than one may have. An entry is a whole page
    of a book, so it may have any number."""
    return sorted(
        f"{shape.__name__}: {len(fields(shape))} fields"
        for shape in shapes
        if is_dataclass(shape)
        and not issubclass(shape, CatalogEntry)
        and len(fields(shape)) > MOST_FIELDS
    )


def test_no_catalog_module_is_too_long() -> None:
    folder = Path(catalog.__path__[0])
    assert (folder / "conditions.py").is_file()
    bad = long_modules(folder)
    assert not bad, (
        f"Split a module of armarius/catalog/ past {MOST_LINES} lines by the family "
        "of rules its shapes are for:\n" + "\n".join(bad)
    )


def test_no_part_of_an_entry_has_too_many_fields() -> None:
    for module in pkgutil.iter_modules(catalog.__path__, f"{catalog.__name__}."):
        importlib.import_module(module.name)
    shapes = {
        shape
        for shape in shapes_below(Authored)
        if shape.__module__.startswith(f"{catalog.__name__}.")
    }
    assert {catalog.Modifier, catalog.Opens, catalog.VirtueOrFlaw} <= shapes
    bad = wide_shapes(shapes)
    assert not bad, (
        f"A shape past {MOST_FIELDS} fields is several in one. Give each kind a class "
        "with only its own fields and join them by `ByKind`, as `Asked` does:\n"
        + "\n".join(bad)
    )


def test_two_facts_with_one_name_or_a_part_of_the_facts_stop_the_app() -> None:
    with pytest.raises(TypeError, match="one name"):
        facts_by_name((Opens, Closes, Opens))
    with pytest.raises(TypeError, match="whole of Fact"):
        TypeAdapter(Annotated[Opens | Closes, BY_NAME])


def test_the_gates_catch_a_long_module_and_a_wide_shape(tmp_path: Path) -> None:
    (tmp_path / "at_most.py").write_text("x = 1\n" * MOST_LINES, encoding="utf-8")
    (tmp_path / "over.py").write_text("x = 1\n" * (MOST_LINES + 1), encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "over.py").write_text("x = 1\n", encoding="utf-8")
    assert long_modules(tmp_path) == ["over.py: 701 lines"]

    def made(name: str, count: int, base: type[Authored]) -> type[Authored]:
        names = [(f"field_{at}", int) for at in range(count)]
        return make_dataclass(name, names, bases=(base,), frozen=True, kw_only=True)

    shapes = [
        made("AtMost", MOST_FIELDS, Authored),
        made("Wide", MOST_FIELDS + 1, Authored),
        made("Page", MOST_FIELDS + 1, CatalogEntry),
    ]
    assert wide_shapes(shapes) == ["Wide: 13 fields"]
