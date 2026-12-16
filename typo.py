"""dtlayout.typo – letter-height matching between scripts.

The same point size looks very different in Latin, Persian/Arabic, Hebrew or Chinese: a Persian line at 12 pt can be
clearly smaller (or larger) than the English capitals it replaces.  Instead of equal font *sizes* we make equal letter
*heights*: the height of a reference letter of the target font (alef for Arabic script, alef for Hebrew, a Han
character for CJK) is brought to the cap height of the Latin original (0.716 em, Helvetica / Arial)."""
from __future__ import annotations

import json
import statistics
import threading
from pathlib import Path
from typing import Dict, Optional

# THE SIZE RULES OF THE USER (one code for the model and the program – book_translator and dtlayout.idcard call it):
#  A. Equal LETTER HEIGHT, not equal point size: a Persian / Arabic / Hebrew / CJK translation is as tall as the
#     Latin original.  The equivalence of every font is MEASURED once by its geometry (reference letter height in
#     em) and stored in a table file (TABLE_FILE) – "Arial 18 = B Yaghut 15" – never computed again.
#  B. Latin words kept inside a non-Latin translation: Calibri (else Arial), equal height first and then about two
#     sizes smaller (measured by the user: B Yaghut 18 = Calibri 17 = Arial 15 in height -> Calibri ~15 beside
#     Yaghut 18).
TABLE_FILE: Path = Path.home() / ".pdf_book_translator" / "size_table.json"   # (set to APP_DIR by the program)
LATIN_IN_TARGET = 0.80                    # rule B: "two sizes smaller" after the equal height
_LOCK = threading.Lock()
_TABLE: Optional[Dict[str, float]] = None

LATIN_CAP = 0.716
REFERENCE = {"fa": "ا", "ar": "ا", "ur": "ا", "ps": "ا", "ku": "ا", "sd": "ا", "ug": "ا",
             "he": "ל", "yi": "ל", "zh": "国", "ja": "国", "ko": "한"}
ACTIVE = False                            # set per job by policy.prepare (forms / brochures only)
LIMITS = (0.85, 1.3)                       # never change a size by more than this: layouts stay stable


def _load() -> Dict[str, float]:
    global _TABLE
    if _TABLE is None:
        try:
            _TABLE = json.loads(Path(TABLE_FILE).read_text("utf-8"))
        except Exception:                # noqa: BLE001
            _TABLE = {}
    return _TABLE


def _measure(fontfile, letter: str) -> float:
    """The real ink height (em) of one letter: written at 200 pt and measured (Font.glyph_bbox gives the box of
    the WHOLE font, not of the letter)."""
    try:
        import fitz
        import numpy as np
        f = fitz.Font(fontfile=str(fontfile))
        if not f.has_glyph(ord(letter)):
            return 0.0
        d = fitz.open()
        p = d.new_page(width=400, height=400)
        p.insert_font(fontname="m", fontfile=str(fontfile))
        p.insert_text((80, 300), letter, fontname="m", fontsize=200)
        pix = p.get_pixmap(dpi=72, colorspace=fitz.csGRAY)
        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
        rows = np.where((a < 128).any(axis=1))[0]
        d.close()
        return float(rows[-1] - rows[0] + 1) / 200.0 if len(rows) else 0.0
    except Exception:                    # noqa: BLE001
        return 0.0


def letter_height(fontfile, letter: str) -> float:
    """Height (em) of `letter` in `fontfile`, from the size table; measured once by the glyph's geometry."""
    key = f"{Path(str(fontfile)).name}|{letter}"
    with _LOCK:
        t = _load()
        if key in t:
            return t[key]
        h = _measure(fontfile, letter)
        if h > 0.05:
            t[key] = round(h, 4)
            try:
                Path(TABLE_FILE).parent.mkdir(parents=True, exist_ok=True)
                Path(TABLE_FILE).write_text(json.dumps(t, ensure_ascii=False, indent=1), "utf-8")
            except OSError:
                pass
        return h


def reference_height(fontfile, lang: str) -> float:
    """Height (em) of the reference letter of the target script (alef, lamed, a Han character …); Latin: 'H'."""
    h = letter_height(fontfile, REFERENCE.get(lang, "H"))
    return h if h > 0.05 else 0.62


def size_for_cap(cap: float, fontfile, lang: str) -> float:
    """Rule A for pictures: the font size (same unit as `cap`) whose reference letter is `cap` tall."""
    return cap / reference_height(fontfile, lang)


def equal_size(src_size: float, target_font, lang: str, src_font=None) -> float:
    """Rule A for text: the target size with the letter height of `src_size` in `src_font` (Arial when unknown):
    equal_size(18, 'B Yaghut') = 15 (the user's own measurement)."""
    src_cap = letter_height(src_font, "H") if src_font else 0.0
    return src_size * (src_cap if src_cap > 0.05 else LATIN_CAP) / reference_height(target_font, lang)


