"""The season dial (gui/season_panel.py) drawn at a given moment: its
steps, and the weather on its gilt leaf."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget
from sagas import _sample_saga_with_covenant

from ars_magica_manager.gui import pictures, season_panel, season_weather
from ars_magica_manager.gui.themes import SCRIPTORUM, SCRIPTORUM_DARK, Palette
from ars_magica_manager.models import Season


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([])
    assert pictures.register_fonts() == []
    return application


def test_the_dial_runs_four_and_three_quarter_seconds(app: QApplication):
    assert season_panel.RUN == 4750


#: The windows the dials are laid over, kept so Qt doesn't delete them.
_HOSTS: list[QWidget] = []


def _dial(
    season: Season = "Winter", back: bool = False, theme: Palette = SCRIPTORUM
) -> season_panel.SeasonDial:
    saga = _sample_saga_with_covenant()
    saga.current_season, saga.current_year = season, 1221
    host = QWidget()
    host.resize(1366, 768)
    _HOSTS.append(host)
    return season_panel.SeasonDial(host, saga, theme, lambda: None, back=back)


def _on_top(dial: season_panel.SeasonDial, ms: float) -> Season:
    dial.draw_at(ms)
    return max(dial.places(), key=lambda place: place[1])[2]


def test_the_wheel_turns_on_from_the_season_just_ended(app: QApplication):
    dial = _dial("Winter")
    assert _on_top(dial, 0) == "Autumn"
    assert _on_top(dial, season_panel.STARTS["settle"]) == "Winter"


def test_undoing_a_season_turns_the_wheel_back_from_the_undone_season(
    app: QApplication,
):
    # Winter 1221 undone: the saga is back in Autumn.
    dial = _dial("Autumn", back=True)
    assert _on_top(dial, 0) == "Winter"
    dial.draw_at(1200)
    angle = next(angle for angle, _near, season in dial.places() if season == "Winter")
    assert angle > 0  # gone off to the right, the way it came
    assert _on_top(dial, season_panel.STARTS["settle"]) == "Autumn"


def test_the_wheel_waits_on_the_old_season_then_turns_reveals_and_fades(
    app: QApplication,
):
    dial = _dial()
    dial.draw_at(250)
    assert (dial.turned, dial.revealed, dial.shown) == (0.0, 0.0, 1.0)
    dial.draw_at(1200)
    assert 0.0 < dial.turned < 1.0 and dial.revealed == 0.0
    dial.draw_at(1900)
    assert dial.turned == 1.0 and dial.revealed == 0.0
    dial.draw_at(2900)
    assert dial.revealed == 1.0 and dial.shown == 1.0
    dial.draw_at(4300)
    assert dial.shown == 1.0
    dial.draw_at(4750)
    assert dial.shown == 0.0


def _frame(dial: season_panel.SeasonDial, ms: float) -> QImage:
    dial.draw_at(ms)
    image = QImage(dial.size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    dial.render(painter, QPoint())
    painter.end()
    return image


class _Weather:
    """What the weather put on a frame: the pixels it changed, told
    apart as warm (redder than the page: leaves) or cool (bluer: snow),
    and pale (near white where the page was dark: seeds and flakes on a
    dark theme), found by drawing the same moment with no weather at all."""

    def __init__(
        self,
        season: Season,
        ms: float,
        monkeypatch: pytest.MonkeyPatch,
        back: bool = False,
        theme: Palette = SCRIPTORUM,
    ) -> None:
        dial = _dial(season, back, theme)
        self.card = dial.card()
        seen = _frame(dial, ms)
        with monkeypatch.context() as bare:
            bare.setattr(season_weather, "WEATHER", {})
            plain = _frame(_dial(season, back, theme), ms)
        self.warm: list[tuple[int, int]] = []
        self.cool: list[tuple[int, int]] = []
        self.pale: list[tuple[int, int]] = []
        for y in range(0, seen.height(), 2):
            for x in range(0, seen.width(), 2):
                a, b = seen.pixelColor(x, y), plain.pixelColor(x, y)
                if a == b:
                    continue
                redder = (a.red() - b.red()) - (a.blue() - b.blue())
                if redder > 20:
                    self.warm.append((x, y))
                elif redder < -20:
                    self.cool.append((x, y))
                elif a.valueF() > 0.8 > b.valueF() and a.hsvSaturationF() < 0.15:
                    self.pale.append((x, y))


def test_at_first_only_the_old_seasons_weather_is_drawn(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Winter has come: autumn's leaves fall alone while the wheel is still.
    weather = _Weather("Winter", 250, monkeypatch)
    assert len(weather.warm) > 200
    assert weather.cool == []


def test_the_old_weather_is_gone_when_the_new_season_reaches_the_top(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    top = season_panel.STARTS["settle"]
    weather = _Weather("Winter", top, monkeypatch)
    assert weather.warm == []
    assert len(weather.cool) > 100


def test_the_new_weather_falls_until_the_card_fades(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Autumn has come after summer, which has no weather yet.
    end_of_hold = season_panel.STARTS["fade"]
    assert len(_Weather("Autumn", end_of_hold, monkeypatch).warm) > 200
    assert _Weather("Autumn", season_panel.RUN, monkeypatch).warm == []


def test_the_weather_stays_inside_the_gilt_leaf(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    for ms in (250, 1200, 3000):
        weather = _Weather("Winter", ms, monkeypatch)
        leaf = weather.card
        for x, y in weather.warm + weather.cool:
            assert leaf.contains(x, y)


def test_a_season_with_no_weather_yet_draws_none(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Summer has come after spring: spring's petals fall at first, are
    # gone at the top of the turn, and summer has none yet.
    first = _Weather("Summer", 250, monkeypatch)
    assert first.warm and first.cool
    top = _Weather("Summer", season_panel.STARTS["settle"], monkeypatch)
    assert top.warm == top.cool == []
    assert season_weather.Weather("Summer", dark=False, scale=1.0).pieces == []


def test_spring_brings_seeds_among_petals_warm_and_cool(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Spring has come after winter: pink and yellow petals, blue and
    # lilac ones, and pale seeds, falling past the medallion.
    hold = season_panel.STARTS["hold"]
    weather = _Weather("Spring", hold, monkeypatch, theme=SCRIPTORUM_DARK)
    assert len(weather.warm) > 50
    assert len(weather.cool) > 50
    for x, y in weather.warm + weather.cool + weather.pale:
        assert weather.card.contains(x, y)
    # With the seeds left out, nothing pale is drawn.
    with monkeypatch.context() as petals:
        petals.setattr(
            season_weather,
            "WEATHER",
            {"Spring": season_weather.WEATHER["Spring"][1:]},
        )
        bare = _Weather("Spring", hold, monkeypatch, theme=SCRIPTORUM_DARK)
    assert len(weather.pale) > 10
    assert bare.pale == []


def _inked(art: QPixmap) -> list[QColor]:
    """The opaque pixels of a drawn shape."""
    image = art.toImage()
    colours = (
        image.pixelColor(x, y)
        for y in range(image.height())
        for x in range(image.width())
    )
    return [colour for colour in colours if colour.alpha() > 200]


def _paleness(art: QPixmap) -> float:
    """How much of a drawn shape is near white, 0 to 1."""
    inked = _inked(art)
    pale = sum(c.hsvSaturationF() < 0.15 and c.valueF() > 0.85 for c in inked)
    return pale / len(inked)


def test_about_one_spring_piece_in_three_is_a_seed_and_no_petal_is_white(
    app: QApplication,
):
    weather = season_weather.Weather("Spring", dark=True, scale=1.0)
    # A seed is mostly its pale tuft; a petal has none of that white.
    seed = [_paleness(art) > 0.3 for art in weather.art]
    assert any(seed)
    for art, is_seed in zip(weather.art, seed, strict=True):
        if not is_seed:
            assert _paleness(art) == 0.0
    seeds = sum(seed[piece.shape] for piece in weather.pieces)
    assert 0.25 <= seeds / len(weather.pieces) <= 0.42


@pytest.mark.parametrize("season", ["Spring", "Autumn", "Winter"])
def test_a_weathers_shapes_are_mixed_so_none_always_lies_under_the_rest(
    app: QApplication, season: Season
):
    # Pieces are drawn in turn: a shape whose pieces all came first would
    # always lie under the others.
    pieces = season_weather.Weather(season, dark=True, scale=1.0).pieces
    half = len(pieces) // 2
    kinds = {piece.shape for piece in pieces}
    assert {piece.shape for piece in pieces[:half]} == kinds
    assert {piece.shape for piece in pieces[half:]} == kinds


def test_spring_seeds_float_upright_with_a_gentle_rock_and_petals_tumble(
    app: QApplication,
):
    weather = season_weather.Weather("Spring", dark=True, scale=1.0)
    moments = [n / 10 for n in range(48)]
    tumbling = []
    for piece in weather.pieces:
        shape = weather.shapes[piece.shape]
        turns = [season_weather.turn(shape, piece, s) for s in moments]
        if shape.rock:
            assert max(abs(t) for t in turns) <= 18
            assert max(turns) - min(turns) > 20  # it does rock
        else:
            tumbling.append(max(turns) - min(turns) > 90)
    assert sum(tumbling) > 0.5 * len(tumbling)


def _greys(art: QPixmap) -> int:
    """How many of a drawn shape's pixels are a middling grey."""
    return sum(
        c.hsvSaturationF() < 0.25 and 0.35 < c.valueF() < 0.65 for c in _inked(art)
    )


