"""Save light and dark offscreen pictures of named pages of the fixture saga.

    uv run python -m tools.page_pictures --out .venv/tmp/shots
    uv run python -m tools.page_pictures --out .venv/tmp/shots character:mag1 character:creating
    uv run python -m tools.page_pictures --out .venv/tmp/shots --folded character:mag1
    uv run python -m tools.page_pictures --out .venv/tmp/shots --before character:mag1

Page specs:
- `shelf`: the Sagas list.
- `saga`: the fixture saga's page (`Matrix`).
- `character` or `character:<id>` or `character:<id>:<chapter>`: a character's
  sheet (defaults to `mag1`, Leandro), optionally turned to a named chapter.

With `--before`, matching 5.4.0 pictures are also saved from git tag `v5.4.0`
using a temporary extracted copy, leaving the checkout untouched.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
os.environ["ARMARIUS_MOTION"] = "off"
os.environ["ARMARIUS_SOUNDS"] = "off"
os.environ["ARMARIUS_UPDATES"] = "off"

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from PySide6.QtWidgets import QApplication

from armarius import paths
from armarius.gui import pictures
from armarius.gui.style import liveries
from armarius.gui.widgets import codex_of
from armarius.gui.window import MainWindow
from tools import fixture_saga

#: Pages captured when none are named on the command line.
DEFAULT_PAGES = ("shelf", "saga", "character:mag1", "character:creating")
#: Default character id for a bare `character` spec.
DEFAULT_CHARACTER = "mag1"
#: Git tag whose 5.x screens supply `--before` pictures.
BEFORE_TAG = "v5.4.0"
#: Default output size in pixels.
DEFAULT_SIZE = (1280, 720)
#: Current-sheet chapter titles that map to differently named 5.4.0 chapters.
V5_CHAPTER_ALIASES: dict[str, str] = {
    "virtues and flaws": "Virtues & Flaws",
    "spells": "Hermetic Magic",
}


@dataclass(frozen=True, slots=True)
class PageSpec:
    """One named page of the fixture saga to open and capture."""

    kind: str
    record_id: str = ""
    chapter: str = ""

    @property
    def slug(self) -> str:
        parts = [self.kind]
        if self.record_id:
            parts.append(self.record_id)
        if self.chapter:
            parts.append(re.sub(r"[^a-z0-9]+", "-", self.chapter.casefold()).strip("-"))
        return "-".join(parts)


def parse_page(spec: str) -> PageSpec:
    """Parse one page spec (`shelf`, `saga`, or `character[:id[:chapter]]`)."""
    parts = spec.split(":", 2)
    kind = parts[0].strip()
    if kind in ("shelf", "saga") and len(parts) == 1:
        return PageSpec(kind=kind)
    if kind == "character":
        record_id = (
            parts[1].strip()
            if len(parts) > 1 and parts[1].strip()
            else DEFAULT_CHARACTER
        )
        chapter = parts[2].strip() if len(parts) > 2 else ""
        return PageSpec(kind="character", record_id=record_id, chapter=chapter)
    raise ValueError(
        f"unknown page {spec!r}; use shelf, saga, or character[:id[:chapter]]"
    )


def parse_size(text: str) -> tuple[int, int]:
    """Parse `WxH` into positive `(width, height)`."""
    width_s, sep, height_s = text.lower().partition("x")
    if not sep or not width_s.isdigit() or not height_s.isdigit():
        raise ValueError(f"size must be WxH, not {text!r}")
    width, height = int(width_s), int(height_s)
    if width < 320 or height < 240:
        raise ValueError(f"size {text!r} is too small")
    return width, height


def resolve_v5_chapter(chapter: str, chapters: Sequence[str]) -> str:
    """Match a requested chapter name against 5.4.0's `chapters`, resolving
    known renames (`V5_CHAPTER_ALIASES`), or raise ValueError."""
    if chapter in chapters:
        return chapter
    folded = chapter.casefold()
    alias = V5_CHAPTER_ALIASES.get(folded)
    if alias is not None and alias in chapters:
        return alias
    for candidate in chapters:
        if candidate.casefold() == folded:
            return candidate
    raise ValueError(
        f"5.4.0 has no chapter {chapter!r} (available: {', '.join(chapters)})"
    )


def _open_page(
    window: MainWindow, saga_path: Path, page: PageSpec, *, folded: bool
) -> None:
    if page.kind == "shelf":
        window.open_saga(saga_path)
        window.back()
        return
    window.open_saga(saga_path)
    if page.kind == "saga":
        return
    window.open_character(page.record_id)
    if window.crumb_names()[-1] == fixture_saga.INFO.name:
        raise ValueError(f"no fixture character has id {page.record_id!r}")
    codex = codex_of(window.page())
    if codex is not None:
        if page.chapter and not codex.open_chapter(page.chapter):
            raise ValueError(
                f"character {page.record_id!r} has no chapter {page.chapter!r}"
            )
        codex.inspector_pane.set_collapsed(folded)


def _flush() -> None:
    for _ in range(8):
        QApplication.processEvents()


def shoot_current(
    pages: Sequence[PageSpec],
    out: Path,
    *,
    theme: str = "Scriptorum",
    size: tuple[int, int] = DEFAULT_SIZE,
    folded: bool = False,
    fmt: str = "webp",
) -> list[Path]:
    """Render each `page` in light and dark `theme` offscreen into `out`."""
    if liveries.named(theme) is None:
        raise ValueError(f"unknown theme {theme!r}")
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        app = QApplication([])
    pictures.register_fonts()
    saved: list[Path] = []
    previous_data = os.environ.get(paths.ENV_VAR)
    with tempfile.TemporaryDirectory(prefix="armarius-shots-") as tmp:
        os.environ[paths.ENV_VAR] = tmp
        try:
            sagas_dir = paths.sagas_dir()
            sagas_dir.mkdir(parents=True, exist_ok=True)
            saga_path = sagas_dir / f"{fixture_saga.INFO.name}.armarius"
            fixture_saga.build(saga_path)
            window = MainWindow()
            try:
                window.resize(*size)
                window.show()
                for dark, mode in ((False, "light"), (True, "dark")):
                    window.choose_theme(theme, dark)
                    for page in pages:
                        _open_page(window, saga_path, page, folded=folded)
                        _flush()
                        suffix = "-folded" if folded else ""
                        target = out / f"{page.slug}{suffix}-{mode}.{fmt}"
                        if not window.grab().save(str(target)):
                            raise OSError(f"could not save {target}")
                        saved.append(target)
            finally:
                window.close()
        finally:
            if previous_data is None:
                os.environ.pop(paths.ENV_VAR, None)
            else:
                os.environ[paths.ENV_VAR] = previous_data
    return saved


_BEFORE_RUNNER = """\
import json, os, sys, tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
os.environ["ARMARIUS_MOTION"] = "off"
os.environ["ARMARIUS_SOUNDS"] = "off"
os.environ["ARMARIUS_UPDATES"] = "off"

