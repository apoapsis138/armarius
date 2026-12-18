"""The sourcebooks in play for each saga: the shared book list,
which entries are in play, the saga setting, and the pickers hiding the
rest."""

import ast
import operator
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any, TypeGuard, cast

import pytest

from ars_magica_manager import (
    catalog,
    choice_templates,
    grog_templates,
    saga_content,
    sourcebooks,
    traditions,
)
from ars_magica_manager.models import Saga, SagaSource
from ars_magica_manager.rules import childhood, creation_xp


def test_every_book_the_catalogs_cite_is_listed():
    cited: set[str] = set()
    for entries in (
        catalog.load_virtue_flaw_catalog(),
        catalog.load_lab_virtue_flaw_catalog(),
        catalog.load_covenant_boon_hook_catalog(),
        catalog.load_ability_catalog(),
        catalog.load_house_catalog(),
        catalog.load_lab_feature_catalog(),
        catalog.load_weapon_catalog(),
        catalog.load_armor_catalog(),
        catalog.load_armor_piece_catalog(),
        catalog.load_spell_catalog(),
    ):
        for entry in entries:
            cited |= sourcebooks.books_of(entry.source)
    assert cited <= set(sourcebooks.SOURCEBOOKS), cited - set(sourcebooks.SOURCEBOOKS)


def test_other_spellings_of_a_book_are_the_same_book():
    assert sourcebooks.books_of("ArM5; Covenants") == {"DE", "Covenants"}
    assert sourcebooks.books_of("HoHTL") == {"HoH:TL"}


def _offers(books: sourcebooks.ContentBooks) -> Callable[[str], bool]:
    return books.offers


def _applies(books: sourcebooks.RuleBooks) -> Callable[[str], bool]:
    return books.apply_to


@pytest.mark.parametrize(
    "kind, ask",
    [
        (sourcebooks.ContentBooks, _offers),
        (sourcebooks.RuleBooks, _applies),
    ],
)
def test_a_set_of_books_answers_its_own_question(
    kind: type[sourcebooks.ContentBooks | sourcebooks.RuleBooks],
    ask: Callable[..., Callable[[str], bool]],
):
    assert ask(kind.ALL)("RoP:F")
    assert ask(kind.ALL)("")
    assert not ask(kind.of("TMRE"))("RoP:F")
    assert ask(kind.of("TMRE"))("ArM5")
    assert ask(kind.of("TC&TC"))("RoP:F; TC&TC")
    assert ask(kind.of())("ArM5")
    assert ask(kind.of())("")


@pytest.mark.parametrize(
    "books", [sourcebooks.ContentBooks.of("A&A"), sourcebooks.RuleBooks.of("A&A")]
)
def test_a_set_of_books_is_asked_only_through_its_query(
    books: sourcebooks.ContentBooks | sourcebooks.RuleBooks,
):
    unchecked = cast(Any, books)
    with pytest.raises(TypeError):
        operator.contains(unchecked, "A&A")
    with pytest.raises(TypeError):
        iter(unchecked)


def test_each_getter_gives_its_own_kind_of_set():
    saga = Saga(id="s", name="S", books_in_play=["Covenants"])
    assert isinstance(sourcebooks.content_books(saga), sourcebooks.ContentBooks)
    assert isinstance(sourcebooks.rule_books(saga), sourcebooks.RuleBooks)


_BARE = {"in_play", "_in_play"}
_SEALED = {"ContentBooks", "RuleBooks"}


def _built_by_hand(node: ast.AST) -> TypeGuard[ast.Call]:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    return name in _SEALED


def _bare_uses(source: str) -> list[int]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if (
            _built_by_hand(node)
            or isinstance(node, ast.Attribute)
            and (
                node.attr == "_in_play"
                or node.attr == "_books"
                and not (isinstance(node.value, ast.Name) and node.value.id == "self")
                or (
                    node.attr == "in_play"
                    and isinstance(node.value, ast.Name)
                    and node.value.id == "sourcebooks"
                )
            )
            or isinstance(node, ast.ImportFrom)
            and any(
                (node.module or "").endswith("sourcebooks")
                and a.name in _BARE
                or a.name == "sourcebooks"
                and a.asname
                for a in node.names
            )
        ):
            found.append(node.lineno)
    return found