def test_spring_seeds_are_outlined_grey_on_a_light_theme_only(app: QApplication):
    # Drawn large to count; the seed is the shape that is mostly pale.
    dark = season_weather.Weather("Spring", dark=True, scale=4.0).art
    light = season_weather.Weather("Spring", dark=False, scale=4.0).art
    seed = next(n for n, art in enumerate(dark) if _paleness(art) > 0.3)
    assert _greys(light[seed]) > 100
    assert _greys(dark[seed]) == 0


def test_the_weather_is_fainter_over_the_seasons_name(app: QApplication):
    weather = season_weather.Weather("Winter", dark=False, scale=1.0)
    leaf = QRectF(0, 0, 440, 470)
    name = QRectF(0, 374, 440, 64)

    def drawn(hush: float) -> QImage:
        image = QImage(440, 470, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        weather.paint(painter, leaf, 2000, 1.0, name, hush)
        painter.end()
        return image

    def ink(image: QImage, box: QRectF) -> int:
        return sum(
            image.pixelColor(x, y).alpha()
            for y in range(int(box.top()), int(box.bottom()))
            for x in range(int(box.left()), int(box.right()))
        )

    plain, hushed = drawn(0.0), drawn(1.0)
    assert ink(hushed, name) < 0.5 * ink(plain, name)
    above = QRectF(0, 100, 440, 200)
    assert ink(hushed, above) == ink(plain, above) > 0


def test_undoing_a_season_shows_the_undone_seasons_weather_first(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Winter 1221 undone: the saga is back in Autumn, and the snow gives
    # way to the leaves.
    first = _Weather("Autumn", 250, monkeypatch, back=True)
    assert first.cool and first.warm == []
    later = _Weather("Autumn", season_panel.STARTS["hold"], monkeypatch, back=True)
    assert later.warm and later.cool == []


def test_a_moment_looks_the_same_every_time(app: QApplication):
    assert _frame(_dial(), 1500) == _frame(_dial(), 1500)


def test_a_leaf_with_no_width_draws_no_weather(app: QApplication):
    # A window squeezed to the dial's margins: nothing to fall on.
    weather = season_weather.Weather("Winter", dark=False, scale=1.0)
    image = QImage(40, 40, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    weather.paint(painter, QRectF(4, 4, 0, 30), 1500, 1.0, QRectF(), 0.0)
    painter.end()
    assert image.pixelColor(20, 20).alpha() == 0
