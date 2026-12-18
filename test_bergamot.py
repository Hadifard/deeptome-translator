# File    : tests/test_bergamot.py
# Purpose : Mozilla Bergamot, the default fast engine (bergamot_engine.py + make_engine() of book_translator.py):
#           English pivot, the choice between Bergamot and the CTranslate2 fallback, and - when the models are on
#           this computer - real English -> Persian / German sentences.   run with:   python -m pytest tests
import importlib
import os
from pathlib import Path

import pytest

bt = importlib.import_module("book_translator")
be = importlib.import_module("bergamot_engine")


def _fake_pairs(root: Path, *pairs: str) -> Path:
    for p in pairs:
        d = root / p
        d.mkdir(parents=True, exist_ok=True)
        for f in be.NEEDED:
            (d / f).write_bytes(b"x")
    return root


class _FakeModel:
    """Marks every sentence with its direction, so the route can be read from the result."""

    def __init__(self, s, t):
        self.s, self.t = s, t

    def sentence(self, text):
        return f"[{self.s}{self.t}]{text}", 3


@pytest.fixture
def fake_dir(tmp_path, monkeypatch):
    root = _fake_pairs(tmp_path / "bergamot", "enfa", "faen", "deen", "ende")
    monkeypatch.setattr(bt, "BERGAMOT_DIR", root)
    monkeypatch.setattr(be, "load", lambda r, s, t, threads=0, log=None: _FakeModel(s, t))
    monkeypatch.setattr(bt, "_bergamot_mod", lambda: be)
    return root


# ---------------------------------------------------------------- routes
def test_route_direct_and_pivot(fake_dir):
    assert be.route(fake_dir, "en", "fa") == [("en", "fa")]
    assert be.route(fake_dir, "de", "fa") == [("de", "en"), ("en", "fa")]     # through English
    assert be.route(fake_dir, "fa", "de") == [("fa", "en"), ("en", "de")]
    assert be.route(fake_dir, "fr", "fa") is None                             # no fr-en
    assert be.route(fake_dir, "en", "en") is None
    assert be.route(fake_dir, "en", "it") is None


def test_incomplete_folder_is_not_a_pair(tmp_path):
    root = _fake_pairs(tmp_path / "b", "enfa")
    (root / "enfa" / be.DECODER).unlink()
    (root / "ende.tmp").mkdir()                                                # a broken download
    assert be.installed_pairs(root) == []
    assert be.route(root, "en", "fa") is None


def test_bergamot_can_and_pairs(fake_dir):
    assert ("en", "fa") in bt.bergamot_pairs()
    assert bt.bergamot_can("en", "fa") and bt.bergamot_can("de", "fa") and bt.bergamot_can("fa", "de")
    assert not bt.bergamot_can("fr", "fa") and not bt.bergamot_can("en", "it")


def test_fast_model_path_prefers_bergamot(fake_dir, monkeypatch):
    assert bt.fast_model_path() == str(fake_dir)
    assert not bt.fast_is_basic()
    assert bt.engine_installed(str(fake_dir))
    monkeypatch.setattr(bt, "BERGAMOT_DIR", fake_dir.parent / "nothing")
    monkeypatch.setattr(bt, "ct2_fast_model_path", lambda: "")
    assert bt.fast_model_path() == ""


# ---------------------------------------------------------------- make_engine
class _FakeLocalMT:
    made = []

    def __init__(self, model, lang, log=print, allow_download=True, src="en"):
        self.model, self.lang, self.src = model, lang, src
        _FakeLocalMT.made.append(self)

    def _translate_sentences(self, sents, beams=0, clean=False):
        return [f"<ct2>{s}" for s in sents]

    _garbled = staticmethod(lambda s, o: False)
    _num_changed = staticmethod(lambda s, o: False)


def _opts(model, src):
    return bt.Options(engine="local", model=str(model), src_lang=src, allow_download=False)


def test_make_engine_picks_bergamot(fake_dir):
    logs = []
    mt = bt.make_engine(_opts(fake_dir, "en"), "fa", logs.append)
    assert isinstance(mt, be.BergamotMT)
    assert any("Mozilla Bergamot en→fa" in m for m in logs)
    assert mt.translate_texts(["Hello."]) == ["[enfa]Hello."]
    mt2 = bt.make_engine(_opts(fake_dir, "de"), "fa", logs.append)
    assert mt2.translate_texts(["Hallo."]) == ["[enfa][deen]Hallo."]              # de -> en -> fa
    assert mt.beams == 1 and mt.n_tok > 0 and mt.lang == "fa" and mt.src == "en"


def test_make_engine_falls_back_to_ct2(fake_dir, monkeypatch, tmp_path):
    _FakeLocalMT.made = []
    monkeypatch.setattr(bt, "LocalMT", _FakeLocalMT)
    monkeypatch.setattr(bt, "ct2_fast_model_path", lambda: str(tmp_path / "facebook__nllb-200-distilled-600M-ct2-int8"))
    logs = []
    mt = bt.make_engine(_opts(fake_dir, "fr"), "fa", logs.append)              # Bergamot has no fr
    assert isinstance(mt, _FakeLocalMT) and "nllb" in mt.model and mt.src == "fr"
    assert any("no model for this pair" in m for m in logs)


