"""The docs say what holds them, and say it where a check can see it.

- An ADR is `docs/adr/NNNN-slug.md`, numbered from 0001 without a gap or a
  repeat.
- An ADR replaced whole says so in one standard line, the first under its
  title, `Status: Superseded by [ADR nnnn](nnnn-slug.md)`, linking the file
  of a later ADR, with `status: superseded` in its front matter. Readers
  skip an ADR by that line, so a replaced ADR without it reads as current.
  A part replaced ("Superseded in part by") leaves the ADR current.
- DESIGN.md and CONTRIBUTING.md point at checks instead of restating them,
  so every repo path they name in backticks exists, and every pointer in a
  tracked file to one of their headings (the doc's name, a comma and the
  heading in double quotes, or DESIGN's section number) names a heading
  that exists.
- DESIGN.md's package table lists exactly what is in `armarius/`.
- No tracked doc calls the branch's work "v2", and the docs this branch
  wrote (`OWN_DOCS` and the ADRs from 0047 on) never call it a rewrite.
- Every `tests/<file>.py::<test>` node id cited in `docs/threat-model-*.md`
  resolves via AST to a real `test_*` function or method in that file, and
  every built or implemented control row cites at least one such node id.
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ADRS = REPO / "docs" / "adr"
DOCS = ("DESIGN.md", "CONTRIBUTING.md")
OWN_DOCS = (*DOCS, "docs/colour-vision.md")
PACKAGE = "armarius"
FIRST_OWN_ADR = 47

PATH_TOKEN = re.compile(
    r"`((?:\.github|changelog\.d|data|docs|site|tests|tools|armarius)/[\w./-]*)`"
)
SECTION_POINTER = re.compile(r"\b(CONTRIBUTING|DESIGN)\.md, \"([^\"]+)\"")
NUMBERED_POINTER = re.compile(r"\bDESIGN\.md section (\d+)\b")
HEADING = re.compile(r"^#+ (?:\d+\. )?(.+?)\s*$", re.MULTILINE)
NUMBERED_HEADING = re.compile(r"^## (\d+)\. ", re.MULTILINE)
TABLE_NAME = re.compile(r"^\| `([\w.]+/?)`")
WORKING_NAME = re.compile(r"\bv2\b", re.IGNORECASE)
REWRITE = re.compile(r"\brewrit", re.IGNORECASE)
POINTER_SUFFIXES = {".py", ".md", ".yml", ".yaml", ".toml", ".txt"}

ADR_NAME = re.compile(r"^(\d{4})-[a-z0-9-]+\.md$")
STATUS_LINE = re.compile(
    r"^Status: Superseded by \[ADR (\d{4})\]\((\d{4}-[a-z0-9-]+\.md)\)"
)
TITLE = re.compile(r"^# ")
LOOSE_SUPERSEDED = re.compile(r"^(Status: )?Superseded by\b")
FRONT_STATUS = re.compile(r"\A---\nstatus: ([^\n]*)\n---\n", re.MULTILINE)

THREAT_MODEL_GLOB = "threat-model-*.md"
TEST_NODE_ID = re.compile(
    r"`(tests/[\w./-]+\.py)::([^`]*)`|(?<!`)(tests/[\w./-]+\.py)::([^\s`),;]*)"
)
BUILT_MARKER = re.compile(r"\(\s*(?:built|implemented)\b([^)]*)\)", re.IGNORECASE)
TABLE_SEPARATOR = re.compile(r"^:?-{3,}:?$")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")


def adr_violations(adrs: Path = ADRS) -> list[str]:
    """ADRs whose number, status line or front matter breaks the convention."""
    bad: list[str] = []
    files = sorted(adrs.glob("*.md"))
    numbers: list[int] = []
    for path in files:
        named = ADR_NAME.match(path.name)
        if not named:
            bad.append(f"{path.name}: not named NNNN-slug.md")
            continue
        numbers.append(int(named.group(1)))
    if numbers != list(range(1, len(numbers) + 1)):
        bad.append(f"numbers run {numbers[:1]}..{numbers[-1:]} with a gap or repeat")
    existing = {int(m.group(1)): p.name for p in files if (m := ADR_NAME.match(p.name))}
    for path in files:
        named = ADR_NAME.match(path.name)
        if not named:
            continue
        number = int(named.group(1))
        text = path.read_text(encoding="utf-8")
        front = FRONT_STATUS.match(text)
        superseded_by = None
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if not LOOSE_SUPERSEDED.match(line):
                continue
            standard = STATUS_LINE.match(line)
            if not standard:
                bad.append(
                    f"{path.name}: its Superseded line is not the standard Status line"
                )
                continue
            target, linked = int(standard.group(1)), standard.group(2)
            if existing.get(target, linked) != linked:
                bad.append(
                    f"{path.name}: links {linked}, not ADR {target:04d}'s file {existing[target]}"
                )
                continue
            if _first_under_title(lines) != index:
                bad.append(
                    f"{path.name}: its Status line is not the first line under its title"
                )
            superseded_by = target
        if superseded_by is not None:
            if superseded_by not in existing or superseded_by <= number:
                bad.append(
                    f"{path.name}: superseded by ADR {superseded_by:04d}, not a later ADR"
                )
            elif f"ADR {number:04d}" not in (adrs / existing[superseded_by]).read_text(
                encoding="utf-8"
            ):
                bad.append(
                    f"{existing[superseded_by]}: never names ADR {number:04d}, which it supersedes"
                )
            if not front or front.group(1) != "superseded":
                bad.append(
                    f"{path.name}: superseded, so its front matter says status: superseded"
                )
        elif front and front.group(1).startswith("superseded"):
            bad.append(f"{path.name}: front matter says superseded with no Status line")
    return bad


def _first_under_title(lines: list[str]) -> int | None:
    title = next((i for i, line in enumerate(lines) if TITLE.match(line)), None)
    if title is None:
        return None
    return next((i for i in range(title + 1, len(lines)) if lines[i].strip()), None)


def _superseded(path: Path) -> bool:
    return any(
        STATUS_LINE.match(line)
        for line in path.read_text(encoding="utf-8").splitlines()
    )


def _tracked(root: Path) -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    return [root / name for name in listed if Path(name).suffix in POINTER_SUFFIXES]


def pointer_violations(root: Path = REPO, files: list[Path] | None = None) -> list[str]:
    """Paths the docs name that are gone, and section pointers to no heading."""
    bad: list[str] = []
    headings: dict[str, set[str]] = {}
    numbered: set[str] = set()
    for doc in DOCS:
        text = (root / doc).read_text(encoding="utf-8")
        headings[doc.removesuffix(".md")] = set(HEADING.findall(text))
        if doc == "DESIGN.md":
            numbered = set(NUMBERED_HEADING.findall(text))
        for token in sorted(set(PATH_TOKEN.findall(text))):
            if not (root / token.rstrip("/")).exists():
                bad.append(f"{doc} names `{token}`, which doesn't exist")
    for path in files if files is not None else _tracked(root):
        if path.name == "CHANGELOG.md" or (
            path.parent.name == "adr" and _superseded(path)
        ):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        rel = path.relative_to(root).as_posix()
        for doc, heading in SECTION_POINTER.findall(text):
            if heading not in headings[doc]:
                bad.append(
                    f'{rel} points at {doc}.md, "{heading}", which has no such heading'
                )
        for number in NUMBERED_POINTER.findall(text):
            if number not in numbered:
                bad.append(
                    f"{rel} points at DESIGN.md section {number}, which doesn't exist"
                )
    return bad


def package_table_violations(root: Path = REPO) -> list[str]:
    """Differences between DESIGN.md's package table and the package's contents."""
    text = (root / "DESIGN.md").read_text(encoding="utf-8")
    listed = {m.group(1) for line in text.splitlines() if (m := TABLE_NAME.match(line))}
    actual = {
        f"{p.name}/" if p.is_dir() else p.name
        for p in (root / PACKAGE).iterdir()
        if not p.name.startswith("__") and (p.is_dir() or p.suffix == ".py")
    }
    return [
        f"DESIGN.md's package table lists `{n}`, not in {PACKAGE}/"
        for n in sorted(listed - actual)
    ] + [f"DESIGN.md's package table is missing `{n}`" for n in sorted(actual - listed)]


def working_name_violations(
    root: Path = REPO, docs: list[Path] | None = None
) -> list[str]:
    """ "v2" in any tracked doc, and "rewrite" in the docs the branch wrote."""
    own = {root / doc for doc in OWN_DOCS} | {
        p
        for p in (root / "docs" / "adr").glob("*.md")
        if (m := ADR_NAME.match(p.name)) and int(m.group(1)) >= FIRST_OWN_ADR
    }
    if docs is None:
        docs = [p for p in _tracked(root) if p.suffix == ".md"]
    bad: list[str] = []
    for path in docs:
        patterns = (WORKING_NAME, REWRITE) if path in own else (WORKING_NAME,)
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for pattern in patterns:
                if found := pattern.search(line):
                    bad.append(
                        f"{path.relative_to(root).as_posix()}:{number}: {found.group(0)!r}"
                    )
    return bad


def test_docs_point_at_what_exists():
    bad = pointer_violations()
    assert not bad, "Docs point at what isn't there:\n" + "\n".join(bad)


def test_design_package_table_matches_the_package():
    bad = package_table_violations()
    assert not bad, "\n".join(bad)


def test_own_docs_use_no_working_name():
    bad = working_name_violations()
    assert not bad, (
        "Say Armarius 6, 6.0.0 or `summer`, never a working name:\n" + "\n".join(bad)
    )


def _v5_docs(root: Path) -> None:
    (root / PACKAGE / "gui").mkdir(parents=True)
    (root / PACKAGE / "print_layout.py").write_text("", encoding="utf-8")
    (root / "DESIGN.md").write_text(
        "## 4. Data\n\n| Package | What lives there |\n| --- | --- |\n"
        "| `models/` | The dataclasses |\n| `gui/` | The desktop app |\n",
        encoding="utf-8",
    )
    (root / "CONTRIBUTING.md").write_text(
        "## Checks\n\n`tests/test_core_boundary.py` fails if a core module imports a UI library.\n"
        "The v" + "2 branch is new.\nIt is a rewrite.\n",
        encoding="utf-8",
    )
    (root / "docs").mkdir()
    (root / "docs" / "threat-model.md").write_text(
        "A seat rewriting a Handout is refused.\nThe v" + "2 seats are gone.\n",
        encoding="utf-8",
    )
    (root / "story_check.py").write_text(
        '"""A flaky test fails the check (CONTRIBUTING.md, "Checks").\n'
        'See CONTRIBUTING.md, "Code rules", and DESIGN.md section 5."""\n',
        encoding="utf-8",
    )
    (root / "docs" / "adr").mkdir()
    (root / "docs" / "adr" / "README.md").write_text("ADRs.\n", encoding="utf-8")


