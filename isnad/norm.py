"""Arabic normalization for matching quoted text to canonical sources."""
import re, unicodedata

_DIAC = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭ࣓-ࣿـ]")
_NONLET = re.compile(r"[^ء-ي0-9 ]+")
_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "ۥ": "", "ۦ": ""})

def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = _DIAC.sub("", s)
    s = s.translate(_MAP)
    s = _NONLET.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()

def strip_hamza(s: str) -> str:
    return s.replace("ء", "")
