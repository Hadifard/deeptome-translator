"""dtlayout.parser – 4.5: the Parser of the editor (like "Edit Object > All" of Foxit PDF Editor).

Every drawn thing of a PDF page becomes a part of its own, as small as the PDF itself draws it:

    line       one horizontal or vertical rule (a table line, an underline …); touching pieces of one rule
               with the same colour and width are one line
    frame      a stroked rectangle (a cell, a field, a banner) – its fill, if it has one, goes with it
    fill       a filled rectangle without an outline (the coloured background of a cell, a band, a highlight)
    checkbox   a small square
    shape      anything else that is drawn (curves, slanted lines, arrows, logos made of paths)
    picture    one picture of the page

A table drawn as ONE path with hundreds of lines gives hundreds of parts here (dtlayout.elements only knew whole
drawings).  There is no limit to the number of parts.

Pure geometry and colours: the input is a PyMuPDF page (only get_drawings() and get_image_info() are used)."""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence

TOL = 0.6          # (points) a line is horizontal / vertical when its ends differ less than this
THIN = 2.5         # a filled rectangle thinner than this is a rule
HALF = 2.5         # half the height of the box of a line part (so that it can be clicked)


def hexc(c) -> Optional[str]:
    if not c:
        return None
    try:
        return "#%02X%02X%02X" % tuple(int(round(max(0.0, min(1.0, float(v))) * 255)) for v in list(c)[:3])
    except Exception:                                          # noqa: BLE001
        return None


def _white(h: Optional[str]) -> bool:
    if not h:
        return True
    r, g, b = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)
    return min(r, g, b) >= 250


def _box(x0, y0, x1, y1) -> List[float]:
    return [round(min(x0, x1), 2), round(min(y0, y1), 2), round(max(x0, x1), 2), round(max(y0, y1), 2)]


def _rect_part(r, d: dict, pw: float, ph: float, under=()) -> Optional[dict]:
    """A rectangle item of a drawing -> a line / checkbox / frame / fill part (None: nothing to show).
    under: the coloured fills drawn before it – a white rectangle on one of them is seen (a check box, a field)."""
    x0, y0, x1, y1 = min(r.x0, r.x1), min(r.y0, r.y1), max(r.x0, r.x1), max(r.y0, r.y1)
    w, h = x1 - x0, y1 - y0
    if max(w, h) < 2:
        return None
    if w * h >= 0.95 * pw * ph:                                # the paper itself
        return None
    t = d.get("type") or ""
    stroke = "s" in t and d.get("color") is not None
    fill = hexc(d.get("fill")) if "f" in t else None
    col = hexc(d.get("color")) if stroke else None
    lw = float(d.get("width") or 1.0) if stroke else 0.0
    if not stroke and fill is None:
        return None
    if not stroke and _white(fill):                            # white on white: nothing to see
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        if not any(u[0] <= cx <= u[2] and u[1] <= cy <= u[3] for u in under):
            return None
    if not stroke and (h <= THIN or w <= THIN):                # a filled bar this thin is a rule
        if h <= THIN and w >= 3:
            ym = (y0 + y1) / 2
            return {"kind": "line", "bbox": _box(x0, ym - HALF, x1, ym + HALF), "dir": "h",
                    "style": {"color": fill, "lw": max(0.3, round(h, 2)), "fill": None}}
        if w <= THIN and h >= 3:
            xm = (x0 + x1) / 2
            return {"kind": "line", "bbox": _box(xm - HALF, y0, xm + HALF, y1), "dir": "v",
                    "style": {"color": fill, "lw": max(0.3, round(w, 2)), "fill": None}}
        return None
    st = {"color": col or fill or "#000000", "lw": round(lw, 2), "fill": fill}
    if (stroke or _white(fill)) and 4 <= w <= 30 and 4 <= h <= 30 and 0.6 <= w / max(h, 1e-6) <= 1.6:
        return {"kind": "checkbox", "bbox": _box(x0, y0, x1, y1), "style": st}
    if stroke:
        return {"kind": "frame", "bbox": _box(x0, y0, x1, y1), "style": st}
    return {"kind": "fill", "bbox": _box(x0, y0, x1, y1), "style": st}


