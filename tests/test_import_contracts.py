"""Import contracts, single-writer SQLite guard, and strict pyright ratchet.

Enforces the Ports and Adapters boundary structurally (AST scan over source,
including imports inside functions and under TYPE_CHECKING):

- Core (everything in armarius outside gui/) imports no Qt
  (PySide6, shiboken6) and no gui/ module; print_layout.py and pdf_outline.py
  import no Qt or gui/ either.
- Nothing in the repo imports retired front-end libraries (textual, rich,
  textual_serve, asyncssh).
- Core imports no aiohttp outside armarius.remote.
- Core imports no sqlite3 outside armarius.store.
- armarius.legacy_v5 is imported only by armarius.converter
  (and legacy_v5 itself).
- Only one module (armarius.store.writer) may open a writable
  SQLite connection.
- The ported desktop (gui/ outside QUARANTINED) imports no module that isn't
  in the package or isn't ported yet, so it starts without the 5.x core.
- pyproject.toml [tool.pyright] strict list covers every live (non-quarantined)
  core package/module and only grows.
"""

from __future__ import annotations

import ast
import re
import symtable
import tomllib
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PACKAGE = "armarius"
REPO = Path(__file__).resolve().parent.parent
ROOT = REPO / PACKAGE

QT_LIBRARIES = frozenset({"PySide6", "shiboken6"})
RETIRED_LIBRARIES = frozenset({"textual", "rich", "textual_serve", "asyncssh"})

#: The desktop's pages and widgets not yet ported.
_UNPORTED_GUI = """
    ahead atlas bestiary bookmark character_sheet charter church closing conflicts
    covenant diary_list direct_edits drawn_die editing familiar figures filter_bar
    finder fold form_tiles forms/cards_dialog forms/choose_dialog forms/fields
    forms/fields_dialog forms/menu_drop forms/steps forms/window gild_charges hall help
    heraldry hosting join joined laboratory ledger_rows manage mark_charges
    mark_charges_books mark_shapes marks markup_html menus motion mystery_cults note
    overview pages players_section polemic print_sheet region research ruled_entry
    saga_content saga_settings season_panel season_weather seasons seat_chip
    session_page sessions_section sheet_header shields ships sounds state_banner
    step_abilities stores timeline title tribunal troupe_print troupe_row updates
    widgets/buttons widgets/codex widgets/combos widgets/decks widgets/inspector
    widgets/layouts widgets/rail widgets/rows widgets/tables worksheet
"""

#: Unported v5 files quarantined from strict pyright until their port lands.
QUARANTINED = frozenset(
    {
        *(f"armarius/gui/{name}.py" for name in _UNPORTED_GUI.split()),
        "armarius/print_layout.py",
        "armarius/markdown_sheet.py",
    }
)

#: Strict pyright floor: entries may only be added, never removed.
STRICT_FLOOR = frozenset(
    {
        "armarius/artwork.py",
        "armarius/catalog",
        "armarius/commands",
        "armarius/gui",
        "armarius/markup.py",
        "armarius/paths.py",
        "armarius/pdf_outline.py",
        "armarius/port",
        "armarius/records.py",
        "armarius/remote",
        "armarius/rules",
        "armarius/saga_list.py",
        "armarius/seats",
        "armarius/settings.py",
        "armarius/store",
        "armarius/style",
    }
)

#: The single module allowed to open a writable SQLite connection.
SQLITE_WRITER_MODULE = f"{PACKAGE}.store.writer"


