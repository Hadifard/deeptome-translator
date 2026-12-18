# File    : tests/conftest.py
# Purpose : load book_translator.py with a throw-away home folder, so the tests never touch the real
#           settings, licence, trial records or models in %USERPROFILE%\.pdf_book_translator
import os
import sys
import tempfile
from pathlib import Path

_HOME = tempfile.mkdtemp(prefix="deeptome_test_home_")
os.environ["HOME"] = os.environ["USERPROFILE"] = _HOME
os.environ.setdefault("DEEPTOME_NO_INTRO", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