def _seg_part(p, q, d: dict) -> Optional[dict]:
    """A straight line item -> a horizontal / vertical line part (None: slanted, short or not stroked)."""
    if "s" not in (d.get("type") or "") or d.get("color") is None:
        return None
    st = {"color": hexc(d.get("color")) or "#000000", "lw": round(float(d.get("width") or 1.0), 2), "fill": None}
    if abs(p.y - q.y) < TOL and abs(p.x - q.x) >= 3:
        ym = (p.y + q.y) / 2
        return {"kind": "line", "bbox": _box(p.x, ym - HALF, q.x, ym + HALF), "dir": "h", "style": st}
    if abs(p.x - q.x) < TOL and abs(p.y - q.y) >= 3:
        xm = (p.x + q.x) / 2
        return {"kind": "line", "bbox": _box(xm - HALF, p.y, xm + HALF, q.y), "dir": "v", "style": st}
    return None


def _closed_square(segs: Sequence[dict]) -> Optional[List[float]]:
    """Four lines of one path that close a small square: a check box drawn with lines."""
    if len(segs) != 4:
        return None
    xs = [s["bbox"][0] for s in segs] + [s["bbox"][2] for s in segs]
    ys = [s["bbox"][1] for s in segs] + [s["bbox"][3] for s in segs]
    x0, x1, y0, y1 = min(xs) + HALF, max(xs) - HALF, min(ys) + HALF, max(ys) - HALF
    hs = [s for s in segs if s["dir"] == "h"]
    if len(hs) != 2:
        return None
    x0, x1 = min(s["bbox"][0] for s in hs), max(s["bbox"][2] for s in hs)
    w, h = x1 - x0, y1 - y0
    if 4 <= w <= 30 and 4 <= h <= 30 and 0.6 <= w / max(h, 1e-6) <= 1.6:
        return [x0, y0, x1, y1]
    return None


def _join_lines(lines: List[dict]) -> List[dict]:
    """Touching pieces of one rule (same direction, place, colour and width) -> one line."""
    out: List[dict] = []
    groups: Dict[tuple, List[dict]] = {}
    for ln in lines:
        b, st = ln["bbox"], ln["style"]
        pos = round((b[1] + b[3]) / 2 if ln["dir"] == "h" else (b[0] + b[2]) / 2, 1)
        groups.setdefault((ln["dir"], pos, st["color"], st["lw"]), []).append(ln)
    for (dr, _pos, _c, _w), gs in groups.items():
        a, c = (0, 2) if dr == "h" else (1, 3)
        gs.sort(key=lambda q: q["bbox"][a])
        run = None
        for ln in gs:
            if run is not None and ln["bbox"][a] <= run["bbox"][c] + 1.0:
                run["bbox"][c] = max(run["bbox"][c], ln["bbox"][c])
                continue
            run = {"kind": "line", "dir": dr, "bbox": list(ln["bbox"]), "style": dict(ln["style"])}
            out.append(run)
    return out


# ---------------------------------------------------------------- what a picture / a drawing / a text block IS
def _pixels(page, xref: int):
    """The pixels of a picture of the page (RGB, at most ~240 px wide) as a numpy array, or None."""
    if not xref:
        return None
    try:
        import fitz
        import numpy as np
        pix = fitz.Pixmap(page.parent, xref)
        if pix.alpha:
            pix = fitz.Pixmap(pix, 0)
        if pix.n != 3:
            pix = fitz.Pixmap(fitz.csRGB, pix)
        while pix.width > 1600:
            pix.shrink(1)
        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    except Exception:                                          # noqa: BLE001
        return None


def _ink_hue(r, g, b) -> str:
    if b > r + 30 and b > g + 10:
        return "blue"
    if r > g + 30 and b > g + 30:
        return "violet"
    if r > g + 50 and r > b + 30:
        return "red"
    return ""