@pytest.mark.parametrize(
    "source",
    [
        "sourcebooks.in_play(s, b)",
        "sourcebooks._in_play(s, b)",
        "sb._in_play(s, b)",
        "from .. import sourcebooks as sb",
        "from ..sourcebooks import _in_play",
        "sourcebooks.RuleBooks(None)",
        "ContentBooks(frozenset())",
        "books._books",
    ],
)
def test_the_guard_sees_each_way_round_the_door(source: str):
    assert _bare_uses(source) == [1]


def test_the_guard_leaves_a_pages_own_books_alone():
    assert _bare_uses("self._books") == []


def test_only_sourcebooks_holds_the_bare_set_test():
    root = Path(sourcebooks.__file__).parent.parent
    paths = [
        *(root / "ars_magica_manager").rglob("*.py"),
        *(root / "tools").rglob("*.py"),
        root / "main.py",
    ]
    found = [
        f"{path.relative_to(root)}:{line}"
        for path in sorted(paths)
        if path.name != "sourcebooks.py"
        for line in _bare_uses(path.read_text(encoding="utf-8"))
    ]
    assert not found, found


def test_a_saga_has_every_book_until_narrowed():
    saga = Saga(id="s", name="S")
    for unnarrowed in (saga, None):
        assert sourcebooks.content_books(unnarrowed) is sourcebooks.ContentBooks.ALL
        assert sourcebooks.rule_books(unnarrowed) is sourcebooks.RuleBooks.ALL
    assert Saga.from_dict({"id": "s", "name": "S"}).books_in_play is None  # old save
    saga.books_in_play = ["Covenants"]
    assert sourcebooks.content_books(saga) == sourcebooks.ContentBooks.of("Covenants")
    assert sourcebooks.rule_books(saga) == sourcebooks.RuleBooks.of("Covenants")


def _sagas() -> list[Saga | None]:
    def saga(books: list[str] | None) -> Saga:
        made = Saga(id="s", name="S", books_in_play=books)
        made.sources = [SagaSource(abbreviation="HR", title="House rules")]
        return made

    return [
        None,
        saga(None),
        saga([]),
        saga(["Covenants", "RoP:F"]),
        saga(["HR"]),
        saga([*sourcebooks.SUPPLEMENTS]),
    ]


@pytest.mark.parametrize("saga", _sagas())
def test_a_books_content_and_its_rules_give_the_same_answer_today(saga: Saga | None):
    for source in (
        *sourcebooks.SOURCEBOOKS,
        *sourcebooks.saga_sources(saga),
        "ArM5",
        "",
        "RoP:F; TC&TC",
    ):
        offered = sourcebooks.content_offered(saga, source)
        assert offered == sourcebooks.rules_apply(saga, source), source


def test_the_two_questions_follow_the_books_in_play():
    saga = Saga(id="s", name="S", books_in_play=["Covenants"])
    assert sourcebooks.content_offered(saga, "Covenants")
    assert sourcebooks.rules_apply(saga, "Covenants")
    assert not sourcebooks.content_offered(saga, "RoP:F")
    assert not sourcebooks.rules_apply(saga, "RoP:F")
    assert sourcebooks.rules_apply(saga, "DE")
    assert sourcebooks.content_offered(None, "RoP:F")


@pytest.mark.parametrize("books", [None, ["Covenants", "RoP:F"]])
def test_a_content_only_book_is_offered_and_its_rules_do_not_apply(
    books: list[str] | None,
):
    saga = Saga(id="s", name="S", books_in_play=books, content_only=["RoP:F"])
    assert sourcebooks.content_offered(saga, "RoP:F")
    assert not sourcebooks.rules_apply(saga, "RoP:F")
    assert sourcebooks.rules_apply(saga, "Covenants")
    assert sourcebooks.rules_apply(saga, "DE")
    assert sourcebooks.rules_apply(saga, "RoP:F; Covenants")
    assert sourcebooks.rules_apply(saga, "RoP:F; RoP:I") == (books is None)