repo = Path(sys.argv[1])
out = Path(sys.argv[2])
theme = sys.argv[3]
width, height = int(sys.argv[4]), int(sys.argv[5])
folded = sys.argv[6] == "1"
fmt = sys.argv[7]
specs = json.loads(sys.argv[8])
aliases = json.loads(sys.argv[9])

sys.path.insert(0, str(repo))
sys.path.insert(0, str(repo / "tests"))

from PySide6.QtWidgets import QApplication
from ars_magica_manager import paths, storage
from ars_magica_manager.gui import pictures, themes
from ars_magica_manager.gui.window import SHELF, MainWindow, Place, dress_application
from ars_magica_manager.models import Character
import sagas as v5_sagas

def resolve_chapter(wanted, available):
    if wanted in available:
        return wanted
    folded_name = wanted.casefold()
    mapped = aliases.get(folded_name)
    if mapped is not None and mapped in available:
        return mapped
    for candidate in available:
        if candidate.casefold() == folded_name:
            return candidate
    raise ValueError(
        f"5.4.0 has no chapter {wanted!r} (available: {', '.join(available)})"
    )

chosen = themes.liveries.named(theme)
if chosen is None:
    raise ValueError(f"unknown 5.4.0 theme {theme!r}")

app = QApplication.instance() or QApplication([])
pictures.register_fonts()
with tempfile.TemporaryDirectory(prefix="armarius-before-") as tmp:
    paths.use_data_dir(Path(tmp))
    try:
        storage.sagas_dir().mkdir(parents=True, exist_ok=True)
        built = v5_sagas.place_saga()
        if any(
            item[0] == "character" and item[1] == "creating" for item in specs
        ) and not any(c.id == "creating" for c in built.characters):
            built.characters.append(
                Character(
                    id="creating",
                    name="Jocosa",
                    type="companion",
                    covenant_id=built.covenants[0].id if built.covenants else None,
                    in_creation=True,
                )
            )
        storage.save_saga(built)
        by_id = {c.id: c for c in built.characters}
        for dark, mode in ((False, "light"), (True, "dark")):
            p = chosen.palette_for(dark)
            themes.remember_theme(chosen, dark)
            dress_application(app, p)
            window = MainWindow(saga_ids=[built.id])
            try:
                window.resize(width, height)
                window.show()
                for item in specs:
                    kind, rec_id, chapter, slug = item
                    if kind == "shelf":
                        window.go([Place(SHELF)])
                    elif kind == "saga":
                        window.open_saga(built.id)
                    else:
                        if rec_id not in by_id:
                            raise ValueError(
                                f"no 5.4.0 fixture character has id {rec_id!r}"
                            )
                        window.open_saga(built.id)
                        if by_id[rec_id].in_creation and chapter.casefold() in (
                            "",
                            "creation",
                        ):
                            window.open_worksheet(rec_id)
                            chapter = ""
                        else:
                            window.show_character(rec_id)
                        if not window.trail or window.trail[-1].id != rec_id:
                            raise ValueError(
                                f"5.4.0 did not open character {rec_id!r}"
                            )
                        codex = getattr(window.page(), "codex", None)
                        if codex is not None:
                            if chapter:
                                target_chapter = resolve_chapter(
                                    chapter, codex.chapters()
                                )
                                codex.open_chapter(target_chapter)
                            codex.inspector_pane.set_collapsed(folded)
                        elif chapter:
                            raise ValueError(
                                f"5.4.0 character {rec_id!r} has no chapter rail for {chapter!r}"
                            )
                    for _ in range(8):
                        QApplication.processEvents()
                    suffix = "-folded" if folded else ""
                    target = out / f"{slug}{suffix}-before-{mode}.{fmt}"
                    if not window.grab().save(str(target)):
                        raise OSError(f"could not save {target}")
                    print(target)
            finally:
                window.close()
    finally:
        paths.use_data_dir(None)