def _module_name(path: Path, root: Path = ROOT) -> str:
    parts = path.relative_to(root.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _resolve(path: Path, node: ast.ImportFrom, root: Path) -> str:
    if node.level == 0:
        return node.module or ""
    package = _module_name(path, root).split(".")
    if path.name != "__init__.py":
        package = package[:-1]
    base = package[: len(package) - (node.level - 1)]
    return ".".join(base + ([node.module] if node.module else []))


def _imports(path: Path, root: Path = ROOT) -> list[str]:
    found: list[str] = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = _resolve(path, node, root)
            if module:
                found.append(module)
                found.extend(f"{module}.{alias.name}" for alias in node.names)
    return found


def _subpackage(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) >= 2 and parts[0] == PACKAGE else ""


def _is_gui_module(module: str) -> bool:
    return _subpackage(module) == "gui"


def core_qt_violations(root: Path = ROOT) -> list[str]:
    """Core modules (everything outside gui/) that import Qt or gui/."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        mod = _module_name(path, root)
        if _is_gui_module(mod):
            continue
        for imp in sorted(set(_imports(path, root))):
            top = imp.split(".")[0]
            if top in QT_LIBRARIES or _is_gui_module(imp):
                bad.append(f"{mod} imports {imp}")
    return bad


def aiohttp_violations(root: Path = ROOT) -> list[str]:
    """Core modules outside remote/ that import aiohttp."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        mod = _module_name(path, root)
        if _subpackage(mod) in ("remote", "gui"):
            continue
        for imp in sorted(set(_imports(path, root))):
            if imp.split(".")[0] == "aiohttp":
                bad.append(f"{mod} imports {imp}")
    return bad


def sqlite_import_violations(root: Path = ROOT) -> list[str]:
    """Modules outside store/ that import sqlite3."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        mod = _module_name(path, root)
        if _subpackage(mod) == "store":
            continue
        for imp in sorted(set(_imports(path, root))):
            if imp.split(".")[0] == "sqlite3":
                bad.append(f"{mod} imports {imp}")
    return bad


def legacy_v5_violations(root: Path = ROOT) -> list[str]:
    """Modules outside converter/ and legacy_v5/ that import legacy_v5."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        mod = _module_name(path, root)
        if _subpackage(mod) in ("converter", "legacy_v5"):
            continue
        for imp in sorted(set(_imports(path, root))):
            if _subpackage(imp) == "legacy_v5":
                bad.append(f"{mod} imports {imp}")
    return bad


_READONLY_QUERY = re.compile(r"[?&]mode=ro(?:&|$)")


def _is_readonly_sqlite_connect(call: ast.Call) -> bool:
    """True only when sqlite3.connect(..., uri=True) passes a `file:` URI
    whose query string sets `mode=ro` (as a string literal or an f-string
    containing `?mode=ro` or `&mode=ro` in its literal parts)."""
    has_uri = any(
        kw.arg == "uri"
        and isinstance(kw.value, ast.Constant)
        and kw.value.value is True
        for kw in call.keywords
    )
    if not has_uri or not call.args:
        return False
    first = call.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        parsed = urlparse(first.value)
        return parsed.scheme == "file" and parse_qs(parsed.query).get("mode") == ["ro"]
    if isinstance(first, ast.JoinedStr):
        parts = [
            part.value
            for part in first.values
            if isinstance(part, ast.Constant) and isinstance(part.value, str)
        ]
        if not parts or not parts[0].startswith("file:"):
            return False
        return any(_READONLY_QUERY.search(part) for part in parts)
    return False


_SQLITE_OPENERS = frozenset({"connect", "Connection"})


def sqlite_writer_violations(root: Path = ROOT) -> list[str]:
    """Modules other than SQLITE_WRITER_MODULE that open a writable sqlite3 connection."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        mod = _module_name(path, root)
        if mod == SQLITE_WRITER_MODULE:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        sqlite_modules: set[str] = set()
        opener_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in ("sqlite3", "sqlite3.dbapi2"):
                        sqlite_modules.add(alias.asname or alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module in (
                "sqlite3",
                "sqlite3.dbapi2",
            ):
                for alias in node.names:
                    if alias.name == "dbapi2":
                        sqlite_modules.add(alias.asname or "dbapi2")
                    elif alias.name in _SQLITE_OPENERS:
                        opener_names.add(alias.asname or alias.name)
        if not sqlite_modules and not opener_names:
            continue
        readonly_call_funcs: set[int] = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            is_connect = (
                isinstance(node.func, ast.Name) and node.func.id in opener_names
            ) or (
                isinstance(node.func, ast.Attribute)
                and node.func.attr in _SQLITE_OPENERS
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in sqlite_modules
            )
            if not is_connect:
                continue
            if _is_readonly_sqlite_connect(node):
                readonly_call_funcs.add(id(node.func))
            else:
                bad.append(f"{mod}:{node.lineno} opens writable sqlite3 connection")
        for node in ast.walk(tree):
            if id(node) in readonly_call_funcs:
                continue
            if (
                isinstance(node, ast.Attribute)
                and node.attr in _SQLITE_OPENERS
                and isinstance(node.value, ast.Name)
                and node.value.id in sqlite_modules
            ):
                entry = f"{mod}:{node.lineno} opens writable sqlite3 connection"
                if entry not in bad:
                    bad.append(entry)
    return bad


def ported_gui_violations(root: Path = ROOT) -> list[str]:
    """Ported desktop modules that import a module that is gone or quarantined."""
    unported = {q.removesuffix(".py").replace("/", ".") for q in QUARANTINED}

    def gone(name: str) -> bool:
        place = root.parent.joinpath(*name.split("."))
        there = place.is_dir() or place.with_suffix(".py").is_file()
        return name.split(".")[0] == PACKAGE and (name in unported or not there)

    def named_in(package: str) -> set[str]:
        """The names a package gives that aren't its modules."""
        start = root.parent.joinpath(*package.split("."), "__init__.py")
        code = start.read_text(encoding="utf-8") if start.is_file() else ""
        names = symtable.symtable(code, str(start), "exec").get_symbols()
        return {
            n.get_name()
            for n in names
            if (n.is_assigned() or n.is_imported()) and not n.is_comp_iter()
        }

    bad: list[str] = []
    for path in sorted((root / "gui").rglob("*.py")):
        mod = _module_name(path, root)
        if mod in unported:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                wanted = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                wanted = [module := _resolve(path, node, root)]
                if root.parent.joinpath(*module.split(".")).is_dir():
                    names = {alias.name for alias in node.names} - named_in(module)
                    wanted += [f"{module}.{name}" for name in sorted(names)]
            else:
                continue
            bad += [f"{mod} imports {name}" for name in wanted if gone(name)]
    return bad


def pyright_strict_violations(
    pyproject_path: Path = REPO / "pyproject.toml",
    root: Path = ROOT,
) -> list[str]:
    """Verify strict pyright covers every live core module, exclude stays
    within QUARANTINED, and strict never shrinks."""
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    pyright = data.get("tool", {}).get("pyright", {})
    strict = set(pyright.get("strict", []))
    excluded = set(pyright.get("exclude", []))
    bad: list[str] = []
    dropped = sorted(STRICT_FLOOR - strict)
    if dropped:
        bad.append(f"strict pyright floor shrunk (missing: {', '.join(dropped)})")
    unquarantined_excludes = sorted(excluded - QUARANTINED)
    if unquarantined_excludes:
        bad.append(
            "unexpected [tool.pyright].exclude entry outside QUARANTINED: "
            + ", ".join(unquarantined_excludes)
        )
    stale_quarantine = sorted(QUARANTINED - excluded)
    if stale_quarantine:
        bad.append(
            "stale QUARANTINED entry removed from [tool.pyright].exclude "
            "(remove from QUARANTINED): " + ", ".join(stale_quarantine)
        )
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root.parent).as_posix()
        if rel == f"{PACKAGE}/__init__.py":
            continue
        if any(rel == q or rel.startswith(f"{q}/") for q in excluded):
            continue
        covered = any(rel == s or rel.startswith(f"{s}/") for s in strict)
        if not covered:
            bad.append(f"{rel} is not covered by [tool.pyright].strict")
    return bad