def test_doc_guards_catch_v5s_stale_docs(tmp_path: Path):
    _v5_docs(tmp_path)
    assert pointer_violations(tmp_path, [tmp_path / "story_check.py"]) == [
        "CONTRIBUTING.md names `tests/test_core_boundary.py`, which doesn't exist",
        'story_check.py points at CONTRIBUTING.md, "Code rules", which has no such heading',
        "story_check.py points at DESIGN.md section 5, which doesn't exist",
    ]
    assert package_table_violations(tmp_path) == [
        f"DESIGN.md's package table lists `models/`, not in {PACKAGE}/",
        "DESIGN.md's package table is missing `print_layout.py`",
    ]
    docs = [tmp_path / "CONTRIBUTING.md", tmp_path / "docs" / "threat-model.md"]
    assert working_name_violations(tmp_path, docs) == [
        "CONTRIBUTING.md:4: 'v2'",
        "CONTRIBUTING.md:5: 'rewrit'",
        "docs/threat-model.md:2: 'v2'",
    ]


def test_adrs_follow_the_status_convention():
    bad = adr_violations()
    assert not bad, "ADR convention (tests/test_docs.py docstring):\n" + "\n".join(bad)


def test_adr_guard_catches_v5s_unmarked_supersessions(tmp_path: Path):
    (tmp_path / "0001-one-core-two-front-ends.md").write_text(
        "# One core, two front-ends\n\nSuperseded by [ADR 0002](0002-seam.md):\nthe terminal is gone.\n",
        encoding="utf-8",
    )
    (tmp_path / "0002-seam.md").write_text(
        "---\nstatus: superseded by ADR 0036 (the terminal's screens are gone)\n---\n\n# Seam\n",
        encoding="utf-8",
    )
    (tmp_path / "0007-gap.md").write_text(
        "# After a gap\n\nReplaces ADR 0004 and ADR 0005.\n", encoding="utf-8"
    )
    (tmp_path / "0003-replaced.md").write_text(
        "---\nstatus: superseded\n---\n\n# Replaced\n\n"
        "Status: Superseded by [ADR 0007](0007-gap.md): the store changed.\n",
        encoding="utf-8",
    )
    (tmp_path / "0004-wrong-link.md").write_text(
        "# Wrong link\n\nStatus: Superseded by [ADR 0007](0007-missing.md).\n",
        encoding="utf-8",
    )
    (tmp_path / "0005-misplaced.md").write_text(
        "---\nstatus: superseded\n---\n\n# Misplaced\n\nThe decision.\n\n"
        "## Consequences\n\nStatus: Superseded by [ADR 0007](0007-gap.md).\n",
        encoding="utf-8",
    )
    assert adr_violations(tmp_path) == [
        "numbers run [1]..[7] with a gap or repeat",
        "0001-one-core-two-front-ends.md: its Superseded line is not the standard Status line",
        "0002-seam.md: front matter says superseded with no Status line",
        "0007-gap.md: never names ADR 0003, which it supersedes",
        "0004-wrong-link.md: links 0007-missing.md, not ADR 0007's file 0007-gap.md",
        "0005-misplaced.md: its Status line is not the first line under its title",
    ]


