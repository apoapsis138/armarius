"""Import contracts, single-writer SQLite guard, and strict pyright by default.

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
- Seat-authentication readers, raw store reader openers and credential types
  are imported only by store/, commands/ and remote/; rules/, port/ and seats/
  also import neither remote/ nor SingleWriter.
- The ported desktop (gui/ outside QUARANTINED) imports no module that isn't
  in the package or isn't ported yet, so it starts without the 5.x core. It
  is started once in a process of its own, where a loop among them shows.
- A ported page takes nothing from store/, catalog/ or rules/ but
  DRAWN_WITH, so it draws the same from a host's data as from a saga here.
- pyproject.toml [tool.pyright] checks everything it includes in strict mode,
  leaves out exactly QUARANTINED, and turns no rule down; no file does either.
- ruff takes in every tracked Python file.
- `Any` is written in no live module of rules/, port/, commands/, style/ or
  gui/, and elsewhere only as often as ANY_CAPS allows.
"""

from __future__ import annotations

import ast
import importlib
import io
import os
import re
import subprocess
import symtable
import sys
import tokenize
import tomllib
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from any_kit import ANY_CAPS, any_violations
from ast_kit import (
    REPO,
    imported,
    module_name,
    parsed,
    resolve_import_from,
    tracked_files,
    walk_scopes,
)

PACKAGE = "armarius"
ROOT = REPO / PACKAGE

QT_LIBRARIES = frozenset({"PySide6", "shiboken6"})
RETIRED_LIBRARIES = frozenset({"textual", "rich", "textual_serve", "asyncssh"})

#: The desktop's pages and widgets not yet ported.
_UNPORTED_GUI = """
    ahead atlas bestiary bookmark character_chapters character_description
    character_paths character_supplements charter church conflicts covenant
    diary_list direct_edits drawn_die editing familiar figures finder form_tiles
    forms/cards_dialog forms/choose_dialog forms/fields forms/fields_dialog
    forms/menu_drop forms/steps forms/window hall heraldry
    laboratory ledger_rows manage menus mystery_cults overview pages
    polemic record_sections region research ruled_entry
    saga_content season_dial season_weather seasons seat_chip
    session_page sessions_section sheet_header shields ships sounds state_banner
    stores timeline title tribunal troupe_row updates
    widgets/buttons widgets/decks widgets/tables
"""

#: Unported v5 files quarantined from strict pyright until their port lands.
QUARANTINED = frozenset(
    {
        *(f"armarius/gui/{name}.py" for name in _UNPORTED_GUI.split()),
    }
)

#: Where a ported page would find a saga, its entries or its rules.
SAGA_PACKAGES = frozenset({"store", "catalog", "rules"})

#: The plain data of theirs a page may draw with.
_DRAWN = "Citation BookCodes SHIPPED_CODES Check Mark Breakdown as_art"
DRAWN_WITH = frozenset(_DRAWN.split())

#: The desktop's modules that open or read the saga on this computer.
_READERS = "eval_seam hosting_session open_saga pack_files print_record source window"
READS_A_SAGA = frozenset(f"{PACKAGE}.gui.{name}" for name in _READERS.split())

#: What pyright checks: everything here not in QUARANTINED is checked strictly.
PYRIGHT_INCLUDE = frozenset({PACKAGE, "tools"})

#: What [tool.pyright] and its execution environments may set. Anything else
#: could check a module less than strictly.
PYRIGHT_KEYS = frozenset(
    {
        "exclude",
        "executionEnvironments",
        "extraPaths",
        "include",
        "pythonVersion",
        "root",
        "typeCheckingMode",
        "venv",
        "venvPath",
    }
)

PYRIGHT_COMMENT = re.compile(r"#\s*pyright:\s*(.*)")
TYPE_IGNORE = re.compile(r"#\s*type:\s*ignore\b")

#: Settings that let a file off some or all of ruff, by their table.
RUFF_LETS_OFF = (
    ("", "per-file-ignores"),
    ("", "extend-per-file-ignores"),
    ("lint", "exclude"),
    ("lint", "per-file-ignores"),
    ("lint", "extend-per-file-ignores"),
    ("format", "exclude"),
)

