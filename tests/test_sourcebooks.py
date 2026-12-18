"""The sourcebooks in play for each saga: the shared book list,
which entries are in play, the saga setting, and the pickers hiding the
rest."""

import pytest

from ars_magica_manager import (
    catalog,
    grog_templates,
    saga_content,
    sourcebooks,
    traditions,
)
from ars_magica_manager.models import Saga, SagaSource
from ars_magica_manager.rules import childhood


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


def test_in_play():
    assert sourcebooks.in_play("RoP:F", None)  # every book
    assert not sourcebooks.in_play("RoP:F", {"TMRE"})
    assert sourcebooks.in_play("RoP:F; TC&TC", {"TC&TC"})  # any of its books
    assert sourcebooks.in_play("ArM5", set())  # the core book, always
    assert sourcebooks.in_play("", set())  # no book: a user-made entry


def test_a_saga_has_every_book_until_narrowed():
    saga = Saga(id="s", name="S")
    assert sourcebooks.content_books(saga) is None
    assert sourcebooks.rule_books(saga) is None
    assert Saga.from_dict({"id": "s", "name": "S"}).books_in_play is None  # old save
    saga.books_in_play = ["Covenants"]
    assert sourcebooks.content_books(saga) == {"DE", "Covenants"}
    assert sourcebooks.rule_books(saga) == {"DE", "Covenants"}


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
    assert sourcebooks.content_books(saga) == sourcebooks.rule_books(saga)
    for source in (*sourcebooks.SOURCEBOOKS, "HR", "ArM5", "", "RoP:F; TC&TC"):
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


def _core_only(saga: Saga | None) -> frozenset[str]:
    return frozenset({sourcebooks.CORE})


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
    monkeypatch.setattr(sourcebooks, "content_books", _core_only)
    assert not grog_templates.in_play(saga)
    assert childhood.in_play(saga)
    assert _supplement_traditions(saga)
    assert saga_content.is_in_play(saga, "Grogs")


def test_a_caller_that_applies_a_rule_asks_the_rule_question(
    monkeypatch: pytest.MonkeyPatch,
):
    saga = Saga(id="s", name="S")
    monkeypatch.setattr(sourcebooks, "rule_books", _core_only)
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