def _defined_tests(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in tree.body:
        if isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef)
        ) and node.name.startswith("test_"):
            found.add(node.name)
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(
                    item, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) and item.name.startswith("test_"):
                    found.add(f"{node.name}::{item.name}")
    return found


def _table_cells(line: str) -> list[str]:
    stripped = line.strip().removeprefix("|")
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in UNESCAPED_PIPE.split(stripped)]


def _is_separator_row(cells: list[str]) -> bool:
    return bool(cells) and all(TABLE_SEPARATOR.match(cell) for cell in cells)


def _control_column(header: list[str]) -> int | None:
    for i, cell in enumerate(header):
        if cell.lower() == "control":
            return i
    return None


def _iter_node_ids(text: str) -> list[tuple[str, str]]:
    return [
        (m.group(1), m.group(2)) if m.group(1) is not None else (m.group(3), m.group(4))
        for m in TEST_NODE_ID.finditer(text)
    ]


def _check_node_ids(
    root: Path,
    rel: str,
    lineno: int,
    line: str,
    cache: dict[Path, set[str]],
) -> list[str]:
    bad: list[str] = []
    for file_rel, node_part in _iter_node_ids(line):
        test_file = root / file_rel
        if not test_file.is_file():
            bad.append(
                f"{rel}:{lineno}: `{file_rel}::{node_part}` names a missing test file"
            )
            continue
        if test_file not in cache:
            cache[test_file] = _defined_tests(test_file)
        base_node = node_part.split("[", 1)[0]
        if base_node not in cache[test_file]:
            bad.append(
                f"{rel}:{lineno}: `{file_rel}::{node_part}` does not resolve to a test in {file_rel}"
            )
    return bad


