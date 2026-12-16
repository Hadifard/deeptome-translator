"""dtlayout.wizard – the Wizard of the editor: the user paints over a fault of the translated page with a bright
colour, writes in a few words what is wrong (or presses Fix) and the fault is repaired.  One code for the model and
the program: every repair is a rule of dtlayout (cells, rules C–G, placement), written here as an algorithm.

  1. COLOURS   nine bright, clearly different highlight colours; the user may name them in the request.
  2. TARGETS   which paragraph(s) / words a rough stroke means (the stroke never has to be neat).
  3. REQUEST   the request (Persian or English, several sentences) -> a list of intents, in order.
  4. DIAGNOSE  Fix without words: the faults of a block are found by the rules themselves.
  5. PLAN      every intent -> the change of the editor (edit of a paragraph, an erased + healed area) or a
               question back to the user (where?  Persinglish or Latin?).
  6. HEAL      an erased area is always a little larger than the stroke and covers whole words, so the repaired
               background has no steps.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple

Box = Tuple[float, float, float, float]
VERSION = "1.0"

# ---------------------------------------------------------------- 1. colours

COLORS: List[Tuple[str, str, Tuple[str, ...]]] = [       # (key, hex, names the user may write)
    ("pink", "#FF2BD6", ("صورتی", "pink", "magenta", "سرخابی")),
    ("yellow", "#FFF000", ("زرد", "yellow")),
    ("purple", "#A020FF", ("بنفش", "purple", "violet", "ارغوانی")),
    ("green", "#2BFF2B", ("سبز", "green")),
    ("brown", "#C8691C", ("قهوه‌ای", "قهوه ای", "قهوه اي", "قهوه‌اي", "brown")),
    ("cyan", "#00F0FF", ("فیروزه‌ای", "فیروزه ای", "فیروزه", "cyan", "turquoise")),
    ("orange", "#FF8A00", ("نارنجی", "orange")),
    ("red", "#FF1744", ("قرمز", "red")),
    ("blue", "#2E6BFF", ("آبی", "blue")),
]
HEX = {k: h for k, h, _n in COLORS}


def color_names(text: str) -> List[str]:
    """Colour keys named in a sentence, in the order they are written ('آبی فیروزه‌ای' is cyan, not blue)."""
    t = text.lower()
    found: List[Tuple[int, str]] = []
    taken: List[Tuple[int, int]] = []
    names = sorted(((n, k) for k, _h, ns in COLORS for n in ns), key=lambda nk: -len(nk[0]))
    for n, k in names:
        for m in re.finditer(re.escape(n.lower()), t):
            if any(a < m.end() and m.start() < b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((m.start(), k))
    out: List[str] = []
    for _i, k in sorted(found):
        if k not in out:
            out.append(k)
    return out


# ---------------------------------------------------------------- 2. targets


def stroke_box(pts: Sequence[Sequence[float]], lw: float) -> Box:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    h = lw / 2.0
    return (min(xs) - h, min(ys) - h, max(xs) + h, max(ys) + h)


def _inter(a: Box, b: Box) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _area(a: Box) -> float:
    return max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])


def targets(strokes: Sequence[dict], boxes: Sequence[Box], min_share: float = 0.12) -> List[int]:
    """Indices of the blocks a set of rough strokes means.  A block counts when the strokes cover a real share of
    it, or when most of a stroke lies on it (a short stroke on one word of a long paragraph)."""
    hits: List[Tuple[float, int]] = []
    for i, b in enumerate(boxes):
        best = 0.0
        for s in strokes:
            pts, lw = s["pts"], float(s.get("lw", 8))
            sb = stroke_box(pts, lw)
            on = sum(1 for p in pts if b[0] - lw / 2 <= p[0] <= b[2] + lw / 2 and b[1] - lw / 2 <= p[1] <= b[3] + lw / 2)
            share_of_stroke = on / max(1, len(pts))
            share_of_block = _inter(sb, b) / max(1e-6, _area(b))
            best = max(best, share_of_stroke, share_of_block * 2.0)
        if best >= min_share:
            hits.append((best, i))
    return [i for _s, i in sorted(hits, key=lambda t: -t[0])]


def words_under(text: str, box: Box, x0: float, x1: float, rtl: bool, n_lines: int = 1) -> List[str]:
    """The words of a one-line block that lie under the horizontal span x0 … x1 (positions estimated from the
    number of letters; a right-to-left line starts at the right)."""
    words = [w for w in text.split() if w]
    if not words or n_lines != 1:
        return words
    total = sum(len(w) + 1 for w in words) - 1
    width = max(1e-6, box[2] - box[0])
    out, pos = [], 0
    for w in words:
        a, b = pos / total, (pos + len(w)) / total
        pos += len(w) + 1
        if rtl:
            wa, wb = box[2] - b * width, box[2] - a * width
        else:
            wa, wb = box[0] + a * width, box[0] + b * width
        if min(wb, x1) - max(wa, x0) > 0.3 * (wb - wa):
            out.append(w)
    return out or words


# ---------------------------------------------------------------- 3. the request

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_NUMWORDS = {"یک": 1, "یه": 1, "دو": 2, "سه": 3, "چهار": 4, "پنج": 5, "one": 1, "two": 2, "three": 3, "four": 4,
             "five": 5, "a": 1}

_P = {   # intent -> patterns (Persian and English); the first that matches a clause wins, in this order
    "bracket_dir": r"(جهت|برعکس|وارونه|اشتباه|غلط|عوض).{0,25}(پرانتز|براکت|کروشه)|(پرانتز|براکت|کروشه).{0,25}"
                   r"(جهت|برعکس|وارونه|اشتباه|غلط)|(bracket|parenthes\w*).{0,25}(direction|reversed|wrong|backwards)"
                   r"|(wrong|reversed).{0,15}(bracket|parenthes)",
    "strip_brackets": r"(پرانتز|براکت).{0,40}(پاک|حذف|بردار|نباشه|نیاد)|(پاک|حذف).{0,40}(پرانتز|براکت)|"
                      r"(remove|delete|drop).{0,30}(bracket|parenthes)|(bracket|parenthes\w*).{0,30}(remove|delete)|"
                      r"عبارت اصلی.{0,40}(پرانتز)",
    "keep_original": r"نباید ترجمه|ترجمه نشه|ترجمه نشود|ترجمه نمی|اورجینال|اوریجینال|به اصل|اصلی بمون|"
                     r"(not|n't|never).{0,12}(be )?translat|keep.{0,15}(original|english)|untranslated",
    "retranslate": r"دوباره ترجمه|مجدد ترجمه|ترجمه.{0,30}(اشتباه|غلط|بد|ایراد)|retranslat|translate.{0,10}again|"
                   r"(wrong|bad|poor).{0,10}translation",
    "erase": r"(پاک|حذف|بردار).{0,40}(پس.?زمینه|فتوشاپ|ترمیم)|(پس.?زمینه).{0,40}(ترمیم|درست)|"
             r"(نوشته|متن).{0,30}(کلا|کلاً)?.{0,10}(پاک|حذف)|(erase|remove|delete).{0,40}(background|heal|text)|"
             r"(heal|repair).{0,20}background",
    "bigger": r"بزرگ.?ترش|بزرگش|بزرگ.?تر کن|بزرگ کن|درشت|bigger|larger|enlarge|increase",
    "smaller": r"کوچک.?ترش|کوچکش|کوچک.?تر کن|کوچک کن|ریزتر|smaller|reduce|decrease|shrink",
    "lower": r"(بیار|ببر|بذار).{0,6}پایین|پایین.?تر (ببر|بذار|بیار)|move.{0,8}down|lower it",
    "lift": r"ارتفاع|پایین|پائین|لبه|برخورد|چسبید|میچسب|می‌چسب|touch|too low|bottom|(ببر|بیار|بذار).{0,6}بالا|"
            r"بالا.?تر|move.{0,8}up|raise",
    "fit": r"بیرون.?زد|بیرون زده|سرریز|جا نمی|جا نشد|طولانی|بلند(ه| است)|از (سلول|کادر|خانه).{0,20}بیرون|"
           r"overflow|outside|does ?n.t fit|too long|sticks out",
    "fix": r"^(fix|repair|درست(ش)? کن|ترمیم(ش)? کن|خودت.{0,20}(درست|ترمیم|پیدا))",
}
_ORDER = ["bracket_dir", "strip_brackets", "keep_original", "retranslate", "erase", "bigger", "smaller", "lower",
          "lift", "fit", "fix"]


def _steps(clause: str, default: int = 2) -> int:
    t = clause.translate(_DIGITS).lower()
    m = re.search(r"(\d+)\s*(درجه|سایز|پله|واحد|pt|point|size|step)", t)
    if m:
        return max(1, min(12, int(m.group(1))))
    for w, n in _NUMWORDS.items():
        if re.search(rf"(^|\s){w}\s*(درجه|سایز|پله|واحد|size|step|point)", t):
            return n
    return default


def split_clauses(text: str) -> List[str]:
    """Numbered lines, sentences and lines of a request -> separate requests."""
    t = re.sub(r"(^|\s)[\d۰-۹]+\s*[-–.)]\s", "\n", text)
    parts = re.split(r"[\n.!؟?;؛]+", t)
    return [p.strip(" -–،,") for p in parts if p.strip(" -–،,")]


def parse_request(text: str) -> List[dict]:
    """The request of the user -> intents [{'kind', 'colors', 'steps', 'text'}] in the order written.  A clause
    without a known kind is kept as 'unknown' (the model asks back)."""
    out: List[dict] = []
    for cl in split_clauses(text):
        low = cl.lower()
        kinds = [k for k in _ORDER if re.search(_P[k], low)]
        if "lower" in kinds and "lift" in kinds:
            kinds.remove("lift")
        if "strip_brackets" in kinds and "erase" in kinds:
            kinds.remove("erase")
        if "bigger" in kinds and "smaller" in kinds:            # 'it is small, make it bigger' -> the command wins
            cmd_b = re.search(r"بزرگ.?ترش|بزرگش|بزرگ.?تر کن|بزرگ کن|bigger|enlarge|increase", low)
            cmd_s = re.search(r"کوچک.?ترش|کوچکش|کوچک.?تر کن|کوچک کن|smaller|reduce|shrink", low)
            kinds.remove("smaller" if (cmd_b and not cmd_s) or (cmd_b and cmd_s and cmd_b.start() > cmd_s.start())
                         else "bigger")
        if any(k in kinds for k in ("bigger", "smaller", "lift", "lower", "fit")) and "fix" in kinds:
            kinds.remove("fix")
        if not kinds:
            kinds = ["unknown"]
        for k in kinds[:2]:
            out.append({"kind": k, "colors": color_names(cl), "steps": _steps(cl), "text": cl})
    return out


LLM_KINDS = ("bracket_dir", "strip_brackets", "keep_original", "retranslate", "erase", "bigger", "smaller",
             "lower", "lift", "fit", "fix")


def llm_prompt(text: str) -> str:
    """The question for a local language model (Ollama) when the rules did not understand a request: it only
    classifies – the repairs themselves stay the rules' work."""
    cols = ", ".join(f"{k} ({'/'.join(n)})" for k, _h, n in COLORS)
    return ("You classify a user's request about faults in a translated document page into actions.\n"
            "Actions: bracket_dir (brackets face the wrong way), strip_brackets (remove the original text repeated "
            "in brackets), keep_original (a word should not have been translated), retranslate (translate again / "
            "wrong translation), erase (delete the text or object and repair the background), bigger / smaller "
            "(font size; steps = how many sizes, default 2), lower / lift (move text down / up), fit (text sticks "
            "out of its cell or box), fix (repair whatever is wrong).\n"
            f"Highlight colours: {cols}.\n"
            'Answer ONLY with JSON: {"actions": [{"kind": "...", "colors": ["..."], "steps": 2}]} in the order '
            'the user asked. Use {"actions": []} if nothing fits.\n'
            f"Request: {text}")


