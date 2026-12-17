"""dtlayout.pageflow – rule H: a document is translated PAGE BY PAGE, every page in the same SIX STEPS (4.5).

  H. PAGE FLOW
     1. identify   the elements of the page are found; the job then stands still (the processor is free)
     2. extract    the elements and the text read from them are shown (frames, reading light)
     3. translate  the page is translated; every sentence is typed in the text column as soon as it is written
     4. wait       the text of the page is complete: the job stands still again until it has been shown
     5. rebuild    the text and the elements are lifted, the background repaired, everything set back in place
     6. check      a last line runs over the finished page (final check and retouch)
     Then the page turns and the next page starts again at step 1.  Nothing of a later page is shown before
     the page before it has finished step 6; a late event of a finished page never takes the screen back.

  H.1 TEXT COLUMN – it belongs to ONE page and is written from the top down: "Page N", then "Extracted texts:"
      with the text read from the page, a line "____", then "Translated texts:" with its translation.  The texts of every page are kept, so a page the user looks
      at again shows its own texts and nothing of other pages.  A new page starts the column again.

One code for the program (the job and the Live Studio) and for the tests."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# (key, name shown to the user, does the translation job run during this step?)
PAGE_STEPS: Tuple[Tuple[str, str, bool], ...] = (
    ("identify", "Identify", True),
    ("extract", "Extract", False),
    ("translate", "Translate", True),
    ("wait", "Wait", False),
    ("rebuild", "Rebuild", False),
    ("check", "Check", False),
)
STEP_KEYS = tuple(k for k, _n, _r in PAGE_STEPS)

# the steps band of the Studio shows the five visible steps (step 4 "wait" is a pause, not a step of its own) –
# the keys the job and the Studio use for them
BAND: Tuple[Tuple[str, str], ...] = (("read", "Identify"), ("extract", "Extract"), ("translate", "Translate"),
                                     ("typeset", "Rebuild"), ("save", "Check"))
BAND_OF_STEP = {"identify": "read", "extract": "extract", "translate": "translate", "wait": "translate",
                "rebuild": "typeset", "check": "save"}

# H.1: the sections of the text column, from the top
PANE_SECTIONS: Tuple[Tuple[str, str], ...] = (("extracted", "Extracted texts:"), ("translated", "Translated texts:"))
PANE_RULE = "_" * 30                     # the line between the two sections
# The column is written and read from the TOP DOWN, like a page:
#     Page 23
#     Extracted texts:
#     …
#     ______________________________
#     Translated texts:
#     …
# Every new text goes UNDER the texts of its section – never above them, never bottom-up.


_RTL_CHARS = re.compile(r"[֐-ࣿיִ-﷿ﹰ-ﻼ]")


def pane_line(text: str) -> str:
    """H.1: one text of the column as it is written into it.  A Persian / Arabic / Hebrew text is put inside a
    right-to-left embedding (RLE … PDF): every line of it then starts at the right and is read from right to left –
    without it the text box draws each line left to right (the full stop lands at the start, the words of a
    mixed line in the wrong order)."""
    t = (text or "").strip()
    return "‫" + t + "‬" if _RTL_CHARS.search(t) else t


def next_step(step: str) -> Optional[str]:
    """The step after `step` on the same page; None after "check" (the page turns, the next starts at identify)."""
    i = STEP_KEYS.index(step)
    return STEP_KEYS[i + 1] if i + 1 < len(STEP_KEYS) else None


def job_runs(step: str) -> bool:
    """Rule H: does the translation job work during this step (else it waits and the processor is free)?"""
    return dict((k, r) for k, _n, r in PAGE_STEPS)[step]


def late_event(page: int, story: Optional[int], finished: set) -> bool:
    """Rule H: an event of a page that has already finished step 6 while another page (or none) is shown – it is
    applied without an animation and never takes the screen back from the newer page."""
    return page in finished and page != story


@dataclass
class PageTexts:
    """H.1: the texts of one page, in the order they came."""
    extracted: List[str] = field(default_factory=list)
    translated: List[str] = field(default_factory=list)


class PaneMemory:
    """H.1: the text column of every page, kept while the job runs (a page looked at again shows its own texts)."""

    def __init__(self) -> None:
        self.pages: Dict[int, PageTexts] = {}

    def add(self, page: int, section: str, text: str) -> None:
        t = (text or "").strip()
        if t:
            getattr(self.pages.setdefault(page, PageTexts()), section).append(t)

    def get(self, page: int) -> PageTexts:
        return self.pages.get(page, PageTexts())

    def lines(self, page: int) -> List[Tuple[str, str]]:
        """The column of `page` as (kind, text) from the top: ("head", "Page N"), then every section with its
        heading ("section") and its texts (the section's key)."""
        out: List[Tuple[str, str]] = [("head", f"Page {page + 1}:")]
        pt = self.get(page)
        for i, (key, title) in enumerate(PANE_SECTIONS):
            if i:
                out.append(("rule", PANE_RULE))
            out.append(("section", title))
            out += [(key, s) for s in getattr(pt, key)]
        return out

    def clear(self) -> None:
        self.pages.clear()
