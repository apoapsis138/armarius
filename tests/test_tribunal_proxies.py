"""Who holds a magus's sigil and how it is to be cast, and disowning a free
proxy's vote (HoH: TL p. 48; tribunal_proxies.py): one rule for the host's
window and a Remote seat's ask."""

from __future__ import annotations

from dataclasses import asdict

import pytest

from ars_magica_manager import storage, tribunal_proxies, viewing
from ars_magica_manager.models import (
    Case,
    Character,
    Covenant,
    Player,
    Saga,
    Tribunal,
    TribunalDiaryEntry,
)
from ars_magica_manager.models.character import HermeticBackground
from ars_magica_manager.tribunal_proxies import (
    AGAINST,
    FOR,
    GILD,
    UNKNOWN,
    DisownCall,
    ProxyCall,
)


def proxied_saga(package: str = "core") -> Saga:
    """Pia plays Custos (m) of Fengheld (c), in the Tribunal (t) with two
    open cases (k1, k2) and one heard; Altera (n) is another's magus, Hugo
    (h) a magus who may hold a sigil, Bruna (g) a grog."""
    saga = Saga(id="proxies", name="Proxies")
    saga.players = [Player(id="pia", name="Pia")]
    saga.tribunals = [
        Tribunal(
            id="t",
            name="Rhine" if package == "rhine" else "Stonehenge",
            package=package,
            cases=[
                Case("Fengheld v. Arnhaven", id="k1"),
                Case("The bridge", id="k2"),
                Case("Long settled", status="decided", id="k3"),
            ],
            diary=[
                TribunalDiaryEntry(
                    1220, "Summer", "The vote", free_proxies={"m": "h"}, id="e1"
                ),
                TribunalDiaryEntry(1220, "Summer", "Another vote", id="e2"),
            ],
        )
    ]
    saga.covenants = [
        Covenant(id="c", saga_id=saga.id, name="Fengheld", tribunal_id="t")
    ]
    custos = Character(id="m", name="Custos", type="magus", covenant_id="c")
    custos.background.player_ids = ["pia"]
    saga.characters = [
        custos,
        Character(id="n", name="Altera", type="magus", covenant_id="c"),
        Character(id="h", name="Hugo", type="magus", covenant_id="c"),
        Character(id="g", name="Bruna", type="grog", covenant_id="c"),
    ]
    return saga


def pia(saga: Saga) -> viewing.Viewer:
    return viewing.viewer_for(saga.players[0])


def _why(saga: Saga, call: ProxyCall | DisownCall) -> str | None:
    return tribunal_proxies.why_not(saga, pia(saga), call)


# -- the record -----------------------------------------------------------------


def test_an_older_magus_loads_with_no_directions_or_standing_leanings():
    hermetic = HermeticBackground.from_dict({})
    assert (hermetic.proxy_directions, hermetic.standing_leanings) == ({}, {})


def test_directions_and_minutes_survive_saving_and_loading():
    saga = proxied_saga()
    saga.character("m").hermetic.proxy_directions = {"k1": FOR}  # type: ignore[union-attr]
    again = Tribunal.from_dict(asdict(saga.tribunals[0]))
    assert again.diary[0].free_proxies == {"m": "h"}
    kept = HermeticBackground.from_dict(asdict(saga.character("m").hermetic))  # type: ignore[union-attr]
    assert kept.proxy_directions == {"k1": FOR}


def test_directions_travel_as_text_and_back():
    directions = (("k1", FOR), ("k2", GILD))
    text = tribunal_proxies.directions_text(directions)
    assert tribunal_proxies.read_directions(text) == directions
    assert tribunal_proxies.read_directions("") == ()
    assert tribunal_proxies.read_directions("k1") is None
    assert tribunal_proxies.read_directions("k1:for,,") is None


# -- setting the holder and directions ----------------------------------------


def test_a_player_names_a_holder_and_directs_their_own_magus():
    saga = proxied_saga()
    call = ProxyCall("m", "h", (("k1", FOR), ("k2", AGAINST)))
    assert _why(saga, call) is None
    tribunal_proxies.carry_out(saga, call)
    hermetic = saga.character("m").hermetic  # type: ignore[union-attr]
    assert hermetic.sigil_holder == "h"
    assert hermetic.proxy_directions == {"k1": FOR, "k2": AGAINST}


def test_new_directions_replace_the_old_and_no_holder_clears_it():
    saga = proxied_saga()
    tribunal_proxies.carry_out(saga, ProxyCall("m", "h", (("k1", FOR),)))
    tribunal_proxies.carry_out(saga, ProxyCall("m"))
    hermetic = saga.character("m").hermetic  # type: ignore[union-attr]
    assert (hermetic.sigil_holder, hermetic.proxy_directions) == ("", {})