#: The single module allowed to open a writable SQLite connection.
SQLITE_WRITER_MODULE = f"{PACKAGE}.store.writer"

#: Subpackages allowed to import seat-credential types or seat-auth readers.
SEAT_AUTH_ALLOWED_SUBPACKAGES = frozenset({"store", "commands", "remote"})

#: Domain/read-model subpackages that also must not import remote/ or SingleWriter.
SEAT_AUTH_STRICT_SUBPACKAGES = frozenset({"rules", "port", "seats"})

#: Modules holding seat authentication material, readers, writers or raw store openers.
SEAT_AUTH_MODULES = frozenset(
    {
        f"{PACKAGE}.store.seats",
        f"{PACKAGE}.store.reader",
        f"{PACKAGE}.store.writer",
        f"{PACKAGE}.commands.seats",
    }
)

#: Names under `armarius.store.*`, `armarius.commands.*`, or `armarius.remote.*`
#: that expose seat credentials, seat-auth readers/writers, or raw SQLite connections.
SEAT_AUTH_NAMES = frozenset(
    {
        "seats",
        "SagaStore",
        "SeatAuthReader",
        "SeatAuthReads",
        "SeatRepository",
        "SavedPlayer",
        "SavedDevice",
        "SavedInvite",
        "SavedJoinRequest",
        "SavedPasscodeRequest",
        "SavedSeatsState",
        "RevokedDevice",
        "player_reference_problem",
        "SeatWriter",
        "connect_reader",
        "open_reader",
    }
)

_SEAT_AUTH_SCOPES = (
    f"{PACKAGE}.store.",
    f"{PACKAGE}.commands.",
    f"{PACKAGE}.remote.",
)
_STORE_CONNECTION_MODULES = frozenset({"reader", "writer"})


def _module_name(path: Path, root: Path = ROOT) -> str:
    return module_name(path, root.parent)


def _resolve(path: Path, node: ast.ImportFrom, root: Path) -> str:
    return resolve_import_from(
        node, _module_name(path, root), is_package=path.name == "__init__.py"
    )


def _imports(path: Path, root: Path = ROOT) -> list[str]:
    return imported(path, root.parent)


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


def _is_seat_auth_target(target: str, *, strict_subpkg: bool) -> bool:
    if any(target == mod or target.startswith(f"{mod}.") for mod in SEAT_AUTH_MODULES):
        return True
    if target.startswith(_SEAT_AUTH_SCOPES):
        tail = target.rsplit(".", 1)[1]
        if tail == "*" or tail in SEAT_AUTH_NAMES:
            return True
        if target.startswith(f"{PACKAGE}.store.") and tail in _STORE_CONNECTION_MODULES:
            return True
    if strict_subpkg:
        if target == f"{PACKAGE}.remote" or target.startswith(f"{PACKAGE}.remote."):
            return True
        if (
            target.startswith(f"{PACKAGE}.commands.")
            and target.rsplit(".", 1)[1] == "SingleWriter"
        ):
            return True
    return False


def _store_seats_reexports(root: Path = ROOT) -> set[str]:
    """Every symbol `armarius/store/__init__.py` re-exports from `.seats`."""
    init = root / "store" / "__init__.py"
    tree = parsed(init)
    found: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.level == 1
            and node.module == "seats"
        ):
            for alias in node.names:
                found.add(alias.asname or alias.name)
    return found


