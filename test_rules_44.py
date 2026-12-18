# File    : tests/test_rules_44.py
# Purpose : the layout and wording rules added in 4.4 (dtlayout: terms, phrases, shorter, moves, policy, typo)
import fitz
import pytest

import book_translator as bt
from dtlayout import moves, phrases, policy, shorter, terms, typo


def test_amounts_are_written_by_rule():
    assert terms.money("1,270,000 IRR", "fa") == "۱٬۲۷۰٬۰۰۰ ریال"
    assert terms.money("510,000Rials", "fa") == "۵۱۰٬۰۰۰ ریال"
    assert terms.money("$ 25", "fa") == "۲۵ دلار"
    assert terms.money("V47537236", "fa") is None and terms.money("25", "fa") is None
    assert terms.pre("85EUR per 6hours") == "85 EUR per 6 hours"
    assert "یورو" in terms.post("50 EUR per day", "EUR در روز", "fa")


def test_value_by_its_label():
    assert terms.beside("Visa Type", "Single", "fa") == "یک‌بار ورود"
    assert terms.beside("Marital status", "Single", "fa") is None


def test_policy_is_no_politics():
    terms.INSURANCE[0] = terms.is_insurance("insurance insured insurer policy")
    try:
        assert terms.post("The policy starts", "سیاست شروع می‌شود", "fa") == "بیمه‌نامه شروع می‌شود"
    finally:
        terms.INSURANCE[0] = False
    assert terms.post("The policy starts", "سیاست شروع می‌شود", "fa") == "سیاست شروع می‌شود"


def test_words_without_a_space():
    t = terms.unglue("Emergency care Itis restricted totreatmentof pain in thetooth, then their theory")
    assert t == "Emergency care. It is restricted to treatment of pain in the tooth, then their theory"


def test_label_and_value_never_lose_the_value():
    assert phrases.pair("Insured's name & Surname: ZAHRA", "fa", "form") == ("نام و نام خانوادگی بیمه‌شده:", "ZAHRA", True)
    assert phrases.pair("Policy No: 1401/280", "fa", "form")[1:] == ("1401/280", False)
    assert phrases.pair("See http://a.b", "fa", "form") is None
    p = bt.Para(0, (0, 0, 100, 10), "Surname: ZAHRA", 10, False, False, "#000000", "left", 1.2, 1, runs=[
        bt.Run("Surname: ZAHRA", 10, False, False, "#000000")], font="")
    o = bt.Options()
    o.doc_kind = "form"
    items = bt.prepare_para(p, bt.Protector(o, "", set(), ""))
    out = "".join(x.text for x in bt.assemble_para(items, {}, "fa", o))
    assert "ZAHRA" in out and "نام خانوادگی" in out


def test_an_entry_of_a_list_is_never_joined():
    for t in ("• If the insured", "⦁ If", "2) Next", "(a) first"):
        assert policy._ENTRY.match(t), t
    assert not policy._ENTRY.match("assistance required")
    assert bt._fix_lig("⦁ Insured").startswith("•")


def test_shorter_wording_keeps_the_meaning():
    assert shorter.text("شمارهٔ تلفن مورد نیاز می‌باشد", "fa") == "تلفن لازم است"
    pcs, hit = shorter.pieces([bt.Piece("سلام")], "fa")
    assert not hit and pcs[0].text == "سلام"


def test_hidden_text_and_shadow():
    d = fitz.open()
    p = d.new_page(width=300, height=200)
    p.insert_text((20, 40), "hidden words here", fontsize=12)
    p.draw_rect(fitz.Rect(10, 20, 200, 50), color=None, fill=(1, 0.5, 0))
    p.insert_text((20, 100), "visible words here", fontsize=12)
    assert moves.unseen(p, [(20, 28, 120, 44), (20, 88, 120, 104)]) == [True, False]
    assert moves.drop_shadows(p, [(20, 88, 120, 104)]) == 0


def test_persian_digits_are_looked_at():
    import os
    if not os.path.isfile("C:/Windows/Fonts/tahoma.ttf"):
        pytest.skip("Windows fonts")
    assert typo.arabic_digits("C:/Windows/Fonts/tahoma.ttf") is False
    f = typo.digit_font()
    assert f and not typo.arabic_digits(f["regular"])


def test_source_language_on_the_command_line():
    with pytest.raises(SystemExit):
        bt.run_cli(["x.pdf", "-s", "xx"])


def _para(text, box, **k):
    from types import SimpleNamespace as NS
    run = NS(text=text, size=10.0, bold=False, italic=False, color="#000000", mono=False, font="", parts=None, img=None, va="")
    d = dict(text=text, bbox=box, size=10.0, skip=None, n_lines=1, runs=[run], erase=[box], heading=False, align="left",
             color="#000000", bold=False, italic=False, rot=0)
    d.update(k)
    return NS(**d)