@pytest.mark.parametrize(
    "call",
    [
        ProxyCall("n", "h"),  # another Player's magus
        ProxyCall("nobody", "h"),
        ProxyCall("g", "h"),  # not a magus
        ProxyCall("m", "nobody"),  # a holder not in the saga
        ProxyCall("m", "h", (("k3", FOR),)),  # heard already: not on the docket
        ProxyCall("m", "h", (("elsewhere", FOR),)),
    ],
)
def test_what_the_player_may_not_name_gets_the_uniform_refusal(call: ProxyCall):
    assert _why(proxied_saga(), call) == UNKNOWN


def test_a_holder_the_player_cant_read_is_as_one_that_isnt_there():
    saga = proxied_saga()
    saga.character("h").known = False  # type: ignore[union-attr]
    assert _why(saga, ProxyCall("m", "h")) == UNKNOWN


@pytest.mark.parametrize(
    ("call", "words"),
    [
        (ProxyCall("m", "m"), "their own sigil"),
        (ProxyCall("m", "g"), "not a magus"),
        (ProxyCall("m", "h", (("k1", FOR), ("k1", AGAINST))), "one direction"),
        (ProxyCall("m", "h", (("k1", "maybe"),)), "not a direction"),
        (ProxyCall("m", "h", (("k1", GILD),)), "Rhine"),
        (
            ProxyCall("m", "h", (("k1", FOR), ("k2", FOR), ("k1", FOR))),
            "more directions than cases",
        ),
    ],
)
def test_what_the_player_can_see_is_wrong_gets_a_plain_reason(
    call: ProxyCall, words: str
):
    assert words in (_why(proxied_saga(), call) or "")


def test_a_dead_holder_is_refused():
    saga = proxied_saga()
    saga.character("h").wounds.dead = True  # type: ignore[union-attr]
    assert "dead" in (_why(saga, ProxyCall("m", "h")) or "")


def test_a_rhine_magus_may_direct_a_vote_with_their_gild():
    assert _why(proxied_saga("rhine"), ProxyCall("m", "h", (("k1", GILD),))) is None


def test_a_magus_without_a_tribunal_may_name_a_holder_but_give_no_directions():
    saga = proxied_saga()
    saga.covenants[0].tribunal_id = ""
    assert _why(saga, ProxyCall("m", "h")) is None
    assert _why(saga, ProxyCall("m", "h", (("k1", FOR),))) == UNKNOWN


# -- disowning ------------------------------------------------------------------


def test_the_owner_disowns_their_free_proxys_vote_once():
    saga = proxied_saga()
    call = DisownCall("m", "e1")
    assert _why(saga, call) is None
    tribunal_proxies.carry_out(saga, call)
    entry = saga.tribunals[0].diary[0]
    assert entry.disowned == ["m"]
    assert "Custos disowns the vote Hugo cast" in entry.details
    assert "already" in (_why(saga, call) or "")


@pytest.mark.parametrize(
    "call",
    [
        DisownCall("n", "e1"),  # not Pia's magus
        DisownCall("m", "e2"),  # no free proxy of hers there
        DisownCall("m", "nowhere"),
        DisownCall("m", ""),
    ],
)
def test_anything_but_ones_own_free_proxy_is_the_uniform_refusal(call: DisownCall):
    assert _why(proxied_saga(), call) == UNKNOWN


def test_disownable_lists_only_the_viewers_own_free_proxies():
    saga = proxied_saga()
    entry = saga.tribunals[0].diary[0]
    entry.free_proxies["n"] = "h"
    assert [m.id for m in tribunal_proxies.disownable(saga, pia(saga), entry)] == ["m"]


# -- at the host ----------------------------------------------------------------


def test_at_the_hosts_window_it_is_saved_and_shown():
    saga = proxied_saga()
    storage.save_saga(saga)
    why = tribunal_proxies.at_window(
        saga, saga.players[0], ProxyCall("m", "h", (("k1", FOR),))
    )
    assert why is None
    assert saga.character("m").hermetic.proxy_directions == {"k1": FOR}  # type: ignore[union-attr]
    kept = storage.load_saga(saga.id).character("m")
    assert kept is not None and kept.hermetic.sigil_holder == "h"


def test_a_player_not_in_the_saga_is_refused_at_the_host():
    saga = proxied_saga()
    storage.save_saga(saga)
    assert tribunal_proxies.at_host(saga.id, "nobody", ProxyCall("m")) == UNKNOWN
