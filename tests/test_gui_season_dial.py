"""The season dial (gui/season_panel.py) drawn at a given moment: its
steps, and the weather on its gilt leaf."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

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
    season: Season = "Winter",
    back: bool = False,
    theme: Palette = SCRIPTORUM,
    size: tuple[int, int] = (1366, 768),
) -> season_panel.SeasonDial:
    saga = _sample_saga_with_covenant()
    saga.current_season, saga.current_year = season, 1221
    host = QWidget()
    host.resize(*size)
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


def _frame(dial: season_panel.SeasonDial, ms: float, scale: float = 1.0) -> QImage:
    dial.draw_at(ms)
    # Premultiplied, as the window's own backing store is, and at the
    # screen's scale.
    image = QImage(dial.size() * scale, QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(scale)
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
    # Autumn has come after summer, whose shimmer is gone by then.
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


def _falling(
    season: Season, dark: bool = True, scale: float = 1.0
) -> season_weather.Falling:
    """`season`'s falling weather, made ready as a dial makes it."""
    fall = season_weather.WEATHER[season]
    assert isinstance(fall, season_weather.Fall)
    return fall.ready(season, dark, scale)


def test_spring_falls_at_first_when_summer_comes(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Summer has come after spring: spring's petals fall at first.
    first = _Weather("Summer", 250, monkeypatch)
    assert first.warm and first.cool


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
            {"Spring": season_weather.Fall(_falling("Spring").shapes[1:])},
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
    weather = _falling("Spring", dark=True, scale=1.0)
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
    pieces = _falling(season, dark=True, scale=1.0).pieces
    half = len(pieces) // 2
    kinds = {piece.shape for piece in pieces}
    assert {piece.shape for piece in pieces[:half]} == kinds
    assert {piece.shape for piece in pieces[half:]} == kinds


def test_spring_seeds_float_upright_with_a_gentle_rock_and_petals_tumble(
    app: QApplication,
):
    weather = _falling("Spring", dark=True, scale=1.0)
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
    dark = _falling("Spring", dark=True, scale=4.0).art
    light = _falling("Spring", dark=False, scale=4.0).art
    seed = next(n for n, art in enumerate(dark) if _paleness(art) > 0.3)
    assert _greys(light[seed]) > 100
    assert _greys(dark[seed]) == 0


def test_the_weather_is_fainter_over_the_seasons_name(app: QApplication):
    weather = _falling("Winter", dark=False, scale=1.0)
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


class _Shimmer:
    """A moment of the dial drawn with summer's heat shimmer and without
    it (summer then has no weather), in the leaf's own pixels."""

    def __init__(
        self,
        season: Season,
        ms: float,
        monkeypatch: pytest.MonkeyPatch,
        theme: Palette = SCRIPTORUM,
        back: bool = False,
        size: tuple[int, int] = (1366, 768),
        scale: float = 1.0,
    ) -> None:
        dial = _dial(season, back, theme, size)
        self.card = dial.card()
        self.name = dial._name_box(self.card)
        self.seen = _frame(dial, ms, scale)
        with monkeypatch.context() as bare:
            still = {
                kind: weather
                for kind, weather in season_weather.WEATHER.items()
                if kind != "Summer"
            }
            bare.setattr(season_weather, "WEATHER", still)
            self.plain = _frame(_dial(season, back, theme, size), ms, scale)

    def inner(self) -> QRectF:
        """The leaf inside its gilt border."""
        border = season_weather.BORDER
        return self.card.adjusted(border, border, -border, -border)

    def row(self, image: QImage, y: int, left: int, right: int) -> list[int]:
        return [image.pixel(x, y) for x in range(left, right)]

    def warmed(self, x: int, y: int) -> int:
        """How far the pixel at (x, y) is from the plain frame's."""
        a = QColor.fromRgba(self.seen.pixel(x, y))
        b = QColor.fromRgba(self.plain.pixel(x, y))
        return (
            abs(a.red() - b.red())
            + abs(a.green() - b.green())
            + abs(a.blue() - b.blue())
        )

    def changed(self, top: float, bottom: float) -> int:
        """How many pixels differ in the leaf's rows from `top` to `bottom`
        of the way down (0 to 1), inside its gilt border."""
        inner = self.inner()
        first = int(self.card.top() + top * self.card.height())
        last = int(self.card.top() + bottom * self.card.height())
        return sum(
            self.seen.pixel(x, y) != self.plain.pixel(x, y)
            for y in range(
                max(first, int(inner.top()) + 1), min(last, int(inner.bottom()))
            )
            for x in range(int(inner.left()) + 1, int(inner.right()))
        )


@pytest.mark.parametrize("theme", [SCRIPTORUM, SCRIPTORUM_DARK])
def test_summers_shimmer_leaves_the_gilt_frame_crisp(
    app: QApplication, monkeypatch: pytest.MonkeyPatch, theme: Palette
):
    shimmer = _Shimmer("Summer", season_panel.STARTS["hold"], monkeypatch, theme)
    assert shimmer.changed(0.0, 1.0) > 0
    leaf, inner = shimmer.card, shimmer.inner()
    for y in range(int(leaf.top()), int(leaf.bottom())):
        for x in range(int(leaf.left()), int(leaf.right())):
            if not inner.contains(x, y):
                assert shimmer.seen.pixel(x, y) == shimmer.plain.pixel(x, y)


def test_the_shimmer_leaves_the_top_third_still_and_ripples_the_foot(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Without its warm haze, so the foot is the same leaf moved sideways.
    clear = replace(season_weather.WEATHER["Summer"], haze=0)
    monkeypatch.setitem(season_weather.WEATHER, "Summer", clear)
    shimmer = _Shimmer("Summer", season_panel.STARTS["hold"], monkeypatch)
    assert shimmer.changed(0.0, 1 / 3) == 0
    assert shimmer.changed(0.8, 1.0) > 500
    # A row near the foot is the plain row shifted a few pixels sideways.
    leaf = shimmer.card
    left, right = int(leaf.left()) + 40, int(leaf.right()) - 40
    shifted = []
    for y in range(int(leaf.bottom()) - 30, int(leaf.bottom()) - 16):
        seen = shimmer.row(shimmer.seen, y, left, right)
        plain = shimmer.row(shimmer.plain, y, left - 8, right + 8)
        shifted += [
            dx
            for dx in range(-8, 9)
            if dx and seen == plain[8 - dx : 8 - dx + len(seen)]
        ]
    assert shifted


def test_summers_shimmer_rises_over_the_turn_and_is_gone_by_the_top(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    top = season_panel.STARTS["settle"]
    # Summer has come after spring: none at first, all of it at the top.
    assert _Shimmer("Summer", 250, monkeypatch).changed(0.0, 1.0) == 0
    assert _Shimmer("Summer", top, monkeypatch).changed(0.8, 1.0) > 0
    # Autumn has come after summer: it shimmers at first, then dies away.
    assert _Shimmer("Autumn", 250, monkeypatch).changed(0.8, 1.0) > 0
    assert _Shimmer("Autumn", top, monkeypatch).changed(0.0, 1.0) == 0


def test_undoing_back_to_summer_shimmers(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Autumn undone: the saga is back in summer.
    hold = season_panel.STARTS["hold"]
    shimmer = _Shimmer("Summer", hold, monkeypatch, back=True)
    assert shimmer.changed(0.8, 1.0) > 0


def test_the_shimmer_leaves_all_outside_the_leaf_as_it_is(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # In a small window the wheel reaches past the leaf; summer at the
    # height of its turn, when the shimmer is strongest.
    top = season_panel.STARTS["settle"]
    shimmer = _Shimmer("Summer", top, monkeypatch, size=(420, 330))
    assert shimmer.changed(0.0, 1.0) > 0
    leaf = shimmer.card
    for y in range(shimmer.seen.height()):
        for x in range(shimmer.seen.width()):
            if not leaf.contains(x, y):
                assert shimmer.seen.pixel(x, y) == shimmer.plain.pixel(x, y)


@pytest.mark.parametrize("scale", [1.25, 1.5])
def test_a_still_shimmer_moves_nothing_at_any_screen_scale(
    app: QApplication, monkeypatch: pytest.MonkeyPatch, scale: float
):
    still = replace(season_weather.WEATHER["Summer"], swing=0, haze=0)
    monkeypatch.setitem(season_weather.WEATHER, "Summer", still)
    hold = season_panel.STARTS["hold"]
    shimmer = _Shimmer("Summer", hold, monkeypatch, scale=scale)
    # Every pixel the same but the season's name, whose letters drawn to
    # the shimmer's picture lose any subpixel smoothing the system's
    # fonts have (ClearType, or a Linux desktop's), so may differ a little.
    rows = QRectF(0, shimmer.name.top(), shimmer.seen.width(), shimmer.name.height())
    for image in (shimmer.seen, shimmer.plain):
        painter = QPainter(image)
        painter.fillRect(rows, QColor("black"))
        painter.end()
    assert shimmer.seen == shimmer.plain


def test_the_haze_is_fainter_over_the_seasons_name(
    app: QApplication, monkeypatch: pytest.MonkeyPatch
):
    # Haze alone; it deepens towards the foot, but thins over the name.
    haze = replace(season_weather.WEATHER["Summer"], swing=0)
    monkeypatch.setitem(season_weather.WEATHER, "Summer", haze)
    shimmer = _Shimmer("Summer", season_panel.STARTS["hold"], monkeypatch)
    x = int(shimmer.inner().left()) + 6
    over = int(shimmer.name.center().y())
    above = int(shimmer.name.top()) - 16
    assert 0 < shimmer.warmed(x, over) < shimmer.warmed(x, above)
    # It thins gradually, with no hard edge where the name begins.
    edge = int(shimmer.name.top())
    assert abs(shimmer.warmed(x, edge + 1) - shimmer.warmed(x, edge - 2)) <= 3


def test_the_haze_is_fainter_on_a_dark_theme(app: QApplication):
    light = season_weather.weather("Summer", dark=False, scale=1.0)
    dark = season_weather.weather("Summer", dark=True, scale=1.0)
    assert isinstance(light, season_weather.Shimmer)
    assert isinstance(dark, season_weather.Shimmer)
    assert 0 < dark.haze < light.haze


def test_a_leaf_with_no_room_does_not_shimmer(app: QApplication):
    shimmer = season_weather.Shimmer()
    for leaf in (QRectF(10, 10, 0, 300), QRectF(10, 10, 300, 0)):
        assert shimmer.swing_at(leaf, 100, 1000, QRectF(), 1.0) == 0


def test_nothing_falls_in_summer(app: QApplication):
    for dark in (False, True):
        sky = season_weather.weather("Summer", dark=dark, scale=1.0)
        assert isinstance(sky, season_weather.Shimmer)


def test_a_weather_with_no_shapes_lets_nothing_fall(app: QApplication):
    falling = season_weather.Fall().ready("Spring", dark=False, scale=1.0)
    assert falling.pieces == []


def test_a_moment_looks_the_same_every_time(app: QApplication):
    assert _frame(_dial(), 1500) == _frame(_dial(), 1500)


def test_a_leaf_with_no_width_draws_no_weather(app: QApplication):
    # A window squeezed to the dial's margins: nothing to fall on.
    weather = _falling("Winter", dark=False, scale=1.0)
    image = QImage(40, 40, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    weather.paint(painter, QRectF(4, 4, 0, 30), 1500, 1.0, QRectF(), 0.0)
    painter.end()
    assert image.pixelColor(20, 20).alpha() == 0