def seat_auth_violations(root: Path = ROOT) -> list[str]:
    """Modules outside store/, commands/ and remote/ that import or reference
    seat-auth readers, writers, raw store openers or credential types, plus
    rules/, port/ and seats/ modules touching remote/ or SingleWriter."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        mod = _module_name(path, root)
        subpkg = _subpackage(mod)
        if subpkg in SEAT_AUTH_ALLOWED_SUBPACKAGES:
            continue
        strict = subpkg in SEAT_AUTH_STRICT_SUBPACKAGES
        tree = parsed(path)
        for imp in sorted(set(_imports(path, root))):
            if _is_seat_auth_target(imp, strict_subpkg=strict):
                bad.append(f"{mod} imports {imp}")
        seen_refs: set[str] = set()
        for node, scope in walk_scopes(
            tree, module=mod, is_package=path.name == "__init__.py"
        ):
            if not isinstance(node, ast.Attribute):
                continue
            for target in sorted(scope.resolve_names(node)):
                if (
                    _is_seat_auth_target(target, strict_subpkg=strict)
                    and target not in seen_refs
                ):
                    seen_refs.add(target)
                    bad.append(f"{mod} references {target}")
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


_SQLITE_OPENERS = frozenset(
    {
        "sqlite3.connect",
        "sqlite3.Connection",
        "sqlite3.dbapi2.connect",
        "sqlite3.dbapi2.Connection",
    }
)


def sqlite_writer_violations(root: Path = ROOT) -> list[str]:
    """Modules other than SQLITE_WRITER_MODULE that open a writable sqlite3 connection."""
    bad: list[str] = []
    for path in sorted(root.rglob("*.py")):
        mod = _module_name(path, root)
        if mod == SQLITE_WRITER_MODULE:
            continue
        tree = parsed(path)
        scoped = list(
            walk_scopes(tree, module=mod, is_package=path.name == "__init__.py")
        )
        readonly_call_funcs: set[int] = set()
        for node, scope in scoped:
            if not isinstance(node, ast.Call):
                continue
            if not (scope.resolve_names(node.func) & _SQLITE_OPENERS):
                continue
            if _is_readonly_sqlite_connect(node):
                readonly_call_funcs.add(id(node.func))
            else:
                bad.append(f"{mod}:{node.lineno} opens writable sqlite3 connection")
        for node, scope in scoped:
            if id(node) in readonly_call_funcs:
                continue
            if isinstance(node, ast.Attribute) and (
                scope.resolve_names(node) & _SQLITE_OPENERS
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
        tree = parsed(path)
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


def saga_reading_violations(root: Path = ROOT) -> list[str]:
    """Ported pages that take more than DRAWN_WITH from where a saga is read."""
    bad: list[str] = []
    for path in sorted((root / "gui").rglob("*.py")):
        mod, name = _module_name(path, root), path.relative_to(root.parent).as_posix()
        if mod in READS_A_SAGA or name in QUARANTINED:
            continue
        found = [imp for imp in _imports(path, root) if _subpackage(imp)]
        bad += [
            f"{mod} imports {imp}"
            for imp in found
            if _subpackage(imp) in SAGA_PACKAGES
            and imp.rsplit(".", 1)[1] not in DRAWN_WITH
            and not any(other.startswith(f"{imp}.") for other in found)
        ]
    return bad


def gone_from_quarantine(root: Path = REPO) -> list[str]:
    """QUARANTINED entries whose file is gone: a new file there would go
    unchecked."""
    return sorted(name for name in QUARANTINED if not (root / name).is_file())


def turned_down_for_the_file(source: str) -> bool:
    """Whether a comment has pyright check all of `source` less than strictly.
    It reads such a comment anywhere, and `# pyright: ignore` for a line alone."""
    if not re.search(r"pyright:|type:\s*ignore", source):
        return False
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        alone = not token.line[: token.start[1]].strip()
        if alone and TYPE_IGNORE.match(token.string):
            return True
        found = PYRIGHT_COMMENT.match(token.string)
        parts = found[1].split(",") if found else []
        if parts and not re.match(r"ignore\b", parts[0]):
            strict = all(part.strip() == "strict" for part in parts)
            if not strict:
                return True
    return False


def pyright_strict_violations(
    pyproject_path: Path = REPO / "pyproject.toml",
) -> list[str]:
    """Ways a module that isn't quarantined is checked less than strictly, or
    left out."""
    data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    pyright = data.get("tool", {}).get("pyright", {})
    bad: list[str] = []
    mode = pyright.get("typeCheckingMode")
    if mode != "strict":
        bad.append(f'[tool.pyright].typeCheckingMode is {mode!r}, not "strict"')
    if missing := sorted(PYRIGHT_INCLUDE - set(pyright.get("include", []))):
        bad.append(f"[tool.pyright].include leaves out {', '.join(missing)}")
    for table in (pyright, *pyright.get("executionEnvironments", [])):
        bad += [
            f"remove {key} = {value!r} from [tool.pyright]: everything included "
            "is checked strictly"
            for key, value in table.items()
            if key not in PYRIGHT_KEYS
            and not (key.startswith("report") and value in ("error", True))
        ]
    root = pyproject_path.parent
    if (root / "pyrightconfig.json").exists():
        bad.append("remove pyrightconfig.json: pyright reads it over [tool.pyright]")
    for folder in sorted(PYRIGHT_INCLUDE):
        for path in sorted((root / folder).rglob("*.py*")):
            name = path.relative_to(root).as_posix()
            if path.suffix not in (".py", ".pyi") or name in QUARANTINED:
                continue
            if turned_down_for_the_file(path.read_text(encoding="utf-8")):
                bad.append(f"{name} turns checking down for the whole file")
    excluded = set(pyright.get("exclude", []))
    if unquarantined := sorted(excluded - QUARANTINED):
        bad.append(
            "unexpected [tool.pyright].exclude entry outside QUARANTINED: "
            + ", ".join(unquarantined)
        )
    if stale := sorted(QUARANTINED - excluded):
        bad.append(
            "stale QUARANTINED entry removed from [tool.pyright].exclude "
            "(remove from QUARANTINED): " + ", ".join(stale)
        )
    return bad


def ruff_violations(tracked: list[str], root: Path = REPO) -> list[str]:
    """Tracked Python files ruff doesn't take in, and settings that let one off."""
    shown = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "--show-files"],
        cwd=root,
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout.splitlines()
    checked = {Path(name).resolve() for name in shown}
    bad = [name for name in tracked if (root / name).resolve() not in checked]
    folders = {folder for name in tracked for folder in (root / name).parents}
    bad += [
        (folder / name).relative_to(root).as_posix()
        for folder in sorted(folders)
        if folder.is_relative_to(root)
        for name in (".ruff.toml", "ruff.toml", "pyproject.toml")
        if (folder / name).is_file() and (folder / name) != root / "pyproject.toml"
    ]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    ruff = pyproject.get("tool", {}).get("ruff", {})
    return bad + [
        f"[tool.ruff{table and '.'}{table}].{key}"
        for table, key in RUFF_LETS_OFF
        if key in (ruff.get(table, {}) if table else ruff)
    ]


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