def test_no_core_module_imports_qt_or_gui():
    bad = core_qt_violations()
    assert not bad, "Core must not import Qt or gui/:\n" + "\n".join(bad)


def test_nothing_imports_retired_libraries():
    files = [
        path
        for folder in (ROOT, REPO / "tests", REPO / "tools")
        for path in sorted(folder.rglob("*.py"))
    ]
    bad = sorted(
        f"{path.relative_to(REPO).as_posix()} imports {imp}"
        for path in files
        for imp in set(_imports(path, ROOT))
        if imp.split(".")[0] in RETIRED_LIBRARIES
    )
    assert not bad, "Retired libraries must not be imported:\n" + "\n".join(bad)


def test_no_core_module_imports_aiohttp_outside_remote():
    bad = aiohttp_violations()
    assert not bad, "aiohttp is only allowed in remote/:\n" + "\n".join(bad)


def test_no_module_imports_sqlite3_outside_store():
    bad = sqlite_import_violations()
    assert not bad, "sqlite3 is only allowed in store/:\n" + "\n".join(bad)


def test_legacy_v5_imported_only_by_converter():
    bad = legacy_v5_violations()
    assert not bad, "legacy_v5 is only allowed in converter/:\n" + "\n".join(bad)


def test_only_single_writer_opens_writable_sqlite_connection():
    bad = sqlite_writer_violations()
    assert not bad, (
        f"Only {SQLITE_WRITER_MODULE} may open a writable SQLite connection:\n"
        + "\n".join(bad)
    )


