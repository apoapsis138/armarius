"""The one cache of drawn pictures: least recently used, within a budget of
bytes, so changing theme or window size doesn't add up in memory."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Hashable
from copy import copy
from functools import wraps
from typing import cast

from PySide6.QtGui import QImage, QPixmap

#: How many bytes of pictures the desktop keeps: a page the size of a 4K
#: screen (33 MB) for each of two windows, and a few themes' paper and marks.
BUDGET = 128 * 1024 * 1024
#: The least a picture counts for, so tiny ones are bounded in number too.
LEAST = 1024


def _bytes(picture: QPixmap | QImage) -> int:
    if isinstance(picture, QImage):
        return max(picture.sizeInBytes(), LEAST)
    return max(picture.width() * picture.height() * picture.depth() // 8, LEAST)


class ImageCache:
    """Pictures by key, the one used longest ago dropped first. Used on
    Qt's own thread only, as a QPixmap is."""

    def __init__(self, budget: int = BUDGET) -> None:
        self.budget = budget
        #: The bytes of the pictures kept, never over the budget.
        self.used = 0
        #: Each picture beside the bytes it was counted for.
        self._kept: OrderedDict[Hashable, tuple[QPixmap | QImage, int]] = OrderedDict()

    def kept[T: (QPixmap, QImage)](self, key: Hashable, draw: Callable[[], T]) -> T:
        """The picture under `key`, drawn if it isn't kept; the caller may
        change it. One too large for the whole budget is drawn each time."""
        found = self._kept.get(key)
        if found is not None:
            self._kept.move_to_end(key)
            # Qt shares the bytes until one is changed (its own `copy` doesn't).
            return copy(cast("T", found[0]))
        drawn = draw()
        size = _bytes(drawn)
        if size <= self.budget:
            while self.used + size > self.budget:
                self.used -= self._kept.popitem(last=False)[1][1]
            self._kept[key] = (copy(drawn), size)
            self.used += size
        return drawn

    def clear(self) -> None:
        self._kept.clear()
        self.used = 0


IMAGES = ImageCache()


def cached_image[**P, T: (QPixmap, QImage)](draw: Callable[P, T]) -> Callable[P, T]:
    """`draw`, its pictures kept in IMAGES by what it is called with."""

    @wraps(draw)
    def kept(*args: P.args, **kwargs: P.kwargs) -> T:
        key = (draw, args, tuple(kwargs.items()))
        return IMAGES.kept(key, lambda: draw(*args, **kwargs))

    return kept