def picture_kind(arr, box: Sequence[float], pw: float, ph: float) -> str:
    """photo / stamp / signature / logo / picture – from its pixels, its shape and its place on the page."""
    w, h = box[2] - box[0], box[3] - box[1]
    small = w * h < 0.06 * pw * ph
    near_edge = box[1] < 0.2 * ph or box[3] > 0.88 * ph
    if arr is None or arr.size == 0:
        return "logo" if small and near_edge else "picture"
    import numpy as np
    try:                                                       # the same scale for every picture: 2 px a point
        from PIL import Image
        tw, th = max(8, int(round(w * 2))), max(8, int(round(h * 2)))
        if (arr.shape[1], arr.shape[0]) != (tw, th):
            arr = np.asarray(Image.fromarray(arr).resize((tw, th), Image.BILINEAR))
    except Exception:                                          # noqa: BLE001
        pass
    a = arr.astype(np.int16)
    mx, mn = a.max(axis=2), a.min(axis=2)
    ink = mx < 225                                             # not paper
    f = float(ink.mean())
    if f < 0.003:
        return "picture"
    sat = (mx - mn)[ink]
    px = a[ink]
    r, g, b = px[:, 0], px[:, 1], px[:, 2]
    hues = {"blue": (b > r + 30) & (b > g + 10), "violet": (r > g + 30) & (b > g + 30) & ~((b > r + 30) & (b > g + 10)),
            "red": (r > g + 50) & (r > b + 30) & ~((r > g + 30) & (b > g + 30))}
    coloured = hues["blue"] | hues["violet"] | hues["red"]
    col_share = float(coloured.mean()) if len(px) else 0.0
    one_hue = max(float(v.mean()) for v in hues.values()) / max(col_share, 1e-6) if col_share else 0.0
    green = float(((g > r + 25) & (g > b + 10)).mean())
    grey_std = float(mx[ink].std()) if len(px) else 0.0
    q = (px // 32).astype(np.int32)                            # how many tones: a drawn logo has few, ink has many
    keys = q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2]
    top3 = float(np.sort(np.bincount(keys))[-3:].sum()) / max(len(keys), 1)
    full = ink[1:-1, 1:-1] & ink[:-2, 1:-1] & ink[2:, 1:-1] & ink[1:-1, :-2] & ink[1:-1, 2:]
    solid = float(full.sum()) / max(float(ink[1:-1, 1:-1].sum()), 1.0)     # thick shapes vs thin pen lines
    aspect = w / max(h, 1e-6)
    if f > 0.55 and grey_std > 30 and float((sat > 25).mean()) > 0.2:
        return "photo"                                         # a photo / portrait: full of mid tones and colours
    if col_share > 0.6 and one_hue > 0.85 and green < 0.05 and top3 < 0.7 and solid < 0.58 \
            and 0.6 <= aspect <= 1.7 and 0.03 <= f <= 0.6 and w >= 30:
        return "stamp"                                         # ink of ONE colour, many shades, thin lines, round
    if f < 0.15 and aspect >= 1.6 and h >= 15 and solid < 0.58 and top3 < 0.75 \
            and (col_share > 0.5 or float((mx[ink] < 120).mean()) > 0.5):
        return "signature"                                     # thin, sparse, uneven pen strokes, wide
    if small and near_edge and 0.2 <= aspect <= 5 and (col_share > 0.15 or green > 0.15 or float((sat > 60).mean()) > 0.2):
        return "logo"                                          # a coloured mark at the top / bottom of the page
    return "picture"


def _vector_kind(part: dict, n_curves: int, d: dict) -> str:
    """A drawing made of curves: a signature (many curves, wide, dark or blue pen) or a stamp (round, coloured)."""
    b = part["bbox"]
    w, h = b[2] - b[0], b[3] - b[1]
    c = d.get("color")
    rgb = [int(round(v * 255)) for v in (c or [0, 0, 0])[:3]]
    hue = _ink_hue(*rgb) if c else ""
    if n_curves >= 15 and w >= 40 and w / max(h, 1e-6) >= 1.6 and d.get("fill") is None \
            and (hue == "blue" or max(rgb) < 90):
        return "signature"
    if n_curves >= 8 and w >= 40 and 0.7 <= w / max(h, 1e-6) <= 1.4 and hue:
        return "stamp"
    return ""


_CAPTION = re.compile(r"^\s*(fig(ure)?\.?|table|chart|image|plate|photo|abb\.?|abbildung|tabelle|شکل|جدول|تصویر|نمودار)"
                      r"\s*[\d٠-٩۰-۹IVXivx]+", re.I)
_REFS = re.compile(r"^\s*(references|bibliography|literature( cited)?|works cited|literatur|quellen|منابع|مراجع|"
                   r"فهرست منابع)\s*$", re.I)
_REF_ITEM = re.compile(r"^\s*(\[\d+\]|\d+\.\s|[A-Z][a-zA-Z\-']+,\s*[A-Z]\.)")