def test_make_engine_load_error_falls_back(fake_dir, monkeypatch, tmp_path):
    def boom(*a, **k):
        raise RuntimeError("broken onnx file")
    monkeypatch.setattr(be, "load", boom)
    monkeypatch.setattr(bt, "LocalMT", _FakeLocalMT)
    monkeypatch.setattr(bt, "ct2_fast_model_path", lambda: str(tmp_path / "facebook__m2m100_418M-ct2-int8"))
    logs = []
    mt = bt.make_engine(_opts(fake_dir, "en"), "fa", logs.append)
    assert isinstance(mt, _FakeLocalMT) and "m2m100" in mt.model
    assert any("could not be loaded" in m for m in logs)


def test_make_engine_without_any_fast_model_uses_main(fake_dir, monkeypatch):
    monkeypatch.setattr(bt, "LocalMT", _FakeLocalMT)
    monkeypatch.setattr(bt, "ct2_fast_model_path", lambda: "")
    mt = bt.make_engine(_opts(fake_dir, "fr"), "it", lambda m: None)
    assert isinstance(mt, _FakeLocalMT) and mt.model == bt.DEFAULT_MODEL


def test_auto_source_is_detected(fake_dir, monkeypatch):
    monkeypatch.setattr(bt, "LocalMT", _FakeLocalMT)
    monkeypatch.setattr(bt, "ct2_fast_model_path", lambda: "x")
    mt = bt.make_engine(_opts(fake_dir, "auto"), "fa", lambda m: None)
    assert isinstance(mt, be.BergamotMT)
    de = ("Der Hund ist nicht in dem Haus, und die Katze ist auch nicht mit den Kindern auf der Straße, "
          "weil es sich für eine Familie nicht lohnt, wenn das Wetter so ist und die Zeit nicht reicht.")
    assert mt._translate_sentences([de])[0].startswith("[enfa][deen]")
    fr = ("Le chat est dans la maison et les enfants sont avec le chien pour une promenade dans le parc qui est "
          "plus grand que la place, et nous sommes dans cette ville pour la journée avec des amis.")
    assert mt._translate_sentences([fr])[0].startswith("<ct2>")                # no fr model: the fallback


def test_texts_keep_lines_and_keywords(fake_dir):
    mt = bt.make_engine(_opts(fake_dir, "en"), "fa", lambda m: None)
    assert mt.translate_texts(["One. Two.\n\nThree", "a · b · c", ""]) == \
        ["[enfa]One. [enfa]Two.\n\n[enfa]Three", "[enfa]a · [enfa]b · [enfa]c", ""]


def test_changed_number_keeps_original(fake_dir, monkeypatch):
    mt = bt.make_engine(_opts(fake_dir, "en"), "fa", lambda m: None)
    monkeypatch.setattr(be, "load", lambda r, s, t, threads=0, log=None: type(
        "M", (), {"sentence": lambda self, x: ("سال ۱۹۹۹", 2)})())
    assert mt.translate_sentences(["In 2022 it rained a lot here."]) == ["In 2022 it rained a lot here."]
    assert mt.n_kept == 1 and mt.n_retry == 1


# ---------------------------------------------------------------- Settings → Components
def test_component_rows_and_plan(fake_dir):
    rows = bt.bergamot_rows()
    keys = {r[1]: r for r in rows}
    assert keys["bergamot"][3] is True and "en→fa" in keys["bergamot"][4]
    assert "no public download" in keys["bergamot:enfa"][4]
    assert keys["bergamot:ende"][3] is True
    assert keys["bergamot:enit"][3] is False                                    # downloadable, not installed
    assert "bergamot:enfr" in keys and "bergamot:itfa" not in keys
    plan = bt.component_plan("bergamot:enit")
    assert plan["args"] == ["bergamot", "enit"] and plan["watch"].name == "enit.tmp"
    assert be.downloadable("en", "it") and not be.downloadable("en", "fa") and not be.downloadable("fa", "en")


def test_persian_is_not_downloaded(tmp_path):
    with pytest.raises(RuntimeError):
        be.download_pair(tmp_path, "en", "fa")


# ---------------------------------------------------------------- the real models (skipped when absent)
def _real_dir():
    env = os.environ.get("DEEPTOME_BERGAMOT_DIR")
    if env:
        return Path(env)
    home = os.environ.get("HOMEDRIVE", "") + os.environ.get("HOMEPATH", "")   # (USERPROFILE is the test home)
    return Path(home) / ".pdf_book_translator" / "models" / "bergamot"


@pytest.mark.parametrize("tgt,needle", [("fa", "کتاب"), ("de", "Buch")])
def test_real_translation(tgt, needle, monkeypatch):
    pytest.importorskip("onnxruntime")
    pytest.importorskip("sentencepiece")
    root = _real_dir()
    if not be.pair_ok(root, "en", tgt):
        pytest.skip(f"no Bergamot en-{tgt} model on this computer")
    monkeypatch.setattr(bt, "BERGAMOT_DIR", root)
    mt = bt.make_engine(_opts(root, "en"), tgt, lambda m: None)
    assert isinstance(mt, be.BergamotMT)
    out = mt.translate_texts(["I read this book in 2021.", "Chapter ZX3XZ explains it."])
    assert needle in out[0] and "2021" in out[0].translate(bt.DIGIT_NORM)
    assert "ZX3XZ" in out[1]