def test_seat_auth_is_only_imported_by_store_commands_and_remote():
    bad = seat_auth_violations()
    assert not bad, (
        "Only store/, commands/ and remote/ may import or reference seat-auth "
        "readers, raw store openers or credential types:\n" + "\n".join(bad)
    )
    uncovered = sorted(_store_seats_reexports() - SEAT_AUTH_NAMES)
    assert not uncovered, (
        "armarius/store/__init__.py re-exports seat-auth symbols missing from "
        "SEAT_AUTH_NAMES:\n" + "\n".join(uncovered)
    )
    owners = (
        importlib.import_module(f"{PACKAGE}.store"),
        importlib.import_module(f"{PACKAGE}.store.seats"),
        importlib.import_module(f"{PACKAGE}.store.reader"),
        importlib.import_module(f"{PACKAGE}.commands"),
    )
    stale = [
        name
        for name in sorted(SEAT_AUTH_NAMES)
        if not any(hasattr(mod, name) for mod in owners)
    ]
    assert not stale, "Stale SEAT_AUTH_NAMES entries:\n" + "\n".join(stale)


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


def test_pyright_checks_every_live_module_strictly():
    bad = pyright_strict_violations()
    assert not bad, "\n".join(bad)
    gone = gone_from_quarantine()
    assert not gone, "Gone, so remove from QUARANTINED:\n" + "\n".join(gone)


