"""dtlayout.elements – the ELEMENTS of a page: lines, check boxes, frames (boxes of table cells and form fields).

Elements are never translated and never touched (like formulas).  They are found here as separate objects, so that

  * text blocks are cut at them (a table row is not joined to the row below it, two options that stand left and right
    of a check box are two blocks, not one sentence),
  * later the review window can select, move and resize them, and a later model can place them by itself.

Pure geometry: the only input is the list of drawings of a PDF page."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass
class Elements:
    hlines: List[Tuple[float, float, float]] = field(default_factory=list)          # (y, x0, x1)
    vlines: List[Tuple[float, float, float]] = field(default_factory=list)          # (x, y0, y1)
    checkboxes: List[Tuple[float, float, float, float]] = field(default_factory=list)
    frames: List[Tuple[float, float, float, float]] = field(default_factory=list)   # cells, fields, banners

    def all_boxes(self):
        return self.checkboxes + self.frames

    def rule_between(self, a, c) -> bool:
        """A horizontal rule lies between the line boxes a (above) and c (below) and is as wide as they are:
        the two lines are in different rows / cells."""
        top, bot = a[3] - 1.0, c[1] + 1.0
        if bot <= top:
            return False
        lo, hi = max(a[0], c[0]), min(a[2], c[2])
        if hi - lo < 1.0:
            lo, hi = min(a[0], c[0]), max(a[2], c[2])
        for y, x0, x1 in self.hlines:
            if top <= y <= bot and min(hi, x1) - max(lo, x0) >= 0.6 * (hi - lo):
                return True
        return False

    def stands_between(self, a, c) -> bool:
        """A check box / vertical rule / frame edge stands between the line boxes a (left) and c (right) of one row."""
        left, right = a[2] - 1.0, c[0] + 1.0
        if right <= left:
            return False
        y0, y1 = max(a[1], c[1]), min(a[3], c[3])
        if y1 - y0 < 2:
            return False
        for x, v0, v1 in self.vlines:
            if left <= x <= right and v0 <= y1 and v1 >= y0:
                return True
        for b in self.all_boxes():
            if left <= (b[0] + b[2]) / 2 <= right and b[1] <= y1 and b[3] >= y0 and (b[2] - b[0]) <= 40:
                return True
        return False


    def cell_of(self, r):
        """The smallest frame (table cell, field) that holds the centre of the box r, or None."""
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        best, ba = None, 1e18
        for f in self.frames:
            if f[0] - 1 <= cx <= f[2] + 1 and f[1] - 1 <= cy <= f[3] + 1:
                a = (f[2] - f[0]) * (f[3] - f[1])
                if a < ba:
                    best, ba = f, a
        return best

    def other_cell(self, a, c) -> bool:
        """a and c lie in two different cells (each has a cell and they are not the same)."""
        fa, fc = self.cell_of(a), self.cell_of(c)
        return fa is not None and fc is not None and fa != fc


def _is_box_path(d) -> bool:
    """A drawing is a box (cell, field, banner) when it is a rectangle / quad, or a short closed path of straight
    lines whose parts are all horizontal or vertical – not a long connector or arrow whose bounding box only looks
    like a frame."""
    its = d.get("items") or []
    if any(i[0] in ("re", "qu") for i in its):
        return True
    ls = [i for i in its if i[0] == "l"]
    if not ls or len(ls) != len(its) or len(ls) > 6:
        return False
    ok = all(abs(i[1].x - i[2].x) < 0.6 or abs(i[1].y - i[2].y) < 0.6 for i in ls)
    if ok and len(ls) == 3 and not d.get("closePath") and d.get("fill") is not None:
        # three sides of a filled bar (the fill closes it); one line doubled three times is no box
        return any(abs(i[1].x - i[2].x) > 4 for i in ls) and any(abs(i[1].y - i[2].y) > 4 for i in ls)
    return ok and (d.get("closePath") or len(ls) >= 4)


def detect(page) -> Elements:
    el = Elements()
    pw, ph = page.rect.width, page.rect.height
    try:
        drawings = page.get_drawings()
    except Exception:                                          # noqa: BLE001
        return el
    # opaque fills drawn LATER than a rule hide it ('a connector line under a black flow-chart box')
    fills = [(k, d["rect"]) for k, d in enumerate(drawings)
             if d.get("fill") is not None and (d.get("fill_opacity") is None or d["fill_opacity"] >= 0.9)
             and d["rect"].width >= 12 and d["rect"].height >= 8]

    def visible(k, a0, a1, fixed, vertical):
        segs = [(a0, a1)]
        for kk, fr in fills:
            if kk <= k:
                continue
            lo, hi = (fr.y0, fr.y1) if vertical else (fr.x0, fr.x1)
            if not ((fr.x0 < fixed < fr.x1) if vertical else (fr.y0 < fixed < fr.y1)):
                continue
            nxt = []
            for s0, s1 in segs:
                if hi <= s0 or lo >= s1:
                    nxt.append((s0, s1))
                    continue
                if lo > s0:
                    nxt.append((s0, lo))
                if hi < s1:
                    nxt.append((hi, s1))
            segs = nxt
        return [s for s in segs if s[1] - s[0] >= 8]

    for k, d in enumerate(drawings):
        r = d["rect"]
        w, h = r.width, r.height
        if max(w, h) < 3:
            continue
        if h <= 2.5 and w >= 12:
            y = (r.y0 + r.y1) / 2
            el.hlines += [(y, a, b) for a, b in visible(k, r.x0, r.x1, y, False)]
        elif w <= 2.5 and h >= 8:
            x = (r.x0 + r.x1) / 2
            el.vlines += [(x, a, b) for a, b in visible(k, r.y0, r.y1, x, True)]
        elif 4 <= w <= 30 and 4 <= h <= 30 and 0.6 <= w / h <= 1.6:
            el.checkboxes.append((r.x0, r.y0, r.x1, r.y1))
        elif w >= 15 and h >= 8 and (w < 0.98 * pw or h < 0.98 * ph) and w * h < 0.6 * pw * ph \
                and _is_box_path(d):
            el.frames.append((r.x0, r.y0, r.x1, r.y1))
            # the four edges of a frame are rules too
            el.hlines += [(r.y0, r.x0, r.x1), (r.y1, r.x0, r.x1)]
            el.vlines += [(r.x0, r.y0, r.y1), (r.x1, r.y0, r.y1)]
    return el