def latin_ratio(target_font, latin_font, lang: str) -> float:
    """Rule B: size of a kept Latin word / size of the non-Latin text around it."""
    lcap = letter_height(latin_font, "H") if latin_font else 0.0
    tcap = letter_height(target_font, REFERENCE.get(lang, "H")) if target_font and REFERENCE.get(lang) else 0.0
    return max(0.6, min(0.95, LATIN_IN_TARGET * (tcap or 0.6) / (lcap or 0.644)))


def cap_factor(fontfile: Optional[Path], lang: str) -> float:
    """Size factor (1.0 = unchanged) that equalises the letter height of `fontfile` with Latin capitals."""
    ref = REFERENCE.get(lang)
    if not ref or not fontfile:
        return 1.0
    try:
        h = letter_height(fontfile, ref)        # em units (1.0 = font size), measured once, from the table
        if h <= 0.05:
            return 1.0
        return max(LIMITS[0], min(LIMITS[1], LATIN_CAP / h))
    except Exception:                    # noqa: BLE001
        return 1.0


# ---------------------------------------------------------------- weight of fonts that do not tell it
def stroke_width(page, box, size: float, dpi: int = 216) -> float:
    """Mean stroke width of the printed letters in `box`, in em (regular text about 0.08–0.10, bold 0.13 and more).
    Measured in the picture: 2 x ink area / length of the outline.  Needed for variable fonts: 'ABCVariable-Regular'
    is the name of its bold text too."""
    try:
        import fitz
        import numpy as np
        pix = page.get_pixmap(clip=fitz.Rect(box), dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width].astype(np.float32)
        lo, hi = float(a.min()), float(a.max())
        if hi - lo < 60 or a.size < 50:
            return 0.0
        bg = float(np.median(a))
        ink = (np.abs(a - bg) / max(abs(lo - bg), abs(hi - bg)))
        area = float(ink.sum())
        edge = float(np.hypot(*np.gradient(ink)).sum())        # (the outline: one unit of ink step per unit length)
        return 2.0 * area / max(edge, 1e-3) / (size * dpi / 72.0)
    except Exception:                    # noqa: BLE001
        return 0.0


VARIABLE = ("variable", "vf-", "-vf", "varfont")


def missing_chars(fontfile, chars: str) -> str:
    """The characters of `chars` the font cannot draw (B Yaghut has no em dash: it was printed as a box)."""
    try:
        import fitz
        f = fitz.Font(fontfile=str(fontfile))
        return "".join(c for c in sorted(set(chars)) if ord(c) > 32 and not (0x2000 <= ord(c) <= 0x200f or 0x2028 <= ord(c) <= 0x202f)
                       and not f.has_glyph(ord(c)))
    except Exception:                    # noqa: BLE001
        return ""


def mark_bold(page, data: dict, limit: float = 0.104) -> int:
    """Sets the bold flag of the spans of a variable font from their measured stroke width; a line that is bold only
    in its first words is cut into two spans.  Returns the number of bold spans."""
    spans = [(ln, s) for b in data.get("blocks", []) for ln in b.get("lines", []) for s in ln["spans"]
             if any(v in s.get("font", "").lower() for v in VARIABLE) and sum(c.isalpha() for c in s["text"]) >= 2
             and not s["flags"] & 16]
    if not spans:
        return 0
    n, raw = 0, None
    for ln, s in spans:
        w = stroke_width(page, s["bbox"], s["size"])
        if w >= 0.113 or (w >= limit and len(s["text"].split()) <= 1):
            s["flags"] |= 16
            n += 1
            continue
        if w < 0.0885 or len(s["text"].split()) < 2:
            continue
        if raw is None:
            raw = {}
            for b in page.get_text("rawdict", flags=0)["blocks"]:
                for l2 in b.get("lines", []):
                    for s2 in l2["spans"]:
                        raw[(round(s2["bbox"][0]), round(s2["bbox"][1]))] = s2["chars"]
        chars = raw.get((round(s["bbox"][0]), round(s["bbox"][1])))
        if not chars or "".join(c["c"] for c in chars).strip() != s["text"].strip():
            if w >= limit:
                s["flags"] |= 16
                n += 1
            continue
        words, cur = [], []                                    # [chars of a word with the blank behind it]
        for c in chars:
            cur.append(c)
            if c["c"].isspace() or c["c"] in "—–":
                words.append(cur)
                cur = []
        if cur:
            words.append(cur)
        flag = []
        for wd in words:
            ink = [c for c in wd if c["c"].strip() and c["c"] not in "—–-.,:;()"]
            if sum(c["c"].isalpha() for c in ink) < 2:
                flag.append(None)                              # (a single letter: like the word after it)
                continue
            bx = (ink[0]["bbox"][0], min(c["bbox"][1] for c in ink), ink[-1]["bbox"][2], max(c["bbox"][3] for c in ink))
            flag.append(stroke_width(page, bx, s["size"]) >= limit)
        for i in range(len(flag) - 1, -1, -1):
            if flag[i] is None:
                flag[i] = flag[i + 1] if i + 1 < len(flag) else (flag[i - 1] if i else False)
        flag = [bool(f) for f in flag]
        for i in range(1, len(flag) - 1):                      # (one word between two of the other kind: noise)
            if flag[i - 1] == flag[i + 1] != flag[i]:
                flag[i] = flag[i - 1]
        if not any(flag):
            continue
        parts, k = [], 0
        while k < len(words):
            j = k
            while j + 1 < len(words) and flag[j + 1] == flag[k]:
                j += 1
            cs = [c for wd in words[k:j + 1] for c in wd]
            t = dict(s, text="".join(c["c"] for c in cs), flags=s["flags"] | (16 if flag[k] else 0),
                     bbox=(cs[0]["bbox"][0], s["bbox"][1], cs[-1]["bbox"][2], s["bbox"][3]))
            t["origin"] = cs[0]["origin"]
            parts.append(t)
            k = j + 1
        i = next(i for i, q in enumerate(ln["spans"]) if q is s)
        ln["spans"][i:i + 1] = parts
        n += 1
    return n