def text_roles(blocks: Sequence[dict]) -> List[str]:
    """What every text block of the document is: heading / caption / authors / references / paragraph.
    blocks: [{pi, bbox, text, size, bold, heading}, …] in reading order (text: the ORIGINAL words if known)."""
    sizes = sorted(float(b.get("size") or 10) for b in blocks) or [10.0]
    body = sizes[len(sizes) // 2]
    roles: List[str] = []
    in_refs = False
    title_seen: Dict[int, bool] = {}
    for b in blocks:
        t = " ".join(str(b.get("text") or "").split())
        words = len(t.split())
        size = float(b.get("size") or body)
        if _REFS.match(t):
            roles.append("heading")
            in_refs = True
            continue
        if _CAPTION.match(t):
            roles.append("caption")
            continue
        head = bool(b.get("heading")) or (size >= 1.2 * body and words <= 20) or \
            (bool(b.get("bold")) and words <= 12 and not t.endswith("."))
        if head:
            roles.append("heading")
            in_refs = False
            title_seen[int(b.get("pi", 0))] = True
            continue
        if in_refs or _REF_ITEM.match(t) and in_refs:
            roles.append("references")
            continue
        pi = int(b.get("pi", 0))
        if pi == 0 and title_seen.get(0) and not any(r_ == "paragraph" for r_ in roles) and words <= 30 \
                and not t.endswith(".") and (t.count(",") >= 1 or " and " in t or " & " in t or "؛" in t or "،" in t):
            roles.append("authors")                            # the names under the title of the first page
            continue
        roles.append("paragraph")
    return roles


def parse_page(page) -> List[dict]:
    """All the parts of a page (page points): [{kind, bbox, style?, dir?}, …], pictures last."""
    pw, ph = page.rect.width, page.rect.height
    parts: List[dict] = []
    lines: List[dict] = []
    try:
        drawings = page.get_drawings()
    except Exception:                                          # noqa: BLE001
        drawings = []
    under: List[List[float]] = []                              # the coloured fills so far (and the pictures)
    try:
        under += [list(im["bbox"]) for im in page.get_image_info() if im.get("bbox")]
    except Exception:                                          # noqa: BLE001
        pass
    for d in drawings:
        items = d.get("items") or []
        n0 = len(parts)
        segs: List[dict] = []
        other = False
        for it in items:
            op = it[0]
            if op in ("re", "qu"):
                p_ = _rect_part(it[1] if op == "re" else it[1].rect, d, pw, ph, under)
                if p_:
                    (lines if p_["kind"] == "line" else parts).append(p_)
                    f_ = (p_.get("style") or {}).get("fill")
                    if p_["kind"] in ("fill", "frame") and f_ and not _white(f_):
                        under.append(p_["bbox"])
            elif op == "l":
                s_ = _seg_part(it[1], it[2], d)
                if s_:
                    segs.append(s_)
                else:
                    other = True
            else:                                              # curves …
                other = True
        sq = _closed_square(segs) if not other else None
        if sq:
            parts.append({"kind": "checkbox", "bbox": _box(*sq),
                          "style": {"color": segs[0]["style"]["color"], "lw": segs[0]["style"]["lw"],
                                    "fill": hexc(d.get("fill")) if "f" in (d.get("type") or "") else None}})
        elif segs and not other and len(segs) == 4 and d.get("fill") is not None and "f" in (d.get("type") or ""):
            # a filled cell drawn with four lines: its outline lines AND its background
            lines.extend(segs)
            r = d["rect"]
            f_ = hexc(d.get("fill"))
            if f_ and not _white(f_):
                parts.append({"kind": "fill", "bbox": _box(r.x0, r.y0, r.x1, r.y1),
                              "style": {"color": f_, "lw": 0.0, "fill": f_}})
        else:
            lines.extend(segs)
        if other:
            r = d["rect"]
            if max(r.width, r.height) >= 2 and r.width * r.height < 0.95 * pw * ph:
                parts.append({"kind": "shape", "bbox": _box(r.x0, r.y0, r.x1, r.y1),
                              "style": {"color": hexc(d.get("color")) or hexc(d.get("fill")) or "#000000",
                                        "lw": round(float(d.get("width") or 1.0), 2), "fill": hexc(d.get("fill"))}})
        if other and len(parts) > n0 and parts[-1]["kind"] == "shape":
            k_ = _vector_kind(parts[-1], sum(1 for it in items if it[0] == "c"), d)
            if k_:
                parts[-1]["kind"] = k_
    parts = _join_lines(lines) + parts
    try:
        for im in page.get_image_info(xrefs=True):
            b = im.get("bbox")
            if not b:
                continue
            x0, y0, x1, y1 = max(0.0, b[0]), max(0.0, b[1]), min(pw, b[2]), min(ph, b[3])
            if x1 - x0 >= 4 and y1 - y0 >= 4 and (x1 - x0) * (y1 - y0) < 0.95 * pw * ph:
                box = _box(x0, y0, x1, y1)
                parts.append({"kind": picture_kind(_pixels(page, im.get("xref") or 0), box, pw, ph), "bbox": box})
    except Exception:                                          # noqa: BLE001
        pass
    seen, out = set(), []                                      # the same thing drawn twice: once
    for p_ in parts:
        key = (p_["kind"], tuple(round(v, 1) for v in p_["bbox"]))
        if key not in seen:
            seen.add(key)
            out.append(p_)
    return out


# ---------------------------------------------------------------- words inside pictures (4.5)

def picture_words(page, boxes: Sequence[Sequence[float]], read, dpi: int = 200,
                  done: Sequence[Sequence[float]] = ()) -> List[dict]:
    """The lines of words printed INSIDE pictures (a scanned page, a banner, a photo of a sign): every line becomes a
    part of its own ("imgtext") with its words, size and colour, so it can be selected, moved, deleted or written
    again.  `read(bgr)` is the OCR (lines in pixels: x0, y0, x1, y1, text, score); `done` are boxes already searched."""
    import numpy as np
    out: List[dict] = []
    k = 72.0 / dpi
    for bx in boxes:
        x0, y0, x1, y1 = [float(v) for v in bx[:4]]
        if x1 - x0 < 30 or y1 - y0 < 8 or any(_box(*d[:4]) == _box(*bx[:4]) for d in done):
            continue
        try:
            import fitz
            pix = page.get_pixmap(clip=fitz.Rect(x0, y0, x1, y1), dpi=dpi, alpha=False)
            if pix.width * pix.height > 26_000_000:
                continue
            rgb = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
            lines = read(rgb[:, :, ::-1].copy())
        except Exception:                                       # noqa: BLE001
            continue
        for lx0, ly0, lx1, ly1, text, _s in lines:
            if sum(ch.isalnum() for ch in str(text)) < 2:     # (a single letter is mostly a piece of a logo)
                continue
            H, W = rgb.shape[:2]
            i0, i1 = max(0, int(ly0)), min(H, int(ly1) + 1)
            j0, j1 = max(0, int(lx0)), min(W, int(lx1) + 1)
            if i1 <= i0 or j1 <= j0:
                continue
            m = 4                                                  # the ring around the letters = the background
            ring = np.concatenate([rgb[max(0, i0 - m):i0, j0:j1].reshape(-1, 3), rgb[i1:i1 + m, j0:j1].reshape(-1, 3),
                                   rgb[i0:i1, max(0, j0 - m):j0].reshape(-1, 3), rgb[i0:i1, j1:j1 + m].reshape(-1, 3)])
            ring = ring.astype(np.int16) if len(ring) else rgb[i0:i1, j0:j1].reshape(-1, 3).astype(np.int16)
            bg = np.median(ring, 0)
            flat = bool(len(ring) and float(np.abs(ring - bg).sum(1).mean()) < 22)
            px = rgb[i0:i1, j0:j1].reshape(-1, 3).astype(np.int16)
            dist = np.abs(px - bg).sum(1)
            ink = px[dist >= max(60, np.percentile(dist, 92))]    # the cores of the strokes: their true colour
            col = "#%02X%02X%02X" % tuple(int(v) for v in (np.median(ink, 0) if len(ink) else 255 - bg))
            strong = (dist > 0.5 * max(1, dist.max())).reshape(i1 - i0, j1 - j0)
            share = float(strong.mean())
            rows = np.where(strong.any(1))[0]                      # the height of the letters themselves
            h = ((rows[-1] - rows[0] + 1) if len(rows) else (ly1 - ly0)) * k
            low = bool(re.search(r"[gjpqy()\[\]{},;]", str(text)))   # letters below the line: the box is taller
            out.append({"kind": "imgtext", "bbox": [round(x0 + lx0 * k, 2), round(y0 + ly0 * k, 2),
                                                    round(x0 + lx1 * k, 2), round(y0 + ly1 * k, 2)],
                        "text": str(text), "size": max(4.0, round(h / (0.86 if low else 0.72) * 2) / 2),
                        "bold": share > 0.25, "bg": "#%02X%02X%02X" % tuple(int(v) for v in bg),
                        "flat": flat, "style": {"color": col, "lw": 0, "fill": None}, "in": _box(*bx[:4])})
    return out
