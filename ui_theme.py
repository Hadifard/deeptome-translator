"""DeepTome – the drawn icons of the buttons and tabs (4.4).

Colours, shapes and sizes of all windows are those of 4.3.2 (book_translator.App._theme); this file adds only icons that
are drawn in one style (eight times larger with Pillow, then scaled down) instead of signs of different fonts.

* ``T``             the colours (light – the standard – or dark), in one place
* ``icon_buttons``  gives every button that begins with a sign such as ▶ its drawn icon
* ``icon_photo``    a drawn icon for a tab"""
from __future__ import annotations

import os

VERSION = "1.2"


class T:
    """The colours of 4.3.2."""
    BG, CARD, INK, MUTE = "#F3F5FA", "#FFFFFF", "#1E293B", "#64748B"
    ACC, ACC2, LINE, SOFT = "#4F46E5", "#4338CA", "#E2E8F0", "#EEF2FF"
    HDR = "#063360"                       # header and menu line (the blue of the logo picture)
    HDR_HOT = "#0B4A8B"
    GREY = "#9CA3AF"                      # options that are not available yet
    BTN_OFF_INK = "#94A3B8"
    RUN_INK, RUN_OFF_INK = "#052E16", "#64748B"


_DARK = dict(BG="#1E1E1E", CARD="#252526", INK="#D4D4D4", MUTE="#A0A7B4", ACC="#8B91FF", ACC2="#6366F1", LINE="#3C3C3C",
             SOFT="#2D2F45", GREY="#6B7280", BTN_OFF_INK="#6B7280")


def choose(name: str) -> None:
    """"light" (standard) or "dark"."""
    if name == "dark":
        for k, v in _DARK.items():
            setattr(T, k, v)


def _rgb(c: str):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


_done = False


def install(tk, ttk) -> None:
    """Called once before the first window: the buttons get drawn icons."""
    global _done
    if not _done:
        _done = True
        icon_buttons(ttk)


def dpi_aware() -> None:
    """Sharp letters on screens with 125 % / 150 %: Windows must not enlarge a picture of the window."""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:                                      # noqa: BLE001
        pass


def _pil():
    from PIL import Image, ImageDraw
    return Image, ImageDraw


_IMGS: list = []


def photo(im, master=None):
    from PIL import ImageTk
    p = ImageTk.PhotoImage(im, master=master)
    _IMGS.append(p)                                        # (Tk forgets a picture that Python does not hold)
    return p


ICON = {"fn": None}                                        # draw_icon(name, colour, size) -> PNG bytes (set by run_gui)


def icon(name: str, color: str, size: int = 16):
    """A drawn icon of the program as RGBA picture (None when there is none)."""
    try:
        import io
        return _pil()[0].open(io.BytesIO(ICON["fn"](name, color, size))).convert("RGBA")
    except Exception:                                      # noqa: BLE001
        return None


def icon_photo(name: str, color: str, size: int, master):
    """The same as a picture for a label (None when it cannot be drawn: the caller shows a sign)."""
    im = icon(name, color, size)
    return None if im is None else photo(im, master)


# -------------------------------------------------------------------------------------------------- icons of the buttons
_GLYPH = {"\u25b6": "play", "\u23f8": "pause", "\u275a\u275a": "pause", "\u25a0": "stop", "\u2b07": "down", "\U0001f5d1": "trash",
          "\u21bb": "refresh", "\u27f3": "refresh", "\U0001f4c2": "folder", "\U0001f5a8": "print", "\u270e": "pencil",
          "\u2715": "cross", "\u2714": "check", "\u25c0": "back", "\u21ba": "undo", "\U0001f6d2": "cart", "\u23ee": "first",
          "\u23ed": "last", "\u2922": "fit", "\u2212": "minus", "+": "plus"}
_BTN_IMG: dict = {}


