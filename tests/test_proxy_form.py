"""A magus's Tribunal section and its Edit (forms/proxy.py): who holds
their sigil, their direction for each open case, and the storyguide's
standing leanings (HoH: TL p. 48)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from test_tribunal_proxies import pia, proxied_saga

from ars_magica_manager import blocs, storage, viewing
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import proxy
from ars_magica_manager.models import Character, Covenant, Saga
from ars_magica_manager.tribunal_proxies import AGAINST, FOR, GILD


@pytest.fixture(autouse=True)
def _storyguide() -> Iterator[None]:
    before = viewing.current()
    viewing.use(viewing.STORYGUIDE_VIEWER, None)
    yield
    viewing.use(before, None)


def _saga() -> Saga:
    saga = proxied_saga()
    saga.covenants.append(
        Covenant(id="d", saga_id=saga.id, name="Arnhaven", tribunal_id="t")
    )
    return saga


def _magus(saga: Saga, ident: str) -> Character:
    found = saga.character(ident)
    assert found is not None
    return found


def _values(form: Any, **changed: Any) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields() if f.kind != "info"} | changed


def test_the_storyguide_sets_the_holder_directions_and_standing_leanings():
    saga = _saga()
    custos = _magus(saga, "m")
    form = proxy.form(saga, custos)
    keys = [f.key for f in form.fields()]
    assert keys == [proxy.HOLDER, "case:k1", "case:k2", "lean:d"]
    holder = form.fields()[0]
    assert [v for _, v in holder.options or []] == ["n", "h"]
    assert GILD not in [v for _, v in form.fields()[1].options or []]
    assert not form.apply(
        _values(
            form,
            **{
                proxy.HOLDER: "h",
                "case:k1": FOR,
                "case:k2": "",
                "lean:d": blocs.AGAINST,
            },
        )
    )
    assert custos.hermetic.sigil_holder == "h"
    assert custos.hermetic.proxy_directions == {"k1": FOR}
    assert custos.hermetic.standing_leanings == {"d": blocs.AGAINST}
    words = proxy.text(saga, custos)
    assert "Fengheld v. Arnhaven" in words
    assert "Stands against Arnhaven whenever it is a party." in words


def test_directions_are_kept_only_with_a_holder():
    saga = _saga()
    custos = _magus(saga, "m")
    form = proxy.form(saga, custos)
    form.apply(_values(form, **{proxy.HOLDER: "", "case:k1": AGAINST}))
    assert (custos.hermetic.sigil_holder, custos.hermetic.proxy_directions) == (
        "",
        {},
    )
    assert proxy.text(saga, custos) == "They cast their own voting sigil."


def test_a_player_at_the_host_window_directs_only_their_own_magus():
    saga = _saga()
    storage.save_saga(saga)
    viewing.use(pia(saga), saga)
    custos, altera = _magus(saga, "m"), _magus(saga, "n")
    form = proxy.form(saga, custos)
    assert not any(f.key.startswith(proxy.LEAN) for f in form.fields())
    assert not form.apply(_values(form, **{proxy.HOLDER: "h", "case:k2": FOR}))
    assert custos.hermetic.proxy_directions == {"k2": FOR}
    refused = proxy.form(saga, altera)
    assert refused.apply(_values(refused, **{proxy.HOLDER: "h"}))
    assert altera.hermetic.sigil_holder == ""


def test_only_a_magus_has_a_tribunal_section():
    saga = _saga()
    assert proxy.shown(_magus(saga, "m"))
    assert not proxy.shown(_magus(saga, "g"))
    assert isinstance(proxy.form(saga, _magus(saga, "m")), Form)