def test_the_ported_desktop_imports_nothing_unported(tmp_path: Path):
    bad = ported_gui_violations()
    assert not bad, "The ported desktop must start without 5.x:\n" + "\n".join(bad)

    gui = tmp_path / PACKAGE / "gui"
    gui.mkdir(parents=True)
    (gui.parent / "__init__.py").write_text(
        '"""Keeps sagas."""\nimport os.path\nNAME = "Armarius"  # and sagas\n'
        "NONE = [sagas for sagas in ()]\nasync def start():\n    sagas = 1\n",
        encoding="utf-8",
    )
    (gui.parent / "paths.py").touch()
    (gui / "hall.py").write_text("from ..models import Saga\n", encoding="utf-8")
    for line, gone in (
        ("import os", None),
        ("from .. import NAME, os, paths, start", None),
        (f"import {PACKAGE}.paths", None),
        ("def later():\n    from ..models import Saga", "models"),
        ("from .. import models", "models"),
        ("from .. import sagas", "sagas"),
        (f"import {PACKAGE}.models", "models"),
        ("from . import hall", "gui.hall"),
        (f"import {PACKAGE}.gui.hall as h", "gui.hall"),
    ):
        (gui / "shell.py").write_text(f"{line}\n", encoding="utf-8")
        assert ported_gui_violations(tmp_path / PACKAGE) == (
            [f"{PACKAGE}.gui.shell imports {PACKAGE}.{gone}"] if gone else []
        ), line


def test_pyright_strict_ratchet_covers_all_live_core_modules():
    bad = pyright_strict_violations()
    assert not bad, "\n".join(bad)


def test_guard_catches_core_importing_qt_or_gui(tmp_path: Path):
    pkg = tmp_path / PACKAGE
    (pkg / "rules").mkdir(parents=True)
    (pkg / "rules" / "leaky.py").write_text(
        "from PySide6.QtWidgets import QLabel\n"
        "def helper():\n"
        "    from ..gui import window\n",
        encoding="utf-8",
    )
    bad = core_qt_violations(pkg)
    assert f"{PACKAGE}.rules.leaky imports PySide6.QtWidgets" in bad
    assert f"{PACKAGE}.rules.leaky imports {PACKAGE}.gui.window" in bad