def parse_llm_reply(reply: str, text: str = "") -> List[dict]:
    """The model's answer -> intents of the same shape as parse_request (unknown kinds and colours dropped)."""
    import json
    m = re.search(r"\{.*\}", reply or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except ValueError:
        return []
    out = []
    for a in (data.get("actions") or [])[:6] if isinstance(data, dict) else []:
        if not isinstance(a, dict) or a.get("kind") not in LLM_KINDS:
            continue
        cols = [c for c in (a.get("colors") or []) if isinstance(c, str) and c in HEX]
        try:
            steps = max(1, min(8, int(a.get("steps") or 2)))
        except (TypeError, ValueError):
            steps = 2
        out.append({"kind": a["kind"], "colors": cols or color_names(text), "steps": steps, "text": text})
    return out


def answer_yes(text: str) -> Optional[bool]:
    t = text.strip().lower()
    if re.search(r"^(بله|آره|اره|باشه|حتما|yes|yeah|ok|sure)|پرشینگلیش|persinglish|فارسی|فینگلیش", t):
        return True
    if re.search(r"^(نه|خیر|no|nope)|لاتین|انگلیسی|english|latin|اصلی", t):
        return False
    return None


# ---------------------------------------------------------------- text repairs

_PAREN_LATIN = re.compile(r"\s*[\(（]\s*[^()（）]*[A-Za-z]{2,}[^()（）]*[\)）]")


def strip_brackets(text: str) -> str:
    """'نام (Name)' -> 'نام' – only brackets that hold Latin words (the repeated original)."""
    return re.sub(r"\s{2,}", " ", _PAREN_LATIN.sub("", text)).strip()


def has_latin_brackets(text: str) -> bool:
    return bool(_PAREN_LATIN.search(text))


def fix_bracket_direction(text: str) -> str:
    """Brackets that stand the wrong way round (')متن(' or '(متن(' ) are turned the right way; pairs that are
    already right stay as they are."""
    chars = list(text)
    for o, c in (("(", ")"), ("[", "]"), ("{", "}")):
        idx = [i for i, ch in enumerate(chars) if ch in (o, c)]
        if len(idx) % 2:                             # an odd number: no safe way to pair them – left alone
            continue
        for n, i in enumerate(idx):                  # read as open, close, open, close … in written order
            chars[i] = o if n % 2 == 0 else c
    return "".join(chars)


def bracket_dir_wrong(text: str) -> bool:
    return fix_bracket_direction(text) != text


_PERSO = [("tion", "شن"), ("sion", "ژن"), ("ph", "ف"), ("sh", "ش"), ("ch", "چ"), ("th", "ت"), ("kh", "خ"),
          ("gh", "ق"), ("zh", "ژ"), ("ck", "ک"), ("qu", "کو"), ("ee", "ی"), ("ea", "ی"), ("oo", "و"), ("ou", "او"),
          ("ai", "ی"), ("ay", "ی"), ("ey", "ی"), ("oa", "و"), ("x", "کس")]
_CONS = {"b": "ب", "c": "ک", "d": "د", "f": "ف", "g": "گ", "h": "ه", "j": "ج", "k": "ک", "l": "ل", "m": "م",
         "n": "ن", "p": "پ", "q": "ک", "r": "ر", "s": "س", "t": "ت", "v": "و", "w": "و", "y": "ی", "z": "ز"}


def persinglish(word: str) -> str:
    """An English word written with Persian letters ('Independent' -> 'ایندیپندنت').  A simple, predictable
    spelling: the user can correct it in the chat."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return word
    out, i = [], 0
    while i < len(w):
        two = next(((a, b) for a, b in _PERSO if w.startswith(a, i)), None)
        if two:
            if i == 0 and two[1][0] in "یوا" and two[0][0] in "aeiou":
                out.append("ا" + ("ی" if two[1] == "ی" else "و" if two[1] in ("و", "او") else ""))
            else:
                out.append(two[1])
            i += len(two[0])
            continue
        ch = w[i]
        nxt = w[i + 1] if i + 1 < len(w) else ""
        if ch in "aeiou":
            first, last = i == 0, i == len(w) - 1
            if ch == "a":
                out.append("آ" if first else "ا")
            elif ch == "i":
                out.append("ای" if first else "ی")
            elif ch in "ou":
                out.append("او" if first else "و")
            elif ch == "e":
                if first:
                    out.append("ا")
                elif last:
                    pass                                     # a silent end e
                elif nxt and nxt not in "aeiou" and i + 2 < len(w) and w[i + 2] in "aeiou":
                    out.append("ی")                          # de-pe-n: an open syllable reads 'i'
            i += 1
            continue
        if nxt == ch:                                        # double consonants: one letter
            i += 1
        out.append(_CONS.get(ch, ""))
        i += 1
    return "".join(out)


def original_candidates(src: str, translated: str) -> List[str]:
    """Words of the original that may have been translated by mistake (names: a capital letter, not at the start of
    a sentence, and not already kept in the translation)."""
    words = re.findall(r"[A-Za-z][A-Za-z\-']+", src)
    kept = set(re.findall(r"[A-Za-z][A-Za-z\-']+", translated))
    out = []
    for m in re.finditer(r"(?:(?<=[.!?]\s)|^)?([A-Z][a-zA-Z\-']+(?:\s+[A-Z][a-zA-Z\-']+)*)", src):
        g = re.sub(r"^(The|A|An|This|That|In|On|At|Of|For|And)\s+", "", m.group(1))
        if g and g[0].isupper() and g not in kept and g not in out and g not in ("The", "A", "An", "I"):
            out.append(g)
    if not out:
        out = [w for w in words if w not in kept][:6]
    return out


# ---------------------------------------------------------------- 4. diagnose


def ink_box(words: Sequence[Sequence[float]], box: Box, pad: float = 1.0) -> Optional[Box]:
    """The real extent of the typeset letters of a block (the words of the page near its box)."""
    ws = [w for w in words if w[0] < box[2] + pad and w[2] > box[0] - pad and w[1] < box[3] + pad and w[3] > box[1] - pad]
    if not ws:
        return None
    return (min(w[0] for w in ws), min(w[1] for w in ws), max(w[2] for w in ws), max(w[3] for w in ws))


def diagnose(text: str, ink: Box, size: float, cell: Optional[dict], lines: Sequence[float], rtl: bool,
             neighbours: Sequence[Box] = ()) -> List[str]:
    """Faults of one typeset block, found by the rules: 'overflow' (out of its cell / frame), 'touch' (on a ruling
    line), 'overlap' (on another block), 'brackets' (the original repeated in brackets), 'bracket_dir'."""
    out: List[str] = []
    if cell:
        if (cell.get("x0") is not None and ink[0] < cell["x0"] - 0.5) or \
                (cell.get("x1") is not None and ink[2] > cell["x1"] + 0.5) or \
                (cell.get("y1") is not None and ink[3] > cell["y1"] + 0.5) or \
                (cell.get("y0") is not None and ink[1] < cell["y0"] - 0.5):
            out.append("overflow")
    gap = max(1.0, 0.12 * size)
    if any(ink[1] - gap < ly < ink[3] + gap for ly in lines):
        out.append("touch")
    if any(_inter(ink, n) > 0.15 * min(_area(ink), _area(n)) for n in neighbours):
        out.append("overlap")
    if has_latin_brackets(text):
        out.append("brackets")
    if bracket_dir_wrong(text):
        out.append("bracket_dir")
    return out


# ---------------------------------------------------------------- 5. plan


def lift_dy(ink: Box, size: float, lines: Sequence[float], cell: Optional[dict] = None) -> float:
    """Rule D: how far a block must move up (negative) / down so that it keeps a gap from the line it touches;
    it never goes over the line on the other side."""
    gap = max(1.5, 0.25 * size)
    below = [ly for ly in lines if ly > (ink[1] + ink[3]) / 2]
    above = [ly for ly in lines if ly <= (ink[1] + ink[3]) / 2]
    if cell and cell.get("y1") is not None:
        below.append(cell["y1"])
    if cell and cell.get("y0") is not None:
        above.append(cell["y0"])
    dy = 0.0
    if below:
        yb = min(below)
        if ink[3] > yb - gap:
            dy = (yb - gap) - ink[3]
    if above:
        ya = max(above)
        dy = max(dy, (ya + gap) - ink[1]) if ink[1] + dy < ya + gap else dy
    return round(dy, 1)


def fit_scale(ink: Box, cell: Optional[dict], room: Optional[Box] = None) -> float:
    """Rule E, last step: the size factor that brings a block back inside its cell / frame (never larger)."""
    lim = room
    if lim is None and cell:
        lim = (cell.get("x0") if cell.get("x0") is not None else ink[0],
               cell.get("y0") if cell.get("y0") is not None else ink[1],
               cell.get("x1") if cell.get("x1") is not None else ink[2],
               cell.get("y1") if cell.get("y1") is not None else ink[3])
    if lim is None:
        return 1.0
    w, h = ink[2] - ink[0], ink[3] - ink[1]
    aw, ah = (lim[2] - lim[0]) - 7.0, (lim[3] - lim[1]) - 2.0
    s = 1.0
    if w > aw > 0:
        s = min(s, aw / w)
    if h > ah > 0:
        s = min(s, ah / h)
    return round(max(0.4, s * 0.98), 3) if s < 1.0 else 1.0


def size_scale(size: float, steps: int, bigger: bool) -> float:
    """'n sizes bigger / smaller' as the size factor of the block (one size = 1 pt)."""
    new = size + steps if bigger else max(4.0, size - steps)
    return round(new / max(size, 1e-3), 4)


def heal_region(boxes: Sequence[Box], strokes: Sequence[dict], pad: float = 2.0) -> Box:
    """HEAL: the area to erase and repair – the stroke, grown to whole words of the blocks it touches, plus a margin
    (a repair exactly along the stroke shows steps)."""
    rs = [stroke_box(s["pts"], float(s.get("lw", 8))) for s in strokes]
    rs += [b for b in boxes if any(_inter(b, r) > 0 for r in rs)]
    x0, y0 = min(r[0] for r in rs), min(r[1] for r in rs)
    x1, y1 = max(r[2] for r in rs), max(r[3] for r in rs)
    return (x0 - pad, y0 - pad, x1 + pad, y1 + pad)


def heal_stroke(region: Box) -> dict:
    """A heal stroke of the editor that covers a rectangle completely (zig-zag rows of a wide brush)."""
    x0, y0, x1, y1 = region
    lw = max(4.0, min(14.0, (y1 - y0) / 2.0))
    pts, y, k = [], y0 + lw / 2, 0
    while y <= y1 - lw / 2 + 0.01 or not pts:
        row = [[round(x0 + lw / 2, 2), round(y, 2)], [round(x1 - lw / 2, 2), round(y, 2)]]
        pts += row if k % 2 == 0 else row[::-1]
        y += lw * 0.7
        k += 1
    pts.append([round(pts[-1][0], 2), round(min(y1 - lw / 2, y), 2)])
    return {"kind": "ink", "tool": "heal", "pts": pts, "lw": round(lw, 2), "rect": [x0, y0, x1, y1],
            "box0": [x0, y0, x1, y1], "color": "#A855F7", "op": 0.4}


def plan(intent: str, para: dict, ctx: dict) -> dict:
    """One intent for one block -> {'edit': {...}} (merged into the block's edit), {'heal': region}, {'ask': key}
    or {'skip': reason}.  `para`: text, src, size, bbox, rtl, words (under the stroke); `ctx`: ink, cell, lines."""
    text = para.get("text", "")
    size = float(para.get("size", 10) or 10)
    ink = ctx.get("ink") or tuple(para.get("bbox") or (0, 0, 0, 0))
    cell, lines = ctx.get("cell"), ctx.get("lines") or []
    if intent == "strip_brackets":
        if not has_latin_brackets(text):
            return {"skip": "no_brackets"}
        return {"edit": {"text": strip_brackets(text)}}
    if intent == "bracket_dir":
        if not bracket_dir_wrong(text):
            return {"skip": "brackets_ok"}
        return {"edit": {"text": fix_bracket_direction(text)}}
    if intent == "retranslate":
        return {"edit": {"retr": int(ctx.get("retr", 0)) + 1, "text": None}}
    if intent in ("bigger", "smaller"):
        sc = size_scale(size, int(ctx.get("steps", 2)), intent == "bigger")
        return {"edit": {"scale": round(float(ctx.get("scale", 1.0)) * sc, 4)}}
    if intent in ("lift", "lower"):
        dy = lift_dy(ink, size, lines, cell)
        if intent == "lower" and dy <= 0:
            dy = round(0.25 * size, 1)
        if intent == "lift" and dy >= 0:
            dy = -round(0.25 * size, 1)
        return {"edit": {"dy": round(float(ctx.get("dy", 0.0)) + dy, 1)}}
    if intent == "fit":
        if has_latin_brackets(text):                         # rule E: the bracketed original goes first
            return {"edit": {"text": strip_brackets(text)}, "again": True}
        sc = fit_scale(ink, cell, ctx.get("room"))
        if sc >= 1.0:
            return {"skip": "fits"}
        return {"edit": {"scale": round(float(ctx.get("scale", 1.0)) * sc, 4)}}
    if intent == "erase":
        return {"heal": True}
    if intent == "keep_original":
        cands = original_candidates(para.get("src", ""), text)
        if not cands:
            return {"ask": "which_word"}
        return {"ask": "persinglish", "word": cands[0], "under": para.get("words") or []}
    return {"skip": "unknown"}


def replace_words(text: str, old_words: Sequence[str], new: str) -> str:
    """The highlighted (translated) words -> the original word, once, where they stand."""
    if not old_words:
        return text
    pat = r"\s+".join(re.escape(w) for w in old_words)
    t2, n = re.subn(pat, new, text, count=1)
    if n:
        return t2
    w = max(old_words, key=len)
    return text.replace(w, new, 1)


def auto_intents(faults: Sequence[str]) -> List[str]:
    """Fix (no words): the repairs for the faults that were found, in a sensible order."""
    order = [("bracket_dir", "bracket_dir"), ("brackets", "strip_brackets"), ("overflow", "fit"),
             ("overlap", "fit"), ("touch", "lift")]
    out: List[str] = []
    for f, i in order:
        if f in faults and i not in out:
            out.append(i)
    return out


# ---------------------------------------------------------------- the words of the chat

MSG: Dict[str, Dict[str, str]] = {
    "fa": {
        "hello": "سلام {name}!\nچطور می‌توانم کمکت کنم؟ ایراد بخشی که {color} هایلایت کردی چیست؟\n"
                 "(اگر می‌خواهی خودم ایرادش را پیدا و برطرف کنم، دکمهٔ Fix را بزن!)",
        "hello2": "ایراد بخش {color} چیست؟ (یا Fix را بزن)",
        "where": "می‌شود با Wizard رویش بکشی و دقیقاً نشانم بدهی کجا را می‌گویی؟",
        "where_color": "بخش {color} را پیدا نکردم. می‌شود با همین رنگ رویش بکشی؟",
        "thinking": "یک لحظه، دارم فکر می‌کنم…",
        "unknown": "منظورت را از «{text}» کامل نفهمیدم. می‌شود کمی ساده‌تر بگویی؟ (مثلاً: «پرانتزها را پاک کن»، "
                   "«دو درجه بزرگش کن»، «دوباره ترجمه کن»)",
        "plan": "فهمیدم، این کارها را انجام می‌دهم:\n{items}\nبرای اجرا Go را بزن.",
        "done": "انجام شد ✓ {items}",
        "nothing": "ایرادی پیدا نکردم که خودم بتوانم درستش کنم. بگو چه چیزی را می‌خواهی عوض شود.",
        "persinglish": "کلمهٔ اصلی «{word}» است. به‌صورت پرشینگلیش ({fa}) نوشته شود یا با حروف لاتین ({word})؟",
        "which_word": "کلمهٔ اصلی را پیدا نکردم. کلمهٔ انگلیسی را همین‌جا بنویس.",
        "skip_no_brackets": "در این بخش پرانتزی با عبارت اصلی نیست.",
        "skip_brackets_ok": "جهت پرانتزها درست است.",
        "skip_fits": "این بخش در کادر خودش جا شده است.",
        "retr_same": "مدل دوباره همان ترجمه را داد؛ می‌توانی متن درست را دوبار کلیک کنی و بنویسی.",
        "k_strip_brackets": "حذف عبارت اصلی داخل پرانتز", "k_bracket_dir": "درست کردن جهت پرانتزها",
        "k_retranslate": "ترجمهٔ دوباره", "k_bigger": "{n} درجه بزرگ‌تر", "k_smaller": "{n} درجه کوچک‌تر",
        "k_lift": "بالاتر بردن تا به خط نچسبد", "k_lower": "پایین‌تر آوردن", "k_fit": "جا دادن در سلول/کادر",
        "k_erase": "پاک کردن نوشته و ترمیم پس‌زمینه", "k_keep_original": "نوشتن کلمهٔ اصلی",
        "k_fix": "پیدا کردن و رفع ایراد",
        "pink": "صورتی", "yellow": "زرد", "purple": "بنفش", "green": "سبز", "brown": "قهوه‌ای", "cyan": "فیروزه‌ای",
        "orange": "نارنجی", "red": "قرمز", "blue": "آبی", "ph": "پیام خود را بنویسید …",
    },
    "en": {
        "hello": "Hello {name}!\nHow can I help? What is wrong with the part you highlighted in {color}?\n"
                 "(If you want me to find the fault and repair it myself, press Fix!)",
        "hello2": "What is wrong with the {color} part? (or press Fix)",
        "where": "Could you paint over it with the Wizard and show me exactly where you mean?",
        "where_color": "I could not find the {color} part. Could you paint over it in that colour?",
        "thinking": "One moment, I am thinking…",
        "unknown": "I did not fully understand “{text}”. Could you say it more simply? (e.g. “remove the brackets”, "
                   "“two sizes bigger”, “translate again”)",
        "plan": "Understood, I will:\n{items}\nPress Go to do it.",
        "done": "Done ✓ {items}",
        "nothing": "I found no fault I can repair by myself. Tell me what should change.",
        "persinglish": "The original word is “{word}”. Write it in Persian letters ({fa}) or in Latin letters ({word})?",
        "which_word": "I could not find the original word. Type the English word here.",
        "skip_no_brackets": "There are no brackets with the original here.",
        "skip_brackets_ok": "The brackets already stand the right way.",
        "skip_fits": "This part already fits in its box.",
        "retr_same": "The model gave the same translation again; double-click the text to type the right one.",
        "k_strip_brackets": "remove the original in brackets", "k_bracket_dir": "turn the brackets the right way",
        "k_retranslate": "translate again", "k_bigger": "{n} sizes bigger", "k_smaller": "{n} sizes smaller",
        "k_lift": "move up, off the line", "k_lower": "move down", "k_fit": "fit into its cell / frame",
        "k_erase": "erase the text and repair the background", "k_keep_original": "write the original word",
        "k_fix": "find and repair the fault",
        "pink": "pink", "yellow": "yellow", "purple": "purple", "green": "green", "brown": "brown", "cyan": "cyan",
        "orange": "orange", "red": "red", "blue": "blue", "ph": "Type your message …",
    },
}


def msg(lang: str, key: str, **kw) -> str:
    t = MSG.get(lang, MSG["en"]).get(key) or MSG["en"].get(key, key)
    if "color" in kw:
        kw["color"] = MSG.get(lang, MSG["en"]).get(kw["color"], kw["color"])
    try:
        return t.format(**kw)
    except Exception:                                        # noqa: BLE001
        return t


def first_name(full: str) -> str:
    parts = [p for p in re.split(r"[\s._\-]+", full or "") if p and not p.isdigit()]
    return parts[0][:1].upper() + parts[0][1:] if parts else ""
