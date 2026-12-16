"""dtlayout.features – measures a PDF page: what is on it, without any translation.

Everything is plain geometry read from the file (PyMuPDF): text, fonts, pictures, lines, boxes, check boxes.
The numbers feed `doctype.classify` and the element rules.  No model, no network."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List

import fitz

SCRIPTS = (("latin", r"[A-Za-zÀ-ÿĀ-ž]"), ("arabic", r"[؀-ۿݐ-ݿ]"),
           ("cjk", r"[぀-ヿ㐀-鿿가-힯]"), ("cyrillic", r"[Ѐ-ӿ]"),
           ("greek", r"[Ͱ-Ͽ]"), ("hebrew", r"[֐-׿]"), ("devanagari", r"[ऀ-ॿ]"))


@dataclass
class PageFeatures:
    pno: int
    width: float
    height: float
    chars: int = 0
    words: int = 0
    blocks: int = 0
    lines: int = 0
    images: int = 0
    image_cover: float = 0.0          # share of the page covered by pictures (0..1)
    text_cover: float = 0.0           # share of the page covered by text boxes
    h_rules: int = 0                  # long thin horizontal lines / rectangles
    v_rules: int = 0
    boxes: int = 0                    # rectangles that are not rules (cells, frames)
    checkboxes: int = 0               # small squares (4..16 pt): check boxes / tick fields
    fonts: int = 0
    body_size: float = 0.0            # most common font size (by characters)
    max_size: float = 0.0
    coloured_chars: float = 0.0       # share of characters that are not black
    bold_chars: float = 0.0
    scripts: Dict[str, float] = field(default_factory=dict)   # share of letters per script
    text: str = ""

    @property
    def has_text(self) -> bool:
        return self.chars >= 20

    @property
    def grid(self) -> int:
        """Table / form character: crossing horizontal and vertical rules plus cells."""
        return min(self.h_rules, self.v_rules) + self.boxes // 4


def page_features(page) -> PageFeatures:
    r = page.rect
    f = PageFeatures(page.number, r.width, r.height)
    area = max(1.0, r.width * r.height)
    data = page.get_text("dict", flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
    sizes: Dict[float, int] = {}
    fonts, col, bold, txt = set(), 0, 0, []
    try:
        for im in page.get_image_info():                 # pictures (the text dict above leaves them out)
            x0, y0, x1, y1 = im["bbox"]
            f.images += 1
            f.image_cover += max(0.0, min(x1, r.x1) - max(x0, r.x0)) * max(0.0, min(y1, r.y1) - max(y0, r.y0)) / area
    except Exception:                                    # noqa: BLE001
        pass
    for b in data["blocks"]:
        if b["type"] == 1:
            continue
        f.blocks += 1
        x0, y0, x1, y1 = b["bbox"]
        f.text_cover += max(0.0, (x1 - x0) * (y1 - y0)) / area
        for ln in b["lines"]:
            f.lines += 1
            for s in ln["spans"]:
                t = s["text"]
                n = len(t.strip())
                if not n:
                    continue
                f.chars += n
                txt.append(t)
                fonts.add(s["font"])
                sz = round(s["size"] * 2) / 2
                sizes[sz] = sizes.get(sz, 0) + n
                f.max_size = max(f.max_size, s["size"])
                c_ = s["color"] & 0xFFFFFF                # "coloured" = clearly not black / grey
                if max(c_ >> 16, (c_ >> 8) & 255, c_ & 255) - min(c_ >> 16, (c_ >> 8) & 255, c_ & 255) > 40:
                    col += n
                if s["flags"] & 16 or "bold" in s["font"].lower():
                    bold += n
    f.text = " ".join(txt)
    f.words = len(f.text.split())
    f.fonts = len(fonts)
    f.body_size = max(sizes, key=sizes.get) if sizes else 0.0
    f.coloured_chars = col / f.chars if f.chars else 0.0
    f.bold_chars = bold / f.chars if f.chars else 0.0
    f.image_cover = min(1.0, f.image_cover)
    f.text_cover = min(1.0, f.text_cover)
    if f.text:
        tot = {k: len(re.findall(p, f.text)) for k, p in SCRIPTS}
        s = sum(tot.values()) or 1
        f.scripts = {k: v / s for k, v in tot.items() if v}
    try:
        for d in page.get_drawings():
            rc = d["rect"]
            w, h = rc.width, rc.height
            if max(w, h) < 2:
                continue
            if h <= 2.5 and w >= 40:
                f.h_rules += 1
            elif w <= 2.5 and h >= 40:
                f.v_rules += 1
            elif 4 <= w <= 16 and 4 <= h <= 16 and abs(w - h) <= 2.5:
                f.checkboxes += 1
            elif w >= 12 and h >= 8:
                f.boxes += 1
    except Exception:                                    # noqa: BLE001  (damaged drawing data)
        pass
    return f


def document_features(doc, sample: int = 6) -> List[PageFeatures]:
    """The features of up to `sample` pages spread over the file (first page always)."""
    n = doc.page_count
    idx = sorted({0, *(round(k * (n - 1) / max(1, sample - 1)) for k in range(sample))}) if n else []
    return [page_features(doc[i]) for i in idx]