def threat_model_citation_violations(root: Path = REPO) -> list[str]:
    """Unresolved `tests/...::test_...` citations and built control rows without one."""
    docs_dir = root / "docs"
    if not docs_dir.is_dir():
        return []
    bad: list[str] = []
    cache: dict[Path, set[str]] = {}
    for path in sorted(docs_dir.glob(THREAT_MODEL_GLOB)):
        rel = path.relative_to(root).as_posix()
        lines = path.read_text(encoding="utf-8").splitlines()
        control_col: int | None = None
        for index, line in enumerate(lines):
            lineno = index + 1
            bad.extend(_check_node_ids(root, rel, lineno, line, cache))
            if line.startswith("#"):
                control_col = None
                continue
            if not line.lstrip().startswith("|"):
                if line.strip():
                    control_col = None
                continue
            cells = _table_cells(line)
            next_line = lines[index + 1] if index + 1 < len(lines) else ""
            if next_line.lstrip().startswith("|") and _is_separator_row(
                _table_cells(next_line)
            ):
                control_col = _control_column(cells)
                continue
            if _is_separator_row(cells) or control_col is None:
                continue
            control_text = cells[control_col] if control_col < len(cells) else ""
            for marker in BUILT_MARKER.finditer(control_text):
                if not TEST_NODE_ID.search(marker.group(1)):
                    bad.append(
                        f"{rel}:{lineno}: built control row cites no `tests/<file>.py::test_...` node id"
                    )
                    break
    return bad


