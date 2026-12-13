# -*- coding: utf-8 -*-
"""
File    : bergamot_engine.py
Author  : Hadi Sarhangi Fard
Version : 4.0   .   2026-12-03   (DeepTome Translator)
Purpose : the FAST translation engine of subtitles, the DTome Player and Live Translate:
          Mozilla's Firefox Translations models ("Bergamot", MPL-2.0), ONNX int8, run with onnxruntime on the CPU

Why
---
Measured on this project's test texts (CPU only, no AVX2): Bergamot is 6-15 times faster than the CTranslate2
fast engines and clearly more accurate (mean chrF 68 against 51 for NLLB-200 600M and 47 for M2M-100 418M), with
about 110-130 MB of memory per language pair instead of 1 GB.  NLLB-200 / M2M-100 stay as the fallback for the
pairs that Bergamot does not have.

Layout
------
    MODEL_DIR / "bergamot" / "<src><tgt>"  (enfa, faen, ende, deen …), each with
        encoder_model.int8.onnx · decoder_model_merged.int8.onnx · source.spm · target.spm · target_vocab.json
A pair that is not there goes through English (de -> fa = de -> en, then en -> fa).

Public surface (the same as LocalMT of book_translator.py, which make_engine() returns otherwise)
-----------------------------------------------------------------------------------------------
    translate_texts(texts) · translate_sentences(sents) · _translate_sentences(sents, beams, clean) ·
    _garbled(src, out) · _num_changed(src, out) · beams · n_sent · n_retry · n_tok · n_kept · lang · src · fam
The hallucination checks are LocalMT's own (passed in as `checks`), so both engines judge a sentence the same way.
The loaded models live in this module's cache (_CACHE), NOT in book_translator._MT_CACHE: the DTome Player empties
that one, and Bergamot is small enough to stay.
"""
from __future__ import annotations

import json
import re
import threading
import urllib.request
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

ENCODER = "encoder_model.int8.onnx"
DECODER = "decoder_model_merged.int8.onnx"
NEEDED = (ENCODER, DECODER, "source.spm", "target.spm", "target_vocab.json")
OPTIONAL = ("vocab.json", "model.yml")
EOS = 0                                     # Marian SentencePiece vocabularies: </s> = 0
MAX_IN = 510                                # source tokens per sentence (longer ones are cut)

LICENCE = "MPL-2.0"
# Hugging Face repository with ONNX int8 builds of Mozilla's models (MPL-2.0, redistribution allowed with the
# licence).  It has no Persian: en-fa / fa-en were converted on this computer from Mozilla's own checkpoints.
HF_REPO = "marcosremar2/firefox-translations-ucast-onnx"
HF_URL = "https://huggingface.co/" + HF_REPO + "/resolve/main/{pair}/{file}"
HF_PAIRS = ("ar", "de", "es", "fr", "hi", "it", "ja", "ko", "nl", "pl", "pt", "ru", "tr", "uk", "zh")
HF_FROM_EN = {"ar", "de", "es", "fr", "hi", "it", "ja", "ko", "nl", "pl", "pt", "ru", "tr", "uk", "zh"}
HF_TO_EN = {"de", "es", "fr", "it", "nl", "pl", "pt", "ru", "uk"}

_CACHE: Dict[str, "_Model"] = {}
_LOCK = threading.Lock()


def code(lang: str) -> str:
    """DeepTome language code -> folder code."""
    return {"zh-cn": "zh", "nb": "no"}.get(lang, lang)


def pair_dir(root, src: str, tgt: str) -> Path:
    return Path(root) / f"{code(src)}{code(tgt)}"


def pair_ok(root, src: str, tgt: str) -> bool:
    d = pair_dir(root, src, tgt)
    return src != tgt and all((d / f).is_file() for f in NEEDED)


def installed_pairs(root) -> List[Tuple[str, str]]:
    """(src, tgt) of every complete direction in root (folder names are two 2-letter codes)."""
    out: List[Tuple[str, str]] = []
    r = Path(root)
    if not r.is_dir():
        return out
    for d in sorted(r.iterdir()):
        if d.is_dir() and re.fullmatch(r"[a-z]{4}", d.name) and all((d / f).is_file() for f in NEEDED):
            out.append((d.name[:2], d.name[2:]))
    return out


