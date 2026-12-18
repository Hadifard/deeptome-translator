"""4.5 the Parser (dtlayout.parser): every drawn part of a page on its own."""
import collections

import fitz

from dtlayout import parser


def _page():
    doc = fitz.open()
    pg = doc.new_page(width=400, height=300)
    sh = pg.new_shape()                                 # a table of 3×2 cells drawn as ONE path of lines
    for y in (50, 80, 110):
        sh.draw_line((50, y), (250, y))
    for x in (50, 150, 250):
        sh.draw_line((x, 50), (x, 110))
    sh.finish(color=(0, 0, 0), width=0.8)
    sh.commit()
    pg.draw_rect(fitz.Rect(51, 51, 149, 79), color=None, fill=(0.8, 0.9, 1.0))   # a coloured cell
    pg.draw_rect(fitz.Rect(300, 50, 310, 60), color=(0, 0, 0), width=0.6)         # a check box
    pg.draw_rect(fitz.Rect(300, 100, 380, 140), color=(0, 0, 1), width=1)         # a frame
    pg.draw_rect(fitz.Rect(300, 200, 380, 240), color=None, fill=(1, 1, 1))       # white on white: nothing
    pg.draw_circle((60, 200), 10, color=(1, 0, 0))                                # a shape
    return doc, pg


def test_every_part_alone():
    doc, pg = _page()
    ps = parser.parse_page(pg)
    c = collections.Counter(p["kind"] for p in ps)
    assert c["line"] == 6                               # 3 rules across, 3 down: each one alone
    assert c["fill"] == 1 and c["checkbox"] == 1 and c["frame"] == 1 and c["shape"] == 1
    f = next(p for p in ps if p["kind"] == "fill")
    assert f["style"]["fill"] == "#CCE5FF"
    ln = [p for p in ps if p["kind"] == "line" and p["dir"] == "h"]
    assert all(abs((p["bbox"][2] - p["bbox"][0]) - 200) < 0.5 for p in ln)
    doc.close()


def _png(im):
    import io
    b = io.BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()