def glyph(name: str, color: str, size: int = 14):
    """The small pictures of the buttons, drawn in one style (round strokes, one weight)."""
    Image, ImageDraw = _pil()
    S = 8
    n = 16 * S
    im = Image.new("RGBA", (n, n), _rgb(color) + (0,))
    d = ImageDraw.Draw(im)
    c = _rgb(color) + (255,)
    lw = round(1.7 * S)
    P = lambda *v: [(v[i] * S, v[i + 1] * S) for i in range(0, len(v), 2)]

    def line(*v):
        pts = P(*v)
        d.line(pts, fill=c, width=lw, joint="curve")
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x - lw / 2, y - lw / 2, x + lw / 2, y + lw / 2], fill=c)

    def solid(*v):
        pts = P(*v)
        d.polygon(pts, fill=c)
        d.line(pts + pts[:2], fill=c, width=round(1.4 * S), joint="curve")
    if name == "play":
        solid(5, 3.5, 12.5, 8, 5, 12.5)
    elif name == "back":
        solid(11, 3.5, 3.5, 8, 11, 12.5)
    elif name == "pause":
        d.rounded_rectangle(P(4, 3) + P(6.8, 13), radius=S, fill=c)
        d.rounded_rectangle(P(9.2, 3) + P(12, 13), radius=S, fill=c)
    elif name == "stop":
        d.rounded_rectangle(P(3.5, 3.5) + P(12.5, 12.5), radius=1.6 * S, fill=c)
    elif name in ("first", "last"):
        m = (lambda x: x) if name == "first" else (lambda x: 16 - x)
        solid(m(12), 3.5, m(5.6), 8, m(12), 12.5)
        line(m(3.2), 3.2, m(3.2), 12.8)
    elif name == "down":
        line(8, 2, 8, 10)
        line(4.6, 6.8, 8, 10.2, 11.4, 6.8)
        line(2.5, 13.5, 13.5, 13.5)
    elif name == "trash":
        line(2.6, 4.4, 13.4, 4.4)
        line(6, 4, 6, 2.3, 10, 2.3, 10, 4)
        line(4, 4.8, 4.7, 13.7, 11.3, 13.7, 12, 4.8)
        line(6.9, 7.2, 6.9, 11)
        line(9.1, 7.2, 9.1, 11)
    elif name in ("refresh", "undo"):
        a0, a1 = (-40, 250) if name == "refresh" else (-70, 215)
        box = P(2.8, 2.8) + P(13.2, 13.2)
        if name == "refresh":
            d.arc(box, 20, 300, fill=c, width=lw)
            solid(10, 1.4, 14, 4.2, 10, 6.4)
        else:
            d.arc(box, 240, 160, fill=c, width=lw)
            solid(6.6, 1.2, 2.2, 4.2, 6.8, 6.6)
    elif name == "folder":
        d.line(P(2, 4, 6.2, 4, 7.6, 5.6, 14, 5.6, 14, 13, 2, 13, 2, 3.6), fill=c, width=lw, joint="curve")
    elif name == "print":
        line(4.5, 6, 4.5, 2.2, 11.5, 2.2, 11.5, 6)
        d.rounded_rectangle(P(2, 6) + P(14, 11.5), radius=1.3 * S, outline=c, width=lw)
        d.rectangle(P(4.6, 9.4) + P(11.4, 14), fill=_rgb(color) + (0,), outline=c, width=lw)
    elif name == "pencil":
        line(3, 13, 3.8, 9.8, 10.8, 2.8, 13.2, 5.2, 6.2, 12.2, 3, 13)
        line(9.2, 4.6, 11.4, 6.8)
    elif name == "cross":
        line(4, 4, 12, 12)
        line(12, 4, 4, 12)
    elif name == "check":
        line(3, 8.4, 6.6, 12, 13, 4.4)
    elif name == "cart":
        line(1.8, 2.8, 4, 2.8, 5.6, 10.2, 12.4, 10.2, 13.8, 5.2, 4.8, 5.2)
        for x in (6.4, 11.6):
            d.ellipse(P(x - 1.2, 12) + P(x + 1.2, 14.4), fill=c)
    elif name == "fit":
        for a, b in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            x, y = 8 - 5.5 * a, 8 - 5.5 * b
            line(x + 3.4 * a, y, x, y, x, y + 3.4 * b)
    elif name in ("minus", "plus"):
        line(3.5, 8, 12.5, 8)
        if name == "plus":
            line(8, 3.5, 8, 12.5)
    return im.resize((size, size), Image.LANCZOS)


def icon_buttons(ttk) -> None:
    """A button whose name begins (or ends) with a sign such as \u25b6 gets the drawn icon instead of the sign: the signs
    come from different fonts and never look alike."""
    def split(text: str):
        t = text.strip().replace("\ufe0f", "")
        for g, name in _GLYPH.items():
            if t == g or (t.startswith(g + " ") or t.startswith(g) and g not in "+\u2212"):
                return name, t[len(g):].strip(), "left"
            if t.endswith(" " + g) and g in ("\u25b6",):
                head, rest, _s = split(t[:-len(g)].strip())
                return (head, rest, "left") if head else (name, t[:-len(g)].strip(), "right")
        return "", text, ""

    def fit(w, kw: dict) -> dict:
        if not isinstance(kw.get("text"), str) or "image" in kw or "textvariable" in kw:
            return kw
        name, text, side = split(kw["text"])
        kw = dict(kw)
        if not name:
            if getattr(w, "_glyph", None):
                w._glyph = None
                kw["image"] = ""
            return kw
        try:
            acc = str(kw.get("style", "") or (w.cget("style") if getattr(w, "_made", False) else ""))
            acc = next((k for k in ("Accent", "Ghost") if k + "." in acc), "")
            inks = {"Accent": (T.RUN_INK, T.RUN_OFF_INK), "Ghost": ("#FFFFFF", T.BTN_OFF_INK)}.get(acc, (T.INK, T.BTN_OFF_INK))
            key = (name, acc, id(w.tk), T.INK)        # (a picture belongs to ONE Tk program)
            root = getattr(w, "_made", False) and w or None
            if key not in _BTN_IMG or root is None:
                _BTN_IMG[key] = tuple(photo(glyph(name, col), root) for col in inks)
            a, b = _BTN_IMG[key]
            w._glyph = (a, b)
            kw.update(text=text, image=(a, "disabled", b), compound=side if text else "image")
            if not text:
                kw["width"] = 0
            elif getattr(w, "_made", False):               # the picture needs the room of 3 letters: same size as before
                if not hasattr(w, "_w0"):
                    w._w0 = int(str(w.cget("width") or "") or -11)
                w0 = int(kw.get("width", w._w0))
                kw["width"] = w0 - 3 if w0 > 4 else w0 + 3 if w0 < -4 else w0
        except Exception:                                  # noqa: BLE001 (Pillow missing: the sign stays)
            pass
        return kw

    for cls in (ttk.Button,):
        base_init, base_conf = cls.__init__, cls.configure

        def init(self, master=None, _b=base_init, **kw):
            text = kw.pop("text", None)
            _b(self, master, **kw)
            self._made = True
            if text is not None:
                more = {"text": text, **{k: kw[k] for k in ("style", "textvariable", "image") if k in kw}}
                self.configure(**more)

        def conf(self, cnf=None, _c=base_conf, **kw):
            if isinstance(cnf, dict):
                kw, cnf = {**cnf, **kw}, None
            return _c(self, cnf, **fit(self, kw)) if kw else _c(self, cnf)
        cls.__init__, cls.configure, cls.config = init, conf, conf
