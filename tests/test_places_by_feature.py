"""tools/places_by_feature.py: the Index Locorum's Places listed under each
changelog Feature, empty Features shown, and the "none fits" ones last."""

from __future__ import annotations

from collections import Counter

import places_by_feature
import pytest

from ars_magica_manager import index_locorum as il


def _place(
    trail: tuple[str, ...],
    name: str,
    feature: str,
    condition: str = "",
    also: tuple[tuple[str, ...], ...] = (),
) -> il.Place:
    return il.Place(
        trail=trail,
        kind=il.PAGE,
        key=trail[-1],
        name=name,
        feature=feature,
        help="x",
        condition=condition,
        also=also,
    )


def test_places_are_grouped_by_feature_with_empty_ones_and_none_fits_last():
    places = (
        _place(("Sagas", "Saga", "Covenant"), "A covenant's sheet", "Pagina"),
        _place(("Sagas", "Saga"), "A saga", il.NONE_FITS),
        _place(("Help",), "Help", "Glossa"),
        _place(("Sagas", "Saga", "Character"), "A character's sheet", "Pagina"),
        _place(("Sagas", "Saga", "Character", "Arts"), "The Arts tab", "Pagina"),
    )

    text = places_by_feature.report(places, ["Glossa", "Pagina", "Florilegium"])

    assert text == (
        "## Glossa\n"
        "\n"
        "- Help: Help\n"
        "\n"
        "## Pagina\n"
        "\n"
        "- Sagas › Saga › Character: A character's sheet\n"
        "- Sagas › Saga › Character › Arts: The Arts tab\n"
        "- Sagas › Saga › Covenant: A covenant's sheet\n"
        "\n"
        "## Florilegium\n"
        "\n"
        "- (no Places)\n"
        "\n"
        "## none fits\n"
        "\n"
        "- Sagas › Saga: A saga\n"
    )


def test_a_place_s_condition_and_other_trails_are_shown():
    places = (
        _place(
            ("Sagas", "Saga", "Character", "Twilight"),
            "Twilight",
            "Pagina",
            condition="magi only",
            also=(("Sagas", "Saga", "Season"),),
        ),
    )

    text = places_by_feature.report(places, ["Pagina"])

    assert (
        "- Sagas › Saga › Character › Twilight: Twilight (magi only;"
        " also Sagas › Saga › Season)\n"
    ) in text


def test_a_place_whose_feature_the_list_does_not_name_is_shown_last():
    places = (_place(("Help",), "Help", "Glosa"),)

    text = places_by_feature.report(places, ["Glossa"])

    assert text.endswith("## Not in the changelog\n\n- Help: Help (Glosa)\n")


def test_the_real_index_lists_each_place_once(capsys: pytest.CaptureFixture[str]):
    places_by_feature.main()

    out = capsys.readouterr().out
    listed = Counter(
        line
        for line in out.splitlines()
        if line.startswith("- ") and line != places_by_feature.NO_PLACES
    )
    assert listed == Counter(places_by_feature.line(place) for place in il.PLACES)
    assert "## Not in the changelog" not in out