def test_threat_model_citations_resolve_and_built_rows_name_a_test():
    assert list((REPO / "docs").glob(THREAT_MODEL_GLOB)), "no threat-model docs found"
    bad = threat_model_citation_violations()
    assert not bad, "Threat-model citation violations:\n" + "\n".join(bad)


def test_threat_model_citation_guard(tmp_path: Path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_sample.py").write_text(
        "import pytest\n\n"
        "def helper_fn():\n    pass\n\n"
        "def test_sync():\n    pass\n\n"
        "async def test_async():\n    pass\n\n"
        "@pytest.mark.parametrize('x', [1, 2])\n"
        "def test_param(x):\n    pass\n\n"
        "class TestGroup:\n"
        "    def test_method(self):\n        pass\n",
        encoding="utf-8",
    )
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "threat-model-sample.md").write_text(
        "# Threat model: Sample\n\n"
        "Prose may mention `tests/test_sample.py` without a node id.\n\n"
        "| Actor | Notes |\n|---|---|\n"
        "| A | Mentioning built outside a control table is fine |\n\n"
        "## Threats and controls\n\n"
        "| Boundary | Threat | Risk | Control |\n"
        "|---|---|---|---|\n"
        "| B1 | Sync | High | Held (built: `tests/test_sample.py::test_sync`) |\n"
        "| B1 | Async | High | Held (built: `tests/test_sample.py::test_async`) |\n"
        "| B1 | Param | Medium | Held (built: `tests/test_sample.py::test_param[a b]`) |\n"
        "| B1 | Method | Medium | Held (implemented: `tests/test_sample.py::TestGroup::test_method`) |\n"
        "| B1 | Accepted | Low | Accepted (section 7); catalog is built again |\n"
        "| B1 | Unbuilt | Low | Not built yet |\n"
        "| B1 | Missing fn | High | Held (built: `tests/test_sample.py::test_missing`) |\n"
        "| B1 | Missing file | High | Held (built: `tests/test_gone.py::test_anything`) |\n"
        "| B1 | Helper | Low | Held (built: `tests/test_sample.py::helper_fn`) |\n"
        "| B1 | Spaced bad | High | Held (built: `tests/test_sample.py::test_sync`, `tests/test_sample.py::test_gone, x`) |\n"
        "| B1 | Unquoted bad | High | Held (built: `tests/test_sample.py::test_sync`, tests/test_sample.py::test_gone) |\n"
        "| B1 | Bare module | High | Held (built: `tests/test_sample.py`) |\n"
        "| B1 | Bare built | High | Held (built) |\n"
        "| B1 | Second bare | High | One (built: `tests/test_sample.py::test_sync`); two (built) |\n",
        encoding="utf-8",
    )
    assert threat_model_citation_violations(tmp_path) == [
        "docs/threat-model-sample.md:19: `tests/test_sample.py::test_missing` does not resolve to a test in tests/test_sample.py",
        "docs/threat-model-sample.md:20: `tests/test_gone.py::test_anything` names a missing test file",
        "docs/threat-model-sample.md:21: `tests/test_sample.py::helper_fn` does not resolve to a test in tests/test_sample.py",
        "docs/threat-model-sample.md:22: `tests/test_sample.py::test_gone, x` does not resolve to a test in tests/test_sample.py",
        "docs/threat-model-sample.md:23: `tests/test_sample.py::test_gone` does not resolve to a test in tests/test_sample.py",
        "docs/threat-model-sample.md:24: built control row cites no `tests/<file>.py::test_...` node id",
        "docs/threat-model-sample.md:25: built control row cites no `tests/<file>.py::test_...` node id",
        "docs/threat-model-sample.md:26: built control row cites no `tests/<file>.py::test_...` node id",
    ]