def route(root, src: str, tgt: str) -> Optional[List[Tuple[str, str]]]:
    """The directions that take src to tgt: [(src, tgt)] directly, or [(src, 'en'), ('en', tgt)]; None = none."""
    if not src or not tgt or src == tgt:
        return None
    if pair_ok(root, src, tgt):
        return [(src, tgt)]
    if src != "en" and tgt != "en" and pair_ok(root, src, "en") and pair_ok(root, "en", tgt):
        return [(src, "en"), ("en", tgt)]
    return None


def downloadable(src: str, tgt: str) -> bool:
    """A direction the Hugging Face repository has (never Persian)."""
    return (src == "en" and code(tgt) in HF_FROM_EN) or (tgt == "en" and code(src) in HF_TO_EN)


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()


class _Model:
    """One direction: the encoder once per sentence, then one decoder step per output token (greedy)."""

    def __init__(self, d: Path, threads: int = 0):
        import numpy as np
        import onnxruntime as ort
        import sentencepiece as spm
        self.np = np
        so = ort.SessionOptions()
        if threads:
            so.intra_op_num_threads = int(threads)
            so.inter_op_num_threads = 1
        prov = ["CPUExecutionProvider"]
        self.enc = ort.InferenceSession(str(d / ENCODER), so, providers=prov)
        self.dec = ort.InferenceSession(str(d / DECODER), so, providers=prov)
        self.ssp = spm.SentencePieceProcessor(model_file=str(d / "source.spm"))
        self.tsp = spm.SentencePieceProcessor(model_file=str(d / "target.spm"))
        ins = {i.name: i for i in self.dec.get_inputs()}
        self.past_names = sorted([n for n in ins if n.startswith("past_key_values")],
                                 key=lambda n: int(n.split(".")[1]))
        self.depth = len(self.past_names) - 1       # SSRU state of each layer + the position counter
        self.dim = ins[self.past_names[0]].shape[3]
        self.pad = json.loads((d / "target_vocab.json").read_text(encoding="utf-8"))["<pad>"]

    def sentence(self, s: str, max_extra: int = 10) -> Tuple[str, int]:
        np = self.np
        ids = self.ssp.encode(s)[:MAX_IN] + [EOS]
        x = np.array([ids], dtype=np.int64)
        mask = np.ones_like(x)
        h = self.enc.run(None, {"input_ids": x, "attention_mask": mask})[0]
        past = [np.zeros((1, 1, 0, self.dim), np.float32) for _ in range(self.depth)] + \
               [np.zeros((1, 1, 0, 1), np.float32)]
        tok, out = self.pad, []
        for _ in range(2 * len(ids) + max_extra):
            feed = {"input_ids": np.array([[tok]], np.int64), "encoder_attention_mask": mask,
                    "encoder_hidden_states": h, "use_cache_branch": np.array([True])}
            feed.update(zip(self.past_names, past))
            res = self.dec.run(None, feed)
            tok = int(res[0][0, -1].argmax())
            if tok == EOS:
                break
            out.append(tok)
            past = res[1:]
        return self.tsp.decode(out), len(out)


def load(root, src: str, tgt: str, threads: int = 0, log: Callable[[str], None] = lambda m: None) -> _Model:
    d = pair_dir(root, src, tgt)
    key = str(d)
    with _LOCK:
        if key not in _CACHE:
            log(f"Loading Mozilla Bergamot {src}→{tgt} …")
            _CACHE[key] = _Model(d, threads)
        return _CACHE[key]


