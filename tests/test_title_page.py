"""The title page the app opens on: what it offers (title_page.py), and
the terminal's title screen in front of the saga picker."""

from __future__ import annotations

from support import everything_saga

from ars_magica_manager import __version__, settings, storage
from ars_magica_manager import title_page as tp

CHANGELOG = """# Changelog

## Features

| Feature | What it is |
| --- | --- |
| Illuminatio | The desktop version |

## Editions

| Edition | Title | Finished in | What it brought |
| --- | --- | --- | --- |
| Illuminatio I | The desktop | 2.52.0 | The desktop |
| Illuminatio II | Prima Littera | 2.53.0 | The title page |

## Major versions

| Major | Name | What it marked |
| --- | --- | --- |
| 2 | Rego | creation by the book |

## Milestones

| Milestone | Version | What it marked |
| --- | --- | --- |

## 2.53.1 — 2026-10-20

### Illuminatio

- A fix.

## 2.53.0 — 2026-10-19

### Illuminatio

- The title page.

## 2.52.0 — 2026-10-13

### Illuminatio

- The desktop.
"""


def _keys(page: tp.TitlePage) -> list[str]:
    return [choice.key for choice in page.choices]


def test_the_release_name_is_the_major_versions_name(monkeypatch):
    # The sample changelog's versions are 2.x: name this one of them.
    monkeypatch.setattr(tp, "__version__", "2.53.1")
    assert tp.release_name(CHANGELOG) == "Rego"
    assert tp.release_name("# Changelog\n\n## 1.0.0 — 2026-09-29\n") == ""


def test_the_page_names_the_app_its_version_and_release():
    page = tp.title_page([])
    assert (page.name, page.tagline) == ("Armarius", "A saga manager for Ars Magica")
    assert page.edition.startswith(f"Version {__version__} · ")
    assert page.edition.endswith("for Ars Magica Fifth Edition")


def test_with_no_sagas_it_offers_to_begin_one():
    page = tp.title_page([])
    assert _keys(page) == [tp.SAGAS, tp.NEW, tp.LEARN]
    assert page.choices[0].detail == "None saved yet"
    assert page.choices[1].label == "New Saga"
    assert page.saga_id is None


def test_a_front_end_that_joins_offers_join_a_saga_in_new_sagas_place():
    page = tp.title_page([], joining=True)
    assert _keys(page) == [tp.SAGAS, tp.JOIN, tp.LEARN]
    assert page.choices[1].label == "Join a Saga"


def test_open_saga_opens_the_saga_opened_last():
    first, second = everything_saga(), everything_saga()
    second.id, second.name = "second", "The Second Saga"
    storage.save_saga(first)
    storage.save_saga(second)
    ids = storage.list_sagas()
    assert tp.title_page(ids).saga_id is None  # two sagas, none opened yet
    tp.remember_saga("second")
    page = tp.title_page(ids)
    assert _keys(page) == [tp.OPEN, tp.SAGAS, tp.NEW, tp.LEARN]
    assert page.saga_id == "second"
    assert page.choices[0].detail == "The Second Saga"


def test_the_only_saga_is_offered_and_a_deleted_one_is_not():
    saga = everything_saga()
    storage.save_saga(saga)
    assert tp.title_page([saga.id]).saga_id == saga.id
    settings.update_settings(last_saga="gone")
    assert tp.title_page([saga.id]).saga_id == saga.id
    assert tp.title_page([]).saga_id is None


def test_learn_leads_to_the_tutorials_and_general_help():
    (learn,) = [c for c in tp.title_page([]).choices if c.key == tp.LEARN]
    assert [c.key for c in learn.then] == [tp.TUTORIAL, tp.HELP]
    assert [c.label for c in learn.then] == ["Tutorials", "General Help"]
