"""A character's printed sheet, for paper or a Markdown file: what is asked
before one is written, and the sheet itself, read in one snapshot as the
copy's reader may have it and laid out by `print_layout`."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final, NotRequired, Required, TypedDict, cast

from ..catalog import Catalog, Spell
from ..print_layout import (
    A4,
    FULL_RECORD,
    HOUSE_COLOURS,
    LETTER,
    PLAY_SHEET,
    PLAYER_COPY,
    STORYGUIDE_COPY,
    Copy,
    Document,
    KnownSpell,
    Paper,
    PrintedCharacter,
    PrintOptions,
    SheetKind,
    character_document,
)
from ..records import Character, TakenEntry
from ..rules import (
    casting_score,
    casting_total,
    encumbrance_total,
    size_total,
    soak_total,
)
from ..seats import SeenCharacter, Viewer, readable
from ..store import SagaReads
from ..style.palettes import LIGHT_AND_DARK
from .creation import characters_by_name
from .description import OUT_OF_PLAY, UNKNOWN
from .forms import Answer, Asked, Choice, FormRequest, Question
from .sheet import SeenContext
from .spell_focus import MARK, SpellFocus, counted, spell_focus
from .subject import character_read
from .views import character_sheet

type _Answers = Mapping[str, Answer]

_THEMED, _WHITE = "textured", "white"


class _Picks(TypedDict):
    """The print form's answers, each one of its question's choices."""

    paper: NotRequired[Paper]
    background: NotRequired[str]
    copy: NotRequired[Copy]
    sheet: Required[SheetKind]
    theme: NotRequired[str]


def _pick(
    key: str, label: str, now: str, *choices: tuple[str, str], note: str = ""
) -> Question:
    made = tuple(Choice(value=value, label=words) for value, words in choices)
    return Question(key=key, label=label, kind="pick", now=now, choices=made, note=note)


_COPY: Final = _pick(
    "copy",
    "Copy",
    PLAYER_COPY,
    (PLAYER_COPY, "Player copy: what the players may read"),
    (STORYGUIDE_COPY, "Storyguide copy: everything, Secrets too"),
    note="A Player copy leaves off unrevealed Secrets.",
)
_SHEET: Final = _pick(
    "sheet",
    "Sheet",
    FULL_RECORD,
    (PLAY_SHEET, "Play sheet: a page or two to play from"),
    (FULL_RECORD, "Full record: everything, story and all"),
)
_ON_PAPER: Final = (
    _pick(
        "paper",
        "Paper size",
        LETTER,
        (LETTER, "US Letter"),
        (A4, "A4"),
        note="US Letter, or A4 outside North America.",
    ),
    _pick(
        "theme",
        "Theme",
        HOUSE_COLOURS,
        (HOUSE_COLOURS, "Each in its House's colours"),
        *((name, name) for name in LIGHT_AND_DARK),
        note="House colours: a magus, their lab and familiar in their House's "
        "theme; anything else in Scriptorum.",
    ),
    _pick(
        "background",
        "Background",
        _THEMED,
        (_THEMED, "The theme's paper (a dark one takes a lot of ink)"),
        (_WHITE, "Plain white, to save ink"),
        note="On plain white a dark theme prints in light colours.",
    ),
)


def _asked(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    kept: object,
    *more: Question,
) -> tuple[str, tuple[Question, ...]] | None:
    """The character's name, and what is asked of `viewer` before their sheet
    is written; None if there is none `viewer` may read."""
    found = character_read(saga, viewer, character_id, catalog)
    if found is None:
        return None
    context, _ = found
    runs = context.standing == "storyguide"
    return context.character.name, _questions(kept, *more, asks_copy=runs)


def _questions(kept: object, *more: Question, asks_copy: bool) -> tuple[Question, ...]:
    """Each question, starting from the answer `kept` from the last time. The
    copy, asked only of a storyguide, never does, so nothing secret goes out by
    accident."""
    last: _Answers = {}
    if isinstance(kept, dict):
        last = cast("_Answers", kept)
    asked = tuple(
        replace(question, now=last[question.key])
        if question.key in last and question.fits(last[question.key])
        else question
        for question in (_SHEET, *more)
    )
    return (*((_COPY,) if asks_copy else ()), *asked)


def _options(answers: _Answers) -> PrintOptions:
    said = cast("_Picks", answers)
    return PrintOptions(
        paper=said.get("paper", LETTER),
        textured=said.get("background") != _WHITE,
        copy=said.get("copy", PLAYER_COPY),
        sheet=said["sheet"],
        theme=said.get("theme", HOUSE_COLOURS),
    )


def file_stem(name: str) -> str:
    """`name` as a file's, without the characters Windows refuses in one or
    drops from its end."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", name).strip(" .") or "Untitled"


@dataclass(frozen=True, slots=True, kw_only=True)
class PrintForm:
    character_id: str
    #: The answers given the last time, as the app's settings have them.
    kept: object = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[PrintOptions] | None:
        about = self.character_id, catalog, self.kept
        if (found := _asked(saga, viewer, *about, *_ON_PAPER)) is None:
            return None
        return _print_request(found[1])


