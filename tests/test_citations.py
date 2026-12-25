"""How a citation reads on screen."""

from __future__ import annotations

import pytest

from armarius.catalog import DE_BOOK, Citation
from armarius.gui.widgets.inspector import summary_markup
from armarius.port import Summary


@pytest.mark.parametrize(
    ("book", "shown"),
    [
        (DE_BOOK, "DE p. 123"),
        ("Houses of Hermes: True Lineages", "HoH:TL p. 123"),
        ("The Icelandic Wars", "The Icelandic Wars, p. 123"),
        ("My House Rules", "My House Rules, p. 123"),
    ],
)
def test_a_citation_reads_the_books_code_or_its_full_title(
    book: str, shown: str
) -> None:
    markup = summary_markup(
        Summary(title="An entry"),
        citation=Citation(book=book, page=123, verified=True),
    )
    assert f"[i]{shown}[/i]" in markup