def strokes(page, lines) -> list:
    """[x0, y0, x1, y1, stroke width] of the lines – measured on the ORIGINAL page, before its letters are removed."""
    return [[*map(float, b[:4]), round(stroke_width(page, b[:4], 0.8 * (b[3] - b[1])), 4)] for b in lines]


def mark_bold_ocr(page, data: dict, known: list = ()) -> int:
    """Pages that were read by OCR have no weights: a line whose strokes are much fatter than those of the page
    (titles, headings) is bold."""
    ls = []
    for b in data.get("blocks", []):
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"])
            if sum(c.isalpha() for c in t) >= 4 and ln["spans"]:
                w = stroke_width(page, ln["bbox"], statistics.median(s["size"] for s in ln["spans"])) if not known else 0.0
                x0, y0, x1, y1 = ln["bbox"]
                for k in known or ():                          # (a page whose letters were taken out: measured before)
                    if min(x1, k[2]) - max(x0, k[0]) > 0.6 * (x1 - x0) and min(y1, k[3]) - max(y0, k[1]) > 0.5 * (y1 - y0):
                        w = k[4]
                if w > 0:
                    ls.append((w, ln))
    if len(ls) < 4:
        return 0
    med, n = statistics.median(w for w, _l in ls), 0
    for w, ln in ls:
        if w >= (1.42 if known else 1.3) * med and w >= 0.1:
            n += 1
            for s in ln["spans"]:
                s["flags"] = s.get("flags", 0) | 16
    return n


def _digit_shape(fontfile, ch: str):
    """The digit as a small black and white picture of its own box (size and position do not count)."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("L", (160, 200), 0)
    ImageDraw.Draw(im).text((30, 20), ch, font=ImageFont.truetype(str(fontfile), 100), fill=255)
    box = im.getbbox()
    return None if box is None else im.crop(box).resize((24, 24)), (box[2] - box[0]) / max(1, box[3] - box[1])


_ARDIG: dict = {}


def arabic_digits(fontfile) -> bool:
    """True when the font draws the Persian digits ۴ ۶ with the Arabic shapes ٤ ٦ (B Yaghut does, B Nazanin does
    not): numbers must then come from another font, or a Persian page shows Arabic numbers.  The shapes are looked
    at (compared with those of Tahoma): most old Persian fonts use one glyph for both characters."""
    key = str(fontfile)
    if key in _ARDIG:
        return _ARDIG[key]
    bad = 0
    try:
        from PIL import ImageChops, ImageStat
        ref = "C:/Windows/Fonts/tahoma.ttf"
        for fa, ar in (("\u06f4", "\u0664"), ("\u06f6", "\u0666")):
            g, _r = _digit_shape(fontfile, fa)
            d = [ImageStat.Stat(ImageChops.difference(g, _digit_shape(ref, c)[0])).mean[0] for c in (fa, ar)]
            bad += d[1] < d[0]
    except Exception:                    # noqa: BLE001
        bad = 0
    _ARDIG[key] = bad == 2
    return _ARDIG[key]


def digit_font():
    """A font of this computer with good Persian digits that goes with a book face: {'regular', 'bold'} or None."""
    import os
    from pathlib import Path
    own = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Windows/Fonts"
    for r, b in (("B Nazanin_YasDL.com.ttf", "B Nazanin Bold_YasDL.com.ttf"), ("BNazanin.ttf", "BNaznnBd.ttf"),
                 ("B Mitra_YasDL.com.ttf", "B Mitra Bold_YasDL.com.ttf"), ("tahoma.ttf", "tahomabd.ttf")):
        for root in (Path("C:/Windows/Fonts"), own):
            p = root / r
            if p.is_file() and not arabic_digits(p):
                q = p.with_name(b)
                return {"regular": p, "bold": q if q.is_file() else None}
    return None