def _stamp_and_signature():
    """A scanned stamp (blue ink, two rings, many shades) and a signature (a thin uneven pen line)."""
    import math
    import random
    from PIL import Image, ImageDraw, ImageFilter
    rnd = random.Random(3)
    st = Image.new("RGB", (240, 240), "white")
    d = ImageDraw.Draw(st)
    for r_, w_ in ((110, 5), (80, 3)):
        d.ellipse((120 - r_, 120 - r_, 120 + r_, 120 + r_), outline=(40, 60, 170), width=w_)
    for k in range(26):                                     # letters round the ring
        a = k / 26 * 2 * math.pi
        x, y = 120 + 95 * math.cos(a), 120 + 95 * math.sin(a)
        d.rectangle((x - 3, y - 4, x + 3, y + 4), outline=(50, 70, 180), width=2)
    px = st.load()
    for _ in range(9000):                                   # the uneven ink of a real stamp
        x, y = rnd.randrange(240), rnd.randrange(240)
        if px[x, y] != (255, 255, 255):
            v = rnd.randrange(-60, 60)
            px[x, y] = (max(0, 40 + v // 3), max(0, 60 + v // 3), min(255, 170 + v))
    st = st.filter(ImageFilter.GaussianBlur(0.8))
    sg = Image.new("RGB", (400, 120), "white")
    d = ImageDraw.Draw(sg)
    pts = [(20 + i * 3.6, 60 + 30 * math.sin(i / 6.0) * math.cos(i / 17.0)) for i in range(100)]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        d.line((x0, y0, x1, y1), fill=(20, 30, 110), width=rnd.choice((2, 3)))
    sg = sg.filter(ImageFilter.GaussianBlur(0.7))
    return st, sg


def test_stamp_signature_logo():
    st, sg = _stamp_and_signature()
    doc = fitz.open()
    pg = doc.new_page(width=595, height=842)
    pg.insert_image(fitz.Rect(380, 600, 480, 700), stream=_png(st))           # stamp
    pg.insert_image(fitz.Rect(80, 620, 260, 674), stream=_png(sg))            # signature
    from PIL import Image, ImageDraw
    lg = Image.new("RGB", (200, 80), "white")                                   # a logo: few flat colours
    d = ImageDraw.Draw(lg)
    d.rectangle((10, 10, 70, 70), fill=(220, 30, 40))
    d.ellipse((90, 10, 150, 70), fill=(30, 160, 60))
    pg.insert_image(fitz.Rect(40, 30, 140, 70), stream=_png(lg))
    kinds = sorted(p["kind"] for p in parser.parse_page(pg) if p["kind"] in ("stamp", "signature", "logo",
                                                                               "picture", "photo"))
    assert kinds == ["logo", "signature", "stamp"], kinds
    doc.close()


def test_words_inside_a_picture():
    """White bold words on a blue band inside a picture: read, with their colour, the band's colour and 'bold'."""
    import pytest
    dt_ocr = pytest.importorskip("dt_ocr")
    if not dt_ocr.reader_available():
        pytest.skip("RapidOCR is not installed")
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (1200, 160), (62, 126, 193))
    try:
        fnt = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 64)
    except OSError:
        pytest.skip("no Arial Bold")
    ImageDraw.Draw(im).text((60, 40), "PLEASE TELL US ABOUT YOU", font=fnt, fill=(255, 255, 255))
    doc = fitz.open()
    pg = doc.new_page(width=595, height=842)
    pg.insert_image(fitz.Rect(50, 100, 530, 164), stream=_png(im))
    w = parser.picture_words(pg, [[50, 100, 530, 164]], lambda bgr: dt_ocr.read_lines_bgr(bgr, ["en"]))
    assert "PLEASE TELL US ABOUT YOU" in " ".join(x["text"] for x in w).upper().replace("  ", " "), w
    p = w[0]
    assert 22 <= p["size"] <= 30, p["size"]                    # Arial 64 px in 480 pt for 1200 px: 25.6 pt
    assert p["flat"] and p["bold"]
    r, g, b = (int(p["style"]["color"][i:i + 2], 16) for i in (1, 3, 5))
    assert min(r, g, b) > 200                                 # white words
    assert p["bg"].upper() in ("#3E7EC1", "#3E7EC0", "#3D7EC1", "#3E7DC1")
    assert 50 < p["bbox"][0] < 100 and 100 < p["bbox"][1] < p["bbox"][3] < 164
    doc.close()


def test_text_roles():
    blocks = [{"pi": 0, "text": "Deep Learning for Maps", "size": 20},
              {"pi": 0, "text": "Ana Ruiz, Tom Berg and Li Wei", "size": 11},
              {"pi": 0, "text": "Abstract. We study maps. They are good.", "size": 10},
              {"pi": 0, "text": "Figure 1: The map of the city.", "size": 9},
              {"pi": 1, "text": "References", "size": 12, "bold": True},
              {"pi": 1, "text": "[1] Ruiz, A. Maps. 2020.", "size": 9}]
    assert parser.text_roles(blocks) == ["heading", "authors", "paragraph", "caption", "heading", "references"]


def test_touching_pieces_are_one_line():
    doc = fitz.open()
    pg = doc.new_page()
    for x0 in (50, 100, 150):                           # one rule drawn cell by cell
        pg.draw_line((x0, 70), (x0 + 50, 70), color=(0, 0, 0), width=1)
    ps = [p for p in parser.parse_page(pg) if p["kind"] == "line"]
    assert len(ps) == 1 and ps[0]["bbox"][0] == 50 and ps[0]["bbox"][2] == 200
    doc.close()


