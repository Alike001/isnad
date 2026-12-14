"""Find Quran and hadith citations in free text (an AI answer, a forwarded message).

Rule-based so it works offline and costs nothing: a citation is a quoted span; its claimed source is the
bracketed reference or "رواه ..." right after it; its narrator is the "عن فلان" right before it.
"""
from __future__ import annotations

import re

from .norm import norm

_QUOTES = [("﴿", "﴾"), ("«", "»"), ("“", "”"), ('"', '"'), ("{", "}")]
_SRC_AFTER = re.compile(
    r"^\s*[\(\[]\s*([^\)\]\n]{2,80})[\)\]]"            # (سورة البقرة: 255) / [رواه مسلم]
    r"|^\s*[،,.\-–—:]?\s*((?:رواه|أخرجه|اخرجه|متفق عليه|صحيح)[^\n.]{0,70})"
)
_ISNAD_BEFORE = re.compile(r"((?:عن|روى|رواه|حدثنا|قال)\s+[^\n\"«»]{2,90}?)\s*(?:قال|قالت|أن|ان)?\s*[:：]?\s*$")
_AYAH_CUE = re.compile(r"(?:تعالى|تعالي|سبحانه|عز وجل|قوله|القرآن|الآية|آية)\s*[:：]?\s*$")
_HADITH_CUE = re.compile(r"(?:ﷺ|صلى الله عليه وسلم|صلي الله عليه وسلم|النبي|رسول الله|الحديث)[^\n]{0,30}$")


def find(text: str) -> list[dict]:
    out = []
    for open_, close in _QUOTES:
        i = 0
        while True:
            a = text.find(open_, i)
            if a == -1:
                break
            b = text.find(close, a + 1)
            if b == -1:
                break
            quote = text[a + 1 : b].strip()
            i = b + 1
            if len(norm(quote).split()) < 3:
                continue
            before, after = text[max(0, a - 160) : a], text[b + 1 : b + 120]
            kind = "Ayah" if open_ == "﴿" or open_ == "{" or _AYAH_CUE.search(before) else ("Hadith" if _HADITH_CUE.search(before) else None)
            src = _SRC_AFTER.search(after)
            claimed = (src.group(1) or src.group(2)).strip() if src else None
            if kind is None and claimed:
                kind = "Ayah" if re.search(r"سورة|سوره|آية|الآية|\d+\s*[:：]\s*\d+", claimed) else "Hadith"
            isnad = None
            if kind != "Ayah":
                m = _ISNAD_BEFORE.search(before.split("\n")[-1])
                if m and re.search(r"عن|روى", m.group(1)):
                    isnad = m.group(1).strip()
            out.append({"start": a + 1, "end": b, "quote": quote, "kind": kind, "claimed_source": claimed, "isnad": isnad})
    out.sort(key=lambda c: c["start"])
    # drop quotes nested inside a longer one
    kept = []
    for c in out:
        if kept and c["start"] < kept[-1]["end"]:
            continue
        kept.append(c)
    return kept
