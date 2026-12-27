"""Shared path helpers for ability mark charges."""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from itertools import pairwise

from PySide6.QtGui import QPainterPath

from ..mark_shapes import circle, union_of


def polar_point(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    """Point at radius `r` and angle `deg` degrees from `(cx, cy)`."""
    a = math.radians(deg)
    return (cx + r * math.cos(a), cy + r * math.sin(a))


def closed_path(points: Sequence[tuple[float, float]]) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    path.closeSubpath()
    return path


def open_path(*points: tuple[float, float]) -> QPainterPath:
    path = QPainterPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    return path


def closed_circle_path(cx: float, cy: float, r: float) -> QPainterPath:
    """A closed circle as a line to stroke, not a disc to fill."""
    return closed_path(
        [
            (cx + r * math.cos(t), cy + r * math.sin(t))
            for t in (2 * math.pi * i / 120 for i in range(120))
        ]
    )


def open_circle_path(cx: float, cy: float, r: float) -> QPainterPath:
    """An open-ended circle polyline to weave, not a disc to fill."""
    points = [
        (
            cx + r * math.cos(2 * math.pi * i / 120),
            cy + r * math.sin(2 * math.pi * i / 120),
        )
        for i in range(121)
    ]
    return open_path(*points)


def bez(points: Sequence[tuple[float, float]], t: float) -> tuple[float, float]:
    """A point along the smooth curve the points outline (de Casteljau)."""
    pts: list[tuple[float, float]] = list(points)
    while len(pts) > 1:
        pts = [
            (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            for a, b in pairwise(pts)
        ]
    return pts[0]


def tongue(points: Sequence[tuple[float, float]], w: float) -> QPainterPath:
    """A tongue of flame: a band along the curve, tapering to its tip."""
    return union_of(
        circle(*bez(points, t / 40), w * (1 - t / 40) + 0.4) for t in range(41)
    )


def braid(
    r: float, depth: float, twists: int, cx: float = 50, cy: float = 50
) -> Iterator[QPainterPath]:
    """The two strands of a braided ring, crossing `twists` * 2 times."""
    for sign in (1, -1):
        yield closed_path(
            [
                (
                    cx + (r + sign * depth * math.sin(twists * t)) * math.cos(t),
                    cy + (r + sign * depth * math.sin(twists * t)) * math.sin(t),
                )
                for t in (2 * math.pi * i / 240 for i in range(240))
            ]
        )