@pytest.mark.parametrize("books", [None, ["Covenants", "RoP:F"]])
def test_a_content_only_book_offers_only_its_listed_content(books: list[str] | None):
    saga = Saga(id="s", name="S", books_in_play=books, content_only=["RoP:F"])
    assert sourcebooks.content_offered(saga, "RoP:F")
    assert not sourcebooks.content_offered(saga, "RoP:F", listed=False)
    assert sourcebooks.content_offered(saga, "Covenants", listed=False)
    assert sourcebooks.content_offered(saga, "DE", listed=False)


def test_a_content_only_book_offers_no_templates_saints_or_childhoods():
    every = [*sourcebooks.SUPPLEMENTS]
    whole = Saga(id="s", name="S", books_in_play=every)
    listed = Saga(id="s", name="S", books_in_play=every, content_only=every)
    assert grog_templates.in_play(whole) and not grog_templates.in_play(listed)
    assert choice_templates.templates(whole, "grog")
    assert not [t for t in choice_templates.templates(listed, "grog") if t.book != "DE"]
    assert len(creation_xp.childhoods_in_play(listed)) < len(
        creation_xp.childhoods_in_play(whole)
    )


def test_content_only_leaves_a_book_it_does_not_name_in_play_with_every_book():
    saga = Saga(id="s", name="S", content_only=["RoP:F"])
    assert sourcebooks.rules_apply(saga, "A pack's own book")
    assert sourcebooks.content_offered(saga, "A pack's own book", listed=False)
    assert not sourcebooks.rules_apply(saga, "RoP:F")


def test_content_only_in_an_old_save_is_empty():
    assert Saga.from_dict({"id": "s", "name": "S"}).content_only == []


@pytest.mark.parametrize("books", [None, ["Covenants", "HR"]])
def test_an_old_save_loads_with_the_same_books_in_play(books: list[str] | None):
    old = {"id": "s", "name": "S", "books_in_play": books}
    saga = Saga.from_dict(old)
    assert (saga.books_in_play, saga.content_only, saga.pack_books) == (books, [], {})
    again = Saga.from_dict(asdict(saga))
    assert (again.books_in_play, again.content_only) == (books, [])


def _core_content(
    saga: Saga | None, *, listed: bool = True
) -> sourcebooks.ContentBooks:
    return sourcebooks.ContentBooks.of(sourcebooks.CORE)


def _core_rules(saga: Saga | None) -> sourcebooks.RuleBooks:
    return sourcebooks.RuleBooks.of(sourcebooks.CORE)


def _supplement_traditions(saga: Saga) -> list[str]:
    return [
        t.id
        for t in traditions.in_play(saga)
        if sourcebooks.CORE not in sourcebooks.books_of(t.source)
    ]


def test_a_caller_that_offers_content_asks_the_content_question(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = Saga(id="s", name="S")
    monkeypatch.setattr(sourcebooks, "content_books", _core_content)
    assert not grog_templates.in_play(saga)
    assert childhood.in_play(saga)
    assert _supplement_traditions(saga)
    assert saga_content.is_in_play(saga, "Grogs")


def test_a_caller_that_applies_a_rule_asks_the_rule_question(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = Saga(id="s", name="S")
    monkeypatch.setattr(sourcebooks, "rule_books", _core_rules)
    assert grog_templates.in_play(saga)
    assert not childhood.in_play(saga)
    assert not _supplement_traditions(saga)
    assert saga_content.is_in_play(saga, "App")


def test_choosing_every_supplement_stores_every_book():
    assert sourcebooks.normalized(sourcebooks.SUPPLEMENTS) is None
    assert sourcebooks.normalized(["TMRE", "App"]) == ["App", "TMRE"]
    assert sourcebooks.normalized([]) == []


def test_summary():
    assert sourcebooks.summary(None) == "All books"
    assert sourcebooks.summary([]) == "Core book only"
    assert sourcebooks.summary(["App"]) == "Core book + 1 supplement"
    assert (
        sourcebooks.summary(["App", "HR"], ["HR"])
        == "Core book + 1 supplement + 1 saga source"
    )