"""


def shoot_before(
    pages: Sequence[PageSpec],
    out: Path,
    *,
    tag: str = BEFORE_TAG,
    theme: str = "Scriptorum",
    size: tuple[int, int] = DEFAULT_SIZE,
    folded: bool = False,
    fmt: str = "webp",
) -> list[Path]:
    """Extract `tag` (5.4.0) to a temporary directory and capture matching
    light and dark before pictures into `out`."""
    repo = Path(__file__).resolve().parent.parent
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="armarius-v5-") as tmp:
        root = Path(tmp)
        archive = root / "v5.tar"
        subprocess.run(
            ["git", "-C", str(repo), "archive", "-o", str(archive), tag],
            check=True,
            capture_output=True,
            text=True,
        )
        extracted = root / "src"
        extracted.mkdir()
        with tarfile.open(archive) as tar:
            tar.extractall(extracted, filter="data")
        payload = json.dumps([[p.kind, p.record_id, p.chapter, p.slug] for p in pages])
        aliases = json.dumps(V5_CHAPTER_ALIASES)
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                _BEFORE_RUNNER,
                str(extracted),
                str(out),
                theme,
                str(size[0]),
                str(size[1]),
                "1" if folded else "0",
                fmt,
                payload,
                aliases,
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    return [Path(line) for line in result.stdout.splitlines() if line.strip()]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Save light and dark offscreen pictures of fixture-saga pages."
    )
    parser.add_argument(
        "pages",
        nargs="*",
        default=list(DEFAULT_PAGES),
        help="shelf, saga, or character[:id[:chapter]]",
    )
    parser.add_argument("--out", type=Path, required=True, help="output folder")
    parser.add_argument("--theme", default="Scriptorum", help="theme name")
    parser.add_argument("--size", default="1280x720", help="window WxH in pixels")
    parser.add_argument(
        "--folded", action="store_true", help="fold the Inspector to its strip"
    )
    parser.add_argument(
        "--format", choices=("webp", "png"), default="webp", help="image format"
    )
    parser.add_argument(
        "--before",
        action="store_true",
        help=f"also capture matching {BEFORE_TAG} pictures",
    )
    args = parser.parse_args(argv)
    try:
        parsed = [parse_page(spec) for spec in args.pages]
        size = parse_size(args.size)
        written = shoot_current(
            parsed,
            args.out,
            theme=args.theme,
            size=size,
            folded=args.folded,
            fmt=args.format,
        )
        if args.before:
            written += shoot_before(
                parsed,
                args.out,
                theme=args.theme,
                size=size,
                folded=args.folded,
                fmt=args.format,
            )
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or error.stdout or str(error)).strip()
        print(f"Pictures were not saved: {detail}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"Pictures were not saved: {error}", file=sys.stderr)
        return 1
    for path in written:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