def _scan_page(tint=(0, 0, 0)):
    """A made-up SCANNED page (one picture): printed lines, a blue round seal, a blue signature, a black signature
    across a black seal, a fold of the paper, a line of blue printed words."""
    import numpy as np
    import cv2
    import fitz
    k = 150 / 72
    H, W = int(842 * k), int(595 * k)
    im = np.full((H, W, 3), 252, np.uint8)
    ink = tuple(int(30 + t) for t in tint)
    for i in range(12):                                         # printed text, lines of words
        y = int((120 + i * 18) * k)
        for j in range(8):
            cv2.putText(im, "Wort", (int((60 + j * 60) * k), y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, ink, 2)
    for i in range(3):                                          # blue printed words: text, not a stamp
        cv2.putText(im, "nur zur Vorlage bei", (int(330 * k), int((470 + i * 16) * k)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.8, (40, 60, 200), 2)
    c = (int(130 * k), int(560 * k))                            # a blue seal: rim + words inside
    cv2.circle(im, c, int(45 * k), (50, 70, 190), 3)
    cv2.circle(im, c, int(35 * k), (50, 70, 190), 2)
    cv2.putText(im, "SEAL", (c[0] - 40, c[1] + 10), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (50, 70, 190), 2)
    xs = np.linspace(250, 420, 60)                              # a blue signature
    pts = np.column_stack([xs * k, (560 + 18 * np.sin(xs / 9)) * k]).astype(np.int32)
    cv2.polylines(im, [pts], False, (40, 50, 170), 2)
    c2 = (int(400 * k), int(700 * k))                           # a black seal with a black signature across it
    cv2.circle(im, c2, int(40 * k), ink, 3)
    xs = np.linspace(280, 470, 80)
    pts = np.column_stack([xs * k, (690 + 25 * np.sin(xs / 14)) * k]).astype(np.int32)
    cv2.polylines(im, [pts], False, ink, 3)
    cv2.line(im, (int(20 * k), 0), (int(140 * k), int(300 * k)), (200, 190, 120), 2)   # a fold
    ok, png = cv2.imencode(".png", im[:, :, ::-1])
    doc = fitz.open()
    pg = doc.new_page(width=595, height=842)
    pg.insert_image(pg.rect, stream=png.tobytes())
    return doc


def test_stamps_and_signatures_on_a_scanned_page():
    for tint in ((0, 0, 0), (0, 10, 45)):                       # (a scanner that tints black print bluish)
        doc = _scan_page(tint)
        got = parser.scan_marks(doc[0])
        kinds = sorted(p_["kind"] for p_ in got)
        inside = lambda p_, x, y: p_["bbox"][0] <= x <= p_["bbox"][2] and p_["bbox"][1] <= y <= p_["bbox"][3]  # noqa
        assert any(p_["kind"] == "stamp" and inside(p_, 130, 560) for p_ in got), (tint, kinds)
        assert any(p_["kind"] == "signature" and inside(p_, 340, 565) for p_ in got), (tint, kinds)
        assert any(p_["kind"] == "stamp" and inside(p_, 400, 700) for p_ in got), (tint, kinds)
        assert any(p_["kind"] == "signature" and inside(p_, 300, 690) for p_ in got), (tint, kinds)
        assert not any(inside(p_, 400, 478) for p_ in got), "blue printed words are text"
        assert not any(p_["bbox"][3] < 300 and p_["bbox"][0] < 150 for p_ in got), "a fold is not a mark"
        assert not any(p_["bbox"][1] > 100 and p_["bbox"][3] < 330 for p_ in got), "printed lines are text"
        assert any(p_["kind"] == "stamp" for p_ in parser.parse_page(doc[0]))   # (the Parser asks for them)


def test_photo_and_qr_code_on_a_scan():
    import numpy as np
    import cv2
    import fitz
    k = 150 / 72
    H, W = int(842 * k), int(595 * k)
    im = np.full((H, W, 3), 250, np.uint8)
    y0, x0, s = int(100 * k), int(80 * k), int(110 * k)            # a portrait: soft grey tones
    yy, xx = np.mgrid[0:s, 0:int(s * 0.8)]
    face = 70 + 120 * np.exp(-(((xx - s * 0.4) / (s * 0.2)) ** 2 + ((yy - s * 0.45) / (s * 0.28)) ** 2))
    face = face - 40 * (yy > s * 0.75) - 30 * (yy < s * 0.2)          # dark clothes, dark hair
    face = cv2.GaussianBlur(face, (0, 0), 5) + np.random.default_rng(1).normal(0, 6, face.shape)   # film grain
    im[y0:y0 + s, x0:x0 + int(s * 0.8)] = np.clip(face, 15, 235)[:, :, None]
    rng = np.random.default_rng(3)                                 # a QR code: black and white squares
    q = (rng.random((37, 37)) > 0.5).astype(np.uint8)
    q[:7, :7] = q[:7, -7:] = q[-7:, :7] = 1
    qr = cv2.resize((1 - q) * 245 + 5, (int(40 * k), int(40 * k)), interpolation=cv2.INTER_NEAREST)
    im[int(120 * k):int(120 * k) + qr.shape[0], int(420 * k):int(420 * k) + qr.shape[1]] = qr[:, :, None]
    ok, png = cv2.imencode(".png", im)
    doc = fitz.open()
    pg = doc.new_page(width=595, height=842)
    pg.insert_image(pg.rect, stream=png.tobytes())
    got = parser.scan_marks(pg)
    at = lambda x, y: [p_["kind"] for p_ in got if p_["bbox"][0] <= x <= p_["bbox"][2] and p_["bbox"][1] <= y <= p_["bbox"][3]]  # noqa
    assert "photo" in at(124, 155), got
    assert "logo" in at(440, 140), got


def test_mark_ink_takes_the_stamp_not_the_print_under_it():
    import numpy as np
    import cv2
    im = np.full((400, 600, 3), 245, np.uint8)
    for y in range(120, 300, 30):                                   # black printed lines
        cv2.putText(im, "Printed text line here", (40, y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 20, 20), 2)
    cv2.circle(im, (300, 200), 90, (40, 60, 200), 5)               # a blue seal over them
    cv2.putText(im, "SEAL", (240, 215), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (40, 60, 200), 3)
    blue = (im[:, :, 2].astype(int) - im[:, :, 0] > 80)
    black = im.max(axis=2) < 60
    m = parser.mark_ink(im, (200, 100, 400, 300), "blue")
    assert (m & blue).sum() >= 0.9 * (blue[100:300, 200:400]).sum()   # the seal's ink (not where it crosses print)
    assert (m & black).sum() <= 0.02 * black[100:300, 200:400].sum()      # the print under it stays
    assert not m[:, :195].any()                                           # nothing outside the stamp


def test_mark_ink_takes_the_dark_middle_of_a_pen_stroke():
    """4.6: a heavy navy pen stroke is nearly black in its middle – it goes too; the black print stays."""
    import numpy as np
    import cv2
    im = np.full((400, 600, 3), 245, np.uint8)
    cv2.putText(im, "Printed line", (40, 330), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (20, 20, 20), 2)
    cv2.ellipse(im, (300, 180), (150, 70), 0, 0, 360, (70, 80, 210), 9)        # the pen's soft blue edge
    cv2.ellipse(im, (300, 180), (150, 70), 0, 0, 360, (6, 6, 34), 4)           # and its dark navy middle
    navy = (im[:, :, 2].astype(int) < 40) & (im[:, :, 2].astype(int) - im[:, :, 0] > 20)
    black = im.max(axis=2) < 60
    black[:, :] &= ~navy
    lines = [(30, 305, 250, 340)]                                             # where the OCR found the print
    m = parser.mark_ink(im, (130, 90, 470, 270), "blue", lines)
    assert (m & navy).sum() >= 0.95 * navy.sum()
    assert (m & black).sum() == 0


def test_without_rules_drops_a_rule_beside_words():
    import numpy as np
    m = np.zeros((120, 120), bool)
    m[5:115, 110:113] = True                                                  # a vertical rule
    for y in (10, 40, 70):
        for x in range(10, 90, 8):
            m[y:y + 12, x:x + 5] = True                                       # three rows of letters
    b = parser._without_rules(m, 100 / 72)
    assert b is not m and not b[:, 108:].any() and b[:, :100].sum() == m[:, :100].sum()
    assert parser._rows_of_text(b, 16 * 100 / 72)