def test_abbreviation_of_a_title_stays_in_capitals():
    from dtlayout import terms
    assert terms.keep_initials("THE LICENSED BUILDING PRACTITIONER (LBP) SCHEME") == "the licensed building practitioner (LBP) scheme"
    assert terms.keep_initials("PAY (NOW)") == "pay (now)"


def test_number_of_a_form_is_no_page_number():
    from dtlayout import terms
    assert terms.money("DepED Form 137", "fa") == "فرم ۱۳۷ (DepED)"
    assert terms.money("Form of address", "fa") is None


def test_second_line_of_a_list_entry_joins_its_entry_only():
    from dtlayout import policy
    ps = [_para("› restricted building work", (57, 425, 180, 438)),
          _para("› operating within the scope of your own", (57, 443, 253, 456)),
          _para("competence", (68, 458, 126, 471)),
          _para("› skills maintenance", (57, 476, 155, 489))]
    policy.join_broken_sentences(ps)
    assert ps[1].text.endswith("your own competence") and ps[2].skip
    assert not ps[0].skip and not ps[3].skip and ps[0].text == "› restricted building work"


def test_name_parted_by_a_wide_blank_is_one_name():
    from dtlayout import policy
    ps = [_para("Insured's name & Surname: ZAHRA", (62, 151, 238, 166)), _para("SHAMS AKHTARI", (253, 154, 333, 165))]
    assert policy.join_name_parts(ps) == 1
    assert ps[0].text.endswith("ZAHRA SHAMS AKHTARI") and ps[1].skip


def test_links_of_a_contact_block_move_with_it():
    from dtlayout import policy
    ps = [_para("Building Performance", (304, 385, 410, 399)),
          _para("www.building.govt.nz", (304, 399, 410, 413), skip="URL / e-mail"),
          _para("www.alone.com", (304, 600, 410, 613), skip="URL / e-mail")]
    assert policy.contact_lines(ps) == 1
    assert ps[1].kept_name and not getattr(ps[2], "kept_name", False)


# ---- 4.4, second part of the night -------------------------------------------------------------------------------
def test_parts_and_country_pairs():
    from dtlayout import phrases
    assert phrases.lookup("JAPAN & SOUTH KOREA", "fa", "brochure") == "ژاپن و کره جنوبی".replace("کره", "کرهٔ") \
        or phrases.lookup("JAPAN & SOUTH KOREA", "fa", "brochure").startswith("ژاپن و ")
    assert phrases.short_code("NYR") and not phrases.short_code("DATE") and not phrases.short_code("Loan")


def test_dash_missing_in_a_font_is_noticed(monkeypatch):
    import fitz
    from dtlayout import typo

    class F:
        def __init__(self, **k): pass
        def has_glyph(self, c): return c not in (0x2014, 0x2013)
    monkeypatch.setattr(fitz, "Font", F)
    assert set(typo.missing_chars("x.ttf", "a—–\u200c\u202a")) == {"—", "–"}


def test_form_lines_are_split():
    from dtlayout import forms

    def ln(t, y, x=60, b=False):
        return {"text": t, "bbox": (x, y, x + 5 * len(t), y + 12), "spans": [{"text": t, "b": b}]}
    L = [ln("This form must be completed", 0), ln("Section 1: Applicant", 14, b=True), ln("Please check below:", 28),
         ln("I certify that the", 42), ln("applicant is homeless.", 56), ln("I am a worker", 70), ln("Address:", 84)]
    g = forms.split_form_lines(L, [(44, 70, 56, 82)], lambda s: s["b"])
    assert [len(x) for x in g] == [1, 1, 1, 2, 2] or [len(x) for x in g] == [1, 1, 1, 2, 1, 1]
    assert g[3][0]["text"].startswith("I certify") and g[4][0]["text"] == "I am a worker"


def test_machine_readable_zone_is_an_identity_document():
    from dtlayout import idcard
    assert idcard.is_id_text(["PASSPORT", "Emergency Contact:", "Telephone No:", "X1234567<8ABC9404232M2307242<<<<32"])
    assert not idcard.is_id_text(["Application form", "Telephone No:", "E-mail", "Name:"])


def test_address_is_kept():
    from types import SimpleNamespace as N
    from dtlayout import policy
    a = N(text="8th Floor 111 Paseo de Roxas Bldg. Corner Legaspi St., Legaspi Village, Makati City", skip=None)
    b = N(text="The village of 200 people lies on the road to the city and has one street.", skip=None)
    policy.keep_addresses([a, b])
    assert a.skip and not b.skip


def test_wingdings_and_bullets():
    import book_translator as bt
    assert bt._fix_lig("\uf0fcHome Phone") == "✓ Home Phone"
    assert bt._fix_lig("› restricted work").startswith("• ")