def test_ruff_checks_every_tracked_python_file(tmp_path: Path):
    listed = tracked_files(REPO, "*.py")
    bad = ruff_violations(listed)
    assert listed and not bad, (
        "Tracked, but ruff leaves it out (see [tool.ruff].include), or a setting "
        "that leaves files out:\n" + "\n".join(bad)
    )

    # A repository of its own, so an ignored folder around it hides none of it.
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    (tmp_path / "pyproject.toml").write_text(
        '[tool.ruff]\ninclude = ["armarius/**/*.py"]\n'
        'extend-exclude = ["armarius/old"]\n'
        '[tool.ruff.lint.per-file-ignores]\n"armarius/a.py" = ["ALL"]\n',
        encoding="utf-8",
    )
    names = ["armarius/a.py", "armarius/gui/b.py", "armarius/old/c.py", "start.py"]
    for name in names:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).touch()
    assert ruff_violations(names, tmp_path) == [
        *names[2:],
        "[tool.ruff.lint].per-file-ignores",
    ]
    (tmp_path / "armarius" / "ruff.toml").touch()
    assert "armarius/ruff.toml" in ruff_violations(names, tmp_path)


def test_no_loose_any_in_live_code(tmp_path: Path):
    bad = any_violations(ROOT, ANY_CAPS, QUARANTINED)
    assert not bad, "\n".join(bad)

    pkg = tmp_path / PACKAGE
    for folder in ("rules", "store", "gui"):
        (pkg / folder).mkdir(parents=True)
    (pkg / "gui" / "hall.py").write_text(
        "from typing import Any\nx: Any\n", encoding="utf-8"
    )
    (pkg / "rules" / "loose.py").write_text(
        "from typing import Annotated, Literal, cast as narrow\n"
        "from typing_extensions import Any as Loose\n"
        'def f[T: "Loose"](x: "Loose", y: Literal["Loose"]) -> None:\n'
        '    """Any words."""\n'
        '    narrow("dict[str, Loose]", x)\n    narrow(typ="Loose", val=x)\n'
        '    z: Annotated[int, "Loose"] = x.Any\n    print("Loose", typ="Loose")\n    Alias = Loose\n',
        encoding="utf-8",
    )
    (pkg / "store" / "edge.py").write_text(
        "import typing\nRow = tuple[typing.Any, ...]\n", encoding="utf-8"
    )
    (pkg / "store" / "none.py").write_text("x = 1\n", encoding="utf-8")
    edge, loose = f"{PACKAGE}/store/edge.py", f"{PACKAGE}/rules/loose.py"
    caps = {edge: 2, loose: 5, f"{PACKAGE}/store/gone.py": 1}
    listed, gone, low = any_violations(pkg, caps, QUARANTINED)
    assert listed.startswith(f"{loose}: ANY_CAPS may not list")
    assert gone.startswith(f"{PACKAGE}/store/gone.py: ANY_CAPS may not list")
    assert low == f"{edge} writes Any 1 times: lower its ANY_CAPS entry from 2"
    none = f"{PACKAGE}/store/none.py"
    assert f"{none} writes no Any: remove its ANY_CAPS entry" in any_violations(
        pkg, {none: 0}, QUARANTINED
    )
    assert any_violations(pkg, {edge: 1}, QUARANTINED)[0].startswith(
        f"{loose} writes Any 5 times, 0 allowed"
    )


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


def test_a_page_reads_no_saga_of_its_own(tmp_path: Path):
    bad = saga_reading_violations()
    assert not bad, "A page draws what its source gives it:\n" + "\n".join(bad)

    gui = tmp_path / PACKAGE / "gui"
    gui.mkdir(parents=True)
    (gui / "peeks.py").write_text(
        "from ..catalog import Citation\nfrom ..store import SagaReader\n"
        "def late():\n    from ..rules.dice import roll\n",
        encoding="utf-8",
    )
    assert saga_reading_violations(tmp_path / PACKAGE) == [
        f"{PACKAGE}.gui.peeks imports {PACKAGE}.store.SagaReader",
        f"{PACKAGE}.gui.peeks imports {PACKAGE}.rules.dice.roll",
    ]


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


