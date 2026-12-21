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
- DESIGN.md's package table lists exactly what is in `ars_magica_manager/`.
- No tracked doc calls the branch's work "v2", and the docs this branch
  wrote (`OWN_DOCS` and the ADRs from 0047 on) never call it a rewrite.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ADRS = REPO / "docs" / "adr"
DOCS = ("DESIGN.md", "CONTRIBUTING.md")
OWN_DOCS = (*DOCS, "docs/colour-vision.md")
PACKAGE = "ars_magica_manager"
FIRST_OWN_ADR = 47

PATH_TOKEN = re.compile(
    r"`((?:\.github|changelog\.d|data|docs|site|tests|tools|ars_magica_manager)/[\w./-]*)`"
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
