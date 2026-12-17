"""dtlayout.placement – THE PLACEMENT RULE (the user's rule, one algorithm for the model AND the program).

Every translated word, phrase or sentence takes the place of its original:
  * HELD (left / right): when the original is held at its start or end by a margin, a vertical wall of a cell, a
    line – or by the column edge that the lines above / below share – the translation starts (ends) exactly where
    the original starts (ends).
  * FREE (center): when the original is neither left- nor right-held but stands somewhere inside the row, the
    MIDDLE (centre of gravity) of the translation lies exactly on the middle of the original.

Both the page renderer (book_translator.Renderer._label_place) and the picture pipeline (dtlayout.idcard) call
these functions, so the rule can never be applied in one place and forgotten in the other.
"""
from __future__ import annotations

from typing import Iterable, Optional, Sequence, Tuple

Box = Tuple[float, float, float, float]


def tolerance(size: float) -> float:
    """How close (in the units of the boxes) an edge must be to count as 'held'."""
    return max(3.5, 0.45 * size)


def anchor_by_edges(x0: float, x1: float, edge_l: float, edge_r: float, size: float) -> str:
    """'left' | 'right' | 'center' from the walls / margins beside the original (page renderer)."""
    tol = tolerance(size)
    gl, gr = x0 - edge_l, edge_r - x1
    if gl <= tol and gl <= gr:
        return "left"
    if gr <= tol:
        return "right"
    return "center"


def anchor_by_column(box: Box, others: Iterable[Box], size: float, reach: float = 3.5) -> str:
    """'left' | 'right' | 'center' from the column the original belongs to (pictures without drawn walls: an ID
    card, a poster): a neighbour line above / below (within `reach` line heights) that starts at the same x makes
    the original left-held; one that ends at the same x makes it right-held; neither = free (center)."""
    x0, y0, x1, y1 = box
    h = max(1.0, y1 - y0)
    tol = max(tolerance(size), 0.35 * h)
    left = right = 0
    for o in others:
        if o is box or (abs(o[0] - x0) < 0.01 and abs(o[1] - y0) < 0.01):
            continue
        if min(abs(o[1] - y1), abs(y0 - o[3])) > reach * h:       # (not a neighbour of the same column)
            continue
        if min(o[3], y1) - max(o[1], y0) > 0.5 * min(h, o[3] - o[1]):   # (same row: a neighbour, not the column)
            continue
        if abs(o[0] - x0) <= tol:
            left += 1
        if abs(o[2] - x1) <= tol:
            right += 1
    if left and left >= right:
        return "left"
    if right:
        return "right"
    return "center"


def mirrored(anchor: str, rtl: bool) -> str:
    """In a right-to-left translation the held side changes over: what was held at its start (left) is held at its
    start again – the right edge of the column."""
    return {"left": "right", "right": "left"}.get(anchor, anchor) if rtl else anchor


def column_extent(box: Box, boxes: Iterable[Box], lim: Tuple[float, float],
                  known: Sequence[Tuple[float, float]] = ()) -> Tuple[float, float]:
    """(left, right) edge of the text column `box` stands in.  `boxes`: all text blocks of the page, `lim`: the text
    area of the page, `known`: columns that are known exactly (rows of a contents list)."""
    x0, y0, x1, y1 = box
    h = max(1.0, y1 - y0)
    for a, b in known:
        if abs(x0 - a) <= 2.0 and x1 <= b + 2:
            return a, b
    bs = [b for b in boxes if b[2] - b[0] > 2]
    starts = []
    for b in bs:
        if sum(1 for q in bs if abs(q[0] - b[0]) <= 1.5) >= 3 and not any(abs(s - b[0]) <= 3 for s in starts):
            starts.append(b[0])
    mine = [s for s in starts if s <= x0 + 1.5 and x0 - s <= 4 * h]
    left = min(mine) if mine else (lim[0] if x0 - lim[0] <= 4 * h else x0)
    right = lim[1]
    for s in sorted(starts):
        if s <= x1 + 0.2 * h or s <= left + 5 * h:
            continue
        col = [q for q in bs if abs(q[0] - s) <= 1.5]
        if any(min(abs(q[1] - y0), abs(q[3] - y1)) <= 3 * h for q in col) \
                and not any(q[0] < s - 5 and q[2] > s + 5 and abs((q[1] + q[3]) / 2 - (y0 + y1) / 2) < 1.5 * h for q in bs):
            own = [q[2] for q in bs if abs(q[0] - left) <= 4 * h and q[2] < s]
            right = max([s - 28.0, x1] + own) if own else max(s - 28.0, x1)
            break
    return left, max(right, x1)


def place_x(anchor: str, x0: float, x1: float, width: float) -> float:
    """The left x of a translation of `width` placed by the rule."""
    if anchor == "left":
        return x0
    if anchor == "right":
        return x1 - width
    return (x0 + x1) / 2.0 - width / 2.0


def room(anchor: str, x0: float, x1: float, lim_l: float, lim_r: float) -> float:
    """The width the translation may use without leaving its walls / neighbours (centre: symmetric)."""
    if anchor == "left":
        return max(x1 - x0, lim_r - x0)
    if anchor == "right":
        return max(x1 - x0, x1 - lim_l)
    c = (x0 + x1) / 2.0
    return max(x1 - x0, 2.0 * min(c - lim_l, lim_r - c))