@dataclass(frozen=True, slots=True, kw_only=True)
class PrintTroupeForm:
    #: The answers given the last time, as the app's settings have them.
    kept: object = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[PrintOptions] | None:
        """None if `viewer` knows of nobody who has a player."""
        if not (troupe := _troupe(saga, viewer)):
            return None
        runs = any(each.standing == "storyguide" for each in troupe)
        return _print_request(_questions(self.kept, *_ON_PAPER, asks_copy=runs))


def _print_request(questions: tuple[Question, ...]) -> FormRequest[PrintOptions]:
    return FormRequest(
        title="Print to PDF",
        confirm="Next",
        asks=lambda _: Asked(questions=questions),
        build=_options,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkdownFile:
    path: Path
    options: PrintOptions


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkdownForm:
    character_id: str
    #: Where the file goes unless another folder is typed.
    folder: Path
    kept: object = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[MarkdownFile] | None:
        about = self.character_id, catalog, self.kept
        if (found := _asked(saga, viewer, *about)) is None:
            return None
        name, questions = found
        file = Question(
            key="file",
            label="File",
            kind="text",
            now=str(self.folder / f"{file_stem(name)}.md"),
            note="A Markdown file: any text editor, wiki or notes app reads it.",
        )

        def asks(given: _Answers) -> Asked:
            asked = (*questions, file)
            path = self._path(str(given.get("file", file.now)))
            if isinstance(path, str):
                return Asked(questions=asked, problem=path)
            if path.exists():
                replaces = f"{path.name} exists: it will be replaced."
                return Asked(questions=asked, advice=replaces)
            return Asked(questions=asked, says=f"Writes {path}")

        def build(answers: _Answers) -> MarkdownFile:
            path = self._path(str(answers["file"]))
            if isinstance(path, str):
                raise ValueError(path)
            return MarkdownFile(path=path, options=_options(answers))

        title = f"Export {name} as Markdown"
        return FormRequest(title=title, confirm="Export", asks=asks, build=build)

    def _path(self, typed: str) -> Path | str:
        """The file `typed` names, or what is wrong with it."""
        typed = typed.strip().strip('"').strip()
        if not typed:
            return "Give the file to write."
        path = self.folder / os.path.expanduser(typed)
        written = path
        if path.suffix.lower() != ".md":
            written = path.parent / f"{path.name}.md"
        ends = re.split(r"[\\/]", typed)[-1]
        if ends in ("", ".", "..") or path.is_dir() or written.is_dir():
            return "That is a folder: add a file name."
        return written


def printed_sheet(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    options: PrintOptions,
) -> Document | None:
    """The sheet of the character with that id, as `options` has it; None if
    there is none `viewer` may read. A Storyguide copy holds what `viewer`
    may read, so only the character's storyguide has more on it."""
    for_players = options.copy != STORYGUIDE_COPY
    with saga.snapshot():
        sheet = character_sheet(
            saga,
            viewer,
            character_id,
            catalog,
            for_players=for_players,
            # The page stacks by what it prints of each.
            stacks=False,
        )
        found = character_read(
            saga, viewer, character_id, catalog, for_players=for_players
        )
    if sheet is None or found is None:
        return None
    context, _ = found
    rules = context.rules
    casts = any(section.key == "spells" for section in sheet.sections)
    known = context.character.spells if casts else ()
    focus = spell_focus(rules)
    spells = tuple(_known_spell(context, held, focus) for held in known)
    printed = PrintedCharacter(
        sheet=sheet,
        spells=spells,
        marked=focus.beneath
        if focus and any(MARK in each.casting_total for each in spells)
        else "",
        size=size_total(rules).total,
        soak=soak_total(rules).total,
        encumbrance=encumbrance_total(rules).total,
    )
    return character_document(printed, options)


def has_player(who: SeenCharacter) -> bool:
    """Whether the character is a player's: their sheet names one, or a Remote
    seat or the whole troupe plays them."""
    return bool(who.character.player_name.strip() or who.character.owner)


def _troupe(saga: SagaReads, viewer: Viewer) -> list[SeenCharacter]:
    """Everyone `viewer` knows of who has a player, as The Troupe lists them."""
    characters = readable(saga, Character, viewer)
    read = characters_by_name(characters, viewer, {each.id for each in characters})
    return [each for each in read if has_player(each)]


def printed_troupe(
    saga: SagaReads, viewer: Viewer, catalog: Catalog, options: PrintOptions
) -> tuple[Document, ...]:
    """The sheet of each character who has a player, as `printed_sheet` has it,
    in the order The Troupe lists them."""
    with saga.snapshot():
        sheets = [
            printed_sheet(saga, viewer, each.character.id, catalog, options)
            for each in _troupe(saga, viewer)
        ]
    return tuple(sheet for sheet in sheets if sheet is not None)


def _known_spell(
    context: SeenContext, held: TakenEntry, focus: SpellFocus | None
) -> KnownSpell:
    catalog, rules = context.catalog, context.rules
    spell, name = catalog.get(held.id), catalog.label(held)
    if not isinstance(spell, Spell):
        out = catalog.set_aside(held.id)
        return KnownSpell(name=name, note=OUT_OF_PLAY if out else UNKNOWN)
    within = held.within_focus and focus is not None
    score = casting_score(rules, spell, within_focus=within)
    total = counted(casting_total(rules, score).total, within=within)
    return KnownSpell(name=name, spell=spell, casting_total=total)