class BergamotMT:
    """Mozilla Bergamot as a DeepTome translation engine (see the top of this file)."""

    fam = "bergamot"

    def __init__(self, root, lang: str, src: str = "en", log: Callable[[str], None] = print, *,
                 checks=None, splitter: Optional[Callable[[str], List[str]]] = None,
                 detect: Optional[Callable[[str], str]] = None, threads: int = 0,
                 fallback: Optional[Callable[[str], object]] = None, latin_langs: Sequence[str] = ()):
        self.root = Path(root)
        self.lang = lang
        self.src = src
        self.log = log
        self.checks = checks                     # LocalMT (its _garbled / _num_changed / _in_carrier)
        self.splitter = splitter or (lambda t: [t])
        self.detect = detect
        self.threads = threads
        self.fallback = fallback                 # src -> another engine, for a detected language Bergamot lacks
        self._fb: Dict[str, object] = {}
        self.latin_tgt = lang in set(latin_langs)
        self.beams = 1                           # Bergamot decodes greedily; kept for the callers
        self.n_sent = self.n_retry = self.n_tok = self.n_kept = 0
        if src not in ("", "auto"):
            hops = route(self.root, src, lang)
            if hops is None:
                raise RuntimeError(f"Mozilla Bergamot has no model for {src}→{lang}")
            for a, b in hops:
                load(self.root, a, b, threads, log)
            log(f"Fast engine: Mozilla Bergamot {src}→{lang}" + (" (through English)" if len(hops) > 1 else "") +
                f", {threads or 'default'} CPU thread(s)")

    # -- hallucination checks: LocalMT's own -------------------------------------
    def _garbled(self, src: str, out: str) -> bool:
        if self.checks is None:
            return not out.strip()
        return self.checks._garbled(self, src, out)

    def _num_changed(self, src: str, out: str) -> bool:
        if self.checks is None:
            return False
        return self.checks._num_changed(src, out)

    # -- the model ------------------------------------------------------------------
    def _src_for(self, sents: List[str]) -> str:
        if self.src not in ("", "auto"):
            return self.src
        lg = ""
        if self.detect is not None:
            try:
                lg = self.detect(" ".join(sents)) or ""
            except Exception:
                lg = ""
        return lg or "en"

    def _translate_sentences(self, sents: List[str], beams: int = 0, clean: bool = False) -> List[str]:
        """One output per sentence (greedy; `beams` and `clean` are accepted for LocalMT's callers)."""
        if not sents:
            return []
        src = self._src_for(sents)
        if src == self.lang:
            return list(sents)
        hops = route(self.root, src, self.lang)
        if hops is None:
            if self.fallback is None:
                raise RuntimeError(f"Mozilla Bergamot has no model for {src}→{self.lang}")
            if src not in self._fb:
                self.log(f"Fast engine: Mozilla Bergamot has no {src}→{self.lang}; the other fast engine is used.")
                self._fb[src] = self.fallback(src)
            fb = self._fb[src]
            return fb._translate_sentences(sents, beams=beams, clean=clean)       # type: ignore[attr-defined]
        models = [load(self.root, a, b, self.threads, self.log) for a, b in hops]
        out: List[str] = []
        for s in sents:
            parts = []
            for t in (self.splitter(s) if s.strip() else []):    # a subtitle cue may hold two sentences
                for m in models:
                    t, n = m.sentence(t)
                    self.n_tok += n
                parts.append(t.strip())
            out.append(" ".join(p for p in parts if p))
        return out

    # -- like LocalMT ------------------------------------------------------------------
    @staticmethod
    def _short(s0: str) -> bool:
        return len(s0.split()) <= 6

    def translate_sentences(self, sents: List[str]) -> List[str]:
        """A sentence never starts with punctuation when it goes to the model; a result that fails LocalMT's checks
        gets the checks' repairs: a changed number keeps the original sentence, a short invented line is translated
        inside a carrier sentence (English sources), nothing usable keeps the original words."""
        heads, cores = [], []
        for s0 in sents:
            m = re.match(r"[\s.:;,·•\-–—]+(?=[A-Za-z])", s0)
            heads.append(m.group(0) if m else "")
            cores.append(s0[m.end():] if m else s0)
        res = self._translate_sentences(cores)
        self.n_sent += len(cores)
        for i, (s0, r0) in enumerate(zip(cores, res)):
            if not s0.strip() or not self._garbled(s0, r0):
                continue
            self.n_retry += 1
            if self._num_changed(s0, r0):
                res[i] = s0
                self.n_kept += 1
            elif not r0.strip():
                res[i] = s0
                self.n_kept += 1
            elif self._short(s0) and self.checks is not None and hasattr(self.checks, "_in_carrier"):
                try:
                    alt = self.checks._in_carrier(self, s0)
                except Exception:
                    alt = ""
                if alt:
                    res[i] = alt
        return [h + r.replace("�", "") for h, r in zip(heads, res)]

    def translate_texts(self, texts: List[str]) -> List[str]:
        """Every text is cut into sentences (a keyword line 'a · b · c' into its items); line breaks are kept."""
        pieces: List[str] = []
        owner: List[Tuple[int, int, int]] = []
        shape: List[List[List[int]]] = []
        for i, t in enumerate(texts):
            lines = t.split("\n")
            shape.append([])
            for li, line in enumerate(lines):
                segs = [x for x in line.split(" · ") if x.strip()] if line.count(" · ") >= 2 else [line]
                shape[i].append([0] * len(segs))
                for u, seg in enumerate(segs):
                    for s in (self.splitter(seg) if seg.strip() else []):
                        pieces.append(s)
                        owner.append((i, li, u))
        got: Dict[Tuple[int, int, int], List[str]] = {}
        for key, s in zip(owner, self.translate_sentences(pieces)):
            got.setdefault(key, []).append(s)
        out: List[str] = []
        for i, t in enumerate(texts):
            lines = t.split("\n")
            res_lines = []
            for li, segs in enumerate(shape[i]):
                if not lines[li].strip():
                    res_lines.append(lines[li])
                    continue
                res_lines.append(" · ".join(" ".join(got.get((i, li, u), [])).strip()
                                            for u in range(len(segs))).strip())
            out.append("\n".join(res_lines))
        return out


