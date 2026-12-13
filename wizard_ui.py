# File    : wizard_ui.py
# Purpose : the Wizard of the review / edit window (DeepTome 4.3).  The user picks the Wizard, chooses one of nine
#           bright colours and the brush size (the knob), paints roughly over a fault of the translated page and a
#           small chat box opens beside it, joined to the highlight by a thin line.  The user writes what is wrong
#           (or presses Fix) and Go repairs exactly that place.  Right mouse button = eraser of the highlight.
#           The logic is dtlayout.wizard (shared with the model); this file is only the window part.
from __future__ import annotations

import math
import re
import threading
import tkinter as tk
from pathlib import Path
from typing import Callable, Dict, List, Optional

from dtlayout import wizard as W

ASSETS = Path(__file__).resolve().parent / "assets"


# ---------------------------------------------------------------- pictures: cursor, knob, colour swatches

def wand_cursor(folder: Path) -> str:
    """A small magic wand with a golden star as the mouse pointer (a .cur file; the star is the hot spot)."""
    path = folder / "wizard_wand.cur"
    try:
        if not path.is_file():
            from PIL import Image, ImageDraw
            n = 32
            im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.line((9, 9, 29, 29), fill=(30, 30, 30, 255), width=4)              # the stick
            d.line((9, 9, 29, 29), fill=(120, 72, 32, 255), width=2)
            d.line((24, 24, 29, 29), fill=(245, 245, 245, 255), width=2)          # white end
            cx, cy, r1, r2 = 7, 7, 7.0, 2.8
            star = [(cx + (r1 if k % 2 == 0 else r2) * math.cos(-math.pi / 2 + k * math.pi / 5),
                     cy + (r1 if k % 2 == 0 else r2) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)]
            d.polygon(star, fill=(255, 196, 0, 255), outline=(150, 95, 0, 255))
            d.point((6, 5), fill=(255, 250, 200, 255))
            folder.mkdir(parents=True, exist_ok=True)
            tmp = folder / "wizard_wand.ico"
            im.save(tmp, format="ICO", sizes=[(n, n)])
            b = bytearray(tmp.read_bytes())
            b[2:4] = (2).to_bytes(2, "little")                                   # ICO -> CUR
            b[6 + 4:6 + 6] = (cx).to_bytes(2, "little")                          # hot spot x
            b[6 + 6:6 + 8] = (cy).to_bytes(2, "little")                          # hot spot y
            path.write_bytes(bytes(b))
            tmp.unlink()
        return "@" + str(path).replace("\\", "/")
    except Exception:                                                        # noqa: BLE001
        return "pencil"