def test_guard_catches_aiohttp_outside_remote(tmp_path: Path):
    pkg = tmp_path / PACKAGE
    (pkg / "rules").mkdir(parents=True)
    (pkg / "rules" / "bad_net.py").write_text(
        "import aiohttp\n",
        encoding="utf-8",
    )
    assert aiohttp_violations(pkg) == [f"{PACKAGE}.rules.bad_net imports aiohttp"]


def test_guard_catches_sqlite3_outside_store(tmp_path: Path):
    pkg = tmp_path / PACKAGE
    (pkg / "rules").mkdir(parents=True)
    (pkg / "rules" / "rogue_db.py").write_text(
        "import sqlite3\n",
        encoding="utf-8",
    )
    assert sqlite_import_violations(pkg) == [
        f"{PACKAGE}.rules.rogue_db imports sqlite3"
    ]


def test_guard_catches_legacy_v5_outside_converter(tmp_path: Path):
    pkg = tmp_path / PACKAGE
    (pkg / "rules").mkdir(parents=True)
    (pkg / "converter").mkdir(parents=True)
    (pkg / "rules" / "leak.py").write_text(
        "from ..legacy_v5 import models\n",
        encoding="utf-8",
    )
    (pkg / "converter" / "ok.py").write_text(
        "from ..legacy_v5 import models\n",
        encoding="utf-8",
    )
    assert legacy_v5_violations(pkg) == [
        f"{PACKAGE}.rules.leak imports {PACKAGE}.legacy_v5",
        f"{PACKAGE}.rules.leak imports {PACKAGE}.legacy_v5.models",
    ]


def test_guard_catches_second_sqlite_writer_and_allows_readonly(tmp_path: Path):
    pkg = tmp_path / PACKAGE
    (pkg / "store").mkdir(parents=True)
    (pkg / "store" / "writer.py").write_text(
        "import sqlite3\nconn = sqlite3.connect('saga.armarius')\n",
        encoding="utf-8",
    )
    (pkg / "store" / "reader.py").write_text(
        "import sqlite3\n"
        "from sqlite3 import dbapi2\n"
        "def ok(p): return sqlite3.connect(f'file:{p}?mode=ro', uri=True)\n"
        "def ok_lit(): return sqlite3.connect('file:saga.armarius?mode=ro', uri=True)\n"
        "def bad(p): return sqlite3.connect(p)\n"
        "def bad_name(): return sqlite3.connect('file:saga-mode=ro.armarius', uri=True)\n"
        "def bad_conn(p): return sqlite3.Connection(p)\n"
        "def bad_alias(p):\n"
        "    opener = sqlite3.connect\n"
        "    return opener(p)\n"
        "def bad_dbapi(p): return dbapi2.connect(p)\n",
        encoding="utf-8",
    )
    assert sqlite_writer_violations(pkg) == [
        f"{PACKAGE}.store.reader:5 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:6 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:7 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:11 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:9 opens writable sqlite3 connection",
    ]


def test_guard_catches_unstrict_core_module_or_shrunk_floor(tmp_path: Path):
    pkg = tmp_path / PACKAGE
    (pkg / "remote").mkdir(parents=True)
    (pkg / "remote" / "secure.py").write_text("x = 1\n", encoding="utf-8")
    (pkg / "new_core").mkdir(parents=True)
    (pkg / "new_core" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        "[tool.pyright]\n"
        'strict = ["armarius/remote"]\n'
        'exclude = ["armarius/new_core"]\n',
        encoding="utf-8",
    )
    bad = pyright_strict_violations(pyproject, pkg)
    assert any("strict pyright floor shrunk" in msg for msg in bad)
    assert any("unexpected [tool.pyright].exclude" in msg for msg in bad)
    assert any("stale QUARANTINED entry" in msg for msg in bad)
    # new_core/mod.py is excluded, so check an un-excluded module too
    (pkg / "other_core").mkdir(parents=True)
    (pkg / "other_core" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    bad2 = pyright_strict_violations(pyproject, pkg)
    assert any("armarius/other_core/mod.py" in msg for msg in bad2)