# -- installing a direction from Hugging Face (not Persian: there is no public ONNX host for it) ------------------
def download_pair(root, src: str, tgt: str, log: Callable[[str], None] = print,
                  prog: Callable[[float], None] = lambda f: None, user_agent: str = "DeepTome") -> Path:
    """Downloads one direction into root/<src><tgt> (through a .tmp folder: a broken download never looks
    installed).  The licence of the models (MPL-2.0) is saved beside them."""
    import shutil
    if not downloadable(src, tgt):
        raise RuntimeError(f"{src}→{tgt} can not be downloaded (Persian models are installed with DeepTome itself)")
    pair = f"{code(src)}-{code(tgt)}"
    dest = pair_dir(root, src, tgt)
    tmp = dest.with_name(dest.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    files = list(NEEDED) + list(OPTIONAL)
    for k, f in enumerate(files):
        url = HF_URL.format(pair=pair, file=f)
        log(f"Downloading {pair}/{f} …")
        req = urllib.request.Request(url, headers={"User-Agent": user_agent})
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(tmp / f, "wb") as fh:
                shutil.copyfileobj(r, fh, 1 << 20)
        except Exception:
            if f in OPTIONAL:
                (tmp / f).unlink(missing_ok=True)
                continue
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        prog((k + 1) / len(files))
    try:
        req = urllib.request.Request("https://huggingface.co/" + HF_REPO + "/resolve/main/LICENSE",
                                     headers={"User-Agent": user_agent})
        with urllib.request.urlopen(req, timeout=60) as r:
            (tmp / "LICENSE.txt").write_bytes(r.read())
    except Exception:
        pass
    shutil.rmtree(dest, ignore_errors=True)
    tmp.replace(dest)
    with _LOCK:
        _CACHE.pop(str(dest), None)
    return dest


if __name__ == "__main__":                    # python bergamot_engine.py <models folder> en fa "Some text."
    import sys
    mt = BergamotMT(sys.argv[1], sys.argv[3], sys.argv[2])
    print(mt.translate_texts([" ".join(sys.argv[4:])])[0])
