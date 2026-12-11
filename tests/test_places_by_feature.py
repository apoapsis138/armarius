"""tools/places_by_feature.py: the Index Locorum's Places listed under each
changelog Feature, empty Features shown, and the "none fits" ones last."""

from __future__ import annotations

import places_by_feature
import pytest

from ars_magica_manager import index_locorum as il


def _place(trail: tuple[str, ...], name: str, feature: str) -> il.Place:
    return il.Place(
        trail=trail, kind=il.PAGE, key=trail[-1], name=name, feature=feature, help="x"
    )


def test_places_are_grouped_by_feature_with_empty_ones_and_none_fits_last():
    places = (
        _place(("Sagas", "Saga", "Character"), "A character's sheet", "Pagina"),
        _place(("Sagas", "Saga"), "A saga", il.NONE_FITS),
        _place(("Help",), "Help", "Glossa"),
        _place(("Sagas", "Saga", "Covenant"), "A covenant's sheet", "Pagina"),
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


def test_the_real_index_lists_each_place_once(capsys: pytest.CaptureFixture[str]):
    places_by_feature.main()

    listed = [
        line for line in capsys.readouterr().out.splitlines() if line.startswith("- ")
    ]
    places = [line for line in listed if line != "- (no Places)"]
    assert len(places) == len(il.PLACES)