def test_guard_catches_seat_auth_imports_in_disallowed_packages(tmp_path: Path):
    pkg = tmp_path / PACKAGE
    for sub in ("rules", "port", "seats", "gui", "commands", "remote"):
        (pkg / sub).mkdir(parents=True)
    (pkg / "rules" / "bad_direct.py").write_text(
        "from ..store.seats import SeatAuthReader\n",
        encoding="utf-8",
    )
    (pkg / "port" / "bad_reexport.py").write_text(
        "from ..store import SavedPlayer, SagaStore\n"
        "from ..store.repository import seats, writer, SagaStore as StoreCls\n"
        "from ..store.transfer import SavedPlayer as TransferPlayer\n"
        "from ..store.reader import connect_reader\n"
        "from ..store.writer import open_existing\n"
        "from ..commands import SeatWriter\n"
        "from ..commands.writer import SeatWriter as WSeat, SagaStore as WStore, SingleWriter\n",
        encoding="utf-8",
    )
    (pkg / "port" / "bad_star.py").write_text(
        "from ..store.repository import *\n",
        encoding="utf-8",
    )
    (pkg / "seats" / "bad_alias.py").write_text(
        "from .. import store as st\n"
        "def leak(p): return st.SeatAuthReader.open(p), st.seats\n",
        encoding="utf-8",
    )
    (pkg / "gui" / "bad_gui.py").write_text(
        "from ..store import SeatAuthReader\n"
        "from ..remote.host import SavedPlayer\n"
        "from ..remote.registry import SavedDevice\n",
        encoding="utf-8",
    )
    (pkg / "gui" / "ok_gui.py").write_text(
        "from ..commands.writer import SingleWriter\nfrom ..store import SagaReader\n",
        encoding="utf-8",
    )
    (pkg / "port" / "ok_reads.py").write_text(
        "from ..store import SagaReads, SagaPlayer\nfrom ..commands import Put\n",
        encoding="utf-8",
    )
    (pkg / "commands" / "ok_writer.py").write_text(
        "from ..store import SeatAuthReader, SavedPlayer, SagaStore\n",
        encoding="utf-8",
    )
    (pkg / "remote" / "ok_host.py").write_text(
        "from ..store.seats import SeatAuthReader, SavedPlayer\n",
        encoding="utf-8",
    )
    bad = seat_auth_violations(pkg)
    for expected in (
        f"{PACKAGE}.rules.bad_direct imports {PACKAGE}.store.seats",
        f"{PACKAGE}.rules.bad_direct imports {PACKAGE}.store.seats.SeatAuthReader",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.store.SavedPlayer",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.store.SagaStore",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.store.repository.seats",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.store.repository.writer",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.store.repository.SagaStore",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.store.transfer.SavedPlayer",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.store.reader.connect_reader",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.store.writer.open_existing",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.commands.SeatWriter",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.commands.writer.SeatWriter",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.commands.writer.SagaStore",
        f"{PACKAGE}.port.bad_reexport imports {PACKAGE}.commands.writer.SingleWriter",
        f"{PACKAGE}.port.bad_star imports {PACKAGE}.store.repository.*",
        f"{PACKAGE}.seats.bad_alias references {PACKAGE}.store.SeatAuthReader",
        f"{PACKAGE}.seats.bad_alias references {PACKAGE}.store.seats",
        f"{PACKAGE}.gui.bad_gui imports {PACKAGE}.store.SeatAuthReader",
        f"{PACKAGE}.gui.bad_gui imports {PACKAGE}.remote.host.SavedPlayer",
        f"{PACKAGE}.gui.bad_gui imports {PACKAGE}.remote.registry.SavedDevice",
    ):
        assert expected in bad
    assert not any(
        entry.startswith(
            (
                f"{PACKAGE}.gui.ok_gui ",
                f"{PACKAGE}.port.ok_reads ",
                f"{PACKAGE}.commands.ok_writer ",
                f"{PACKAGE}.remote.ok_host ",
            )
        )
        for entry in bad
    )


