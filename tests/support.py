"""Helpers shared by several test modules (fixtures live in conftest.py)."""

import re

from sagas import (  # noqa: F401  (re-exported for the tests)
    aeolus,
    everything_saga,
    falkenstein,
    first_vf,
    fray,
    literate,
    offer_only,
    quiet,
)


def strip_markup(markup: str) -> str:
    """`markup` with simple tags like [b], [dim], [$text-error], [i $label]
    and [/] removed -- enough to check the words and column alignment of a
    panel's text."""
    return re.sub(r"\[/?(?:[a-z]+ )*(?:\$[a-z-]+|[a-z]*)\]", "", markup)