def knob_image(size: int, angle: float, active: bool):
    """The user's knob picture (assets/wizard_knob.jpg), only resized and turned to show the value; grey and pale
    while the Wizard is not chosen."""
    from PIL import Image, ImageEnhance, ImageOps, ImageTk
    base = Image.open(ASSETS / "wizard_knob.jpg").convert("RGB")
    s = min(base.size)
    base = base.crop(((base.width - s) // 2, (base.height - s) // 2, (base.width + s) // 2, (base.height + s) // 2))
    im = base.rotate(-angle, resample=Image.BICUBIC, fillcolor=base.getpixel((2, 2)))
    im = im.resize((size, size), Image.LANCZOS)
    if not active:
        im = ImageOps.grayscale(im).convert("RGB")
        im = ImageEnhance.Brightness(ImageEnhance.Contrast(im).enhance(0.45)).enhance(1.12)
    mask = Image.new("L", (size * 4, size * 4), 0)
    from PIL import ImageDraw
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask.resize((size, size), Image.LANCZOS))
    return ImageTk.PhotoImage(out)


def _grey(hex_: str) -> str:
    r, g, b = int(hex_[1:3], 16), int(hex_[3:5], 16), int(hex_[5:7], 16)
    v = int(0.3 * r + 0.59 * g + 0.11 * b)
    v = 200 + (v - 128) // 8
    return f"#{v:02X}{v:02X}{v:02X}"


def user_first_name(license_name: str = "") -> str:
    """The first name of the user: from the licence, else the Windows display name, else the log-in name."""
    n = W.first_name(license_name)
    if n:
        return n
    try:
        import ctypes
        size = ctypes.c_ulong(256)
        buf = ctypes.create_unicode_buffer(256)
        if ctypes.windll.secur32.GetUserNameExW(3, buf, ctypes.byref(size)) and buf.value.strip():
            n = W.first_name(buf.value.split(",")[-1] if "," in buf.value else buf.value)
    except Exception:                                                        # noqa: BLE001
        n = ""
    if not n:
        try:
            import os
            n = W.first_name(os.environ.get("USERNAME", "") or os.getlogin())
        except Exception:                                                    # noqa: BLE001
            n = ""
    return n


# ---------------------------------------------------------------- the Wizard

class WizardUI:
    """Everything of the Wizard inside the editor.  `env` holds what the editor shares with it (callables and the
    lists of the page state)."""

    MIN_LW, MAX_LW = 3.0, 40.0

    def __init__(self, env: dict):
        self.e = env
        self.cv: tk.Canvas = env["cv"]
        self.cur: dict = env["cur"]
        self.cur.setdefault("wiz", [])                    # the highlight strokes (part of Undo / Redo)
        self.color = "yellow"
        self.lw = 10.0
        self.active = False
        self.bubbles: Dict[int, dict] = {}
        self.seq = 0
        self.greeted = False
        self.lang = env.get("lang", "en") if env.get("lang") in W.MSG else "en"
        self.name = env.get("user", "") or ""
        self._cursor = None
        self._drag = None
        self._erase = None
        self._poll_job = None

    # ---------------------------------------------------------------- tool bar
    def toolbar(self, top, before=None) -> tk.Radiobutton:
        e = self.e
        import tkinter.ttk as ttk
        rb = ttk.Radiobutton(top, text="Wizard", image=e["icon"]("wand"), compound="left", value="wizard",
                             variable=e["mode"], command=lambda: e["set_mode"](), style="Toolbutton")
        rb.pack(side="left", padx=(0, 2), **({"before": before} if before else {}))
        e["tip"](rb, "Wizard: paint roughly over anything wrong on the page (a word, a line, a box, a picture, a "
                     "stamp …) and write in the chat box what is wrong – or press Fix and it is found by itself.  "
                     "Go repairs only that place.  Right mouse button: rub the highlight out.  Esc: leave the tool.")
        box = tk.Frame(top, bg="#CBD5E1", padx=1, pady=1)
        box.pack(side="left", padx=(2, 4), **({"before": before} if before else {}))
        inner = tk.Frame(box, bg="#F8FAFC", padx=3, pady=2)
        inner.pack()
        self.sw: Dict[str, tk.Canvas] = {}
        for k, hx, names in W.COLORS:
            c = tk.Canvas(inner, width=16, height=16, highlightthickness=0, bg="#F8FAFC", cursor="arrow")
            c.pack(side="left", padx=1)
            c.bind("<Button-1>", lambda _e, k=k: self.pick(k))
            e["tip"](c, f"Highlight colour: {names[-1] if names[-1].isascii() else k} – name it in the chat "
                        f"(e.g. “the {k} part …”)")
            self.sw[k] = c
        self.knob_lbl = tk.Label(inner, bg="#F8FAFC", cursor="arrow", bd=0)
        self.knob_lbl.pack(side="left", padx=(5, 1))
        self.size_lbl = tk.Label(inner, text="", bg="#F8FAFC", fg="#94A3B8", font=("Segoe UI", 8), width=5)
        self.size_lbl.pack(side="left")
        self.knob_lbl.bind("<MouseWheel>", lambda ev: self.turn(1 if ev.delta > 0 else -1))
        self.knob_lbl.bind("<ButtonPress-1>", lambda ev: setattr(self, "_kn", (ev.y_root, self.lw)))
        self.knob_lbl.bind("<B1-Motion>", self._knob_drag)
        e["tip"](self.knob_lbl, "Size of the highlight brush: turn with the mouse wheel or drag up / down")
        self.refresh_bar()
        return rb

    def _knob_drag(self, ev) -> None:
        if not self.active or not getattr(self, "_kn", None):
            return
        y0, lw0 = self._kn
        self.set_lw(lw0 + (y0 - ev.y_root) * 0.25)

    def turn(self, d: int) -> None:
        if self.active:
            self.set_lw(self.lw + d * (1 if self.lw < 12 else 2))

    def set_lw(self, v: float) -> None:
        self.lw = round(max(self.MIN_LW, min(self.MAX_LW, v)))
        self.refresh_bar()

    def pick(self, k: str) -> None:
        if self.active:
            self.color = k
            self.refresh_bar()

    def refresh_bar(self) -> None:
        for k, c in self.sw.items():
            c.delete("all")
            col = W.HEX[k] if self.active else _grey(W.HEX[k])
            sel = self.active and k == self.color
            c.create_rectangle(1, 1, 15, 15, fill=col, outline="#0F172A" if sel else ("#94A3B8" if self.active else
                                                                                       "#D5D9E0"),
                               width=2 if sel else 1)
            c.config(cursor="hand2" if self.active else "arrow")
        ang = -135 + 270 * (self.lw - self.MIN_LW) / (self.MAX_LW - self.MIN_LW)
        try:
            self._knob_img = knob_image(24, ang, self.active)
            self.knob_lbl.config(image=self._knob_img)
        except Exception:                                                    # noqa: BLE001
            self.knob_lbl.config(text="◉", fg="#2E6BFF" if self.active else "#B0B7C3")
        self.size_lbl.config(text=f"{int(self.lw)} pt" if self.active else f"{int(self.lw)} pt",
                             fg="#1E293B" if self.active else "#B0B7C3")
        self.knob_lbl.config(cursor="sb_v_double_arrow" if self.active else "arrow")

    def set_active(self, on: bool) -> None:
        if on != self.active:
            self.active = on
            self.refresh_bar()

    def cursor(self) -> str:
        if self._cursor is None:
            self._cursor = wand_cursor(self.e["folder"])
        return self._cursor

    # ---------------------------------------------------------------- strokes
    def press(self, pi: int, x: float, y: float) -> None:
        self.seq += 1
        s = {"id": self.seq, "page": pi, "color": self.color, "lw": float(self.lw), "pts": [[round(x, 2), round(y, 2)]]}
        self.cur["wiz"].append(s)
        self._drag = s

    def motion(self, pi: int, x: float, y: float) -> None:
        s = self._drag
        if not s or s["page"] != pi:
            return
        lx, ly = s["pts"][-1]
        if math.hypot(x - lx, y - ly) < 0.8:
            return
        s["pts"].append([round(x, 2), round(y, 2)])
        sc = self.e["cur"]["geom"][pi][1]
        a, b = self.e["to_cv"](pi, lx, ly), self.e["to_cv"](pi, x, y)
        self.cv.create_line(*a, *b, fill=W.HEX[s["color"]], width=max(2.0, s["lw"] * sc), capstyle="round",
                            stipple="gray50", tags=("ov", "wiz"))

    def release(self) -> None:
        s, self._drag = self._drag, None
        if not s:
            return
        if len(s["pts"]) < 2:
            x, y = s["pts"][0]
            s["pts"].append([x + 0.4, y + 0.4])
        self._attach(s)
        self.e["after_change"](None)                     # (Undo remembers it; the page is not typeset for it)
        self.redraw()

    def erase(self, pi: int, x: float, y: float) -> None:
        """Right mouse button: the highlight under the pointer is rubbed out (the stroke may break in two)."""
        r = max(self.lw, 6.0) / 2.0
        changed = False
        for s in list(self.cur["wiz"]):
            if s["page"] != pi:
                continue
            keep, pieces = [], []
            for p in s["pts"]:
                if math.hypot(p[0] - x, p[1] - y) <= r + s["lw"] / 2:
                    if keep:
                        pieces.append(keep)
                    keep = []
                    changed = True
                else:
                    keep.append(p)
            if keep:
                pieces.append(keep)
            if len(pieces) == 1 and len(pieces[0]) == len(s["pts"]):
                continue
            idx = self.cur["wiz"].index(s)
            self.cur["wiz"].remove(s)
            for n, pts in enumerate(pieces):
                if len(pts) >= 2:
                    s2 = dict(s, pts=pts, id=s["id"] if n == 0 else self._new_id())
                    self.cur["wiz"].insert(idx, s2)
                    for b in self.bubbles.values():
                        if s["id"] in b["strokes"] and s2["id"] not in b["strokes"]:
                            b["strokes"].append(s2["id"])
        if changed:
            self.sync()
            self.e["overlay"]()

    def _new_id(self) -> int:
        self.seq += 1
        return self.seq

    def strokes_of(self, b: dict) -> List[dict]:
        return [s for s in self.cur["wiz"] if s["id"] in b["strokes"]]

    @staticmethod
    def sbox(ss: List[dict]):
        bs = [W.stroke_box(s["pts"], s["lw"]) for s in ss]
        return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))

    def _attach(self, s: dict) -> None:
        """A new stroke belongs to the open chat box nearby (or the one that asked 'where?'); else a new chat box."""
        best, dist = None, 1e9
        for b in self.bubbles.values():
            ss = self.strokes_of(b)
            if b.get("closed") or (ss and ss[0]["page"] != s["page"]):
                continue
            if b.get("pending") == "where":
                best, dist = b, -1
                break
            if not ss or b.get("state") == "done":
                continue
            bx, sb = self.sbox(ss), W.stroke_box(s["pts"], s["lw"])
            d = max(0.0, max(bx[0], sb[0]) - min(bx[2], sb[2])) + max(0.0, max(bx[1], sb[1]) - min(bx[3], sb[3]))
            if d < 45 and d < dist:
                best, dist = b, d
        if best is not None:
            best["strokes"].append(s["id"])
            if best.get("pending") == "where":
                best["pending"] = None
                again = best.pop("waiting", None)
                if again:
                    self._understand(best, again)
            self._expand(best, True)
            return
        self._new_bubble(s)

    # ---------------------------------------------------------------- the chat box
    def _new_bubble(self, s: dict) -> None:
        e = self.e
        bid = self._new_id()
        rtl = self.lang in ("fa", "ar", "he", "ur")
        fr = tk.Frame(self.cv, bg=W.HEX[s["color"]], padx=2, pady=2)
        body = tk.Frame(fr, bg="#FFFFFF")
        body.pack(fill="both", expand=True)
        head = tk.Frame(body, bg="#0F172A")
        head.pack(fill="x")
        dot = tk.Canvas(head, width=12, height=12, bg="#0F172A", highlightthickness=0)
        dot.create_oval(2, 2, 11, 11, fill=W.HEX[s["color"]], outline="")
        dot.pack(side="left", padx=(6, 3), pady=4)
        tk.Label(head, text="DeepTome Wizard", fg="#E2E8F0", bg="#0F172A", font=("Segoe UI Semibold", 9)).pack(
            side="left")
        xb = tk.Label(head, text="✕", fg="#CBD5E1", bg="#0F172A", font=("Segoe UI", 10), cursor="hand2", padx=6)
        xb.pack(side="right")
        xb.bind("<Button-1>", lambda _e: self.close(bid))
        e["tip"](xb, "Close – the highlight goes too")
        full = tk.Frame(body, bg="#FFFFFF")
        full.pack(fill="both", expand=True)               # (opened at first; small when the mouse goes away)
        BT = e["BidiText"]
        log = BT(full, font=("Tahoma", 9), readonly=True, multiline=True, width=300, height=118, pad=(6, 4),
                 border="#E2E8F0", auto_dir=True)
        log.pack(fill="x", padx=4, pady=(4, 2))
        row = tk.Frame(full, bg="#FFFFFF")
        row.pack(fill="x", padx=4, pady=(0, 4))
        inp = BT(row, font=("Tahoma", 10), multiline=False, width=300, height=30, pad=(6, 3), border="#94A3B8",
                 on_key=lambda vk, c, sh, bid=bid: self._key(bid, vk, c, sh))
        inp.pack(fill="x")
        btns = tk.Frame(full, bg="#FFFFFF")
        btns.pack(fill="x", padx=4, pady=(0, 5))

        def mk(text, cmd, accent=False):
            b_ = tk.Label(btns, text=text, bg="#2563EB" if accent else "#E2E8F0", fg="white" if accent else "#0F172A",
                          font=("Segoe UI Semibold", 9), padx=12, pady=3, cursor="hand2")
            b_.bind("<Button-1>", lambda _e: cmd())
            return b_
        go = mk("Go ▶", lambda: self.go(bid), True)
        go.pack(side="right")
        fx = mk("Fix ✨", lambda: self.fix(bid))
        fx.pack(side="right", padx=4)
        snd = mk("Send", lambda: self.send(bid))
        snd.pack(side="left")
        e["tip"](go, "Repair exactly this highlighted place now")
        e["tip"](fx, "Find the fault of this place by myself and repair it")
        small = tk.Label(body, text="", bg="#FFFFFF", fg="#64748B", font=("Segoe UI", 8), anchor="w", padx=6)
        win_id = self.cv.create_window(0, 0, window=fr, anchor="nw", tags=("inline", "wizbub"))
        b = {"id": bid, "strokes": [s["id"]], "frame": fr, "full": full, "small": small, "log": log, "inp": inp,
             "win": win_id, "plan": [], "state": "new", "pending": None, "expanded": True, "rtl": rtl,
             "color": s["color"], "text": ""}
        self.bubbles[bid] = b
        if not self.greeted and self.name:
            self.greeted = True
            self.say(b, W.msg(self.lang, "hello", name=self.name, color=s["color"]))
        else:
            self.greeted = True
            self.say(b, W.msg(self.lang, "hello2", color=s["color"]))
        inp.set_rtl(rtl)
        self.redraw()
        self.cv.after(120, lambda: (inp.focus() if self.bubbles.get(bid) else None))
        self._poll()

    def say(self, b: dict, text: str, me: bool = False) -> None:
        b["text"] = (b["text"] + ("\n\n" if b["text"] else "") + ("» " if me else "") + text).strip()
        try:
            b["log"].set_readonly(False)
            b["log"].set(b["text"])
            b["log"].set_rtl(b["rtl"])
            b["log"].set_readonly(True)
            b["log"].see_end()
        except Exception:                                                    # noqa: BLE001
            pass
        last = text.splitlines()[0] if text else ""
        b["small"].config(text=("✓ " if b["state"] == "done" else "💬 ") + (last[:40] + ("…" if len(last) > 40 else "")
                                                                            if last.isascii() else "DeepTome"))

    def _key(self, bid: int, vk: int, ctrl: bool, shift: bool) -> bool:
        if vk == 0x0D:                                    # Enter: send
            self.cv.after(1, lambda: self.send(bid))
            return True
        if vk == 0x1B:                                    # Esc: out of the box
            self.cv.after(1, lambda: (self.cv.focus_set(), self._expand(self.bubbles.get(bid), False)))
            return True
        return False

    def _expand(self, b: Optional[dict], on: bool) -> None:
        if not b or b.get("closed") or b["expanded"] == on:
            return
        b["expanded"] = on
        if on:
            b["small"].pack_forget()
            b["full"].pack(fill="both", expand=True)
        else:
            b["full"].pack_forget()
            b["small"].pack(fill="x")
        self.redraw()

    def _poll(self) -> None:
        """Pointer over a chat box: it opens; away from it: small and pale (it stays open while typing)."""
        if self._poll_job is not None:
            return

        def tick():
            self._poll_job = None
            if not any(not b.get("closed") for b in self.bubbles.values()):
                return
            try:
                px, py = self.cv.winfo_pointerxy()
            except Exception:                                                # noqa: BLE001
                return
            for b in self.bubbles.values():
                if b.get("closed"):
                    continue
                fr = b["frame"]
                try:
                    x0, y0 = fr.winfo_rootx(), fr.winfo_rooty()
                    inside = x0 - 8 <= px <= x0 + fr.winfo_width() + 8 and y0 - 8 <= py <= y0 + fr.winfo_height() + 8
                    typing = b["inp"].has_focus() and b["inp"].get().strip()
                except Exception:                                            # noqa: BLE001
                    continue
                if inside or typing or b.get("pending") or b.get("state") in ("new", "planned"):
                    b["leave"] = 0
                    self._expand(b, True)
                else:
                    b["leave"] = b.get("leave", 0) + 1
                    if b["leave"] >= 3:
                        self._expand(b, False)
            self._poll_job = self.cv.after(250, tick)
        self._poll_job = self.cv.after(250, tick)

    def close(self, bid: int) -> None:
        """Close: the chat box and its highlight disappear as if nothing had happened (repairs already done stay –
        Undo takes them back)."""
        b = self.bubbles.get(bid)
        if not b:
            return
        b["closed"] = True
        ids = set(b["strokes"])
        self.cur["wiz"][:] = [s for s in self.cur["wiz"] if s["id"] not in ids]
        try:
            self.cv.delete(b["win"])
            b["frame"].destroy()
        except Exception:                                                    # noqa: BLE001
            pass
        self.bubbles.pop(bid, None)
        self.e["after_change"](None)
        self.e["overlay"]()

    def sync(self) -> None:
        """After Undo / Redo / erasing: a chat box without any highlight left is closed."""
        have = {s["id"] for s in self.cur["wiz"]}
        for bid, b in list(self.bubbles.items()):
            b["strokes"] = [i for i in b["strokes"] if i in have]
            if not b["strokes"] and b.get("pending") != "where":
                b["closed"] = True
                try:
                    self.cv.delete(b["win"])
                    b["frame"].destroy()
                except Exception:                                            # noqa: BLE001
                    pass
                self.bubbles.pop(bid, None)

    def clear_all(self) -> None:
        for bid in list(self.bubbles):
            self.close(bid)

    # ---------------------------------------------------------------- drawing (called by the editor's overlay)
    def redraw(self) -> None:
        cv, e = self.cv, self.e
        cv.delete("wiz")
        geom = self.cur.get("geom") or []
        for s in self.cur["wiz"]:
            if s["page"] >= len(geom) or len(s["pts"]) < 2:
                continue
            sc = geom[s["page"]][1]
            pp = []
            for x, y in s["pts"]:
                pp += list(e["to_cv"](s["page"], x, y))
            cv.create_line(*pp, fill=W.HEX[s["color"]], width=max(2.0, s["lw"] * sc), capstyle="round",
                           joinstyle="round", smooth=True, stipple="gray50", tags=("ov", "wiz"))
        for b in self.bubbles.values():
            ss = self.strokes_of(b)
            if not ss or ss[0]["page"] >= len(geom):
                cv.itemconfigure(b["win"], state="hidden")
                continue
            pi = ss[0]["page"]
            x0, y0, x1, y1 = self.sbox(ss)
            a, c = e["to_cv"](pi, x0, y0), e["to_cv"](pi, x1, y1)
            b["frame"].update_idletasks()
            w, h = b["frame"].winfo_reqwidth(), b["frame"].winfo_reqheight()
            vis_r = cv.canvasx(cv.winfo_width())
            vis_t, vis_b = cv.canvasy(0), cv.canvasy(cv.winfo_height())
            if c[0] + 26 + w <= vis_r:                    # beside the highlight (right) …
                bx = c[0] + 26
                by = max(vis_t + 4, min((a[1] + c[1]) / 2 - 18, vis_b - h - 6))
                ax, ay = c[0], (a[1] + c[1]) / 2
                tx, ty = bx, max(by + 8, min(ay, by + h - 8))
            else:                                         # … else below it, or above when there is no room below
                bx = max(cv.canvasx(0) + 4, min(a[0], vis_r - w - 6))
                below = c[1] + 22 + h <= vis_b
                by = c[1] + 22 if below else max(vis_t + 4, a[1] - 22 - h)
                ax, ay = (a[0] + c[0]) / 2, c[1] if below else a[1]
                tx, ty = max(bx + 10, min(ax, bx + w - 10)), by if below else by + h
            cv.coords(b["win"], bx, by)
            cv.itemconfigure(b["win"], state="normal")
            cv.create_line(ax, ay, tx, ty, fill=W.HEX[b["color"]], width=1.5, tags=("ov", "wiz"))
            cv.create_oval(ax - 3, ay - 3, ax + 3, ay + 3, fill=W.HEX[b["color"]], outline="#0F172A",
                           tags=("ov", "wiz"))
            cv.tag_raise(b["win"])
            del w, h

    # ---------------------------------------------------------------- understanding
    def send(self, bid: int) -> None:
        b = self.bubbles.get(bid)
        if not b:
            return
        text = b["inp"].get().strip()
        if not text:
            return
        b["inp"].clear()
        self.say(b, text, me=True)
        if b.get("pending") == "persinglish":
            yes = W.answer_yes(text)
            if yes is None:
                yes = not bool(re.search(r"[A-Za-z]", text))
                b["pend_word"] = text if re.search(r"[A-Za-z]", text) else b.get("pend_word")
            b["pending"] = None
            self._apply_original(b, yes)
            return
        if b.get("pending") == "which_word":
            b["pending"] = None
            b["pend_word"] = text.strip()
            b["pending"] = "persinglish"
            self.say(b, W.msg(self.lang, "persinglish", word=text.strip(), fa=W.persinglish(text.strip())))
            return
        self._understand(b, text)

    def _understand(self, b: dict, text: str, intents: Optional[List[dict]] = None) -> None:
        if intents is None:
            intents = W.parse_request(text)
            llm = self.e.get("llm")                       # (local model: only when the rules did not understand)
            if llm and any(it["kind"] == "unknown" for it in intents):
                self.say(b, W.msg(self.lang, "thinking"))
                known = [it for it in intents if it["kind"] != "unknown"]
                res: dict = {}

                def work() -> None:
                    try:
                        res["v"] = W.parse_llm_reply(llm(W.llm_prompt(text)), text)
                    except Exception:                    # noqa: BLE001  (no model / no answer: the rules' result)
                        res["v"] = []

                def wait() -> None:
                    if "v" not in res:
                        self.cv.after(150, wait)
                        return
                    if self.bubbles.get(b["id"]) is b:
                        self._understand(b, text, known + res["v"] if res["v"] else intents)
                threading.Thread(target=work, daemon=True).start()
                self.cv.after(150, wait)
                return
        items, unknown = [], []
        for it in intents:
            if it["kind"] == "unknown":
                unknown.append(it["text"])
                continue
            ss = self.strokes_of(b)
            if it["colors"]:
                named = [s for s in self.cur["wiz"] if s["color"] in it["colors"]
                         and (s["id"] in b["strokes"] or not ss or s["page"] == ss[0]["page"])]
                if not named:
                    b["pending"], b["waiting"] = "where", text
                    self.say(b, W.msg(self.lang, "where_color", color=it["colors"][0]))
                    return
                for s in named:
                    if s["id"] not in b["strokes"]:
                        b["strokes"].append(s["id"])
                ss = named
            if not ss:
                b["pending"], b["waiting"] = "where", text
                self.say(b, W.msg(self.lang, "where"))
                return
            items.append(dict(it, strokes=[s["id"] for s in ss]))
        if unknown and not items:
            self.say(b, W.msg(self.lang, "unknown", text=unknown[0]))
            return
        b["plan"] = items
        b["state"] = "planned"
        lines = []
        for it in items:
            lines.append("• " + W.msg(self.lang, "k_" + it["kind"], n=it["steps"]))
        self.say(b, W.msg(self.lang, "plan", items="\n".join(lines)))
        self.redraw()

    # ---------------------------------------------------------------- repairing
    def fix(self, bid: int) -> None:
        """Fix: no words needed – the faults of the highlighted place are found by the rules and repaired."""
        b = self.bubbles.get(bid)
        if not b:
            return
        ss = self.strokes_of(b)
        ks = self._blocks(ss)
        kinds: List[str] = []
        for k in ks:
            ctx = self._ctx(k)
            for i in W.auto_intents(W.diagnose(self._text(k), ctx["ink"], float(self.e["paras"][k].get("size", 10)),
                                               ctx["cell"], ctx["lines"], b["rtl"], ctx["neighbours"])):
                if i not in kinds:
                    kinds.append(i)
        if not ks:
            kinds = ["erase"]                            # nothing of the text: the background is repaired
        if not kinds:
            self.say(b, W.msg(self.lang, "nothing"))
            return
        b["plan"] = [{"kind": k_, "colors": [], "steps": 2, "text": "", "strokes": [s["id"] for s in ss]}
                     for k_ in kinds]
        self.go(bid)

    def go(self, bid: int) -> None:
        b = self.bubbles.get(bid)
        if not b:
            return
        if not b["plan"]:
            text = b["inp"].get().strip()
            if text:
                self.send(bid)
                if not b["plan"] or b.get("pending"):
                    return
            else:
                self.fix(bid)
                return
        e = self.e
        edits, paras = e["edits"], e["paras"]
        done, notes = [], []
        for it in b["plan"]:
            ss = [s for s in self.cur["wiz"] if s["id"] in it["strokes"]]
            if not ss:
                continue
            ks = self._blocks(ss)
            if it["kind"] == "erase":
                self._heal(ss)
                done.append(it["kind"])
                continue
            if not ks:
                notes.append(W.msg(self.lang, "where"))
                continue
            for k in ks:
                ed = edits.setdefault(str(k), {})
                ctx = self._ctx(k)
                ctx.update(steps=it["steps"], scale=ed.get("scale", 1.0), dy=ed.get("dy", 0.0), retr=ed.get("retr", 0))
                para = dict(paras[k], text=self._text(k), words=self._words(k, ss), rtl=b["rtl"])
                r = W.plan(it["kind"], para, ctx)
                if r.get("ask") == "persinglish":
                    b["pending"], b["pend_word"], b["pend_k"] = "persinglish", r["word"], k
                    b["pend_under"] = para["words"]
                    self.say(b, W.msg(self.lang, "persinglish", word=r["word"], fa=W.persinglish(r["word"])))
                    continue
                if r.get("ask") == "which_word":
                    b["pending"], b["pend_k"], b["pend_under"] = "which_word", k, para["words"]
                    self.say(b, W.msg(self.lang, "which_word"))
                    continue
                if r.get("skip"):
                    notes.append(W.msg(self.lang, "skip_" + r["skip"]) if ("skip_" + r["skip"]) in W.MSG["en"] else "")
                    continue
                for kk, vv in (r.get("edit") or {}).items():
                    if vv is None:
                        ed.pop(kk, None)
                    else:
                        ed[kk] = vv
                if it["kind"] not in done:
                    done.append(it["kind"])
            for k in ks:
                if not {kk: vv for kk, vv in edits.get(str(k), {}).items() if vv}:
                    edits.pop(str(k), None)
        b["plan"] = []
        if done:
            b["state"] = "done"
            self.say(b, W.msg(self.lang, "done", items="، ".join(W.msg(self.lang, "k_" + d, n=2) for d in done)
                              if self.lang == "fa" else ", ".join(W.msg(self.lang, "k_" + d, n=2) for d in done)))
            e["after_change"](60)                         # the page is typeset again with the repairs
            if not b.get("pending"):
                self.cv.after(900, lambda: self._expand(self.bubbles.get(bid), False))
        for n in [n for n in notes if n][:2]:
            self.say(b, n)
        self.redraw()

    def _apply_original(self, b: dict, persian: bool) -> None:
        k = b.get("pend_k")
        word = b.get("pend_word") or ""
        if k is None or not word:
            return
        new = W.persinglish(word) if persian else word
        ed = self.e["edits"].setdefault(str(k), {})
        ed["text"] = W.replace_words(self._text(k), b.get("pend_under") or [], new)
        b["state"] = "done"
        self.say(b, W.msg(self.lang, "done", items=W.msg(self.lang, "k_keep_original") + f": {new}"))
        self.e["after_change"](60)
        self.cv.after(900, lambda: self._expand(self.bubbles.get(b["id"]), False))

    def _heal(self, ss: List[dict]) -> None:
        """Erase + repair: the area of the stroke grown to whole words and a margin, healed from its surroundings
        (VincaNet) when the page is typeset; the blocks inside it are left out."""
        e = self.e
        pi = ss[0]["page"]
        words = self._page_words(pi)
        sbs = [W.stroke_box(s["pts"], s["lw"]) for s in ss]
        wb = [tuple(w[:4]) for w in words if any(W._inter(tuple(w[:4]), r) > 0 for r in sbs)]
        region = W.heal_region(wb, [{"pts": s["pts"], "lw": s["lw"]} for s in ss], pad=2.5)
        hs = W.heal_stroke(region)
        e["cur"]["rid"] += 1
        hs.update(rid=e["cur"]["rid"], page=pi, dx=0.0, dy=0.0, wiz_heal=True)
        e["areas"].append(hs)
        for k in self._blocks(ss, min_share=0.5):        # a block that lies in the area: its text goes too
            ed = e["edits"].setdefault(str(k), {})
            ed["text"] = " "

    # ---------------------------------------------------------------- the page around a block
    def _text(self, k: int) -> str:
        t = (self.e["edits"].get(str(k)) or {}).get("text")
        return t if isinstance(t, str) and t.strip() else self.e["paras"][k].get("text", "")

    def _blocks(self, ss: List[dict], min_share: float = 0.12) -> List[int]:
        if not ss:
            return []
        pi = ss[0]["page"]
        idx = [k for k, p in enumerate(self.e["paras"]) if p.get("pi") == pi and p.get("bbox")]
        boxes = [tuple(self.e["moved_box"](k)) for k in idx]
        return [idx[i] for i in W.targets([{"pts": s["pts"], "lw": s["lw"]} for s in ss], boxes, min_share)]

    def _page_words(self, pi: int) -> list:
        key = (self.cur.get("pdf"), pi)
        c = self.cur.setdefault("wiz_words", {})
        if key not in c:
            try:
                import fitz
                with fitz.open(self.cur["pdf"]) as doc:
                    c.clear()
                    c[key] = doc[pi].get_text("words")
                    try:
                        from dtlayout import cells
                        c[("rules",) + key] = cells.page_rules(doc[pi])
                    except Exception:                                        # noqa: BLE001
                        c[("rules",) + key] = ([], [], [])
            except Exception:                                                # noqa: BLE001
                c[key] = []
        return c.get(key) or []

    def _ctx(self, k: int) -> dict:
        from dtlayout import cells
        p = self.e["paras"][k]
        pi = p.get("pi", 0)
        words = self._page_words(pi)
        rules = self.cur.get("wiz_words", {}).get(("rules", self.cur.get("pdf"), pi)) or ([], [], [])
        box = tuple(self.e["moved_box"](k))
        ink = W.ink_box(words, box) or box
        cell = None
        try:
            c = cells.cell_of(rules, box)
            if any(v is not None for v in c.values()):
                cell = c
        except Exception:                                                    # noqa: BLE001
            cell = None
        lines = [y for y, a, bb in rules[0] if a < ink[2] - 2 and bb > ink[0] + 2 and ink[1] - 30 < y < ink[3] + 30]
        neigh = [tuple(self.e["moved_box"](j)) for j, q in enumerate(self.e["paras"])
                 if j != k and q.get("pi") == pi and q.get("bbox")]
        return {"ink": ink, "cell": cell, "lines": lines, "neighbours": neigh}

    def _words(self, k: int, ss: List[dict]) -> List[str]:
        p = self.e["paras"][k]
        box = tuple(self.e["moved_box"](k))
        sbs = [W.stroke_box(s["pts"], s["lw"]) for s in ss]
        x0, x1 = min(b[0] for b in sbs), max(b[2] for b in sbs)
        return W.words_under(self._text(k), box, x0, x1, bool(self.e.get("rtl")), int(p.get("n_lines", 1) or 1))