def test_guard_catches_second_sqlite_writer_and_allows_readonly(tmp_path: Path):
    pkg = tmp_path / PACKAGE
    (pkg / "store").mkdir(parents=True)
    (pkg / "store" / "writer.py").write_text(
        "import sqlite3\nconn = sqlite3.connect('saga.armarius')\n",
        encoding="utf-8",
    )
    (pkg / "store" / "reader.py").write_text(
        "import sqlite3\n"
        "import sqlite3 as db\n"
        "from sqlite3 import connect as open_db, dbapi2\n"
        "def ok(p): return sqlite3.connect(f'file:{p}?mode=ro', uri=True)\n"
        "def ok_lit(): return sqlite3.connect('file:saga.armarius?mode=ro', uri=True)\n"
        "def bad(p): return sqlite3.connect(p)\n"
        "def bad_name(): return sqlite3.connect('file:saga-mode=ro.armarius', uri=True)\n"
        "def bad_conn(p): return sqlite3.Connection(p)\n"
        "def bad_alias(p, op=db.connect):\n"
        "    opener = sqlite3.connect\n"
        "    return opener(p), op(p), open_db(p)\n"
        "def bad_dbapi(p): return dbapi2.connect(p)\n"
        "class Store:\n"
        "    def connect(self, p): return open_db(p)\n",
        encoding="utf-8",
    )
    assert sqlite_writer_violations(pkg) == [
        f"{PACKAGE}.store.reader:6 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:7 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:8 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:11 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:11 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:11 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:12 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:14 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:9 opens writable sqlite3 connection",
        f"{PACKAGE}.store.reader:10 opens writable sqlite3 connection",
    ]


def test_guard_catches_anything_checked_less_than_strictly(tmp_path: Path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        "[tool.pyright]\n"
        'typeCheckingMode = "basic"\n'
        'include = ["tools"]\n'
        'strict = ["armarius/remote"]\n'
        'ignore = ["armarius/store"]\n'
        'exclude = ["armarius/new_core"]\n'
        "strictListInference = false\n"
        "reportUnknownMemberType = false\n"
        'reportMissingParameterType = "error"\n'
        'executionEnvironments = [{ root = "tools", reportUnusedImport = "warning" }]\n',
        encoding="utf-8",
    )
    (tmp_path / "pyrightconfig.json").touch()
    tools = tmp_path / "tools"
    tools.mkdir()
    for name, source in (
        ("after_code.py", "x = 1  # pyright: basic"),
        ("basic.py", "# pyright: basic"),
        ("fine.py", "# pyright: strict\nx = 1  # pyright: ignore[reportA, reportB]"),
        ("quoted.py", 'x = """\n# pyright: basic\n# type: ignore"""  # note'),
        ("rule.py", "#pyright: strict, reportUnknownMemberType=false"),
        ("silent.py", "# type: ignore"),
        ("stub.pyi", "# pyright: basic"),
    ):
        (tools / name).write_text(f"{source}\n", encoding="utf-8")
    *found, stale = pyright_strict_violations(pyproject)
    assert found == [
        "[tool.pyright].typeCheckingMode is 'basic', not \"strict\"",
        "[tool.pyright].include leaves out armarius",
        *(
            f"remove {setting} from [tool.pyright]: everything included is checked "
            "strictly"
            for setting in (
                "strict = ['armarius/remote']",
                "ignore = ['armarius/store']",
                "strictListInference = False",
                "reportUnknownMemberType = False",
                "reportUnusedImport = 'warning'",
            )
        ),
        "remove pyrightconfig.json: pyright reads it over [tool.pyright]",
        *(
            f"tools/{name} turns checking down for the whole file"
            for name in (
                "after_code.py",
                "basic.py",
                "rule.py",
                "silent.py",
                "stub.pyi",
            )
        ),
        "unexpected [tool.pyright].exclude entry outside QUARANTINED: armarius/new_core",
    ]
    assert stale.startswith("stale QUARANTINED entry") and "gui/hall.py" in stale
    assert gone_from_quarantine(tmp_path) == sorted(QUARANTINED)


def test_the_app_starts_in_a_process_of_its_own():
    """The tests load the desktop's modules in an order of their own, which
    hides a loop among them that stops `main`."""
    started = subprocess.run(
        [
            sys.executable,
            "-c",
            "from PySide6.QtWidgets import QApplication\n"
            "from armarius.gui.app import main\n"
            "QApplication.exec = lambda _app: 0\n"
            "raise SystemExit(main())",
        ],
        check=False,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        env=os.environ | {"QT_QPA_PLATFORM": "offscreen"},
    )
    assert started.returncode == 0, started.stderr
